"""The paper's pages, as XHTML for the EPUB."""
from datetime import datetime
import re
from html import escape
from zoneinfo import ZoneInfo

from lxml import html as lhtml

from . import extract
from .languages import LANGUAGES, local_name

CSS = """
@font-face { font-family: "Waraqa Serif"; src: url(fonts/CrimsonText-Regular.ttf); }
@font-face { font-family: "Waraqa Serif"; font-style: italic; src: url(fonts/CrimsonText-Italic.ttf); }
@font-face { font-family: "Waraqa Serif"; font-weight: bold; src: url(fonts/CrimsonText-Bold.ttf); }
@font-face { font-family: "Waraqa Naskh"; src: url(fonts/Amiri-Regular.ttf); }
@font-face { font-family: "Waraqa Naskh"; font-weight: bold; src: url(fonts/Amiri-Bold.ttf); }
@font-face { font-family: "Waraqa Arabic Head"; src: url(fonts/ScheherazadeNew-Regular.ttf); }
@font-face { font-family: "Waraqa Arabic Head"; font-weight: bold; src: url(fonts/ScheherazadeNew-Bold.ttf); }

body { font-family: "Waraqa Serif", "Noto Serif", serif; line-height: 1.32; margin: 0 2%; }
.rtl, [dir="rtl"] { direction: rtl; text-align: right; unicode-bidi: embed; }
.rtl .body p, .body[dir="rtl"] p { direction: rtl; text-align: __RTL_ALIGN__; }
[lang="ar"], .ar { font-family: "Waraqa Naskh", "Noto Naskh Arabic", "Noto Sans Arabic", serif;
  line-height: 1.6; }
a { color: inherit; text-decoration: none; }
a.src { text-decoration: underline; }
p { margin: 0; }


/* contents page (first page after the cover): centred headlines under section names.
   Every line is a div, not a p or a heading: KOReader's "justify / left align most text"
   tweaks force `body, p, li { text-align: ... !important }`, which beats the book's own
   centring on p; it keeps consecutive headings together and won't split tables, which
   spread the page over several screens. The short rules either side of a section name
   are inline-block spans; where a reader lacks inline-block they simply disappear. */
div.c-page { margin: 0 1%; }
div.c-page div { text-align: center; text-indent: 0; margin: 0; }
div.c-sec { font-size: 0.5em; letter-spacing: 0.22em; text-transform: uppercase; font-weight: bold;
  white-space: nowrap; line-height: 1.2; margin-top: 1.3em !important; margin-bottom: 0.2em !important; }
div.c-sec.c-first { margin-top: 0 !important; }
div.c-sec.ar { letter-spacing: 0; font-size: 0.64em; text-transform: none; }
span.c-rule { display: inline-block; width: 3.5em; height: 0; border-top: 1px solid #000;
  vertical-align: middle; margin: 0 1.4em; }
div.c-sec.ar span.c-rule { width: 2.7em; margin: 0 1.1em; }
div.c-h { font-size: 0.76em; line-height: 1.18; font-weight: normal; padding: 0.08em 0; }
div.c-sec.ar, div.c-h[dir="rtl"] { font-family: "Waraqa Arabic Head", "Waraqa Naskh", serif; }
div.c-h[dir="rtl"] { line-height: 1.3; }
div.c-h.c-lead { font-size: 1.08em; font-weight: bold; line-height: 1.08; letter-spacing: -0.01em; padding: 0.05em 0 0.15em 0; }
div.c-h.c-lead[dir="rtl"] { font-size: 1.0em; line-height: 1.3; }
div.c-h.c-brief { font-size: 0.7em; padding: 0.04em 0; }
div.c-more { font-size: 0.58em; font-style: italic; padding-top: 0.2em; }

/* in brief: a large title between heavy rules, then each item as source · time, headline and
   its first paragraph, thin rules between, a heavy rule to close. Divs only, so KOReader's
   alignment tweak and its keep-headings-together rule leave it alone. */
div.bp div { text-indent: 0; margin: 0; text-align: left; }
div.bp-title { font-size: 1.8em; line-height: 1.1; border-top: 4px solid #000; padding-top: 0.15em;
  margin-bottom: 0.2em !important; }
div.bi { border-top: 1px solid #000; padding: 0.55em 0 0.65em 0; }
div.bi.f { border-top: 4px solid #000; }
div.bi div.src { font-size: 0.55em; letter-spacing: 0.18em; text-transform: uppercase; }
div.bi div.hd { font-size: 1.12em; line-height: 1.15; margin: 0.15em 0 0.2em 0 !important; }
div.bi div.ex { font-size: 0.82em; line-height: 1.32; }
div.bp-end { border-top: 4px solid #000; }
div.bp div[dir="rtl"], div.bp div[dir="rtl"] div { text-align: right; }
div.bi[dir="rtl"] div.src { letter-spacing: 0; font-size: 0.7em; }
div.bi[dir="rtl"] div.hd { font-family: "Waraqa Arabic Head", "Waraqa Naskh", serif; font-weight: bold; font-size: 1.0em; line-height: 1.45; }
div.bi[dir="rtl"] div.ex { line-height: 1.6; }

/* article pages: photo first, then a small info line, the headline and the byline.
   Explicit text-align on the head so KOReader's justify tweak (which forces body, p, li)
   can't spread the headline's words apart. */
.art-pic { text-align: center; margin: 0 0 0.55em 0; }
.art-pic img { width: 100%; }
div.art-head div, h1.headline { text-align: left; text-indent: 0; margin: 0; }
div.art-kick { font-size: 0.55em; letter-spacing: 0.2em; text-transform: uppercase; font-weight: bold; }
h1.headline { font-size: 1.5em; line-height: 1.1; font-weight: normal; }
div.deck { font-size: 0.95em; line-height: 1.3; color: #333; }
div.byline { font-size: 0.55em; letter-spacing: 0.16em; text-transform: uppercase; }
div.art-head { margin-bottom: 0.9em; }
/* heavy: section, headline and summary, then the byline between a thin rule and a heavy one */
div.heavy div.art-kick { margin-bottom: 0.3em; }
div.heavy h1.headline { margin-bottom: 0.3em; }
div.heavy div.deck { margin-bottom: 0.7em; }
div.heavy div.byline { border-top: 1px solid #000; border-bottom: 4px solid #000; padding: 0.45em 0; }
/* the heading's words move as one block, so its rules are never split across pages */
div.art-words { page-break-inside: avoid; }
.art-pic { margin-bottom: 0.9em; }
[dir="rtl"] div.art-head div, [dir="rtl"] h1.headline { text-align: right; }
/* Arabic heading: section, headline, summary and byline in Scheherazade New; text stays in Amiri */
[dir="rtl"] div.art-head div, [dir="rtl"] h1.headline { font-family: "Waraqa Arabic Head", "Waraqa Naskh", serif; }
[dir="rtl"] div.art-kick, [dir="rtl"] div.byline { letter-spacing: 0; }
[dir="rtl"] div.art-kick { font-weight: bold; font-size: 0.68em; }
[dir="rtl"] div.byline { font-size: 0.68em; }
[dir="rtl"] h1.headline { font-weight: bold; font-size: 1.02em; line-height: 1.55; }
[dir="rtl"] div.deck { font-weight: normal; font-size: 0.76em; line-height: 1.7; color: #444; }
.body { text-align: __ALIGN__; }
.body p { text-indent: 1.2em; margin: 0; }
.body p.first, .body h3 + p, .body h4 + p, .body blockquote + p { text-indent: 0; }
.body h3, .body h4 { font-size: 1.0em; font-weight: bold; margin: 0.8em 0 0.2em 0; text-indent: 0; }
.body blockquote { margin: 0.6em 1.2em; font-style: italic; }
[lang="ar"] .body blockquote { font-style: normal; }
.body ul, .body ol { margin: 0.4em 0 0.4em 1.2em; }
div.end { text-align: center; text-indent: 0; margin: 0.8em 0 0.4em 0; font-size: 0.8em; }
.after { font-size: 0.72em; border-top: 1px solid #000; padding-top: 0.35em; margin-top: 0.3em; }
.after p { margin: 0.15em 0; }
.src { word-wrap: break-word; }
"""


