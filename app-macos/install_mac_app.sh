#!/bin/bash
# Install Cortex as a real macOS app: native window, menu-bar item, local server,
# sandbox prune, and the in-app collector. Everything stays on 127.0.0.1.
set -euo pipefail

SRC_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP_DIR="${CORTEX_APP_DIR:-$HOME/Cortex}"
APPS_DIR="${CORTEX_APPS_DIR:-$HOME/Applications}"
PORT="${CORTEX_APP_PORT:-8787}"
APP="$APPS_DIR/Cortex.app"
PLIST="$HOME/Library/LaunchAgents/com.jacoby.cortex.app.plist"
UI_PLIST="$HOME/Library/LaunchAgents/com.jacoby.cortex.ui.plist"
LABEL="com.jacoby.cortex.app"
UI_LABEL="com.jacoby.cortex.ui"
LOG_DIR="$HOME/Library/Logs/cortex"
LSREGISTER="/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister"

fail() { printf 'FAILED: %s\n' "$*" >&2; exit 1; }

find_python() {
  if [[ -n "${CORTEX_PYTHON:-}" ]]; then printf '%s' "$CORTEX_PYTHON"; return; fi
  local candidate
  for candidate in /opt/homebrew/bin/python3 /usr/local/bin/python3 "$(command -v python3 || true)"; do
    [[ -n "$candidate" && -x "$candidate" ]] || continue
    if "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)' 2>/dev/null; then
      printf '%s' "$candidate"
      return
    fi
  done
  return 1
}

PYTHON="$(find_python)" || fail "Python 3.10+ is required. Set CORTEX_PYTHON."
command -v swiftc >/dev/null 2>&1 || fail "swiftc is required (Xcode Command Line Tools)."
command -v iconutil >/dev/null 2>&1 || fail "iconutil is required (macOS)."

mkdir -p "$APP_DIR/app" "$APP_DIR/sandbox" "$APP_DIR/sources" "$APPS_DIR" "$LOG_DIR" "$HOME/Library/LaunchAgents"

# Back up the installed app and launch agent before replacing anything.
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
BACKUP="$APP_DIR/backup/$STAMP"
mkdir -p "$BACKUP"
if [[ -d "$APP" ]]; then cp -a "$APP" "$BACKUP/Cortex.app"; fi
for file in "$PLIST" "$UI_PLIST"; do
  if [[ -f "$file" ]]; then cp "$file" "$BACKUP/"; fi
done
printf '1/7 backed up the previous install to %s\n' "$BACKUP"

# One UI source: app/ in the checkout. app-macos/ no longer carries copies.
rm -rf "$APP_DIR/app"
cp -R "$SRC_ROOT/app" "$APP_DIR/app"
cp "$SRC_ROOT/app-macos/server.py" "$APP_DIR/server.py"
cp "$SRC_ROOT/app-macos/collector.py" "$APP_DIR/collector.py"
cp "$SRC_ROOT/app-macos/prune_service.py" "$APP_DIR/prune_service.py"
printf '2/7 copied the app and server\n'

# A venv with the real engine, so prune and ingest use the tested package.
if [[ ! -x "$APP_DIR/venv/bin/python" ]]; then
  "$PYTHON" -m venv "$APP_DIR/venv" || fail "could not create $APP_DIR/venv"
fi
"$APP_DIR/venv/bin/python" -m pip install --quiet --disable-pip-version-check --no-deps --force-reinstall "$SRC_ROOT" \
  || fail "could not install the Cortex package into the app venv"
"$APP_DIR/venv/bin/python" -c 'import cortex, cortex.macos_ingest, cortex.cascade_prune' \
  || fail "the app venv cannot import the Cortex engine"
printf '3/7 installed the engine into %s\n' "$APP_DIR/venv"

# The 839 MB snapshot is never replaced by this installer.
if [[ ! -f "$APP_DIR/cortex.db" ]]; then
  if [[ -n "${CORTEX_SNAPSHOT:-}" && -f "${CORTEX_SNAPSHOT}" ]]; then
    mkdir -p "$APP_DIR"
    sqlite3 "${CORTEX_SNAPSHOT}" ".backup '$APP_DIR/cortex.db'" \
      || fail "could not copy the snapshot with sqlite3 .backup"
    printf '4/7 copied the snapshot from %s\n' "$CORTEX_SNAPSHOT"
  else
    fail "no snapshot at $APP_DIR/cortex.db. Set CORTEX_SNAPSHOT=/path/to/snapshot.db."
  fi
else
  printf '4/7 kept the existing snapshot at %s\n' "$APP_DIR/cortex.db"
fi

# Build the Swift window + status item, and the .icns from B · orbit.
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
swiftc -O -swift-version 5 -framework Cocoa -framework WebKit \
  "$SRC_ROOT/app-macos/CortexApp.swift" -o "$APP/Contents/MacOS/Cortex" \
  || fail "could not compile the native app"
swiftc -O "$SRC_ROOT/app-macos/make_icon.swift" -o "$APP_DIR/make_icon" \
  || fail "could not compile the icon generator"
"$APP_DIR/make_icon" "$APP_DIR/Cortex-1024.png" || fail "could not render the icon"

ICONSET="$APP_DIR/Cortex.iconset"
rm -rf "$ICONSET"; mkdir -p "$ICONSET"
for spec in 16:16 32:32 128:128 256:256 512:512; do
  px="${spec%%:*}"; name="${spec##*:}"
  sips -z "$px" "$px" "$APP_DIR/Cortex-1024.png" --out "$ICONSET/icon_${name}x${name}.png" >/dev/null
  sips -z "$((px * 2))" "$((px * 2))" "$APP_DIR/Cortex-1024.png" --out "$ICONSET/icon_${name}x${name}@2x.png" >/dev/null
