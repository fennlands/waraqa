"""What an issue or a source leaves out: a kind of story, or a word of your own.

A kind is found by the words sites put in its headlines, by where it sits on the site, and by the labels
the site gives it. Your own words are looked for in the same three places."""
import re

# id: (what the pages call it, words in the headline, parts of the link, the site's labels)
KINDS = {
    "sport": ("Sport", (), ("/sport/", "/sports/", "/football/"), ("sport", "sports", "football", "رياضة")),
    "opinion": ("Opinion", ("opinion:", "opinion |", "| opinion", "رأي:"), ("/opinion/", "/opinions/", "/commentisfree/", "/ideas/"),
                ("opinion", "opinions", "op-ed", "comment", "commentary", "رأي", "مقالات رأي")),
    "video": ("Video and audio", ("in pictures", "photos:", "video:", "watch:", "بالصور", "فيديو"),
              ("/video/", "/videos/", "/video-", "/audio/", "/sounds/", "/gallery/"), ("video", "videos", "audio", "فيديو")),
    "live": ("Live updates", ("live:", "– live", "- live", "live updates", "as it happened", "what we know", "مباشر"),
             ("/live/", "/live-", "/live-news/"), ("live", "live updates")),
    "quizzes": ("Quizzes", ("quiz", "crossword"), ("/quiz/", "/quizzes/", "/crosswords/", "/puzzles/"), ("quiz", "quizzes", "crosswords", "puzzles")),
    "podcasts": ("Podcasts", ("podcast",), ("/podcast/", "/podcasts/"), ("podcast", "podcasts", "بودكاست")),
}
LABELS = {k[0] for k in KINDS.values()}


def own(word: str) -> bool:
    """A word of your own, not one of the kinds above."""
    return bool(word.strip()) and word not in KINDS


def _has(word: str, title: str, link: str, tags) -> bool:
    word = word.strip().lower()
    if not word:
        return False
    if "/" in word:
        return word in link
    if re.search("[\u0600-\u06FF]", word):          # "and", "the" and "for" are joined to an Arabic word
        return word in title or any(word in t for t in tags)
    whole = re.compile(rf"(?<!\w){re.escape(word)}(?!\w)")
    slug = re.sub(r"\W+", "-", word).strip("-")
    return bool(whole.search(title) or any(whole.search(t) for t in tags) or slug and f"/{slug}/" in link)


def why(words, title: str, link: str, tags=()) -> str:
    """The kind or word this story has, as the pages call it; "" when it has none of them."""
    title, link, tags = title.lower(), link.lower(), [t.lower() for t in tags]
    for w in words:
        if w in KINDS:
            label, heads, parts, labels = KINDS[w]
            if any(h in title for h in heads) or any(p in link for p in parts) or any(t in labels for t in tags):
                return label
        elif _has(w, title, link, tags):
            return w
    return ""


def has_any(words: str, title: str, link: str, tags=()) -> bool:
    """"Must contain": any of these words, separated by commas."""
    wanted = [w for w in words.split(",") if w.strip()]
    return not wanted or any(_has(w, title.lower(), link.lower(), [t.lower() for t in tags]) for w in wanted)