def css(cfg) -> str:
    """Ragged text by default (left for English, right for Arabic); justified if justify = true."""
    j = getattr(cfg, "justify", False)
    return CSS.replace("__ALIGN__", "justify" if j else "left").replace("__RTL_ALIGN__", "justify" if j else "right")


def _x(s: str) -> str:
    return escape(s or "", quote=True)


def page(title: str, body: str, lang: str = "en") -> str:
    d = ' dir="rtl" class="rtl"' if lang == "ar" else ""
    return (f'<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n'
            f'<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" '
            f'xml:lang="{lang}" lang="{lang}"{d}>\n<head><meta charset="utf-8"/>'
            f'<title>{_x(title)}</title><link rel="stylesheet" type="text/css" href="style.css"/></head>\n'
            f'<body{d}>\n{body}\n</body>\n</html>\n')


def _dir(lang):
    return ' dir="rtl" lang="ar"' if lang == "ar" else ' lang="en"'


def _cls(lang):
    return " ar rtl" if lang == "ar" else ""


def _rtl_blocks(xhtml: str) -> str:
    """Mark every block in Arabic text as right-to-left (KOReader honours it per block)."""
    return re.sub(r"<(p|h1|h2|h3|h4|blockquote|li|ul|ol)(?=[ >])", r'<\1 dir="rtl"', xhtml)


