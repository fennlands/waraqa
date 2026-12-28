"""The home page's order: yours, with paused papers at the end. Run: python tests/test_home_order.py /tmp/home"""
import os
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path[:0] = [os.getcwd(), str(Path(__file__).parent)]
import demo

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/home")
at, lib, raw = demo.fresh(OUT)
for name in ("Second", "Third"):
    lib.add({**raw, "paper": {**raw["paper"], "name": name}})
from waraqa import build, pages, server
shown = lambda: [c.name for c in sorted(lib.issues, key=lambda c: pages.home(lib, server._status, "x").index(f'aria-label="Open {c.name}"'))]
assert shown() == ["The Daily", "Second", "Third"], shown()
lib.pause("daily", True)
assert shown() == ["Second", "Third", "The Daily"] and lib.issues[0].id == "daily", shown()
lib.pause("daily", False)
assert shown() == ["The Daily", "Second", "Third"], shown()
server._status["said"]["daily"] = "No stories could be read."
page = pages.home(lib, server._status, "x")
assert page.index("Next: ") < page.index(">Edit<") < page.index("No stories could be read."), "why it failed goes under the links"

# A new size counts when it's printed again. When nothing can be printed, the one from before stays, and it says so.
from PIL import Image
size = lambda c: Image.open(build.list_editions(c)[0][0].with_suffix(".jpg")).size
SIZES = ("1404x1872", "1000x2200", "1404x1620")
for c in lib.issues:
    assert server.run_build(c, by_hand=True) and size(c) == (1404, 1872)
for c, new in zip(lib.issues, SIZES):
    r = lib.paper(c.id)
    r["paper"]["screen"] = new
    lib.change(c.id, r)
get = demo.Site.do_GET


def refuse(self):                                    # the feeds are there, and every article is refused
    if self.path.endswith("/feed"):
        return get(self)
    self.send_response(429), self.end_headers()


demo.Site.do_GET = refuse
tall = lib.issues[1]
assert not server.run_build(tall, by_hand=True) and size(tall) == (1404, 1872)
assert server._status["said"][tall.id] == server.NOTHING + server.KEPT and not pages.said(tall, server._status)[1]
demo.Site.do_GET = get
for c, new in zip(lib.issues, SIZES):
    assert server.run_build(c, by_hand=True) and "x".join(map(str, size(c))) == new
    assert server._status["said"][c.id] == ""

# Covers of any shape: each stands on its name, and the names, dates and links are level.
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None
if sync_playwright:
    web = ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(lib))
    threading.Thread(target=web.serve_forever, daemon=True).start()
    with sync_playwright() as pw:
        page = pw.chromium.launch().new_page(viewport={"width": 1000, "height": 620}, device_scale_factor=2)
        page.goto(f"http://127.0.0.1:{web.server_port}")
        page.wait_for_load_state("networkidle")
        box = lambda what: page.evaluate("s => [...document.querySelectorAll(s)].map(e => { const r = e.getBoundingClientRect(); return [r.width, r.height, r.bottom, r.top].map(Math.round) })", what)
        page.screenshot(path=str(OUT / "shapes.png"))
        covers = box(".cover img")
        usual, narrow, low = covers
        assert len({c[2] for c in covers}) == 1 and all(len({b[3] for b in box(s)}) == 1 for s in (".issue h3", ".issue .soft", ".does")), covers
        assert abs(narrow[1] - usual[1]) <= 1 and narrow[0] < usual[0] * .7 and low[0] == usual[0] and low[1] < usual[1], covers
        assert abs(narrow[1] / narrow[0] - 2.2) < .05 and abs(low[1] / low[0] - 1620 / 1404) < .02, "never stretched"
        # A size that can't be printed is refused with what to do about it, and nothing's saved. One from an older
        # version, typed the wrong way round, is shown the way it prints.
        edit = f"http://127.0.0.1:{web.server_port}/issue/{tall.id}/edit"
        page.goto(edit)
        page.get_by_label("Change Reading").click()
        w, h = page.get_by_label("Width in pixels"), page.get_by_label("Height in pixels")
        for a, b, words in (("1000", "500", "a screen 1000 wide should be at least 1150 high."), ("400", "500", "width should be at least 480 pixels."),
                            ("1000", "2500", "A screen 1000 wide can be up to 2400 high."), ("2700", "3500", "width can be up to 2600"), ("", "900", "Give the screen’s width and height")):
            w.fill(a), h.fill(b), h.blur()
            page.get_by_text(words).wait_for()
            page.get_by_role("button", name="Save", exact=True).click()
            assert page.get_by_text(words).count() == 1 and lib.get(tall.id).screen == "1000x2200" and page.url == edit
            page.screenshot(path=str(OUT / f"size-{a or 'none'}.png"))
        w.fill("1000"), h.fill("1150"), h.blur()
        assert page.locator(".bad").count() == 0
        page.get_by_role("button", name="Save", exact=True).click()
        page.wait_for_url(lambda u: not u.endswith("/edit"))
        assert lib.get(tall.id).screen == "1000x1150"
        r = lib.paper(tall.id)
        r["paper"]["screen"] = "1000x500"
        lib.change(tall.id, r)
        page.goto(edit)
        page.get_by_text("500 × 1000").wait_for()
        r["paper"]["screen"] = "1000x2200"
        lib.change(tall.id, r)
        page.goto(f"http://127.0.0.1:{web.server_port}")
        page.wait_for_load_state("networkidle")
        page.set_viewport_size({"width": 390, "height": 900})
        assert {c[0] for c in box(".cover img")} == {128}, "on a phone each keeps its shape"
        page.screenshot(path=str(OUT / "shapes-phone.png"))
print("home order: all checks passed")
