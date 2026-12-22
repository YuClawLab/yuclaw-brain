"""R03-45 zb: the risk scan completes order §09 (fields of a finding; a missing value is never zero) and removes the three limited capabilities of
order §10: cash per diluted share trend (§10A), material evidence changes linked to findings (§10B), conflicting saved assumptions (§10C).
FICTIONAL data only (riskscan_fixtures; an isolated practice workspace in a temp dir). worker check (Claude), not independent.

Expected values were written BY HAND before the implementation ran (no product import, fractions.Fraction):
evidence_r0345_20261215T005409Z/zb/EXPECTED/expected_r0345_zb.py -> EXPECTED_R0345_ZB.json (sha256 2f0bc9d2…) and the FX addendum
expected_r0345_zb_fx_addendum.py (the first FX fixture stated a rate as '20/27', which the calendar editor refuses; restated with decimals).
They are copied here verbatim (never edited to fit output).

Before (85da5e77, shown by running this file against the base with only the new fixture module overlaid — see zb/logs/tests_on_base.log):
no CASH_PER_SHARE_DETERIORATION / MATERIAL_EVIDENCE_CHANGE / CONFLICTING_SAVED_ASSUMPTIONS finding is produced for these inputs; a plan whose
only problem is a payment with no date gave no finding at all (ZB-D01); MATURITY_WALL stated an unknown facility capacity as availability 0
(ZB-D02); findings carried no company / project / scenario / currency fields (§09)."""
import copy
import hashlib
import pathlib
import tempfile
import unittest
from fractions import Fraction

from v9.delta import fplan as F, riskscan as RS, riskscan_fixtures as RF

# ---------------------------------------------------------------- expected (EXPECTED_R0345_ZB.json, verbatim)
TREND = {"T1_BOTH": {"periods": [("P1", "30", "100", "3/10"), ("P2", "20", "125", "4/25")], "cause": "BOTH", "change": "-7/50", "cash_only": "1/5", "shares_only": "6/25"},
         "T2_SHARES": {"periods": [("P1", "30", "100", "3/10"), ("P2", "30", "150", "1/5")], "cause": "INCREASED_SHARES", "change": "-1/10", "cash_only": "3/10", "shares_only": "1/5"},
         "T3_CASH": {"periods": [("P1", "30", "100", "3/10"), ("P2", "10", "100", "1/10")], "cause": "REDUCED_CASH", "change": "-1/5", "cash_only": "1/10", "shares_only": "3/10"}}
NO_TREND_FINDING = ("T4_IMPROVES", "T5_SCALE_UNKNOWN")
CONFLICTS_PLANS = [("PAYMENT", "P30", ("A", "B"), "amount", ("30", "35"), "CONTRADICTION", "MEDIUM", "INCOMPLETE", "SAME_SOURCE_REF"),
                   ("FACILITY", "RCF", ("A", "B"), "capacity", ("30", "50"), "CONTRADICTION", "MEDIUM", "INCOMPLETE", "SAME_SOURCE_REF"),
                   ("FACILITY", "RCF", ("B", "C"), "capacity", ("50", "30"), "CONTRADICTION", "MEDIUM", "INCOMPLETE", "SAME_SOURCE_REF"),
                   ("PAYMENT", "P30", ("A", "C"), "amount", ("30", "25"), "INTENDED_ALTERNATIVE", "INFO", "HYPOTHETICAL", "DERIVED_FROM")]
FX_PAIRS = {("X1", "X2"): "CONTRADICTION", ("X1", "X3"): "INTENDED_ALTERNATIVE", ("X2", "X3"): "CONTRADICTION", ("X2", "X4"): "CONTRADICTION", ("X3", "X4"): "CONTRADICTION"}
FX_EFFECTIVE = {"X1": "5/4", "X2": "7/5", "X3": "13/10", "X4": "5/4"}
EVIDENCE = {"path": "obligations.0.schedule.P1", "old": "150", "new": "190", "old_status": "HOLDS", "new_status": "FAILS", "kind": "NEW_DISCLOSURE", "publication": "2026-11-01",
            "conclusion": "CHANGES", "review_required": True, "pins": 1, "revised": 2}
