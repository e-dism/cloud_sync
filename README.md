# cloud_sync

Two-way sync between a local folder and Nextcloud, written in Python for Android (Kivy).

## How it works

- `sync/dav.py` – minimal WebDAV client for the Nextcloud endpoint
  `/remote.php/dav/files/<user>/` (PROPFIND / GET / PUT / DELETE / MKCOL),
  authenticated with a Nextcloud **app password**. Uses only the Python
  standard library (`urllib`), so no extra pip packages are needed on Android.
- `sync/state.py` – SQLite database tracking the last synced state
  (size, mtime, etag) of every path.
- `sync/engine.py` – the two-way sync engine. Each run compares the local
  folder, the stored state and the remote listing, then:
  - uploads new/modified local files,
  - downloads new/modified remote files,
  - propagates deletions in both directions (remote delete → local delete,
    local delete → remote delete),
  - resolves conflicts "newest wins": the version with the newer
    modification time is transferred (only on equal timestamps both
    versions are kept as `<name>.conflict-<timestamp>`),
  - records for every file whether the newest version came from the
    device or from the cloud (`origin` in the state DB).
- `sync/manager.py` – manages multiple sync pairs (local folder ↔ remote
  Nextcloud folder), persisted as JSON; each pair has its own state DB.

## Usage on Android

Build with [buildozer](https://buildozer.readthedocs.io/):

```sh
pip install -r requirements.txt buildozer
buildozer android debug deploy run
```

Enter server URL, username and a Nextcloud app password
(Settings → Security → App passwords). With "Sync-Paar hinzufügen" you
browse the device storage to pick a local folder, then browse the Nextcloud
folders to pick the matching remote folder. "Alle synchronisieren" syncs
all pairs.

## Usage on desktop (testing)

```sh
python3 cli.py --server https://cloud.example.com --user USER \
    --password APP_PASSWORD \
    --pair ./local_folder:remote_folder [--pair ./other:other_remote]
```

## Tests

```sh
python3 -m unittest discover -s tests
```

## APK build pipeline

The GitHub Actions workflow `.github/workflows/build-apk.yml` builds a ready-to-install debug APK with buildozer (official `kivy/buildozer` Docker image) and uploads it as the artifact `cloud_sync-debug-apk`. It runs on pushes to `main`, on tags `v*`, and manually via "Run workflow". The Android SDK/NDK and gradle caches are persisted between runs. Download the APK from the workflow run's "Artifacts" section.
