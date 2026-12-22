"""R03-49 wd (order 3C): saved financing terms. FICTIONAL figures (USD millions, December 2026). Worker check (Claude), not independent.
NEW on 52b950d9: fterms.py, yuclaw.debt-terms/2, yuclaw.plan-financing-terms/1 and the dilution page do not exist there
(evidence workers/wd/fails_before/TERMS_on_52b950d9.txt).

Every expected value is reference arithmetic written in the test (day counts counted by hand, exact fractions), never product output."""
import copy
import io
import json
import pathlib
import sys
import tempfile
import unittest
import zipfile
from fractions import Fraction as Fr

from v9.delta import desk as K, fplan as FP, fterms as FTM, ppackage as PP, practice as PR, research as R, rproject as P
from v9.delta.contracts import DeltaRefusal

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_v10_r0348_wf_debt_terms import rcpt, two_loans  # noqa: E402

E0 = FP.E0
D = FP._d


def repay(i, day, amount, fac="F"):
    return {"id": i, "kind": "REPAY", "facility": fac, "amount": amount, "date": D(day), "pool": "ops", "entity": E0, "label": f"Repay {amount}", "origin": "ASSUMPTION"}


def loan_plan(opening="0.2", pay_day=31):
    """Facility F (capacity 100): draw 40 on the 3rd; principal 40 repaid (obligation O2) on `pay_day`. Without interest every payment is paid."""
    return FP._base("R03-49 wd loan", opening={"as_of": D(1), "pools": [FP._pool(opening)]}, facilities=[FP._fac(capacity="100")], actions=[FP._draw("D1", 3, "40")],
                    obligations=[FP._ob("O2", pay_day, "40")])


def t2(**kw):
    return dict({"schema": FTM.SCHEMA2, "basis": "ASSUMPTION", "instruments": {"L": {"obligations": ["O2"], "principal_source": {"facility": "F"}}}}, **kw)


class DayCounts(unittest.TestCase):
    def yf(self, a, b, dc):
        from datetime import date
        return FTM.year_fraction(date.fromisoformat(a), date.fromisoformat(b), dc)

    def test_act_365_and_act_360(self):
        # 2027-01-15 -> 2027-07-15: Jan 16 + Feb 28 + Mar 31 + Apr 30 + May 31 + Jun 30 + Jul 15 = 181 days
        self.assertEqual(self.yf("2027-01-15", "2027-07-15", "ACT/365F"), Fr(181, 365))
        self.assertEqual(self.yf("2027-01-15", "2027-07-15", "ACT/360"), Fr(181, 360))

    def test_30_360_bond_basis_and_eurobond_differ_only_where_stated(self):
        # 31 Jan -> 31 Mar: D1 31->30; D2 31 and D1 30 -> 30: 30*2 = 60 -> 1/6 (both conventions)
        self.assertEqual(self.yf("2027-01-31", "2027-03-31", "30/360"), Fr(60, 360))
        self.assertEqual(self.yf("2027-01-31", "2027-03-31", "30E/360"), Fr(60, 360))
        # 15 Jan -> 31 Mar: bond basis keeps D2 = 31 (D1 = 15): 60 + 16 = 76; Eurobond sets D2 = 30: 60 + 15 = 75
        self.assertEqual(self.yf("2027-01-15", "2027-03-31", "30/360"), Fr(76, 360))
        self.assertEqual(self.yf("2027-01-15", "2027-03-31", "30E/360"), Fr(75, 360))
        # 30 Jan -> 28 Feb: 30 + (28 - 30) = 28 (no February end-of-month adjustment in either)
        self.assertEqual(self.yf("2027-01-30", "2027-02-28", "30/360"), Fr(28, 360))

    def test_act_act_isda_splits_at_the_year_end(self):
        # 1 Dec 2027 -> 1 Mar 2028: 31 days of 2027 (/365) + 31 Jan + 29 Feb = 60 days of leap 2028 (/366)
        self.assertEqual(self.yf("2027-12-01", "2028-03-01", "ACT/ACT-ISDA"), Fr(31, 365) + Fr(60, 366))

    def test_unknown_day_count_refused(self):
        with self.assertRaises(DeltaRefusal):
            self.yf("2027-01-01", "2027-02-01", "BUS/252")


