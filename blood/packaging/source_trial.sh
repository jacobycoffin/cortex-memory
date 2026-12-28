#!/bin/sh
# Dev-only bridge for trusted synthetic git fixtures. No checkout, filters,
# hook execution, remote access, or writes to the inspected plugin.
set -eu
umask 077
[ "$#" = 2 ] || exit 2
action=$1
root=$2
here=$(CDPATH= cd -P -- "$(dirname "$0")" && pwd -P)
git_local() {
    env -i HOME="$root" PATH=/usr/bin:/bin LC_ALL=C GIT_CONFIG_NOSYSTEM=1 \
        GIT_CONFIG_GLOBAL=/dev/null GIT_ALLOW_PROTOCOL='' GIT_NO_LAZY_FETCH=1 \
        git -C "$root/repo" -c core.fsmonitor=false "$@"
}
# Repeat the audited path, marker and source inventory checks in a clean env.
env -i PATH=/usr/bin:/bin HOME="$root" /bin/sh "$here/source_audit.sh" "$root" >/dev/null
[ "$(git_local rev-parse --show-toplevel)" = "$root/repo" ] || exit 2
[ "$(git_local rev-parse --absolute-git-dir)" = "$root/repo/.git" ] || exit 2
[ ! -L "$root/repo/.git/config" ] && [ -f "$root/repo/.git/config" ] || exit 2
case $action in
    hook-install|hook-undo)
        hook=$root/repo/.githooks/pre-push
        [ ! -L "$root/repo/.githooks" ] && [ ! -L "$hook" ] && [ -f "$hook" ] && [ -x "$hook" ] || exit 2
        cmp -s "$hook" "$here/../../.githooks/pre-push" || exit 2
        # Only a previously unset local key can be installed. Record ownership
        # alongside it so undo never clears a pre-existing hooksPath.
        if [ "$action" = hook-install ]; then
            if git_local config --local --get-all core.hooksPath >/dev/null; then exit 2; else [ "$?" = 1 ] || exit 2; fi
            if git_local config --local --get-all cortex.trialHook >/dev/null; then exit 2; else [ "$?" = 1 ] || exit 2; fi
            git_local config --local cortex.trialHook installed
            if ! git_local config --local core.hooksPath .githooks; then
                git_local config --local --unset cortex.trialHook
                exit 1
            fi
        else
            [ "$(git_local config --local --get-all cortex.trialHook)" = installed ] || exit 2
            [ "$(git_local config --local --get-all core.hooksPath)" = .githooks ] || exit 2
            git_local config --local --unset core.hooksPath
            git_local config --local --unset cortex.trialHook
        fi;;
    history)
        work=$(mktemp -d "$root/.snapshots.XXXXXXXX")
        trap 'rm -rf "$work"' EXIT
        trap 'exit 1' HUP INT TERM
        # Use each module's own log so index zero is its last change.
        for path in "$root"/plugin/*.py; do
            [ -f "$path" ] || continue
            name=${path##*/}
            case $name in -*|.*|*[!a-zA-Z0-9_.-]*) exit 2;; esac
            mkdir "$work/head" "$work/installed"
            cp "$path" "$work/installed/$name"
            if ! git_local cat-file -e "HEAD:$name" 2>/dev/null; then
                printf '{"live_only":["%s"]}\n' "$name"
            else
                git_local cat-file blob "HEAD:$name" > "$work/head/$name"
                set -- --module-history "$work/head" "$work/installed"
                git_local log -32 --format=%H -- "$name" > "$work/commits"
                while IFS= read -r commit; do
                    mkdir "$work/$commit"
                    if git_local cat-file -e "$commit:$name" 2>/dev/null; then
                        git_local cat-file blob "$commit:$name" > "$work/$commit/$name"
                    fi
                    set -- "$@" "$commit" "$work/$commit"
                done < "$work/commits"
                "$here/../cortex-bin" "$@"
            fi
            rm -rf "$work"/*
        done;;
    *) exit 2;;
esac
