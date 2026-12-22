"""R03-48 wf (order s11, SUP-R0343-05): stated debt terms as counterfactual readings (yuclaw.debt-terms/1). FICTIONAL figures (USD millions,
December 2026). Worker check (Claude), not independent. All NEW: the module does not exist on 30f57341 (evidence wf/before_30f57341_debt.txt).

Expected values are reference arithmetic written in each test (running balances by hand), never product output."""
import html as _html
import re
import unittest
from fractions import Fraction as Fr

from v9.delta import debtterms as DT, fplan as FP
from v9.delta.contracts import DeltaRefusal

E0 = FP.E0


def rcpt(i, day, amount):
    return {"id": i, "date": FP._d(day), "amount": amount, "pool": "ops", "entity": E0, "permitted_uses": FP.ANY, "label": f"Receipt {i}", "origin": "ASSUMPTION", "timing": "CONFIRMED"}


def two_loans(opening="60"):
    # opening 60; A1 10 on 5; +30 on 6; A2 50 on 20; +70 on 22; B1 60 on 25.  Running: 50, 80, 30, 100, 40 -> all paid, lowest 30.
    return FP._base("R03-48 wf debt", opening={"as_of": FP._d(1), "pools": [FP._pool(opening)]},
                    obligations=[FP._ob("A1", 5, "10"), FP._ob("A2", 20, "50"), FP._ob("B1", 25, "60")], receipts=[rcpt("R30", 6, "30"), rcpt("R70", 22, "70")])


def terms(**kw):
    return dict({"schema": DT.SCHEMA, "basis": "ASSUMPTION", "instruments": {"A": {"obligations": ["A1", "A2"]}, "B": {"obligations": ["B1"]}},
                 "triggers": [{"id": "EV", "instrument": "A", "on": {"kind": "STATED_EVENT", "date": FP._d(10), "state": "TRUE"}, "accelerates": True}],
                 "windows": [[FP._d(1), FP._d(15)], [FP._d(16), FP._d(31)]]}, **kw)


class Acceleration(unittest.TestCase):
    def test_plan_unchanged(self):
        p = two_loans(); r = FP.run(p)
        self.assertEqual(set(r["obligation_states"].values()), {"PAID"})
        res = DT.run(p, terms())
        self.assertEqual(res["plan"]["result_digest"], r["result_digest"]); self.assertIsNone(res["plan"]["first_shortfall"])

    def test_event_that_does_not_propagate(self):
        # A accelerated on 10: A2 50 moves from 20 to 10. Running: 50, 80, 10 -> 30, 22 -> 100, 25 B1 60 -> 40: all paid.
        c = DT.run(two_loans(), terms())["counterfactuals"][0]
        self.assertEqual(c["moved"], [{"id": "A2", "from": FP._d(20), "to": FP._d(10)}])
        self.assertEqual(set(c["obligation_states"].values()), {"PAID"}); self.assertEqual(list(c["accelerated"]), ["A"])

    def test_event_that_propagates_by_cross_default(self):
        # A and B both accelerate on 10: A2 50 + B1 60 = 110 due on 10 against 80 -> at least one is not paid; first shortfall on 10.
        c = DT.run(two_loans(), terms(cross_default=[{"from": "A", "to": "B"}]))["counterfactuals"][0]
        self.assertEqual(sorted(c["accelerated"]), ["A", "B"]); self.assertEqual(c["accelerated"]["B"]["path"], ["EV", "A", "B"])
        self.assertGreater(Fr(50) + 60, Fr(60) - 10 + 30)
        self.assertEqual(c["first_shortfall"]["date"], FP._d(10))
        self.assertNotEqual({c["obligation_states"]["A2"], c["obligation_states"]["B1"]}, {"PAID"})
        self.assertEqual(sorted((m["id"], m["to"]) for m in c["moved"]), [("A2", FP._d(10)), ("B1", FP._d(10))])

    def test_principal_never_at_both_dates(self):
        c = DT.run(two_loans(), terms(cross_default=[{"from": "A", "to": "B"}]))["counterfactuals"][0]
        b = {(x["window"], x["currency"]): Fr(x["amount"]) for x in c["buckets"]}
        self.assertEqual(b, {(f"{FP._d(1)}..{FP._d(15)}", "USD"): Fr(10 + 50 + 60)})      # nothing left in the later window
        base = {(x["window"]): Fr(x["amount"]) for x in DT.run(two_loans(), terms())["buckets"]["plan"]}
        self.assertEqual(base, {f"{FP._d(1)}..{FP._d(15)}": Fr(10), f"{FP._d(16)}..{FP._d(31)}": Fr(50 + 60)})

    def test_circular_links(self):
        c = DT.run(two_loans(), terms(cross_default=[{"from": "A", "to": "B"}, {"from": "B", "to": "A"}]))["counterfactuals"][0]
        self.assertEqual(sorted(c["accelerated"]), ["A", "B"]); self.assertTrue(c["circular_links"])
        self.assertEqual(sorted(m["id"] for m in c["moved"]), ["A2", "B1"])                 # each once

    def test_cure_and_no_cure(self):
        t = terms(cross_default=[{"from": "A", "to": "B"}]); t["triggers"][0]["cure"] = {"state": "UNKNOWN"}
        res = DT.run(two_loans(), t)
        by = {c["choices"]["cure:EV"]: c for c in res["counterfactuals"]}
        self.assertEqual(set(by["CURED"]["obligation_states"].values()), {"PAID"}); self.assertEqual(by["CURED"]["moved"], [])
        self.assertEqual(by["NOT_CURED"]["first_shortfall"]["date"], FP._d(10)); self.assertIn("cure:EV", res["unknown"])


