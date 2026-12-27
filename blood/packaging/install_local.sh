#!/bin/sh
# Install the built native Cortex binary and static service/timer files into an
# explicitly named disposable root.  This script never discovers a home
# directory, never touches a live profile and never registers or starts units.
set -eu
umask 022

die() {
    printf 'ERROR: %s\n' "$*" >&2
    exit 1
}

if [ "$#" -ne 1 ]; then
    die "usage: install_local.sh ABSOLUTE_DISPOSABLE_ROOT"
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
[ -x "$CANDIDATE" ] || die "cortex-bin candidate is not executable"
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
if [ -e "$PKG" ] && [ ! -d "$PKG" ]; then
    die "package path exists and is not a directory"
fi

TMP_BIN=
TMP_SVC=
TMP_TMR=
TMP_MAN=
cleanup() {
    [ -z "$TMP_BIN" ] || rm -f "$TMP_BIN"
    [ -z "$TMP_SVC" ] || rm -f "$TMP_SVC"
    [ -z "$TMP_TMR" ] || rm -f "$TMP_TMR"
    [ -z "$TMP_MAN" ] || rm -f "$TMP_MAN"
}
trap cleanup EXIT HUP INT TERM

validate_existing_package() {
    seen_bin=0
    seen_svc=0
    seen_tmr=0
    seen_man=0
    total=0
    for entry in "$PKG"/* "$PKG"/.[!.]* "$PKG"/..?*; do
        [ -e "$entry" ] || [ -L "$entry" ] || continue
        total=$((total + 1))
        name=${entry##*/}
        [ ! -L "$entry" ] || die "refusing symlink in package: $name"
        [ -f "$entry" ] || die "refusing non-regular file in package: $name"
        case "$name" in
            cortex-bin) seen_bin=$((seen_bin + 1)) ;;
            cortex-status.service) seen_svc=$((seen_svc + 1)) ;;
            cortex-status.timer) seen_tmr=$((seen_tmr + 1)) ;;
            MANIFEST.sha256) seen_man=$((seen_man + 1)) ;;
            *) die "refusing unmanaged package entry: $name" ;;
        esac
    done
    if [ "$total" -eq 0 ]; then
        return 0
    fi
    if [ "$seen_bin" -ne 1 ] || [ "$seen_svc" -ne 1 ] ||
       [ "$seen_tmr" -ne 1 ] || [ "$seen_man" -ne 1 ]; then
        die "refusing unmanaged or incomplete package layout"
    fi
    manifest="$PKG/MANIFEST.sha256"
    lines=$(wc -l < "$manifest")
    [ "$lines" -eq 4 ] || die "refusing malformed package manifest"
    [ "$(sed -n '1p' "$manifest")" = "# cortex offline package manifest v1" ] ||
        die "refusing unmanaged package manifest"
    old_bin=0
    old_svc=0
    old_tmr=0
    i=2
    while [ "$i" -le 4 ]; do
        line=$(sed -n "${i}p" "$manifest")
        digest=${line%%  *}
        name=${line#*  }
        [ "$digest  $name" = "$line" ] || die "refusing malformed manifest line"
        case "$name" in
            cortex-bin) old_bin=$((old_bin + 1)) ;;
            cortex-status.service) old_svc=$((old_svc + 1)) ;;
            cortex-status.timer) old_tmr=$((old_tmr + 1)) ;;
            *) die "refusing unmanaged manifest entry: $name" ;;
        esac
        actual=$(hash_file "$PKG/$name")
        [ "$actual" = "$digest" ] || die "refusing drift in installed $name"
        i=$((i + 1))
    done
    [ "$old_bin" -eq 1 ] && [ "$old_svc" -eq 1 ] && [ "$old_tmr" -eq 1 ] ||
        die "refusing incomplete package manifest"
}

if [ -d "$PKG" ]; then
    validate_existing_package
else
    mkdir -m 0755 "$PKG"
fi

TMP_BIN=$(mktemp "$PKG/.cortex-tmp-bin.XXXXXX")
TMP_SVC=$(mktemp "$PKG/.cortex-tmp-svc.XXXXXX")
TMP_TMR=$(mktemp "$PKG/.cortex-tmp-tmr.XXXXXX")
TMP_MAN=$(mktemp "$PKG/.cortex-tmp-man.XXXXXX")

cp "$CANDIDATE" "$TMP_BIN"
chmod 0755 "$TMP_BIN"
sed -e "s|@@ROOT@@|$ROOT|g" "$SERVICE_TEMPLATE" > "$TMP_SVC"
sed -e "s|@@ROOT@@|$ROOT|g" "$TIMER_TEMPLATE" > "$TMP_TMR"
chmod 0644 "$TMP_SVC" "$TMP_TMR"
if grep -q '@@ROOT@@' "$TMP_SVC" "$TMP_TMR"; then
    die "template still contains an unresolved placeholder"
fi

BIN_HASH=$(hash_file "$TMP_BIN")
SVC_HASH=$(hash_file "$TMP_SVC")
TMR_HASH=$(hash_file "$TMP_TMR")
{
    printf '# cortex offline package manifest v1\n'
    printf '%s  %s\n' "$BIN_HASH" cortex-bin
    printf '%s  %s\n' "$SVC_HASH" cortex-status.service
    printf '%s  %s\n' "$TMR_HASH" cortex-status.timer
} > "$TMP_MAN"
chmod 0644 "$TMP_MAN"

mv -f "$TMP_SVC" "$PKG/cortex-status.service"
TMP_SVC=
mv -f "$TMP_TMR" "$PKG/cortex-status.timer"
TMP_TMR=
mv -f "$TMP_BIN" "$PKG/cortex-bin"
TMP_BIN=
mv -f "$TMP_MAN" "$PKG/MANIFEST.sha256"
TMP_MAN=

printf 'PASS P-OPS-01 install %s\n' "$ROOT"
