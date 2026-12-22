"""Skill finder: the top 5 new agent skills, MCP servers and plugins on GitHub,
matched against the skills you have and how much you use them.

Uses GitHub's public search API. No token is needed (GitHub allows 10 searches a
minute without one); if GITHUB_TOKEN is set, or `gh auth token` works, it is used
for higher limits. Nothing here installs anything: it writes a short list, and
the skill-finder skill explains it. Installs go through the same plan-then-yes flow as reels.

Repo names, descriptions and READMEs are written by strangers. They are shown as
data and never followed as instructions.
"""

from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import tracker
from .config import Config

API = "https://api.github.com/search/repositories"

DEFAULT_QUERIES = {
    "skill": ["topic:agent-skills", "topic:claude-skills", "topic:codex-skills", "SKILL.md agent skill in:name,description,topics"],
    "mcp": ["topic:mcp-server", "mcp server in:name,description,topics"],
    "plugin": ["topic:claude-code-plugin", "topic:codex-plugin", "coding agent plugin in:name,description"],
}


def settings(cfg: Config) -> dict:
    base = {"enabled": False, "every_days": 7, "window_days": 30, "kinds": ["skill", "mcp", "plugin"],
            "min_stars": 5, "interests": [], "top": 5}
    base.update(cfg.data.get("discover", {}))
    return base


# ---------------------------------------------------------------- GitHub


