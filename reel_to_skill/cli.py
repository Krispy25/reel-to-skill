"""reel2skill: the command line the skills, hooks and schedule call, whatever agent you use."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import agents, dashboard, datarepo, decoder, discover, gitsync, handoff, hooks, inbox, installlog, tracker
from .config import Config


def _out(data, as_json: bool, text: str) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False) if as_json else text)


# ---------------------------------------------------------------- reels


def cmd_status(cfg: Config, a) -> int:
    items = inbox.scan(cfg, include_archive=a.all)
    if not a.all:
        items = [i for i in items if i.status not in inbox.FINAL]
    rows = [i.to_json() | {"file": cfg.rel(i.path),
                           "brief": cfg.rel(cfg.work_dir / i.reel_id / "brief.md")
                           if (cfg.work_dir / i.reel_id / "brief.md").exists() else ""} for i in items]
    text = "\n".join(f"{r['reel_id']:<14} {r['status']:<9} {r['url']}" + (f"\n{'':<24}{r['error']}" if r.get("error") else "")
                     for r in rows) or "The reel inbox is empty."
    _out(rows, a.json, text)
    return 0


def cmd_add(cfg: Config, a) -> int:
    url = a.url
    if Path(url).expanduser().is_file():
        url = "file://" + str(Path(url).expanduser().resolve())
    item = inbox.add(cfg, url, a.caption or "")
    print(f"Added {item.reel_id} ({cfg.rel(item.path)})")
    return 0


def cmd_pull(cfg: Config, a) -> int:
    problem = hooks._git_pull(cfg)
    moved = inbox.collect_external(cfg)
    if problem:
        print(problem)
    print(f"Moved {len(moved)} reel(s) in from other inbox folders." if moved else "No reels waiting in other inbox folders.")
    return 0


def cmd_decode(cfg: Config, a) -> int:
    if a.all:
        wanted = {"new"} | ({"failed"} if a.retry_failed else set())
        targets = [i for i in inbox.pending(cfg) if a.force or i.status in wanted]
    else:
        item = inbox.find(cfg, a.reel)
        if not item:
            print(f"No reel matches {a.reel!r}.", file=sys.stderr)
            return 1
        targets = [item]
    if not targets:
        print("Nothing to decode.")
        return 0
    with decoder.Lock(cfg.state_dir / "decode.lock") as lock:
        if not lock.held:
            print("Another decode is already running (started when your agent opened). Wait for it, then check `reel2skill status`.")
            return 2
        results = []
        for item in targets:
            res = decoder.decode(cfg, item, force=a.force, log=(lambda *_: None) if a.json else print)
            results.append({"reel_id": res.reel_id, "ok": res.ok, "error": res.error, "brief": res.brief, "notes": res.notes})
            if not a.json:
                print(f"[{res.reel_id}] " + (f"ready: {res.brief}" if res.ok else f"FAILED: {res.error}"))
    if a.json:
        print(json.dumps(results, indent=2))
    return 0 if all(r["ok"] for r in results) else 3


def cmd_show(cfg: Config, a) -> int:
    item = inbox.find(cfg, a.reel)
    if not item:
        print(f"No reel matches {a.reel!r}.", file=sys.stderr)
        return 1
    brief = cfg.work_dir / item.reel_id / "brief.md"
    if not brief.exists():
        print(f"{item.reel_id} is '{item.status}' and has no brief yet." + (f" Error: {item.error}" if item.error else ""))
        return 1
    print(brief.read_text(encoding="utf-8"))
    return 0


def cmd_handoff_template(cfg: Config, a) -> int:
    print(handoff.template(a.reel_url) if a.reel_url else handoff.template())
    return 0


def cmd_mark(cfg: Config, a) -> int:
    item = inbox.find(cfg, a.reel)
    if not item:
        print(f"No reel matches {a.reel!r}.", file=sys.stderr)
        return 1
    inbox.set_status(item, a.status, a.note or "")
    if a.status in inbox.FINAL:
        inbox.archive(cfg, item)
    print(f"{item.reel_id} is now {a.status}.")
    return 0


# ---------------------------------------------------------------- installs and skills


def cmd_log_install(cfg: Config, a) -> int:
    entry = json.loads(a.json_entry)
    row = installlog.record(cfg, entry)
    print(json.dumps(row, indent=2))
    return 0


def cmd_installs(cfg: Config, a) -> int:
    rows = installlog.entries(cfg)
    _out(rows, a.json, installlog.render(rows))
    return 0


def cmd_skills(cfg: Config, a) -> int:
    skills = tracker.inventory(cfg)
    text = "\n".join(f"{s.name:<32} {s.origin:<9} {s.path}" for s in skills) or "No skills found."
    _out(tracker.skills_json(skills), a.json, text)
    return 0


def cmd_report(cfg: Config, a) -> int:
    rep = tracker.build_report(cfg)
    if a.write:
        path = tracker.write_report(cfg, rep)
        rep["written_to"] = cfg.rel(path)
        if tracker.sharing_on(cfg):
            tracker.write_summary(cfg)
    _out(rep, a.json, tracker.render_report(rep) + (f"\nSaved to {rep['written_to']}" if a.write else ""))
    return 0


def cmd_share_usage(cfg: Config, a) -> int:
    if a.action in ("on", "off"):
        _set_toml_bool(cfg, "tracker", "share_summary", a.action == "on")
        if a.action == "off":
            print("Usage summary sharing is off. usage/summary.json stays as it is; delete it from the repo if you want it gone.")
            return 0
        print("Usage summary sharing is on.")
    elif not tracker.sharing_on(cfg):
        print("Usage summary sharing is off. Turn it on with `reel2skill share-usage on`.")
        return 1
    path = tracker.write_summary(cfg)
    print(f"Wrote {cfg.rel(path)}")
    if a.push:
        from . import gitsync
        print("\n".join(gitsync.sync_paths(cfg, ["usage/summary.json"], "Update usage summary")))
    return 0


def _set_toml_bool(cfg: Config, section: str, key: str, value: bool) -> None:
    import re
    path = cfg.personal_config_path
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    val = "true" if value else "false"
    block = re.search(rf"^\[{section}\]\n(.*?)(?=^\[|\Z)", text, re.M | re.S)
    if block and re.search(rf"^{key}\s*=", block.group(1), re.M):
        body = re.sub(rf"^{key}\s*=.*$", f"{key} = {val}", block.group(1), count=1, flags=re.M)
        text = text[:block.start(1)] + body + text[block.end(1):]
    elif block:
        text = text[:block.end(1)].rstrip("\n") + f"\n{key} = {val}\n\n" + text[block.end(1):]
    else:
        text = text.rstrip("\n") + f"\n\n[{section}]\n{key} = {val}\n"
    path.write_text(text, encoding="utf-8")
    cfg.data.setdefault(section, {})[key] = value


def cmd_remove(cfg: Config, a) -> int:
    if not a.yes:
        print("Refusing to delete without --yes. Ask the user first, then pass --yes.", file=sys.stderr)
        return 2
    try:
        notes = tracker.remove(cfg, a.name)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    installlog.record(cfg, {"action": "remove", "name": a.name, "kind": "skill", "note": a.reason or "",
                            "undo": [f"git checkout HEAD~1 -- skills/{a.name}  (before the next commit: git checkout HEAD -- skills/{a.name})",
                                     "then: reel2skill link"]})
    print("\n".join(notes))
    return 0


def cmd_adopt(cfg: Config, a) -> int:
    try:
        print("\n".join(tracker.adopt(cfg, a.name)))
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


def cmd_link(cfg: Config, a) -> int:
    print("\n".join(tracker.link_all(cfg)) or "Everything is already linked.")
    return 0


def cmd_sync(cfg: Config, a) -> int:
    print("\n".join(gitsync.sync(cfg, a.message, push=not a.no_push, only=a.only)))
    return 0


def cmd_init_data(cfg: Config, a) -> int:
    try:
        notes = datarepo.init(cfg, Path(a.folder), github=a.github or "", copy_existing=a.copy_existing)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print("\n".join(notes))
    return 0


def cmd_where(cfg: Config, a) -> int:
    info = {
        "tool_repo": str(cfg.home),
        "data_repo": str(cfg.data_home),
        "data_repo_on_github": datarepo.inbox_github(cfg),
        "separate_data_repo": cfg.separate_data,
        "inbox": cfg.rel(cfg.repo_inbox) if cfg.separate_data else "inbox",
        "plans": "plans", "usage_summary": "usage/summary.json",
        "agent": cfg.agent.key, "agent_skills_folder": str(cfg.agent_skills_dir),
    }
    print(json.dumps(info, indent=2))
    return 0


def cmd_muse_skill(cfg: Config, a) -> int:
    """Print the Muse skill with your inbox repo filled in, ready to paste into Muse."""
    repo = a.repo or datarepo.inbox_github(cfg)
    text = (cfg.home / "muse-skill" / "SKILL.md").read_text(encoding="utf-8")
    if not repo:
        print("Your inbox repo isn't set. Pass --repo owner/name, or run `reel2skill init-data <folder> --github owner/name`.",
              file=sys.stderr)
        return 1
    text = "\n".join(line for line in text.splitlines() if not line.startswith("(`reel2skill muse-skill` prints"))
    print(text.replace("OWNER/INBOX-REPO", repo))
    return 0


def cmd_dashboard(cfg: Config, a) -> int:
    out = dashboard.build(cfg, Path(a.out).expanduser() if a.out else None)
    print(f"Dashboard: {out}")
    if a.open:
        import webbrowser
        webbrowser.open(out.resolve().as_uri())
    return 0


# ---------------------------------------------------------------- setup and hooks


def _pick_agent(cfg: Config, a) -> None:
    if getattr(a, "agent", None):
        adapter = agents.get(a.agent)
        cfg.data["agent"]["name"] = adapter.key
        _save_agent_choice(cfg, adapter.key)


def _save_agent_choice(cfg: Config, key: str) -> None:
    """The agent is per computer, so it goes in the local config (~/.config/reel2skill/config.toml)."""
    from .config import local_config_path
    path = local_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    import re
    if re.search(r"^\[agent\]", text, re.M):
        text = re.sub(r'(^\[agent\][^\[]*?^name\s*=\s*)"[^"]*"', lambda m: m.group(1) + f'"{key}"', text, count=1, flags=re.M | re.S)
    else:
        text = f'[agent]\nname = "{key}"\n\n' + text
    path.write_text(text, encoding="utf-8")


def cmd_setup(cfg: Config, a) -> int:
    _pick_agent(cfg, a)
    adapter = cfg.agent
    print(f"Agent: {adapter.label}. Skills folder: {cfg.agent_skills_dir}")
    for line in tracker.link_all(cfg):
        print(line)
    if a.no_hooks:
        return 0
    if not adapter.has_hooks:
        print("This agent has no hooks reel-to-skill can use. Run `reel2skill status` to see waiting reels, "
              "and `reel2skill log-use <skill>` if you want usage counted.")
        return 0
    settings = Path(a.settings).expanduser() if a.settings else adapter.hooks_path()
    backup = hooks.install_hooks(settings, hooks.hook_entries(cfg, sys.executable))
    print(f"Added reel-to-skill hooks to {settings}" + (f" (backup: {backup.name})" if backup else ""))
    if adapter.key == "codex":
        print("Codex runs new hooks only after you trust them: open Codex and run /hooks once.")
    return 0


def cmd_unsetup(cfg: Config, a) -> int:
    _pick_agent(cfg, a)
    path = Path(a.settings).expanduser() if a.settings else cfg.agent.hooks_path()
    if not path:
        print("This agent has no hooks file; nothing to remove.")
        return 0
    print("Removed reel-to-skill hooks." if hooks.uninstall_hooks(path) else "No reel-to-skill hooks were set.")
    return 0


def cmd_log_use(cfg: Config, a) -> int:
    tracker.log_use(cfg, a.skill, "typed")
    print(f"Logged a use of {a.skill}.")
    return 0


def cmd_run_plans(cfg: Config, a) -> int:
    """Used by the schedule: have the configured agent write plans for decoded reels. Never installs."""
    import subprocess
    prompt_file = cfg.home / "schedule" / "plan-prompt.md"
    prompt = prompt_file.read_text(encoding="utf-8")
    argv = cfg.agent.headless(prompt, cfg.data_home, custom=cfg.data["agent"].get("headless_command"), prompt_file=prompt_file)
    if not argv:
        print(f"No unattended command for {cfg.agent.label}. Set [agent] headless_command in reel2skill.toml, "
              "for example: headless_command = \"mytool run --prompt-file {prompt_file}\"")
        return 2
    if a.print:
        print(" ".join(argv[:1] + ["<prompt>" if x == prompt else x for x in argv[1:]]))
        return 0
    import shutil
    if not shutil.which(argv[0]):
        print(f"{argv[0]} is not installed or not on PATH.")
        return 1
    cfg.plans_dir.mkdir(parents=True, exist_ok=True)
    return subprocess.run(argv, cwd=cfg.data_home).returncode


def cmd_hook(cfg: Config, a) -> int:
    try:
        raw = sys.stdin.read() if not sys.stdin.isatty() else ""
        payload = json.loads(raw) if raw.strip() else {}
    except Exception:
        payload = {}
    try:
        if a.event == "session-start":
            out = hooks.session_start(cfg, payload)
            if out:
                print(json.dumps(out))
        elif a.event == "usage":
            hooks.usage(cfg, payload)
    except Exception as exc:  # a hook must never break the agent
        print(f"reel-to-skill hook error: {exc}", file=sys.stderr)
    return 0


# ---------------------------------------------------------------- discover


def cmd_discover(cfg: Config, a) -> int:
    if a.action == "run":
        result, path, problems = discover.run(cfg)
        if a.json:
            print(json.dumps(result | {"problems": problems, "report": cfg.rel(path)}, indent=2))
        else:
            print(discover.render(result, problems) + f"\nSaved to {cfg.rel(path)}")
        return 0 if result["top"] or not problems else 3
    if a.action == "latest":
        path = cfg.state_dir / "discover-latest.json"
        if not path.exists():
            print("No discovery run yet. Run `reel2skill discover run`.")
            return 1
        data = json.loads(path.read_text(encoding="utf-8"))
        print(json.dumps(data, indent=2) if a.json else discover.render(data, data.get("problems")))
        return 0
    if a.action == "seen":
        discover.mark_seen(cfg)
        return 0
    if a.action == "enable":
        path = discover.set_schedule(cfg, True, a.every)
        every = discover.settings(cfg)["every_days"]
        print(f"Skill discovery is on: every {every} day(s), checked when your agent starts. Saved in {path.name}.")
        return 0
    if a.action == "disable":
        discover.set_schedule(cfg, False)
        print("Skill discovery is off.")
        return 0
    if a.action == "status":
        s = discover.settings(cfg)
        last = cfg.state_dir / "last_discover"
        print(json.dumps({"enabled": s["enabled"], "every_days": s["every_days"],
                          "last_run": last.read_text().strip() if last.exists() else "", "due": discover.due(cfg)}, indent=2))
        return 0
    if a.action == "cron":
        print(discover.cron_help(cfg, sys.executable))
        return 0
    return 1


# ---------------------------------------------------------------- parser


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="reel2skill", description="Share a reel, get an install plan from your coding agent.")
    p.add_argument("--home", help="path to your reel-to-skill repo (default: where this package lives)")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("status", help="list reels waiting in the inbox")
    s.add_argument("--all", action="store_true", help="include finished (archived) reels")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_status)

    s = sub.add_parser("add", help="add a reel link (or a local video file) by hand")
    s.add_argument("url")
    s.add_argument("--caption")
    s.set_defaults(fn=cmd_add)

    s = sub.add_parser("pull", help="git pull and bring in reels from extra inbox folders")
    s.set_defaults(fn=cmd_pull)

    s = sub.add_parser("decode", help="download, transcribe and read reels")
    s.add_argument("reel", nargs="?", help="reel id, file name or link")
    s.add_argument("--all", action="store_true", help="every reel that is still new")
    s.add_argument("--retry-failed", action="store_true", help="with --all, also retry failed downloads")
    s.add_argument("--force", action="store_true", help="decode again even if done")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_decode)

    s = sub.add_parser("show", help="print a decoded reel's brief")
    s.add_argument("reel")
    s.set_defaults(fn=cmd_show)

    s = sub.add_parser("handoff-template", help="print the handoff file format another AI can fill in")
    s.add_argument("reel_url", nargs="?")
    s.set_defaults(fn=cmd_handoff_template)

    s = sub.add_parser("mark", help="set a reel's status (installed or skipped archives it)")
    s.add_argument("reel")
    s.add_argument("status", choices=inbox.STATUSES)
    s.add_argument("--note")
    s.set_defaults(fn=cmd_mark)

    s = sub.add_parser("log-install", help="record an install, with how to undo it (JSON)")
    s.add_argument("json_entry", metavar="JSON")
    s.set_defaults(fn=cmd_log_install)

    s = sub.add_parser("installs", help="show the install log")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_installs)

    s = sub.add_parser("skills", help="list every skill your agent can see")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_skills)

    s = sub.add_parser("report", help="skills report: most used, never used, repeats")
    s.add_argument("--json", action="store_true")
    s.add_argument("--write", action="store_true", help="save it to reports/ and reset the monthly reminder")
    s.set_defaults(fn=cmd_report)

    s = sub.add_parser("dashboard", help="build the local skills dashboard (one HTML file)")
    s.add_argument("--out", help="where to write it (default .state/dashboard.html)")
    s.add_argument("--open", action="store_true", help="open it in your browser")
    s.set_defaults(fn=cmd_dashboard)

    s = sub.add_parser("share-usage", help="the usage summary cloud runs read (usage/summary.json)")
    s.add_argument("action", choices=["on", "off", "now"])
    s.add_argument("--push", action="store_true", help="commit and push just that file")
    s.set_defaults(fn=cmd_share_usage)

    s = sub.add_parser("remove", help="delete a skill from your repo (needs --yes)")
    s.add_argument("name")
    s.add_argument("--yes", action="store_true")
    s.add_argument("--reason")
    s.set_defaults(fn=cmd_remove)

    s = sub.add_parser("adopt", help="move a loose skill from your agent's skills folder into the repo")
    s.add_argument("name")
    s.set_defaults(fn=cmd_adopt)

    s = sub.add_parser("link", help="link repo skills into your agent's skills folder")
    s.set_defaults(fn=cmd_link)

    s = sub.add_parser("sync", help="commit and push your data repo (inbox, plans, skills, usage, reports)")
    s.add_argument("-m", "--message", default="reel-to-skill: update")
    s.add_argument("--no-push", action="store_true")
    s.add_argument("--only", nargs="+", help="commit only these folders or files, e.g. --only plans inbox")
    s.set_defaults(fn=cmd_sync)

    s = sub.add_parser("init-data", help="set up a private data repo for your inbox, plans, skills and usage")
    s.add_argument("folder", help="where to keep it on this computer, e.g. ~/reel-to-skill-inbox")
    s.add_argument("--github", help="its GitHub repo as owner/name (private)")
    s.add_argument("--copy-existing", action="store_true", help="copy personal files already in the tool repo into it")
    s.set_defaults(fn=cmd_init_data)

    s = sub.add_parser("where", help="show where the tool, your data and your agent's skills are")
    s.set_defaults(fn=cmd_where)

    s = sub.add_parser("muse-skill", help="print the Muse skill with your inbox repo filled in")
    s.add_argument("--repo", help="owner/name of your inbox repo (default: from your settings)")
    s.set_defaults(fn=cmd_muse_skill)

    agent_names = sorted(set(agents.ADAPTERS) | set(agents.ALIASES) | {"auto"})
    s = sub.add_parser("setup", help="link skills into your agent and add its hooks")
    s.add_argument("--agent", choices=agent_names, help="claude-code, codex, or agents (any agent that reads ~/.agents/skills)")
    s.add_argument("--settings", help="hooks file to edit (default: the agent's own)")
    s.add_argument("--no-hooks", action="store_true")
    s.set_defaults(fn=cmd_setup)

    s = sub.add_parser("unsetup", help="remove reel-to-skill's hooks from your agent")
    s.add_argument("--agent", choices=agent_names)
    s.add_argument("--settings")
    s.set_defaults(fn=cmd_unsetup)

    s = sub.add_parser("log-use", help="count a skill use by hand (for agents without hooks)")
    s.add_argument("skill")
    s.set_defaults(fn=cmd_log_use)

    s = sub.add_parser("run-plans", help="have your agent write install plans for decoded reels (used by the schedule)")
    s.add_argument("--print", action="store_true", help="show the command, run nothing")
    s.set_defaults(fn=cmd_run_plans)

    s = sub.add_parser("hook", help="entry point for agent hooks (reads JSON on stdin)")
    s.add_argument("event", choices=["session-start", "usage"])
    s.set_defaults(fn=cmd_hook)

    s = sub.add_parser("discover", help="find new skills on GitHub that fit how you work")
    s.add_argument("action", choices=["run", "latest", "seen", "enable", "disable", "status", "cron"])
    s.add_argument("--every", type=float, help="with enable: days between runs (7 weekly, 2 every other day)")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_discover)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    cfg = Config.load(Path(args.home).expanduser().resolve() if args.home else None)
    return args.fn(cfg, args)


if __name__ == "__main__":
    sys.exit(main())
