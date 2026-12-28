"""Articles you saved in Readeck: as an issue whose sections are your labels, or as one source among others.

It only ever reads: the list of bookmarks, their text and their pictures. Its address and API token are kept in
the data folder, apart from the settings file, so that the file can be shown to someone."""
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from . import config, extract, images
from .config import Section, Source
from .links import key

PAGE, MAX_PAGES = 100, 30
MIN_WORDS = 80                  # less than this is a video, a picture, or a page that couldn't be read
OTHER = "Other"


# ── the connection ───────────────────────────────────────────────────
def _file():
    return config.data_root() / "readeck.json"


def connection() -> tuple[str, str]:
    """(address, token); both "" when it isn't connected. The container's own settings come first."""
    if os.environ.get("READECK_URL", "").strip() and os.environ.get("READECK_TOKEN", "").strip():
        return os.environ["READECK_URL"].strip().rstrip("/"), os.environ["READECK_TOKEN"].strip()
    try:
        c = json.loads(_file().read_text(encoding="utf-8"))
        return c["address"], c["token"]
    except (OSError, ValueError, KeyError, TypeError):
        return "", ""


def connected() -> bool:
    return bool(connection()[0])


def _get(path: str, accept: str = "application/json", at=None) -> bytes:
    """Readeck may give links with its public address: they're always read through the one that was set."""
    base, token = at or connection()
    if not base:
        raise RuntimeError("Readeck isn't connected. Connect it in Settings.")
    parts = urllib.parse.urlsplit(path)
    req = urllib.request.Request(base + parts.path + (f"?{parts.query}" if parts.query else ""),
                                 headers={"Authorization": f"Bearer {token}", "Accept": accept, "User-Agent": "Waraqa"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def connect(address: str, token: str):
    """Try it, then remember it. Raises ValueError in plain words."""
    address, token = address.strip().rstrip("/"), token.strip()
    if address and "://" not in address:
        address = "http://" + address
    if not config._is_url(address) or not token:
        raise ValueError("It needs the address you open Readeck at, and an API token from its settings.")
    try:
        if not isinstance(json.loads(_get("/api/bookmarks?limit=1", at=(address, token))), list):
            raise ValueError
    except urllib.error.HTTPError as exc:
        raise ValueError("Readeck didn't accept that token." if exc.code in (401, 403) else
                         f"That address answered, but not as Readeck does ({exc.code}).") from None
    except (OSError, UnicodeError):
        raise ValueError("Nothing answered at that address. Use the one that works from this machine, not “localhost”.") from None
    except ValueError:
        raise ValueError("That address answered, but it isn't Readeck.") from None
    _file().parent.mkdir(parents=True, exist_ok=True)
    tmp = _file().with_suffix(".new")
    tmp.touch(mode=0o600)
    tmp.write_text(json.dumps({"address": address, "token": token}), encoding="utf-8")
    tmp.replace(_file())


def disconnect():
    _file().unlink(missing_ok=True)


# ── what's there ─────────────────────────────────────────────────────
def _when(value) -> datetime | None:
    try:
        d = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def bookmarks(since: datetime | None = None, most: int = PAGE * MAX_PAGES) -> list:
    """Your bookmarks, newest first; only those saved after `since`, if given."""
    out, sort = [], "&sort=-created"
    for page in range(MAX_PAGES):
        path = f"/api/bookmarks?limit={PAGE}&offset={page * PAGE}"
        try:
            batch = json.loads(_get(path + sort))
        except urllib.error.HTTPError as exc:
            if not sort or not 400 <= exc.code < 500 or exc.code in (401, 403):
                raise
            sort = ""                                    # an older Readeck
            batch = json.loads(_get(path))
        out += [b for b in batch if not b.get("is_deleted") and _when(b.get("created"))]
        old = sort and since and batch and all((_when(b.get("created")) or since) < since for b in batch)
        if len(batch) < PAGE or old or len(out) >= most:
            break
    out.sort(key=lambda b: _when(b["created"]), reverse=True)
    return [b for b in out if not since or _when(b["created"]) >= since][:most]


def label_name(label: str) -> str:
    label = " ".join(str(label).split())
    return label[:1].upper() + label[1:]


def labels() -> list:
    """Every label in use, in alphabetical order."""
    try:
        found = [x["name"] for x in json.loads(_get("/api/bookmarks/labels")) if x.get("name")]
    except (urllib.error.HTTPError, ValueError, TypeError, KeyError):
        found = [x for b in bookmarks(most=1000) for x in b.get("labels") or [] if isinstance(x, str)]
    return sorted({label_name(x) for x in found if x.strip()}, key=str.lower)


def saved_links() -> set:
    return {key(b["url"]) for b in bookmarks(most=1000) if b.get("url")}


def _unread(b) -> bool:
    return not b.get("is_archived") and (b.get("read_progress") or 0) < 100


# ── which ones an issue gets ─────────────────────────────────────────
def _waiting(cfg) -> dict:
    try:
        return json.loads((cfg.data_dir / "waiting.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _since_last(cfg, now, ignore_day) -> datetime:
    from . import schedule
    return now - timedelta(days=schedule.covers(cfg, now, ignore_day) + 1)     # (a day over: what was printed is known)


def wanted(cfg, unread: bool, saved: str, days: int, seen: dict, now: datetime, ignore_day=None) -> list:
    """The bookmarks an issue could print, newest first. "last" means saved since the last issue, along
    with what didn't fit in it: that has been waiting."""
    waiting = _waiting(cfg) if saved == "last" else {}
    since = {"last": _since_last(cfg, now, ignore_day), "days": now - timedelta(days=days)}.get(saved)
    found = bookmarks(None if waiting else since)
    out = [b for b in found if (not since or _when(b["created"]) >= since or str(b.get("id")) in waiting)
           and b.get("url") not in seen and (_unread(b) or not unread)]
    if saved == "last":
        here = {str(b.get("id")) for b in found}
        keep = {k: v for k, v in waiting.items() if k in here} | {str(b["id"]): f"{now:%Y-%m-%d}" for b in out if str(b["id"]) not in waiting}
        cfg.data_dir.mkdir(parents=True, exist_ok=True)
        (cfg.data_dir / "waiting.json").write_text(json.dumps(keep), encoding="utf-8")
    return out


def story(b: dict, source: Source):
    """A bookmark as a story, with its text. Its picture is fetched later, if it's printed."""
    from .plan import Story, _log
    title, body = (b.get("title") or b.get("url") or "").strip(), ""
    if b.get("has_article"):
        try:
            body = extract.clean(_get(f"/api/bookmarks/{b['id']}/article", accept="text/html").decode("utf-8", "replace"))
        except Exception as exc:
            _log(f"Readeck: could not read “{title[:60]}” ({exc.__class__.__name__})")
    if extract.words(extract.text_of(body)) < MIN_WORDS:
        body = ""
    lang = (b.get("lang") or "")[:2].lower()
    if lang not in ("ar", "en"):
        lang = extract.detect_lang(title + " " + extract.text_of(body)[:2000])
    st = Story(source=source, title=title, link=b.get("url") or "", published=_when(b.get("published")) or _when(b["created"]), lang=lang,
               summary=(b.get("description") or "").strip(), body=body, author=", ".join(a for a in b.get("authors") or [] if isinstance(a, str))[:80])
    st.id = "r" + re.sub(r"\W", "", str(b.get("id")))[:14].lower()
    st._saved = _when(b["created"])
    st._site = b.get("site_name") or b.get("site") or "Readeck"
    st._picture = ((b.get("resources") or {}).get("image") or {}).get("src") or ""
    return st


def picture(st, size: tuple):
    try:
        return images.prepare_bytes(_get(st._picture, accept="image/*"), *size)
    except Exception:
        return None


# ── as one source of an issue ────────────────────────────────────────
def candidates(cfg, src: Source, seen: dict, now: datetime, ignore_day=None) -> list:
    pick = {x.lower() for x in src.labels}
    found = [b for b in wanted(cfg, src.unread, src.saved, src.saved_days, seen, now, ignore_day)
             if not pick or pick & {label_name(x).lower() for x in b.get("labels") or []}]
    with ThreadPoolExecutor(max_workers=4) as pool:
        out = list(pool.map(lambda b: story(b, src), found[:src.max + 5]))
    for n, st in enumerate(out):
        st.rank, st._when, st._place, st._front = n, st._saved, 0.0, 0.0
    return out


# ── as a whole issue, a section for each label ───────────────────────
def sections_in_order(cfg, found: set) -> list:
    """Your order; labels that are new since then come after it, before Other if that's last."""
    order = [x for x in cfg.labels if x not in cfg.labels_out]
    new = sorted((x for x in found if x not in order and x not in cfg.labels_out and x != OTHER), key=str.lower)
    if OTHER in order:
        at = len(order) - 1 if order[-1] == OTHER else len(order)
        return order[:at] + new + order[at:]
    return order + new + ([OTHER] if OTHER not in cfg.labels_out else [])


def build_plan(cfg, number: int, now: datetime, ignore_day=None):
    from . import plan
    seen = {k: v for k, v in plan.load_seen(cfg).items() if v != ignore_day}
    if not connected():
        raise RuntimeError("Readeck isn't connected. Connect it in Settings.")
    try:
        found = wanted(cfg, cfg.readeck_unread, cfg.readeck_saved, cfg.readeck_days, seen, now, ignore_day)
    except (OSError, ValueError) as exc:
        from .feeds import why
        raise RuntimeError(f"Readeck couldn't be read ({why(exc)}).") from exc
    if cfg.readeck_first == "oldest":
        found.reverse()
    mine = {id(b): [label_name(x) for x in b.get("labels") or [] if isinstance(x, str) and x.strip()] or [OTHER] for b in found}
    order = sections_in_order(cfg, {x for names in mine.values() for x in names})
    # An article with two labels goes to the first of them; one with only removed labels isn't printed.
    placed = [(b, next((x for x in order if x in mine[id(b)]), None)) for b in found]
    placed = [(b, sec) for b, sec in placed if sec]
    limit = cfg.article_limit or len(placed)
    stories = []
    with ThreadPoolExecutor(max_workers=4) as pool:         # a few more than fit, as some have no text
        for i in range(0, len(placed), 20):
            stories += pool.map(lambda x: story(x[0], Source(name="Readeck", url="", section=x[1], kind="readeck")), placed[i:i + 20])
            if sum(bool(s.body) for s in stories) >= limit:
                break
    articles = [s for s in stories if s.body][:limit]
    edition = plan.Edition(date=now, number=number)
    if not articles:
        return edition
    last = stories.index(articles[-1])
    edition.briefs = [s for s in stories[:last + 1] if not s.body][: cfg.max_briefs]
    articles.sort(key=lambda s: order.index(s.section))
    size = images.limits(cfg)
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda s: setattr(s, "image", picture(s, size) if s._picture else None), articles))
    opening = [s for s in articles if s.section == articles[0].section]
    first = [s for s in opening if s.image] or opening
    first = [s for s in first if s.lang == cfg.lead_lang] or first
    edition.lead = max(first, key=lambda s: s.words)
    edition.articles = plan.lead_first(articles, edition.lead)
    edition.sections = [Section(name=x, name_ar="أخرى" if x == OTHER else x) for x in order if any(s.section == x for s in articles)]
    for s in articles:
        s.kind, s._score = "article", 0.5
    used = round(sum(s.minutes for s in articles))
    plan._log(f"edition {number}: {len(articles)} saved articles (~{used} min) of {len(placed)}")
    edition.report = {"number": number, "date": now.isoformat(), "articles": len(articles), "briefs": len(edition.briefs), "minutes": used, "failed": [],
                      "stories": [plan.story_row(s) for s in edition.articles]}
    return edition
