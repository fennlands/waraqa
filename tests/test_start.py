"""The package's starter runs the newest version that works, and goes back when one doesn't.
Run: python tests/test_start.py /tmp/start"""
import atexit
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/start")
shutil.rmtree(OUT, ignore_errors=True)
APP, CODE = OUT / "app", OUT / "data/code"
GOOD = """import os, pathlib, time
pathlib.Path(os.environ["WARAQA_READY"]).touch()
pathlib.Path(os.environ["LOG"]).open("a").write(VERSION + " back:" + os.environ["WARAQA_WENT_BACK"] + "\\n")
go = pathlib.Path(os.environ["LOG"] + ".exit")
while not go.exists(): time.sleep(.05)
code = int(go.read_text()); go.unlink(); raise SystemExit(code)"""
CRASH, HANG, QUITS = "raise SystemExit(1)", "import time; time.sleep(60)", "raise SystemExit(3)"


def put(folder, version, body=GOOD, needs=1):
    (folder / "waraqa").mkdir(parents=True, exist_ok=True)
    (folder / "waraqa/__init__.py").write_text(f'__version__ = "{version}"\n__needs__ = {needs}\n')
    (folder / "waraqa/__main__.py").write_text(f"VERSION = {version!r}\n" + body)


log = OUT / "log"
put(APP, "0.3.0")
shutil.copy(Path(__file__).parent.parent / "start.py", APP)
env = dict(os.environ, WARAQA_DATA=str(OUT / "data"), WARAQA_READY=str(OUT / "ready"), LOG=str(log), WARAQA_START_SECONDS="2")


def start():
    log.write_text("")
    p = subprocess.Popen([sys.executable, str(APP / "start.py")], env=env, stdout=subprocess.DEVNULL)
    atexit.register(lambda: p.poll() is None and p.terminate())      # leave nothing running if a check fails
    return p


def sees(*lines):
    end = time.time() + 15
    while log.read_text().splitlines() != list(lines):
        assert time.time() < end, (log.read_text(), lines)
        time.sleep(0.05)


def leave(code):
    tmp = Path(str(log) + ".tmp")
    tmp.write_text(str(code))
    tmp.replace(str(log) + ".exit")


p = start()
sees("0.3.0 back:")
put(CODE / "0.3.1", "0.3.1"); leave(3)                                   # an update that works
sees("0.3.0 back:", "0.3.1 back:")
put(CODE / "0.3.2", "0.3.2", CRASH); leave(3)                            # one that crashes
sees("0.3.0 back:", "0.3.1 back:", "0.3.1 back:0.3.2")
time.sleep(.4)
assert json.loads((CODE / "state.json").read_text()) == {"failed": "0.3.2"} and not (CODE / "0.3.2").exists()
leave(1); assert p.wait(10) == 1, "an ordinary crash is Docker's to restart"

p = start(); sees("0.3.1 back:0.3.2")                                    # it remembers, and doesn't try again
put(CODE / "0.4.0", "0.4.0", HANG); leave(3)                             # one that never comes up
sees("0.3.1 back:0.3.2", "0.3.1 back:0.4.0")
put(CODE / "0.4.1", "0.4.1", QUITS); put(CODE / "0.4.05", "0.4.05"); put(CODE / "0.3.9", "0.3.9", CRASH); leave(3)   # two bad ones at once
sees("0.3.1 back:0.3.2", "0.3.1 back:0.4.0", "0.3.1 back:0.4.1")
put(CODE / "0.5.0", "0.5.0", needs=2)                                    # needs a newer package
(CODE / "new-abc/waraqa").mkdir(parents=True)                             # half a download
put(CODE / "0.4.2", "0.4.2"); time.sleep(.4); (CODE / "state.json").unlink(); leave(3)
sees("0.3.1 back:0.3.2", "0.3.1 back:0.4.0", "0.3.1 back:0.4.1", "0.4.2 back:")
p.send_signal(signal.SIGTERM); assert p.wait(10) == 0

put(APP, "0.6.0"); p = start(); sees("0.6.0 back:"); time.sleep(.3)      # a newer package wins, and old ones go
assert not [f.name for f in CODE.iterdir() if f.name[0] == "0"]
p.terminate(); p.wait(10)
put(APP, "0.6.0", CRASH); put(CODE / "0.7.0", "0.7.0", CRASH); p = start()
assert p.wait(15) == 1 and not (CODE / "state.json").exists() and (CODE / "0.7.0").exists(), "nothing starts: don't blame the update"
print("start: all checks passed")
