"""Collects stories from every source and decides what goes into an issue."""
import collections
import hashlib
import json
import re
import threading
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import collect, config, events, extract, feeds, images, leave_out, readeck, topics
from .config import Config, Source
from .links import key, page_links
from .words import tokens

WPM = {"en": 230, "ar": 170}
MIN_ARTICLE_WORDS = 150


@dataclass
class Story:
    source: Source
    title: str
    link: str
    published: datetime | None
    lang: str
    summary: str = ""          # plain text
    body: str = ""             # clean XHTML
    author: str = ""
    image_url: str = ""
    page_image: str = ""          # the article page's own photo (og:image), usually full size
    image: bytes | None = None
    kind: str = "brief"        # "article" or "brief"
    id: str = ""

    @property
    def words(self) -> int:
        return extract.words(extract.text_of(self.body))

    @property
    def minutes(self) -> float:
        return self.words / WPM.get(self.lang, 230)

    @property
    def section(self) -> str:
        return self.source.section

    @property
    def outlet(self) -> str:
        """Who published it: the site it was saved from, for an article from Readeck."""
        return getattr(self, "_site", "") or self.source.name


@dataclass
class Edition:
    date: datetime
    number: int
    articles: list = field(default_factory=list)   # the lead first, then by section
    briefs: list = field(default_factory=list)
    lead: Story | None = None
    failed: list = field(default_factory=list)      # sources that could not be read
    report: dict | None = None                      # why these stories (see why_report)
    refused: dict = field(default_factory=dict)     # source name -> "feed" or "articles": what the site wouldn't give
    failed_signals: list = field(default_factory=list)
    sections: list = field(default_factory=list)    # set when the sections come from the stories: Readeck labels
    failed_why: dict = field(default_factory=dict)  # source name -> short reason ("HTTP 403")


_log_lock = threading.Lock()
recent_log = collections.deque(maxlen=120)      # for the report page


def _log(msg):
    """One whole line at a time, even when several threads log at once."""
    with _log_lock:
        recent_log.append(f"{datetime.now(timezone.utc):%d %b %H:%M} {msg}")
        sys.stdout.write(f"[waraqa] {msg}\n")
        sys.stdout.flush()


