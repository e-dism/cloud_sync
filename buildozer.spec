# Android build configuration for the cloud_sync app.
# Build with: buildozer android debug deploy run

[app]
title = cloud_sync
package.name = cloud_sync
package.domain = org.example
source.dir = .
source.include_exts = py,png,jpg,kv,atlas
version = 0.1
# requests pinned to 2.25.1: newer requests pulls charset-normalizer, whose
# cp314 android wheel is rejected by pip during the p4a build
requirements = python3,kivy,requests==2.25.1
orientation = portrait
fullscreen = 0
android.api = 33
android.minapi = 24
android.sdk = 33
android.ndk = 25b
android.archs = arm64-v8a
android.accept_sdk_license = True
# SDK components are preinstalled by the CI workflow (stable build-tools);
# skip buildozer's own sdkmanager update which may pick an unavailable rc version
android.skip_update = True

[buildozer]
log_level = 2
warn_on_root = 1

[android]
permissions = INTERNET,READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE
