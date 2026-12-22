"""R03-16 S4 (R16-H01..H04): typed dated positions, bounded look-through, company links and the fixed-denominator coverage register,
driven by the FROZEN literal contract (F12, F13)."""
import json
import pathlib
import unittest
from decimal import Decimal as D

from v9.delta import etfrel as ER
from v9.delta.contracts import DeltaRefusal

C = json.loads((pathlib.Path(__file__).parent / "fixtures/r0316/FIXTURE_CONTRACT_R03_16_v1.json").read_text())["fixtures"]
CUT = {"utc": "2027-01-15T23:59:59Z"}


class F12HeldFund(unittest.TestCase):
    def test_direct_indirect_and_unresolved_without_double_counting_or_normalising(self):
        e = C["F12"]["spec"]["expect"]; v = ER.look_through(ER.fixture("F12"), "PARENT", "Q", cutoff=CUT)
        self.assertEqual(D(v["direct_total"]), D(e["Q_direct"])); self.assertEqual(D(v["indirect_total"]), D(e["Q_indirect"]))
        self.assertEqual(D(v["gross_long_known"]), D(e["Q_gross_long"])); self.assertEqual(D(v["unresolved_total"]), D(e["unresolved_parent_nav"]))
        self.assertNotIn("0.40", [r["weight"] for r in v["direct"] + v["indirect"]])                       # the held-fund row is never added again
        self.assertNotIn("1", [r["weight"] for r in v["indirect"]]); self.assertIsNone(v["net_exposure"])

    def test_written_option_overlay_never_nets(self):
        v = ER.look_through(ER.fixture("F12"), "OPT", "Q"); self.assertEqual(D(v["gross_long_known"]), D("0.20"))
        self.assertEqual(v["overlays"][0]["market_value_weight"], "-0.02"); self.assertIsNone(v["net_exposure"]); self.assertNotIn("0.18", json.dumps(v))

    def test_wrong_child_date_or_late_publication_leaves_the_layer_unresolved(self):
        for fx in ("F12_wrong_date", "F12_late"):
            v = ER.look_through(ER.fixture(fx), "PARENT", "Q", cutoff=CUT)
            self.assertEqual(D(v["direct_total"]), D("0.10"), fx); self.assertEqual(v["indirect"], [], fx)
            self.assertEqual(D(v["unresolved_total"]), D("0.40"), fx); self.assertTrue(v["unresolved"][0]["why"], fx)

    def test_missing_child_source_bytes_leave_the_layer_unresolved(self):
        x = ER.fixture("F12"); x["F"]["source"]["bytes_verified"] = False; v = ER.look_through(x, "PARENT", "Q", cutoff=CUT)
        self.assertEqual(v["indirect"], []); self.assertEqual(D(v["unresolved_total"]), D("0.40")); self.assertIn("CHILD_SOURCE_BYTES_NOT_SUPPLIED", v["unresolved"][0]["why"])

    def test_swap_child_stops_numeric_look_through(self):
        v = ER.look_through(ER.fixture("F12_swap_child"), "PARENT", "Q", cutoff=CUT); txt = json.dumps(v)
        self.assertNotIn(C["F12"]["spec"]["swap_child"]["forbidden_output"], txt); self.assertNotIn("0.09986", txt)
        self.assertEqual(v["structural_gaps"][0]["kind"], "SWAP_BASED_CHILD"); self.assertEqual(D(v["gross_long_known"]), D(0))

    def test_identity_level_is_the_weakest_contributor(self):
        x = ER.fixture("F12"); x["PARENT"]["positions"][0]["security_id"] = "FICT-Q-1"; x["PARENT"]["positions"][0]["security_id_matches"] = True
        v = ER.look_through(x, "PARENT", "Q", cutoff=CUT); self.assertEqual(v["identity_level"], "ISSUER")

    def test_cycles_detected_and_identity_required(self):
        v = ER.look_through(ER.fixture("cycle"), "A", "Q"); self.assertTrue(v["cycles"])
        x = ER.fixture("F13"); x["SWAPETF"]["identity"].pop("trading_currency")
        with self.assertRaises(DeltaRefusal):
            ER.look_through(x, "SWAPETF", "Q")


class F13Swap(unittest.TestCase):
    def test_index_constituent_is_a_reference_relationship_only(self):
        e = C["F13"]["spec"]["expect"]; v = ER.look_through(ER.fixture("F13"), "SWAPETF", "Q")
        self.assertEqual(v["direct"], []); self.assertIsNone(v["net_exposure"]); self.assertTrue(v["structural_gaps"][0]["reference_constituent"])
        self.assertEqual(e["Q"], "REFERENCE_CONSTITUENT"); self.assertNotIn("0.24965", json.dumps(v))
        link = ER.company_link(v, {"plan": "FP-1", "state": "SHORT_WHEN_DUE", "unpaid": "5", "currency": "USD"})
        self.assertEqual(link["relationship"], "REFERENCE_ONLY"); self.assertIn("an ETF loss percentage", link["not_claimed"]); self.assertNotIn("loss_pct", json.dumps(link))

    def test_missing_link_is_a_gap_not_no_exposure(self):
        v = ER.look_through(ER.fixture("F12_wrong_date"), "F", "Z"); link = ER.company_link(v, {"plan": "FP-1"})
        self.assertEqual(link["relationship"], "NO_TRACED_LINK"); self.assertIn("not 'no exposure'", link["why"])


class Coverage(unittest.TestCase):
    def test_fixed_denominators_never_shrink(self):
        cat = {"etfs": {t: {} for t in ER.ETFS}, "companies": {t: {"coverage": {"state": "PARTIAL"}} for t in ER.COMPANY_CARDS[:3]}}
        cov = ER.coverage(cat, status26={"checker_now_totals": {"MATCHED": 24, "UNRESOLVED": 2}})
        self.assertEqual(cov["denominators"], {"BRIEF": 7, "COMPANY_CARD": 16, "ETF": 10, "DEEP_CASE": 3, "CLAIM_SAMPLE_26": 26})
        self.assertEqual(sum(1 for r in cov["rows"] if r["inventory"] == "COMPANY_CARD"), 16)                  # a missing card stays a row
        self.assertEqual(sum(1 for r in cov["rows"] if r.get("state") == "MISSING_HERE"), 13)
        self.assertTrue(all(r["owner_acceptance"] == "PENDING" for r in cov["rows"])); self.assertFalse(any(r["state"] == "NOT_APPLICABLE" for r in cov["rows"]))


if __name__ == "__main__":
    unittest.main()
