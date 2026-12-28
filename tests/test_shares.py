"""Front pages found by themselves, and the two ways of filling the paper.
Run: python tests/test_shares.py /tmp/shares"""
import json
import os
import shutil
import sys
import threading
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, os.getcwd())
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/shares")
shutil.rmtree(OUT, ignore_errors=True)
os.environ.update(WARAQA_CONFIG=str(OUT / "config.toml"), WARAQA_DATA=str(OUT / "data"), NO_PROXY="127.0.0.1", no_proxy="127.0.0.1")
from waraqa import build, config, feeds, pages, plan, server

feeds.RETRY_WAITS = ()
site, asked = {}, []


class Site(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        asked.append(self.path)
        self.send_response(200 if self.path in site else 404)
        self.end_headers()
        self.wfile.write(site.get(self.path, "").encode())


web = ThreadingHTTPServer(("127.0.0.1", 0), Site)
threading.Thread(target=web.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{web.server_port}"
now = datetime.now(timezone.utc)
WORDS = {"World": ["Harbour bridge reopens after repairs", "Volcano closes island airport", "Fishing treaty signed by neighbours", "Ferry strike enters second week", "Mountain villages rebuild after quake"],
         "Tech": ["Satellite launch slips again", "Lithium recycling gets cheaper", "Warehouse robots learn to share", "Keyboards return to phones", "Chip factory breaks ground"],
         "Arts": ["Museum finds lost painting", "Opera house changes hands", "Sculpture park opens gates", "Novel wins translation prize", "Cinema saved by locals"]}


def feed(name, minutes):
    items = "".join(
        f"<item><title>{w}</title><link>{BASE}/{name}/{i}</link>"
        f"<pubDate>{format_datetime(now - timedelta(hours=1 + i))}</pubDate><description>Short.</description><content:encoded><![CDATA[<p>"
        + f"{w} and the rest of the story, told from end to end. " * (minutes * 230 // (len(w.split()) + 10)) + "</p>]]></content:encoded></item>"
        for i, w in enumerate(WORDS[name]))
    site[f"/{name}.xml"] = f'<rss xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel>{items}</channel></rss>'


def paper(source=None, **more):
    return config.from_raw({"paper": {"timezone": "UTC", "reading_minutes": 20, **more}, "section": [
        {"name": n, "source": [{"name": n, "url": f"{BASE}/{n}.xml", "max": 5, **(source or {})}]} for n in WORDS]})


for name in WORDS:
    feed(name, 5)

# No front page: newest first, as always.
first = lambda ed: next(a for a in ed.articles if a.section == "World")
ed = plan.build_plan(paper(), 1, now)
assert first(ed).link.endswith("/World/0") and "editors" not in first(ed)._signals

# The home page puts the last story on top: that's now the best placed one, without any setting.
site["/"] = "".join(f"<a href='{BASE}/World/{i}'>Story {i}</a>" for i in (4, 2, 1))
ed = plan.build_plan(paper(), 1, now)
assert first(ed).link.endswith("/World/4") and first(ed)._where == "front #1", first(ed)._where
assert all("editors" not in a._signals for a in ed.articles if a.section != "World"), "a page without its stories says nothing"
asked.clear()
plan.build_plan(paper(), 1, now)
assert asked.count("/") == 1, "one look for all the sources on a site"
asked.clear()
plan.build_plan(paper({"ordered": True}), 1, now)
assert "/" not in asked

# Long stories in the first section: source by source, the last one is squeezed out; by section, each gets its part.
feed("World", 14)
feed("Tech", 7)
feed("Arts", 4)
count = lambda cfg: {n: sum(a.section == n for a in plan.build_plan(cfg, 1, now).articles) for n in WORDS}
assert count(paper())["Arts"] == 0
big = paper(selection="shares", reading_minutes=30)
assert all(count(big).values()), count(big)
assert round(sum(plan.section_shares(big).values())) == 100
assert len(set(plan.section_shares(big).values())) == 1, "with none set, every section gets the same, as Edit shows"
one = paper(selection="shares", reading_minutes=60)
one.sections[2].share = 80
assert list(plan.section_shares(one)) == list(WORDS), "in the paper's own order"
assert count(one)["Arts"] >= 4, count(one)

# Settings: kept when saved, and mistakes are explained.
raw = {"paper": {"selection": "shares"}, "section": [{"name": "World", "share": 40, "source": [{"name": "A", "url": "https://a.example"}]}]}
assert not config.problems(raw)
import tomllib
again = config.from_raw(tomllib.loads(config.dump(raw)))
assert again.selection == "shares" and again.sections[0].share == 40
assert config.problems({**raw, "paper": {"selection": "x"}}) and config.problems({**raw, "section": [{**raw["section"][0], "share": 400}]})
print("shares: all checks passed")
