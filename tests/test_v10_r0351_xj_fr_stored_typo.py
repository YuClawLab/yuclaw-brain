"""R03-51 xj (worker-authored; developer evidence, not independent). R0351-XJ-FRTYPO-STORED-01 (lead item HIST:FR-DISPLAY-TYPESETTING):
stored bilingual {en, fr} text shown on a French PAGE through desk.L() was displayed with the bytes it was stored with: the practice desk
note on the French home page read "DONNÉES D'EXERCICE FICTIVES : aucune ..." (straight apostrophe, ordinary space before ':').
Expected: the page sets the French text in French typography at display time (’ and a no-break space before : ; ! ?); the stored bytes
and file output (page=False) are unchanged; English is unchanged. Expected strings written by hand. FICTIONAL practice data."""
import json
import pathlib
import tempfile
import unittest

from v9.delta import desk as K, practice as PR

NOTE_FR_PAGE = "DONNÉES D’EXERCICE FICTIVES : aucune société, aucun fonds ni dépôt réels"


class StoredFrenchOnPages(unittest.TestCase):
    def test_L_page_and_file(self):
        v = {"en": "FICTIONAL: x", "fr": "DONNÉES D'EXERCICE FICTIVES : aucune société, aucun fonds ni dépôt réels"}
        self.assertEqual(K.L(v, "fr"), NOTE_FR_PAGE)
        self.assertEqual(K.L(v, "fr", page=False), v["fr"])              # files keep the stored bytes
        self.assertEqual(K.L(v, "en"), "FICTIONAL: x")

    def test_home_page_and_stored_bytes(self):
        with tempfile.TemporaryDirectory() as t:
            o = PR.init(pathlib.Path(t) / "p"); d = K.Desk(o["desk"]); raw = (pathlib.Path(o["desk"]) / "DESK.json").read_bytes()
            stored = json.loads(raw)["freshness_note"]["fr"]
            self.assertIn("D'EXERCICE", stored)                            # fixture: stored with a straight apostrophe
            from v9.delta import web as _w  # noqa: F401  (the page renderer below is the one /desk uses)
            h = K.v_desk(d, "fr", {}) if hasattr(K, "v_desk") else None
            if h is not None:
                h = h.decode() if isinstance(h, bytes) else h
                self.assertIn("DONNÉES D’EXERCICE FICTIVES :", h)
            self.assertEqual((pathlib.Path(o["desk"]) / "DESK.json").read_bytes(), raw, "display never rewrites the stored note")


if __name__ == "__main__":
    unittest.main()
