"""A username and password for the pages and the catalog. Chosen in Settings and kept in data/login.json (never the
password itself), or set in the stack with WARAQA_PASSWORD, with any username. Forgotten it? Delete login.json."""
import base64
import hashlib
import hmac
import json
import os
import time

from . import config

_known = {}                      # logins that were right, so that the slow check runs once for each


def _file():
    return config.data_root() / "login.json"


def in_stack() -> bool:
    return bool(os.environ.get("WARAQA_PASSWORD", ""))


def _saved() -> dict:
    """{} when there's none. A file that can't be read isn't the same as none: it locks, and the log says so."""
    try:
        data = json.loads(_file().read_text(encoding="utf-8"))
        return {k: str(data[k]) for k in ("user", "salt", "hash")}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, KeyError, TypeError):
        print("[waraqa] data/login.json can't be read, so nobody can sign in. Delete it to start again.", flush=True)
        return {"user": "", "salt": "", "hash": "unreadable"}


def user() -> str:
    return "" if in_stack() else _saved().get("user", "")


def on() -> bool:
    return in_stack() or bool(_saved())


def _hash(password: bytes, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password, salt.encode(), 200_000).hex()


def save(name: str, password: str):
    """Raises ValueError in plain words."""
    name = name.strip()
    if in_stack():
        raise ValueError("The password is set in your stack. Change it there.")
    if not name or ":" in name or len(name) > 60:
        raise ValueError("Choose a username, without a colon in it.")
    if len(password) < 6 or len(password) > 200:
        raise ValueError("The password needs at least 6 characters.")
    salt, file = os.urandom(16).hex(), _file()
    file.parent.mkdir(parents=True, exist_ok=True)
    tmp = file.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        json.dump({"user": name, "salt": salt, "hash": _hash(password.encode(), salt)}, f)
    tmp.replace(file)
    _known.clear()


def check(password: str):
    """Before a login is changed or turned off: is this the password it has now? Being signed in isn't enough, since a
    browser stays signed in, and anyone could be sitting at it. Raises ValueError in plain words."""
    saved = {} if in_stack() else _saved()
    if saved and not password:
        raise ValueError("Type your old password first.")
    if saved and not hmac.compare_digest(_hash(password.encode(), saved["salt"]), saved["hash"]):
        time.sleep(1)                                      # guessing is slow
        raise ValueError("That isn't your old password.")


def remove():
    if in_stack():
        raise ValueError("The password is set in your stack. Remove it there.")
    _file().unlink(missing_ok=True)
    _known.clear()


def allows(header: str) -> bool:
    """Is this Authorization header right? Always, when there's no password."""
    stack, saved = os.environ.get("WARAQA_PASSWORD", ""), {}
    if not stack:
        saved = _saved()
        if not saved:
            return True
    kind, _, value = (header or "").partition(" ")
    if kind.lower() != "basic":
        return False
    try:
        name, _, password = base64.b64decode(value).partition(b":")
    except ValueError:
        return False
    if stack:
        return hmac.compare_digest(password, stack.encode())
    mark = hashlib.sha256(value.encode() + saved["salt"].encode() + saved["hash"].encode()).digest()
    if mark in _known:
        return True
    right = hmac.compare_digest(_hash(password, saved["salt"]), saved["hash"]) & hmac.compare_digest(name, saved["user"].encode())
    if right:
        _known[mark] = True
    return right