# ── seen list, so a story is never printed twice ─────────────────────
def _keep(path: Path, data) -> None:
    """Save it whole or not at all, so a power cut can't leave half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _seen_path(cfg):
    return cfg.data_dir / "seen.json"


def load_seen(cfg) -> dict:
    try:
        return json.loads(_seen_path(cfg).read_text())
    except (OSError, ValueError):
        return {}


def save_seen(cfg, seen: dict, stories, today: str):
    seen.update({s.link: today for s in stories})
    from . import schedule                         # (kept for longer than an issue looks back)
    keep = max(21, 2 * schedule.gap(cfg) + cfg.shortlist_days + 7)
    if cfg.sections_from == "readeck" or any(s.kind == "readeck" for s in cfg.sources):
        keep = 3650                                # what you saved can stay unread for years, and prints once
    cutoff = (datetime.now(timezone.utc) - timedelta(days=keep)).strftime("%Y-%m-%d")
    seen = {k: v for k, v in seen.items() if v >= cutoff}
    _seen_path(cfg).parent.mkdir(parents=True, exist_ok=True)
    _keep(_seen_path(cfg), seen)


# ── what earlier papers covered, so an event isn't printed again the next day ──
def _printed_path(cfg):
    return cfg.data_dir / "printed.json"


def load_printed(cfg) -> list:
    """Headlines of the full articles printed lately: [{"day", "title", "lang"}]."""
    try:
        return json.loads(_printed_path(cfg).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def save_printed(cfg, articles, today: str):
    keep = (datetime.now(timezone.utc) - timedelta(days=70)).strftime("%Y-%m-%d")     # the others look too
    rows = [r for r in load_printed(cfg) if r["day"] >= keep and r["day"] != today]
    rows += [{"day": today, "title": s.title, "lang": s.lang, "link": s.link} for s in articles]
    _printed_path(cfg).parent.mkdir(parents=True, exist_ok=True)
    _keep(_printed_path(cfg), rows)


def printed_elsewhere(cfg) -> dict:
    """{link key: the issue's folder} of the full articles in your other issues."""
    out, root = {}, config.data_root()
    if not cfg.skip_printed or not cfg.id:
        return out
    for path in [root / "printed.json", *root.glob("issues/*/printed.json")]:
        if path != _printed_path(cfg):
            try:
                rows = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            out |= {key(r["link"]): path.parent.name for r in rows if r.get("link")}
    return out


def _earlier(cfg, now: datetime, ignore_day=None) -> list:
    """[(Headline, title)] from the last repeat_days papers' days; at least the last issue, for one that
    isn't daily."""
    days = max(cfg.repeat_days, cfg._days if collect.applies(cfg) else 0)
    since = (now - timedelta(days=days + 1)).strftime("%Y-%m-%d")
    return [(events.Headline(r["title"], r["lang"]), r["title"]) for r in load_printed(cfg)
            if cfg.repeat_days and r["day"] > since and r["day"] != ignore_day]


def _heading(st) -> events.Headline:
    if getattr(st, "_heads", None) is None or st._heads[0] != st.title:
        st._heads = (st.title, events.Headline(st.title, st.lang))
    return st._heads[1]


def _once_each(select, eligible: dict):
    """Run a selection; when two chosen stories are the same event (in either language), drop
    the weaker one and choose again, so the space goes to something else.
    Returns (chosen, minutes, {dropped id: the story printed instead})."""
    left, dropped = {k: list(v) for k, v in eligible.items()}, {}
    while True:
        chosen, used = select(left)
        best = sorted(chosen, key=lambda s: -s._score)
        pair = next(((a, b) for i, b in enumerate(best) for a in best[:i]
                     if events.same_event(_heading(a), _heading(b))), None)
        if not pair:
            return chosen, used, dropped
        keep, drop = pair
        dropped[drop.id] = keep
        left[drop.source.name] = [s for s in left[drop.source.name] if s.id != drop.id]


# ── duplicates across sources (the same wire story from AP and Reuters) ──
def _tokens(title: str) -> set:
    return {w for w in re.findall(r"\w+", title.lower()) if len(w) > 3}


def _same_story(a: str, b: str) -> bool:
    ta, tb = _tokens(a), _tokens(b)
    if len(ta) < 4 or len(tb) < 4:
        return False
    return len(ta & tb) / len(ta | tb) >= 0.5


# ── reading a source ────────────────────────────────────────────────
DATE_PATTERNS = (re.compile(r"/(20\d\d)/(\d{1,2})/(\d{1,2})/"),          # /2026/12/13/
                 re.compile(r"/(\d{1,2})/(\d{1,2})/(20\d\d)/"))          # /12/13/2026/


def date_from_url(url: str):
    for i, rx in enumerate(DATE_PATTERNS):
        m = rx.search(url)
        if m:
            y, mo, d = (m[1], m[2], m[3]) if i == 0 else (m[3], m[1], m[2])
            try:
                return datetime(int(y), int(mo), int(d), 12, tzinfo=timezone.utc)
            except ValueError:
                return None
    return None


def _entries(src: Source) -> list:
    """A source's items, in its own order. Page sources: article links read off the page(s)."""
    if src.kind != "page":
        data, _ = feeds.get(src.url, **feeds.named(src))
        return feeds.parse(data)
    out, have = [], set()
    for url in [src.url] + list(src.also_urls):
        data, final = feeds.get(url, **feeds.named(src))
        for link, title in page_links(data, final, src.link_pattern, headings=True)[:30]:
            if link not in have and len(title.split()) >= 3:
                have.add(link)
                out.append(feeds.Entry(title=title, link=link, published=date_from_url(link)))
    return out


def _stand_in(cfg: Config, src: Source, seen: dict, now: datetime):
    """A source that refuses Waraqa: its headlines through Google News, for In Brief. None when there are none."""
    from .check import google
    if src.kind == "readeck" or "news.google." in src.url:
        return None
    found = google(src.url, src.lang, max(2, min(30, cfg._days + 1)))
    if not found:
        return None
    for e in found[0]:
        e.extra |= {"place": 0, "front": 0, "seen": e.published or now}
    other = replace(src, url=found[1], kind="feed", fulltext="never", include=[], featured_url="", ordered=False, title_suffix="", introduce_as="")
    return _candidates(cfg, other, seen, now, found[0])


def _just_the_title(summary: str, title: str) -> bool:
    """A feed summary that only repeats the headline (plus the outlet's name, at most)."""
    words = lambda t: re.findall(r"\w+", t.lower())
    s, t = words(summary), words(title)
    if not s or not t:
        return False
    return len(s) <= len(t) + 5 and sum(1 for w in t if w in s) / len(t) >= 0.8


def _candidates(cfg: Config, src: Source, seen: dict, now: datetime, entries=None):
    """(new stories, every recent headline). The headlines, printed before or not, are what
    the coverage signal compares against."""
    skipped = src._skipped = []
    if src.kind == "readeck":
        return readeck.candidates(cfg, src, seen, now, cfg._ignore), []
    since = collect.applies(cfg)            # everything since the last issue, not just what the feed shows now
    oldest = now - timedelta(hours=src.max_age_hours or cfg.max_age_hours)
    if since:
        oldest = now - timedelta(hours=src.max_age_hours or max(cfg.max_age_hours, 24 * cfg._days + 12))
    if entries is None:
        entries = collect.entries(src, oldest) if since else _entries(src)
    out, headlines = [], []
    depth = max(cfg.candidates_per_source, src.max + 2)
    for e in entries:   # kept in the source's own order
        if e.published and e.published < oldest:
            continue
        if any(part in e.link for part in src.skip):
            continue
        if src.include and not any(part in e.link for part in src.include):
            continue
        title = e.title
        if src.title_suffix and title.endswith(src.title_suffix):
            title = title[: -len(src.title_suffix)].strip()
        text_for_lang = title + " " + feeds.plain(e.summary)[:300]
        lang = src.lang if src.lang in ("ar", "en") else extract.detect_lang(text_for_lang)
        # Google News adds the outlet's name ("… - Reuters"); it isn't part of the story.
        head = re.sub(r"\s+[-–]\s+[^-–]{2,40}$", "", title) if "news.google." in src.url else title
        headlines.append((head, lang, (e.published or e.extra["seen"]).toordinal()) if since else (head, lang))
        title = head                       # printed without the outlet's name too
        if e.link in seen or (len(out) >= depth and not since):
            continue
        if key(e.link) in cfg._elsewhere:
            skipped.append((title, "not printed · in another of your issues"))
            continue
        low = title.lower()
        hit = next((w for w in cfg.skip_titles if w in low), None)
        if hit:
            skipped.append((title, f"skipped · “{hit.strip(' :-–')}” in title"))
            continue
        tags = e.extra.get("tags", ())
        left = leave_out.why([*src.leave_out, *cfg.leave_out], title, e.link, tags)
        if left or not leave_out.has_any(src.only, title, e.link, tags):
            skipped.append((title, f"left out · {left}" if left else f"left out · doesn't mention {src.only}"))
            continue
        st = Story(source=src, title=title, link=e.link, published=e.published, lang=lang,
                   author=e.author, image_url=e.image,
                   id="s" + hashlib.sha1(e.link.encode()).hexdigest()[:10])
        st.rank, st._entry = len(out), e
        if since:
            st._when, st._place, st._front = e.published or e.extra["seen"], e.extra["place"], e.extra["front"]
        out.append(st)
    if since and cfg.method != "everything":
        out = collect.spread(out, cfg._days)
    for st in out:
        e, title = st._entry, st.title
        summary = feeds.plain(e.summary)
        if src.fulltext != "never":
            st.summary = re.sub(r"The post .+ appeared first on .+$", "", summary).strip()
            feed_body = extract.clean(e.content) if e.content else ""
            if extract.words(extract.text_of(feed_body)) >= 250:
                st.body = feed_body
        else:
            st.summary = summary
        if _just_the_title(st.summary, title):
            st.summary = ""                # Google News: the "summary" is the headline again
    return out, headlines


# ── choosing: editors' placement, coverage, freshness ─────────────────
def _featured_links(src: Source) -> list | None:
    """Link keys on the source's featured page, in page order; None if it can't be read."""
    try:
        data, final = feeds.get(src.featured_url, **feeds.named(src))
        return [key(u) for u, _ in page_links(data, final)]
    except Exception as exc:
        _log(f"  {src.name}: front page could not be read ({feeds.why(exc)})")
        return None


def _find_fronts(cfg: Config, by_source: dict, pool) -> dict:
    """The front pages of sources that don't name one: the home page of the site their stories are on. It only
    counts when it shows at least three of the source's stories; otherwise the placement signal steps aside."""
    homes = {}
    for src in cfg.sources:
        stories = by_source.get(src.name) or []
        if src.featured_url or src.ordered or src.kind in ("page", "readeck") or len(stories) < 3:
            continue
        sites = ["/".join(st.link.split("/")[:3]) for st in stories]
        home = max(set(sites), key=sites.count)
        if home.startswith(("http://", "https://")) and "news.google." not in home:
            homes[src.name] = home + "/", src.introduce_as

    def read(place):
        home, name = place
        try:
            data, final = feeds.get(home, timeout=10, retry=False, **({"agent": name} if name else {}))
            return [key(u) for u, _ in page_links(data, final)]
        except Exception:
            return None
    pages = dict(zip(set(homes.values()), pool.map(read, set(homes.values()))))
    found = {}
    for name, home in homes.items():
        links = pages[home]
        if links and len({key(st.link) for st in by_source[name]} & set(links)) >= 3:
            found[name] = links
    return found


def _featured_ranks(src: Source, stories: list) -> dict | None:
    """{link key: position among this source's own candidates} on its front page.
    Menus, section links and older pieces don't count, so a top story is #1.
    None when the page can't be read or shows fewer than two of the candidates
    (e.g. a page built by JavaScript): the signal then steps aside."""
    links = getattr(src, "_front", None)
    if not links:
        return None
    mine = {key(st.link) for st in stories}
    order = []
    for k in links:
        if k in mine and k not in order:
            order.append(k)
    return {k: i for i, k in enumerate(order)} if len(order) >= 2 else None


def _title_tokens(title: str, lang: str) -> set:
    return {t for t in tokens(title, lang) if len(t) >= 3}


def _related(a: set, b: set, df: dict | None = None) -> bool:
    """Two headlines about the same story: they share three words, or two when at least one
    of them is distinctive (in few of today's headlines: a name, a place, an unusual word).
    Different outlets word the same story differently, so this has to be generous."""
    shared = a & b
    if len(shared) / max(1, min(len(a), len(b))) < 0.3:
        return False
    if len(shared) >= 3:
        return True
    return len(shared) == 2 and df is not None and any(df.get(t, 0) <= 6 for t in shared)


def score_stories(cfg: Config, stories: list, headlines: dict, featured: dict, now: datetime):
    """Give each story ._score (0–1) and ._signals. headlines: {outlet: [(title, lang)]}."""
    weights = {"editors": cfg.weight_editors, "coverage": cfg.weight_coverage, "fresh": cfg.weight_fresh,
               "topics": cfg.weight_topics, "taste": cfg.weight_taste}
    favoured, linked = [topics.words(t) for t in cfg.topics], cfg._linked
    outlet_tokens = {name: [(_title_tokens(i[0], i[1]), i[1]) for i in items] for name, items in headlines.items()}
    days = {}                        # day -> its headlines; all of them on one, for a daily
    for name, items in headlines.items():
        for n, i in enumerate(items):
            days.setdefault(i[2] if len(i) > 2 else 0, []).append((name, n))
    known = {}

    def around(day):
        """The headlines of the days around this one (a story is covered within days, not weeks later):
        in how many each word appears, and in which."""
        if day not in known:
            df, having = {}, {}
            for d in range(day - 2, day + 3):
                for name, n in days.get(d, ()):
                    toks, lang = outlet_tokens[name][n]
                    for t in toks:
                        df[t] = df.get(t, 0) + 1
                        having.setdefault((t, lang), []).append((name, n))
            known[day] = df, having
        return known[day]
    top = {}                         # the most any story of a source was near the top, for issues that aren't daily
    for st in stories:
        for way in ("_front", "_place"):
            top[st.source.name, way] = max(top.get((st.source.name, way), 0), getattr(st, way, 0))
    if collect.applies(cfg):         # being new matters less the more days an issue covers
        weights["fresh"] *= min(1, 2 / cfg._days)
    for st in stories:
        sig = {}
        src = st.source
        # Editors: front-page position, else the feed/page order when that is the editors' order.
        ranks = featured.get(src.name)
        way = "_front" if top.get((src.name, "_front")) else "_place" if src.ordered or src.kind == "page" else ""
        if collect.applies(cfg):
            if way and top[src.name, way]:
                share = getattr(st, way) / top[src.name, way]
                sig["editors"] = 0.15 + 0.85 * share
                where = "the front page" if way == "_front" else "the page" if src.kind == "page" else "the feed"
                st._where = f"long at the top of {where}" if share > 0.5 else f"on {where}" if share else f"not on {where}"
        elif ranks is not None:
            pos = ranks.get(key(st.link))
            sig["editors"] = 1.0 / (1 + pos / 4) if pos is not None else 0.15
            st._where = f"front #{pos + 1}" if pos is not None else "not on front page"
        elif src.ordered or src.kind == "page":
            sig["editors"] = 1.0 / (1 + getattr(st, "rank", 0) / 4)
            st._where = f"{'page' if src.kind == 'page' else 'feed'} #{getattr(st, 'rank', 0) + 1}"
        # Coverage: how many other outlets in the same language carry a story like it.
        mine = _title_tokens(st.title, st.lang)
        others = [name for name, items in outlet_tokens.items()
                  if name != src.name and any(lang == st.lang for _, lang in items)]
        if len(mine) >= 2 and len(others) >= 2:
            df, having = around(st._when.toordinal() if hasattr(st, "_when") else 0)
            shared = {}
            for t in mine:
                for place in having.get((t, st.lang), ()):
                    shared[place] = shared.get(place, 0) + 1
            n = len({name for (name, i), many in shared.items() if many >= 2 and name != src.name
                     and _related(mine, outlet_tokens[name][i][0], df)})
            sig["coverage"] = min(1.0, n / 3)
            st._outlets, st._by = n, sorted({name for (name, i), many in shared.items() if many >= 2 and name != src.name
                                             and _related(mine, outlet_tokens[name][i][0], df)})
        # A signal feed that links to it recommends it: that says more than a similar headline.
        by = linked.get(key(st.link), set()) - {src.name}
        if by:
            st._by = sorted(set(getattr(st, "_by", [])) | by)
            st._outlets = len(st._by)
            sig["coverage"] = min(1.0, sig.get("coverage", 0) + 0.7 + 0.15 * (len(by) - 1))
        if src.kind == "readeck":          # you chose it yourself
            sig["editors"] = 0.8
        if favoured:
            sig["topics"] = topics.strength(favoured, st.title, " ".join([st.summary, *(st._entry.extra.get("tags", []) if hasattr(st, "_entry") else [])]), st.lang)
        # Freshness.
        if st.published:
            limit = (src.max_age_hours or max(cfg.max_age_hours, 24 * getattr(cfg, "_days", 0))) * 3600
            age = max(0.0, (now - st.published).total_seconds())
            sig["fresh"] = max(0.0, 1 - age / limit)
        total = sum(weights[k] for k in sig)
        st._signals = sig
        st._score = sum(weights[k] * v for k, v in sig.items()) / total if total else 0.5
    return stories


def _look_closer(cfg, stories: list):
    """For a shortlist, once their texts are there: topics by the whole text, and your taste."""
    from . import taste
    weights = {"editors": cfg.weight_editors, "coverage": cfg.weight_coverage, "topics": cfg.weight_topics, "taste": cfg.weight_taste,
               "fresh": cfg.weight_fresh * min(1, 2 / cfg._days)}
    favoured, liked = [topics.words(t) for t in cfg.topics], taste.score(stories) if cfg.weight_taste else {}
    for st in stories:
        if favoured:
            st._signals["topics"] = max(st._signals.get("topics", 0), topics.strength(favoured, st.title, extract.text_of(st.body), st.lang))
        if st.id in liked:
            st._signals["taste"] = liked[st.id]
        total = sum(weights[k] for k in st._signals)
        if total:
            st._score = sum(weights[k] * v for k, v in st._signals.items()) / total


def _fill(st: Story):
    """Fetch the page for a story whose feed text is too short."""
    if st.body or st.source.fulltext in ("never", "feed") or st.source.kind == "readeck":
        return st
    try:
        page, final = feeds.get(st.link, **feeds.named(st.source))
        got = extract.article(page, final)
    except Exception as exc:
        st._refused = feeds.refused(exc)
        _log(f"  could not fetch {st.link[:80]}: {feeds.why(exc)}")
        return st
    if extract.words(extract.text_of(got["html"])) >= MIN_ARTICLE_WORDS:
        st.body = got["html"]
    if st.source.kind == "page" and got.get("title"):     # the page's own headline
        st.title = re.split(r"\s+[|–—]\s+[^|–—]+$", got["title"])[0].strip() or st.title
    st.image_url = st.image_url or got["image"]
    st.page_image = got["image"] or ""
    st.author = st.author or got["author"]
    if not st.summary and st.body:
        st.summary = extract.text_of(st.body)[:400]
    return st


def _page_photo(st: Story, size: tuple):
    """The photo from an article's page, for a story whose whole text came with the feed."""
    if st.page_image or st.source.kind == "readeck" or not st.link.startswith(("http://", "https://")):
        return
    try:
        page, final = feeds.get(st.link, timeout=15, retry=False, **feeds.named(st.source))
        st.page_image = extract.article(page, final)["image"] or ""
    except Exception as exc:
        _log(f"  no photo from {st.link[:80]}: {feeds.why(exc)}")
        return
    st.image = images.prepare(st.page_image, *size, **feeds.named(st.source))


# ── choosing what to print ─────────────────────────────────────────
def _src(cfg, name):
    return next(s for s in cfg.sources if s.name == name)


def _rank_in(st, lst) -> int:
    return next(i for i, x in enumerate(lst) if x.id == st.id)


def _select(cfg, queues: dict):
    """Rounds: each source gives its next story, section by section, until the time is used.
    A capped section takes its best stories first, whichever source."""
    budget = cfg.reading_minutes
    chosen, used, per_sec = [], 0.0, {}
    progress = True
    while progress and used < budget:
        progress = False
        for sec in cfg.sections:
            srcs = sec.sources
            if sec.max:
                srcs = sorted(srcs, key=lambda x: -queues[x.name][0]._score if queues[x.name] else 1)
            for src in srcs:
                q = queues[src.name]
                if sec.max and per_sec.get(sec.name, 0) >= sec.max:
                    break
                if q and used < budget:
                    per_sec[sec.name] = per_sec.get(sec.name, 0) + 1
                    st = q.pop(0)
                    chosen.append(st)
                    used += st.minutes
                    progress = True
    return chosen, used


def section_shares(cfg) -> dict:
    """Each section's part of the reading time, in %. Sections without a share set split what is left evenly."""
    given = {s.name: s.share for s in cfg.sections if s.share > 0}
    rest = [s.name for s in cfg.sections if s.name not in given]
    if rest:
        left = max(0.0, 100 - sum(given.values()))
        each = left / len(rest) if left else 10.0
        given.update({n: each for n in rest})
    total = sum(given.values()) or 1
    return {s.name: 100 * given[s.name] / total for s in cfg.sections}


def _fair_scores(stories: list) -> dict:
    """A story's standing among its own kind: half its rank within its source, half its rank
    among stories in the same language. A source's best story counts as a best story, and
    Arabic stories aren't judged against English coverage."""
    by_src, by_lang = {}, {}
    for st in stories:
        by_src.setdefault(st.source.name, []).append(st)
        by_lang.setdefault(st.lang, []).append(st)
    def pct(st, group):
        group = sorted(group, key=lambda s: -s._score)
        if len(group) == 1:
            return 1.0
        return 1 - _rank_in(st, group) / (len(group) - 1)
    fair = {st.id: 0.5 * pct(st, by_src[st.source.name]) + 0.5 * pct(st, by_lang[st.lang])
            for st in stories}
    for st in stories:
        st._blend = 0.5 * st._score + 0.5 * fair[st.id]
    return fair


def _select_shares(cfg, eligible: dict):
    """Each section gets its share of the reading time and fills it with its best stories.
    Every section gets at least one story; a second story from the same source counts for a
    little less, so the paper spreads out; per-source and per-section max stay as ceilings.
    Time a section can't use goes to the best of what's left anywhere."""
    budget = cfg.reading_minutes
    shares = section_shares(cfg)
    room = {s.name: budget * shares.get(s.name, 0) / 100 for s in cfg.sections}
    pool = [st for v in eligible.values() for st in v]
    _fair_scores(pool)
    chosen, used, per_src, per_sec, sec_used = [], 0.0, {}, {}, {}

    def value(st):
        # Half the story's own score, half its standing among its own source and language:
        # strong stories win on merit; the fair half lifts a source's or a language's best.
        return st._blend * (0.8 ** per_src.get(st.source.name, 0))

    def allowed(st, strict):
        src, sec = st.source, next(x for x in cfg.sections if x.name == st.section)
        if per_src.get(src.name, 0) >= src.max or (sec.max and per_sec.get(sec.name, 0) >= sec.max):
            return False
        if used + st.minutes > budget * 1.05:
            return False
        if strict and sec_used.get(sec.name, 0) + st.minutes > room[sec.name] * 1.15 \
                and per_sec.get(sec.name, 0) > 0:
            return False
        return True

    def take(st):
        nonlocal used
        chosen.append(st)
        pool.remove(st)
        used += st.minutes
        per_src[st.source.name] = per_src.get(st.source.name, 0) + 1
        per_sec[st.section] = per_sec.get(st.section, 0) + 1
        sec_used[st.section] = sec_used.get(st.section, 0) + st.minutes

    # 1. At least one story per section, biggest share first.
    for sec in sorted(cfg.sections, key=lambda s: -room[s.name]):
        cands = [st for st in pool if st.section == sec.name and allowed(st, True)]
        if cands:
            take(max(cands, key=value))
    # 2. Fill each section's share, best story first across the paper.
    # 3. Then hand any time left to the best remaining stories anywhere.
    for strict in (True, False):
        while True:
            cands = [st for st in pool if allowed(st, strict)]
            if not cands or used >= budget:
                break
            take(max(cands, key=value))
    return chosen, used


def lead_first(articles: list, lead) -> list:
    """The pages in the order of the contents page: the lead, the rest of its section, the others."""
    return sorted(articles, key=lambda s: (s is not lead, s.section != lead.section)) if lead else articles


def _newest(cfg, eligible: dict) -> tuple[list, float]:
    """Everything, newest first, up to the limits on the issue, its sections and its sources."""
    when = lambda s: getattr(s, "_when", None) or s.published or datetime.min.replace(tzinfo=timezone.utc)
    chosen, per_src, per_sec = [], {}, {}
    most = {s.name: s.max for s in cfg.sections if s.max}
    for s in sorted((s for v in eligible.values() for s in v), key=when, reverse=True):
        if cfg.article_limit and len(chosen) >= cfg.article_limit:
            break
        if per_src.get(s.source.name, 0) < s.source.max and per_sec.get(s.section, 0) < most.get(s.section, 10000):
            chosen.append(s)
            per_src[s.source.name], per_sec[s.section] = per_src.get(s.source.name, 0) + 1, per_sec.get(s.section, 0) + 1
    return chosen, sum(s.minutes for s in chosen)


def build_plan(cfg: Config, number: int, now: datetime | None = None, ignore_day: str | None = None, choosing: bool = False):
    """An Edition. choosing=True stops once the stories are chosen, for a shortlist: ({source: the stories that
    could be printed}, the ones that would be)."""
    now = now or datetime.now(timezone.utc)
    if cfg.sections_from == "readeck":
        return readeck.build_plan(cfg, number, now, ignore_day)
    from . import shortlist
    picks = [] if choosing else shortlist.picks(cfg, now, ignore_day)
    cfg._ignore, cfg._linked = ignore_day, {}
    feeds.local_files = any(s.url.startswith("file://") for s in cfg.sources + cfg.signals)
    seen = {k: v for k, v in load_seen(cfg).items() if v != ignore_day}
    edition = Edition(date=now, number=number)
    since, down = collect.applies(cfg), {}
    cfg._elsewhere = printed_elsewhere(cfg)
    cfg._days = 1
    if since:
        from . import schedule
        # What came after the last shortlist was made wasn't on it: the next one looks back that far.
        cfg._days = schedule.covers(cfg, now, ignore_day) + (cfg.shortlist_days if cfg.method == "shortlist" else 0)
        down = collect.sweep([cfg], now=now)
        cfg._linked = collect.linked(cfg.signals, now - timedelta(days=cfg._days + 7))

    by_source, headlines = {}, {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = {id(src): pool.submit(_candidates, cfg, src, seen, now)
                   for src in cfg.sources + cfg.signals}
        fronts = {src.name: pool.submit(_featured_links, src) for src in cfg.sources if src.featured_url and not since}
        for src in cfg.sources + cfg.signals:
            try:
                stories, heads = futures[id(src)].result()
                # A source that's also compared with is one outlet: its stories aren't backed up by itself.
                headlines.setdefault(src.name, []).extend(heads)
                if any(src is s for s in cfg.signals):
                    continue
                by_source[src.name] = stories
                _log(f"{src.name}: {len(stories)} new stories")
                if down.get(collect.feed_id(src)) in feeds.REFUSED and not stories and (other := _stand_in(cfg, src, seen, now)):
                    by_source[src.name], edition.refused[src.name] = other[0], "feed"
                elif collect.feed_id(src) in down:       # what it carried before is still there
                    edition.failed.append(src.name)
                    edition.failed_why[src.name] = down[collect.feed_id(src)]
            except Exception as exc:
                if any(src is s for s in cfg.signals):
                    _log(f"{src.name} (signal): feed failed ({feeds.why(exc)})")
                    edition.failed_signals.append(f"{src.name} ({feeds.why(exc)})")
                    continue
                if feeds.refused(exc) and (other := _stand_in(cfg, src, seen, now)):
                    _log(f"{src.name}: it refuses Waraqa, so {len(other[0])} headlines through Google News")
                    by_source[src.name], edition.refused[src.name] = other[0], "feed"
                    headlines.setdefault(src.name, []).extend(other[1])
                    continue
                by_source[src.name] = []
                edition.failed.append(src.name)
                edition.failed_why[src.name] = feeds.why(exc)
                _log(f"{src.name}: feed failed ({exc.__class__.__name__}: {exc})")
        for src in cfg.sources:
            src._front = fronts[src.name].result() if src.name in fronts else None
        guessed = {} if since else _find_fronts(cfg, by_source, pool)
        for src in cfg.sources:
            src._front = src._front or guessed.get(src.name)
    featured = {src.name: _featured_ranks(src, by_source[src.name]) for src in cfg.sources if not since and (src.featured_url or src.name in guessed)}
    every = [st for src in cfg.sources for st in by_source[src.name]]
    score_stories(cfg, every, headlines, featured, now)
    for src in cfg.sources:     # best first; ties keep the source's own order
        if cfg.method == "everything":
            by_source[src.name].sort(key=lambda s: getattr(s, "_when", None) or s.published or now - timedelta(days=9), reverse=True)
            continue
        if since:
            collect.balance(by_source[src.name], cfg._days, now)
        by_source[src.name].sort(key=lambda s: -s._score)

    # Drop stories already covered by an earlier source (or repeated links).
    all_by_source = {name: list(v) for name, v in by_source.items()}
    kept_titles, kept_links = [], {}
    for src in cfg.sources:
        unique = []
        for st in by_source[src.name]:
            twin = kept_links.get(st.link) or next((n for t, n in kept_titles if _same_story(st.title, t)), None)
            if twin:
                st._why = f"not printed · same story as {twin}"
                continue
            kept_links[st.link] = src.name
            unique.append(st)
            kept_titles.append((st.title, src.name))
        by_source[src.name] = unique

    # Fetch full text where the feed only had a summary.
    # Only the best few per source: fetching every candidate's page would take ages.
    todo = [st for src in cfg.sources for st in by_source[src.name][: src.max + (12 if choosing else 3)]]
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(_fill, todo))
    for src in cfg.sources:                  # its feed is open, but every article we asked for was refused
        asked = [st for st in todo if st.source.name == src.name and (st.body or hasattr(st, "_refused"))]
        if asked and all(getattr(st, "_refused", False) and not st.body for st in asked):
            edition.refused.setdefault(src.name, "articles")
    if choosing:
        _look_closer(cfg, todo)
        had = set()
        if readeck.connected() and not any(s.kind == "readeck" for s in cfg.sources):
            try:
                had = readeck.saved_links()          # you have those already
            except Exception as exc:
                _log(f"Readeck couldn't be read ({exc.__class__.__name__}), so saved articles may be on the shortlist too")
        for name in by_source:
            by_source[name] = sorted((s for s in by_source[name] if key(s.link) not in had), key=lambda s: -s._score)

    # Pick up to `max` full articles per source, then fit them to the reading time.
    eligible = {}
    leftovers = []
    limit = getattr(cfg, "max_article_minutes", 0)
    # Arabic says as much in fewer words. (A daily counts them alike, as it always has.)
    least = lambda s: cfg.min_article_words * (WPM.get(s.lang, 230) / WPM["en"] if since else 1)
    fetched = {st.id for st in todo}
    for src in cfg.sources:
        for s in by_source[src.name]:
            if not s.body:
                s._why = ("not printed · headlines only" if s.source.fulltext == "never" else
                          "not printed · no full text, or very short" if s.id in fetched else
                          "not printed · lower score")
            elif s.words < least(s):
                s._why = f"not printed · short ({s.words} words)"
            elif limit and s.minutes > limit:
                s._why = f"not printed · too long ({round(s.minutes)} min)"
        full = [s for s in by_source[src.name] if s.body and s.words >= least(s)]
        leftovers += [s for s in by_source[src.name] if s.body and s.words < least(s)]
        if limit:                      # a 27-minute feature would take most of the issue
            leftovers += [s for s in full if s.minutes > limit]
            full = [s for s in full if s.minutes <= limit]
        eligible[src.name] = list(full)
        leftovers += [s for s in by_source[src.name] if not s.body]

    # An event from the last papers isn't printed again, unless something new has happened.
    earlier = _earlier(cfg, now, ignore_day)
    def old_news(st):
        if st.source.kind == "readeck":
            return None
        return next((title for h, title in earlier if events.old_news(_heading(st), h)), None)
    for name, stories in eligible.items():
        for s in stories:
            before = old_news(s)
            if before:
                s._why = f"not printed · already covered: {before}"
        eligible[name] = [s for s in stories if not old_news(s)]

    done = {key(s.link) for s in picks}
    eligible = {name: [s for s in v if key(s.link) not in done] for name, v in eligible.items()}
    # Two ways of choosing. "classic": rounds, one story per source, section by section, until the time is used.
    # "shares": each section gets a part of the reading time and fills it with its best stories.
    if cfg.selection == "shares":
        chosen, used, twins = _once_each(lambda left: _select_shares(cfg, left), eligible)
    else:
        chosen, used, twins = _once_each(lambda left: _select(cfg, {name: list(v[: _src(cfg, name).max]) for name, v in left.items()}), eligible)
    if choosing:
        return {name: [s for s in v if s.id not in twins] for name, v in eligible.items()}, chosen
    if cfg.method == "everything":
        chosen, used = _newest(cfg, eligible)
        twins = {}
    elif picks:
        chosen, used, twins = picks, sum(s.minutes for s in picks), {}
    for name, stories in eligible.items():
        for s in stories:
            if s.id in twins:
                s._why = f"not printed · same event as {twins[s.id].source.name}: {twins[s.id].title}"
        eligible[name] = [s for s in stories if s.id not in twins]
    picked = {st.id for st in chosen}
    for src in cfg.sources:
        sec = next(x for x in cfg.sections if x.name == src.section)
        for s in eligible[src.name]:
            if s.id in picked:
                continue
            if picks:
                s._why = "not printed · not on your shortlist"
            elif _rank_in(s, eligible[src.name]) >= src.max:
                s._why = "not printed · source limit reached"
            elif cfg.method == "everything":
                s._why = "not printed · article limit reached"
            elif cfg.selection == "shares":
                s._why = "not printed · its section's time is used"
            else:
                s._why = ("not printed · section full" if sec.max and sum(
                    1 for c in chosen if c.section == sec.name) >= sec.max
                          else "not printed · reading time full")
            leftovers.append(s)

    order = {s.name: i for i, s in enumerate(cfg.sources)}
    sec_order = {s.name: i for i, s in enumerate(cfg.sections)}
    chosen.sort(key=lambda s: (sec_order[s.section], order[s.source.name]))
    for st in chosen:
        st.kind = "article"

    # In Brief: the best-placed, most widely carried of what's left; headline-only
    # sources get a small lift; a few per source at most.
    leftovers.sort(key=lambda s: -(s._score + (0.1 if s.source.fulltext == "never" else 0)))
    # No story twice: a headline about the same story as a printed article or an earlier
    # brief is left out (outlets word the same story differently, so _related, not _same_story).
    df = {}
    for st in every:
        for t in _title_tokens(st.title, st.lang):
            df[t] = df.get(t, 0) + 1
    taken = [(_title_tokens(s.title, s.lang), s.source.name) for s in chosen]
    per_src, briefs = {}, []
    def cap(src):
        if not src.in_brief:
            return 0
        return cfg.briefs_per_source if src.briefs < 0 else src.briefs

    for st in leftovers:
        if per_src.get(st.source.name, 0) < cap(st.source):
            toks = _title_tokens(st.title, st.lang)
            twin = (next((n for t, n in taken if _related(toks, t, df)), None)
                    or next((o.source.name for o in chosen + briefs
                             if events.same_event(_heading(st), _heading(o))), None))
            if twin:
                st._why = f"not printed · same story as {twin}"
                continue
            before = old_news(st)
            if before:
                st._why = f"not printed · already covered: {before}"
                continue
            per_src[st.source.name] = per_src.get(st.source.name, 0) + 1
            briefs.append(st)
            taken.append((toks, st.source.name))
    edition.briefs = briefs[: cfg.max_briefs]
    for st in edition.briefs:
        st.kind = "brief"
        missed = getattr(st, "_why", "").removeprefix("not printed · ")
        st._why = "in brief" + (f" · {missed}" if missed and st.body else "")

    # Pictures, only for the stories we print.
    # A page photo shared by two stories from one source is a site default (a logo), not a photo.
    shared = {}
    for st in chosen:
        if st.page_image:
            shared.setdefault((st.source.name, st.page_image), []).append(st)
    for group in shared.values():
        if len(group) > 1:
            for st in group:
                st.page_image = ""
    size = images.limits(cfg)
    def pic(st):
        if getattr(st, "_picture", ""):
            st.image = readeck.picture(st, size)
            return
        st.image = images.prepare(st.image_url, *size, **feeds.named(st.source))
        if st.image is None and st.page_image and st.page_image != st.image_url:
            st.image = images.prepare(st.page_image, *size, **feeds.named(st.source))     # feed thumbnail too small: the page's photo
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(pic, chosen))

    edition.articles = chosen
    for st in chosen:
        sig = " ".join(f"{k} {v:.2f}" for k, v in st._signals.items())
        _log(f"  [{st.section}] {st._score:.2f} ({sig}) {st.source.name}: {st.title[:70]}")
    # The lead: the strongest story with a picture from the first section that has any stories, so the
    # sections keep their order. With no picture there, its strongest story leads without one.
    # With lead_lang set, a story in that language is preferred.
    opening = [s for s in chosen if s.section == chosen[0].section] if chosen else []
    if not any(s.image for s in opening):     # the feed had none: look on the articles' own pages
        with ThreadPoolExecutor(max_workers=6) as pool:
            list(pool.map(lambda s: _page_photo(s, size), [s for s in opening if s.source.fulltext == "auto"][:4]))
    first = [s for s in opening if s.image] or opening
    lang = cfg.lead_lang
    if lang:
        first = [s for s in first if s.lang == lang] or first
    first.sort(key=lambda s: -s._score)
    edition.lead = first[0] if first else None
    edition.articles = lead_first(chosen, edition.lead)
    _log(f"edition {number}: {len(chosen)} articles (~{round(used)} min), {len(edition.briefs)} briefs")
    edition.report = why_report(cfg, edition, all_by_source, now, round(used))
    return edition


