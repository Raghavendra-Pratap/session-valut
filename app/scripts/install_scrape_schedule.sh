#!/usr/bin/env bash
# Install a macOS LaunchAgent that scrapes Cursor into the vault hourly.
# Linux: see printed cron line.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VAULT="${SESSION_VAULT:-$HOME/session-vault}"
PYTHON="${PYTHON:-$(command -v python3)}"
LABEL="com.sessionvault.scrape"
PLIST_DIR="$HOME/Library/LaunchAgents"
PLIST="$PLIST_DIR/$LABEL.plist"
LOG_OUT="$VAULT/meta/scrape-cron.log"
LOG_ERR="$VAULT/meta/scrape-cron.err"
INTERVAL="${SCRAPE_INTERVAL_SEC:-3600}"

mkdir -p "$VAULT/meta" "$PLIST_DIR"

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "Non-macOS: add a cron entry instead, e.g.:"
  echo "  0 * * * * SESSION_VAULT=$VAULT $PYTHON $ROOT/scripts/scrape_cursor.py --all >>$LOG_OUT 2>>$LOG_ERR"
  echo "  5 * * * * SESSION_VAULT=$VAULT $PYTHON $ROOT/scripts/link_products.py >>$LOG_OUT 2>>$LOG_ERR"
  exit 0
fi

# Unload previous
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl unload "$PLIST" 2>/dev/null || true

cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>$PYTHON</string>
    <string>$ROOT/scripts/scrape_and_link.sh</string>
  </array>
  <key>EnvironmentVariables</key>
  <dict>
    <key>SESSION_VAULT</key>
    <string>$VAULT</string>
    <key>PATH</key>
    <string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string>
  </dict>
  <key>StartInterval</key>
  <integer>$INTERVAL</integer>
  <key>RunAtLoad</key>
  <true/>
  <key>StandardOutPath</key>
  <string>$LOG_OUT</string>
  <key>StandardErrorPath</key>
  <string>$LOG_ERR</string>
  <key>WorkingDirectory</key>
  <string>$ROOT</string>
</dict>
</plist>
EOF

chmod +x "$ROOT/scripts/scrape_and_link.sh"
launchctl bootstrap "gui/$(id -u)" "$PLIST" 2>/dev/null || launchctl load "$PLIST"

echo "Installed $PLIST"
echo "Interval: ${INTERVAL}s  vault: $VAULT"
echo "Logs: $LOG_OUT"
echo "Unload: launchctl bootout gui/\$(id -u)/$LABEL"
