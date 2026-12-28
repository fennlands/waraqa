"""The morning edition isn't thinned by earlier prints the same day, and a failed reprint
keeps the issue that's there. Run: python tests/make_fixtures.py /tmp/rp && python tests/test_reprint.py /tmp/rp"""
import os, sys
from pathlib import Path
sys.path[:0] = [os.getcwd(), str(Path(__file__).parent)]
from waraqa import build, config, plan
import offline

root = Path(sys.argv[1])
cfg = config.load(root / "config.test.toml")
cfg.data_dir = root / "data-reprint"
night = build.build(cfg)                                   # e.g. a test print at 00:03
n_night = len(plan.load_seen(cfg))
morning = build.build(cfg, reprint=True)                   # what the 06:40 run now does
eds = build.list_editions(cfg)
assert morning is not None, "morning edition was skipped"
assert len(eds) == 1, f"earlier print should be replaced, found {[e[0].name for e in eds]}"
assert len(plan.load_seen(cfg)) == n_night, "same stories available again"
print(f"night print {night.name} replaced by morning {morning.name}; same {n_night} stories available")

keep = plan.build_plan
plan.build_plan = lambda *a, **k: plan.Edition(date=plan.datetime.now(plan.timezone.utc), number=1)
assert build.build(cfg, reprint=True) is None and morning.exists(), "nothing to print must not delete today's issue"
plan.build_plan = keep
cfg.name = "Another Name"
assert build.list_editions(cfg), "renaming the paper keeps the past issues"
print("ok")
