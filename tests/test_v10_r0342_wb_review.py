"""R03-42 wb — R03-41 recorded review items (w14/DEFECTS_R03_41.json) repaired on the integrated path. Worker check (Claude), not independent.
FICTIONAL practice workspaces in temp dirs only.
IR41-S1-06  notebook.staleness: a later-build version of a bound thesis (UNSUPPORTED_VERSION) is refused, not reported as 'no newer draft'
            (direct entry point); a binding to a thesis that is not in the journal is still skipped.
IR41-S4-02  rollback-check: a history file is assessed by WHERE it is (the fixed journal locations every sealed build reads), never by a name;
            a copy kept elsewhere inside the workspace is listed as not assessed and does not decide the verdict; a real lost history is still
            listed when a copy sits beside it, and when the workspace folder itself has a backup-like name.
IR41-S4-04  rollback-check: a lost journal of a family the target has no reader for is worded SILENTLY_IGNORED / HISTORY_NO_READER (EN/FR).
R0342-WB-01 rollback-check: scenario-format rows come only from the scenario journals' own folder (a copy elsewhere is not 'refused').
R0342-WB-02 rollback-check: every journal the product guards is checked (an unreadable product folder is a typed refusal, not 'no difference').
IR41-S3-05  an interrupted fork whose checkpoint can no longer be forked as it was (closure refused or changed): status says it cannot be
            completed here, the fork page shows no 'complete' button and says why (EN/FR); the retry POST writes nothing.
IR41-S2-07  CLI project-export --checkpoint follows the same rule as the page (a checkpoint carrying an undeclared rate travels as /3, declared).
IR41-S4-01  (residual) French fork-page strings: typographic apostrophes, no-break space before : ; ! ?"""
import copy
import hashlib
import io
import json
import os
import pathlib
import re
import shutil
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import test_v10_r0341_lead_review2_fixes as B2  # noqa: E402
from v9.delta import changes as CH, fork_view as FV, jsonl_tail as JT, notebook as N, paycal as PC, pcheck as CK, pfork as PF, ppackage as PP  # noqa: E402
from v9.delta import practice as PR, rollback as RB, rproject as P, thesis as T, thesis_view as TV  # noqa: E402
from v9.delta import desk as K  # noqa: E402
from v9.delta.contracts import DeltaRefusal  # noqa: E402

TARGETS = ("R03-21F", "R03-35C", "R03-37C", "R03-38C", "R03-39C", "R03-40C")


def lose(p: pathlib.Path):
    """The journal is deleted after an interrupted save had moved its partial last line aside (the product's own evidence)."""
    p.parent.mkdir(parents=True, exist_ok=True)
    b = p.read_bytes() if p.exists() else b'{"a": 1}\n'
    if not b.endswith(b"\n"):
        b += b"\n"
    p.write_bytes(b + b'{"partial'); JT.quarantine(p, len(b), b'{"partial'); p.unlink()


def rows(res):
    return [(x["kind"], x.get("name"), x["outcome"], x["why"]) for x in res["records"]]


class Staleness(unittest.TestCase):
    def setUp(self):
        self.t = pathlib.Path(tempfile.mkdtemp(prefix="r0342_wb_st_")); PR.init(self.t / "ws"); self.d = K.Desk(self.t / "ws/desk"); self.st = TV.store_for(self.d)

    def tearDown(self):
        shutil.rmtree(self.t, True)

    def later(self):
        last = self.st.get("ZZNR-T1"); spec = copy.deepcopy(last["spec"])
        spec.update(schema="yuclaw.thesis.spec/5", version=last["version"] + 1, parent_digest=last["spec_digest"]); spec.pop("spec_digest", None); spec["spec_digest"] = T.spec_digest(spec)
        with open(self.st.path, "a") as f:
            f.write(T.canonical({"thesis_id": "ZZNR-T1", "version": spec["version"], "saved_at": "2026-12-10T00:00:00Z", "note": "later build (fictional)", "spec_digest": spec["spec_digest"], "spec": spec}) + "\n")
        return last

    def test_s1_06_later_build_version_is_refused(self):
        last = self.st.get("ZZNR-T1"); nb = {"bindings": {"ZZNR-T1": {"spec_digest": last["spec_digest"], "version": last["version"]}}, "catalog": {}}
        self.assertEqual(N.staleness(nb, self.d.root, None), [])
        self.later(); before = B2.files(self.d.root)
        with self.assertRaises(DeltaRefusal) as cm:
            N.staleness(nb, self.d.root, None)
        self.assertEqual(cm.exception.code, "UNSUPPORTED_VERSION")
        self.assertEqual(B2.files(self.d.root), before)

    def test_s1_06_binding_to_absent_thesis_still_skipped(self):
        nb = {"bindings": {"ZZXX-T9": {"spec_digest": "0" * 64, "version": 1}}, "catalog": {}}
        self.assertEqual(N.staleness(nb, self.d.root, None), [])

    def test_s1_06_newer_draft_still_reported(self):
        last = self.st.get("ZZNR-T1"); nb = {"bindings": {"ZZNR-T1": {"spec_digest": "f" * 64, "version": last["version"]}}, "catalog": {}}
        self.assertEqual([x["status"] for x in N.staleness(nb, self.d.root, None)], ["NEW_DRAFT_AVAILABLE"])


