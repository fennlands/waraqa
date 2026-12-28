"""A small web server: the pages, an OPDS catalog for readers, and the printing schedule."""
import copy
import json
import os
import threading
import time
import urllib.parse
from datetime import datetime, timezone
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import build, check, collect, config, early, extract, feeds, library, login, pages, readeck, schedule, shortlist, update
from .plan import _log

_lock = threading.Lock()
_status = {"last": "", "at": None, "running": False, "issue": "", "said": {}}   # at: when it last printed; issue: which is printing
_update = {"msg": "", "new": None, "busy": False}


NOTHING = "Nothing new to print yet."
KEPT = " You still have the one from before."


def run_build(cfg, wait=False, make=None, by_hand=False):
    """Print today's issue, replacing any printed earlier today (or whatever make(cfg) prints).
    wait=True (the schedule) queues behind a print in progress."""
    if not _lock.acquire(blocking=wait):
        return False
    p = None
    _status.update(running=True, issue="" if make else cfg.id, doing=f"Making the shortlist for {cfg.name}" if make is shortlist.make else "")
    try:
        now = copy.copy(cfg)               # settings saved while printing wait for the next print
        p = make(now) if make else build.build(now, reprint=True, by_hand=by_hand)
        _status["at"] = datetime.now(timezone.utc) if p and not isinstance(p, str) else None
        _status["last"] = p if isinstance(p, str) else "" if p else NOTHING + (KEPT if by_hand and build.list_editions(now) else "")
    except Exception as exc:               # keep the server alive whatever happens
        _status["at"] = None
        why = str(exc) if isinstance(exc, RuntimeError) else f"Something went wrong ({feeds.why(exc)})."
        _status["last"] = f"It couldn't be printed. {why}"
        _log(f"build failed: {exc!r}")
    finally:
        if make is shortlist.make:
            _status["last"] = ""
        elif not make:
            _status["said"] = {**_status["said"], cfg.id: _status["last"]}
        _status.update(running=False, issue="")
        _lock.release()
    return bool(p)


def first(lib) -> config.Config:
    """The issue the older pages are about."""
    return lib.issues[0] if lib.issues else config.from_raw({"paper": {"language": "en", **lib.shared}})


def all_editions(lib, only: str = "") -> list:
    """[(issue's name, path, day, number)], newest first; the issues in their own order within a day."""
    rows = [(c.name, *e) for c in lib.issues if only in ("", c.id) for e in build.list_editions(c)]
    return sorted(rows, key=lambda r: r[2], reverse=True)


KIND = "application/atom+xml;profile=opds-catalog;kind="


def _feed(id: str, title: str, kind: str, href: str, entries: list) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return f"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:opds="http://opds-spec.org/2010/catalog">
<id>urn:waraqa:{id}</id>
<title>{escape(title)}</title>
<updated>{now}</updated>
<link rel="self" href="{href}" type="{KIND}{kind}"/>
<link rel="start" href="/opds" type="{KIND}{'acquisition' if href == '/opds' and kind == 'acquisition' else 'navigation'}"/>
{chr(10).join(entries)}
</feed>"""


def _entry(paper, path, day, number) -> str:
    nice = datetime.strptime(day, "%Y-%m-%d").strftime("%A %-d %B %Y")
    cover, file = pages.file_url(path, path.stem + ".jpg"), pages.file_url(path)
    return f"""<entry>
<title>{escape(paper)} — {nice}</title>
<id>urn:waraqa:{escape(file)}</id>
<updated>{day}T00:00:00Z</updated>
<author><name>{escape(paper)}</name></author>
<content type="text">Issue {number}</content>
<link rel="http://opds-spec.org/image" href="{cover}" type="image/jpeg"/>
<link rel="http://opds-spec.org/image/thumbnail" href="{cover}" type="image/jpeg"/>
<link rel="http://opds-spec.org/acquisition" href="{file}" type="application/epub+zip"/>
</entry>"""


MANY = 45


def _shelf(id, title, href, rows, month) -> str | None:
    """One issue's copies. When many are kept, a folder for each month, after one with the newest."""
    if month == "latest":
        return _feed(f"{id}:latest", title, "acquisition", f"{href}/latest", [_entry(*e) for e in rows[:10]])
    if month:
        rows = [e for e in rows if e[2].startswith(month + "-")]
        return _feed(f"{id}:{month}", title, "acquisition", f"{href}/{month}", [_entry(*e) for e in rows]) if rows else None
    if len(rows) <= MANY:
        return _feed(id, title, "acquisition", href, [_entry(*e) for e in rows])
    here = href if href != "/opds" else "/opds/all"
    months = {}
    for e in rows:
        months.setdefault(e[2][:7], []).append(e)
    return _feed(id, title, "navigation", href, [_folder(f"{id}:latest", "Newest", f"{here}/latest", rows[:10])]
                 + [_folder(f"{id}:{m}", f"{datetime.strptime(m, '%Y-%m'):%B %Y}", f"{here}/{m}", have) for m, have in months.items()])


