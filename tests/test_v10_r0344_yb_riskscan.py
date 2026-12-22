"""R03-44 yb: the risk scan on FICTIONAL fixtures — kinds of finding, per-share questions, saved financing alternatives, dependence when a
payment already fails, the bounded and stated dependence check, plans the engine cannot compute, and the MATURITY_WALL dated-engine row.

Expected values were written BEFORE the implementation ran, by hand with fractions.Fraction and no product import:
evidence_r0344_20261214T071859Z/yb/EXPECTED/expected_r0344_yb.py -> EXPECTED_R0344_YB.json (sha256 7a5c7033…). They are copied here
verbatim (never edited to fit output). worker check (Claude), not independent.

Before (cb0937ea): CASH_PER_SHARE_BELOW_THRESHOLD / RESULT_NOT_DETERMINED / scan_financing / class / coverage do not exist; a per-share
question gave no finding; an INVALID plan gave [] (YB-D01, a behavioural failure shown by evidence yb/logs/probe_*_on_cb0937ea.log);
FINANCING_DEPENDENCE ran only when every payment was paid and stopped silently after 8 removals; unnamed evidence inputs read "None" (YB-D02)."""
import copy
import re
import unittest

from v9.delta import fplan as F, riskscan as RS, riskscan_fixtures as RF, riskscan_view as RSV

ALL = set(RS.CODES)
FORBIDDEN = ("probability", "likely", "likelihood", "chance of", "probabilité", "probable")

