"""R03-43 xf1 — IR43-S1-04 (this file; the shared case notes cover S1-04/05/06) (riskscan.scan_plan). Worker check (Claude), not independent. FICTIONAL plans (lead/review/set1/probe_05).
Expected values written before the change: evidence_r0343_*/xf1/expected_values.json.
  S1-04 A: ops 5 (any use), esc 5 (capex only); Q capex 5 day 2, P debt 5 day 6. NARROWEST_FIRST pays both; WIDEST_FIRST pays Q from ops and
           leaves P unpaid 5. fcontrol: ALLOCATION_DEPENDENT. efa46508: no FIRST_UNMET_PAYMENT. Now: FIRST_UNMET_PAYMENT (MEDIUM) naming P, its
           date and the dependency (by allocation), with no unconditional unpaid amount asserted.
  S1-05 B: facility capacity 40 (= the engine's start_available: the remaining availability), outstanding 10 (already drawn); draw 35 pays P 35.
           efa46508: MATURITY_WALL gap 5 (undrawn 40 - 10 = 30). Now: no MATURITY_WALL. With capacity 30 (draw 30): wall with undrawn 30, gap 5.
  S1-06 C: P is paid only by draw D; a stated same-day edge [P, D]. efa46508: the counterfactual without D kept the edge, was refused
           (FPLAN_ORDER_UNKNOWN_REF) and dropped silently: no finding. Now: FINANCING_DEPENDENCE for D (without it P is short 35)."""
import copy
import unittest

from v9.delta import fcontrol as FC, fplan as F, riskscan as RS, riskscan_view as RV

E = "IR43 Fictional Co"


def d(n):
    return f"2026-12-{n:02d}"


def base(**kw):
    p = {"schema": F.SCHEMA, "semantics": F.SEMANTICS_V4, "fictional": True, "label": "FICTIONAL IR43 review", "money_unit": "USD millions", "currency": "USD", "share_unit": "millions of shares",
         "share_class": "common", "entity": E, "opening_shares": "100", "horizon_end": "2026-12-31", "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True},
         "operating_uses": {"included": [], "omitted": []}, "opening": {"as_of": d(1), "pools": []}, "obligations": [], "receipts": [], "facilities": [], "instruments": [], "actions": [], "ordering": {"same_day": "UNKNOWN"}}
    p.update(kw)
    return p


def pool(key, amount, uses="ANY"):
    return {"key": key, "label": key, "amount": amount, "entity": E, "currency": None, "permitted_uses": uses, "origin": "ASSUMPTION"}


def ob(i, day, amount, use="debt"):
    return {"id": i, "date": d(day), "amount": amount, "use": use, "label": f"Payment {i}", "origin": "ASSUMPTION"}


FAC = {"id": "F", "kind": "NON_REVOLVING", "capacity": "100", "outstanding": "0", "origin": "ASSUMPTION"}


def draw(i, day, gross):
    return {"id": i, "kind": "DRAW", "facility": "F", "gross": gross, "fee": {"amount": "0"}, "date": d(day), "timing": "CONFIRMED", "pool": "ops", "entity": E, "permitted_uses": "ANY", "label": f"Draw {gross}", "origin": "ASSUMPTION"}


def plan_a():
    return base(opening={"as_of": d(1), "pools": [pool("ops", "5"), pool("esc", "5", ["capex"])]}, facilities=[FAC], obligations=[ob("Q", 2, "5", use="capex"), ob("P", 6, "5")])


def plan_b(capacity="40", gross="35", due="35"):
    return base(opening={"as_of": d(1), "pools": [pool("ops", "0")]}, facilities=[dict(FAC, capacity=capacity, outstanding="10")], actions=[draw("D", 3, gross)], obligations=[ob("P", 6, due)])


def plan_c():
    return base(opening={"as_of": d(1), "pools": [pool("ops", "0")]}, facilities=[FAC], actions=[draw("D", 6, "35")], obligations=[ob("P", 6, "35")], ordering={"same_day": "UNKNOWN", "precedence": [["P", "D"]]})


def scan(p):
    return RS.scan_plan(copy.deepcopy(p))


def by_code(fs, code):
    return [f for f in fs if f["code"] == code]


class AllocationDependentFirstUnmet(unittest.TestCase):
    """IR43-S1-04."""

    def test_engine_classification(self):
        p = plan_a(); res = F.run(copy.deepcopy(p))
        self.assertEqual(res["obligation_states"]["P"], "ORDER_DEPENDENT"); self.assertEqual(FC.controlling(res, p)["classification"], "ALLOCATION_DEPENDENT")

    def test_first_unmet_payment_states_the_dependency(self):
        fu = by_code(scan(plan_a()), "FIRST_UNMET_PAYMENT")
        self.assertEqual(len(fu), 1)                                                              # efa46508: none
        f = fu[0]; b = f["basis"]
        self.assertEqual((f["severity"], b["payment"], b["date"], b["classification"], b["depends_on"]), ("MEDIUM", "P", "2026-12-06", "ALLOCATION_DEPENDENT", "ALLOCATION"))
        self.assertIsNone(b["unpaid"])                                                            # no unconditional unpaid amount
        self.assertEqual(b["by_allocation"], {"WIDEST_FIRST": {"paid": "0", "unpaid": "5"}, "NARROWEST_FIRST": {"paid": "5", "unpaid": "0"}})
        self.assertEqual((f["clears_if"]["kind"], f["clears_if"]["amount"]), ("MORE_ELIGIBLE_CASH_BY", "5"))
        self.assertFalse(by_code(scan(plan_a()), "RUNWAY_BELOW_HORIZON"))

    def test_words_en_fr(self):
        f = by_code(scan(plan_a()), "FIRST_UNMET_PAYMENT")[0]
        en = RV.describe(f, "en")["basis"]; fr = RV.describe(f, "fr")["basis"]
        self.assertIn("depends on which eligible cash pays first", en); self.assertIn("WIDEST_FIRST", en); self.assertNotIn("unpaid when due", en)
        self.assertIn("dépend de la trésorerie admissible utilisée en premier", fr); self.assertNotIn("impayés à l’échéance", fr)
        self.assertNotIn("'", fr); self.assertNotIn(" :", fr); self.assertNotIn(" ;", fr)
        rc = by_code(scan(plan_a()), "RESTRICTED_CASH_COUNTED_AS_USABLE")[0]
        self.assertIn("some tested orders or allocations only", RV.describe(rc, "en")["basis"]); self.assertIn("certains ordres ou affectations", RV.describe(rc, "fr")["basis"])


if __name__ == "__main__":
    unittest.main()
