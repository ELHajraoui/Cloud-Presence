#!/bin/bash
set -euo pipefail
app="$HOME/Applications/Cloud Presence.app"
plist="$app/Contents/Info.plist"
if [[ "$(uname -s)" != Darwin || ! -f "$plist" ]]; then
  echo "Cloud Presence was not found in your user Applications folder."
  exit 1
fi
if [[ "$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$plist")" != "com.cloudpresence.original" ]]; then
  echo "Not the expected Cloud Presence app. No changes made."
  exit 1
fi
if pgrep -x CloudPresenceOriginal >/dev/null 2>&1; then
  echo "Quit Cloud Presence from its menu first, then run this repair again. Leave Discord open."
  exit 1
fi
# Preserve an exact backup (including the existing signature) outside the app.
backup_dir="$HOME/Library/Application Support/Cloud Presence/Backups"
mkdir -p "$backup_dir"
backup="$backup_dir/Cloud Presence-before-microphone-repair-$(date +%Y%m%d-%H%M%S).app"
ditto "$app" "$backup"
description='GeForce NOW may request your microphone for in-game voice chat when launched through Cloud Presence. Cloud Presence does not record audio.'
if ! { /usr/libexec/PlistBuddy -c "Set :NSMicrophoneUsageDescription $description" "$plist" 2>/dev/null ||
       /usr/libexec/PlistBuddy -c "Add :NSMicrophoneUsageDescription string $description" "$plist"; } ||
   ! /usr/bin/codesign --force --sign - "$app" ||
   ! /usr/bin/codesign --verify --deep --strict "$app"; then
  echo "Repair failed. Restoring the original app."
  mv "$app" "$backup_dir/Failed-microphone-repair-$(date +%s).app"
  ditto "$backup" "$app"
  exit 1
fi
echo "Microphone usage declaration added. macOS will still control microphone permission."
open "$app"