# fixture -> {code: (severity, class, {basis key: value})}, absent codes      (from EXPECTED_R0344_YB.json)
EXPECTED = {
    "Y01_PER_SHARE_BELOW": ({"CASH_PER_SHARE_BELOW_THRESHOLD": ("HIGH", "OBSERVED", {"period": "P1", "value": "0.3", "margin": "-0.2", "cash": "30", "shares": "100", "threshold": "0.5"}),
                             "SINGLE_ASSUMPTION_CONTROLS": ("MEDIUM", "HYPOTHETICAL", {"unknown": "U-release"})},
                            {"FIRST_UNMET_PAYMENT", "FLOOR_BREACH", "RESULT_NOT_DETERMINED", "PUT_OR_ACCELERATION_DATE"}),
    "Y02_PER_SHARE_DILUTED": ({"CASH_PER_SHARE_BELOW_THRESHOLD": ("HIGH", "OBSERVED", {"period": "P1", "value": "0.2", "margin": "-0.05", "cash": "30", "shares": "150", "shares_baseline": "100", "threshold": "0.25"}),
                               "SINGLE_ASSUMPTION_CONTROLS": ("MEDIUM", "HYPOTHETICAL", {"unknown": "U-release"})},
                              {"FIRST_UNMET_PAYMENT", "FLOOR_BREACH", "RESULT_NOT_DETERMINED"}),
    "Y03_PER_SHARE_SCALE_UNKNOWN": ({"RESULT_NOT_DETERMINED": ("MEDIUM", "INCOMPLETE", {"state": "UNRESOLVED"})}, {"CASH_PER_SHARE_BELOW_THRESHOLD", "FIRST_UNMET_PAYMENT", "SINGLE_ASSUMPTION_CONTROLS"}),
    "Y04_DEPENDENCE_WHEN_FAILING": ({"FIRST_UNMET_PAYMENT": ("HIGH", "OBSERVED", {"payment": "P40", "date": "2026-12-10", "unpaid": "35"}),
                                     "RUNWAY_BELOW_HORIZON": ("HIGH", "OBSERVED", {"covered_through": "2026-12-09", "horizon_end": "2026-12-31"}),
                                     "MATURITY_WALL": ("MEDIUM", "POTENTIAL", {"rule": "STATED_INPUT_RULE", "due_in_horizon": "65", "usable_plus_undrawn": "40", "gap": "25"}),
                                     "FINANCING_DEPENDENCE": ("MEDIUM", "HYPOTHETICAL", {"item": "D20", "base_state": "ALREADY_FAILS", "without_payment": "P25", "without_date": "2026-12-03", "without_unpaid": "15", "newly_unpaid": ["P25"]})},
                                    {"RESTRICTED_CASH_COUNTED_AS_USABLE", "DILUTION_OVERHANG", "RESULT_NOT_DETERMINED"}),
    "Y05_TWENTY_SIX_DRAWS": ({"FINANCING_DEPENDENCE": ("MEDIUM", "HYPOTHETICAL", {"without_payment": "P26", "without_unpaid": "1", "base_state": "ALL_PAID"})}, {"FIRST_UNMET_PAYMENT", "MATURITY_WALL", "RESULT_NOT_DETERMINED"}),
    "Y06_INVALID_PLAN": ({"RESULT_NOT_DETERMINED": ("MEDIUM", "INCOMPLETE", {"state": "INVALID"})}, {"FIRST_UNMET_PAYMENT", "RUNWAY_BELOW_HORIZON", "MATURITY_WALL", "FINANCING_DEPENDENCE"}),
    "F2-EQ": ({"DILUTION_OVERHANG": ("INFO", "HYPOTHETICAL", {"state": "DETERMINED", "new_shares": "20", "opening_shares": "100", "ownership_given_up": "1/6"})}, {"RESULT_NOT_DETERMINED", "UNDRAWN_FACILITY_CONDITIONAL"}),
    "F3-CV": ({"DILUTION_OVERHANG": ("INFO", "HYPOTHETICAL", {"state": "DETERMINED", "new_shares": "10", "ownership_given_up": "1/11"})}, set()),
    "F2-DB": ({"PUT_OR_ACCELERATION_DATE": ("INFO", "HYPOTHETICAL", {"kind": "MATURITY", "date": "2028-03-01", "cash_amount": "40"})}, {"DILUTION_OVERHANG"}),
    "F3-RD": ({"PUT_OR_ACCELERATION_DATE": ("INFO", "HYPOTHETICAL", {"kind": "REDEEM", "date": "2027-06-30", "cash_amount": "30"})}, set()),
    "F4-unknown": ({"UNDRAWN_FACILITY_CONDITIONAL": ("MEDIUM", "POTENTIAL", {"reason": "GATE_NOT_TRUE"}), "RESULT_NOT_DETERMINED": ("MEDIUM", "INCOMPLETE", {})}, set()),
    "F2-EQ-no-price": ({"DILUTION_OVERHANG": ("MEDIUM", "INCOMPLETE", {"state": "UNDETERMINED"}), "RESULT_NOT_DETERMINED": ("MEDIUM", "INCOMPLETE", {})}, set()),
}
CLASSES_EXISTING = {"X07_RESTRICTED_GT_DEBT": {"FIRST_UNMET_PAYMENT": "OBSERVED", "RUNWAY_BELOW_HORIZON": "OBSERVED", "RESTRICTED_CASH_COUNTED_AS_USABLE": "OBSERVED", "MATURITY_WALL": "POTENTIAL"},
                    "X11_FINANCING_DEPENDENCE": {"FINANCING_DEPENDENCE": "HYPOTHETICAL"}, "X09_UNDATED_RECEIPT": {"UNDATED_INPUT_DECIDES": "INCOMPLETE", "MATURITY_WALL": "POTENTIAL"},
                    "X06_DC06E_BLOCKED": {"DILUTION_OVERHANG": "INCOMPLETE"}, "X06B_DC06E_FLOOR": {"DILUTION_OVERHANG": "OBSERVED"}, "X01_MANDATORY_BASE": {"SINGLE_ASSUMPTION_CONTROLS": "HYPOTHETICAL"},
                    "X12_EXPECTED_CLOSE": {"UNDRAWN_FACILITY_CONDITIONAL": "POTENTIAL"}, "X14_RELEASE_RELIED": {"RESTRICTED_CASH_COUNTED_AS_USABLE": "HYPOTHETICAL"}, "X10_FX_CONFLICT": {"FX_QUOTATION_CONFLICT": "INCOMPLETE"},
                    "X15_UNSOURCED": {"STALE_OR_UNSOURCED_INPUT": "INCOMPLETE"}, "X05_MANDATORY_PUT80": {"PUT_OR_ACCELERATION_DATE": "OBSERVED", "FIRST_UNMET_PAYMENT": "OBSERVED"}}


