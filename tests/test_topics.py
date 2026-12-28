"""Topics of your own, and words you leave out, are kept for all your papers: picked again after they're removed, edited, deleted.
Run: python tests/test_topics.py /tmp/topics"""
import json
import os
import sys
import threading
import tomllib
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path[:0] = [os.getcwd(), str(Path(__file__).parent)]
import demo

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/topics")
at, lib, raw = demo.fresh(OUT)
from waraqa import library, server, topics

COFFEE, MORE = "Coffee: roast, espresso", "Coffee: roast, espresso, beans"
assert topics.own(COFFEE) and topics.own("Chess") and topics.own("Design: my, words") and not topics.own("Design") and not topics.own("")
file = lambda: tomllib.loads((OUT / "config.toml").read_text(encoding="utf-8"))
kept = lambda: library.load().shared.get("saved_topics", [])
has = lambda id: library.load().get(id).topics


def change(id, picked=None, edits=()):
    paper = lib.paper(id)
    if picked is not None:
        paper["paper"]["topics"] = picked
    lib.change(id, paper, {"saved_topics": edits})


# Taken off the only paper that had it, it's still there; and it survives that paper being deleted.
change("daily", ["Design", COFFEE], [{"was": "", "now": COFFEE}])
assert kept() == [COFFEE] and has("daily") == ["Design", COFFEE]
change("daily", ["Design"])
assert kept() == [COFFEE] and has("daily") == ["Design"]
two = lib.add({"paper": {**raw["paper"], "name": "Second", "topics": [COFFEE, "Chess"]}, "section": raw["section"], "signal": []})
assert kept() == [COFFEE, "Chess"]
change("daily", ["Design", COFFEE])
# Edited in one paper, it changes in the other; the ones in the list that comes with Waraqa stay as they are.
change("daily", ["Design", MORE], [{"was": "Coffee", "now": MORE}])
assert kept() == [MORE, "Chess"] and has("daily") == ["Design", MORE] and has("second") == [MORE, "Chess"]
change("daily", None, [{"was": "coffee", "now": "Cafés: roast"}, {"was": "Cafés", "now": "Cafés: roast, beans"}])
assert has("second") == ["Cafés: roast, beans", "Chess"] and kept()[0] == "Cafés: roast, beans"
# One that comes with Waraqa: edited, it's yours, in every paper; deleted, it isn't suggested again, until it's brought back.
gone = lambda kind="hidden_topics": library.load().shared.get(kind, [])
change("daily", None, [{"was": "Design", "now": "Design: chairs"}])
assert has("daily")[0] == "Design: chairs" and "Design: chairs" in kept() and gone() == []
change("daily", None, [{"was": "Design", "now": ""}, {"was": "History", "now": "Old things: ruins"}, {"was": "Health", "now": ""}])
assert "Design: chairs" not in has("daily") and gone() == ["Design", "History", "Health"] and "Old things: ruins" in kept(), (gone(), kept())
change("daily", ["Design", *has("daily")], [{"was": "", "now": "Design"}, {"was": "", "now": "History"}, {"was": "", "now": "Health"}, {"was": "Old things", "now": ""}])
assert gone() == [] and "hidden_topics" not in library.load().shared and has("daily")[0] == "Design" and "Design" not in kept()
# A kind to leave out is only taken off the list: a paper that leaves it out still does.
lib.change("daily", lib.paper("daily") | {"paper": lib.paper("daily")["paper"] | {"leave_out": ["sport", "recipes"]}}, {"saved_words": [{"was": "sport", "now": ""}]})
assert gone("hidden_words") == ["sport"] and library.load().get("daily").leave_out == ["sport", "recipes"]
lib.change("daily", lib.paper("daily") | {"paper": lib.paper("daily")["paper"] | {"leave_out": ["live", "quizzes", "podcasts", "video"]}}, {"saved_words": [{"was": "", "now": "sport"}, {"was": "recipes", "now": ""}]})
assert gone("hidden_words") == [] and "saved_words" not in library.load().shared
# Deleted, it's gone from every paper.
change("second", None, [{"was": "Cafés", "now": ""}])
assert kept() == ["Chess"] and has("daily") == ["Design"] and has("second") == ["Chess"]
lib.remove("second")
assert kept() == ["Chess"] and not any("saved_topics" in i for i in file().get("issue", []))
for bad in ({"was": "", "now": ": x"}, {"was": "", "now": "x" * 1001}):
    before = file()
    try:
        change("daily", None, [bad])
        raise SystemExit(f"took {bad}")
    except ValueError:
        assert file() == before