class Accrual(unittest.TestCase):
    def test_30_360_quarter_on_a_round_principal(self):
        # 1,000,000 x 6 % x 60/360 = 10,000 exactly
        a = FTM.accrue(start="2027-01-31", end="2027-03-31", principal_start=Fr(1000000), principal_changes=[], rates=[{"from": "2027-01-31", "rate": "0.06"}], day_count="30/360", pay_dates=["2027-03-31"])
        self.assertEqual(a["payments"], [{"date": "2027-03-31", "period": ["2027-01-31", "2027-03-31"], "amount": "10000"}])
        self.assertEqual(a["accrued_unpaid_at_end"], "0")

    def test_staged_draws_partial_repayment_and_a_rate_change(self):
        # F: draw 40 on the 3rd, repay 10 on the 20th; 8 % from the 1st, 10 % from the 15th; ACT/365F; paid on the 15th and the 31st.
        #   1-3: 0;  3-15: 40 x 0.08 x 12/365 = 38.4/365 = 192/1825;  15-20: 40 x 0.10 x 5/365 = 20/365 = 4/73;  20-31: 30 x 0.10 x 11/365 = 33/365
        p = loan_plan("5"); p["actions"].append(repay("RP", 20, "10")); p["obligations"] = [FP._ob("O2", 31, "30")]
        it = {"day_count": "ACT/365F", "rates": [{"from": D(1), "rate": "0.08"}, {"from": D(15), "rate": "0.10"}], "start": D(1), "end": D(31), "pay_dates": [D(15), D(31)]}
        res = FTM.run(p, t2(instruments={"L": {"obligations": ["O2"], "principal_source": {"facility": "F"}, "interest": it}}))
        acc = res["interest"]["L"]["interest"]["accrual"]
        self.assertEqual([(x["from"], x["to"], x["principal"], Fr(x["interest"].split("/")[0]) / (Fr(x["interest"].split("/")[1]) if "/" in x["interest"] else 1)) for x in acc["rows"]],
                         [(D(1), D(3), "0", Fr(0)), (D(3), D(15), "40", Fr(384, 3650)), (D(15), D(20), "40", Fr(20, 365)), (D(20), D(31), "30", Fr(33, 365))])
        self.assertEqual([x["amount"] for x in acc["payments"]], ["192/1825", "53/365"])          # 20/365 + 33/365 = 53/365
        dv = res["interest"]["L"]["drawn_vs_available"]
        self.assertEqual((dv["principal_start"], dv["available_start"], [x["principal_change"] for x in dv["changes"]]), ("0", "100", ["40", "-10"]))
        self.assertEqual(res["plan"]["result_digest"], FP.run(p)["result_digest"])                        # the plan's own answer is untouched

    def test_commitment_fee_on_the_undrawn_amount(self):
        # undrawn 100 from the 1st to the 3rd, 60 from the 3rd to the 31st; 0.5 % ACT/360: 100 x 0.005 x 2/360 + 60 x 0.005 x 28/360 = (1 + 8.4)/360 = 47/1800
        res = FTM.run(loan_plan("5"), t2(instruments={"L": {"obligations": ["O2"], "principal_source": {"facility": "F"}, "commitment_fee": {"rate": "0.005", "day_count": "ACT/360"}}}))
        self.assertEqual(res["interest"]["L"]["commitment_fee"]["total"], "47/1800")

    def test_rounding_rules_by_hand(self):
        self.assertEqual(FTM.round_amount(Fr(192, 1825), {"places": 6, "rule": "HALF_EVEN"}), ("0.105205", False))       # 0.1052054794...
        self.assertEqual(FTM.round_amount(Fr(1, 8), {"places": 2, "rule": "HALF_EVEN"})[0], "0.12")                     # tie to even
        self.assertEqual(FTM.round_amount(Fr(3, 8), {"places": 2, "rule": "HALF_EVEN"})[0], "0.38")
        self.assertEqual(FTM.round_amount(Fr(1, 8), {"places": 2, "rule": "HALF_UP"})[0], "0.13")
        self.assertEqual(FTM.round_amount(Fr(1, 8), {"places": 2, "rule": "DOWN"})[0], "0.12")
        self.assertEqual(FTM.round_amount(Fr(1, 8), None), ("0.125", True))
        self.assertEqual(FTM.round_amount(Fr(1, 3), None), (None, False))                                                # no finite decimal, no rule: no number


