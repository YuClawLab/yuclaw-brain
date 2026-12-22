"""R03-42 lead: fixes for internal review set 4 (IR42-401..408). FICTIONAL data only. Author tests (Claude), not independent.
The 'cannot cure' inference (sets 1-3) is withdrawn: any item of unknown date leaves a shortfall to timing (UNKNOWN_INPUT). Each test fails on 3a4fe9c7."""
import copy
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from v9.delta import fcontrol as FC, fplan as F, ppackage as PP  # noqa: E402
from test_v10_r0342_wd_controlling import E, FAC, INS, base, d, draw, ob, pool, rc  # noqa: E402


def cls(p):
    r = F.run(copy.deepcopy(p)); c = FC.controlling(r, p); return c["classification"], [x["code"] for x in c["controls"]]


class NoCannotCureClaim(unittest.TestCase):
    def test_no_cannot_cure_code_exists(self):                                          # IR42-401/402/405/407: the search is gone
        self.assertFalse(hasattr(FC, "_still_short_if_earliest")); self.assertFalse(hasattr(FC, "_candidate_dates"))
        for lang in ("en", "fr"):
            self.assertNotIn("UNDATED_INFLOW_CANNOT_CURE", FC.W[lang])

    def test_receipt_that_pays_between_two_earlier_payments(self):                    # IR42-401 (the reviewer's case)
        op = {"as_of": d(1), "pools": [pool("W", "100", ["w", "v", "u"]), pool("Z", "100", ["q", "z", "y", "x"])]}
        p = base(opening=op, obligations=[ob("Q1", 5, "100", use="w"), ob("Q2", 5, "100", use="q"), ob("P", 20, "100", use="z")],
                 receipts=[rc("U", 5, "100", ["q", "w"], pool="S", date=None, timing="UNKNOWN")], ordering={"same_day": "UNKNOWN", "precedence": [["Q2", "Q1"]]})
        k, codes = cls(p)
        self.assertEqual(k, "UNKNOWN_INPUT"); self.assertIn("TIMING_DECIDES", codes); self.assertNotIn("UNDATED_INFLOW_CANNOT_CURE", codes)

    def test_undated_conversion_is_left_to_timing(self):                              # IR42-403
        op = {"as_of": d(1), "pools": [pool("ops", "5")]}
        cvu = {"id": "CVU", "kind": "CONVERT", "instrument": "CV", "principal": "30", "date": None, "entity": E, "label": "Convert (FICTIONAL)", "origin": "ASSUMPTION"}
        r = F.run(base(opening=op, instruments=[INS], actions=[cvu], obligations=[ob("P", 20, "30")]))
        if any(b_.get("code") == "TIMING_UNKNOWN" for b_ in r.get("blocked") or []):
            k, codes = cls(base(opening=op, instruments=[INS], actions=[cvu], obligations=[ob("P", 20, "30")]))
            self.assertNotEqual(k, "FAILED_OBLIGATION")


class RollbackBodyShape(unittest.TestCase):                                           # IR42-406
    def test_list_or_string_body_is_not_assessed(self):
        import tempfile
        from v9.delta import research as R, rollback as RB
        from test_v10_r0342_wl_rollback_r0341c import Workspace
        for body in (["x"], "x"):
            for kind in ("NOTE", "FUNDING_PLAN"):
                with tempfile.TemporaryDirectory() as t:
                    w = Workspace(t); st = R.ResearchStore(w.d.root)
                    try:
                        rec = st.save(kind, body, name="bad (FICTIONAL)")
                    except Exception:                                               # noqa: BLE001 — the store refuses it: nothing to list
                        continue
                    res = RB.check(w.ws, "R03-41C")
                    self.assertEqual(res["verdict"], "UNSAFE", (kind, body)); self.assertIn("RECORD_NOT_READABLE", [x["why"] for x in res["records"]])


class RevisionPrincipalFields(unittest.TestCase):                                     # IR42-404
    def test_principal_fields_are_compared_again(self):
        child = {"obligations": [{"id": "P1", "amount": "10"}], "receipts": [], "opening": {"pools": []},
                 "actions": [{"id": "RD", "kind": "REDEEM", "principal": "40"}, {"id": "MX", "kind": "MIXED", "cash_principal": "10", "share_principal": "5"}]}
        part = [{"key": "k1", "kind": "FUNDING_PLAN", "disposition": "CHILD_CREATED", "child": "FP-1@2", "changes": [{"item": "RD", "field": "principal", "new": "55"}]},
                {"key": "k2", "kind": "FUNDING_PLAN", "disposition": "CHILD_CREATED", "child": "FP-1@2", "changes": [{"item": "MX", "field": "cash_principal", "new": "99"}]},
                {"key": "k3", "kind": "FUNDING_PLAN", "disposition": "CHILD_CREATED", "child": "FP-1@2", "changes": [{"item": "MX", "field": "share_principal", "new": "5"}]}]
        self.assertEqual([(x["key"], x["stated"], x["carried"]) for x in PP._revision_disagreements(part, {("FP-1", 2): child}, None)], [("k1", "55", "40"), ("k2", "99", "10")])


if __name__ == "__main__":
    unittest.main()
