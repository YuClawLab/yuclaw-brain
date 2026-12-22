"""Cash-flow definitions and the XOM FY2025 interest/capex regression (USD millions, ExxonMobil FY2025 10-K,
accession 0000034088-26-000045: CFO 51,970; additions to PP&E 28,358; cash interest 218 in CFO, 1,534 capitalized in
investing, 1,752 total). The numbers are a regression fixture, not approved model inputs."""
import unittest

from v9.delta import cashdef
from v9.delta.contracts import DeltaRefusal

XOM = dict(cfo="51970", interest_in_cfo="218", interest_capitalized="1534", capex_reported="28358")


class XomBridge(unittest.TestCase):
    def test_both_conventions_reconcile_to_the_same_cash(self):
        a = cashdef.interest_capex_bridge(**XOM, capex_includes_capitalized_interest=True, convention="A")
        b = cashdef.interest_capex_bridge(**XOM, capex_includes_capitalized_interest=True, convention="B")
        self.assertEqual(a["slots"], {"operating_cash_before_interest": "52188", "capex": "28358", "cash_interest": "218"})
        self.assertEqual(b["slots"], {"operating_cash_before_interest": "52188", "capex": "26824", "cash_interest": "1752"})
        self.assertEqual(a["reconciliation"]["cash_after_capex_and_interest"], b["reconciliation"]["cash_after_capex_and_interest"])
        self.assertEqual(a["reconciliation"]["cash_after_capex_and_interest"], "23612")          # = CFO − additions to PP&E

    def test_omitted_add_back_fails(self):
        with self.assertRaisesRegex(DeltaRefusal, "ADD_BACK"):
            cashdef.reconcile(cfo="51970", interest_in_cfo="218", slots={"operating_cash_before_interest": "51970", "capex": "28358", "cash_interest": "218"}, expected_cash_after_capex_and_interest="23612")

    def test_double_counted_capitalized_interest_fails(self):
        with self.assertRaisesRegex(DeltaRefusal, "difference -1534"):
            cashdef.reconcile(cfo="51970", interest_in_cfo="218", slots={"operating_cash_before_interest": "52188", "capex": "28358", "cash_interest": "1752"}, expected_cash_after_capex_and_interest="23612")

    def test_total_interest_added_back_fails(self):
        with self.assertRaisesRegex(DeltaRefusal, "ADD_BACK"):
            cashdef.reconcile(cfo="51970", interest_in_cfo="218", slots={"operating_cash_before_interest": "53722", "capex": "26824", "cash_interest": "1752"}, expected_cash_after_capex_and_interest="23612")

    def test_omitted_capitalized_interest_fails(self):
        with self.assertRaisesRegex(DeltaRefusal, "BRIDGE"):          # capex stripped of capitalized interest but interest slot only 218
            cashdef.reconcile(cfo="51970", interest_in_cfo="218", slots={"operating_cash_before_interest": "52188", "capex": "26824", "cash_interest": "218"}, expected_cash_after_capex_and_interest="23612")

    def test_each_cash_outflow_exactly_once_in_both_presentations(self):
        # outflows: capex ex-interest 26,824 + capitalized interest 1,534 + operating interest 218 = 28,576 = PP&E line 28,358 + 218
        inc = cashdef.interest_capex_bridge(**XOM, capex_includes_capitalized_interest=True, convention="A")["slots"]
        exc = cashdef.interest_capex_bridge(**XOM, capex_includes_capitalized_interest=True, convention="B")["slots"]
        out = lambda s: int(s["capex"]) + int(s["cash_interest"])
        self.assertEqual(out(inc), out(exc)); self.assertEqual(out(inc), 26824 + 1534 + 218)
        self.assertEqual(int(inc["operating_cash_before_interest"]) - int(XOM["cfo"]), 218)                     # add-back = interest inside CFO only, never 1,752

    def test_unknown_capex_definition_is_an_interpretation_not_a_number(self):
        r = cashdef.interest_capex_bridge(**XOM, capex_includes_capitalized_interest=None)
        self.assertEqual(r["status"], "INTERPRETATION_REQUIRED"); self.assertEqual(r["difference"], "1534")
        self.assertEqual(r["readings"]["capex_includes_capitalized_interest"]["cash_after_capex_and_all_interest"], "23612")
        self.assertEqual(r["readings"]["capex_excludes_capitalized_interest"]["cash_after_capex_and_all_interest"], "22078")
        self.assertEqual(cashdef.interest_capex_bridge(cfo="1", interest_in_cfo=None, interest_capitalized=None, capex_reported="1", capex_includes_capitalized_interest=True)["status"], "UNKNOWN")


