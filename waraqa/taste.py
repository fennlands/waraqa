"""Your taste: how much a story resembles what you ticked on past shortlists, and what you save in Readeck.

Every article is compared by the words it uses with each one you liked, in its own language; what counts is its
closest matches. Nothing leaves this machine."""
import json
import math
from collections import Counter

from . import config, extract, readeck
from .words import tokens

FEW = 5                 # with fewer than this to learn from, it stays out of it


def _file(name):
    return config.data_root() / name


def _load(name, empty):
    try:
        return json.loads(_file(name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return empty


def _save(name, data):
    _file(name).parent.mkdir(parents=True, exist_ok=True)
    tmp = _file(name).with_suffix(".new")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(_file(name))


def vectors(docs: list) -> list:
    df = Counter(t for d in docs for t in set(d))
    idf = {t: math.log((1 + len(docs)) / (1 + c)) + 1 for t, c in df.items()}
    out = []
    for d in docs:
        v = {t: (1 + math.log(c)) * idf[t] for t, c in Counter(d).items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        out.append({t: x / norm for t, x in v.items()})
    return out


def near(v: dict, others: list, k: int) -> float:
    def alike(a, b):
        if len(a) > len(b):
            a, b = b, a
        return sum(x * b.get(t, 0.0) for t, x in a.items())
    best = sorted((alike(v, o) for o in others), reverse=True)[:k]
    return sum(best) / len(best) if best else 0.0


def text_of(st, most=800) -> str:
    return (st.title + " ") * 2 + st.summary + " " + " ".join(extract.text_of(st.body).split()[:most])


def percentiles(values: dict) -> dict:
    """{id: value} as {id: 0..1}: where each stands among the others."""
    order = sorted(set(values.values()))
    if len(order) < 2:
        return {k: 0.5 for k in values}
    at = {v: i / (len(order) - 1) for i, v in enumerate(order)}
    return {k: at[v] for k, v in values.items()}


# ── what it learns from ──────────────────────────────────────────────
def learn(issue_id: str, day: str, rows: list):
    """rows: [{"key", "lang", "source", "text", "label"}]: 1 ticked, -1 suggested and unticked. Saving the
    same shortlist again replaces what it taught before."""
    old = [r for r in _load("taste.json", []) if (r.get("issue"), r.get("day")) != (issue_id, day)]
    _save("taste.json", (old + [{**r, "issue": issue_id, "day": day} for r in rows])[-800:])


def _saves(most: int = 300) -> list:
    """[(language, text)] of your newest saves in Readeck. Their text is kept, so it's read once."""
    if not readeck.connected():
        return []
    kept, out, new = _load("taste-cache.json", {}), [], False
    for b in readeck.bookmarks(most=most):
        id = str(b.get("id"))
        if id not in kept:
            st = readeck.story(b, config.Source(name="Readeck", url="", section=""))
            kept[id], new = {"lang": st.lang, "text": text_of(st)}, True
        out.append((kept[id]["lang"], kept[id]["text"]))
    if new:
        _save("taste-cache.json", kept)
    return out


def score(stories: list) -> dict:
    """{story id: 0..1}; stories in a language it knows too little of are left out."""
    from .plan import _log
    try:
        saves = _saves()
    except Exception as exc:
        _log(f"your taste: Readeck couldn't be read ({exc.__class__.__name__})")
        saves = []
    ticks, out = _load("taste.json", []), {}
    for lang in {s.lang for s in stories}:
        group = [s for s in stories if s.lang == lang]
        liked = [r["text"] for r in ticks if r["lang"] == lang and r["label"] > 0]
        passed = [r["text"] for r in ticks if r["lang"] == lang and r["label"] < 0]
        saved = [t for l, t in saves if l == lang]
        docs = [tokens(t, lang) for t in liked + passed + saved]
        vecs = vectors(docs + [tokens(text_of(s, 1500), lang) for s in group])
        a, b, c = len(liked), len(liked) + len(passed), len(docs)
        by_source = {}
        for r in ticks:
            if r["lang"] == lang:
                n = by_source.setdefault(r["source"], [0, 0])
                n[r["label"] < 0] += 1
        parts = []
        if len(liked) >= FEW:
            def from_ticks(s, v):
                yes, no = by_source.get(s.source.name, (0, 0))
                return 0.4 * (yes + 1) / (yes + no + 2) + 0.6 * max(0.0, near(v, vecs[:a], 3) - 0.5 * near(v, vecs[a:b], 3))
            parts.append(percentiles({s.id: from_ticks(s, v) for s, v in zip(group, vecs[c:])}))
        if len(saved) >= FEW:
            parts.append(percentiles({s.id: near(v, vecs[b:c], 5) for s, v in zip(group, vecs[c:])}))
        if parts:
            out |= {s.id: sum(p[s.id] for p in parts) / len(parts) for s in group}
    return out
