"""Per-source In Brief limits: briefs = 0 never, briefs = 1 at most one; in_brief = false still works.
Run: python tests/test_in_brief.py /tmp/inbrief"""
import os
import sys
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path

sys.path.insert(0, os.getcwd())
from waraqa import config, plan
from prose import paragraph

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/inbrief")
OUT.mkdir(parents=True, exist_ok=True)
NOW = datetime.now(timezone.utc)
U = lambda name: f"file://{OUT / name}"


def page(name, title, paras):
    body = "".join(paragraph(i, 45) for i in range(paras))
    (OUT / name).write_text(f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{title}</title>'
                            f'</head><body><article><h1>{title}</h1>{body}</article></body></html>', encoding="utf-8")
    return U(name)


def rss(name, items):
    xs = "".join(f"<item><title>{t}</title><link>{l}</link>"
                 f"<pubDate>{format_datetime(NOW - timedelta(hours=1 + i))}</pubDate>"
                 f"<description>Summary.</description></item>" for i, (t, l) in enumerate(items))
    (OUT / name).write_text(f'<?xml version="1.0"?><rss version="2.0"><channel>{xs}</channel></rss>', encoding="utf-8")
    return U(name)


# Q (in_brief = false) has one long piece and several short ones; R has short ones only.
q = rss("q.xml", [("Q long analysis of rates", page("q0.html", "Q long analysis of rates", 12))] +
        [(f"Q short note {i}", page(f"q{i}.html", f"Q short note {i}", 1)) for i in range(1, 4)])
RT = ["R: Tokyo shoppers return to department stores", "R: Lagos ferry operators raise fares",
      "R: Norway wealth fund trims Asian holdings"]
r = rss("r.xml", [(t, page(f"r{i}.html", t, 1)) for i, t in enumerate(RT)])
# The same story, worded differently by two outlets, plus one different story.
T1 = "Bank of England holds interest rates as inflation stays sticky"
T2 = "Interest rates held by Bank of England amid sticky inflation"
T3 = "Copper prices hit record on Chilean mine strike"
s1 = rss("s.xml", [(T1, page("s1.html", T1, 1)), (T3, page("s3.html", T3, 1))])
s2 = rss("t.xml", [(T2, page("t1.html", T2, 1))])
(OUT / "config.toml").write_text(f'''
[paper]
reading_minutes = 60
max_briefs = 12
briefs_per_source = 3
[[section]]
name = "Economy"
  [[section.source]]
  name = "Q"
  url = "{q}"
  lang = "en"
  max = 1
  briefs = 0
  [[section.source]]
  name = "R"
  url = "{r}"
  lang = "en"
  max = 1
  briefs = 1
  [[section.source]]
  name = "S"
  url = "{s1}"
  lang = "en"
  max = 1
  [[section.source]]
  name = "T"
  url = "{s2}"
  lang = "en"
  max = 1
''')
cfg = config.load(OUT / "config.toml")
cfg.data_dir = OUT / "data"
ed = plan.build_plan(cfg, 1, now=NOW)
arts = [s.title for s in ed.articles]
briefs = [s.title for s in ed.briefs]
print("articles:", arts, "| briefs:", briefs)
assert "Q long analysis of rates" in arts, "in_brief = false still prints full articles"
assert not any(t.startswith("Q ") for t in briefs), "nothing from Q in In Brief"
assert sum(t.startswith("R:") for t in briefs) == 1, "briefs = 1 means one headline from R"
print("in_brief ok")
everything = arts + briefs
assert (T1 in everything) != (T2 in everything), f"same story printed once, got {everything}"
assert T3 in everything, "a different story is kept"
print("no repeats ok")

# The older in_brief = false still means never.
txt = (OUT / "config.toml").read_text().replace("briefs = 0", "in_brief = false")
(OUT / "config.toml").write_text(txt)
cfg = config.load(OUT / "config.toml"); cfg.data_dir = OUT / "data2"
ed = plan.build_plan(cfg, 1, now=NOW)
assert not any(s.source.name == "Q" for s in ed.briefs), "in_brief = false still never"
print("old in_brief spelling ok")

# What sites put around their articles isn't printed; a sentence that only mentions it is.
from waraqa import extract
for junk in ("أخبار مقترحة", "اخبار مقترحة", "اقرأ أيضا: خبر آخر", "Related: another story", "Advertisement"):
    assert extract.text_of(extract.clean(f"<p>The first line.</p><p>{junk}</p><p>The last line.</p>")) .replace(" ", "") == "Thefirstline.Thelastline.", junk
assert "مقترحة" in extract.clean("<p>نشر الموقع أخبار مقترحة للقراء.</p>")
print("junk ok")
