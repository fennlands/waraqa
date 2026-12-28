"""Are two headlines about the same event, in English, Arabic or one of each? If so, it's printed once.

General words count as the same in both languages, from the list below, and names are compared by their consonants.
Two headlines match only when they share several of these, including something that happened. When in doubt they
don't: a repeat is better than a missing story."""
import re

from .words import STOP_AR, STOP_EN, WORD, _norm_ar

# Phrases, replaced by one word before anything else.
PHRASES_EN = [("cease-fire", "ceasefire"), ("prime minister", "premier"), ("central bank", "centralbank"), ("air strike", "airstrike")]
PHRASES_AR = [("وقف اطلاق النار", "هدنه"), ("اطلاق النار", "هجوم"), ("رئيس الوزراء", "بريمير"), ("رئيس الحكومه", "بريمير")]

# Things that happen, in general words, English | Arabic. They only help to recognise the same event in two languages:
# they don't choose stories, favour them or leave them out. "!" marks a turn: a later headline with one is news.
ACTIONS = """
attack!: attack strike airstrike bomb bombing bombard raid shelling hit | هجوم هجمات ضرب ضربه ضربات غاره غارات قصف استهداف يستهدف تستهدف تقصف يقصف
kill!: kill killed dead death die dies died killing | مقتل قتلي قتل يقتل تقتل وفاه يموت موت
wound: injured wounded injury injure hurt | اصابه جرحي جريح اصابات
explosion!: explosion blast explode | انفجار انفجارات تفجير
ceasefire!: ceasefire truce | هدنه
deal!: deal agreement agree accord sign signed treaty pact | اتفاق اتفاقيه يتفق تتفق يوقع توقع توقيع معاهده
release!: release released free freed | افراج يفرج تفرج اطلاق
arrest!: arrest arrested detain detained | اعتقال يعتقل تعتقل توقيف
resign!: resign resignation quit step | استقاله يستقيل
elect!: election elected vote win won wins | انتخاب انتخابات تصويت يفوز فوز فاز
war!: war invade invasion | حرب غزو
withdraw!: withdraw withdrawal pullout | انسحاب ينسحب تنسحب
sanction!: sanction | عقوبات
capture!: capture seize seized | سيطره يسيطر تسيطر احتجاز
reject!: reject refuse rejection | يرفض ترفض رفض
approve!: approve approved approval pass | يقر تقر اقرار موافقه يوافق توافق
meet: meet meeting host hosts talk summit receive visit | لقاء يلتقي تلتقي اجتماع يستضيف يستقبل محادثات مباحثات قمه زياره
call: call phone | اتصال
plan: plan | خطه خطط
immediate: immediate immediately | فوري فوريه
open: open reopen reopened opening inaugurate | افتتاح يفتتح تفتتح فتح
celebrate: celebrate celebration mark | احتفال احتفالات يحتفل تحتفل
protest: protest protester demonstration rally | احتجاج احتجاجات مظاهره مظاهرات تظاهرات
warn: warn warning | يحذر تحذر تحذير
threat: threat threaten | تهديد يهدد تهدد
accuse: accuse accusation accused | يتهم تتهم اتهام اتهامات
drone: drone | مسيره مسيرات درون
missile: missile rocket | صاروخ صواريخ
mine: mine mines | لغم الغام
tanker: tanker | ناقله ناقلات
ship: ship vessel | سفينه سفن
oil: oil crude | نفط
aid: aid relief | مساعدات
hostage: hostage captive prisoner | رهينه رهائن اسير اسري
airport: airport | مطار
rate: rate interest | فائده
price: price | سعر اسعار
inflation: inflation | تضخم
stock: stock share market | اسهم سوق اسواق بورصه
court: court judge trial | محكمه قاضي محاكمه
law: law bill | قانون
earthquake!: earthquake quake | زلزال
flood!: flood flooding | فيضان فيضانات سيول
famine: famine hunger starvation | مجاعه جوع
border: border | حدود
negotiation: negotiation negotiate negotiator | مفاوضات تفاوض
nuclear: nuclear | نووي نوويه
missing: missing | مفقود مفقودين
"""
SAYS = set("say said tell announce live update video watch photo report exclusive analysis explainer opinion "
           "claim day week month hour today tomorrow yesterday amid ahead".split()) | {
    _norm_ar(w) for w in "قال يقول تقول أعلن يعلن تعلن عاجل مباشر فيديو صور تقرير تحليل يوم أسبوع شهر عام عاما "
                         "سنة اليوم أمس غدا عقب وسط بسبب جراء ضمن بشأن ماذا رئيس الرئيس وزير".split()}
NO_EN = re.compile(r"\b(no|not|never|won['’]t|denies|deny|rules out|without)\b", re.I)
NO_AR = {"لا", "لن", "لم", "ينفي", "تنفي", "نفي", "دون", "بلا"}


def _load(table: str) -> tuple[dict, dict, set]:
    en, ar, turns = {}, {}, set()
    for line in table.strip().splitlines():
        label, words = line.split(":", 1)
        if label.endswith("!"):
            label = label[:-1]
            turns.add(label)
        e, a = words.split("|")
        en.update({w: label for w in e.split()})
        ar.update({_norm_ar(w): label for w in a.split()})
        ar.update({w: label for w in a.split()})
    return en, ar, turns


EN, AR, TURNS = _load(ACTIONS)
ACTS = set(EN.values())
NAMED, EVERYDAY = set(), set()              # labels of names that were added: ones that say which story it is, and ones in the news daily


def add(names: str, everyday: bool = False):
    """Names to recognise in both languages, in the same form as the list above."""
    en, ar, _ = _load(names)
    EN.update(en), AR.update(ar)
    (EVERYDAY if everyday else NAMED).update(en.values())


