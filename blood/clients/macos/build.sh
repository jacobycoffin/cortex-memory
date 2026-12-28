#!/bin/sh
set -eu
cd "$(dirname "$0")"
dest=${1:?provide an unused absolute destination ending in .app}
case "$dest" in /*.app) ;; *) exit 2;; esac
mkdir "$dest"
mkdir -p "$dest/Contents/MacOS"
xcrun swiftc -parse-as-library Operator.swift Cortex.swift -o "$dest/Contents/MacOS/Cortex"
cat > "$dest/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>local.cortex.Operator</string>
<key>CFBundleExecutable</key><string>Cortex</string>
<key>CFBundleName</key><string>Cortex</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleVersion</key><string>1</string>
</dict></plist>
PLIST
plutil -lint "$dest/Contents/Info.plist"
codesign --force --sign - "$dest"
codesign --verify --strict "$dest"
