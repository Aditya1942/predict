#!/usr/bin/env bash
# Install or remove the paper betting daemon as a launchd agent (macOS). It restarts the daemon if it dies.
#   scripts/paper-launchd.sh install | uninstall | status
set -euo pipefail

LABEL="local.predict.paper"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
UV="$(command -v uv)"

case "${1:-}" in
install)
  mkdir -p "$HOME/Library/LaunchAgents" "$HOME/.predict"
  cat >"$PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array><string>$UV</string><string>run</string><string>predict</string><string>paper</string><string>run</string></array>
  <key>WorkingDirectory</key><string>$REPO</string>
  <key>EnvironmentVariables</key>
  <dict><key>PATH</key><string>$(dirname "$UV"):/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin</string></dict>
  <key>KeepAlive</key><true/>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>$HOME/.predict/paper.launchd.log</string>
  <key>StandardErrorPath</key><string>$HOME/.predict/paper.launchd.log</string>
</dict>
</plist>
PLIST
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$PLIST"
  echo "installed: $PLIST"
  echo
  echo "Your Mac must be awake for Time Points to run. A sleeping Mac makes them Missed (reason 'late')."
  echo "Either keep it awake while plugged in (System Settings > Battery > Options > Prevent automatic sleeping),"
  echo "or run this yourself, which needs your password:"
  echo "  sudo pmset -c sleep 0"
  ;;
uninstall)
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  rm -f "$PLIST"
  echo "removed"
  ;;
status)
  launchctl print "gui/$(id -u)/$LABEL" 2>/dev/null | grep -E "state|pid|last exit" || echo "not loaded"
  ;;
*)
  echo "usage: $0 install|uninstall|status" >&2
  exit 2
  ;;
esac
