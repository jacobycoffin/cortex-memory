#!/usr/bin/env bash
# Build only pinned, read-only comparison tools. Never install a binary.
set -euo pipefail
umask 077
: "${CORTEX_SRC:?pinned checkout}"
pin=d084c8c95cda32f751a461fd72f43150e3ccfbcd
[[ $(git -C "$CORTEX_SRC" rev-parse HEAD) == "$pin" ]]
[[ -d .blood && ! -L .blood && -f package.blood ]]
export TMPDIR="$PWD/.blood"
scratch=$(mktemp -d "$TMPDIR/rust-oracle.XXXXXXXX")
trap 'rm -rf -- "$scratch"' EXIT
cache=${CARGO_HOME:-$HOME/.cargo}/registry
mkdir "$scratch/cargo"
cp -R "$cache" "$scratch/cargo/"
export CARGO_HOME="$scratch/cargo" CARGO_TARGET_DIR="$PWD/.blood/rust-target"
git -C "$CORTEX_SRC" archive "$pin" rust | tar -x -C "$scratch"
cargo build --locked --offline --manifest-path "$scratch/rust/Cargo.toml" -p cortex-cli -p cortex-view -p cortex-http -p cortex
# Publish provenance only after all four binaries have been linked.
(
    cd "$CARGO_TARGET_DIR/debug"
    sha256sum cortex-cli cortex-view cortex-http cortex-rs
) | tee "$scratch/digests"
printf '%s\n' "$pin" > "$scratch/source"
mv "$scratch/digests" "$CARGO_TARGET_DIR/digests"
mv "$scratch/source" "$CARGO_TARGET_DIR/source"