FACTS = {"Y04": {"amount": "35", "measures": "unpaid", "currency": "USD", "unit": "USD millions", "date": "2026-12-10", "obligation": "P40", "scenario": "ALL_TESTED"},
         "X07": {"amount": "40", "measures": "gap", "currency": "USD", "date": "2026-12-31", "scenario": "STATED_INPUT_RULE"},
         "Y01": {"amount": "3/10", "measures": "per_share", "currency": "USD", "date": "P1", "scenario": "BASE_CASE"}}


def _one(fs, code, **basis):
    hits = [f for f in fs if f["code"] == code and all(f["basis"].get(k) == v for k, v in basis.items())]
    assert len(hits) == 1, (code, basis, [(f["code"], f["basis"].get("payment")) for f in fs])
    return hits[0]


class Trend(unittest.TestCase):
    """§10A: one question's own period ends, compatible by construction; the cause is computed, never guessed."""

    def test_trend_matches_hand_values(self):
        for name, exp in TREND.items():
            with self.subTest(fixture=name):
                f = _one(RF.scan(name), "CASH_PER_SHARE_DETERIORATION")
                self.assertEqual((f["severity"], f["class"]), ("MEDIUM", "OBSERVED"))
                b = f["basis"]
                self.assertEqual([(p["period"], p["cash"], p["shares"], p["value"]) for p in b["periods"]], exp["periods"])
                self.assertEqual((b["cause"], b["change"], b["cash_only"], b["shares_only"]), (exp["cause"], exp["change"], exp["cash_only"], exp["shares_only"]))
                self.assertEqual(b["status"], "HOLDS")                    # the question itself holds: the trend is a finding of its own
                self.assertNotIn("CASH_PER_SHARE_BELOW_THRESHOLD", {g["code"] for g in RF.scan(name)})

    def test_no_trend_finding_when_improving_or_units_not_stated(self):
        for name in NO_TREND_FINDING:
            with self.subTest(fixture=name):
                cov = {}
                self.assertNotIn("CASH_PER_SHARE_DETERIORATION", {f["code"] for f in RF.scan(name, cov)})
        cov = {}; RF.scan("T5_SCALE_UNKNOWN", cov)
        c = next(c for c in cov["checks"] if c["check"] == "CASH_PER_SHARE_DETERIORATION")
        self.assertEqual((c["state"], c["trend"], c["why"]), ("LIMITED", "NOT_BUILT", "UNITS_NOT_STATED"))

    def test_single_period_question_says_why_no_trend(self):
        cov = {}; RF.scan("Y01_PER_SHARE_BELOW", cov)
        c = next(c for c in cov["checks"] if c["check"] == "CASH_PER_SHARE_DETERIORATION")
        self.assertEqual((c["trend"], c["why"]), ("NOT_BUILT", "ONE_PERIOD_ONLY"))

    def test_compatibility_rule_never_combines_incompatible_questions(self):
        s1, c1 = RF.trend_question("T1_BOTH", entity="ZZTR"); s2, c2 = RF.trend_question("T1_BOTH", entity="ZZTR", unit="USD thousands; million shares")
        s3, c3 = RF.trend_question("T2_SHARES", entity="ZZTR")
        tc = RS.trend_compatibility([({"id": "a"}, s1, c1), ({"id": "b"}, s2, c2), ({"id": "c"}, s3, c3), ({"id": "d"}, copy.deepcopy(s1), copy.deepcopy(c1))])
        w = {x["with"]: x for x in tc["a"]}
        self.assertFalse(w["b"]["combined"]); self.assertIn("DIFFERENT_UNITS", w["b"]["why"])
        self.assertFalse(w["c"]["combined"]); self.assertEqual(w["c"]["why"], ["DIFFERENT_SCENARIO_ASSUMPTIONS"])
        self.assertTrue(w["d"]["combined"])                                    # same case, units and scenario: the same observations


