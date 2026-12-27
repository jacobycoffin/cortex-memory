#!/bin/sh
# Verify the installed package against the candidate native binary and static
# unit templates.  Never reads, starts or modifies a live service or profile.
set -eu
umask 022

die() {
    printf 'ERROR: %s\n' "$*" >&2
    exit 1
}

drift() {
    printf 'DRIFT: %s\n' "$*" >&2
    exit 1
}

if [ "$#" -ne 1 ]; then
    die "usage: deploy_check.sh ABSOLUTE_DISPOSABLE_ROOT"
fi
ROOT=$1

case "$ROOT" in
    /*) ;;
    *) die "root must be an absolute path" ;;
esac
case "$ROOT" in
    *[!A-Za-z0-9._/-]*) die "root contains unsafe characters" ;;
esac
case "$ROOT" in
    /|*/|*//*|*/./*|*/.|*/../*|*/..) die "root is not a safe canonical path" ;;
esac

euid=$(id -u)
pw_home=$(awk -F: -v u="$euid" '$3 == u { print $6; exit }' /etc/passwd 2>/dev/null || true)
for home in "${HOME:-}" "$pw_home" /root; do
    [ -n "$home" ] || continue
    while [ "${home%/}" != "$home" ] && [ "$home" != / ]; do home=${home%/}; done
    [ "$ROOT" = "$home" ] && die "root must not be the real home directory"
    real_home=$(CDPATH= cd -P -- "$home" 2>/dev/null && pwd -P || true)
    if [ -n "$real_home" ] && [ "$ROOT" = "$real_home" ]; then
        die "root must not be the real home directory"
    fi
done
case "$ROOT" in
    /|/bin|/boot|/dev|/etc|/home|/lib|/lib64|/opt|/proc|/root|/run|/sbin|/srv|/sys|/tmp|/usr|/var)
        die "root must be a dedicated disposable directory" ;;
esac

[ ! -L "$ROOT" ] || die "root must not be a symlink"
[ -d "$ROOT" ] || die "root must be an existing directory"
canonical=$(CDPATH= cd -P -- "$ROOT" 2>/dev/null && pwd -P || true)
[ -n "$canonical" ] || die "root is not accessible"
[ "$canonical" = "$ROOT" ] || die "root path must not contain symlinks or dot components"

root_uid=$(stat -c '%u' "$ROOT" 2>/dev/null || stat -f '%u' "$ROOT") || die "cannot stat root"
root_mode=$(stat -c '%a' "$ROOT" 2>/dev/null || stat -f '%Lp' "$ROOT") || die "cannot stat root"
[ "$root_uid" = "$euid" ] || die "root must be owned by the current user"
[ "$root_mode" = "700" ] || die "root must have mode 0700"

MARKER="$ROOT/.cortex-test-root"
[ ! -L "$MARKER" ] || die "marker must not be a symlink"
[ -f "$MARKER" ] || die "missing .cortex-test-root marker"
marker_uid=$(stat -c '%u' "$MARKER" 2>/dev/null || stat -f '%u' "$MARKER") || die "cannot stat marker"
[ "$marker_uid" = "$euid" ] || die "marker must be owned by the current user"

SCRIPT_DIR=$(CDPATH= cd -P -- "$(dirname -- "$0")" && pwd -P)
REPO_ROOT=$(CDPATH= cd -P -- "$SCRIPT_DIR/.." && pwd -P)
CANDIDATE="$REPO_ROOT/cortex-bin"
SERVICE_TEMPLATE="$REPO_ROOT/packaging/cortex-status.service.in"
TIMER_TEMPLATE="$REPO_ROOT/packaging/cortex-status.timer"

[ ! -L "$CANDIDATE" ] && [ -f "$CANDIDATE" ] || die "missing built cortex-bin candidate"
for template in "$SERVICE_TEMPLATE" "$TIMER_TEMPLATE"; do
    [ ! -L "$template" ] && [ -f "$template" ] || die "missing packaging template: $template"
done

hash_file() {
    if command -v sha256sum >/dev/null 2>&1; then
        line=$(sha256sum "$1") || return 1
    else
        line=$(shasum -a 256 "$1") || return 1
    fi
    digest=${line%% *}
    [ "${#digest}" = 64 ] || return 1
    printf '%s\n' "$digest"
}

PKG="$ROOT/package"
[ ! -L "$PKG" ] || die "package directory must not be a symlink"
[ -d "$PKG" ] || drift "package directory is missing"

TMP_DIR=$(mktemp -d "${TMPDIR:-/tmp}/cortex-deploy-check.XXXXXX")
cleanup() {
    rm -rf "$TMP_DIR"
}
trap cleanup EXIT HUP INT TERM