class RollbackLocations(unittest.TestCase):
    def setUp(self):
        self.t, self.d, self.st, self.pj = B2.fresh()
        ts = TV.store_for(self.d); v1 = ts.get("ZZNR-T1"); c2 = copy.deepcopy(ts.case(v1["spec"]["case"]["digest"])); c2["version"] = 2
        CH.intake(self.d.root, "ZZNR-T1", c2, note="fictional")

    def tearDown(self):
        shutil.rmtree(self.t, True)

    def all_targets(self, ws=None):
        return {tg: RB.check(ws or (self.t / "ws"), tg) for tg in TARGETS}

    def test_s4_02_copies_inside_workspace_not_assessed(self):
        r = self.d.root; ts = TV.store_for(self.d)
        (r / "backup/theses").mkdir(parents=True); (r / "backup/changes").mkdir(parents=True)
        (r / "backup/theses/theses.jsonl").write_text(ts.path.read_text().splitlines(True)[0]); shutil.copy(r / "changes/cards.jsonl", r / "backup/changes/cards.jsonl")
        (r / "old").mkdir(); (r / "old/scenarios.jsonl").write_text(json.dumps({"scenario_id": "S-1", "version": 3}) + "\n")
        (r / "old/scenarios_typed.jsonl").write_text(json.dumps({"scenario_id": "S-2", "version": 1, "schema": "yuclaw.delta.scenario/3"}) + "\n")
        before = B2.files(r)
        for tg, res in self.all_targets().items():
            # R03-52 lead (L-ROLLBACK-R0352-FORMATS-01, post-freeze test update): this workspace's research was saved as research-record/2, which every
            # established target refuses as a whole (one RESEARCH row, REFUSED); the assertion about this test's own records is unchanged.
            self.assertEqual([x["why"] for x in res["records"]], ["RESEARCH_FORMAT_NOT_READ"], (tg, rows(res)))
            self.assertEqual(sorted(x["file"] for x in res["not_assessed_copies"]),
                             ["backup/changes/cards.jsonl", "backup/theses/theses.jsonl", "old/scenarios.jsonl", "old/scenarios_typed.jsonl"])
            for lang in ("en", "fr"):
                self.assertIn("backup/theses/theses.jsonl", RB.text(res, lang))
        self.assertEqual(B2.files(r), before)

    def test_s4_02_real_loss_still_listed_beside_a_copy(self):
        r = self.d.root; ts = TV.store_for(self.d)
        (r / "backup/theses").mkdir(parents=True); shutil.copy(ts.path, r / "backup/theses/theses.jsonl")
        ts.path.unlink()                                                     # the real history is lost; the change card shows it existed
        res = self.all_targets()
        for tg in TARGETS[:-1]:
            self.assertEqual(res[tg]["verdict"], "UNSAFE", tg)
            self.assertIn(("HISTORY", "theses/theses.jsonl", "DIFFERENT_RESULT", "HISTORY_READ_AS_EMPTY"), rows(res[tg]))
        # R03-52 lead (L-ROLLBACK-R0352-FORMATS-01, post-freeze test update): this workspace's research was saved as research-record/2, which every
        # established target refuses as a whole (one RESEARCH row, REFUSED); the assertion about this test's own records is unchanged.
        self.assertEqual([x["why"] for x in res["R03-40C"]["records"]], ["RESEARCH_FORMAT_NOT_READ"])

    def test_s4_02_backup_like_workspace_name_hides_nothing(self):
        dst = self.t / "Practice backup copy"; shutil.copytree(self.t / "ws", dst)
        TV.store_for(K.Desk(dst / "desk")).path.unlink()
        res = self.all_targets(dst)
        for tg in TARGETS[:-1]:
            self.assertEqual(res[tg]["verdict"], "UNSAFE", tg)
            self.assertEqual(res[tg]["not_assessed_copies"], [])

    def test_s4_04_no_reader_wording(self):
        for rel in ("review/content_decisions.jsonl", "protection_receipts.jsonl"):
            lose(self.d.root / rel)
        res = self.all_targets()
        for tg in ("R03-21F", "R03-35C"):
            got = [x for x in rows(res[tg]) if x[1] in ("review/content_decisions.jsonl", "protection_receipts.jsonl")]
            self.assertEqual(sorted(got), [("HISTORY", "protection_receipts.jsonl", "SILENTLY_IGNORED", "HISTORY_NO_READER"),
                                           ("HISTORY", "review/content_decisions.jsonl", "SILENTLY_IGNORED", "HISTORY_NO_READER")], tg)
            self.assertEqual(res[tg]["verdict"], "UNSAFE")
            for lang in ("en", "fr"):
                tx = RB.text(res[tg], lang)
                self.assertNotIn("reads it as empty", tx); self.assertNotIn("le lit comme vide", tx)
        for tg in ("R03-37C", "R03-38C", "R03-39C"):
            self.assertIn(("HISTORY", "review/content_decisions.jsonl", "DIFFERENT_RESULT", "HISTORY_READ_AS_EMPTY"), rows(res[tg]))
        # R03-52 lead (L-ROLLBACK-R0352-FORMATS-01, post-freeze test update): this workspace's research was saved as research-record/2, which every
        # established target refuses as a whole (one RESEARCH row, REFUSED); the assertion about this test's own records is unchanged.
        self.assertEqual([x["why"] for x in res["R03-40C"]["records"]], ["RESEARCH_FORMAT_NOT_READ"])
        fr = RB.text(res["R03-21F"], "fr")
        self.assertNotRegex(fr, r" [:;!?]")
        self.assertNotIn("'", fr)

    def test_wb_01_scenario_rows_only_from_scenario_folder(self):
        (self.d.root / "old").mkdir(); (self.d.root / "old/scenarios_typed.jsonl").write_text('{"scenario_id": "S-2", "version": 1}\n')
        self.assertEqual([x for x in rows(RB.check(self.t / "ws", "R03-21F")) if x[0] == "SCENARIO"], [])

    def test_wb_02_unreadable_product_folder_is_typed(self):
        if os.geteuid() == 0:
            self.skipTest("root reads any file")
        p = self.d.root / "workbooks/approvals"; p.mkdir(parents=True, exist_ok=True); (p / "attempts.jsonl").write_text('{"a": 1}\n'); os.chmod(p, 0)
        try:
            with self.assertRaises(DeltaRefusal) as cm:
                RB.check(self.t / "ws", "R03-21F")
            self.assertEqual(cm.exception.code, "ROLLBACK_UNREADABLE")
            self.assertNotIn(str(self.t), str(cm.exception))
        finally:
            os.chmod(p, 0o755)

    def test_healthy_workspace_unchanged(self):
        for tg, res in self.all_targets().items():
            # R03-52 lead (L-ROLLBACK-R0352-FORMATS-01, post-freeze test update): this workspace's research was saved as research-record/2, which every
            # established target refuses as a whole (one RESEARCH row, REFUSED); the assertion about this test's own records is unchanged.
            self.assertEqual((res["verdict"], [x["why"] for x in res["records"]], res["not_assessed_copies"]), ("UNSAFE", ["RESEARCH_FORMAT_NOT_READ"], []), tg)