# ── why these stories ───────────────────────────────────────────────
def _detail(st, now) -> str:
    bits = []
    if getattr(st, "_where", ""):
        bits.append(st._where)
    if hasattr(st, "_outlets"):
        bits.append(f"{st._outlets} outlet{'s' if st._outlets != 1 else ''}")
    if st.published:
        h = max(0, round((now - st.published).total_seconds() / 3600))
        bits.append(f"{h} h" if h < 48 else f"{round(h / 24)} days")
    return " · ".join(bits)


def plain_why(st) -> str:
    """Why a story was printed, in a few words: "Top of its site, also in Reuters and AP"."""
    if getattr(st, "_saved", None):
        return f"You saved it on {st._saved:%-d %B}"
    where, by = getattr(st, "_where", ""), getattr(st, "_by", [])
    spot = re.search(r"#(\d+)", where)
    n = int(spot[1]) if spot else 1 if where.startswith("long at the top") else 0
    first = f"{('Top', 'Second', 'Third')[n - 1]} {'of' if n == 1 else 'on'} its site" if 1 <= n <= 3 else "Among its site's main stories" if 4 <= n <= 8 else ""
    names = by[0] if len(by) == 1 else f"{', '.join(by[:2])} and {len(by) - 2} more" if len(by) > 3 else ", ".join(by[:-1]) + (" and " if by else "") + (by[-1] if by else "")
    also = f"{'also' if first else 'Also'} in {names}" if by else ""
    return ", ".join(filter(None, [first, also])) or ("The best new story from " + st.source.name)


