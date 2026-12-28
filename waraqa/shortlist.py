"""The shortlist: the best of what an issue could print, made as many days before it as you set, with some already ticked.
Change the ticks or leave them: what's ticked is what's printed."""
import json
from datetime import date, datetime, timedelta, timezone

from . import schedule, taste
from .plan import Story, _log, build_plan


def _path(cfg):
    return cfg.data_dir / "shortlist.json"


def load(cfg) -> dict:
    try:
        return json.loads(_path(cfg).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write(cfg, data):
    _path(cfg).parent.mkdir(parents=True, exist_ok=True)
    tmp = _path(cfg).with_suffix(".new")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(_path(cfg))


def _coming(cfg, now=None) -> datetime:
    """The issue that isn't being printed yet."""
    return schedule.coming(cfg, now)


def ready(cfg, now=None) -> bool:
    """Is there one to look at, for the next issue?"""
    return cfg.method == "shortlist" and load(cfg).get("for") == f"{_coming(cfg, now):%Y-%m-%d}"


def due(cfg, now=None) -> bool:
    """Time to make one? A weekly's is made at most six days ahead, so that there's something new in it."""
    if cfg.method != "shortlist" or cfg.sections_from != "own":
        return False
    now = now or datetime.now(timezone.utc)
    ahead = min(timedelta(days=cfg.shortlist_days), timedelta(days=schedule.gap(cfg)) * 0.9)
    return now >= _coming(cfg, now) - ahead and not ready(cfg, now)


def make(cfg, now=None) -> bool:
    now = now or datetime.now(timezone.utc)
    day = f"{_coming(cfg, now):%Y-%m-%d}"
    eligible, chosen = build_plan(cfg, 0, now, choosing=True)
    picked = {s.id for s in chosen}
    rows = sorted((s for v in eligible.values() for s in v), key=lambda s: -s._score)
    if not rows:
        _log(f"{cfg.name}: nothing to put on a shortlist yet")
        return False
    items = [{"id": s.id, "title": s.title, "link": s.link, "source": s.source.name, "site": s.outlet, "section": s.section, "lang": s.lang, "author": s.author,
              "published": s.published.isoformat() if s.published else None, "summary": s.summary, "body": s.body, "image_url": s.image_url,
              "page_image": s.page_image, "picture": getattr(s, "_picture", ""), "minutes": max(1, round(s.minutes)), "score": round(s._score, 3),
              "by": getattr(s, "_by", []), "where": getattr(s, "_where", ""), "taste": s._signals.get("taste", 0) >= 0.75,
              "picked": s.id in picked, "suggested": s.id in picked} for s in rows]
    _write(cfg, {"for": day, "made": now.isoformat(), "items": items})
    _log(f"{cfg.name}: shortlist for {day}: {len(items)} articles, {len(picked)} picked")
    return True


def save(cfg, ids: list):
    """Your ticks. Ticked is liked; a suggestion you unticked isn't. The rest says nothing."""
    data, want = load(cfg), set(ids)
    if not data.get("items"):
        raise ValueError("That shortlist isn't there any more.")
    lessons = []
    for i in data["items"]:
        i["picked"] = i["id"] in want
        label = 1 if i["picked"] else -1 if i["suggested"] else 0
        if label:
            text = taste.text_of(Story(source=None, title=i["title"], link="", published=None, lang=i["lang"], summary=i["summary"], body=i["body"]))
            lessons.append({"key": i["link"], "lang": i["lang"], "source": i["source"], "label": label, "text": text})
    _write(cfg, data)
    taste.learn(cfg.id, data["for"], lessons)


def picks(cfg, now, ignore_day=None) -> list:
    """The ticked stories, when there's a shortlist for the issue being printed."""
    data = load(cfg) if cfg.method == "shortlist" else {}
    day = getattr(cfg, "_for", "") or f"{schedule._local(cfg, now) + schedule._early(cfg):%Y-%m-%d}"
    if not data or data["for"] > day or data.get("printed") not in (None, ignore_day):
        return []
    if (date.fromisoformat(day) - date.fromisoformat(data["for"])).days >= schedule.gap(cfg):
        return []                                  # that issue never printed, and its time has passed
    by_name, sections = {s.name: s for s in cfg.sources}, [s.name for s in cfg.sections]
    out = []
    for i in data["items"]:
        # A source taken out since then takes its stories with it.
        if not i["picked"] or i["source"] not in by_name or by_name[i["source"]].section not in sections:
            continue
        st = Story(source=by_name[i["source"]], title=i["title"], link=i["link"], published=datetime.fromisoformat(i["published"]) if i["published"] else None,
                   lang=i["lang"], summary=i["summary"], body=i["body"], author=i["author"], image_url=i["image_url"], page_image=i["page_image"], id=i["id"])
        st._score, st._signals, st._by, st._where, st._picture = i["score"], {}, i["by"], i["where"], i["picture"]
        st._site = i["site"]
        out.append(st)
    return out


def printed(cfg, day: str, now):
    data = load(cfg)
    if data and data["for"] <= f"{schedule._local(cfg, now) + schedule._early(cfg):%Y-%m-%d}" and not data.get("printed"):
        _write(cfg, {**data, "printed": day})
