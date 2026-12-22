"""R03-52 xj (worker-authored; developer evidence by Claude, not independent). R0352-XJ-SCNAME-01 (xk finding calc_save_typographic_name; FN-102).

On bc0b96a6 the scenario store refused any name with French punctuation: « » ’ and the no-break space inside « » (HTTP 409, nothing saved),
so 'Scénario « prudent » d’été' could not be saved on a French page. Expected (by hand): those names are accepted and stored byte-exact
(including U+00A0 / U+202F inside « »), and reopen with the same bytes; what the store must still refuse — empty, longer than 80 characters,
markup characters < > " and invisible/bidirectional characters, line breaks — is refused with a message in the page's language that lists
what is allowed, and nothing is saved."""
import json
import pathlib
import tempfile
import unittest

from v9.delta import desk as K, practice as PR, workspace as w
from v9.delta.contracts import DeltaRefusal

OK = ("Scénario « prudent » d’été", "Scénario « prudent » d’été", "Scénario « prudent » — l’an 2027", "Cas « A » ; essai : 2 ?", "Plain name (v2) & co / x+y - z")
BAD = ("", "x" * 81, "a <b> c", 'quote "x"', "bidi ‮ x", "line\nbreak", "zero​width")


def case(entity):
    return {"schema": w.CASE_SCHEMA, "entity": entity, "label": "FICTIONAL R03-52 scenario case", "as_of": "2026-12-31", "unit": "USD millions; million shares", "version": 1,
            "periods": [{"key": "2027", "from": "2027"}], "window_years": ["2027"], "window_choices": ["2027"],
            "shares": {"observations": [], "baseline": {"value": "3", "what": "fictional", "definition": {"en": "fictional count", "fr": "nombre fictif"}}},
            "obligations": [], "interest": {"by_period": {"2027": {"reference": "0"}}, "basis": "fictional"}, "cash": {}, "long_obligations": [], "limitations": []}


class Names(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(self.tmp.name) / "p"); self.d = K.Desk(o["desk"]); self.c = case("ZZNR")
        self.a = {"operating_cash": {"2027": "12"}, "capex": {"2027": "9"}, "opening_usable_cash": "5"}

    def tearDown(self):
        self.tmp.cleanup()

    def test_french_punctuation_accepted_byte_exact(self):
        for n in OK:
            with self.subTest(name=n):
                r = self.d.store.save(self.c, n, self.a); sid = r["scenario_id"]
                self.assertEqual(self.d.store.get(sid)["name"], n)

    def test_still_refused_with_a_clear_message(self):
        for n in BAD:
            with self.subTest(name=repr(n)):
                before = len(self.d.store.records())
                with self.assertRaises(DeltaRefusal) as cm:
                    self.d.store.save(self.c, n, self.a)
                en, fr = K.refusal_plain(cm.exception, "en"), K.refusal_plain(cm.exception, "fr")
                self.assertIn("« »", en); self.assertIn("’", en); self.assertIn("« »", fr); self.assertIn("nom du scénario", fr); self.assertNotIn("anglais", fr)
                self.assertEqual(len(self.d.store.records()), before)


if __name__ == "__main__":
    unittest.main()
