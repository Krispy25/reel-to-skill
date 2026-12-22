#!/usr/bin/env bash
# Turn on the scheduled plan run. Off until you run this.
#   ./schedule/install.sh               every 3 days
#   ./schedule/install.sh --every-days 7
#   ./schedule/install.sh --print       show what would be installed, change nothing
# Turn it off again with ./schedule/uninstall.sh
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
DAYS=3; PRINT=0
while [ $# -gt 0 ]; do
  case "$1" in
    --every-days) DAYS="$2"; shift 2 ;;
    --print) PRINT=1; shift ;;
    *) echo "unknown option: $1"; exit 1 ;;
  esac
done
case "$DAYS" in ''|*[!0-9]*) echo "--every-days needs a whole number"; exit 1 ;; esac
[ "$DAYS" -ge 1 ] || { echo "--every-days must be at least 1"; exit 1; }
SCRIPT="$REPO/schedule/plan-reels.sh"
LABEL="dev.reel-to-skill.plan"
MARK="# reel-to-skill scheduled plans"

plist() {
  cat <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array><string>/bin/bash</string><string>$SCRIPT</string></array>
  <key>StartInterval</key><integer>$((DAYS * 86400))</integer>
  <key>RunAtLoad</key><false/>
  <key>StandardOutPath</key><string>$REPO/.state/launchd.log</string>
  <key>StandardErrorPath</key><string>$REPO/.state/launchd.log</string>
</dict>
</plist>
PLIST
}
cronline() { echo "0 9 */$DAYS * * /bin/bash \"$SCRIPT\" $MARK"; }

if [ "$(uname)" = "Darwin" ]; then
  TARGET="$HOME/Library/LaunchAgents/$LABEL.plist"
  if [ $PRINT = 1 ]; then echo "Would write $TARGET:"; plist; exit 0; fi
  mkdir -p "$HOME/Library/LaunchAgents" "$REPO/.state"
  plist > "$TARGET"
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$TARGET"
  echo "Scheduled: install plans every $DAYS day(s) while you're logged in (macOS launchd)."
else
  if [ $PRINT = 1 ]; then echo "Would add this line to your crontab:"; cronline; exit 0; fi
  { crontab -l 2>/dev/null | grep -v -F "$MARK" || true; cronline; } | crontab -
  echo "Scheduled: install plans every $DAYS day(s) at 9:00 (cron)."
fi
echo "It only writes plans into plans/. Nothing is installed without your yes."
echo "Log: $REPO/.state/plan.log   Turn off: ./schedule/uninstall.sh"
