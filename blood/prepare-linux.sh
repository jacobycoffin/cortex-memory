#!/bin/sh
# Minimal Linux hosts can have the SQLite runtime but no linker symlink.
set -eu
cd "$(dirname "$0")"
mkdir -p .native-lib
if [ ! -e .native-lib/libsqlite3.so ]; then
    lib=$(ldconfig -p | awk '/libsqlite3.so.0 / {print $NF;exit}')
    test -f "$lib" || { printf '%s\n' 'Install SQLite 3 with FTS5.' >&2; exit 1; }
    ln -s "$lib" .native-lib/libsqlite3.so
fi
