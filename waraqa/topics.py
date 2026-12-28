"""Topics an issue can favour: a name, and the beginnings of the words that belong to it."""
import re

from .words import _norm_ar, tokens

TOPICS = {
    "Technology": "technolog software comput robot chip algorithm digital internet تقني تكنولوجي برمج حاسوب روبوت خوارزم",
    "Politics": "politic parliament government minister diplomat senat elect سياس برلمان حكوم وزير دبلوماس انتخاب",
    "Economy": "econom market trade inflation bank tax industr اقتصاد سوق تجار تضخم بنك ضريب صناع",
    "Design": "design architect typograph furniture building interior graphic تصميم معمار عمار خطوط اثاث",
    "History": "histor ancient medieval archaeolog empire archive centur تاريخ قديم اثار امبراطور ارشيف",
    "Psychology": "psycholog mind brain emotion memor cognit behavio نفس دماغ ذاكر مشاعر سلوك",
    "Health": "health medic hospital diseas doctor nutrition sleep صح طب مستشف مرض طبيب تغذي",
}


def name(topic: str) -> str:
    return topic.partition(":")[0].strip()


def own(topic: str) -> bool:
    """One you made: it has words of its own, or isn't in the list above."""
    return bool(name(topic)) and (bool(topic.partition(":")[2].strip()) or name(topic) not in TOPICS)


def words(topic: str) -> list:
    """A topic as the settings file has it: one of the names above, or "Coffee: roast, espresso"."""
    name, _, own = topic.partition(":")
    listed = TOPICS.get(name.strip()) if not own.strip() else None
    raw = listed.split() if listed else [w for w in re.split(r"[,،]", own)] + [name]
    return [_norm_ar(w) if re.search("[\u0600-\u06FF]", w) else w for w in (w.strip().lower() for w in raw) if w]


def strength(topics: list, title: str, text: str, lang: str) -> float:
    """0–1: how much a story is about any of these. One in its headline is enough; in the text, it takes a few."""
    if not topics:
        return 0.0
    head, body = tokens(title, lang), tokens(text, lang)
    best = 0.0
    for topic in topics:
        # Two words together ("night train") are looked for as they are.
        single = tuple(w for w in topic if " " not in w)
        pairs = [w for w in topic if " " in w]
        low = title.lower()
        if single and any(t.startswith(single) for t in head) or any(p in low for p in pairs):
            return 1.0
        hits = (sum(t.startswith(single) for t in body) if single else 0) + sum(text.lower().count(p) for p in pairs)
        best = max(best, min(0.8, hits / max(1, len(body) / 250) / 4 if len(body) > 250 else 0.4 * min(hits, 2)))
    return best
