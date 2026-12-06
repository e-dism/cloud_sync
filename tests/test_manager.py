import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sync.manager import SyncPair, SyncManager
from tests.fake_dav import FakeDav


class SyncManagerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.davs = {}
        self.pairs_file = os.path.join(self.tmp.name, "pairs.json")
        self.manager = SyncManager(
            dav_factory=lambda remote_dir: self.davs.setdefault(remote_dir, FakeDav()),
            state_dir=os.path.join(self.tmp.name, "state"),
            pairs_file=self.pairs_file,
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_pairs_persisted(self):
        pairs = [SyncPair.new("/local/a", "remoteA"), SyncPair.new("/local/b", "remoteB")]
        self.manager.save_pairs(pairs)
        loaded = self.manager.load_pairs()
        self.assertEqual([(p.local_dir, p.remote_dir) for p in loaded],
                         [("/local/a", "remoteA"), ("/local/b", "remoteB")])

    def test_sync_all_runs_each_pair_in_its_remote_dir(self):
        dir_a = os.path.join(self.tmp.name, "a")
        dir_b = os.path.join(self.tmp.name, "b")
        os.makedirs(dir_a)
        os.makedirs(dir_b)
        with open(os.path.join(dir_a, "a.txt"), "wb") as fh:
            fh.write(b"A")
        with open(os.path.join(dir_b, "b.txt"), "wb") as fh:
            fh.write(b"B")
        self.manager.save_pairs([SyncPair.new(dir_a, "cloudA"),
                                 SyncPair.new(dir_b, "cloudB")])
        reports = self.manager.sync_all()
        self.assertEqual(set(reports), {p.id for p in self.manager.load_pairs()})
        self.assertEqual(self.davs["cloudA"].files, {"a.txt": b"A"})
        self.assertEqual(self.davs["cloudB"].files, {"b.txt": b"B"})
        # second run: no changes
        reports = self.manager.sync_all()
        self.assertFalse(any(r.has_changes() for r in reports.values()))


if __name__ == "__main__":
    unittest.main()
