"""R03-44 yz: internal review set 2 (Claude, not independent) IR44-S2-13 — a work-plan interaction states BREAKS/RESCUES only when the engine's
own status of the four rows is HOLDS or FAILS (allow-list contracts.INTERACTION_DIRECTIONS_R0344); a pair that only makes the result depend on
the same-day order is NOT_DETERMINED. Worker check (Claude). FICTIONAL calendars. Expected values: evidence_r0344_*/yz/expected/expected_r0344_yz.py.
On 2153a40e the same-day pair is labelled BREAKS_ONLY_TOGETHER (logs/tests_before_2153a40e_workplan.log)."""
import unittest

from v9.delta import contracts as C, paycal as PC, workplan as WP


def _cal(p_date="2027-01-10", r_date="2027-01-05"):
    return {"schema": PC.SCHEMA, "label": "FICTIONAL R03-44 yz work plan", "fictional": True, "currency": "USD", "unit": "USD millions",
            "accounts": [{"key": "ops", "opening": "10", "allowed_uses": ["debt"], "restriction_basis": "IMPLEMENTATION_LIMIT"}],
            "items": [{"id": "P", "kind": "payment", "date": p_date, "amount": "10", "use": "debt", "label": "P", "status": "ASSUMED"},
                      {"id": "R", "kind": "receipt", "date": r_date, "amount": "5", "account": "ops", "label": "R", "status": "ASSUMED"}]}


def _tasks(b_change):
    return [{"id": "t1", "field": "P amount", "status": "OPEN", "alternatives": [{"id": "p15", "label": "P is 15", "changes": [{"item": "P", "field": "amount", "value": "15"}]}]},
            {"id": "t2", "field": "R", "status": "OPEN", "alternatives": [{"id": "rb", "label": "R changes", "changes": [b_change]}]}]


class S213Direction(unittest.TestCase):
    def test_order_dependent_pair_is_not_given_a_direction(self):
        ev = WP.evaluate(_cal(), _tasks({"item": "R", "field": "date", "value": "2027-01-10"}))   # both: R on P's day -> depends on the same-day order
        self.assertEqual(len(ev["interactions"]), 1)
        self.assertEqual(ev["interactions"][0]["direction"], "NOT_DETERMINED")                   # 2153a40e: BREAKS_ONLY_TOGETHER
        self.assertEqual(PC.run(WP._apply(WP._apply(_cal(), [{"item": "P", "field": "amount", "value": "15"}]), [{"item": "R", "field": "date", "value": "2027-01-10"}]))["status"],
                         "DEPENDS_ON_SAME_DAY_ORDER")                                           # the fixture's premise

    def test_binary_pair_keeps_its_direction(self):                                           # positive control
        ev = WP.evaluate(_cal(), _tasks({"item": "R", "field": "amount", "value": "0"}))
        self.assertEqual([i["direction"] for i in ev["interactions"]], ["BREAKS_ONLY_TOGETHER"])

    def test_engine_status_allow_list_on_synthetic_rows(self):
        def rows(sts):
            return [{"assignment": {"T1": a, "T2": b}, "status": "HOLDS" if s_ == "HOLDS" else "FAILS", "margin": "0"} for (a, b), s_ in sts.items()]
        keys = [("asis", "asis"), ("x", "asis"), ("asis", "y"), ("x", "y")]
        for case, want in (("HOLDS,HOLDS,HOLDS,FAILS", "BREAKS_ONLY_TOGETHER"), ("FAILS,FAILS,FAILS,HOLDS", "RESCUES_ONLY_TOGETHER"),
                           ("HOLDS,HOLDS,HOLDS,DEPENDS_ON_SAME_DAY_ORDER", "NOT_DETERMINED"),
                           ("DEPENDS_ON_SAME_DAY_ORDER,DEPENDS_ON_SAME_DAY_ORDER,DEPENDS_ON_SAME_DAY_ORDER,HOLDS", "NOT_DETERMINED")):
            sts = dict(zip(keys, case.split(",")))
            rs = rows(sts); res = {"rows": rs, "base": {"status": rs[0]["status"]}}
            eng = {tuple(sorted(r_["assignment"].items())): sts[(r_["assignment"]["T1"], r_["assignment"]["T2"])] for r_ in rs}
            got = WP.interactions(res, engine_status=eng)
            self.assertEqual([i["direction"] for i in got], [want], case)
            self.assertIn(want, C.INTERACTION_DIRECTIONS_R0344)
        self.assertEqual(C.ADDITIVE_FIELDS_R0344_LEAD["work-plan.evaluation.interactions[]"], ("direction",))   # the declared field is unchanged


if __name__ == "__main__":
    unittest.main()