class InterestInTheCashRun(unittest.TestCase):
    def it(self, **kw):
        return dict({"day_count": "ACT/365F", "rates": [{"from": D(1), "rate": "0.08"}], "start": D(3), "end": D(30), "pay_dates": [D(30)], "cash_run": "ADD_AS_PAYMENTS", "payment_rounding": {"places": 6, "rule": "HALF_EVEN"}}, **kw)

    def test_interest_payment_makes_the_principal_short(self):
        # cash 0.2 + 40 = 40.2. Interest 3rd -> 30th: 40 x 0.08 x 27/365 = 86.4/365 = 0.2367123... -> 0.236712, paid on the 30th: 40.2 - 0.236712 = 39.963288 < 40
        p = loan_plan(); self.assertEqual(set(FP.run(p)["obligation_states"].values()), {"PAID"})
        res = FTM.run(p, t2(instruments={"L": {"obligations": ["O2"], "principal_source": {"facility": "F"}, "interest": self.it()}}))
        self.assertEqual(res["interest"]["L"]["interest"]["accrual"]["payments"][0]["amount"], "432/1825")              # 86.4/365
        self.assertEqual(res["with_interest"]["added_payments"][0]["amount"], "0.236712")
        st = res["with_interest"]["obligation_states"]
        self.assertEqual((st["INT-L-1"], st["O2"]), ("PAID", "SHORT_WHEN_DUE")); self.assertLess(Fr("40.2") - Fr("0.236712"), 40)
        self.assertIsNone(res["plan"]["first_shortfall"])                                                              # the plan as entered still pays everything

    def test_without_a_rounding_rule_nothing_is_added(self):
        res = FTM.run(loan_plan(), t2(instruments={"L": {"obligations": ["O2"], "principal_source": {"facility": "F"}, "interest": self.it(payment_rounding=None)}}))
        self.assertIsNone(res["with_interest"]); self.assertEqual(res["interest_not_added"][0]["reason"], "INTEREST_ROUNDING_NOT_STATED")

    def test_interest_already_listed_is_never_counted_twice(self):
        p = loan_plan(); p["semantics"] = FP.SEMANTICS; p["obligations"].append(FP._ob("I0", 30, "0.2", instrument_role="INTEREST", instrument="F"))
        with self.assertRaises(DeltaRefusal) as cm:
            FTM.run(p, t2(instruments={"L": {"obligations": ["O2"], "principal_source": {"facility": "F"}, "interest": self.it()}}))
        self.assertIn("twice", str(cm.exception))

    def test_a_day_count_is_never_assumed(self):
        with self.assertRaises(DeltaRefusal):
            FTM.run(loan_plan(), t2(instruments={"L": {"obligations": ["O2"], "principal_source": {"facility": "F"}, "interest": self.it(day_count=None)}}))


