"""R03-49 wx (order s3A, gap 1 between wf and wd): exchange rates stated on a /4.1 plan are carried into the risk scan, the stress checks
(simultaneous removals and combined shocks), the debt-terms reading, the dilution reading's cash per share and the plan comparison; a
missing, conflicting, later or stale rate WITHHOLDS the finding or the result (never zero cash, never a payment). FICTIONAL figures.
Worker check (Claude), not independent.

Before (05967578): the risk scan read a plan whose CAD opening had no usable rate as "FIRST_UNMET_PAYMENT HIGH, unpaid 4.38" (the 7 CAD
counted as zero); the maturity-wall rule left a converted CAD opening out (gap 4.38 instead of 0.005); no finding, stress result, debt
reading or comparison column carried the rate; the dilution reading summed raw opening pool amounts (7000 CAD thousands read as 7,000
USD millions = 7,000,000,000 USD of cash); the stress checks read a withheld plan as FAILS.

Independent expectations (Fraction arithmetic written here):
  A  7 CAD at 1.6 CAD per USD = 7 / (16/10) = 35/8 = 4.375 USD; due 4.38 -> short 4.38 - 4.375 = 0.005 under EXACT; cent HALF_UP -> paid.
  B  A + equity 1 USD on 2027-01-10: 4.375 + 1 = 5.375 >= 4.38 -> paid; without the equity short 0.005.
     rate shock 2 CAD per USD: 7/2 = 3.5 + 1 = 4.5 >= 4.38 -> works; cash shock 5 CAD: 5/1.6 = 3.125 + 1 = 4.125 < 4.38 -> fails.
  C  7000 CAD thousands = 7,000,000 CAD / 1.6 = 4,375,000 USD (= 4.375 USD millions); 2.5 millions of shares = 2,500 thousands = 2,500,000;
     cash per share 4,375,000 / 2,500,000 = 7/4 = 1.75 USD; cash exercise of 1,500,000 warrants at strike 2: + 3,000,000 USD ->
     7,375,000 / 4,000,000 = 59/32 = 1.84375 USD."""
import copy
import unittest
from fractions import Fraction as Fr

from v9.delta import fplan as FP, fstress as FS, fterms as FTM, riskscan as RS, warrants as W

V41 = "yuclaw.fplan-semantics/4.1"
RATE = {"unit_ccy": "CAD", "per_ccy": "USD", "rate": "1.6", "date": "2027-01-01", "source": "FICTIONAL rate sheet"}
LATER = dict(RATE, date="2027-02-01")
CONFLICT = (RATE, {"unit_ccy": "USD", "per_ccy": "CAD", "rate": "0.6", "date": "2027-01-01", "source": "FICTIONAL second sheet"})


def frac(s):
    s = str(s)
    if "/" in s:
        a, b = s.split("/")
        return Fr(int(a), int(b))
    return Fr(s)


def plan_a(rates=(RATE,), due="4.38", max_age=None):
    p = FP._base("R03-49 wx A (FICTIONAL)", opening={"as_of": "2027-01-01", "pools": [dict(FP._pool("7"), currency="CAD")]})
    p.update(money_unit="USD", currency="USD", semantics=V41, horizon_end="2027-12-31")
    p["obligations"] = [dict(FP._ob("PAY", 1, due), date="2027-01-20")]
    p["fx"] = {"schema": "yuclaw.fplan-fx/1", "rates": [dict(r) for r in rates]}
    if max_age is not None:
        p["fx"]["max_age_days"] = max_age
    return p


def plan_b(rates=(RATE,)):
    p = plan_a(rates); p["actions"] = [dict(FP._eq("E1", 1, "1", price="2"), date="2027-01-10")]
    return p


def plan_c(rates=(RATE,), shares="2.5", share_unit="millions of shares"):
    pool = dict(FP._pool("7000"), currency="CAD", unit="CAD thousands")
    p = FP._base("R03-49 wx C (FICTIONAL)", opening={"as_of": "2027-01-01", "pools": [pool]})
    p.update(money_unit="USD millions", currency="USD", semantics=V41, horizon_end="2027-12-31", opening_shares=shares, share_unit=share_unit)
    p["obligations"] = [dict(FP._ob("PAY", 1, "1"), date="2027-03-31")]
    p["fx"] = {"schema": "yuclaw.fplan-fx/1", "rates": [dict(r) for r in rates]}
    return p


def warrant_terms(on="2027-01-15"):
    return {"schema": W.DTERMS_SCHEMA, "basis": "ASSUMPTION", "prices": ["3"],
            "instruments": [{"kind": "WARRANT", "id": "W1", "warrants": "1500000", "shares_per_warrant": "1", "strike": "2", "expiry": "2027-06-30", "exercise_date": on, "method": "CASH"}]}


def codes(fs):
    return [f["code"] for f in fs]


