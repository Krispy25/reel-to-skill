"""Commit and push your personal data (inbox, plans, skills, logs, reports) to your data repo.

Guard: personal data is only ever committed to the data repo. If no separate data repo is
set, it is committed to the tool repo only when `[repos] data_in_tool_repo = true` says
that's what you want (the one-repo setup). Otherwise nothing is committed and you're told
how to set up a private data repo. This keeps a public tool repo free of personal data.
"""

from __future__ import annotations

import subprocess

from .config import PERSONAL_DIRS, PERSONAL_FILES, Config

TRACKED = [*PERSONAL_DIRS, *PERSONAL_FILES, "reel2skill.toml"]

GUARD_MESSAGE = ("Not committing: no private data repo is set, so this would put your inbox, usage and plans "
                 "into the tool repo. Run `reel2skill init-data <folder>` to set up a private data repo, or set "
                 "[repos] data_in_tool_repo = true if this repo is private and you want one repo for everything.")


def _git(cfg: Config, *args: str, timeout: int = 60) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(cfg.data_home), *args], capture_output=True, text=True, timeout=timeout)


def allowed(cfg: Config) -> bool:
    return cfg.separate_data or bool(cfg.data["repos"].get("data_in_tool_repo"))


def _add(cfg: Config, paths: list[str]) -> None:
    # -f: the tool repo's .gitignore hides personal folders, so a one-repo setup must force them.
    force = [] if cfg.separate_data else ["-f"]
    _git(cfg, "add", "-A", *force, "--", *paths)


def _push(cfg: Config, notes: list[str]) -> list[str]:
    pull = _git(cfg, "pull", "--rebase", "--autostash", "--quiet", timeout=120)
    if pull.returncode != 0:
        notes.append("Pull before push failed: " + pull.stderr.strip()[:300])
        return notes
    res = _git(cfg, "push", "--quiet", timeout=120)
    notes.append("Pushed to GitHub." if res.returncode == 0 else "Push failed: " + res.stderr.strip()[:300])
    return notes


def sync_paths(cfg: Config, paths: list[str], message: str, push: bool = True) -> list[str]:
    """Commit (and push) only these paths, so a background job never sweeps in anything else."""
    if not (cfg.data_home / ".git").exists():
        return ["The data folder is not a git repo, so nothing was committed."]
    if not allowed(cfg):
        return [GUARD_MESSAGE]
    paths = [p for p in paths if (cfg.data_home / p).exists()]
    if not paths:
        return ["Nothing to commit."]
    _add(cfg, paths)
    if _git(cfg, "diff", "--cached", "--quiet", "--", *paths).returncode == 0:
        notes = ["Nothing new to commit."]
    else:
        res = _git(cfg, "commit", "-m", message, "--", *paths)
        if res.returncode != 0:
            return ["Commit failed: " + res.stderr.strip()[:300]]
        notes = ["Committed: " + message]
    other = [line for line in _git(cfg, "status", "--porcelain").stdout.splitlines()
             if not any(line[3:].startswith(p) for p in paths)]
    if other:
        notes.append("Left uncommitted (outside " + ", ".join(paths) + "): " + "; ".join(o[3:] for o in other[:10]))
    return _push(cfg, notes) if push else notes


def sync(cfg: Config, message: str, push: bool = True, only: list[str] | None = None) -> list[str]:
    return sync_paths(cfg, only or TRACKED, message, push=push)