class FactsAndMissing(unittest.TestCase):
    """§09: every finding states company, project, scenario, amount (what it measures), currency, date, payment — or says not stated / not applicable."""

    def test_fields_of_existing_findings(self):
        for fx, code, exp in (("Y04_DEPENDENCE_WHEN_FAILING", "FIRST_UNMET_PAYMENT", FACTS["Y04"]), ("X07_RESTRICTED_GT_DEBT", "MATURITY_WALL", FACTS["X07"]),
                              ("Y01_PER_SHARE_BELOW", "CASH_PER_SHARE_BELOW_THRESHOLD", FACTS["Y01"])):
            with self.subTest(fixture=fx):
                fa = next(f for f in RF.scan(fx) if f["code"] == code)["facts"]
                # the engine writes a terminating value as a decimal ('0.3'); the hand value is an exact fraction ('3/10'): compared as numbers
                self.assertEqual((Fraction(fa["amount"]["value"]), fa["amount"]["measures"]), (Fraction(exp["amount"]), exp["measures"]))
                self.assertEqual(fa["currency"]["value"], exp["currency"]); self.assertEqual(fa["date"]["value"], exp["date"]); self.assertEqual(fa["scenario"]["value"], exp["scenario"])
                if "obligation" in exp:
                    self.assertEqual(fa["obligation"]["value"], exp["obligation"])
                if "unit" in exp:
                    self.assertEqual(fa["unit"]["value"], exp["unit"])

    def test_every_finding_has_every_field_with_a_state(self):
        names = list(RF.NAMES) + list(RF.NAMES_R0344) + list(RF.ALTERNATIVES_R0344) + list(RF.NAMES_R0345_TREND)
        for name in names:
            for f in RF.scan(name):
                with self.subTest(fixture=name, code=f["code"]):
                    self.assertEqual(set(f["facts"]), {"company", "project", "scenario", "amount", "currency", "unit", "date", "obligation"})
                    for k, v in f["facts"].items():
                        self.assertIn(v["state"], ("STATED", "NOT_STATED", "NOT_APPLICABLE"))
                        if v["state"] != "STATED":
                            self.assertIsNone(v["value"])                     # never a zero standing in for a missing value

    def test_zb_d01_undated_obligation_is_a_finding(self):
        p = RF.fixture("X08_FULLY_FUNDED")[1]
        o = F._ob("PX", 5, "100", label="Payment of unknown date (fictional)"); o["date"] = None; p["obligations"].append(o)
        fs = RS.scan_plan(p, source={"kind": "FUNDING_PLAN"})
        f = _one(fs, "UNDATED_INPUT_DECIDES")
        self.assertEqual((f["severity"], f["class"], f["basis"]["trigger"], f["basis"]["items"], f["basis"]["amount"]), ("MEDIUM", "INCOMPLETE", "OBLIGATION_DATE_UNKNOWN", ["PX"], "100"))
        self.assertEqual(f["facts"]["date"]["state"], "NOT_STATED")
        from v9.delta import riskscan_view as RSV
        for lang, word in (("en", "not determined"), ("fr", "n’est pas déterminé")):
            self.assertIn(word, RSV.describe(f, lang)["basis"])

    def test_zb_d02_unknown_facility_capacity_is_named_not_zero(self):
        p = RF.fixture("X07_RESTRICTED_GT_DEBT")[1]; p["facilities"] = [F._fac(capacity=None)]
        f = _one(RS.scan_plan(p, source={"kind": "FUNDING_PLAN"}), "MATURITY_WALL")
        self.assertEqual(f["basis"]["gap"], "40")
        self.assertIn({"item": "F", "what": "FACILITY", "why": "CAPACITY_NOT_STATED"}, f["basis"]["not_counted"])
        from v9.delta import riskscan_view as RSV
        self.assertIn("this is not zero", RSV.describe(f, "en")["basis"]); self.assertIn("capacity not stated", RSV.describe(f, "en")["basis"])
        self.assertIn("ce n’est pas zéro", RSV.describe(f, "fr")["basis"])

    def test_unrelated_missing_field_creates_no_finding(self):
        base = {(f["code"], f["severity"]) for f in RF.scan("X08_FULLY_FUNDED")}
        p = RF.fixture("X08_FULLY_FUNDED")[1]; p["facilities"] = [F._fac("UNUSED", capacity=None)]          # no draw on it; due 50 <= usable 100
        self.assertEqual({(f["code"], f["severity"]) for f in RS.scan_plan(p, source={"kind": "FUNDING_PLAN"})}, base)


def _tree(root):
    h = hashlib.sha256()
    for p in sorted(pathlib.Path(root).rglob("*")):
        if p.is_file():
            h.update(str(p.relative_to(root)).encode()); h.update(p.read_bytes())
    return h.hexdigest()