class LegacyFork(unittest.TestCase):
    """IR41-S3-05: an interrupted fork whose closure carried an undeclared calendar (as builds before the R03-41 refusal forked it)."""

    def setUp(self):
        self.t, self.d, self.st, self.pj = B2.fresh()
        self.fx, pj = B2.existing(self.d, self.st, self.pj, B2.cal([B2.rc("7", "1.6"), B2.pay("4.38")], PC.SCHEMA), "existing /1 fx")
        self.pl, pj = B2.existing(self.d, self.st, pj, B2.cal([dict(B2.pay("1"), id="P2")], PC.SCHEMA), "plain /1")
        self.ck, self.pj = CK.checkpoint_and_attach(self.d, P.get(self.d, pj["id"]), note="legacy")
        with mock.patch.object(PC, "undeclared_quotation", lambda *_a, **_k: []):       # the earlier build's closure: the calendar is a plain COPY
            pv = PF.preview(self.d, self.ck, name="Legacy fork")
            with self.assertRaises(DeltaRefusal):
                PF.fork(self.d, self.ck, name="Legacy fork", token=pv["token"], _interrupt_after=1)
        self.txn = self.st.records("FORK_TXN")[-1]["body"]["txn"]

    def tearDown(self):
        shutil.rmtree(self.t, True)

    def test_s3_05_status_not_resumable(self):
        s = PF.status(self.d, self.txn)
        self.assertEqual(s["state"], "INCOMPLETE_NOT_RESUMABLE")
        self.assertEqual(s["reason"], "CLOSURE_REFUSED")
        self.assertEqual(s["refused"], [{"kind": "SCHEDULE", "id": self.fx["id"], "rev": 1, "rule": "QUOTATION_NOT_DECLARED"}])
        self.assertNotIn("run the same fork again", s["recovery"])
        self.assertEqual((s["copies_written"], s["copies_planned"]), (1, 2))

    def test_s3_05_page_and_retry(self):
        before = B2.files(self.d.root)
        for lang in ("en", "fr"):
            h = FV.v_fork(self.d, lang, {"pid": [self.pj["id"]]}, "x"); h = h if isinstance(h, str) else h.decode()
            li = re.search(r'<li data-incomplete="%s"[^>]*>(.*?)</li>' % self.txn, h, re.S).group(0)
            self.assertIn('data-fork-resumable="false"', li)
            self.assertNotIn("/project/fork/save", li)
            self.assertIn("payment-calendar/3", li)
            self.assertIn(self.fx["id"], li)
            out = FV.post(self.d, "/project/fork/save", {"csrf": "x", "pid": self.pj["id"], "ck": self.ck["id"], "ckrev": str(self.ck["revision"]), "name": "Legacy fork", "token": "retry"}, {}, lang, "x")
            self.assertEqual(out[1], 409)
        self.assertEqual(B2.files(self.d.root), before)
        self.assertIn(P.current(self.d)[-1]["id"], PF.incomplete_projects(self.d))         # the partial fork is kept as it is, never deleted

    def test_s3_05_resumable_fork_keeps_button(self):
        t, d, st, pj = B2.fresh()
        try:
            a, pj = B2.existing(d, st, pj, B2.cal([B2.rc("7", "0.625", "to_per_from"), B2.pay("4.38")], PC.SCHEMA), "to_per_from")
            b, pj = B2.existing(d, st, pj, B2.cal([dict(B2.pay("1"), id="P2")], PC.SCHEMA), "plain")
            ck, pj = CK.checkpoint_and_attach(d, P.get(d, pj["id"]), note="ok"); pv = PF.preview(d, ck, name="F")
            with self.assertRaises(DeltaRefusal):
                PF.fork(d, ck, name="F", token=pv["token"], _interrupt_after=1)
            txn = st.records("FORK_TXN")[-1]["body"]["txn"]
            self.assertEqual(PF.status(d, txn)["state"], "INCOMPLETE_TRANSACTION")
            h = FV.v_fork(d, "en", {"pid": [pj["id"]]}, "x"); h = h if isinstance(h, str) else h.decode()
            li = re.search(r'<li data-incomplete="%s"[^>]*>(.*?)</li>' % txn, h, re.S).group(0)
            self.assertIn('data-fork-resumable="true"', li); self.assertIn("/project/fork/save", li)
            out = FV.post(d, "/project/fork/save", {"csrf": "x", "pid": pj["id"], "ck": ck["id"], "ckrev": str(ck["revision"]), "name": "F", "token": "retry"}, {}, "en", "x")
            self.assertEqual(out[0], "redirect"); self.assertEqual(PF.status(d, txn)["state"], "COMPLETE")
        finally:
            shutil.rmtree(t, True)


