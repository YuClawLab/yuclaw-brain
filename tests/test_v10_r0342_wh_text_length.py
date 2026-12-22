"""R03-42 wh: R0342-WH-LEN-01. A review text longer than the 20,000-character limit (the full CIFR brief: EN 18,853 + FR 23,622 characters)
was refused with "texts.fr: proposed text is required", which says the text is missing when it is too long. It is now refused with its own
code, the language, its length and the limit, in English and French (W02 contract: French meaning by code, never the English detail alone).
Empty text keeps the old refusal. All data is FICTIONAL."""
import pathlib
import tempfile
import unittest

from v9.delta import content_review as CR, content_review_view as CV, contracts as C, desk as K, practice as PR, rproject as P
from v9.delta.contracts import DeltaRefusal

pair = lambda en, fr: {"en": en, "fr": fr}  # noqa: E731


def item(en="Fictional text.", fr="Texte fictif."):
    return {"key": "FICT-LONG", "content_kind": "BRIEF", "entity": "ZZNR", "title": pair("Fictional long text", "Texte long fictif"), "fictional": True,
            "texts": {"en": {"current": None, "proposed": en}, "fr": {"current": None, "proposed": fr}}, "sources": [], "scope": pair("s", "s"), "assumptions": [], "unresolved": []}


class TooLong(unittest.TestCase):
    def test_over_length_is_not_reported_as_missing(self):
        with self.assertRaises(DeltaRefusal) as e:
            CR.check_item(item(fr="é" * 23_622))
        self.assertEqual(e.exception.code, "CONTENT_TEXT_TOO_LONG")                    # on 3dee21eb: CONTENT_ITEM "proposed text is required"
        m = str(e.exception); self.assertIn("texts.fr", m); self.assertIn("23,622", m); self.assertIn("20,000", m); self.assertNotIn("required", m)

    def test_current_and_proposed_count_together_and_the_limit_itself_is_allowed(self):
        CR.check_item(item(en="a" * CR.MAX_TEXT))
        with self.assertRaises(DeltaRefusal) as e:
            CR.check_item(dict(item(), texts={"en": {"current": "a" * 15_000, "proposed": "b" * 5_001}, "fr": {"current": None, "proposed": "c"}}))
        self.assertEqual(e.exception.code, "CONTENT_TEXT_TOO_LONG"); self.assertIn("20,001", str(e.exception))

    def test_empty_text_keeps_the_missing_refusal(self):
        with self.assertRaises(DeltaRefusal) as e:
            CR.check_item(item(en="  "))
        self.assertEqual(e.exception.code, "CONTENT_ITEM"); self.assertIn("required", str(e.exception))

    def test_french_page_line_is_french_with_a_next_action(self):
        self.assertIn("CONTENT_TEXT_TOO_LONG", C.REFUSALS_FR); self.assertIn("CONTENT_TEXT_TOO_LONG", C.ACTIONS)
        try:
            CR.check_item(item(fr="é" * 20_001))
        except DeltaRefusal as exc:
            fr, en = CV.refusal(exc, "fr"), CV.refusal(exc, "en")
        self.assertTrue(fr.startswith("Refusé\u00a0: ")); head = fr.split(" — détail technique (en anglais)")[0]   # W02: French meaning first; English only as labelled detail
        self.assertIn("20\u00a0000", head); self.assertNotIn("proposed", head); self.assertIn("Scindez", fr)
        self.assertIn("20,000", en); self.assertIn("split", en.lower())

    def test_revise_with_an_over_length_text_is_refused_and_nothing_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = K.Desk(PR.init(pathlib.Path(tmp) / "ws")["desk"]); pj = P.create(d, name="Length (fictional)", question="q")["id"]
            r = CR.save(d, item(), project=pj)
            with self.assertRaises(DeltaRefusal) as e:
                CR.revise(d, r["id"], r["revision"], {"en": "x" * 20_001})
            self.assertEqual(e.exception.code, "CONTENT_TEXT_TOO_LONG"); self.assertEqual(CR.get(d, r["id"])["revision"], r["revision"])


if __name__ == "__main__":
    unittest.main()
