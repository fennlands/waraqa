"""Downloading and parsing RSS / Atom feeds (no third-party feed library needed)."""
import html
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import requests
from lxml import etree, html as lhtml

from . import __version__

# Waraqa says plainly what it is, with a page where a site can read about it. One that refuses it gives headlines through
# Google News (check.py), unless whoever added it chose another name for it (introduce_as on a source; empty to start with).
# It doesn't start the way browsers and crawlers do: some sites refuse that.
UA = f"Waraqa/{__version__} (personal RSS reader; +https://github.com/fennlands/waraqa)"
HEADERS = {"User-Agent": UA, "Accept-Language": "en,ar;q=0.8",
           "Accept": "application/rss+xml, application/atom+xml, text/html;q=0.9, application/xml;q=0.8, */*;q=0.7"}

_session = requests.Session()
_session.headers.update(HEADERS)

# url -> extra request headers, or None.
headers_for = None

# Files on this computer are read only for a paper whose own sources are files (the tests). Otherwise
# a feed could link to file:///data/config.toml and have it printed.
local_files = False

RETRY_WAITS = (4, 15)   # seconds before the 2nd and 3rd attempt


def _transient(exc) -> bool:
    """A dropped connection, a timeout, or a server that's briefly overloaded (5xx, 429).
    A site refusing access (403 and the like) is not retried."""
    status = getattr(getattr(exc, "response", None), "status_code", None) or getattr(exc, "code", None)
    if isinstance(exc, (TooSlow, TooBig)):
        return False
    if status is not None:
        return status >= 500 or status == 429
    return True


MOST = 40 * 1024 * 1024         # no article, feed or photo needs more than this
LONGEST = 3                     # a whole download may take this many times the timeout


class TooSlow(Exception):
    """The site kept sending, but never finished."""


class NotAWebAddress(Exception):
    """A link to a file on this computer, or something else that isn't a web page."""


class TooBig(Exception):
    """Far more than a page or a photo."""


def _get_once(url: str, timeout: int, agent: str = ""):
    """One attempt, with a limit on the whole download: a timeout alone only limits each pause, so a
    site sending a byte at a time could hold up the paper for ever."""
    result = {}

    def go():
        try:
            result["ok"] = _download(url, timeout, agent)
        except Exception as exc:
            result["failed"] = exc
    t = threading.Thread(target=go, daemon=True)
    t.start()
    t.join(timeout * LONGEST)
    if "failed" in result:
        raise result["failed"]
    if "ok" not in result:
        raise TooSlow(url)
    return result["ok"]


def _download(url: str, timeout: int, agent: str = ""):
    extra = {"User-Agent": agent} if agent else (headers_for(url) if headers_for else None) or {}
    with _session.get(url, timeout=timeout, headers=extra, stream=True) as r:
        r.raise_for_status()
        data = bytearray()
        for chunk in r.iter_content(65536):
            data += chunk
            if len(data) > MOST:
                raise TooBig(url)
        return bytes(data), r.url


def why(exc) -> str:
    """A short reason for a failed fetch, with the HTTP status when there is one:
    "HTTP 403" (refused), "HTTP 404" (not found), "ConnectionError" …"""
    status = getattr(getattr(exc, "response", None), "status_code", None) or getattr(exc, "code", None)
    return f"HTTP {status}" if status else exc.__class__.__name__


REFUSED = ("HTTP 401", "HTTP 403", "HTTP 451")


def refused(exc) -> bool:
    """The site answered, and said no."""
    return why(exc) in REFUSED


def named(src) -> dict:
    """For get(): the name this source is given instead of Waraqa's, when somebody chose one (introduce_as)."""
    return {"agent": src.introduce_as} if getattr(src, "introduce_as", "") else {}


def get(url: str, timeout: int = 25, retry: bool = True, agent: str = ""):
    """Return (body bytes, final url). Supports file:// for testing. agent: a name to give instead of Waraqa's.
    Retries twice, after a short wait, when the failure looks temporary."""
    if not url.lower().startswith(("http://", "https://")):
        if not (local_files and url.startswith("file://")):
            raise NotAWebAddress(url[:200])
        return Path(url[7:]).read_bytes(), url
    for wait in (RETRY_WAITS if retry else ()) + (None,):
        try:
            return _get_once(url, timeout, agent)
        except Exception as exc:
            if wait is None or not _transient(exc):
                raise
            time.sleep(wait)


