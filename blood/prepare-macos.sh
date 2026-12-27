#!/bin/sh
# Use the same SQLite amalgamation as the Rust oracle. Apple's SQLite and
# newer releases differ on ranking queries and nested JSON in the parity suite.
set -eu
cd "$(dirname "$0")"
src=${SQLITE_AMALGAMATION:-}
if [ -z "$src" ]; then
    for file in "${CARGO_HOME:-$HOME/.cargo}"/registry/src/*/libsqlite3-sys-0.30.1/sqlite3/sqlite3.c; do
        if [ -f "$file" ]; then src=$file; break; fi
    done
fi
if [ ! -f "$src" ]; then
    echo 'Run cargo fetch --locked --manifest-path ../rust/Cargo.toml or set SQLITE_AMALGAMATION.' >&2
    exit 1
fi
expected=c01235302fe80da901fb70c7622c39147e29d9f29b7f6eb746b23517f320c90d
actual=$(shasum -a 256 < "$src")
[ "${actual%% *}" = "$expected" ] || { echo 'Unexpected SQLite source digest' >&2; exit 1; }
mkdir -p .native-lib
[ ! -e .native-lib/libsqlite3.dylib ] || { echo 'Conflicting local SQLite dylib' >&2; exit 1; }
work=$(mktemp -d .native-lib/build.XXXXXXXX)
trap 'rm -rf "$work"' EXIT
clang -O1 -mmacosx-version-min=15.0 -DSQLITE_ENABLE_FTS5 -DSQLITE_ENABLE_MATH_FUNCTIONS \
    -DSQLITE_ENABLE_DBSTAT_VTAB -DSQLITE_ENABLE_RTREE -DSQLITE_ENABLE_STAT4 -c "$src" -o "$work/sqlite.o"
ar rcs "$work/libsqlite3.a" "$work/sqlite.o"
mv "$work/libsqlite3.a" .native-lib/libsqlite3.a
