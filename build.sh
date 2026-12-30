#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077
cache="$HOME/Library/Caches/Sermon Studio/blood"
sha=d057a989731a975d68da322a5cee546b72dff5a0553ae9a7df0bf3cdbe2bf028
mkdir -p build
if [[ ! -f "$cache/$sha.tar.gz" ]]; then
  mkdir -p "$cache"
  curl -fLsS "https://github.com/anomalyco/blood/releases/download/v0.0.26/blood-0.0.26-macos-arm64.tar.gz" -o "build/compiler.tar.gz"
  echo "$sha  build/compiler.tar.gz" | shasum -a 256 -c -
  mv build/compiler.tar.gz "$cache/$sha.tar.gz"
fi
echo "$sha  $cache/$sha.tar.gz" | shasum -a 256 -c -
mkdir -p build/compiler
tar -xzf "$cache/$sha.tar.gz" -C build/compiler
blood=$(find "$PWD/build/compiler" -name blood -type f | head -1)
app="$PWD/build/Sermon Studio Development.app"
resources="$app/Contents/Resources"
mkdir -p "$app/Contents/MacOS" "$resources"
(cd engine && "$blood" build sermon.detect --release --emit cdylib --emit-header ../build/studio.h -o "$resources/studio.dylib")
cp studio.py local_models.py processing.py server.py bridge.py podcast_media.py youtube.py castos.py weekly.py "$resources/"
swift Icon.swift
iconutil -c icns build/Studio.iconset -o "$resources/Studio.icns"
# The icon for macOS 26 and later. Only Xcode has the compiler for it.
if actool=$(xcrun --find actool 2>/dev/null); then
  rm -rf build/icon
  mkdir -p build/icon
  "$actool" build/Studio.icon --compile build/icon --app-icon Studio --platform macosx \
    --minimum-deployment-target 15.0 --output-partial-info-plist build/icon/Info.plist \
    --errors --output-format human-readable-text
  cp build/icon/Assets.car "$resources/"
else
  echo "Xcode is not installed, so macOS 26 and later will show the icon on a gray plate." >&2
fi
cat > "$app/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>CFBundleName</key><string>Sermon Studio</string>
<key>CFBundleIdentifier</key><string>app.sermonstudio.development</string>
<key>CFBundleExecutable</key><string>Studio</string>
<key>CFBundleIconFile</key><string>Studio</string>
<key>CFBundleIconName</key><string>Studio</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleVersion</key><string>1</string>
<key>CFBundleShortVersionString</key><string>1.0</string>
</dict></plist>
PLIST
swiftc -target arm64-apple-macos15.0 -import-objc-header build/studio.h -Xlinker -rpath -Xlinker @executable_path/../Resources "$resources/studio.dylib" -O main.swift Preferences.swift Workspace.swift Transport.swift Views.swift -o "$app/Contents/MacOS/Studio"
codesign --force --deep --sign - "$app"
codesign --verify --deep --strict "$app"
echo "$app"
