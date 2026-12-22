"""R03-41 lead — fixes for internal review set 3 (lead/review/INTERNAL_REVIEW_SET3_R03_41.json; internal, not Codex). FICTIONAL data in temp dirs.
IR41-S3-01 mac_check: operation B is stated as assessed only when an older runtime ran it; without --old the result says NOT ASSESSED.
IR41-S3-02 rollback-check: every journal of the workspace (and every journal an interrupted-save copy names) goes through the history check,
           not a fixed list (a lost review/scenarios.jsonl is listed).
IR41-S3-03 rollback-check for R03-40C: a LOST thesis journal is not listed (R03-40C refuses it on /controls too); a shorter copy put back is
           listed as counted on its controls page only.
IR41-S3-04 fork preview: the refused calendar's table row says refused (not 'copied'); the refusal heading and the FORK_REFUSED action no
           longer say 'missing' / 'type may not travel'."""
import copy
import json
import pathlib
import re
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import test_v10_r0341_lead_review2_fixes as B2  # noqa: E402
from v9.delta import changes as CH, contracts as C, fork_view as FV, jsonl_tail as JT, paycal as PC, pcheck as CK, pfork as PF, rollback as RB, rproject as P, thesis_view as TV  # noqa: E402
from v9.delta import desk as K  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
HELPERS = pathlib.Path(__import__("os").environ.get("YUCLAW_HANDOFF_SOURCE", str(ROOT / "tools/candidate_handoff")))   # as test_v10_r0324s: installed runs point at the candidate's copy
TARGETS = ("R03-21F", "R03-35C", "R03-37C", "R03-38C", "R03-39C", "R03-40C")


