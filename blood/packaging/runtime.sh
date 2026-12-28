#!/bin/sh
# Native package manager for opt-in disposable trials. No home discovery,
# network, scheduler calls, shell evaluation of config, or data migration.
set -eu
umask 077
export PATH=/usr/bin:/bin:/sbin LC_ALL=C
unset CDPATH
die() { echo "Cortex Blood: $*" >&2; exit 1; }
absent() { [ ! -L "$1" ] && [ ! -e "$1" ]; }
os=$(uname -s)
attrs() {
    if [ "$os" = Darwin ]; then stat -f '%u:%Lp:%l' "$1"
    else stat -c '%u:%a:%h' "$1"; fi
}
private() {
    [ -d "$1" ] && [ ! -L "$1" ] && [ "$(cd -P "$1" && pwd -P)" = "$1" ] || die 'expected canonical directory'
    case $(attrs "$1") in "$uid:700:"*) ;; *) die 'expected private directory (0700)';; esac
}
regular() {
    [ -f "$1" ] && [ ! -L "$1" ] && [ "$(attrs "$1")" = "$uid:$2:1" ] || die 'unsafe file or permissions'
}
sha() {
    if command -v sha256sum >/dev/null; then sum=$(sha256sum < "$1")
    else sum=$(shasum -a 256 < "$1"); fi
    printf '%s\n' "${sum%% *}"
}
digest() {
    case $1 in *[!a-f0-9]*) die 'invalid digest';; esac
    [ "${#1}" = 64 ] || die 'need full SHA-256 digest'
}
[ "$#" -ge 2 ] || die 'usage: runtime.sh pack|preflight|install|upgrade|verify|rollback|uninstall|init ROOT [DIGEST]'
action=$1
root=$2
case "$action:$#" in
    dashboard-enable:2|dashboard-disable:2|dashboard-status:2|dashboard-startup:2|dashboard-manual:2|dashboard-run:2) ;;
    preflight:4|install:4|upgrade:4|pack:2|preflight:3|install:3|upgrade:3|verify:2|rollback:3|uninstall:2|init:2) ;; *) die 'invalid operation or argument count';; esac
