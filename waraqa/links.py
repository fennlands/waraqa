"""Reading article links off a web page, and recognising the same article however it is linked."""
import re
import urllib.parse

from lxml import html as lhtml


def key(url: str) -> str:
    """Same article, however it's linked: no scheme, www, query, fragment or trailing slash."""
    p = urllib.parse.urlsplit(url.strip())
    host = p.netloc.lower().removeprefix("www.")
    return urllib.parse.unquote(host + p.path.rstrip("/")).lower()


def page_links(page, base: str, pattern: str = "", outbound: bool = False,
               headings: bool = False) -> list[tuple[str, str]]:
    """Article links on a web page, in page order: [(url, title)].
    outbound=False: links on the same site; outbound=True: links to other sites.
    headings=True: when a link wraps a heading (headline + summary), its title is the heading."""
    if isinstance(page, bytes):
        m = re.search(rb'charset=["\']?([\w-]+)', page[:4000])
        try:
            page = page.decode(m.group(1).decode() if m else "utf-8")
        except (LookupError, UnicodeDecodeError):
            page = page.decode("utf-8", "replace")
    page = re.sub(r"^\s*<\?xml[^>]*\?>", "", page)
    doc = lhtml.fromstring(page)
    host = urllib.parse.urlsplit(base).netloc.lower().removeprefix("www.")
    rx = re.compile(pattern) if pattern else None
    found, order = {}, []
    for a in doc.iter("a"):
        href = a.get("href")
        if not href or href.startswith(("#", "mailto:", "javascript:")):
            continue
        url = urllib.parse.urljoin(base, href)
        p = urllib.parse.urlsplit(url)
        if p.scheme not in ("http", "https", "file"):
            continue
        same = p.scheme == "file" or p.netloc.lower().removeprefix("www.") == host
        if same == outbound and p.scheme != "file":
            continue
        if outbound and (p.path in ("", "/") or p.scheme == "file" and not p.path.endswith(".html")):
            continue
        if rx and not rx.search(urllib.parse.unquote(p.path)):
            continue
        k = key(url)
        heads = a.xpath(".//h1|.//h2|.//h3|.//h4") if headings else []
        title = " ".join((heads[0] if heads else a).text_content().split())
        if headings and k in found and found[k][2]:
            continue                       # already have its headline; the rest is the summary
        if k not in found:
            found[k] = [url, title, bool(heads)]
            order.append(k)
        elif bool(heads) or len(title) > len(found[k][1]):
            found[k][1:] = [title, bool(heads)]
    return [tuple(found[k][:2]) for k in order]
