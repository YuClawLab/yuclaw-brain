"""R03-38 W11: restart and retry at transaction boundaries (worker check wb/W11_RESTART_*.json kills a process after every write).
Regressions for the defects it found. All data is FICTIONAL."""
import copy
import json
import pathlib
import tempfile
import unittest
from unittest import mock

from v9.delta import batch as BA, content_review as CR, desk as K, jsonl_tail as JT, operations as OP, owner_auth as OA, paycal as PC, pcheck as CK, practice as PR, research as R, rproject as P, stress as S, thesis as T, thesis_view as TV, workspace as w


def tear(path):
    """What a process killed in the middle of an append leaves: half a line, no newline."""
    line = json.dumps({"partial": "x" * 200}); open(path, "a").write(line[: len(line) // 2])


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.o = PR.init(pathlib.Path(self.tmp.name) / "ws"); self.d = K.Desk(self.o["desk"])

    def tearDown(self):
        self.tmp.cleanup()


class TornLastLine(Base):
    """R0338-TORN-01 / R0338-OPLOG-01: a torn last line made every reader of the journal fail (questions, decisions) or swallowed the next record (operations)."""

    def test_question_journal(self):
        st = TV.store_for(self.d); s = copy.deepcopy(st.get("ZZNR-T1")["spec"]); s.pop("spec_digest"); s["threshold"] = "7"; tear(st.path)
        self.assertEqual(st.get("ZZNR-T1")["version"], 1)                                   # readable while the tail is torn
        r = st.save(s, thesis_id="ZZNR-T1"); self.assertEqual((r["version"], st.get("ZZNR-T1")["spec"]["threshold"]), (2, "7"))
        self.assertIsNone(JT.torn_tail(st.path)); self.assertEqual(len(list(st.path.parent.glob("*.interrupted-*"))), 1)     # the partial bytes are kept aside

    def test_content_decisions(self):
        pj = P.create(self.d, name="p", question="q")["id"]
        it = {"key": "BRIEF-T", "content_kind": "BRIEF", "entity": "ZZNR", "title": {"en": "t", "fr": "t"}, "fictional": True, "texts": {"en": {"current": "a", "proposed": "b"}, "fr": {"current": "a", "proposed": "b"}},
              "sources": [], "scope": {"en": "s", "fr": "s"}, "assumptions": [], "unresolved": []}
        rec = CR.save(self.d, it, project=pj); CR._journal(self.d).parent.mkdir(parents=True, exist_ok=True); tear(CR._journal(self.d))
        self.assertEqual(CR.decisions(self.d), [])
        p = CR.payload(self.d, rec["id"], rec["revision"], "ACCEPT", ""); op = OA.ACTIONS.preview(self.d.root, CR.OPERATION, p)["op_id"]
        CR.record(self.d, p, OA.ACTIONS.confirm(self.d.root, op, CR.payload(self.d, rec["id"], rec["revision"], "ACCEPT", "")))
        self.assertEqual([x["decision"] for x in CR.decisions(self.d)], ["ACCEPT"]); self.assertEqual(CR.state(self.d, rec)["state"], "ACCEPT")

    def test_scenario_and_stress_journals(self):
        root = pathlib.Path(self.tmp.name) / "scn"; st = w.ScenarioStore(root)
        c = {"schema": w.CASE_SCHEMA, "entity": "ZZSC", "label": "FICTIONAL", "as_of": "2026-12-31", "unit": "USD millions; million shares", "version": 1, "periods": [{"key": "2027", "from": "2027"}], "window_years": ["2027"], "window_choices": ["2027"],
             "shares": {"observations": [], "baseline": {"value": "3", "what": "f"}}, "obligations": [], "interest": {"by_period": {"2027": {"reference": "0"}}, "basis": "f"}, "cash": {}, "long_obligations": [], "limitations": []}
        a = {"opening_usable_cash": "1", "operating_cash": {"2027": "0"}, "capex": {"2027": "0"}, "interest_override": {"2027": "0"}}
        r1 = st.save(c, "one", a); tear(st.path_typed if st.path_typed.exists() else st.path_exact)
        self.assertEqual(len(st.records()), 1); r2 = st.save(c, "two", a); self.assertEqual(len(st.records()), 2); self.assertNotEqual(r1["scenario_id"], r2["scenario_id"])
        ss = S.StressStore(pathlib.Path(self.tmp.name) / "stress"); ss.save({"thesis_id": "X", "spec_digest": "a"}); tear(ss.path)
        self.assertEqual(len(ss.records()), 1); ss.save({"thesis_id": "X", "spec_digest": "b"}); self.assertEqual([r["stress_id"] for r in ss.records()], ["STR-X-1", "STR-X-2"])

    def test_operation_log_keeps_the_next_start(self):
        log = OP.OperationLog(pathlib.Path(self.tmp.name) / "ops"); a = log.start("BATCH_CHECKPOINT", {"x": 1}, label="a"); log.finish(a, "COMPLETED"); tear(log.path)
        b = log.start("BATCH_CHECKPOINT", {"x": 2}, label="b"); log.finish(b, "COMPLETED")
        self.assertEqual([(s["op_id"], s["state"]) for s in log.all_states()], [(a, "COMPLETED"), (b, "COMPLETED")])
        log.path.write_text("".join(x + "\n" for x in log.path.read_text().splitlines() if f'"{b}"' not in x or '"STARTED"' not in x))       # a start lost earlier
        self.assertEqual([s["op_id"] for s in log.all_states()], [a])
        with self.assertRaises(Exception) as e:
            log.state(b)
        self.assertEqual(getattr(e.exception, "code", None), "OPERATION_UNKNOWN")


class Retry(Base):
    def project(self):
        r = P.create(self.d, name="Batch (fictional)", question="q"); sc = PC.save(self.d, PR.calendar_period_payment()); r = P.add_member(self.d, r, {"kind": "SCHEDULE", "id": sc["id"], "rev": sc["revision"], "label": "Calendar"})
        return r, [{"id": "ok", "target": sc["id"], "item": "receipt", "field": "amount", "new": "60", "source": {"sha": self.o["documents"]["zznr_q3.htm"]}}]

    def test_a_completed_retry_clears_the_interrupted_warning(self):
        r, rows = self.project(); p = BA.preview(self.d, r, rows, ["ok"])
        with self.assertRaises(RuntimeError):
            BA.save(self.d, r, rows, ["ok"], p["preview_id"], fail_after="computed")
        self.assertIsNotNone(BA.interrupted_state(self.d, r)); BA.save(self.d, r, rows, ["ok"], p["preview_id"])
        self.assertIsNone(BA.interrupted_state(self.d, P.get(self.d, r["id"])))                      # R0338-BATCH-01: it stayed for ever

    def test_killed_between_attach_and_its_record_is_completed_by_the_retry(self):
        r, rows = self.project(); p = BA.preview(self.d, r, rows, ["ok"]); real = R.ResearchStore.save

        def die(self_, kind, body, **kw):
            if kind == "BATCH" and body.get("published"):
                raise SystemExit("killed after the attach")
            return real(self_, kind, body, **kw)
        with mock.patch.object(R.ResearchStore, "save", die), self.assertRaises(SystemExit):
            BA.save(self.d, r, rows, ["ok"], p["preview_id"])
        out = BA.save(self.d, r, rows, ["ok"], p["preview_id"]); st = R.ResearchStore(self.d.root)
        self.assertTrue(out["reused"]); self.assertTrue(out["batch"]["body"]["published"]); self.assertEqual((len(st.current("BATCH")), len(st.records("CHECKPOINT"))), (1, 1))
        self.assertIsNone(BA.interrupted_state(self.d, P.get(self.d, r["id"])))

    def test_the_same_checkpoint_request_again_writes_nothing(self):
        r, _rows = self.project(); ck, r2 = CK.checkpoint_and_attach(self.d, r, note="n"); n = len(R.ResearchStore(self.d.root).records())
        ck2, r3 = CK.checkpoint_and_attach(self.d, r2, note="n"); self.assertEqual((ck2["id"], r3["revision"], len(R.ResearchStore(self.d.root).records())), (ck["id"], r2["revision"], n))     # R0338-CK-01
        ck3, _ = CK.checkpoint_and_attach(self.d, r2, note="another note"); self.assertNotEqual(ck3["id"], ck["id"])                                            # a different request still checkpoints
        r4 = P.set_meta(self.d, P.get(self.d, r["id"]), notes="changed"); ck4, _ = CK.checkpoint_and_attach(self.d, r4, note="another note"); self.assertNotEqual(ck4["id"], ck3["id"])


if __name__ == "__main__":
    unittest.main()
