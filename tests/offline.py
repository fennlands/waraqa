"""Import this in a test, and nothing it does reaches a real website: only files and this computer answer."""
from urllib.parse import urlsplit

from waraqa import feeds

_was = feeds._get_once


def _get_once(url, *a, **k):
    if urlsplit(url).hostname not in ("127.0.0.1", "localhost"):
        raise ConnectionError(f"the tests stay offline: {url[:80]}")
    return _was(url, *a, **k)


feeds._get_once, feeds.RETRY_WAITS = _get_once, ()
