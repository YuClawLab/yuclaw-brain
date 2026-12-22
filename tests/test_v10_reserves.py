"""R03-11 reserves R1, R2, R3, R4, R5: independent small features with stated limits.

R03-43 follow-up (worker xn): these ran on a copy of the real desk (CNQ, CNQ-T2, a real SEC exhibit). They now run on a
fictional practice workspace (tests/xn_synthetic_fixtures.py): ZZNR stands in for CNQ, ZZNR-T1 (with one open question
U-capex) for CNQ-T2, and the archived fictional Compute Partners report for the real exhibit. Every assertion is unchanged
except the identifiers and the quoted sentence."""
import json
import tempfile
import unittest

from v9.delta import authoring as A, package as PK, practice as PR, research as R, research_brief as RB, requests_view as RQ, thesis_view as TV
from v9.delta.contracts import DeltaRefusal

try:
    import xn_synthetic_fixtures as X
except ImportError:
    from tests import xn_synthetic_fixtures as X


class Reserves(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(); self.addCleanup(self._tmp.cleanup)
        self.d = X.practice_desk(self._tmp.name, unknown=True)

    def test_r1_saved_request_matches_only_on_identity_metric_period(self):
        d = self.d
        r = RQ.save_request(d, entity="ZZNR", metric="capex", period="Y1", source_class="filing", question_id="U-capex", thesis_id="ZZNR-T1"); self.assertTrue(r["kind"] == "SOURCE_REQUEST" and r["is_owner_decision"] is False)
        good = RQ.matches(r["body"], {"entity": "ZZNR", "metric": "capex", "period": "Y1", "available_at": "2026-11-01T00:00:00Z"}); self.assertTrue(good["answers_request"])
        bad = RQ.matches(r["body"], {"entity": "ZZNR", "metric": "capex", "period": "Y2", "available_at": "2026-11-01T00:00:00Z"}); self.assertTrue(not bad["answers_request"] and "period" in bad["why_not"][0])
        self.assertFalse(RQ.matches(r["body"], {"entity": "ZZCP", "metric": "capex", "period": "Y1", "available_at": "2026-11-01T00:00:00Z"})["answers_request"])
        self.assertFalse(RQ.matches(r["body"], {"entity": "ZZNR", "metric": "capex", "period": "Y1"})["answers_request"])

    def test_r2_session_keeps_notes_and_decides_nothing(self):
        d = self.d
        s = RQ.new_session(d, name="ZZNR pending", matters=["M:ZZNR:U-capex", "M:ZZNR:U-ocbase"]); s2 = RQ.note(d, s["id"], "M:ZZNR:U-capex", "check the Q3 cash flow statement"); self.assertEqual(s2["revision"], 2)
        again = R.ResearchStore(d.root).get(s["id"])
        self.assertTrue(next(m for m in again["body"]["matters"] if m["matter"] == "M:ZZNR:U-capex")["note"] == "check the Q3 cash flow statement" and all(m["state"] in ("OPEN", "NOTED") for m in again["body"]["matters"]))
        self.assertTrue(R.ResearchStore(d.root).get(s["id"], 1)["body"]["matters"][0]["state"] == "OPEN" and again["is_owner_decision"] is False)
        with self.assertRaises(DeltaRefusal):
            RQ.new_session(d, name="x", matters=[f"M:{i}" for i in range(9)])

    def test_r3_brief_diff_classifies_claims(self):
        d = self.d
        st = TV.store_for(d); el = A.eligibility(d, "ZZNR", None)["eligible"][-1]
        form = lambda thr, **k: dict({"company": "ZZNR", "cutoff": "", "case": el["digest"], "base": f'ZZNR-T1.v{st.get("ZZNR-T1")["version"]}', "tpl": "FLOOR", "from": "2027", "through": "2027", "op": ">=", "thr": thr, "name": "x"}, **k)
        a_ = A.save(d, "ZZNR", form("0")); A.save(d, "ZZNR", form("5", tid=a_["tid"], v="1"))   # both thresholds leave U-capex margin-only (30/10 and 25/5)
        b1, b2 = RB.build(d, a_["tid"], 1), RB.build(d, a_["tid"], 2); dd = RB.compare_briefs(b1, b2)
        self.assertTrue(dd["financial_change"] and "result" in dd["groups"]["NUMERIC_RESULT"] and not dd["groups"]["TRANSLATION_ONLY"] and "next-U-capex" in dd["groups"]["REFERENCE_DETAIL"])
        bt = json.loads(json.dumps(b1)); c0 = next(c for c in bt["claims"] if c["id"] == "result"); c0["fr"] = c0["fr"] + " (formulation revue)"; d2 = RB.compare_briefs(b1, bt)
        self.assertTrue(d2["groups"]["TRANSLATION_ONLY"] == ["result"] and not d2["financial_change"])
        b3 = json.loads(json.dumps(b1)); c1 = next(c for c in b3["claims"] if c["id"] == "cutoff"); c1["ref"] = dict(c1["ref"], field="alternate"); d3 = RB.compare_briefs(b1, b3); self.assertTrue(d3["changed"])

    def test_r4_location_suggestions_are_labelled_and_do_not_touch_anything(self):
        d = self.d
        url = PR.DOCS["zzcp_q3.htm"][0]; good = "Restricted cash, project account 60 (in millions of U.S. dollars)"; bad = good.replace("U.S. dollars", "US dollars")
        r = RQ.location_candidates(d, url, bad); self.assertTrue(r["status"] == "CANDIDATES" and r["candidates"] and r["candidates"][0]["similarity"] < 1 and "not a verified" in r["note"])
        self.assertTrue(RQ.location_candidates(d, url, good)["status"] == "EXACT_MATCH_EXISTS" and RQ.location_candidates(d, "https://example.invalid/x", bad)["status"] == "SOURCE_PENDING")

    def test_r5_compat_check_is_separate_from_replay(self):
        data = PK.from_desk(self.d, "ZZNR-T1"); c = PK.compatibility_check(data)
        self.assertTrue(c["verdict"] == "READABLE_ARITHMETIC_REPRODUCED" and "NOT_POSSIBLE" in c["semantic_source_verification"] and c["components"]["drafts.json"] == "present" and c["engines_match_this_reader"] is True)
        self.assertEqual(PK.compatibility_check(b"not a zip")["verdict"], "CANNOT_READ")


if __name__ == "__main__":
    unittest.main()