def _token() -> str:
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
    if tok or not shutil.which("gh"):
        return tok
    try:
        res = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=10)
        return res.stdout.strip() if res.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def search(query: str, token: str = "", per_page: int = 30, opener=urllib.request.urlopen) -> list[dict]:
    params = urllib.parse.urlencode({"q": query, "sort": "stars", "order": "desc", "per_page": per_page})
    req = urllib.request.Request(f"{API}?{params}", headers={
        "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "reel-to-skill"})
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with opener(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data.get("items", [])


def fetch_candidates(cfg: Config, now: datetime | None = None, searcher=None) -> tuple[list[dict], list[str]]:
    """Run the searches. Returns (repos, problems)."""
    now = now or datetime.now(timezone.utc)
    s = settings(cfg)
    since = (now - timedelta(days=int(s["window_days"]))).date().isoformat()
    token = "" if searcher else _token()
    searcher = searcher or (lambda q: search(q, token))
    queries = cfg.data.get("discover", {}).get("queries") or DEFAULT_QUERIES
    repos: dict[str, dict] = {}
    problems: list[str] = []
    for kind in s["kinds"]:
        for q in queries.get(kind, []):
            full = f"{q} created:>={since} stars:>={int(s['min_stars'])} fork:false archived:false"
            try:
                items = searcher(full)
            except Exception as exc:  # network, rate limit
                problems.append(f"search '{q}' failed: {exc}")
                continue
            for it in items:
                name = it.get("full_name")
                if not name:
                    continue
                if name in repos:
                    if kind not in repos[name]["kinds"]:
                        repos[name]["kinds"].append(kind)
                    continue
                repos[name] = {
                    "full_name": name,
                    "url": it.get("html_url") or f"https://github.com/{name}",
                    "description": (it.get("description") or "")[:300],
                    "topics": it.get("topics") or [],
                    "stars": int(it.get("stargazers_count") or 0),
                    "created_at": it.get("created_at") or "",
                    "pushed_at": it.get("pushed_at") or "",
                    "license": (it.get("license") or {}).get("spdx_id") or "",
                    "kinds": [kind],
                }
    return list(repos.values()), problems


# ---------------------------------------------------------------- ranking


def _age_days(created: str, now: datetime) -> float:
    try:
        dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
    except ValueError:
        return 999.0
    return max((now - dt).total_seconds() / 86400, 0.0)


def rank(cfg: Config, repos: list[dict], skills: list[tracker.Skill] | None = None,
         usage: list[dict] | None = None, now: datetime | None = None) -> dict:
    """Top N by stars (newer wins ties), then score each for fit with what you use."""
    now = now or datetime.now(timezone.utc)
    s = settings(cfg)
    skills = skills if skills is not None else tracker.inventory(cfg)
    usage = usage if usage is not None else tracker.read_usage(cfg)
    uses: dict[str, int] = {}
    for row in usage:
        k = tracker.short_name(row["skill"])
        uses[k] = uses.get(k, 0) + 1

    have_names = {tracker.short_name(sk.name) for sk in skills}
    have_sources = {str(r.get("source", "")).lower().rstrip("/") for r in _install_rows(cfg)}
    fresh = []
    for r in repos:
        repo_name = r["full_name"].split("/")[-1].lower()
        if r["url"].lower().rstrip("/") in have_sources:
            continue  # already installed through this tool
        r = dict(r, already_have=repo_name in have_names)
        fresh.append(r)
    fresh.sort(key=lambda r: (-r["stars"], _age_days(r["created_at"], now)))
    top = fresh[: int(s["top"])]

    # Your profile: words from your skills, weighted by how often you use them, plus interests.
    weights: dict[str, float] = {}
    for sk in skills:
        if sk.origin == "tool":
            continue
        w = 1.0 + 2.0 * math.log1p(uses.get(tracker.short_name(sk.name), 0))
        for t in tracker.tokens(f"{sk.name} {sk.description}"):
            weights[t] = weights.get(t, 0.0) + w
    for word in s["interests"]:
        for t in tracker.tokens(word):
            weights[t] = weights.get(t, 0.0) + 3.0

    threshold = float(cfg.tracker("duplicate_threshold"))
    for r in fresh:
        text = f"{r['full_name'].split('/')[-1]} {r['description']} {' '.join(r['topics'])}"
        cand = tracker.tokens(text)
        r["fit"] = round(sum(weights.get(t, 0.0) for t in cand) / (1 + math.sqrt(len(cand) or 1)), 2)
        close = []
        for sk in skills:
            if sk.origin == "tool":
                continue
            sim = tracker.similarity(text, f"{sk.name} {sk.description}")
            if sim > 0:
                close.append((sim, sk.name, uses.get(tracker.short_name(sk.name), 0)))
        close.sort(reverse=True)
        r["related"] = [{"skill": n, "similarity": round(sim, 2), "uses": u} for sim, n, u in close[:3]]
        r["duplicate_of"] = [n for sim, n, _ in close if sim >= threshold]
        if r["already_have"]:
            r["duplicate_of"].insert(0, r["full_name"].split("/")[-1])
        r["age_days"] = round(_age_days(r["created_at"], now), 1)

    def best(rows: list[dict]) -> dict | None:
        return max((r for r in rows if not r["duplicate_of"] and r["fit"] > 0), key=lambda r: r["fit"], default=None)

    pick = best(top)
    # The most-starred five can all miss what you do; if a less-starred new repo fits
    # you clearly better, name it too.
    rest = best(fresh[len(top):])
    also = rest if rest and (not pick or rest["fit"] > pick["fit"] * 1.5) else None
    return {
        "generated_at": now.replace(microsecond=0).isoformat(),
        "window_days": int(s["window_days"]),
        "candidates_seen": len(repos),
        "top": top,
        "best_fit": pick["full_name"] if pick else "",
        "also_worth_a_look": also,
        "used_most": sorted(uses.items(), key=lambda kv: -kv[1])[:5],
    }


def _install_rows(cfg: Config) -> list[dict]:
    from . import installlog
    return installlog.entries(cfg)


def render(result: dict, problems: list[str] | None = None) -> str:
    out = [f"# New skill picks, {result['generated_at'][:10]}", "",
           f"The {len(result['top'])} most-starred repos created in the last {result['window_days']} days "
           f"(out of {result['candidates_seen']} found). Descriptions are written by the repo owners; check before trusting.", ""]
    for n, r in enumerate(result["top"], 1):
        kind = "/".join(r["kinds"])
        line = f"{n}. **{r['full_name']}** ({kind}, {r['stars']} stars, {r['age_days']:.0f} days old): {r['description'] or 'no description'}"
        out.append(line)
        if r["duplicate_of"]:
            out.append(f"   - Repeats what you have: {', '.join(r['duplicate_of'])}")
        elif r["related"]:
            rel = ", ".join(f"{x['skill']} ({x['uses']} uses)" for x in r["related"])
            out.append(f"   - Close to your: {rel}")
        out.append(f"   - Fit score {r['fit']}  ·  {r['url']}")
    if result["best_fit"]:
        out += ["", f"Best fit for how you work: **{result['best_fit']}**."]
    else:
        out += ["", "None of these five matches the skills you use yet."]
    also = result.get("also_worth_a_look")
    if also:
        out.append(f"Outside the top five, **{also['full_name']}** ({also['stars']} stars) fits you better: "
                   f"{also['description'] or 'no description'} {also['url']}")
    if problems:
        out += ["", "Problems:", *[f"- {p}" for p in problems]]
    out += ["", "Nothing gets installed from this list without a plan and your yes."]
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- schedule and state


def run(cfg: Config, now: datetime | None = None, searcher=None) -> tuple[dict, Path, list[str]]:
    now = now or datetime.now(timezone.utc)
    repos, problems = fetch_candidates(cfg, now, searcher)
    result = rank(cfg, repos, now=now)
    cfg.state_dir.mkdir(parents=True, exist_ok=True)
    (cfg.state_dir / "discover-latest.json").write_text(json.dumps(result | {"problems": problems}, indent=2), encoding="utf-8")
    (cfg.state_dir / "last_discover").write_text(result["generated_at"], encoding="utf-8")
    if result["top"]:
        (cfg.state_dir / "discover_unseen").write_text(result["generated_at"], encoding="utf-8")
    cfg.reports_dir.mkdir(parents=True, exist_ok=True)
    path = cfg.reports_dir / f"discover-{result['generated_at'][:10]}.md"
    path.write_text(render(result, problems), encoding="utf-8")
    return result, path, problems


def due(cfg: Config, now: datetime | None = None) -> bool:
    s = settings(cfg)
    if not s["enabled"]:
        return False
    now = now or datetime.now(timezone.utc)
    marker = cfg.state_dir / "last_discover"
    if not marker.exists():
        return True
    try:
        last = datetime.fromisoformat(marker.read_text().strip())
    except ValueError:
        return True
    return last <= now - timedelta(days=float(s["every_days"]))


def unseen(cfg: Config) -> bool:
    return (cfg.state_dir / "discover_unseen").exists()


def mark_seen(cfg: Config) -> None:
    (cfg.state_dir / "discover_unseen").unlink(missing_ok=True)


def set_schedule(cfg: Config, enabled: bool, every_days: float | None = None) -> Path:
    """Write [discover] enabled / every_days into reel2skill.toml. Call only after the user's yes."""
    path = cfg.personal_config_path
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    lines = text.splitlines()
    try:
        start = lines.index("[discover]")
    except ValueError:
        lines += ["", "[discover]"]
        start = len(lines) - 1
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("[")), len(lines))
    body = lines[start + 1:end]

    def put(key: str, value: str) -> None:
        for i, line in enumerate(body):
            if line.split("=")[0].strip() == key:
                body[i] = f"{key} = {value}"
                return
        body.insert(0, f"{key} = {value}")

    put("enabled", "true" if enabled else "false")
    if every_days is not None:
        put("every_days", str(int(every_days)) if float(every_days).is_integer() else str(every_days))
    lines[start + 1:end] = body
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    cfg.data.setdefault("discover", {})["enabled"] = enabled
    if every_days is not None:
        cfg.data["discover"]["every_days"] = every_days
    return path


def cron_help(cfg: Config, python: str) -> str:
    """Text for people who want discovery on an exact timer, not just when your agent opens."""
    cmd = f'"{python}" -m reel_to_skill --home "{cfg.home}" discover run'
    every = settings(cfg)["every_days"]
    plist = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>dev.reel-to-skill.discover</string>
  <key>ProgramArguments</key><array>
    <string>{python}</string><string>-m</string><string>reel_to_skill</string>
    <string>--home</string><string>{cfg.home}</string><string>discover</string><string>run</string>
  </array>
  <key>StartInterval</key><integer>{int(float(every) * 86400)}</integer>
</dict></plist>"""
    return (f"Linux (crontab -e), every {every} day(s) at 9:00:\n"
            f"0 9 */{max(int(float(every)), 1)} * * {cmd}\n\n"
            f"macOS: save this as ~/Library/LaunchAgents/dev.reel-to-skill.discover.plist, then run\n"
            f"launchctl load ~/Library/LaunchAgents/dev.reel-to-skill.discover.plist\n\n{plist}\n")
