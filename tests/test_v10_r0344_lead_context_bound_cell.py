"""R03-44 lead (yz YZ-OBS-01): /thesis/context applies the /project/cite bound-cell rule — a 65 citation of the '(65)' cell is not offered
for saving and the save refuses it; the 65 citation of the '65' cell still is. FICTIONAL fixture shared with the yz test."""
import unittest
from unittest import mock

from v9.delta import context_view as CV, citectx as CX, research as R, srcindex as SI

try:
    import test_v10_r0344_yz_cite_bound_cell as YZ
except ImportError:
    from tests import test_v10_r0344_yz_cite_bound_cell as YZ


class ContextBoundCell(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory(); self.d, self.sha, self.tid, self.v, self.pid = YZ.build(self.tmp.name)
        pt = mock.patch.object(SI, "ledger_records", YZ._ledger_with_periods); pt.start(); self.addCleanup(pt.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def q(self, fact):
        return {"company": "ZZCC", "tid": self.tid, "v": str(self.v), "fact": fact, "cur": "CAD", "ptype": "DURATION"}

    def page(self, fact, lang):
        b = CV.v_context(self.d, lang, "ZZCC", {k: [v] for k, v in dict(self.q(fact), go="1").items()}, "csrf-x")
        return b.decode() if isinstance(b, bytes) else b

    def save(self, fact):
        q = self.q(fact); prop = CX.propose(self.d, self.tid, self.v, fact)
        body = CX.draft(prop, CV.request_from({k: [v] for k, v in q.items()}), use_source_mapping=False)
        from v9.delta import workspace as w
        return CV.post(self.d, dict(q, token=w.digest({"draft": body, "parent": None})), "en", "csrf-x")

    def test_opposite_sign_not_offered_and_refused(self):
        for lang in ("en", "fr"):
            h = self.page("fact:ZZCC:capex", lang)
            self.assertNotIn('action="/thesis/context/save', h, lang)
        r_ = self.save("fact:ZZCC:capex")
        self.assertEqual(r_[:2], ("html", 409)); self.assertEqual(R.ResearchStore(self.d.root).current("CITATION_CONTEXT"), [])

    def test_matching_cell_still_saved(self):
        self.assertIn('action="/thesis/context/save', self.page("fact:ZZCC:capex25", "en"))
        self.assertEqual(self.save("fact:ZZCC:capex25")[0], "redirect")


if __name__ == "__main__":
    unittest.main()
