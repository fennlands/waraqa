"""Sources the settings page offers with one tap. Each was tried on the date below. Try them again with:
python tests/try_suggestions.py

A source prints full articles only when there's a reason to think its publisher is fine with that:
  full="licence"   it invites others to republish its articles (Creative Commons or its own rules)
  full="feed"      the whole article is already in its feed, and nothing else is fetched, as in a feed reader
Every other one starts as headlines and summaries from its feed, in In Brief. Someone can switch theirs
to full articles in its settings. Checked against the publishers' own pages in December 2026."""

TRIED = "2026-12-27"
_GUARDIAN = ["/live/", "/video/", "/gallery/", "/audio/", "/crosswords/"]
_BBC = ["/live/", "/videos/", "/audio/", "/sounds/"]


# What "Fill with examples" puts in a new issue: broad, and all free to print in full.
EXAMPLES = {"World": ["Global Voices", "The Conversation", "Global Voices Arabic"], "Culture": ["JSTOR Daily", "Literary Hub"], "Science": ["Quanta", "Mongabay"]}


def _s(name, url, days=2, full="", **more):
    """days: how old a story may be. Slow publications need longer than a newspaper does."""
    assert full in ("", "licence", "feed")
    return {"name": name, "url": url, "max_age_hours": days * 24, **{"licence": {}, "feed": {"fulltext": "feed"}, "": {"fulltext": "never"}}[full], **more}


def _ar(name, name_ar, url, days=2, **more):
    return _s(name, url, days, name_ar=name_ar, lang="ar", **more)


