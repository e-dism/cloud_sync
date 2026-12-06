import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS files (
    path TEXT PRIMARY KEY,
    size INTEGER NOT NULL,
    mtime REAL NOT NULL,
    etag TEXT,
    is_dir INTEGER NOT NULL DEFAULT 0,
    origin TEXT NOT NULL DEFAULT 'remote'
)
"""


class StateStore:
    """Tracks the last synced state of each path in a local SQLite database.

    origin records where the newest version came from: 'device' when the
    file was last transferred from the Android device to remote, 'remote'
    when it came from the cloud.
    """

    def __init__(self, db_path):
        self.conn = sqlite3.connect(db_path)
        self.conn.execute(SCHEMA)
        cols = [r[1] for r in self.conn.execute("PRAGMA table_info(files)")]
        if "origin" not in cols:
            self.conn.execute("ALTER TABLE files ADD COLUMN origin TEXT NOT NULL DEFAULT 'remote'")
        self.conn.commit()

    def load(self):
        rows = self.conn.execute(
            "SELECT path, size, mtime, etag, is_dir, origin FROM files"
        ).fetchall()
        return {
            r[0]: {"size": r[1], "mtime": r[2], "etag": r[3], "is_dir": bool(r[4]),
                   "origin": r[5]}
            for r in rows
        }

    def replace_all(self, entries):
        """entries: dict path -> {size, mtime, etag, is_dir, origin}"""
        with self.conn:
            self.conn.execute("DELETE FROM files")
            self.conn.executemany(
                "INSERT INTO files (path, size, mtime, etag, is_dir, origin) VALUES (?, ?, ?, ?, ?, ?)",
                [
                    (p, e["size"], e["mtime"], e["etag"], 1 if e["is_dir"] else 0,
                     e.get("origin", "remote"))
                    for p, e in entries.items()
                ],
            )

    def close(self):
        self.conn.close()
