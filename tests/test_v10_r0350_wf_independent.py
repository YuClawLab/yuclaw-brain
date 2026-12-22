"""R03-50 wf (A, and fresh cases for B): independent arithmetic for FX dates on foreign financing actions and transfers, allocation, undated
bounds, rate conflicts, debt interest, dilution and rounding. FICTIONAL figures. Worker check (Claude), developer evidence, not independent
review.

Every expected value is computed here from the stated inputs with Fraction / Decimal or a separate day-by-day count, or written by hand in the
comment next to it; none is copied from product output. Owner-controlled choices are preserved, never decided: where the product has no
stated rule (which date's rate applies; which pool pays first; same-day order; settlement policy; undated timing) the checks verify that the
alternatives are shown side by side and the single headline is withheld. No default is changed by this file."""
import calendar
import datetime
import unittest
from decimal import ROUND_DOWN, ROUND_HALF_EVEN, ROUND_HALF_UP, ROUND_UP, Decimal
from fractions import Fraction as F

from v9.delta import fcontrol as FC, fplan as FP, fterms as T, fxcarry as X, undated as U, warrants as W
from v9.delta.contracts import DeltaRefusal

V41 = "yuclaw.fplan-semantics/4.1"
D_ = FP._d


def code(fn):
    try:
        return fn()
    except DeltaRefusal as e:
        return e.code


def rate(r, d, unit="CAD", per="USD", src="FICTIONAL"):
    return {"unit_ccy": unit, "per_ccy": per, "rate": r, "date": d, "source": src}


