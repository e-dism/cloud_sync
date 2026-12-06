"""Desktop CLI to test the sync engine against a real Nextcloud instance.

Usage:
    python3 cli.py --server https://cloud.example.com --user USER \
        --password APP_PASSWORD \
        --pair ./local_folder:remote_folder [--pair ./other:other_remote]
"""

import argparse
import os

from sync import WebDavClient, SyncManager


def main():
    parser = argparse.ArgumentParser(description="Two-way sync with Nextcloud")
    parser.add_argument("--server", required=True)
    parser.add_argument("--user", required=True)
    parser.add_argument("--password", required=True, help="Nextcloud app password")
    parser.add_argument("--pair", action="append", required=True,
                        metavar="LOCAL_DIR:REMOTE_DIR",
                        help="sync pair; repeat for multiple folders")
    parser.add_argument("--state-dir", default="cloud_sync_state")
    args = parser.parse_args()

    from sync.manager import SyncPair
    pairs = []
    for spec in args.pair:
        local, _, remote = spec.partition(":")
        if not local or not remote:
            parser.error(f"invalid --pair {spec!r}, expected LOCAL_DIR:REMOTE_DIR")
        pairs.append(SyncPair.new(os.path.abspath(local), remote.strip("/")))

    manager = SyncManager(
        dav_factory=lambda remote_dir: WebDavClient(
            args.server, args.user, args.password, remote_dir),
        state_dir=args.state_dir,
        pairs_file=os.path.join(args.state_dir, "pairs.json"),
    )
    manager.save_pairs(pairs)
    for pair, report in ((p, r) for p, r in
                         zip(pairs, (manager.sync_pair(p) for p in pairs))):
        print(f"[{pair.local_dir} <-> {pair.remote_dir}] "
              f"uploaded={len(report.uploaded)} downloaded={len(report.downloaded)} "
              f"deleted_remote={len(report.deleted_remote)} "
              f"deleted_local={len(report.deleted_local)} conflicts={len(report.conflicts)}")
        for p in report.conflicts:
            print(f"  conflict (both versions kept): {p}")


if __name__ == "__main__":
    main()