def plain_left(why: str) -> str:
    """Why a story was left out, in a few words, from the note made while choosing."""
    head, _, rest = why.partition(" · ")
    if head == "in brief":
        return "Printed as a headline"
    if head == "skipped":
        return "You leave out " + rest.removesuffix(" in title")
    if head == "left out":
        if rest.startswith("doesn't mention "):
            return "Doesn’t mention " + rest[16:]
        return "You leave out " + (rest.lower() if rest in leave_out.LABELS else f"“{rest}”")
    for start, say in LEFT:
        if rest.startswith(start):
            return say(rest[len(start):])
    return "Others scored higher"


LEFT = (("same story as ", lambda x: "Same story as in " + x), ("same event as ", lambda x: "Same story as in " + x.partition(": ")[0]),
        ("already covered: ", lambda x: f"Already covered by “\u2068{x}\u2069”"), ("in another of your issues", lambda x: "Printed in another of your papers"),
        ("headlines only", lambda x: "Gives only headlines"), ("no full text", lambda x: "No full text, or very short"),
        ("short (", lambda x: "Too short, " + x.partition(")")[0]), ("too long (", lambda x: f"Too long, {x.partition(' min')[0]} minutes"),
        ("not on your shortlist", lambda x: "You didn’t pick it"), ("source limit", lambda x: "Its source had enough"),
        ("article limit", lambda x: "The issue had enough articles"), ("its section's time", lambda x: "No reading time left in its section"),
        ("section full", lambda x: "Its section had enough"), ("reading time full", lambda x: "No reading time left"))


