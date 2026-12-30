#!/bin/bash
# Builds the new editor into build/editor/Sermon Studio.app.
#
#   ./build-app.sh                 A development copy. The worker runs on this Mac's own Python.
#   ./build-app.sh "Some.app"      The same editor around the frozen worker and tools of an
#                                  edition made by build-av.sh, ready for another Mac.
set -euo pipefail
cd "$(dirname "$0")"
umask 022
if [[ $# -gt 1 || ( $# == 1 && ! -x "$1/Contents/Resources/Worker/Worker" ) ]]; then
  echo "Usage: ./build-app.sh [an app made by build-av.sh]" >&2
  exit 1
fi
./build.sh
app="$PWD/build/editor/Sermon Studio.app"
rm -rf "$app"
mkdir -p "$app/Contents/MacOS"
cp -cR "${1:-$PWD/build/Sermon Studio Development.app}/Contents/Resources" "$app/Contents/Resources"
blood=$(find "$PWD/build/compiler" -name blood -type f | head -1)
(cd app && MACOSX_DEPLOYMENT_TARGET=15.0 "$blood" build studio.main --release -o "$app/Contents/MacOS/Studio")
cat > "$app/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>CFBundleName</key><string>Sermon Studio</string>
<key>CFBundleIdentifier</key><string>app.sermonstudio.editor</string>
<key>CFBundleExecutable</key><string>Studio</string>
<key>CFBundleIconFile</key><string>Studio</string>
<key>CFBundleIconName</key><string>Studio</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleVersion</key><string>1</string>
<key>CFBundleShortVersionString</key><string>2.0</string>
<key>LSMinimumSystemVersion</key><string>15.0</string>
<key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
codesign --force --deep --sign - "$app"
codesign --verify --deep --strict "$app"
echo "$app"
