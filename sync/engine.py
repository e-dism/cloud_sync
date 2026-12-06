import os
import time
from dataclasses import dataclass, field


@dataclass
class FileInfo:
    path: str
    size: int
    mtime: float
    is_dir: bool


@dataclass
class SyncReport:
    uploaded: list = field(default_factory=list)
    downloaded: list = field(default_factory=list)
    deleted_remote: list = field(default_factory=list)
    deleted_local: list = field(default_factory=list)
    conflicts: list = field(default_factory=list)

    def has_changes(self):
        return any([self.uploaded, self.downloaded,
                    self.deleted_remote, self.deleted_local, self.conflicts])


def scan_local(root):
    """Return {relative_path: FileInfo} for all files and directories under root."""
    result = {}
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = os.path.relpath(dirpath, root)
        if rel_dir != ".":
            result[rel_dir.replace(os.sep, "/")] = FileInfo(
                rel_dir.replace(os.sep, "/"), 0, os.path.getmtime(dirpath), True)
        for name in filenames:
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            st = os.stat(full)
            result[rel] = FileInfo(rel, st.st_size, st.st_mtime, False)
    return result


class SyncEngine:
    """Two-way sync between a local folder and a remote WebDAV folder.

    Conflict policy "newest wins": when both sides changed a file, the
    version with the newer modification time is transferred. If the
    timestamps are equal, both versions are kept (the remote version stays
    at the original path, the local one as "<path>.conflict-<device>").
    Deletions propagate in both directions. Every transferred file is
    recorded in the state with its origin ('device' or 'remote').
    """

    def __init__(self, dav, state, local_root):
        self.dav = dav
        self.state = state
        self.local_root = local_root

    def _local_path(self, rel):
        return os.path.join(self.local_root, *rel.split("/"))

    def sync(self):
        report = SyncReport()
        local = scan_local(self.local_root)
        prev = self.state.load()
        remote = self.dav.list_tree()
        origins = {}

        local_new = [p for p, f in local.items() if p not in prev]
        local_mod = [p for p, f in local.items()
                     if p in prev and not f.is_dir and not prev[p]["is_dir"]
                     and (f.size != prev[p]["size"] or f.mtime != prev[p]["mtime"])]
        local_del = [p for p in prev
                     if p not in local and not prev[p]["is_dir"]]

        remote_new = [p for p, r in remote.items() if p not in prev and not r.is_dir]
        remote_mod = [p for p, r in remote.items()
                      if p in prev and not r.is_dir and not prev[p]["is_dir"]
                      and r.etag != prev[p]["etag"]]
        remote_del = [p for p in prev
                      if p not in remote and not prev[p]["is_dir"]]

        conflicts = sorted(set(local_mod) & set(remote_mod)
                           | set(local_new) & set(remote_new))
        uploads = []
        downloads = []
        for p in conflicts:
            li, ri = local[p], remote[p]
            if li.mtime > ri.mtime:
                uploads.append(p)
            elif ri.mtime > li.mtime:
                downloads.append(p)
            else:
                report.conflicts.append(p)
        uploads += [p for p in local_new + local_mod
                    if p not in conflicts and not local[p].is_dir]
        downloads += [p for p in remote_new + remote_mod if p not in conflicts]

        for p in remote_del:
            target = self._local_path(p)
            if os.path.isfile(target):
                os.remove(target)
            report.deleted_local.append(p)

        for p in local_del:
            self.dav.delete(p)
            report.deleted_remote.append(p)

        for p in downloads:
            target = self._local_path(p)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "wb") as fh:
                fh.write(self.dav.download(p))
            report.downloaded.append(p)
            origins[p] = "remote"

        for p in sorted(local_new):
            if local[p].is_dir:
                self.dav.makedirs(p)

        for p in uploads:
            parent = p.rsplit("/", 1)[0] if "/" in p else ""
            if parent:
                self.dav.makedirs(parent)
            with open(self._local_path(p), "rb") as fh:
                self.dav.upload(p, fh.read())
            report.uploaded.append(p)
            origins[p] = "device"

        for p in report.conflicts:
            conflict_name = f"{p}.conflict-{int(time.time())}"
            parent = p.rsplit("/", 1)[0] if "/" in p else ""
            if parent:
                self.dav.makedirs(parent)
            with open(self._local_path(p), "rb") as fh:
                local_data = fh.read()
            self.dav.upload(conflict_name, local_data)
            for rel, data in ((conflict_name, local_data), (p, self.dav.download(p))):
                target = self._local_path(rel)
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with open(target, "wb") as fh:
                    fh.write(data)
            origins[conflict_name] = "device"

        local_after = scan_local(self.local_root)
        remote_after = self.dav.list_tree()
        entries = {}
        for p in set(local_after) | set(remote_after):
            li = local_after.get(p)
            ri = remote_after.get(p)
            if li is not None:
                entries[p] = {
                    "size": li.size,
                    "mtime": li.mtime,
                    "etag": ri.etag if ri is not None else None,
                    "is_dir": li.is_dir,
                    "origin": origins.get(p, prev.get(p, {}).get("origin", "remote")),
                }
            else:
                entries[p] = {
                    "size": ri.size, "mtime": 0.0,
                    "etag": ri.etag, "is_dir": ri.is_dir,
                    "origin": origins.get(p, prev.get(p, {}).get("origin", "remote")),
                }
        self.state.replace_all(entries)
        return report
