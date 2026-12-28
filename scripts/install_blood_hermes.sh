#!/usr/bin/env bash
# Opt-in installer for the Blood Hermes plugin in an explicitly named,
# dedicated private profile. It never activates Hermes, edits config.yaml,
# touches a legacy plugin, or modifies the supplied database.
#
#   scripts/install_blood_hermes.sh install  --home DIR --binary FILE --db FILE [--auto-capture] [--model-dir DIR --ort-lib FILE]
#   scripts/install_blood_hermes.sh backup   --home DIR
#   scripts/install_blood_hermes.sh upgrade  --home DIR --binary FILE --db FILE [--auto-capture] [--model-dir DIR --ort-lib FILE]
#   scripts/install_blood_hermes.sh rollback --home DIR [--backup-id ID]
set -euo pipefail
umask 077

die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

usage() {
  cat <<'USAGE'
Usage:
  install_blood_hermes.sh install  --home DIR --binary FILE --db FILE [--auto-capture] [--model-dir DIR --ort-lib FILE]
  install_blood_hermes.sh backup   --home DIR
  install_blood_hermes.sh upgrade  --home DIR --binary FILE --db FILE [--auto-capture] [--model-dir DIR --ort-lib FILE]
  install_blood_hermes.sh rollback --home DIR [--backup-id ID]

The profile directory, executable and existing private v34 database must be
absolute paths. auto_capture is false unless --auto-capture is given. The
profile is never activated and its config.yaml is never modified.
USAGE
}

ACTION=""
HOME_DIR=""
BINARY=""
DB=""
AUTO_CAPTURE="false"
MODEL_DIR=""
ORT_LIB=""
BACKUP_ID=""
SAW_ACTION=0
POSITIONALS=()

need_value() {
  [[ $# -ge 2 && -n "${2:-}" ]] || die "missing value for $1"
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    install|backup|upgrade|rollback)
      [[ $SAW_ACTION == 0 ]] || die "more than one action given"
      ACTION="$1"; SAW_ACTION=1; shift ;;
    --home|--hermes-home|--profile)
      need_value "$@"; HOME_DIR="$2"; shift 2 ;;
    --home=*|--hermes-home=*|--profile=*)
      HOME_DIR="${1#*=}"; [[ -n "$HOME_DIR" ]] || die "empty profile path"; shift ;;
    --binary|--executable|--cortex-bin)
      need_value "$@"; BINARY="$2"; shift 2 ;;
    --binary=*|--executable=*|--cortex-bin=*)
      BINARY="${1#*=}"; [[ -n "$BINARY" ]] || die "empty executable path"; shift ;;
    --db|--database)
      need_value "$@"; DB="$2"; shift 2 ;;
    --db=*|--database=*)
      DB="${1#*=}"; [[ -n "$DB" ]] || die "empty database path"; shift ;;
    --model-dir) need_value "$@"; MODEL_DIR="$2"; shift 2 ;;
    --ort-lib) need_value "$@"; ORT_LIB="$2"; shift 2 ;;
    --auto-capture) AUTO_CAPTURE="true"; shift ;;
    --no-auto-capture) AUTO_CAPTURE="false"; shift ;;
    --backup-id|--backup)
      need_value "$@"; BACKUP_ID="$2"; shift 2 ;;
    --backup-id=*|--backup=*)
      BACKUP_ID="${1#*=}"; shift ;;
    -h|--help)
      usage; exit 0 ;;
    --)
      shift
      while [[ $# -gt 0 ]]; do POSITIONALS+=("$1"); shift; done ;;
    -*)
      die "unknown option: $1 (see --help)" ;;
    *)
      if [[ $SAW_ACTION == 0 ]]; then
        die "unknown action: $1 (expected install, backup, upgrade or rollback)"
      fi
      POSITIONALS+=("$1"); shift ;;
  esac
done

if [[ $SAW_ACTION == 0 ]]; then
  # `--blood --home ... --binary ... --db ...` is the explicit install form.
  [[ -n "$HOME_DIR" && -n "$BINARY" && -n "$DB" ]] || { usage >&2; exit 2; }
  ACTION="install"
