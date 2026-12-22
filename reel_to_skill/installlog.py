"""install-log.jsonl: every install and removal, with what changed and how to undo it.

The reel-inbox skill writes one line per install after the user said yes. The file is
committed, so `git log` plus this log tell you exactly how to roll anything back.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from .config import Config

FIELDS = ("action", "name", "kind", "reel_id", "source", "verified_at", "commands", "changes", "undo", "note")
KINDS = ("skill", "mcp", "plugin", "cli", "other")


def record(cfg: Config, entry: dict) -> dict:
    row = {"ts": datetime.now(timezone.utc).replace(microsecond=0).isoformat()}
    for key in FIELDS:
        if key in entry and entry[key] not in (None, "", []):
            row[key] = entry[key]
    row.setdefault("action", "install")
    if not row.get("name"):
        raise ValueError("an install log entry needs a name")
    if row.get("kind") and row["kind"] not in KINDS:
        raise ValueError(f"kind must be one of {', '.join(KINDS)}")
    for key in ("commands", "changes", "undo"):
        if isinstance(row.get(key), str):
            row[key] = [row[key]]
    with cfg.install_log.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def entries(cfg: Config) -> list[dict]:
    if not cfg.install_log.exists():
        return []
    out = []
    for line in cfg.install_log.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def render(rows: list[dict]) -> str:
    if not rows:
        return "Nothing installed through reel-to-skill yet."
    lines = []
    for r in rows:
        lines.append(f"{r.get('ts', '')[:16]}  {r.get('action', 'install'):<7} {r.get('name')} ({r.get('kind', '?')})"
                     + (f"  from reel {r['reel_id']}" if r.get("reel_id") else ""))
        for u in r.get("undo", []):
            lines.append(f"    undo: {u}")
    return "\n".join(lines)
