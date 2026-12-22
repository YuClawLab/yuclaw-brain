"""R03-51 xd (MASTER s05 "Debt, funding and stress"; A05.03, A05.06, SUP-R0343-05, LIM-11): interest rate periods, leap-day and year-end
accrual across a principal change, and the first unpaid payment in full (due, paid, currency, date, the accounts it may be paid from, why).
FICTIONAL plans (USD millions). Worker check (Claude), not independent. Every expected value is hand arithmetic or Fraction arithmetic written
here from the stated terms (days counted by hand), never product output."""
import html
import pathlib
import re
import sys
import unittest
from datetime import date
from fractions import Fraction as Fr

from v9.delta import debtterms as DT, fplan as FP, fstress as FS, fterms as FTM
from v9.delta.contracts import DeltaRefusal

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_v10_r0349_wd_terms import loan_plan, repay, t2  # noqa: E402

D = FP._d
U = lambda s: re.sub(r"[ \t\r\n]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s)))  # noqa: E731


def F_(s):
    a, _, b = str(s).partition("/")
    return Fr(int(a), int(b)) if b else Fr(a)


class Rates(unittest.TestCase):
    def test_two_rates_from_one_date_are_refused(self):
        # XD-INT-01: 5 % and 3 % both stated from 2027-01-01. R03-50 used 5 % (the larger) whatever the order; no single rate is stated.
        for rates in ([{"from": "2027-01-01", "rate": "0.05"}, {"from": "2027-01-01", "rate": "0.03"}], [{"from": "2027-01-01", "rate": "0.03"}, {"from": "2027-01-01", "rate": "0.05"}]):
            with self.assertRaises(DeltaRefusal) as cm:
                FTM.accrue(start="2027-01-01", end="2027-07-01", principal_start=Fr(100), principal_changes=[], rates=rates, day_count="ACT/365F", pay_dates=["2027-07-01"])
            self.assertIn("2027-01-01", str(cm.exception))

    def test_the_same_rate_stated_twice_is_one_rate(self):
        r = FTM.accrue(start="2027-01-01", end="2027-07-01", principal_start=Fr(100), principal_changes=[], rates=[{"from": "2027-01-01", "rate": "0.05"}, {"from": "2027-01-01", "rate": "0.050"}],
                       day_count="ACT/365F", pay_dates=["2027-07-01"])
        self.assertEqual(F_(r["total"]), Fr(100) * Fr(5, 100) * 181 / 365)                 # Jan 31 + Feb 28 + Mar 31 + Apr 30 + May 31 + Jun 30 = 181 days

    def test_conflict_refused_on_the_plan_reading_too(self):
        it = {"day_count": "ACT/365F", "rates": [{"from": D(1), "rate": "0.08"}, {"from": D(1), "rate": "0.10"}], "start": D(1), "end": D(31), "pay_dates": [D(31)]}
        with self.assertRaises(DeltaRefusal):
            FTM.run(loan_plan("5"), t2(instruments={"L": {"obligations": ["O2"], "principal_source": {"facility": "F"}, "interest": it}}))


class LeapAndYearEnd(unittest.TestCase):
    """Independent day counting: 2027-12-15 -> 2028-03-15 with 40 of 100 repaid on 2028-02-29 (a leap day), 6 % a year."""
    START, END, CUT = "2027-12-15", "2028-03-15", "2028-02-29"

    def acc(self, dc):
        return FTM.accrue(start=self.START, end=self.END, principal_start=Fr(100), principal_changes=[(self.CUT, Fr(-40), "R", "REPAY")], rates=[{"from": self.START, "rate": "0.06"}],
                          day_count=dc, pay_dates=["2027-12-31", self.END])

    def test_act_act_isda(self):
        # 15 Dec -> 1 Jan: 17 days of 365 (2027); 1 Jan -> 29 Feb: 59 days of 366 (2028); 29 Feb -> 15 Mar: 15 days of 366, on 60
        r = (Fr(6, 100) * (Fr(100) * 17 / 365 + Fr(100) * 59 / 366 + Fr(60) * 15 / 366))
        a = self.acc("ACT/ACT-ISDA")
        self.assertEqual(F_(a["total"]), r)
        self.assertEqual([F_(p["amount"]) for p in a["payments"]], [Fr(6, 100) * Fr(100) * 16 / 365, r - Fr(6, 100) * Fr(100) * 16 / 365])   # 15->31 Dec = 16 days

    def test_act_365f_and_act_360(self):
        days_before, days_after = (date(2028, 2, 29) - date(2027, 12, 15)).days, (date(2028, 3, 15) - date(2028, 2, 29)).days
        self.assertEqual((days_before, days_after), (76, 15))
        for dc, n in (("ACT/365F", 365), ("ACT/360", 360)):
            self.assertEqual(F_(self.acc(dc)["total"]), Fr(6, 100) * (Fr(100) * 76 + Fr(60) * 15) / n)

    def test_30_360_bond_basis(self):
        # 30/360 (ISDA 4.16(f)), measured per period between the payment date 31 Dec and the principal change on 29 Feb:
        # 15 Dec -> 31 Dec: D2 = 31 kept (D1 = 15 < 30) -> 16 days; 31 Dec -> 29 Feb: D1 31 -> 30: 360*1 + 30*(2-12) + (29-30) = 59 days;
        # 29 Feb -> 15 Mar: 30*1 + (15-29) = 16 days. (Uncut, 15 Dec -> 29 Feb would be 74: 30/360 is not additive across a 31st.)
        self.assertEqual(F_(self.acc("30/360")["total"]), Fr(6, 100) * (Fr(100) * (16 + 59) + Fr(60) * 16) / 360)


class FirstUnpaid(unittest.TestCase):
    """XD-DEBT-01: the first unpaid payment with due, paid, currency, date, the accounts it may be paid from and the reason (R03-50 gave only
    the unpaid amount). Plan: opening 10 (ops, any use); O1 30 due on the 10th; nothing else -> paid 10, unpaid 20 USD."""

    def plan(self):
        return FP._base("R03-51 xd first unpaid", opening={"as_of": D(1), "pools": [FP._pool("10")]}, obligations=[FP._ob("O1", 10, "30")])

    def test_detail_on_the_debt_reading(self):
        t = {"schema": DT.SCHEMA, "basis": "ASSUMPTION", "instruments": {"A": {"obligations": ["O1"]}}}
        u = DT.run(self.plan(), t)["plan"]["first_shortfall_unpaid"]
        self.assertEqual(F_(u["unpaid"]), Fr(30) - 10)
        d = u["detail"]
        self.assertEqual((d["date"], F_(d["due"]), F_(d["paid"]), d["currency"], d["reason"]), (D(10), Fr(30), Fr(10), "USD", "ELIGIBLE_CASH_BELOW_DUE"))
        self.assertEqual(len(d["eligible_accounts"]), 1)
        en = DT.unpaid_detail_text(u, "en"); fr = DT.unpaid_detail_text(u, "fr")
        self.assertEqual(DT.unpaid_text(u, "en"), "unpaid when due: 20")                       # the R03-50 sentence is unchanged
        h = U(DT.html(DT.run(self.plan(), t), "fr", esc=html.escape)); self.assertIn("Dû 30 USD le " + D(10), h)
        self.assertIn("Due 30 USD on " + D(10) + ", paid 10", en); self.assertIn("any use", en)
        self.assertIn("Dû 30 USD le " + D(10) + ", payé 10", fr); self.assertIn("payable depuis :", fr); self.assertIn("tout usage", fr)

    def test_detail_on_the_stress_reading(self):
        # opening 10, draw D1 20 on the 5th; O1 30 on the 10th: removing D1 leaves O1 short by 20
        p = self.plan(); p["facilities"] = [FP._fac(capacity="100")]; p["actions"] = [FP._draw("D1", 5, "20")]
        c = FS.removals(p, k=1)["counterexample"]
        self.assertEqual((F_(c["first_shortfall_unpaid"]["unpaid"]), c["first_shortfall_unpaid"]["detail"]["currency"]), (Fr(20), "USD"))


class CashDefinition(unittest.TestCase):
    """XD-DEBT-02: a minimum balance of 10. Opening: 20 free for any use, 30 in an escrow (capex only). P 15 (any use) on the 10th.
    Total cash after P: 20 + 30 - 15 = 35 (never below 10); cash free for any use: 20 - 15 = 5 < 10 on the 10th. R03-50 read total cash only and
    said nothing: the covenant looked held. The reading now names both first-breach dates (display only; the trigger reading is unchanged)."""

    def plan(self):
        return FP._base("R03-51 xd escrow", opening={"as_of": D(1), "pools": [FP._pool("20"), FP._pool("30", uses=["capex"], key="esc", label="Escrow")]}, obligations=[FP._ob("P", 10, "15")])

    def terms(self, amount="10"):
        return {"schema": DT.SCHEMA, "basis": "ASSUMPTION", "instruments": {"A": {"obligations": ["P"]}}, "triggers": [{"id": "M", "instrument": "A", "on": {"kind": "MIN_CASH", "amount": amount}, "accelerates": False}]}

    def test_debt_reading_names_both_definitions(self):
        res = DT.run(self.plan(), self.terms())
        self.assertEqual(res["counterfactuals"][0]["triggers"]["M"]["state"], "NOT_FIRED")      # the R03-50 reading on total cash: unchanged
        n = len(FP.run(self.plan())["scenarios"])                                                  # one entry per tested scenario
        self.assertEqual(res["min_cash_definition"], [{"trigger": "M", "minimum": "10", "total_cash_first_below": [None] * n, "any_use_cash_first_below": [D(10)] * n,
                                                       "state": "CASH_DEFINITION_DECIDES", "read_on": "TOTAL"}])
        for lang, w in (("en", "the terms do not say which cash counts"), ("fr", "les modalités ne disent pas quelle trésorerie compte")):
            h = U(DT.html(res, lang, esc=html.escape)); self.assertIn(w, h); self.assertIn(D(10), h)

    def test_no_note_when_both_definitions_agree(self):
        self.assertEqual(DT.run(self.plan(), self.terms("3"))["min_cash_definition"], [])         # 5 and 35 are both at or above 3

    def test_debt2_reading_keeps_its_digest_and_adds_the_note(self):
        t = {"schema": FTM.SCHEMA2, "basis": "ASSUMPTION", "instruments": {"A": {"obligations": ["P"]}}, "triggers": [{"id": "M", "instrument": "A", "on": {"kind": "MIN_CASH", "amount": "10"}, "accelerates": False}]}
        r = FTM.run(self.plan(), t)
        self.assertEqual(set(r["min_cash_definition"][0]["any_use_cash_first_below"]), {D(10)})
        from v9.delta import workspace as w
        body = {k: v for k, v in r.items() if k not in ("reading_digest", "first_unpaid", "min_cash_definition", "allocation_exact", "corrections")}   # R03-52 xd: two more display annexes
        self.assertEqual(w.digest(body), r["reading_digest"])                                   # the digest covers the reading without the note


if __name__ == "__main__":
    unittest.main()
