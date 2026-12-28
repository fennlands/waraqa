"""The settings page's server side: saving, refusing mistakes, finding feeds, password.
Run: python tests/test_settings.py /tmp/settings"""
import base64
import json
import os
import shutil
import sys
import threading
import tomllib
import urllib.error
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, os.getcwd())
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/settings")
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
os.environ.update(WARAQA_CONFIG=str(OUT / "config.toml"), WARAQA_DATA=str(OUT / "data"))
shutil.copy("config.example.toml", OUT / "config.toml")
os.environ.pop("WARAQA_PASSWORD", None)
os.environ.pop("TZ", None)
from waraqa import config, library, schedule, server

lib = library.load()
cfg = lib.issues[0]
assert cfg.timezone == "UTC" and not cfg.timezone_set
assert (cfg.name, cfg.language, cfg.second_language, cfg.alt_name) == ("The Daily", "en", "", ""), "a new paper has one language"
# Files from before there were language settings mean what they always meant.
old = lambda **k: [config.settle_languages(k).get(x) for x in ("language", "second_language", "alt_name")]
assert old(name="The Daily") == ["en", "ar", "الصحيفة"] and old(name="The Daily", alt_name="") == ["en", "", ""]
assert old(name="صباح", alt_name="Morning") == ["ar", "en", "Morning"] and old(alt_name="", lead_lang="ar") == ["en", "ar", ""]
assert old(language="ar", second_language="", alt_name="") == ["ar", "", ""]
web = ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(lib))
threading.Thread(target=web.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{web.server_port}"
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def call(path, data=None, **headers):
    req = urllib.request.Request(BASE + path, data=data if data is None else data.encode(),
                                 headers={k.replace("_", "-"): v for k, v in headers.items()})
    try:
        with opener.open(req) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()


raw = lambda: tomllib.loads((OUT / "config.toml").read_text(encoding="utf-8"))
for p in ("/", "/opds", "/settings", "/settings/file", "/fonts/Cardo-Bold.ttf", "/sample-cover.jpg"):
    assert call(p)[0] == 200, p
for p in ("/fonts/..%2f..%2fconfig.example.toml", "/editions/..%2fseen.json", "/why/..%2f..%2fx", "/nothing"):
    assert call(p)[0] == 404, p

# Saving changes what's running, keeps every other setting, and survives awkward text.
new = raw()
new["paper"].update(name='Morning "Post" \\ </script> صباح', timezone="Asia/Tokyo", ready_by="06:15")
new["section"][0]["source"][0]["later_version_setting"] = 3
assert call("/settings", json.dumps({"timezone": "Asia/Tokyo"}))[0] == 200
code, body = call("/issue/daily/edit", json.dumps({"settings": new}))
assert code == 200, body
assert raw() == new and cfg.timezone == "Asia/Tokyo" and cfg.name == new["paper"]["name"]
assert (OUT / "config.toml.bak").exists()
assert "</script> صباح" not in call("/issue/daily/edit")[1] + call("/issue/daily")[1] + call("/")[1], "text from the settings can't break out of the page"

# Mistakes are refused in plain words, and nothing changes.
def refused(change, words):
    bad = json.loads(json.dumps(new))
    change(bad)
    code, body = call("/issue/daily/edit", json.dumps({"settings": bad}))
    assert code == 400 and words in body, (code, body)
    assert raw() == new
src = lambda r: r["section"][0]["source"][0]
code, body = call("/settings", json.dumps({"timezone": "Mars/Base"}))
assert code == 400 and "time zone" in body and raw() == new
refused(lambda r: r["paper"].update(ready_by="25:00"), "07:00")
refused(lambda r: r["paper"].update(reading_minutes="lots"), "whole number")
refused(lambda r: r["paper"].update(weight_editors=0, weight_coverage=0, weight_fresh=0), "At least one")
refused(lambda r: r["paper"].update(language="xx"), "English and Arabic")
refused(lambda r: r["paper"].update(second_language="en"), "the same")
refused(lambda r: r.update(section=[]), "at least one source")
refused(lambda r: src(r).update(url="file:///etc/passwd"), "http")
refused(lambda r: src(r).update(name="Axios"), "two sources")
refused(lambda r: src(r).update(link_pattern="("), "pattern")
refused(lambda r: r["section"].append({"name": "World"}), "two sections")
assert call("/issue/daily/edit", "[1]")[0] == 400 and call("/issue/daily/edit", "{")[0] == 400
assert call("/settings/file", "config=%5Bpaper")[0] == 400 and raw() == new

# "feed" prints what the feed carries and never opens the article's page.
from types import SimpleNamespace as NS
from waraqa import feeds, plan
def no_page(*a, **k):
    raise SystemExit("an article's page was fetched")
real, feeds.get = feeds.get, no_page
for mode in ("feed", "never"):
    assert plan._fill(NS(body="", source=NS(fulltext=mode, kind="feed"), link="http://x.test")).body == ""
feeds.get = real

# Every suggestion is something the settings accept, and none is offered twice.
from waraqa import suggestions
every = json.loads(json.dumps(sum(suggestions.SOURCES.values(), []) + suggestions.COMPARE))
full = {s["name"] for v in suggestions.SOURCES.values() for s in v if s.get("fulltext") != "never"}
assert {"The Conversation", "ProPublica", "The Intercept"} <= full and not full & {"BBC News", "The Guardian", "TechCrunch", "Al Jazeera Arabic", "NPR"}, \
    "full articles only where the publisher is fine with it"
import tomllib as _t
start = _t.loads((config.APP / "config.example.toml").read_text(encoding="utf-8"))
modes = {s["name"]: s.get("fulltext") for v in suggestions.SOURCES.values() for s in v}
assert all(modes[s["name"]] == s.get("fulltext") for sec in start["section"] for s in sec["source"]), "and in the starting paper"
assert len({s["url"] for s in every}) == len({s["name"] for s in every}) == len(every)
assert not config.problems({"section": [{"name": k, "source": v} for k, v in suggestions.SOURCES.items()], "signal": suggestions.COMPARE})

# Another website open in the same browser can't change anything.
assert call("/issue/daily/edit", json.dumps({"settings": new}), Origin="http://evil.example")[0] == 403
assert call("/issue/daily/print", "", Origin="null")[0] == 403
assert call("/issue/daily/edit", json.dumps({"settings": new}), Origin=BASE)[0] == 200

# Find: a website that announces its feed, a feed itself, and nothing useful.
class Site(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass
    def do_GET(self):
        if self.path == "/refused":
            return self.send_error(403)
        feed = ('<?xml version="1.0"?><rss version="2.0"><channel><title>Sample Site</title>' + "".join(
            f"<item><title>Headline number {i}</title><link>http://x.test/{i}</link></item>" for i in range(5))
            + "</channel></rss>")
        page = '<html><head><link rel="alternate" type="application/rss+xml" href="/feed"></head><body>Hi</body></html>'
        body = {"/feed": feed, "/": page}.get(self.path, "<html><body>Plain</body></html>").encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
site = ThreadingHTTPServer(("127.0.0.1", 0), Site)
threading.Thread(target=site.serve_forever, daemon=True).start()
SITE = f"http://127.0.0.1:{site.server_port}"
os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1"
find = lambda a: json.loads(call("/find", json.dumps({"address": a}))[1])
for a in (SITE + "/", SITE + "/feed"):
    r = find(a)
    assert r["ok"] and r["url"] == SITE + "/feed" and r["name"] == "Sample Site" and r["count"] == 5, r
assert not find(SITE + "/plain")["ok"] and "refuses" in find(SITE + "/refused")["error"]
assert not find("file:///etc/passwd")["ok"] and not find("")["ok"]

# The password.
os.environ["WARAQA_PASSWORD"] = "sesame"
key = lambda p: "Basic " + base64.b64encode(f"anyone:{p}".encode()).decode()
assert call("/")[0] == 401 and call("/opds")[0] == 401 and call("/settings", "{}")[0] == 401
assert call("/", Authorization=key("wrong"))[0] == 401 and call("/", Authorization=key("sesame"))[0] == 200
del os.environ["WARAQA_PASSWORD"]

# The schedule: the next print follows the time and place chosen.
at = datetime(2026, 1, 5, 12, 0, tzinfo=timezone.utc)            # 21:00 in Tokyo
assert f"{schedule.next_run(cfg, at):%d %H:%M}" == "06 05:55", schedule.next_run(cfg, at)
cfg.ready_by = "00:10"
assert f"{schedule.next_run(cfg, at):%d %H:%M}" == "05 23:50", schedule.next_run(cfg, at)
print("settings: all checks passed")