done
sips -z 1024 1024 "$APP_DIR/Cortex-1024.png" --out "$ICONSET/icon_512x512@2x.png" >/dev/null
iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/Cortex.icns" || fail "could not build Cortex.icns"
cp "$APP_DIR/Cortex-1024.png" "$APP/Contents/Resources/Cortex-1024.png"

cat > "$APP/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>Cortex</string>
  <key>CFBundleDisplayName</key><string>Cortex</string>
  <key>CFBundleIdentifier</key><string>com.jacoby.cortex</string>
  <key>CFBundleShortVersionString</key><string>2.0.0</string>
  <key>CFBundleVersion</key><string>20</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleExecutable</key><string>Cortex</string>
  <key>CFBundleIconFile</key><string>Cortex</string>
  <key>LSMinimumSystemVersion</key><string>13.0</string>
  <key>LSApplicationCategoryType</key><string>public.app-category.productivity</string>
  <key>LSUIElement</key><false/>
  <key>LSMultipleInstancesProhibited</key><true/>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSAppTransportSecurity</key><dict>
    <key>NSAllowsLocalNetworking</key><true/>
  </dict>
</dict></plist>
EOF
printf 'APPL????' > "$APP/Contents/PkgInfo"
plutil -lint "$APP/Contents/Info.plist" >/dev/null || fail "invalid Info.plist"
printf '5/7 built %s\n' "$APP"

# Server launch agent: explicit interpreters, no inherited PATH, KeepAlive.
cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array>
    <string>$APP_DIR/venv/bin/python</string><string>$APP_DIR/server.py</string>
  </array>
  <key>EnvironmentVariables</key><dict>
    <key>CORTEX_APP_DIR</key><string>$APP_DIR</string>
    <key>CORTEX_APP_STATIC</key><string>$APP_DIR/app</string>
    <key>CORTEX_APP_DB</key><string>$APP_DIR/cortex.db</string>
    <key>CORTEX_APP_PORT</key><string>$PORT</string>
    <key>PYTHONUNBUFFERED</key><string>1</string>
    <key>PATH</key><string>/usr/bin:/bin:/usr/sbin:/sbin</string>
  </dict>
  <key>WorkingDirectory</key><string>$APP_DIR</string>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ProcessType</key><string>Background</string>
  <key>StandardOutPath</key><string>$LOG_DIR/app.log</string>
  <key>StandardErrorPath</key><string>$LOG_DIR/app.err.log</string>
</dict></plist>
EOF

cat > "$UI_PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$UI_LABEL</string>
  <key>ProgramArguments</key><array>
    <string>$APP/Contents/MacOS/Cortex</string>
  </array>
  <key>EnvironmentVariables</key><dict>
    <key>CORTEX_APP_PORT</key><string>$PORT</string>
  </dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><dict><key>SuccessfulExit</key><false/></dict>
  <key>ThrottleInterval</key><integer>5</integer>
  <key>ProcessType</key><string>Interactive</string>
  <key>LimitLoadToSessionType</key><string>Aqua</string>
  <key>StandardOutPath</key><string>$LOG_DIR/ui.log</string>
  <key>StandardErrorPath</key><string>$LOG_DIR/ui.err.log</string>
</dict></plist>
EOF

plutil -lint "$PLIST" >/dev/null || fail "invalid server plist"
plutil -lint "$UI_PLIST" >/dev/null || fail "invalid UI plist"
if [[ "${CORTEX_INSTALL_NO_LAUNCHD:-0}" == "1" ]]; then
  printf '6/7 skipped launch agents (dev install)\n'
  printf 'dev install: %s\n' "$APP"
  printf 'run: CORTEX_APP_DIR=%s CORTEX_APP_STATIC=%s/app CORTEX_APP_DB=%s/cortex.db CORTEX_APP_PORT=%s %s/venv/bin/python %s/server.py\n' \
    "$APP_DIR" "$APP_DIR" "$APP_DIR" "$PORT" "$APP_DIR" "$APP_DIR"
  exit 0
fi
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootout "gui/$(id -u)/$UI_LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
# Let the server bind before the brain window loads, so login never shows a dead page.
for _ in $(seq 1 40); do
  if curl -sf -o /dev/null --max-time 1 "http://127.0.0.1:$PORT/api/health"; then break; fi
  sleep 0.25
done
launchctl bootstrap "gui/$(id -u)" "$UI_PLIST" 2>/dev/null || true
printf '6/7 installed launch agents\n'

# LaunchServices + Spotlight metadata.
"$LSREGISTER" -f "$APP" 2>/dev/null || true
mdimport "$APP" >/dev/null 2>&1 || true
touch "$APP"

printf '7/7 waiting for the local server…\n'
for _ in $(seq 1 40); do
  if curl -sf -o /dev/null --max-time 1 "http://127.0.0.1:$PORT/api/health"; then break; fi
  sleep 0.5
done
if ! curl -sf --max-time 2 "http://127.0.0.1:$PORT/api/health" >/dev/null; then
  tail -20 "$LOG_DIR/app.err.log" >&2 || true
  fail "the server did not answer on 127.0.0.1:$PORT"
fi

echo "installed: $APP"
echo "snapshot : $APP_DIR/cortex.db"
echo "logs     : $LOG_DIR/app.log"
echo "open it  : open -a Cortex"
echo "Full Disk Access: add $APP_DIR/venv/bin/python in System Settings → Privacy & Security → Full Disk Access."
