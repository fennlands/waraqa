"""Prints an issue."""
import copy
import dataclasses
import json
import os
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import epub, plan

FILE_RE = re.compile(r"^([a-z0-9-]+)-(\d{4}-\d{2}-\d{2})-no(\d+)\.epub$")


def slug(cfg) -> str:
    plain = lambda s: re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    kind = plain(cfg.data_dir.name)            # an Arabic name has no plain letters: use the folder's
    return plain(cfg.name) or (kind if kind not in ("", "data") else "paper")


def editions_dir(cfg) -> Path:
    return cfg.data_dir / "editions"


def list_editions(cfg):
    """Newest first: [(path, date_str, number)]"""
    out = []
    d = editions_dir(cfg)
    if d.exists():
        for p in d.glob("*.epub"):
            m = FILE_RE.match(p.name)
            if m:                       # whatever the paper was called at the time
                out.append((p, m.group(2), int(m.group(3))))
    return sorted(out, key=lambda t: t[2], reverse=True)


def today_str(cfg) -> str:
    return datetime.now(ZoneInfo(cfg.timezone)).strftime("%Y-%m-%d")


def printed_since(cfg, when: datetime) -> bool:
    return any(p.stat().st_mtime >= when.timestamp() for p, _, _ in list_editions(cfg))


def why_path(path: Path) -> Path:
    """The "Why these stories" record kept beside an edition."""
    return path.with_name(path.stem + ".why.json")


def _remove(cfg, path):
    path.unlink(missing_ok=True)
    why_path(path).unlink(missing_ok=True)
    path.with_suffix(".jpg").unlink(missing_ok=True)
    if cfg.extra_output_dir:
        try:
            (Path(cfg.extra_output_dir) / path.name).unlink(missing_ok=True)
        except OSError:
            pass


def build(cfg, reprint: bool = False, by_hand: bool = False) -> Path | None:
    """reprint: replaces what was printed today, with today's stories to choose from again.
    by_hand: before its day, it's an early copy (see early.py)."""
    now = datetime.now(timezone.utc)
    today = today_str(cfg)
    existing = list_editions(cfg)
    replaced = [p for p, day, _ in existing if day == today] if reprint else []
    if reprint:
        existing = [e for e in existing if e[1] != today]
    from . import early, shortlist
    before, for_day, ignore = {}, "", today if reprint else None
    if reprint:
        cfg, before = copy.copy(cfg), early.load(cfg)
        for_day = early.day_for(cfg, now) if by_hand or not list_editions(cfg) else ""
        cfg._for = for_day
        if for_day:                     # what was printed for its own day today stays
            existing, replaced, ignore = list_editions(cfg), [], None
        if before and (not before["kept"] or before["for"] >= (for_day or today)):
            replaced = [e[0] for e in list_editions(cfg) if e[0] in replaced or e[0].name == before["file"]]
            existing = [e for e in existing if e[0].name != before["file"]]
            ignore = before["day"] if before["kept"] else ignore
        else:
            before = {}
    number = (existing[0][2] + 1) if existing else 1
    ed = plan.build_plan(cfg, number, now, ignore_day=ignore)
    # For Edit, to say why a source gives only headlines.
    plan._keep(cfg.data_dir / "refused.json", {s.name: {"what": ed.refused[s.name], "url": s.url, "as": s.introduce_as}
                                               for s in cfg.sources if s.name in ed.refused})
    # Headlines alone make an issue too, for a paper whose sources only give headlines. But they don't
    # replace today's full issue because its sources can't be reached just now.
    asked = [s for s in cfg.sources if s.max or s.in_brief]
    if asked and not (ed.articles or ed.briefs) and all(s.name in ed.failed for s in asked):
        raise RuntimeError("None of its sources could be reached.")
    thin = not ed.articles and replaced and any(s.fulltext != "never" for s in cfg.sources)
    if thin or not (ed.articles or ed.briefs):
        plan._log("nothing new to print — skipping this edition")
        return None
    if ed.sections:                     # sections that come from the stories: Readeck labels
        cfg = dataclasses.replace(cfg, sections=ed.sections)
    day = now.astimezone(ZoneInfo(cfg.timezone)).strftime("%Y-%m-%d")
    editions_dir(cfg).mkdir(parents=True, exist_ok=True)
    path = editions_dir(cfg) / f"{slug(cfg)}-{day}-no{number}.epub"
    cover = epub.write(cfg, ed, path)
    path.with_suffix(".jpg").write_bytes(cover)
    for p in replaced:                  # only now that the new one is safely written
        if p != path:
            _remove(cfg, p)
    if getattr(ed, "report", None):
        why_path(path).write_text(json.dumps(ed.report, ensure_ascii=False), encoding="utf-8")
    if before and before["kept"]:
        early._remember(cfg, before, False)
    if for_day:
        early.save(cfg, path, day, for_day, ed.articles, ed.briefs, kept=bool(before) and before["kept"])
    else:
        if before:
            early.forget(cfg)
        plan.save_seen(cfg, plan.load_seen(cfg), ed.articles + ed.briefs, day)
        plan.save_printed(cfg, ed.articles, day)
        shortlist.printed(cfg, day, now)
    plan._log(f"printed {path.name} ({path.stat().st_size // 1024} KB)"
              + (f"; could not read: {', '.join(ed.failed)}" if ed.failed else ""))

    if cfg.extra_output_dir:
        extra = Path(cfg.extra_output_dir)
        try:
            extra.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, extra / path.name)
        except OSError as exc:              # the issue itself is fine
            plan._log(f"couldn't copy it to the library folder: {exc.strerror}")
        # Readable by other containers, such as a library app running as another user.
        try:
            os.chmod(extra / path.name, 0o644)
            os.chmod(extra, 0o755)
        except OSError:
            pass

    if cfg.keep_editions:               # 0 keeps them all
        for old, _, _ in [e for e in list_editions(cfg) if e[0].name != early.open_file(cfg)][cfg.keep_editions:]:
            _remove(cfg, old)
    return path