# ------------------------------------------------------------------ FX conversion (fresh: amounts, zero/negative, chains, conflicts on dates)
class FxConversion(unittest.TestCase):
    def test_both_directions_many_amounts_including_zero_and_negative(self):
        n = 0
        for a in ["0", "-12.5", "0.0001", "3", "2500000.75", "-0.04"]:
            for r_ in ["1.25", "0.5", "4", "1.6"]:
                want = F(a) / F(r_)                                        # r CAD per USD: CAD -> USD divides
                for q in (rate(r_, "2027-03-01"), rate(str(Decimal(1) / Decimal(r_)), "2027-03-01", unit="USD", per="CAD")):
                    with self.subTest(a=a, r=r_, q=q["unit_ccy"]):
                        self.assertEqual(F(X.convert(a, "CAD", "USD", [q], "2027-03-02")["value"]), want); n += 1
                with self.subTest(a=a, r=r_, back=True):                    # USD -> CAD multiplies
                    self.assertEqual(F(X.convert(a, "USD", "CAD", [rate(r_, "2027-03-01")], "2027-03-02")["value"]), F(a) * F(r_)); n += 1
        self.assertEqual(n, 72)

    def test_round_trip_is_exact(self):
        for a in ("7", "123.456", "-9.99"):
            usd = X.convert(a, "CAD", "USD", [rate("1.6", "2027-01-01")], "2027-01-02")["value"]
            self.assertEqual(F(X.convert(usd, "USD", "CAD", [rate("1.6", "2027-01-01")], "2027-01-02")["value"]), F(a))

    def test_multi_rate_chain_uses_latest_on_or_before_never_later(self):
        rs = [rate("1.25", "2027-01-01"), rate("1.6", "2027-01-12"), rate("2", "2027-02-01")]
        for on, r_ in (("2027-01-01", "1.25"), ("2027-01-11", "1.25"), ("2027-01-12", "1.6"), ("2027-01-31", "1.6"), ("2027-02-01", "2"), ("2027-06-30", "2")):
            with self.subTest(on=on):
                got = X.convert("10", "CAD", "USD", rs, on)
                self.assertEqual((F(got["value"]), got["rate"]), (F(10) / F(r_), r_))
        self.assertEqual(code(lambda: X.convert("10", "CAD", "USD", rs, "2026-12-31")), "FX_RATE_MISSING")         # only later rates: never used

    def test_never_triangulates(self):
        rs = [rate("1.25", "2027-01-01"), rate("0.8", "2027-01-01", unit="EUR", per="USD")]
        self.assertEqual(code(lambda: X.convert("10", "CAD", "EUR", rs, "2027-01-02")), "FX_RATE_MISSING")

    def test_precision_never_rounded(self):
        self.assertEqual(code(lambda: X.convert("8", "CAD", "USD", [rate("1.4", "2027-01-01")], "2027-01-02")), "FX_PRECISION")    # 8/1.4 = 40/7
        self.assertEqual(F(X.convert("7", "CAD", "USD", [rate("1.4", "2027-01-01")], "2027-01-02")["value"]), F(5))
        self.assertEqual(code(lambda: X.convert("1", "USD", "CAD", [rate("3", "2027-01-01", unit="USD", per="CAD")], "2027-01-02")), "FX_PRECISION")   # 1/3

    def test_conflicting_quotes_on_the_same_date_and_on_different_dates(self):
        same_ok = [rate("1.25", "2027-01-05"), rate("0.8", "2027-01-05", unit="USD", per="CAD")]                    # 1/0.8 = 1.25: the same rate
        self.assertEqual(F(X.convert("5", "CAD", "USD", same_ok, "2027-01-06")["value"]), F(4))
        conflict = [rate("1.25", "2027-01-05"), rate("0.75", "2027-01-05", unit="USD", per="CAD")]                  # 1/0.75 = 4/3 != 5/4
        self.assertEqual(code(lambda: X.convert("5", "CAD", "USD", conflict, "2027-01-06")), "FX_RATE_CONFLICT")
        later_clean = conflict + [rate("1.6", "2027-01-12")]
        self.assertEqual(code(lambda: X.convert("8", "CAD", "USD", later_clean, "2027-01-10")), "FX_RATE_CONFLICT")   # latest on/before 01-10 conflicts
        self.assertEqual(F(X.convert("8", "CAD", "USD", later_clean, "2027-01-12")["value"]), F(5))                  # 01-12 single quote: 8/1.6
        earlier_clean_later_conflict = [rate("1.6", "2027-01-01"), rate("1.25", "2027-01-20"), rate("1.5", "2027-01-20")]
        self.assertEqual(F(X.convert("8", "CAD", "USD", earlier_clean_later_conflict, "2027-01-19")["value"]), F(5))
        self.assertEqual(code(lambda: X.convert("8", "CAD", "USD", earlier_clean_later_conflict, "2027-01-20")), "FX_RATE_CONFLICT")

    def test_stale_boundary(self):
        rs = [rate("2", "2027-01-01")]
        self.assertEqual(F(X.convert("1", "CAD", "USD", rs, "2027-01-31", max_age_days=30)["value"]), F(1, 2))      # 30 days old, limit 30
        self.assertEqual(code(lambda: X.convert("1", "CAD", "USD", rs, "2027-02-01", max_age_days=30)), "FX_RATE_STALE")
        self.assertEqual(F(X.convert("1", "CAD", "USD", rs, "2027-01-01", max_age_days=0)["value"]), F(1, 2))

    def test_settlement_against_decimal_both_signs(self):
        modes = {"HALF_UP": ROUND_HALF_UP, "HALF_EVEN": ROUND_HALF_EVEN, "DOWN": ROUND_DOWN, "UP": ROUND_UP}
        for v in ["11.155", "11.145", "-11.155", "-11.145", "0.005", "-0.005", "2.0000", "-7.999", "0"]:
            for m, dm in modes.items():
                with self.subTest(v=v, m=m):
                    self.assertEqual(X.settle(v, {"increment": "0.01", "mode": m}), F(Decimal(v).quantize(Decimal("0.01"), rounding=dm)))
        # increment 0.05: settle v / 0.05 to a whole number, then x 0.05 (Decimal on the step count)
        for v in ["1.025", "1.075", "-1.025", "1.03"]:
            for m, dm in modes.items():
                with self.subTest(v=v, m=m, inc="0.05"):
                    steps = (Decimal(v) / Decimal("0.05")).quantize(Decimal(1), rounding=dm)
                    self.assertEqual(X.settle(v, {"increment": "0.05", "mode": m}), F(steps * Decimal("0.05")))
        self.assertEqual(X.settle("5.375", None), F("5.375"))                                                         # EXACT: unchanged

    def test_exact_settlement_and_competing_policies_side_by_side(self):
        # available 5.375 against 5.38: exact SHORT by 0.005; 0.01 HALF_UP -> 5.38 PAID; HALF_EVEN -> 5.38 (537.5 -> 538 even) PAID; DOWN -> 5.37 SHORT
        c = X.compare("5.375", "5.38")
        self.assertEqual((c["exact_verdict"], F(c["exact_difference"])), ("SHORT", F("5.375") - F("5.38")))
        self.assertEqual({r["policy"]: r["verdict"] for r in c["rows"]}, {"EXACT": "SHORT", "HALF_UP 0.01": "PAID", "HALF_EVEN 0.01": "PAID", "DOWN 0.01": "SHORT"})
        self.assertTrue(c["policy_sensitive"])
        c2 = X.compare("5.365", "5.37")                                    # HALF_EVEN: 536.5 -> 536 (even) = 5.36 SHORT; HALF_UP 5.37 PAID
        self.assertEqual({r["policy"]: r["verdict"] for r in c2["rows"]}["HALF_EVEN 0.01"], "SHORT"); self.assertEqual({r["policy"]: r["verdict"] for r in c2["rows"]}["HALF_UP 0.01"], "PAID")
        self.assertFalse(X.compare("6", "5.38")["policy_sensitive"])


# ------------------------------------------------------------------ FX dates on foreign DRAW / REPAY / EQUITY / transfers (no rule is picked)
def fx_plan(pools, due, rates):
    p = FP._base("R03-50 wf fx dates (FICTIONAL)", opening={"as_of": "2027-01-01", "pools": pools})
    p.update(money_unit="USD", currency="USD", semantics=V41, horizon_end="2027-12-31")
    p["obligations"] = [dict(FP._ob("PAY", 1, due), date="2027-01-20")]
    p["fx"] = {"schema": "yuclaw.fplan-fx/1", "rates": rates}
    return p


