import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sync.engine import SyncEngine
from sync.state import StateStore
from tests.fake_dav import FakeDav

NOW = time.time()


class SyncEngineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.local = os.path.join(self.tmp.name, "local")
        os.makedirs(self.local)
        self.dav = FakeDav()
        self.state = StateStore(os.path.join(self.tmp.name, "state.db"))
        self.engine = SyncEngine(self.dav, self.state, self.local)

    def tearDown(self):
        self.state.close()
        self.tmp.cleanup()

    def write_local(self, path, content, mtime=None):
        full = os.path.join(self.local, *path.split("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as fh:
            fh.write(content)
        if mtime is not None:
            os.utime(full, (mtime, mtime))

    def read_local(self, path):
        with open(os.path.join(self.local, *path.split("/")), "rb") as fh:
            return fh.read()

    def sync(self):
        return self.engine.sync()

    def test_initial_upload(self):
        self.write_local("a.txt", b"hello")
        self.write_local("sub/b.txt", b"world")
        report = self.sync()
        self.assertEqual(sorted(report.uploaded), ["a.txt", "sub/b.txt"])
        self.assertEqual(self.dav.files["a.txt"], b"hello")
        self.assertEqual(self.dav.files["sub/b.txt"], b"world")
        self.assertFalse(self.sync().has_changes())

    def test_initial_download(self):
        self.dav.upload("c.txt", b"from cloud")
        report = self.sync()
        self.assertEqual(report.downloaded, ["c.txt"])
        self.assertEqual(self.read_local("c.txt"), b"from cloud")
        self.assertFalse(self.sync().has_changes())

    def test_local_modify_uploads(self):
        self.write_local("a.txt", b"v1")
        self.sync()
        self.write_local("a.txt", b"v2 changed")
        report = self.sync()
        self.assertEqual(report.uploaded, ["a.txt"])
        self.assertEqual(self.dav.files["a.txt"], b"v2 changed")

    def test_remote_modify_downloads(self):
        self.dav.upload("a.txt", b"v1")
        self.sync()
        self.dav.upload("a.txt", b"v2 remote")
        report = self.sync()
        self.assertEqual(report.downloaded, ["a.txt"])
        self.assertEqual(self.read_local("a.txt"), b"v2 remote")

    def test_local_delete_removes_remote(self):
        self.write_local("a.txt", b"x")
        self.sync()
        os.remove(os.path.join(self.local, "a.txt"))
        report = self.sync()
        self.assertEqual(report.deleted_remote, ["a.txt"])
        self.assertNotIn("a.txt", self.dav.files)

    def test_remote_delete_removes_local(self):
        self.dav.upload("a.txt", b"x")
        self.sync()
        self.dav.delete("a.txt")
        report = self.sync()
        self.assertEqual(report.deleted_local, ["a.txt"])
        self.assertFalse(os.path.exists(os.path.join(self.local, "a.txt")))

    def test_remote_delete_removes_device_uploaded_file_locally(self):
        self.write_local("a.txt", b"from device")
        self.sync()
        self.assertEqual(self.state.load()["a.txt"]["origin"], "device")
        self.dav.delete("a.txt")
        report = self.sync()
        self.assertEqual(report.deleted_local, ["a.txt"])
        self.assertFalse(os.path.exists(os.path.join(self.local, "a.txt")))

    def test_origin_recorded_for_upload_and_download(self):
        self.write_local("up.txt", b"up")
        self.dav.upload("down.txt", b"down")
        self.sync()
        state = self.state.load()
        self.assertEqual(state["up.txt"]["origin"], "device")
        self.assertEqual(state["down.txt"]["origin"], "remote")

    def test_conflict_newer_local_wins(self):
        self.write_local("a.txt", b"base", mtime=NOW - 100)
        self.sync()
        self.write_local("a.txt", b"local newer", mtime=NOW)
        self.dav.upload("a.txt", b"remote older", mtime=NOW - 50)
        report = self.sync()
        self.assertEqual(report.uploaded, ["a.txt"])
        self.assertEqual(report.conflicts, [])
        self.assertEqual(self.dav.files["a.txt"], b"local newer")
        self.assertFalse(self.sync().has_changes())

    def test_conflict_newer_remote_wins(self):
        self.dav.upload("a.txt", b"base", mtime=NOW - 100)
        self.sync()
        self.write_local("a.txt", b"local older", mtime=NOW - 50)
        self.dav.upload("a.txt", b"remote newer", mtime=NOW)
        report = self.sync()
        self.assertEqual(report.downloaded, ["a.txt"])
        self.assertEqual(report.conflicts, [])
        self.assertEqual(self.read_local("a.txt"), b"remote newer")
        self.assertFalse(self.sync().has_changes())

    def test_conflict_equal_mtime_keeps_both(self):
        self.write_local("a.txt", b"local v", mtime=NOW)
        self.sync()
        self.write_local("a.txt", b"local newer", mtime=NOW + 10)
        self.dav.upload("a.txt", b"remote same time", mtime=NOW + 10)
        report = self.sync()
        self.assertEqual(report.conflicts, ["a.txt"])
        self.assertEqual(self.read_local("a.txt"), b"remote same time")
        conflict_files = [p for p in self.dav.files if ".conflict-" in p]
        self.assertEqual(len(conflict_files), 1)
        self.assertEqual(self.dav.files[conflict_files[0]], b"local newer")
        self.assertFalse(self.sync().has_changes())

    def test_both_created_same_path_newer_wins(self):
        self.write_local("new.txt", b"local", mtime=NOW + 5)
        self.dav.upload("new.txt", b"remote", mtime=NOW)
        report = self.sync()
        self.assertEqual(report.uploaded, ["new.txt"])
        self.assertEqual(self.dav.files["new.txt"], b"local")

    def test_subdir_created_remotely(self):
        self.dav.makedirs("docs/2024")
        self.dav.upload("docs/2024/n.txt", b"nested")
        report = self.sync()
        self.assertEqual(report.downloaded, ["docs/2024/n.txt"])
        self.assertEqual(self.read_local("docs/2024/n.txt"), b"nested")


if __name__ == "__main__":
    unittest.main()
