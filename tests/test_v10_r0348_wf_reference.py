"""R03-48 wf (order s08, s10, s12): the reference cases traced through the funding-plan engine, the payment calendar, the risk scan, the plan
comparison and the rendered EN/FR pages. FICTIONAL figures only; throwaway temp folders. Worker check (Claude), not independent.

Expected values are written here with fractions.Fraction / int (no product call computes an expected value); the same values were written
first in the evidence file reference_r0348_wf.py.

Which tests fail on the baseline 30f57341 (evidence wf/before_30f57341_reference.txt) and which pin already-correct behaviour:
* PIN (already correct on 30f57341): same-day 4+2 / 4+6 / 4+0.01 (R0345-ZD-T10-PLAN no longer reproduces: R03-47 fixed it), the mandatory
  release example, the put short 10 in its own window, the 7 CAD exact verdicts on /1-/3 and the 3/1.7 refusal.
* NEW (fail on 30f57341): XF1-PAYCAL-ACCT-CCY-01 page headline ("Every payment is met" was shown for a CAD opening counted as USD 7 while the
  converted answer is short 0.005); the opt-in payment-calendar/4 conversion of an account opening; the share denominators (25 % of the count
  before, 20 % of the count after) and the cash-per-share line."""
import html as _html
import json
import pathlib
import re
import tempfile
import unittest
from fractions import Fraction as Fr

from v9.delta import contracts as C, desk as K, financing as FI, financing_view as FIV, fplan as FP, fxdisclose as FXD, paycal as PC
from v9.delta import practice as PR, project_view2 as PV2, research as R, riskscan as RS, rproject as P
from v9.delta.contracts import DeltaRefusal


def vis(h):
    h = h[1] if isinstance(h, tuple) else h
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", h.decode() if isinstance(h, bytes) else h)))


def ref_day(opening, receipt, due):
    """Independent reference: one account, one receipt and one payment on the same day, both orders."""
    o, r, d = Fr(opening), Fr(receipt), Fr(due)
    pf = d - min(o, d)                  # payment first
    rf = d - min(o + r, d)              # receipt first
    return {"PAYMENTS_FIRST": pf, "RECEIPTS_FIRST": rf}


def day_plan(receipt):
    return dict(schema=FP.SCHEMA, semantics=FP.NEW_DRAFT_SEMANTICS, money_unit="USD millions", entity="Synthetic", currency="USD",
                opening=dict(as_of="2027-01-01", pools=[dict(key="B", amount="4", permitted_uses="ANY")]),
                obligations=[dict(id="D", amount="10", origin="ASSUMPTION", use="debt", date="2027-01-06")],
                receipts=[dict(id="R", amount=str(receipt), date="2027-01-06", origin="ASSUMPTION", permitted_uses="ANY")],
                actions=[], instruments=[], facilities=[], horizon_end="2027-01-31")


def day_cal(receipt):
    return {"schema": PC.SCHEMA_EXACT, "currency": "USD", "unit": "USD millions", "fictional": True, "label": "FICTIONAL same day",
            "accounts": [{"key": "ops", "opening": "4", "allowed_uses": ["debt"], "restriction_basis": "SCENARIO_POLICY"}],
            "items": [{"id": "R", "kind": "receipt", "status": "ASSUMED", "amount": str(receipt), "account": "ops", "date": "2027-01-06", "label": "receipt"},
                      {"id": "D", "kind": "payment", "status": "ASSUMED", "amount": "10", "use": "debt", "date": "2027-01-06", "label": "debt"}]}


def workspace(t):
    o = PR.init(pathlib.Path(t) / "w"); d = K.Desk(o["desk"]); st = R.ResearchStore(d.root)
    pid = P.create(d, name="wf", question="q", cutoff="2026-12-31")["id"]
    return d, st, pid


def saved_calendar(d, st, pid, cal):
    rec = PC.save(d, cal, name="wf", project=pid)
    P.add_member(d, st.get(pid), {"kind": "SCHEDULE", "id": rec["id"], "rev": rec["revision"], "label": "wf"})
    return rec