RATES = [rate("1.25", "2027-01-01"), rate("1.6", "2027-01-12"), rate("2", "2027-01-25")]          # the 01-25 rate is after every candidate date


class FxDates(unittest.TestCase):
    def assert_withheld(self, r):
        self.assertNotEqual(r["claim"]["state"], "LISTED_OBLIGATIONS_COVERED")
        self.assertIn("FOREIGN_CURRENCY_ITEM_NOT_CONVERTED", r["claim"]["reasons"])
        self.assertEqual((r["fx_dates"]["headline"], r["fx_dates"]["missing_fact"]), ("WITHHELD", "WHICH_DATE_RATE_APPLIES"))

    def test_foreign_draw(self):
        # opening 2 USD; draw D1 10 CAD on 01-15 (other stated date 01-05); PAY 9 USD on 01-20.
        # action date 01-15 -> rate of 01-12 (1.6): 10/1.6 = 6.25 -> 8.25 < 9 short 0.75; 01-05 -> 1.25: 10/1.25 = 8 -> 10 >= 9 PAID
        p = fx_plan([FP._pool("2")], "9", [dict(x) for x in RATES]); p["facilities"] = [FP._fac(capacity="100")]
        p["actions"] = [dict(FP._draw("D1", 1, "10"), date="2027-01-15", currency="CAD", fx_alt_date="2027-01-05")]
        r = FP.run(p); self.assert_withheld(r)
        self.assertEqual([b["code"] for b in r["fx_blocked"]], ["FX_ACTION_DATE_RULE_NOT_STATED"])
        v1, v2 = r["fx_dates"]["variants"]
        self.assertEqual((F(v1["conversions"][0]["plan_amount"]), v1["conversions"][0]["rate_date"]), (F(10) / F("1.6"), "2027-01-12"))
        self.assertEqual(F(v1["first_unpaid"]["unpaid"]), F(9) - (2 + F(10) / F("1.6")))
        self.assertEqual((F(v2["conversions"][0]["plan_amount"]), v2["obligation_states"]["PAY"]), (F(10) / F("1.25"), "PAID"))
        self.assertTrue(r["fx_dates"]["differs"])

    def test_foreign_repayment(self):
        # opening 20 USD, facility outstanding 20; repay 8 CAD on 01-15 (other date 01-05); PAY 14 USD on 01-20.
        # 01-15 (1.6): 8/1.6 = 5 -> 15 >= 14 PAID; 01-05 (1.25): 8/1.25 = 6.4 -> 13.6 < 14 short 0.4
        p = fx_plan([FP._pool("20")], "14", [dict(x) for x in RATES]); p["facilities"] = [FP._fac(capacity="100", outstanding="20")]
        p["actions"] = [{"id": "RP1", "kind": "REPAY", "facility": "F", "amount": "8", "currency": "CAD", "date": "2027-01-15", "pool": "ops", "entity": FP.E0, "label": "Repay", "origin": "ASSUMPTION", "fx_alt_date": "2027-01-05"}]
        r = FP.run(p); self.assert_withheld(r)
        v1, v2 = r["fx_dates"]["variants"]
        self.assertEqual(v1["obligation_states"]["PAY"], "PAID"); self.assertGreaterEqual(F(20) - F(8) / F("1.6"), 14)
        self.assertEqual(F(v2["first_unpaid"]["unpaid"]), F(14) - (F(20) - F(8) / F("1.25")))

    def test_equity_where_every_candidate_agrees_is_still_withheld(self):
        # opening 1; equity 8 CAD on 01-15 (other date 01-13): both dates read the 01-12 rate 1.6 -> 5 -> 6 >= 5.5 PAID in both
        p = fx_plan([FP._pool("1")], "5.5", [dict(x) for x in RATES])
        p["actions"] = [dict(FP._eq("E1", 1, "8", price="2"), date="2027-01-15", currency="CAD", fx_alt_date="2027-01-13")]
        r = FP.run(p); self.assert_withheld(r)                                           # agreement is not a stated rule
        self.assertFalse(r["fx_dates"]["differs"]); self.assertEqual({v["obligation_states"]["PAY"] for v in r["fx_dates"]["variants"]}, {"PAID"})

    def test_candidate_with_non_terminating_conversion_is_not_read(self):
        # rate 1.5 on 01-12: 10/1.5 = 20/3 -> FX_PRECISION at the action date; 01-05 (1.25) -> 8 -> read
        rs = [rate("1.25", "2027-01-01"), rate("1.5", "2027-01-12")]
        p = fx_plan([FP._pool("2")], "9", rs); p["facilities"] = [FP._fac(capacity="100")]
        p["actions"] = [dict(FP._draw("D1", 1, "10"), date="2027-01-15", currency="CAD", fx_alt_date="2027-01-05")]
        r = FP.run(p); self.assert_withheld(r)
        v1, v2 = r["fx_dates"]["variants"]
        self.assertEqual((v1["state"], v1["why"]["code"]), ("RATE_NOT_USABLE", "FX_PRECISION"))
        self.assertEqual((v2["state"], v2["obligation_states"]["PAY"]), ("COMPUTED", "PAID"))

    def test_conflicting_quotes_on_one_candidate_date_only(self):
        # 01-12 has two quotes that disagree (1.6 CAD/USD and 0.5 USD/CAD = 2 CAD/USD): the action date is not read; 01-05 (1.25) is
        rs = [rate("1.25", "2027-01-01"), rate("1.6", "2027-01-12"), rate("0.5", "2027-01-12", unit="USD", per="CAD")]
        p = fx_plan([FP._pool("2")], "9", rs); p["facilities"] = [FP._fac(capacity="100")]
        p["actions"] = [dict(FP._draw("D1", 1, "10"), date="2027-01-15", currency="CAD", fx_alt_date="2027-01-05")]
        r = FP.run(p); self.assert_withheld(r)
        v1, v2 = r["fx_dates"]["variants"]
        self.assertEqual((v1["state"], v1["why"]["code"]), ("RATE_NOT_USABLE", "FX_RATE_CONFLICT"))
        self.assertEqual(F(v2["conversions"][0]["plan_amount"]), F(8))

    def test_transfer_three_candidates_and_a_later_rate_never_used(self):
        # restricted 10 USD (capex) + ops 0; transfer X1 12 CAD on 01-15 (other date 01-20), PAY 7 USD (debt) on 01-20.
        # opening date 01-01 (1.25): 12/1.25 = 9.6 >= 7 PAID; transfer date 01-15 (1.6): 7.5 PAID; 01-20 (1.6 still; 01-25's 2 never used): 7.5 PAID
        # with PAY 9: 9.6 PAID / 7.5 short 1.5 / 7.5 short 1.5 -> differs
        def plan(due):
            p = fx_plan([dict(FP._pool("10"), key="proj", label="Project", permitted_uses=["project_capex"]), dict(FP._pool("0"), key="ops2", label="Ops 2")], due, [dict(x) for x in RATES])
            p["obligations"][0]["use"] = "debt"
            p["actions"] = [{"id": "X1", "kind": "TRANSFER", "amount": "12", "currency": "CAD", "date": "2027-01-15", "from_pool": "proj", "to_pool": "ops2", "from_uses": ["project_capex"], "entity": FP.E0,
                             "label": "release", "origin": "ASSUMPTION", "restriction_rule": {"kind": "RELEASE", "basis": "HYPOTHETICAL", "new_uses": "ANY"}, "fx_alt_date": "2027-01-20"}]
            return p
        r = FP.run(plan("9")); self.assert_withheld(r)
        self.assertEqual(r["fx_blocked"][0]["code"], "FX_TRANSFER_NOT_CONVERTED")
        vs = r["fx_dates"]["variants"]
        self.assertEqual([v["dates"][0]["date"] for v in vs], ["2027-01-01", "2027-01-15", "2027-01-20"])
        self.assertEqual([v["conversions"][0]["rate_date"] for v in vs], ["2027-01-01", "2027-01-12", "2027-01-12"])
        self.assertEqual([F(v["conversions"][0]["plan_amount"]) for v in vs], [F(12) / F("1.25"), F(12) / F("1.6"), F(12) / F("1.6")])
        self.assertEqual(vs[0]["obligation_states"]["PAY"], "PAID")
        self.assertEqual([F(v["first_unpaid"]["unpaid"]) for v in vs[1:]], [F(9) - F(12) / F("1.6")] * 2)
        self.assertTrue(r["fx_dates"]["differs"])


