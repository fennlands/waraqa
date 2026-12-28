"""Text to remove, in Settings: yours, and the ones that are built in. Run: python tests/test_junk.py /tmp/junk"""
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

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/junk")
at, lib, raw = demo.fresh(OUT)
from waraqa import extract, library, server

out = lambda line: line not in extract.text_of(extract.clean(f"<p>The first line.</p><p>{line}</p><p>The last line.</p>"))
def app():
    """Where the shared settings are: beside the paper's while there's only one."""
    file = tomllib.loads((OUT / "config.toml").read_text(encoding="utf-8"))
    return file.get("app") or file["paper"]


web = ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(lib))
threading.Thread(target=web.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{web.server_port}"


def save(**k):
    r = urllib.request.Request(BASE + "/settings", data=json.dumps({"timezone": "UTC", **k}).encode())
    try:
        return json.loads(urllib.request.urlopen(r, timeout=20).read())["ok"]
    except urllib.error.HTTPError as e:
        return json.loads(e.read())["problems"]


# The ones that are built in: only at the start of a line, however they're written.
for line in ("Read more: the other story", "RELATED: this", "Sign up for our letter", "Advertisement", "The post A day out appeared first on A Site",
             "أخبار مقترحة", "اخبار مقترحة", "اقرأ أيضا: خبر", "اقرا ايضا"):
    assert out(line), line
for line in ("They read more: books, papers and maps.", "Advertisement for the job went out in May.", "نشر الموقع أخبار مقترحة للقراء.", "Listen to this story", "Relatedly, it rained."):
    assert not out(line), line

# Yours, and the ones you take off the list. Nothing else in the settings changes.
assert save(junk=["Listen  to this story", "تابعونا على", "What’s new…today", "Price (in euros)"], junk_gone=["Related:", "nonsense"]) is True
assert app()["saved_junk"] == ["Listen to this story", "تابعونا على", "What’s new…today", "Price (in euros)"] and app()["hidden_junk"] == ["Related:"], app()
for line in ("listen to this story (4 min)", "تابعونا على المنصات", "What's new for you today", "Price (in euros): 5", "Read more: x"):
    assert out(line), line
assert not out("Related: this") and not out("We listen to this story again.") and not out("Listen to this storyteller")
assert save(junk=["Ad"]) == ["Text to remove needs 4 to 120 letters."] and save(junk=["x" * 121]) != True and len(app()["saved_junk"]) == 4
assert save(timezone="Asia/Tokyo") is True and len(app()["saved_junk"]) == 4, "saving something else keeps them"
extract.leave_out()
library.load()
assert out("Listen to this story") and not out("Related: this"), "and after a restart"
lib.add({**raw, "paper": {**raw["paper"], "name": "Second"}})
assert len(app()["saved_junk"]) == 4 and out("Listen to this story"), "for every paper"
assert save(junk=[], junk_gone=[]) is True and not {"saved_junk", "hidden_junk"} & set(app()) and out("Related: this") and not out("Listen to this story")

# The same on the page.
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sys.exit(print("text to remove: all checks passed, without a browser"))
with sync_playwright() as pw:
    page = pw.chromium.launch().new_page(viewport={"width": 900, "height": 900}, device_scale_factor=2)
    page.set_default_timeout(8000)
    B = lambda n: page.get_by_role("button", name=n, exact=True).click()
    has = lambda t: page.get_by_text(t, exact=True).first.wait_for()
    page.goto(BASE + "/settings"); has("The usual ones"); B("Change, Text to remove")
    B("Add text"); page.get_by_label("New text").fill("Ad"); B("Add it"); has("It needs at least 4 letters, or it could remove real sentences.")
    page.get_by_label("New text").fill("Listen to this story"); page.keyboard.press("Enter"); B("Edit Listen to this story")
    page.get_by_label("Edit text", exact=True).fill("Listen to this"); B("Change it"); has("1 of your own")
    B("Edit Related:"); B("Delete Related:"); B("Edit Read more:"); page.get_by_label("Edit text", exact=True).fill("More on this:"); B("Change it"); has("2 of your own")
    B("Bring back Related:")
    B("Edit Advertisement"); B("Delete Advertisement")
    B("Add text"); page.get_by_label("New text").fill("تابعونا على")                # still in the box when it's saved
    page.screenshot(path=str(OUT / "open.png"))
    B("Save"); page.wait_for_url(BASE + "/")
    assert app()["saved_junk"] == ["Listen to this", "More on this:", "تابعونا على"] and app()["hidden_junk"] == ["Read more:", "Advertisement"], app()
    page.goto(BASE + "/settings"); has("3 of your own"); B("Change, Text to remove"); B("Edit More on this:"); B("Delete More on this:"); B("Bring back Read more:")
    page.set_viewport_size({"width": 390, "height": 900}); page.screenshot(path=str(OUT / "phone.png"))
    assert page.evaluate("document.documentElement.scrollWidth") == 390
    B("Save"); page.wait_for_url(BASE + "/")
    assert app()["saved_junk"] == ["Listen to this", "تابعونا على"] and app()["hidden_junk"] == ["Advertisement"]
print("text to remove: all checks passed")
