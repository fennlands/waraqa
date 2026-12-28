"""The issues you've made, and the one settings file they're kept in.

A file from before there were several issues has [paper], [[section]] and [[signal]]. It's read as one
issue, and stays in that form until a second one is added. After that:

  [app]                      what they share: time zone, port, library folder
  [[issue]]                  one for each, with an id that never changes and its own folder for its history
    [[issue.section]]        [[issue.section.source]]        [[issue.signal]]
"""
import copy
import re
import shutil
import threading
import tomllib
from pathlib import Path

from . import build, config, extract, leave_out, schedule, topics
from .config import Config, _table

SHARED = ("timezone", "port", "build_on_start", "build_minutes_before", "extra_output_dir", "saved_topics", "saved_words",
          "hidden_topics", "hidden_words", "saved_junk", "hidden_junk")
LISTS = ("section", "signal")


def make_id(name: str, taken=()) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "issue"
    n, found = 2, base
    while found in taken:
        found, n = f"{base}-{n}", n + 1
    return found


def settle(raw: dict) -> dict:
    """Either form of the file, as {"app": …, "issue": […]}."""
    if "issue" in raw or "paper" not in raw and "section" not in raw:
        out = {**raw, "app": dict(raw.get("app", {})), "issue": copy.deepcopy(raw.get("issue", []))}
        for issue in out["issue"]:
            if not issue.get("id"):              # added by hand
                issue["id"] = make_id(str(issue.get("name", "")), {i.get("id") for i in out["issue"]})
            issue.setdefault("folder", f"issues/{issue['id']}")
        return out
    paper = copy.deepcopy(raw.get("paper", {}))
    app = {k: paper.pop(k) for k in SHARED if k in paper}
    first = {**paper, "id": "daily", "folder": ""}         # not from its name, which can change
    first |= {k: copy.deepcopy(raw[k]) for k in LISTS if k in raw}
    return {"app": app, "issue": [first]}


def as_paper(raw: dict, issue: dict) -> dict:
    """One issue in the older form, which is what the checks and the settings page work with."""
    return {"paper": {**raw["app"], **{k: v for k, v in issue.items() if k not in LISTS}},
            **{k: copy.deepcopy(issue.get(k, [])) for k in LISTS}}


def from_paper(raw_paper: dict, issue: dict) -> tuple[dict, dict]:
    """The other way round: (what's shared, the issue), keeping the issue's id and folder."""
    paper = dict(raw_paper.get("paper", {}))
    app = {k: paper.pop(k) for k in SHARED if k in paper}
    new = {**paper, "id": issue["id"], "folder": issue["folder"]}
    return app, new | {k: raw_paper[k] for k in LISTS if raw_paper.get(k)}


def problems(raw: dict, was: dict | None = None) -> list[str]:
    """What's wrong with the whole file, in plain words. Compared with what it was: a problem that an issue
    already had doesn't stop you from changing another one."""
    if not isinstance(raw.get("app", {}), dict) or not isinstance(raw.get("issue", []), list) \
            or not all(isinstance(i, dict) for i in raw.get("issue", [])):
        return ["The settings could not be read."]
    out, ids, folders, files = [], set(), set(), {}
    several = len(raw["issue"]) > 1
    before = {i["id"]: i for i in (was or {}).get("issue", [])}
    for issue in raw["issue"]:
        name = str(issue.get("name", Config.name)).strip() or "A paper"
        found = config.problems(as_paper(raw, issue))
        if before.get(issue["id"]) == issue:
            had = config.problems(as_paper(was, issue))
            found = [p for p in found if p not in had]
        out += [f"{name}: {p}" if several else p for p in found]
        for key, seen in (("id", ids), ("folder", folders)):
            value = issue[key]
            if value in seen or not isinstance(value, str) or not re.fullmatch(r"[a-z0-9/_-]*", value) \
                    or value.startswith("/") or (key == "id" and not value):
                out.append(f"{name}: its {key} has to be its own, in plain small letters.")
            seen.add(value)
        if not found:
            slug = build.slug(_config(raw, issue))
            if slug in files:
                out.append(f"There are two papers called “{name}”. Each needs its own name.")
            files[slug] = name
    return out