class EventClasses(unittest.TestCase):
    """two_loans: opening 60; A1 10 on 5; +30 on 6; A2 50 on 20; +70 on 22; B1 60 on 25. Running 50, 80, 30, 100, 40: all paid, lowest 30 (on the 20th)."""

    def base(self, **kw):
        return dict({"schema": FTM.SCHEMA2, "basis": "ASSUMPTION", "instruments": {"A": {"obligations": ["A1", "A2"]}, "B": {"obligations": ["B1"]}}}, **kw)

    def test_covenant_notice_then_acceleration_after_the_cure_period(self):
        # minimum 40: breach on the 20th (30 < 40) -> a covenant notice, not a missed payment; cure period 3 days -> A accelerates on the 23rd;
        # A>B cross-default: B1 (25th) moves to the 23rd: cash 100 on the 22nd, 100 - 60 = 40 on the 23rd -> still paid.
        res = FTM.run(two_loans(), self.base(triggers=[{"id": "T1", "instrument": "A", "on": {"kind": "MIN_CASH", "amount": "40"}, "cure_days": 3, "accelerates": True}], cross_default=[{"from": "A", "to": "B"}]))
        ev = [(x["class"], x["date"], x.get("instrument")) for x in res["counterfactuals"][0]["events"]]
        self.assertEqual(ev, [("COVENANT_NOTICE", D(20), "A"), ("ACCELERATION", D(23), "A"), ("ACCELERATION", D(23), "B")])
        self.assertNotIn("MISSED_PAYMENT", [x["class"] for x in res["counterfactuals"][0]["events"]])
        self.assertTrue(all(x["hypothetical"] for x in res["counterfactuals"][0]["events"]))                       # assumed terms

    def test_computed_cure(self):
        # breach on the 20th (30); cash after the last row on or before the 22nd = 100 >= 40 -> CURED (no acceleration);
        # with 1 day: last row on or before the 21st is the 20th (30 < 40) -> NOT_CURED -> A accelerates on the 21st
        mk = lambda d_: self.base(triggers=[{"id": "T1", "instrument": "A", "on": {"kind": "MIN_CASH", "amount": "40"}, "cure_days": d_, "cure": {"state": "COMPUTED"}, "accelerates": True}])  # noqa: E731
        r2 = FTM.run(two_loans(), mk(2)); r1 = FTM.run(two_loans(), mk(1))
        self.assertEqual((r2["computed_cures"][0]["state"], r2["computed_cures"][0]["cash_at_test"][0]), ("CURED", "100"))
        self.assertEqual([x["class"] for x in r2["counterfactuals"][0]["events"]], ["CURED"])
        self.assertEqual((r1["computed_cures"][0]["state"], r1["computed_cures"][0]["cash_at_test"][0]), ("NOT_CURED", "30"))
        self.assertIn(("ACCELERATION", D(21)), [(x["class"], x["date"]) for x in r1["counterfactuals"][0]["events"]])

    def test_missed_payment_observed_is_not_a_covenant_event(self):
        g = FP._base("grace", opening={"as_of": D(1), "pools": [FP._pool("5")]}, obligations=[FP._ob("A1", 5, "10"), FP._ob("A2", 20, "20")], receipts=[rcpt("R30", 6, "30")])
        res = FTM.run(g, {"schema": FTM.SCHEMA2, "basis": "ASSUMPTION", "instruments": {"A": {"obligations": ["A1", "A2"]}},
                          "triggers": [{"id": "M", "instrument": "A", "on": {"kind": "MISSED_PAYMENT", "obligation": "A1"}, "accelerates": True}]})
        self.assertEqual([(x["class"], x["obligation"], x["hypothetical"]) for x in res["observed_missed_payments"]], [("MISSED_PAYMENT", "A1", False)])
        self.assertEqual([x["class"] for x in res["counterfactuals"][0]["events"]][0], "MISSED_PAYMENT")

    def test_a_cure_period_on_a_missed_payment_is_refused(self):
        with self.assertRaises(DeltaRefusal):
            FTM.run(two_loans(), self.base(triggers=[{"id": "M", "instrument": "A", "on": {"kind": "MISSED_PAYMENT", "obligation": "A1"}, "cure_days": 3}]))


