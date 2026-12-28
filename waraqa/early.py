"""An issue printed by hand before its day is an early copy of the next one. On the day, the real one replaces it,
under the same number and with the same stories to choose from. If you keep it, it is that issue, and nothing
prints on the day."""
import json
from datetime import date

from . import build, plan, schedule


def _path(cfg):
    return cfg.data_dir / "early.json"


def load(cfg) -> dict:
    """{"file", "day" it was printed, "for" which day's issue, "kept", "stories", "seen"}; {} when there's none."""
    try:
        data = json.loads(_path(cfg).read_text(encoding="utf-8"))
        date.fromisoformat(data["for"])
        return data if (build.editions_dir(cfg) / data["file"]).is_file() else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def day_for(cfg, now=None) -> str:
    """The issue that a copy printed now would be early for; "" on an issue's own day, once it's due."""
    last = schedule.last_run(cfg, now)
    if last and (last + schedule._early(cfg)).date() >= schedule._local(cfg, now).date():
        return ""
    return f"{schedule.next_run(cfg, now) + schedule._early(cfg):%Y-%m-%d}"


def save(cfg, path, day: str, for_day: str, articles, briefs, kept=False):
    rows = [{"title": s.title, "lang": s.lang, "link": s.link} for s in articles]
    plan._keep(_path(cfg), {"file": path.name, "day": day, "for": for_day, "kept": kept, "stories": rows, "seen": [s.link for s in briefs]})
    if kept:
        _remember(cfg, load(cfg), True)


def forget(cfg):
    _path(cfg).unlink(missing_ok=True)


def open_file(cfg) -> str:
    """The name of the copy that the real issue will replace, if there is one."""
    copy = load(cfg)
    return copy["file"] if copy and not copy["kept"] else ""


def keeps(cfg, day) -> bool:
    """Is the issue of this day already there, printed early and kept?"""
    copy = load(cfg)
    return bool(copy and copy["kept"] and f"{day:%Y-%m-%d}" <= copy["for"])


def waiting(cfg, now=None) -> dict:
    """The early copy, while what becomes of it can still change; {} otherwise."""
    copy = load(cfg)
    if not copy:
        return {}
    coming = schedule.next_run(cfg, now) + schedule._early(cfg)
    if copy["kept"]:
        return copy if copy["for"] >= f"{coming:%Y-%m-%d}" else {}
    return {**copy, "for": f"{schedule.next_ready(cfg, now):%Y-%m-%d}"}


def keep(cfg, on: bool):
    copy = waiting(cfg)
    if not copy:
        raise ValueError("The issue it was early for has been printed.")
    if copy["kept"] != on:
        plan._keep(_path(cfg), {**copy, "kept": on})
        _remember(cfg, copy, on)


def moved(cfg, soon=None, now=None):
    """The schedule changed: a copy you kept stands for whichever issue is next now."""
    copy = load(cfg)
    if copy and copy["kept"] and copy["for"] >= f"{schedule._local(cfg, now):%Y-%m-%d}":
        plan._keep(_path(cfg), {**copy, "for": f"{soon or schedule.next_run(cfg, now) + schedule._early(cfg):%Y-%m-%d}"})


def _remember(cfg, copy: dict, on: bool):
    """Its stories were printed, or weren't."""
    links = {r["link"] for r in copy["stories"]}
    seen, rows = plan.load_seen(cfg), plan.load_printed(cfg)
    rows = [r for r in rows if not (r["day"] == copy["day"] and r.get("link") in links)]
    for link in [*links, *copy["seen"]]:
        if on:
            seen[link] = copy["day"]
        elif seen.get(link) == copy["day"]:
            del seen[link]
    if on:
        rows += [{"day": copy["day"], **r} for r in copy["stories"]]
    plan._keep(plan._seen_path(cfg), seen)
    plan._keep(plan._printed_path(cfg), rows)
