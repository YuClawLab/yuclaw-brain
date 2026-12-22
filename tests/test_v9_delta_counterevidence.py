"""B06: stage, period-type, identity and approximation checks in counterevidence (fictional fixtures)."""
import pathlib
import tempfile
import unittest

from v9.delta import fixtures, proposal as prop
from v9.delta.contracts import MONEY_UNIT, check_fact
from v9.delta.store import DeltaStore


class StageAndPeriod(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); root = pathlib.Path(self.tmp.name); (root / "out").mkdir()
        fixtures.run(str(root / "ws"), str(root / "out")); self.st = DeltaStore(root / "ws", create=False); self.task = self.st.get("TaskSetup", fixtures.TASK_ID)

    def tearDown(self):
        self.tmp.cleanup()

    def _fact(self, fid, period, **kw):
        f = fixtures._fact(fid, "capex", period["label"], "30", MONEY_UNIT, "src:expansion", "capex 30"); f["period"] = period; f.update(kw); return f

    def _propose(self, pid, fid, epistemic="OBSERVED"):
        a = fixtures._assumption("Y2.capex", "30", period="FY2028", source_ids=["src:expansion"], fact_ids=[fid], epistemic=epistemic)
        return prop.propose(self.st, self.task, proposal_id=pid, baseline_revision_id="rev:expansion", actor="owner", op_id=f"t:ce:{pid}:0001", changes=[{"assumption_id": "A.Y2.capex", "after": a, "fact_ids": [fid]}])

    def codes(self, p):
        return {(f["code"], f["severity"]) for f in p["counterevidence"]["findings"]}

    def test_estimate_used_as_observation_is_high(self):
        self.st.put("Fact", self._fact("f:est", {"label": "FY2028", "type": "FY", "start": None, "end": None}, stage="ESTIMATE"), op_id="t:ce:fact:est1")
        p = self._propose("p-est", "f:est")
        self.assertIn(("STAGE_MISUSE", "HIGH"), self.codes(p)); self.assertEqual(p["counterevidence"]["support_assessment"], "ABSTAIN")
        p2 = self._propose("p-est-assumed", "f:est", epistemic="ASSUMED")
        self.assertIn(("STAGE_NOTE", "INFO"), self.codes(p2)); self.assertNotIn(("STAGE_MISUSE", "HIGH"), self.codes(p2))

    def test_notes_marker_fallback_is_labelled(self):
        self.st.put("Fact", self._fact("f:cond", {"label": "FY2028", "type": "FY", "start": None, "end": None}, notes="CONDITIONAL maximum; not an amount issued"), op_id="t:ce:fact:cond")
        p = self._propose("p-cond", "f:cond")
        f = next(x for x in p["counterevidence"]["findings"] if x["code"] == "STAGE_MISUSE"); self.assertIn("NOTES_MARKER", f["detail"])

    def test_year_to_date_used_as_annual_is_high(self):
        self.st.put("Fact", self._fact("f:h1", {"label": "FY2028", "type": "H", "start": "2028-01-01", "end": "2028-06-30"}), op_id="t:ce:fact:h1xx")
        self.assertIn(("PERIOD_TYPE_MISUSE", "HIGH"), self.codes(self._propose("p-h1", "f:h1")))

    def test_stage_field_validated(self):
        rec, why = check_fact(self._fact("f:x", {"label": "FY2028", "type": "FY"}, stage="RUMOUR")); self.assertIsNone(rec)


if __name__ == "__main__":
    unittest.main()