SOURCES = {
    "World": [
        _s("The Guardian", "https://www.theguardian.com/international/rss", ordered=True, skip=_GUARDIAN + ["/football/", "/sport/"]),
        _s("Axios", "https://api.axios.com/feed/top/", full="feed", ordered=True),
        _s("BBC News", "https://feeds.bbci.co.uk/news/world/rss.xml", skip=_BBC),
        _s("DW", "https://rss.dw.com/rdf/rss-en-world", skip=["/video-", "/live-"]),
        _s("NPR", "https://feeds.npr.org/1004/rss.xml"),
        _s("CBC News", "https://www.cbc.ca/webfeed/rss/rss-world"),
        _s("The Conversation", "https://theconversation.com/topics/geopolitics-4230/articles.atom", 5, full="licence"),
        _s("The Intercept", "https://theintercept.com/feeds/", 3, full="feed", featured_url="https://theintercept.com/"),
        _s("ProPublica", "https://www.propublica.org/feeds/propublica/main", 5, full="licence"),
        _s("Global Voices", "https://globalvoices.org/feed/", 5, full="licence"),
        _s("UN News", "https://news.un.org/feed/subscribe/en/news/all/rss.xml"),
        _ar("Al Jazeera Arabic", "الجزيرة", "https://www.aljazeera.net/aljazeerarss/a7c186be-1baa-4bd4-9d80-a84db769f779/"
            "73d0e1b4-532f-45ef-b135-bfdff8b8cab9", skip=["/sport/"]),
        _ar("BBC Arabic", "بي بي سي", "https://feeds.bbci.co.uk/arabic/rss.xml", skip=_BBC),
        _ar("DW Arabic", "دويتشه فيله", "https://rss.dw.com/rdf/rss-ar-all", skip=["/video-", "/live-"]),
        _ar("Independent Arabia", "اندبندنت عربية", "https://www.independentarabia.com/rss.xml", 3),
        _ar("Al Modon", "المدن", "https://www.almodon.com/rss"),
        _ar("Daraj", "درج", "https://daraj.media/feed/", 5),
        _ar("7iber", "حبر", "https://www.7iber.com/feed/", 7, full="feed"),
        _ar("Global Voices Arabic", "الأصوات العالمية", "https://ar.globalvoices.org/feed/", 14, full="licence")],
    "Economy": [
        _s("The Conversation Business", "https://theconversation.com/us/business/articles.atom", 10, full="licence"),
        _s("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml", skip=_BBC),
        _s("CNBC", "https://www.cnbc.com/id/100003114/device/rss/rss.html", skip=["/video/"]),
        _s("The Guardian Business", "https://www.theguardian.com/business/rss", 3, skip=_GUARDIAN),
        _s("NPR Business", "https://feeds.npr.org/1006/rss.xml", 3),
        _s("Wolf Street", "https://wolfstreet.com/feed/", 3)],
    "Technology": [
        _s("Ars Technica", "https://feeds.arstechnica.com/arstechnica/index"),
        _s("TechCrunch", "https://techcrunch.com/feed/"),
        _s("Rest of World", "https://restofworld.org/feed/latest", 5),
        _s("The Guardian Technology", "https://www.theguardian.com/technology/rss", 3, skip=_GUARDIAN),
        _s("IEEE Spectrum", "https://spectrum.ieee.org/feeds/feed.rss", 5),
        _s("The Markup", "https://themarkup.org/feeds/rss.xml", 14, full="feed"),
        _ar("Arageek", "أراجيك", "https://www.arageek.com/feed")],
    "Science": [
        _s("Quanta", "https://www.quantamagazine.org/feed/", 7),
        _s("Knowable", "https://knowablemagazine.org/rss", 7),
        _s("Nautilus", "https://nautil.us/feed/", 3),
        _s("ScienceAlert", "https://www.sciencealert.com/feed"),
        _s("Smithsonian", "https://www.smithsonianmag.com/rss/latest_articles/", 4),
        _s("NASA", "https://www.nasa.gov/feed/", 3, full="feed")],
    "Nature": [
        _s("Mongabay", "https://news.mongabay.com/feed/", 3, full="licence"),
        _s("Inside Climate News", "https://insideclimatenews.org/feed/", 3, full="licence"),
        _s("Grist", "https://grist.org/feed/", 5, full="licence"),
        _s("Carbon Brief", "https://www.carbonbrief.org/feed/", 14, full="feed")],
    "Culture": [
        _s("Aeon", "https://aeon.co/feed.rss", 5, skip=["/videos/"]),
        _s("Psyche", "https://psyche.co/feed.atom", 14, skip=["/films/"]),
        _s("Literary Hub", "https://lithub.com/feed/", 5, full="feed"),
        _s("The Guardian Books", "https://www.theguardian.com/books/rss", 3, skip=_GUARDIAN),
        _s("JSTOR Daily", "https://daily.jstor.org/feed/", 5, full="feed"),
        _s("Open Culture", "https://www.openculture.com/feed", 5, full="feed"),
        _s("Hyperallergic", "https://hyperallergic.com/rss/", 3),
        _s("Colossal", "https://www.thisiscolossal.com/feed/", 5, full="feed")],
    "Entertainment": [
        _s("The Guardian Culture", "https://www.theguardian.com/culture/rss", 3, skip=_GUARDIAN),
        _s("This Week in Videogames", "https://thisweekinvideogames.com/feed/", 3, max=1),
        _s("Polygon", "https://www.polygon.com/feed/"),
        _s("Rock Paper Shotgun", "https://www.rockpapershotgun.com/feed", 3)],
    "Sport": [
        _s("BBC Sport", "https://feeds.bbci.co.uk/sport/rss.xml", skip=_BBC),
        _s("The Guardian Sport", "https://www.theguardian.com/sport/rss", skip=_GUARDIAN)],
}


def _g(name, path, lang="en"):
    where = "hl=ar&gl=EG&ceid=EG:ar" if lang == "ar" else "hl=en-US&gl=US&ceid=US:en"
    return {"name": name, "url": f"https://news.google.com/rss{path}?{where}", "lang": lang}


# Never printed: only their headlines are read, to see what's widely covered.
COMPARE = [
    _g("Google News", ""),
    _g("Google News World", "/headlines/section/topic/WORLD"),
    _g("Google News Business", "/headlines/section/topic/BUSINESS"),
    _g("Google News Technology", "/headlines/section/topic/TECHNOLOGY"),
    _g("Google News Science", "/headlines/section/topic/SCIENCE"),
    _g("Google News Arabic", "", "ar"),
    {"name": "Reuters", "url": "https://news.google.com/rss/search?q=when:24h+site:reuters.com&ceid=US:en&hl=en-US&gl=US", "lang": "en"},
    {"name": "AP", "url": "https://flipboard.com/@associatedpress/top-stories-u7govdf1z.rss", "lang": "en"},
]
