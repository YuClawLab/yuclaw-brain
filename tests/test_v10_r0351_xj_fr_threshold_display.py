"""R03-51 xj (worker-authored; developer evidence, not independent). R0351-XJ-THRDISP-01, exposed once R0351-XJ-THR-01 made the French
editor read '0,5' as one half: the French preview's 'Condition exacte' sentence printed the stored floor with a decimal point
('reste au moins à 0.5 (USD units)') on the French page (the R03-49 journey step C49/dated_question_preview, numbers not written the
French way). Expected: the French page writes the floor with a decimal comma (0,5); English unchanged; statement() (files, briefs,
packages) unchanged byte for byte. Expected strings written by hand."""
import unittest

from v9.delta import authoring as A

SPEC = {"entity": "ZZFX", "operator": ">=", "threshold": "0.5", "currency": "USD", "unit": "USD units", "from": "2027", "through": "2027", "template": "funds_cover"}


class FrThresholdDisplay(unittest.TestCase):
    def test_french_page_comma(self):
        s = A.statement_page(SPEC, "fr")
        self.assertIn("au moins à 0,5 (", s)
        self.assertNotIn("0.5", s)

    def test_english_and_files_unchanged(self):
        self.assertIn("at or above 0.5 (", A.statement_page(SPEC, "en"))
        self.assertIn("au moins à 0.5 (", A.statement(SPEC, "fr"))          # files keep the bytes earlier builds wrote

    def test_rational_and_integer_kept(self):
        self.assertIn("au moins à 1/2 (", A.statement_page(dict(SPEC, threshold="1/2"), "fr"))
        self.assertIn("au moins à 5 (", A.statement_page(dict(SPEC, threshold="5"), "fr"))
        self.assertIn("au moins à -1234,5 (", A.statement_page(dict(SPEC, threshold="-1234.5"), "fr"))


if __name__ == "__main__":
    unittest.main()
