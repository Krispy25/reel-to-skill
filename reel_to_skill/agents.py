"""Adapters: how reel-to-skill plugs into each coding agent.

The core (inbox, decoder, handoffs, tracker, dashboard, finder, schedule) is the
same for every agent. An adapter only says:
- where the agent looks for skills (we link ours there),
- whether it has hooks, and how to register them,
- how to call a skill by name,
- how to run it unattended for the scheduled plan run.

Pick one in reel2skill.toml ([agent] name = "...") or with `reel2skill setup --agent ...`.
Formats were checked against each agent's own docs in December 2026; see agents/README.md.
"""

from __future__ import annotations

import os
import shlex
from dataclasses import dataclass, field
from pathlib import Path

MARK = "reel_to_skill"


@dataclass(frozen=True)
class Adapter:
    key: str
    label: str
    skills_dir: str            # where the agent reads user-level skills
    hooks_file: str = ""       # empty: the agent has no hooks we can use
    invoke_prefix: str = "/"   # how you call a skill by name in a prompt
    plugin_dirs: tuple = field(default_factory=tuple)
    notes: str = ""

    @property
    def has_hooks(self) -> bool:
        return bool(self.hooks_file)

    def skills_path(self) -> Path:
        return Path(os.path.expandvars(self.skills_dir)).expanduser()

    def hooks_path(self) -> Path | None:
        return Path(os.path.expandvars(self.hooks_file)).expanduser() if self.hooks_file else None

    def call(self, skill: str) -> str:
        return f"{self.invoke_prefix}{skill}"

    # ------------------------------------------------------------ hooks

    def hook_entries(self, python: str, home: Path) -> dict:
        base = f'"{python}" -m {MARK} --home "{home}" hook'
        if self.key == "claude-code":
            return {
                "SessionStart": [{"hooks": [{"type": "command", "command": f"{base} session-start", "timeout": 30}]}],
                "PreToolUse": [{"matcher": "Skill", "hooks": [{"type": "command", "command": f"{base} usage", "timeout": 10}]}],
                "UserPromptSubmit": [{"hooks": [{"type": "command", "command": f"{base} usage", "timeout": 10}]}],
            }
        if self.key == "codex":
            # Codex has no "skill used" event, so we watch shell reads of a SKILL.md and $skill mentions.
            return {
                "SessionStart": [{"matcher": "startup|resume", "hooks": [{"type": "command", "command": f"{base} session-start", "timeout": 30}]}],
                "PreToolUse": [{"matcher": "^Bash$", "hooks": [{"type": "command", "command": f"{base} usage", "timeout": 10}]}],
                "UserPromptSubmit": [{"hooks": [{"type": "command", "command": f"{base} usage", "timeout": 10}]}],
            }
        return {}

    # ------------------------------------------------------------ unattended run

    def headless(self, prompt: str, home: Path, r2s: str = "reel2skill", custom: str | list | None = None,
                 prompt_file: Path | None = None) -> list[str]:
        """The command for the scheduled plan run. It may only read, look things up and write plans."""
        if self.key == "claude-code":
            allowed = ["Read", "Glob", "Grep", "WebFetch", "WebSearch",
                       *(f"Bash({r2s} {c}:*)" for c in ("status", "show", "skills", "installs", "mark")),
                       "Write(plans/**)", "Edit(plans/**)"]
            denied = [f"Bash({r2s} {c}:*)" for c in ("remove", "sync", "log-install", "adopt")]
            return ["claude", "-p", prompt, "--allowedTools", *allowed, "--disallowedTools", *denied, "--max-turns", "60"]
        if self.key == "codex":
            # workspace-write: it can only write inside the repo, and its sandbox has no network for commands.
            return ["codex", "exec", "--sandbox", "workspace-write", "--skip-git-repo-check", "-C", str(home), prompt]
        if not custom:
            return []
        parts = shlex.split(custom) if isinstance(custom, str) else list(custom)
        return [p.replace("{prompt_file}", str(prompt_file or "")).replace("{repo}", str(home)) for p in parts]


ADAPTERS = {
    "claude-code": Adapter(
        key="claude-code", label="Claude Code", skills_dir="~/.claude/skills",
        hooks_file="~/.claude/settings.json", invoke_prefix="/", plugin_dirs=("~/.claude/plugins",),
        notes="Skills, hooks (SessionStart, PreToolUse on the Skill tool, UserPromptSubmit) and headless runs all supported."),
    "codex": Adapter(
        key="codex", label="OpenAI Codex CLI", skills_dir="~/.agents/skills",
        hooks_file="${CODEX_HOME}/hooks.json" if os.environ.get("CODEX_HOME") else "~/.codex/hooks.json",
        invoke_prefix="$",
        notes="Skills in ~/.agents/skills, hooks in ~/.codex/hooks.json (trust them once with /hooks). "
              "No event fires when a skill is used, so usage is logged from $skill mentions and shell reads of SKILL.md."),
    "agents": Adapter(
        key="agents", label="Any agent that reads ~/.agents/skills", skills_dir="~/.agents/skills",
        invoke_prefix="", notes="No hooks: run `reel2skill status` and `reel2skill log-use <skill>` yourself, "
                                "and set [agent] headless_command for the schedule."),
}
ALIASES = {"claude": "claude-code", "claudecode": "claude-code", "openai-codex": "codex", "codex-cli": "codex",
           "other": "agents", "generic": "agents", "gemini": "agents", "gemini-cli": "agents", "antigravity": "agents"}


def detect() -> str:
    """The first agent found on this computer, else the generic ~/.agents/skills adapter."""
    import shutil
    if shutil.which("claude") or Path("~/.claude").expanduser().is_dir():
        return "claude-code"
    if shutil.which("codex") or Path("~/.codex").expanduser().is_dir():
        return "codex"
    return "agents"


def get(name: str | None) -> Adapter:
    key = (name or "auto").strip().lower()
    if key in ("", "auto"):
        key = detect()
    key = ALIASES.get(key, key)
    if key not in ADAPTERS:
        raise ValueError(f"unknown agent {name!r}; choose one of: {', '.join(ADAPTERS)}")
    return ADAPTERS[key]