class CheckpointExportParity(unittest.TestCase):
    def setUp(self):
        self.t, self.d, self.st, self.pj = B2.fresh()

    def tearDown(self):
        shutil.rmtree(self.t, True)

    def cli(self, ck):
        from v9.delta import cli
        out = self.t / f"cli_{ck['id']}.zip"; buf = io.StringIO()
        with mock.patch("sys.stdout", buf):
            rc = cli.main(["project-export", "--desk", str(self.d.root), "--project", self.pj["id"], "--checkpoint", ck["id"], "--out", str(out)])
        return rc, json.loads(buf.getvalue()), out

    def test_s2_07_cli_checkpoint_follows_page(self):
        from v9.delta import project_view2 as PV2
        r, pj = B2.existing(self.d, self.st, self.pj, B2.cal([B2.rc("7", "1.6"), B2.pay("4.38")], PC.SCHEMA), "existing /1 fx")
        ck, self.pj = CK.checkpoint_and_attach(self.d, P.get(self.d, pj["id"]), note="s2-07")
        rc, o, out = self.cli(ck)
        self.assertEqual(rc, 0)
        cli_schema = PP.open_package3(out.read_bytes())[2]
        page = PV2.v_package(self.d, "en", {"pid": [self.pj["id"]], "ck": [ck["id"]], "download": ["1"]}, "x")
        self.assertEqual(cli_schema, PP.open_package3(page[1])[2])
        self.assertEqual(cli_schema, PP.SCHEMA3); self.assertEqual(o.get("package"), PP.SCHEMA3)

    def test_s2_07_ordinary_checkpoint_unchanged(self):
        r, pj = B2.existing(self.d, self.st, self.pj, B2.cal([B2.rc("7", "0.625", "to_per_from"), B2.pay("4.38")], PC.SCHEMA), "to_per_from /1")
        ck, self.pj = CK.checkpoint_and_attach(self.d, P.get(self.d, pj["id"]), note="plain")
        rc, o, out = self.cli(ck)
        self.assertEqual(rc, 0)
        self.assertEqual(out.read_bytes(), PP.export(self.d, P.get(self.d, self.pj["id"]), ck))


