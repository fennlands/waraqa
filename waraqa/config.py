"""Settings: reading config.toml, checking it, and writing it back from the settings page."""
import json
import os
import re
import tomllib
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from .languages import LANGUAGES

APP = Path(__file__).resolve().parent.parent


@dataclass
class Source:
    name: str
    url: str
    section: str
    lang: str = "auto"          # "ar", "en" or "auto"
    max: int = 2                # most full articles from this source per issue
    fulltext: str = "auto"      # "auto"; "feed": full articles only when the feed has them; "never": headlines only
    title_suffix: str = ""
    name_ar: str = ""           # its name on Arabic stories
    name_en: str = ""           # and on English ones
    max_age_hours: int = 0      # 0 = use the paper-wide setting
    skip: list = field(default_factory=list)     # skip links containing any of these
    include: list = field(default_factory=list)  # if set, only links containing one of these
    # Only for kind "readeck": which of your saved articles.
    labels: list = field(default_factory=list)     # with one of these labels; none = any
    unread: bool = True         # not finished or archived
    saved: str = "last"         # "last" (since the last issue), "days" (within saved_days) or "any"
    saved_days: int = 30
    leave_out: list = field(default_factory=list)  # kinds of story (sport, opinion, …) or words of your own
    introduce_as: str = ""      # the name this site is given instead of Waraqa's; "" = Waraqa's own
    only: str = ""              # if set, only stories with one of these words, separated by commas
    kind: str = "feed"          # "feed", or "page": read article links straight off a web page
    link_pattern: str = ""      # page sources: regex an article link must match
    featured_url: str = ""      # a page whose placement shows what the editors are promoting
    also_urls: list = field(default_factory=list)  # page sources: more pages read the same way
    ordered: bool = False       # the feed lists stories in the editors' order (not newest first)
    briefs: int = -1            # most In Brief headlines (-1 = paper's briefs_per_source, 0 = never)
    in_brief: bool = True       # older spelling: in_brief = false is the same as briefs = 0


@dataclass
class Section:
    name: str
    name_ar: str = ""           # its name over Arabic stories
    name_en: str = ""           # and over English ones
    max: int = 0                # most articles from this section per issue (0 = no limit)
    share: float = 0            # selection = "shares": this section's part of the reading time, in % (0 = automatic)
    sources: list = field(default_factory=list)