EXPECTED_SVC="$TMP_DIR/cortex-status.service"
EXPECTED_TMR="$TMP_DIR/cortex-status.timer"
EXPECTED_MAN="$TMP_DIR/MANIFEST.sha256"
sed -e "s|@@ROOT@@|$ROOT|g" "$SERVICE_TEMPLATE" > "$EXPECTED_SVC"
sed -e "s|@@ROOT@@|$ROOT|g" "$TIMER_TEMPLATE" > "$EXPECTED_TMR"
if grep -q '@@ROOT@@' "$EXPECTED_SVC" "$EXPECTED_TMR"; then
    die "template still contains an unresolved placeholder"
fi
BIN_HASH=$(hash_file "$CANDIDATE")
SVC_HASH=$(hash_file "$EXPECTED_SVC")
TMR_HASH=$(hash_file "$EXPECTED_TMR")
{
    printf '# cortex offline package manifest v1\n'
    printf '%s  %s\n' "$BIN_HASH" cortex-bin
    printf '%s  %s\n' "$SVC_HASH" cortex-status.service
    printf '%s  %s\n' "$TMR_HASH" cortex-status.timer
} > "$EXPECTED_MAN"

seen_bin=0
seen_svc=0
seen_tmr=0
seen_man=0
total=0
for entry in "$PKG"/* "$PKG"/.[!.]* "$PKG"/..?*; do
    [ -e "$entry" ] || [ -L "$entry" ] || continue
    total=$((total + 1))
    name=${entry##*/}
    [ ! -L "$entry" ] || drift "symlink in package: $name"
    [ -f "$entry" ] || drift "non-regular file in package: $name"
    case "$name" in
        cortex-bin) seen_bin=$((seen_bin + 1)) ;;
        cortex-status.service) seen_svc=$((seen_svc + 1)) ;;
        cortex-status.timer) seen_tmr=$((seen_tmr + 1)) ;;
        MANIFEST.sha256) seen_man=$((seen_man + 1)) ;;
        *) drift "unexpected file in package: $name" ;;
    esac
done
[ "$total" -eq 4 ] || drift "installed package file set differs from expected manifest"
[ "$seen_bin" -eq 1 ] && [ "$seen_svc" -eq 1 ] &&
    [ "$seen_tmr" -eq 1 ] && [ "$seen_man" -eq 1 ] ||
    drift "installed package file set differs from expected manifest"

[ "$(stat -c '%a' "$PKG/cortex-bin" 2>/dev/null || stat -f '%Lp' "$PKG/cortex-bin")" = "755" ] ||
    drift "cortex-bin mode differs from 0755"
for name in cortex-status.service cortex-status.timer MANIFEST.sha256; do
    [ "$(stat -c '%a' "$PKG/$name" 2>/dev/null || stat -f '%Lp' "$PKG/$name")" = "644" ] ||
        drift "$name mode differs from 0644"
done

installed_bin_hash=$(hash_file "$PKG/cortex-bin")
if [ "$installed_bin_hash" != "$BIN_HASH" ]; then
    drift "modified binary: cortex-bin digest differs from candidate"
fi
installed_svc_hash=$(hash_file "$PKG/cortex-status.service")
if [ "$installed_svc_hash" != "$SVC_HASH" ]; then
    drift "modified file: cortex-status.service digest differs from template"
fi
installed_tmr_hash=$(hash_file "$PKG/cortex-status.timer")
if [ "$installed_tmr_hash" != "$TMR_HASH" ]; then
    drift "modified file: cortex-status.timer digest differs from template"
fi

cmp -s "$PKG/MANIFEST.sha256" "$EXPECTED_MAN" ||
    drift "installed manifest differs from expected manifest"

SERVICE="$PKG/cortex-status.service"
TIMER="$PKG/cortex-status.timer"
if grep -q '@@' "$SERVICE" "$TIMER"; then
    drift "unit contains unresolved placeholder"
fi
[ "$(grep -c '^ExecStart=' "$SERVICE" || true)" -eq 1 ] ||
    drift "service must have exactly one ExecStart"
grep -qxF "ExecStart=$PKG/cortex-bin --db $ROOT/cortex.db status --json" "$SERVICE" ||
    drift "service ExecStart does not resolve to the packaged binary and store"
[ -x "$PKG/cortex-bin" ] || drift "service ExecStart target is not executable"
[ "$(grep -c '^Unit=' "$TIMER" || true)" -eq 1 ] ||
    drift "timer must name exactly one service unit"
grep -qxF 'Unit=cortex-status.service' "$TIMER" ||
    drift "timer does not point at cortex-status.service"

printf 'PASS P-OPS-02 deploy check %s\n' "$ROOT"
