#!/bin/sh
# The two viewer profiles share the native bearer-authenticated loopback UI.
set -eu
umask 077
[ "$#" = 2 ] || exit 2
case $2 in 8090|8100) ;; *) exit 2;; esac
[ "$(readlink "$1/dashboard.enabled")" = "$1/current/view.sh" ] || exit 1
file=$1/view.token
[ -f "$file" ] && [ ! -L "$file" ] || exit 1
attrs=$(stat -c '%u:%a:%h' "$file" 2>/dev/null || stat -f '%u:%Lp:%l' "$file")
[ "$attrs" = "$(id -u):600:1" ] || exit 1
CORTEX_VIEW_TOKEN=$(cat "$file")
export CORTEX_VIEW_TOKEN
exec "$1/current/cortex-bin" --db "$1/cortex.db" dashboard --no-open --port "$2"
