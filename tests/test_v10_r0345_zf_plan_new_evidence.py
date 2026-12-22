"""R03-45 zf — order s23: the project's research ranking (R03-44 work plan) follows new evidence. Worker check (Claude). FICTIONAL calendar
of tests/test_v10_r0344_yf_priority.py (USD millions). Expected: evidence zf/EXPECTED/EXPECTED_PLAN_NEW_EVIDENCE.json (hand arithmetic,
no product import, written first): revision 1 slack 30 (f50 alone 80, l20 alone 30, all hold); revision 2 (note payment 200, saved through
the calendar page) slack -50 FAILS, f50 alone 0 HOLDS (reverses), l20 alone -50.
ZF-D04 on d0a28e7c: after the calendar was revised the plan page kept showing the revision-1 ranking ('Changes only the end balance; not
the result', 'Holds (margin 30)') with no word that the evidence had changed, nor which calendar revision it was computed on.
ZF-D05: a task's 'Link a local source (document pin)' was stored and shown only as the typed hash in an input box: no way to open it."""
import pathlib
import re
import sys
import tempfile
import unittest

from v9.delta import desk as K, paycal as PC, practice as PRA, project_view2 as PV2, research as R, rproject as P

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
try:
    import test_v10_r0344_yf_priority as Y
except ImportError:                                                     # imported as tests.<module>
    from tests import test_v10_r0344_yf_priority as Y


class PlanFollowsNewEvidence(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); o = PRA.init(pathlib.Path(self.tmp.name) / "p"); self.d = K.Desk(o["desk"])
        pr = P.create(self.d, name="FICTIONAL priority", question="Can the note be paid?")
        self.cal = PC.save(self.d, Y.calendar(), project=pr["id"]); P.add_member(self.d, pr, {"kind": "SCHEDULE", "id": self.cal["id"], "rev": self.cal["revision"], "label": "cal"}); self.pid = pr["id"]
        for f in ({"field": "Size of the later receipt", "document": "Customer contract", "affects": "end balance", "alts": "l20|late|amount|20"},
                  {"field": "Future financing", "document": "Financing agreement", "affects": "note payment", "alts": "f50|fin|amount|50"}):
            PV2._plan_post(self.d, P.get(self.d, self.pid), "/project/plan/add", f, "en")
        self.evaluate(1)

    def tearDown(self):
        self.tmp.cleanup()

    def evaluate(self, rev):
        PV2._plan_post(self.d, P.get(self.d, self.pid), "/project/plan/evaluate", {"sc": self.cal["id"], "rev": str(rev), "opv": ">=", "thr": "0", "cap": "256"}, "en")

    def page(self, lang="en"):
        h = PV2.v_plan(self.d, lang, {"pid": [self.pid]}, "x"); return h.decode() if isinstance(h, bytes) else h

    def alone(self, h):
        return dict(re.findall(r'data-alone-task="(t\d+)" data-alone-status="[A-Z]+" data-alone-margin="(-?\d+)"', h))

    def revise_note_payment(self):
        PV2._save_calendar(self.d, P.get(self.d, self.pid), {"sc": self.cal["id"], "rev": "1", "latest": "1", "d_note": "2027-03-31", "a_note": "200"}, "en")
        self.assertEqual(R.ResearchStore(self.d.root).history(self.cal["id"])[-1]["revision"], 2)

    def test_new_evidence_is_named_and_re_ranking_uses_it(self):
        h = self.page(); self.assertIn(f'data-plan-basis="{self.cal["id"]}@1"', h); self.assertNotIn("data-plan-stale", h)
        self.assertEqual(self.alone(h), {"t1": "30", "t2": "80"})
        self.revise_note_payment()
        for lang, words in (("en", "New evidence since this ranking"), ("fr", "Nouvelle information depuis ce classement")):
            h = self.page(lang)
            self.assertIn('data-plan-stale="CALENDAR_REVISED" data-plan-calendar-now="2"', h); self.assertIn(words, h)
            self.assertEqual(self.alone(h), {"t1": "30", "t2": "80"})                      # the earlier ranking is kept as it was, and labelled
        self.evaluate(2)
        h = self.page()
        self.assertNotIn("data-plan-stale", h); self.assertIn(f'data-plan-basis="{self.cal["id"]}@2"', h)
        self.assertEqual(self.alone(h), {"t1": "-50", "t2": "0"})
        self.assertEqual(re.findall(r'data-rank="(\d)" data-task="(t\d)" data-effect="([A-Z_]+)"', h)[0], ("1", "t2", "CAN_CHANGE_RESULT"))
        hist = R.ResearchStore(self.d.root).history(P.get(self.d, self.pid)["body"]["members"][-1]["id"])
        self.assertEqual([r_["body"]["calendar"]["rev"] for r_ in hist if r_["body"].get("evaluation")], [1, 2])   # the earlier ranking stays in history

    def test_tasks_added_after_ranking_are_named(self):
        PV2._plan_post(self.d, P.get(self.d, self.pid), "/project/plan/add", {"field": "Escrow release", "document": "Escrow agreement", "affects": "note payment", "alts": ""}, "en")
        h = self.page(); self.assertIn('data-plan-stale="TASKS_CHANGED"', h); self.assertIn("t3", h.split('data-plan-stale="TASKS_CHANGED"')[1][:400])

    def test_linked_document_pin_leads_somewhere(self):
        sha = "ab" * 32
        PV2._plan_post(self.d, P.get(self.d, self.pid), "/project/plan/edit", {"t_id": "t2", "candidate": sha}, "en")
        for lang in ("en", "fr"):
            h = self.page(lang)
            self.assertIn(f'data-plan-doc="{sha}" data-plan-doc-state="NOT_IN_PROJECT"', h)


if __name__ == "__main__":
    unittest.main()