case "$root" in /|*/|*[!A-Za-z0-9._/-]*|'') die 'unsafe root';; esac
case "$root" in /*) ;; *) die 'absolute root required';; esac
uid=$(id -u)
private "$root"
[ "$root" != "$(cd -P "${HOME:-/}" && pwd -P)" ] || die 'refusing home'
marker=$root/.cortex-test-root
regular "$marker" 600
printf 'synthetic disposable root\n' | cmp -s - "$marker" || die 'invalid trial marker'
here=$(cd -P "$(dirname "$0")" && pwd -P)
# Supply a separate candidate directory to verify it before executing its code.
if [ "$#" = 4 ]; then here=$4; fi
case $os in Darwin|Linux) ;; *) die 'unsupported platform';; esac
platform="$(uname -s)-$(uname -m)"
payload='runtime.sh view.sh cortex-ops cortex-bin LICENSE PLATFORM'
templates='headless.json hermes.json'
for job in status sleep vault-index auto-judge dashboard serve; do
    templates="$templates cortex-$job.service cortex-$job.plist"
    case $job in dashboard|serve) ;; *) templates="$templates cortex-$job.timer";; esac
done
lock=$root/.runtime-lock
mkdir "$lock" || die 'busy or interrupted trial, inspect .runtime-lock'
trap 'rm -rf "$lock"' EXIT
trap 'exit 1' HUP INT TERM
# Reconstruct the manifest in fixed order, never interpret supplied paths.
inventory() (
    expect=1
    for item in $2; do
        case $item in *.sh|cortex-ops|cortex-bin) mode=700;; *) mode=600;; esac
        regular "$1/$item" "$mode"
        hash=$(sha "$1/$item")
        digest "$hash"
        printf '%s  %s\n' "$hash" "$item"
        expect=$((expect+1))
    done
    total=0
    for path in "$1"/* "$1"/.[!.]* "$1"/..?*; do
        if ! absent "$path"; then total=$((total+1)); fi
    done
    [ "$total" = "$expect" ] || die 'unexpected or missing package files'
)
seal() {
    inventory "$1" "$2" > "$1/SHA256SUMS"
    sha "$1/SHA256SUMS"
}
check() {
    digest "$3"
    private "$1"
    regular "$1/SHA256SUMS" 600
    [ "$(sha "$1/SHA256SUMS")" = "$3" ] || die 'manifest drift'
    inventory "$1" "$2" > "$lock/expected"
    cmp -s "$lock/expected" "$1/SHA256SUMS" || die 'payload drift'
    printf '%s\n' "$platform" | cmp -s - "$1/PLATFORM" || die 'platform mismatch'
}
smoke() (
    probe=$(mktemp -d "$lock/test.XXXXXXXX")
    db=$probe/test.db
    binary=$1/cortex-bin
    clean() { env -i PATH="$PATH" HOME="$probe" TMPDIR="$probe" "$binary" "$@"; }
    clean --init-db "$db" > /dev/null
    clean --db "$db" status --json > "$probe/report"
    clean --db "$db" audit >> "$probe/report"
    clean --mcp --db "$db" >> "$probe/report" <<'RPC'
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}
{"jsonrpc":"2.0","method":"notifications/initialized"}
{"jsonrpc":"2.0","id":2,"method":"tools/list"}
{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"stats","arguments":{}}}
RPC
    "$1/cortex-ops" probe "$probe/report" || die 'offline readiness failed'
)
if [ "$action" = pack ]; then
    absent "$root/bundle" || die 'bundle exists'
    mkdir "$lock/new"
    for item in $payload; do
        case $item in
            PLATFORM) printf '%s\n' "$platform" > "$lock/new/$item"; continue;;
            cortex-ops) src=$here/../.native-lib/$item;;
            cortex-bin) src=$here/../$item;;
            LICENSE) src=$here/../../LICENSE;;
            *) src=$here/$item;;
        esac
        [ ! -L "$src" ] && [ -f "$src" ] || die "missing $item"
        cp "$src" "$lock/new/$item"
        chmod 700 "$lock/new/$item"
    done
    chmod 600 "$lock/new/LICENSE"
    pin=$(seal "$lock/new" "$payload")
    check "$lock/new" "$payload" "$pin"
    smoke "$lock/new" >/dev/null
    mv "$lock/new" "$root/bundle"
    echo "$pin"
    exit
fi
current=$root/current
old=''
files="$payload $templates"
if ! absent "$current"; then
    [ -L "$current" ] || die 'unmanaged current path'
    old=$(readlink "$current")
    digest "$old"
    [ "$root/$old" -ef "$current" ] || die 'invalid pointer'
    check "$root/$old" "$files" "$old"
fi
case $action in
    dashboard-*|verify|uninstall|init|upgrade) [ -n "$old" ] || die 'no current release';;
esac
# This tree mirrors a disposable user home. Never inspect a real scheduler.
if [ "$os" = Darwin ]; then
    chain="Library LaunchAgents"
    unit=$current/cortex-dashboard.plist
    label=local.cortex.blood.dashboard.plist
else
    chain=".config systemd user default.target.wants"
    unit=$current/cortex-dashboard.service
    label=cortex-dashboard.service
fi
startup_path() {
    path=$root
    for dir in launch-home $chain; do
        path=$path/$dir
        if absent "$path"; then
            if [ "$action" = dashboard-startup ]; then mkdir "$path"; else return 0; fi
        fi
        private "$path"
    done
    link=$path/$label
    if ! absent "$link"; then
        [ -L "$link" ] && [ "$(readlink "$link")" = "$unit" ] || die 'unmanaged startup link'
        scheduled=true
    fi
}
case $action in
    dashboard-*|uninstall)
        scheduled=false
        enabled=false
        flag=$root/dashboard.enabled
        token=$root/view.token
        startup_path
        if ! absent "$flag"; then
            [ -L "$flag" ] && [ "$(readlink "$flag")" = "$current/view.sh" ] || die 'unmanaged dashboard flag'
            enabled=true
        fi
        case $action in
            dashboard-disable|dashboard-manual|uninstall)
                if [ "$scheduled" = true ]; then rm "$link"; fi
                if [ "$action" != dashboard-manual ] && [ "$enabled" = true ]; then rm "$flag"; fi
                if [ "$action" != uninstall ]; then exit 0; fi;;
            dashboard-status)
                printf '{"enabled":%s,"startup_staged":%s,"running":null,"address":"127.0.0.1:8100"}\n' "$enabled" "$scheduled"
                exit;;
            dashboard-enable)
                regular "$root/cortex.db" 600
                if absent "$token"; then
                    od -An -N32 -tx1 /dev/urandom > "$lock/random"
                    tr -d '[:space:]' < "$lock/random" > "$lock/token"
                    [ "$(wc -c < "$lock/token")" -eq 64 ] || die 'entropy unavailable'
                    mv "$lock/token" "$token"
                fi
                regular "$token" 600
                if [ "$enabled" = false ]; then ln -s "$current/view.sh" "$flag"; fi
                exit;;
            dashboard-startup|dashboard-run)
                [ "$enabled" = true ] || die 'enable the dashboard first'
                regular "$token" 600
                regular "$root/cortex.db" 600
                if [ "$action" = dashboard-startup ]; then
                    if [ "$scheduled" = false ]; then ln -s "$unit" "$link"; fi
                    exit
                fi
                rm "$lock/expected"
                rmdir "$lock"
                trap - EXIT HUP INT TERM
                exec env -i PATH=/usr/bin:/bin "$current/view.sh" "$root" 8100;;
        esac;;
esac
case $action in
    verify) smoke "$root/$old"; exit;;
    uninstall) rm "$current"; echo "detached=$old"; exit;;
    init)
        for suffix in '' -wal -shm -journal; do absent "$root/cortex.db$suffix" || die 'store already exists'; done
        env -i PATH="$PATH" HOME="$root" "$root/$old/cortex-bin" --init-db "$root/cortex.db"
        exit;;
    rollback)
        next=$3
        digest "$next"
        check "$root/$next" "$files" "$next"
        smoke "$root/$next" >/dev/null;;
    *)
        check "$here" "$payload" "$3"
        smoke "$here" > "$lock/ready"
        if [ "$action" = preflight ]; then cat "$lock/ready"; exit; fi
        mkdir "$lock/new"
        for item in $payload; do cp -p "$here/$item" "$lock/new/$item"; done
        for item in $templates; do
            "$here/cortex-ops" render "$root" "$item" > "$lock/new/$item"
        done
        next=$(seal "$lock/new" "$files")
        if [ "$action" = install ] && [ -n "$old" ] && [ "$old" != "$next" ]; then die 'use upgrade'; fi
        if absent "$root/$next"; then mv "$lock/new" "$root/$next"; fi
        check "$root/$next" "$files" "$next"
        smoke "$root/$next" >/dev/null;;
esac
switch() {
    ln -s "$1" "$lock/pointer"
    if [ "$(uname -s)" = Darwin ]; then mv -fh "$lock/pointer" "$current"
    else mv -Tf "$lock/pointer" "$current"; fi
}
if [ "$next" != "$old" ]; then
    switch "$next"
    # Re-open through the stable path after the atomic switch.
    if ! env -i PATH="$PATH" HOME="$lock" "$current/cortex-bin" --init-db "$lock/after.db" >/dev/null; then
        if [ -n "$old" ]; then switch "$old"; else rm "$current"; fi
        die 'post-switch failure, restored previous selection'
    fi
fi
printf 'current=%s\nprevious=%s\n' "$next" "$old"
