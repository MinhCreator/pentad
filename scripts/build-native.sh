#!/bin/sh
# Build optional Rust helpers into DIR. Without them the shell keeps its existing
# file search and Game Hub CSV reader. Packages use --require for both binaries.
set -eu

require=
if [ "${1-}" = --require ]; then require=1; shift; fi
[ "$#" -eq 1 ] || { printf '%s\n' 'Usage: scripts/build-native.sh [--require] DIR' >&2; exit 2; }
destination=$1
source_root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)/native

note() {
  printf '%s\n' "$1" >&2
  if [ -n "$require" ]; then exit 1; fi
}

if ! command -v cargo >/dev/null 2>&1; then
  note 'Rust (cargo) is not installed; using the file search and Game Hub fallbacks.'
  exit 0
fi
for helper in pentad-find pentad-frame-stats; do
  source_dir=$source_root/$helper
  if ! cargo build --release --locked --manifest-path "$source_dir/Cargo.toml"; then
    note "Could not build $helper; its fallback will be used."
    continue
  fi
  target=${CARGO_TARGET_DIR:-$source_dir/target}
  install -Dm755 "$target/release/$helper" "$destination/$helper"
  printf 'Built %s into %s\n' "$helper" "$destination"
done
