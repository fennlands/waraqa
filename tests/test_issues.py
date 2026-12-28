"""Several issues side by side: each with its own days, settings and history, in one settings file.
Run: python tests/test_issues.py /tmp/issues"""
import json
import os
import shutil
import sys
import threading
import tomllib
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, os.getcwd())
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/issues")
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
os.environ.update(WARAQA_CONFIG=str(OUT / "config.toml"), WARAQA_DATA=str(OUT / "data"))
shutil.copy("config.example.toml", OUT / "config.toml")
os.environ.pop("WARAQA_PASSWORD", None)
from waraqa import build, config, library, plan, schedule, server

file = OUT / "config.toml"
NAIROBI = timezone(timedelta(hours=3))
at = lambda y, mo, d, h=12, m=0: datetime(y, mo, d, h, m, tzinfo=NAIROBI)


# ── the days an issue is for ─────────────────────────────────────────
def days(n, start=at(2027, 1, 1, 0), **k):
    cfg, out = config.Config(timezone="Africa/Nairobi", **k), []
    for _ in range(n):
        start = schedule.next_run(cfg, start)
        out.append((start + timedelta(minutes=cfg.build_minutes_before)).date())
    return [f"{d:%a %-d %b}" for d in out]


assert days(2) == ["Fri 1 Jan", "Sat 2 Jan"]
assert days(3, every="week", weekdays=["friday"]) == ["Fri 1 Jan", "Fri 8 Jan", "Fri 15 Jan"]
assert days(3, every="week", weekdays=["sunday", "wednesday"]) == ["Sun 3 Jan", "Wed 6 Jan", "Sun 10 Jan"]
assert days(4, every="month", month_day=31) == ["Sun 31 Jan", "Sun 28 Feb", "Wed 31 Mar", "Fri 30 Apr"]
assert days(1, at(2028, 2, 1), every="month", month_day=30) == ["Tue 29 Feb"], "a leap year"
assert days(3, every="days", every_days=10, first_day="2026-12-28") == ["Thu 7 Jan", "Sun 17 Jan", "Wed 27 Jan"]
assert days(1, every="days", every_days=3, first_day="2027-03-01") == ["Mon 1 Mar"], "not before its first day"
# Just after midnight: it's printed the evening before, for the right day.
late = config.Config(timezone="Africa/Nairobi", every="week", weekdays=["friday"], ready_by="00:10")
assert f"{schedule.next_run(late, at(2027, 1, 5)):%a %H:%M}" == "Thu 23:50"
assert f"{schedule.next_ready(late, at(2027, 1, 5)):%a %H:%M}" == "Fri 00:10"

# A weekly missed while the computer was off is made up for; one that isn't due yet waits.
weekly = config.Config(id="w", timezone="Africa/Nairobi", every="week", weekdays=["friday"], data_dir=OUT / "w")
old = build.editions_dir(weekly) / "the-daily-2026-12-25-no1.epub"
old.parent.mkdir(parents=True)
old.write_bytes(b"x")
os.utime(old, (at(2026, 12, 25, 6, 45).timestamp(),) * 2)
assert not schedule.catch_up(weekly, at(2026, 12, 30)), "Wednesday: Friday's is there"
assert schedule.catch_up(weekly, at(2027, 1, 2)), "Saturday: yesterday's is missing"
assert not schedule.catch_up(weekly, at(2027, 1, 8, 5)), "early on a Friday: the real one comes soon"
# Moving it to today, too late for the usual head start: printed at once.
before, weekly.weekdays = schedule.times(weekly), ["wednesday"]
weekly.ready_by = "12:10"
schedule.new_times(weekly, before, at(2026, 12, 30))
assert f"{schedule.next_ready(weekly, at(2026, 12, 30)):%a %H:%M}" == "Wed 12:10"
schedule._late.clear()

# ── one settings file ────────────────────────────────────────────────
lib = library.load()
(first,) = lib.issues
first_text = file.read_text(encoding="utf-8")
build.editions_dir(first).mkdir(parents=True)
mine = build.editions_dir(first) / "the-daily-2026-12-26-no14.epub"
mine.write_bytes(b"mine"), mine.with_suffix(".jpg").write_bytes(b"cover")
plan.save_printed(first, [], "2026-12-26")
# Changing the one there is keeps the older form, so the version before still reads it.
raw = lib.paper(first.id)
raw["paper"].update(name="Morning", reading_minutes=25)
lib.change(first.id, raw)
assert lib.issues == [first] and (first.name, first.reading_minutes) == ("Morning", 25), "the same object, with new settings"
assert "paper" in tomllib.loads(file.read_text(encoding="utf-8")) and first.data_dir == OUT / "data"
raw["paper"].update(name="The Daily", timezone="Africa/Nairobi")
lib.change(first.id, raw)

