"""In-memory fake implementing the same interface as WebDavClient."""

import hashlib
import time


class FakeDav:
    def __init__(self):
        self.files = {}    # path -> bytes
        self.mtimes = {}   # path -> mtime
        self.dirs = {""}

    def list_dir(self, path=""):
        from sync.dav import RemoteItem
        items = []
        for d in self.dirs:
            if d != path and (d.rsplit("/", 1)[0] if "/" in d else "") == path:
                items.append(RemoteItem(d, "", 0, 0.0, True))
        for p, data in self.files.items():
            if (p.rsplit("/", 1)[0] if "/" in p else "") == path:
                items.append(RemoteItem(
                    p, hashlib.md5(data).hexdigest(), len(data),
                    self.mtimes.get(p, 0.0), False))
        return items

    def list_tree(self):
        from sync.dav import RemoteItem
        result = {}
        for d in self.dirs:
            if d:
                result[d] = RemoteItem(d, "", 0, 0.0, True)
        for p, data in self.files.items():
            result[p] = RemoteItem(p, hashlib.md5(data).hexdigest(), len(data),
                                   self.mtimes.get(p, 0.0), False)
        return result

    def download(self, path):
        return self.files[path]

    def upload(self, path, data, mtime=None):
        self.files[path] = data
        self.mtimes[path] = time.time() if mtime is None else mtime

    def delete(self, path):
        self.files.pop(path, None)
        self.mtimes.pop(path, None)
        self.dirs.discard(path)

    def makedirs(self, path):
        parts = path.split("/")
        for i in range(1, len(parts) + 1):
            self.dirs.add("/".join(parts[:i]))
