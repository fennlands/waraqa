"""Stories for papers that aren't daily. A feed only holds its latest ones, so they're collected every hour
and kept in collected.sqlite until the paper prints."""
import hashlib
import sqlite3
import threading
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from . import config, feeds
from .links import key, page_links

EVERY = 60 * 60             # seconds between readings
FRONTS_EVERY = 3            # front pages are read every third time
PER_SOURCE = 60             # the most stories of one source weighed for an issue, spread over its days
_writing = threading.Lock()


def applies(cfg) -> bool:
    return cfg.every != "day"


def _open():
    path = config.data_root() / "collected.sqlite"
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=60)
    db.execute("""CREATE TABLE IF NOT EXISTS stories (feed TEXT, key TEXT, link TEXT, title TEXT, published TEXT,
                  seen TEXT, last TEXT, summary TEXT, content BLOB, author TEXT, image TEXT,
                  place REAL DEFAULT 0, front REAL DEFAULT 0, tags TEXT, PRIMARY KEY (feed, key))""")
    return db


def feed_id(src) -> str:
    """The same feed or page, whatever each issue calls it."""
    return hashlib.sha1("\n".join([src.kind, src.url, src.link_pattern, *src.also_urls]).encode()).hexdigest()[:16]


def _front_page(src, entries) -> str:
    """Where a source's editors place their stories: the page it names, else the home page its stories are on."""
    if src.featured_url:
        return src.featured_url
    if src.ordered or src.kind == "page" or len(entries) < 3:
        return ""
    sites = ["/".join(e.link.split("/")[:3]) for e in entries]
    home = max(set(sites), key=sites.count)
    return home + "/" if home.startswith(("http://", "https://")) and "news.google." not in home else ""


def _with_links(src):
    """A comparison feed: its headlines, and the articles elsewhere that they link to (kept without a title)."""
    from .plan import _entries
    links = lambda html, base: [u for u, _ in page_links(f"<html><body>{html}</body></html>", base, outbound=True)]
    if src.kind == "page":
        data, final = feeds.get(src.url, **feeds.named(src))
        out, elsewhere = [], [u for u, _ in page_links(data, final, outbound=True)]
    else:
        out = [e for e in _entries(src) if e.link and e.title]
        elsewhere = [u for e in out if e.content or e.summary for u in links(e.content or e.summary, e.link)]
    have = {key(e.link) for e in out}
    return out + [feeds.Entry(title="", link=u) for u in dict.fromkeys(elsewhere) if key(u) not in have], []


def _read(src, fronts: bool, signal: bool):
    from .plan import _entries
    if signal:
        return _with_links(src)
    entries = [e for e in _entries(src) if e.link and e.title]
    front = []
    page = _front_page(src, entries) if fronts and not signal else ""
    if page:
        try:
            data, final = feeds.get(page, timeout=10, retry=False, **feeds.named(src))
            mine, order = {key(e.link) for e in entries}, []
            for u, _ in page_links(data, final):
                if key(u) in mine and key(u) not in order:
                    order.append(key(u))
            front = order if len(order) >= (2 if src.featured_url else 3) else []
        except Exception:
            pass                            # it steps aside, as it does for a daily
    return entries, front


def sweep(issues, fronts: bool = True, now=None) -> dict:
    """Read every source of these issues once. Returns {feed id: why it couldn't be read}."""
    now = now or datetime.now(timezone.utc)
    sources = {}
    for cfg in issues:
        for src in cfg.sources + cfg.signals:
            if src.kind == "readeck":
                continue
            old = sources.get(feed_id(src))
            if old is None or old[1] and src in cfg.sources:
                sources[feed_id(src)] = (src, src not in cfg.sources)
            elif src.introduce_as and not old[0].introduce_as:
                sources[feed_id(src)] = (src, old[1])
    if not sources:
        return {}
    failed, new, stamp = {}, 0, now.isoformat()
    with ThreadPoolExecutor(max_workers=6) as pool:
        jobs = {id: pool.submit(_read, src, fronts, signal) for id, (src, signal) in sources.items()}
    with _writing:
        db = _open()
        try:
            for id, job in jobs.items():
                try:
                    entries, front = job.result()
                except Exception as exc:
                    failed[id] = feeds.why(exc)
                    continue
                for n, e in enumerate(entries):
                    long = e.content if len(e.content or "") > 1200 else ""
                    new += db.execute(
                        "INSERT OR IGNORE INTO stories (feed, key, link, title, published, seen, summary, content, author, image, tags)"
                        " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (id, key(e.link), e.link, e.title, e.published.isoformat() if e.published else None, stamp,
                         (e.summary or "")[:4000], zlib.compress(long.encode()) if long else None, e.author, e.image,
                         "\n".join(e.extra.get("tags", [])))).rowcount
                    # The headline may have been improved since; and each hour near the top counts.
                    db.execute("UPDATE stories SET title=?, last=?, place=place+? WHERE feed=? AND key=?",
                               (e.title, stamp, 1 / (1 + n / 4), id, key(e.link)))
                for n, k in enumerate(front):
                    db.execute("UPDATE stories SET front=front+? WHERE feed=? AND key=?", (1 / (1 + n / 4), id, k))
            db.commit()
        finally:
            db.close()
    if new:
        from .plan import _log
        _log(f"collected {new} new stories for later issues")
    return failed


