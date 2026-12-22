"""R03-44 lead: internal review set 1 (Claude, not independent) IR44-S1-03/04 regression cases for the risk scan. FICTIONAL data."""
import copy
import unittest

from v9.delta import fplan as F, riskscan as RS, riskscan_fixtures as RF, riskscan_view as RSV

try:
    import test_v10_r0344_yc_cash_answers as YC
except ImportError:                                                     # imported as tests.<module>
    from tests import test_v10_r0344_yc_cash_answers as YC


class ReviewSet1Risk(unittest.TestCase):
    def test_undeclared_transfer_source_gives_no_observed_shortfall(self):        # IR44-S1-03
        fs = RS.scan_plan(copy.deepcopy(YC.x14(None)))
        for f in fs:
            if f["code"] in ("FIRST_UNMET_PAYMENT", "RESTRICTED_CASH_COUNTED_AS_USABLE") and f["basis"].get("payment") == "P25":
                self.assertEqual(f["class"], "INCOMPLETE", f["code"])
                self.assertIsNone(f["basis"].get("unpaid"), f["code"])
        held = [f for f in fs if f["code"] == "RESTRICTED_CASH_COUNTED_AS_USABLE" and f["basis"].get("payment") == "P25"]
        self.assertTrue(held)
        for lang, w in (("en", "not a confirmed shortfall"), ("fr", "pas une insuffisance confirmée")):
            txt = " ".join(str(v) for v in RSV.describe(held[0], lang).values())
            self.assertIn(w, txt); self.assertNotIn("None", txt)

    def test_already_failing_plan_counts_only_confirmed_new_shortfalls(self):     # IR44-S1-04
        p = RF._plan("REV1", opening={"as_of": F._d(1), "pools": [F._pool("10")]}, facilities=[F._fac()], actions=[F._draw("D30", 5, "30")],
                     obligations=[F._ob("P40", 3, "40"), F._ob("P30", 10, "30")], receipts=[RF._rec("R30", 10, "30")])
        p2 = copy.deepcopy(p); p2["actions"] = []
        self.assertEqual(F.run(p2)["obligation_states"].get("P30"), "ORDER_DEPENDENT")       # the fixture's premise
        for f in RS.scan_plan(copy.deepcopy(p), coverage={}):
            if f["code"] == "FINANCING_DEPENDENCE" and f["basis"].get("item") == "D30":
                self.assertNotIn("P30", f["basis"].get("newly_unpaid") or [])


if __name__ == "__main__":
    unittest.main()
