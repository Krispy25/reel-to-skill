"""A simple local dashboard: one self-contained HTML file, no server, no outside requests.

Shows which skills you use and how often, what you never use, what repeats,
day-by-day activity, the reel inbox with its plans, and recent installs.
Open it with `reel2skill dashboard --open`.
"""

from __future__ import annotations

import html
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import inbox, installlog, tracker
from .config import Config

ORIGIN = {"library": "your repo", "personal": "loose", "plugin": "plugin", "tool": "reel-to-skill"}


def e(value) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def _day(ts: str) -> str:
    return ts[:10] if ts else ""


def collect(cfg: Config, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    rep = tracker.build_report(cfg, now=now)
    usage = tracker.read_usage(cfg)
    days = [(now - timedelta(days=i)).date().isoformat() for i in range(29, -1, -1)]
    per_day = Counter(_day(r["ts"]) for r in usage)
    reels = []
    for item in inbox.scan(cfg, include_archive=True):
        plan = cfg.plans_dir / f"{item.reel_id}.md"
        ho = item.extra.get("handoff") if isinstance(item.extra.get("handoff"), dict) else {}
        reels.append({
            "reel_id": item.reel_id, "url": item.url, "status": item.status, "error": item.error,
            "tool": ho.get("tool_name", ""), "from": item.source, "when": item.shared_at,
            "plan": plan.resolve().as_uri() if plan.exists() else "",
            "archived": item.path.parent == cfg.archive_dir,
        })
    reels.sort(key=lambda r: (r["archived"], r["when"]), reverse=False)
    return {
        "generated_at": now.replace(microsecond=0).isoformat(),
        "report": rep,
        "activity": [{"day": d, "uses": per_day.get(d, 0)} for d in days],
        "reels": reels,
        "installs": installlog.entries(cfg)[-10:][::-1],
    }


CSS = """
:root{--bg:#f7f7f5;--card:#fff;--text:#1d1d1f;--muted:#6b6b70;--line:#e6e6e3;--accent:#3b6fd8;--good:#2f8f5b;--warn:#b7791f;--bad:#c0392b}
@media (prefers-color-scheme:dark){:root{--bg:#141416;--card:#1d1d20;--text:#ececee;--muted:#9a9aa2;--line:#2c2c31;--accent:#7aa2ff;--good:#5cc28a;--warn:#e3b04b;--bad:#ef6b5b}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:15px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
main{max-width:1080px;margin:0 auto;padding:28px 20px 60px}h1{font-size:24px;margin:0}h2{font-size:16px;margin:0 0 12px}
.sub{color:var(--muted);margin:4px 0 22px}.grid{display:grid;gap:14px}.tiles{grid-template-columns:repeat(auto-fit,minmax(150px,1fr))}
.two{grid-template-columns:repeat(auto-fit,minmax(320px,1fr))}.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px}
.big{font-size:30px;font-weight:650}.label{color:var(--muted);font-size:13px}.row{display:flex;align-items:center;gap:10px;margin:7px 0}
.name{width:38%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.bar{flex:1;height:10px;background:var(--line);border-radius:6px;overflow:hidden}
.bar i{display:block;height:100%;background:var(--accent);border-radius:6px}.n{width:44px;text-align:right;color:var(--muted);font-variant-numeric:tabular-nums}
table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:7px 6px;border-bottom:1px solid var(--line);font-size:14px;vertical-align:top}
th{color:var(--muted);font-weight:500;cursor:pointer;user-select:none}td.num{text-align:right;font-variant-numeric:tabular-nums}
.badge{display:inline-block;padding:1px 8px;border-radius:99px;font-size:12px;border:1px solid currentColor}
.active{color:var(--good)}.stale{color:var(--warn)}.never{color:var(--bad)}.muted{color:var(--muted)}
ul{margin:0;padding-left:18px}li{margin:4px 0}a{color:var(--accent)}input{width:100%;padding:7px 10px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--text);margin-bottom:8px}
svg{width:100%;height:90px;display:block}.section{margin-top:14px}
"""

JS = """
const q=document.getElementById('filter');if(q){q.addEventListener('input',()=>{const t=q.value.toLowerCase();
document.querySelectorAll('#skills tbody tr').forEach(r=>{r.style.display=r.textContent.toLowerCase().includes(t)?'':'none'})})}
document.querySelectorAll('th[data-k]').forEach((th,i)=>th.addEventListener('click',()=>{const tb=th.closest('table').tBodies[0];
const rows=[...tb.rows];const num=th.dataset.k==='n';const dir=th.dataset.d=th.dataset.d==='a'?'d':'a';
rows.sort((a,b)=>{let x=a.cells[i].dataset.v??a.cells[i].textContent,y=b.cells[i].dataset.v??b.cells[i].textContent;
if(num){x=+x;y=+y}return (x>y?1:x<y?-1:0)*(dir==='a'?1:-1)});rows.forEach(r=>tb.appendChild(r))}));
"""


def _activity_svg(activity: list[dict]) -> str:
    peak = max((a["uses"] for a in activity), default=0) or 1
    w, h, gap = 1000 / len(activity), 80, 3
    bars = []
    for i, a in enumerate(activity):
        bh = max(2, round(h * a["uses"] / peak)) if a["uses"] else 2
        opacity = "1" if a["uses"] else "0.25"
        bars.append(f'<rect x="{i * w + gap / 2:.1f}" y="{h - bh}" width="{w - gap:.1f}" height="{bh}" rx="2" '
                    f'fill="var(--accent)" opacity="{opacity}"><title>{e(a["day"])}: {a["uses"]} uses</title></rect>')
    return f'<svg viewBox="0 0 1000 {h}" preserveAspectRatio="none" role="img" aria-label="Skill uses per day, last 30 days">{"".join(bars)}</svg>'


def render(data: dict) -> str:
    rep = data["report"]
    rows = rep["skills"]
    stale_names = {r["name"] for r in rep["not_used_lately"]}
    uses_30 = sum(r["uses_30d"] for r in rows)
    waiting = [r for r in data["reels"] if not r["archived"]]
    plans_ready = [r for r in waiting if r["plan"] or r["status"] == "planned"]

    tiles = [("Skills", rep["skill_count"]), ("Uses, last 30 days", uses_30), ("Never used", len(rep["never_used"])),
             ("Possible repeats", len(rep["duplicates"])), ("Reels waiting", len(waiting)), ("Plans ready", len(plans_ready))]
    tiles_html = "".join(f'<div class="card"><div class="big">{e(v)}</div><div class="label">{e(k)}</div></div>' for k, v in tiles)

    top = rep["most_used"][:8]
    peak = max((r["uses_30d"] or r["uses"] for r in top), default=1) or 1
    top_html = "".join(
        f'<div class="row"><span class="name" title="{e(r["name"])}">{e(r["name"])}</span>'
        f'<span class="bar"><i style="width:{round(100 * (r["uses_30d"] or r["uses"]) / peak)}%"></i></span>'
        f'<span class="n">{r["uses_30d"] or r["uses"]}</span></div>' for r in top) or '<p class="muted">No uses logged yet. Use a skill and come back.</p>'

    def status(r):
        if r["uses"] == 0:
            return '<span class="badge never">never used</span>'
        if r["name"] in stale_names:
            return '<span class="badge stale">not lately</span>'
        return '<span class="badge active">active</span>'

    skill_rows = "".join(
        f'<tr><td>{e(r["name"])}</td><td class="muted">{e(ORIGIN.get(r["origin"], r["origin"]))}</td>'
        f'<td class="num" data-v="{r["uses_30d"]}">{r["uses_30d"]}</td><td class="num" data-v="{r["uses"]}">{r["uses"]}</td>'
        f'<td data-v="{e(r["last_used"])}">{e(_day(r["last_used"])) or "<span class=muted>never</span>"}</td><td>{status(r)}</td></tr>'
        for r in sorted(rows, key=lambda r: (-r["uses_30d"], -r["uses"], r["name"].lower())))

    never_html = "".join(f'<li>{e(r["name"])} <span class="muted">({e(ORIGIN.get(r["origin"], r["origin"]))}, added {e(_day(r["added"])) or "?"})</span></li>'
                         for r in rep["never_used"][:30]) or '<li class="muted">None. Every skill has been used.</li>'
    dupes_html = "".join(f'<li><b>{e(d["a"])}</b> and <b>{e(d["b"])}</b> <span class="muted">{e(d["why"])}</span></li>'
                         for d in rep["duplicates"][:20]) or '<li class="muted">No repeats found.</li>'

    reel_rows = "".join(
        f'<tr><td>{e(r["tool"] or r["reel_id"])}</td><td class="muted">{e(r["from"])}</td><td>{e(r["status"])}'
        + (f'<div class="muted">{e(r["error"])}</div>' if r["error"] else "") + "</td>"
        f'<td>{"<a href=" + chr(34) + e(r["plan"]) + chr(34) + ">open plan</a>" if r["plan"] else "<span class=muted>none yet</span>"}</td>'
        f'<td class="muted">{e(_day(r["when"]))}</td></tr>'
        for r in waiting) or '<tr><td colspan="5" class="muted">The inbox is empty. Share a reel to add one.</td></tr>'

    installs_html = "".join(f'<li>{e(_day(i.get("ts", "")))} {e(i.get("action", "install"))} <b>{e(i.get("name"))}</b> '
                            f'<span class="muted">{e(i.get("kind", ""))}</span></li>' for i in data["installs"]) \
        or '<li class="muted">Nothing installed through reel-to-skill yet.</li>'

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Skills dashboard</title><style>{CSS}</style></head>
<body><main>
<h1>Skills dashboard</h1>
<p class="sub">Built {e(data["generated_at"][:16].replace("T", " "))} UTC from your usage log{(" since " + e(rep["since_first_log"][:10])) if rep["since_first_log"] else ""}. Refresh with <code>reel2skill dashboard</code>.</p>
<div class="grid tiles">{tiles_html}</div>
<div class="grid two section">
  <div class="card"><h2>Most used, last 30 days</h2>{top_html}</div>
  <div class="card"><h2>Activity, last 30 days</h2>{_activity_svg(data["activity"])}<div class="label">{e(data["activity"][0]["day"])} to {e(data["activity"][-1]["day"])}</div></div>
</div>
<div class="card section"><h2>All skills</h2><input id="filter" placeholder="Filter skills">
<table id="skills"><thead><tr><th data-k="s">Skill</th><th data-k="s">From</th><th data-k="n">30 days</th><th data-k="n">All time</th><th data-k="s">Last used</th><th data-k="s">Status</th></tr></thead>
<tbody>{skill_rows}</tbody></table></div>
<div class="grid two section">
  <div class="card"><h2>Never used</h2><ul>{never_html}</ul></div>
  <div class="card"><h2>Possible repeats</h2><ul>{dupes_html}</ul></div>
</div>
<div class="card section"><h2>Reel inbox</h2><table><thead><tr><th>Tool</th><th>From</th><th>Status</th><th>Plan</th><th>Shared</th></tr></thead><tbody>{reel_rows}</tbody></table></div>
<div class="card section"><h2>Recent installs and removals</h2><ul>{installs_html}</ul></div>
</main><script>{JS}</script></body></html>
"""


def build(cfg: Config, out: Path | None = None, now: datetime | None = None) -> Path:
    data = collect(cfg, now)
    out = out or cfg.state_dir / "dashboard.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(data), encoding="utf-8")
    (out.with_suffix(".json")).write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
    return out
