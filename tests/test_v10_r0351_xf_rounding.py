"""R03-51 xf (MASTER §05 rounding paragraph): the rounding vocabulary pinned to stated mathematical meanings, precision limits, and
multiplication order. Independent references: Fraction definitions written here, and Decimal quantize under a 200-digit context.

Vocabulary (every mode acts on the MAGNITUDE, then the sign is restored; the result is a whole multiple k * increment):
  DOWN       k = floor(|v| / inc)                                 (toward zero; -11.155 -> -11.15 at 0.01)
  UP         k = ceil(|v| / inc)                                  (away from zero; -11.151 -> -11.16)
  HALF_UP    nearest multiple; an exact half goes away from zero  (11.155 -> 11.16, -11.155 -> -11.16)
  HALF_EVEN  nearest multiple; an exact half goes to the even k   (11.145 -> 11.14, 11.155 -> 11.16, -0.125 -> -0.12)
  EXACT      no rounding (the default settlement); a value with no terminating decimal is refused, never rounded.
Display rounding (fxcarry.display: HALF_UP to `places`) never decides a verdict.

XF-PREC-01 (wrong output on ae3b93ab): fterms.round_amount(x, None) returned a 28-significant-digit string labelled exact for a terminating
value with more digits (1234567890.1234567890123456789012 -> '1234567890.123456789012345679', exact=True), and fxcarry.display rounded
through a 28-digit Decimal division first (0.00499999999999999999999999999999 -> '0.01' instead of '0.00'; -0.0049999999999999999999999999999
-> '-0.01')."""
import unittest
from decimal import Decimal as D, ROUND_DOWN, ROUND_HALF_EVEN, ROUND_HALF_UP, ROUND_UP, localcontext
from fractions import Fraction as Fr

from v9.delta import fterms as T, fxcarry as X

VALUES = ["11.155", "11.145", "-11.155", "-11.145", "0.005", "-0.005", "0.015", "-0.015", "2.5", "-2.5", "3.5", "-3.5", "0", "7", "-7",
          "4.375", "-4.375", "0.0049999", "-0.0049999", "0.0050001", "-0.0050001", "123456.785", "-123456.785", "0.125", "-0.125"]


def ref(v: Fr, inc: Fr, mode: str) -> Fr:
    """The stated meaning, written from the definitions above."""
    m = abs(v) / inc; fl = m.numerator // m.denominator; rem = m - fl
    if mode == "DOWN":
        k = fl
    elif mode == "UP":
        k = fl if rem == 0 else fl + 1
    elif rem != Fr(1, 2):
        k = fl + (1 if rem > Fr(1, 2) else 0)
    elif mode == "HALF_UP":
        k = fl + 1
    else:
        k = fl + (fl % 2)
    return (-1 if v < 0 else 1) * k * inc


DEC = {"DOWN": ROUND_DOWN, "UP": ROUND_UP, "HALF_UP": ROUND_HALF_UP, "HALF_EVEN": ROUND_HALF_EVEN}


class Vocabulary(unittest.TestCase):
    def test_settle_matches_the_definition(self):
        for inc in ("0.01", "0.05", "1", "0.25", "0.001"):
            for mode in ("DOWN", "UP", "HALF_UP", "HALF_EVEN"):
                for v in VALUES:
                    with self.subTest(v=v, inc=inc, mode=mode):
                        self.assertEqual(X.settle(v, {"increment": inc, "mode": mode}), ref(Fr(D(v)), Fr(D(inc)), mode))

    def test_power_of_ten_increments_match_decimal(self):
        with localcontext() as c:
            c.prec = 200
            for places in (0, 2, 3):
                q = D(1).scaleb(-places)
                for mode in ("DOWN", "UP", "HALF_UP", "HALF_EVEN"):
                    for v in VALUES:
                        with self.subTest(v=v, places=places, mode=mode):
                            self.assertEqual(X.settle(v, {"increment": format(q, "f"), "mode": mode}), Fr(D(v).quantize(q, rounding=DEC[mode])))
                            if mode != "UP":                                     # round_amount offers HALF_EVEN, HALF_UP and DOWN
                                s, exact = T.round_amount(Fr(D(v)), {"places": places, "rule": mode})
                                self.assertEqual(D(s), D(v).quantize(q, rounding=DEC[mode]))
                                self.assertEqual(exact, D(v) == D(s))

    def test_exact_is_the_default_and_refuses_non_terminating(self):
        self.assertEqual(X.settle("4.375", None), Fr(35, 8))
        self.assertEqual(T.round_amount(Fr(1, 3), None), (None, False))
        with self.assertRaises(Exception):
            X.xs(Fr(8, 1) / Fr(14, 10))                                          # CAD 8 at 1.4: 5.714285... refused, never rounded

    def test_display_never_decides(self):
        c = X.compare("4.375", "4.38")
        self.assertEqual((c["display_available"], c["display_due"]), ("4.38", "4.38"))
        self.assertEqual((c["exact_verdict"], c["exact_difference"]), ("SHORT", "-0.005"))      # 35/8 - 438/100 = -1/200
        self.assertEqual(Fr(D(c["exact_difference"])), Fr(35, 8) - Fr(438, 100))


