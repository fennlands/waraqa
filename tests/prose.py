"""Made-up article text that varies from paragraph to paragraph, like real writing does."""
import random

EN = """officials residents harbour council supper winter railway engineers teachers farmers evidence report weather
bridge basket cousins questions decision meeting season river workers families lantern letter minister journey
library garden orchard village machine promise window mountain painter barber sailor festival kitchen""".split()
EN_VERBS = "described explained questioned welcomed measured rebuilt remembered delayed supported compared".split()
AR = """القارب الضيوف المجلس الشجرة الشتاء المهندسون المعلمون المزارعون التقرير الطقس الجسر السلة الأصدقاء الأسئلة
القرار الاجتماع الموسم النهر العمال العائلات المصباح الرسالة الرحلة المكتبة الحديقة القرية النافذة الجبل الحلاق المهرجان""".split()
AR_VERBS = "وصف شرح قاس تذكر أيد قارن ناقش راجع".split()


def paragraph(n: int, words: int = 60, lang: str = "en", say: str = "") -> str:
    """About `words` words, always the same for the same n; `say` is worked in, for tests about a subject."""
    r = random.Random(f"{n}{lang}{say}")
    out = [say] if say else []
    while sum(len(s.split()) for s in out) < words:
        if lang == "ar":
            a, b, c = r.sample(AR, 3)
            out.append(f"{r.choice(AR_VERBS)} {a} ما حدث في {b} خلال اليوم، ثم عاد إلى {c} مع {r.choice(AR)}.")
        else:
            a, b, c, d = r.sample(EN, 4)
            out.append(f"The {a} {r.choice(EN_VERBS)} the {b} near the {c}, and later the {d} {r.choice(EN_VERBS)} it again.")
    return "<p>" + " ".join(out) + "</p>"