class SameDayFullPayment(unittest.TestCase):
    """PIN. Full payment on time has one meaning: paid in full in every tested order. A partial receipt changes the unpaid amount only."""

    CASES = ((2, "SHORT_WHEN_DUE", "FAILS", "NOT_PAID"), (Fr(1, 100), "SHORT_WHEN_DUE", "FAILS", "NOT_PAID"), (5, "SHORT_WHEN_DUE", "FAILS", "NOT_PAID"),
             (6, "ORDER_DEPENDENT", "DEPENDS_ON_SAME_DAY_ORDER", "ORDER_DEPENDENT"), (7, "ORDER_DEPENDENT", "DEPENDS_ON_SAME_DAY_ORDER", "ORDER_DEPENDENT"))

    def test_plan_and_calendar_agree_with_the_reference(self):
        for rc, plan_state, cal_status, pay_state in self.CASES:
            ref = ref_day(4, rc, 10); rs = format(rc.numerator / rc.denominator if isinstance(rc, Fr) else rc, "g") if not isinstance(rc, Fr) else "0.01"
            with self.subTest(receipt=rs):
                full_somewhere = any(v == 0 for v in ref.values())
                self.assertEqual(plan_state == "ORDER_DEPENDENT", full_somewhere)
                res = FP.run(day_plan(rs))
                self.assertEqual(res["obligation_states"]["D"], plan_state)
                got = {s_["order"]: Fr(next(o for o in s_["outcomes"]["obligations"] if o["id"] == "D")["unpaid"]) for s_ in res["scenarios"]}
                self.assertEqual(got, ref)
                cal = day_cal(rs); r = PC.run(cal)
                self.assertEqual(r["status"], cal_status)
                self.assertEqual({o: -Fr(v["slack"]) if Fr(v["slack"]) < 0 else Fr(0) for o, v in r["by_order"].items()}, ref)
                po = PC.payment_outcomes(cal)["payments"][0]
                self.assertEqual(po["state"], pay_state)
                self.assertEqual(sorted(Fr(v) for v in po["unpaid"]), sorted(set(ref.values())))

    def test_both_concrete_orders_are_named_on_the_plan_page(self):
        for lang, words in (("en", ("Kind of answer: depends on the same-day order",)), ("fr", ("ordre le même jour",))):
            h = vis(__import__("v9.delta.funding_view", fromlist=["x"]).result_html(lang, FP.run(day_plan(6)), day_plan(6)))
            for w_ in words:
                self.assertIn(w_, h)

    def test_comparison_withholds_a_varying_partial_amount(self):
        cmp_ = FP.compare([day_plan(2), day_plan(6)])
        a, b = (c_["per_obligation"]["D"] for c_ in cmp_["columns"])
        self.assertEqual((a["state"], a["unpaid"]), ("SHORT_WHEN_DUE", None))          # short in every order; the unpaid amount varies (6 or 4)
        self.assertEqual((b["state"], b["unpaid"]), ("ORDER_DEPENDENT", None))

    def test_risk_scan_severity_follows_the_meaning(self):
        sev = lambda fs: dict((f["code"], f["severity"]) for f in fs)  # noqa: E731
        self.assertEqual(sev(RS.scan_plan(day_plan(2)))["FIRST_UNMET_PAYMENT"], "HIGH")
        self.assertEqual(sev(RS.scan_plan(day_plan(6)))["FIRST_UNMET_PAYMENT"], "MEDIUM")
        self.assertEqual(sev(RS.scan_calendar(day_cal(2)))["FIRST_UNMET_PAYMENT"], "HIGH")