# ------------------------------------------------------------------ allocation (eligibility pools; narrowest / widest first; unstated = both)
def alloc_plan(policy=None, pools=None, a="10", b="10", p1="10", p2="10"):
    p = FP._base("R03-50 wf alloc", opening={"as_of": D_(1), "pools": [dict(FP._pool(a), key="a", permitted_uses=["debt"]), dict(FP._pool(b), key="b")]},
                 obligations=[FP._ob("P1", 10, p1), FP._ob("P2", 20, p2, use="capex")])
    p["semantics"] = V41
    if policy:
        rule = {"policy": policy, "purpose": "ANY"}
        if pools:
            rule["pools"] = pools
        p["allocation"] = {"schema": "yuclaw.fplan-allocation/1", "basis": "ASSUMPTION", "rules": [rule]}
    return p


def unpaid_by_alloc(res, oid):
    return {s["allocation"]: F(next(o["unpaid"] for o in s["outcomes"]["obligations"] if o["id"] == oid)) for s in res["scenarios"]}


class Allocation(unittest.TestCase):
    def test_unstated_rule_both_read_and_headline_withheld(self):
        # pool a (debt only) 10, pool b (any use) 10; P1 debt 10 on the 10th, P2 capex 10 on the 20th (only b may pay capex).
        # most restricted first: P1 from a -> b 10 left -> P2 paid. least restricted first: P1 from b -> P2 has 0 eligible -> unpaid 10.
        r = FP.run(alloc_plan())
        self.assertEqual(set(r["allocations_tested"]), {"NARROWEST_FIRST", "WIDEST_FIRST"})
        self.assertEqual(unpaid_by_alloc(r, "P2"), {"NARROWEST_FIRST": F(0), "WIDEST_FIRST": F(10)})
        self.assertNotEqual(r["obligation_states"]["P2"], "PAID"); self.assertNotEqual(r["claim"]["state"], "LISTED_OBLIGATIONS_COVERED")
        self.assertIn("ALLOCATION", FC.depends_on(r, "P2"))

    def test_stated_rules(self):
        self.assertEqual(FP.run(alloc_plan("NARROWEST_FIRST"))["obligation_states"], {"P1": "PAID", "P2": "PAID"})
        r = FP.run(alloc_plan("WIDEST_FIRST")); self.assertEqual(r["obligation_states"]["P2"], "SHORT_WHEN_DUE")
        self.assertEqual(set(unpaid_by_alloc(r, "P2").values()), {F(10)})

    def test_partial_amounts(self):
        # a 4 (debt), b 13; P1 debt 10; P2 capex 9.5.  narrowest: P1 takes a 4 + b 6 -> b 7 -> P2 unpaid 2.5; widest: P1 takes b 10 -> b 3 -> P2 unpaid 6.5
        r = FP.run(alloc_plan(a="4", b="13", p2="9.5"))
        self.assertEqual(unpaid_by_alloc(r, "P2"), {"NARROWEST_FIRST": F("9.5") - (13 - (10 - 4)), "WIDEST_FIRST": F("9.5") - (13 - 10)})
        self.assertEqual(r["obligation_states"]["P2"], "SHORT_WHEN_DUE")                     # short under both rules: the amount differs, the state does not

    def test_eligibility_is_never_relaxed(self):
        # only the debt-only pool has cash: a capex payment is unpaid whatever the rule
        r = FP.run(alloc_plan(a="100", b="0", p1="1"))
        self.assertEqual(unpaid_by_alloc(r, "P2"), {"NARROWEST_FIRST": F(10), "WIDEST_FIRST": F(10)})


