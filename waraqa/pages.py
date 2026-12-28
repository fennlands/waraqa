"""The web pages."""
import json
import os
import re
from datetime import date, datetime
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

from . import __version__, build, config, early, extract, languages, leave_out, library, login, logo, plan, readeck, schedule, shortlist as shortlists, suggestions, templates, topics, update

MOUNTS = "/proc/self/mountinfo"
LIBRARY = "/library"              # where docker-compose.yml connects a library app's folder
HERE = Path(__file__).parent

STYLE = """
@font-face{font-family:Crimson;src:url(/fonts/CrimsonText-Regular.ttf)}
@font-face{font-family:Crimson;font-style:italic;src:url(/fonts/CrimsonText-Italic.ttf)}
@font-face{font-family:Crimson;font-weight:600 800;src:url(/fonts/CrimsonText-SemiBold.ttf)}
@font-face{font-family:Cardo;font-weight:700;src:url(/fonts/Cardo-Bold.ttf)}
@font-face{font-family:Amiri;src:url(/fonts/Amiri-Regular.ttf)}
:root{--ink:#111;--soft:#5c5c58;--line:#c9c8c2;--paper:#fff;--tint:#f4f3ef;--bad:#9c1c1c}
*{box-sizing:border-box}
body{font:18px/1.45 Crimson,Amiri,Georgia,serif;color:var(--ink);background:var(--paper);
max-width:40em;margin:0 auto;padding:1.2em 1em 4em}
body.wide{max-width:46em}
h1{font:700 2.5em/1.1 Cardo,Georgia,serif;margin:.1em 0 .35em;padding-bottom:.2em;border-bottom:1px solid var(--ink)}
h2{font-size:1.25em;line-height:1.2;margin:2em 0 .5em;padding-top:.5em;border-top:1px solid var(--ink)}
a{color:inherit;text-underline-offset:.15em}
button,.button{font:inherit;font-size:1em;color:var(--ink);background:var(--paper);border:1px solid var(--ink);
border-radius:3px;padding:.4em .9em;min-height:2.6em;cursor:pointer;display:inline-block;text-decoration:none}
button:hover{background:var(--tint)}
button.main{background:var(--ink);color:var(--paper)}
button:disabled{opacity:.45;cursor:default}
:focus-visible{outline:3px solid #6a8caf;outline-offset:2px}
form{display:inline}
.meta,.crumb{color:var(--soft);font-size:.92em}
.note{background:var(--tint);border-left:4px solid var(--ink);padding:.7em 1em;margin:1em 0}
.note p{margin:.3em 0}
code{font:.82em ui-monospace,Menlo,Consolas,monospace;background:var(--tint);padding:.15em .35em;overflow-wrap:anywhere}
"""


def page(cfg, title: str, body: str, wide=False) -> str:
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">{ICON}'
            f'<title>{escape(title)}</title><style>{STYLE}{EXTRA}</style></head>'
            f'<body{" class=wide" if wide else ""}>{body}</body></html>')


ICON = logo.tab()
EXTRA = """
textarea.file{width:100%;height:65vh;font:13px/1.5 ui-monospace,Menlo,Consolas,monospace;padding:.7em;
border:1px solid var(--ink);border-radius:3px}
"""


def _nice(day: str) -> str:
    return f"{datetime.strptime(day, '%Y-%m-%d'):%A %-d %B}"


# The page left open: it reloads by itself when a print starts or ends.
WATCH = """<script>(()=>{const now=document.querySelector("[data-now]").dataset.now;const look=async()=>{if(document.hidden)return;
try{const r=await fetch("/",{cache:"no-store"});if(!r.ok)return;const d=new DOMParser().parseFromString(await r.text(),"text/html").querySelector("[data-now]");
if(d&&d.dataset.now!==now)location.reload()}catch(e){}};
setInterval(look,%d);document.addEventListener("visibilitychange",look)})()</script>"""
# Past issues: one paper's, or everything's; and the rest of a long list.
TABS = """<script>(()=>{const rows=[...document.querySelectorAll("[data-paper]")],tabs=[...document.querySelectorAll("[data-tab]")],more=document.getElementById("more");
let show="",every=false;const draw=()=>{const mine=rows.filter(r=>!show||r.dataset.paper===show);rows.forEach(r=>{r.hidden=true});
mine.forEach((r,i)=>{r.hidden=!every&&i>=10});more.hidden=every||mine.length<=10;more.textContent="Show all "+mine.length;
tabs.forEach(t=>t.setAttribute("aria-pressed",String(t.dataset.tab===show)))};
tabs.forEach(t=>t.onclick=()=>{show=t.dataset.tab;every=false;draw()});more.onclick=()=>{every=true;draw()};draw()})()</script>"""


