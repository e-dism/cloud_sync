import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS files (
    path TEXT PRIMARY KEY,
    size INTEGER NOT NULL,
    mtime REAL NOT NULL,
    etag TEXT,
    is_dir INTEGER NOT NULL DEFAULT 0
)
"""


class StateStore:
    """Tracks the last synced state of each path in a local SQLite database."""

    def __init__(self, db_path):
        self.conn = sqlite3.connect(db_path)
        self.conn.execute(SCHEMA)
        self.conn.commit()

    def load(self):
        rows = self.conn.execute(
            "SELECT path, size, mtime, etag, is_dir FROM files"
        ).fetchall()
        return {
            r[0]: {"size": r[1], "mtime": r[2], "etag": r[3], "is_dir": bool(r[4])}
            for r in rows
        }

    def replace_all(self, entries):
        """entries: dict path -> {size, mtime, etag, is_dir}"""
        with self.conn:
            self.conn.execute("DELETE FROM files")
            self.conn.executemany(
                "INSERT INTO files (path, size, mtime, etag, is_dir) VALUES (?, ?, ?, ?, ?)",
                [
                    (p, e["size"], e["mtime"], e["etag"], 1 if e["is_dir"] else 0)
                    for p, e in entries.items()
                ],
            )

    def close(self):
        self.conn.close()
