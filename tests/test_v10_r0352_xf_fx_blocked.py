"""R03-52 xf (MASTER §6.3 CAL-OPENING-FX: "Do not count unconverted CAD as USD. Check absence, ... conflicting evidence, stale rate ...";
FN-28: "Remove the dated rate, confirm the headline becomes unresolved, then restore it and replay.")

XF52-FX-BLOCKED-01 (wrong answer on bc0b96a6). A plan in USD with its only cash an opening account of CAD 7 and one payment of USD 4.00 due
2027-01-20. By hand, with the rate 1.6 CAD per USD dated 2027-01-01: 7 / 1.6 = 4.375 >= 4.00, the payment is paid. When the rate cannot be
used (only a later rate is stated; two rates of that date disagree; the conversion has no exact decimal), the CAD cash is left out of
the run (correct: never zero, never USD). But the plan page then said "Kind of result: Confirmed: a listed payment is not paid when due
in every tested case" and debt terms / stress counted the payment as a confirmed missed payment: a failure caused only by leaving the
foreign cash out. Expected: not confirmed; the page names the item and why it was not converted (EN/FR); restoring a usable rate and
replaying gives the paid answer.

Nearby cases that must stay confirmed: (1) the foreign cash arrives only AFTER the due date (a receipt of CAD 7 on 2027-02-01): it cannot
pay the payment whatever the rate; (2) a left-out foreign OBLIGATION only takes cash out: a short domestic payment stays confirmed.
FICTIONAL plans."""
import html as _html
import pathlib
import re
import sys
import unittest

from v9.delta import allocexact as AX, debtterms as DT, fcontrol as FC, fplan as FP, funding_view as FV

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_v10_r0351_xf_fx import BAD_INVERSE, CAD_PER_USD, fxplan  # noqa: E402

LATER_ONLY = dict(CAD_PER_USD, date="2027-02-01")
R137 = dict(CAD_PER_USD, rate="1.37")


def text(h):
    return re.sub("[ \t\r\n\u00a0\u202f]+", " ", re.sub("<[^>]+>", " ", _html.unescape(h)))


class UnconvertedCashIsNotAConfirmedFailure(unittest.TestCase):
    CASES = (("missing", "4.00", (LATER_ONLY,), "FX_RATE_MISSING"), ("conflict", "4.00", (CAD_PER_USD, BAD_INVERSE), "FX_RATE_CONFLICT"),
             ("no exact decimal", "5.10", (R137,), "FX_PRECISION"))

    def test_reference(self):
        from fractions import Fraction as Fr
        self.assertGreaterEqual(Fr(7) / Fr("1.6"), Fr("4.00"))                     # 4.375 >= 4.00
        self.assertGreaterEqual(Fr(7) / Fr("1.37"), Fr("5.10"))                    # 5.1094... >= 5.10

    def test_reading(self):
        for name, due, rates, code in self.CASES:
            with self.subTest(name):
                p = fxplan(due, rates); res = FP.run(p)
                self.assertEqual(res["obligation_states"], {"PAY": "SHORT_WHEN_DUE"})          # the engine record is unchanged
                self.assertEqual([(b["item"], b["code"]) for b in res["fx_blocked"]], [("ops", code)])
                ctl = FC.controlling(res, p)
                self.assertEqual(ctl["answer_kind"]["kind"], "UNSUPPORTED_CONDITION")       # not 'depends on which cash may pay'
                self.assertEqual(ctl["classification"], "UNKNOWN_INPUT")
                fx = next(c for c in ctl["controls"] if c["code"] == "FX_NOT_CONVERTED_DECIDES")
                self.assertEqual(fx["items"], [{"item": "ops", "kind": "pool", "code": code}])
                self.assertEqual(AX.confirmed_short(p, res), [])
                self.assertEqual(DT.observed_missed(p, res), [])

    def test_page_en_fr(self):
        p = fxplan("4.00", (LATER_ONLY,)); res = FP.run(p)
        for lang, must, mustnot in (("en", ["Not confirmed:", "could not be converted (no usable dated rate)", "never counted as zero"], "Confirmed: a listed payment is not paid"),
                                    ("fr", ["Non confirmé :", "n’a pas pu être converti (aucun taux daté utilisable)", "jamais comptée comme zéro"], "Confirmé : un paiement listé n’est pas payé")):
            h = FV.result_html(lang, res, p); t = text(h)
            for m in must:
                self.assertIn(m, t, lang)
            self.assertNotIn(mustnot, t, lang)
            self.assertNotIn("FX_RATE_MISSING", t, lang)
            self.assertIn('data-control="FX_NOT_CONVERTED_DECIDES"', h)

    def test_restore_the_rate_and_replay(self):
        p = fxplan("4.00", (CAD_PER_USD,)); res = FP.run(p)
        self.assertEqual(res["obligation_states"], {"PAY": "PAID"})
        self.assertEqual(FC.controlling(res, p)["answer_kind"]["kind"], "CONFIRMED_PAY")
        self.assertEqual(FP.run(fxplan("4.00", (CAD_PER_USD,)))["result_digest"], res["result_digest"])


class NearbyStaysConfirmed(unittest.TestCase):
    def test_foreign_cash_after_the_due_date(self):
        p = fxplan("4.00", (LATER_ONLY,), opening="0")
        p["opening"]["pools"][0]["currency"] = "USD"                                  # the opening is now USD 0
        p["receipts"] = [{"id": "RC", "date": "2027-02-01", "amount": "7", "currency": "CAD", "pool": "ops", "entity": FP.E0, "permitted_uses": FP.ANY, "label": "RC",
                          "origin": "ASSUMPTION", "timing": "CONFIRMED"}]
        p["fx"]["rates"] = [dict(CAD_PER_USD, date="2027-03-01")]                     # no rate on the receipt's date either
        res = FP.run(p)
        self.assertTrue(res["fx_blocked"])
        ctl = FC.controlling(res, p)
        self.assertEqual(ctl["classification"], "FAILED_OBLIGATION")                   # CAD arriving after 2027-01-20 cannot pay it
        self.assertNotIn("FX_NOT_CONVERTED_DECIDES", [c["code"] for c in ctl["controls"]])
        self.assertEqual(AX.confirmed_short(p, res), ["PAY"])

    def test_foreign_obligation_only_takes_cash_out(self):
        p = fxplan("4.00", (LATER_ONLY,), opening="3")
        p["opening"]["pools"][0]["currency"] = "USD"                                   # USD 3 against USD 4.00: short 1 whatever happens
        p["obligations"].append(dict(FP._ob("FOB", 1, "2"), date="2027-01-10", currency="CAD"))
        res = FP.run(p)
        self.assertEqual([b["kind"] for b in res["fx_blocked"]], ["obligation"])
        ctl = FC.controlling(res, p)
        self.assertEqual(ctl["classification"], "FAILED_OBLIGATION")
        self.assertEqual(AX.confirmed_short(p, res), ["PAY"])


if __name__ == "__main__":
    unittest.main()