@dataclass
class Entry:
    title: str
    link: str
    published: datetime | None = None
    summary: str = ""        # HTML
    content: str = ""        # HTML (full text, when the feed carries it)
    author: str = ""
    image: str = ""
    extra: dict = field(default_factory=dict)


def _local(el) -> str:
    try:
        return etree.QName(el).localname.lower()
    except ValueError:
        return ""


def _text(el) -> str:
    return (el.text or "").strip() if el is not None else ""


def _date(value: str):
    value = (value or "").strip()
    if not value:
        return None
    try:
        d = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        try:
            d = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    try:
        d = d.astimezone(timezone.utc)
    except (OverflowError, ValueError):
        return None
    # A date well in the future (9999-12-31, say) is a mistake: treat the story as undated.
    return d if d < datetime.now(timezone.utc) + timedelta(days=2) else None


def _width(el) -> int:
    """A media element's stated width, or 0 when it gives none (first listed wins then)."""
    try:
        return int(el.get("width") or 0)
    except ValueError:
        return 0


def _first_img(fragment: str) -> str:
    m = re.search(r'<img[^>]+src=["\']([^"\']+)', fragment or "", re.I)
    return m.group(1) if m else ""


def parse(data: bytes) -> list[Entry]:
    parser = etree.XMLParser(recover=True, resolve_entities=False, no_network=True, huge_tree=True)
    root = etree.fromstring(data, parser)
    if root is None:
        return []
    items = [el for el in root.iter() if _local(el) in ("item", "entry")]
    out = []
    for it in items:
        e = Entry(title="", link="")
        pics = []                          # every image the item lists; the widest wins
        for ch in it:
            name = _local(ch)
            if name == "title":
                # Some feeds escape their titles twice: undo the second layer.
                e.title = html.unescape(" ".join("".join(ch.itertext()).split()))
            elif name == "link":
                href = ch.get("href")
                if href and ch.get("rel", "alternate") == "alternate":
                    e.link = e.link or href
                elif not href and _text(ch):
                    e.link = _text(ch)
            elif name in ("pubdate", "published", "updated", "date") and not e.published:
                e.published = _date(_text(ch))
            elif name in ("category", "subject"):          # the site's own labels
                tag = " ".join((ch.get("term") or ch.get("label") or _text(ch)).split())
                if tag and len(tag) < 60 and not tag.startswith("http"):
                    e.extra.setdefault("tags", []).append(tag)
            elif name in ("description", "summary"):
                e.summary = e.summary or "".join(ch.itertext())
            elif name in ("encoded", "content"):
                body = "".join(ch.itertext()) if ch.get("type") != "xhtml" else \
                    "".join(etree.tostring(c, encoding="unicode") for c in ch)
                if len(body) > len(e.content):
                    e.content = body
            elif name in ("creator", "author"):
                nm = ch.find("{*}name")
                e.author = e.author or (_text(nm) if nm is not None else " ".join("".join(ch.itertext()).split()))
            if name == "thumbnail" and ch.get("url"):
                pics.append(ch)
            if name in ("content", "enclosure") and ch.get("url"):
                t = (ch.get("type") or ch.get("medium") or "").lower()
                if "image" in t or re.search(r"\.(jpe?g|png|webp)(\?|$)", ch.get("url"), re.I):
                    pics.append(ch)
            if name == "group":  # media:group
                pics += [g for g in ch if _local(g) in ("content", "thumbnail") and g.get("url")]
        if pics:
            # Feeds often list several sizes: take the widest.
            e.image = max(pics, key=lambda c: _width(c)).get("url")
        if not e.link:
            guid = it.find("{*}guid")
            if guid is not None and _text(guid).startswith("http"):
                e.link = _text(guid)
        e.image = e.image or _first_img(e.content) or _first_img(e.summary)
        if e.title and e.link:
            out.append(e)
    return out


def plain(fragment: str) -> str:
    """HTML fragment -> plain text."""
    if not fragment or not fragment.strip():
        return ""
    try:
        doc = lhtml.fragment_fromstring(fragment, create_parent="div")
        text = doc.text_content()
    except Exception:
        text = re.sub(r"<[^>]+>", " ", fragment)
    return " ".join(text.split())