# ------------------------------------------------------------------ undated bounds (kept beside the unchanged default)
def undated_plan(bounds_amounts=("4", "3"), p1="12", p2="9"):
    rec = [{"id": f"U{n}", "date": None, "amount": a, "pool": "ops", "entity": FP.E0, "permitted_uses": FP.ANY, "label": f"undated {n}", "origin": "ASSUMPTION", "timing": "UNKNOWN"}
           for n, a in enumerate(bounds_amounts, 1)]
    return FP._base("R03-50 wf undated", opening={"as_of": D_(1), "pools": [FP._pool("5")]}, obligations=[FP._ob("P1", 5, p1), FP._ob("P2", 20, p2)], receipts=rec)


class UndatedBounds(unittest.TestCase):
    def test_equality_is_curable_the_later_payment_is_not(self):
        # opening 5; bounds 4 + 3 = 7 at most -> 12 by the 5th: P1 12 can be paid exactly (12 >= 12) -> MAY_BE_CURED;
        # then nothing is left for P2 9 even at the bounds (12 - 12 = 0 < 9) -> CANNOT_CURE_WITHIN_STATED_BOUNDS
        p = undated_plan(); self.assertEqual(F(5) + 4 + 3, F(12))
        self.assertEqual(FC.controlling(FP.run(p), p)["classification"], "UNKNOWN_INPUT")          # the default stays (owner choice TIMING-UNDATED)
        rd = U.reading(p, {"U1": {"max_amount": "4", "basis": "ASSUMPTION"}, "U2": {"max_amount": "3", "basis": "ASSUMPTION"}})
        self.assertEqual(rd["obligations"], {"P1": "MAY_BE_CURED", "P2": "CANNOT_CURE_WITHIN_STATED_BOUNDS"}); self.assertTrue(rd["default_unchanged"])

    def test_fractional_bounds_one_cent_short(self):
        # bounds 3.99 + 3 -> 11.99 < 12: P1 cannot be cured
        rd = U.reading(undated_plan(("3.99", "3")), {"U1": {"max_amount": "3.99", "basis": "ASSUMPTION"}, "U2": {"max_amount": "3", "basis": "SOURCE", "ref": "fictional note"}})
        self.assertLess(F(5) + F("3.99") + 3, 12); self.assertEqual(rd["obligations"]["P1"], "CANNOT_CURE_WITHIN_STATED_BOUNDS")

    def test_zero_bound_and_missing_bound(self):
        rd = U.reading(undated_plan(("0", "0"), p1="5", p2="1"), {"U1": {"max_amount": "0", "basis": "ASSUMPTION"}, "U2": {"max_amount": "0", "basis": "ASSUMPTION"}})
        # opening 5 pays P1 5 exactly (paid in the default too); P2 1 has 0 at the bounds -> cannot cure
        self.assertEqual(rd["obligations"], {"P2": "CANNOT_CURE_WITHIN_STATED_BOUNDS"})
        self.assertEqual(U.reading(undated_plan(), {"U1": {"max_amount": "4", "basis": "ASSUMPTION"}})["state"], "NOT_AVAILABLE")


