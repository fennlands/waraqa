"""When things go wrong: slow or huge sites, crashes mid-print, broken settings files, a missed morning.
Run: python tests/test_trouble.py /tmp/trouble"""
import os
import shutil
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, os.getcwd())
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/trouble")
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
os.environ.update(WARAQA_CONFIG=str(OUT / "config.toml"), WARAQA_DATA=str(OUT / "data"), NO_PROXY="127.0.0.1", no_proxy="127.0.0.1")
shutil.copy("config.example.toml", OUT / "config.toml")
os.environ.pop("WARAQA_PASSWORD", None)
from waraqa import build, config, epub, feeds, library, plan, schedule, server


# A site that sends a byte at a time, for ever; and one that sends far too much.
def site(send):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen(5)

    def serve():
        while True:
            c, _ = s.accept()
            c.recv(2000)
            c.sendall(b"HTTP/1.1 200 OK\r\n\r\n")
            threading.Thread(target=send, args=(c,), daemon=True).start()
    threading.Thread(target=serve, daemon=True).start()
    return f"http://127.0.0.1:{s.getsockname()[1]}/"


def forever(piece, pause):
    def send(c):
        try:
            while True:
                c.sendall(piece)
                time.sleep(pause)
        except OSError:
            pass
    return send


began = time.time()
for url, error in ((site(forever(b"x", 0.2)), feeds.TooSlow), (site(forever(b"x" * 65536, 0)), feeds.TooBig)):
    try:
        feeds.MOST = 5 * 1024 * 1024
        feeds.get(url, timeout=1)
        raise SystemExit("should have given up")
    except error:
        pass
assert time.time() - began < 12

# A crash while drawing the new issue leaves today's in place.
lib = library.load()
cfg = lib.issues[0]
day = build.today_str(cfg)
old = build.editions_dir(cfg) / f"the-daily-{day}-no1.epub"
old.parent.mkdir(parents=True)
old.write_bytes(b"today")
real = plan.build_plan, epub.write
plan.build_plan = lambda *a, **k: plan.Edition(date=datetime.now(timezone.utc), number=1, articles=[object()])


def crash(*a):
    raise RuntimeError("drawing failed")


epub.write = crash
assert server.run_build(cfg) is False and old.read_bytes() == b"today" and "drawing failed" in server._status["last"]
plan.build_plan, epub.write = real

# A morning without internet is tried again, and stops once there's an issue.
old.unlink()
(cfg.data_dir / "since").write_text((datetime.now(timezone.utc) - timedelta(days=9)).isoformat())
tries, clock = [], [datetime.now(timezone.utc).replace(hour=12)]        # well away from the next morning's print
desk = schedule.Scheduler(lambda: [cfg], lambda c: tries.append(clock[0]) or len(tries) == 3)
desk.now = lambda: clock[0]
for _ in range(60):
    desk.tick()
    clock[0] += timedelta(minutes=1)
assert [round((b - a).total_seconds() / 60) for a, b in zip(tries, tries[1:])] == [10, 20], tries

# A slip in a settings file edited by hand: the paper runs on the last good one and says so.
web = ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(lib))
threading.Thread(target=web.serve_forever, daemon=True).start()
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def get(path, method="GET"):
    try:
        with opener.open(urllib.request.Request(f"http://127.0.0.1:{web.server_port}{path}", method=method)) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()


good = (OUT / "config.toml").read_text(encoding="utf-8")
config.save(good.replace("reading_minutes = 30 ", "reading_minutes = 45 "))
config.save((OUT / "config.toml").read_text(encoding="utf-8"))
(OUT / "config.toml").write_text("[paper\n")
assert get("/settings")[0] == 200 and "has a mistake" in get("/settings")[1]
again = config.load()
assert again.problem and again.reading_minutes == 45
assert "needs a look" in get("/")[1] and "config.toml has a mistake" in get("/report")[1]
assert get("/opds", "HEAD") == (200, "")
mark = lambda: get("/")[1].split('data-now="')[1].split('"')[0]
before = mark()
assert mark() == before, "an open page watches for a new issue"
server._status["running"] = True
assert mark() != before
server._status["running"] = False
assert mark() == before
server.pages.home = crash
assert get("/")[0] == 500, "a bug gives a message, not a dead page"
print("trouble: all checks passed")