class ForkFrenchTypography(unittest.TestCase):
    def test_s4_01_residual(self):
        bad = []
        for k, v in list(FV.T["fr"].items()) + list(FV.REFUSALS_FR.items()) + list(FV.KW["fr"].items()) + list(FV.NOT_RESUMABLE["fr"].items()):
            if "'" in v or re.search(r" [:;!?]", v):
                bad.append(k)
        self.assertEqual(bad, [])


class ReviewDraftsHistory(unittest.TestCase):
    """IR41-S1-08 (INFO) accounted for: the review DRAFTS store (review_ws.DraftStore, review/drafts.jsonl), which the 81a4b3cf test named but
    did not exercise, refuses a lost journal as HISTORY_MISSING and reads a healthy one. Demonstrates existing behaviour (passes on 3dee21eb)."""
    def test_s1_08_drafts_store_lost_history(self):
        from v9.delta import review_ws as RW
        t = pathlib.Path(tempfile.mkdtemp(prefix="r0342_wb_drafts_"))
        try:
            (t / "review").mkdir(); p = t / "review/drafts.jsonl"; p.write_text('{"item_id": "ZZNR-T1:x", "action": "KEEP"}\n')
            self.assertEqual(len(RW.DraftStore(t / "review").records()), 1)
            lose(p)
            with self.assertRaises(DeltaRefusal) as cm:
                RW.DraftStore(t / "review").records()
            self.assertEqual(cm.exception.code, "HISTORY_MISSING")
        finally:
            shutil.rmtree(t, True)


if __name__ == "__main__":
    unittest.main()