def scan(name, cov=None):
    return RF.scan(name, cov)


class Expected(unittest.TestCase):
    def test_new_fixtures_match_the_hand_expected_findings(self):
        self.assertEqual(set(EXPECTED), set(RF.NAMES_R0344) | set(RF.ALTERNATIVES_R0344))
        for name, (present, absent) in EXPECTED.items():
            with self.subTest(fixture=name):
                fs = scan(name)
                for code, (sev, cls, basis) in present.items():
                    hits = [f for f in fs if f["code"] == code and f["severity"] == sev and f["class"] == cls and all(f["basis"].get(k) == v for k, v in basis.items())]
                    self.assertTrue(hits, f"{name}: no {code}/{sev}/{cls} with {basis}; got {[(f['code'], f['severity'], f['class']) for f in fs]}")
                self.assertFalse({f["code"] for f in fs} & set(absent), f"{name}: false positive")

    def test_per_share_clearing_values(self):
        c1 = next(f for f in scan("Y01_PER_SHARE_BELOW") if f["code"] == "CASH_PER_SHARE_BELOW_THRESHOLD")["clears_if"]
        c2 = next(f for f in scan("Y02_PER_SHARE_DILUTED") if f["code"] == "CASH_PER_SHARE_BELOW_THRESHOLD")["clears_if"]
        self.assertEqual((c1["kind"], c1["required"]), ("INPUT_REACHES", "160"))                    # R - 110 = 0.5 x 100
        self.assertEqual((c2["kind"], c2["required"]), ("INPUT_REACHES", "147.5"))                  # R - 110 = 0.25 x 150
        for n in ("Y01_PER_SHARE_BELOW", "Y02_PER_SHARE_DILUTED"):
            self.assertNotIn("U-fee", [f["basis"].get("unknown") for f in scan(n)], n)              # fee 0 / 5 both fail: no flip
        miss = next(f for f in scan("Y03_PER_SHARE_SCALE_UNKNOWN") if f["code"] == "RESULT_NOT_DETERMINED")["basis"]["missing"]
        self.assertTrue(any(str(m).startswith("SHARE_SCALE_UNKNOWN") for m in miss), miss)

    def test_financing_alternative_missing_terms_are_named(self):
        f = next(f for f in scan("F4-unknown") if f["code"] == "RESULT_NOT_DETERMINED")
        self.assertEqual([m["field"] for m in f["basis"]["missing"]], ["availability_date"])
        f = next(f for f in scan("F2-EQ-no-price") if f["code"] == "RESULT_NOT_DETERMINED")
        self.assertEqual([m["field"] for m in f["basis"]["missing"]], ["issue_price"])
        d = next(f for f in scan("F2-EQ-no-price") if f["code"] == "DILUTION_OVERHANG")["basis"]
        self.assertNotIn("new_shares", d); self.assertEqual(d["blocked_by"], ["issue_price"])

    def test_dependence_bound_is_stated_with_the_items_not_checked(self):
        cov = {}; fs = scan("Y05_TWENTY_SIX_DRAWS", cov)
        self.assertEqual(sum(1 for f in fs if f["code"] == "FINANCING_DEPENDENCE"), 24)
        c = next(c_ for c_ in cov["checks"] if c_["check"] == "FINANCING_DEPENDENCE")
        self.assertEqual((c["state"], c["candidates"], c["checked"], c["limit"], c["not_checked"]), ("LIMITED", 26, 24, 24, ["D25", "D26"]))
        cov = {}; scan("X11_FINANCING_DEPENDENCE", cov)
        c = next(c_ for c_ in cov["checks"] if c_["check"] == "FINANCING_DEPENDENCE")
        self.assertEqual((c["state"], c["candidates"], c["checked"], c["not_checked"]), ("RAN", 1, 1, []))

    def test_refused_rerun_is_named_not_dropped(self):
        # IR43-S1-06 residual: draw D20 (20) then repay RP5 (5) on the same facility; without D20 the repayment exceeds the outstanding 0, the
        # engine refuses the rerun (INVALID, OVER_REPAYMENT). cb0937ea dropped it silently (no finding, no row); now it is NOT ASSESSED by name.
        p = RF._plan("na", opening={"as_of": F._d(1), "pools": [F._pool("10")]}, facilities=[F._fac()], obligations=[F._ob("P25", 3, "25")],
                     actions=[F._draw("D20", 2, "20"), {"id": "RP5", "kind": "REPAY", "facility": "F", "amount": "5", "date": F._d(4), "use": "debt", "entity": F.E0, "label": "Repay 5", "origin": "ASSUMPTION"}])
        cov = {}; fs = RS.scan_plan(p, coverage=cov)
        self.assertEqual(fs, [])
        c = next(c_ for c_ in cov["checks"] if c_["check"] == "FINANCING_DEPENDENCE")
        self.assertEqual((c["state"], c["checked"], c["not_assessed"]), ("LIMITED", 0, [{"item": "D20", "code": "INVALID"}]))
        # the bound forced to 0: every candidate is listed as not checked (no silent drop)
        p = RF.fixture("X11_FINANCING_DEPENDENCE")[1]; cov = {}
        fs = RS.scan_plan(copy.deepcopy(p), max_counterfactuals=0, coverage=cov)
        self.assertNotIn("FINANCING_DEPENDENCE", {f["code"] for f in fs})
        c = next(c_ for c_ in cov["checks"] if c_["check"] == "FINANCING_DEPENDENCE")
        self.assertEqual((c["state"], c["not_checked"]), ("LIMITED", ["D20"]))

    def test_invalid_plan_is_a_finding_and_other_checks_are_marked_not_run(self):
        cov = {}; fs = scan("Y06_INVALID_PLAN", cov)
        self.assertEqual([(f["code"], [p_["code"] for p_ in f["basis"]["problems"]]) for f in fs], [("RESULT_NOT_DETERMINED", ["CAPACITY_EXCEEDED"])])
        nr = {c_["check"] for c_ in cov["checks"] if c_["state"] == "NOT_RUN"}
        self.assertEqual(nr, set(RS.PLAN_CHECKS) - {"RESULT_NOT_DETERMINED"})

    def test_maturity_wall_rule_unchanged_with_the_dated_engine_row(self):
        w7 = next(f for f in scan("X07_RESTRICTED_GT_DEBT") if f["code"] == "MATURITY_WALL")["basis"]
        self.assertEqual((w7["due_in_horizon"], w7["usable_plus_undrawn"], w7["rule"]), ("50", "10", "STATED_INPUT_RULE"))
        self.assertEqual((w7["dated_engine"]["first_unmet"], w7["dated_engine"]["date"], w7["dated_engine"]["unpaid"]), ("DEBT50", "2026-12-04", "40"))
        w14 = next(f for f in scan("X14_RELEASE_RELIED") if f["code"] == "MATURITY_WALL")["basis"]
        self.assertEqual((w14["due_in_horizon"], w14["usable_plus_undrawn"]), ("25", "10"))
        self.assertEqual((w14["dated_engine"]["first_unmet"], w14["dated_engine"]["all_paid"]), (None, True))
        w4 = next(f for f in scan("Y04_DEPENDENCE_WHEN_FAILING") if f["code"] == "MATURITY_WALL")["basis"]["dated_engine"]
        self.assertEqual((w4["first_unmet"], w4["date"], w4["unpaid"]), ("P40", "2026-12-10", "35"))
        en = RSV.describe(next(f for f in scan("X14_RELEASE_RELIED") if f["code"] == "MATURITY_WALL"), "en")["basis"]
        self.assertIn("Stated-input rule (potential risk)", en); self.assertIn("Dated payment engine (observed): every listed payment is paid", en)

    def test_classes_of_the_existing_findings(self):
        for name, want in CLASSES_EXISTING.items():
            got = {}
            for f in scan(name):
                got.setdefault(f["code"], set()).add(f["class"])
            for code, cls in want.items():
                self.assertIn(cls, got.get(code, set()), (name, code, got))

    def test_existing_results_and_inputs_unchanged_by_the_scan(self):
        for name in ("Y04_DEPENDENCE_WHEN_FAILING", "Y05_TWENTY_SIX_DRAWS"):
            p = RF.fixture(name)[1]; before = copy.deepcopy(p); dg = F.run(p)["result_digest"]
            RS.scan_plan(p)
            self.assertEqual(p, before); self.assertEqual(F.run(p)["result_digest"], dg)


