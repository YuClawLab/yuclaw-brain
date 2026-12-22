"""R03-50 wf (WF-ROUND-NEG-01): fterms.round_amount rounded a NEGATIVE amount toward minus infinity: DOWN gave -11.16 for -11.155 and HALF_UP
gave -11.15, while its own rule table maps DOWN / HALF_UP / HALF_EVEN to Decimal's ROUND_DOWN (toward zero) / ROUND_HALF_UP (half away from
zero) / ROUND_HALF_EVEN, and fxcarry.settle rounds the magnitude. Today only non-negative interest reaches it (rates and principal are never
negative), so no saved record changes; the helper is made sign-symmetric so a later caller cannot get the wrong side.

Expected values: Decimal.quantize with the named rounding (computed here). Worker check (Claude), not independent."""
import unittest
from decimal import ROUND_DOWN, ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal
from fractions import Fraction as F

from v9.delta import fterms as T, fxcarry as X

MODES = {"HALF_UP": ROUND_HALF_UP, "HALF_EVEN": ROUND_HALF_EVEN, "DOWN": ROUND_DOWN}


class NegativeAmounts(unittest.TestCase):
    def test_symmetric_with_decimal(self):
        for amt in ["-11.155", "-11.145", "-0.005", "-1.9999", "-31.0001", "-2.5", "-3.5", "-0.0049"]:
            for places in (0, 2):
                for m, dm in MODES.items():
                    with self.subTest(amt=amt, places=places, m=m):
                        want = Decimal(amt).quantize(Decimal(1).scaleb(-places), rounding=dm)
                        s_, exact = T.round_amount(F(amt), {"places": places, "rule": m})
                        self.assertEqual(F(s_), F(want)); self.assertEqual(exact, F(want) == F(amt)); self.assertFalse(s_.startswith("-0") and F(s_) == 0)

    def test_agrees_with_fx_settlement(self):
        for amt in ["-11.155", "-0.005", "11.155"]:
            for m in MODES:
                self.assertEqual(F(T.round_amount(F(amt), {"places": 2, "rule": m})[0]), X.settle(amt, {"increment": "0.01", "mode": m}), (amt, m))

    def test_positive_unchanged(self):
        self.assertEqual(T.round_amount(F("11.155"), {"places": 2, "rule": "HALF_UP"}), ("11.16", False))
        self.assertEqual(T.round_amount(F("11.155"), {"places": 2, "rule": "DOWN"}), ("11.15", False))
        self.assertEqual(T.round_amount(F(432, 1825), {"places": 6, "rule": "HALF_EVEN"}), ("0.236712", False))


if __name__ == "__main__":
    unittest.main()
