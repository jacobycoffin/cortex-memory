#!/bin/sh
# Disposable roots only. Never register units, remove data, or locate a profile.
set -eu
umask 077
fail() { printf '%s\n' "$1" >&2; exit 1; }
case "${1:-}" in
  detect)
    # Explicit override, running Claude/Hermes, installed Claude/Hermes.
    [ "$#" = 6 ] || exit 2
    case "$3$4$5$6" in [01][01][01][01]) ;; *) exit 2;; esac
    case "$2" in
      claude|claude-code) choice=claude;; hermes) choice=hermes;;
      '') case "$3$4$5$6" in 1???) choice=claude;; 01??) choice=hermes;;
        0010) choice=claude;; 0001) choice=hermes;; *) fail 'no unique installer target';; esac;;
      *) fail 'invalid installer target';;
    esac
    printf '%s\n' "$choice";;
  detach)
    [ "$#" = 2 ] || exit 2
    root=$2
    here=$(CDPATH= cd -P -- "$(dirname -- "$0")" && pwd -P)
    sh "$here/deploy_check.sh" "$root" >/dev/null
    [ "$(stat -c '%a' "$root" 2>/dev/null || stat -f '%Lp' "$root")" = 700 ] || fail 'root must be private'
    [ "$(stat -c '%h' "$root/.cortex-test-root" 2>/dev/null || stat -f '%l' "$root/.cortex-test-root")" = 1 ] || fail 'linked marker'
    printf 'synthetic disposable root\n' | cmp -s - "$root/.cortex-test-root" || fail 'wrong marker'
    old=$root/package.detached
    if [ -e "$old" ] || [ -L "$old" ]; then fail 'backup already exists'; fi
    # Keep the exact package recoverable. Do not overwrite even a dangling link.
    if [ "$(uname -s)" = Darwin ]; then
        mv -h -n "$root/package" "$old"
    else
        mv -T -n -- "$root/package" "$old"
    fi
    [ ! -e "$root/package" ] && [ -d "$old" ] || fail 'detach failed'
    printf 'detached\n';;
  *) exit 2;;
esac
