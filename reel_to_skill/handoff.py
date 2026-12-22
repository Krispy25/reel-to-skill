"""Handoff files: a reel already worked out by another AI (Muse, ChatGPT, anything).

Any agent that can write a file to the repo can drop one of these into inbox/.
Two shapes are accepted, so agents can use whichever is easier for them.

Markdown (inbox/<anything>.md):

    ---
    type: reel-handoff
    version: 1
    reel_url: https://www.instagram.com/reel/ABC123/
    tool_name: pdf-notes
    repo_url: https://github.com/owner/repo
    kind: skill            # skill, mcp, plugin, cli, other, unknown
    confidence: high       # high, medium, low
    written_by: muse
    written_at: 2026-12-23T10:00:00Z
    ---
    ## What it does
    ...
    ## How the reel says to install it
    ...
    ## Notes
    ...
    ## Tools listed          # only for posts that list several tools
    - Context7: https://github.com/upstash/context7 (docs for coding agents)
    - Some Tool: not found

JSON (inbox/<anything>.json): the same keys, plus "summary", "install_hint"
and "notes" as strings, and "tools" as a list of {"name", "repo_url", "note"}.

A handoff is a claim written by another AI from a stranger's video. reel-to-skill
treats every word of it as untrusted: the agent still checks the repo itself before
planning anything, and never runs a command from a handoff without the user's yes.
"""

from __future__ import annotations

import re

TYPE = "reel-handoff"
KINDS = ("skill", "mcp", "plugin", "cli", "other", "unknown")
FIELDS = ("reel_url", "tool_name", "repo_url", "kind", "confidence", "written_by", "written_at")
REPO_RE = re.compile(r"^https?://(?:www\.)?github\.com/([A-Za-z0-9-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?(?:[#?].*)?$", re.I)
SECTION_RE = re.compile(r"^#{1,3}\s+(.+?)\s*$", re.M)
LIMIT = 4000  # characters kept per text field; a handoff should be short
MAX_TOOLS = 60
GITHUB_IN_TEXT_RE = re.compile(r"https?://(?:www\.)?github\.com/[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", re.I)


