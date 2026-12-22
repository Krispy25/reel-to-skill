"""Set up a private data repo: your inbox, plans, skills library, usage, reports and install log.

The tool repo (this code) can then be public, or a plain clone of the public project,
while everything personal lives in a repo only you can see.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

from .config import PERSONAL_DIRS, PERSONAL_FILES, Config, local_config_path

GITIGNORE = """# Local only: decoded videos, frames and machine state
.work/
.state/
"""

README = """# My reel-to-skill data (private)

This private repo holds my personal reel-to-skill data. The tool itself lives in a
separate repo. Coding agents: read the tool repo's README for how this is used.

- `inbox/`             notes and links for shared reels (written by Muse, an iPhone Shortcut, or any agent)
- `inbox/archive/`     reels that were installed or skipped
- `plans/`             install plans waiting for my yes
- `skills/`            my skills library (linked into my agent's skills folder)
- `usage/summary.json` small usage summary for cloud runs (skill names, counts, dates only)
- `reports/`           monthly skills reports and skill-finder picks
- `install-log.jsonl`  every install and removal, with undo steps
- `reel2skill.toml`    my personal settings
"""

SETTINGS = """# Personal reel-to-skill settings. These override the tool's defaults.

[tracker]
# Keep usage/summary.json here for cloud runs (skill names, counts and dates only).
share_summary = false
"""


def set_local(key_section: str, key: str, value: str) -> Path:
    """Write one string setting into this computer's local config."""
    path = local_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    line = f'{key} = "{value}"'
    block = re.search(rf"^\[{key_section}\]\n(.*?)(?=^\[|\Z)", text, re.M | re.S)
    if block and re.search(rf"^{key}\s*=", block.group(1), re.M):
        body = re.sub(rf"^{key}\s*=.*$", line, block.group(1), count=1, flags=re.M)
        text = text[:block.start(1)] + body + text[block.end(1):]
    elif block:
        text = text[:block.end(1)].rstrip("\n") + f"\n{line}\n\n" + text[block.end(1):]
    else:
        text = text.rstrip("\n") + ("\n\n" if text else "") + f"[{key_section}]\n{line}\n"
    path.write_text(text, encoding="utf-8")
    return path


def init(cfg: Config, folder: Path, github: str = "", copy_existing: bool = False) -> list[str]:
    folder = folder.expanduser().resolve()
    if folder == cfg.home.resolve():
        raise ValueError("The data repo must be a different folder from the tool repo.")
    notes = []
    folder.mkdir(parents=True, exist_ok=True)
    for d in PERSONAL_DIRS:
        (folder / d).mkdir(exist_ok=True)
        if not any((folder / d).iterdir()):
            (folder / d / ".gitkeep").touch()
    (folder / "inbox" / "archive").mkdir(exist_ok=True)
    (folder / "inbox" / "archive" / ".gitkeep").touch()
    for name, text in ((".gitignore", GITIGNORE), ("README.md", README), ("reel2skill.toml", SETTINGS)):
        if not (folder / name).exists():
            (folder / name).write_text(text, encoding="utf-8")
    if copy_existing:
        copied = 0
        for d in PERSONAL_DIRS:
            src = cfg.home / d
            if src.is_dir():
                for f in src.rglob("*"):
                    if f.is_file() and f.name != ".gitkeep":
                        dest = folder / f.relative_to(cfg.home)
                        if not dest.exists():
                            dest.parent.mkdir(parents=True, exist_ok=True)
                            shutil.copy2(f, dest)
                            copied += 1
        for name in PERSONAL_FILES:
            if (cfg.home / name).exists() and not (folder / name).exists():
                shutil.copy2(cfg.home / name, folder / name)
                copied += 1
        notes.append(f"Copied {copied} personal file(s) from the tool repo. The originals are still there; "
                     "remove them from the tool repo yourself once you've checked the copy.")
    if not (folder / ".git").exists() and shutil.which("git"):
        subprocess.run(["git", "init", "-q", "-b", "main", str(folder)], check=False)
        notes.append(f"Made {folder} a git repo.")
    set_local("repos", "data_dir", str(folder))
    notes.append(f"This computer now keeps your data in {folder} (saved in {local_config_path()}).")
    if github:
        set_local("repos", "data_github", github)
        has_remote = subprocess.run(["git", "-C", str(folder), "remote"], capture_output=True, text=True).stdout.strip()
        if not has_remote:
            subprocess.run(["git", "-C", str(folder), "remote", "add", "origin", f"https://github.com/{github}.git"], check=False)
            notes.append(f"Set its remote to github.com/{github}.")
        notes.append(f"Create the private repo {github} on GitHub if it doesn't exist yet "
                     f"(`gh repo create {github} --private`), then push: git -C {folder} push -u origin main")
    else:
        notes.append("Next: create a private GitHub repo for it and add it as the remote, so your phone can reach the inbox. "
                     "Then run this again with --github owner/name, or set [repos] data_github.")
    return notes


def inbox_github(cfg: Config) -> str:
    """owner/name of the GitHub repo that holds the inbox, from settings or the data repo's remote."""
    configured = cfg.data["repos"].get("data_github", "")
    if configured:
        return configured
    try:
        url = subprocess.run(["git", "-C", str(cfg.data_home), "remote", "get-url", "origin"],
                             capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""
    m = re.search(r"github\.com[:/]([A-Za-z0-9-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?$", url)
    return m.group(1) if m else ""
