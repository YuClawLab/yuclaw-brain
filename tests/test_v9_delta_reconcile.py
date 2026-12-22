"""Debt reconciliation economics: original vs accreted vs carrying amounts, conversions and exchanges on ORIGINAL
principal (coupons and conversion capacity removed once), issuer-column conflicts that stay unresolved even when the
arithmetic passes, KNOWN / CONDITIONAL / UNQUANTIFIED totals, coverage without mixed dates or undrawn commitments, and
a historical cutoff that excludes later transactions. Numbers follow the public NBIS / CRWV documents; no network."""
import unittest
from decimal import Decimal as D

from test_v9_delta_chronology import SRC, fact
from v9.delta import chronology as ch, instruments as ins, reconcile as rc
from v9.delta.contracts import DeltaRefusal

ACC2029 = [("2025-06-05", "1000.00"), ("2025-12-05", "1022.00"), ("2026-06-05", "1045.00"), ("2026-12-05", "1069.00"), ("2027-06-05", "1094.00"),
           ("2027-12-05", "1119.00"), ("2028-06-05", "1145.00"), ("2028-12-05", "1172.00"), ("2029-06-05", "1200.00")]   # NBIS 2029 notes, indenture Exhibit C


class OriginalAccretedCarrying(unittest.TestCase):
    def test_share_count_identifies_original_principal_converted(self):
        self.assertTrue(rc.converted_original_fits("12.5", "19.4363", 242953))                       # 20-F: 242,953 shares for each series
        self.assertFalse(rc.converted_original_fits(D("500") - D("587.5") / D("1.20"), "19.4363", 242953))   # the rejected 'table ÷ factor' reading (10.417 converted)
        self.assertEqual(rc.conversion_shares(D("500") - D("587.5") / D("1.20"), "19.4363"), 202461)

    def test_three_amounts_are_distinct(self):
        orig = D("487.5"); accreted = ins.accreted_per_1000(ACC2029, "2026-06-30") * orig / 1000; carrying = D("504.1")      # carrying from the interim Note 12
        self.assertEqual(accreted.quantize(D("0.001")), D("511.036"))
        self.assertTrue(orig < carrying < accreted < orig * D("1.20"))
        self.assertEqual(len({orig, accreted.quantize(D("0.1")), carrying}), 3)

    def test_exchange_removes_original_coupon_and_conversion_once(self):
        before = rc.series_bridge(500, "12.5", 0, "1.20", "19.4363", "2.00", exchange_settled=True)
        after = rc.series_bridge(500, "12.5", 400, "1.20", "19.4363", "2.00", exchange_settled=True)
        self.assertEqual((before["original_remaining"], after["original_remaining"]), (D("487.5"), D("87.5")))
        self.assertEqual(after["redemption_at_maturity"], D("105.000")); self.assertEqual(before["annual_coupon"] - after["annual_coupon"], D("8.00"))
        self.assertLessEqual(abs(before["conversion_shares_capacity"] - after["conversion_shares_capacity"] - rc.conversion_shares(400, "19.4363")), 1)   # whole-share rounding only
        sched = ins.schedule({"original_principal": "487.5", "rate_percent": "2.00", "coupon_basis": "original", "accrual_start": "2025-06-05", "first_payment": "2025-12-05",
                              "payment_days": [[6, 5], [12, 5]], "maturity": "2029-06-05", "events": [{"date": "2026-08-24", "amount": "-400", "field": "original_principal", "cash": False}]})
        c27 = sum(f["amount"] for f in sched if f["kind"] == "coupon" and f["date"].startswith("2027"))
        self.assertEqual(c27, D("1.75"))                                                              # 87.5 x 2% — the exchanged 400 pays no 2027 coupon
        with self.assertRaises(DeltaRefusal):
            rc.series_bridge(500, "12.5", 490, "1.20", "19.4363", "2.00", exchange_settled=True)       # cannot retire more than remains