def story_row(s) -> dict:
    return {"title": s.title, "lang": s.lang, "link": s.link, "section": s.section, "source": s.outlet, "minutes": max(1, round(s.minutes)), "why": plain_why(s)}


def why_report(cfg, ed, all_by_source: dict, now: datetime, minutes: int, runners_up: int = 3) -> dict:
    """What each source offered, what was printed, and why the best of the rest wasn't."""
    printed = {st.id for st in ed.articles}
    sections = []
    for sec in cfg.sections:
        rows = []
        for src in sec.sources:
            stories = sorted(all_by_source.get(src.name, []), key=lambda s: -s._score)
            mine = [s for s in stories if s.id in printed]
            rest = [s for s in stories if s.id not in printed][:runners_up]
            items = [{"score": round(s._score, 2), "title": s.title, "lang": s.lang, "link": s.link,
                      "printed": s.id in printed, "why": "" if s.id in printed else plain_left(getattr(s, "_why", "")),
                      "note": _detail(s, now) if s.id in printed
                      else " · ".join(filter(None, [getattr(s, "_why", "not printed"), _detail(s, now)]))}
                     for s in mine + rest]
            items += [{"score": None, "title": t, "lang": "ar" if re.search("[\u0600-\u06FF]", t) else "en",
                       "link": "", "printed": False, "note": why, "why": plain_left(why)}
                      for t, why in getattr(src, "_skipped", [])[:2]]
            rows.append({"source": src.name, "new": len(stories), "printed": len(mine),
                         "failed": src.name in ed.failed, "saved": src.kind == "readeck", "items": items})
        sections.append({"name": sec.name, "sources": rows})
    per = {}
    for st in ed.briefs:
        per[st.source.name] = per.get(st.source.name, 0) + 1
    return {"number": ed.number, "date": now.isoformat(), "articles": len(ed.articles),
            "briefs": len(ed.briefs), "minutes": minutes,
            "weights": {"front page": cfg.weight_editors, "coverage": cfg.weight_coverage,
                        "fresh": cfg.weight_fresh},
            "refused": ed.refused,
            "failed": [f"{n} ({ed.failed_why[n]})" if n in ed.failed_why else n for n in ed.failed]
                      + list(getattr(ed, "failed_signals", [])),
            "stories": [story_row(s) for s in ed.articles],
            "sections": sections, "briefs_by_source": per}
