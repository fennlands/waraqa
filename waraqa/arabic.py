"""Shapes Arabic for the cover where the system can't: joins the letters and sets them right to left.

Only used without Docker. The ready-made package has libraqm and FriBiDi for this."""

# letter: (isolated, final, initial, medial); right-joining letters have only the first two.
FORMS = {
    "ء": (0xFE80,),
    "آ": (0xFE81, 0xFE82), "أ": (0xFE83, 0xFE84), "ؤ": (0xFE85, 0xFE86),
    "إ": (0xFE87, 0xFE88), "ئ": (0xFE89, 0xFE8A, 0xFE8B, 0xFE8C),
    "ا": (0xFE8D, 0xFE8E), "ب": (0xFE8F, 0xFE90, 0xFE91, 0xFE92),
    "ة": (0xFE93, 0xFE94), "ت": (0xFE95, 0xFE96, 0xFE97, 0xFE98),
    "ث": (0xFE99, 0xFE9A, 0xFE9B, 0xFE9C), "ج": (0xFE9D, 0xFE9E, 0xFE9F, 0xFEA0),
    "ح": (0xFEA1, 0xFEA2, 0xFEA3, 0xFEA4), "خ": (0xFEA5, 0xFEA6, 0xFEA7, 0xFEA8),
    "د": (0xFEA9, 0xFEAA), "ذ": (0xFEAB, 0xFEAC), "ر": (0xFEAD, 0xFEAE),
    "ز": (0xFEAF, 0xFEB0), "س": (0xFEB1, 0xFEB2, 0xFEB3, 0xFEB4),
    "ش": (0xFEB5, 0xFEB6, 0xFEB7, 0xFEB8), "ص": (0xFEB9, 0xFEBA, 0xFEBB, 0xFEBC),
    "ض": (0xFEBD, 0xFEBE, 0xFEBF, 0xFEC0), "ط": (0xFEC1, 0xFEC2, 0xFEC3, 0xFEC4),
    "ظ": (0xFEC5, 0xFEC6, 0xFEC7, 0xFEC8), "ع": (0xFEC9, 0xFECA, 0xFECB, 0xFECC),
    "غ": (0xFECD, 0xFECE, 0xFECF, 0xFED0), "ف": (0xFED1, 0xFED2, 0xFED3, 0xFED4),
    "ق": (0xFED5, 0xFED6, 0xFED7, 0xFED8), "ك": (0xFED9, 0xFEDA, 0xFEDB, 0xFEDC),
    "ل": (0xFEDD, 0xFEDE, 0xFEDF, 0xFEE0), "م": (0xFEE1, 0xFEE2, 0xFEE3, 0xFEE4),
    "ن": (0xFEE5, 0xFEE6, 0xFEE7, 0xFEE8), "ه": (0xFEE9, 0xFEEA, 0xFEEB, 0xFEEC),
    "و": (0xFEED, 0xFEEE), "ى": (0xFEEF, 0xFEF0),
    "ي": (0xFEF1, 0xFEF2, 0xFEF3, 0xFEF4),
    "ـ": (0x0640, 0x0640, 0x0640, 0x0640),          # tatweel joins both ways
}
LAM_ALEF = {"آ": (0xFEF5, 0xFEF6), "أ": (0xFEF7, 0xFEF8),
            "إ": (0xFEF9, 0xFEFA), "ا": (0xFEFB, 0xFEFC)}
HARAKAT = set(chr(c) for c in range(0x064B, 0x0660)) | {"ٰ"}
MIRROR = {"(": ")", ")": "(", "[": "]", "]": "[", "{": "}", "}": "{", "«": "»", "»": "«", "<": ">", ">": "<"}


def _dual(ch):
    return ch in FORMS and len(FORMS[ch]) == 4


def _joins(ch):
    return ch in FORMS and len(FORMS[ch]) >= 2


def shape(text: str) -> str:
    """Contextual forms in logical order (harakat dropped: they'd float loose without a shaper)."""
    chars = [c for c in text if c not in HARAKAT]
    out, i = [], 0
    while i < len(chars):
        c = chars[i]
        if c not in FORMS:
            out.append(c)
            i += 1
            continue
        prev = chars[i - 1] if i > 0 else ""
        joins_prev = _dual(prev) and _joins(c)
        if c == "ل" and i + 1 < len(chars) and chars[i + 1] in LAM_ALEF:
            iso, fin = LAM_ALEF[chars[i + 1]]
            out.append(chr(fin if joins_prev else iso))
            i += 2
            continue
        nxt = chars[i + 1] if i + 1 < len(chars) else ""
        joins_next = _dual(c) and _joins(nxt)
        forms = FORMS[c]
        if len(forms) == 1:
            out.append(chr(forms[0]))
        elif joins_prev and joins_next:
            out.append(chr(forms[3]))
        elif joins_prev:
            out.append(chr(forms[1]))
        elif joins_next:
            out.append(chr(forms[2]))
        else:
            out.append(chr(forms[0]))
        i += 1
    return "".join(out)


def _is_ltr(ch):
    return ch.isascii() and ch.isalnum() or ch.isdigit()


def visual(text: str) -> str:
    """Shaped text in left-to-right drawing order for a right-to-left line."""
    shaped = shape(text)
    # Split into runs: left-to-right (Latin words, numbers, and the spaces/punctuation
    # inside them) and everything else (right to left).
    runs, cur, cur_ltr = [], "", None
    for ch in shaped:
        ltr = _is_ltr(ch)
        neutral = not ltr and not ("؀" <= ch <= "ۿ" or "ﹰ" <= ch <= "﻿")
        if neutral and cur_ltr:
            cur += ch                      # tentatively keep with the Latin run
            continue
        if cur_ltr is None or ltr == cur_ltr:
            cur += ch
            cur_ltr = ltr if cur_ltr is None else cur_ltr
        else:
            runs.append((cur, cur_ltr))
            cur, cur_ltr = ch, ltr
    if cur:
        runs.append((cur, cur_ltr))
    out = []
    for run, ltr in reversed(runs):
        if ltr:
            core = run.rstrip()
            trail = run[len(core):]
            out.append(trail + core)       # spaces that followed it now come before it
        else:
            out.append("".join(MIRROR.get(c, c) for c in reversed(run)))
    return "".join(out)