# ── names spelt in two alphabets, reduced to their consonants ────────
_AR_SOUND = {**dict.fromkeys("ب", "B"), **dict.fromkeys("ف", "F"), **dict.fromkeys("تدطض", "T"),
             **dict.fromkeys("سزص", "S"), **dict.fromkeys("ثذظ", "Z"), **dict.fromkeys("كقخ", "K"),
             **dict.fromkeys("جغ", "G"), "ش": "X", "م": "M", "ن": "N", "ل": "L", "ر": "R"}
_EN_SOUND = {**dict.fromkeys("bp", "B"), **dict.fromkeys("fv", "F"), **dict.fromkeys("td", "T"),
             **dict.fromkeys("sz", "S"), **dict.fromkeys("kq", "K"), **dict.fromkeys("gj", "G"),
             "m": "M", "n": "N", "l": "L", "r": "R"}


def _sound(word: str, lang: str) -> str:
    if lang == "ar":
        out = [_AR_SOUND.get(c, "") for c in word]
    else:
        w = re.sub(r"c(?=[eiy])", "s", word.replace("sh", "1").replace("ch", "1").replace("th", "2")
                   .replace("kh", "k").replace("gh", "g").replace("ph", "f")).replace("c", "k").replace("x", "ks")
        out = [{"1": "X", "2": "Z"}.get(c, _EN_SOUND.get(c, "")) for c in w]
    text = "".join(out)
    return re.sub(r"(.)\1+", r"\1", text)


def _en_label(w: str):
    for form in (w, w[:-1] if w.endswith("s") else w, w[:-2] if w.endswith("es") else w,
                 w[:-2] if w.endswith("ed") else w, w[:-3] if w.endswith("ing") else w):
        if form in EN:
            return EN[form]
    return None


def _ar_label(w: str):
    """The word as written, then without a joined و/ف/ب/ل/س, then without a plural or pronoun ending."""
    forms = [w, _norm_ar(w)]
    for f in list(forms):
        if len(f) > 4 and f[0] in "وفبلسك":
            forms += [f[1:], _norm_ar(f[1:])]
    for f in list(forms):
        for end in ("ها", "هم", "ين", "ون", "ات", "ا", "ه"):
            if f.endswith(end) and len(f) - len(end) >= 3:
                forms.append(f[: -len(end)])
    hit = next((AR[f] for f in forms if f in AR), None)
    if hit:
        return hit
    # present-tense verbs: يضرب، تضرب، سيضرب -> ضرب
    return next((AR[f[1:]] for f in forms if len(f) >= 4 and f[0] in "يتن" and AR.get(f[1:]) in ACTS), None)


class Headline:
    """A headline's ideas: .known (shared labels), .other (its remaining words), .sounds."""

    def __init__(self, title: str, lang: str):
        self.lang, self.known, self.other, self.sounds = lang, set(), set(), {}
        text = title or ""
        if lang == "ar":
            text = " ".join(re.sub("[إأآا]", "ا", w).replace("ة", "ه").replace("ى", "ي")
                            for w in re.sub("[ً-ْـ]", "", text).split())
            for a, b in PHRASES_AR:
                text = text.replace(a, b)
            self.negative = any(w in NO_AR for w in WORD.findall(text)) or " لا " in f" {text} "
        else:
            text = re.sub(r"['’]s\b", "", text.lower())
            for a, b in PHRASES_EN:
                text = text.replace(a, b)
            self.negative = bool(NO_EN.search(text))
        stop = {_norm_ar(w) for w in STOP_AR} | STOP_AR if lang == "ar" else STOP_EN
        for w in WORD.findall(text):
            label = _ar_label(w) if lang == "ar" else _en_label(w)
            if label:
                self.known.add(label)
                continue
            base = _norm_ar(w) if lang == "ar" else (w[:-1] if w.endswith("s") and len(w) > 4 else w)
            if len(base) < 3 or w in stop or base in stop or base in SAYS or w in SAYS or base.isdigit():
                continue
            self.other.add(base)
            sound = _sound(base, lang)
            if len(sound) >= 4:               # shorter ones match too many ordinary words
                self.sounds[sound] = base

    @property
    def size(self) -> int:
        return len(self.known) + len(self.other)


def shared(a: Headline, b: Headline) -> tuple[set, set]:
    """(ideas both headlines have as known labels, other words or names both have)"""
    if a.lang == b.lang:
        return a.known & b.known, a.other & b.other
    return a.known & b.known, set(a.sounds) & set(b.sounds)


def same_event(a: Headline, b: Headline) -> bool:
    known, other = shared(a, b)
    n = len(known) + len(other)
    if n < 3 or n / max(1, min(a.size, b.size)) < 0.4:
        return False
    telling = (known & NAMED) | other
    happened = (known & ACTS) | (other if a.lang == b.lang else set())
    if not happened:
        return False                          # the same people and places, but nothing in common that happened
    # Three are enough with a name that says which story it is. In one language, any shared word could be a name that's
    # in the news every day, unless those are known: then it takes four.
    return n >= 4 or bool(telling and (EVERYDAY or a.lang != b.lang or known & NAMED))


def old_news(new: Headline, old: Headline) -> bool:
    """Is `new` only a repeat of something printed on an earlier day? Strict, so that real news gets through. It isn't when:
    - all they share is names that are in the news every day
    - it's about the markets, which change daily
    - something new happened: an attack, a deal, a vote (unless both only say that it didn't)
    - much of it is about something the old one didn't mention"""
    if not same_event(new, old):
        return False
    known, other = shared(new, old)
    if not ((known & NAMED) or other) or "stock" in new.known:
        return False
    if (len(known) + len(other)) / max(1, new.size) < 0.6:
        return False
    return not (new.known & TURNS) or (new.negative and old.negative)