def _now(lib, status: dict, rows: list) -> str:
    """Changes whenever a print starts or ends."""
    newest = " ".join(f"{p.name} {p.stat().st_mtime_ns}" for _, _, p, _, _ in rows[:1])
    return f"{status['running']} {status['issue']} {status.get('at') or status['last']} {newest} {len(lib.issues)}"


def file_url(path: Path, name: str = "") -> str:
    """Where a copy (or its cover) is downloaded. Two issues' files can have the same name, so theirs say whose they are."""
    name, home = name or path.name, path.parent.parent
    return f"/editions/{home.name}/{name}" if home.parent.name == "issues" else f"/editions/{name}"


def said(cfg, status: dict) -> tuple[str, bool]:
    """What became of its last print, and whether that's a problem."""
    from .server import NOTHING
    text = status.get("said", {}).get(cfg.id, "")
    then = schedule.again.get(cfg.id)
    if text and then:
        text += f" Trying again at {then.astimezone(ZoneInfo(cfg.timezone)):%H:%M}."
    return text, not text.startswith(NOTHING)


PLUS = ('<svg width="44" height="44" viewBox="0 0 44 44" aria-hidden="true" style="flex: none"><path d="M22 4v36M4 22h36" fill="none" stroke="currentColor" stroke-width="2"/></svg>')
ADD = f'<a class="add" aria-label="Add a paper" href="/add">{PLUS}</a>'


def _name_size(cfg) -> float:
    return min(16.4, 158 / max(1, len(cfg.name)))


def _blank(cfg, day, n: int) -> str:
    """A cover still to come."""
    size = _name_size(cfg)
    return (f'<div class="blank"><div class="date"><span><b>{day.day}</b> {day:%B}</span><span>ISSUE {n}</span></div>'
            f'<div dir="auto" class="name" style="font-size: {size:.1f}cqw">{escape(cfg.name)}</div></div>')


def home(lib, status: dict, host: str, rows=()) -> str:
    """rows: every issue there is, newest first: [(paper's id, its name, path, day, number)]."""
    out = [f'<header><h1>{logo.name(45)}</h1><a href="/settings">Settings</a></header>']
    line = ""
    wrong = lib.look() or lib.problem
    if wrong:
        out.append(f'<div class="note"><p><b>Your settings file needs a look.</b> {escape(wrong)}</p>'
                   '<p>Waraqa is using the settings from before for now. <a href="/settings/file">Fix the file</a></p></div>')
    busy = lib.get(status["issue"]) if status["running"] else None
    if status["running"]:
        line = (f'<p role="status" class="soft">{escape(status.get("doing") or f"Printing {busy.name if busy else 'an issue'}")}. This takes a minute or two.</p>')
    out.append(f'<div class="top"><h2 class="big">Papers</h2>{line}</div>')
    if any(not c.timezone_set for c in lib.issues):
        out.append('<p class="soft">Times are in UTC until you <a href="/settings">choose your time zone</a>.</p>')
    cards, newest = [], set()
    for c in sorted(lib.issues, key=lambda c: c.paused):       # your own order, with paused ones at the end
        here = f"/issue/{c.id}"
        have = build.list_editions(c)
        when = schedule.next_ready(c)
        if have:
            path, day, n = have[0]
            newest.add(path)
            cover = f'<a class="cover" href="{here}" aria-label="Open {escape(c.name)}"><img src="{file_url(path, path.stem + ".jpg")}?{path.stat().st_mtime_ns}" alt=""></a>'
        else:
            cover = f'<a class="cover" href="{here}" aria-label="Open {escape(c.name)}">{_blank(c, when, 1)}</a>'
        failed, bad = said(c, status)
        cards.append(f'<section class="issue">{cover}<div><h3 dir="auto"><a href="{here}">{escape(c.name)}</a></h3>'
                     f'<p class="soft">{"Paused" if c.paused else f"Next: {when:%a %-d %b} at {c.ready_by}"}</p><div class="does">'
                     + (f'<a href="{file_url(have[0][0])}">Download</a>' if have else "") + f'<a href="{here}/edit">Edit</a>'
                     + (f'<a href="{here}/shortlist"><b>Shortlist</b></a>' if shortlists.ready(c) and not c.paused else "") + '</div>'
                     + (f'<p class="{"bad" if bad else "soft"}">{escape(failed)}</p>' if failed and busy is not c else "") + '</div></section>')
    if cards:
        out.append(f'<main class="shelf">{"".join(cards)}{ADD}</main>')
    else:
        out.append(f'<main class="shelf first"><section class="issue">{ADD}<div><h3><a href="/add">Add your first paper</a></h3>'
                   '<p class="soft">Start with a daily, weekly or monthly.</p></div></section></main>')
    past = [r for r in rows if r[2] not in newest]
    if past:
        papers = list(dict.fromkeys((r[0], r[1]) for r in past))
        tabs = "".join(f'<button type="button" data-tab="{escape(i)}" aria-pressed="false" dir="auto">{escape(n)}</button>' for i, n in [("", "All"), *papers]) if len(papers) > 1 else ""
        items = "".join(f'<li data-paper="{escape(i)}"><a href="{f"/issue/{i}/{d}" if lib.get(i) else file_url(p)}">{_nice(d)}</a>'
                        f'<span class="soft"><bdi>{escape(name)}</bdi> · Issue {n}</span></li>' for i, name, p, d, n in past)
        out.append(f'<h2>Past issues</h2>{f"""<div role="group" aria-label="Show" class="tabs">{tabs}</div>""" if tabs else ""}'
                   f'<ul class="past">{items}</ul><button type="button" id="more" hidden></button>{TABS}')
    if lib.issues:
        out.append('<h2>OPDS catalog</h2><p>To download your papers on your reader, add this address to its catalogs.</p>'
                   f'<code>http://{escape(host)}/opds</code>'
                   '<p class="soft">In KOReader, open the search menu, then OPDS catalog, and add it there.'
                   + (" It also needs your username and password." if login.user() else " It also needs your password, with any username." if login.on() else "") + '</p>')
    out.append(f'<i hidden data-now="{escape(_now(lib, status, rows))}"></i>' + WATCH % (4000 if status["running"] else 15000))
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">{ICON}'
            f'<title>Waraqa</title><style>{(HERE / "home.css").read_text(encoding="utf-8")}</style></head><body>{"".join(out)}</body></html>')


