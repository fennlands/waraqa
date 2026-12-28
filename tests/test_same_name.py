"""A source that's also compared with, under the same name; and a problem in one issue doesn't lock the others.
Run: python tests/test_same_name.py /tmp/same"""
import json
import os
import sys
from pathlib import Path

sys.path[:0] = [os.getcwd(), str(Path(__file__).parent)]
import demo

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/same")
at, lib, raw = demo.fresh(OUT)
from waraqa import config, library, plan

feed = lambda name, where: {"name": name, "url": f"{at}/{where}/feed"}
paper = json.loads(json.dumps(raw))
paper["paper"].update(name="Morning", second_language="", alt_name="", skip_printed=False)
paper["section"] = [{"name": "World", "source": [feed("Reuters", "tide"), feed("Other", "quill")]}]
paper["signal"] = [feed("Reuters", "harbour"), feed("AP", "orchard")]
one = lib.add(paper)
assert [s.name for s in one.signals] == ["Reuters", "AP"], "a source and a comparison can share a name"

# Both are read, neither in the other's place, and the paper's own name never counts as someone else's.
ed = plan.build_plan(one, 1, demo.NEWS)
every = ed.articles + ed.briefs
assert any(s.source.name == "Reuters" for s in every)
assert all("/tide/" in s.link for s in every if s.source.name == "Reuters"), [s.link for s in every]
assert all(s.source.name not in getattr(s, "_by", []) for s in every)

# Two sources, or two comparisons, still need names of their own.
for part, where in (("section", lambda r: r["section"][0]["source"]), ("signal", lambda r: r["signal"])):
    wrong = json.loads(json.dumps(paper))
    where(wrong).append(feed("Reuters", "lantern"))
    assert any("two sources called “Reuters”" in p for p in config.problems(wrong)), part

# An older file with a problem in one issue: the others can still be changed, and it can be put right.
bad = lib.raw
next(i for i in bad["issue"] if i["id"] == one.id)["section"][0]["source"].append(feed("Reuters", "lantern"))
lib.file.write_text(library.dump(bad), encoding="utf-8")
lib = library.load()
assert library.problems(lib.raw), "it's there"
other = lib.paper("daily")
other["paper"]["reading_minutes"] = 45
lib.change("daily", other)
assert lib.get("daily").reading_minutes == 45 and library.load().get("daily").reading_minutes == 45
lib.pause("daily", True), lib.pause("daily", False)


def refused(id, change):
    r = lib.paper(id)
    change(r)
    try:
        lib.change(id, r)
    except ValueError as exc:
        return str(exc)
    raise AssertionError("it should refuse")


assert "Reuters" in refused(one.id, lambda r: r["paper"].update(reading_minutes=20)), "its own problem is still said"
said = refused("daily", lambda r: r["paper"].update(reading_minutes=9999))
assert "Reading minutes" in said and "Reuters" not in said, said
fixed = lib.paper(one.id)
fixed["section"][0]["source"].pop()
lib.change(one.id, fixed)
assert not library.problems(lib.raw)
print("names are shared where that's fine, and one issue's problem stays its own")
