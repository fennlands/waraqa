"""A weekly and a monthly are printed from everything their sources carried since the last one, though the
feeds themselves only show the latest few. Run: python tests/test_collect.py /tmp/collect"""
import os
import random
import shutil
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, os.getcwd())
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/collect")
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
os.environ.update(WARAQA_CONFIG=str(OUT / "config.toml"), WARAQA_DATA=str(OUT / "data"))
from waraqa import build, collect, config, feeds, library, plan, schedule

feeds.RETRY_WAITS = ()
SYL = "ba ke lo mi tu ra ne so vi do pa ge la fi mu ka te ro zi nu".split()
clock, down = [datetime(2027, 1, 1, 8, tzinfo=timezone.utc)], set()
START = datetime(2026, 11, 20, tzinfo=timezone.utc)


def title(outlet, n):
    """Six made-up words, the same every time for the same story and shared with no other."""
    r = random.Random(outlet * 100000 + n)
    return " ".join("".join(r.choice(SYL) for _ in range(4)) for _ in range(6)).capitalize()


def text(outlet, n, i):
    """A paragraph unlike the others: a page that repeats itself isn't taken for an article."""
    r = random.Random(f"{outlet} {n} {i}")
    who, did = "the mayor,a baker,her neighbour,the teacher,an old sailor,the gardener".split(","), "said,remembered,explained,wrote,argued,hoped".split(",")
    return " ".join(f"{r.choice(who).capitalize()} {r.choice(did)} that the {''.join(r.choice(SYL) for _ in range(3))} by the "
                    f"{''.join(r.choice(SYL) for _ in range(3))} would open again before {r.randint(2, 28)} March." for _ in range(5))


