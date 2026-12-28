"""A copy printed before its day is replaced on the day, or kept in its place.
Run: python tests/test_early.py /tmp/early"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path[:0] = [os.getcwd(), str(Path(__file__).parent)]
import demo

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/early")
at, lib, raw = demo.fresh(OUT)
from waraqa import build, collect, config, early, pages, plan, schedule, server, shortlist

MIDNIGHT = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
clock = [MIDNIGHT + timedelta(hours=26)]            # a day on, so that the made-up news is all in the past


class Now(datetime):
    @classmethod
    def now(cls, tz=None):
        return clock[0].astimezone(tz) if tz else clock[0].replace(tzinfo=None)


for m in (build, collect, plan, schedule, server, shortlist, pages):
    m.datetime = Now


def when(day, h=12, m=0):
    clock[0] = MIDNIGHT + timedelta(days=day, hours=h, minutes=m)


day_name = lambda n: config.DAYS[(MIDNIGHT + timedelta(days=n)).weekday()]
iso = lambda n: f"{MIDNIGHT + timedelta(days=n):%Y-%m-%d}"


def issue(name, **k):
    r = json.loads(json.dumps(raw))
    r["paper"].update({"name": name, "second_language": "", "alt_name": "", "ready_by": "07:00", "skip_printed": False, "reading_minutes": 12, **k})
    return lib.add(r)


lib.share(timezone="UTC")
D = 4                                                # its day, and a week later D + 7
one = issue("Weekly", every="week", weekdays=[day_name(D)])
desk = schedule.Scheduler(lambda: [c for c in lib.issues if c is one], lambda c: server.run_build(c, wait=True))
hand = lambda c=one: server.run_build(c, by_hand=True)
have = lambda c=one: [(d, n) for _, d, n in build.list_editions(c)]
stories = lambda c=one: {s["link"] for s in json.loads(build.why_path(build.list_editions(c)[0][0]).read_text())["stories"]}


def data(c=one):
    html = pages.issue(c, server._status)
    d = json.loads(html.split('id="data">')[1].split("</script>")[0])
    return d["early"], d["word"], d["next"]


# A new one waits for its day. Printed by hand before then, it's an early copy.
when(1)
assert data()[:2] == (None, "Print now")
desk.tick()
assert have() == []
hand()
first = stories()
assert have() == [(iso(1), 1)] and early.load(one)["for"] == iso(D) and plan.load_seen(one) == {} and plan.load_printed(one) == [] and len(first) > 2
assert data()[:2] == ({"whose": f"{MIDNIGHT + timedelta(days=D):%A}’s", "kept": False}, "Print again")
when(2)
desk.tick(), hand()
assert have() == [(iso(2), 1)] and stories() == first, "printed again: still one copy, with nothing used up"
when(D - 1)
assert data()[0]["whose"] == "tomorrow’s"

# On the day the real one takes its place, with everything to choose from.
when(D, 6, 40)
desk.tick()
assert have() == [(iso(D), 1)] and early.load(one) == {} and stories() & first and set(plan.load_seen(one)) >= stories()
assert data()[:2] == (None, "Print again")
when(D, 15)
hand()
assert have() == [(iso(D), 1)] and early.load(one) == {}, "on its own day, it's the real one again"

# Another early one leaves last week's alone. Kept, it counts as printed; undone, it's as if it never was.
when(D + 2)
one.repeat_days, demo.AHEAD = 0, D + 2              # (the made-up headlines come round again)
assert data()[:2] == (None, "Print early")
before = plan.load_seen(one), plan.load_printed(one), stories()
hand()
assert have() == [(iso(D + 2), 2), (iso(D), 1)] and not stories() & before[2], "last week's stories aren't printed twice"
assert schedule.covers(one, clock[0]) == 2 and (plan.load_seen(one), plan.load_printed(one)) == before[:2]
early.keep(one, True)
assert set(plan.load_seen(one)) >= stories() and len(plan.load_printed(one)) > len(before[1]) and data()[0]["kept"] and data()[2] == f"{MIDNIGHT + timedelta(days=D + 14):%A %-d %B}"
early.keep(one, False)
assert (plan.load_seen(one), plan.load_printed(one)) == before[:2] and data()[2] == f"{MIDNIGHT + timedelta(days=D + 7):%A %-d %B}"
early.keep(one, True), hand()
assert have() == [(iso(D + 2), 2), (iso(D), 1)] and early.load(one)["kept"], "printed again, it stays kept"

# A new day for the paper: the kept one stands for whichever is next.
day = one.weekdays
schedule_was = schedule.times(one)
one.weekdays = [day_name(D + 5)]
schedule.new_times(one, schedule_was)
assert early.load(one)["for"] == iso(D + 5) and schedule.next_ready(one).date().isoformat() == iso(D + 12)
schedule_was = schedule.times(one)
one.weekdays = day
schedule.new_times(one, schedule_was)
desk.tick()

# Its day comes, and nothing prints, even after a restart.
when(D + 7, 6, 40)
desk.tick()
assert have()[0] == (iso(D + 2), 2) and not schedule.catch_up(one, clock[0])
when(D + 7, 12)
assert data()[:2] == (None, "Print again")
try:
    early.keep(one, False)
    raise AssertionError("too late to change")
except ValueError:
    pass
hand()
assert have() == [(iso(D + 7), 2), (iso(D), 1)] and early.load(one) == {}, "asked for on the day itself, it's printed again"

# The daily: before the morning print it's early, after it it's today's.
paper = lib.get("daily")
paper.ready_by, paper.every = "07:00", "day"
when(2, 5)
for p, _, _ in build.list_editions(paper):
    build._remove(paper, p)
hand(paper)
n = have(paper)[0][1]
assert data(paper)[0]["whose"] == "today’s" and data(paper)[1] == "Print again"
when(2, 6, 40)
server.run_build(paper)
assert have(paper) == [(iso(2), n)] and early.load(paper) == {}

# A shortlist: the early copy prints what's ticked, and the real one still can.
when(1)
listed = issue("Listed", every="week", weekdays=[day_name(D)], method="shortlist", shortlist_days=6)
assert shortlist.make(listed, clock[0]) and shortlist.ready(listed)
ticked = {i["link"] for i in shortlist.load(listed)["items"] if i["picked"]}
hand(listed)
assert stories(listed) == ticked and shortlist.ready(listed) and not shortlist.load(listed).get("printed")
early.keep(listed, True)
assert not shortlist.ready(listed) and not shortlist.due(listed)
early.keep(listed, False)
when(D, 6, 40)
server.run_build(listed)
assert have(listed) == [(iso(D), 1)] and stories(listed) == ticked and shortlist.load(listed)["printed"] == iso(D)

# Keeping one copy means one, besides an early one.
listed.keep_editions, listed.method = 1, "automatic"
when(D + 1)
hand(listed)
assert [n for _, n in have(listed)] in ([2, 1], [1]), have(listed)
print("early copies are replaced on the day, or kept in its place")
