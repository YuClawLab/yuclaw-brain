"""R03-45 lead (ZG-D11, found by worker zg on the installed journeys): on first use the practice question's page never showed 'What controls
this result' and said nothing about why (controls() needs a funds_cover question with stated inputs AND a declared range to test; the
practice question is saved under the legacy contract and declares none). The page now states why it is not computed, EN/FR; a question with a declared range is unchanged.
FICTIONAL practice workspace."""
import pathlib
import tempfile
import unittest


class ControlsNotComputedIsExplained(unittest.TestCase):
    def test_practice_question_page_says_why_en_fr(self):
        from v9.delta import desk as K, practice as PR, thesis_view as TV
        with tempfile.TemporaryDirectory() as td:
            o = PR.init(pathlib.Path(td) / "ws"); d = K.Desk(o["desk"])
            for lang, want in (("en", "saved under the recorded legacy contract"), ("fr", "enregistrée sous le contrat historique")):
                page = TV.v_thesis(d, lang, "ZZNR", {"tid": ["ZZNR-T1"], "v": ["1"]})
                page = page.decode() if isinstance(page, bytes) else page
                self.assertIn('data-controls-not-computed="LEGACY_CONTRACT"', page, lang)
                self.assertIn(want, page, lang)

    def test_reasons(self):
        from v9.delta import thesis_control as TC
        self.assertEqual(TC.why_none({"template": "cash_per_share"}, {}), "NOT_THIS_KIND")
        from v9.delta import thesis as T
        full = sorted(T.FULL_SCHEMAS)[0]
        self.assertEqual(TC.why_none({"template": "funds_cover", "schema": full, "domain": {"axes": []}}, {}), "NO_RANGE")
        self.assertEqual(TC.why_none({"template": "funds_cover", "schema": "x/1"}, {}), "LEGACY_CONTRACT")
        for lang in ("en", "fr"):
            for why in ("NOT_THIS_KIND", "LEGACY_CONTRACT", "NO_RANGE", "NO_MARGIN"):
                self.assertIn(f'data-controls-not-computed="{why}"', TC.html(None, lang, str, why=why))
        self.assertEqual(TC.html(None, "en", str), "")                              # no reason given: nothing shown, as before


if __name__ == "__main__":
    unittest.main()
