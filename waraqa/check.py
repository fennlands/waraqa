"""Find, in Edit: is there something to read at this address? For a website, its feed is looked for."""
import re
from urllib.parse import urljoin, urlsplit

from lxml import html as lhtml

from . import extract, feeds
from .links import key, page_links

TYPES = ("application/rss+xml", "application/atom+xml")


def _announced(page: bytes, base: str) -> list[str]:
    try:
        doc = lhtml.fromstring(page)
    except Exception:
        return []
    found = []
    for el in doc.xpath("//link[@href]"):
        if (el.get("type") or "").lower() in TYPES and "alternate" in (el.get("rel") or "").lower():
            url = urljoin(base, el.get("href"))
            if url.startswith(("http://", "https://")) and "comments" not in url:
                found.append(url)
    return found


def _describe(entries, url: str, title: str) -> dict:
    full = sum(extract.words(feeds.plain(e.content)) >= 250 for e in entries[:10])
    langs = [extract.detect_lang(e.title) for e in entries[:10]]
    newest = max((e.published for e in entries if e.published), default=None)
    return {"ok": True, "url": url, "name": title, "count": len(entries),
            "titles": [e.title for e in entries[:4]],
            "lang": "ar" if langs.count("ar") > len(langs) / 2 else "en",
            "newest": newest.isoformat() if newest else "",
            "full_text": full >= max(1, len(entries[:10]) // 2)}


def _placement(entries, final: str, page: bytes | None, named: dict = {}) -> dict:
    """How to tell which stories the site puts first: from its front page ("front"), or from the feed's own order
    when that isn't by date ("ordered")."""
    home = final
    if page is None:
        home = "/".join(entries[0].link.split("/")[:3]) + "/"
        try:
            page, home = feeds.get(home, timeout=8, retry=False, **named)
        except Exception:
            page = None
    if page:
        try:
            if len({key(u) for u, _ in page_links(page, home)} & {key(e.link) for e in entries[:30]}) >= 3:
                return {"front": home}
        except Exception:
            pass
    dates = [e.published for e in entries[:20] if e.published]
    later = sum((b - a).total_seconds() > 600 for a, b in zip(dates, dates[1:]))
    return {"ordered": True} if len(dates) >= 6 and later / (len(dates) - 1) > 0.25 else {}


def _title(data: bytes) -> str:
    from lxml import etree
    try:
        root = etree.fromstring(data, etree.XMLParser(recover=True, resolve_entities=False, no_network=True))
        for el in root.iter():
            if isinstance(el.tag, str) and etree.QName(el).localname == "title":
                return " ".join("".join(el.itertext()).split())[:80]
    except Exception:
        pass
    return ""


GOOGLE = {"en": "hl=en-US&gl=US&ceid=US:en", "ar": "hl=ar&gl=EG&ceid=EG:ar"}
# Where sites usually keep their feed. Many that refuse their pages to anything but a browser still allow it.
USUAL = ("feed/", "rss.xml", "rss", "feed.xml", "atom.xml", "index.xml")


def google(address: str, lang: str = "", days: int = 3) -> tuple | None:
    """A site that doesn't let feed readers in: (its headlines as Google News lists them, that feed's address, its name)."""
    host = (urlsplit(address).hostname or "").lower()
    for start in ("www.", "feeds.", "feed.", "rss."):
        host = host.removeprefix(start)
    if not host or "google." in host:
        return None
    best = None
    for code, where in GOOGLE.items():
        if lang in GOOGLE and code != lang:
            continue
        url = f"https://news.google.com/rss/search?q=when:{days}d+site:{host}&{where}"
        try:
            entries = _parse(feeds.get(url, timeout=15, retry=False)[0])
        except Exception:
            continue
        if entries and (best is None or len(entries) > len(best[0])):
            outlets = [p[1] for p in (e.title.rsplit(" - ", 1) for e in entries) if len(p) == 2]
            best = entries, url, max(set(outlets), key=outlets.count) if outlets else host
    return best


def _headlines(address: str) -> dict | None:
    found = google(address)
    if not found:
        return None
    entries, url, name = found
    for e in entries:
        e.title = e.title.rsplit(" - ", 1)[0]                          # "Headline - Outlet"
    return _describe(entries, url, name) | {"headlines": True, "refused": True, "full_text": False}


def _guess(address: str, named: dict) -> tuple | None:
    """(entries, address, body) of a feed at one of the usual places: beside the page that was pasted, then the site's own."""
    parts = urlsplit(address)
    root = f"{parts.scheme}://{parts.netloc}/"
    beside = address.split("?")[0].split("#")[0].rstrip("/") + "/"
    for url in ([beside + "feed/"] if beside != root else []) + [root + u for u in USUAL]:
        try:
            body, final = feeds.get(url, timeout=8, retry=False, **named)
        except Exception:
            continue
        entries = _parse(body)
        if entries:
            return entries, url, final, body
    return None


def _found(entries, url: str, title: str, final: str, page, named: dict) -> dict:
    """What there is at this feed, and whether its articles can be read too."""
    out = _describe(entries, url, title) | _placement(entries, final, page, named)
    if not out["full_text"]:
        try:
            feeds.get(entries[0].link, timeout=8, retry=False, **named)
        except Exception as exc:
            if feeds.refused(exc):
                out |= {"headlines": True, "refused": True, "articles": True}
    return out


def find(address: str, agent: str = "") -> dict:
    """agent: the name to introduce Waraqa as, for a site that refused it under its own."""
    address, agent = (address or "").strip(), (agent or "").strip()
    if address and "://" not in address:
        address = "https://" + address
    try:
        fine = urlsplit(address).scheme in ("http", "https") and urlsplit(address).hostname
    except ValueError:
        fine = False
    if not fine:
        return {"ok": False, "error": "That doesn't look like a web address."}
    if agent and not re.fullmatch(r"[ -~]{1,300}", agent):
        return {"ok": False, "error": "The name can only have plain letters, numbers and signs.", "refused": True}
    named = {"agent": agent} if agent else {}
    try:
        data, final = feeds.get(address, timeout=15, retry=False, **named)
    except Exception as exc:
        why = feeds.why(exc)
        if feeds.refused(exc):
            if guess := _guess(address, named):
                return _found(guess[0], guess[1], _title(guess[3]), guess[2], None, named)
            if found := _headlines(address):
                return found
        text = {"HTTP 403": "The site refuses automated readers, so it can't be used.",
                "HTTP 401": "The site needs a login, so it can't be used.",
                "HTTP 404": "There's nothing at that address."}.get(why, f"The site couldn't be reached ({why}).")
        return {"ok": False, "error": text, "refused": feeds.refused(exc)}
    entries = _parse(data)
    if entries:
        return _found(entries, address, _title(data), final, None, named)
    refused = False
    for url in _announced(data, final)[:4]:
        try:
            body, _ = feeds.get(url, timeout=15, retry=False, **named)
        except Exception as exc:
            refused = refused or feeds.refused(exc)
            continue
        entries = _parse(body)
        if entries:
            return _found(entries, url, _title(body), final, data, named)
    if guess := _guess(final, named):
        return _found(guess[0], guess[1], _title(guess[3]), final, data, named)
    if refused and (found := _headlines(final)):
        return found
    return {"ok": False, "error": "No feed found there. Look for “RSS” on the site and paste that address.", "refused": refused}


def _parse(body: bytes) -> list:
    try:
        return feeds.parse(body)
    except Exception:
        return []
