"""Sites that refuse: their feed is looked for in the usual places, a source that starts refusing gives headlines
instead of vanishing, Edit says so, and a source can be given another name than Waraqa's.
Run: python tests/test_introduce.py /tmp/introduce"""
import json
import os
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path[:0] = [os.getcwd(), str(Path(__file__).parent)]
import demo

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/introduce")
at, lib, raw = demo.fresh(OUT)
from waraqa import check, config, feeds, pages, plan, server

rules, asked = {}, []                    # outlet -> what it refuses to Waraqa: "home", "feed", "articles"
plain = demo.Site if hasattr(demo, "Site") else None


class Door(BaseHTTPRequestHandler):
    """The made-up news, behind a door that some outlets close to Waraqa. "Friend" may come in."""

    def do_GET(self):
        who, path = self.headers.get("User-Agent", ""), self.path
        outlet, _, rest = path.strip("/").partition("/")
        part = "home" if not rest else "feed" if rest.startswith(("feed", "rss")) else "articles"
        asked.append((outlet, part, who))
        if part in rules.get(outlet, ()) and "Friend" not in who:
            return self.send_error(403)
        try:
            body, _ = real(f"{at}{path}")
        except Exception:
            return self.send_error(404)
        if part == "home":                       # its page doesn't say where the feed is
            body = b"<html><body>Hello</body></html>"
        self.send_response(200), self.send_header("Content-Length", str(len(body))), self.end_headers(), self.wfile.write(body.replace(at.encode(), here.encode()))

    def log_message(self, *a):
        pass


web = ThreadingHTTPServer(("127.0.0.1", 0), Door)
threading.Thread(target=web.serve_forever, daemon=True).start()
here, real, google = f"http://127.0.0.1:{web.server_port}", feeds.get, []


def get(url, *a, **k):
    if "news.google." not in url:
        return real(url, *a, **k)
    google.append(url)
    items = "".join(f"<item><title>Headline number {n} about the {w} - Tide</title><link>https://news.google.com/a/{n}</link></item>"
                    for n, w in enumerate("harbour orchard bridge library market tunnel".split()))
    return f"<rss><channel>{items}</channel></rss>".encode(), url


feeds.get = get
usual, check.USUAL = check.USUAL, ("rss.xml", "feed/")

# Adding: the page refuses, or doesn't say where the feed is, but the feed is in a usual place beside it.
for closed in (["home"], []):
    rules["tide"] = closed
    r = check.find(f"{here}/tide")
    assert r["ok"] and r["url"] == f"{here}/tide/feed/" and not r.get("headlines") and not google, r
# Everything refuses: headlines through Google News, and it says which it is. With a name it knows, it opens.
rules["tide"] = ["home", "feed", "articles"]
r = check.find(f"{here}/tide")
assert r["headlines"] and r["refused"] and not r.get("articles") and "news.google" in r["url"] and r["name"] == "Tide", r
r = check.find(f"{here}/tide/feed", "Friend")
assert r["ok"] and r["url"] == f"{here}/tide/feed" and not r.get("refused"), r
assert check.find(f"{here}/tide/feed", "Fri\nend")["ok"] is False
# The feed is open, its articles aren't.
rules["tide"] = ["articles"]
short, plan_words = check._describe, None
check._describe = lambda *a: short(*a) | {"full_text": False}
r = check.find(f"{here}/tide/feed")
assert r["headlines"] and r["articles"] and "/tide/feed" in r["url"], r
check._describe, check.USUAL = short, usual

# Printing: one source starts refusing, another refuses its articles, the third is fine.
paper = json.loads(json.dumps(raw))
paper["paper"].update(name="Morning", second_language="", alt_name="", skip_printed=False)
src = lambda name, where, **k: {"name": name, "url": f"{here}/{where}/feed", **k}
paper["section"] = [{"name": "World", "source": [src("Tide", "tide"), src("Quill", "quill"), src("Harbour", "harbour")]}]
paper["signal"] = []
one = lib.add(paper)
rules.update(tide=["home", "feed", "articles"], quill=["articles"])
entries = plan._entries
plan._entries = lambda s: [(setattr(e, "content", ""), setattr(e, "summary", "A short summary."), e)[2] for e in entries(s)]
server.run_build(one)
state = json.loads((one.data_dir / "refused.json").read_text())
assert {k: v["what"] for k, v in state.items()} == {"Tide": "feed", "Quill": "articles"}, state
from waraqa import build
r = json.loads(build.why_path(build.list_editions(one)[0][0]).read_text())
assert r["refused"] == {"Tide": "feed", "Quill": "articles"} and r["failed"] == [] and r["briefs_by_source"].get("Tide"), r["briefs_by_source"]
assert {s["source"] for s in r["stories"]} == {"Harbour"}
left = pages.left_out(one, build.list_editions(one)[0][1])
assert "Refused its feed, so only headlines" in left and "Refused its articles, so only headlines" in left
said = lambda: json.loads(pages.edit(lib, one, defaults={}).split('id="data">')[1].split("</script>")[0])["refused"]
assert set(said()) == {"Tide", "Quill"}

# Named otherwise, both come in, and only those two are told that name.
given = lib.paper(one.id)
for s in given["section"][0]["source"][:2]:
    s["introduce_as"] = "Friend of the Tide"
lib.change(one.id, given)
asked.clear()
server.run_build(one)
assert said() == {} and any(s.link.startswith(here) for s in plan.build_plan(one, 9, demo.NEWS).articles)
assert {who for o, _, who in asked if o in ("tide", "quill")} == {"Friend of the Tide"}
assert {who for o, _, who in asked if o == "harbour"} == {feeds.UA}, "the others hear Waraqa's own name"
given["section"][0]["source"][0]["introduce_as"] = "a\r\nCookie: x"
assert any("plain letters" in p for p in config.problems(given))

# With no headlines anywhere either, it's a source that failed, as before. An outage isn't a refusal.
given["section"][0]["source"][0]["introduce_as"] = ""
lib.change(one.id, given)
check.GOOGLE, kept = {}, check.GOOGLE
ed = plan.build_plan(one, 10, demo.NEWS)
assert ed.failed == ["Tide"] and "Tide" not in ed.refused
check.GOOGLE = kept
one.sources[0].url = "http://127.0.0.1:1/feed"
feeds.RETRY_WAITS = ()
assert plan.build_plan(one, 11, demo.NEWS).failed == ["Tide"]

# The same for a paper that gathers through the week.
one.sources[0].url = f"{here}/tide/feed"
one.every, one.weekdays = "week", ["friday"]
ed = plan.build_plan(one, 12, demo.NEWS)
assert ed.refused.get("Tide") == "feed" and any(s.source.name == "Tide" for s in ed.briefs), (ed.refused, ed.failed)
print("sites that refuse: all checks passed")