# Papers made before topics were kept: theirs count too, and nothing changes in the file until something is saved.
old = {"app": {}, "issue": [{"id": "a", "topics": ["Tea: leaf", "Design"]}, {"id": "b", "topics": ["tea: other"]}]}
assert library.yours(old, "saved_topics") == ["Tea: leaf"] and library.yours({"app": {"saved_topics": "oops"}, "issue": []}, "saved_topics") == []

web = ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(lib))
threading.Thread(target=web.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{web.server_port}"
try:
    urllib.request.build_opener(urllib.request.ProxyHandler({})).open(urllib.request.Request(BASE + "/issue/daily/edit", data=json.dumps({"settings": lib.paper("daily"), "yours": {"saved_topics": "x"}}).encode()))
    raise SystemExit("took topics that aren't a list")
except urllib.error.HTTPError as exc:
    assert exc.code == 400

# The same on the page.
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("topics: checked without a browser")
    sys.exit()
lib.add({"paper": {**raw["paper"], "name": "Second"}, "section": raw["section"], "signal": []})
with sync_playwright() as pw:
    page = pw.chromium.launch().new_page(viewport={"width": 1200, "height": 900})
    page.set_default_timeout(5000)
    wrong = []
    page.on("pageerror", lambda e: wrong.append(str(e)))
    B = lambda name: page.get_by_role("button", name=name, exact=True).first.click()
    F = lambda name, v: page.get_by_label(name, exact=True).first.fill(v)
    sees = lambda name: page.get_by_role("button", name=name, exact=True).count()

    def edit(id):
        page.goto(f"{BASE}/issue/{id}/edit"); B("Change Selection"); page.locator("details.tune > summary").first.click()

    def save():
        B("Save"); page.wait_for_url(lambda u: not u.endswith("/edit"))

    edit("daily"); B("Add topic"); F("Topic", "Coffee"); F("Words to look for", "roast, espresso"); B("Add this topic")
    B("Remove Coffee"); assert sees("Add Coffee"); B("Add Coffee"); assert sees("Remove Coffee")       # it doesn't disappear
    B("Remove Coffee"); save()
    assert kept() == ["Chess", COFFEE] and has("daily") == ["Design"]
    edit("second"); B("Add Coffee"); save(); edit("daily"); B("Add Coffee"); B("Edit topics"); page.get_by_text("Press a topic to change or remove it.").wait_for()
    assert not sees("Remove Coffee") and not sees("Add Chess"); B("Edit Coffee"); page.get_by_text("Also in Second. It changes there too.").wait_for()
    F("Topic", "Chess"); B("Done"); page.get_by_text("You already have Chess.").wait_for()
    assert page.get_by_role("button", name="Stop leaving out Podcasts", exact=True).count() == 1       # old and new settings together: once each
    page.screenshot(path=str(OUT / "topics.png"), full_page=True); page.set_viewport_size({"width": 390, "height": 850}); assert page.evaluate("document.documentElement.scrollWidth") <= 390
    page.screenshot(path=str(OUT / "phone.png"), full_page=True); page.set_viewport_size({"width": 1200, "height": 900})
    F("Topic", "Coffee"); F("Words to look for", "roast, espresso, beans"); B("Done"); B("Done editing"); assert sees("Remove Coffee")
    save(); assert has("daily") == ["Design", MORE] and has("second") == [MORE] and kept() == ["Chess", MORE]
    # Suggested ones: see and change their words, never see them again, or bring them back.
    edit("daily"); B("Edit topics"); B("Edit Design"); assert "furniture" in page.get_by_label("Words to look for").input_value(); B("Done"); assert not library.load().shared.get("hidden_topics")
    B("Edit Design"); F("Words to look for", "chairs"); B("Done"); B("Edit Health"); B("Delete Health"); B("Edit Politics"); B("Delete Politics"); assert sees("Bring back Health"); B("Bring back Politics"); B("Edit Coffee"); B("Delete Coffee")
    page.screenshot(path=str(OUT / "removed.png"), full_page=True); B("Done editing"); assert sees("Add Politics") and not sees("Add Health") and not sees("Add Coffee") and not sees("Bring back Health"); save()
    assert has("second") == [] and has("daily") == ["Design: chairs"] and kept() == ["Chess", "Design: chairs"] and gone() == ["Health"], (has("daily"), kept(), gone())
    edit("second"); assert not sees("Add Health"); B("Add topic"); F("Topic", "Health"); B("Add this topic"); assert sees("Remove Health"); save(); assert gone() == [] and has("second") == ["Health"]
    # Words to leave out: the same, and a source can have them too.
    edit("daily"); order = page.inner_text("details.tune").split("\n"); assert order.index("Favour") < order.index("Topics") < order.index("Leave out"), order
    page.get_by_text("Stories about these move up. Others can still be printed.").wait_for()
    B("Add word"); F("Word or part of a link", "recipes, Sport"); B("Add this word"); assert sees("Stop leaving out Sport")                     # one of the kinds, however it's typed
    B("Stop leaving out recipes"); assert sees("Leave out recipes"); save(); words = lambda: library.load().shared.get("saved_words", [])
    assert words() == ["recipes"] and library.load().get("daily").leave_out[-1] == "sport", (words(), library.load().get("daily").leave_out)
    page.goto(f"{BASE}/issue/second/edit"); B("Change Sources"); B("Edit World"); B("Edit Global Voices"); page.locator("details.tune > summary").first.click(); B("Leave out recipes"); save()
    assert library.load().get("second").sources[0].leave_out == ["recipes"]
    edit("daily"); B("Leave out recipes"); B("Edit words"); B("Edit recipes"); page.get_by_text("Also in Second. It changes there too.").wait_for()
    F("Word or part of a link", "opinion"); B("Done"); page.get_by_text("You already have opinion.").wait_for(); F("Word or part of a link", "/recipes/"); page.screenshot(path=str(OUT / "words.png"), full_page=True); B("Done"); save()
    assert words() == ["/recipes/"] and library.load().get("daily").leave_out[-1] == "/recipes/" and library.load().get("second").sources[0].leave_out == ["/recipes/"]
    edit("second"); B("Edit words"); B("Edit /recipes/"); B("Delete /recipes/"); B("Edit Opinion"); page.get_by_text("Opinion comes with Waraqa.").wait_for(); B("Delete Opinion"); B("Edit Podcasts"); B("Delete Podcasts"); B("Bring back Podcasts"); page.screenshot(path=str(OUT / "words2.png"), full_page=True); B("Done editing"); assert not sees("Leave out Opinion") and sees("Leave out Podcasts"); save(); assert gone("hidden_words") == ["opinion"]
    assert words() == [] and "/recipes/" not in library.load().get("daily").leave_out and library.load().get("second").sources[0].leave_out == []
    # Making one and cancelling asks nothing of the file.
    before = file(); edit("daily"); B("Add topic"); F("Topic", "Design"); B("Add this topic"); page.get_by_text("You already have Design.").wait_for(); assert file() == before
    assert not wrong, wrong
print("topics: all checks passed")