@dataclass
class Config:
    name: str = "The Daily"
    language: str = "en"            # the paper's main language: its name, contents page and In Brief
    second_language: str = ""       # "" = none
    headings: str = ""              # Contents and In Brief are in: "" = the main language, "ar" or "en", or "cover" = the cover story's
    alt_name: str = ""              # the cover's name when its story is in the second language ("" = always name)
    timezone: str = ""              # "" = the container's TZ, else UTC
    ready_by: str = "07:00"
    every: str = "day"              # "day", "week" (on weekdays), "month" (on month_day) or "days" (every_days apart)
    weekdays: list = field(default_factory=lambda: ["friday"])
    month_day: int = 1              # shorter months use their last day
    every_days: int = 3
    first_day: str = ""             # "days" counts from this one: "2026-12-28"
    paused: bool = False
    build_minutes_before: int = 20
    reading_minutes: int = 30
    max_article_minutes: int = 15   # longer pieces go to In Brief instead (0 = no limit)
    max_briefs: int = 8
    max_age_hours: int = 30
    min_article_words: int = 300    # shorter pieces go to In Brief
    candidates_per_source: int = 15 # how far down each feed to look before choosing
    briefs_per_source: int = 3      # most In Brief headlines from one source
    # Choosing stories: how much each signal counts (proportions). A signal with nothing
    # to say about a story steps aside and the others share its weight.
    weight_editors: float = 45      # how high the publication placed it (front page / feed order)
    weight_coverage: float = 40     # how many of your other sources and signal feeds carry it
    weight_fresh: float = 15        # how recent it is
    weight_topics: float = 40       # how much it's about one of your topics, when there are any
    weight_taste: float = 0         # how much it's like what you tick and save (shortlists only)
    topics: list = field(default_factory=list)      # "Design", or your own with its words: "Coffee: roast, espresso"
    method: str = "automatic"       # "automatic", "shortlist" (you can change its picks) or "everything" (newest first)
    shortlist_days: int = 7         # how many days before the issue the shortlist is ready
    article_limit: int = 30         # most articles, for "everything" and for labels (0 = no limit)
    # Sections of your own, or one for each label in Readeck ("readeck"), with what follows deciding which articles.
    sections_from: str = "own"
    readeck_unread: bool = True
    readeck_saved: str = "last"     # "last" (since the last issue), "days" (within readeck_days) or "any"
    readeck_days: int = 30
    readeck_first: str = "newest"   # or "oldest"; what doesn't fit waits for the next issue
    labels: list = field(default_factory=list)      # their order; new ones join by themselves
    labels_out: list = field(default_factory=list)  # removed
    selection: str = "classic"      # "classic" (rounds, source by source) or "shares" (each section gets part of the time)
    lead_lang: str = ""             # the cover prefers a story in this language ("" = the strongest story)
    screen: str = "1404x1872"       # your reader's screen in pixels: the cover and photos are made for it
    screen_name: str = ""           # which reader that is, for the pages
    repeat_days: int = 2            # leave out repeats of events printed in the last N days (0 = allow them)
    skip_printed: bool = True       # leave out articles your other issues have printed
    skip_titles: list = field(default_factory=lambda: [
        "live:", "– live", "- live", "live updates", "as it happened", "what we know", "quiz",
        "in pictures", "photos:", "video:", "watch:", "podcast", "crossword", "مباشر", "بالصور", "فيديو"])
    leave_out: list = field(default_factory=list)   # kinds of story (live, quizzes, …) or words of your own
    keep_editions: int = 7          # 0 = keep them all
    build_on_start: bool = True
    justify: bool = False
    port: int = 8423
    extra_output_dir: str = ""
    sections: list = field(default_factory=list)
    signals: list = field(default_factory=list)   # headline-only feeds used to judge coverage
    cover_date: str = "day"         # "day" (16 DECEMBER) or "month" (Jan 2027)
    problem: str = ""               # what's wrong with config.toml, when older settings are in use
    id: str = "paper"               # which issue this is: never changes, unlike its name
    folder: str = ""                # where its history is kept, inside the data folder ("" = the data folder itself)
    timezone_set: bool = True       # False when nobody has chosen a time zone yet
    data_dir: Path = Path("data")
    assets_dir: Path = APP / "assets"
    _headings = ""                  # while printing: the cover story's language, when headings follow it
    _days = 1                       # while printing: how many days the issue covers (not a setting)
    _ignore = None                  # while printing: the day being printed again
    _linked = {}                    # while printing: what the comparison feeds link to
    _elsewhere = {}                 # while printing: what your other issues have printed

    @property
    def sources(self):
        return [s for sec in self.sections for s in sec.sources]

    @property
    def headings_in(self) -> str:
        """The language of the contents page and In Brief."""
        if self.headings == "cover":
            return self._headings if self._headings in (self.language, self.second_language) and self._headings else self.language
        return self.headings if self.headings and self.headings == self.second_language else self.language

    @property
    def screen_size(self) -> tuple[int, int]:
        return parse_screen(self.screen) or (1404, 1872)

NAME_MOST = 24            # letters in a paper's name before it's too small on the cover (the pages stop there; files made earlier can have up to 60)


def parse_screen(text) -> tuple[int, int] | None:
    """"1404x1872" as (width, height), upright; None if it isn't a size a reader could have."""
    m = re.fullmatch(r"\s*(\d{3,4})\s*[x×*]\s*(\d{3,4})\s*", str(text), re.I)
    if not m:
        return None
    w, h = sorted((int(m[1]), int(m[2])))
    return (w, h) if 480 <= w <= 2600 and h <= 3600 and 1.15 <= h / w <= 2.4 else None


def path() -> Path:
    return Path(os.environ.get("WARAQA_CONFIG", "config.toml"))


def data_root() -> Path:
    return Path(os.environ.get("WARAQA_DATA", "data"))


def _known(cls, values: dict, leave=()) -> dict:
    """Only the settings this version knows, so an older or newer file still loads."""
    return {k: v for k, v in values.items() if k in cls.__dataclass_fields__ and k not in leave}


