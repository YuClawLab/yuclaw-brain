"""R03-40 lead — fourth internal review RS2-01 (and RS2-02 wording, class PreviewPutBackWording): readers that tested theses.jsonl.exists() before asking the thesis store read a lost thesis
history as empty (notebook.conditions_from_desk, notebook.staleness, controls.status → /controls 'thesis versions 0', 200). They now ask the
store, which refuses HISTORY_MISSING when surviving records show the journal existed; first use stays empty. FICTIONAL practice data in temp
dirs only (author check, not Codex). Before (4611396c): 2 conditions → 0, 1 stale binding → 0, /controls 200 with 0 versions."""
import copy
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v10_r0340_wa_restart import Base  # noqa: E402
from v9.delta import canada_view as CV, changes as CH, controls as CT, desk as K, notebook as N, practice as PR, thesis_view as TV  # noqa: E402
from v9.delta.contracts import DeltaRefusal  # noqa: E402


class LostThesisReaders(Base):
    def lose(self):
        st = TV.store_for(self.d); v1 = st.get("ZZNR-T1"); c2 = copy.deepcopy(st.case(v1["spec"]["case"]["digest"])); c2["version"] = 2
        CH.intake(self.d.root, "ZZNR-T1", c2, note="fictional")
        self.cat = CV.catalog(self.d); self.nb = {"bindings": {"ZZNR-T1": {"spec_digest": v1["spec_digest"]}}, "catalog": {}}
        before = (len(N.conditions_from_desk(self.d.root, self.cat)), len(N.staleness(self.nb, self.d.root, None)), CT.status(self.d)["saved"]["thesis_versions"])
        self.assertTrue(all(before), before)
        st.path.unlink()

    def test_functions_refuse(self):
        self.lose()
        for fn in (lambda: N.conditions_from_desk(self.d.root, self.cat), lambda: N.staleness(self.nb, self.d.root, None), lambda: CT.status(self.d)):
            with self.assertRaises(DeltaRefusal) as cm:
                fn()
            self.assertEqual(cm.exception.code, "HISTORY_MISSING")
        self.assertFalse((self.d.root / "theses/theses.jsonl").exists())                 # nothing created in its place

    def test_controls_page_typed_en_fr(self):
        self.lose(); self.server()
        for lang in ("en", "fr"):
            s, h = self.go(f"/controls?lang={lang}")
            self.assertEqual(s, 404); self.assertIn('data-refusal="HISTORY_MISSING"', h); self.assertIn('data-restart-link="1"', h); self.assertIn("data-saved", h)
            self.assertIn(f'lang="{lang}"', h[:400])

    def test_incomplete_journal_not_read_as_no_stale(self):
        st = TV.store_for(self.d); v1 = st.get("ZZNR-T1"); c2 = copy.deepcopy(st.case(v1["spec"]["case"]["digest"])); c2["version"] = 2
        CH.intake(self.d.root, "ZZNR-T1", c2, note="fictional"); nb = {"bindings": {"ZZNR-T1": {"spec_digest": v1["spec_digest"]}}, "catalog": {}}
        lines = st.path.read_text().splitlines(True); st.path.write_text("".join(lines[:1]))     # an older copy put back
        with self.assertRaises(DeltaRefusal) as cm:
            N.staleness(nb, self.d.root, None)
        self.assertIn(cm.exception.code, ("HISTORY_INCOMPLETE", "HISTORY_MISSING"))

    def test_first_use_still_empty(self):
        import tempfile
        t = pathlib.Path(tempfile.mkdtemp(prefix="r0340lead_fu_")); self.addCleanup(__import__("shutil").rmtree, t, True)
        from v9.delta import prep as PP
        PP.init(t / "prep", label="fictional first use"); d = K.Desk(t / "prep/desk")                 # a new preparation workspace: no thesis ever saved
        self.assertEqual(N.conditions_from_desk(d.root, {"companies": {}}), {}); self.assertEqual(N.staleness({"bindings": {"X": {}}}, d.root, None), [])
        self.assertEqual(CT.status(d)["saved"]["thesis_versions"], 0); self.assertFalse((d.root / "theses/theses.jsonl").exists())


class PreviewPutBackWording(Base):
    """RS2-02: the preview said without condition that putting the original back means 'the original wins'; records saved after the restart
    are then no longer read (or refused again if cited). The preview now says so and asks for a copy of the file in use."""
    def test_en_fr(self):
        self.lose_research(); self.server()
        for lang, must, never in (("en", "Keep a copy of the file in use", "the original wins"), ("fr", "Gardez une copie du fichier en usage", "l’original l’emporte")):
            s, h = self.go(f"/history/restart?file=review%2Fresearch.jsonl&lang={lang}")
            self.assertEqual(s, 200); self.assertIn(must, h); self.assertNotIn(never, h)


class OtherStoresAbsentWithEvidence(Base):
    """RS2-01 class (lead): review_ws.ScenarioStore.records and operations.OperationLog.records returned [] for an absent journal before the
    generic history check ran, so a deleted journal with an interrupted-save copy beside it listed as empty (writes already refused)."""
    def _case(self, path):
        from v9.delta import jsonl_tail as JT
        path.parent.mkdir(parents=True, exist_ok=True); rec = b'{"a": 1}\n'; path.write_bytes(rec + b'{"partial')
        JT.quarantine(path, len(rec), b'{"partial'); path.unlink()

    def test_review_drafts_and_operations(self):
        from v9.delta import operations as OP, review_ws as RW
        for store in (RW.ScenarioStore(self.d.root / "review"), OP.OperationLog(self.d.root / "review/ops")):
            self.assertEqual(store.records(), [])                                    # first use: empty
            self._case(store.path)
            with self.assertRaises(DeltaRefusal) as cm:
                store.records()
            self.assertEqual(cm.exception.code, "HISTORY_MISSING"); self.assertFalse(store.path.exists())


if __name__ == "__main__":
    unittest.main()
