#!/usr/bin/env python3
"""Turn a reel-to-skill data repo into small JSON row files for a hosted dashboard.

Usage: python3 build_data.py <data repo folder> <output folder>

Writes skills.json, usage_info.json, inbox.json and plans.json, each
{"rows": [...], "meta": [...]}. Standard library only. Reads only
usage/summary.json, inbox/ and plans/ in the data repo; writes only to the
output folder. No reel links, prompts, paths or captions go into the output.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

TOOL_LINE = re.compile(r"^\s*[-*]\s+(.+?):\s+(\S.*)$")


def frontmatter(text: str) -> tuple[dict, str]:
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end < 0:
        return {}, text
    meta = {}
    for line in text[3:end].splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip().strip('"').strip("'")
    return meta, text[end + 4:]


def tools_listed(body: str) -> int:
    m = re.search(r"^##\s+Tools listed\s*$(.*?)(?=^##\s|\Z)", body, re.M | re.S)
    if not m:
        return 0
    return sum(1 for line in m.group(1).splitlines() if TOOL_LINE.match(line))


def git_date(repo: Path, path: Path) -> str:
    try:
        out = subprocess.run(["git", "-C", str(repo), "log", "-1", "--format=%cI", "--", str(path.relative_to(repo))],
                             capture_output=True, text=True, timeout=20).stdout.strip()
    except Exception:
        out = ""
    return out


def iso_utc(value: str) -> str:
    if not value:
        return ""
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return ""


def note_rows(repo: Path) -> list[dict]:
    rows = []
    for folder, status in ((repo / "inbox", "waiting"), (repo / "inbox" / "archive", "done")):
        if not folder.is_dir():
            continue
        for p in sorted(folder.iterdir()):
            if not p.is_file() or p.name.startswith(".") or p.suffix not in (".md", ".json"):
                continue
            text = p.read_text(encoding="utf-8", errors="replace")
            if p.suffix == ".json":
                try:
                    data = json.loads(text)
                except ValueError:
                    data = {}
                meta = data if isinstance(data, dict) else {}
                count = len(meta.get("tools") or []) if isinstance(meta.get("tools"), list) else 0
            else:
                meta, body = frontmatter(text)
                count = tools_listed(body)
            rows.append({
                "note": p.stem,
                "tool": (meta.get("tool_name") or p.stem)[:120],
                "kind": meta.get("kind") or "unknown",
                "tools_listed": count,
                "written": iso_utc(meta.get("written_at", "")) or iso_utc(git_date(repo, p)),
                "status": status,
            })
    rows.sort(key=lambda r: r["written"], reverse=True)
    return rows


def plan_rows(repo: Path) -> list[dict]:
    folder = repo / "plans"
    rows = []
    if folder.is_dir():
        for p in sorted(folder.glob("*.md")):
            first = next((l.lstrip("# ").strip() for l in p.read_text(encoding="utf-8", errors="replace").splitlines() if l.strip()), p.stem)
            rows.append({"plan": p.stem, "title": first[:120], "written": iso_utc(git_date(repo, p))})
    rows.sort(key=lambda r: r["written"], reverse=True)
    return rows


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    repo, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    summary_path = repo / "usage" / "summary.json"
    summary = json.loads(summary_path.read_text()) if summary_path.exists() else {}
    flags = {}
    for key, label in (("never_used", "never used"), ("not_used_lately", "not used lately")):
        for item in summary.get(key) or []:
            name = item if isinstance(item, str) else item.get("name", "")
            flags.setdefault(name, []).append(label)
    repeats = []
    for group in summary.get("possible_repeats") or []:
        names = group if isinstance(group, list) else (group.get("skills") or group.get("names") or [])
        names = [n if isinstance(n, str) else n.get("name", "") for n in names]
        repeats.append({"skills": ", ".join(n for n in names if n)})
        for n in names:
            flags.setdefault(n, []).append("possible repeat")
    skills = [{
        "skill": s.get("name", ""),
        "from": s.get("from", ""),
        "uses": int(s.get("uses") or 0),
        "uses_30d": int(s["uses_30d"]) if s.get("uses_30d") is not None else None,
        "last_used": iso_utc(s.get("last_used", "")) or (s.get("last_used") or "")[:10],
        "added": s.get("added", ""),
        "flags": ", ".join(flags.get(s.get("name", ""), [])),
    } for s in summary.get("skills") or []]
    skills.sort(key=lambda r: (-r["uses"], r["skill"]))
    # A backfill summary (from an agent's history) has no counters of its own, so add them up.
    info = [{
        "summary_written": iso_utc(summary.get("generated_at", "")),
        "logging_since": iso_utc(summary.get("logging_since", "")) or (summary.get("history_since") or "")[:10],
        "uses_logged": int(summary["uses_logged"]) if summary.get("uses_logged") is not None else sum(r["uses"] for r in skills),
        "skill_count": int(summary.get("skill_count") or len(skills)),
        "source": str(summary.get("source") or "usage tracker")[:80],
        "repeat_groups": len(repeats),
    }]
    me = Path(__file__).read_text()
    meta = [{"label": "build_data.py", "value": me, "type": "code", "lang": "python"},
            {"label": "Input", "value": "data repo: usage/summary.json, inbox/, plans/"}]
    for name, rows in (("skills", skills), ("usage_info", info), ("inbox", note_rows(repo)),
                       ("plans", plan_rows(repo)), ("repeats", repeats)):
        (out / f"{name}.json").write_text(json.dumps({"rows": rows, "meta": meta}, indent=1))
        print(f"{name}: {len(rows)} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
