#!/bin/bash
# Native Intel build; no external packages or runtime.
set -euo pipefail
cd "$(dirname "$0")"
[[ "$(uname -s)" == Darwin ]] || { echo "macOS and Apple's Command Line Tools are required."; exit 1; }
output="${1:-$PWD/dist}"
mkdir -p "$output"
output="$(cd "$output" && pwd)"
app="$output/CloudBoost.app"
[[ ! -e "$app" ]] || { echo "Build destination already exists: $app"; exit 1; }
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
cp Sources/Info.plist "$app/Contents/Info.plist"
cp Sources/sync-guard.sh "$app/Contents/Resources/"
/usr/bin/xcrun --sdk macosx swiftc -swift-version 5 -O -target x86_64-apple-macos11.0 \
  -framework AppKit -framework CoreWLAN Sources/CloudBoost.swift -o "$app/Contents/MacOS/CloudBoost"
"$app/Contents/MacOS/CloudBoost" --self-test
/usr/bin/codesign --force --sign - "$app"
/usr/bin/codesign --verify --strict "$app"
echo "Built: $app"