# A second one: its own folder, days and sources; what's shared stays shared; nothing of the first moves.
new = json.loads(json.dumps(raw))
new["paper"].update(name="Friday Paper", every="week", weekdays=["friday"], timezone="Asia/Tokyo", keep_editions=0)
new["section"] = new["section"][:1]
second = lib.add(new)
assert (second.id, second.folder, second.data_dir) == ("friday-paper", "issues/friday-paper", OUT / "data/issues/friday-paper")
assert first.timezone == second.timezone == "Africa/Nairobi" and first.every == "day" and second.every == "week", "the time zone is everyone's, so a new issue can't change it"
assert len(second.sections) == 1 < len(first.sections)
assert build.list_editions(first)[0][2] == 14 and build.list_editions(second) == []
assert tomllib.loads(file.with_name("config.toml.one-paper").read_text(encoding="utf-8"))["paper"]["name"] == "The Daily"
again = library.load()
assert [vars(c) for c in again.issues] == [vars(c) for c in lib.issues], "read back exactly as it was"
# Renaming keeps its place and history.
raw = lib.paper("friday-paper")
raw["paper"]["name"] = "الأسبوعية"
lib.change("friday-paper", raw)
assert lib.get("friday-paper") is second and second.name == "الأسبوعية" and second.data_dir.name == "friday-paper"


def refused(what, change):
    kept = file.read_text(encoding="utf-8")
    try:
        change()
    except ValueError as exc:
        assert what in str(exc), exc
    else:
        raise SystemExit(f"should have been refused: {what}")
    assert file.read_text(encoding="utf-8") == kept and len(lib.issues) == 2


same = lib.paper("friday-paper"); same["paper"]["name"] = "The Daily"
refused("two papers called", lambda: lib.add(same))
refused("two papers called", lambda: lib.change("friday-paper", same))
for k, v, what in (("weekdays", [], "at least one day"), ("weekdays", ["someday"], "at least one day"), ("every", "hour", "schedule"),
                   ("month_day", 32, "between 1 and 31"), ("every_days", 1, "between 2 and 365"), ("first_day", "soon", "first day")):
    wrong = lib.paper("friday-paper"); wrong["paper"][k] = v
    refused(what, lambda: lib.change("friday-paper", wrong))
refused("isn't there", lambda: lib.change("gone", same))
refused("its own", lambda: lib.replace(file.read_text(encoding="utf-8").replace('id = "friday-paper"', 'id = "daily"')))
refused("its folder", lambda: lib.replace(file.read_text(encoding="utf-8").replace("issues/friday-paper", "../elsewhere")))

# Edited by hand while it's running: taken up, and never overwritten by the next change made on a page.
file.write_text(file.read_text(encoding="utf-8").replace("reading_minutes = 25", "reading_minutes = 40", 1), encoding="utf-8")
lib.pause("friday-paper", True)
assert first.reading_minutes == 40 and second.paused and not first.paused
good = file.read_text(encoding="utf-8")
file.write_text(good + "\n[[issue", encoding="utf-8")
try:
    lib.pause("friday-paper", False)
    raise SystemExit("a file with a mistake was overwritten")
except ValueError as exc:
    assert "mistake" in str(exc)
file.write_text(good, encoding="utf-8")

# ── printing them ────────────────────────────────────────────────────
printed, clock = [], [at(2027, 1, 1, 5)]
for c in lib.issues:
    os.utime(mine, (at(2026, 12, 31, 6, 45).timestamp(),) * 2)


def make(cfg):
    printed.append((cfg.id, f"{clock[0].astimezone(NAIROBI):%a %H:%M}"))
    if cfg.id == "friday-paper" and len([p for p in printed if p[0] == cfg.id]) == 1:
        return False                                       # its first try, once: no internet
    f = build.editions_dir(cfg) / f"x-{clock[0]:%Y-%m-%d}-no{len(printed) + 20}.epub"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(b"x")
    os.utime(f, (clock[0].timestamp(),) * 2)
    return True


def live(hours):
    for _ in range(hours * 12):
        desk.tick()
        clock[0] += timedelta(minutes=5)