class Classification(unittest.TestCase):
    def fact(self, metric, ptype="FY", unit="USD_million", currency="USD", value="1"):
        return {"metric": metric, "period": {"type": ptype, "label": "x"}, "unit": unit, "currency": currency, "value": value, "entity": "Z", "source_id": "s:Z:0000000001-26-000001"}

    def test_preflight(self):
        self.assertEqual(cashdef.preflight(self.fact("cash_interest_paid_in_operating_activities"), "Y1.cash_interest"), [])
        codes = lambda f, s: {p["code"] for p in cashdef.preflight(f, s)}
        self.assertIn("CLASSIFICATION_MISMATCH", codes(self.fact("contractual_interest_expense"), "Y1.cash_interest"))
        self.assertIn("CLASSIFICATION_MISMATCH", codes(self.fact("notes_2032_holder_put_principal_max", "POINT"), "Y1.mandatory_principal"))
        self.assertIn("CLASSIFICATION_MISMATCH", codes(self.fact("debt_principal_maturities_bucket", "CUSTOM"), "Y1.mandatory_principal"))
        self.assertIn("CLASSIFICATION_MISMATCH", codes(self.fact("operating_cash_flow_reported"), "Y1.operating_cash_before_interest"))
        self.assertIn("PERIOD_TYPE", codes(self.fact("cash_interest_paid_in_operating_activities", "H"), "Y1.cash_interest"))
        self.assertIn("CURRENCY", codes(self.fact("capex_ppe_payments", currency="CAD"), "Y1.capex"))
        self.assertIn("SCALE", codes(self.fact("capex_ppe_payments", unit="USD_thousand"), "Y1.capex"))
        self.assertIn("UNKNOWN_VALUE", codes(self.fact("capex_ppe_payments", value=None), "Y1.capex"))

    def test_capex_definitions_that_are_not_the_cash_line_are_refused(self):
        codes = lambda f, s: {p["code"] for p in cashdef.preflight(f, s)}
        self.assertIn("CLASSIFICATION_MISMATCH", codes(self.fact("cash_capex_non_gaap_total"), "Y1.capex"))       # XOM Cash Capex 28,997
        self.assertIn("CLASSIFICATION_MISMATCH", codes(self.fact("additions_to_ppe_incl_noncash"), "Y1.capex"))   # XOM 31,476 incl. non-cash
        self.assertEqual(codes(self.fact("additions_to_ppe_reported"), "Y1.capex"), set())                        # XOM cash line 28,358

    def test_relative_year_mixed_and_contingent_items_cannot_feed_mandatory_principal(self):
        codes = lambda f, s: {p["code"] for p in cashdef.preflight(f, s)}
        for m in ("finance_debt_undiscounted_principal_band", "contractual_debt_principal_by_relative_year", "noncurrent_financial_debt_incl_leases_by_year", "finance_debt_contingent_cash_flows_band"):
            self.assertIn("CLASSIFICATION_MISMATCH", codes(self.fact(m), "Y1.mandatory_principal"), m)
        self.assertIn("CLASSIFICATION_MISMATCH", codes(self.fact("finance_debt_interest_undiscounted_band"), "Y1.cash_interest"))

    def test_bucket_not_spread_without_scenario(self):
        r = cashdef.allocate_bucket("2750", ["Y2", "Y3"])
        self.assertTrue(all(v["value"] is None and v["epistemic"] == "UNKNOWN" for v in r.values()))
        s = cashdef.allocate_bucket("2750", ["Y2", "Y3"], scenario={"scenario_id": "sc1", "shares": {"Y2": "0.25", "Y3": "0.25"}})
        self.assertEqual(s["Y2"]["epistemic"], "ASSUMED"); self.assertEqual(s["Y2"]["status"], "UNAPPROVED_SCENARIO")
        with self.assertRaises(DeltaRefusal):
            cashdef.allocate_bucket("2750", ["Y2", "Y3"], scenario={"scenario_id": "x", "shares": {"Y2": "0.8", "Y3": "0.8"}})


if __name__ == "__main__":
    unittest.main()