class Wording(unittest.TestCase):
    PARTS = ("title", "basis", "why", "trigger", "source", "assumptions", "unknown", "next", "clears", "evidence", "class")

    def test_every_row_has_the_seven_parts_in_both_languages(self):
        self.assertEqual(set(RSV.TITLE["en"]), ALL); self.assertEqual(set(RSV.TITLE["fr"]), ALL); self.assertEqual(set(RSV.RULE_FR), ALL)
        self.assertEqual(set(RSV.WHY["en"]), ALL); self.assertEqual(set(RSV.WHY["fr"]), ALL)
        for name in list(RF.NAMES) + list(RF.NAMES_R0344) + list(RF.ALTERNATIVES_R0344):
            for f in scan(name):
                en, fr = RSV.describe(f, "en"), RSV.describe(f, "fr")
                for k in self.PARTS:
                    with self.subTest(fixture=name, code=f["code"], part=k):
                        self.assertTrue(en[k] and fr[k]); self.assertNotEqual(en[k], fr[k])
                        for t in (en[k], fr[k]):
                            self.assertNotIn("{", t); self.assertNotIn("None", t)
                            self.assertFalse(any(x in t.lower() for x in FORBIDDEN), t)
                        self.assertNotIn("'", fr[k])                                                    # typographic apostrophes
                        self.assertIsNone(re.search(r"[^ ] [:;!?](\s|$)", fr[k] + " "), fr[k])          # no ordinary space before : ; ! ?

    def test_unnamed_inputs_are_not_shown_as_none(self):          # YB-D02 (cb0937ea: 'NOT EVIDENCED … (None: assumption, CONV: assumption)')
        for name in ("X06_DC06E_BLOCKED", "X13_UNFUNDED_LEG"):
            for f in scan(name):
                self.assertNotIn(None, [x["item"] for x in f["evidence"]["not_evidenced"]], (name, f["code"]))
                self.assertNotIn("None", RSV.describe(f, "en")["evidence"], (name, f["code"]))

    def test_dependence_when_failing_says_observed_and_hypothetical(self):
        f = next(f for f in scan("Y04_DEPENDENCE_WHEN_FAILING") if f["code"] == "FINANCING_DEPENDENCE")
        en, fr = RSV.describe(f, "en")["basis"], RSV.describe(f, "fr")["basis"]
        self.assertEqual(en, "P40 on 2026-12-10 already fails with the draw D20 (observed). Rerun without the draw D20 of 20 on 2026-12-02 (hypothetical): P25 on 2026-12-03 would also be short 15 (USD millions).")
        self.assertIn("(observé)", fr); self.assertIn("(hypothétique)", fr)

    def test_per_share_sentence(self):
        f = next(f for f in scan("Y02_PER_SHARE_DILUTED") if f["code"] == "CASH_PER_SHARE_BELOW_THRESHOLD")
        en = RSV.describe(f, "en")["basis"]
        self.assertIn("= 0.2 USD per share, against the condition >= 0.25", en); self.assertIn("goes from 100 (case baseline) to 150 at the period end", en)
        self.assertIn("USD par action", RSV.describe(f, "fr")["basis"])


if __name__ == "__main__":
    unittest.main()
