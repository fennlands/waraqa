"""Updating installs only newer published releases, and never touches your files.
Run: python tests/test_update.py /tmp/update"""
import io
import json
import os
import shutil
import sys
import tarfile
from pathlib import Path

sys.path.insert(0, os.getcwd())
from waraqa import update

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/update")
shutil.rmtree(OUT, ignore_errors=True)
(OUT / "waraqa").mkdir(parents=True)
(OUT / "waraqa" / "old.py").write_text("old")
(OUT / "config.toml").write_text("mine")
(OUT / "docker-compose.yml").write_text("mine")
os.environ["WARAQA_REPO"] = "someone/waraqa"
buf = io.BytesIO()
with tarfile.open(fileobj=buf, mode="w:gz") as tar:
    for name in ("waraqa/__main__.py", "config.toml", "docker-compose.yml", "README.md"):
        info = tarfile.TarInfo(f"someone-abc/{name}"); info.size = 3
        tar.addfile(info, io.BytesIO(b"new"))
tag = "v99.0.0"
update.APP = OUT
update._get = lambda url: buf.getvalue() if url == "tar" else json.dumps(
    {"tag_name": tag, "tarball_url": "tar", "published_at": "2027-02-03T10:00:00Z", "body": "- Better <b>covers</b>"}).encode()
# Looking changes nothing.
new = update.available()
assert (new.version, new.released[:10]) == ("99.0.0", "2027-02-03") and (OUT / "waraqa/old.py").exists()
new.install()
assert (OUT / "waraqa/__main__.py").read_text() == "new" and not (OUT / "waraqa/old.py").exists()
assert (OUT / "config.toml").read_text() == (OUT / "docker-compose.yml").read_text() == "mine"
tag = "v0.0.1"
assert update.available() is None, "an older release isn't offered"
tag = "v99.0.0"
# The ready-made package keeps new versions beside its data, and leaves its own code alone.
import base64
os.environ.update(WARAQA_PACKAGED="1", WARAQA_DATA=str(OUT / "data"))
def release(version, needs, code=None):
    global buf, tag
    buf, tag = io.BytesIO(), "v" + version
    files = {"waraqa/__main__.py": "x", "waraqa/__init__.py": code or f'__version__ = "{version}"\n__needs__ = {needs}\n'}
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, text in files.items():
            info = tarfile.TarInfo(f"someone-abc/{name}"); info.size = len(text)
            tar.addfile(info, io.BytesIO(text.encode()))
    update._get = lambda url: (buf.getvalue() if url == "tar" else
        json.dumps({"content": base64.b64encode(files["waraqa/__init__.py"].encode()).decode()}).encode() if "/contents/" in url else
        json.dumps({"tag_name": tag, "tarball_url": "tar", "published_at": "", "body": ""}).encode())
before = (OUT / "waraqa/__main__.py").read_text()
release("99.1.0", 1)
update.available().install()
assert (OUT / "data/code/99.1.0/waraqa/__main__.py").exists() and (OUT / "waraqa/__main__.py").read_text() == before
release("99.2.0", 1)
real, buf = buf, io.BytesIO(buf.getvalue()[:60])                       # the connection drops halfway
try:
    update.available().install()
    raise SystemExit("half a download was installed")
except Exception:
    assert [p.name for p in (OUT / "data/code").iterdir()] == ["99.1.0"], "nothing left behind"
release("99.3.0", 1, '__version__ = "1.0.0"\n__needs__ = 1\n')
try:
    update.available().install()
    raise SystemExit("the wrong code was installed")
except RuntimeError:
    pass
release("99.4.0", 2)
assert update.available().install is None, "it needs a newer package"

# Settings offers it, and only its second button installs.
from waraqa import __released__, __version__, pages, server
shown = pages.news({"new": new})["fresh"]
assert (shown["version"], shown["released"], shown["install"], shown["byHand"]) == ("99.0.0", "3 February 2027", True, False) and any("Better" in n["t"] for n in shown["notes"])
other = pages.news({"new": update.available()})["fresh"]
assert not other["install"] and other["byHand"] and pages.news({})["fresh"] is None
server.check_update()
assert server._update["new"].version == "99.4.0" and not server._update["busy"]
server.install_update()                      # a package: nothing to install, and it must not restart
server._status["running"] = True
server._update["new"] = new
server.install_update()
assert "printing" in server._update["msg"] and not server._update["busy"], "never in the middle of an issue"

# Older packages can't run code that needs something they don't have. If this fails, decide whether
# __needs__ and WARAQA_PACKAGED have to go up, then put the new fingerprint here.
import hashlib
from waraqa import __needs__
root = Path(update.__file__).parent.parent
docker = (root / "Dockerfile").read_text()
assert f"WARAQA_PACKAGED={__needs__} " in docker
mark = hashlib.sha256(b"".join((root / f).read_bytes() for f in ("Dockerfile", "requirements.txt", "start.py"))).hexdigest()[:12]
assert mark == "36389691fde2", f"the package changed: {mark}"

# The number, the date and the changelog agree.
log = (Path(update.__file__).parent.parent / "CHANGELOG.md").read_text(encoding="utf-8")
assert log.split("## ")[1].startswith(f"{__version__} ({update.nice_date(__released__)})"), "CHANGELOG.md needs this version at the top"
assert update.news(log, "0.0.9").count("- ") > 0 and update.news(log, __version__) == ""
three = "# New\n\n## 0.10.0 (x)\n\n- C\n\n## 0.9.1 (x)\n\n- B\n\n## 0.9.0 (x)\n\n- A\n"
assert [update.news(three, v).count("- ") for v in ("0.8.9", "0.9.0", "0.9.1", "0.10.0")] == [3, 2, 1, 0]
from waraqa import pages
notes = "New\r\n- **One** thing\r\n  that goes on\r\n- Two\r\n\r\nChanged\r\n- `Three`"
said = pages.news({"new": update.Update("9.0.0", "2027-01-02", notes, None)})["fresh"]["notes"]
assert [n["t"] for n in said] == ["One thing that goes on", "Two", "Three"], said
print("update: all checks passed")