class Site(BaseHTTPRequestHandler):
    """Three outlets that publish every two hours; each feed shows its latest ten."""

    def do_GET(self):
        host, _, rest = self.path[1:].partition("/")
        if host in down and rest in ("feed", "front"):
            self.send_response(503), self.end_headers()
            return
        outlet, now = int(host), int((clock[0] - START).total_seconds() // 7200)
        base = f"http://127.0.0.1:{web.server_port}/{outlet}"
        if rest == "feed":
            items = "".join(f"<item><title>{title(outlet, n)}</title><link>{base}/a/{n}</link><pubDate>"
                            f"{format_datetime(START + timedelta(hours=2 * n))}</pubDate></item>" for n in range(now, now - 10, -1))
            body = f"<rss><channel>{items}</channel></rss>"
        elif rest == "front":
            stay = [n for n in range(now, now - 10, -1) if n % 10 == 0] + [n for n in range(now, now - 10, -1) if n % 10]
            body = "<html><body>" + "".join(f'<h2><a href="{base}/a/{n}">{title(outlet, n)}</a></h2>' for n in stay) + "</body></html>"
        else:
            n = int(rest.split("/")[1])
            body = f"<html><head><title>{title(outlet, n)}</title></head><body><article><h1>{title(outlet, n)}</h1>" + \
                   "".join(f"<p>{text(outlet, n, i)}</p>" for i in range(8)) + \
                   "</article></body></html>"
        self.send_response(200), self.send_header("Content-Type", "text/html; charset=utf-8"), self.end_headers()
        self.wfile.write(body.encode())

    def log_message(self, *a):
        pass


web = ThreadingHTTPServer(("127.0.0.1", 0), Site)
threading.Thread(target=web.serve_forever, daemon=True).start()
sources = [{"name": f"Outlet {i}", "url": f"http://127.0.0.1:{web.server_port}/{i}/feed", "max": 6,
            "featured_url": f"http://127.0.0.1:{web.server_port}/{i}/front"} for i in range(3)]
paper = lambda **k: {"paper": {"language": "en", "timezone": "UTC", "ready_by": "08:20", "reading_minutes": 60, **k},
                     "section": [{"name": "News", "source": sources}]}
(OUT / "config.toml").write_text(config.dump(paper(name="The Daily")), encoding="utf-8")
lib = library.load()
assert lib.problem == "", lib.problem
daily = lib.issues[0]
weekly = lib.add(paper(name="Friday Paper", every="week", weekdays=["friday"]))
monthly = lib.add(paper(name="Long Month", every="month", month_day=1))
assert [schedule.gap(c) for c in lib.issues] == [1, 7, 31]
assert not collect.applies(daily) and collect.applies(weekly)

# Nothing is collected for a daily, or for an issue that's paused.
only = collect.Collector(lambda: [daily])
only.once()
assert not (OUT / "data/collected.sqlite").exists()

# A month of hourly readings (every two hours here), with one outlet away for the last of them.
clock[0] = datetime(2026, 12, 1, 6, tzinfo=timezone.utc)
end = datetime(2027, 1, 1, 8, tzinfo=timezone.utc)
began = time.time()
reader = collect.Collector(lambda: lib.issues)
while clock[0] < end:
    collect.sweep([weekly, monthly], fronts=clock[0].hour % 6 == 0, now=clock[0])
    clock[0] += timedelta(hours=4)
print(f"a month of readings: {time.time() - began:.0f} s, {(OUT / 'data/collected.sqlite').stat().st_size // 1024} KB")
clock[0] = end
down.add("2")


def print_issue(cfg):
    ed = plan.build_plan(cfg, 1, end)
    return ed, {int(s.link.rsplit("/", 1)[1]): (START + timedelta(hours=2 * int(s.link.rsplit("/", 1)[1]))) for s in ed.articles}


began = time.time()
ed, when = print_issue(monthly)
print(f"monthly: {len(ed.articles)} articles in {time.time() - began:.0f} s")
ages = [(end - t).days for t in when.values()]
assert len({a // 7 for a in ages}) >= 3, f"from all over the month: {sorted(ages)}"
assert "Outlet 2" in ed.failed and "Outlet 2" in {s.source.name for s in ed.articles}, "what it carried before is still there"
ed, when = print_issue(weekly)
ages = [(end - t).days for t in when.values()]
assert max(ages) <= 7 and max(ages) >= 4, f"from the whole week, and no more: {sorted(ages)}"
assert sum(n % 10 == 0 for n in when) >= len(when) * 0.6, f"what stayed at the top of the front page: {sorted(when)}"
down.clear()
ed, when = print_issue(daily)
assert ed.articles and max((end - t).total_seconds() for t in when.values()) <= 31 * 3600

# What one issue printed isn't in the others, unless that's wanted. Its own reprint still may use it.
links = lambda e: {s.link for s in e.articles}
wk = plan.build_plan(weekly, 1, end)
plan.save_printed(weekly, wk.articles, "2027-01-01")
dl = plan.build_plan(daily, 1, end)
assert not links(dl) & links(wk) and links(ed) & links(wk), "the Daily skips what the other printed"
assert links(plan.build_plan(weekly, 1, end, ignore_day="2027-01-01")) == links(wk)
daily.skip_printed = False
assert links(plan.build_plan(daily, 1, end)) == links(ed)

# How far back an issue looks: to its last copy, but a whole week for its first.
at = datetime(2027, 1, 13, 12, tzinfo=timezone.utc)
assert schedule.covers(weekly, at) == 7
f = build.editions_dir(weekly) / "friday-paper-2027-01-08-no1.epub"
f.parent.mkdir(parents=True)
f.touch()
assert schedule.covers(weekly, at) == 5 and schedule.covers(weekly, at, ignore_day="2027-01-08") == 7
assert schedule.covers(weekly, at + timedelta(days=90)) == 14

# Old stories go, once no issue could print them.
count = lambda: len(collect.entries(weekly.sources[0], START))
before = count()
collect.tidy([weekly], now=end + timedelta(days=10))
assert 0 < count() < before
collect.tidy([weekly], now=end + timedelta(days=60))
assert count() == 0
print("collect: all checks passed")