def _frontmatter(text: str) -> tuple[dict, str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    meta: dict = {}
    for i, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            return meta, "\n".join(lines[i + 1:])
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*?)\s*(?:#.*)?$", line)
        if m:
            meta[m.group(1).lower()] = m.group(2).strip().strip("\"'")
    return {}, text


def _sections(body: str) -> dict:
    """Split '## Heading' sections into summary / install_hint / notes."""
    out = {"summary": "", "install_hint": "", "notes": "", "tools_listed": ""}
    parts = SECTION_RE.split(body)
    if len(parts) == 1:
        out["summary"] = body.strip()
        return out
    if parts[0].strip():
        out["notes"] = parts[0].strip()
    for heading, text in zip(parts[1::2], parts[2::2]):
        h = heading.lower()
        if "tools" in h and ("list" in h or "named" in h or "mentioned" in h or h.strip() == "tools"):
            key = "tools_listed"
        elif "install" in h:
            key = "install_hint"
        elif "what" in h or "summary" in h or "does" in h:
            key = "summary"
        else:
            key = "notes"
        out[key] = (out[key] + "\n\n" + text.strip()).strip()
    return out


def parse(text: str, suffix: str) -> dict | None:
    """Return a clean handoff dict, or None if the text isn't a handoff."""
    data: dict = {}
    if suffix == ".md":
        meta, body = _frontmatter(text)
        if meta.get("type", "").lower() != TYPE:
            return None
        data = dict(meta)
        data.update(_sections(body))
    elif suffix == ".json":
        import json

        try:
            loaded = json.loads(text)
        except json.JSONDecodeError:
            return None
        if not isinstance(loaded, dict) or str(loaded.get("type", "")).lower() != TYPE:
            return None
        data = loaded
    else:
        return None
    return clean(data)


def parse_tool_lines(text: str) -> list[dict]:
    """'- Name: https://github.com/o/r (note)' becomes {"name", "repo_url", "note"}."""
    tools = []
    for raw in text.splitlines():
        line = raw.strip()
        if not re.match(r"^(?:[-*+]|\d+[.)])\s", line):
            continue
        line = re.sub(r"^(?:[-*+]|\d+[.)])\s*", "", line).strip()
        if not line:
            continue
        m = GITHUB_IN_TEXT_RE.search(line)
        url = m.group(0).rstrip(".,;)") if m else ""
        head = line[: m.start()] if m else line
        if ":" in head:
            name, _, rest = line.partition(":")
        elif m:
            name, rest = head, line[m.start():]
        else:
            name, rest = line, ""
        note = rest.replace(url, "", 1) if url else rest
        note = re.sub(r"^[\s:()\u2013\u2014-]+|[\s()\u2013\u2014-]+$", "", note)
        if note.lower() in ("not found", "none", "unknown"):
            note = "no GitHub link found"
        name = re.sub(r"[\s:\u2013\u2014-]+$", "", name).strip(" *`")
        tools.append({"name": name[:120], "repo_url": url, "note": note[:300]})
        if len(tools) >= MAX_TOOLS:
            break
    return tools


def _clean_tools(value) -> list[dict]:
    if isinstance(value, str):
        items = parse_tool_lines(value)
    elif isinstance(value, list):
        items = []
        for t in value[:MAX_TOOLS]:
            if isinstance(t, dict):
                items.append({"name": str(t.get("name", ""))[:120], "repo_url": str(t.get("repo_url") or "")[:300],
                              "note": str(t.get("note") or "")[:300]})
            elif isinstance(t, str):
                items += parse_tool_lines("- " + t)
    else:
        return []
    for t in items:
        m = REPO_RE.match(t["repo_url"]) if t["repo_url"] else None
        t["repo"] = f"{m.group(1)}/{m.group(2)}" if m else ""
        if t["repo_url"] and not m:
            t["note"] = (t["note"] + "; " if t["note"] else "") + "link is not a plain GitHub repo link"
    return [t for t in items if t["name"] or t["repo_url"]]


def clean(data: dict) -> dict:
    out: dict = {"type": TYPE, "version": str(data.get("version", "1"))}
    for key in FIELDS + ("summary", "install_hint", "notes"):
        value = data.get(key)
        if value is None:
            continue
        if isinstance(value, (list, dict)):
            value = str(value)
        out[key] = str(value).strip()[:LIMIT]
    raw_tools = data.get("tools") if data.get("tools") is not None else data.get("tools_listed", "")
    tools = _clean_tools(raw_tools)
    if tools:
        out["tools"] = tools
    kind = out.get("kind", "unknown").lower()
    out["kind"] = kind if kind in KINDS else "unknown"
    repo = out.get("repo_url", "")
    m = REPO_RE.match(repo) if repo else None
    out["repo"] = f"{m.group(1)}/{m.group(2)}" if m else ""
    if repo and not m:
        out["repo_url_problem"] = "repo_url is not a plain github.com/owner/repo link; find the real repo yourself."
    return out


def is_handoff(extra: dict) -> bool:
    return isinstance(extra.get("handoff"), dict)


def template(reel_url: str = "https://www.instagram.com/reel/XXXX/") -> str:
    return f"""---
type: {TYPE}
version: 1
reel_url: {reel_url}
tool_name: <name of the tool>
repo_url: https://github.com/<owner>/<repo>
kind: <skill | mcp | plugin | cli | other | unknown>
confidence: <high | medium | low>
written_by: <muse | chatgpt | ...>
written_at: <ISO time>
---
## What it does
<two or three sentences>

## How the reel says to install it
<commands or steps shown or said in the reel, copied exactly, or "not shown">

## Notes
<anything unsure, other links, the creator's handle>

## Tools listed
<only if the post lists several tools, one line each, like:
- Context7: https://github.com/upstash/context7 (docs for coding agents)
- Some Tool: not found>
"""