def _config(raw: dict, issue: dict) -> Config:
    cfg = config.from_raw(as_paper(raw, issue))
    cfg.id, cfg.folder = issue["id"], issue["folder"]
    if cfg.folder:
        cfg.data_dir = cfg.data_dir / cfg.folder
    return cfg


def dump(raw: dict, older: bool = False) -> str:
    if older:
        paper = as_paper(raw, raw["issue"][0])
        for k in ("id", "folder"):
            paper["paper"].pop(k, None)
        return config.dump(paper)
    lines = ["# Written by the settings page. You can also edit it by hand;",
             "# config.example.toml explains every setting.", ""]
    lines += _table("[app]", raw["app"]) + [""]
    for issue in raw["issue"]:
        lines += _table("[[issue]]", {k: v for k, v in issue.items() if k not in LISTS}) + [""]
        for sec in issue.get("section", []):
            lines += _table("[[issue.section]]", {k: v for k, v in sec.items() if k != "source"}, "  ") + [""]
            for src in sec.get("source", []):
                lines += _table("[[issue.section.source]]", src, "    ") + [""]
        for sig in issue.get("signal", []):
            lines += _table("[[issue.signal]]", sig, "  ") + [""]
    return "\n".join(lines)


# What you've made yourself and can use in every paper, and what comes with Waraqa that you never want to see again:
# (is it yours?, its name, the setting it's in, where the removed ones are, the ones that come with it).
YOURS = {"saved_topics": (topics.own, topics.name, "topics", "hidden_topics", list(topics.TOPICS)),
         "saved_words": (leave_out.own, str.strip, "leave_out", "hidden_words", list(leave_out.KINDS))}


def yours(raw: dict, kind: str) -> list:
    """The topics you've made, or the words you leave out: from any paper, and those kept from before. One for each name."""
    mine, name, setting, *_ = YOURS[kind]
    kept, out = raw["app"].get(kind, []), {}
    for x in [*(kept if isinstance(kept, list) else []), *(x for i in raw["issue"] for x in i.get(setting, []))]:
        if isinstance(x, str) and mine(x):
            out.setdefault(name(x).lower(), x)
    return list(out.values())


def removed(raw: dict, kind: str) -> list:
    """The suggested topics, or kinds to leave out, that were taken off the list."""
    *_, hidden, given = YOURS[kind]
    gone = raw["app"].get(hidden, [])
    return [x for x in given if isinstance(gone, list) and x in gone]


def _keep_yours(raw: dict, before: dict, edits=None):
    """Keeps all of it, also when no paper uses it any more. edits: {kind: [...]}, in order: {"was": the name of the one that
    changes ("" for a new one), "now": what it is now ("" when it's deleted)}. A topic or word that's used in several papers changes
    in all. A suggested topic that's edited becomes yours; one that's deleted isn't suggested again, until it's added back."""
    for kind, (mine, name, setting, hidden, given) in YOURS.items():
        have = yours({**before, "issue": before["issue"] + raw["issue"]}, kind)
        gone = removed(before, kind)
        for e in (edits or {}).get(kind, ()):
            was, now = (str(e.get(k, "")).strip() for k in ("was", "now"))
            if len(now) > 1000 or now and not name(now):
                raise ValueError("It needs a name, and at most 1000 letters.")
            came = next((x for x in given if x.lower() == was.lower()), "")          # with Waraqa
            if came and name(now).lower() != came.lower() and came not in gone:
                gone.append(came)
            if now in given:
                gone = [x for x in gone if x != now]

            def changed(all):
                hit = lambda x: was and (mine(x) or x == came) and name(x).lower() == was.lower()
                return list(dict.fromkeys(x for x in (now if hit(x) else x for x in all) if x))
            if came and kind == "saved_words":           # a kind is only taken off the list: papers that leave it out still do
                continue
            have = changed(have)
            if now and mine(now) and now not in have:
                have.append(now)
            for issue in raw["issue"]:
                for place in [issue, *(src for sec in issue.get("section", []) for src in sec.get("source", []))]:
                    if place.get(setting):
                        place[setting] = changed(place[setting])
        have = yours({"app": {kind: have}, "issue": []}, kind)
        raw["app"] = {k: v for k, v in raw["app"].items() if k not in (kind, hidden)} | ({kind: have} if have else {}) | ({hidden: gone} if gone else {})