class Risk(unittest.TestCase):
    def test_converted_plan_findings_carry_the_rate(self):
        fs = RS.scan_plan(plan_a())
        fu = [f for f in fs if f["code"] == "FIRST_UNMET_PAYMENT"][0]
        self.assertEqual(frac(fu["basis"]["unpaid"]), Fr(438, 100) - Fr(35, 8))
        c = fu["basis"]["fx"]["conversions"][0]
        self.assertEqual((c["item"], c["rate"], c["quoted"], c["operation"], c["rate_date"], c["source"], frac(c["exact"])), ("ops", "1.6", "CAD per USD", "DIVIDE", "2027-01-01", "FICTIONAL rate sheet", Fr(35, 8)))
        # the settlement rule decides (EXACT short, cent HALF_UP paid): the dependency is stated, no definitive runway headline
        self.assertEqual(fu["basis"]["depends_on"], "FX_SETTLEMENT_POLICY"); self.assertEqual(fu["severity"], "MEDIUM")
        self.assertEqual({x["policy"]: x["obligation_states"]["PAY"] for x in fu["basis"]["fx"]["by_policy"]},
                         {"EXACT": "SHORT_WHEN_DUE", "HALF_UP 0.01": "PAID", "HALF_EVEN 0.01": "PAID", "DOWN 0.01": "SHORT_WHEN_DUE"})
        self.assertNotIn("RUNWAY_BELOW_HORIZON", codes(fs))

    def test_maturity_wall_counts_the_converted_opening(self):
        mw = [f for f in RS.scan_plan(plan_a()) if f["code"] == "MATURITY_WALL"][0]["basis"]
        self.assertEqual((frac(mw["usable_opening"]), frac(mw["gap"])), (Fr(35, 8), Fr(438, 100) - Fr(35, 8)))
        self.assertNotIn({"item": "ops", "what": "POOL", "why": "OTHER_CURRENCY"}, mw.get("not_counted") or [])
        self.assertEqual(mw["fx"]["conversions"][0]["item"], "ops")

    def test_unusable_rate_withholds_amount_findings(self):
        for rates, code in (((LATER,), "FX_RATE_MISSING"), (CONFLICT, "FX_RATE_CONFLICT")):
            fs = RS.scan_plan(plan_a(rates))
            for c_ in ("FIRST_UNMET_PAYMENT", "RUNWAY_BELOW_HORIZON", "MATURITY_WALL", "FINANCING_DEPENDENCE"):
                self.assertNotIn(c_, codes(fs), (code, c_))              # never "unpaid 4.38" from cash counted as zero
            nd = [f for f in fs if f["code"] == "RESULT_NOT_DETERMINED"][0]["basis"]
            self.assertEqual((nd["state"], [p["code"] for p in nd["problems"]]), ("FX_RATE_NOT_USABLE", [code]))
            fx = [f for f in fs if f["code"] == "FX_QUOTATION_CONFLICT"][0]["basis"]
            self.assertEqual(fx["items"][0]["code"], code)
        fs = RS.scan_plan(plan_a(max_age=10))                                     # the opening is converted on its own date: age 0, not stale
        self.assertIn("FIRST_UNMET_PAYMENT", codes(fs))

    def test_plan_without_rates_unchanged(self):
        p = plan_a(); del p["fx"]; p["semantics"] = FP.SEMANTICS_V4
        fu = [f for f in RS.scan_plan(p) if f["code"] == "FIRST_UNMET_PAYMENT"][0]
        # R03-52 xd (XF52-FX-BLOCKED-02): superseded. The R03-48 reading said "4.38 unpaid" (a confirmed failure, HIGH), but the CAD 7 opening
        # is left out of the run (no rate is stated: never zero, never USD) and would pay 4.38 USD at any rate above 0.6257: the truthful
        # reading is "not decided" (MEDIUM, unpaid None, the computed 4.38 kept as unpaid_computed). No rate context exists, as before.
        self.assertNotIn("fx", fu["basis"])
        self.assertEqual((fu["severity"], fu["basis"]["unpaid"], fu["basis"]["unpaid_computed"], fu["basis"]["depends_on"]), ("MEDIUM", None, "4.38", "FX_NOT_CONVERTED"))


