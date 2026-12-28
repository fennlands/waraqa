"""When each issue prints: every day, on chosen weekdays, on a day of the month, or every few days."""
import threading
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from . import build
from .config import DAYS
from .plan import _log

RETRIES = (10, 20, 40)          # minutes to wait when a print fails (the internet is down, say)
again = {}                      # issue id -> when a print that didn't work is tried again
_late = {}                      # issue id -> times chosen too late for the usual head start


def _month_day(cfg, day: date) -> int:
    """The day this month's issue is for: the 31st is the 30th or the 28th in shorter months."""
    last = (day.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    return min(cfg.month_day, last.day)


def is_for(cfg, day: date) -> bool:
    """Is there an issue on this day?"""
    if cfg.every == "week":
        return DAYS[day.weekday()] in cfg.weekdays
    if cfg.every == "month":
        return day.day == _month_day(cfg, day)
    if cfg.every == "days":
        start = date.fromisoformat(cfg.first_day) if cfg.first_day else date(2026, 1, 1)
        return day >= start and (day - start).days % cfg.every_days == 0
    return True


def gap(cfg) -> int:
    """The most days between two issues."""
    if cfg.every == "week":
        on = sorted(DAYS.index(d) for d in cfg.weekdays)
        return max((b - a) % 7 or 7 for a, b in zip(on, on[1:] + on[:1]))
    return {"month": 31, "days": cfg.every_days}.get(cfg.every, 1)


def covers(cfg, now=None, ignore_day=None) -> int:
    """How many days this issue looks back on: since the last one, or a whole week or month for the first.
    After a long pause it doesn't go back for ever."""
    from . import early
    today, spare = _local(cfg, now).date(), early.open_file(cfg)
    days = [date.fromisoformat(d) for p, d, _ in build.list_editions(cfg) if d != ignore_day and p.name != spare]
    return max(1, min((today - max(days)).days, 2 * gap(cfg))) if days else gap(cfg)


def _nth(n: int) -> str:
    return f"{n}" + ("th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th"))


def often(cfg) -> str:
    """"Every day at 07:00", "Fridays at 07:00", "The 1st at 07:00", for the pages."""
    if cfg.every == "week":
        days = [d.capitalize() for d in DAYS if d in cfg.weekdays]
        when = "Every day" if len(days) == 7 else f"{days[0]}s" if len(days) == 1 else ", ".join(d[:3] for d in days)
    else:
        when = {"month": f"The {_nth(cfg.month_day)}", "days": f"Every {cfg.every_days} days"}.get(cfg.every, "Every day")
    return f"{when} at {cfg.ready_by}"


def _early(cfg) -> timedelta:
    return timedelta(minutes=cfg.build_minutes_before)


def _ready_at(cfg, day: date) -> datetime:
    h, m = map(int, cfg.ready_by.split(":"))
    return datetime(day.year, day.month, day.day, h, m, tzinfo=ZoneInfo(cfg.timezone))


def _local(cfg, now) -> datetime:
    return (now or datetime.now(timezone.utc)).astimezone(ZoneInfo(cfg.timezone))


def next_run(cfg, now=None) -> datetime:
    """When it next starts printing. (An issue due just after midnight prints the evening before.)"""
    now = _local(cfg, now)
    for n in range(0, 800):
        day = now.date() + timedelta(days=n)
        if is_for(cfg, day) and _ready_at(cfg, day) - _early(cfg) > now:
            return _ready_at(cfg, day) - _early(cfg)
    raise ValueError(f"{cfg.name} has no day to print on")


def last_run(cfg, now=None) -> datetime | None:
    """When it last should have started printing; None if it has never been due."""
    now = _local(cfg, now)
    for n in range(-1, 800):
        day = now.date() - timedelta(days=n)
        if is_for(cfg, day) and _ready_at(cfg, day) - _early(cfg) <= now:
            return _ready_at(cfg, day) - _early(cfg)
    return None


def times(cfg) -> tuple:
    """Everything that decides when it prints."""
    return (cfg.ready_by, cfg.timezone, cfg.build_minutes_before, cfg.every, tuple(cfg.weekdays),
            cfg.month_day, cfg.every_days, cfg.first_day)


def new_times(cfg, before: tuple, now=None):
    """After saving settings. An issue due so soon that its print should have begun already is
    printed at once, rather than left until the next one."""
    if times(cfg) != before:
        now = now or datetime.now(timezone.utc)
        last = last_run(cfg, now)
        _late[cfg.id] = times(cfg) if last and last + _early(cfg) > now else None
        from . import early
        early.moved(cfg, _late[cfg.id] and last + _early(cfg), now)
        if last and early.keeps(cfg, last + _early(cfg)):
            _late[cfg.id] = None


def coming(cfg, now=None) -> datetime:
    """When the next issue will be ready, past the one that was printed early and kept."""
    from . import early
    when = next_run(cfg, now) + _early(cfg)
    while early.keeps(cfg, when):
        when = next_run(cfg, when - _early(cfg)) + _early(cfg)
    return when