class Library:
    """Every issue, as settings objects that change in place, so whoever holds one sees new settings."""

    def __init__(self, file: Path, raw: dict, older: bool, problem: str = ""):
        self.file, self.raw, self.older, self.problem = file, raw, older, problem
        self.issues, self._lock = [], threading.RLock()
        self._stamp = self._mark()
        self._refresh()

    def _mark(self):
        try:
            s = self.file.stat()
            return s.st_mtime_ns, s.st_size
        except OSError:
            return None

    def look(self) -> str:
        """Take up changes made to the file by hand while running. Returns what's wrong with them, if
        anything; the settings from before then stay in use."""
        with self._lock:
            mark = self._mark()
            if mark == self._stamp or mark is None:
                return ""
            try:
                raw, older = _read(self.file)
                wrong = problems(raw, self.raw)
                if wrong:
                    raise ValueError(" ".join(wrong))
            except Exception as exc:
                return f"{self.file.name} has a mistake: {exc}"
            self.raw, self.older, self.problem, self._stamp = raw, older, "", mark
            self._refresh()
            return ""

    def _refresh(self):
        old = {c.id: c for c in self.issues}
        now = []
        for issue in self.raw["issue"]:
            new = _config(self.raw, issue)
            cfg = old.get(new.id)
            if cfg is None:
                cfg = new
            else:
                before = schedule.times(cfg)
                new.port = cfg.port               # the port only changes with a restart
                cfg.__dict__.update(new.__dict__)
                schedule.new_times(cfg, before)
            cfg.problem = self.problem
            now.append(cfg)
        self.issues = now
        texts = lambda k: [x for x in self.raw["app"].get(k, []) if isinstance(x, str)] if isinstance(self.raw["app"].get(k), list) else []
        extract.leave_out(texts("saved_junk"), texts("hidden_junk"))

    def get(self, id: str) -> Config | None:
        return next((c for c in self.issues if c.id == id), None)

    def _current(self):
        wrong = self.look()
        if not wrong and not self.raw["issue"]:    # couldn't be read, with nothing to use instead: a new issue
            wrong = self.problem                   # mustn't take the place of what's in there
        if wrong:
            raise ValueError(wrong)

    def _index(self, id: str) -> int:
        for n, issue in enumerate(self.raw["issue"]):
            if issue["id"] == id:
                return n
        raise ValueError("That paper isn't there any more.")

    def paper(self, id: str) -> dict:
        """An issue's settings, for the settings page."""
        with self._lock:
            return as_paper(self.raw, self.raw["issue"][self._index(id)])

    def _write(self, raw: dict):
        """Check it all, put it in place, and use it. Changes nothing if anything is wrong."""
        wrong = problems(raw, self.raw)
        if wrong:
            raise ValueError("\n".join(wrong))
        older = self.older and len(raw["issue"]) == 1 and raw["issue"][0]["folder"] == ""
        text = dump(raw, older)
        if self.file.exists():
            if self.older and not older:           # a way back to the version before
                keep = self.file.with_name(self.file.name + ".one-paper")
                if not keep.exists():
                    keep.write_bytes(self.file.read_bytes())
            self.file.with_name(self.file.name + ".bak").write_bytes(self.file.read_bytes())
        tmp = self.file.with_name(self.file.name + ".new")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(self.file)
        self._stamp = self._mark()
        self.raw, self.older, self.problem = settle(tomllib.loads(text)), older, ""
        self._refresh()

    def replace(self, text: str):
        """The whole file at once, edited by hand."""
        try:
            raw = tomllib.loads(text)
        except tomllib.TOMLDecodeError as exc:
            raise ValueError(f"The file isn't valid: {exc}") from None
        with self._lock:
            older = self.older
            self.older = "issue" not in raw
            try:
                self._write(settle(raw))
            except Exception:
                self.older = older
                raise
            if self.older:                         # keep the notes and the order it was typed in
                self.file.write_text(text, encoding="utf-8")
                self._stamp = self._mark()

    def change(self, id: str, paper: dict, edits=None):
        with self._lock:
            self._current()
            raw, n = copy.deepcopy(self.raw), self._index(id)
            app, raw["issue"][n] = from_paper(paper, raw["issue"][n])
            raw["app"] = {**{k: v for k, v in raw["app"].items() if k not in SHARED}, **app}
            _keep_yours(raw, self.raw, edits)
            self._write(raw)

    def share(self, **values):
        """Settings that all the issues share: the time zone, the library folder."""
        with self._lock:
            self._current()
            raw = copy.deepcopy(self.raw)
            raw["app"].update({k: v for k, v in values.items() if k in SHARED})
            raw["app"] = {k: v for k, v in raw["app"].items() if v != []}
            self._write(raw)

    @property
    def shared(self) -> dict:
        return dict(self.raw["app"])

    def add(self, paper: dict, timezone: str = "", edits=None) -> Config:
        """A new issue. It waits for its day (see schedule.catch_up), or for Print now on its page."""
        with self._lock:
            self._current()
            raw = copy.deepcopy(self.raw)
            values = dict(paper.get("paper", {}))
            id = make_id(str(values.get("name", "")), {i["id"] for i in raw["issue"]} | self._used())
            _, issue = from_paper({**paper, "paper": values}, {"id": id, "folder": f"issues/{id}"})
            raw["issue"].append(issue)
            if timezone:
                raw["app"]["timezone"] = timezone
            _keep_yours(raw, self.raw, edits)
            self._write(raw)
            return self.get(id)

    def _used(self) -> set:
        """Folders left by issues that were removed from the file by hand: never mixed with a new one."""
        base = config.data_root() / "issues"
        return {p.name for p in base.iterdir()} if base.is_dir() else set()

    def pause(self, id: str, on: bool):
        with self._lock:
            self._current()
            raw = copy.deepcopy(self.raw)
            issue = raw["issue"][self._index(id)]
            issue.pop("paused", None)
            if on:
                issue["paused"] = True
            self._write(raw)

    def remove(self, id: str):
        """Take an issue away, with everything it printed."""
        with self._lock:
            self._current()
            cfg, raw = self.get(id), copy.deepcopy(self.raw)
            del raw["issue"][self._index(id)]
            _keep_yours(raw, self.raw)
            self._write(raw)
            for path, _, _ in build.list_editions(cfg):
                build._remove(cfg, path)
            if cfg.folder:
                shutil.rmtree(cfg.data_dir, ignore_errors=True)
            else:                                  # the first paper's history sits beside the others'
                shutil.rmtree(build.editions_dir(cfg), ignore_errors=True)
                for name in ("seen.json", "printed.json", "early.json", "shortlist.json", "waiting.json", "refused.json", "since"):
                    (cfg.data_dir / name).unlink(missing_ok=True)


def _read(file: Path) -> tuple[dict, bool]:
    raw = tomllib.loads(file.read_text(encoding="utf-8"))
    new = settle(raw)
    for issue in new["issue"]:
        config.check(_config(new, issue))
    return new, "issue" not in raw


def load(file=None) -> Library:
    file = Path(file or config.path())
    if not file.exists():                          # first run: nothing prints until there's an issue to print
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(dump({"app": {}, "issue": []}), encoding="utf-8")
    try:
        return Library(file, *_read(file))
    except Exception as exc:                       # edited by hand, with a slip in it
        problem = f"{file.name} has a mistake, so it isn't being used: {exc}"
    try:
        return Library(file, *_read(file.with_name(file.name + ".bak")), problem)
    except Exception:
        return Library(file, {"app": {}, "issue": []}, False, problem)
