"""Scenario calculator, formula workbook (recalculated independently by LibreOffice when installed), coupon bounds and a
capitalized-interest double-count regression."""
import io
import pathlib
import shutil
import subprocess
import tempfile
import unittest
from decimal import Decimal as D

from openpyxl import load_workbook

from v9.delta import cashdef, scenario
from v9.delta.contracts import DeltaRefusal

INPUTS = {"share_baseline": {"value": "455.730722", "definition": "415.030722m shares outstanding on 2026-08-03 (10-Q cover) + ≈40.7m issued 2026-10-16; 2026-08-03→2026-10-16 issuance/repurchases not covered"},
          "scheduled_principal_other": {"2027": "217.105", "2030": "1385.094"},
          "convertibles": [{"key": "notes2032", "principal": "850", "option_principal": "150", "conversion_rate_per_1000": "65.3211", "put_date": "2030-11-01", "maturity": "2032-11-01", "capped_call_cap": "28.35", "source": "8-K"},
                           {"key": "notes2031", "principal": "1300", "conversion_rate_per_1000": "62.3733", "maturity": "2031-10-01", "source": "10-Q"},
                           {"key": "notes2030", "principal": "6.6", "conversion_rate_per_1000": "224.9213", "maturity": "2030-05-15", "source": "10-Q"}],
          "sources": [{"what": "x", "value": "1", "status": "pending", "url": "https://www.sec.gov/x"}]}


class Calculator(unittest.TestCase):
    def test_default_has_no_conversion_and_holds_to_maturity(self):
        r = scenario.compute(INPUTS, {})
        self.assertEqual(r["conversion_shares"], 0); self.assertEqual(r["cash_principal_by_year"]["2030"], D("1385.094") + D("6.6"))
        self.assertEqual(r["cash_principal_by_year"]["2032"], D("850")); self.assertIn("UNKNOWN", r["operating_cash_and_capex"])

    def test_put_and_convert_paths_are_exclusive(self):
        with self.assertRaisesRegex(DeltaRefusal, "cannot be both repaid and converted"):
            scenario.compute(INPUTS, {"issues": {"notes2032": {"put_fraction": "0.7", "convert_fraction": "0.5"}}})
        with self.assertRaisesRegex(DeltaRefusal, "no holder put"):
            scenario.compute(INPUTS, {"issues": {"notes2031": {"put_fraction": "0.5"}}})

    def test_put_vs_share_settled_conversion_and_option(self):
        put = scenario.compute(INPUTS, {"issues": {"notes2032": {"put_fraction": "1"}}})
        self.assertEqual(put["cash_principal_by_year"]["2030"], D("1391.694") + 850); self.assertNotIn("2032", put["cash_principal_by_year"])
        conv = scenario.compute(INPUTS, {"issues": {"notes2032": {"convert_fraction": "1", "share_settled_fraction": "1"}}, "option_exercised": True})
        self.assertEqual(conv["conversion_shares"], D("1000") * D("65.3211") / 1000); self.assertNotIn("2032", conv["cash_principal_by_year"])
        cash = scenario.compute(INPUTS, {"issues": {"notes2032": {"convert_fraction": "1", "share_settled_fraction": "0"}}})
        self.assertEqual(cash["conversion_shares"], 0); self.assertEqual(cash["cash_principal_by_year"]["2032"], D("850"))

    def test_capped_call_only_with_price(self):
        a = {"issues": {"notes2032": {"convert_fraction": "1"}}}
        self.assertEqual(scenario.compute(INPUTS, a)["capped_call_offset"], 0)
        r = scenario.compute(INPUTS, dict(a, share_price="20"))
        K = D(1000) / D("65.3211"); self.assertAlmostEqual(float(r["capped_call_offset"]), float(D("55.522935") * (20 - K) / 20), places=9)
        r2 = scenario.compute(INPUTS, dict(a, share_price="40"))                     # above the cap: offset limited by the cap
        self.assertAlmostEqual(float(r2["capped_call_offset"]), float(D("55.522935") * (D("28.35") - K) / 40), places=9)


