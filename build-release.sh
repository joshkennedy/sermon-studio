#!/bin/bash
# Makes the two files of a GitHub release in build/release/: the app in a zip, and its hash.
set -euo pipefail
cd "$(dirname "$0")"
out="$PWD/build/release"
./build-av.sh --small
./build-app.sh "build/av-small/volume/Sermon Studio.app"
rm -rf "$out"
mkdir -p "$out"
ditto -c -k --sequesterRsrc --keepParent "build/editor/Sermon Studio.app" "$out/Sermon-Studio.zip"
(cd "$out" && shasum -a 256 Sermon-Studio.zip > Sermon-Studio.zip.sha256)
version=$(/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' "build/editor/Sermon Studio.app/Contents/Info.plist")
echo "Ready. To publish it:"
echo "  gh release create v$version \"$out/Sermon-Studio.zip\" \"$out/Sermon-Studio.zip.sha256\" --title \"Sermon Studio $version\""
