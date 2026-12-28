"""The languages the paper can be set in. Each one's printed words live here and nowhere else.

To add a language: fill in a Language below, teach extract.detect_lang to recognise it, and give
words.py and events.py its common words. A right-to-left or non-Latin one also needs fonts."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Language:
    label: str           # what the settings page calls it
    paper: str           # the paper's name until someone chooses their own
    months: tuple
    issue: str           # the cover's issue line
    words: dict          # words printed inside the paper
    headline: str        # for the sample cover in Settings
    rtl: bool = False
    digits: str = "0123456789"

    def number(self, text) -> str:
        return str(text).translate(str.maketrans("0123456789", self.digits))


def _more_en(n: int) -> str:
    return f"{n} more in brief →"


def _more_ar(n: int) -> str:
    """The noun takes the form its number asks for."""
    return {1: "عنوان آخر", 2: "عنوانان آخران"}.get(n, f"{n} عناوين أخرى" if n <= 10 else f"{n} عنوانًا آخر") + " ←"


LANGUAGES = {
    "en": Language(
        label="English", paper="The Daily", issue="ISSUE {}",
        months=("January", "February", "March", "April", "May", "June", "July", "August",
                "September", "October", "November", "December"),
        words={"by": "By", "brief": "In Brief", "contents": "Contents", "more": _more_en},
        headline="A harbour city rethinks its waterfront"),
    "ar": Language(
        label="Arabic", paper="الصحيفة", issue="العدد {}", rtl=True, digits="٠١٢٣٤٥٦٧٨٩",
        months=("يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس",
                "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"),
        words={"by": "", "brief": "باختصار", "contents": "المحتويات", "more": _more_ar},
        headline="مدينة ساحلية تعيد التفكير في مينائها القديم"),
}


def local_name(thing, lang: str) -> str:
    """A section's or source's name on stories in this language (name_ar, name_en), else its own."""
    return getattr(thing, f"name_{lang}", "") or thing.name