def settle_languages(paper: dict) -> dict:
    """Files from before the paper had language settings said it with two names. Read them the same way."""
    if "language" in paper:
        return paper
    from .extract import detect_lang
    main = detect_lang(paper.get("name", Config.name))
    other = "ar" if main == "en" else "en"
    alt = paper.get("alt_name", LANGUAGES["ar"].paper)
    two = alt.strip() or paper.get("lead_lang") == other
    return {**paper, "language": main, "second_language": other if two else "", "alt_name": alt}


def is_zone(name: str) -> bool:
    try:
        ZoneInfo(name)
        return bool(name)
    except Exception:
        return False


def _container_zone() -> tuple[str, bool]:
    """The container's TZ, when it's one we know; otherwise UTC, and the home page asks for one."""
    zone = os.environ.get("TZ", "")
    try:
        ZoneInfo(zone)
    except Exception:
        return "UTC", False
    return zone, True


def from_raw(raw: dict) -> Config:
    paper = settle_languages(raw.get("paper", {}))
    cfg = Config(**_known(Config, paper, ("sections", "signals", "data_dir", "assets_dir", "timezone_set", "problem", "id", "folder")))
    if not cfg.timezone:
        cfg.timezone, cfg.timezone_set = _container_zone()
    cfg.data_dir = data_root()
    for sec in raw.get("section", []):
        section = Section(name=sec["name"], name_ar=sec.get("name_ar", ""), name_en=sec.get("name_en", ""),
                          max=int(sec.get("max", 0)), share=float(sec.get("share", 0)))
        for src in sec.get("source", []):
            section.sources.append(Source(section=section.name, **{"url": "", **_known(Source, src, ("section",))}))
        cfg.sections.append(section)
    for sig in raw.get("signal", []):
        cfg.signals.append(Source(section="", **_known(Source, sig, ("section",))))
    return cfg


def load(file=None) -> Config:
    """The first issue's settings. library.load() has them all."""
    from . import library
    lib = library.load(file)
    if not lib.issues:
        raise ValueError("There are no papers yet.")
    return lib.issues[0]


def check(cfg: Config):
    """What an issue can't do without; raises ValueError."""
    if not cfg.sources and cfg.sections_from != "readeck":
        raise ValueError("it has no sources")
    for code in (cfg.language, cfg.second_language or "en"):
        if code not in LANGUAGES:
            raise ValueError(f"“{code}” isn't a language it knows")
    ZoneInfo(cfg.timezone)
    wrong = _schedule_problems({k: getattr(cfg, k) for k in ("every", "weekdays", "month_day", "every_days", "first_day")})
    if wrong:
        raise ValueError(wrong[0])


# ── checking what the settings page sends ───────────────────────────
LIMITS = {"reading_minutes": (5, 240), "max_article_minutes": (0, 240), "max_briefs": (0, 60),
          "briefs_per_source": (0, 30), "max_age_hours": (1, 720), "min_article_words": (0, 5000),
          "candidates_per_source": (1, 60), "repeat_days": (0, 7), "keep_editions": (0, 999),
          "build_minutes_before": (0, 180), "port": (1, 65535),
          "weight_editors": (0, 1000), "weight_coverage": (0, 1000), "weight_fresh": (0, 1000), "weight_topics": (0, 1000), "weight_taste": (0, 1000),
          "shortlist_days": (1, 60), "article_limit": (0, 500), "readeck_days": (1, 3650)}


DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def _schedule_problems(paper: dict) -> list[str]:
    out, every = [], paper.get("every", "day")
    if every not in ("day", "week", "month", "days"):
        out.append("The schedule can be day, week, month or days.")
    days = paper.get("weekdays", ["friday"])
    if every == "week" and (not days or any(d not in DAYS for d in days)):
        out.append("Choose at least one day of the week.")
    if not 1 <= paper.get("month_day", 1) <= 31:
        out.append("The day of the month should be between 1 and 31.")
    if not 2 <= paper.get("every_days", 3) <= 365:
        out.append("The days between issues should be between 2 and 365.")
    try:
        if paper.get("first_day"):
            date.fromisoformat(paper["first_day"])
    except ValueError:
        out.append("The first day should look like 2026-12-28.")
    return out