def _json(value) -> str:
    """JSON that is safe inside a <script> element."""
    return (json.dumps(value, ensure_ascii=False, default=str).replace("<", "\\u003c")
            .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))


def app_page(name: str, title: str, data: dict) -> str:
    """A page drawn in the browser: its template, its look, and what it needs to know."""
    part = lambda file: (HERE / file).read_text(encoding="utf-8")
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">{ICON}'
            f'<title>{escape(title)}</title><style>{part("app.css")}</style></head><body>{part(name + ".html")}'
            f'<script type="application/json" id="data">{_json(data)}</script><script>{part("app.js")}</script><script>{part(name + ".js")}</script></body></html>')


def edit(lib, cfg=None, copying=False, back="/", defaults=None) -> str:
    """Add an issue (cfg: None, or one to start as a copy of), or change one."""
    zone = cfg or (lib.issues[0] if lib.issues else config.Config(timezone=config.from_raw({"paper": {"language": "en", **lib.shared}}).timezone))
    now = datetime.now(ZoneInfo(zone.timezone))
    raw = None
    if cfg:
        raw = lib.paper(cfg.id)
        raw["paper"] = config.settle_languages({k: v for k, v in raw["paper"].items() if k not in ("id", "folder", "paused")})
    have = build.list_editions(cfg) if cfg and not copying else []
    starts = [] if cfg else [t for t in templates.all() if t["id"] != "saved" or readeck.connected()]
    taken = {c.name for c in lib.issues}
    if copying:
        raw["paper"]["name"] = templates.free(cfg.name, taken)
    for t in starts:
        t["names"] = {k: templates.free(v, taken) for k, v in t["names"].items()}
        if lib.issues:
            mine = lib.issues[0]
            t["raw"]["paper"] |= {"screen": mine.screen, "screen_name": mine.screen_name, "justify": mine.justify}
    try:
        refused = json.loads((cfg.data_dir / "refused.json").read_text(encoding="utf-8")) if cfg else {}
    except (OSError, ValueError):
        refused = {}
    data = {"raw": raw, "nameMost": config.NAME_MOST, "refused": refused, "copying": copying, "back": back, "save": f"/issue/{cfg.id}/edit" if cfg and not copying else "/add", "defaults": defaults,
            "templates": None if cfg else starts, "today": f"{now:%Y-%m-%d}", "now": f"{now:%H:%M}", "number": have[0][2] + 1 if have else 1,
            "others": len(lib.issues) > (1 if cfg and not copying else 0), "suggestions": suggestions.SOURCES, "examples": suggestions.EXAMPLES, "compare": suggestions.COMPARE,
            "topicWords": {k: v.replace(" ", ", ") for k, v in topics.TOPICS.items()}, "yours": {k: _yours(lib, None if copying else cfg, k) for k in library.YOURS}, "readeck": readeck.connected(),
            "kinds": {k: v[0] for k, v in leave_out.KINDS.items()}, "kindWords": {k: v[1] if k in ("live", "quizzes", "podcasts", "video") else [] for k, v in leave_out.KINDS.items()},
            "kindLinks": {k: v[2] for k, v in leave_out.KINDS.items()},
            "languages": {c: {"label": x.label, "months": x.months, "issue": x.issue, "headline": x.headline, "rtl": x.rtl, "digits": x.digits} for c, x in languages.LANGUAGES.items()}}
    return app_page("edit", "Edit paper" if cfg and not copying else "Add a paper", data)


