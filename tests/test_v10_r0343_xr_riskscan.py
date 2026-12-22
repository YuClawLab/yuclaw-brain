"""R03-43 xr: the read-only risk scan (riskscan) on FICTIONAL fixtures. Expected findings were written by hand (Fraction arithmetic, no
product import) BEFORE the scan ran: evidence_r0343_*/xr/EXPECTED/expected_findings.py (copied here; never edited to fit output).
Negative checks (a code must be ABSENT) matter as much as positives. worker check (Claude), not independent.
Before: on 4cfc2a72 v9.delta.riskscan does not exist, and no surface states financing dependence, a relied-on release, a maturity wall
or a blocked-conversion dilution as a finding (behaviour added here, not a regression of earlier behaviour)."""
import copy
import unittest

from v9.delta import fplan as F, riskscan as RS, riskscan_fixtures as RF

ALL = set(RS.CODES)
# fixture -> ({code: (severity, {basis key: value})}, codes that must be absent)   (from EXPECTED_R03_43_XR.json)
EXPECTED = {
    "X01_MANDATORY_BASE": ({"SINGLE_ASSUMPTION_CONTROLS": ("MEDIUM", {"unknown": "U-release"})}, ALL - {"SINGLE_ASSUMPTION_CONTROLS"}),
    "X02_MANDATORY_LOSS20": ({"SINGLE_ASSUMPTION_CONTROLS": ("MEDIUM", {"unknown": "U-release"})}, ALL - {"SINGLE_ASSUMPTION_CONTROLS"}),
    "X03_MANDATORY_OVERRUN20": ({"SINGLE_ASSUMPTION_CONTROLS": ("MEDIUM", {"unknown": "U-release"})}, ALL - {"SINGLE_ASSUMPTION_CONTROLS"}),
    "X04_MANDATORY_BOTH": ({"FIRST_UNMET_PAYMENT": ("HIGH", {"period": "P1", "margin": "-10"}), "SINGLE_ASSUMPTION_CONTROLS": ("MEDIUM", {"unknown": "U-release"})}, {"FLOOR_BREACH", "PUT_OR_ACCELERATION_DATE"}),
    "X05_MANDATORY_PUT80": ({"FIRST_UNMET_PAYMENT": ("HIGH", {"period": "P1", "margin": "-50"}), "PUT_OR_ACCELERATION_DATE": ("HIGH", {"cash_amount": "80"})}, {"SINGLE_ASSUMPTION_CONTROLS", "FLOOR_BREACH"}),
    "X06_DC06E_BLOCKED": ({"DILUTION_OVERHANG": ("MEDIUM", {"state": "UNDETERMINED", "exact_single_shares": "1000000/3"})}, ALL - {"DILUTION_OVERHANG"}),
    "X06B_DC06E_FLOOR": ({"DILUTION_OVERHANG": ("INFO", {"state": "DETERMINED", "new_shares": "333333", "increase": "333333/100000000", "ownership_given_up": "333333/100333333"})}, ALL - {"DILUTION_OVERHANG"}),
    "X07_RESTRICTED_GT_DEBT": ({"FIRST_UNMET_PAYMENT": ("HIGH", {"payment": "DEBT50", "date": "2026-12-04", "due": "50", "unpaid": "40"}), "RUNWAY_BELOW_HORIZON": ("HIGH", {"covered_through": "2026-12-03", "horizon_end": "2026-12-31"}),
                                "RESTRICTED_CASH_COUNTED_AS_USABLE": ("MEDIUM", {"held_not_payable": "200"}), "MATURITY_WALL": ("MEDIUM", {"due_in_horizon": "50", "usable_plus_undrawn": "10"})}, {"FINANCING_DEPENDENCE", "DILUTION_OVERHANG"}),
    "X08_FULLY_FUNDED": ({}, ALL),
    "X09_UNDATED_RECEIPT": ({"UNDATED_INPUT_DECIDES": ("MEDIUM", {"items": ["R6"], "payment": "P10", "unpaid_dated": "6"}), "MATURITY_WALL": ("MEDIUM", {"due_in_horizon": "10", "usable_plus_undrawn": "4"})},
                            {"FIRST_UNMET_PAYMENT", "RUNWAY_BELOW_HORIZON"}),
    "X10_FX_CONFLICT": ({"FX_QUOTATION_CONFLICT": ("MEDIUM", {"plan_currency": "CAD"})}, ALL - {"FX_QUOTATION_CONFLICT"}),
    "X11_FINANCING_DEPENDENCE": ({"FINANCING_DEPENDENCE": ("MEDIUM", {"item": "D20", "without_unpaid": "15", "without_payment": "P25"})}, ALL - {"FINANCING_DEPENDENCE"}),
    "X12_EXPECTED_CLOSE": ({"FIRST_UNMET_PAYMENT": ("HIGH", {"payment": "P25", "unpaid": "15"}), "RUNWAY_BELOW_HORIZON": ("HIGH", {"covered_through": "2026-12-03"}),
                           "UNDRAWN_FACILITY_CONDITIONAL": ("MEDIUM", {"item": "D20", "reason": "EXPECTED_CLOSE_NOT_CONFIRMED"})}, {"MATURITY_WALL", "FINANCING_DEPENDENCE"}),
    "X13_UNFUNDED_LEG": ({"FIRST_UNMET_PAYMENT": ("HIGH", {"payment": "CV:maturity", "unpaid": "25"}), "RUNWAY_BELOW_HORIZON": ("HIGH", {"covered_through": "2026-12-19"}),
                         "PUT_OR_ACCELERATION_DATE": ("HIGH", {}), "MATURITY_WALL": ("MEDIUM", {"due_in_horizon": "30", "usable_plus_undrawn": "5"})}, {"DILUTION_OVERHANG"}),
    "X14_RELEASE_RELIED": ({"RESTRICTED_CASH_COUNTED_AS_USABLE": ("MEDIUM", {"item": "REL20", "without_unpaid": "15"}), "MATURITY_WALL": ("MEDIUM", {"due_in_horizon": "25", "usable_plus_undrawn": "10"})},
                           {"FIRST_UNMET_PAYMENT", "FINANCING_DEPENDENCE"}),
    # R03-44 yc (XR-D02): the release's source is not declared, so P25's shortfall is not a confirmed failure: MEDIUM, dependency stated, no runway finding
    "X14B_RELEASE_MOVED_NOTHING": ({"FIRST_UNMET_PAYMENT": ("MEDIUM", {"payment": "P25", "unpaid": None, "unpaid_computed": "15", "depends_on": "TRANSFER_SOURCE"}),
                                   "RESTRICTED_CASH_COUNTED_AS_USABLE": ("MEDIUM", {}), "MATURITY_WALL": ("MEDIUM", {"due_in_horizon": "25", "usable_plus_undrawn": "10"})}, {"FINANCING_DEPENDENCE", "RUNWAY_BELOW_HORIZON"}),
    "X15_UNSOURCED": ({"STALE_OR_UNSOURCED_INPUT": ("INFO", {"items": ["ops"]})}, ALL - {"STALE_OR_UNSOURCED_INPUT"}),
    "X16_CALENDAR_PAYMENT": ({"FIRST_UNMET_PAYMENT": ("HIGH", {"date": "2027-02-10", "shortfall": "50"})}, ALL - {"FIRST_UNMET_PAYMENT"}),
    "X17_CALENDAR_RESTRICTED": ({"FIRST_UNMET_PAYMENT": ("HIGH", {"date": "2027-02-10", "shortfall": "50"}), "UNDATED_INPUT_DECIDES": ("MEDIUM", {"items": ["release"]})}, ALL - {"FIRST_UNMET_PAYMENT", "UNDATED_INPUT_DECIDES"}),
    "X18_FLOOR20_LOSS20": ({"FLOOR_BREACH": ("HIGH", {"value": "10", "threshold": "20"})}, {"FIRST_UNMET_PAYMENT"}),
}


