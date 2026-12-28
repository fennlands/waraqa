"""Headline-only papers, the cover's section, impossible dates, feeds that link to local files, and a misspelt time zone.
Run: python tests/test_launch.py /tmp/launch"""
import io
import os
import shutil
import sys
import threading
import zipfile
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, os.getcwd())
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/launch")
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
os.environ.update(WARAQA_CONFIG=str(OUT / "config.toml"), WARAQA_DATA=str(OUT / "data"), NO_PROXY="127.0.0.1", no_proxy="127.0.0.1")
shutil.copy("config.example.toml", OUT / "config.toml")
from PIL import Image
from waraqa import build, check, config, cover, feeds

feeds.RETRY_WAITS = ()
pages = {}


class Site(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(200 if self.path in pages else 404)
        self.end_headers()
        page = pages.get(self.path, "")
        self.wfile.write(page if isinstance(page, bytes) else page.encode())


web = ThreadingHTTPServer(("127.0.0.1", 0), Site)
threading.Thread(target=web.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{web.server_port}"
BODY = "<p>" + "Residents described the long day in very different terms. " * 40 + "</p>"
soon = format_datetime(datetime.now(timezone.utc) - timedelta(hours=1))


def item(title, link, body="", date=soon, more=""):
    return (f"<item><title>{title}</title><link>{link}</link><pubDate>{date}</pubDate><description>A short summary.</description>"
            f"<content:encoded><![CDATA[{body}]]></content:encoded>{more}</item>")


def feed(*items):
    pages["/feed"] = ('<rss xmlns:content="http://purl.org/rss/1.0/modules/content/" xmlns:media="http://search.yahoo.com/mrss/">'
                      f'<channel>{"".join(items)}</channel></rss>')


def paper(**source):
    return config.from_raw({"paper": {"timezone": "Africa/Nairobi"}, "section": [
        {"name": "World", "source": [{"name": "Site", "url": BASE + "/feed", **source}]}]})


def text(path):
    with zipfile.ZipFile(path) as z:
        return "".join(z.read(n).decode() for n in z.namelist() if n.endswith(".xhtml"))


# Only headlines: still a paper, with every headline on the contents page, and it can be printed again.
names = ["Bridge reopens after repairs", "Volcano wakes up again", "Museum finds a lost painting"]
feed(*[item(n, f"{BASE}/{i}") for i, n in enumerate(names)])
cfg = paper(fulltext="never")
assert build.build(cfg) and (again := build.build(cfg, reprint=True)), "headlines alone should print"
with zipfile.ZipFile(again) as z:
    front = z.read("OEBPS/front.xhtml").decode()
    assert all(n in front for n in names) and "OEBPS/briefs.xhtml" in z.namelist()

# A full issue isn't replaced by headlines because the articles can't be reached.
shutil.rmtree(OUT / "data")
feed(item("Harbour city rethinks its waterfront", f"{BASE}/a", BODY))
full = build.build(paper())
feed(item("Harbour city rethinks its waterfront", f"{BASE}/a"))
assert build.build(paper(), reprint=True) is None and "different terms" in text(full)

# Impossible and far-off dates.
shutil.rmtree(OUT / "data")
for date in ("9999-12-31T23:59:59-14:00", "9999-12-31T23:59:59Z", "0001-01-01T00:00:00+14:00"):
    assert feeds._date(date) is None, date
feed(item("Strange date on this story", f"{BASE}/b", BODY, "9999-12-31T23:59:59Z"), item("Ordinary story beside it", f"{BASE}/c", BODY))
assert "Ordinary story" in text(build.build(paper()))

# Links and pictures that point at this computer's own files.
shutil.rmtree(OUT / "data")
(OUT / "private.html").write_text(f"<article>{BODY.replace('Residents', 'PRIVATE')}</article>")
feed(item("Looks like any other story", f"file://{OUT}/private.html", more=f'<media:content medium="image" url="file://{OUT}/x.jpg"/>'),
     item("Ordinary story beside it", f"{BASE}/c", BODY))
assert "PRIVATE" not in text(build.build(paper()))

# The cover comes from the first section, photo or not, and the sections keep their order.
build_plan = sys.modules["waraqa.plan"].build_plan
photo = io.BytesIO()
Image.effect_noise((1400, 900), 60).save(photo, "JPEG")
pages["/photo.jpg"] = photo.getvalue()
pic = f'<media:content medium="image" url="{BASE}/photo.jpg"/>'
two = config.from_raw({"paper": {"timezone": "UTC"}, "section": [
    {"name": n, "source": [{"name": n, "url": f"{BASE}/{n}"}]} for n in ("One", "Two")]})


def fill(name, *items):
    feed(*items)
    pages["/" + name] = pages["/feed"]


fill("Two", item("Volcano closes the island airport", f"{BASE}/v", BODY, more=pic))
fill("One", item("Museum finds a lost painting", f"{BASE}/m", BODY), item("Drought pushes wheat prices up", f"{BASE}/d", BODY))
ed = build_plan(two, 1)
assert [s.section for s in ed.articles] == ["One", "One", "Two"] and ed.lead is ed.articles[0]
assert cover._cover_story(ed) is ed.lead and cover.make(two, ed)
pages["/d"] = f'<html><head><meta property="og:image" content="{BASE}/photo.jpg"></head><body>x</body></html>'
ed = build_plan(two, 1)
assert ed.lead.link.endswith("/d") and ed.lead.image, "the photo on the article's own page is used"

# A pasted site: its front page, or a feed that isn't in date order, shows what the editors put first.
links = [f"{BASE}/n{i}" for i in range(8)]
dated = lambda hours: [item(f"Story number {i}", u, date=format_datetime(datetime.now(timezone.utc) - timedelta(hours=h)))
                       for i, (u, h) in enumerate(zip(links, hours))]
feed(*dated(range(8)))
found = check.find(BASE + "/feed")
assert found["ok"] and "front" not in found and "ordered" not in found
feed(*dated([5, 1, 7, 2, 9, 3, 8, 4]))
assert check.find(BASE + "/feed")["ordered"] is True
pages["/"] = "<html><head><link rel='alternate' type='application/rss+xml' href='/feed'></head><body>" + "".join(
    f"<a href='{u}'>Story</a>" for u in links[:4]) + "</body></html>"
assert check.find(BASE + "/feed")["front"] == BASE + "/" == check.find(BASE + "/")["front"]

# A misspelt TZ on a new install: UTC, and the home page asks.
os.environ["TZ"] = "Nowhere/City"
cfg = config.load()
assert (cfg.timezone, cfg.timezone_set, cfg.problem) == ("UTC", False, "")
print("launch: all checks passed")