# ------------------------------------------------------------------ debt interest (day counts, leap dates, rate and principal changes)
def per_day_act(start, end, principal_at, rate_at, denom):
    """Independent reference: interest accumulated one calendar day at a time (ACT day counts), each day at that day's principal and rate."""
    s, e = datetime.date.fromisoformat(start), datetime.date.fromisoformat(end); tot = F(0); d = s
    while d < e:
        tot += principal_at(d) * rate_at(d) / (denom(d) if callable(denom) else denom); d += datetime.timedelta(days=1)
    return tot


def leap_denom(d):
    return 366 if calendar.isleap(d.year) else 365


class Interest(unittest.TestCase):
    def acc(self, a, b, dc, p0="631", changes=(), rates=None, pays=None):
        return T.accrue(start=a, end=b, principal_start=F(p0), principal_changes=list(changes), rates=rates or [{"from": a, "rate": "0.05"}], day_count=dc, pay_dates=pays or [b])

    def test_30_360_and_30e_360_by_hand(self):
        # 2028-01-31 -> 2028-02-29: 30/360 day1 31->30, day2 29 -> 30*1 + (29-30) = 29; 30E/360 the same 29
        # 2028-02-29 -> 2028-03-31: 30/360 day1 29 (not > 29) so day2 stays 31 -> 30 + 2 = 32; 30E/360 day2 -> 30 -> 31
        # 2027-12-31 -> 2028-12-31: 30/360 both 30 -> 360; 30E/360 360
        for a, b, us, eu in (("2028-01-31", "2028-02-29", 29, 29), ("2028-02-29", "2028-03-31", 32, 31), ("2027-12-31", "2028-12-31", 360, 360), ("2028-03-30", "2028-03-31", 0, 0)):
            with self.subTest(a=a, b=b):
                self.assertEqual(T.year_fraction(datetime.date.fromisoformat(a), datetime.date.fromisoformat(b), "30/360"), F(us, 360))
                self.assertEqual(T.year_fraction(datetime.date.fromisoformat(a), datetime.date.fromisoformat(b), "30E/360"), F(eu, 360))
                self.assertEqual(F(self.acc(a, b, "30/360", p0="720")["payments"][0]["amount"] if us else "0"), F(720) * F("0.05") * us / 360)

    def test_act_act_isda_across_a_leap_year_end(self):
        for a, b in (("2027-12-15", "2028-01-15"), ("2028-02-28", "2028-03-01"), ("2028-12-31", "2029-01-01"), ("2027-01-01", "2029-01-01")):
            with self.subTest(a=a, b=b):
                want = per_day_act(a, b, lambda d: F(631), lambda d: F("0.05"), leap_denom)
                self.assertEqual(F(self.acc(a, b, "ACT/ACT-ISDA")["payments"][0]["amount"]), want)
        # by hand: 2027-12-15 -> 2028-01-15 = 17/365 + 14/366
        self.assertEqual(T.year_fraction(datetime.date(2027, 12, 15), datetime.date(2028, 1, 15), "ACT/ACT-ISDA"), F(17, 365) + F(14, 366))

    def test_rate_change_and_principal_changes_per_day_reference(self):
        # principal 100 from 2028-02-01; +50 drawn 2028-02-20; -120 repaid 2028-03-10; rate 6% then 9% from 2028-03-01; end 2028-03-31
        changes = [("2028-02-20", F(50), "D", "DRAW"), ("2028-03-10", F(-120), "R", "REPAY")]
        rates = [{"from": "2028-02-01", "rate": "0.06"}, {"from": "2028-03-01", "rate": "0.09"}]
        p_at = lambda d: F(100) + (50 if d >= datetime.date(2028, 2, 20) else 0) - (120 if d >= datetime.date(2028, 3, 10) else 0)  # noqa: E731
        r_at = lambda d: F("0.09") if d >= datetime.date(2028, 3, 1) else F("0.06")  # noqa: E731
        for dc, den in (("ACT/365F", 365), ("ACT/360", 360), ("ACT/ACT-ISDA", leap_denom)):
            with self.subTest(dc=dc):
                res = self.acc("2028-02-01", "2028-03-31", dc, p0="100", changes=changes, rates=rates, pays=["2028-02-29", "2028-03-31"])
                want = per_day_act("2028-02-01", "2028-03-31", p_at, r_at, den)
                self.assertEqual(F(res["total"]), want)
                first = per_day_act("2028-02-01", "2028-02-29", p_at, r_at, den)
                self.assertEqual([F(p["amount"]) for p in res["payments"]], [first, want - first])
                self.assertEqual(F(res["accrued_unpaid_at_end"]), 0)
        # by hand, ACT/365F: 19 d x 100 x 6% + 10 d x 150 x 6% (02-20..02-29, leap day included) + 9 d x 150 x 9% + 21 d x 30 x 9% (59 days)
        hand = (F(19 * 100) * F("0.06") + F(10 * 150) * F("0.06") + F(9 * 150) * F("0.09") + F(21 * 30) * F("0.09")) / 365
        self.assertEqual(F(self.acc("2028-02-01", "2028-03-31", "ACT/365F", p0="100", changes=changes, rates=rates)["total"]), hand)

    def test_accrued_not_yet_due(self):
        # pay date 2028-03-01 only; accrual to 2028-03-31 (ACT/360): 30 days after the pay date stay accrued, not due
        res = self.acc("2028-02-01", "2028-03-31", "ACT/360", p0="360", pays=["2028-03-01"])
        self.assertEqual(F(res["payments"][0]["amount"]), F(360) * F("0.05") * 29 / 360)
        self.assertEqual(F(res["accrued_unpaid_at_end"]), F(360) * F("0.05") * 30 / 360)

    def test_rate_must_cover_the_start_and_acceleration_is_a_stated_limit(self):
        with self.assertRaises(DeltaRefusal):
            self.acc("2028-01-01", "2028-02-01", "ACT/365F", rates=[{"from": "2028-01-02", "rate": "0.05"}])
        with self.assertRaises(DeltaRefusal):
            self.acc("2028-01-01", "2028-02-01", "ACT/365F", rates=[{"from": "2028-01-01", "rate": "-0.01"}])
        p = FP._base("R03-50 wf loan", opening={"as_of": D_(1), "pools": [FP._pool("10")]}, facilities=[FP._fac(capacity="100")], actions=[FP._draw("D1", 3, "40")], obligations=[FP._ob("O2", 31, "40")])
        res = T.run(p, {"schema": T.SCHEMA2, "basis": "ASSUMPTION", "instruments": {"L": {"obligations": ["O2"], "principal_source": {"facility": "F"}}}})
        self.assertIn("interest is computed on the plan's stated principal timeline; an acceleration does not recompute it", res["limits"])


