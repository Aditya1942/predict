#!/usr/bin/env bash
# Install or remove the paper betting daemon as a systemd user service (Linux). It starts at boot and restarts if it
# dies. The macOS counterpart is scripts/paper-launchd.sh.
#   scripts/paper-systemd.sh install | uninstall | status
set -euo pipefail

UNIT="predict-paper.service"
UNIT_DIR="$HOME/.config/systemd/user"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"

case "${1:-}" in
install)
  UV="$(command -v uv)"
  mkdir -p "$UNIT_DIR" "$HOME/.predict"
  # RestartSec: Supabase's pooler blocks a client after repeated failed logins, so never retry fast
  cat >"$UNIT_DIR/$UNIT" <<UNIT
[Unit]
Description=predict paper betting daemon

[Service]
WorkingDirectory=$REPO
Environment="PATH=$(dirname "$UV"):$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin"
ExecStart="$UV" run predict paper run
Restart=always
RestartSec=60

[Install]
WantedBy=default.target
UNIT
  # without lingering, user services start at login instead of at boot
  [ "$(loginctl show-user "$(id -un)" -p Linger --value 2>/dev/null)" = yes ] || sudo loginctl enable-linger "$(id -un)"
  systemctl --user daemon-reload
  systemctl --user enable "$UNIT"
  systemctl --user restart "$UNIT"
  echo "installed: $UNIT_DIR/$UNIT"
  ;;
uninstall)
  systemctl --user disable --now "$UNIT" 2>/dev/null || true
  rm -f "$UNIT_DIR/$UNIT"
  systemctl --user daemon-reload
  echo "removed"
  ;;
status)
  systemctl --user status "$UNIT" --no-pager
  ;;
*)
  echo "usage: $0 install|uninstall|status" >&2
  exit 2
  ;;
esac