class MandatoryExample(unittest.TestCase):
    """PIN. Release R of project cash (USD millions): margin R - 110 when the most restricted cash pays first; the put needs 110 + 80 = 190 but
    180 is the most that can be released, so it is short 10 at its own due date although a later receipt leaves the period end positive."""

    def test_margins_and_the_put_window(self):
        import sys
        sys.path.insert(0, str(pathlib.Path(__file__).parent))
        from test_v10_r0343_xd_alloc import plan as mplan
        for R_, margin in (("0", Fr(-110)), ("180", Fr(70))):
            self.assertEqual(Fr(R_) - 110, margin)
            res = FP.run(mplan(R_)); s_ = next(x for x in res["scenarios"] if x["allocation"] == "NARROWEST_FIRST" and x["order"] == "RECEIPTS_FIRST")
            debt = Fr(next(o for o in s_["outcomes"]["obligations"] if o["id"] == "DEBT")["unpaid"])
            end_usable = Fr(s_["outcomes"]["end_by_lot"][f"{FP.E0}|ANY"])
            self.assertEqual(end_usable - debt, margin)
        p = mplan("180"); p["obligations"].append(dict(FP._ob("PUT", 1, "80", use="debt"), date="2027-12-31")); p["horizon_end"] = "2028-03-31"
        p["receipts"].append({"id": "LATE", "date": "2028-01-15", "amount": "50", "pool": "ops", "entity": FP.E0, "permitted_uses": "ANY", "label": "Late", "origin": "ASSUMPTION", "timing": "CONFIRMED"})
        res = FP.run(p); s_ = next(x for x in res["scenarios"] if x["allocation"] == "NARROWEST_FIRST")
        put = next(o for o in s_["outcomes"]["obligations"] if o["id"] == "PUT")
        self.assertEqual(Fr(put["unpaid"]), Fr(110) + 80 - 180)                       # short 10 in its window
        self.assertEqual(Fr(s_["outcomes"]["end_by_lot"][f"{FP.E0}|ANY"]), Fr(220) + 180 - 180 - 150 - 70 + 50)   # the period end is +50 nonetheless


class SevenCad(unittest.TestCase):
    """PIN (exact verdicts) for s10; the six-decimal /1 reading of 4.3750001 is the recorded ENGINE-6DP history."""

    def cal(self, rate, conv, due, schema=PC.SCHEMA_EXACT):
        return {"schema": schema, "currency": "USD", "unit": "USD", "fictional": True, "label": "FICTIONAL", "accounts": [{"key": "ops", "opening": "0", "allowed_uses": ["debt"], "restriction_basis": "SCENARIO_POLICY"}],
                "items": [{"id": "RC", "kind": "receipt", "status": "ASSUMED", "amount": "7", "account": "ops", "date": "2027-01-10", "label": "rc", "currency": "CAD", "fx": {"rate": rate, "rate_date": "2027-01-09", "rate_source": "FICTIONAL", "convention": conv}},
                          {"id": "PAY", "kind": "payment", "status": "ASSUMED", "amount": due, "use": "debt", "date": "2027-01-20", "label": "pay"}]}

    def test_exact_and_reciprocal(self):
        usd = Fr(7) / Fr(16, 10)
        self.assertEqual(usd, Fr(7) * Fr(625, 1000))
        for due in ("4.38", "4.375", "4.3750001"):
            want = usd - Fr(due)
            for rate, conv in (("1.6", "from_per_to"), ("0.625", "to_per_from")):
                for sch in (PC.SCHEMA_EXACT, PC.SCHEMA_QUOTED):
                    r = PC.run(self.cal(rate, conv, due, sch))
                    self.assertEqual((Fr(r["worst"]["slack"]), r["status"]), (want, "HOLDS" if want >= 0 else "FAILS"))
        r = PC.run(self.cal("1.6", "from_per_to", "4.3750001", PC.SCHEMA))           # ENGINE-6DP: the legacy /1 reading (history, owner choice)
        self.assertEqual((r["status"], r["worst"]["slack"]), ("HOLDS", "0"))

    def test_non_terminating_is_refused_not_rounded(self):
        q = Fr(3) / Fr(17, 10)
        self.assertEqual(q, Fr(30, 17))
        c = self.cal("1.7", "from_per_to", "1.76"); c["items"][0]["amount"] = "3"
        for sch in (PC.SCHEMA_EXACT, PC.SCHEMA_QUOTED, PC.SCHEMA_OPENING_FX):
            with self.assertRaises(DeltaRefusal) as ex:
                PC.run(dict(c, schema=sch))
            self.assertEqual(ex.exception.code, "CALC_PRECISION")


