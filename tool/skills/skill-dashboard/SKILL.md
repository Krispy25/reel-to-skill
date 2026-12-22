---
name: skill-dashboard
description: Open the user's local skills dashboard. Use when the user asks to see their skills dashboard, which skills they use, how often, what they never use, or what's waiting in their reel inbox.
---

# Skill dashboard

1. Run `reel2skill dashboard --open`. It writes one local HTML page (`.state/dashboard.html` in the user's data repo, never pushed) and opens it in their browser. Nothing is sent anywhere. If no browser opens (a remote machine), give them the file path.
2. Then sum it up in two or three lines from `reel2skill report --json`: how many skills, the top 3 by use in the last 30 days, and how many are never used or repeat each other.
3. If they want to remove anything, follow the skill-cleanup skill. Nothing is removed without their yes.

If `reel2skill` is not on PATH, use `<tool repo>/.venv/bin/reel2skill`, where `<tool repo>` is the folder this skill's link points into, three levels up.