class PrecisionLimits(unittest.TestCase):
    """XF-PREC-01 (fails on ae3b93ab)."""

    def test_round_amount_without_rule_keeps_every_digit(self):
        for s in ("1234567890.1234567890123456789012", "-1234567890.1234567890123456789012", "0.000000000000000000000000000000001", "98765432109876543210987654321"):
            self.assertEqual(T.round_amount(Fr(D(s)), None), (s, True), s)

    def test_round_amount_with_rule_beyond_28_digits(self):
        x = Fr(D("123456789012345678901234567.125"))
        self.assertEqual(T.round_amount(x, {"places": 2, "rule": "HALF_EVEN"}), ("123456789012345678901234567.12", False))
        self.assertEqual(T.round_amount(-x, {"places": 2, "rule": "HALF_UP"}), ("-123456789012345678901234567.13", False))

    def test_display_is_exact_before_rounding(self):
        for v, want in (("0.00499999999999999999999999999999", "0.00"), ("-0.0049999999999999999999999999999", "0.00"), ("0.005", "0.01"), ("-0.005", "-0.01"),
                        ("12345678901234567890123456789.995", "12345678901234567890123456790.00"), ("4.375", "4.38"), ("0", "0.00")):
            self.assertEqual(X.display(v), want, v)


class MultiplicationOrder(unittest.TestCase):
    def test_scale_then_convert_equals_convert_then_scale(self):
        rate = {"unit_ccy": "CAD", "per_ccy": "USD", "rate": "1.6", "date": "2027-01-01", "source": "FICTIONAL"}
        a = X.convert(X.rescale("7000", "CAD thousands", "CAD millions"), "CAD", "USD", [rate], "2027-01-20")["value"]
        b = X.rescale(X.convert("7000", "CAD", "USD", [rate], "2027-01-20")["value"], "USD thousands", "USD millions")
        self.assertEqual((a, b), ("4.375", "4.375"))                              # 7000 * 1000 / 1.6 / 1e6 = 35/8 either way
        self.assertEqual(Fr(D(a)), Fr(7000 * 1000, 1) / Fr(16, 10) / 10 ** 6)

    def test_settle_after_conversion_differs_from_before(self):
        """Settling the source amount first and then converting is a different number: the order is part of the policy, never implied."""
        rate = {"unit_ccy": "CAD", "per_ccy": "USD", "rate": "1.6", "date": "2027-01-01", "source": "FICTIONAL"}
        after = X.settle(X.convert("7.005", "CAD", "USD", [rate], "2027-01-20")["value"], {"increment": "0.01", "mode": "HALF_UP"})
        before = Fr(D(X.convert(X.xs(X.settle("7.005", {"increment": "0.01", "mode": "HALF_UP"})), "CAD", "USD", [rate], "2027-01-20")["value"]))
        self.assertEqual(after, Fr(438, 100))                                     # 7.005 / 1.6 = 4.378125 -> 4.38
        self.assertEqual(before, Fr(701, 100) / Fr(16, 10))                       # 7.01 / 1.6 = 4.38125 (not settled again)
        self.assertNotEqual(after, before)


if __name__ == "__main__":
    unittest.main()