class FormulaWorkbook(unittest.TestCase):
    def test_inputs_protected_assumptions_editable(self):
        wb = load_workbook(io.BytesIO(scenario.formula_workbook(INPUTS)))
        self.assertTrue(wb["Inputs"].protection.sheet); self.assertTrue(wb["Scenario"].protection.sheet)
        self.assertFalse(wb["Assumptions"]["B2"].protection.locked); self.assertTrue(any(c.data_type == "f" for r in wb["Scenario"].iter_rows() for c in r))

    @unittest.skipUnless(shutil.which("soffice"), "LibreOffice not installed")
    def test_formulas_recalculated_by_libreoffice_match_python(self):
        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d); src = d / "in.xlsx"; wb = load_workbook(io.BytesIO(scenario.formula_workbook(INPUTS)))
            asm = wb["Assumptions"]; asm["B2"] = 1; asm["B3"] = 0; asm["C3"] = 0.5; asm["D3"] = 1           # 2032 all put; 2031 half converted in shares
            wb.save(src)
            subprocess.run(["soffice", "--headless", f"-env:UserInstallation=file://{d}/lo", "--convert-to", "xlsx", "--outdir", str(d / "out"), str(src)], capture_output=True, timeout=180)
            vals = {r[0].value: r[1].value for r in load_workbook(d / "out" / "in.xlsx", data_only=True)["Scenario"].iter_rows() if r[0].value}
            py = scenario.compute(INPUTS, {"issues": {"notes2032": {"put_fraction": "1"}, "notes2031": {"convert_fraction": "0.5", "share_settled_fraction": "1"}}})
            self.assertAlmostEqual(vals["Cash principal 2030 ($m)"], float(py["cash_principal_by_year"]["2030"]), places=6)
            self.assertAlmostEqual(vals["Total conversion shares (m)"], float(py["conversion_shares"]), places=6)
            self.assertAlmostEqual(vals["Scenario share count (m)"], float(py["pro_forma_shares_after_scenario"]), places=6)


class CouponsAndDoubleCount(unittest.TestCase):
    def test_coupon_bounds_respect_amortization(self):
        b = cashdef.coupon_bounds(coupon_at_stated_balances="294.69175", principal_paid_before_year="18.476", principal_paid_in_year="217.105", min_rate_percent="6.0", max_rate_percent="7.125")
        self.assertEqual(D(b["upper"]), D("294.69175") - D("0.06") * D("18.476")); self.assertEqual(D(b["lower"]), D("294.69175") - D("0.07125") * (D("18.476") + D("217.105")))
        self.assertLess(D(b["lower"]), D(b["upper"])); self.assertLess(D(b["upper"]), D("294.69175")); self.assertEqual(b["exact"], "UNKNOWN")

    def test_capitalized_interest_double_count_refused(self):
        # CIFR H1 2026 (USD m): CFO -152.007; interest paid shown 63.933 (treated as inside CFO); PP&E purchases 964.261;
        # interest capitalized 23.203. If capex includes capitalized interest, a gross 87.136 interest deduction counts 23.203 twice.
        ok = cashdef.reconcile(cfo="-152.007", interest_in_cfo="63.933", slots={"operating_cash_before_interest": "-88.074", "capex": "964.261", "cash_interest": "63.933"}, expected_cash_after_capex_and_interest="-1116.268")
        self.assertEqual(ok["cash_after_capex_and_interest"], "-1116.268")
        with self.assertRaisesRegex(DeltaRefusal, "difference -23.203"):
            cashdef.reconcile(cfo="-152.007", interest_in_cfo="63.933", slots={"operating_cash_before_interest": "-88.074", "capex": "964.261", "cash_interest": "87.136"}, expected_cash_after_capex_and_interest="-1116.268")


if __name__ == "__main__":
    unittest.main()
