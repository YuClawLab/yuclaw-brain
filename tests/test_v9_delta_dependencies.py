"""B05: dependency invalidation through facts (supersession, later reviews, derived inputs)."""
import pathlib
import tempfile
import unittest

from v9.delta import fixtures, proposal as prop, review
from v9.delta.contracts import DeltaRefusal, MONEY_UNIT
from v9.delta.store import DeltaStore


class FactDependencies(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); root = pathlib.Path(self.tmp.name); (root / "out").mkdir()
        fixtures.run(str(root / "ws"), str(root / "out")); self.st = DeltaStore(root / "ws", create=False); self.task = self.st.get("TaskSetup", fixtures.TASK_ID)
        base = fixtures._fact("f:base", "capex", "FY2028", "30", MONEY_UNIT, "src:expansion", "capex 30")
        self.st.put("Fact", base, op_id="t:dep:fact:base")
        der = dict(fixtures._fact("f:der", "capex_adj", "FY2028", "29", MONEY_UNIT, "src:expansion", "capex 30"), epistemic="DERIVED", derived_from=["f:base"])
        self.st.put("Fact", der, op_id="t:dep:fact:der")

    def tearDown(self):
        self.tmp.cleanup()

    def _p(self, pid, fid, value):
        a = fixtures._assumption("Y2.capex", value, period="FY2028", source_ids=["src:expansion"], fact_ids=[fid], epistemic="OBSERVED" if fid == "f:base" else "DERIVED")
        return prop.propose(self.st, self.task, proposal_id=pid, baseline_revision_id="rev:expansion", actor="owner", op_id=f"t:dep:{pid}:01", changes=[{"assumption_id": "A.Y2.capex", "after": a, "fact_ids": [fid]}])

    def test_confirmed_review_keeps_approval_rejection_invalidates(self):
        self._p("p1", "f:base", "30")
        review.record(self.st, fact_id="f:base", decision="CONFIRMED", reviewer_label="d", reviewer_role="TEST_FIXTURE", reason="ok", op_id="t:dep:rv:01")
        self.assertEqual(prop.state(self.st, "p1")["state"], "REVIEW_REQUIRED")
        d = prop.review(self.st, proposal_id="p1", decision_id="d1", reviewer_label="o", decision="approve", reason="r", op_id="t:dep:dec:01")
        review.record(self.st, fact_id="f:base", decision="REJECTED", error_codes=["WRONG_PERIOD"], reviewer_label="d", reviewer_role="TEST_FIXTURE", reason="period", op_id="t:dep:rv:02")
        self.assertEqual(prop.state(self.st, "p1")["state"], "INVALIDATED")
        with self.assertRaisesRegex(DeltaRefusal, "FACT_DEPENDENCY_CHANGED"):
            prop.apply(self.st, proposal_id="p1", decision_id=d["decision_id"], new_revision_id="rev:p1", actor="o", op_id="t:dep:apply:01")

    def test_supersession_and_derived_input(self):
        self._p("p2", "f:der", "29")
        review.record(self.st, fact_id="f:base", decision="CORRECTED", corrected_value="31", error_codes=["WRONG_VALUE"], reviewer_label="d", reviewer_role="TEST_FIXTURE", reason="x", op_id="t:dep:rv:03")
        st = prop.state(self.st, "p2"); self.assertEqual(st["state"], "INVALIDATED"); self.assertTrue(any("input of f:der" in s for s in st["staleness"]))


    def test_identical_supersession_is_a_note_different_value_invalidates(self):
        self._p("p3", "f:base", "30")
        self.st.put("Fact", dict(fixtures._fact("f:base2", "capex", "FY2028", "30", MONEY_UNIT, "src:expansion", "capex 30 (locator fixed)"), supersedes="f:base", supersede_reason="locator fix"), op_id="t:dep:fact:b2")
        st = prop.state(self.st, "p3"); self.assertEqual(st["staleness"], []); self.assertTrue(st["notes"][0].startswith("FACT_RECONFIRMED"))
        prop.review(self.st, proposal_id="p3", decision_id="d3", reviewer_label="o", decision="approve", reason="r", op_id="t:dep:dec:03")
        self.st.put("Fact", dict(fixtures._fact("f:base3", "capex", "FY2028", "33", MONEY_UNIT, "src:expansion", "capex 33"), supersedes="f:base2", supersede_reason="value corrected"), op_id="t:dep:fact:b3")
        self.assertTrue(any(s.startswith("FACT_SUPERSEDED") for s in prop.state(self.st, "p3")["staleness"]))
        with self.assertRaisesRegex(DeltaRefusal, "FACT_DEPENDENCY_CHANGED"):
            prop.apply(self.st, proposal_id="p3", decision_id="d3", new_revision_id="rev:p3", actor="o", op_id="t:dep:apply:03")


if __name__ == "__main__":
    unittest.main()
