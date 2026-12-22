"""R03-52 xd (LIM-23 / ENG-R0352-24, FN-31; MASTER s7 "Stress, search and hidden risks"): per-share answers were not in the risk scan (LIM-23,
carried since R03-48). The saved warrant/conversion terms finding now carries the cash per diluted share at every listed price, against the
cash per share before, or why there is none (never 0), with words EN/FR.
W1: 10 warrants x 1 share at strike 2; 100 shares and cash 50 before; prices 1 and 5. By hand: at 1 not exercised: cash 50 on 100 shares =
1/2 (unchanged); at 5 cash exercise: 10 new, cash 50 + 20 = 70 on 110 shares = 7/11, against 1/2 before.
Nearby (unchanged): a warrant at or below its strike at every price gives no finding at all. FICTIONAL figures. Worker check (Claude)."""
import pathlib
import sys
import unittest
from fractions import Fraction as Fr

from v9.delta import riskscan_view as RV

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_v10_r0351_xd_riskscan import dterms, saved_scan, wt  # noqa: E402


class PerShareInRiskScan(unittest.TestCase):
    def test_cash_per_diluted_share_at_each_price(self):
        tmp, d, pid, fs, res = saved_scan(dterms([wt()], prices=("1", "5")))
        with tmp:
            (f,) = fs
            ps = {(r_["price"], r_["warrant_method"]): (r_["cash_per_share_before"], r_["cash_per_diluted_share"]) for r_ in f["basis"]["per_share"]}
            self.assertEqual(ps[("5", "CASH")], (str(Fr(50, 100)), str(Fr(70, 110))))
            self.assertEqual(ps[("1", "CASH")], (str(Fr(1, 2)), str(Fr(1, 2))))
            self.assertEqual(f["severity"], "INFO")
            en, fr = RV._saved_terms_text(f, "en"), RV._saved_terms_text(f, "fr")
            self.assertIn("Cash per diluted share: at 1 (cash exercise), 0.5 against 0.5 before; at 5 (cash exercise), ≈ 0.6364 (7/11) against 0.5 before.", en)
            self.assertIn("Trésorerie par action diluée : à 1 (exercice en espèces), 0,5 contre 0,5 avant ; à 5 (exercice en espèces), ≈ 0,6364 (7/11) contre 0,5 avant.", fr)

    def test_nearby_no_new_shares_no_finding(self):
        tmp, d, pid, fs, res = saved_scan(dterms([wt(strike="5")]))
        with tmp:
            self.assertEqual(fs, [])


if __name__ == "__main__":
    unittest.main()