class ConditionalAvailabilityConcentrationLegal(unittest.TestCase):
    def plan(self):
        # opening 10; draw 30 on the 4th; O1 35 on the 10th: with the draw 40 - 35 = 5 (paid); without it 10 < 35 (short)
        return FP._base("cond", opening={"as_of": D(1), "pools": [FP._pool("10")]}, facilities=[FP._fac(capacity="50")], actions=[FP._draw("D1", 4, "30")], obligations=[FP._ob("O1", 10, "35"), FP._ob("O2", 28, "1")])

    def test_unknown_condition_reads_both(self):
        res = FTM.run(self.plan(), {"schema": FTM.SCHEMA2, "basis": "ASSUMPTION", "instruments": {"L": {"obligations": ["O1", "O2"]}},
                                    "conditional_draws": [{"action": "D1", "available_if": {"condition": "lender consent", "state": "UNKNOWN", "basis": "ASSUMPTION"}}]})
        by = {c["choices"]["available:D1"]: c for c in res["counterfactuals"]}
        self.assertEqual(by["TRUE"]["obligation_states"]["O1"], "PAID"); self.assertEqual(by["FALSE"]["obligation_states"]["O1"], "SHORT_WHEN_DUE")
        self.assertIn("DRAW_UNAVAILABLE", [x["class"] for x in by["FALSE"]["events"]]); self.assertIn("available:D1", res["unknown"])

    def test_concentration_share_and_threshold(self):
        # O1 35 in window 1..15, O2 1 in 16..31: shares 35/36 and 1/36; threshold 0.5 flags only the first
        res = FTM.run(self.plan(), {"schema": FTM.SCHEMA2, "basis": "ASSUMPTION", "instruments": {"L": {"obligations": ["O1", "O2"]}}, "windows": [[D(1), D(15)], [D(16), D(31)]], "concentration_threshold": "0.5"})
        self.assertEqual([(b["share"], b["concentrated"]) for b in res["concentration"]["plan"]], [("35/36", True), ("1/36", False)])

    def test_legal_terms_need_a_basis_and_are_never_applied(self):
        base = {"schema": FTM.SCHEMA2, "basis": "ASSUMPTION", "instruments": {"L": {"obligations": ["O1"], "legal": [{"kind": "GUARANTEE", "text": "parent guarantee"}]}}}
        with self.assertRaises(DeltaRefusal):
            FTM.run(self.plan(), base)
        base["instruments"]["L"]["legal"][0].update(basis="SOURCE", ref="credit agreement s.9 (fictional)")
        res = FTM.run(self.plan(), base)
        self.assertEqual((res["legal_terms"][0]["applied"], res["legal_terms"][0]["ref"]), (False, "credit agreement s.9 (fictional)"))
        self.assertEqual(res["plan"]["result_digest"], FP.run(self.plan())["result_digest"])

    def test_unsupported_terms_are_named_and_explained(self):
        res = FTM.run(self.plan(), {"schema": FTM.SCHEMA2, "basis": "ASSUMPTION", "instruments": {"L": {"obligations": ["O1"]}},
                                    "unsupported": [{"term": "make whole", "basis": "ASSUMPTION"}, {"term": "mystery clause", "basis": "ASSUMPTION"}]})
        u = {x["term"]: x for x in res["unsupported_terms"]}
        self.assertEqual(u["make whole"]["known_as"], "a make-whole premium"); self.assertIsNone(u["mystery clause"]["known_as"])
        self.assertIn("never interpreted", u["mystery clause"]["explanation"]); self.assertFalse(any(x["applied"] for x in res["unsupported_terms"]))


