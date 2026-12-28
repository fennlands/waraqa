"""The username and password in Settings, and the folders that copies can go to.
Run: python tests/test_login.py /tmp/login"""
import base64
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path[:0] = [os.getcwd(), str(Path(__file__).parent)]
import demo

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/login")
at, lib, raw = demo.fresh(OUT)
from waraqa import build, config, login, pages, server

real, server.time = server.time, type("T", (), {"sleep": staticmethod(lambda s: None), "time": time.time})
login.time = server.time
web = ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(lib))
threading.Thread(target=web.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{web.server_port}"


def call(path, body=None, who=None, **headers):
    if who:
        headers["Authorization"] = "Basic " + base64.b64encode(who.encode()).decode()
    r = urllib.request.Request(BASE + path, data=None if body is None else json.dumps(body).encode(), headers=headers)
    try:
        with urllib.request.urlopen(r, timeout=20) as a:
            return a.status, a.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


assert call("/")[0] == 200 and "username" not in call("/")[1]
for user, password in (("", "long enough"), ("a:b", "long enough"), ("sam", "short"), ("sam", "")):
    code, text = call("/password", {"on": True, "user": user, "password": password})
    assert code == 400 and not login.on(), (user, text)
assert call("/password", {"on": True, "user": "sam", "password": "sésame, ouvre"}, Origin="http://evil.example")[0] == 403 and not login.on()
assert call("/password", {"on": True, "user": " sam ", "password": "sésame, ouvre"})[0] == 200
file = OUT / "data" / "login.json"
assert oct(file.stat().st_mode)[-3:] == "600" and "ouvre" not in file.read_text() and "ouvre" not in lib.file.read_text()

# Everything asks for it now: the pages, the catalog, the files, and every change.
name = build.list_editions(lib.get("daily"))
for path in ("/", "/opds", "/settings", "/settings/file", "/report", "/issue/daily", "/fonts/Cardo-Bold.ttf"):
    assert call(path)[0] == 401 and call(path, who="sam:wrong one")[0] == 401 and call(path, who="Sam:sésame, ouvre")[0] == 401, path
    assert call(path, who="sam:sésame, ouvre")[0] == 200, path
for path, body in (("/password", {"on": False}), ("/settings", {"timezone": "UTC"}), ("/issue/daily/delete", {})):
    assert call(path, body)[0] == 401
assert call("/", Authorization="Basic ???")[0] == 401 and call("/", Authorization="Bearer x")[0] == 401
home = call("/", who="sam:sésame, ouvre")[1]
assert "It also needs your username and password" in home
started = time.time()
for _ in range(20):
    call("/", who="sam:sésame, ouvre")
assert time.time() - started < 10, "the slow check runs once"
login._known.clear()                                # as after a restart
assert call("/", who="sam:sésame, ouvre")[0] == 200

# A new password ends the old one. A file that's been spoiled stays locked. Turning it off opens it again.
# Changing it or turning it off takes the current password too, even in a browser that's signed in already.
me = "sam:sésame, ouvre"
for body in ({"on": True, "user": "sam", "password": "another one"}, {"on": False}, {"on": True, "user": "eve", "password": ""}):
    for old, words in (({}, "old password first"), ({"old": "wrong one"}, "isn't your old")):
        code, text = call("/password", {**body, **old}, who=me)
        assert code == 400 and words in text and call("/", who=me)[0] == 200 and call("/")[0] == 401, (body, text)
assert call("/password", {"on": True, "user": "sam", "password": "", "old": "sésame, ouvre"}, who=me)[0] == 400, "nothing new"
assert call("/password", {"on": True, "user": "eve", "password": "", "old": "sésame, ouvre"}, who=me)[0] == 200
assert call("/", who=me)[0] == 401 and call("/", who="eve:sésame, ouvre")[0] == 200, "only the username"
assert call("/password", {"on": True, "user": "sam", "password": "another one", "old": "sésame, ouvre"}, who="eve:sésame, ouvre")[0] == 200
assert call("/", who="sam:sésame, ouvre")[0] == 401 and call("/", who="sam:another one")[0] == 200
kept = file.read_text()
file.write_text("{")
assert call("/")[0] == 401 and call("/", who=":")[0] == 401 and call("/", who="sam:another one")[0] == 401
file.write_text(kept)
assert call("/password", {"on": False, "old": "another one"}, who="sam:another one")[0] == 200 and not file.exists() and call("/")[0] == 200

# One that's set in the stack comes first, with any name, and isn't changed from the page.
os.environ["WARAQA_PASSWORD"] = "stack"
assert call("/")[0] == 401 and call("/", who="anyone:stack")[0] == 200
assert call("/password", {"on": True, "user": "sam", "password": "another one"}, who="x:stack")[0] == 400
assert "with any username" in call("/", who="x:stack")[1]
del os.environ["WARAQA_PASSWORD"]

# Folders for copies: whichever are connected in the stack, under any name.
books, shut = OUT / "books", OUT / "shut"
books.mkdir(), shut.mkdir()
mounts = OUT / "mounts"
mounts.write_text("".join(f"1 2 8:1 / {p} rw - ext4 /dev/sda1 rw\n" for p in ("/", "/proc", "/etc/hosts", OUT / "data", books, OUT / "gone")))
was, exists = pages.MOUNTS, os.path.exists
pages.MOUNTS = str(mounts)
os.path.exists = lambda p: p == "/.dockerenv" or exists(p)
system = [f["path"] for f in pages.folders()]
if str(OUT).startswith("/tmp"):                     # (/tmp itself is never offered)
    assert str(books) not in system
    import re
    source = Path(pages.__file__).read_text(encoding="utf-8")
    pages.os = type("O", (), {"path": os.path, "access": staticmethod(os.access), "W_OK": os.W_OK, "environ": os.environ})
    exec(compile(re.search(r"def folders\(\).*?\n\n\n", source, re.S)[0].replace('"tmp", ', ""), "folders", "exec"), pages.__dict__)
assert pages.folders() == [{"path": str(books), "ready": True}], pages.folders()
assert call("/settings", {"timezone": "UTC", "copies": "/etc"})[0] == 400
assert call("/settings", {"timezone": "UTC", "copies": str(books)})[0] == 200 and lib.get("daily").extra_output_dir == str(books)
server.run_build(lib.get("daily"))
assert len(list(books.glob("*.epub"))) == 1, "and a copy goes there"
os.path.exists, pages.MOUNTS = exists, was
assert call("/settings", {"timezone": "UTC", "copies": str(books)})[0] == 200, "the one in use can stay when it's away"
assert call("/settings", {"timezone": "UTC", "copies": ""})[0] == 200 and lib.get("daily").extra_output_dir == ""
print("the password and the folders: all checks passed")
