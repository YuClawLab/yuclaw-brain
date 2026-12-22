"""R03-43 xa (order §04 IR42-10): replay of an inverse witness saved before the R03-42 concavity safeguard, on a margin for which the
safeguard now abstains. Worker check (Claude), not independent. The margin functions are INJECTED (not reachable product data: the probe
evidence_r0343_*/xa/probes/ir42_10_reach.py found no supported-template fixture that bends the convex way). On 4cfc2a72 the replay said
'search rerun: different answer' (NOT_REPRODUCED) although the engine result at the original value is unchanged; it now says the method
abstains. A changed engine result at the original value stays NOT_REPRODUCED. The safeguard itself is unchanged."""
import html as _html
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v10_r0333_full_exact import mkspec  # noqa: E402
from test_v10_r0336_units import case  # noqa: E402
from test_v10_r0342_we_inverse import _fake  # noqa: E402
from v9.delta import qinverse as Q, qinverse_view as QV, thesis as T  # noqa: E402

TENT = lambda x: 3 - abs(x - 12)            # noqa: E731  bends one way: SOLVED (nearest holding value 9)
V_SAME = lambda x: abs(x - 5) - 4            # noqa: E731  bends the other way; equals TENT at the original value 5 (-4)
V_OTHER = lambda x: abs(x - 5) - 3           # noqa: E731  bends the other way; different value at 5 (-3): an arithmetic change


class WitnessReplay(unittest.TestCase):
    def setUp(self):
        self.c = case("USD thousands; million shares", 1, 1, [{"key": "D", "kind": "scheduled", "label": {"en": "Loan", "fr": "Prêt"}, "opening_principal": "1000", "schedule": {"2027": "70.125"}, "basis": "fictional", "evidence": []}])
        self.s = mkspec(self.c, {"opening_usable_cash": "10", "operating_cash": {"2027": "5"}, "capex": {"2027": "0"}, "interest_override": {"2027": "0"}})
        with mock.patch.object(T, "evaluate", _fake(TENT)):
            r = Q.solve(self.s, self.c, "operating_cash.2027", "0", "20", increment="1")
            self.assertEqual((r["outcome"], r["required"]), ("SOLVED", "9"))
            self.d = Q.draft(self.s, self.c, r, {"thesis_id": "ZZ-T1", "version": 1, "spec_digest": self.s["spec_digest"]})

    def replay(self, g):
        with mock.patch.object(T, "evaluate", _fake(g)):
            return Q.replay(self.d, self.c)

    def test_states(self):
        self.assertEqual(self.replay(TENT)["state"], "REPRODUCED")
        r = self.replay(V_SAME); self.assertEqual((r["state"], r["outcome"]), ("METHOD_ABSTAINS", "UNSUPPORTED_MODEL"))
        r = self.replay(V_OTHER); self.assertEqual((r["state"], r["outcome"]), ("NOT_REPRODUCED", "UNSUPPORTED_MODEL"))

    def test_words_en_fr(self):
        for lang, words in (("en", "search rerun: the method now abstains"), ("fr", "recherche refaite : la méthode s’abstient désormais")):
            with mock.patch.object(T, "evaluate", _fake(V_SAME)):
                h = _html.unescape(QV.witness_html(self.d, self.c, lang))
            self.assertIn('data-inverse-witness="METHOD_ABSTAINS"', h); self.assertIn(words, h)
        self.assertIsNone(__import__("re").search(r"[ ][;:!?]|'", QV.X["fr"]["METHOD_ABSTAINS"]))

    def test_safeguard_kept(self):
        with mock.patch.object(T, "evaluate", _fake(V_SAME)):
            self.assertEqual(Q.solve(self.s, self.c, "operating_cash.2027", "0", "20")["outcome"], "UNSUPPORTED_MODEL")


if __name__ == "__main__":
    unittest.main()
