"""What was left out: every reason in plain words, and issues printed by earlier versions."""
import json
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.dirname(__file__))
import demo

out = Path(sys.argv[1])
at, lib, raw = demo.fresh(out)
from waraqa import build, config, library, pages, plan, server

says = {
    "not printed · same story as Tide": "Same story as in Tide", "not printed · same event as Tide: A thing: another": "Same story as in Tide",
    "not printed · already covered: The flood · day two": "Already covered by “\u2068The flood · day two\u2069”", "not printed · in another of your issues": "Printed in another of your papers",
    "skipped · “quiz” in title": "You leave out “quiz”", "left out · Video and audio": "You leave out video and audio", "left out · trams": "You leave out “trams”",
    "left out · doesn't mention cities": "Doesn’t mention cities", "not printed · headlines only": "Gives only headlines", "not printed · no full text, or very short": "No full text, or very short",
    "not printed · short (80 words)": "Too short, 80 words", "not printed · too long (27 min)": "Too long, 27 minutes", "not printed · not on your shortlist": "You didn’t pick it",
    "not printed · source limit reached": "Its source had enough", "not printed · article limit reached": "The issue had enough articles", "not printed · its section's time is used": "No reading time left in its section",
    "not printed · section full": "Its section had enough", "not printed · reading time full": "No reading time left", "in brief · section full": "Printed as a headline",
    "not printed · lower score": "Others scored higher", "not printed": "Others scored higher", "": "Others scored higher"}
for note, plain in says.items():
    assert plan.plain_left(note) == plain, (note, plan.plain_left(note))
# No reason in the engine without words of its own.
import re
used = re.findall(r'"not printed · ([^"{]+)', Path(plan.__file__).read_text())
assert used and all(plan.plain_left("not printed · " + u) != "Others scored higher" or u == "lower score" for u in used), used

daily = lib.get("daily")
server.run_build(daily)
path, day, n = build.list_editions(daily)[0]
data = lambda: json.loads(pages.left_out(daily, day).split('id="data">')[1].split("</script>")[0])
d = data()
assert [s["title"] for s in d["sections"]] == ["World", "Politics", "Nature"] and d["when"].endswith("issue 1") and d["back"] == f"/issue/daily/{day}", d
report = json.loads(build.why_path(path).read_text())
assert "compare" not in report
for sec, was in zip(d["sections"], report["sections"]):
    for x, r in zip(sec["sources"], was["sources"]):
        assert x["more"] >= 0 and x["sum"] == f"{r['printed']} of {r['new']} new stories printed", x
        printed = {i["title"] for i in r["items"] if i["printed"]}
        assert not printed & {s["title"] for s in x["stories"]} and all(s["why"] for s in x["stories"]), "only what was left out"
        assert r["new"] == r["printed"] + len([i for i in r["items"] if not i["printed"] and i["score"] is not None]) + x["more"]

# Feeds that failed or refused say so; ones it only compares with too. One new story isn't "1 new stories".
report["failed"], report["refused"] = ["The Lantern (HTTP 500)", "AP (timed out)"], {"Global Voices": "feed", "Reuters": "feed"}
report["sections"][0]["sources"][1]["failed"] = True
report["sections"][1]["sources"][0].update(new=1, printed=1)
report["sections"][2]["sources"][0].update(new=0, printed=0, items=[])
report["sections"][2]["sources"][1]["saved"] = True
build.why_path(path).write_text(json.dumps(report))
d = data()
sums = [[x["name"] + ": " + x["sum"] for x in s["sources"]] for s in d["sections"]]
assert sums[0] == ["Global Voices: Refused its feed, so only headlines", "The Lantern: Couldn’t be read, HTTP 500"], sums
assert sums[1] == ["The Conversation: 1 of 1 new story printed"] and sums[2][0] == "Mongabay: Nothing new" and "saved articles printed" in sums[2][1], sums
assert d["sections"][3] == {"title": "Compared with", "sources": [{"name": "AP", "sum": "Couldn’t be read", "stories": [], "more": 0, "ranked": True}, {"name": "Reuters", "sum": "Refused its feed", "stories": [], "more": 0, "ranked": True}]}

# An issue from an earlier version has only the notes, with numbers after them, and maybe the comparison.
for sec in report["sections"]:
    for x in sec["sources"]:
        x.pop("saved", None)
        for i in x["items"]:
            i.pop("why", None)
report["sections"][1]["sources"][0]["items"] = [{"score": .4, "title": "A", "lang": "en", "link": "javascript:x", "printed": False, "note": "not printed · already covered: The flood · #3 · 2 outlets · 5 h"}]
report["compare"] = {}
build.why_path(path).write_text(json.dumps(report))
assert data()["sections"][1]["sources"][0]["stories"] == [{"title": "A", "link": "", "why": "Already covered by “\u2068The flood\u2069”"}]
build.why_path(path).unlink()
assert pages.left_out(daily, day) is None and pages.left_out(daily, "2020-01-01") is None and pages.left_out(daily, "x") is None

# A name from before the limit keeps working, and so does saving the paper.
long = "The Cities and Buildings Monthly Review"
raw["paper"]["name"] = long
assert not config.problems(raw) and len(long) > config.NAME_MOST
