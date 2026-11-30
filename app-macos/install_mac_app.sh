#!/bin/bash
# Install Cortex as a real macOS app: local server + Dock-able bundle + launchd keep-alive.
set -eu
SRC="http://100.98.212.119:8799"
DIR="$HOME/Cortex"
PLIST="$HOME/Library/LaunchAgents/com.jacoby.cortex.app.plist"
LABEL="com.jacoby.cortex.app"

mkdir -p "$DIR/app" "$HOME/Library/Logs/cortex" "$HOME/Library/LaunchAgents" "$HOME/Applications"

echo "1/5 downloading the app…"
curl -fsSL "$SRC/server.py" -o "$DIR/server.py"
for f in index.html app.css app.js favicon.svg fixtures.json; do
  curl -fsSL "$SRC/app/$f" -o "$DIR/app/$f"
done

echo "2/5 downloading the memory snapshot (839 MB, one time)…"
if [ ! -f "$DIR/cortex.db" ]; then
  curl -fL --progress-bar "$SRC/cortex.db" -o "$DIR/cortex.db"
else
  echo "   snapshot already present"
fi
sqlite3 "$DIR/cortex.db" "PRAGMA integrity_check; SELECT COUNT(*) FROM memories;" | sed 's/^/   /'

echo "3/5 launchd keep-alive…"
cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array>
    <string>/usr/bin/python3</string><string>$DIR/server.py</string>
  </array>
  <key>EnvironmentVariables</key><dict>
    <key>CORTEX_APP_DIR</key><string>$DIR</string>
    <key>CORTEX_APP_PORT</key><string>8787</string>
  </dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>$HOME/Library/Logs/cortex/app.log</string>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/cortex/app.err.log</string>
</dict></plist>
EOF
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
sleep 2

echo "4/5 app bundle…"
APP="$HOME/Applications/Cortex.app"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$DIR/app/favicon.svg" "$APP/Contents/Resources/cortex.svg" 2>/dev/null || true
cat > "$APP/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>Cortex</string>
  <key>CFBundleIdentifier</key><string>com.jacoby.cortex</string>
  <key>CFBundleVersion</key><string>1.0</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleExecutable</key><string>cortex</string>
  <key>LSUIElement</key><false/>
</dict></plist>
EOF
cat > "$APP/Contents/MacOS/cortex" <<'EOF'
#!/bin/bash
# Open Cortex in an app window (no URL bar, no tabs) once the local server answers.
for _ in $(seq 1 40); do
  curl -sf -o /dev/null --max-time 1 http://127.0.0.1:8787/ && break
  sleep 0.25
done
if [ -d "/Applications/Google Chrome.app" ]; then
  exec "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
    --app=http://127.0.0.1:8787/ --user-data-dir="$HOME/Cortex/chrome-profile" --no-first-run
fi
exec /usr/bin/open -a Safari http://127.0.0.1:8787/
EOF
chmod +x "$APP/Contents/MacOS/cortex"

echo "5/5 checking…"
sleep 1
curl -s -o /dev/null -w "   app http: %{http_code}\n" --max-time 5 http://127.0.0.1:8787/
curl -s --max-time 5 http://127.0.0.1:8787/api/summary | head -c 120; echo
echo
echo "installed: $APP"
echo "open it with: open -a Cortex   (or Spotlight → Cortex)"