def _folder(id, name, href, have, about="") -> str:
    cover = f'<link rel="http://opds-spec.org/image/thumbnail" href="{pages.file_url(have[0][1], have[0][1].stem + ".jpg")}" type="image/jpeg"/>' if have else ""
    return f"""<entry>
<title>{escape(name)}</title>
<id>urn:waraqa:{id}</id>
<updated>{have[0][2] if have else "2026-01-01"}T00:00:00Z</updated>
<content type="text">{about or f"{len(have)} issue{'s' if len(have) != 1 else ''}"}</content>
<link rel="subsection" href="{href}" type="{KIND}acquisition"/>{cover}
</entry>"""


def opds(lib, folder: str = "") -> str | None:
    """The catalog. With one issue, its copies are listed straight away. With several, each has a
    folder, after one with the newest of them all. None if there's no such folder."""
    folder, _, month = folder.partition("/")
    alone = len(lib.issues) < 2
    if alone and not folder:
        return _shelf("catalog", first(lib).name, "/opds", all_editions(lib), "")
    if folder:
        issue = lib.get(folder)
        if not issue and folder != "newest" and not (alone and folder == "all"):
            return None
        if folder == "newest":
            return _feed("folder:newest", "Newest", "acquisition", "/opds/newest", [_entry(*e) for e in all_editions(lib)[:30]])
        rows = all_editions(lib, only=folder) if issue else all_editions(lib)
        return _shelf(f"folder:{folder}", issue.name if issue else first(lib).name, f"/opds/{folder}", rows, month)
    rows = [_folder("folder:newest", "Newest", "/opds/newest", all_editions(lib), "The newest copy of everything")]
    rows += [_folder(f"folder:{c.id}", c.name, f"/opds/{c.id}", all_editions(lib, only=c.id)) for c in lib.issues]
    return _feed("catalog", "Waraqa", "navigation", "/opds", rows)


def check_update():
    """Look for a newer version. Nothing is installed."""
    _update.update(msg="Still looking. Reload this page in a moment.", new=None)
    try:
        new = update.available()
    except Exception as exc:
        _update["msg"] = f"Couldn't check: {exc}"
        _log(f"update check failed: {exc}")
        return
    _update.update(msg="" if new else "You have the newest version.", new=new)


def install_update():
    """Install the version the home page offered, then exit so Docker restarts the container on it."""
    new = _update["new"]
    if not new or not new.install or _update["busy"]:
        return
    if _status["running"]:
        _update["msg"] = "An issue is printing. Try again in a minute."
        return
    _update.update(busy=True, msg="")
    try:
        new.install()
    except Exception as exc:
        _update.update(busy=False, msg=f"The update didn't work: {exc}")
        _log(f"update failed: {exc}")
        return
    _log(f"updated to {new.version}, restarting")
    time.sleep(2)
    os._exit(3)                            # start.py, or Docker, brings it back on the new code


DEFAULTS = {k: f.default for k, f in config.Config.__dataclass_fields__.items()
            if isinstance(f.default, (str, int, float, bool))} | {k: getattr(config.Config(), k) for k in ("skip_titles", "leave_out", "weekdays", "topics", "labels", "labels_out")}