def _yours(lib, cfg, kind: str) -> dict:
    """The topics or words you've made ("mine"), those that come with Waraqa ("given"), as [{"is": as the settings file has it,
    "used": your other papers that have it}], and the names of the given ones you removed ("gone")."""
    mine, name, setting, _, given = library.YOURS[kind]
    has = lambda c, x: any((mine(y) or y == x) and name(y).lower() == name(x).lower() for place in [c, *c.sources] for y in getattr(place, setting, []))
    about = lambda x: {"is": x, "used": [c.name for c in lib.issues if (not cfg or c.id != cfg.id) and has(c, x)]}
    return {"mine": [about(x) for x in library.yours(lib.raw, kind)], "given": [about(x) for x in given], "gone": library.removed(lib.raw, kind)}


def _stories(cfg, path) -> tuple[list, int, bool]:
    """(the stories of a copy, its minutes, whether there's a record of what was left out)."""
    try:
        r = json.loads(build.why_path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [], 0, False
    if "stories" in r:
        rows = r["stories"]
    else:                                      # printed by an earlier version
        rows = [{"title": i["title"], "link": i["link"], "section": sec["name"], "source": src["source"], "minutes": 0, "why": ""}
                for sec in r.get("sections", []) for src in sec["sources"] for i in src["items"] if i["printed"]]
    return [{**x, "link": x["link"] if x["link"].startswith(("http://", "https://")) else ""} for x in rows], r.get("minutes", 0), bool(r.get("sections"))


def issue(cfg, status: dict, day: str = "") -> str | None:
    """An issue's page: its newest copy, or the one from `day`. None if there's no copy from then."""
    have = build.list_editions(cfg)
    one = next((e for e in have if e[1] == day), None) if day else have[0] if have else None
    if day and not one:
        return None
    path, when, n = one or (None, "", 0)
    stories, minutes, left = _stories(cfg, path) if path else ([], 0, False)
    copy, own = early.waiting(cfg), early.day_for(cfg) == ""
    if copy and have and copy["file"] == have[0][0].name and one == have[0]:
        on, today = date.fromisoformat(copy["for"]), datetime.now(ZoneInfo(cfg.timezone)).date()
        away = (on - today).days
        whose = "the next" if cfg.paused else f"{'today' if away <= 0 else 'tomorrow' if away == 1 else f'{on:%A}'}’s" if away < 7 else f"the {on:%-d %B}"
        early_copy = {"whose": whose, "kept": copy["kept"]}
    else:
        early_copy = None
    word = "Print now" if not have else "Print again" if early_copy or (own and (have[0][1] == build.today_str(cfg) or early.keeps(cfg, datetime.now(ZoneInfo(cfg.timezone))))) else "Print now" if own else "Print early"
    data = {"early": early_copy, "word": word, "id": cfg.id, "name": cfg.name, "often": schedule.often(cfg), "next": f"{schedule.next_ready(cfg):%A %-d %B}", "paused": cfg.paused,
            "blank": None if path else {"day": schedule.next_ready(cfg).day, "month": f"{schedule.next_ready(cfg):%B}", "size": f"{_name_size(cfg):.1f}"},
            "title": _nice(when) if when else "", "number": n, "stories": stories, "minutes": minutes, "newest": one is None or one == have[0],
            "epub": file_url(path) if path else None, "cover": f"{file_url(path, path.stem + '.jpg')}?{path.stat().st_mtime_ns}" if path else None,
            "left": f"/issue/{cfg.id}/{when}/left" if left else None, "busy": status["running"] and status["issue"] == cfg.id, "said": said(cfg, status)[0],
            "total": len(have), "past": [{"day": _nice(d), "n": k, "link": f"/issue/{cfg.id}/{d}"} for p, d, k in have if (p, d, k) != one and (p, d, k) != have[0]]
            + ([{"day": f"{_nice(have[0][1])}, the newest", "n": have[0][2], "link": f"/issue/{cfg.id}"}] if one and one != have[0] else [])}
    data["past"].sort(key=lambda x: -x["n"])
    return app_page("issue", cfg.name, data)


def left_out(cfg, day: str) -> str | None:
    """What each source offered an issue, and why the best of the rest wasn't printed. None if there's no record of it."""
    path, n = next(((p, n) for p, d, n in build.list_editions(cfg) if d == day), (None, 0))
    try:
        r = json.loads(build.why_path(path).read_text(encoding="utf-8")) if path else {}
    except (OSError, ValueError):
        r = {}
    if not r.get("sections"):
        return None
    refused, names = r.get("refused", {}), {s["source"] for sec in r["sections"] for s in sec["sources"]}

    def about(src) -> dict:
        name, new, items = src["source"], src["new"], [i for i in src["items"] if not i["printed"]]
        reason = next((f[len(name) + 2:-1] for f in r["failed"] if f.startswith(name + " (")), "")
        what = "saved article" if src.get("saved") else "new story"
        many = what if new == 1 else "saved articles" if src.get("saved") else "new stories"
        if src["failed"]:
            said, items = "Couldn’t be read" + (f", {reason}" if reason.startswith("HTTP") else ""), []
        elif name in refused:
            said, items = f"Refused its {refused[name]}, so only headlines", []
        elif not new:
            said = "Nothing new"
        else:
            said = f"{src['printed']} of {new} {many} printed"
        listed = [{"title": i["title"], "link": i["link"] if i["link"].startswith(("http://", "https://")) else "",
                   "why": i["why"] if "why" in i else plan.plain_left(re.sub(r"( · (#\d+.*|long at the top.*|\d+ outlets?|\d+ (h|days)))+$", "", i["note"]))} for i in items]
        rest = new - src["printed"] - sum(1 for i in items if i["score"] is not None)
        return {"name": name, "sum": said, "stories": listed, "more": rest if listed else 0, "ranked": not src.get("saved")}
    sections = [{"title": s["name"], "sources": [about(x) for x in s["sources"]]} for s in r["sections"]]
    # Feeds it only compares with have no section: they're here when something was wrong.
    other = ([{"name": f.rpartition(" (")[0] or f, "sum": "Couldn’t be read"} for f in r["failed"] if (f.rpartition(" (")[0] or f) not in names]
             + [{"name": x, "sum": "Refused its feed"} for x in refused if x not in names])
    if other:
        sections.append({"title": "Compared with", "sources": [{**x, "stories": [], "more": 0, "ranked": True} for x in other]})
    return app_page("left", "What was left out", {"name": cfg.name, "back": f"/issue/{cfg.id}/{day}", "when": f"{_nice(day)}, issue {n}", "sections": sections,
                                                  "briefs": r["briefs"], "from": ", ".join(f"{k} {v}" for k, v in r["briefs_by_source"].items())})


def shortlist(cfg) -> str:
    """The articles the next issue could have, to tick and untick."""
    data = shortlists.load(cfg)
    order = [s.name for s in cfg.sections]
    keep = ("id", "title", "link", "section", "minutes", "lang", "taste", "picked", "suggested")
    items = [{**{k: i[k] for k in keep}, "from": i["site"], "about": " ".join(i["summary"].split()[:40]),
              "link": i["link"] if i["link"].startswith(("http://", "https://")) else ""} for i in data["items"]]
    return app_page("shortlist", "Shortlist", {"id": cfg.id, "name": cfg.name, "prints": f"{date.fromisoformat(data['for']):%A %-d %B}", "minutes": cfg.reading_minutes,
                                               "sections": [s for s in order if any(i["section"] == s for i in items)], "items": items})


def news(status: dict) -> dict:
    """What Settings says about versions."""
    new, back = status.get("new"), os.environ.get("WARAQA_WENT_BACK")
    said = status.get("msg") or (f"Version {back} didn't start here, so this one is running again. Your settings and issues are fine." if back and not new else "")
    points = [" ".join(p.split()).replace("**", "").replace("`", "") for p in re.findall(r"(?m)^\s*[-*] (.+(?:\n[ \t]+(?![-*] )\S.*)*)", (new.notes if new else "").replace("\r", ""))]
    return {"now": __version__, "can": bool(update.repo()), "busy": bool(status.get("busy")), "said": said,
            "fresh": {"version": new.version, "released": update.nice_date(new.released), "notes": [{"t": p} for p in points], "install": bool(new.install), "byHand": not new.install} if new else None}


def folders() -> list[dict]:
    """The folders connected to the container for copies: [{"path", "ready": it can be written to}]."""
    found = [LIBRARY] if os.path.isdir(LIBRARY) else []
    if os.path.exists("/.dockerenv"):              # one that was connected under another name
        try:
            places = [line.split()[4].replace("\\040", " ") for line in Path(MOUNTS).read_text(encoding="utf-8").splitlines()]
        except (OSError, IndexError):
            places = []
        ours = {str(p.resolve()) for p in (config.data_root(), config.path().parent, config.APP)}
        for p in places:
            system = p == "/" or p.split("/")[1] in ("proc", "sys", "dev", "etc", "run", "tmp", "usr", "var", "app", "lib")
            if not system and p not in found and p not in ours and os.path.isdir(p):
                found.append(p)
    return [{"path": p, "ready": os.access(p, os.W_OK)} for p in found]


def settings(lib, status: dict) -> str:
    shared, one = lib.shared, lib.issues[0] if lib.issues else None
    zone = shared.get("timezone") or (one.timezone if one and one.timezone_set else "")
    return app_page("settings", "Settings", {"zone": zone, "copies": shared.get("extra_output_dir", ""), "readeck": readeck.connected(), "version": news(status),
                                             "folders": folders(), "junk": {"own": shared.get("saved_junk", []), "gone": shared.get("hidden_junk", []), "given": extract.JUNK}, "user": login.user(), "locked": login.in_stack(), "guarded": login.on()})


def settings_file(cfg, text: str, message: str = "") -> str:
    msg = f'<div class="note" role="status" style="white-space:pre-line">{escape(message)}</div>' if message else ""
    return page(cfg, "Settings file", f"""<p class="crumb"><a href="/settings">← Settings</a></p>
<h1>Settings file</h1>
<p>This is <code>config.toml</code>. Every setting is explained in <code>config.example.toml</code>.
It's checked before it's saved.</p>{msg}
<form method="post" action="/settings/file"><textarea class="file" name="config" spellcheck="false"
aria-label="Settings file">{escape(text)}</textarea>
<p><button class="main">Save</button></p></form>""", wide=True)


def report(lib, status: dict) -> str:
    """Everything useful in a bug report, as plain text. No passwords or tokens are ever in it."""
    import platform
    import sys
    from .cover import RAQM
    from .plan import recent_log
    lines = [f"Waraqa {update.this_version()}",
             f"Python {sys.version.split()[0]} on {platform.machine()} {platform.system()}, Arabic shaping: {'yes' if RAQM else 'no'}",
             f"Status: {'printing' if status['running'] else status['last'] or 'nothing going on'}"]
    if lib.look() or lib.problem:
        lines.append(f"Settings: {lib.look() or lib.problem}")
    for cfg in lib.issues:
        lines += ["", f"{cfg.name}: {len(cfg.sources)} sources in {len(cfg.sections)} sections, {schedule.often(cfg)}, {cfg.timezone}{', paused' if cfg.paused else ''}"]
        newest = next((p for p, _, _ in build.list_editions(cfg) if build.why_path(p).is_file()), None)
        if newest:
            try:
                r = json.loads(build.why_path(newest).read_text(encoding="utf-8"))
                lines.append(f"Newest issue: No. {r['number']}, {r['articles']} articles, {r['briefs']} in brief")
                lines.append("Feeds that failed: " + (", ".join(r["failed"]) or "none"))
            except (OSError, ValueError, KeyError):
                pass
    text = "\n".join(lines + ["", "Log:"] + list(recent_log))
    return page(None, "Report", f"""<p class="crumb"><a href="/settings">← Settings</a></p><h1>Report</h1>
<p>Copy this into your report. It includes the names of your sources and recent headlines, so remove anything you'd
rather not share.</p><textarea class="file" readonly aria-label="Report" onfocus="this.select()">{escape(text)}</textarea>""", wide=True)
