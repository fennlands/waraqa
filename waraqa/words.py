"""Turns a headline into the words worth comparing, in English and Arabic.

Small words like "the" or "من" are dropped, and forms of a word are brought together (cities and city, المدينة and مدينة),
so that two headlines or a topic can be matched."""
import re

WORD = re.compile(r"[a-zA-Zء-ي]{3,}")
AR_DIACRITICS = re.compile(r"[ً-ْـ]")

STOP_EN = set("""
about above after again against all also although among and another any are around because been before
being below between both but can could did does doing down during each even ever every few first from
further had has have having her here hers herself him himself his how however into its itself just last
less like made make many may might more most much must never new not now off once one only other our ours
out over own same says she should since some still such than that the their theirs them themselves then
there these they this those though through thus too under until upon very was way well were what when where
whether which while who whom whose why will with within without would year years you your yours also said
people time two three really thing things something even much often like just many way get got
""".split())

STOP_AR = set("""
التي الذي الذين اللذين اللتين هذا هذه ذلك تلك هؤلاء أولئك هناك هنا كان كانت يكون تكون كانوا أنه أنها
إنه إنها لكن ولكن حيث حين عندما بعد قبل بين على إلى الى عن مع من في فى هو هي هم هن نحن أنت انت أنا انا كل
بعض غير أي اي أو او ثم قد لقد لم لن لا ما ماذا لماذا كيف متى أين اين إذا اذا إن ان أن كما أيضا ايضا أكثر
اكثر فقط منذ خلال عبر حول ضد دون تحت فوق عند لدى لها له لهم منها منه عليه عليها فيها فيه إلى وهو وهي
""".split())


def _norm_ar(w: str) -> str:
    w = AR_DIACRITICS.sub("", w)
    w = re.sub("[إأآا]", "ا", w).replace("ة", "ه").replace("ى", "ي")
    for pre in ("وال", "بال", "كال", "فال", "لل", "ال"):
        if w.startswith(pre) and len(w) - len(pre) >= 3:
            return w[len(pre):]
    return w


def tokens(text: str, lang: str) -> list[str]:
    out = []
    for w in WORD.findall(text or ""):
        if lang == "ar":
            w = _norm_ar(w)
            if len(w) >= 3 and w not in STOP_AR:
                out.append(w)
        else:
            w = w.lower()
            if w not in STOP_EN:
                out.append(w[:-1] if w.endswith("s") and len(w) > 4 else w)   # crude plural folding
    return out