def cad_opening(schema=PC.SCHEMA_EXACT, rate=None, conv="from_per_to", due="4.38"):
    a = {"key": "cad", "label": "CAD account", "opening": "7", "currency": "CAD", "allowed_uses": ["debt"], "restriction_basis": "SCENARIO_POLICY"}
    if rate:
        a["opening_fx"] = {"rate": rate, "rate_date": "2027-01-01", "rate_source": "FICTIONAL", "convention": conv}
    return {"schema": schema, "currency": "USD", "unit": "USD", "fictional": True, "label": "FICTIONAL CAD opening", "accounts": [a],
            "items": [{"id": "PAY", "kind": "payment", "status": "ASSUMED", "amount": due, "use": "debt", "date": "2027-01-20", "label": "pay"}]}


class AccountOpeningCurrency(unittest.TestCase):
    """XF1-PAYCAL-ACCT-CCY-01. The CAD 7 opening on a USD calendar is USD 4.375 at CAD 1.6 per USD; against USD 4.38 it is short 0.005.
    Counted as USD 7 it would 'hold by 2.62', which the page used to state as its headline."""

    def test_reference(self):
        self.assertEqual(Fr(7) / Fr(16, 10) - Fr(438, 100), Fr(-5, 1000))
        self.assertEqual(Fr(7) - Fr(438, 100), Fr(262, 100))

    def test_default_reading_unchanged_and_disclosed(self):
        r = PC.run(cad_opening())                                                    # /2: the recorded reading stays (owner choice CAL-OPENING-FX)
        self.assertEqual((r["status"], r["worst"]["slack"], r["account_currency_not_converted"]["valid_answer"]), ("HOLDS", "2.62", "UNKNOWN"))

    def test_page_headline_is_not_an_answer_en_fr(self):
        with tempfile.TemporaryDirectory() as t:
            d, st, pid = workspace(t); rec = saved_calendar(d, st, pid, cad_opening())
            for lang, no, yes in (("en", "Every payment is met on these inputs.", "Not decided: the opening of cad is in another currency"),
                                  ("fr", "Chaque paiement est couvert avec ces données.", "Non tranché : l’ouverture de cad est dans une autre devise")):
                h = PV2.v_calendar(d, lang, {"pid": [pid], "sc": [rec["id"]]}, "x"); raw = (h[1] if isinstance(h, tuple) else h); raw = raw.decode() if isinstance(raw, bytes) else raw
                v = vis(raw)
                self.assertNotIn(no, v); self.assertIn(yes, v.replace(" ", " "))
                self.assertIn('data-calendar-headline="NOT_DECIDED_ACCOUNT_CURRENCY"', raw)
                self.assertIn('data-calendar-opening-fx="OFFERED"', raw)

    def test_opt_in_conversion_payment_calendar_4(self):
        usd = Fr(7) / Fr(16, 10)
        for rate, conv in (("1.6", "from_per_to"), ("0.625", "to_per_from")):
            for due in ("4.38", "4.375", "4.3750001"):
                r = PC.run(cad_opening(PC.SCHEMA_OPENING_FX, rate, conv, due))
                self.assertEqual(Fr(r["worst"]["slack"]), usd - Fr(due))
                self.assertNotIn("account_currency_not_converted", r)
                self.assertEqual(Fr(r["ledger"]["accounts"][0]["opening"]), usd)
        fu = PC.first_unmet(cad_opening(PC.SCHEMA_OPENING_FX, "1.6"))
        self.assertEqual((Fr(fu["eligible_available"]), Fr(fu["shortfall"]), Fr(fu["chronology"][0]["eligible_after"])), (usd, Fr(5, 1000), usd))
        row = FXD.conversions(cad_opening(PC.SCHEMA_OPENING_FX, "1.6"))[0]
        self.assertEqual((row["kind"], row["amount"], row["rate"], row["quoted"], row["rate_date"], Fr(row["converted"])), ("opening", "7", "1.6", "from_per_to", "2027-01-01", usd))
        self.assertEqual(FXD.input_notes(cad_opening(PC.SCHEMA_OPENING_FX, "1.6"))["account_currency_not_converted"], [])
        self.assertEqual(RS.scan_calendar(cad_opening(PC.SCHEMA_OPENING_FX, "1.6"))[0]["code"], "FIRST_UNMET_PAYMENT")

    def test_opt_in_refusals(self):
        for cal, code in ((cad_opening(PC.SCHEMA_OPENING_FX), "FX_UNAVAILABLE"), (cad_opening(PC.SCHEMA_OPENING_FX, "1.6", "sideways"), "CALENDAR_INPUT"),
                          (cad_opening(PC.SCHEMA_OPENING_FX, "0"), "FX_RATE_INVALID"), (cad_opening(PC.SCHEMA_OPENING_FX, "1.7"), "CALC_PRECISION")):
            with self.subTest(code=code), self.assertRaises(DeltaRefusal) as ex:
                PC.run(cal)
            self.assertEqual(ex.exception.code, code)
        c = cad_opening(PC.SCHEMA_OPENING_FX, "1.6"); c["items"].append({"id": "IN", "kind": "receipt", "status": "ASSUMED", "amount": "1", "account": "cad", "date": "2027-01-05", "label": "in"})
        with self.assertRaises(DeltaRefusal) as ex:                                 # a CAD-account receipt must state its own currency under /4
            PC.run(c)
        self.assertEqual(ex.exception.code, "CALENDAR_INPUT")

    def test_older_reader_refuses_and_package_declares(self):
        self.assertTrue(C.later_version("payment-calendar", "yuclaw.payment-calendar/5"))
        self.assertFalse(C.later_version("payment-calendar", PC.SCHEMA_OPENING_FX))
        older = ("yuclaw.payment-calendar/", ("yuclaw.payment-calendar/1", "yuclaw.payment-calendar/2", "yuclaw.payment-calendar/3"))   # the R03-47 registry
        self.assertTrue(PC.SCHEMA_OPENING_FX.startswith(older[0]) and PC.SCHEMA_OPENING_FX not in older[1])

    def test_form_saves_a_new_revision_and_keeps_the_old_one(self):
        with tempfile.TemporaryDirectory() as t:
            d, st, pid = workspace(t); rec = saved_calendar(d, st, pid, cad_opening()); old = json.dumps(st.get(rec["id"], rec["revision"])["body"], sort_keys=True)
            form = {"pid": pid, "sc": rec["id"], "rev": str(rec["revision"]), "latest": str(rec["revision"]), "mode": "opening_fx",
                    "ofx_rate_cad": "1.6", "ofx_date_cad": "2027-01-01", "ofx_src_cad": "FICTIONAL rate", "ofx_conv_cad": "from_per_to"}
            PV2._save_calendar(d, st.get(pid), form, "en")
            new = st.history(rec["id"])[-1]
            self.assertEqual((new["revision"], new["body"]["schema"]), (rec["revision"] + 1, PC.SCHEMA_OPENING_FX))
            self.assertEqual(json.dumps(st.get(rec["id"], rec["revision"])["body"], sort_keys=True), old)
            for lang, words in (("en", ("First payment that fails", "0.005", "(account opening)", "payment-calendar/4")),
                                ("fr", ("Premier paiement non couvert", "0,005", "(ouverture du compte)", "payment-calendar/4"))):
                v = vis(PV2.v_calendar(d, lang, {"pid": [pid], "sc": [rec["id"]], "rev": [str(new["revision"])]}, "x"))
                for w_ in words:
                    self.assertIn(w_, v)
            bad = dict(form, latest=str(new["revision"]), ofx_rate_cad="")
            with self.assertRaises(DeltaRefusal) as ex:
                PV2._save_calendar(d, st.get(pid), dict(bad, rev=str(rec["revision"])), "en")
            self.assertEqual(ex.exception.code, "FX_UNAVAILABLE")
            self.assertEqual(len(st.history(rec["id"])), 2)


