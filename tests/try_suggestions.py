"""Do the suggested sources still work? Needs the internet, so it isn't part of run.sh.
Run: python tests/try_suggestions.py, or only some: python tests/try_suggestions.py NASA Axios"""
import os
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.getcwd())
from waraqa import extract, feeds, plan, suggestions
from waraqa.config import Config, Source


def full_articles(item):
    src = Source(section="", **item)
    try:
        entries = [e for e in plan._entries(src) if not any(s in e.link for s in src.skip)][:5]
        good = 0
        for e in entries:
            if extract.words(extract.text_of(extract.clean(e.content) if e.content else "")) >= 250:
                good += 1                      # the whole article came with the feed, so its page isn't needed
                continue
            try:
                got = extract.article(*feeds.get(e.link, timeout=20))
                good += extract.words(extract.text_of(got["html"])) >= 250
            except Exception:
                pass
        return good, len(entries)
    except Exception as exc:
        return 0, feeds.why(exc)


def either(item):
    return headlines(item) if item.get("fulltext") == "never" else full_articles(item)


def headlines(item):
    try:
        n = len(feeds.parse(feeds.get(item["url"], timeout=20)[0]))
        return min(n, 5), n
    except Exception as exc:
        return 0, feeds.why(exc)


bad = 0
some = lambda items: [i for i in items if not sys.argv[1:] or i["name"] in sys.argv[1:]]
with ThreadPoolExecutor(8) as pool:
    for items, job in [(some(sum(suggestions.SOURCES.values(), [])), either), (some(suggestions.COMPARE), headlines)]:
        for item, (good, of) in zip(items, pool.map(job, items)):
            bad += good < 2
            print("ok  " if good >= 2 else "LOOK", item["name"], f"{good} of {of}", flush=True)
print(f"{bad} to look at")
# Those that refuse: does looking again, the way Edit does, find a way in, or at least their headlines?
from urllib.parse import urlsplit
from waraqa import check
for item in some(sum(suggestions.SOURCES.values(), [])):
    if "news.google." in item["url"]:
        continue
    said = headlines(item)[1]
    if said in feeds.REFUSED:
        got = check.find("https://" + (urlsplit(item["url"]).hostname or ""))
        print("REFUSED", item["name"], "->", "headlines through Google News" if got.get("headlines") else f"a feed at {got['url']}" if got.get("ok") else "nothing")
