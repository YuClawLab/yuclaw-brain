"""R03-41 lead — fixes for internal review set 1 (lead/review/INTERNAL_REVIEW_SET1_R03_41.json; author/internal, not Codex). FICTIONAL data.
IR41-S1-04 /controls counts: a lost change-card journal (interrupted-save copy beside it) or an older theses.jsonl put back is refused, not 0 / complete.
IR41-S1-05 revision preview's question_dependents: a lost or put-back-older thesis journal is refused, not 'no dependents'.
IR41-S1-01 unknown company on scenario routes -> research desk (not a dead /workspace?company=NOPE link).
IR41-S1-02 stale version of a real scenario -> 404 with the scenarios-page route (was 400 'submit the form again').
IR41-S1-03 company without a scenario case -> its own action and the desk link (no promise of choose/create).
IR41-S1-07 stale stress link -> the not-found action (was 'submit the form again')."""
import copy
import html
import pathlib
import re
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v10_r0341_lead_na01_route import ScenarioRoute  # noqa: E402
from v9.delta import changes as CH, controls as CT, desk as K, jsonl_tail as JT, practice as PR, srcrev as SR, thesis_view as TV  # noqa: E402
from v9.delta.contracts import DeltaRefusal  # noqa: E402

FORM = {"en": "submit the form again", "fr": "envoyez de nouveau le formulaire"}


class Readers(unittest.TestCase):
    def setUp(self):
        self.t = pathlib.Path(tempfile.mkdtemp(prefix="r0341_rf_")); PR.init(self.t / "ws"); self.d = K.Desk(self.t / "ws/desk")
        self.st = TV.store_for(self.d); v1 = self.st.get("ZZNR-T1"); c2 = copy.deepcopy(self.st.case(v1["spec"]["case"]["digest"])); c2["version"] = 2
        CH.intake(self.d.root, "ZZNR-T1", c2, note="fictional")                 # v2 + a change card citing v1 and v2

    def tearDown(self):
        shutil.rmtree(self.t, True)

    def refused(self, code, fn):
        with self.assertRaises(DeltaRefusal) as cm:
            fn()
        self.assertEqual(cm.exception.code, code, str(cm.exception))

    def test_controls_lost_change_cards(self):
        self.assertEqual(CT.status(self.d)["saved"]["change_cards"], 1)
        p = self.d.root / "changes/cards.jsonl"; b = p.read_bytes(); p.write_bytes(b + b'{"partial'); JT.quarantine(p, len(b), b'{"partial'); p.unlink()
        self.refused("HISTORY_MISSING", lambda: CT.status(self.d))

    def test_controls_older_thesis_copy(self):
        lines = self.st.path.read_text().splitlines(True); self.st.path.write_text("".join(lines[:1]))
        self.refused("HISTORY_INCOMPLETE", lambda: CT.status(self.d))

    def test_controls_fresh_desk_still_counts(self):
        t = pathlib.Path(tempfile.mkdtemp()); PR.init(t / "ws"); s = CT.status(K.Desk(t / "ws/desk"))["saved"]; shutil.rmtree(t, True)
        self.assertEqual(s["change_cards"], 0); self.assertGreaterEqual(s["thesis_versions"], 1)

    def test_question_dependents_lost_or_older(self):
        self.assertEqual(SR.question_dependents(self.d, {}, [])["typed"], [])
        lines = self.st.path.read_text().splitlines(True); self.st.path.write_text("".join(lines[:1]))
        self.refused("HISTORY_INCOMPLETE", lambda: SR.question_dependents(self.d, {}, []))
        self.st.path.unlink(); self.refused("HISTORY_MISSING", lambda: SR.question_dependents(self.d, {}, []))


class Routes(ScenarioRoute):
    def na(self, h):
        m = re.search(r'<p data-next-action="([A-Z_]+)">(.*?)</p>', h, re.S); return html.unescape(m.group(2)) if m else None

    def test_unknown_company(self):
        for lang in ("en", "fr"):
            for p in ("/workspace", "/workspace/package", "/workspace/export", "/print"):
                s, h = self.go(f"{p}?company=NOPE&sid=x&lang={lang}"); self.assertEqual(s, 404); self.assertIn('data-refusal="DESK"', h)
                self.assertIn(f'href="/desk?lang={lang}"', h); self.assertNotIn("company=NOPE", h); self.assertNotEqual(self.na(h), K.SCENARIO_PICK_ACTION[lang])

    def test_stale_version(self):
        for lang in ("en", "fr"):
            self.check_route(f"/workspace/package?lang={lang}&company=MIXD&sid={self.sid}&v=7", lang)
            for p in ("/workspace/export", "/print"):
                self.check_route(f"{p}?lang={lang}&company=MIXD&sid={self.sid}&v=7", lang, pick_action=False)


class NoCase(unittest.TestCase):
    def test_company_without_case(self):
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
        from test_v10_r0340_wa_restart import Base

        class B(Base):
            def runTest(self):
                pass
        b = B(); b.setUp(); b.server()
        try:
            for lang in ("en", "fr"):
                s, h = b.go(f"/workspace/package?lang={lang}&company=ZZNR"); self.assertEqual(s, 404)
                self.assertIn(K.esc(K.SCENARIO_NO_CASE_ACTION[lang]), h); self.assertIn(f'href="/desk?lang={lang}"', h); self.assertNotIn(FORM[lang], html.unescape(h))
                s, h = b.go(f"/thesis?company=ZZNR&tid=ZZNR-T1&gs=gone&lang={lang}"); self.assertIn('data-refusal="STRESS"', h)   # IR41-S1-07
                self.assertNotIn(FORM[lang], html.unescape(h)); self.assertIn(K.esc(K.next_action("RESEARCH_UNKNOWN", lang)), h)
        finally:
            b.doCleanups(); b.tearDown() if hasattr(b, "tearDown") else None


if __name__ == "__main__":
    unittest.main()