class ShareDenominators(unittest.TestCase):
    """s12: 100 existing + 25 new = 125; the new issue is 25 % of the count before and 20 % of the count after; cash per share can fall
    while the cash itself rises."""

    def run_cmp(self, cash="20", gross="50", price="2", items=True):
        cal = FI.fixture_calendar("F2")
        cal = dict(cal, accounts=[dict(cal["accounts"][0], opening=cash)], items=cal["items"] if items else [])
        eq = FI.fixture_alternative("F2-EQ"); T = lambda v: {"value": v, "origin": "ASSUMPTION"}  # noqa: E731
        eq["terms"] = dict(eq["terms"], gross_proceeds=T(gross), fees=T("0"), issue_price=T(price))
        alts = [eq]
        return FI.compare(cal, alts, question="q"), FIV.previews_for(alts)

    def test_100_plus_25(self):
        res, pv = self.run_cmp()
        new, old = Fr(25), Fr(100)
        self.assertEqual((old + new, new / old, new / (old + new), old / (old + new)), (Fr(125), Fr(1, 4), Fr(1, 5), Fr(4, 5)))
        d = FIV.share_denominators(res, pv)["EQ-1"]
        self.assertEqual((d["old"], d["new"], d["after"], d["new_vs_old"], d["new_vs_after"], d["retained"]), (old, new, old + new, Fr(1, 4), Fr(1, 5), Fr(4, 5)))
        en = vis(FIV.glance_html("en", res, pv)); fr = vis(FIV.glance_html("fr", res, pv)).replace(" ", " ")
        self.assertIn("25 new shares are 25 % of the 100 shares before (25/100) and 20 % of the 125 shares after (25/125); existing holders keep 80 % (100/125).", en)
        self.assertIn("25 actions nouvelles représentent 25 % des 100 actions avant (25/100) et 20 % des 125 actions après (25/125) ; les porteurs existants conservent 80 % (100/125).", fr)

    def test_cash_per_share_falls_while_cash_rises(self):
        res, pv = self.run_cmp(cash="20", gross="5", price="0.1", items=False)     # 50 new shares for 5: cash 20 -> 25, shares 100 -> 150
        base, alt = Fr(20) / 100, Fr(25) / 150
        self.assertLess(alt, base)
        d = FIV.share_denominators(res, pv)["EQ-1"]
        self.assertEqual((d["cps_base"], d["cps_alt"]), (base, alt))
        en = vis(FIV.glance_html("en", res, pv)); fr = vis(FIV.glance_html("fr", res, pv))
        self.assertIn("Cash per share is lower than the baseline even though the alternative changes the end cash by 5.", en)
        self.assertIn("La trésorerie par action est inférieure au scénario de base", fr)


