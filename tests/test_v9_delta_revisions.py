"""B05: source revisions — shared dependencies, unrelated proposals, repeated ingestion, correction between review and
apply, recompute-to-draft with comparison, impact report, workbook apply-to-copy leaving the original unchanged."""
import hashlib
import pathlib
import tempfile
import unittest

from openpyxl import Workbook
from openpyxl.workbook.defined_name import DefinedName

from v9.delta import fixtures, impact, proposal as prop, workbook
from v9.delta.contracts import DeltaRefusal, MONEY_UNIT
from v9.delta.store import DeltaStore

T1 = "2026-10-02T00:00:00Z"


def src(sid, text, version=1):
    s = fixtures._source(sid, f"note {sid}", text, version=version); s["available_as_of"] = s["observed_at"] = s["published_at"] = T1; return s


def fact(fid, sid, value, version=1, supersedes=None):
    f = fixtures._fact(fid, "capex", "FY2028", value, MONEY_UNIT, sid, f"capex {value}", available_at=T1); f["source_version"] = version
    if supersedes:
        f.update(supersedes=supersedes, supersede_reason="re-extracted from the revised source")
    return f


class Revisions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = pathlib.Path(self.tmp.name); (self.root / "out").mkdir()
        fixtures.run(str(self.root / "ws"), str(self.root / "out")); self.st = DeltaStore(self.root / "ws", create=False); self.task = self.st.get("TaskSetup", fixtures.TASK_ID)
        self.st.put("Source", src("S", "S v1: capex 30"), op_id="t:rev:src:S1"); self.st.put("Fact", fact("F", "S", "30"), op_id="t:rev:fact:F1")
        self.st.put("Source", src("T", "T v1: capex 26"), op_id="t:rev:src:T1"); self.st.put("Fact", fact("G", "T", "26"), op_id="t:rev:fact:G1")

    def tearDown(self):
        self.tmp.cleanup()

    def P(self, pid, slot, fid, value, period):
        a = fixtures._assumption(slot, value, period=period, source_ids=[], fact_ids=[fid], epistemic="OBSERVED")
        return prop.propose(self.st, self.task, proposal_id=pid, baseline_revision_id="rev:expansion", actor="owner", op_id=f"t:rev:{pid}:prop", changes=[{"assumption_id": f"A.{slot}", "after": a, "fact_ids": [fid]}])

    def revise_S(self, value):
        self.st.put("Source", src("S", f"S v2: capex {value}", version=2), op_id=f"t:rev:src:S2:{value}")
        self.st.put("Fact", fact(f"F2-{value}", "S", value, version=2, supersedes="F"), op_id=f"t:rev:fact:F2:{value}")

    def test_shared_dependency_invalidates_both_unrelated_survives(self):
        self.P("p1", "Y2.capex", "F", "30", "FY2028"); self.P("p2", "Y3.capex", "F", "30", "FY2029"); self.P("p3", "Y1.capex", "G", "26", "FY2027")
        d3 = prop.review(self.st, proposal_id="p3", decision_id="d3", reviewer_label="o", decision="approve", reason="r", op_id="t:rev:dec:p3")
        self.revise_S("31")
        self.assertEqual({p: prop.state(self.st, p)["state"] for p in ("p1", "p2", "p3")}, {"p1": "INVALIDATED", "p2": "INVALIDATED", "p3": "APPROVED"})
        rev, _ = prop.apply(self.st, proposal_id="p3", decision_id=d3["decision_id"], new_revision_id="rev:p3", actor="o", op_id="t:rev:apply:p3")
        self.assertEqual(rev["assumptions"]["A.Y1.capex"]["value"], "26")
        rep = impact.source_impact(self.st, "S")
        self.assertEqual({p["proposal_id"]: p["dependency"] for p in rep["proposals"]}, {"p1": "DIRECT", "p2": "DIRECT"})
        self.assertEqual([v["version"] for v in rep["versions"]], [1, 2]); self.assertEqual({f["fact_id"] for f in rep["facts"]}, {"F", "F2-31"})

    def test_repeated_ingestion_and_identical_revision_keep_approval(self):
        self.P("p1", "Y2.capex", "F", "30", "FY2028")
        d = prop.review(self.st, proposal_id="p1", decision_id="d1", reviewer_label="o", decision="approve", reason="r", op_id="t:rev:dec:p1")
        _, dup = self.st.put("Source", src("S", "S v1: capex 30"), op_id="t:rev:src:S1"); self.assertTrue(dup)      # repeated ingestion: no new version
        _, dup = self.st.put("Fact", fact("F", "S", "30"), op_id="t:rev:fact:F1"); self.assertTrue(dup)
        self.assertEqual(prop.state(self.st, "p1")["state"], "APPROVED")
        self.revise_S("30")                                                                                        # new version, same value
        st = prop.state(self.st, "p1"); self.assertEqual(st["state"], "APPROVED"); self.assertTrue(st["notes"][0].startswith("FACT_RECONFIRMED"))
        prop.apply(self.st, proposal_id="p1", decision_id=d["decision_id"], new_revision_id="rev:p1", actor="o", op_id="t:rev:apply:p1")

    def test_revision_without_reextraction_blocks(self):
        self.P("p1", "Y2.capex", "F", "30", "FY2028")
        self.st.put("Source", src("S", "S v2 (not yet re-extracted)", version=2), op_id="t:rev:src:S2x")
        self.assertTrue(any("not yet re-extracted" in s for s in prop.state(self.st, "p1")["staleness"]))

    def test_correction_between_review_and_apply_then_recompute_and_workbook(self):
        p = self.P("p1", "Y2.capex", "F", "30", "FY2028")
        d = prop.review(self.st, proposal_id="p1", decision_id="d1", reviewer_label="o", decision="approve", reason="r", op_id="t:rev:dec:p1")
        rec = fixtures and __import__("v9.delta.export", fromlist=["x"]).build_packet(self.st, "p1", str(self.root / "out" / "p1.zip"), op_id="t:rev:exp:p1")
        # a customer workbook with named single cells
        wbp = self.root / "customer.xlsx"; wb = Workbook(); ws = wb.active; ws.title = "Model"; ws["B2"] = 30; ws["B3"] = "=B2*2"
        wb.defined_names["Y2_capex"] = DefinedName("Y2_capex", attr_text="Model!$B$2"); wb.defined_names["Y2_double"] = DefinedName("Y2_double", attr_text="Model!$B$3"); wb.save(wbp)
        m = workbook.read_mapping(wbp, {"Y2.capex": "Y2_capex", "Y2.other": "Y2_double"})
        self.assertEqual(m["values"]["Y2.other"]["status"], "CACHED_FORMULA_VALUE"); self.assertIsNone(m["values"]["Y2.other"]["value"])
        sha0 = hashlib.sha256(wbp.read_bytes()).hexdigest()
        self.revise_S("31")                                                                                         # correction arrives between review and apply
        with self.assertRaisesRegex(DeltaRefusal, "SOURCE_REVISED"):
            prop.apply(self.st, proposal_id="p1", decision_id=d["decision_id"], new_revision_id="rev:p1", actor="o", op_id="t:rev:apply:p1")
        with self.assertRaisesRegex(DeltaRefusal, "NOT_APPROVED"):
            workbook.apply_to_copy(self.st, proposal_id="p1", original_path=wbp, out_path=self.root / "copy.xlsx", mapping={"Y2.capex": "Y2_capex"}, expected_sha256=sha0)
        newp = prop.recompute_draft(self.st, self.task, proposal_id="p1", new_proposal_id="p1-r", actor="o", op_id="t:rev:recompute")
        self.assertEqual(newp["changes"][0]["after"]["value"], "31"); self.assertEqual(newp["changes"][0]["fact_ids"], ["F2-31"])
        cmp = newp["recomputation"]["comparison_old_after_vs_new_after"]["years"]["Y2"]["cash_after_committed_uses"]
        self.assertEqual((cmp["before"], cmp["after"], cmp["delta"]), (p["after_outputs"]["years"]["Y2"]["cash_after_committed_uses"]["value"], newp["after_outputs"]["years"]["Y2"]["cash_after_committed_uses"]["value"], "-1"))
        self.assertEqual(prop.state(self.st, "p1-r")["state"], "REVIEW_REQUIRED")                                  # a draft, not applied
        self.assertEqual(self.st.get("ReviewDecision", "d1")["decision"], "approve")                               # prior decision preserved
        rep = impact.source_impact(self.st, "S"); self.assertTrue(any(e["status"].startswith("STALE_EXPORT") for e in rep["exports"]))
        d2 = prop.review(self.st, proposal_id="p1-r", decision_id="d1r", reviewer_label="o", decision="approve", reason="recomputed", op_id="t:rev:dec:p1r")
        res = workbook.apply_to_copy(self.st, proposal_id="p1-r", original_path=wbp, out_path=self.root / "copy.xlsx", mapping={"Y2.capex": "Y2_capex"}, expected_sha256=sha0)
        self.assertEqual(hashlib.sha256(wbp.read_bytes()).hexdigest(), sha0); self.assertEqual(res["original_sha256_unchanged"], sha0)
        self.assertEqual(workbook.read_mapping(self.root / "copy.xlsx", {"Y2.capex": "Y2_capex"})["values"]["Y2.capex"]["value"], "31")
        self.assertEqual(workbook.read_mapping(wbp, {"Y2.capex": "Y2_capex"})["values"]["Y2.capex"]["value"], "30")
        with self.assertRaisesRegex(DeltaRefusal, "OUTPUT_EXISTS"):
            workbook.apply_to_copy(self.st, proposal_id="p1-r", original_path=wbp, out_path=self.root / "copy.xlsx", mapping={"Y2.capex": "Y2_capex"}, expected_sha256=sha0)
        with self.assertRaisesRegex(DeltaRefusal, "WOULD_OVERWRITE_ORIGINAL"):
            workbook.apply_to_copy(self.st, proposal_id="p1-r", original_path=wbp, out_path=wbp, mapping={"Y2.capex": "Y2_capex"}, expected_sha256=sha0)

    def test_workbook_refusals(self):
        with self.assertRaisesRegex(DeltaRefusal, "WORKBOOK_TYPE"):
            workbook.read_mapping(self.root / "x.xlsm", {})
        wbp = self.root / "r.xlsx"; wb = Workbook(); wb.active["A1"] = 1; wb.defined_names["R"] = DefinedName("R", attr_text="Sheet!$A$1:$A$2"); wb.save(wbp)
        with self.assertRaisesRegex(DeltaRefusal, "NOT_SIMPLE"):
            workbook.read_mapping(wbp, {"Y1.capex": "R"})


if __name__ == "__main__":
    unittest.main()



class Eligibility(unittest.TestCase):
    def test_provenance_note_makes_a_proposal_ineligible_without_any_owner_decision(self):
        import tempfile
        from v9.delta import fixtures, proposal as prop
        from v9.delta.store import DeltaStore
        with tempfile.TemporaryDirectory() as d:
            import os; os.makedirs(d + "/out"); fixtures.run(d + "/ws", d + "/out"); st = DeltaStore(d + "/ws", create=False); pid = "prop:dividend:rebased"
            self.assertTrue(prop.application_eligibility(st, pid)["eligible"]); n_dec = len(st.records("ReviewDecision"))
            st.put("ProvenanceNote", {"note_id": "prov:test:incomplete", "ineligible_for_application": {pid: "value depends on a superseded record it does not cite"}}, op_id="test:prov:inelig")
            e = prop.application_eligibility(st, pid)
            self.assertFalse(e["eligible"]); self.assertIn("PROVENANCE", e["reasons"][0]); self.assertEqual(len(st.records("ReviewDecision")), n_dec)
            self.assertEqual(prop.state(st, pid)["state"], "REVIEW_REQUIRED")               # the owner's pending decision is untouched