class Stress(unittest.TestCase):
    def test_removals_carry_the_rate_and_withhold(self):
        r = FS.removals(plan_b(), k=1)
        self.assertEqual(r["first_breaking"], ["E1"]); self.assertEqual(r["fx"]["conversions"][0]["rate"], "1.6")
        w = FS.removals(plan_b((LATER,)), k=1)
        self.assertEqual(w["state"], "WITHHELD_FX"); self.assertIsNone(w["first_breaking"]); self.assertEqual(w["tried"], [])
        self.assertEqual(w["fx"]["blocked"][0]["code"], "FX_RATE_MISSING")

    def test_combined_shocks_with_a_rate_shock(self):
        r = FS.shocks(plan_b(), [{"kind": "FX_RATE", "rate": 1, "values": ["2"]}, {"kind": "CASH", "pool": "ops", "values": ["5"]}])
        by = {tuple(sorted(c["shocks"].values())): c["outcome"] for c in r["cases"]}
        self.assertEqual(r["counts"]["WORKS"], 2); self.assertEqual(r["counts"]["FAILS"], 2)
        self.assertEqual(r["first_failure"]["moved"], ["CASH:ops"])
        rate2 = [c for c in r["cases"] if c["shocks"]["FX_RATE:1"].startswith("2")]
        self.assertTrue(all(c["fx"][0]["rate"] == "2" for c in rate2))
        self.assertEqual({c["outcome"] for c in rate2 if c["shocks"]["CASH:ops"].startswith("7")}, {"WORKS"})
        self.assertIn("WORKS", by.values())

    def test_withheld_base_is_never_a_failure(self):
        r = FS.shocks(plan_b((LATER,)), [{"kind": "CASH", "pool": "ops", "values": ["5"]}])
        self.assertEqual(r["counts"]["FAILS"], 0); self.assertIsNone(r["first_failure"])
        self.assertEqual(r["base"]["outcome"], "UNDECIDED"); self.assertEqual(r["base"]["detail"], {"fx_withheld": ["FX_RATE_MISSING"]})


class Debt(unittest.TestCase):
    T = {"schema": FTM.SCHEMA2, "basis": "ASSUMPTION", "instruments": {"L": {"obligations": ["PAY"]}}}

    def test_reading_carries_the_rate(self):
        d = FTM.run(plan_a(), self.T)
        self.assertEqual(d["fx"]["conversions"][0]["quoted"], "CAD per USD")
        self.assertEqual(d["plan"]["first_shortfall"]["obligation"], "PAY")

    def test_withheld_rate_withholds_the_cash_reading(self):
        d = FTM.run(plan_a((LATER,)), self.T)
        self.assertEqual(d["fx"]["state"], "WITHHELD")
        self.assertIsNone(d["plan"]["first_shortfall"]); self.assertEqual(d["observed_missed_payments"], [])
        self.assertEqual(d["withheld"]["codes"], ["FX_RATE_MISSING"])


class Dilution(unittest.TestCase):
    def test_cash_per_share_thousands_vs_millions(self):
        for shares, unit in (("2.5", "millions of shares"), ("2500", "thousands of shares")):
            rd = W.reading(warrant_terms(), plan_c(shares=shares, share_unit=unit))
            rc = rd["rows"][0]["reconciliation"]
            self.assertEqual((frac(rc["shares_before"]), frac(rc["cash_before"]), rc["cash_before_source"]), (Fr(2500000), Fr(4375000), "FROM_PLAN"), unit)
            self.assertEqual((frac(rc["cash_after"]), frac(rc["shares_after"])), (Fr(7375000), Fr(4000000)))
            self.assertEqual((frac(rc["cash_per_share_before"]), frac(rc["cash_per_share_after"])), (Fr(7, 4), Fr(59, 32)))
            self.assertEqual(rd["fx"]["conversions"][0]["plan_amount"], "4.375")

    def test_cash_after_a_payment_row(self):
        rc = W.reading(warrant_terms("2027-04-01"), plan_c())["rows"][0]["reconciliation"]          # 4.375 - 1 = 3.375 USD millions
        self.assertEqual(frac(rc["cash_per_share_before"]), Fr(3375000, 2500000))

    def test_unusable_rate_is_never_zero_cash(self):
        rd = W.reading(warrant_terms(), plan_c((LATER,)))
        rc = rd["rows"][0]["reconciliation"]
        self.assertEqual((rc["cash_before"], rc["cash_before_source"], rc["cash_after"]), (None, "FX_NOT_CONVERTED", None))
        self.assertNotIn("cash_per_share_before", rc); self.assertEqual(rd["fx"]["state"], "WITHHELD")
        self.assertEqual(rc["shares_after"], "4000000")                         # the share count does not depend on the rate

    def test_foreign_pool_without_rates_is_not_counted_as_plan_cash(self):
        p = plan_c(); del p["fx"]; p["semantics"] = FP.SEMANTICS_V4
        rc = W.reading(warrant_terms(), p)["rows"][0]["reconciliation"]
        self.assertEqual((rc["cash_before"], rc["cash_before_source"]), (None, "FX_NOT_CONVERTED"))


class Compare(unittest.TestCase):
    def test_columns_carry_and_withhold(self):
        cmp_ = FP.compare([plan_a(), plan_a((LATER,))])
        a, b = cmp_["columns"]
        self.assertEqual(a["fx"]["state"], "SETTLEMENT_POLICY_DECIDES"); self.assertEqual(frac(a["per_obligation"]["PAY"]["unpaid"]), Fr(1, 200))
        self.assertEqual(b["fx"]["state"], "WITHHELD")
        self.assertEqual((b["per_obligation"]["PAY"]["unpaid"], b["per_obligation"]["PAY"]["paid"], b["end_cash"], b["unpaid_total"]), (None, None, None, None))
        self.assertIsNone(cmp_["differences_vs_first"][0]["unpaid_total"])


if __name__ == "__main__":
    unittest.main()