class BlockedConversionIsNotACountOfZero(unittest.TestCase):
    """DC06e (NEW: fails on 30f57341, evidence wf/before_30f57341_dc06e.txt): the plan comparison carried the engine's placeholder shares
    issued 0 / after 100000000 for a BLOCKED conversion, and its difference row said 0 new shares against a plan with no conversion. The page
    already showed "not determined"; the comparison data now carries no count and names why. Columns without a blocked step are unchanged."""

    def test_comparison(self):
        import sys
        sys.path.insert(0, str(pathlib.Path(__file__).parent))
        from test_v10_r0344_ye_shares import CASES
        c = FP.compare([CASES["none"][0], CASES["dc06e_blocked"][0]])
        self.assertEqual((c["columns"][0]["shares_issued"], c["columns"][0]["shares_after"]), ("0", str(100_000_000)))
        self.assertEqual((c["columns"][1]["shares_issued"], c["columns"][1]["shares_after"]), (None, None))
        self.assertEqual(c["columns"][1]["shares_not_determined"]["conversion_status"], "CONVERSION_BLOCKED")
        self.assertEqual((c["differences_vs_first"][0]["shares_issued"], c["differences_vs_first"][0]["shares_after"]), (None, None))
        ok = FP.compare([CASES["none"][0], CASES["supported_floor"][0]])                 # floor(1000000 / 3) = 333333
        self.assertEqual(ok["differences_vs_first"][0]["shares_issued"], str(Fr(1_000_000, 3).__floor__()))
        self.assertNotIn("shares_not_determined", ok["columns"][1])
        z = FP.compare([CASES["none"][0], CASES["zero_issued"][0]])                     # a step that ran and created none IS a count of 0
        self.assertEqual(z["differences_vs_first"][0]["shares_issued"], "0")


if __name__ == "__main__":
    unittest.main()
