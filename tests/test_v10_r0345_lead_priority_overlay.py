"""R03-45 lead (ZG-D14, suspected by worker zg from reading the code; reproduced by the lead): a research-priority draft saved while the
review overlay re-grouped a question (SOURCE_RESEARCH -> kind MISSING_DISCLOSURE) never reproduced when reopened: saving read the overlay,
the replay did not, and the page said "differs from when saved" while naming no question (differences() did not compare the kind).
The reopened draft is now read against the workspace's current overlay, as saving does; a real overlay change since saving is named with
the kind when saved and now. FICTIONAL thesis_fixtures case FICT-P1."""
import copy
import json
import pathlib
import tempfile
import unittest

from v9.delta import desk as K, practice as PR, priority as P, priority_view as PV, research as R, thesis_fixtures as TF, thesis_view as TV


class PriorityDraftSavedUnderAnOverlay(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.d = K.Desk(PR.init(pathlib.Path(self.tmp.name) / "p")["desk"])
        c = TF.fixture_case(); s = copy.deepcopy(TF.fixture_spec(c)); st = TV.store_for(self.d); st.save_case(c); st.save(s, thesis_id="FICT-P1", note="FICTIONAL")
        (self.d.root / "review").mkdir(exist_ok=True); self.ov = self.d.root / "review" / "overlay.json"
        self.ov.write_text(json.dumps({"items": {"FICT-P1:U-release": {"group": "SOURCE_RESEARCH"}}}))
        self.r = PV.save_post(self.d, {"company": "FICT", "tid": "FICT-P1", "v": "1"})
        self.assertEqual({q["id"]: q["kind"] for q in self.r["body"]["questions"]}["U-release"], "MISSING_DISCLOSURE")

    def tearDown(self):
        self.tmp.cleanup()

    def page(self, lang):
        return PV.v_priority(self.d, lang, "FICT", {"id": [self.r["id"]], "company": ["FICT"]}).decode()

    def test_reopened_with_the_same_overlay_reproduces(self):
        for lang in ("en", "fr"):
            self.assertNotIn('data-why-not-reproduced="1"', self.page(lang), lang)
        self.assertNotIn("differs from when saved", self.page("en"))

    def test_an_overlay_changed_since_saving_is_named_with_the_kind(self):
        self.ov.write_text(json.dumps({"items": {}}))
        h = self.page("en")
        self.assertIn('data-why-not-reproduced="1"', h)
        self.assertIn('data-why-q="U-release"', h)
        self.assertIn("missing disclosure", h); self.assertIn("ambiguous interpretation", h)
        self.assertIn('data-why-q="U-release"', self.page("fr"))

    def test_differences_compare_the_kind(self):
        b = R.ResearchStore(self.d.root).get(self.r["id"])["body"]; st = TV.store_for(self.d); spec = st.get("FICT-P1", 1)["spec"]; case = st.case(spec["case"]["digest"])
        rp = P.replay(spec, case, b)                                              # no overlay (a package recipient): named, never silent
        self.assertEqual(rp["status"], "NOT_REPRODUCED")
        self.assertEqual([(d["id"], d["saved"]["kind"], d["now"]["kind"]) for d in rp["differences"]], [("U-release", "MISSING_DISCLOSURE", "AMBIGUOUS_INTERPRETATION")])


if __name__ == "__main__":
    unittest.main()