class MissedPaymentGraceMinimumCashConditionalDraw(unittest.TestCase):
    def grace_plan(self):
        # opening 5; A1 10 on 5 -> paid 5, short 5 when due; +30 on 6 -> 30; A2 20 on 20 -> paid, 10 left.
        return FP._base("R03-48 wf grace", opening={"as_of": FP._d(1), "pools": [FP._pool("5")]}, obligations=[FP._ob("A1", 5, "10"), FP._ob("A2", 20, "20")], receipts=[rcpt("R30", 6, "30")])

    def test_grace_shifted_obligation(self):
        t = {"schema": DT.SCHEMA, "basis": "ASSUMPTION", "instruments": {"A": {"obligations": ["A1", "A2"]}},
             "triggers": [{"id": "MP", "instrument": "A", "on": {"kind": "MISSED_PAYMENT", "obligation": "A1"}, "accelerates": True, "grace_days": 0}]}
        res = DT.run(self.grace_plan(), t)
        self.assertEqual(res["observed_missed_payments"], ["A1"]); self.assertEqual(res["counterfactuals"][0]["triggers"]["MP"]["reason"], "MISSED_PAYMENT")
        t["triggers"][0]["grace_days"] = 2                                                  # 10 due on 7 against 5 + 30 = 35: paid within grace
        self.assertEqual(DT.run(self.grace_plan(), t)["counterfactuals"][0]["triggers"]["MP"]["reason"], "CURED_IN_GRACE")

    def test_minimum_cash_breach_is_not_a_missed_payment(self):
        t = terms(triggers=[{"id": "MC", "instrument": "A", "on": {"kind": "MIN_CASH", "amount": "40"}, "accelerates": False}])
        res = DT.run(two_loans(), t); c = res["counterfactuals"][0]
        self.assertEqual(c["reserve_breaches"], [{"trigger": "MC", "date": FP._d(20), "cash_after": str(80 - 50), "minimum": "40"}])     # 80 - 50 = 30 < 40 on the 20th
        self.assertEqual(res["observed_missed_payments"], []); self.assertEqual(set(c["obligation_states"].values()), {"PAID"})
        self.assertEqual(res["covenant_headroom_min_cash"], {"MC": str(Fr(30) - 40)})

    def test_conditional_draw_unusable_after_covenant_event(self):
        # opening 10; draw 50 on 9 (facility 50) available unless COV occurs (unknown); P 40 on 10. Draw: 60 - 40 = 20 paid; without: 10 - 40 short 30.
        p = FP._base("R03-48 wf cond", opening={"as_of": FP._d(1), "pools": [FP._pool("10")]}, obligations=[FP._ob("P", 10, "40")], facilities=[FP._fac("F", capacity="50")], actions=[FP._draw("D", 9, "50")])
        t = {"schema": DT.SCHEMA, "basis": "ASSUMPTION", "instruments": {"L": {"obligations": ["P"]}},
             "triggers": [{"id": "COV", "instrument": "L", "on": {"kind": "STATED_EVENT", "date": FP._d(8), "state": "UNKNOWN"}, "accelerates": False}],
             "conditional_draws": [{"action": "D", "unless_trigger": "COV"}]}
        res = DT.run(p, t); by = {c["choices"]["event:COV"]: c for c in res["counterfactuals"]}
        self.assertEqual(by["FALSE"]["obligation_states"], {"P": "PAID"}); self.assertEqual(by["TRUE"]["obligation_states"], {"P": "SHORT_WHEN_DUE"})
        self.assertEqual(by["TRUE"]["draws_removed"], [{"action": "D", "trigger": "COV"}]); self.assertIn("event:COV", res["unknown"])
        self.assertEqual(res["buckets"]["conditional_funding"], [{"action": "D", "unless_trigger": "COV", "amount": "50"}])

    def test_refusals(self):
        p = two_loans()
        for bad in (terms(basis="SOURCE"), terms(instruments={"A": {"obligations": ["A1", "ZZ"]}}), terms(instruments={"A": {"obligations": ["A1"]}, "B": {"obligations": ["A1"]}}),
                    terms(cross_default=[{"from": "A", "to": "A"}]), terms(triggers=[{"id": "X", "instrument": "A", "on": {"kind": "RUMOUR"}}])):
            with self.assertRaises(DeltaRefusal) as ex:
                DT.run(p, bad)
            self.assertEqual(ex.exception.code, "DEBT_TERMS_INPUT")


class Rendering(unittest.TestCase):
    def test_en_fr(self):
        res = DT.run(two_loans(), terms(cross_default=[{"from": "A", "to": "B"}]))
        vis = lambda h: re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", h)))  # noqa: E731
        en, fr = vis(DT.html(res, "en", esc=_html.escape)), vis(DT.html(res, "fr", esc=_html.escape))
        for w in ("The plan itself, its answer and its fingerprint are unchanged", f"A2 moved from {FP._d(20)} to {FP._d(10)} (not counted twice).", f"B accelerated on {FP._d(10)}, read as taking effect that day (path: EV → A → B)."):      # R03-52 xd (XD-ACC-05): wording superseded
            self.assertIn(w, en)
        for w in ("Le plan, sa réponse et son empreinte sont inchangés", f"A2 déplacé du {FP._d(20)} au {FP._d(10)} (compté une seule fois).", "chemin : EV → A → B"):
            self.assertIn(w, fr)
        self.assertNotIn("result_digest", en + fr)
        self.assertNotIn("DAY_SHORTFALL_PRIORITY_UNKNOWN", en + fr)                                    # R03-52 xd: a state in words, never its code


if __name__ == "__main__":
    unittest.main()
