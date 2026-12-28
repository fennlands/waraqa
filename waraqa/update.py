"""Updates from the project's GitHub releases: look for one, then install it if asked to.

Only a published release is ever installed, never work in progress. config.toml and data/
are never touched. WARAQA_REPO (owner/name) says where releases come from; empty turns it off.
"""
import io
import json
import os
import re
import shutil
import tarfile
import tempfile
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from . import __released__, __version__

APP = Path(__file__).resolve().parent.parent
KEEP = {"config.toml", "config.toml.bak", "data", "docker-compose.yml"}     # yours: never overwritten


def repo() -> str:
    return os.environ.get("WARAQA_REPO", "").strip()


def _numbers(version: str) -> tuple:
    return tuple(int(n) for n in re.findall(r"\d+", version)[:3])


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "waraqa"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def latest() -> dict:
    try:
        return json.loads(_get(f"https://api.github.com/repos/{repo()}/releases/latest"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise RuntimeError(f"no release has been published at {repo()} yet") from None
        raise


@dataclass
class Update:
    """A newer version than this one."""
    version: str
    released: str                          # 2026-12-26
    notes: str                             # what's new, as a list in Markdown
    install: Callable | None = None        # None: it needs a newer package, replaced from outside


# Another way to look for updates than the published releases.
finder = None


def packaged() -> bool:
    return bool(os.environ.get("WARAQA_PACKAGED"))


def nice_date(day: str) -> str:
    try:
        return f"{date.fromisoformat(day[:10]):%-d %B %Y}"
    except ValueError:
        return ""


def this_version() -> str:
    return f"{__version__}, released {nice_date(__released__)}"


def _needs(tag: str) -> int:
    """Which package that version needs (see __needs__)."""
    import base64
    got = json.loads(_get(f"https://api.github.com/repos/{repo()}/contents/waraqa/__init__.py?ref={tag}"))
    found = re.search(r"(?m)^__needs__ = (\d+)", base64.b64decode(got["content"]).decode("utf-8"))
    if not found:
        raise RuntimeError("that release doesn't say which package it needs")
    return int(found[1])


def available() -> Update | None:
    """The newest version, when it's newer than this one. Installs nothing."""
    if finder:
        return finder()
    if not repo():
        raise RuntimeError("WARAQA_REPO is not set.")
    release = latest()
    tag = release["tag_name"]
    if _numbers(tag) <= _numbers(__version__):
        return None
    version, fetch = tag.lstrip("v"), lambda: _get(release["tarball_url"])
    if not packaged():
        install = lambda: unpack(fetch())
    elif _needs(tag) <= int(os.environ["WARAQA_PACKAGED"]):
        install = lambda: keep_beside(fetch(), version)
    else:
        install = None
    return Update(version, release.get("published_at") or "", release.get("body") or "", install)


def news(changelog: str, since: str) -> str:
    """The parts of CHANGELOG.md about versions after `since`."""
    parts = re.split(r"(?m)^## ", changelog)[1:]
    return "\n".join(p.split("\n", 1)[-1].strip() for p in parts if _numbers(p.split("(")[0]) > _numbers(since))


def _opened(blob: bytes, tmp: str) -> Path:
    """A downloaded copy of the code, unpacked into tmp."""
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tar:
        tar.extractall(tmp, filter="data")
    (top,) = [p for p in Path(tmp).iterdir() if p.is_dir()]
    if not (top / "waraqa" / "__main__.py").exists():
        raise RuntimeError("that release doesn't look like Waraqa")
    return top


def keep_beside(blob: bytes, version: str):
    """For the ready-made package: put a version in the data folder, where start.py finds it.
    It only gets its name once it's complete."""
    code = Path(os.environ.get("WARAQA_DATA", "data")) / "code"
    code.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=code, prefix="new-") as tmp:
        top = _opened(blob, tmp)
        if f'__version__ = "{version}"' not in (top / "waraqa" / "__init__.py").read_text(encoding="utf-8"):
            raise RuntimeError("the release and its code have different version numbers")
        shutil.rmtree(code / version, ignore_errors=True)
        top.replace(code / version)
    (code / "state.json").unlink(missing_ok=True)      # asked for again: another chance


def unpack(blob: bytes, keep=KEEP):
    """Put a downloaded copy of the code in place, leaving `keep` alone."""
    with tempfile.TemporaryDirectory() as tmp:
        top = _opened(blob, tmp)
        for item in top.iterdir():
            if item.name in keep or item.name.startswith(".git"):
                continue
            dest = APP / item.name
            if item.is_dir():
                shutil.rmtree(dest, ignore_errors=True)
                shutil.copytree(item, dest)
            else:
                shutil.copy2(item, dest)