def _is_url(u) -> bool:
    if not isinstance(u, str):
        return False
    try:
        p = urlsplit(u)
        return p.scheme in ("http", "https") and bool(p.hostname)
    except ValueError:
        return False


def _type_problem(cls, values: dict, where: str) -> list[str]:
    """Settings whose type is wrong (text where a number belongs, and so on)."""
    out = []
    for k, v in _known(cls, values).items():
        want = cls.__dataclass_fields__[k].type
        ok = {int: isinstance(v, int) and not isinstance(v, bool),
              float: isinstance(v, (int, float)) and not isinstance(v, bool),
              bool: isinstance(v, bool), str: isinstance(v, str),
              list: isinstance(v, list) and all(isinstance(x, str) for x in v)}.get(want, True)
        if not ok:
            kind = {int: "a whole number", float: "a number", bool: "true or false", str: "text", list: "a list"}
            out.append(f"{where}: {k.replace('_', ' ')} should be {kind[want]}.")
    return out


def problems(raw) -> list[str]:
    """What's wrong with these settings, in plain words; empty when they're fine."""
    if not isinstance(raw, dict) or not isinstance(raw.get("paper", {}), dict):
        return ["The settings could not be read."]
    paper, out = raw.get("paper", {}), []
    out += _type_problem(Config, paper, "The paper")
    if out:
        return out
    if not str(paper.get("name", "The Daily")).strip():
        out.append("Give the paper a name.")
    if any(len(paper.get(k, "")) > 60 for k in ("name", "alt_name")):
        out.append("The paper's name is too long for the cover. Keep it under 60 characters.")
    main, second = paper.get("language", "en"), paper.get("second_language", "")
    if main not in LANGUAGES or (second and second not in LANGUAGES):
        out.append(f"The languages can be {' and '.join(x.label for x in LANGUAGES.values())} for now.")
    elif main == second:
        out.append("The main and second language are the same. Change one, or set the second to None.")
    if paper.get("headings", "") not in ("", "cover", *LANGUAGES):
        out.append("The headings can be in one of the paper's languages, or the cover story's.")
    if not re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", paper.get("ready_by", "07:00")):
        out.append("The time should look like 07:00.")
    out += _schedule_problems(paper)
    tz = paper.get("timezone", "")
    try:
        if tz:
            ZoneInfo(tz)
    except Exception:
        out.append(f"“{tz}” isn't a time zone. Use one like Europe/London.")
    if "screen" in paper and not parse_screen(paper["screen"]):
        out.append("The screen size should look like 1404x1872: 480 to 2600 pixels wide, up to 3600 high, and 1.15 to 2.4 times as high as it's wide.")
    for k, (lo, hi) in LIMITS.items():
        if k in paper and not lo <= paper[k] <= hi:
            out.append(f"{k.replace('_', ' ').capitalize()} should be between {lo} and {hi}.")
    if paper.get("selection", "classic") not in ("classic", "shares"):
        out.append("The way of choosing should be classic or shares.")
    weights = [paper.get(k, getattr(Config, k)) for k in ("weight_editors", "weight_coverage", "weight_fresh", "weight_taste")]
    if not any(weights):
        out.append("At least one of the ways of choosing stories has to count.")
    for k, may in (("method", ("automatic", "shortlist", "everything")), ("sections_from", ("own", "readeck")),
                   ("readeck_saved", ("last", "days", "any")), ("readeck_first", ("newest", "oldest"))):
        if paper.get(k, getattr(Config, k)) not in may:
            out.append(f"{k.replace('_', ' ').capitalize()} can be {', '.join(may)}.")

    sections, signals = raw.get("section", []), raw.get("signal", [])
    if not all(isinstance(x, list) and all(isinstance(i, dict) for i in x) for x in (sections, signals)):
        return out + ["The sections could not be read."]
    names, seen_sections, total = set(), set(), 0
    for sec in sections:
        label = sec.get("name", "")
        if not isinstance(label, str) or not label.strip():
            out.append("Every section needs a name.")
            label = "A section"
        elif label in seen_sections:
            out.append(f"There are two sections called “{label}”.")
        seen_sections.add(label)
        out += _type_problem(Section, {k: v for k, v in sec.items() if k != "source"}, label)
        if isinstance(sec.get("share", 0), (int, float)) and not 0 <= sec.get("share", 0) <= 100:
            out.append(f"{label}: its share should be between 0 and 100.")
        sources = sec.get("source", [])
        if not isinstance(sources, list) or not all(isinstance(s, dict) for s in sources):
            out.append(f"{label}: its sources could not be read.")
            continue
        for src in sources:
            total += 1
            out += _source_problems(src, label, names)
    names = set()                                  # one can share its name with a source: they're the same publication
    for sig in signals:
        out += _source_problems(sig, "Compared with", names)
    if not total and paper.get("sections_from") != "readeck":
        out.append("Add at least one source.")
    return out


