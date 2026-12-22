"""R03-43 internal review set 1 (IR43-S1-01, IR43-S1-02) — regression tests for the lead's revert cea5740b of fd58ed82 (the IR42-01
narrowed 'undated item cannot cover' rule). Worker check (Claude, xf1), not independent. FICTIONAL plans only (the reviewer's probes
lead/review/set1/probe_02 case A/B and probe_01 rebuilt here).

IR43-S1-01: dating an undated item can ADD a tested placement (TRANSFERS_AFTER_PAYMENTS for every transfer once one shares a day with a
payment), so a dated release T3 may run after the same-day receipt R3 and pay P10. The answer with the item undated must stay
UNKNOWN_INPUT / TIMING_DECIDES, never FAILED_OBLIGATION with UNDATED_CANNOT_COVER (8ddb302e said 'cannot cure this at any date').
IR43-S1-02: one order SHORT_WHEN_DUE, the other NOT_DETERMINED_ELIGIBILITY_UNKNOWN (unknown-use cash held when due) is ORDER_DEPENDENT,
never FAILED_OBLIGATION (8ddb302e classified it FAILED_OBLIGATION).
Fails on 8ddb302e (the reviewed tree, before the revert); passes on efa46508 and after."""
import copy
import unittest
from decimal import Decimal as D

from v9.delta import fcontrol as FC, fplan as F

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


def rc(i, day, amount, uses="ANY"):
    return {"id": i, "date": d(day), "amount": amount, "pool": "ops", "entity": E, "permitted_uses": uses, "label": f"Receipt {i}", "origin": "ASSUMPTION", "timing": "CONFIRMED"}


def tr(i, day, amt, fu, nu):
    return {"id": i, "kind": "TRANSFER", "date": d(day) if day else None, "amount": amt, "from_pool": "p" + i, "from_uses": fu, "to_pool": "q" + i, "entity": E, "label": "t " + i, "origin": "ASSUMPTION",
            "restriction_rule": {"kind": "CHANGE", "basis": "SOURCE", "ref": "FICTIONAL s.1", "new_uses": nu}}


def run(p):
    return F.run(copy.deepcopy(p))


def placement_plans():
    t3 = tr("T3", 3, "50", ["capex"], ["debt"])
    common = dict(opening={"as_of": d(1), "pools": [pool("ops", "4")]}, obligations=[ob("P10", 6, "10")], receipts=[rc("R3", 3, "50", ["capex"])])
    ua = tr("UA", None, "0.01", "ANY", ["build"])
    ub = {"id": "UB", "kind": "REPAY", "facility": "F", "amount": "5", "date": None, "use": "debt", "entity": E, "label": "Repay 5", "origin": "ASSUMPTION"}
    fac = {"id": "F", "kind": "NON_REVOLVING", "capacity": "40", "outstanding": "10", "origin": "ASSUMPTION"}
    return {"A": (base(actions=[t3, ua], **common), "UA", 6), "B": (base(actions=[t3, ub], facilities=[fac], **common), "UB", 3)}


def paid_in_some_scenario(res, oid):
    return any(x["id"] == oid and x.get("unpaid") is not None and D(x["unpaid"]) <= 0 for s_ in res.get("scenarios") or [] for x in s_["outcomes"]["obligations"])


class UndatedItemPlacementStaysUnknown(unittest.TestCase):
    """IR43-S1-01 (probe_02 cases A and B)."""

    def test_base_answer_is_unknown_input_timing_decides(self):
        for name, (p, u, _day) in placement_plans().items():
            with self.subTest(name):
                c = FC.controlling(run(p), p); codes = [x["code"] for x in c["controls"]]
                self.assertEqual(c["classification"], "UNKNOWN_INPUT")                      # 8ddb302e: FAILED_OBLIGATION
                self.assertNotEqual(c["classification"], "FAILED_OBLIGATION")
                self.assertIn("TIMING_DECIDES", codes); self.assertNotIn("UNDATED_CANNOT_COVER", codes)
                td = next(x for x in c["controls"] if x["code"] == "TIMING_DECIDES")
                self.assertEqual((td["items"], td["payment"]), ([u], "P10"))

    def test_a_date_exists_that_pays_the_payment(self):
        """The reviewer's brute-force reference: dating the item adds TRANSFERS_AFTER_PAYMENTS and P10 is paid in that placement."""
        for name, (p, u, day) in placement_plans().items():
            with self.subTest(name):
                q = copy.deepcopy(p)
                for x in q["actions"]:
                    if x["id"] == u:
                        x["date"] = d(day)
                r2 = run(q)
                self.assertIn("AFTER_PAYMENTS", r2["ordering"]["transfer_placements"])
                self.assertTrue(paid_in_some_scenario(r2, "P10"))


class EligibilityUnknownInOneOrderIsNotFailed(unittest.TestCase):
    """IR43-S1-02 (probe_01)."""

    def plan(self):
        return base(opening={"as_of": d(1), "pools": [pool("ops", "4")]}, obligations=[ob("P10", 6, "10")], receipts=[rc("RQ", 6, "50", "UNKNOWN")])

    def test_order_dependent_never_failed(self):
        p = self.plan(); res = run(p); c = FC.controlling(res, p)
        per = {s_["order"]: next(x["state"] for x in s_["outcomes"]["obligations"] if x["id"] == "P10") for s_ in res["scenarios"]}
        self.assertEqual(per, {"PAYMENTS_FIRST": "SHORT_WHEN_DUE", "RECEIPTS_FIRST": "NOT_DETERMINED_ELIGIBILITY_UNKNOWN"})
        self.assertEqual(res["obligation_states"]["P10"], "ORDER_DEPENDENT")
        self.assertEqual(c["classification"], "ORDER_DEPENDENT")                            # 8ddb302e: FAILED_OBLIGATION
        self.assertNotEqual(c["classification"], "FAILED_OBLIGATION")


if __name__ == "__main__":
    unittest.main()
