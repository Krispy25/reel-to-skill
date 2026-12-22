#!/usr/bin/env bash
# Turn off the scheduled plan run.
set -euo pipefail
LABEL="dev.reel-to-skill.plan"
MARK="# reel-to-skill scheduled plans"
if [ "$(uname)" = "Darwin" ]; then
  TARGET="$HOME/Library/LaunchAgents/$LABEL.plist"
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  if [ -f "$TARGET" ]; then mv "$TARGET" "$TARGET.off"; echo "Turned off (kept a copy at $TARGET.off)."; else echo "It wasn't on."; fi
else
  if crontab -l 2>/dev/null | grep -q -F "$MARK"; then
    crontab -l | grep -v -F "$MARK" | crontab -
    echo "Turned off (removed the reel-to-skill line from your crontab)."
  else
    echo "It wasn't on."
  fi
fi