class Practice(unittest.TestCase):
    """§10B / §10C on an isolated FICTIONAL practice workspace (Routes C, E, T)."""

    @classmethod
    def setUpClass(cls):
        from v9.delta import desk as K, practice as PR
        cls.tmp = tempfile.TemporaryDirectory(); root = pathlib.Path(cls.tmp.name) / "p"; PR.init(root)
        cls.s = RF.seed_practice_r0345(root); cls.d = K.Desk(root / "desk"); cls.root = root

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def scan(self, k):
        from v9.delta import rproject as P
        return RS.scan_project(self.d, P.get(self.d, self.s[k]["project"]))

    def test_conflicting_plans_match_hand_expected(self):
        sc = self.scan("C"); ids = {v: k for k, v in self.s["C"]["plans"].items()}
        got = sorted((f["basis"]["what"], f["basis"]["item"], (ids[f["basis"]["a"]["id"]], ids[f["basis"]["b"]["id"]]), f["basis"]["field"], (f["basis"]["a"]["value"], f["basis"]["b"]["value"]),
                      f["basis"]["intent"], f["severity"], f["class"], f["basis"]["identity"])
                     for f in sc["findings"] if f["code"] == "CONFLICTING_SAVED_ASSUMPTIONS" and f["basis"]["what"] in ("PAYMENT", "FACILITY"))
        self.assertEqual(got, sorted(CONFLICTS_PLANS))
        nc = sc["coverage"]["cross"][0]["not_compared"]                           # plan D shares no reference and no relationship: named, not compared
        self.assertTrue(any(x["b"] == self.s["C"]["plans"]["D"] and x["why"] == "IDENTITY_NOT_ESTABLISHED" for x in nc))

    def test_fx_conflicts_read_each_quotation_and_never_flip(self):
        sc = self.scan("C"); ids = {v: k for k, v in self.s["C"]["calendars"].items()}
        got = {}
        for f in sc["findings"]:
            if f["code"] == "CONFLICTING_SAVED_ASSUMPTIONS" and f["basis"]["what"] == "FX_RATE":
                a, b = ids[f["basis"]["a"]["id"]], ids[f["basis"]["b"]["id"]]
                got[tuple(sorted((a, b)))] = f["basis"]["intent"]
                self.assertEqual((f["basis"]["a"]["value"], f["basis"]["b"]["value"]), (FX_EFFECTIVE[a], FX_EFFECTIVE[b]))
        self.assertEqual(got, FX_PAIRS)                                         # X1-X4: the same 1.25 stated in the other quotation: no finding

    def test_question_conflicts_share_count_and_release(self):
        sc = self.scan("C"); q = {v: k for k, v in self.s["C"]["questions"].items()}
        rel = [f for f in sc["findings"] if f["code"] == "CONFLICTING_SAVED_ASSUMPTIONS" and f["basis"]["what"] == "RESERVE_RELEASE"]
        self.assertEqual([(q[f["basis"]["a"]["id"]], q[f["basis"]["b"]["id"]], f["basis"]["a"]["value"], f["basis"]["b"]["value"], f["basis"]["intent"], f["severity"]) for f in rel],
                         [("Q1", "Q2", "140", "0", "INTENDED_ALTERNATIVE", "INFO")])
        sh = [f for f in sc["findings"] if f["code"] == "CONFLICTING_SAVED_ASSUMPTIONS" and f["basis"]["what"] == "SHARE_COUNT"]
        self.assertEqual(len(sh), 1); b = sh[0]["basis"]
        self.assertEqual(sorted([b["a"]["value"], b["b"]["value"]]), ["100", "110"]); self.assertEqual((b["intent"], sh[0]["severity"], sh[0]["class"]), ("CONTRADICTION", "MEDIUM", "INCOMPLETE"))
        self.assertEqual(sorted([sorted(b["a"]["questions"]), sorted(b["b"]["questions"])]), sorted([sorted([self.s["C"]["questions"]["Q1"], self.s["C"]["questions"]["Q2"]]), [self.s["C"]["questions"]["Q3"]]]))
        sc2 = RS.scan_company(self.d, "ZZCF")
        self.assertEqual(sorted(f["basis"]["what"] for f in sc2["findings"] if f["code"] == "CONFLICTING_SAVED_ASSUMPTIONS"), ["RESERVE_RELEASE", "SHARE_COUNT"])

    def test_evidence_change_is_linked_and_earlier_research_unchanged(self):
        from v9.delta import rproject as P, thesis_view as TV
        before = _tree(self.root)
        sc = self.scan("E")
        f = _one(sc["findings"], "MATERIAL_EVIDENCE_CHANGE"); b = f["basis"]
        self.assertEqual((f["severity"], f["class"], b["reads"], b["read_version"], b["new_version"]), ("MEDIUM", "INCOMPLETE", "EARLIER_VERSION", EVIDENCE["pins"], EVIDENCE["revised"]))
        self.assertEqual(b["changes"], [{"path": EVIDENCE["path"], "old": EVIDENCE["old"], "new": EVIDENCE["new"]}])
        self.assertEqual((b["calculation"]["old_status"], b["calculation"]["new_status"], b["kind"], b["publication"], b["conclusion"], b["review_required"]),
                         (EVIDENCE["old_status"], EVIDENCE["new_status"], EVIDENCE["kind"], EVIDENCE["publication"], EVIDENCE["conclusion"], EVIDENCE["review_required"]))
        self.assertEqual([x["title"] for x in b["original_sources"]], ["FICTIONAL ZZCB Q2 report"]); self.assertIn("FICTIONAL ZZCB Q3 report", [x["title"] for x in b["revised_sources"]])
        self.assertEqual({x["code"] for x in b["affected_findings"]}, {"STALE_OR_UNSOURCED_INPUT", "SINGLE_ASSUMPTION_CONTROLS"})
        self.assertTrue(all(x["n"] for x in b["affected_findings"]))
        self.assertEqual([x["version"] for x in b["briefs"]], [1, 2]); self.assertEqual(f["proof"]["route"], "/inbox")
        self.assertNotIn("FIRST_UNMET_PAYMENT", {g["code"] for g in sc["findings"]})       # the project still reads v1 (holds): nothing is rewritten
        self.assertEqual(P.get(self.d, self.s["E"]["project"])["body"]["members"][0]["rev"], 1)
        self.assertEqual(TV.store_for(self.d).get("ZZCB-E1", 1)["version"], 1)
        co = RS.scan_company(self.d, "ZZCB")                                    # the company reads the revised version
        g = _one(co["findings"], "MATERIAL_EVIDENCE_CHANGE")
        self.assertEqual((g["severity"], g["class"], g["basis"]["reads"], g["basis"]["conclusion"]), ("MEDIUM", "OBSERVED", "REVISED_VERSION", "CHANGES"))
        self.assertIn("FIRST_UNMET_PAYMENT", {x["code"] for x in co["findings"]})
        self.assertEqual(_tree(self.root), before)                             # scanning wrote nothing

    def test_no_card_for_an_unrelated_question(self):
        sc = self.scan("C")
        self.assertNotIn("MATERIAL_EVIDENCE_CHANGE", {f["code"] for f in sc["findings"]})

    def test_trend_across_questions_is_not_built_from_incompatible_units(self):
        sc = self.scan("T")
        it = next(i for i in sc["coverage"]["items"] if i["source"]["id"] == "ZZTR-T1_BOTH")
        c = next(c for c in it["checks"] if c["check"] == "CASH_PER_SHARE_DETERIORATION")
        self.assertEqual([(x["with"], x["combined"]) for x in c["cross"]], [("ZZTR-T1_BOTH_THOUSANDS", False)]); self.assertIn("DIFFERENT_UNITS", c["cross"][0]["why"])
        f = next(f for f in sc["findings"] if f["code"] == "CASH_PER_SHARE_DETERIORATION" and f["source"]["id"] == "ZZTR-T1_BOTH")
        self.assertEqual([p["period"] for p in f["basis"]["periods"]], ["P1", "P2"])  # only this question's own observations

    def test_findings_carry_project_and_company(self):
        sc = self.scan("C")
        for f in sc["findings"]:
            self.assertEqual(f["facts"]["project"]["value"], "Route C — conflicting saved assumptions (fictional)")
            self.assertEqual(f["facts"]["company"]["state"], "STATED")


if __name__ == "__main__":
    unittest.main()