class Expected(unittest.TestCase):
    def test_every_fixture_matches_the_hand_expected_findings(self):
        self.assertEqual(set(EXPECTED), set(RF.NAMES))
        for name, (present, absent) in EXPECTED.items():
            with self.subTest(fixture=name):
                fs = RF.scan(name)
                for code, (sev, basis) in present.items():
                    hits = [f for f in fs if f["code"] == code and f["severity"] == sev and all(f["basis"].get(k) == v for k, v in basis.items())]
                    self.assertTrue(hits, f"{name}: no {code}/{sev} with {basis}; got {[(f['code'], f['severity']) for f in fs]}")
                self.assertFalse({f["code"] for f in fs} & set(absent), f"{name}: false positive")

    def test_mandatory_counterexamples(self):
        f = next(f for f in RF.scan("X04_MANDATORY_BOTH") if f["code"] == "FIRST_UNMET_PAYMENT")
        self.assertEqual((f["clears_if"]["kind"], f["clears_if"]["required"]), ("INPUT_REACHES", "150"))         # -10 + (R-140) >= 0 -> R = 150 <= 180
        p = next(f for f in RF.scan("X05_MANDATORY_PUT80") if f["code"] == "PUT_OR_ACCELERATION_DATE")["clears_if"]
        self.assertEqual((p["kind"], p["at"], p["still_short"], p["needed_one_for_one"], p["cap"]), ("BOUND_EXCEEDED", "180", "10", "190", "180"))
        s1 = next(f for f in RF.scan("X01_MANDATORY_BASE") if f["code"] == "SINGLE_ASSUMPTION_CONTROLS")["basis"]
        self.assertEqual((s1["a"]["margin"], s1["b"]["margin"]), ("-110", "70"))
        for n in ("X01_MANDATORY_BASE", "X02_MANDATORY_LOSS20", "X03_MANDATORY_OVERRUN20", "X04_MANDATORY_BOTH"):
            self.assertNotIn("U-fee", [f["basis"].get("unknown") for f in RF.scan(n)], n)                              # a fee of 5 never flips the answer

    def test_blocked_conversion_is_never_a_determinate_count(self):
        fs = RF.scan("X06_DC06E_BLOCKED"); d = [f for f in fs if f["code"] == "DILUTION_OVERHANG"]
        self.assertEqual(len(d), 1); self.assertEqual(d[0]["basis"]["state"], "UNDETERMINED")
        self.assertNotIn("new_shares", d[0]["basis"]); self.assertNotIn("after", d[0]["basis"])

    def test_release_short_is_reported(self):
        r = [f for f in RF.scan("X14B_RELEASE_MOVED_NOTHING") if f["basis"].get("trigger") == "RELEASE_MOVED_LESS"]
        self.assertEqual([(f["basis"]["item"], f["basis"]["stated"], f["basis"]["moved"], f["basis"]["short"]) for f in r], [("REL20", "20", "0", "20")])

    def test_scan_changes_no_result_and_no_input(self):
        for name in ("X07_RESTRICTED_GT_DEBT", "X11_FINANCING_DEPENDENCE", "X06_DC06E_BLOCKED"):
            p = RF.fixture(name)[1]; before = copy.deepcopy(p); dg = F.run(p)["result_digest"]
            RS.scan_plan(p)
            self.assertEqual(p, before); self.assertEqual(F.run(p)["result_digest"], dg)

    def test_every_finding_is_typed_and_worded_factually(self):
        for name in RF.NAMES:
            for f in RF.scan(name):
                self.assertIn(f["severity"], RS.SEVERITIES); self.assertEqual(f["severity_rule"], RS.SEVERITY_RULE[f["code"]])
                self.assertIn(f["evidence"]["state"], ("CITED", "PARTLY_CITED", "NOT_EVIDENCED"))
                for k in ("clears_if", "next_action", "basis"):
                    self.assertTrue(f[k])


if __name__ == "__main__":
    unittest.main()
