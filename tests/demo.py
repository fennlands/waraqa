"""Waraqa with a made-up news site behind it, to try the pages on. Run: python tests/demo.py /tmp/demo 8500"""
import io
import json
import os
import random
import shutil
import sys
import threading
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, os.getcwd())
WHO = "A harbour city,The mountain villages,Three small islands,A retired engineer,The last ferry crew,A town library,Two rival bakeries,The night-train company,A school orchestra,The river keepers,An old observatory,The market traders".split(",")
DID = "rethinks its waterfront,are filling up again,share one power line,maps every forgotten path,plans a slower crossing,opens its archive to everyone,agree on a single recipe,adds a carriage for bicycles,learns to play by ear,count the returning fish,finds a comet by accident,rebuild after the flood".split(",")
WORDS = "the people of the town had waited a long while for this day and most of them said it had come too late but nobody wanted to miss it because the river was high and the road was closed so they walked".split()
NEWS = datetime.now(timezone.utc)
# Somewhere it's daytime, whenever the tests run: before 07:00, today's paper would be an early copy.
ZONE = "Africa/Nairobi" if 8 <= (NEWS.hour + 3) % 24 < 22 else "Pacific/Honolulu"
AHEAD = 0                      # days of news after that, for a test that moves the clock


def story(outlet, n):
    r = random.Random(f"{outlet}{n}")
    title = f"{WHO[(hash_(outlet) + n) % 12]} {DID[(hash_(outlet) // 7 + n * 5) % 12]}"
    text = "".join("<p>" + ". ".join(" ".join(r.sample(WORDS, 14)).capitalize() for _ in range(5)) + ".</p>" for _ in range(r.randint(6, 14)))
    return title, text


def hash_(s):
    return sum(ord(c) * (i + 3) for i, c in enumerate(s))


class Site(BaseHTTPRequestHandler):
    def do_GET(self):
        parts, base = self.path.strip("/").split("/"), f"http://127.0.0.1:{self.server.server_port}"
        kind, body = "text/html; charset=utf-8", b""
        if parts[-1] == "feed" and len(parts) > 1 and "nofeed" not in parts:
            items = "".join(f"<item><title>{story(parts[0], n)[0]}</title><link>{base}/{parts[0]}/{n}</link><category>News</category>"
                            f"<pubDate>{format_datetime(NEWS - timedelta(hours=2 * n + 1 if n < 100 else 200 - 2 * n))}</pubDate></item>" for n in [*range(12), *range(100, 100 + 12 * AHEAD)])
            body = f"<rss><channel><title>{parts[0].title()}</title>{items}</channel></rss>".encode()
        elif parts[-1] == "pic.jpg":
            from PIL import Image
            r = random.Random(parts[0] + parts[1])
            im = Image.new("L", (1200, 1500), 225)
            px = Image.linear_gradient("L").resize((1200, 1500))
            im = Image.blend(im, px.rotate(180), 0.5)
            from PIL import ImageDraw
            d = ImageDraw.Draw(im)
            for i in range(5):
                y = 700 + i * 170
                d.polygon([(0, y)] + [(x, y - r.randint(0, 200)) for x in range(0, 1300, 150)] + [(1200, 1500), (0, 1500)], fill=190 - i * 38)
            out = io.BytesIO(); im.save(out, "JPEG"); kind, body = "image/jpeg", out.getvalue()
        elif len(parts) == 2 and parts[1].isdigit():
            title, text = story(parts[0], int(parts[1]))
            body = (f'<html><head><title>{title}</title><meta property="og:image" content="{base}/{parts[0]}/{parts[1]}/pic.jpg"></head>'
                    f"<body><article><h1>{title}</h1>{text}</article></body></html>").encode()
        elif "nofeed" in parts or parts == ["feed"]:
            body = b"<html><body>Nothing here</body></html>"
        else:
            links = "".join(f'<h2><a href="/{parts[0]}/{n}">{story(parts[0], n)[0]}</a></h2>' for n in range(8))
            body = f'<html><head><link rel="alternate" type="application/rss+xml" href="/{parts[0]}/feed"></head><body>{links}</body></html>'.encode()
        self.send_response(200), self.send_header("Content-Type", kind), self.send_header("Content-Length", str(len(body))), self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


