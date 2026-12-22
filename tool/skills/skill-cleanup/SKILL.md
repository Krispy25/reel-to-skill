---
name: skill-cleanup
description: Monthly skills report and cleanup. Use when the user asks how many skills they have, which they use most, which they never use, which repeat each other, wants to tidy or remove skills, wants their skills dashboard, or when the session-start note says the monthly skills report is due. Removes nothing without the user's yes.
---

# Skill cleanup

A hook logs every time a skill runs (to `usage/<machine>.jsonl` in the user's private data repo). For agents without hooks, the user can log uses with `reel2skill log-use <skill>`. This skill turns that log into a short report and helps the user remove what they don't need.

If `reel2skill` is not on PATH, use `<tool repo>/.venv/bin/reel2skill`, where `<tool repo>` is the folder this skill's link points into, three levels up.

## The dashboard

If the user wants to see it rather than read it, run `reel2skill dashboard --open`. It builds one local HTML page (no internet needed) with most-used skills, day-by-day activity, never-used skills, repeats, the reel inbox and recent installs.

## Steps

1. Run `reel2skill report --json`. It lists:
   - `skill_count` and where skills come from (`library` = the user's repo, `personal` = loose in the agent's skills folder, `plugin`, `tool` = reel-to-skill's own),
   - `most_used`, `never_used`, `not_used_lately`, `duplicates` (same name, near-same name, or descriptions that overlap).
   Usage is only logged from the day the hooks were set up, so a "never used" skill may simply be new; check its `added` date before suggesting removal.
2. Tell the user, briefly:
   - how many skills they have,
   - their top 3 by use,
   - the skills they've never used or not used lately,
   - any repeats, and which of each pair they use more.
3. Suggest what to remove, with a one-line reason each, and ask which ones they want gone. Don't remove anything until they name it or clearly agree to your list.
4. For each skill they approve:
   - **In their repo (`library`):** `reel2skill remove <name> --yes --reason "<why>"`. This deletes `skills/<name>/`, its link in the agent's skills folder, and logs how to undo it.
   - **Loose in the agent's skills folder (`personal`):** offer `reel2skill adopt <name>` to move it into the repo first (then remove it, or keep it tracked). Don't delete files outside the repo yourself unless the user asks for that exact folder.
   - **From a plugin:** tell them how their agent removes that plugin (often a command they type inside the agent). Removing a plugin removes all its skills, so say which others go with it.
   - **reel-to-skill's own skills (`tool`):** never suggest removing these.
5. Save the report and reset the monthly reminder: `reel2skill report --write`, then `reel2skill sync -m "Monthly skills report"` (this also commits removals and the usage log).
6. Tell them what was removed and that `git log` in their repo can bring any of it back.