def _local_time(dt: datetime | None, tz: str, lang: str) -> str:
    if not dt:
        return ""
    t = dt.astimezone(ZoneInfo(tz))
    if lang == "ar":
        return f"{t.day} {LANGUAGES["ar"].months[t.month - 1]}، {t:%H:%M}"
    return f"{t.day} {t:%b}, {t:%H:%M}"


def excerpt(story, n_words: int) -> str:
    text = story.summary or extract.text_of(story.body)
    w = text.split()
    return " ".join(w[:n_words]) + ("…" if len(w) > n_words else "")


def _trim_sentences(text: str, lang: str, target: int = 80) -> str:
    """At most about `target` words, ending at a sentence boundary when there is one."""
    words = text.split()
    if len(words) <= target * 1.3:
        return text
    sentences = re.split(r"(?<=[.!?؟])\s+", text)
    out, n = [], 0
    for sent in sentences:
        k = len(sent.split())
        if out and n + k > target * 1.25:
            break
        out.append(sent)
        n += k
        if n >= target * 0.6:
            break
    trimmed = " ".join(out)
    if len(trimmed.split()) > target * 1.3:          # one giant sentence: cut on words
        trimmed = " ".join(words[:target]).rstrip(",.;:،") + "…"
    return trimmed


def first_paragraph(story) -> str:
    """The first real paragraph of a story: from the article text when there is one (skipping
    datelines and one-line captions), otherwise the feed's own summary. Some feeds put a whole
    article in one block, so a long one stops at a sentence near 80 words."""
    text = ""
    if story.body:
        try:
            doc = lhtml.fromstring(f"<div>{story.body}</div>")
            need = 15 if story.lang == "ar" else 20
            for p in doc.iter("p"):
                t = " ".join(p.text_content().split())
                if len(t.split()) >= need:
                    text = t
                    break
        except Exception:
            pass
    if not text:
        text = " ".join((story.summary or "").split())
    if not text:
        return excerpt(story, 60)
    return _trim_sentences(text, story.lang)


def src_name(s):
    return s.outlet if s.source.kind == "readeck" else local_name(s.source, s.lang)


def section_label(cfg, name, lang):
    return next((local_name(s, lang) for s in cfg.sections if s.name == name), name)


def front(cfg, ed, file_of) -> str:
    """The first page after the cover: a contents page of headlines only, centred, grouped by
    section. The lead comes first and large under its section name (heavier rules); then the
    rest of that section, then each other section in order; In Brief at the foot.
    Tap a headline to go there."""

    rule = '<span class="c-rule"></span>'
    words = LANGUAGES[cfg.headings_in].words

    def label(sec, stories, cls=""):
        """A section name with a short rule either side, centred. Its stories' own name for it
        when they're all in one language."""
        langs = {s.lang for s in stories}
        name = local_name(sec, langs.pop()) if len(langs) == 1 else sec.name
        all_ar = extract.detect_lang(name) == "ar"
        c = "c-sec" + (" ar" if all_ar else "") + (f" {cls}" if cls else "")
        attrs = ' dir="rtl" lang="ar"' if all_ar else ""
        return f'<div class="{c}"{attrs}>{rule}{_x(name)}{rule}</div>'

    def head(s, cls=""):
        ar = ' dir="rtl" lang="ar"' if s.lang == "ar" else ""
        return f'<div class="c-h{(" " + cls) if cls else ""}"{ar}><a href="{file_of[s.id]}">{_x(s.title)}</a></div>'

    secs = [(sec, [s for s in ed.articles if s.section == sec.name]) for sec in cfg.sections]
    secs = [(sec, st) for sec, st in secs if st]
    lead = ed.lead if ed.lead in ed.articles else (ed.articles[0] if ed.articles else None)

    parts = []
    if lead:
        lsec, lst = next(((sec, st) for sec, st in secs if lead in st), (None, []))
        rest = [s for s in lst if s is not lead]
        if lsec is not None:
            parts.append(label(lsec, [lead] + rest, "c-first"))
        parts.append(head(lead, "c-lead"))
        parts += [head(s) for s in rest]
        secs = [(sec, st) for sec, st in secs if sec is not lsec]
    for i, (sec, st) in enumerate(secs):
        parts.append(label(sec, st, "" if (lead or i) else "c-first"))
        parts += [head(s) for s in st]

    # In Brief: two headlines and a link to the rest; all of them when there's nothing else.
    if ed.briefs:
        rtl = LANGUAGES[cfg.headings_in].rtl
        d = _dir(cfg.headings_in) if rtl else ""
        parts.append(f'<div class="c-sec{" ar" if rtl else ""}"{d}>{rule}<a href="briefs.xhtml">{_x(words["brief"])}</a>{rule}</div>')
        shown = 2 if ed.articles else len(ed.briefs)
        for b in ed.briefs[:shown]:
            ar = ' dir="rtl" lang="ar"' if b.lang == "ar" else ""
            parts.append(f'<div class="c-h c-brief"{ar}><a href="briefs.xhtml#{b.id}">{_x(b.title)}</a></div>')
        more = len(ed.briefs) - shown
        if more > 0:
            parts.append(f'<div class="c-more"{d}><a href="briefs.xhtml">{_x(words["more"](more))}</a></div>')

    return page(cfg.name, '<div class="c-page">\n' + "\n".join(parts) + "\n</div>")


