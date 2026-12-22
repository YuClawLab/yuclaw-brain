"""R03-52 xf (MASTER §6.2 SAMEDAY-PER-SCENARIO: "Distinguish every ordering succeeds, every ordering fails and the ordering changes the
answer."). The converse of XF52-SAMEDAY-RT-01, found by an exhaustive enumeration probe over 750 small multi-account plans.

XF52-SAMEDAY-PAID-01 (wrong answer on bc0b96a6). One day 2027-03-01, no stated same-day order, FICTIONAL (USD millions):
  accounts a 1 (use x), b 4 (uses x, y), c 2 (any use); transfer T of 2 from b to t (use y); payments X 3 (use x), Y 3 (use y).
By hand, order T, Y, X with the tested rule "least restricted cash first": T moves 2 (b 2, t 2); Y takes c 2 then b 1 (b 1 left);
X finds a 1 + b 1 = 2 < 3: X unpaid 1. The tested orders keep X before Y, so X was paid in every tested case and the plan page said
"Confirmed: every listed payment is paid in every tested case". Expected: X is not confirmed paid; the same-day order decides it.
Nearby (must stay covered): the same with c 3: in every order X and Y are both paid (independent enumeration below)."""
import html as _html
import pathlib
import re
import sys
import unittest

from v9.delta import allocexact as AX, fcontrol as FC, fplan as FP, funding_view as FV

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_v10_r0351_xf_allocation import _plan  # noqa: E402
from test_v10_r0352_xf_sameday_orders import enumerate_day  # noqa: E402

DAY = "2027-03-01"


def case(c_open=2):
    return _plan([("a", 1, ["x"]), ("b", 4, ["x", "y"]), ("c", c_open, "ANY")], [("X", 3, "x", DAY), ("Y", 3, "y", DAY)], [], [("T", 2, "b", ["x", "y"], "t", ["y"], DAY)])


def ref(c_open=2):
    pools = {"a": (1, ["x"]), "b": (4, ["x", "y"]), "c": (c_open, "ANY"), "t": (0, ["y"])}
    return enumerate_day(pools, [("T", "T", ("b", "t", 2, ["y"])), ("P", "X", (3, "x")), ("P", "Y", (3, "y"))])


def text(h):
    return re.sub("[ \t\r\n  ]+", " ", re.sub("<[^>]+>", " ", _html.unescape(h)))


class PaidInTestedOrdersOnly(unittest.TestCase):
    def test_reference(self):
        self.assertEqual(ref(), {"X": {True, False}, "Y": {True}})
        self.assertEqual(ref(3), {"X": {True}, "Y": {True}})

    def test_reading(self):
        p = case(); res = FP.run(p)
        self.assertEqual(res["obligation_states"], {"X": "PAID", "Y": "PAID"})        # the engine record is unchanged
        self.assertEqual(FC.read_states(res, p)["X"], "ORDER_DEPENDENT")
        ctl = FC.controlling(res, p)
        self.assertNotEqual(ctl["answer_kind"]["kind"], "CONFIRMED_PAY")
        w = next(c for c in ctl["controls"] if c["code"] == "SAME_DAY_ORDER_UNTESTED_FAILS")
        self.assertEqual((w["payment"], w["order"], w["unpaid"]), ("X", ["T", "Y", "X"], "1"))

    def test_page_en_fr(self):
        p = case(); res = FP.run(p)
        for lang, must, mustnot in (("en", "Not confirmed as paid", "Confirmed: every listed payment is paid"), ("fr", "Paiement non confirmé :", "Confirmé : chaque paiement listé")):
            h = FV.result_html(lang, res, p); t = text(h)
            self.assertIn(must, t, lang); self.assertIn("T, Y, X", t, lang); self.assertNotIn(mustnot, t, lang)
            self.assertNotIn("SAME_DAY_ORDER_UNTESTED_FAILS", t, lang)
            self.assertIn('data-control="SAME_DAY_ORDER_UNTESTED_FAILS"', h)

    def test_nearby_stays_covered(self):
        p = case(3); res = FP.run(p)
        self.assertEqual(FC.controlling(res, p)["answer_kind"]["kind"], "CONFIRMED_PAY")
        self.assertEqual(AX.sameday_fails(p, res)["fails"], {})


if __name__ == "__main__":
    unittest.main()
