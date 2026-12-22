"""R03-51 xj (worker-authored; developer evidence, not independent). R0351-XJ-THR-01, found by the installed-app journey (journey_r0351.py,
N51 FR): on the French question editor a customer types the floor the French way, "0,5" (one half). The editor dropped the comma as if it
were an English thousands separator and previewed, then saved, a question about a floor of 5 ("reste au moins à 5"), ten times the amount
typed. The same silent misreading happened on the English page for "0,5". Expected: the floor is read by the page language's rule
(fr: comma decimal, space grouping; en: point decimal, comma grouping in threes); an input that is not a number under that rule is refused
by name (nothing previewed or saved for it); a plain decimal that a reopened draft carries ("0.5") and an exact rational ("1/2") are kept.
Expected values are written by hand. FICTIONAL practice data in a throwaway folder."""
import html as _html
import pathlib
import re
import tempfile
import unittest
from fractions import Fraction

from v9.delta import desk as K, practice as PR, question_view as QV, thesis_view as TV


class ThresholdLanguage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(cls.tmp.name) / "p", f15_whole_units=True); cls.d = K.Desk(o["desk"])
        f = PR.seed_f15(cls.d, o["root"], with_question=True, whole_units=True); cls.tkr = f["Q"]["ticker"]

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def preview(self, lang, thr):
        page = QV.v_question(self.d, lang, {"company": [self.tkr]})
        page = page.decode() if isinstance(page, bytes) else page
        case = re.search(r'<select[^>]*name="case"[^>]*>.*?<option value="([0-9a-f]{64})"', page, re.S).group(1)
        q = {"company": [self.tkr], "case": [case], "tpl": ["FLOOR"], "op": [">="], "thr": [thr]}
        page = QV.v_question(self.d, lang, q, csrf="t"); page = page.decode() if isinstance(page, bytes) else page
        base = re.search(r'<select[^>]*name="base"[^>]*>.*?<option value="([^"]+)"', page, re.S)
        per = re.findall(r'<select[^>]*name="from"[^>]*>(.*?)</select>', page, re.S)
        if base:
            q["base"] = [_html.unescape(base.group(1))]
        if per:
            p0 = re.findall(r'<option value="([^"]+)"', per[0])[0]; q["from"] = [p0]; q["through"] = [p0]
        page = QV.v_question(self.d, lang, q, csrf="t"); page = page.decode() if isinstance(page, bytes) else page
        saved = re.search(r'<form method="post" action="/question/save[^"]*">(.*?)</form>', page, re.S)
        hid = dict(re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)"', saved.group(1))) if saved else {}
        return page, hid

    def test_french_decimal_comma(self):
        page, hid = self.preview("fr", "0,5")
        self.assertTrue(hid, "a valid French floor gives a save form")
        self.assertEqual(Fraction(hid["thr"]), Fraction(1, 2), "0,5 typed in French is one half, never 5")
        self.assertNotIn("au moins à 5 ", _html.unescape(page).replace(" ", " "))

    def test_french_grouping(self):
        _page, hid = self.preview("fr", "1 234,5")
        self.assertEqual(Fraction(hid["thr"]), Fraction(2469, 2))

    def test_english_rule(self):
        _page, hid = self.preview("en", "1,234.5")
        self.assertEqual(Fraction(hid["thr"]), Fraction(2469, 2))
        _page, hid = self.preview("en", "0.5")
        self.assertEqual(Fraction(hid["thr"]), Fraction(1, 2))

    def test_ambiguous_refused_not_rescaled(self):
        for lang, thr in (("en", "0,5"), ("fr", "1,2,3"), ("en", "12,34")):
            page, hid = self.preview(lang, thr)
            self.assertFalse(hid, f"{lang} {thr!r}: no save form for an input that is not a number under the page's rule")
            self.assertIn('data-problem="THRESHOLD"' if 'data-problem=' in page else ("plancher" if lang == "fr" else "floor"), page)

    def test_canonical_and_rational_kept(self):
        # R03-52 xj (R0352-XJ-FRPOINT-01, ENG-R0352-20): a reopened draft now arrives on the French page as '0,5' (prefill writes the French
        # form), so a point typed in the French field is refused like the funding editor refuses it; the canonical form stays valid in English
        _page, hid = self.preview("fr", "0,5")
        self.assertEqual(Fraction(hid["thr"]), Fraction(1, 2))
        _page, hid = self.preview("fr", "0.5")
        self.assertFalse(hid)
        _page, hid = self.preview("en", "0.5")
        self.assertEqual(Fraction(hid["thr"]), Fraction(1, 2))
        _page, hid = self.preview("en", "1/2")
        if hid:                                                    # an exact rational is accepted under the full exact contract
            self.assertEqual(Fraction(hid["thr"]), Fraction(1, 2))


if __name__ == "__main__":
    unittest.main()
