"""Desktop CLI to test the sync engine against a real Nextcloud instance.

Usage:
    python3 cli.py --server https://cloud.example.com --user USER \
        --password APP_PASSWORD --local ./local_folder [--remote-root DIR]
"""

import argparse
import os

from sync import WebDavClient, StateStore, SyncEngine


def main():
    parser = argparse.ArgumentParser(description="Two-way sync with Nextcloud")
    parser.add_argument("--server", required=True)
    parser.add_argument("--user", required=True)
    parser.add_argument("--password", required=True, help="Nextcloud app password")
    parser.add_argument("--local", required=True)
    parser.add_argument("--remote-root", default="")
    parser.add_argument("--state-db", default="cloud_sync_state.db")
    args = parser.parse_args()

    os.makedirs(args.local, exist_ok=True)
    state = StateStore(args.state_db)
    dav = WebDavClient(args.server, args.user, args.password, args.remote_root)
    report = SyncEngine(dav, state, args.local).sync()
    state.close()
    print(f"uploaded={len(report.uploaded)} downloaded={len(report.downloaded)} "
          f"deleted_remote={len(report.deleted_remote)} "
          f"deleted_local={len(report.deleted_local)} conflicts={len(report.conflicts)}")
    for p in report.conflicts:
        print(f"conflict (both versions kept): {p}")


if __name__ == "__main__":
    main()
