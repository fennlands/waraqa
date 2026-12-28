"""Builds offline sample feeds that mimic each real source's format (placeholder text only)."""
import math
import random
import sys
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/waraqa-fixtures")
OUT.mkdir(parents=True, exist_ok=True)
NOW = datetime.now(timezone.utc)
U = lambda name: f"file://{OUT / name}"

EN = ["This is placeholder text written to test the layout of the paper.",
      "It stands in for the opening of a news story and runs long enough to wrap across several lines.",
      "Officials and residents described the day in very different terms, and the details are still emerging.",
      "A second paragraph adds context, quoting a spokesperson who asked that their name not be printed.",
      "Analysts said the decision would take months to show any effect on the ground.",
      "The story continues with background on how the situation developed over the past year.",
      "Further paragraphs describe the reaction from neighbouring countries and international groups.",
      "Several questions remain unanswered, including the cost and who will pay for it.",
      "The final paragraphs look ahead to the next meeting, scheduled for later this month."]
AR = ["هذا نص تجريبي كتب لاختبار شكل الصحيفة على شاشة الحبر الإلكتروني.",
      "ويحل هذا النص محل بداية خبر حقيقي، وهو طويل بما يكفي ليمتد على عدة أسطر.",
      "وصف المسؤولون والسكان ما جرى خلال اليوم بعبارات مختلفة، ولا تزال التفاصيل تتكشف.",
      "وتضيف الفقرة الثانية سياقا للخبر، وتنقل عن متحدث طلب عدم ذكر اسمه.",
      "وقال محللون إن القرار سيحتاج إلى أشهر قبل أن يظهر أثره على أرض الواقع.",
      "ويتابع الخبر بخلفية عن تطور الأوضاع خلال العام الماضي.",
      "وتصف فقرات أخرى ردود فعل الدول المجاورة والمنظمات الدولية.",
      "ولا تزال أسئلة كثيرة دون إجابة، من بينها التكلفة ومن سيتحملها.",
      "وتتناول الفقرات الأخيرة الاجتماع المقبل المقرر في وقت لاحق من هذا الشهر."]


def body(sentences, paras=7, seed=0, subhead=None):
    rnd = random.Random(seed)
    out = []
    for i in range(paras):
        if subhead and i == 3:
            out.append(f"<h2>{subhead}</h2>")
        out.append("<p>" + " ".join(rnd.sample(sentences, 4)) + "</p>")
    return "".join(out)


def picture(name, seed):
    rnd = random.Random(seed)
    im = Image.new("RGB", (1400, 900))
    d = ImageDraw.Draw(im)
    top, bot = (rnd.randint(120, 200), rnd.randint(150, 210), 235), (rnd.randint(30, 90),) * 3
    for y in range(900):
        t = y / 900
        d.line((0, y, 1400, y), fill=tuple(int(top[k] * (1 - t) + bot[k] * t) for k in range(3)))
    for k in range(4):
        c = (150 - k * 30, 140 - k * 30, 120 - k * 25)
        pts = [(0, 900)] + [(x, 420 + k * 110 + math.sin(x / (160 + 40 * k) + seed + k) * 70) for x in range(0, 1401, 20)] + [(1400, 900)]
        d.polygon(pts, fill=c)
    d.ellipse((1000, 110, 1150, 260), fill=(250, 240, 210))
    im.save(OUT / name, quality=88)
    return U(name)


def page(name, title, html_body, lang="en", image=None, author=None):
    meta = (f'<meta property="og:image" content="{image}">' if image else "") + \
           (f'<meta name="author" content="{author}">' if author else "")
    (OUT / name).write_text(
        f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><title>{title}</title>{meta}</head>'
        f'<body><header><nav>Home · World · Politics</nav></header><main><article><h1>{title}</h1>'
        f'<div class="share-tools">Share on Facebook</div>{html_body}'
        f'<aside class="related">Related: other stories</aside></article></main>'
        f'<footer>© Sample site</footer></body></html>', encoding="utf-8")
    return U(name)


def rss(name, items):
    xs = []
    for i, it in enumerate(items):
        pub = format_datetime(NOW - timedelta(hours=1 + i * 2))
        extra = ""
        if it.get("content"):
            extra += f"<content:encoded><![CDATA[{it['content']}]]></content:encoded>"
        if it.get("image"):
            extra += f'<media:content url="{it["image"]}" medium="image"/>'
        if it.get("author"):
            extra += f"<dc:creator>{it['author']}</dc:creator>"
        xs.append(f"<item><title>{it['title']}</title><link>{it['link']}</link><pubDate>{pub}</pubDate>"
                  f"<description><![CDATA[{it.get('summary', '')}]]></description>{extra}</item>")
    (OUT / name).write_text(
        '<?xml version="1.0" encoding="UTF-8"?><rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/" '
        'xmlns:media="http://search.yahoo.com/mrss/" xmlns:dc="http://purl.org/dc/elements/1.1/"><channel><title>t</title>'
        + "".join(xs) + "</channel></rss>", encoding="utf-8")
    return U(name)