def next_ready(cfg, now=None) -> datetime:
    """The same, for the pages: with an issue that was made due only just now."""
    if _late.get(cfg.id) == times(cfg):
        return last_run(cfg, now) + _early(cfg)
    return coming(cfg, now)


def _since(cfg, now) -> datetime:
    """When a paper that has never printed was first seen. Kept, so that a print missed while the computer was off
    is made up for, and the days before it was added aren't."""
    file = cfg.data_dir / "since"
    try:
        return datetime.fromisoformat(file.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(now.isoformat(), encoding="utf-8")
        return now


def catch_up(cfg, now=None) -> bool:
    """Print now, when it's first seen or at start-up? Only when its last print was missed. A new paper waits for
    its day, unless that's a few minutes away, too close to begin in time.
    A copy from before that print (a test, say) doesn't count: the real one replaces it.
    A restart earlier on the day of a print waits for that one."""
    now = now or datetime.now(timezone.utc)
    from . import early
    last = last_run(cfg, now)
    if not build.list_editions(cfg):
        since = _since(cfg, now)
        if not last or last + _early(cfg) <= since:
            return False
        if last + _early(cfg) > now:
            return True
    return bool(cfg.build_on_start and last and not early.keeps(cfg, last + _early(cfg)) and not build.printed_since(cfg, last)
                and next_run(cfg, now).date() != _local(cfg, now).date())


class Scheduler:
    """Prints every issue when its time comes, one after another. issues(): the ones there are now;
    make(cfg): prints one, and says whether it worked."""

    def __init__(self, issues, make, shortlist=None):
        self.issues, self.make, self.shortlist = issues, make, shortlist
        self.changed = threading.Event()        # new settings: look again at once
        self.now = lambda: datetime.now(timezone.utc)
        self._state = {}                        # issue id -> what it's waiting for

    def _print(self, cfg, s):
        s.setdefault("began", self.now())
        if self.make(cfg):
            s.pop("began", None), s.pop("again", None), s.pop("tries", None)
            return
        n = s.get("tries", 0)
        if n < len(RETRIES):
            s["tries"], s["again"] = n + 1, self.now() + timedelta(minutes=RETRIES[n])
            _log(f"{cfg.name}: trying again in {RETRIES[n]} minutes")
        else:
            s.pop("began", None), s.pop("again", None), s.pop("tries", None)

    def tick(self) -> float:
        """Print what's due. Returns how many seconds until something else might be."""
        issues = list(self.issues())
        for gone in set(self._state) - {c.id for c in issues}:
            del self._state[gone]
            _late.pop(gone, None)
        wait = 20.0
        from . import shortlist
        for cfg in issues:
            s = self._state.get(cfg.id)
            if cfg.paused:
                self._state[cfg.id] = {"paused": True}
                continue
            if s is None or s.get("paused"):    # new here, or just resumed: that waits for its next day
                fresh = s is None and catch_up(cfg, self.now())
                if s and not build.list_editions(cfg):      # what it would have printed while paused wasn't missed
                    (cfg.data_dir / "since").unlink(missing_ok=True)
                    _since(cfg, self.now())
                s = self._state[cfg.id] = {}
                if fresh:
                    self._print(cfg, s)
            late, due, retry = _late.get(cfg.id) == times(cfg), s.get("due"), s.get("again")
            if late or (due and self.now() >= due[0] and due[1] == times(cfg)):
                _late[cfg.id] = None
                s.pop("tries", None), s.pop("again", None), s.pop("began", None)
                from . import early
                if not late and early.keeps(cfg, due[0] + _early(cfg)):
                    _log(f"{cfg.name}: this one was printed early, and kept")
                else:
                    self._print(cfg, s)
            elif retry and self.now() >= retry:
                if build.printed_since(cfg, s["began"]):        # by hand, meanwhile
                    s.pop("again"), s.pop("tries"), s.pop("began")
                else:
                    self._print(cfg, s)
            if self.shortlist and self.now() >= s.get("list", self.now()) and shortlist.due(cfg, self.now()):
                s["list"] = self.now() + timedelta(hours=1)      # if it can't be made now, not every minute
                self.shortlist(cfg)
            when = next_run(cfg, self.now())
            if due is None or due[0] != when:
                _log(f"{cfg.name}: next issue at {when:%Y-%m-%d %H:%M %Z}")
            again[cfg.id] = s.get("again")
            s["due"] = (when, times(cfg))        # new times count at once
            wait = min([wait] + [(t - self.now()).total_seconds() for t in (when, s.get("again")) if t])
        return max(0.5, wait)

    def run(self):
        while True:
            self.changed.clear()
            try:
                wait = self.tick()
            except Exception as exc:             # whatever happens to one issue, the others still print
                _log(f"the schedule stumbled: {exc!r}")
                wait = 20
            self.changed.wait(wait)
