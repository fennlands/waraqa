"""What a new user does: open Waraqa, add a daily with the examples in it, and press Print now for a first issue.
Run against one that's just been installed: python tests/first_visit.py http://localhost:8423 (GitHub does, in check.yml)."""
import json
import re
import sys
import time
import urllib.request

BASE = sys.argv[1].rstrip("/")


def call(path, body=None):
    request = urllib.request.Request(BASE + path, data=None if body is None else json.dumps(body).encode())
    with urllib.request.urlopen(request, timeout=60) as r:
        return r.read().decode()


for _ in range(60):
    try:
        home = call("/")
        break
    except OSError:
        time.sleep(2)
else:
    raise SystemExit("it never came up")
assert "Add your first paper" in home and "Printing" not in home and "/opds" not in home, "nothing prints by itself"
data = json.loads(re.search(r'id="data">(.*?)</script>', call("/add"), re.S)[1])
daily = next(t for t in data["templates"] if t["id"] == "daily")
every = [s for some in data["suggestions"].values() for s in some]
paper = {**daily["raw"], "paper": {**daily["raw"]["paper"], "name": daily["names"]["en"]}}
for sec in paper["section"]:
    assert sec["source"] == []
    sec["source"] = [s for name in data["examples"][sec["name"]] for s in every if s["name"] == name and s.get("lang", "en") == "en"]
answer = json.loads(call("/add", {"settings": paper, "zone": "Europe/London"}))
assert answer["ok"], answer
print("added:", [s["name"] for sec in paper["section"] for s in sec["source"]])
assert answer["go"] == "/issue/" + answer["id"]
time.sleep(3)
assert ".epub" not in call("/opds") and "Next: " in call("/"), "it waits for its day"
assert "Print now" in call(answer["go"]) and json.loads(call(answer["go"] + "/print", {}))["ok"]
for _ in range(100):
    if ".epub" in call("/opds"):
        break
    time.sleep(5)
else:
    raise SystemExit(re.sub(r"<[^>]+>", " ", call("/report"))[-3000:])
home = call("/")
assert "at 07:00</p>" in home and "Download" in home and "choose your time zone" not in home
print("the first issue is printed")
