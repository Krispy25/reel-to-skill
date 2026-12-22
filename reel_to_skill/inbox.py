"""The reel inbox: one small JSON file per shared reel.

File name: inbox/<YYYYMMDD-HHMMSS>-<random>.json
Content:   {"url": "...", "caption": "...", "shared_at": "...", "source": "ios-shortcut"}

The iPhone Shortcut writes these through the GitHub contents API (or into an
iCloud folder). A plain .txt file holding just a link works too. The tool adds
"status" ("new", "decoded", "planned", "installed", "skipped", "failed"),
"reel_id" and "error" as it works, and moves finished items to inbox/archive/.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
import shutil
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from . import handoff as handoff_mod
from .config import Config

SUFFIXES = (".json", ".txt", ".md")
STATUSES = ("new", "decoded", "planned", "installed", "skipped", "failed")
FINAL = ("installed", "skipped")

URL_RE = re.compile(r"https?://[^\s\"'<>]+", re.I)
SHORTCODE_RE = re.compile(r"instagram\.com/(?:[\w.]+/)?(?:reel|reels|p|tv)/([A-Za-z0-9_-]+)", re.I)


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def normalize_url(url: str) -> str:
    """Drop tracking query strings (igsh=...) and fragments; keep the path."""
    url = url.strip().rstrip(".,)")
    if url.startswith("file://"):
        return url
    parts = urlsplit(url if "://" in url else "https://" + url)
    host = parts.netloc.lower()
    if host.startswith("m."):
        host = "www." + host[2:]
    if host == "instagram.com":
        host = "www.instagram.com"
    keep_query = "" if "instagram.com" in host else parts.query
    path = parts.path or "/"
    if "instagram.com" in host and not path.endswith("/"):
        path += "/"
    return urlunsplit(("https", host, path, keep_query, ""))


def reel_id_for(url: str) -> str:
    m = SHORTCODE_RE.search(url)
    if m:
        return m.group(1)
    return "r" + hashlib.sha1(url.encode()).hexdigest()[:10]


@dataclass
class Item:
    path: Path
    url: str
    caption: str = ""
    shared_at: str = ""
    source: str = ""
    status: str = "new"
    error: str = ""
    reel_id: str = ""
    updated_at: str = ""
    extra: dict = field(default_factory=dict)

    def to_json(self) -> dict:
        data = {k: v for k, v in asdict(self).items() if k not in ("path", "extra")}
        data.update(self.extra)
        return {k: v for k, v in data.items() if v not in ("", None)}

    @property
    def name(self) -> str:
        return self.path.name


def _parse(path: Path) -> Item | None:
    try:
        raw = path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return None
    if not raw:
        return None
    data: dict = {}
    ho = handoff_mod.parse(raw, path.suffix)
    if ho:
        # A reel another AI already worked out (Muse, ChatGPT...). Untrusted, like everything else.
        link = ho.get("reel_url") or ho.get("repo_url") or ""
        if not link:
            return None
        url = normalize_url(link)
        rid = reel_id_for(url) if ho.get("reel_url") else "h" + hashlib.sha1(link.encode()).hexdigest()[:10]
        return Item(path=path, url=url, shared_at=ho.get("written_at", ""), source=ho.get("written_by", "handoff"),
                    reel_id=rid, extra={"handoff": ho})
    if path.suffix == ".md":
        return None
    if path.suffix == ".json":
        try:
            loaded = json.loads(raw)
            if isinstance(loaded, dict):
                data = loaded
        except json.JSONDecodeError:
            data = {}
    if not data.get("url"):
        # A .txt file, or JSON the Shortcut mangled: take the first link in it.
        m = URL_RE.search(raw)
        if not m:
            return None
        data = {"url": m.group(0), "caption": raw.replace(m.group(0), "").strip()[:2000]}
    url = normalize_url(str(data.pop("url")))
    known = {k: str(data.pop(k, "") or "") for k in ("caption", "shared_at", "source", "status", "error", "reel_id", "updated_at")}
    item = Item(path=path, url=url, extra=data, **known)
    item.status = item.status if item.status in STATUSES else "new"
    item.reel_id = item.reel_id or reel_id_for(url)
    return item


def scan(cfg: Config, include_archive: bool = False) -> list[Item]:
    """Every inbox item, oldest first."""
    items: list[Item] = []
    dirs = list(cfg.inbox_dirs)
    if include_archive:
        dirs.append(cfg.archive_dir)
    seen: set[Path] = set()
    for d in dirs:
        if not d.is_dir():
            continue
        for path in sorted(d.iterdir()):
            if path in seen or not path.is_file() or path.suffix not in SUFFIXES or path.name.startswith("."):
                continue
            seen.add(path)
            item = _parse(path)
            if item:
                items.append(item)
    items.sort(key=sort_key)
    return items


def sort_key(item: Item) -> tuple:
    """Oldest first, by the time written inside the file (any time zone), then the file's age.

    File names don't matter: Muse names notes after the tool (inbox/context7.md),
    the Shortcut names them after the date.
    """
    when = None
    if item.shared_at:
        try:
            when = datetime.fromisoformat(item.shared_at.replace("Z", "+00:00"))
            if when.tzinfo is None:
                when = when.replace(tzinfo=timezone.utc)
        except ValueError:
            when = None
    if when is None:
        try:
            when = datetime.fromtimestamp(item.path.stat().st_mtime, timezone.utc)
        except OSError:
            when = datetime.max.replace(tzinfo=timezone.utc)
    return (when, item.name)


def pending(cfg: Config) -> list[Item]:
    return [i for i in scan(cfg) if i.status not in FINAL]


def find(cfg: Config, key: str) -> Item | None:
    """Find an item by reel id, file name or URL."""
    for item in scan(cfg, include_archive=True):
        if key in (item.reel_id, item.name, item.path.stem, item.url) or normalize_url(key) == item.url:
            return item
    return None


def save(item: Item) -> None:
    item.updated_at = now_iso()
    if item.path.suffix != ".json":
        old = item.path
        item.path = old.with_suffix(".json")
        old.unlink(missing_ok=True)
    item.path.write_text(json.dumps(item.to_json(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def set_status(item: Item, status: str, error: str = "") -> None:
    if status not in STATUSES:
        raise ValueError(f"unknown status {status!r}; use one of {', '.join(STATUSES)}")
    item.status = status
    item.error = error
    save(item)


def archive(cfg: Config, item: Item) -> Path:
    """Move a finished item into inbox/archive/ (inside the repo, so it is tracked)."""
    cfg.archive_dir.mkdir(parents=True, exist_ok=True)
    dest = cfg.archive_dir / item.path.with_suffix(".json").name
    if dest.exists() and dest != item.path:
        dest = dest.with_name(f"{dest.stem}-{random.randint(1000, 9999)}.json")
    item.updated_at = now_iso()
    dest.write_text(json.dumps(item.to_json(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if item.path != dest:
        item.path.unlink(missing_ok=True)
    item.path = dest
    return dest


def collect_external(cfg: Config) -> list[Path]:
    """Move items from extra inbox folders (iCloud) into the repo inbox so git tracks them."""
    moved: list[Path] = []
    for d in cfg.inbox_dirs:
        if d.resolve() == cfg.repo_inbox.resolve() or not d.is_dir():
            continue
        cfg.repo_inbox.mkdir(parents=True, exist_ok=True)
        for path in sorted(d.iterdir()):
            if not path.is_file() or path.suffix not in SUFFIXES or path.name.startswith("."):
                continue
            dest = cfg.repo_inbox / path.name
            if dest.exists():
                dest = dest.with_name(f"{dest.stem}-{random.randint(1000, 9999)}{dest.suffix}")
            shutil.copy2(path, dest)
            path.unlink()
            moved.append(dest)
    return moved


def add(cfg: Config, url: str, caption: str = "", source: str = "cli") -> Item:
    """Add a reel by hand (handy on a computer, and for tests)."""
    cfg.repo_inbox.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    path = cfg.repo_inbox / f"{stamp}-{random.randint(1000, 9999)}.json"
    url = normalize_url(url)
    item = Item(path=path, url=url, caption=caption, shared_at=now_iso(), source=source, reel_id=reel_id_for(url))
    save(item)
    return item


def duplicates_of(cfg: Config, item: Item) -> list[Item]:
    return [o for o in scan(cfg, include_archive=True) if o.url == item.url and o.path != item.path]
