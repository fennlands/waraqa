"""The shortlist from being made to being printed; topics, Everything, and what your ticks teach.
Run: python tests/test_shortlist.py /tmp/shortlist"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path[:0] = [os.getcwd(), str(Path(__file__).parent)]
import demo

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/shortlist")
for k in ("READECK_URL", "READECK_TOKEN"):
    os.environ.pop(k, None)
at, lib, raw = demo.fresh(OUT)
from waraqa import build, collect, config, feeds, plan, schedule, shortlist, taste, topics

now = datetime.now(timezone.utc)
# ── topics ──
T = [topics.words("Cities: city, cities, street, مدين"), topics.words("Coffee: roast, espresso"), topics.words("Rail: night train")]
strong = lambda t, x="", lang="en": topics.strength(T, t, x, lang)
assert strong("The city that walks") == 1 == strong("Roasting at home") == strong("The last night train") == strong("مدينة بلا سيارات", lang="ar") == strong("Coffee prices rise")
assert strong("A recipe for soup") == 0 and 0 < strong("A quiet place", "It is a small city with an old street.") < 1
assert topics.strength([], "The city", "", "en") == 0

# ── a feed that recommends articles elsewhere ──
feeds.get_was = feeds.get
E1 = feeds.Entry(title="Our pick of the week", link="https://curator.test/1", summary='<p>Read <a href="https://a.test/essay?utm_source=x">this</a>.</p>')
E2 = feeds.Entry(title="An essay", link="https://b.test/other")
was, plan._entries = plan._entries, lambda s: [E1, E2] if s.name == "Curator" else was(s)
cur = config.Source(name="Curator", url="https://www.curator.test/feed", section="")
probe = config.Config(id="p", every="week", signals=[cur], timezone="UTC", data_dir=OUT / "p")
collect.sweep([probe], now=now)
assert collect.linked([cur], now - timedelta(days=1)) == {plan.key("https://a.test/essay"): {"Curator"}, plan.key("https://b.test/other"): {"Curator"}}
assert [e.title for e in collect.entries(cur, now - timedelta(days=30))] == ["An essay", "Our pick of the week"] or len(collect.entries(cur, now - timedelta(days=30))) == 2
plan._entries = was

# ── everything ──
def issue(name, **k):
    r = json.loads(json.dumps(raw))
    r["paper"].update(name=name, second_language="", alt_name="", every="week", weekdays=["friday"], skip_printed=False, **k)
    r["signal"] = []
    for s in r["section"]:
        for x in s["source"]:
            x["max"] = 50
    return lib.add(r)


every = issue("Everything", method="everything", article_limit=9)
ed = plan.build_plan(every, 1, now)
newest = sorted((s.published for s in ed.articles), reverse=True)
assert len(ed.articles) == 9 and newest[-1] > now - timedelta(hours=8), (len(ed.articles), newest[-1])
assert all("article limit" in i["note"] for sec in ed.report["sections"] for src in sec["sources"] for i in src["items"] if not i["printed"] and src["source"] != "Tide" and "same story" not in i["note"]), ed.report["sections"][0]

# ── a topic moves stories up ──
plain, keen = issue("Plain", reading_minutes=15), issue("Keen", reading_minutes=15, topics=["Boats: ferry, fish"])
hits = lambda e: sum("ferry" in s.title or "fish" in s.title for s in e.articles)
a, b = plan.build_plan(plain, 1, now), plan.build_plan(keen, 1, now)
assert hits(b) > hits(a), (hits(a), hits(b))

# ── the shortlist ──
cfg = issue("Listed", method="shortlist", shortlist_days=2, weight_taste=30, reading_minutes=20)
ready = schedule.next_ready(cfg, now)
assert not shortlist.due(cfg, ready - timedelta(days=2, hours=1)) and shortlist.due(cfg, ready - timedelta(days=1, hours=23)) and not shortlist.ready(cfg, now)
cfg.shortlist_days = 30
assert not shortlist.due(cfg, ready - timedelta(days=6, hours=20)) and shortlist.due(cfg, ready - timedelta(days=6)), "never before the issue before it is out"
cfg.shortlist_days = 2
assert not shortlist.due(plain, ready - timedelta(hours=1))
assert shortlist.make(cfg, now) and shortlist.ready(cfg, now) and not shortlist.due(cfg, ready - timedelta(days=1))
data = shortlist.load(cfg)
first = [i for i in data["items"] if i["picked"]]
assert len(data["items"]) > 15 and 10 <= sum(i["minutes"] for i in first) <= 28 and all(i["suggested"] for i in first), (len(data["items"]), len(first))
assert data["items"] == sorted(data["items"], key=lambda i: -i["score"]) and not any(i["source"] == "Tide" for i in data["items"]), "headlines alone can't be picked"
# Untick one, tick two others: exactly those are printed, on the day, even if the sources have moved on.
others = [i["id"] for i in data["items"] if not i["picked"]][-2:]
want = [i["id"] for i in first[1:]] + others
shortlist.save(cfg, want)
assert plan.build_plan(cfg, 1, now) and {s.id for s in plan.build_plan(cfg, 1, now).articles} != set(want), "not before its day"
day = ready - timedelta(minutes=15)
ed = plan.build_plan(cfg, 1, day)
assert {s.id for s in ed.articles} == set(want) and ed.lead.image, ({s.id for s in ed.articles}, want)
assert not {s.link for s in ed.briefs} & {s.link for s in ed.articles}
# Once printed it's used up, but printing that day again uses it again.
shortlist.printed(cfg, "2027-01-01", day)
assert shortlist.picks(cfg, day) == [] and len(shortlist.picks(cfg, day, "2027-01-01")) == len(want)
assert shortlist.due(cfg, ready + timedelta(days=5, hours=1)) and not shortlist.picks(cfg, day + timedelta(days=7), None)
# A source taken out takes its stories along.
gone = cfg.sections[0].sources.pop(0)
assert all(s.source.name != gone.name for s in shortlist.picks(cfg, day, "2027-01-01"))
cfg.sections[0].sources.insert(0, gone)

# What it learned: two ways, and only from what you decided.
learned = json.loads((OUT / "data/taste.json").read_text())
assert sorted(r["label"] for r in learned) == [-1] + [1] * len(want)
shortlist.save(cfg, want)
assert len(json.loads((OUT / "data/taste.json").read_text())) == len(learned), "saving again doesn't count twice"
S = lambda id, title, body: plan.Story(source=gone, title=title, link="", published=None, lang="en", id=id, body=f"<p>{body}</p>")
(OUT / "data/taste.json").write_text(json.dumps([{"issue": "x", "day": str(n), "key": str(n), "lang": "en", "source": "S", "label": 1 if n < 6 else -1,
    "text": "weaving looms wool thread pattern dye cloth " * 5 if n < 6 else "football striker penalty league goal match " * 5} for n in range(9)]))
got = taste.score([S("a", "Wool and thread", "a loom, a pattern, cloth and dye"), S("b", "The striker", "a penalty in the last match of the league"), S("c", "Tides", "the moon and the sea")])
assert got["a"] == 1 and got["b"] < got["a"], got
(OUT / "data/taste.json").write_text("[]")
assert taste.score([S("a", "Wool", "thread")]) == {}, "with little to learn from, it stays out of it"
from waraqa import readeck
readeck.connect(demo.saved(), "secret")
assert set(taste.score([S("a", "Bread", "bread and time"), S("b", "Maps", "a clerk drew maps")])) == {"a", "b"}
assert (OUT / "data/taste-cache.json").exists()

# ── the schedule makes it, an hour apart when it can't ──
clock, made = [ready - timedelta(days=2, hours=1)], []
(cfg.data_dir / "shortlist.json").unlink()
f = build.editions_dir(cfg) / f"listed-{now:%Y-%m-%d}-no1.epub"
f.parent.mkdir(parents=True, exist_ok=True), f.write_bytes(b"x")
os.utime(f, (clock[0].timestamp(),) * 2)
desk = schedule.Scheduler(lambda: [cfg], lambda c: True, lambda c: made.append(clock[0]) or (len(made) == 3 and shortlist.make(c, clock[0])))
desk.now = lambda: clock[0]
while clock[0] < ready - timedelta(hours=30):
    desk.tick()
    clock[0] += timedelta(minutes=5)
assert len(made) == 3 and timedelta(minutes=55) <= made[0] - (ready - timedelta(days=2, hours=1)) <= timedelta(minutes=65) and made[1] - made[0] == timedelta(hours=1), made
print("shortlist: all checks passed")
