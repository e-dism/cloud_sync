import json
import os
import uuid
from dataclasses import dataclass, asdict

from .engine import SyncEngine
from .state import StateStore


@dataclass
class SyncPair:
    """One sync pair: a local folder synced with a remote Nextcloud folder."""
    id: str
    local_dir: str
    remote_dir: str

    @staticmethod
    def new(local_dir, remote_dir):
        return SyncPair(id=uuid.uuid4().hex[:8], local_dir=local_dir,
                        remote_dir=remote_dir)


class SyncManager:
    """Runs two-way sync for all configured local/remote folder pairs."""

    def __init__(self, dav_factory, state_dir, pairs_file):
        """dav_factory: callable(remote_dir) -> WebDavClient"""
        self.dav_factory = dav_factory
        self.state_dir = state_dir
        self.pairs_file = pairs_file
        os.makedirs(state_dir, exist_ok=True)

    def load_pairs(self):
        if not os.path.exists(self.pairs_file):
            return []
        with open(self.pairs_file) as fh:
            return [SyncPair(**p) for p in json.load(fh)]

    def save_pairs(self, pairs):
        with open(self.pairs_file, "w") as fh:
            json.dump([asdict(p) for p in pairs], fh, indent=2)

    def sync_pair(self, pair):
        os.makedirs(pair.local_dir, exist_ok=True)
        state = StateStore(os.path.join(self.state_dir, f"{pair.id}.db"))
        try:
            dav = self.dav_factory(pair.remote_dir)
            return SyncEngine(dav, state, pair.local_dir).sync()
        finally:
            state.close()

    def sync_all(self):
        """Sync every pair; returns {pair_id: SyncReport}."""
        return {p.id: self.sync_pair(p) for p in self.load_pairs()}