def tidy(issues, now=None):
    """Let go of what no issue could still print. A source still showing a story keeps it, so that it
    isn't taken for a new one."""
    from . import schedule
    now = now or datetime.now(timezone.utc)
    days = max([2 * schedule.gap(c) for c in issues if applies(c)] or [0]) + 3
    old = (now - timedelta(days=days)).isoformat()
    with _writing:
        db = _open()
        try:
            db.execute("DELETE FROM stories WHERE seen < ? AND COALESCE(last, seen) < ?",
                       (old, (now - timedelta(days=3)).isoformat()))
            db.commit()
        finally:
            db.close()


def entries(src, oldest: datetime) -> list:
    """What this source carried since then, newest first, as feed entries. entry.extra says how long it was
    near the top of the feed ("place") and of the front page ("front")."""
    db = _open()
    try:
        rows = db.execute("SELECT link, title, published, seen, summary, content, author, image, place, front, tags"
                          " FROM stories WHERE feed=? AND title<>'' AND COALESCE(published, seen) >= ?"
                          " ORDER BY COALESCE(published, seen) DESC, place DESC", (feed_id(src), oldest.isoformat())).fetchall()
    finally:
        db.close()
    return [feeds.Entry(title=t, link=link, published=datetime.fromisoformat(p) if p else None, summary=s,
                        content=zlib.decompress(c).decode() if c else "", author=a, image=i,
                        extra={"place": place, "front": front, "seen": datetime.fromisoformat(seen),
                               "tags": (tags or "").split("\n") if tags else []})
            for link, t, p, seen, s, c, a, i, place, front, tags in rows]


def linked(signals, oldest: datetime) -> dict:
    """{link key: the comparison feeds that link to it}."""
    out, db = {}, _open()
    try:
        for src in signals:
            own = ".".join((urlsplit(src.url).hostname or "").split(".")[-2:])     # its own articles aren't tips
            for k, link in db.execute("SELECT key, link FROM stories WHERE feed=? AND seen >= ?", (feed_id(src), oldest.isoformat())):
                if not (urlsplit(link).hostname or "").endswith(own):
                    out.setdefault(k, set()).add(src.name)
    finally:
        db.close()
    return out


def spread(stories: list, days: int) -> list:
    """The best-placed of each day, so a month isn't all from its last week."""
    each = max(3, -(-PER_SOURCE // max(1, days)))
    by_day = {}
    for st in stories:
        by_day.setdefault(st._when.date(), []).append(st)
    return [st for day in sorted(by_day, reverse=True)
            for st in sorted(by_day[day], key=lambda s: -(s._front or s._place))[:each]]


def balance(stories: list, days: int, now: datetime):
    """Spreads the stories over the whole time an issue covers, so they aren't mostly from its last days."""
    part, had = max(1, days // 7), {}
    left = sorted(stories, key=lambda s: -s._score)
    when = {id(s): (now - s._when).days // part for s in left}
    while left:
        best = max(left, key=lambda s: s._score - 0.08 * had.get(when[id(s)], 0))
        left.remove(best)
        n = had.get(when[id(best)], 0)
        best._score, had[when[id(best)]] = max(0.0, best._score - 0.08 * n), n + 1


class Collector:
    """Reads the sources of every issue that isn't daily, once an hour, for as long as the app runs."""

    def __init__(self, issues):
        self.issues, self.changed, self._n = issues, threading.Event(), 0

    def once(self):
        needing = [c for c in self.issues() if applies(c) and not c.paused]
        if needing:
            sweep(needing, fronts=self._n % FRONTS_EVERY == 0)
            tidy(list(self.issues()))
            self._n += 1

    def run(self):
        from .plan import _log
        while True:
            try:
                self.once()
            except Exception as exc:
                _log(f"collecting stories failed: {exc!r}")
            self.changed.wait(EVERY)
            self.changed.clear()