def make_handler(lib, changed=lambda: None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def _send(self, code, body, ctype="text/html; charset=utf-8", **headers):
            data = body if isinstance(body, bytes) else body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "SAMEORIGIN")
            for k, v in headers.items():
                self.send_header(k.replace("_", "-"), v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        def _json(self, code, value):
            self._send(code, json.dumps(value, ensure_ascii=False), "application/json; charset=utf-8")

        def _allowed(self) -> bool:
            """The optional password (see login.py)."""
            given = self.headers.get("Authorization", "")
            if login.allows(given):
                return True
            if given:
                time.sleep(1)                              # guessing is slow
            self._send(401, "Waraqa needs your username and password.", "text/plain; charset=utf-8",
                       WWW_Authenticate='Basic realm="Waraqa", charset="UTF-8"')
            return False

        def _from_here(self) -> bool:
            """Only this site's own pages may change things, not another website open in the browser."""
            origin = self.headers.get("Origin")
            if not origin:
                return self.headers.get("Sec-Fetch-Site", "none") in ("none", "same-origin")
            host = urllib.parse.urlsplit(origin).netloc.lower()
            return host in {(self.headers.get(h) or "").lower() for h in ("Host", "X-Forwarded-Host")} - {""}

        def _body(self) -> str:
            size = int(self.headers.get("Content-Length") or 0)
            if size > 1024 * 1024:
                raise ValueError("too large")
            return self.rfile.read(size).decode("utf-8")

        def _guard(self, handle):
            """A bug or a full disk shows a message instead of a dead connection."""
            try:
                handle()
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception as exc:
                _log(f"{self.command} {self.path.split('?')[0]} failed: {exc!r}")
                self._send(500, "Something went wrong. The details are at /report.", "text/plain; charset=utf-8")

        def do_GET(self):
            self._guard(self._get)

        do_HEAD = do_GET

        def do_POST(self):
            self._guard(self._post)

        def _get(self):
            if not self._allowed():
                return
            cfg = first(lib)
            path = urllib.parse.unquote(self.path.split("?")[0])
            name = path.rsplit("/", 1)[-1]
            plain = "/" not in name and "\\" not in name and ".." not in name and name
            if path == "/":
                host = self.headers.get("Host") or f"your-server:{cfg.port}"
                rows = [(c.id, c.name, *e) for c in lib.issues for e in build.list_editions(c)]
                rows.sort(key=lambda r: r[3], reverse=True)
                return self._send(200, pages.home(lib, _status, host, rows), Cache_Control="no-store")
            if path == "/opds" or path.startswith("/opds/"):
                feed = opds(lib, path[6:].strip("/"))
                if feed:
                    return self._send(200, feed, KIND + ("navigation" if 'rel="subsection"' in feed else "acquisition"))
            if path == "/settings":
                wrong = lib.look() or lib.problem
                if wrong:
                    return self._send(200, pages.settings_file(cfg, lib.file.read_text(encoding="utf-8"), wrong))
                return self._send(200, pages.settings(lib, _update), Cache_Control="no-store")
            if path == "/update":
                return self._json(200, pages.news(_update) | {"ok": True})
            if path == "/add" or path.startswith("/issue/"):
                html = self._issue_page(path)
                if html is not None:
                    return self._send(200, html, Cache_Control="no-store") if isinstance(html, str) else self._json(200, html)
            if path == "/report":
                return self._send(200, pages.report(lib, _status), Cache_Control="no-store")
            if path == "/settings/file":
                return self._send(200, pages.settings_file(cfg, lib.file.read_text(encoding="utf-8")),
                                  Cache_Control="no-store")
            if path.startswith("/editions/") and plain and name.endswith((".epub", ".jpg")):
                known = [p for _, p, _, _ in all_editions(lib) if p.stem == name.rsplit(".", 1)[0]]
                # Two issues can have a file of the same name, when one took over the other's: the address says whose.
                f = next((p.with_name(name) for p in known if pages.file_url(p, name) == path), known[0].with_name(name) if known else None)
                if f and f.is_file():
                    return self._send(200, f.read_bytes(),
                                      "application/epub+zip" if name.endswith(".epub") else "image/jpeg")
            if path.startswith("/fonts/") and plain and name.endswith(".ttf"):
                f = cfg.assets_dir / "fonts" / name
                if f.is_file():
                    return self._send(200, f.read_bytes(), "font/ttf", Cache_Control="max-age=604800")
            if path == "/sample-cover.jpg":
                return self._send(200, (cfg.assets_dir / "sample-cover.jpg").read_bytes(), "image/jpeg", Cache_Control="max-age=604800")
            self._send(404, "Not found", "text/plain; charset=utf-8")

        def _issue_page(self, path):
            """Add an issue, one issue, or changing it. A state is a dict; None if there's no such page."""
            wrong = lib.look() or lib.problem
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            if path == "/add":
                if wrong:
                    return pages.settings_file(first(lib), lib.file.read_text(encoding="utf-8"), wrong)
                like = lib.get(query.get("from", [""])[0])
                return pages.edit(lib, like, copying=bool(like), back=f"/issue/{like.id}" if like else "/", defaults=DEFAULTS)
            id, _, what = path[7:].partition("/")
            issue = lib.get(id)
            if not issue:
                return None
            if what == "state":
                return {"busy": _status["running"] and _status["issue"] == id}
            if what == "edit":
                if wrong:
                    return pages.settings_file(issue, lib.file.read_text(encoding="utf-8"), wrong)
                came = urllib.parse.urlsplit(self.headers.get("Referer") or "").path
                return pages.edit(lib, issue, back=came if came.startswith(f"/issue/{id}") and not came.endswith("/edit") else "/", defaults=DEFAULTS)
            if what == "shortlist":
                return pages.shortlist(issue) if shortlist.ready(issue) else pages.issue(issue, _status)
            if what.endswith("/left"):
                return pages.left_out(issue, what[:-5])
            return pages.issue(issue, _status, what)

        def _change(self, body) -> dict:
            """What the pages ask for. Returns {"ok": True, …}; raises ValueError with what's wrong."""
            ask = json.loads(body or "{}")
            if not isinstance(ask, dict):
                raise ValueError("That couldn't be read.")
            if self.path == "/find":
                return check.find(str(ask.get("address", "")), str(ask.get("as", "")))
            if self.path == "/readeck/labels":
                try:
                    return {"ok": True, "labels": readeck.labels()}
                except Exception as exc:
                    raise ValueError(f"Readeck couldn't be read ({feeds.why(exc)}).") from None
            if self.path == "/readeck":
                readeck.connect(str(ask.get("address", "")), str(ask.get("token", ""))) if ask.get("on") else readeck.disconnect()
                return {"ok": True}
            if self.path == "/password":
                was, name, old, new = login.user(), str(ask.get("user", "")), str(ask.get("old", "")), str(ask.get("password", ""))
                login.check(old)
                if was and not new and name.strip() != was:
                    new = old                                  # only the username changes
                login.save(name, new) if ask.get("on") else login.remove()
                return {"ok": True, "user": login.user()}
            if self.path == "/settings":
                now, library_dir = lib.shared, lib.shared.get("extra_output_dir", "")
                if "copies" in ask and ask["copies"] != library_dir:
                    library_dir = str(ask["copies"] or "")
                    if library_dir and library_dir not in {f["path"] for f in pages.folders()}:
                        raise ValueError("That folder isn't connected.")
                zone = str(ask.get("timezone", now.get("timezone", "")))
                junk = {}
                if "junk" in ask:
                    own = list(dict.fromkeys(" ".join(str(x).split()) for x in ask["junk"]))
                    if any(not 4 <= len(x) <= 120 for x in own) or len(own) > 200:
                        raise ValueError("Text to remove needs 4 to 120 letters.")
                    junk = {"saved_junk": own, "hidden_junk": [x for x in extract.JUNK if x in ask.get("junk_gone", [])]}
                lib.share(timezone=zone, **junk, **({"extra_output_dir": library_dir} if library_dir or "extra_output_dir" in now else {}))
                return {"ok": True}
            if self.path == "/add":
                zone = str(ask.get("zone") or "")
                if not lib.shared.get("timezone") and not (lib.issues and first(lib).timezone_set) and config.is_zone(zone):
                    new = lib.add(self._paper(ask), timezone=zone, edits=self._edits(ask))
                else:
                    new = lib.add(self._paper(ask), edits=self._edits(ask))
                _status["said"].pop(new.id, None)
                changed()
                return {"ok": True, "id": new.id, "go": f"/issue/{new.id}"}
            id, _, what = self.path[7:].partition("/")
            issue = lib.get(id)
            if not issue:
                raise ValueError("That paper isn't there any more.")
            if what == "edit":
                lib.change(id, self._paper(ask, issue), self._edits(ask))
            elif what == "shortlist":
                ids = ask.get("picked")
                if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
                    raise ValueError("That couldn't be read.")
                shortlist.save(issue, ids)
                return {"ok": True}
            elif what == "pause":
                lib.pause(id, bool(ask.get("on")))
            elif what == "delete":
                if _status["running"] and _status["issue"] == id:
                    raise ValueError("It's being printed. Try again in a minute.")
                lib.remove(id)
            elif what == "keep":
                if _status["running"] and _status["issue"] == id:
                    raise ValueError("It's being printed. Try again in a minute.")
                early.keep(issue, bool(ask.get("on")))
            elif what == "print":
                if _status["running"]:
                    raise ValueError("Another paper is printing. Try again in a minute.")
                threading.Thread(target=run_build, args=(issue,), kwargs={"by_hand": True}, daemon=True).start()
                time.sleep(0.3)                            # so the page says it's printing
                return {"ok": True}
            else:
                raise ValueError("That isn't something it can do.")
            changed()
            return {"ok": True}

        def _edits(self, ask) -> dict:
            """What was made, changed or deleted on the page of the topics and words you've made (see library._keep_yours)."""
            edits = ask.get("yours", {})
            if not isinstance(edits, dict) or not all(isinstance(v, list) and all(isinstance(e, dict) for e in v) for v in edits.values()):
                raise ValueError("That couldn't be read.")
            return edits

        def _paper(self, ask, issue=None) -> dict:
            """The settings a page sent, with what all issues share left as it is."""
            raw = ask.get("settings")
            if not isinstance(raw, dict) or not isinstance(raw.get("paper", {}), dict):
                raise ValueError("The settings could not be read.")
            shared = {k: v for k, v in raw.get("paper", {}).items() if k not in library.SHARED} | lib.shared
            shared.pop("paused", None)
            if issue and issue.paused:
                shared["paused"] = True
            return {**raw, "paper": shared}

        def _post(self):
            if not self._allowed():
                return
            if not self._from_here():
                return self._send(403, "Open this from the paper's own page.", "text/plain; charset=utf-8")
            try:
                body = self._body()
            except ValueError:
                return self._send(400, "That couldn't be read.", "text/plain; charset=utf-8")
            cfg = first(lib)
            if self.path in ("/settings", "/password", "/find", "/add", "/readeck", "/readeck/labels") or self.path.startswith("/issue/"):
                try:
                    return self._json(200, self._change(body))
                except (ValueError, TypeError, AttributeError) as exc:
                    return self._json(400, {"ok": False, "problems": str(exc).splitlines()})
                except OSError as exc:
                    return self._json(500, {"ok": False, "problems": [f"The settings file couldn't be written: {exc.strerror}."]})
            if self.path == "/settings/file":
                text = urllib.parse.parse_qs(body).get("config", [""])[0].replace("\r\n", "\n")
                try:
                    lib.replace(text)
                    changed()
                except (ValueError, OSError) as exc:
                    return self._send(400, pages.settings_file(cfg, text, f"Not saved.\n{exc}"))
                return self._send(200, pages.settings_file(cfg, text, "Saved. The next issue will use it."))
            if self.path == "/update" and update.repo():
                look = threading.Thread(target=check_update, daemon=True)
                look.start()
                look.join(20)
                return self._json(200, pages.news(_update) | {"ok": True})
            if self.path == "/update/install" and update.repo():
                threading.Thread(target=install_update, daemon=True).start()
                time.sleep(0.5)
                return self._json(200, {"ok": _update["busy"], "problems": [_update["msg"] or "There's nothing to install."]})
            self._send(404, "Not found", "text/plain; charset=utf-8")
    return Handler


def make_shortlist(cfg):
    run_build(cfg, wait=True, make=shortlist.make)


def serve(lib):
    plan = schedule.Scheduler(lambda: lib.issues, lambda cfg: run_build(cfg, wait=True), make_shortlist)
    reader = collect.Collector(lambda: lib.issues)
    port = first(lib).port
    httpd = ThreadingHTTPServer(("0.0.0.0", port), make_handler(lib, lambda: (plan.changed.set(), reader.changed.set())))
    threading.Thread(target=plan.run, daemon=True).start()
    threading.Thread(target=reader.run, daemon=True).start()
    _log(f"serving on port {port}, OPDS catalog at /opds")
    if os.environ.get("WARAQA_READY"):          # tell start.py this version works: its pages can be made
        pages.home(lib, _status, "")
        pages.settings(lib, _update)
        pages.edit(lib, defaults=DEFAULTS)
        for cfg in lib.issues:
            pages.issue(cfg, _status)
        Path(os.environ["WARAQA_READY"]).touch()
    httpd.serve_forever()
