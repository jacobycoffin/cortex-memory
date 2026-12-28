#!/bin/sh
# One-command headless/Mac onboarding. The caller chooses a private, empty
# directory. Never adopt an existing store or switch a client automatically.
set -eu
umask 077
export PATH=/usr/bin:/bin
[ "$#" = 4 ] || { echo 'usage: trial.sh hermes|headless ROOT BUNDLE PIN' >&2; exit 2; }
case $1 in headless|hermes) ;; *) exit 2;; esac
root=$2
bundle=$3
pin=$4
case "$root" in /|*/|*[!A-Za-z0-9._/-]*) exit 2;; esac
case "$root" in /*) ;; *) exit 2;; esac
[ -d "$root" ] && [ ! -L "$root" ] && [ "$(cd -P "$root" && pwd -P)" = "$root" ] || exit 2
[ "$root" != "$(cd -P "${HOME:-/}" && pwd -P)" ] || exit 2
attrs=$(stat -c '%u:%a' "$root" 2>/dev/null || stat -f '%u:%Lp' "$root")
[ "$attrs" = "$(id -u):700" ] || exit 2
for path in "$root"/* "$root"/.[!.]* "$root"/..?*; do
    if [ -e "$path" ] || [ -L "$path" ]; then echo 'Choose an empty trial directory.' >&2; exit 2; fi
done
here=$(CDPATH= cd -P "$(dirname "$0")" && pwd -P)
(set -C; printf 'synthetic disposable root\n' > "$root/.cortex-test-root")
"$here/runtime.sh" install "$root" "$pin" "$bundle" >&2
"$here/runtime.sh" init "$root" >&2
"$here/runtime.sh" verify "$root" >&2
cat "$root/current/$1.json"
