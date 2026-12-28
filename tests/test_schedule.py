"""The paper prints at the time chosen, replacing earlier prints that day, and shows times in the
paper's own time zone. Run: python tests/test_schedule.py /tmp/schedule"""
import os
import shutil
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, os.getcwd())
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/schedule")
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
os.environ.update(WARAQA_CONFIG=str(OUT / "config.toml"), WARAQA_DATA=str(OUT / "data"))
shutil.copy("config.example.toml", OUT / "config.toml")
from waraqa import build, config, schedule

cfg = config.load()
cfg.timezone, cfg.timezone_set, cfg.ready_by, cfg.build_minutes_before = "Africa/Nairobi", True, "07:00", 20
at = lambda h, m: datetime(2026, 12, 26, h, m, tzinfo=timezone(timedelta(hours=3)))
ready = lambda now: f"{schedule.next_ready(cfg, now):%d %H:%M}"


def choose(ready_by, now):
    before = schedule.times(cfg)
    cfg.ready_by = ready_by
    schedule.new_times(cfg, before, now)
    return bool(schedule._late.get(cfg.id))


# A time less than 20 minutes away is today's paper, not tomorrow's.
assert choose("04:06", at(4, 4)) and ready(at(4, 4)) == "26 04:06"
assert not choose("05:00", at(4, 4)) and ready(at(4, 4)) == "26 05:00", "time enough: the usual schedule"
assert not choose("04:00", at(4, 4)) and ready(at(4, 4)) == "27 04:00", "already past: tomorrow"
assert not choose("00:10", at(4, 4)) and ready(at(4, 4)) == "27 00:10", "the day it's ready, not the day it prints"

# A morning print missed while the computer was off is made up for, even after an earlier test print.
cfg.ready_by = "07:00"
f = build.editions_dir(cfg) / "the-daily-2026-12-26-no1.epub"
f.parent.mkdir(parents=True)
f.write_bytes(b"x")
printed = lambda when: os.utime(f, (when.timestamp(),) * 2)
printed(at(4, 2))
assert schedule.catch_up(cfg, at(9, 0)), "the test print isn't the morning's paper"
assert not schedule.catch_up(cfg, at(5, 0)), "before the morning print: wait for it"
printed(at(6, 41))
assert not schedule.catch_up(cfg, at(9, 0)), "the morning's paper is there"

# The running schedule: it prints once, straight away, when a time just ahead is chosen, and once
# when a time comes round, though there's an issue from today already.
runs = []


def fake(c):
    runs.append(c.ready_by)
    f.touch()
    return True


def until(n):
    end = time.time() + 10
    while len(runs) < n:
        assert time.time() < end, runs
        time.sleep(0.05)
    time.sleep(1.2)
    assert len(runs) == n, runs


schedule._late.clear()
desk = schedule.Scheduler(lambda: [cfg], fake)
cfg.timezone = "UTC"
now = datetime.now(timezone.utc)
cfg.ready_by = f"{now + timedelta(hours=3):%H:%M}"
f.touch()
threading.Thread(target=desk.run, daemon=True).start()
time.sleep(0.5)
assert not runs
before, cfg.ready_by = schedule.times(cfg), f"{datetime.now(timezone.utc) + timedelta(minutes=5):%H:%M}"
schedule.new_times(cfg, before)
desk.changed.set()
until(1)
actual, moment = schedule.next_run, datetime.now(timezone.utc) + timedelta(seconds=2)
schedule.next_run = lambda c, n=None: moment if datetime.now(timezone.utc) < moment else moment + timedelta(days=1)
desk.changed.set()
until(2)
print("schedule: all checks passed")
