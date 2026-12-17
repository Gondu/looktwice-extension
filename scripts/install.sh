#!/bin/sh
# LookTwice installer.
#
# Chrome doesn't check the files of an extension you load yourself, so
# LookTwice is never loaded from the folder where its code is edited.
# This script copies the extension to its own folder, records a checksum
# of every file, and locks the folder so it can't be changed by accident.
#
#   sh scripts/install.sh            install or update
#   sh scripts/install.sh verify     check that no installed file changed
#   sh scripts/install.sh uninstall  remove the installed copy
set -eu

repo_dir=$(cd "$(dirname "$0")/.." && pwd)
src="$repo_dir/extension"
os=$(uname -s)
if [ "$os" = Darwin ]; then
  base="$HOME/Library/Application Support/LookTwice"
else
  base="${XDG_DATA_HOME:-$HOME/.local/share}/looktwice"
fi
target="$base/extension"
sums="$base/checksums.txt"

die() { printf 'LookTwice: %s\n' "$1" >&2; exit 1; }

unlock() {
  [ -e "$1" ] || return 0
  if [ "$os" = Darwin ]; then chflags -R nouchg "$1"; fi
  chmod -R u+w "$1"
}

lock() {
  chmod -R a-w "$1"
  if [ "$os" = Darwin ]; then chflags -R uchg "$1"; fi
}

checksums() {
  (cd "$1" && find . -type f -print | LC_ALL=C sort | while IFS= read -r f; do shasum -a 256 "$f"; done)
}

install() {
  [ -f "$src/manifest.json" ] || die "can't find $src/manifest.json"
  if [ -n "$(find "$src" -type l -print)" ]; then die "the extension folder contains links; refusing to install"; fi
  commit=$(git -C "$repo_dir" rev-parse --short HEAD 2>/dev/null || echo unknown)
  if [ -n "$(git -C "$repo_dir" status --porcelain -- extension 2>/dev/null)" ]; then
    printf 'Warning: extension/ has changes that are not committed. Installing them anyway.\n' >&2
    commit="$commit+changes"
  fi
  version=$(sed -n 's/.*"version": *"\([0-9.]*\)".*/\1/p' "$src/manifest.json" | head -n 1)

  mkdir -p "$base"
  staging="$base/.staging"
  unlock "$staging"; rm -rf "$staging"
  cp -R "$src" "$staging"
  unlock "$target"; unlock "$target.old"; rm -rf "$target.old"
  if [ -e "$target" ]; then mv "$target" "$target.old"; fi
  mv "$staging" "$target"
  unlock "$target.old"; rm -rf "$target.old"

  unlock "$sums"
  checksums "$target" > "$sums"
  printf 'version %s\ncommit %s\ninstalled %s\n' "$version" "$commit" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$base/installed.txt"
  lock "$target"
  chmod a-w "$sums"

  printf '\nLookTwice %s (commit %s) is installed in:\n  %s\n\n' "$version" "$commit" "$target"
  printf 'First install:\n'
  printf '  1. Open chrome://extensions in Chrome and turn on "Developer mode" (top right).\n'
  printf '  2. Click "Load unpacked". Press Cmd+Shift+G, paste the folder path above, press Return, then click Select.\n'
  printf 'After an update:\n'
  printf '  Open chrome://extensions and click the reload arrow on LookTwice.\n'
  if [ "$os" = Darwin ] && [ -t 1 ] && command -v pbcopy >/dev/null 2>&1; then
    printf '%s' "$target" | pbcopy
    printf '\n(The folder path is copied to your clipboard.)\n'
  fi
}

verify() {
  [ -f "$sums" ] || die "LookTwice isn't installed"
  if checksums "$target" | cmp -s - "$sums"; then
    printf 'OK: every installed file matches what was installed.\n'
  else
    printf 'CHANGED: installed files differ from what was installed:\n'
    checksums "$target" | diff "$sums" - || true
    exit 2
  fi
}

uninstall() {
  unlock "$base"
  rm -rf "$base"
  printf 'Removed %s\nAlso remove LookTwice from chrome://extensions.\n' "$base"
}

case "${1:-install}" in
  install) install ;;
  verify) verify ;;
  uninstall) uninstall ;;
  *) die "unknown command: $1 (use install, verify or uninstall)" ;;
esac
