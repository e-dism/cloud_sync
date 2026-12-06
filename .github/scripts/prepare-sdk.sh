#!/bin/bash
# Preinstalls Android SDK components into the buildozer cache dir with a
# stable build-tools version (the latest listed one may be an unavailable rc).
set -euo pipefail

SDK=/home/user/.buildozer/android/platform/android-sdk
mkdir -p "$SDK"

if [ ! -x "$SDK/tools/bin/sdkmanager" ]; then
  python3 -c 'import urllib.request; urllib.request.urlretrieve("https://dl.google.com/android/repository/commandlinetools-linux-6514223_latest.zip", "'"$SDK"'/cmdtools.zip")'
  unzip -q "$SDK/cmdtools.zip" -d "$SDK"
  if [ -d "$SDK/cmdline-tools" ] && [ ! -d "$SDK/tools" ]; then
    mkdir -p "$SDK/.reloc"
    mv "$SDK/cmdline-tools" "$SDK/.reloc/latest"
    mv "$SDK/.reloc" "$SDK/cmdline-tools"
    ln -sfn "$SDK/cmdline-tools/latest" "$SDK/tools"
  fi
fi

SM="$SDK/tools/bin/sdkmanager"
yes | "$SM" --sdk_root="$SDK" --licenses || true
"$SM" --sdk_root="$SDK" "platform-tools" "platforms;android-33" "build-tools;36.0.0"
