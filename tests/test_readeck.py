"""Readeck, as an issue with a section for each label and as one source of an issue; and it's never written to.
Run: python tests/test_readeck.py /tmp/readeck"""
import json
import os
import sys
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path[:0] = [os.getcwd(), str(Path(__file__).parent)]
import demo

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/readeck")
for k in ("READECK_URL", "READECK_TOKEN"):
    os.environ.pop(k, None)
at, lib, raw = demo.fresh(OUT)
from waraqa import build, plan, readeck

here = demo.saved()
for address, token, words in ((here, "wrong", "didn't accept"), ("127.0.0.1:1", "x", "Nothing answered"), (f"{at}/tide", "x", "isn't Readeck"), ("", "", "needs the address")):
    try:
        readeck.connect(address, token)
        raise SystemExit(f"connected with {address} {token}")
    except ValueError as exc:
        assert words in str(exc), exc
    assert not readeck.connected()
readeck.connect(here + "/", " secret ")
assert readeck.connection() == (here, "secret") and (OUT / "data/readeck.json").stat().st_mode & 0o77 == 0
assert "secret" not in (OUT / "config.toml").read_text() and readeck.labels() == ["Design", "Food", "History", "Travel"]

saved = lambda **k: {"paper": {"name": "Saved", "language": "en", "every": "week", "weekdays": ["friday"], "sections_from": "readeck", **k}, "section": [], "signal": []}
cfg = lib.add(saved(labels=["History", "Other", "Design"], labels_out=["Travel"], article_limit=3))
now = datetime.now(timezone.utc)
names = lambda ed: [(s.section, s.title) for s in ed.articles]
ed = plan.build_plan(cfg, 1, now)
# The newest three with text; your order of sections, new labels after it; "history" and "History" are one label.
assert sorted(names(ed)) == [("Design", "A chair, forty years later"), ("Design", "The bench that everyone moves"), ("History", "The clerk who drew maps")], names(ed)
assert [s.name for s in ed.sections] == ["History", "Design"] and [s.title for s in ed.briefs] == ["A video about soup"]
assert ed.lead.image and ed.articles[0] is ed.lead and ed.report["stories"][0]["why"].startswith("You saved it on")
p = build.build(cfg)
text = "".join(zipfile.ZipFile(p).read(n).decode() for n in zipfile.ZipFile(p).namelist() if n.endswith("xhtml"))
assert "Saved Site" in text and "Already finished" not in text and "elsewhere.test" not in text
# Printed again the same day: the same ones. The next issue: what didn't fit, and nothing twice.
assert sorted(names(plan.build_plan(cfg, 1, now, ignore_day=build.today_str(cfg)))) == sorted(names(ed))
later = plan.build_plan(cfg, 2, now + timedelta(days=7))
assert sorted(names(later)) == [("Food", "Bread without a clock"), ("History", "Letters nobody sent"), ("Other", "What the tide leaves")], names(later)
assert [s.name for s in later.sections] == ["History", "Other", "Food"]


def with_(**k):
    raw = lib.paper(cfg.id)
    raw["paper"] |= {"readeck_saved": "last", "readeck_unread": True, "readeck_first": "newest", "labels_out": [], "article_limit": 0, **k}
    lib.change(cfg.id, raw)
    return {t for _, t in names(plan.build_plan(cfg, 1, now, ignore_day=build.today_str(cfg)))}


assert "An old saved walk" not in with_() and "An old saved walk" in with_(readeck_saved="any") and "An old saved walk" in with_(readeck_saved="days", readeck_days=30)
assert "Already finished" not in with_() and "Already finished" in with_(readeck_unread=False)
assert with_(readeck_saved="any", readeck_first="oldest", article_limit=1) == {"An old saved walk"}
assert not {"Bread without a clock"} & with_(labels_out=["Food"])

# As one source beside others.
raw["section"][0]["source"].append({"name": "Readeck", "kind": "readeck", "labels": ["Design"], "max": 5})
raw["paper"]["reading_minutes"] = 200
lib.change("daily", raw)
daily = lib.get("daily")
ed = plan.build_plan(daily, 1, now)
mine = [s for s in ed.articles if s.source.name == "Readeck"]
assert {s.title for s in mine} == {"The bench that everyone moves"} and mine[0].outlet == "Saved Site" and mine[0].section == "World", [s.title for s in mine]
assert build.build(daily)

# It's away: the issue isn't printed without it, and says why; as a source, the others still print.
readeck.disconnect()
assert not readeck.connected()
try:
    plan.build_plan(cfg, 3, now)
    raise SystemExit("printed without Readeck")
except RuntimeError as exc:
    assert "Connect it in Settings" in str(exc)
ed = plan.build_plan(daily, 2, now, ignore_day=build.today_str(daily))
assert ed.articles and "Readeck" in ed.failed
assert all(a.startswith(("/api/bookmarks", "/bm/")) for a in demo.Saved.asked)
print("readeck: all checks passed")
