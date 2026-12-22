"""Skills inventory, usage log and the monthly cleanup report.

Usage is logged by your agent's hooks each time a skill runs (or a /skill or
$skill you type), or by hand with `reel2skill log-use <skill>` for agents without hooks. Each computer writes its own file, usage/<machine>.jsonl,
so two laptops sharing the repo never clash in git.
"""

from __future__ import annotations

import difflib
import json
import os
import re
import shutil
import socket
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .config import Config

STOPWORDS = set("""a an and are as at be by can for from how in into is it its of on or that the this to use used
uses using when with you your skill skills agent agents claude codex code tool tools helps help based any all will which what should
do does via also more than then them they their these those not only just new make makes create creates""".split())


@dataclass
class Skill:
    name: str
    description: str
    path: str
    origin: str  # "library" (this repo), "tool" (reel-to-skill's own), "personal" (loose in the agent's skills folder), "plugin"

    @property
    def removable(self) -> bool:
        return self.origin == "library"


# ---------------------------------------------------------------- frontmatter


def parse_frontmatter(text: str) -> dict:
    """Read the small YAML header at the top of a SKILL.md (name, description)."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    out: dict = {}
    key = None
    block: list[str] = []
    for line in lines[1:]:
        if line.strip() == "---":
            break
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if m and not line.startswith((" ", "\t")):
            if key and block:
                out[key] = " ".join(block).strip()
            key, value = m.group(1), m.group(2).strip()
            block = []
            if value in (">", "|", ">-", "|-", ""):
                continue
            out[key] = value.strip("\"'")
            key = None
        elif key:
            block.append(line.strip())
    if key and block:
        out[key] = " ".join(block).strip()
    return out


def read_skill(skill_md: Path, origin: str) -> Skill:
    try:
        meta = parse_frontmatter(skill_md.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        meta = {}
    name = meta.get("name") or skill_md.parent.name
    return Skill(name=name, description=meta.get("description", ""), path=str(skill_md.parent), origin=origin)


# ---------------------------------------------------------------- inventory


def inventory(cfg: Config, include_plugins: bool = True) -> list[Skill]:
    skills: list[Skill] = []
    seen_real: set[Path] = set()

    def add_dir(base: Path, origin: str) -> None:
        if not base.is_dir():
            return
        for child in sorted(base.iterdir()):
            md = child / "SKILL.md"
            if not md.is_file():
                continue
            real = child.resolve()
            if real in seen_real:
                continue
            seen_real.add(real)
            skills.append(read_skill(md, origin))

    add_dir(cfg.tool_skills_dir, "tool")
    add_dir(cfg.skills_dir, "library")
    add_dir(cfg.agent_skills_dir, "personal")  # links into this repo were already counted above
    for plugin_dir in (cfg.agent.plugin_dirs if include_plugins else ()):
        plugins = Path(plugin_dir).expanduser()
        if plugins.is_dir():
            for md in sorted(plugins.glob("**/skills/*/SKILL.md")):
                if "/node_modules/" in str(md):
                    continue
                real = md.parent.resolve()
                if real not in seen_real:
                    seen_real.add(real)
                    skills.append(read_skill(md, "plugin"))
    return skills


# ---------------------------------------------------------------- usage log


def machine_name() -> str:
    name = os.environ.get("REEL2SKILL_MACHINE") or socket.gethostname().split(".")[0] or "machine"
    return re.sub(r"[^A-Za-z0-9_-]", "-", name).lower()


def log_use(cfg: Config, skill: str, via: str, session_id: str = "", when: datetime | None = None) -> None:
    cfg.usage_dir.mkdir(parents=True, exist_ok=True)
    when = when or datetime.now(timezone.utc)
    row = {"ts": when.replace(microsecond=0).isoformat(), "skill": skill, "via": via}
    with (cfg.usage_dir / f"{machine_name()}.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")


def read_usage(cfg: Config) -> list[dict]:
    rows: list[dict] = []
    if not cfg.usage_dir.is_dir():
        return rows
    for path in sorted(cfg.usage_dir.glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(row, dict) and row.get("skill") and row.get("ts"):
                rows.append(row)
    return rows


def _parse_ts(value: str) -> datetime | None:
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def short_name(name: str) -> str:
    """'plugin:skill' and 'skill' count as the same skill."""
    return name.split(":")[-1].strip().lstrip("/").lower()


# ---------------------------------------------------------------- similarity


def tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    out = set()
    for w in words:
        if len(w) < 3 or w in STOPWORDS:
            continue
        out.add(w[:-1] if w.endswith("s") and len(w) > 4 else w)
    return out


def similarity(a: str, b: str) -> float:
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def find_duplicates(skills: list[Skill], threshold: float) -> list[dict]:
    pairs = []
    for i, a in enumerate(skills):
        for b in skills[i + 1:]:
            same_name = short_name(a.name) == short_name(b.name)
            name_ratio = difflib.SequenceMatcher(None, short_name(a.name), short_name(b.name)).ratio()
            desc = similarity(f"{a.name} {a.description}", f"{b.name} {b.description}")
            if same_name or name_ratio >= 0.85 or desc >= threshold:
                why = "same name" if same_name else ("very similar names" if name_ratio >= 0.85 else f"descriptions overlap {round(desc * 100)}%")
                pairs.append({"a": a.name, "a_origin": a.origin, "b": b.name, "b_origin": b.origin, "why": why,
                              "score": round(max(desc, 1.0 if same_name else name_ratio), 2)})
    pairs.sort(key=lambda p: -p["score"])
    return pairs


# ---------------------------------------------------------------- report


def installed_dates(cfg: Config) -> dict[str, str]:
    dates: dict[str, str] = {}
    if cfg.install_log.exists():
        for line in cfg.install_log.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if row.get("action", "install") == "install" and row.get("name"):
                dates[short_name(row["name"])] = row.get("ts", "")
    return dates


def build_report(cfg: Config, now: datetime | None = None, skills: list[Skill] | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    skills = skills if skills is not None else inventory(cfg)
    usage = read_usage(cfg)
    stale_days = int(cfg.tracker("stale_days"))
    month_ago = now - timedelta(days=30)

    total: Counter = Counter()
    recent: Counter = Counter()
    last: dict[str, datetime] = {}
    for row in usage:
        name = short_name(row["skill"])
        ts = _parse_ts(row["ts"])
        total[name] += 1
        if ts and ts >= month_ago:
            recent[name] += 1
        if ts and (name not in last or ts > last[name]):
            last[name] = ts

    installed = installed_dates(cfg)
    rows = []
    for s in skills:
        key = short_name(s.name)
        added = installed.get(key, "")
        if not added and Path(s.path).exists():
            added = datetime.fromtimestamp(Path(s.path).stat().st_mtime, timezone.utc).replace(microsecond=0).isoformat()
        rows.append({
            "name": s.name, "origin": s.origin, "path": s.path, "removable": s.removable,
            "uses": total.get(key, 0), "uses_30d": recent.get(key, 0),
            "last_used": last[key].replace(microsecond=0).isoformat() if key in last else "",
            "added": added,
        })

    most_used = sorted([r for r in rows if r["uses"]], key=lambda r: (-r["uses_30d"], -r["uses"]))[:10]
    never = [r for r in rows if not r["uses"] and r["origin"] != "tool"]
    stale = [r for r in rows if r["uses"] and r["origin"] != "tool" and last[short_name(r["name"])] < now - timedelta(days=stale_days)]
    dupes = find_duplicates([s for s in skills if s.origin != "tool"], float(cfg.tracker("duplicate_threshold")))
    known = {short_name(s.name) for s in skills}
    gone = sorted(n for n in total if n not in known)

    return {
        "generated_at": now.replace(microsecond=0).isoformat(),
        "since_first_log": min((r["ts"] for r in usage), default=""),
        "skill_count": len(skills),
        "by_origin": dict(Counter(s.origin for s in skills)),
        "uses_logged": len(usage),
        "most_used": most_used,
        "never_used": never,
        "not_used_lately": stale,
        "stale_days": stale_days,
        "duplicates": dupes,
        "used_but_not_installed": gone,
        "skills": rows,
    }


def render_report(rep: dict) -> str:
    origin_names = {"library": "your repo", "personal": "loose in your agent's skills folder", "plugin": "a plugin", "tool": "reel-to-skill"}
    out = [f"# Skills report, {rep['generated_at'][:10]}", ""]
    by = ", ".join(f"{n} from {origin_names.get(o, o)}" for o, n in sorted(rep["by_origin"].items()))
    out.append(f"You have **{rep['skill_count']} skills** ({by or 'none'}). "
               f"{rep['uses_logged']} uses logged" + (f" since {rep['since_first_log'][:10]}." if rep["since_first_log"] else "."))
    out += ["", "## Most used"]
    out += [f"- **{r['name']}**: {r['uses_30d']} times in the last 30 days, {r['uses']} in all" for r in rep["most_used"]] or ["- Nothing logged yet."]
    out += ["", "## Never used"]
    out += [f"- **{r['name']}** ({origin_names.get(r['origin'], r['origin'])}), added {r['added'][:10] or 'unknown'}" for r in rep["never_used"]] or ["- None. Every skill has been used."]
    out += ["", f"## Not used in {rep['stale_days']}+ days"]
    out += [f"- **{r['name']}**, last used {r['last_used'][:10]}" for r in rep["not_used_lately"]] or ["- None."]
    out += ["", "## Possible repeats"]
    out += [f"- **{d['a']}** and **{d['b']}**: {d['why']}" for d in rep["duplicates"]] or ["- None found."]
    if rep["used_but_not_installed"]:
        out += ["", "## Used but not in your library", "Built-in or plugin skills you used that this report can't see on disk:"]
        out += [f"- {n}" for n in rep["used_but_not_installed"]]
    out += ["", "Only skills in your repo's skills folder can be removed with `reel2skill remove`. Nothing is removed without your yes."]
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- shareable summary

SUMMARY_NAME = "summary.json"


def summary_path(cfg: Config) -> Path:
    return cfg.usage_dir / SUMMARY_NAME


def sharing_on(cfg: Config) -> bool:
    return bool(cfg.data.get("tracker", {}).get("share_summary", False))


def build_summary(cfg: Config, now: datetime | None = None) -> dict:
    """A small, privacy-light usage summary that cloud runs can read from the repo.

    Only skill names, where each came from, use counts and dates. No prompts, no
    file paths, no project names, no session ids, no file contents.
    """
    rep = build_report(cfg, now=now)
    sources = {}
    for line in (cfg.install_log.read_text(encoding="utf-8").splitlines() if cfg.install_log.exists() else []):
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("name") and row.get("source", "").startswith("https://"):
            sources[short_name(row["name"])] = row["source"]
    skills = [{
        "name": r["name"], "from": r["origin"], "uses": r["uses"], "uses_30d": r["uses_30d"],
        "last_used": r["last_used"][:10], "added": r["added"][:10],
        **({"source": sources[short_name(r["name"])]} if short_name(r["name"]) in sources else {}),
    } for r in rep["skills"]]
    return {
        "version": 1,
        "generated_at": rep["generated_at"],
        "logging_since": rep["since_first_log"][:10],
        "skill_count": rep["skill_count"],
        "uses_logged": rep["uses_logged"],
        "skills": sorted(skills, key=lambda s: (-s["uses_30d"], -s["uses"], s["name"].lower())),
        "never_used": [r["name"] for r in rep["never_used"]],
        "not_used_lately": [r["name"] for r in rep["not_used_lately"]],
        "possible_repeats": [{"a": d["a"], "b": d["b"], "why": d["why"]} for d in rep["duplicates"]],
        "note": "Written by reel-to-skill from the local usage log. Turn off with `reel2skill share-usage off`.",
    }


def write_summary(cfg: Config, now: datetime | None = None) -> Path:
    data = build_summary(cfg, now)
    path = summary_path(cfg)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def summary_stale(cfg: Config, hours: float = 20, now: datetime | None = None) -> bool:
    path = summary_path(cfg)
    if not path.exists():
        return True
    now = now or datetime.now(timezone.utc)
    age = now.timestamp() - path.stat().st_mtime
    return age > hours * 3600


def write_report(cfg: Config, rep: dict) -> Path:
    cfg.reports_dir.mkdir(parents=True, exist_ok=True)
    path = cfg.reports_dir / f"skills-{rep['generated_at'][:7]}.md"
    path.write_text(render_report(rep), encoding="utf-8")
    cfg.state_dir.mkdir(parents=True, exist_ok=True)
    (cfg.state_dir / "last_report").write_text(rep["generated_at"], encoding="utf-8")
    return path


def report_due(cfg: Config, now: datetime | None = None) -> bool:
    now = now or datetime.now(timezone.utc)
    marker = cfg.state_dir / "last_report"
    if not marker.exists():
        first = min((r["ts"] for r in read_usage(cfg)), default="")
        start = _parse_ts(first) if first else None
        return bool(start and start <= now - timedelta(days=int(cfg.tracker("report_every_days"))))
    last = _parse_ts(marker.read_text().strip())
    return not last or last <= now - timedelta(days=int(cfg.tracker("report_every_days")))


# ---------------------------------------------------------------- library changes


def link_all(cfg: Config) -> list[str]:
    """Link the tool's skills and your library into the agent's skills folder so it finds them."""
    notes = []
    cfg.agent_skills_dir.mkdir(parents=True, exist_ok=True)
    for base in (cfg.tool_skills_dir, cfg.skills_dir):
        if not base.is_dir():
            continue
        for child in sorted(base.iterdir()):
            if not (child / "SKILL.md").is_file():
                continue
            target = cfg.agent_skills_dir / child.name
            if target.is_symlink():
                if target.resolve() == child.resolve():
                    continue
                notes.append(f"skipped {child.name}: {target} already links somewhere else")
                continue
            if target.exists():
                notes.append(f"skipped {child.name}: {target} already exists (run `reel2skill adopt {child.name}` to move it into the repo)")
                continue
            target.symlink_to(child.resolve(), target_is_directory=True)
            notes.append(f"linked {child.name}")
    return notes


def remove(cfg: Config, name: str) -> list[str]:
    """Delete a library skill and its link. Only call after the user said yes."""
    folder = _library_folder(cfg, name)
    if folder is None:
        raise ValueError(f"'{name}' is not in your repo's skills folder, so this tool won't delete it. "
                         "Remove it by hand, or adopt it into the repo first.")
    notes = []
    link = cfg.agent_skills_dir / folder.name
    if link.is_symlink() and link.resolve() == folder.resolve():
        link.unlink()
        notes.append(f"removed link {link}")
    shutil.rmtree(folder)
    notes.append(f"deleted {cfg.rel(folder)}")
    return notes


def adopt(cfg: Config, name: str) -> list[str]:
    """Move a skill from the agent's skills folder into the repo, then link it back."""
    src = cfg.agent_skills_dir / name
    if src.is_symlink() or not (src / "SKILL.md").is_file():
        raise ValueError(f"{src} is not a skill folder that lives outside the repo.")
    dest = cfg.skills_dir / name
    if dest.exists():
        raise ValueError(f"{dest} already exists in the repo.")
    cfg.skills_dir.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dest))
    src.symlink_to(dest.resolve(), target_is_directory=True)
    return [f"moved {name} into {cfg.rel(dest)} and linked it back"]


def _library_folder(cfg: Config, name: str) -> Path | None:
    key = short_name(name)
    for s in inventory(cfg, include_plugins=False):
        if s.origin == "library" and (short_name(s.name) == key or Path(s.path).name.lower() == key):
            return Path(s.path)
    return None


def skills_json(skills: list[Skill]) -> list[dict]:
    return [asdict(s) | {"removable": s.removable} for s in skills]
