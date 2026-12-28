"""Sites that refuse feed readers: their headlines through Google News, and an honest introduction.
Run: python tests/test_refused.py /tmp/refused"""
import os
import sys

sys.path.insert(0, os.getcwd())
from waraqa import __version__, check, feeds

assert "Waraqa/" + __version__ in feeds.UA and "github.com/fennlands/waraqa" in feeds.UA
assert not any(x in feeds.UA for x in ("Mozilla", "Chrome", "Safari", "Windows"))


class No(Exception):
    def __init__(self, code):
        self.code = code


def rss(*titles):
    return ("<rss><channel>" + "".join(f"<item><title>{t}</title><link>https://news.google.com/{i}</link></item>"
                                       for i, t in enumerate(titles)) + "</channel></rss>").encode()


asked, web = [], {}


def get(url, timeout=0, retry=True):
    asked.append(url)
    answer = next((v for k, v in web.items() if k in url), No(404))
    if isinstance(answer, Exception):
        raise answer
    return answer, url


feeds.get = get

# An Arabic site that refuses: the Arabic edition has more of its stories, so that's the one offered.
web.update({"hl=en-US": rss("One story in English - Site"), "hl=ar": rss("ارتفاع أسعار النفط - الشرق", "البنك المركزي يثبت الفائدة - الشرق"),
            "https://www.site.example": No(403)})
r = check.find("www.site.example")
assert r["ok"] and r["headlines"] and r["count"] == 2 and r["lang"] == "ar" and r["name"] == "الشرق", r
assert r["titles"] == ["ارتفاع أسعار النفط", "البنك المركزي يثبت الفائدة"] and "site:site.example&hl=ar" in r["url"]

# Its page opens but its feed refuses.
web["https://www.site.example"] = b'<html><head><link rel="alternate" type="application/rss+xml" href="https://feeds.site.example/x"></head></html>'
web["https://feeds.site.example"] = No(403)
assert check.find("www.site.example").get("headlines")

# Google News has nothing either, and a site that's merely missing or down: the reason, as before.
web.update({"hl=en-US": rss(), "hl=ar": rss(), "https://www.site.example": No(403)})
assert "refuses" in check.find("www.site.example")["error"]
asked.clear()
web["https://www.site.example"] = No(404)
assert "nothing at that address" in check.find("www.site.example")["error"] and len(asked) == 1
print("refused: all checks passed")
