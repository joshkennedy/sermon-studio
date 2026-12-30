#!/bin/bash
# Package the AV edition. --small defers model weights until first use.
set -euo pipefail
cd "$(dirname "$0")"
umask 022
export MACOSX_DEPLOYMENT_TARGET=15.0
base="$PWD/build/Sermon Studio Development.app/Contents"
cache="$PWD/build/av-cache"
dist="$PWD/build/av"
image="Sermon Studio - Offline"
guide="Install and use.txt"
if [[ "${1:-}" == --small ]]; then
  dist="$PWD/build/av-small"
  image="Sermon Studio 1.6"
  guide="Install small edition.txt"
elif [[ $# != 0 ]]; then
  echo "Usage: ./build-av.sh [--small]" >&2
  exit 1
fi
app="$dist/volume/Sermon Studio.app"
contents="$app/Contents"
res="$contents/Resources"
models="$res/Models"
licenses="$res/Notices"
mkdir -p "$cache" "$dist"
./build.sh
fetch() {
  local target="$cache/$1" hash="$2" url="$3"
  if [[ ! -f "$target" ]]; then
    curl --retry 3 -fsSL "$url" -o "$target.part"
    echo "$hash  $target.part" | shasum -a 256 -c -
    mv "$target.part" "$target"
  fi
  echo "$hash  $target" | shasum -a 256 -c -
}
fetch llama.tgz afdf9806887c8e31eddba9485df6f09dda7e7942304f0575cd0397a9de7675bc \
  https://github.com/ggml-org/llama.cpp/releases/download/b13804/llama-b13804-bin-macos-arm64.tar.gz
mkdir -p "$dist/deps"
if [[ "${1:-}" != --small ]]; then
  mkdir -p "$cache/models"
  fetch asr.tar.bz2 17f945007b52ccd8b7200ffc7c5652e9e8e961dfdf479cefcabd06cf5703630b \
    https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-nemo-parakeet_tdt_ctc_110m-en-36000-int8.tar.bz2
  fetch models/notes.gguf 3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597 \
    https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/resolve/a06e946bb6b655725eafa393f4a9745d460374c9/Qwen3-4B-Instruct-2507-Q4_K_M.gguf
  tar -xjf "$cache/asr.tar.bz2" -C "$dist/deps"
fi
tar -xzf "$cache/llama.tgz" -C "$dist/deps"
py="$cache/avtest/bin/python"
[[ -x "$py" ]] || uv venv --python 3.12 --relocatable "$cache/avtest"
uv pip install --python "$py" 'sherpa-onnx==2.0.4' 'sherpa-onnx-core==2.0.4' 'numpy==2.6.0' 'pyinstaller==6.22.3' 'imageio-ffmpeg==0.8.2'
site="$cache/avtest/lib/python3.12/site-packages"
if [[ -d "$dist/volume" ]]; then
  rm -rf "$dist/volume"
fi
mkdir -p "$models" "$licenses" "$contents/MacOS"
"$py" -m PyInstaller --noconfirm --onedir --log-level WARN --name Worker \
  --exclude-module weekly --collect-binaries sherpa_onnx --paths "$base/Resources" \
  --distpath "$res" --workpath "$dist/py" --specpath "$dist" "$PWD/server.py"
cp "$base/Resources"/{Studio.icns,studio.dylib} "$res/"
if [[ -f "$base/Resources/Assets.car" ]]; then cp "$base/Resources/Assets.car" "$res/"; fi
if [[ "${1:-}" != --small ]]; then
  cp "$dist"/deps/sherpa-onnx-nemo-*/{model.int8.onnx,tokens.txt} "$models/"
  cp -c "$cache/models/notes.gguf" "$models/notes.gguf"
fi
cp "$site"/imageio_ffmpeg/binaries/ffmpeg-macos-aarch64-* "$models/ffmpeg"
fetch yt-dlp 1f5896e8d8f6a29c97ce1b9831923284cbe852d086a52b9d7286065e5bbed619 \
  https://github.com/yt-dlp/yt-dlp/releases/download/2026.12.12/yt-dlp_macos
fetch deno.zip ca251cc3a3e5372d6e3e45fe897f618b85b810996d23397d5c07c2581e7d0b85 \
  https://github.com/denoland/deno/releases/download/v2.9.10/deno-aarch64-apple-darwin.zip
cp "$cache/yt-dlp" "$models/yt-dlp"
unzip -p "$cache/deno.zip" deno > "$models/deno"
chmod +x "$models/yt-dlp" "$models/deno"
llama="$dist/deps/llama-b13804"
cp "$llama"/{llama-completion,libllama-completion-impl.dylib} "$models/"
cp -L "$llama"/{libggml*,libllama,libllama-common}.1.dylib "$models/"
cp "$llama/LICENSE" "$licenses/llama.cpp.txt"
cp "$site"/sherpa_onnx-*.dist-info/licenses/LICENSE "$licenses/Sherpa-ONNX.txt"
cp "$site"/imageio_ffmpeg-*.dist-info/licenses/LICENSE "$licenses/imageio-ffmpeg.txt"
cp -R "$site"/numpy-*.dist-info/licenses "$licenses/Numpy"
cp "$("$py" -c 'import sys;print(sys.base_prefix)')/lib/python3.12/LICENSE.txt" "$licenses/Python.txt"
cp build/compiler/{LICENSE,UNICODE-LICENSE.txt,THIRD-PARTY-NOTICES.md} "$licenses/"
cp AV-NOTICES.txt "$licenses/Notices.txt"
cp LICENSE "$licenses/Sermon Studio.txt"
if find "$res" -type f \( -iname '*.wav' -o -iname '*.mp3' -o -iname '*.m4a' -o -name 'state.json' -o -name 'selection.txt' \) | grep -q .; then
  echo "Unexpected audio or local settings in the app bundle." >&2
  exit 1
fi
for pair in \
  "Deno:https://raw.githubusercontent.com/denoland/deno/v2.9.10/LICENSE.md" \
  "yt-dlp:https://raw.githubusercontent.com/yt-dlp/yt-dlp/2026.12.12/LICENSE" \
  "Qwen:https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507/raw/main/LICENSE" \
  "ONNXRuntime:https://raw.githubusercontent.com/microsoft/onnxruntime/main/LICENSE" \
  "FFmpeg:https://raw.githubusercontent.com/FFmpeg/FFmpeg/n9.0/COPYING.GPLv3" \
  "FFmpeg-v2:https://raw.githubusercontent.com/FFmpeg/FFmpeg/n9.0/COPYING.GPLv2"; do
  name="${pair%%:*}"
  [[ -s "$cache/$name.txt" ]] || curl --retry 2 -fsSL "${pair#*:}" -o "$cache/$name.txt"
  cp "$cache/$name.txt" "$licenses/"
done
"$models/ffmpeg" -version > "$licenses/FFmpeg-build.txt" 2>&1
cp "$base/Info.plist" "$contents/"
plist="$contents/Info.plist"
/usr/libexec/PlistBuddy -c 'Set :CFBundleName Sermon Studio' -c 'Set :CFBundleIdentifier app.sermonstudio.mac' \
  -c 'Set :CFBundleVersion 8' -c 'Set :CFBundleShortVersionString 1.6' \
  -c 'Add :LSMinimumSystemVersion string 15.0' "$plist"
swiftc -target arm64-apple-macos15.0 -D PACKAGED -import-objc-header build/studio.h -Xlinker -rpath -Xlinker @executable_path/../Resources "$res/studio.dylib" -O main.swift Preferences.swift Workspace.swift Transport.swift Views.swift -o "$contents/MacOS/Studio"
chmod -R u+rwX,go+rX "$app"
codesign --force --deep --sign - "$app"
codesign --verify --deep --strict "$app"
"$models/yt-dlp" --ignore-config --version
"$models/deno" --version
ln -s /Applications "$dist/volume/Applications"
cp "$guide" "$dist/volume/Install and use.txt"
hdiutil create -quiet -ov -fs HFS+ -format ULFO -volname "$image" \
  -srcfolder "$dist/volume" "$dist/$image.dmg"
hdiutil verify -quiet "$dist/$image.dmg"
echo "$dist/$image.dmg"