def _source_problems(src: dict, where: str, names: set) -> list[str]:
    name = src.get("name", "")
    if not isinstance(name, str) or not name.strip():
        return [f"{where}: every source needs a name."]
    out = _type_problem(Source, src, name)
    if name in names:
        out.append(f"There are two sources called “{name}”. Each needs its own name.")
    names.add(name)
    if src.get("kind") == "readeck":
        if src.get("saved", "last") not in ("last", "days", "any"):
            out.append(f"{name}: saved can be last, days or any.")
    elif not _is_url(src.get("url")):
        out.append(f"{name}: the address should start with http:// or https://.")
    if out:
        return out
    if not re.fullmatch(r"[ -~]{0,300}", src.get("introduce_as", "")):
        out.append(f"{name}: the name it's introduced as can only have plain letters, numbers and signs.")
    if src.get("featured_url") and not _is_url(src["featured_url"]):
        out.append(f"{name}: the front page address should start with http:// or https://.")
    if not all(_is_url(u) for u in src.get("also_urls", [])):
        out.append(f"{name}: the extra pages should start with http:// or https://.")
    if not 0 <= src.get("max", 2) <= 50:
        out.append(f"{name}: articles per issue should be between 0 and 50.")
    if not 0 <= src.get("max_age_hours", 0) <= 2160:
        out.append(f"{name}: the oldest story should be between 0 and 2160 hours.")
    try:
        re.compile(src.get("link_pattern", ""))
    except re.error as exc:
        out.append(f"{name}: the link pattern isn't valid ({exc}).")
    return out


# ── writing config.toml ─────────────────────────────────────────────
def _value(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, str):                         # a JSON string is a valid TOML string,
        return json.dumps(v, ensure_ascii=False).replace("\x7f", "\\u007f")   # but for DEL
    if isinstance(v, list):
        return "[" + ", ".join(_value(x) for x in v) + "]"
    raise ValueError(f"can't save {v!r}")


def _table(head: str, values: dict, indent: str = "") -> list[str]:
    return [indent + head] + [f"{indent}{k} = {_value(v)}" for k, v in values.items()
                              if re.fullmatch(r"[A-Za-z0-9_-]+", k) and v is not None]


def dump(raw: dict) -> str:
    lines = ["# Written by the settings page. You can also edit it by hand;",
             "# config.example.toml explains every setting.", ""]
    lines += _table("[paper]", raw.get("paper", {})) + [""]
    for sec in raw.get("section", []):
        lines += _table("[[section]]", {k: v for k, v in sec.items() if k != "source"}) + [""]
        for src in sec.get("source", []):
            lines += _table("[[section.source]]", src, "  ") + [""]
    for sig in raw.get("signal", []):
        lines += _table("[[signal]]", sig) + [""]
    return "\n".join(lines)


def save(text: str, file=None) -> Config:
    """Check a settings file, then put it in place (the one before is kept as config.toml.bak).
    Raises ValueError, with every problem on its own line, and changes nothing if it's wrong."""
    file = Path(file or path())
    try:
        raw = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"The file isn't valid: {exc}") from None
    wrong = problems(raw)
    if wrong:
        raise ValueError("\n".join(wrong))
    cfg = from_raw(raw)
    if file.exists():
        file.with_name(file.name + ".bak").write_bytes(file.read_bytes())
    tmp = file.with_name(file.name + ".new")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(file)
    return cfg