# ------------------------------------------------------------------ dilution (cash / cashless warrants, fraction rules, conversions)
def wr(**kw):
    return dict({"warrants": "7", "shares_per_warrant": "1", "strike": "1", "opening_shares": "1000", "expiry": "2027-12-31", "exercise_date": "2027-06-30", "method": "BOTH", "prices": ["3"]}, **kw)


class Dilution(unittest.TestCase):
    def row(self, res, m):
        return next(r for r in res["rows"] if r["method"] == m)

    def test_cashless_fraction_rules(self):
        # cashless single = 7 x 1 x (3 - 1) / 3 = 14/3 = 4 2/3
        single = F(7) * 1 * (3 - 1) / 3
        un = self.row(W.warrant(wr()), "CASHLESS")
        self.assertEqual((un["state"], un["new_shares"], un["detail"]["blocked_by"]), ("UNRESOLVED", None, "FRACTION_POLICY"))     # never 0
        fl = self.row(W.warrant(wr(fraction_policy={"rule": "FLOOR"})), "CASHLESS")
        self.assertEqual((F(fl["new_shares"]), F(fl["detail"]["fraction"])), (F(4), single - 4))
        self.assertEqual(F(fl["denominators"]["new_vs_after"]), F(4, 1004))
        cil = self.row(W.warrant(wr(fraction_policy={"rule": "CASH_IN_LIEU", "reference_price": "3"})), "CASHLESS")
        self.assertEqual((F(cil["new_shares"]), F(cil["cash"])), (F(4), -(single - 4) * 3))                                     # 2/3 x 3 = 2 paid out
        nop = self.row(W.warrant(wr(fraction_policy={"rule": "CASH_IN_LIEU"})), "CASHLESS")
        self.assertEqual((nop["state"], nop["detail"]["blocked_by"]), ("UNRESOLVED", "CASH_IN_LIEU_PRICE"))
        cash = self.row(W.warrant(wr()), "CASH")
        self.assertEqual((F(cash["new_shares"]), F(cash["cash"])), (F(7), F(7)))                                              # 7 x 1 x strike 1

    def test_not_exercised_expired_and_half_share_warrants(self):
        self.assertEqual({r["state"] for r in W.warrant(wr(prices=["1", "0.5"]))["rows"]}, {"NOT_EXERCISED"})                 # price <= strike
        self.assertEqual({r["state"] for r in W.warrant(wr(exercise_date="2028-01-01"))["rows"]}, {"EXPIRED"})
        r = W.warrant(wr(warrants="9", shares_per_warrant="0.5", strike="2", prices=["5"], fraction_policy={"rule": "FLOOR"}))
        # cash: 9 x 0.5 = 4.5 shares; cashless: 4.5 x 3/5 = 2.7 -> 2
        # R03-51 xd (XD-WARR-03) supersedes the R03-50 expectation here (4.5 shares and 9 received: a fraction of a share issued although the
        # stated fraction rule is FLOOR): the stated rule applies to a cash exercise too -> 4 whole shares, the strike paid for them: 4 x 2 = 8
        self.assertEqual((F(self.row(r, "CASH")["new_shares"]), F(self.row(r, "CASH")["cash"])), (F(4), F(8)))
        self.assertEqual(F(self.row(r, "CASHLESS")["new_shares"]), F(2)); self.assertEqual(F(self.row(r, "CASHLESS")["detail"]["exact_single"]), F(27, 10))

    def test_reading_reconciliation_cash_per_share(self):
        t = {"schema": W.DTERMS_SCHEMA, "basis": "ASSUMPTION", "opening_shares": "1000", "cash_before": "50", "prices": ["3"],
             "instruments": [dict(kind="WARRANT", id="W1", warrants="7", shares_per_warrant="1", strike="1", expiry="2027-12-31", exercise_date="2027-06-30", method="BOTH",
                                  fraction_policy={"rule": "CASH_IN_LIEU", "reference_price": "3"})]}
        rd = W.reading(t)
        c = next(r for r in rd["rows"] if r["method"] == "CASH")["reconciliation"]; cl = next(r for r in rd["rows"] if r["method"] == "CASHLESS")["reconciliation"]
        self.assertEqual((F(c["cash_after"]), F(c["cash_per_share_after"])), (F(57), F(57, 1007)))                           # 50 + 7 x 1; 1000 + 7
        self.assertEqual((F(cl["cash_out"]), F(cl["cash_after"]), F(cl["cash_per_share_after"])), (F(2), F(48), F(48, 1004)))   # 2 paid in lieu
        self.assertEqual(F(c["cash_per_share_before"]), F(50, 1000))

    def test_variable_conversion_floor_and_cap(self):
        # principal 100, discount 20%: ref 4 -> 3.2 (100/3.2 = 31.25); floor 3.5 binds -> 100/3.5 = 200/7; cap 2.5 binds at ref 5 (4 -> 2.5) -> 40
        base = {"principal": "100", "discount": "0.2", "opening_shares": "500", "fraction_policy": {"rule": "FLOOR"}}
        r = W.variable_conversion(dict(base, reference_prices=["4"]))["rows"][0]
        self.assertEqual((F(r["conversion_price"]), F(r["exact_single"]), F(r["new_shares"])), (F("3.2"), F("31.25"), F(31)))
        r = W.variable_conversion(dict(base, reference_prices=["4"], floor_price="3.5"))["rows"][0]
        self.assertEqual((F(r["conversion_price"]), r["bound"], F(r["exact_single"]), F(r["new_shares"])), (F("3.5"), "FLOOR", F(200, 7), F(28)))
        r = W.variable_conversion(dict(base, reference_prices=["5"], cap_price="2.5"))["rows"][0]
        self.assertEqual((F(r["conversion_price"]), r["bound"], F(r["new_shares"])), (F("2.5"), "CAP", F(40)))
        self.assertEqual(W.variable_conversion(dict(base, floor_price="3.5", reference_prices=["4"]))["maximum_shares"], "200/7")


