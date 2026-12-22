"""R03-51 xj (worker-authored; developer evidence, not independent). R0351-XJ-FRMARGIN-01, found by the installed-app journey (journey_r0351.py,
N51/FN French, lead item HIST:FR-DISPLAY-TYPESETTING): the saved question page of a case whose unit is not "<CCY> millions" (the practice
question journey: "USD units") showed the binding-period consequence in English on the French page ("2027: margin 1.000 USD units — the
condition holds with this margin; a change larger than the margin in this period breaks it"): the French pattern only matched "... millions".
Expected: the French page shows it in French with French typography and the unit text kept as stored; fr() (used by files: workbooks,
briefs, packages) returns exactly what it returned before, so no exported byte changes. FICTIONAL practice data in a throwaway folder."""
import html as _html
import pathlib
import re
import tempfile
import unittest

from v9.delta import desk as K, i18n_fr as I, practice as PR, thesis_view as TV

HOLDS = "2027: margin 1.000 USD units — the condition holds with this margin; a change larger than the margin in this period breaks it"
SHORT = "2027: margin -2.5 USD units — unmet funding requirement of 2.5 (not money held; no new financing assumed)"
MILL = "2027: margin 1.5 USD millions — the condition holds with this margin; a change larger than the margin in this period breaks it"


class FrMargin(unittest.TestCase):
    def test_page_translation_any_unit(self):
        # R03-52 xj (R0352-XJ-FRUNIT-01, ENG-R0352-18): the product-shaped unit '<CCY> units' is French on pages; fr() (files) unchanged below
        self.assertEqual(I.fr_page(HOLDS), "2027 : marge de 1.000 unités de USD — la condition tient avec cette marge ; un changement plus grand que la marge dans cette période la fait échouer")
        self.assertEqual(I.fr_page(SHORT), "2027 : marge de -2.5 unités de USD — besoin de financement non couvert de 2.5 (pas un solde détenu ; aucun nouveau financement supposé)")

    def test_files_unchanged(self):
        self.assertEqual(I.fr(HOLDS), HOLDS)                     # fr() is the file path: its bytes for this sentence are what earlier builds wrote
        self.assertEqual(I.fr(SHORT), SHORT)
        self.assertEqual(I.fr(MILL), "2027 : marge de 1.5 millions de USD — la condition tient avec cette marge ; un changement plus grand que la marge dans cette période la fait échouer")

    def test_french_question_page(self):
        with tempfile.TemporaryDirectory() as t:
            o = PR.init(pathlib.Path(t) / "p", f15_whole_units=True); d = K.Desk(o["desk"])
            q = PR.seed_f15(d, o["root"], with_question=True, whole_units=True)["Q"]
            h = TV.v_thesis(d, "fr", q["ticker"], {"tid": [q["question"]["tid"]], "v": [str(q["question"]["version"])]})
            h = h.decode() if isinstance(h, bytes) else h
            vis = _html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", h)))
            self.assertNotIn("the condition holds with this margin", vis)
            self.assertIn("la condition tient avec cette marge", vis)


if __name__ == "__main__":
    unittest.main()
