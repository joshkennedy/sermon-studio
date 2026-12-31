#!/bin/bash
# Installs Sermon Studio, or updates it.
#
#   curl -fsSL https://getsermonstudio.app/install.sh | bash
#
# It downloads the latest release from GitHub, checks it against the hash published with it and
# puts Sermon Studio in Applications. It changes no settings and never asks for a password.
# Recordings live elsewhere, in ~/Library/Application Support/Sermon Studio, and stay as they are.
set -euo pipefail

# Everything is in a function, so half a download of this file runs nothing.
main() {
  local from="${SERMON_STUDIO_FROM:-https://github.com/joshkennedy/sermon-studio/releases/latest/download}"
  local name="Sermon Studio.app" file="Sermon-Studio.zip" to="${SERMON_STUDIO_TO:-/Applications}"

  [[ "$(uname -s)" == Darwin ]] || stop "Sermon Studio runs on a Mac for now."
  # A Terminal opened with Rosetta calls every Mac an Intel one.
  [[ "$(sysctl -n hw.optional.arm64 2>/dev/null || true)" == 1 ]] || stop "Sermon Studio needs a Mac with Apple silicon (M1 or later)."
  [[ "$(sw_vers -productVersion | cut -d. -f1)" -ge 15 ]] || stop "Sermon Studio needs macOS 15 or later. Update in System Settings > General > Software Update."
  if [[ ! -w "$to" ]]; then to="$HOME/Applications"; mkdir -p "$to"; fi
  if pgrep -f "$to/$name/Contents/MacOS/" >/dev/null; then stop "Sermon Studio is open. Quit it, then run this again."; fi

  work="$(mktemp -d)"
  trap 'rm -rf "$work"' EXIT
  echo "Downloading Sermon Studio..."
  # Not --retry: the curl in macOS 27 then reports success for a download that failed.
  curl -fL --progress-bar "$from/$file" -o "$work/$file" || stop "The download did not finish. Check your connection and run this again."
  curl -fsSL "$from/$file.sha256" -o "$work/$file.sha256" || stop "The download could not be checked. Nothing was installed."
  (cd "$work" && shasum -a 256 -c "$file.sha256" >/dev/null 2>&1) || stop "The download is damaged. Nothing was installed. Run this again."

  ditto -x -k "$work/$file" "$work/new"
  codesign --verify --deep --strict "$work/new/$name" 2>/dev/null || stop "The app is damaged. Nothing was installed. Run this again."
  # The old copy stays until the new one is in place.
  if [[ -e "$to/$name" ]]; then mv "$to/$name" "$work/old"; fi
  if ! mv "$work/new/$name" "$to/$name"; then
    if [[ -e "$work/old" ]]; then mv "$work/old" "$to/$name"; fi
    stop "Sermon Studio could not be put in $to."
  fi
  echo "Done. Sermon Studio is in $to."
  open "$to/$name"
}

stop() {
  echo "$1" >&2
  exit 1
}

main