class ReviewSet3(unittest.TestCase):
    def setUp(self):
        self.t, self.d, self.st, self.pj = B2.fresh()

    def tearDown(self):
        shutil.rmtree(self.t, True)

    def verdicts(self):
        return {tg: RB.check(self.t / "ws", tg) for tg in TARGETS}

    def test_s3_02_lost_unlisted_journal(self):
        # R03-52 lead (L-ROLLBACK-R0352-FORMATS-01, post-freeze test update): this workspace's research was saved as research-record/2, which every
        # established target refuses as a whole (one RESEARCH row, REFUSED); the assertion about this test's own records is unchanged.
        self.assertEqual({tg: [x["why"] for x in r["records"]] for tg, r in self.verdicts().items() if [x["why"] for x in r["records"]] != ["RESEARCH_FORMAT_NOT_READ"]}, {})   # healthy: no other row
        p = self.d.root / "review/scenarios.jsonl"; p.parent.mkdir(parents=True, exist_ok=True); rec = b'{"a": 1}\n'
        p.write_bytes(rec + b'{"partial'); JT.quarantine(p, len(rec), b'{"partial'); p.unlink()
        self.assertNotIn("review/scenarios.jsonl", RB.HISTORIES); snap = B2.files(self.d.root)
        res = self.verdicts()
        for tg in TARGETS[:-1]:
            self.assertEqual(res[tg]["verdict"], "UNSAFE", tg)
            self.assertIn(("HISTORY", "review/scenarios.jsonl", "HISTORY_READ_AS_EMPTY"), [(x["kind"], x["name"], x["why"]) for x in res[tg]["records"]])
        self.assertEqual([x["why"] for x in res["R03-40C"]["records"]], ["RESEARCH_FORMAT_NOT_READ"])   # R03-40C (81a4b3cf) refuses a lost review-drafts journal itself: no HISTORY row (R03-52 lead: only the research-record/2 row)
        self.assertEqual(B2.files(self.d.root), snap)

    def _thesis_v2(self):
        ts = TV.store_for(self.d); v1 = ts.get("ZZNR-T1"); c2 = copy.deepcopy(ts.case(v1["spec"]["case"]["digest"])); c2["version"] = 2
        CH.intake(self.d.root, "ZZNR-T1", c2, note="fictional"); return ts

    def test_s3_03_r0340c_thesis_rows(self):
        ts = self._thesis_v2(); b = ts.path.read_bytes()
        ts.path.unlink()                                                                  # lost: R03-40C refuses it on /controls (29d0b789)
        self.assertNotIn("HISTORY", [x["kind"] for x in RB.check(self.t / "ws", "R03-40C")["records"]])
        self.assertIn("HISTORY_READ_AS_EMPTY", [x["why"] for x in RB.check(self.t / "ws", "R03-39C")["records"]])
        ts.path.write_bytes(b.split(b"\n")[0] + b"\n")                                    # an older, shorter copy put back
        res = RB.check(self.t / "ws", "R03-40C")
        rows = [(x["name"], x["why"]) for x in res["records"] if x["kind"] == "HISTORY"]
        self.assertEqual(rows, [("theses/theses.jsonl", "HISTORY_COUNTED_ON_CONTROLS_THESES")])
        for lang in ("en", "fr"):
            self.assertNotIn("controls file of a thesis package", RB.text(res, lang))

    def test_s3_04_fork_preview_says_refused(self):
        r, pj = B2.existing(self.d, self.st, self.pj, B2.cal([B2.rc("7", "1.6"), B2.pay("4.38")], PC.SCHEMA_EXACT), "existing /2 fx")
        ck, pj = CK.checkpoint_and_attach(self.d, P.get(self.d, pj["id"]), note="s3")
        pv = PF.preview(self.d, ck, name="S3 fork")
        self.assertEqual([x["rule"] for x in pv["closure"]["records"] if x["id"] == r["id"]], ["QUOTATION_NOT_DECLARED"])
        for lang in ("en", "fr"):
            h = FV.preview_html(lang, pv)
            self.assertNotIn(f'data-rule="COPY">{K.esc(FV._rule("COPY", lang))}</span></td><td>{r["id"]}', h)
            self.assertIn('data-rule="QUOTATION_NOT_DECLARED"', h)
            self.assertNotIn("may not travel", h); self.assertNotIn("ne peut pas voyager", h)
        self.assertNotRegex(FV.preview_html("fr", pv), r"SD-\d+:")
        for lang in ("en", "fr"):
            self.assertNotRegex(C.ACTIONS["FORK_REFUSED"][lang], r"(?i)which record is missing|l’enregistrement manquant")
        with self.assertRaises(C.DeltaRefusal) as cm:
            PF.fork(self.d, ck, name="S3 fork", token=pv["token"])
        self.assertIn("QUOTATION_NOT_DECLARED", str(cm.exception))


