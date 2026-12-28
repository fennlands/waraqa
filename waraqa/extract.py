"""Turns web pages and feeds into clean article text."""
import re

from lxml import etree, html as lhtml

try:
    import trafilatura
except ImportError:  # the fallback extractor below is used instead
    trafilatura = None

KEEP = {"p", "h3", "h4", "blockquote", "ul", "ol", "li", "em", "i", "strong", "b",
        "a", "br", "sup", "sub", "pre", "code"}
RENAME = {"h1": "h3", "h2": "h3", "h5": "h4", "h6": "h4", "figcaption": "p", "q": "em"}
DROP = {"script", "style", "noscript", "iframe", "form", "button", "nav", "aside", "footer",
        "header", "svg", "video", "audio", "img", "picture", "figure", "source", "object",
        "embed", "input", "select", "textarea", "table", "template"}
JUNK_CLASS = re.compile(r"(share|social|related|newsletter|advert|promo|subscribe|signup|"
                        r"read-more|readmore|recommend|byline|caption-credit|cookie)", re.I)
# Text that sites put between the lines of an article. A line that starts with one is left out ("…" stands for anything).
# Settings can add to these and take them away.
JUNK = ["Read more:", "Related:", "Sign up for", "Subscribe to", "Advertisement", "The post … appeared first on", "اقرأ أيضا", "أخبار مقترحة"]
ARABIC = re.compile(r"[؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-﻿]")


def _starts(phrase: str) -> str:
    """However it's capitalised, and with any kind of alef or apostrophe."""
    if phrase == "Advertisement":
        return r"advertisement$"                # the word alone: a sentence can start with it
    out = re.escape(" ".join(phrase.replace("...", "…").split())).replace(r"\ ", r"\s+").replace("…", ".+")
    return re.sub("[اأإآ]", "[اأإآ]", re.sub("['’‘]", "['’‘]", out)) + (r"(?!\w)" if phrase[-1:].isalnum() else "")


def leave_out(own=(), gone=()):
    """own: your phrases. gone: which of the ones above you don't want."""
    global _junk
    phrases = [p for p in [*(x for x in JUNK if x not in gone), *own] if p.strip()]
    _junk = re.compile("^(" + "|".join(map(_starts, phrases)) + ")", re.I) if phrases else None


leave_out()


def detect_lang(text: str) -> str:
    letters = sum(ch.isalpha() for ch in text)
    if not letters:
        return "en"
    return "ar" if len(ARABIC.findall(text)) / letters > 0.3 else "en"


def words(text: str) -> int:
    return len(text.split())


def clean(fragment: str) -> str:
    """Sanitise an HTML fragment into a small set of XHTML block elements."""
    if not fragment or not fragment.strip():
        return ""
    try:
        root = lhtml.fragment_fromstring(fragment, create_parent="div")
    except (etree.ParserError, ValueError):
        return ""
    for el in list(root.iter()):
        if el is root or not isinstance(el.tag, str):
            if not isinstance(el.tag, str) and el.getparent() is not None:
                el.drop_tree()  # comments, processing instructions
            continue
        tag = el.tag.lower()
        cls = " ".join(filter(None, [el.get("class", ""), el.get("id", "")]))
        if tag in DROP or (cls and JUNK_CLASS.search(cls)):
            el.drop_tree()
            continue
    for el in list(root.iter()):
        if el is root or not isinstance(el.tag, str):
            continue
        tag = RENAME.get(el.tag.lower(), el.tag.lower())
        el.tag = tag
        href = el.get("href") if tag == "a" else None
        for attr in list(el.attrib):
            del el.attrib[attr]
        if tag not in KEEP:
            el.drop_tag()
        elif tag == "a" and href and href.startswith(("http://", "https://")):
            el.set("href", href)
        elif tag == "a":
            el.drop_tag()
    # Leading bare text and inline runs at the top level become paragraphs.
    out = []
    buf = [root.text or ""]
    def flush():
        txt = "".join(buf).strip()
        if txt:
            p = etree.Element("p")
            p.text = txt
            out.append(p)
        buf.clear()
    for child in list(root):
        if child.tag in ("p", "h3", "h4", "blockquote", "ul", "ol", "pre"):
            flush()
            tail = child.tail
            child.tail = None
            out.append(child)
            buf.append(tail or "")
        else:
            tail = child.tail or ""
            child.tail = None
            buf.append(etree.tostring(child, encoding="unicode", method="text"))
            buf.append(tail)
    flush()
    parts = []
    for el in out:
        text = " ".join(el.text_content().split()) if hasattr(el, "text_content") else \
            " ".join("".join(el.itertext()).split())
        if not text or (_junk and _junk.search(text)):
            continue
        parts.append(etree.tostring(el, encoding="unicode", method="xml"))
    return "\n".join(parts)


