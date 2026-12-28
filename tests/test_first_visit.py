"""A fresh start: nothing prints by itself; a paper that's added waits for its day, in the browser's time zone, or for Print now.
Run: python tests/test_first_visit.py /tmp/first"""
import os
import shutil
import subprocess
import sys
import threading
import time
import tomllib
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path[:0] = [os.getcwd(), str(Path(__file__).parent)]
import demo

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/first")
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
file = OUT / "new" / "config.toml"
os.environ.update(WARAQA_CONFIG=str(file), WARAQA_DATA=str(OUT / "data"), NO_PROXY="127.0.0.1", no_proxy="127.0.0.1")
from waraqa import build, library, pages, schedule, server, suggestions
import offline

at = demo.site()
for some in suggestions.SOURCES.values():            # the same sources, from the made-up news site
    for s in some:
        s.update(url=f"{at}/{'-'.join(s['name'].lower().split())}/feed")
        s.pop("featured_url", None)
lib = library.load()
assert lib.issues == [] and tomllib.loads(file.read_text()) == {"app": {}} and library.load().issues == [], file.read_text()
desk = schedule.Scheduler(lambda: lib.issues, lambda cfg: server.run_build(cfg, wait=True), server.make_shortlist)
assert desk.tick() > 0 and not (OUT / "data" / "editions").exists()
threading.Thread(target=desk.run, daemon=True).start()
web = ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(lib, desk.changed.set))
threading.Thread(target=web.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{web.server_port}"
done = subprocess.run([sys.executable, "tests/first_visit.py", BASE], capture_output=True, text=True, timeout=200)
assert done.returncode == 0, done.stdout + done.stderr
(one,) = lib.issues
assert one.name == "The Daily" and one.timezone == "Europe/London" and len(build.list_editions(one)) == 1 and len(one.sources) == 6

# A settings file that can't be read, with nothing to fall back on, isn't written over by a new issue.
raw = lib.paper(one.id)
for f in file.parent.glob("config.toml.*"):
    f.unlink()
file.write_text("[app\nmine = 1\n")
broken = library.load()
assert broken.issues == [] and "has a mistake" in broken.problem and "needs a look" in pages.home(broken, server._status, "")
raw["paper"]["name"] = "Another"
try:
    broken.add(raw)
    raise AssertionError("it should refuse")
except ValueError as exc:
    assert "has a mistake" in str(exc)
assert file.read_text() == "[app\nmine = 1\n"
print("a first visit: nothing prints by itself")

# The same on the pages, by hand.
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sys.exit()
file.unlink(), shutil.rmtree(OUT / "data")
lib.__dict__.update(library.load().__dict__)
server._status.update(said={}, last="", at=None)
desk.changed.set()
time.sleep(1)                                      # (the schedule sees that it's gone)
with sync_playwright() as pw:
    try:
        browser = pw.chromium.launch()
    except Exception:
        sys.exit()
    for size, zone in ((390, 850), "Asia/Tokyo"), ((1200, 800), "Africa/Nairobi"):
        page = browser.new_context(viewport=dict(width=size[0], height=size[1]), timezone_id=zone).new_page()
        page.set_default_timeout(20000)
        page.goto(BASE)
        assert page.get_by_text("OPDS catalog", exact=True).count() == 0 and page.get_by_text("Next out").count() == 0
        page.screenshot(path=str(OUT / f"empty-{size[0]}.png"))
        page.get_by_role("link", name="Add a paper").click()
        page.get_by_role("button", name="Add", exact=True).click()
        page.get_by_text("Add a source to one of your sections first").wait_for()
        page.get_by_role("button", name="Fill with examples").click()
        page.get_by_role("button", name="Add", exact=True).click()
        page.get_by_text("Nothing printed yet").wait_for()
        page.screenshot(path=str(OUT / f"added-{size[0]}.png"), full_page=True)
        time.sleep(1.5)
        assert build.list_editions(lib.issues[0]) == [] and not server._status["running"], "it waits for its day"
        page.get_by_role("button", name="Print now").click()
        page.get_by_text("Printing. This takes a minute or two.").wait_for()
        page.get_by_role("link", name="Back").click()
        page.get_by_text("OPDS catalog", exact=True).wait_for()
        page.screenshot(path=str(OUT / f"printing-{size[0]}.png"), full_page=True)
        page.get_by_role("link", name="Download").wait_for(timeout=60000)            # by itself
        page.screenshot(path=str(OUT / f"printed-{size[0]}.png"), full_page=True)
        assert [c.timezone for c in lib.issues] == [zone] and page.get_by_text("Times are in UTC").count() == 0
        page.get_by_label("Open The Daily").click()
        page.get_by_role("button", name="Open Manage").click(), page.get_by_role("button", name="Delete", exact=True).click(), page.get_by_role("button", name="Delete", exact=True).click()
        page.get_by_text("Add your first paper").wait_for()
        lib.share(timezone="")
print("and on the pages, on a phone and a desktop")