fi

if [[ ${#POSITIONALS[@]} -gt 0 ]]; then
  if [[ -z "${HOME_DIR}" ]]; then
    HOME_DIR="${POSITIONALS[0]}"
    POSITIONALS=("${POSITIONALS[@]:1}")
  fi
  if [[ "$ACTION" == "install" || "$ACTION" == "upgrade" ]]; then
    if [[ ${#POSITIONALS[@]} -gt 0 && -z "$BINARY" ]]; then
      BINARY="${POSITIONALS[0]}"; POSITIONALS=("${POSITIONALS[@]:1}")
    fi
    if [[ ${#POSITIONALS[@]} -gt 0 && -z "$DB" ]]; then
      DB="${POSITIONALS[0]}"; POSITIONALS=("${POSITIONALS[@]:1}")
    fi
  elif [[ "$ACTION" == "rollback" && ${#POSITIONALS[@]} -gt 0 && -z "$BACKUP_ID" ]]; then
    BACKUP_ID="${POSITIONALS[0]}"; POSITIONALS=("${POSITIONALS[@]:1}")
  fi
  [[ ${#POSITIONALS[@]} -eq 0 ]] || die "unexpected extra argument: ${POSITIONALS[0]}"
fi

case "$ACTION" in
  install|backup|upgrade|rollback) ;;
  *) die "invalid action: $ACTION" ;;
esac

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SOURCE_PLUGIN="$REPO_DIR/blood/hermes_plugin"
SOURCE_BRIDGE="$REPO_DIR/blood/hermes_bridge.py"
PLUGIN_FILES=(__init__.py plugin.yaml hermes_bridge.py blood.json)

uid="$(id -u)"

mode_of() { stat -c '%a' "$1" 2>/dev/null || stat -f '%Lp' "$1"; }
owner_of() { stat -c '%u' "$1" 2>/dev/null || stat -f '%u' "$1"; }
links_of() { stat -c '%h' "$1" 2>/dev/null || stat -f '%l' "$1"; }

hash_file() {
  local line digest
  if command -v sha256sum >/dev/null 2>&1; then
    line="$(sha256sum "$1")" || return 1
  elif command -v shasum >/dev/null 2>&1; then
    line="$(shasum -a 256 "$1")" || return 1
  else
    return 1
  fi
  digest="${line%% *}"
  [[ ${#digest} -eq 64 ]] || return 1
  printf '%s\n' "$digest"
}

safe_absolute() {
  local path="$1"
  case "$path" in
    /*) ;;
    *) return 1 ;;
  esac
  case "$path" in
    /|*/|*//*|*/./*|*/.|*/../*|*/..|*[!A-Za-z0-9._/-]*) return 1 ;;
  esac
}

require_absolute() {
  safe_absolute "$1" || die "$2 must be an absolute path using only letters, digits, dot, slash, underscore and dash"
}

validate_profile() {
  local home="$1"
  require_absolute "$home" "profile home"
  [[ -d "$home" && ! -L "$home" ]] || die "profile home must be an existing non-symlink directory: $home"
  [[ "$(owner_of "$home")" = "$uid" ]] || die "profile home must be owned by the current user"
  [[ "$(mode_of "$home")" = "700" ]] || die "profile home must be private (mode 0700)"
}

validate_binary() {
  local bin="$1"
  require_absolute "$bin" "executable"
  [[ -f "$bin" && -x "$bin" && ! -L "$bin" ]] || die "executable must be an absolute, non-symlink executable file: $bin"
}

validate_v34_db() {
  local db="$1" schema=""
  require_absolute "$db" "database"
  [[ -f "$db" && ! -L "$db" ]] || die "database must be an existing non-symlink regular file: $db"
  [[ "$(owner_of "$db")" = "$uid" ]] || die "database must be owned by the current user"
  [[ "$(mode_of "$db")" = "600" ]] || die "database must be private (mode 0600)"
  [[ "$(links_of "$db")" = "1" ]] || die "database must have a single link"
  head -c 15 "$db" 2>/dev/null | cmp -s - <(printf 'SQLite format 3') \
    || die "database is not a SQLite file"
  if command -v sqlite3 >/dev/null 2>&1; then
    schema="$(sqlite3 "file:$db?mode=ro&immutable=1" \
      "SELECT CASE WHEN (SELECT count(*) FROM meta WHERE key='schema_version')=1 AND (SELECT count(*) FROM meta WHERE key='schema_version' AND value='34')=1 THEN '34' ELSE 'invalid' END;" \
      2>/dev/null)" || schema="invalid"
  elif command -v python3 >/dev/null 2>&1; then
    schema="$(python3 -B - "$db" <<'PY' 2>/dev/null || true
import sqlite3, sys
from pathlib import Path
try:
    uri = Path(sys.argv[1]).as_uri() + "?mode=ro&immutable=1"
    con = sqlite3.connect(uri, uri=True)
    try:
        total = con.execute("SELECT count(*) FROM meta WHERE key='schema_version'").fetchone()[0]
        v34 = con.execute("SELECT count(*) FROM meta WHERE key='schema_version' AND value='34'").fetchone()[0]
    finally:
        con.close()
    print("34" if total == 1 and v34 == 1 else "invalid")
except Exception:
    print("invalid")
PY
)"
  else
    die "sqlite3 or python3 is required to validate the v34 database"
  fi
  [[ "$schema" == "34" ]] || die "database must be an existing v34 Cortex store: $db"
}

validate_sources() {
  [[ -f "$SOURCE_PLUGIN/__init__.py" && ! -L "$SOURCE_PLUGIN/__init__.py" ]] || die "missing Blood plugin shim"
  [[ -f "$SOURCE_PLUGIN/plugin.yaml" && ! -L "$SOURCE_PLUGIN/plugin.yaml" ]] || die "missing Blood plugin.yaml"
  [[ -f "$SOURCE_BRIDGE" && ! -L "$SOURCE_BRIDGE" ]] || die "missing blood/hermes_bridge.py"
}

state_dir="$HOME_DIR/blood"
marker="$state_dir/managed"
backups_dir="$state_dir/backups"
plugins_dir="$HOME_DIR/plugins"
target="$plugins_dir/cortex"
expected_json=""

[[ -n "$HOME_DIR" ]] || die "--home is required"
validate_profile "$HOME_DIR"

is_managed() {
  [[ -f "$marker" && ! -L "$marker" ]] || return 1
  [[ -d "$target" && ! -L "$target" ]] || return 1
  local entry name
  for name in "${PLUGIN_FILES[@]}"; do
    [[ -f "$target/$name" && ! -L "$target/$name" ]] || return 1
  done
  for entry in "$target"/* "$target"/.[!.]* "$target"/..?*; do
    [[ -e "$entry" || -L "$entry" ]] || continue
    name="${entry##*/}"
    case "$name" in
      __init__.py|plugin.yaml|hermes_bridge.py|blood.json) ;;
      __pycache__) [[ -d "$entry" && ! -L "$entry" ]] || return 1 ;;
      *) return 1 ;;
    esac
  done
  return 0
}

check_not_legacy() {
  if [[ -L "$plugins_dir" ]]; then
    die "plugins directory must not be a symlink: $plugins_dir"
  fi
  if [[ -e "$plugins_dir" || -L "$plugins_dir" ]]; then
    [[ -d "$plugins_dir" ]] || die "plugins path is not a directory: $plugins_dir"
    [[ "$(owner_of "$plugins_dir")" = "$uid" ]] || die "plugins directory must be owned by the current user"
  fi
  if [[ -L "$target" ]]; then
    die "refusing to overwrite legacy or symlinked plugin target: $target"
  fi
  if [[ -e "$state_dir" || -L "$state_dir" ]]; then
    [[ -d "$state_dir" && ! -L "$state_dir" ]] || die "unsafe Blood state directory: $state_dir"
    [[ "$(owner_of "$state_dir")" = "$uid" ]] || die "Blood state directory must be owned by the current user"
    [[ "$(mode_of "$state_dir")" = "700" ]] || die "Blood state directory must be private (mode 0700)"
  fi
  if [[ -e "$marker" || -L "$marker" ]]; then
    [[ -f "$marker" && ! -L "$marker" ]] || die "unsafe Blood management marker"
    [[ -d "$target" ]] || die "inconsistent Blood installation state: marker exists without plugin"
  fi
  if [[ -e "$target" || -L "$target" ]]; then
    [[ -d "$target" ]] || die "refusing to overwrite non-directory plugin target: $target"
    is_managed || die "refusing to overwrite unmanaged/legacy plugin at $target"
  fi
}

write_plugin_snapshot() {
  local dest="$1"
  cp "$SOURCE_PLUGIN/__init__.py" "$dest/__init__.py" || return 1
  cp "$SOURCE_PLUGIN/plugin.yaml" "$dest/plugin.yaml" || return 1
  cp "$SOURCE_BRIDGE" "$dest/hermes_bridge.py" || return 1
  printf '%s\n' "$expected_json" > "$dest/blood.json" || return 1
  chmod 0600 "$dest/__init__.py" "$dest/plugin.yaml" "$dest/hermes_bridge.py" "$dest/blood.json"
}

make_temp_dir() {
  local base="$1" prefix="$2"
  local tmp
  tmp="$(mktemp -d "$base/$prefix.XXXXXX")" || die "could not create staging directory in $base"
  chmod 0700 "$tmp"
  printf '%s\n' "$tmp"
}

STAGED=""
cleanup_staged() {
  [[ -z "$STAGED" ]] || rm -rf "$STAGED"
}
trap cleanup_staged EXIT

swap_target() {  # $1 staged plugin directory
  local staged="$1" old=""
  mkdir -p "$plugins_dir" || return 1
  chmod 0700 "$plugins_dir" || return 1
  if [[ -e "$target" ]]; then
    old="$plugins_dir/.cortex-blood-old.$$"
    while [[ -e "$old" || -L "$old" ]]; do old="${old}x"; done
    mv "$target" "$old" || return 1
  fi
  if ! mv "$staged" "$target"; then
    [[ -z "$old" ]] || mv "$old" "$target"
    return 1
  fi
  STAGED=""
  [[ -z "$old" ]] || rm -rf "$old"
}

ensure_state_dir() {
  if [[ ! -d "$state_dir" ]]; then
    mkdir -m 0700 "$state_dir"
  fi
  chmod 0700 "$state_dir"
}

write_marker() {
  local tmp="$state_dir/.managed.$$"
  printf 'blood-hermes-plugin-v1\n' > "$tmp"
  chmod 0600 "$tmp"
  mv -f "$tmp" "$marker"
}

files_identical() {  # staged dir vs target
  local staged="$1" name
  for name in "${PLUGIN_FILES[@]}"; do
    cmp -s "$staged/$name" "$target/$name" || return 1
  done
  return 0
}

write_backup_manifest() {
  local dir="$1" name digest
  {
    for name in "${PLUGIN_FILES[@]}"; do
      digest="$(hash_file "$dir/$name")" || return 1
      printf '%s  %s\n' "$digest" "$name"
    done
  } > "$dir/MANIFEST.sha256"
  chmod 0600 "$dir/MANIFEST.sha256"
}

verify_backup() {
  local dir="$1" manifest="$1/MANIFEST.sha256" name entry lines=0
  local digest file line seen=" "
  [[ -d "$dir" && ! -L "$dir" ]] || return 1
  [[ -f "$manifest" && ! -L "$manifest" ]] || return 1
  for entry in "$dir"/* "$dir"/.[!.]* "$dir"/..?*; do
    [[ -e "$entry" || -L "$entry" ]] || continue
    name="${entry##*/}"
    case "$name" in
      __init__.py|plugin.yaml|hermes_bridge.py|blood.json|MANIFEST.sha256) ;;
      *) return 1 ;;
    esac
    [[ -f "$entry" && ! -L "$entry" ]] || return 1
  done
  for name in "${PLUGIN_FILES[@]}"; do
    [[ -f "$dir/$name" && ! -L "$dir/$name" ]] || return 1
  done
  while IFS= read -r line || [[ -n "$line" ]]; do
    [[ -n "$line" ]] || return 1
    [[ "$line" == *"  "* ]] || return 1
    digest="${line%%  *}"; file="${line#*  }"
    case "$file" in
      __init__.py|plugin.yaml|hermes_bridge.py|blood.json) ;;
      *) return 1 ;;
    esac
    case "$seen" in
      *" $file "*) return 1 ;;
    esac
    seen="$seen$file "
    [[ "$digest" =~ ^[0-9a-f]{64}$ ]] || return 1
    [[ "$digest" == "$(hash_file "$dir/$file")" ]] || return 1
    lines=$((lines + 1))
  done < "$manifest"
  [[ "$lines" -eq "${#PLUGIN_FILES[@]}" ]] || return 1
  for name in "${PLUGIN_FILES[@]}"; do
    case "$seen" in
      *" $name "*) ;;
      *) return 1 ;;
    esac
  done
  return 0
}

latest_backup_id() {
  local dir name latest="" max=0 n
  for dir in "$backups_dir"/[0-9]*; do
    [[ -d "$dir" && ! -L "$dir" ]] || continue
    name="${dir##*/}"
    case "$name" in *[!0-9]*) continue ;; esac
    n=$((10#$name))
    if [[ $n -gt $max ]]; then max=$n; latest="$name"; fi
  done
  [[ -n "$latest" ]] || return 1
  printf '%s\n' "$latest"
}

next_backup_id() {
  local latest max=0
  if latest="$(latest_backup_id)"; then
    max=$((10#$latest))
  fi
  printf '%06d\n' $((max + 1))
}

create_backup() {
  local id="$backups_dir" idnum name
  ensure_state_dir
  mkdir -p "$backups_dir"
  chmod 0700 "$backups_dir"
  id="$(next_backup_id)"
  mkdir -m 0700 "$backups_dir/$id"
  for name in "${PLUGIN_FILES[@]}"; do
    cp "$target/$name" "$backups_dir/$id/$name"
    chmod 0600 "$backups_dir/$id/$name"
  done
  write_backup_manifest "$backups_dir/$id" || die "could not write backup manifest"
  BACKUP_PATH="$backups_dir/$id"
  BACKUP_NAME="$id"
}

validate_new_inputs() {
  validate_binary "$BINARY"
  validate_v34_db "$DB"
  validate_sources
  local semantic=""
  if [[ -n "$MODEL_DIR" || -n "$ORT_LIB" ]]; then
    require_absolute "$MODEL_DIR" "model directory"
    require_absolute "$ORT_LIB" "ONNX runtime"
    [[ -f "$MODEL_DIR/tokenizer.json" && -f "$MODEL_DIR/model_optimized.onnx" && -f "$ORT_LIB" ]] || die "missing local model or runtime"
    semantic="$(printf ',"model_dir":"%s","ort_lib":"%s"' "$MODEL_DIR" "$ORT_LIB")"
  fi
  expected_json="$(printf '{"binary":"%s","db":"%s","auto_capture":%s%s}' "$BINARY" "$DB" "$AUTO_CAPTURE" "$semantic")"
}

do_install() {
  validate_new_inputs
  check_not_legacy
  if [[ -e "$target" ]]; then
    [[ -f "$target/blood.json" ]] || die "refusing to overwrite unmanaged plugin at $target"
    [[ "$(cat "$target/blood.json")" == "$expected_json" ]] || die "Blood plugin is already installed with different settings; use upgrade"
    local same=1 name
    for name in "${PLUGIN_FILES[@]}"; do
      case "$name" in
        __init__.py) cmp -s "$SOURCE_PLUGIN/__init__.py" "$target/$name" || same=0 ;;
        plugin.yaml) cmp -s "$SOURCE_PLUGIN/plugin.yaml" "$target/$name" || same=0 ;;
        hermes_bridge.py) cmp -s "$SOURCE_BRIDGE" "$target/$name" || same=0 ;;
      esac
    done
    [[ $same == 1 ]] || die "Blood plugin is already installed from different source files; use upgrade"
    printf 'PASS install blood plugin (already current)\nprofile=%s\nplugin=%s\nactivated=false\n' "$HOME_DIR" "$target"
    return 0
  fi
  ensure_state_dir
  mkdir -p "$plugins_dir"
  chmod 0700 "$plugins_dir"
  local staged
  staged="$(make_temp_dir "$state_dir" stage)"
  STAGED="$staged"
  if ! write_plugin_snapshot "$staged"; then
    die "could not stage Blood plugin"
  fi
  if ! swap_target "$staged"; then
    die "could not install Blood plugin"
  fi
  write_marker
  printf 'PASS install blood plugin\nprofile=%s\nplugin=%s\nbinary=%s\ndb=%s\nauto_capture=%s\nactivated=false\n' \
    "$HOME_DIR" "$target" "$BINARY" "$DB" "$AUTO_CAPTURE"
}

do_backup() {
  check_not_legacy
  is_managed || die "no managed Blood plugin installation to back up at $target"
  create_backup
  printf 'PASS backup blood plugin\nprofile=%s\nbackup_id=%s\nbackup_path=%s\n' \
    "$HOME_DIR" "$BACKUP_NAME" "$BACKUP_PATH"
}

do_upgrade() {
  validate_new_inputs
  check_not_legacy
  is_managed || die "no managed Blood plugin installation to upgrade at $target"
  local staged
  staged="$(make_temp_dir "$state_dir" stage)"
  STAGED="$staged"
  if ! write_plugin_snapshot "$staged"; then
    die "could not stage Blood plugin upgrade"
  fi
  if files_identical "$staged"; then
    rm -rf "$staged"
    STAGED=""
    printf 'PASS upgrade blood plugin (already current)\nprofile=%s\nplugin=%s\nactivated=false\n' "$HOME_DIR" "$target"
    return 0
  fi
  create_backup
  if ! swap_target "$staged"; then
    die "could not switch to upgraded Blood plugin; previous plugin remains installed"
  fi
  printf 'PASS upgrade blood plugin\nprofile=%s\nplugin=%s\nbackup_id=%s\nbackup_path=%s\nbinary=%s\ndb=%s\nauto_capture=%s\nactivated=false\n' \
    "$HOME_DIR" "$target" "$BACKUP_NAME" "$BACKUP_PATH" "$BINARY" "$DB" "$AUTO_CAPTURE"
}

do_rollback() {
  check_not_legacy
  is_managed || die "no managed Blood plugin installation to roll back at $target"
  local id staged source
  if [[ -n "$BACKUP_ID" ]]; then
    case "$BACKUP_ID" in
      *[!0-9]*|'') die "--backup-id must be a numeric backup id" ;;
    esac
    id="$(printf '%06d' $((10#$BACKUP_ID)))"
  else
    id="$(latest_backup_id)" || die "no Blood plugin backup available for rollback"
  fi
  source="$backups_dir/$id"
  verify_backup "$source" || die "backup $id is missing or failed integrity verification"
  staged="$(make_temp_dir "$state_dir" stage)"
  STAGED="$staged"
  local name
  if ! (
    for name in "${PLUGIN_FILES[@]}"; do
      cp "$source/$name" "$staged/$name" || exit 1
      chmod 0600 "$staged/$name" || exit 1
    done
  ); then
    die "could not stage Blood plugin rollback"
  fi
  if ! swap_target "$staged"; then
    die "could not switch to Blood plugin backup $id; current plugin remains installed"
  fi
  rm -rf "$source"
  printf 'PASS rollback blood plugin\nprofile=%s\nplugin=%s\nrestored_from=%s\nactivated=false\n' \
    "$HOME_DIR" "$target" "$id"
}

case "$ACTION" in
  install) do_install ;;
  backup) do_backup ;;
  upgrade) do_upgrade ;;
  rollback) do_rollback ;;
esac
