"""Contractual instruments: Exhibit C anchors, straight-line actual-day interpolation (incl. 2028 leap year), 30/360
coupons with the first stub, maturity at accreted principal, retired tranches. Expected values are hand arithmetic."""
import unittest
from datetime import date
from decimal import Decimal as D

from v9.delta import instruments as ins
from v9.delta.contracts import DeltaRefusal

T30 = [("2026-08-24", "1000.00"), ("2027-02-15", "1014.00"), ("2027-08-15", "1027.00"), ("2028-02-15", "1041.00"), ("2028-08-15", "1056.00"), ("2029-02-15", "1070.00"), ("2029-08-15", "1085.00"), ("2030-02-15", "1100.00")]
T34 = [("2026-08-24", "1000.00"), ("2027-02-15", "1013.00"), ("2027-08-15", "1026.00"), ("2028-02-15", "1040.00"), ("2028-08-15", "1054.00"), ("2029-02-15", "1069.00"), ("2029-08-15", "1085.00"), ("2030-02-15", "1101.00"),
       ("2030-08-15", "1117.00"), ("2031-02-15", "1134.00"), ("2031-08-15", "1152.00"), ("2032-02-15", "1170.00"), ("2032-08-15", "1189.00"), ("2033-02-15", "1209.00"), ("2033-08-15", "1229.00"), ("2034-02-15", "1250.00")]
N30 = {"original_principal": "3450", "rate_percent": "0.50", "coupon_basis": "original", "accrual_start": "2026-08-24", "first_payment": "2027-02-15", "payment_days": [[2, 15], [8, 15]], "maturity": "2030-02-15", "accretion_table": T30}
N34 = {"original_principal": "2300", "rate_percent": "4.50", "coupon_basis": "original", "accrual_start": "2026-08-24", "first_payment": "2027-02-15", "payment_days": [[2, 15], [8, 15]], "maturity": "2034-02-15", "accretion_table": T34}


class Instruments(unittest.TestCase):
    def test_every_exhibit_c_anchor(self):
        for t in (T30, T34):
            for d, v in t:
                self.assertEqual(ins.accreted_per_1000(t, d), D(v), d)
        with self.assertRaises(DeltaRefusal):
            ins.accreted_per_1000(T30, "2030-02-16")

    def test_interpolation_actual_days_and_leap_year(self):
        self.assertEqual(ins.accreted_per_1000(T30, "2026-12-31"), D(1000) + D(14) * 129 / 175)          # Aug 24 -> Dec 31 = 129 of 175 days
        self.assertEqual((date(2028, 8, 15) - date(2028, 2, 15)).days, 182)                                 # includes 29 Feb 2028
        self.assertEqual(ins.accreted_per_1000(T34, "2028-03-01"), D(1040) + D(14) * 15 / 182)

    def test_30_360(self):
        self.assertEqual(ins.days_30_360(date(2026, 8, 24), date(2027, 2, 15)), 171)
        self.assertEqual(ins.days_30_360(date(2027, 2, 15), date(2027, 8, 15)), 180)
        self.assertEqual(ins.days_30_360(date(2027, 1, 31), date(2027, 3, 31)), 60)

    def test_coupons_stub_years_and_maturity(self):
        y30, y34 = ins.by_year(N30), ins.by_year(N34)
        self.assertEqual(y30["2027"]["coupons"], D("3450") * D("0.005") * 171 / 360 + D("8.625"))           # 8.19375 stub + 8.625
        self.assertEqual((y30["2028"]["coupons"], y30["2029"]["coupons"]), (D("17.25"), D("17.25")))
        self.assertEqual((y30["2030"]["coupons"], y30["2030"]["principal"]), (D("8.625"), D("3795")))       # 3,450 x 1.10
        self.assertEqual(y34["2027"]["coupons"], D("2300") * D("0.045") * 171 / 360 + D("51.75"))
        self.assertTrue(all(y34[str(y)]["coupons"] == D("103.5") for y in range(2028, 2034)))
        self.assertEqual((y34["2034"]["coupons"], y34["2034"]["principal"]), (D("51.75"), D("2875")))       # 2,300 x 1.25
        self.assertEqual(y30["2028"]["coupons"] + y34["2028"]["coupons"], D("120.75"))
        self.assertEqual(y30["2030"]["principal"] + y34["2034"]["principal"] - D(5750), D(920))              # across two dates, not all in 2030

    def test_retired_tranche_is_neither_paid_coupons_nor_repaid_again(self):
        x = dict(N30, events=[{"date": "2028-02-15", "amount": "-1000", "field": "original_principal", "what": "exchanged for shares", "cash": False}])
        y = ins.by_year(x)
        self.assertEqual(y["2028"]["coupons"], D("8.625") + D("2450") * D("0.005") / 2)                     # Feb at 3,450; Aug at 2,450
        self.assertEqual(y["2030"]["principal"], D("2450") * D("1.1")); self.assertNotIn("principal_event", [f["kind"] for f in ins.schedule(x)])

    def test_split_at_day_31_sums_to_the_full_period(self):
        x = {"outstanding_principal": "810", "rate_percent": "6.0", "coupon_basis": "outstanding", "accrual_start": "2026-12-15", "first_payment": "2027-06-15", "payment_days": [[6, 15], [12, 15]], "maturity": "2027-06-15",
             "events": [{"date": "2026-12-31", "amount": "-0", "field": "outstanding_principal"}]}
        self.assertEqual(ins.schedule(x)[0]["amount"], D("810") * D("0.06") / 2)                            # 180 days, not 181

    def test_maturity_factor_without_table(self):
        x = {"original_principal": "489.583", "rate_percent": "2.00", "coupon_basis": "original", "accrual_start": "2025-06-05", "first_payment": "2025-12-05", "payment_days": [[6, 5], [12, 5]], "maturity": "2029-06-05",
             "maturity_factor": "1.20", "events": [{"date": "2026-08-24", "amount": "-400", "field": "original_principal", "cash": False}]}
        y = ins.by_year(x)
        self.assertEqual(y["2029"]["principal"], D("89.583") * D("1.20")); self.assertEqual(y["2027"]["coupons"], D("89.583") * D("0.02"))
        self.assertEqual(y["2026"]["coupons"], D("489.583") * D("0.01") + D("489.583") * D("0.02") * 79 / 360 + D("89.583") * D("0.02") * 101 / 360)   # Jun 5 full; Dec 5 split at the 24 Aug exchange (30/360: 79 + 101 days)

    def test_unknown_floating_rate_stays_unknown(self):
        fl = {"outstanding_principal": "3500", "coupon_basis": "outstanding", "floating": {"reference_percent": None, "spread_percent": "2.75"}, "accrual_start": "2026-10-17",
              "first_payment": "2027-01-17", "payment_days": [[1, 17], [4, 17], [7, 17], [10, 16]], "maturity": "2027-10-16"}
        y = ins.by_year(fl)
        self.assertIsNone(y["2027"]["coupons"]); self.assertEqual(y["2027"]["principal"], D("3500"))


if __name__ == "__main__":
    unittest.main()
