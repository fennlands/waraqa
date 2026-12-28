"""The cover's name follows its story's language, and any name fits. Run: python tests/test_names.py /tmp/names"""
import io
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, os.getcwd())
from PIL import Image
from waraqa import build, config, cover

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/names")
OUT.mkdir(parents=True, exist_ok=True)


def issue(lang):
    s = NS(lang=lang, title="مدينة ساحلية تعيد التفكير في مينائها" if lang == "ar" else "A harbour city rethinks its waterfront",
           image=None, image_url="", page_image="")
    return NS(lead=s, articles=[s], date=datetime(2027, 1, 5, 9, tzinfo=timezone.utc), number=42)


def paper(name, alt, **more):
    langs = {k: v for k, v in config.settle_languages({"name": name, "alt_name": alt}).items() if "language" in k}
    return config.Config(**{"name": name, "alt_name": alt, "timezone": "Asia/Tokyo", **langs, **more})


pick = lambda name, alt, lang: cover.masthead(paper(name, alt), issue(lang))
if cover.RAQM:
    assert pick("Morning Post", "الصحيفة", "ar") == "الصحيفة"
assert pick("Morning Post", "الصحيفة", "en") == "Morning Post"
assert pick("Morning Post", "", "ar") == "Morning Post", "no other name: always the first"
assert pick("صباح الخير", "Good Morning", "en") == "Good Morning", "and the other way round"
assert pick("صباح الخير", "Good Morning", "ar") == "صباح الخير"
assert pick("صباح الخير", "", "en") == "صباح الخير"

assert cover.masthead(paper("Al Sahifa", "The Paper", language="ar", second_language="en"), issue("en")) == "The Paper", \
    "the languages are what was chosen, not guessed from the letters"
assert cover.masthead(paper("Morning Post", "الصحيفة", second_language=""), issue("ar")) == "Morning Post"

# Names of every length are drawn, and stay inside the margins.
long = "The Extremely Long and Winding Morning Newspaper of Everything"[:60]
for i, (name, alt, lang, date) in enumerate([
        ("Morning Post", "الصحيفة", "ar", "day"), ("Morning Post", "صحيفة الصباح", "ar", "month"), ("صباح الخير", "", "en", "day"),
        (long, "", "en", "day"), ("Morning Post", "الصحيفة اليومية للأخبار والثقافة والاقتصاد والتقنية", "ar", "day")]):
    raqm = cover.RAQM
    for cover.RAQM in {raqm, False}:
        im = Image.open(io.BytesIO(cover.make(paper(name, alt, cover_date=date), issue(lang)))).convert("L")
        im.save(OUT / f"{i}{'' if cover.RAQM else '-plain'}.png")
        band = im.crop((0, 130, cover.W, 420)).point(lambda v: 255 if v < 128 else 0).getbbox()
        assert band and band[0] >= cover.M - 40 and band[2] <= cover.W - cover.M + 40, (name, band)
    cover.RAQM = raqm

assert build.slug(paper("صباح الخير", "")) == "paper" and build.slug(paper("Morning Post", "")) == "morning-post"
raw = lambda **k: {"paper": k, "section": [{"name": "A", "source": [{"name": "B", "url": "https://x.test"}]}]}
assert not config.problems(raw(name="A", alt_name="")) and config.problems(raw(name=" ")) and config.problems(raw(alt_name="x" * 61))
# The cover fits any e-reader, and odd sizes are refused.
for screen in ("1072x1448", "1404x1872", "1920x2560", "2560 × 1920", "824x1648"):
    c = paper("The Daily", "الصحيفة", screen=screen)
    assert not config.problems(raw(screen=screen))
    for lang in ("en", "ar"):
        assert Image.open(io.BytesIO(cover.make(c, issue(lang)))).size == c.screen_size, screen
assert paper("A", "", screen="2560 × 1920").screen_size == (1920, 2560), "always upright"
for screen in ("", "big", "10x10", "1400x9999", "1404"):
    assert config.problems(raw(screen=screen)), screen
# The contents page and In Brief are in the main language; a section takes the name its stories' language has.
from waraqa import render
def story(i, lang, sec):
    return NS(id=f"s{i}", lang=lang, title="خبر" if lang == "ar" else "News", section=sec, summary="", body="", published=None,
              link="", source=config.Source(name="Desk", url="", section=sec, name_ar="المكتب"))
def front(lang, stories):
    c = paper("The Daily", "", language=lang)
    c.sections = [config.Section(name="World", name_ar="العالم")]
    ed = NS(articles=stories, lead=stories[0], briefs=[story(i, "en", "World") for i in range(10, 16)])
    return render.front(c, ed, {s.id: "x" for s in stories}) + render.briefs(c, ed)
en, ar = front("en", [story(1, "en", "World"), story(2, "ar", "World")]), front("ar", [story(1, "ar", "World")])
assert "In Brief" in en and "4 more in brief" in en and "World" in en and "باختصار" not in en
assert "باختصار" in ar and "4 عناوين أخرى" in ar and "العالم" in ar and "In Brief" not in ar
print("names: all checks passed")
