"""What "Add a paper" can start from: a schedule, a length, and sections to fill."""
import copy
import tomllib

from .config import APP


def free(name: str, taken) -> str:
    """This name, or with the first number that makes it a new one."""
    n, found = 2, name
    while found.lower() in {x.lower() for x in taken}:
        found, n = f"{name} {n}", n + 1
    return found


SECTIONS = {"World": "العالم", "Culture": "الثقافة", "Science": "العلوم"}


def all() -> list:
    """[{"id", "label", "names": {language: name}, "raw": the issue's settings}]"""
    start = tomllib.loads((APP / "config.example.toml").read_text(encoding="utf-8"))
    daily = {k: v for k, v in start["paper"].items() if k not in ("timezone", "port", "extra_output_dir", "build_on_start", "build_minutes_before",
                                                                 "name", "alt_name", "skip_titles")}
    daily |= {"skip_titles": [], "leave_out": ["live", "quizzes", "podcasts", "video"], "every": "day"}
    signals = start["signal"]
    # Broad and empty: which sources it prints is for whoever makes it. (The page can fill them with examples.)
    sections = [{"name": en, "name_ar": ar, "source": []} for en, ar in SECTIONS.items()]
    longer = {**daily, "reading_minutes": 60, "max_article_minutes": 30, "candidates_per_source": 30}
    out = [
        {"id": "daily", "label": "Daily", "names": {"en": "The Daily", "ar": "الصحيفة"},
         "raw": {"paper": daily, "section": sections, "signal": signals}},
        {"id": "weekly", "label": "Weekly", "names": {"en": "The Weekly", "ar": "الأسبوعية"},
         "raw": {"paper": {**longer, "every": "week", "weekdays": ["friday"]}, "signal": signals, "section": sections}},
        {"id": "monthly", "label": "Monthly", "names": {"en": "The Monthly", "ar": "الشهرية"},
         "raw": {"paper": {**longer, "every": "month", "month_day": 1, "reading_minutes": 120, "max_article_minutes": 0, "min_article_words": 1380,
                           "method": "shortlist", "shortlist_days": 7, "weight_taste": 30, "weight_coverage": 20},
                 "signal": signals, "section": sections}},
        {"id": "saved", "label": "Saved", "names": {"en": "Saved", "ar": "المحفوظات"},
         "raw": {"paper": {**longer, "every": "days", "every_days": 3, "sections_from": "readeck"}, "signal": [], "section": []}},
        {"id": "blank", "label": "Blank", "names": {"en": "New paper", "ar": "صحيفة جديدة"},
         "raw": {"paper": {**longer, "every": "week", "weekdays": ["friday"]}, "signal": signals, "section": []}},
    ]
    return copy.deepcopy(out)