def text_of(xhtml: str) -> str:
    if not xhtml:
        return ""
    try:
        return " ".join(lhtml.fragment_fromstring(xhtml, create_parent="div").text_content().split())
    except Exception:
        return " ".join(re.sub(r"<[^>]+>", " ", xhtml).split())


def _meta(doc, *names):
    for n in names:
        for el in doc.xpath(f'//meta[@property="{n}" or @name="{n}"]'):
            if el.get("content"):
                return el.get("content").strip()
    return ""


def _fallback(doc) -> str:
    """A small readability-style extractor: pick the block with the most paragraph text."""
    for el in doc.xpath("//script|//style|//nav|//aside|//footer|//header|//form"):
        el.drop_tree()
    best, best_score = None, 0
    for cand in doc.xpath("//article|//main|//div|//section"):
        ps = cand.xpath("./p|./div/p")
        score = sum(len(p.text_content().strip()) for p in ps if len(p.text_content().strip()) > 40)
        if score > best_score:
            best, best_score = cand, score
    if best is None:
        return ""
    blocks = best.xpath(".//p|.//h2|.//h3|.//blockquote|.//ul")
    keep, seen = [], set()
    for b in blocks:
        if any(a in seen for a in b.iterancestors()):
            continue
        seen.add(b)
        keep.append(lhtml.tostring(b, encoding="unicode"))
    return "".join(keep)


def article(page: bytes, url: str) -> dict:
    """Extract {'html', 'image', 'lang', 'author'} from a downloaded page."""
    if isinstance(page, bytes) and not re.search(rb"charset|encoding=", page[:4000], re.I):
        # No declared encoding: lxml would guess Latin-1 and garble Arabic. Most of the web is UTF-8.
        try:
            page.decode("utf-8")
            page = b'<meta charset="utf-8">' + page
        except UnicodeDecodeError:
            pass
    try:
        doc = lhtml.document_fromstring(page)
    except (etree.ParserError, ValueError):
        return {"html": "", "image": "", "lang": "", "author": "", "title": ""}
    image = _meta(doc, "og:image", "twitter:image")
    author = _meta(doc, "author", "article:author")
    lang = (doc.get("lang") or "").split("-")[0].lower()
    body = ""
    if trafilatura is not None:
        try:
            body = trafilatura.extract(page.decode("utf-8", "replace"), url=url, output_format="html",
                                       include_comments=False, include_tables=False,
                                       include_images=False, include_links=False,
                                       favor_precision=True) or ""
        except Exception:
            body = ""
    if body and re.search(r"<body", body[:500], re.I):
        try:
            inner = lhtml.document_fromstring(body).body
            body = "".join(lhtml.tostring(c, encoding="unicode") for c in inner)
        except Exception:
            pass
    if not body:
        body = _fallback(doc)
    return {"html": clean(body), "image": image, "lang": lang, "title": _meta(doc, "og:title", "twitter:title"),
            "author": author if not author.startswith("http") else ""}