def _ext(s, text: str) -> str:
    """Source name linked to the original article (opens in KOReader's browser)."""
    if not s.link.startswith(("http://", "https://")):
        return text
    return f'<a href="{escape(s.link, quote=True)}">{text}</a>'


def briefs(cfg, ed) -> str:
    """In Brief: each story as source · time, its headline and its first paragraph."""
    items = []
    for i, s in enumerate(ed.briefs):
        ex = first_paragraph(s)
        when = _local_time(s.published, cfg.timezone, s.lang)
        src = _ext(s, _x(src_name(s))) + (f" · {_x(when)}" if when else "")
        items.append(
            f'<div class="bi{" f" if i == 0 else ""}" id="{s.id}"{_dir(s.lang)}>'
            f'<div class="src">{src}</div><div class="hd">{_x(s.title)}</div>'
            + (f'<div class="ex">{_x(ex)}</div>' if ex else "") + "</div>")
    title = LANGUAGES[cfg.headings_in].words["brief"]
    d = _dir(cfg.headings_in) if LANGUAGES[cfg.headings_in].rtl else ""
    body = (f'<div class="bp"><div class="bp-title"{d}><a href="front.xhtml">{_x(title)}</a></div>\n'
            + "\n".join(items) + '\n<div class="bp-end"></div></div>')
    return page(title, body)


def deck(s) -> str:
    """The story's summary as a standfirst, unless it just repeats the opening of the text."""
    text = " ".join((s.summary or "").split())
    if not text or len(text) < 40:
        return ""
    words = lambda t: re.findall(r"\w+", t.lower())
    first = words(re.sub(r"<[^>]+>", " ", s.body or "")[:600])[:40]
    w = words(text)[:25]
    if w and sum(1 for x in w if x in first) / len(w) > 0.7:
        return ""
    if len(text) > 240:
        cut = text[:240]
        end = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))
        text = cut[:end + 1] if end > 80 else cut.rsplit(" ", 1)[0] + "…"
    return text


def ar_minutes(n: int) -> str:
    """Reading time in Arabic, with the right form for the number."""
    if n == 1:
        return "دقيقة"
    if n == 2:
        return "دقيقتين"
    if 3 <= n <= 10:
        return f"{n} دقائق"
    return f"{n} دقيقة"


def article(cfg, s) -> str:
    """The heading first (section, headline, summary, then the byline between a thin and a heavy
    rule), then the photo when there is one, then the text. The section name links back to the contents; the source to the original."""
    L = LANGUAGES[s.lang].words
    mins = round(max(1, s.minutes))
    span = f"{mins} min" if s.lang == "en" else ar_minutes(mins)
    pic = f'<div class="art-pic"><img src="images/{s.id}.jpg" alt=""/></div>' if s.image else ""
    body = s.body.replace("<p>", '<p class="first">', 1)
    rtl = ' dir="rtl"' if s.lang == "ar" else ""
    if rtl:
        body = _rtl_blocks(body)
    kick = f'<div class="art-kick"><a href="front.xhtml">{_x(section_label(cfg, s.section, s.lang))}</a></div>'
    who = f'{L["by"]} {s.author}'.strip() if s.author and len(s.author) < 60 else ""
    line = " · ".join(filter(None, [_x(who), _ext(s, _x(src_name(s))), _x(span)]))
    dk = deck(s)
    head = (f'<div class="art-head heavy"{rtl}><div class="art-words">{kick}<h1 class="headline">{_x(s.title)}</h1>'
            + (f'<div class="deck">{_x(dk)}</div>' if dk else "")
            + f'<div class="byline">{line}</div></div></div>')
    html = (f'<div class="article{_cls(s.lang)}"{_dir(s.lang)}>{head}{pic}'
            f'<div class="body"{rtl}>\n{body}\n</div><div class="end"><a href="front.xhtml">■</a></div></div>')
    return page(s.title, html, s.lang)


def cover_page(cfg) -> str:
    return page(cfg.name, '<div style="text-align:center;margin:0;padding:0">'
                          '<img src="images/cover.jpg" alt="" style="height:100%;max-width:100%"/></div>')