class MacCheckGate(unittest.TestCase):
    """IR41-S3-01: the result block of mac_check.sh run on synthetic step JSON (every non-B check passing)."""
    def run_block(self, tmp, steps, helper_b="1"):
        sh = (HELPERS / "mac_check.sh").read_text()
        block = re.search(r'python3 -I - "\$target" "\$helper_b" <<\'PY\'\n(.*?)\nPY\n', sh, re.S).group(1)
        pf = {"venv": {"state": "MATCHES_WHEEL_BYTES", "interpreter_start": {"state": "INTERPRETER_START_VERIFIED"}}, "result": "MINIMAL_RUNTIME_INSTALLABLE_OFFLINE", "wheel": {"sha256": "FICTIONAL"}}
        (tmp / "recovery.json").write_text(json.dumps({"steps": steps})); (tmp / "preflight_installed.json").write_text(json.dumps(pf))
        if steps.get("old_runtimes"):
            (tmp / "old_identity.json").write_text(json.dumps({"reference": "R03-21F_fictional", "state": "MATCHES_REFERENCE", "observed": {}})); (tmp / "preflight_old_installed.json").write_text(json.dumps(pf))
        subprocess.run([sys.executable, "-I", "-", str(tmp), helper_b], input=block, capture_output=True, text=True)
        return json.loads((tmp / "MAC_CHECK_RESULT.json").read_text())

    def test_s3_01_without_old_not_assessed(self):
        import tempfile
        served = {l: {"project": 200, "plan_page": 200, "ids_shown": True, "pending_request_shown": True, "plan_label_shown": True, "draft_label_shown": True} for l in ("en", "fr")}
        steps = {"installed": {"imports_from_installed_wheel": True}, "served_1": served, "served_2": served, "port_conflict": {"stderr": "PORT_IN_USE", "first_still_serving": True},
                 "reopen": {"workspace_bytes_identical_across_start_get_stop_restart": True, "records_identical": True}, "reinit_refused": {"rc": 1},
                 "replay_new_runtime": {"summary": {"plans": "REPRODUCED"}}, **{k: {"summary": {"integrity": "REFUSED"}} for k in ("replay_edit_plans", "replay_drop_plans", "replay_unknown_semantic")},
                 "workspace": {"seeded": {"action_plan": {"state": "SEEDED"}}}}
        b_ok = {"target": "R03-21F", "verdict": "UNSAFE", "predicted_calendars": {"SD-1@1": "DIFFERENT_RESULT"}, "prediction_equals_observation": True, "copy_unchanged": True}
        old = [{"replay_new_package": {"integrity_code": "PACKAGE_SCHEMA_UNSUPPORTED"}, "copy_unchanged_by_old_runtime": True, "rollback_b": b_ok}]
        for name, st, hb, want in (("no --old", steps, "1", "NOT ASSESSED: no older runtime ran operation B"), ("--old, B ran", dict(steps, old_runtimes=old), "1", True),
                                   ("older helper", dict(steps, old_runtimes=old), "0", "NOT ASSESSED: this candidate's recovery_check.py predates")):
            t = pathlib.Path(tempfile.mkdtemp(prefix="r0341_ir3m_"))
            try:
                res = self.run_block(t, st, hb); got = res["rollback_operation_b_assessed"]
                self.assertTrue(got is True if want is True else (isinstance(got, str) and got.startswith(want)), (name, got))
            finally:
                shutil.rmtree(t, True)



class ReviewSet4(unittest.TestCase):
    """IR41-S4-01 French typography of the rewritten FORK_REFUSED flash; IR41-S4-03 an unreadable discovered history is a typed, workspace-relative
    refusal (no absolute path), not an untyped PermissionError."""
    def test_s4_01_fork_refused_french(self):
        s = FV.REFUSALS_FR["FORK_REFUSED"]; self.assertNotRegex(s, r"\S [;:!?]"); self.assertNotIn("'", s)

    @unittest.skipIf(__import__("os").geteuid() == 0, "root reads any file")
    def test_s4_03_unreadable_history_typed(self):
        t, d, st, pj = B2.fresh()
        try:
            # R03-42 wb (IR41-S4-02): a file OUTSIDE the product's journal locations is a copy no build reads: listed as not assessed, never opened.
            # The requirement of this test (an unreadable HISTORY is a typed refusal naming the workspace-relative file) is kept on a product location.
            p = d.root / "misc2/theses/theses.jsonl"; p.parent.mkdir(parents=True); p.write_text('{"thesis_id": "X"}\n'); p.chmod(0)
            q = d.root / "theses/theses.jsonl"; q.chmod(0)
            with self.assertRaises(C.DeltaRefusal) as cm:
                RB.check(t / "ws", "R03-21F")
            self.assertEqual(cm.exception.code, "ROLLBACK_UNREADABLE"); self.assertNotIn(str(t), str(cm.exception)); self.assertIn("theses/theses.jsonl", str(cm.exception))
            self.assertNotIn("misc2", str(cm.exception))
            q.chmod(0o644)
            self.assertEqual(RB.check(t / "ws", "R03-21F")["not_assessed_copies"], [{"file": "misc2/theses/theses.jsonl"}])
        finally:
            (d.root / "misc2/theses/theses.jsonl").chmod(0o644)
            if (d.root / "theses/theses.jsonl").exists():
                (d.root / "theses/theses.jsonl").chmod(0o644)
            shutil.rmtree(t, True)


if __name__ == "__main__":
    unittest.main()
