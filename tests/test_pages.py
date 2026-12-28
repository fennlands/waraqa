"""The pages, used in a real browser: what's pressed is what ends up in the settings file, and nothing else.
Needs Playwright; without it only the parts that don't need a browser are checked.
Run: python tests/test_pages.py /tmp/pages"""
import json
import os
import shutil
import sys
import threading
import time
import tomllib
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from datetime import datetime, timezone
from pathlib import Path

sys.path[:0] = [os.getcwd(), str(Path(__file__).parent)]
import demo

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/pages")
at, lib, raw = demo.fresh(OUT)
from waraqa import build, config, leave_out, library, pages, schedule, server, templates

# ── leaving out, and must contain ──
why = leave_out.why
assert why(["sport"], "A day out", "https://x.test/sport/1") == "Sport" == why(["sport"], "A day out", "https://x.test/1", ["Sports"])
assert not why(["sport"], "Transport workers strike", "https://x.test/transport/1", ["Transport"])
assert why(["live"], "Live: the vote", "https://x.test/1") and not why(["live"], "How they live now", "https://x.test/1")
assert why(["recipes"], "Ten Recipes for winter", "u") == "recipes" == why(["recipes"], "x", "https://x.test/recipes/1") and not why(["art"], "The party starts", "https://x.test/start")
assert why(["/travel/"], "x", "https://x.test/Travel/1") and why(["كرة"], "نتائج الكرة اليوم", "u")
assert leave_out.has_any("water, harbour", "The harbour opens", "u") and not leave_out.has_any("water", "The harbour opens", "u") and leave_out.has_any("", "x", "u")
# The usual words are the same as before, now sorted by kind.
usual = [w for k in ("live", "quizzes", "podcasts", "video") for w in leave_out.KINDS[k][1]]
assert sorted(usual) == sorted(config.Config().skip_titles)
for t in templates.all():
    full = {**t["raw"], "paper": {**t["raw"]["paper"], "name": t["names"]["en"]}}
    assert not [p for p in config.problems(full) if "at least one source" not in p], (t["id"], config.problems(full))
    assert (not any(s["source"] for s in full["section"])) == True

web = ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(lib))
threading.Thread(target=web.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{web.server_port}"
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def call(path, body=None):
    try:
        with opener.open(urllib.request.Request(BASE + path, data=None if body is None else json.dumps(body).encode())) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()


file = lambda: tomllib.loads((OUT / "config.toml").read_text(encoding="utf-8"))
assert call("/issue/gone")[0] == 404 == call("/issue/daily/2020-01-01")[0] and call("/issue/daily/dance", {})[0] == 400
assert call("/issue/gone/pause", {"on": True})[0] == 400 and call("/add", {"settings": 3})[0] == 400

# What it says when a print doesn't come out: a quiet morning isn't an error, and an outage isn't a quiet morning.
now = lib.get("daily")
def outcome(change):
    c = config.load(); change(c)
    server.run_build(c)
    return pages.said(c, server._status)
def away(c):
    for s in c.sources: s.url = "http://127.0.0.1:1/feed"
def quiet(c):
    c.leave_out = ["a", "the", "two", "three", "an"]
assert outcome(away) == ("It couldn't be printed. None of its sources could be reached.", True)
assert outcome(quiet) == (server.NOTHING, False), outcome(quiet)
def full(c):
    c.extra_output_dir = "/proc/nowhere"
assert outcome(full) == ("", True) and len(build.list_editions(now)) == 1, "a library folder that's gone doesn't spoil the print"
build._remove(now, build.list_editions(now)[0][0]); (OUT / "data/seen.json").unlink(); (OUT / "data/printed.json").unlink()
assert templates.free("The Daily", {"The Daily", "the daily 2"}) == "The Daily 3"

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("pages: checked without a browser")
    raise SystemExit

wrong = []
with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_context(viewport={"width": 1200, "height": 900}, timezone_id="Asia/Tokyo").new_page()
    page.set_default_timeout(5000)
    page.on("pageerror", lambda e: (wrong.append(e.stack), print("PAGE ERROR", e.stack[:400])))
    B = lambda name, i=0, **k: page.get_by_role("button", name=name, exact=True, **k).nth(i).click()
    F = lambda name, v: page.get_by_label(name, exact=True).first.fill(str(v))
    has = lambda t: page.get_by_text(t, exact=False).first.wait_for()
    tune = lambda i=0: page.locator("details.tune > summary").nth(i).click()

    def go(path):
        page.goto(BASE + path)

    def save(name="Save"):
        B(name)
        page.wait_for_url(lambda u: not u.endswith("/edit") and "/add" not in u and "/settings" not in u)

    # Opening Edit and saving changes nothing at all in the file.
    before = file()
    go("/issue/daily/edit"); save()
    assert file() == before, (before["paper"], file()["paper"])

    # The issue isn't printed yet; printing shows it, and its stories.
    go("/issue/daily"); has("Nothing printed yet"); B("Print now"); has("Printing.")
    page.get_by_role("button", name="Print again").wait_for(timeout=60000)
    has("Issue 1"); B("Why these stories?")
    # What was left out: each source, opened and closed, one at a time.
    page.get_by_role("link", name="What was left out").click(); has("What was left out"); has(", issue 1"); has("of 12 new stories printed"); has("In Brief")
    assert not page.get_by_text("more scored lower").count()
    B("Open Global Voices"); has("more scored lower"); B("Open The Lantern"); assert page.get_by_text("more scored lower").count() == 1; B("Close The Lantern")
    assert not page.get_by_text("Compare with").count()
    page.get_by_role("link", name="Back").click(); has("Issue 1"); B("Why these stories?")
    B("Hide reasons")
    page.get_by_role("link", name="Download", exact=True).wait_for()
    B("Open Manage"); B("Pause"); has("Paused"); assert lib.get("daily").paused
    go("/"); has("Paused"); go("/issue/daily/edit"); save(); assert lib.get("daily").paused, "editing leaves it paused"
    go("/issue/daily"); B("Open Manage"); B("Resume"); has("Next:"); assert not lib.get("daily").paused

    # Every row of Edit.
    go("/issue/daily/edit")
    B("Change Language and name")
    # A name stops at what the cover has room for, and says so.
    F("Name in English", ""); page.get_by_label("Name in English", exact=True).press_sequentially("Letters from the Neighbourhood")
    assert page.get_by_label("Name in English", exact=True).input_value() == "Letters from the Neighbo"; has("as long as the cover allows")
    F("Name in English", "Morning"); assert not page.get_by_text("as long as the cover allows").count(); tune(); B("Cover’s language"); B("Prefer Arabic")
    B("Change Publishing"); B("Weekly"); B("Sunday"); F("Ready by", "06:30"); F("Previous issues to keep", "")
    B("Change Reading"); B("45"); B("Justified"); B("Change screen"); page.get_by_role("button", name="Kobo Libra").click()
    tune(); F("Longest, in minutes", 20); F("In Brief limit", 5)
    B("Change Selection"); tune(); B("Recent"); B("Stop leaving out Podcasts"); B("Leave out Sport"); B("Add word"); F("Word or part of a link", "recipes, /travel/"); B("Add this word")
    B("Remove Reuters")
    save()
    p = file()["paper"]
    got = {k: p.get(k) for k in ("name", "alt_name", "headings", "lead_lang", "every", "weekdays", "ready_by", "keep_editions", "reading_minutes", "justify",
                                 "screen", "screen_name", "max_article_minutes", "max_briefs", "weight_fresh", "leave_out", "skip_titles")}
    assert got == {"name": "Morning", "alt_name": "الصحيفة", "headings": "cover", "lead_lang": "ar", "every": "week", "weekdays": ["friday", "sunday"], "ready_by": "06:30",
                   "keep_editions": 0, "reading_minutes": 45, "justify": True, "screen": "1264x1680", "screen_name": "Kobo Libra", "max_article_minutes": 20,
                   "max_briefs": 5, "weight_fresh": 0, "leave_out": ["video", "live", "quizzes", "sport", "recipes", "/travel/"], "skip_titles": []}, got
    assert "min_article_words" not in p and "briefs_per_source" not in p, "what wasn't touched isn't written"
    assert [s["name"] for s in file()["signal"]] == ["AP"] and file()["section"] == before["section"]
    go("/issue/daily/edit"); has("Morning, in English and Arabic".split(",")[0]); has("Fri, Sun at 06:30"); has("45 minutes, Kobo Libra"); same = file(); save(); assert file() == same

    # Languages: one, then two again; other schedules.
    go("/issue/daily/edit"); B("Change Language and name"); B("Remove Arabic"); assert page.get_by_label("Name", exact=True).count() == 1
    B("Change Publishing"); B("Monthly"); B("The 31st"); has("Shorter months"); save()
    p = file()["paper"]; assert (p["second_language"], p["alt_name"], p["headings"], p["lead_lang"], p["every"], p["month_day"]) == ("", "", "", "", "month", 31)
    go("/issue/daily/edit"); B("Change Language and name"); B("Add Arabic"); F("Name in Arabic", "الصباح")
    B("Change Publishing"); B("Every few days"); F("Days between issues", 4); B("Tuesday"); save()
    p = file()["paper"]; assert (p["second_language"], p["alt_name"], p["every"], p["every_days"]) == ("ar", "الصباح", "days", 4)
    assert schedule.next_ready(lib.get("daily")).strftime("%A") == "Tuesday"

    # Sections and sources.
    go("/issue/daily/edit"); B("Change Sources"); B("Reorder"); B("Move Nature up"); B("Move Nature up"); B("Done reordering")
    B("Add a section"); F("Name in English", "Ideas"); B("Add a source")
    F("Website or feed address", f"{at}/quill"); B("Find"); has("12 stories found."); F("Name", "Quill"); B("Add to Ideas"); has("Added.")
    B("Add a source"); B("Culture"); B("Add JSTOR Daily"); has("Added.")
    B("Add a source"); F("Website or feed address", f"{at}/x/nofeed"); B("Find"); has("No feed found"); F("Website or feed address", ""); has("Suggestions"); page.locator("section").get_by_role("button", name="Cancel").click()
    B("Edit Quill"); B("Feed only"); tune(); B("Leave out Opinion"); F("Article limit", ""); F("Oldest story, in days", 3); F("Must contain", "water, river"); page.get_by_role("group", name="Section", exact=True).get_by_role("button", name="World").click()
    B("Sections"); B("Edit Politics"); B("Delete section"); tune(); B("Set for each section"); F("World, share of the issue", 60); save()
    s = file()["section"]; assert [x["name"] for x in s] == ["Nature", "World", "Ideas"], [x["name"] for x in s]
    q = s[1]["source"][-1]
    assert {k: q.get(k) for k in ("name", "url", "fulltext", "leave_out", "max", "max_age_hours", "only")} == {"name": "Quill", "url": f"{at}/quill/feed", "fulltext": "feed", "leave_out": ["opinion"], "max": 50, "max_age_hours": 72, "only": "water, river"}, q
    assert s[2]["source"][0]["name"] == "JSTOR Daily" and s[1]["share"] == 60 and file()["paper"]["selection"] == "shares" and s[1]["name_ar"] == "العالم"

    # Adding: a template, a change replaced and brought back, and a mistake in plain words.
    go("/add"); assert page.get_by_text("Kobo Libra").count() == 1, "a new issue starts with your reader"; B("Weekly"); has("Fridays at 07:00"); B("Change Publishing"); B("Monday"); B("Monthly", 0); has("Changes replaced."); B("Undo"); has("Mon, Fri at 07:00")
    B("Change Language and name"); F("Name", "Morning"); B("Add"); has("No sources yet"); has("Add a source to one of your sections first"); B("Fill with examples"); has("Global Voices, The Conversation"); has("Quanta, Mongabay")
    B("Add"); has("two papers called"); B("Change Language and name"); F("Name", "Friday Paper"); B("Change Sources")
    assert page.get_by_text("Fill with examples").count() == 0 == page.get_by_text("Global Voices Arabic").count(); B("Edit World"); has("Up to 4 articles"); B("Sections")
    for _ in range(3):
        page.locator("button[aria-label^='Edit ']").first.click(); B("Delete section")
    B("Add"); has("Add a section and a source first"); B("Add a section"); F("Name", "World"); B("Add a source"); F("Website or feed address", f"{at}/tide"); B("Find"); has("stories found"); B("Add to World"); has("Added."); save("Add")
    one = lib.get("friday-paper"); assert one and one.weekdays == ["monday", "friday"] and one.timezone == demo.ZONE and [x.name for x in one.sources] == ["Tide"]
    go("/issue/daily/edit"); B("Change Selection"); tune(); B("Print again"); save(); assert not lib.get("daily").skip_printed

    # A copy starts from the issue, and isn't one until it's added. Deleting asks first.
    go("/issue/friday-paper"); B("Open Manage"); page.get_by_role("link", name="Make a copy").click(); has("Friday Paper 2"); save("Add")
    assert [c.name for c in lib.issues] == ["Morning", "Friday Paper", "Friday Paper 2"]
    go("/issue/friday-paper-2"); B("Open Manage"); B("Delete"); has("Delete Friday Paper 2?"); B("Keep it"); B("Delete"); B("Delete"); page.wait_for_url(BASE + "/")
    assert [c.id for c in lib.issues] == ["daily", "friday-paper"]

    # Selection: topics of your own, Everything, and a shortlist from Edit to Home to print.
    go("/issue/friday-paper/edit"); B("Change Selection"); assert page.get_by_role("button", name="Your taste").count() == 0
    tune(); B("Add Design"); B("Add topic"); F("Topic", "Coffee"); F("Words to look for", "roast, espresso"); B("Add this topic");
    B("Everything"); has("Newest first, up to 30 articles."); B("Change Reading"); F("Article limit", 12); save()
    p = file()["issue"][1]; assert (p["method"], p["article_limit"], p["topics"]) == ("everything", 12, ["Design", "Coffee: roast, espresso"]), p
    go("/issue/friday-paper/edit"); has("Up to 12 articles, "); B("Change Selection"); B("Shortlist"); F("Days before the issue", 3); has("days before the issue"); tune(); has("Your taste is learned"); B("Remove Coffee")
    B("Change Reading"); B("45"); save()
    p = file()["issue"][1]; assert (p["method"], p["shortlist_days"], p["weight_taste"], p["topics"], p["reading_minutes"]) == ("shortlist", 3, 30, ["Design"], 45), p
    from waraqa import shortlist
    one = lib.get("friday-paper"); go("/"); assert page.get_by_role("heading", name="Waraqa", exact=True).count() == 1; assert page.get_by_role("link", name="Shortlist", exact=True).count() == 0
    one.sources[0].max = 4
    assert shortlist.make(one); go("/"); has(f"Next: {schedule.next_ready(one):%a %-d %b} at {one.ready_by}"); page.get_by_role("link", name="Shortlist", exact=True).click(); has("of 45 minutes")
    n = lambda: int(page.get_by_role("status").inner_text().split()[0])
    start = n(); total = len(shortlist.load(one)["items"]); boxes = page.get_by_role("checkbox"); shown = boxes.count(); assert shown == min(total, start + 2), (shown, start, total)
    assert page.get_by_text("Reset to original picks").count() == 0; page.locator("input:not(:checked)").first.check(); assert n() == start + 1
    B("Show more"); assert boxes.count() > shown; page.locator("input:not(:checked)").last.check(); assert n() == start + 2
    B("Show fewer"); assert page.locator("input:checked").count() == start + 2 and all(boxes.nth(i).is_checked() for i in range(start + 2)), "the picked ones are still there, first"
    B("Reset to original picks"); assert n() == start == page.locator("input:checked").count()
    page.locator("input:checked").first.uncheck(); page.locator("input:not(:checked)").last.check(); want = page.locator("input:checked").count(); B("Save"); page.wait_for_url(BASE + "/")
    kept = [i for i in shortlist.load(one)["items"] if i["picked"]]; assert len(kept) == want == start and [i["suggested"] for i in kept].count(False) == 1

    # Readeck: connected in Settings, then a source, an issue made of labels, and gone again.
    go("/add"); assert page.get_by_role("button", name="Saved", exact=True).count() == 0 and page.get_by_text("Readeck").count() == 0
    here = demo.saved(); go("/settings"); B("Set up, Readeck"); F("Address", here); F("API token", "wrong"); B("Connect"); has("didn't accept that token"); F("API token", "secret"); B("Connect"); has("Connected")
    assert "secret" not in call("/settings")[1] + call("/settings/file")[1] + call("/report")[1]
    same = file(); go("/issue/daily/edit"); page.wait_for_timeout(300); save(); assert file() == same
    go("/issue/daily/edit"); B("Change Sources"); B("Edit World"); F("Name in English", "Design"); B("Add a source"); B("Add Readeck"); has("Added."); has("labelled Design"); B("Edit Readeck"); B("Pick Food"); B("Remove Design"); tune(); B("Any time"); B("All"); F("Article limit", 3); save()
    q = file()["issue"][0]["section"][1]["source"][-1]; assert q == {"name": "Readeck", "kind": "readeck", "labels": ["Food"], "unread": False, "saved": "any", "max": 3}, q
    go("/add"); B("Saved"); has("Every 3 days"); has("Readeck labels, up to 30 articles"); assert page.get_by_role("heading", name="Selection").count() == 0
    B("Change Sources"); has("No label"); B("Remove Travel"); has("Removed"); B("Remove Food"); B("Bring back Food"); B("Reorder"); B("Move Food up"); B("Done reordering"); tune(); B("Recently"); F("Days since saving", 40); B("Oldest"); F("Article limit", 5); save("Add")
    p = file()["issue"][2]; assert {k: p.get(k) for k in ("name", "every", "sections_from", "labels_out", "readeck_saved", "readeck_days", "readeck_first", "article_limit")} == \
        {"name": "Saved", "every": "days", "sections_from": "readeck", "labels_out": ["Travel"], "readeck_saved": "days", "readeck_days": 40, "readeck_first": "oldest", "article_limit": 5}, p
    assert p["labels"] == ["Design", "History", "Food", "Other"], p["labels"]
    from datetime import timedelta
    shown = schedule.next_ready(lib.get("saved")); assert 2 <= (shown.date() - (schedule._local(lib.get("saved"), None)).date()).days <= 3
    here_ = f"{shown:%A} {shown.day} {shown:%B}"; go("/"); has(f"Next: {shown:%a} {shown.day} {shown:%b} at 07:00"); go("/issue/saved/edit"); has(here_ + " at 07:00"); raw_ = lib.paper("saved"); raw_["paper"].pop("first_day"); lib.change("saved", raw_)
    shown = schedule.next_ready(lib.get("saved")); go("/issue/saved/edit"); has(f"{shown:%A} {shown.day} {shown:%B} at 07:00"); go("/")
    raw_ = lib.paper("saved"); raw_["paper"]["first_day"] = f"{datetime.now(timezone.utc) + timedelta(days=2):%Y-%m-%d}"; lib.change("saved", raw_); go("/")      # (not today, whatever today is)
    page.locator("section", has=page.get_by_role("heading", name="Saved")).get_by_label("Open Saved").click(); B("Print now"); page.get_by_role("button", name="Print again").wait_for(timeout=60000); has("Printed early."); has(" issue will replace it."); B("Keep this one"); has("Kept as "); B("Undo"); has("Printed early."); has("Saved Site"); B("Why these stories?"); has("You saved it on"); assert page.get_by_text("What was left out").count() == 0
    go("/issue/saved/edit"); B("Change Sources"); B("Your own"); B("Save"); has("Add a section and a source first"); B("Readeck labels"); save(); assert file()["issue"][2]["labels"] == p["labels"]
    go("/settings"); B("Change, Readeck"); B("Disconnect"); has("Not connected"); go("/issue/saved/edit"); B("Change Sources"); has("Readeck isn’t connected"); lib.remove("saved")

    # Settings, and typing keeps its place.
    go("/settings"); B("Change, Time zone"); page.get_by_label("City").fill("Nowhere/Land"); B("Save"); has("a time zone.")
    page.get_by_label("City").fill("Europe/London"); save(); assert {c.timezone for c in lib.issues} == {"Europe/London"}
    go("/issue/daily/edit"); B("Change Language and name"); box = page.get_by_label("Name in English"); box.click(); box.press("Home"); page.keyboard.type("Mid"); assert box.input_value() == "MidMorning" and page.evaluate("document.activeElement.id") == "n1"

    # The first visit: nothing yet, then the time zone comes from the browser.
    at2, lib2, _ = demo.fresh(OUT / "first", empty=True)
    web2 = ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(lib2)); threading.Thread(target=web2.serve_forever, daemon=True).start()
    BASE = f"http://127.0.0.1:{web2.server_port}"
    go("/"); has("Add your first paper"); page.get_by_role("link", name="Add a paper").click(); B("Change Sources"); B("Fill with examples"); save("Add"); has("Next: ")
    assert lib2.issues[0].timezone == "Asia/Tokyo" and len(lib2.issues) == 1
    browser.close()
assert not wrong, wrong[0]
print("pages: all checks passed")