# ------------------------------------------------------------------ rounding (positive amounts; negatives in test_v10_r0350_wf_round_negative)
class Rounding(unittest.TestCase):
    def test_against_decimal_many_places(self):
        modes = {"HALF_UP": ROUND_HALF_UP, "HALF_EVEN": ROUND_HALF_EVEN, "DOWN": ROUND_DOWN}
        for amt in ["0.125", "0.135", "2.5", "3.5", "1234.56785", "0.0000005", "999.9995", "7"]:
            for places in (0, 1, 2, 3, 6):
                for m, dm in modes.items():
                    with self.subTest(amt=amt, places=places, m=m):
                        want = Decimal(amt).quantize(Decimal(1).scaleb(-places), rounding=dm)
                        s_, exact = T.round_amount(F(amt), {"places": places, "rule": m})
                        self.assertEqual((F(s_), exact), (F(want), F(want) == F(amt)))

    def test_fractions_without_a_decimal_form(self):
        # 2/3 to 4 places: 0.6667 (HALF_UP / HALF_EVEN), 0.6666 (DOWN); 1/8 has a finite form, 1/3 has none without a rule
        self.assertEqual(T.round_amount(F(2, 3), {"places": 4, "rule": "HALF_EVEN"}), ("0.6667", False))
        self.assertEqual(T.round_amount(F(2, 3), {"places": 4, "rule": "DOWN"}), ("0.6666", False))
        self.assertEqual(T.round_amount(F(1, 8), None), ("0.125", True)); self.assertEqual(T.round_amount(F(1, 3), None), (None, False))


# ------------------------------------------------------------------ timing (fresh: fractional amounts and exact equality on the same day)
class Timing(unittest.TestCase):
    def test_fractional_and_equal_amounts(self):
        for b, r, y, day in (("0.5", "0.25", "0.75", 10), ("0.5", "0.25", "0.75", 9), ("0.5", "0.25", "0.76", 9), ("0", "3", "3", 10), ("2.5", "0", "2.5", 11), ("0.01", "100", "100.02", 9)):
            with self.subTest(b=b, r=r, y=y, day=day):
                p = FP._base("R03-50 wf timing", opening={"as_of": D_(1), "pools": [FP._pool(b)]}, obligations=[FP._ob("P", 10, y)])
                p["receipts"] = [dict(id="R", amount=r, date=D_(day), origin="ASSUMPTION", permitted_uses="ANY")]
                B, R_, Y = F(b), F(r), F(y)
                want = "PAID" if B >= Y or (day < 10 and B + R_ >= Y) else "ORDER_DEPENDENT" if day == 10 and B + R_ >= Y else "SHORT_WHEN_DUE"
                self.assertEqual(FP.run(p)["obligation_states"]["P"], want)


if __name__ == "__main__":
    unittest.main()