def desk_with_plan(tmp, plan=None):
    o = PR.init(pathlib.Path(tmp) / "w"); d = K.Desk(o["desk"]); pid = P.create(d, name="R03-49 wd terms (fictional)", question="q")["id"]
    p = plan or two_loans(); rec = FP.save(d, p, FP.preview(p)["token"], project=pid)
    return d, pid, rec


DEBT = {"schema": FTM.SCHEMA2, "basis": "ASSUMPTION", "instruments": {"A": {"obligations": ["A1", "A2"]}, "B": {"obligations": ["B1"]}},
        "triggers": [{"id": "EV", "instrument": "A", "on": {"kind": "STATED_EVENT", "date": D(10), "state": "TRUE"}, "accelerates": True}], "cross_default": [{"from": "A", "to": "B"}]}


class SavedTerms(unittest.TestCase):
    def test_preview_confirm_duplicate_reopen_and_the_plan_is_unchanged(self):
        with tempfile.TemporaryDirectory() as t:
            d, pid, rec = desk_with_plan(t); before = (FP.digest(FP.plan_body(rec)), FP.run(FP.plan_body(rec))["result_digest"])
            pv = FTM.preview(d, rec, DEBT, None); self.assertIsNone(pv["target"])
            self.assertEqual(R.ResearchStore(d.root).records("NOTE"), [])                                   # a preview writes nothing
            s1 = FTM.save(d, rec, DEBT, None, pv["token"]); s2 = FTM.save(d, rec, DEBT, None, pv["token"])
            self.assertEqual((s1["id"], s1["revision"]), (s2["id"], s2["revision"])); self.assertEqual(len(R.ResearchStore(d.root).records("NOTE")), 1)
            got = FTM.saved_for(d, rec["id"]); self.assertEqual(got["body"]["debt"], DEBT)                      # reopen: the selected terms as saved
            self.assertEqual(FTM.replay(d, got)["state"], "REPRODUCED")
            again = R.ResearchStore(d.root).history(rec["id"])[-1]
            self.assertEqual((FP.digest(FP.plan_body(again)), FP.run(FP.plan_body(again))["result_digest"]), before)

    def test_stale_preview_stale_plan_and_stale_target_are_refused(self):
        with tempfile.TemporaryDirectory() as t:
            d, pid, rec = desk_with_plan(t); pv = FTM.preview(d, rec, DEBT, None)
            other = copy.deepcopy(DEBT); other["triggers"][0]["on"]["state"] = "FALSE"
            with self.assertRaises(DeltaRefusal) as cm:
                FTM.save(d, rec, other, None, pv["token"])                                               # terms changed after the preview
            self.assertEqual(cm.exception.code, "FTERMS_STALE_PREVIEW")
            s1 = FTM.save(d, rec, DEBT, None, pv["token"])
            pv2 = FTM.preview(d, rec, other, None); self.assertEqual(pv2["target"], {"id": s1["id"], "revision": 1})
            pv_old = FTM.preview(d, rec, other, None)
            s2 = FTM.save(d, rec, other, None, pv2["token"], target_rev=1); self.assertEqual((s2["id"], s2["revision"]), (s1["id"], 2))
            third = copy.deepcopy(DEBT); third["cross_default"] = []
            with self.assertRaises(DeltaRefusal) as cm:
                FTM.save(d, rec, third, None, pv_old["token"], target_rev=1)                              # someone saved revision 2 meanwhile
            self.assertEqual(cm.exception.code, "FTERMS_STALE_TARGET")
            p2 = FP.plan_body(rec); p2["obligations"][0]["amount"] = "11"
            FP.save(d, p2, FP.preview(p2, target=rec)["token"], parent=rec, project=pid)
            with self.assertRaises(DeltaRefusal) as cm:
                FTM.save(d, rec, third, None, FTM.preview(d, rec, third, None)["token"], target_rev=2)   # the plan has a newer revision
            self.assertEqual(cm.exception.code, "FTERMS_STALE_PLAN")
            self.assertEqual(FTM.staleness(d, FTM.saved_for(d, rec["id"])), {"pinned": 1, "latest": 2})

    def test_survives_a_package_replay_and_an_older_reader_refuses_it(self):
        with tempfile.TemporaryDirectory() as t:
            d, pid, rec = desk_with_plan(t); FTM.save(d, rec, DEBT, None, FTM.preview(d, rec, DEBT, None)["token"])
            data = PP.export3(d, P.get(d, pid)); z = zipfile.ZipFile(io.BytesIO(data)); man = json.loads(z.read("MANIFEST.json"))
            self.assertIn(FTM.SAVED_SCHEMA, man["required_semantics"])
            rows = [x for x in PP.verify3(data)["drafts16"]["rows"] if x.get("what") == "FINANCING_TERMS"]
            self.assertEqual([(x["state"], x["plan_version"]) for x in rows], [("REPRODUCED", "CURRENT")])
            saved = PP.SEMANTICS_IMPLEMENTED
            try:
                PP.SEMANTICS_IMPLEMENTED = tuple(s for s in saved if s != FTM.SAVED_SCHEMA)
                self.assertEqual(PP.verify3(data)["integrity"]["code"], "PACKAGE_SCHEMA_UNSUPPORTED")
            finally:
                PP.SEMANTICS_IMPLEMENTED = saved

    def test_tampered_terms_in_a_package_are_not_reproduced(self):
        with tempfile.TemporaryDirectory() as t:
            d, pid, rec = desk_with_plan(t); FTM.save(d, rec, DEBT, None, FTM.preview(d, rec, DEBT, None)["token"])
            z = zipfile.ZipFile(io.BytesIO(PP.export3(d, P.get(d, pid)))); parts = {n: json.loads(z.read(n)) for n in z.namelist()}
            note = next(r for r in parts[PP.DRAFTS16]["records"] if r["body"].get("schema") == FTM.SAVED_SCHEMA)
            note["body"]["debt"]["triggers"][0]["on"]["state"] = "FALSE"                                      # terms changed, digests kept
            for k in parts["MANIFEST.json"]["components"]:
                parts["MANIFEST.json"]["components"][k]["sha256"] = PP._sha(PP._j(parts[k]))
            bio = io.BytesIO()
            with zipfile.ZipFile(bio, "w") as zz:
                for n, o in parts.items():
                    zz.writestr(n, PP._j(o))
            rows = [x for x in PP.verify3(bio.getvalue())["drafts16"]["rows"] if x.get("what") == "FINANCING_TERMS"]
            self.assertEqual(rows[0]["state"], "NOT_REPRODUCED")

    def test_survives_a_fork(self):
        from v9.delta import pcheck as CK, pfork as PF
        with tempfile.TemporaryDirectory() as t:
            d, pid, rec = desk_with_plan(t); FTM.save(d, rec, DEBT, None, FTM.preview(d, rec, DEBT, None)["token"])
            ck, _ = CK.checkpoint_and_attach(d, P.get(d, pid), note="fork with saved terms"); fp = PF.preview(d, ck, name="fork wd")
            fr = PF.fork(d, ck, name="fork wd", token=fp["token"]); vf = PF.verify(d, fr)
            self.assertEqual(vf["state"], "PASS", [r for r in vf["rows"] if not (r["projection_equal"] and r["references_rewritten"])])
            new_plan = next(r for r in R.ResearchStore(d.root).current("FUNDING_PLAN") if r["body"].get("project") == fr["project"])
            got = FTM.saved_for(d, new_plan["id"]); self.assertIsNotNone(got)
            self.assertEqual((got["body"]["debt"], got["body"]["plan"]["id"]), (DEBT, new_plan["id"]))
            self.assertEqual(FTM.replay(d, got)["state"], "REPRODUCED")


if __name__ == "__main__":
    unittest.main()
