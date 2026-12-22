#!/usr/bin/env bash
# Runs on a schedule (every 3 days by default, once you turn it on with install.sh).
# Pulls new reels, decodes them, and has your coding agent (run unattended) write
# install PLANS into plans/. It never installs anything: plans wait for your yes
# in your next session with the agent. Which agent: [agent] in reel2skill.toml.
#
# Run it by hand any time: ./schedule/plan-reels.sh
set -uo pipefail

REPO="${REEL2SKILL_HOME:-$(cd "$(dirname "$0")/.." && pwd)}"
cd "$REPO" || exit 1
export PATH="$REPO/.venv/bin:$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$HOME/.npm-global/bin:$PATH"
R2S="${REEL2SKILL_BIN:-reel2skill}"
mkdir -p .state
LOG=".state/plan.log"
exec >>"$LOG" 2>&1
echo
echo "=== $(date -u +%Y-%m-%dT%H:%M:%SZ) scheduled plan run"

# One run at a time (mkdir is atomic on macOS and Linux).
LOCK=".state/plan.lock"
if ! mkdir "$LOCK" 2>/dev/null; then
  if [ -n "$(find "$LOCK" -maxdepth 0 -mmin +240 2>/dev/null)" ]; then
    rmdir "$LOCK" 2>/dev/null; mkdir "$LOCK" || exit 0
  else
    echo "Another plan run is going; skipping."; exit 0
  fi
fi
trap 'rmdir "$LOCK" 2>/dev/null' EXIT

if ! command -v "$R2S" >/dev/null; then echo "reel2skill not found; run ./setup.sh first."; exit 1; fi

commit_plans() {
  # Commit only plans/ and inbox/ in your data repo. Anything else is left for you to look at.
  "$R2S" sync --only plans inbox -m "$1"
}

"$R2S" pull
"$R2S" decode --all || echo "Some reels failed to decode; see reel2skill status."

READY="$("$R2S" status --json | python3 -c 'import json,sys; print(sum(1 for r in json.load(sys.stdin) if r.get("status")=="decoded"))')"
if [ "${READY:-0}" = "0" ]; then
  echo "No decoded reels waiting for a plan."
  commit_plans "Scheduled run: inbox update"
  exit 0
fi
echo "$READY reel(s) need a plan."

# The agent may only read, look things up, run a few reel2skill commands and write
# inside plans/ (see reel_to_skill/agents.py for each agent's limits).
"$R2S" run-plans
echo "agent run exited with $?"

commit_plans "Scheduled run: install plans for new reels"
exit 0
