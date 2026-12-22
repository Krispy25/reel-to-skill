"""Agent hooks and their setup (see agents.py for which agent gets which).

session start  -> `reel2skill hook session-start`: pulls new reels, starts decoding in
                  the background, and tells the agent (and you) what is waiting.
tool use       -> `reel2skill hook usage`: logs each skill the agent runs.
prompt submit  -> `reel2skill hook usage`: logs a /skill or $skill you type yourself.

Hooks must be fast and must never break the agent, so every error is swallowed.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import discover, inbox, tracker
from .config import Config

MARK = "reel_to_skill"


def _git_pull(cfg: Config) -> str:
    if not (cfg.data_home / ".git").exists() or not shutil.which("git"):
        return ""
    upstream = subprocess.run(["git", "-C", str(cfg.data_home), "rev-parse", "--abbrev-ref", "@{u}"],
                              capture_output=True, text=True, timeout=10)
    if upstream.returncode != 0:
        return ""  # no GitHub remote set up yet (iCloud-only users)
    try:
        res = subprocess.run(["git", "-C", str(cfg.data_home), "pull", "--ff-only", "--quiet"],
                             capture_output=True, text=True, timeout=20)
    except subprocess.TimeoutExpired:
        return "git pull timed out, so reels shared in the last few minutes may not show yet."
    if res.returncode != 0:
        return "git pull failed (local changes or no network), so new reels from your phone may not show yet."
    return ""


def background(cfg: Config, args: list[str], log_name: str) -> None:
    """Start `python -m reel_to_skill ...` detached, logging to .state/<log_name>."""
    cfg.state_dir.mkdir(parents=True, exist_ok=True)
    log = open(cfg.state_dir / log_name, "a", encoding="utf-8")
    log.write(f"\n--- {datetime.now(timezone.utc).isoformat()} {' '.join(args)}\n")
    log.flush()
    subprocess.Popen([sys.executable, "-m", "reel_to_skill", "--home", str(cfg.home), *args],
                     stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                     start_new_session=True, cwd=str(cfg.home))


def session_start(cfg: Config, payload: dict, spawn=background) -> dict | None:
    notes: list[str] = []
    if cfg.data["inbox"]["git_pull"]:
        problem = _git_pull(cfg)
        if problem:
            notes.append(problem)
    inbox.collect_external(cfg)

    waiting = inbox.pending(cfg)
    new = [i for i in waiting if i.status == "new"]
    ready = [i for i in waiting if i.status in ("decoded", "planned")]
    failed = [i for i in waiting if i.status == "failed"]
    if new and cfg.decoder("decode_on_start"):
        spawn(cfg, ["decode", "--all"], "decode.log")

    user_lines: list[str] = []
    if waiting:
        parts = []
        if ready:
            parts.append(f"{len(ready)} ready to plan")
        if new:
            parts.append(f"{len(new)} decoding now" if cfg.decoder("decode_on_start") else f"{len(new)} not decoded yet")
        if failed:
            parts.append(f"{len(failed)} failed to download")
        user_lines.append(f"Reel inbox: {', '.join(parts)}. Say \"check my reels\" or use {cfg.agent.call('reel-inbox')}.")

    if tracker.sharing_on(cfg) and tracker.summary_stale(cfg):
        spawn(cfg, ["share-usage", "now", "--push"], "share-usage.log")

    if tracker.report_due(cfg):
        user_lines.append(f"Your monthly skills report is due. Use {cfg.agent.call('skill-cleanup')} to see what you use and what you could remove.")

    if discover.due(cfg):
        spawn(cfg, ["discover", "run"], "discover.log")
    if discover.unseen(cfg):
        user_lines.append(f"New skill picks from GitHub are ready. Use {cfg.agent.call('skill-finder')} to see the top 5 for you.")

    if not user_lines and not notes:
        return None
    context = ("reel-to-skill status (from a session-start hook; mention it to the user once, briefly, "
               "and do nothing else about it unless they ask):\n- " + "\n- ".join(user_lines + notes))
    return {"systemMessage": " ".join(user_lines + notes),
            "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": context}}


SKILL_FILE_RE = re.compile(r"skills/([A-Za-z0-9_.:-]+)/SKILL\.md")
MENTION_RE = re.compile(r"(?:^|\s)[/$]([A-Za-z0-9][A-Za-z0-9_.:-]*)")


def usage(cfg: Config, payload: dict) -> None:
    """Log a skill use from any agent's hook payload."""
    session = str(payload.get("session_id", ""))
    tool = payload.get("tool_name")
    if tool:
        tool_input = payload.get("tool_input") or {}
        if tool == "Skill":  # Claude Code's skill tool
            name = tool_input.get("skill") or tool_input.get("command") or tool_input.get("name")
            if name:
                tracker.log_use(cfg, str(name).lstrip("/"), "agent", session)
            return
        # Agents without a skill event (Codex): a shell command that reads a SKILL.md.
        text = json.dumps(tool_input) if not isinstance(tool_input, str) else tool_input
        known = {tracker.short_name(s.name): s.name for s in tracker.inventory(cfg)}
        for folder in dict.fromkeys(SKILL_FILE_RE.findall(text)):
            if tracker.short_name(folder) in known:
                tracker.log_use(cfg, folder, "agent", session)
        return
    prompt = str(payload.get("prompt", ""))
    words = MENTION_RE.findall(prompt)
    if not words:
        return
    known = {tracker.short_name(s.name) for s in tracker.inventory(cfg)}
    for word in dict.fromkeys(words):
        if tracker.short_name(word) in known:
            tracker.log_use(cfg, word, "typed", session)


# ---------------------------------------------------------------- settings.json


def hook_entries(cfg: Config, python: str) -> dict:
    return cfg.agent.hook_entries(python, cfg.home)


def _strip_ours(groups: list) -> list:
    out = []
    for group in groups:
        hooks = [h for h in group.get("hooks", []) if MARK not in str(h.get("command", ""))]
        if hooks:
            out.append(dict(group, hooks=hooks))
    return out


def install_hooks(settings_path: Path, entries: dict) -> Path | None:
    """Merge our hooks into the agent's hooks file, keeping everything else. Backs up first."""
    data = {}
    backup = None
    if settings_path.exists():
        raw = settings_path.read_text(encoding="utf-8")
        data = json.loads(raw) if raw.strip() else {}
        backup = settings_path.with_name(settings_path.name + f".bak-{datetime.now().strftime('%Y%m%d-%H%M%S')}")
        backup.write_text(raw, encoding="utf-8")
    hooks = data.setdefault("hooks", {})
    for event, groups in entries.items():
        hooks[event] = _strip_ours(hooks.get(event, [])) + groups
    settings_path.parent.mkdir(parents=True, exist_ok=True)
    settings_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return backup


def uninstall_hooks(settings_path: Path) -> bool:
    if not settings_path.exists():
        return False
    data = json.loads(settings_path.read_text(encoding="utf-8") or "{}")
    hooks = data.get("hooks", {})
    changed = False
    for event in list(hooks):
        kept = _strip_ours(hooks[event])
        if kept != hooks[event]:
            changed = True
        if kept:
            hooks[event] = kept
        else:
            del hooks[event]
    if not hooks:
        data.pop("hooks", None)
    settings_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return changed