desk = schedule.Scheduler(lambda: lib.issues, make)
desk.now = lambda: clock[0]
live(30)
assert printed == [("daily", "Fri 06:40"), ("daily", "Sat 06:40")], printed      # the other is paused
lib.pause("friday-paper", False)
live(24)
assert printed[2:] == [("daily", "Sun 06:40")], printed                                   # brand new: it waits for its Friday
assert build.list_editions(second) == [] and not schedule.catch_up(second, at(2027, 1, 3)), "nothing was missed: it wasn't there yet"
assert schedule.catch_up(second, at(2027, 1, 9)), "off all Friday: its first is made up for"
assert not schedule.catch_up(second, at(2027, 1, 8, 5)), "early on the Friday: it comes soon"
since = second.data_dir / "since"
kept = since.read_text()
since.unlink()
assert schedule.catch_up(second, at(2027, 1, 8, 6, 55)), "added minutes before it's due: today's, begun late"
since.unlink()
assert not schedule.catch_up(second, at(2027, 1, 8, 12)), "added after today's: next week's"
since.write_text(kept)
live(24 * 6)
fri = [p for p in printed if p[0] == "friday-paper"]
assert fri == [("friday-paper", "Fri 06:40"), ("friday-paper", "Fri 06:50")], fri          # it failed once, and only it was retried
assert [p for p in printed if p[0] == "daily"][-1] == ("daily", "Sat 06:40")

# ── the catalog, and pages for each ──────────────────────────────────
web = ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(lib))
threading.Thread(target=web.serve_forever, daemon=True).start()
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def get(path):
    try:
        with opener.open(f"http://127.0.0.1:{web.server_port}{path}") as r:
            return r.status, r.headers["Content-Type"], r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, "", ""


import xml.etree.ElementTree as ET
code, kind, text = get("/opds")
titles = lambda t: [e.findtext("{*}title") for e in ET.fromstring(t).iter("{http://www.w3.org/2005/Atom}entry")]
assert code == 200 and "kind=navigation" in kind and titles(text) == ["Newest", "The Daily", "الأسبوعية"], (kind, text)
code, kind, text = get("/opds/friday-paper")
assert "kind=acquisition" in kind and len(titles(text)) == len(build.list_editions(second)) and all("الأسبوعية" in t for t in titles(text))
# A great many copies: a folder for each month, and the newest first.
for n in range(60):
    day = date(2026, 12, 25) - timedelta(days=n)
    for end in (".epub", ".jpg"):
        (build.editions_dir(first) / f"the-daily-{day}-no{900 - n}{end}").write_bytes(b"old")
kind, text = get("/opds/daily")[1:]
assert "kind=navigation" in kind and titles(text) == ["Newest", "January 2027", "December 2026", "November 2026", "October 2026"], titles(text)
kind, text = get("/opds/daily/2026-11")[1:]
assert "kind=acquisition" in kind and len(titles(text)) == 30 and len(titles(get("/opds/daily/latest")[2])) == 10 and get("/opds/daily/2020-01")[0] == 404
one = server.library.Library(file, {"app": lib.raw["app"], "issue": lib.raw["issue"][:1]}, False)
assert titles(server.opds(one))[0] == "Newest" and len(titles(server.opds(one, "all/2026-11"))) == 30 and server.opds(one, "else") is None
for f in build.editions_dir(first).glob("*-no[89]*"):
    f.unlink()
assert len(titles(get("/opds/newest")[2])) == len(server.all_editions(lib)) and get("/opds/nothing")[0] == 404
assert get(f"/editions/{mine.name}")[2] == "mine" and get("/")[0] == get("/settings")[0] == 200

# ── keeping, and taking away ─────────────────────────────────────────
assert second.keep_editions == 0
lib.remove("friday-paper")
assert [c.id for c in lib.issues] == ["daily"] and not (OUT / "data/issues/friday-paper").exists() and mine.exists()
back = lib.add(new)
assert back.id == "friday-paper" and build.list_editions(back) == []
lib.remove("daily")
assert not mine.exists() and [c.id for c in lib.issues] == ["friday-paper"] and back.data_dir.parent.is_dir()
lib.remove("friday-paper")
# An issue that takes over another's old name: each download is still its own.
a = lib.add(json.loads(json.dumps(new)) | {"paper": {**new["paper"], "name": "Twin"}})
raw = lib.paper(a.id); raw["paper"]["name"] = "Older twin"; lib.change(a.id, raw)
b = lib.add(json.loads(json.dumps(new)) | {"paper": {**new["paper"], "name": "Twin"}})
for c in (a, b):
    f = build.editions_dir(c) / "twin-2027-01-01-no1.epub"
    f.parent.mkdir(parents=True), f.write_bytes(c.id.encode())
assert [get(server.pages.file_url(build.list_editions(c)[0][0]))[2] for c in (a, b)] == [a.id, b.id] and a.id != b.id
lib.share(port=9999)
lib.remove(a.id), lib.remove(b.id)
assert server.first(library.load()).port == 9999, "kept with no issues left"
assert lib.issues == [] and library.load().issues == [] and get("/")[0] == 200 and get("/opds")[0] == 200
print("issues: all checks passed")