feeds = {}
# Al Jazeera Arabic: short descriptions, full text on the page.
aj_titles = ["عنوان تجريبي: مدينة ساحلية تعيد التفكير في مينائها القديم",
             "عنوان تجريبي: عودة الورش الصغيرة إلى الأحياء القديمة",
             "عنوان تجريبي: ماذا تعلمنا الحديقة الصحراوية عن الظل والماء",
             "عنوان تجريبي: مكتبة تعير الأدوات بدلا من الكتب"]
feeds["aljazeera"] = rss("aljazeera.xml", [
    {"title": t, "summary": AR[i % len(AR)],
     "link": page(f"aj{i}.html", t, body(AR, 8, i, "خلفية"), "ar", picture(f"aj{i}.jpg", i))}
    for i, t in enumerate(aj_titles)])
# Guardian: summary in feed, article on the page.
g_titles = ["Sample headline: a harbour city rethinks its waterfront",
            "Sample headline: talks resume after a week of delays",
            "Sample headline: the quiet return of the neighbourhood workshop"]
feeds["guardian"] = rss("guardian.xml", [
    {"title": t, "summary": EN[i], "author": "Sample Reporter",
     "link": page(f"g{i}.html", t, body(EN, 7, 10 + i, "What happens next"), image=picture(f"g{i}.jpg", 10 + i))}
    for i, t in enumerate(g_titles)])
# AP via Flipboard: the page is a bot check, so these become briefs.
ap_titles = ["Sample wire story: ministers meet to discuss regional water deal",
             "Sample wire story: storm closes ports along the eastern coast"]
feeds["ap"] = rss("ap.xml", [
    {"title": t, "summary": EN[2 + i],
     "link": page(f"ap{i}.html", "Just a moment", "<p>Checking your browser.</p>")}
    for i, t in enumerate(ap_titles)])
# Reuters via Google News: headline only, " - Reuters" suffix, one duplicate of an AP story.
feeds["reuters"] = rss("reuters.xml", [
    {"title": "Sample wire story: ministers meet to discuss regional water deal - Reuters", "link": "https://news.google.com/x1"},
    {"title": "Sample wire story: central bank holds rates steady - Reuters", "link": "https://news.google.com/x2"},
    {"title": "Sample wire story: new rail link opens between two capitals - Reuters", "link": "https://news.google.com/x3"}])
# Politico: summary only.
feeds["politico"] = rss("politico.xml", [
    {"title": ["Sample politics story: a committee hearing runs late into the night", "Sample politics story: governors push back on new funding rules"][i], "summary": EN[4],
     "link": page(f"p{i}.html", "Politico sample", body(EN, 6, 20 + i))} for i in range(2)])
# Axios: full text in the feed.
feeds["axios"] = rss("axios.xml", [
    {"title": ["Sample Axios item: what the new budget means for cities", "Sample Axios item: chipmakers race to build new factories"][i], "summary": EN[5],
     "content": body(EN, 8, 30 + i, "Why it matters"), "link": f"https://www.axios.com/sample{i}", "image": picture(f"ax{i}.jpg", 30 + i)}
    for i in range(2)])
# The Intercept: full text plus the WordPress footer.
feeds["intercept"] = rss("intercept.xml", [
    {"title": "Sample investigation: the documents behind a contract", "summary": EN[6],
     "content": body(EN, 10, 40) + '<p>The post <a href="#">Sample</a> appeared first on <a href="#">The Intercept</a>.</p>',
     "link": "https://theintercept.com/sample"}])
# Dezeen: full text with inline images.
feeds["dezeen"] = rss("dezeen.xml", [
    {"title": ["Sample design story: a timber pavilion rises in the desert", "Sample design story: a library wrapped in perforated brick"][i], "summary": EN[1],
     "content": f'<p><img src="{picture(f"dz{i}.jpg", 50 + i)}"></p>' + body(EN, 7, 50 + i), "link": f"https://www.dezeen.com/s{i}"}
    for i in range(2)])
# Wallpaper*: summary, page.
feeds["wallpaper"] = rss("wallpaper.xml", [
    {"title": "Sample design story: a chair made from one sheet of steel", "summary": EN[0],
     "link": page("w0.html", "Wallpaper sample", body(EN, 6, 60), image=picture("w0.jpg", 60))}])

cfg = Path(__file__).resolve().parent.parent / "config.example.toml"
text = cfg.read_text()
real = {"aljazeera": "aljazeera.net", "guardian": "theguardian.com", "ap": "flipboard.com", "reuters": "news.google.com",
        "politico": "politico.com", "axios": "axios.com", "intercept": "theintercept.com", "dezeen": "dezeen.com",
        "wallpaper": "wallpaper.com"}
lines = []
for line in text.splitlines():
    if line.strip().startswith("url = "):
        for k, host in real.items():
            if host in line:
                line = f'  url = "{feeds[k]}"'
    lines.append(line)
(OUT / "config.test.toml").write_text("\n".join(lines) + "\n")
print(OUT / "config.test.toml")
