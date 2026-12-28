"""Arabic shaping for covers without libraqm: python tests/test_arabic.py"""
import os, sys
sys.path.insert(0, os.getcwd())
from waraqa.arabic import shape, visual

assert shape("لا") == "ﻻ", "lam-alef ligature"
assert shape("سلام") == "\uFEB3\uFEFC\uFEE1", "seen, lam-alef (final), meem"
assert shape("ب") == "ﺏ", "isolated"
v = visual("في 2026")
assert v.startswith("2026") and v.endswith("ﻲﻓ"), v.encode("unicode_escape")   # number left, في right
assert "G20" in visual("قادة G20 اليوم"), "Latin stays readable"
print("arabic shaping ok")
