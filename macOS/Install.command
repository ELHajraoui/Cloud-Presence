#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
here="$PWD"
echo "Cloud Presence — v3.3.5 engine — IPC worker v2 + GeForce NOW launch v3 + detector v3.1"
if [[ "$(uname -s)" != Darwin ]]; then echo "This installer is for macOS."; exit 1; fi
if [[ "$(uname -m)" != x86_64 && "$(uname -m)" != arm64 ]]; then echo "Unsupported Mac architecture."; exit 1; fi
if pgrep -x CloudPresence >/dev/null 2>&1 || pgrep -x CloudPresenceOriginal >/dev/null 2>&1; then
  echo "Quit Cloud Presence from the menu bar, then reopen this installer."
  read -r -p "Press Return to close." || true
  exit 1
fi
python=""
for candidate in python3.12 /Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12 /usr/local/bin/python3.12 /opt/homebrew/bin/python3.12; do
  if command -v "$candidate" >/dev/null 2>&1; then python="$(command -v "$candidate")"; break; fi
done
if [[ -z "$python" ]]; then
  echo "Python 3.12 is needed only to build the app. Install it from python.org and retry."
  read -r -p "Press Return to close." || true
  exit 1
fi
if ! xcode-select -p >/dev/null 2>&1; then
  xcode-select --install || true
  echo "Finish installing Apple Command Line Tools, then run this installer again."
  exit 1
fi
build="$(mktemp -d)"
trap 'rm -rf "$build"' EXIT
# Download the exact release used by the original working source installation.
echo "Downloading the original v3.3.5 source..."
git clone --depth 1 --branch v3.3.5 https://github.com/KarmaDevz/GeForce-NOW-Rich-Presence.git "$build/source"
cd "$build/source"
"$python" "$here/patch_upstream.py" "$PWD"
cp "$here/cloud_launcher.py" cloud_launcher.py
cp "$here/game_resolver.py" game_resolver.py
cp "$here/cloud_session.py" cloud_session.py
cp "$here/cloud_rpc.py" cloud_rpc.py
cp "$here/gfn_isolation.py" gfn_isolation.py
"$python" -m venv "$build/venv"
py="$build/venv/bin/python"
"$py" -m pip install --upgrade pip
"$py" -m pip install -r requirements.txt 'pypresence==4.6.2' 'pyinstaller>=6.11,<7'
# Build on this Mac, for this Mac's architecture. Frozen executable embeds Python.
"$py" -m PyInstaller --noconfirm --clean --windowed --onedir \
  --name CloudPresenceOriginal --osx-bundle-identifier com.cloudpresence.original \
  --target-architecture "$(uname -m)" --paths "$PWD" \
  --add-data "config:config" --add-data "lang:lang" \
  --add-data "assets:assets" cloud_launcher.py
app="$PWD/dist/CloudPresenceOriginal.app"
test -x "$app/Contents/MacOS/CloudPresenceOriginal"
plist="$app/Contents/Info.plist"
/usr/libexec/PlistBuddy -c 'Set :CFBundleName Cloud Presence' "$plist" || /usr/libexec/PlistBuddy -c 'Add :CFBundleName string Cloud Presence' "$plist"
/usr/libexec/PlistBuddy -c 'Add :CFBundleDisplayName string Cloud Presence' "$plist" || /usr/libexec/PlistBuddy -c 'Set :CFBundleDisplayName Cloud Presence' "$plist"
/usr/libexec/PlistBuddy -c 'Add :LSUIElement bool true' "$plist" || /usr/libexec/PlistBuddy -c 'Set :LSUIElement true' "$plist"
/usr/libexec/PlistBuddy -c 'Add :NSAppleEventsUsageDescription string Read the GeForce NOW window title to detect your current game.' "$plist" || true
# Retain the microphone usage declaration for legacy launch compatibility.
/usr/libexec/PlistBuddy -c 'Add :NSMicrophoneUsageDescription string GeForce NOW may request your microphone for in-game voice chat when launched through Cloud Presence. Cloud Presence does not record audio.' "$plist" || /usr/libexec/PlistBuddy -c 'Set :NSMicrophoneUsageDescription GeForce NOW may request your microphone for in-game voice chat when launched through Cloud Presence. Cloud Presence does not record audio.' "$plist"
codesign --force --sign - "$app"
codesign --verify --deep --strict "$app"
mkdir -p "$HOME/Applications"
destination="$HOME/Applications/Cloud Presence.app"
if [[ -e "$destination" ]]; then
  id=$(/usr/libexec/PlistBuddy -c 'Print CFBundleIdentifier' "$destination/Contents/Info.plist" 2>/dev/null || true)
  if [[ "$id" != com.cloudpresence.mac && "$id" != com.cloudpresence.original ]]; then
    echo "An unrelated app already exists at $destination. Not replacing it."
    exit 1
  fi
  backups="$HOME/Library/Application Support/Cloud Presence/Backups"
  mkdir -p "$backups"
  backup="$backups/Cloud Presence-$(date +%Y%m%d-%H%M%S).app"
  mv "$destination" "$backup"
  if ! ditto "$app" "$destination" || ! codesign --verify --deep --strict "$destination"; then
    echo "Installation failed; restoring previous version."
    [[ ! -e "$destination" ]] || mv "$destination" "$backups/Incomplete-$(date +%s).app"
    mv "$backup" "$destination"
    exit 1
  fi
else
  ditto "$app" "$destination"
fi
echo "Installed successfully. Open Cloud Presence from Applications; no Terminal or Python launch needed."
open -R "$destination"
open "$destination"
read -r -p "Press Return to close." || true
