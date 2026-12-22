import unittest

from v9.delta import schedules
from v9.delta.contracts import DeltaRefusal

YR = {"Y1": ("2027-01-01", "2027-12-31"), "Y2": ("2028-01-01", "2028-12-31"), "Y3": ("2029-01-01", "2029-12-31")}


def ob(oid, kind="DEBT", drawn="30", ceiling="40", maturity="2029-06-30", **kw):
    d = {"obligation_id": oid, "obligation_kind": kind, "counterparty": "Bank", "dates": {"maturity": maturity},
         "amounts": {"ceiling": {"value": ceiling, "epistemic": "OBSERVED"}, "drawn_or_recognized": {"value": drawn, "epistemic": "OBSERVED" if drawn else "UNKNOWN"}}}
    d.update(kw); return d


class Schedules(unittest.TestCase):
    def test_ladder_drawn_not_ceiling(self):
        r = schedules.maturity_ladder([ob("a"), ob("b", drawn="5", maturity="2027-03-31")], YR)
        self.assertEqual((r["Y1"]["value"], r["Y2"]["value"], r["Y3"]["value"]), ("5", "0", "30"))

    def test_ladder_unknown_drawn_and_convertible(self):
        r = schedules.maturity_ladder([ob("a", drawn=None), ob("c", kind="CONVERTIBLE", drawn="850", ceiling="850", maturity="2028-10-15")], YR)
        self.assertEqual(r["Y3"]["status"], "UNKNOWN"); self.assertIn("not a drawdown", r["Y3"]["unknown"][0])
        self.assertEqual(r["Y2"]["value"], "0"); self.assertEqual(len(r["Y2"]["conditional_settlement"]), 1)

    def test_ladder_amortization(self):
        r = schedules.maturity_ladder([ob("a", amortization=[{"date": "2027-06-30", "amount": "2"}, {"date": "2028-06-30", "amount": "2"}, {"date": "2029-06-30", "amount": "26"}])], YR)
        self.assertEqual((r["Y1"]["value"], r["Y2"]["value"], r["Y3"]["value"]), ("2", "2", "26"))

    def test_fx(self):
        self.assertEqual(schedules.fx_convert("100", "EUR", "USD", rate="1.0825", rate_date="2025-12-31", rate_source="ECB reference")["value"], "108.25")
        with self.assertRaisesRegex(DeltaRefusal, "FX_RATE_REQUIRED"):
            schedules.fx_convert("100", "EUR", "USD", rate="1.08", rate_date=None, rate_source=None)

    def test_share_bridge(self):
        r = schedules.share_bridge("10", [{"kind": "issued", "shares": "2", "date": "2027-07-02"}], period_start="2027-01-01", period_end="2027-12-31",
                                   contingent=[{"id": "w1", "max_shares": "3", "conditions": ["1 GW energized"], "vested": False}])
        self.assertEqual(r["period_end"], "12"); self.assertEqual(r["contingent_excluded"][0]["status"], "CONDITIONAL_EXCLUDED")
        self.assertTrue(r["weighted_average"].startswith("11.00273972"))  # 10 + 2 × 183/365
        u = schedules.share_bridge("10", [{"kind": "issued", "shares": "2", "date": None}], period_start="2027-01-01", period_end="2027-12-31")
        self.assertIsNone(u["weighted_average"]); self.assertTrue(u["weighted_average_status"].startswith("UNKNOWN"))


if __name__ == "__main__":
    unittest.main()


class Amortizing(unittest.TestCase):
    def test_amortizing_without_schedule_is_unknown_until_maturity(self):
        o = ob("ssn", maturity=None); o["dates"] = {"maturity": None, "maturity_month": "2028-11"}; o["conditions"] = ["AMORTIZING_SCHEDULE_UNKNOWN: current portion 94.484"]
        r = schedules.maturity_ladder([o], YR)
        self.assertEqual((r["Y1"]["status"], r["Y2"]["status"], r["Y3"]["status"]), ("UNKNOWN", "UNKNOWN", "DERIVED"))


class MonthPlacement(unittest.TestCase):
    def test_month_straddling_fiscal_boundary_is_unknown(self):
        fy = {"Y1": ("2027-02-01", "2028-01-15"), "Y2": ("2028-01-16", "2029-01-31")}
        o = ob("m", maturity=None); o["dates"] = {"maturity": None, "maturity_month": "2028-01"}
        r = schedules.maturity_ladder([o], fy)
        self.assertEqual((r["Y1"]["status"], r["Y2"]["status"]), ("UNKNOWN", "UNKNOWN"))
        o["dates"]["maturity_month"] = "2027-06"
        self.assertEqual(schedules.maturity_ladder([o], fy)["Y1"]["value"], "30")
