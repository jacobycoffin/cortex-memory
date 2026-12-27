#!/bin/sh
# Read-only preflight for a supplied local fixture. No fetch, hooks or install.
set -eu
export LC_ALL=C GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_ALLOW_PROTOCOL='' GIT_NO_LAZY_FETCH=1
unset GIT_DIR GIT_WORK_TREE GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES GIT_CONFIG_COUNT
[ "$#" = 1 ] || exit 2
root=$1
case "$root" in /*) ;; *) exit 2;; esac
[ "$(cd -P -- "$root" && pwd -P)" = "$root" ] || exit 2
[ "$(stat -c '%a:%u' "$root" 2>/dev/null || stat -f '%Lp:%u' "$root")" = "700:$(id -u)" ] || exit 2
for dir in repo repo/.git plugin; do
    [ -d "$root/$dir" ] && [ ! -L "$root/$dir" ] || exit 2
done
[ -f "$root/.cortex-test-root" ] && [ ! -L "$root/.cortex-test-root" ] || exit 2
printf 'synthetic disposable root\n' | cmp -s - "$root/.cortex-test-root" || exit 2
repo=$root/repo
inspect() { git -C "$repo" -c core.fsmonitor=false -c core.hooksPath=/dev/null "$@"; }
known=$(inspect rev-list --objects --all)
tracked=$(inspect ls-tree -r --name-only HEAD)
count=0; patched=0; old=0; extra=0
for path in "$root"/plugin/*.py; do
    if [ ! -e "$path" ] && [ ! -L "$path" ]; then continue; fi
    [ -f "$path" ] && [ ! -L "$path" ] && [ "$(stat -c '%h' "$path" 2>/dev/null || stat -f '%l' "$path")" = 1 ] || exit 2
    name=${path##*/}
    case "$name" in *[!a-zA-Z0-9_.-]*) exit 2;; esac
    count=$((count+1))
    if ! printf '%s\n' "$tracked" | grep -Fxq -- "$name"; then extra=$((extra+1)); continue; fi
    hash=$(inspect hash-object --no-filters -- "$path")
    if printf '%s\n' "$known" | grep -q "^$hash "; then old=$((old+1)); else patched=$((patched+1)); fi
done
hooks=false
if [ "$(inspect config --local --get core.hooksPath || true)" = .githooks ] &&
   [ ! -L "$repo/.githooks" ] && [ ! -L "$repo/.githooks/pre-push" ] && [ -f "$repo/.githooks/pre-push" ] && [ -x "$repo/.githooks/pre-push" ]; then hooks=true; fi
printf '{"deployed_py":%d,"local_patches_not_in_git":%d,"merely_old":%d,"box_only":%d,"gate_configured":%s}\n' "$count" "$patched" "$old" "$extra" "$hooks"
