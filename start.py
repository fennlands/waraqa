"""Starts the ready-made package: runs the newest version of Waraqa that works.

The package carries one version. "Update now" keeps newer ones in the data folder (code/0.3.0, code/0.3.1…), so the
package itself doesn't change. A new version has three minutes to start. If it doesn't, the one before it runs instead,
and Settings says so."""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
CODE = Path(os.environ.get("WARAQA_DATA", "/data")) / "code"
STATE = CODE / "state.json"             # {"failed": "0.3.1"}: a version that didn't start
READY = Path(os.environ.get("WARAQA_READY", "/tmp/waraqa-ready"))
PATIENCE = float(os.environ.get("WARAQA_START_SECONDS", 180))
UPDATED = 3                             # how Waraqa exits after an update
child = None


def say(text):
    print(time.strftime("%d %b %H:%M"), text, flush=True)


def about(folder: Path) -> tuple[tuple, int]:
    """(version, the package it needs) of a copy of the code; raises if it isn't one."""
    text = (folder / "waraqa" / "__init__.py").read_text(encoding="utf-8")
    version = re.search(r'(?m)^__version__ = "(\d+)\.(\d+)\.(\d+)"', text)
    needs = re.search(r"(?m)^__needs__ = (\d+)", text)
    return tuple(map(int, version.groups())), int(needs[1])


def failed() -> str:
    try:
        return str(json.loads(STATE.read_text(encoding="utf-8")).get("failed", ""))
    except (OSError, ValueError, AttributeError):
        return ""


def choices() -> list[tuple[tuple, Path]]:
    """Every version that could run here, newest first. The package's own is always one of them."""
    own, package = about(HERE)
    found = [(own, HERE)]
    for folder in CODE.iterdir() if CODE.is_dir() else []:
        try:
            version, needs = about(folder)
        except Exception:
            continue                    # half a download, or something else
        if version > own and needs <= package and folder.name == name(version) != failed():
            found.append((version, folder))
    return sorted(found, reverse=True)


name = lambda version: ".".join(map(str, version))


def run(folder: Path, went_back: str, broken: list) -> tuple[bool, int]:
    """Run one version until it stops. (Did it come up properly?, its exit code)"""
    global child
    READY.unlink(missing_ok=True)
    env = dict(os.environ, WARAQA_READY=str(READY), WARAQA_WENT_BACK=went_back)
    child = subprocess.Popen([sys.executable, "-m", "waraqa", "serve"], cwd=folder, env=env)
    end = time.monotonic() + PATIENCE
    while child.poll() is None and not READY.exists():
        if time.monotonic() > end:
            child.kill()
            return False, child.wait()
        time.sleep(0.2)
    if not READY.exists():
        return False, child.returncode
    remember(went_back)
    for bad in broken:                  # only now that another version works is it their fault
        shutil.rmtree(bad, ignore_errors=True)
    tidy(folder)
    return True, child.wait()


def remember(went_back: str):
    try:
        if went_back != failed():
            CODE.mkdir(parents=True, exist_ok=True)
            STATE.write_text(json.dumps({"failed": went_back}), encoding="utf-8")
    except OSError as exc:
        say(f"couldn't write {STATE}: {exc}")


def tidy(running: Path):
    """Keep the version that's running and the one before it."""
    keep = {running} | {f for _, f in choices()[:2]}
    for folder in CODE.iterdir() if CODE.is_dir() else []:
        if folder.is_dir() and folder not in keep and re.fullmatch(r"\d+\.\d+\.\d+", folder.name):
            shutil.rmtree(folder, ignore_errors=True)


def stop(number, _frame):
    if child and child.poll() is None:
        child.send_signal(number)
        try:
            child.wait(8)
        except subprocess.TimeoutExpired:
            child.kill()
    sys.exit(0)


def main():
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    while True:
        went_back, broken, code = failed(), [], 1
        for version, folder in choices():
            came_up, code = run(folder, went_back, broken)
            if came_up:
                break
            say(f"version {name(version)} didn't start (exit code {code})")
            if folder != HERE:
                went_back = went_back if broken else name(version)
                broken.append(folder)
        if not came_up or code != UPDATED:
            sys.exit(code)              # Docker starts the container again


if __name__ == "__main__":
    main()