# ── a made-up Readeck ──
SAVED = [("Design", "The bench that everyone moves", 1, 0), ("Design", "A chair, forty years later", 2, 0), ("History", "The clerk who drew maps", 2, 30), ("", "What the tide leaves", 3, 0),
         ("Food", "Bread without a clock", 4, 0), ("Design", "Already finished", 2, 100), ("Travel", "An old saved walk", 25, 0), ("Food", "A video about soup", 1, 0), ("history", "Letters nobody sent", 5, 0)]


class Saved(BaseHTTPRequestHandler):
    asked, token = [], "secret"

    def do_GET(self):
        Saved.asked.append(self.path)
        if self.headers.get("Authorization") != f"Bearer {Saved.token}":
            self.send_response(401), self.end_headers()
            return
        path, _, query = self.path.partition("?")
        kind = "application/json"
        if path == "/api/bookmarks":
            rows = [{"id": f"bm{n}", "title": t, "url": f"https://saved.test/{n}", "site_name": "Saved Site", "created": (NEWS - timedelta(days=d)).isoformat(), "lang": "en",
                     "has_article": "video" not in t, "read_progress": read, "is_archived": False, "labels": [label] if label else [], "description": "Why it was worth keeping.",
                     "resources": {"image": {"src": f"http://elsewhere.test/bm/{n}/image.jpg"}} if n % 2 == 0 else {}} for n, (label, t, d, read) in enumerate(SAVED)]
            body = json.dumps(rows if "offset=0" in query or "offset" not in query else []).encode()
        elif path == "/api/bookmarks/labels":
            body = json.dumps([{"name": x, "count": 1} for x in sorted({s[0] for s in SAVED if s[0]})]).encode()
        elif path.endswith("/article"):
            kind, body = "text/html", ("<section>" + story("saved" + path, 1)[1] + "</section>").encode()
        else:
            from PIL import Image
            out = io.BytesIO(); Image.new("L", (1200, 900), 120).save(out, "JPEG"); kind, body = "image/jpeg", out.getvalue()
        self.send_response(200), self.send_header("Content-Type", kind), self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def saved():
    web = ThreadingHTTPServer(("127.0.0.1", 0), Saved)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{web.server_port}"


def site():
    web = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{web.server_port}"


def fresh(out: Path, empty=False):
    """An empty folder, Waraqa pointed at it, and the made-up site. Returns (its address, the engine's library)."""
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    os.environ.update(WARAQA_CONFIG=str(out / "config.toml"), WARAQA_DATA=str(out / "data"), NO_PROXY="127.0.0.1", no_proxy="127.0.0.1")
    os.environ.pop("WARAQA_PASSWORD", None)
    from waraqa import config, feeds, library
    feeds.RETRY_WAITS = ()
    at = site()
    src = lambda name, word, **k: {"name": name, "url": f"{at}/{word}/feed", **k}
    raw = {"paper": {"name": "The Daily", "language": "en", "second_language": "ar", "alt_name": "الصحيفة", "timezone": ZONE, "ready_by": "07:00"},
           "section": [{"name": "World", "name_ar": "العالم", "source": [src("Global Voices", "voices"), src("The Lantern", "lantern")]},
                       {"name": "Politics", "source": [src("The Conversation", "conversation")]},
                       {"name": "Nature", "source": [src("Mongabay", "mongabay", max=1), src("Tide", "tide", fulltext="never")]}],
           "signal": [src("Reuters", "lantern"), src("AP", "voices")]}
    (out / "config.toml").write_text("[app]\ntimezone = \"\"\n" if empty else config.dump(raw), encoding="utf-8")
    return at, library.load(), raw


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/demo")
    _, lib, _ = fresh(out)
    from waraqa import library, server
    os.environ.pop("WARAQA_READY", None)
    lib.share(port=int(sys.argv[2]) if len(sys.argv) > 2 else 8500)
    server.serve(library.load())             # (a port only counts from the start)
