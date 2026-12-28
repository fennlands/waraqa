"""One event, one story: across Arabic and English, across sources, and across days.
Run: python tests/test_repeats.py /tmp/repeats"""
import os
import shutil
import sys
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path

sys.path.insert(0, os.getcwd())
from waraqa import config, plan
from prose import paragraph
from waraqa.events import Headline, old_news, same_event

H = Headline
EN1 = ("Valdren hosts Kestrin, says 'no immediate plan' to sign fishing deal", "en")
AR1 = ("فالدرن عقب لقاء كسترين: لا خطط فورية لتوقيع اتفاق الصيد", "ar")
AR2 = ("لقاء فالدرن كسترين بلا خطط فورية", "ar")

same = [(EN1, AR1), (EN1, AR2), (AR1, AR2),
        (("Flood closes airport in Tarben after record rain", "en"), ("فيضانات تغلق مطار تربن بعد أمطار قياسية", "ar")),
        (("Three killed, several injured in Marlow bridge explosion", "en"),
         ("Three killed, seven injured in explosion on a bridge in Marlow", "en"))]
different = [
    (EN1, ("‘New wine in old bottles’: ports agree to reset ties under Kestrin", "en")),
    (("Valdren says ferry talks will resume", "en"), ("فالدرن يفرض رسوما على الأخشاب", "ar")),
    (("Coast guard warns boats to stay away from the border", "en"), ("سكان الجزيرة يتحدثون عن مواسم الصيد", "ar")),
    # The same two places and a deal, and still two stories: names alone don't decide.
    (("Norland signs deal with Westmark on cars", "en"), ("Westmark rejects deal with Norland over fishing", "en"))]
for a, b in same:
    assert same_event(H(*a), H(*b)), ("missed", a, b)
for a, b in different:
    assert not same_event(H(*a), H(*b)), ("wrongly matched", a, b)

# (today, printed earlier): repeats are old news, developments are not.
repeats = [(AR2, EN1), (AR2, AR1), (EN1, AR1)]
news = [(("فالدرن يوقع اتفاق الصيد بعد لقاء كسترين", "ar"), EN1),
        (("فالدرن يوقع اتفاق الصيد بعد لقاء كسترين", "ar"), AR1),
        (("Valdren and Kestrin sign fishing deal after second meeting", "en"), EN1),
        (("Storm floods Marlow and kills 40", "en"), ("Storm floods Marlow and kills 20", "en")),
        (("Tech stocks fall and end the market’s 4-day winning streak", "en"),
         ("Stocks roll to another gain in the market’s longest winning streak since October", "en"))]
for a, b in repeats:
    assert old_news(H(*a), H(*b)), ("repeat not caught", a, b)
for a, b in news:
    assert not old_news(H(*a), H(*b)), ("development dropped", a, b)

# ── the whole paper ──────────────────────────────────────────────────
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/repeats")
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
NOW = datetime.now(timezone.utc)
U = lambda name: f"file://{OUT / name}"


def feed(name, items, lang):
    xs = ""
    for i, t in enumerate(items):
        page = f"{name}{len(list(OUT.glob(name + '*.html')))}.html"
        body = "".join(paragraph(i, 65, lang) for i in range(10))
        (OUT / page).write_text(f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><title>{t}</title></head>'
                                f'<body><article><h1>{t}</h1>{body}</article></body></html>', encoding="utf-8")
        xs += (f"<item><title>{t}</title><link>{U(page)}</link>"
               f"<pubDate>{format_datetime(NOW - timedelta(hours=1 + i))}</pubDate><description>x</description></item>")
    (OUT / f"{name}.xml").write_text(f'<?xml version="1.0"?><rss version="2.0"><channel>{xs}</channel></rss>', encoding="utf-8")


def paper(monitor, modon, days="2"):
    feed("monitor", monitor, "en")
    feed("modon", modon, "ar")
    (OUT / "config.toml").write_text(f'''
[paper]
reading_minutes = 60
repeat_days = {days}
[[section]]
name = "Politics"
  [[section.source]]
  name = "The Lantern"
  url = "{U("monitor.xml")}"
  lang = "en"
  max = 1
[[section]]
name = "Region"
  [[section.source]]
  name = "المنارة"
  url = "{U("modon.xml")}"
  lang = "ar"
  max = 1
''', encoding="utf-8")
    cfg = config.load(OUT / "config.toml")
    cfg.data_dir = OUT / "data"
    return cfg, plan.build_plan(cfg, 1, now=NOW)


SPARE = "متحف المدينة يفتح أبوابه ليلا طوال الصيف"
if True:
    shutil.rmtree(OUT / "data", ignore_errors=True)
    # Same day, two languages: one is printed, and the freed place goes to the next story.
    cfg, ed = paper([EN1[0]], [AR1[0], SPARE])
    titles = [s.title for s in ed.articles]
    assert len({EN1[0], AR1[0]} & set(titles)) == 1, titles
    assert AR1[0] in titles or SPARE in titles, titles
    assert not {EN1[0], AR1[0]} & {s.title for s in ed.briefs}, "the twin isn't in In Brief either"
    # The next day: the follow-up that adds nothing is left out; the development is printed.
    yesterday = (NOW - timedelta(days=1)).strftime("%Y-%m-%d")
    plan.save_printed(cfg, ed.articles, yesterday)
    cfg, ed = paper(["Ferry service returns to the lake after storm"], [AR2[0], SPARE + " قريبا"])
    assert AR2[0] not in [s.title for s in ed.articles + ed.briefs], "yesterday's event printed again"
    cfg, ed = paper(["Ferry service returns to the lake after storm"], ["فالدرن يوقع اتفاق الصيد بعد لقاء كسترين"])
    assert "فالدرن يوقع اتفاق الصيد بعد لقاء كسترين" in [s.title for s in ed.articles], "development must be printed"
    cfg, ed = paper(["Ferry service returns to the lake after storm"], [AR2[0]], days="0")
    assert AR2[0] in [s.title for s in ed.articles], "repeat_days = 0 allows repeats"
    # A reprint of the same day ignores what that day already printed.
    plan.save_printed(cfg, ed.articles, yesterday)
    cfg.repeat_days = 2
    ed = plan.build_plan(cfg, 1, now=NOW, ignore_day=yesterday)
    assert AR2[0] in [s.title for s in ed.articles], "reprint"
print("repeats: all checks passed")
