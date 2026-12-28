"""Stories are chosen by front-page placement, coverage and freshness, not just the newest.
Run: python tests/test_choosing.py /tmp/choosing"""
import os
import sys
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path

sys.path.insert(0, os.getcwd())
from waraqa import config, plan
from prose import paragraph

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/choosing")
OUT.mkdir(parents=True, exist_ok=True)
NOW = datetime.now(timezone.utc)
U = lambda name: f"file://{OUT / name}"


def page(name, title, paras=12):
    body = "".join(paragraph(i, 50) for i in range(paras))
    (OUT / name).write_text(f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
                            f'<meta property="og:title" content="{title} | Sample">'
                            f'<title>{title}</title></head><body><article><h1>{title}</h1>{body}'
                            f'</article></body></html>', encoding="utf-8")
    return U(name)


def rss(name, items):
    xs = []
    for i, (title, link) in enumerate(items):
        xs.append(f"<item><title>{title}</title><link>{link}</link>"
                  f"<pubDate>{format_datetime(NOW - timedelta(hours=1 + i))}</pubDate>"
                  f"<description>Summary.</description></item>")
    (OUT / name).write_text(f'<?xml version="1.0"?><rss version="2.0"><channel>{"".join(xs)}</channel></rss>',
                            encoding="utf-8")
    return U(name)


big = "Parliament approves sweeping energy subsidy reform after marathon session"
# Source A lists newest first: two minor items, a live blog, a short item, then the big story.
a_items = [("Local bakery wins regional pastry award for third year", page("a0.html", "Bakery award")),
           ("Live: follow the day's events as they happen", page("a1.html", "Live")),
           ("Brief note on weekend museum opening hours", page("a2.html", "Museum hours", paras=1)),
           ("Town council repaints the old harbour railings", page("a3.html", "Railings")),
           (big, page("a4.html", big))]
a_feed = rss("a.xml", a_items)
# A's front page puts the big story first.
(OUT / "a-front.html").write_text("<html><body>" + "".join(
    f'<a href="{U(f"nav{i}.html")}">Section {i}</a>' for i in range(40)) + "".join(
    f'<a href="{a_items[i][1]}">{a_items[i][0]}</a>' for i in (4, 0, 3)) + "</body></html>")
# Another source and a signal feed carry the same story.
b_feed = rss("b.xml", [("Energy subsidy reform approved by parliament after marathon session",
                        page("b0.html", "Subsidy reform")),
                       ("Weather turns cooler across the region", page("b1.html", "Weather"))])
sig = rss("sig.xml", [("Lawmakers pass energy subsidy reform in marathon parliament session - Reuters", "https://x.test/1")])
# A page source: links wrap a heading and a summary; dates in MM/DD/YYYY form.
d = NOW.strftime("%m/%d/%Y")
(OUT / "article" / d).mkdir(parents=True, exist_ok=True)
page(f"article/{d}/gulf-funds", "Gulf funds expand lending to Asian infrastructure")
page(f"article/{d}/second", "Second business item of the day here")
(OUT / "p.html").write_text(
    "<html><body>"
    f'<a href="{U("article/" + d + "/gulf-funds")}"><h3>Gulf funds expand lending to Asian infrastructure</h3>'
    "<p>A long summary that should not become part of the headline at all.</p></a>"
    f'<a href="{U("article/" + d + "/second")}"><h3>Second business item of the day here</h3></a>'
    f'<a href="{U("article/01/01/2020/old")}"><h3>A very old story that is too old</h3></a>'
    "</body></html>")

cfg_text = f'''
[paper]
reading_minutes = 60
max_briefs = 8
briefs_per_source = 2
[[section]]
name = "World"
  [[section.source]]
  name = "A"
  url = "{a_feed}"
  featured_url = "{U('a-front.html')}"
  lang = "en"
  max = 1
  [[section.source]]
  name = "B"
  url = "{b_feed}"
  lang = "en"
  max = 1
[[section]]
name = "Economy"
  [[section.source]]
  name = "P"
  url = "{U('p.html')}"
  kind = "page"
  link_pattern = "/article/\\\\d\\\\d/\\\\d\\\\d/20\\\\d\\\\d/"
  lang = "en"
  max = 1
[[signal]]
name = "Signal"
url = "{sig}"
lang = "en"
'''
(OUT / "config.toml").write_text(cfg_text)
cfg = config.load(OUT / "config.toml")
cfg.data_dir = OUT / "data"
ed = plan.build_plan(cfg, 1, now=NOW)

a = [s for s in ed.articles if s.source.name == "A"]
assert a and a[0].title == big, f"A should print the big story, got {[s.title for s in a]}"
assert a[0]._signals["coverage"] > 0.5 and a[0]._signals["editors"] == 1.0, a[0]._signals
everything = [s.title for s in ed.articles + ed.briefs]
assert not any(t.startswith("Live:") for t in everything), "live blogs are skipped"
assert "Brief note on weekend museum opening hours" not in [s.title for s in ed.articles], "short piece printed"
p = [s for s in ed.articles if s.source.name == "P"]
assert p and p[0].title == "Gulf funds expand lending to Asian infrastructure", [s.title for s in p]
assert not any("too old" in t for t in everything), "old page link kept"
per = {}
for s in ed.briefs:
    per[s.source.name] = per.get(s.source.name, 0) + 1
assert max(per.values()) <= 2, per
print("chosen:", [(s.source.name, s.title, round(s._score, 2)) for s in ed.articles])
print("briefs:", [(s.source.name, s.title) for s in ed.briefs])
print("ok")

# Two outlets wording one story differently still count as coverage.
from waraqa.plan import _related, _title_tokens
a = _title_tokens("Kestrin appoints Ron Halden as Norland's new ambassador to Westmark", "en")
b = _title_tokens("Norland names Halden envoy to Westmark in Kestrin shake-up", "en")
c = _title_tokens("Norland opens three new ferry routes overnight", "en")
df = {"norland": 30}
assert _related(a, b, df), (a, b)
assert not _related(a, c, df), (a, c)
print("related ok")