class ConflictsAndTotals(unittest.TestCase):
    def test_issuer_column_conflict_stays_unresolved_although_arithmetic_passes(self):
        b = rc.series_bridge(500, "12.5", 400, "1.20", "19.4363", "2.00", exchange_settled=None)
        self.assertEqual(b["status"], "CONDITIONAL"); self.assertEqual(b["if_not_settled"]["redemption_at_maturity"], D("585.000"))
        chk = rc.issuer_column_check("587.5", b["original_before_exchange"], "1.20")
        self.assertEqual((chk["status"], chk["residual"]), ("CONFLICT", D("2.500")))
        self.assertEqual(rc.issuer_column_check("1818.4375", "1581.25", "1.15")["status"], "MATCH")     # September series: the column is the maturity amount
        t = rc.totals([{"label": "six series", "amount": "15511.875", "status": "KNOWN"}, {"label": "June 2025 series", "amount": b["redemption_at_maturity"] * 2, "status": "CONDITIONAL"}])
        self.assertIsNone(t["unqualified_total"]); self.assertEqual(t["known"], D("15511.875"))
        t2 = rc.totals([{"label": "six series", "amount": "15511.875", "status": "KNOWN"}, {"label": "$775m facility", "amount": None, "status": "UNQUANTIFIED"}])
        self.assertIsNone(t2["unqualified_total"]); self.assertEqual(t2["unquantified"], ["$775m facility"])
        self.assertEqual(rc.totals([{"label": "a", "amount": "1", "status": "KNOWN"}])["unqualified_total"], D(1))
        with self.assertRaises(DeltaRefusal):
            rc.totals([{"label": "x", "amount": None, "status": "KNOWN"}])                          # missing interest is unknown, never zero


class Coverage(unittest.TestCase):
    ROWS = [("9.250% 2030", 2000, "COMPLETE"), ("9.000% 2031", 1750, "COMPLETE"), ("9.750% 2031", 2750, "COMPLETE"), ("9.625% 2032", 1250, "COMPLETE"), ("8.500% EUR 2032", 2279, "COMPLETE"),
            ("1.75% 2031", 2588, "COMPLETE"), ("1.75% 2032", 4000, "COMPLETE"), ("DDTLs", 13643, "INCOMPLETE"), ("OEM", 5102, "INCOMPLETE"), ("Magnetar", 189, "INCOMPLETE")]

    def rows(self, **over):
        return [dict({"facility": f, "amount": str(a), "effective": "2026-06-30", "basis": "principal", "dates": d}, **(over if f == "DDTLs" else {})) for f, a, d in self.ROWS]

    def test_coherent_june_coverage(self):
        c = rc.coverage(self.rows(), "2026-06-30")
        self.assertEqual((c["complete_dates"], c["denominator"]), (D(16617), D(35551))); self.assertEqual(c["share_complete"].quantize(D("0.0001")), D("0.4674"))

    def test_mixed_date_and_undrawn_commitment_refused(self):
        later = self.rows() + [{"facility": "2.875% 2033", "amount": "4200", "effective": "2026-09-22", "basis": "principal", "dates": "COMPLETE"}]
        with self.assertRaises(DeltaRefusal):
            rc.coverage(later, "2026-06-30")                                                          # September issue cannot join the June denominator
        with self.assertRaises(DeltaRefusal):
            rc.coverage(self.rows(basis="commitment"), "2026-06-30")                                 # a commitment is not drawn principal

    def test_unresolved_obligation_leaves_no_ratio(self):
        r = self.rows(); r.append({"facility": "unsized facility", "amount": "0", "effective": "2026-06-30", "basis": "principal", "dates": "UNQUANTIFIED"})
        c = rc.coverage(r, "2026-06-30"); self.assertIsNone(c["share_complete"]); self.assertEqual(c["unquantified"], ["unsized facility"])


class HistoricalCutoff(unittest.TestCase):
    def test_cutoff_excludes_later_exchange(self):
        facts = [fact("f:TST:principal.20260630", "587.5", "2026-08-12T20:01:08Z", src="s:8k"), fact("f:TST:exchange", "400", "2026-08-24T21:07:32Z", src="s:8k")]
        ids = {f["fact_id"] for f in ch.eligible(facts, "2026-08-20T00:00:00Z", SRC)}
        self.assertIn("f:TST:principal.20260630", ids); self.assertNotIn("f:TST:exchange", ids)
        self.assertEqual({f["fact_id"] for f in ch.eligible(facts, "2026-10-30T00:00:00Z", SRC)}, {f["fact_id"] for f in facts})


if __name__ == "__main__":
    unittest.main()
