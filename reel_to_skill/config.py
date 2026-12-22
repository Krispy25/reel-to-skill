"""Settings and paths.

Two places matter:
- **the tool repo** (`home`): this code. It can be public; nothing personal is written here
  unless you choose the one-repo setup.
- **your data repo** (`data_home`): a private repo for your inbox, plans, skills library,
  usage log and summary, reports and install log. Set it with `reel2skill init-data`.
  If none is set, the tool repo doubles as the data repo (the one-repo setup).

Settings are read in this order, later ones winning:
1. `<tool repo>/reel2skill.toml`        defaults that ship with the tool
2. `<data repo>/reel2skill.toml`        your personal settings, shared by your computers
3. `~/.config/reel2skill/config.toml`   this computer only: where the data repo is, which agent
   (override the path with REEL2SKILL_CONFIG)
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

DEFAULTS = {
    "repos": {"data_dir": "", "data_github": "", "data_in_tool_repo": False},
    "inbox": {"dirs": ["inbox"], "git_pull": True},
    "decoder": {
        "whisper_model": "small",
        "language": "auto",
        "frames": 6,
        "ocr": "auto",
        "cookies_from_browser": "",
        "decode_on_start": True,
        "handoff_also_decode_video": False,
    },
    "agent": {"name": "auto", "headless_command": ""},
    "skills": {"dir": "skills", "link_dir": ""},
    "tracker": {"report_every_days": 30, "stale_days": 45, "duplicate_threshold": 0.55, "share_summary": False},
}

PERSONAL_DIRS = ("inbox", "plans", "skills", "usage", "reports")
PERSONAL_FILES = ("install-log.jsonl",)


def find_home() -> Path:
    """The tool repo. REEL2SKILL_HOME wins, else the folder this package lives in."""
    env = os.environ.get("REEL2SKILL_HOME")
    if env:
        return Path(env).expanduser().resolve()
    return Path(__file__).resolve().parent.parent


def local_config_path() -> Path:
    env = os.environ.get("REEL2SKILL_CONFIG")
    return Path(env).expanduser() if env else Path("~/.config/reel2skill/config.toml").expanduser()


def _merge(base: dict, extra: dict) -> dict:
    out = {k: (dict(v) if isinstance(v, dict) else v) for k, v in base.items()}
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def _read(path: Path) -> dict:
    if not path.is_file():
        return {}
    with path.open("rb") as fh:
        return tomllib.load(fh)


@dataclass
class Config:
    home: Path
    data: dict = field(default_factory=dict)
    data_home: Path | None = None

    @classmethod
    def load(cls, home: Path | None = None) -> "Config":
        home = home or find_home()
        tool = _read(home / "reel2skill.toml")
        local = _read(local_config_path())
        first = _merge(_merge(DEFAULTS, tool), local)
        data_dir = first["repos"].get("data_dir", "")
        data_home = home
        if data_dir:
            p = Path(os.path.expandvars(data_dir)).expanduser()
            data_home = (p if p.is_absolute() else home / p).resolve()
        personal = _read(data_home / "reel2skill.toml") if data_home != home else {}
        data = _merge(_merge(_merge(DEFAULTS, tool), personal), local)
        return cls(home=home, data=data, data_home=data_home)

    def __post_init__(self):
        if self.data_home is None:
            self.data_home = self.home

    @property
    def separate_data(self) -> bool:
        return self.data_home.resolve() != self.home.resolve()

    @property
    def personal_config_path(self) -> Path:
        """Where personal settings are saved: the data repo's reel2skill.toml (or the tool's, in one-repo mode)."""
        return self.data_home / "reel2skill.toml"

    def _path(self, value: str, base: Path | None = None) -> Path:
        p = Path(os.path.expandvars(value)).expanduser()
        return p if p.is_absolute() else (base or self.data_home) / p

    def rel(self, path: Path) -> str:
        """A short path for messages: relative to the data repo or the tool repo."""
        for base in (self.data_home, self.home):
            try:
                return str(Path(path).resolve().relative_to(base.resolve()))
            except ValueError:
                continue
        return str(path)

    # inbox
    @property
    def inbox_dirs(self) -> list[Path]:
        return [self._path(d) for d in self.data["inbox"]["dirs"]]

    @property
    def repo_inbox(self) -> Path:
        return self.data_home / "inbox"

    @property
    def archive_dir(self) -> Path:
        return self.repo_inbox / "archive"

    @property
    def plans_dir(self) -> Path:
        return self.data_home / "plans"

    # work area for heavy files and local state (gitignored, never pushed)
    @property
    def work_dir(self) -> Path:
        return self.data_home / ".work"

    @property
    def state_dir(self) -> Path:
        return self.data_home / ".state"

    # skills
    @property
    def skills_dir(self) -> Path:
        return self._path(self.data["skills"]["dir"])

    @property
    def tool_skills_dir(self) -> Path:
        return self.home / "tool" / "skills"

    @property
    def agent(self):
        """The coding agent adapter in use ([agent] name; "auto" picks the one installed)."""
        from . import agents
        return agents.get(self.data["agent"].get("name", "auto"))

    @property
    def agent_skills_dir(self) -> Path:
        """Where the agent reads skills; ours are linked in here."""
        custom = self.data["skills"].get("link_dir") or self.data["skills"].get("claude_skills_dir", "")
        return self._path(custom) if custom else self.agent.skills_path()

    # logs
    @property
    def install_log(self) -> Path:
        return self.data_home / "install-log.jsonl"

    @property
    def usage_dir(self) -> Path:
        return self.data_home / "usage"

    @property
    def reports_dir(self) -> Path:
        return self.data_home / "reports"

    def decoder(self, key: str):
        return self.data["decoder"][key]

    def tracker(self, key: str):
        return self.data["tracker"][key]
