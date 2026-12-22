"""R03-38 FB fixes from the internal review (worker check, not Codex). All data is FICTIONAL, in temp dirs.

R0338-IR-02: a line separator other than "\\n" inside a stored text (U+2028 ...) made a whole journal unreadable (str.splitlines()).
R0338-IR-04: two simultaneous identical scenario saves wrote two versions; two simultaneous new saves shared one scenario id.
R0338-IR-06: interrupted bytes moved aside within one second at the same offset overwrote the earlier ones.
R0338-IR-08: journals outside the R0338-TORN-01 set failed on a torn last line and appended onto it.
R0338-IR-09: a recipient replaying a thesis package was not told that the recovery combinations were incomplete."""
import copy
import datetime
import json
import multiprocessing
import pathlib
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v10_r0336_units import case, inputs  # noqa: E402
from v9.delta import changes as C, content_review as CR, desk as K, jsonl_tail as JT, notebook as N, operations as OP, owner_auth as OA, package as PK  # noqa: E402
from v9.delta import practice as PR, receipts as RC, research as R, review_ws as RW, rproject as P, stress as S, thesis as T, thesis_view as TV  # noqa: E402
from v9.delta import watch_adapter as WA, workspace as w, xlupdate as XL  # noqa: E402

SEPARATORS = [" ", " ", "\u0085", "\x1c", "\x1d", "\x1e", "\x0b", "\x0c"]
TORN = b'{"partial": "xxxxxxxxxxxxxxxx'


def tear(path):
    with open(path, "ab") as f:
        f.write(TORN)


def item(key):
    return {"key": key, "content_kind": "BRIEF", "entity": "ZZNR", "title": {"en": "t", "fr": "t"}, "fictional": True, "texts": {"en": {"current": "a", "proposed": "b"}, "fr": {"current": "a", "proposed": "b"}},
            "sources": [], "scope": {"en": "s", "fr": "s"}, "assumptions": [], "unresolved": []}


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.t = pathlib.Path(t.name)

    def desk(self):
        return K.Desk(PR.init(self.t / "ws")["desk"])


class LineSeparators(Base):
    """R0338-IR-02."""

    def test_split_is_newline_only_and_matches_splitlines_on_ordinary_journals(self):
        for text in ("", "\n", "a", "a\n", "a\nb\n", "a\n\nb", "a\r\nb\r\n", '{"x": 1}\n{"y": 2}'):
            self.assertEqual(JT.split(text), text.splitlines(), repr(text))
        for sep in SEPARATORS:
            self.assertEqual(JT.split(f'{{"n": "a{sep}b"}}\n{{"n": 2}}\n'), [f'{{"n": "a{sep}b"}}', '{"n": 2}'])

    def test_content_decision_note(self):
        d = self.desk(); pj = P.create(d, name="Content review (fictional)", question="q")["id"]

        def decide(rec, decision, note):
            p = CR.payload(d, rec["id"], rec["revision"], decision, note); op = OA.ACTIONS.preview(d.root, CR.OPERATION, p)["op_id"]
            return CR.record(d, p, OA.ACTIONS.confirm(d.root, op, CR.payload(d, rec["id"], rec["revision"], decision, note)))
        kept = [s for s in SEPARATORS if s in R.clean_text(f"a{s}b", 100)]
        self.assertEqual(kept, [" ", " ", "\u0085"])                                   # the others are removed from notes before they are stored
        r0 = CR.save(d, item("T0X"), project=pj); decide(r0, "ACCEPT", "")
        for i, sep in enumerate(SEPARATORS):
            with self.subTest(sep=hex(ord(sep))):
                r_ = CR.save(d, item(f"T{i + 1}X"), project=pj); decide(r_, "REQUEST_CORRECTION", f"fix the date{sep}second line")
                self.assertEqual(CR.state(d, r0)["state"], "ACCEPT"); self.assertEqual(CR.state(d, r_)["state"], "REQUEST_CORRECTION")
        self.assertEqual(len(CR.decisions(d)), 1 + len(SEPARATORS)); self.assertEqual(CR._journal(d).read_bytes().count(b"\n"), 1 + len(SEPARATORS))

    def test_research_store_note(self):
        d = self.desk(); st = R.ResearchStore(d.root); a = st.save("NOTE", {"text": "first note"}, name="n1")
        for sep in SEPARATORS:
            with self.subTest(sep=hex(ord(sep))):
                st.save("NOTE", {"text": f"line one{sep}line two"}, name=f"n{ord(sep)}")
                self.assertEqual(st.get(a["id"])["id"], a["id"])
        self.assertEqual(len(st.records("NOTE")), 1 + len(SEPARATORS)); self.assertEqual(st.save("NOTE", {"text": "third"}, name="n3")["kind"], "NOTE")

    def test_operation_label_thesis_note_stress_note_and_receipts(self):
        log = OP.OperationLog(self.t / "ops"); ss = S.StressStore(self.t / "stress"); ths = T.ThesisStore(self.t / "theses")
        d = self.desk(); spec = copy.deepcopy(TV.store_for(d).get("ZZNR-T1")["spec"]); spec.pop("spec_digest")
        for i, sep in enumerate(SEPARATORS):
            with self.subTest(sep=hex(ord(sep))):
                op = log.start("BATCH_CHECKPOINT", {"x": i}, label=f"batch{sep}preview"); self.assertEqual(log.state(op)["state"], "RUNNING")
                s_ = dict(copy.deepcopy(spec), threshold=str(i + 1)); ths.save(s_, thesis_id="ZZ-T", note=f"edit{sep}note")
                ss.save({"thesis_id": "X", "spec_digest": str(i)}, note=f"a{sep}b")
                rc = {"schema": RC.SCHEMA, "observed_at": "2026-12-10T00:00:00Z", "build": {"record_sha256": "a" * 64}, "checked_by": f"worker{sep}check", "checks": [{"check": f"c{i}{sep}x", "pass": True}]}
                self.assertEqual(RC.record(self.t, rc)["state"], "RECORDED")
        self.assertEqual(len(log.all_states()), len(SEPARATORS)); self.assertEqual(len(ths.records()), len(SEPARATORS)); self.assertEqual(len(ss.records()), len(SEPARATORS))
        st_, got = RC.parse((self.t / RC.FILE).read_bytes()); self.assertEqual((st_, len(got)), ("OK", len(SEPARATORS)))

    def test_change_cards_notebooks_events_approvals_review_scenarios_raw_lines(self):
        """Readers of the other append journals: a stored text with each separator is one record."""
        for sep in SEPARATORS:
            line = json.dumps({"card_id": "CH-1", "card": {"card_key": "k"}, "note": f"a{sep}b", "event_key": "e", "approval_id": "A"}, ensure_ascii=False) + "\n"
            for nm, mk, fname in (("changes", lambda p: C.ChangeStore(p), "cards.jsonl"), ("notebook", lambda p: N.NotebookStore(p), "notebooks.jsonl"), ("events", lambda p: WA.Events(p), "watch_events.jsonl"),
                                  ("drafts", lambda p: RW.DraftStore(p), "drafts.jsonl")):
                with self.subTest(store=nm, sep=hex(ord(sep))):
                    root = self.t / f"{nm}-{ord(sep)}"; root.mkdir(); (root / fname).write_text(line * 2, encoding="utf-8")
                    self.assertEqual(len(mk(root).records()), 2)
            root = self.t / f"xl-{ord(sep)}"; root.mkdir(); (root / "approvals.jsonl").write_text(line * 2, encoding="utf-8")
            self.assertEqual(len(XL.ApprovalStore(root, create=False).approvals()), 2)


def _race(n=2):
    """Patch ScenarioStore._append so that every request has passed all checks made outside the store lock before any of them appends."""
    bar = threading.Barrier(n, timeout=20); orig = w.ScenarioStore._append

    def slow(self, rec, guard=None):
        bar.wait()
        return orig(self, rec, guard=guard)
    return mock.patch.object(w.ScenarioStore, "_append", slow)


def _proc_save(root, sid, op, bar):
    orig = w.ScenarioStore._append

    def slow(self, rec, guard=None):
        bar.wait(20)
        return orig(self, rec, guard=guard)
    w.ScenarioStore._append = slow
    w.ScenarioStore(root).save(case("USD units; shares"), "dup" if sid is None else "s", inputs(op=op) if op else inputs(), scenario_id=sid)


class ConcurrentScenarioSaves(Base):
    """R0338-IR-04: the unchanged check and the new id are decided under the store lock."""

    def test_threads_identical_new_version_writes_one_version(self):
        c = case("USD units; shares"); st = w.ScenarioStore(self.t / "s"); v1 = st.save(c, "s", inputs()); out = []
        with _race():
            ts = [threading.Thread(target=lambda: out.append(w.ScenarioStore(st.root).save(c, "s", inputs(op=2000000), scenario_id=v1["scenario_id"]))) for _ in range(2)]
            [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual([(r["version"], r["assumptions"]["operating_cash"]["2027"]) for r in st.history(v1["scenario_id"])], [(1, "1000000"), (2, "2000000")])
        self.assertEqual({r["digest"] for r in out}, {st.get(v1["scenario_id"])["digest"]})                # both requests answer with the one version written

    def test_threads_new_saves_get_distinct_ids(self):
        c = case("USD units; shares"); st = w.ScenarioStore(self.t / "s4")
        with _race():
            ts = [threading.Thread(target=lambda: w.ScenarioStore(st.root).save(c, "dup", inputs())) for _ in range(2)]
            [t.start() for t in ts]; [t.join() for t in ts]
        ids = [(r["scenario_id"], r["version"]) for r in st.records()]
        self.assertEqual(len(ids), 2); self.assertEqual(len(set(ids)), 2); self.assertEqual({v for _, v in ids}, {1})

    def test_two_processes(self):
        ctx = multiprocessing.get_context("fork"); c = case("USD units; shares")
        st = w.ScenarioStore(self.t / "p1"); v1 = st.save(c, "s", inputs()); bar = ctx.Barrier(2)
        ps = [ctx.Process(target=_proc_save, args=(st.root, v1["scenario_id"], 2000000, bar)) for _ in range(2)]
        [p.start() for p in ps]; [p.join(60) for p in ps]; self.assertEqual([p.exitcode for p in ps], [0, 0])
        self.assertEqual([r["version"] for r in st.history(v1["scenario_id"])], [1, 2])
        st2 = w.ScenarioStore(self.t / "p2"); bar = ctx.Barrier(2)
        ps = [ctx.Process(target=_proc_save, args=(st2.root, None, None, bar)) for _ in range(2)]
        [p.start() for p in ps]; [p.join(60) for p in ps]; self.assertEqual([p.exitcode for p in ps], [0, 0])
        self.assertEqual(len({(r["scenario_id"], r["version"]) for r in st2.records()}), 2)

    def test_sequential_behaviour_unchanged(self):
        c = case("USD units; shares"); st = w.ScenarioStore(self.t / "s3"); a1 = st.save(c, "s", inputs())
        st.save(c, "s", inputs(op=2000000), scenario_id=a1["scenario_id"]); st.save(c, "s", inputs(op=2000000), scenario_id=a1["scenario_id"])
        self.assertEqual([r["version"] for r in st.history(a1["scenario_id"])], [1, 2])
        b = st.save(c, "dup", inputs()); b2 = st.save(c, "dup", inputs()); self.assertNotEqual(b["scenario_id"], b2["scenario_id"])     # two new saves are two scenarios, as before


class _FixedNow(datetime.datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime.datetime(2026, 12, 10, 7, 7, 4, tzinfo=tz)


class QuarantineNames(Base):
    """R0338-IR-06: two interrupted appends at the same offset within one second both keep their bytes."""

    def test_jsonl_tail_seal(self):
        j = self.t / "j.jsonl"; j.write_bytes(b'{"a":1}\n{"partial-ONE')
        with mock.patch("datetime.datetime", _FixedNow):
            JT.seal(j); j.write_bytes(j.read_bytes() + b'{"partial-TWO'); JT.seal(j); j.write_bytes(j.read_bytes() + b'{"partial-TWO'); JT.seal(j)
        q = sorted(p for p in self.t.iterdir() if ".interrupted-" in p.name)
        self.assertEqual(sorted(p.read_bytes() for p in q), [b'{"partial-ONE', b'{"partial-TWO', b'{"partial-TWO'])          # even identical bytes are not merged into one file
        self.assertEqual(j.read_bytes(), b'{"a":1}\n')

    def test_scenario_store_repair_tail(self):
        st = w.ScenarioStore(self.t / "s"); st.save(case("USD units; shares"), "s", inputs()); p = st.path_typed if st.path_typed.exists() else st.path_exact
        with mock.patch("datetime.datetime", _FixedNow):
            for tag in (b"ONE", b"TWO"):
                p.write_bytes(p.read_bytes() + b'{"prev": "x", "scen' + tag)
                with st._locked():
                    st._repair_tail(p)
        q = sorted(x.read_bytes() for x in st.root.iterdir() if ".interrupted-" in x.name)
        self.assertEqual(q, [b'{"prev": "x", "scenONE', b'{"prev": "x", "scenTWO'])

    def test_research_store(self):
        d = self.desk(); st = R.ResearchStore(d.root); st.save("NOTE", {"text": "a"}, name="a")
        with mock.patch.object(R, "now_ts", return_value="2026-12-10T07:07:04Z"):
            for tag in (b"ONE", b"TWO"):                                     # the same save again: the tail is moved aside, nothing is appended (same offset twice)
                tear(st.path); st.path.write_bytes(st.path.read_bytes() + tag); st.save("NOTE", {"text": "a"}, name="a")
        q = sorted(x.read_bytes() for x in st.root.glob("research.jsonl.interrupted-*")); self.assertEqual(q, [TORN + b"ONE", TORN + b"TWO"]); self.assertEqual(len(st.records()), 1)


class TornTails(Base):
    """R0338-IR-08: each append-only journal reads past a torn last line and its writer moves it aside before appending."""

    def check(self, path, read, write=None, n_before=1):
        tear(path); self.assertEqual(len(read()), n_before)
        if write is not None:
            write(); self.assertEqual(len(read()), n_before + 1); self.assertIsNone(JT.torn_tail(path))
            self.assertEqual([q.read_bytes() for q in path.parent.glob(path.name + ".interrupted-*")], [TORN])

    def test_change_cards(self):
        st = C.ChangeStore(self.t / "changes"); st.save({"card_key": "k1"})
        self.check(st.path, st.records, lambda: st.save({"card_key": "k2"})); self.assertEqual([r["card_id"] for r in st.records()], ["CH-1", "CH-2"])

    def test_review_drafts(self):
        d = self.desk(); ts = T.ThesisStore(d.root / "theses"); s = copy.deepcopy(ts.get("ZZNR-T1")["spec"]); s.pop("spec_digest"); s["unknowns"] = [{"id": "U-x", "candidates": []}, {"id": "U-y", "candidates": []}]
        ts.save(s, thesis_id="ZZNR-TD"); st = RW.DraftStore(d.root / "review"); st.act(d.root, item_id="ZZNR-TD:U-x", action="DEFER", reading=None, actor_label="FICTIONAL")
        self.check(st.path, st.records, lambda: st.act(d.root, item_id="ZZNR-TD:U-y", action="DEFER", reading=None, actor_label="FICTIONAL"))

    def test_review_scenarios(self):
        st = RW.ScenarioStore(self.t / "review")
        mk = lambda i: {"schema": RW.SCENARIO_SCHEMA, "scenario_id": "SC-NEW", "revision": 1, "record_digest": str(i), "created_at": f"2026-12-10T00:00:0{i}Z"}
        st._write(mk(1)); self.check(st.path, st.records, lambda: st._write(mk(2))); self.assertEqual([r["scenario_id"] for r in st.records()], ["SC-1", "SC-2"])

    def test_notebooks(self):
        cat = N.fixture_catalog(); st = N.NotebookStore(self.t / "nb")
        nb = lambda wa: {"schema": N.SCHEMA, "funds": [{"ticker": "FA", "weight": wa}, {"ticker": "FB", "weight": str(100 - int(wa))}], "declared_total": "100", "bindings": {}}
        st.save(nb("60"), cat); self.check(st.path, st.records, lambda: st.save(nb("70"), cat))

    def test_watch_events_and_imports(self):
        ev = WA.Events(self.t / "changes"); ev.append({"event_key": "e1"}); self.check(ev.path, ev.records, lambda: ev.append({"event_key": "e2"}))
        log = self.t / "changes" / "watch_imports.jsonl"; log.write_text(json.dumps({"counts": {}}) + "\n"); tear(log)
        self.assertEqual(len(JT.records(log)), 1)

    def test_workbook_approval_journals(self):
        st = XL.ApprovalStore(self.t / "appr")
        for n in ("approvals.jsonl", "applications.jsonl", "attempts.jsonl"):
            with st.lock():
                st._append(n, {"approval_id": "A1"})
            rd = lambda n=n: st._read(n)
            def wr(n=n):
                with st.lock():
                    st._append(n, {"approval_id": "A2"})
            self.check(st.root / n, rd, wr)

    def test_protection_receipts(self):
        rc = lambda i: {"schema": RC.SCHEMA, "observed_at": "2026-12-10T00:00:00Z", "build": {"record_sha256": "a" * 64}, "checked_by": "worker", "checks": [{"check": f"c{i}", "pass": True}]}
        RC.record(self.t, rc(1)); p = self.t / RC.FILE
        self.check(p, lambda: RC.parse(p.read_bytes())[1], lambda: RC.record(self.t, rc(2))); self.assertEqual(RC.parse(p.read_bytes())[0], "OK")


class PackageRecoveryIncomplete(Base):
    """R0338-IR-09: the replay of a package's recovery combinations carries 'incomplete' and the levers not combined."""

    def parts(self, n):
        d = self.desk(); st = TV.store_for(d); rec = st.get("ZZNR-T1"); spec = copy.deepcopy(rec["spec"]); case_ = st.case(spec["case"]["digest"])
        spec["threshold"] = "100000"; spec.pop("spec_digest"); spec["spec_digest"] = T.spec_digest(spec)
        a = T.engine_assumptions(spec); yr = sorted(a["operating_cash"])[0]
        levers = [{"id": f"L{i}", "kind": "ADDITIONAL_OPERATING_CASH", "label": {"en": f"+{i}", "fr": f"+{i}"}, "binding": {"origin": "ASSUMPTION", "note": "FICTIONAL"},
                   "changes": [{"op": "add", "paths": [f"operating_cash.{yr}"], "value": "1"}]} for i in range(1, n + 1)]
        recov = S.recovery_sets(spec, case_, a, levers)
        return {"research.json": {"scenarios": [], "recovery": recov}, "stress.json": {"witness": {"assumptions": a}, "request": {"levers": levers}}}, spec, case_

    def test_more_levers_than_the_limit(self):
        parts, spec, case_ = self.parts(S.MAX_COMBO_LEVERS + 1); rv = PK._verify_research(parts, spec, case_)["recovery"]
        self.assertEqual(rv["status"], "REPRODUCED"); self.assertIs(rv["complete"], False); self.assertEqual([x["id"] for x in rv["not_evaluated"]], [f"L{S.MAX_COMBO_LEVERS + 1}"])
        self.assertTrue(rv["statement"]["en"].startswith("Incomplete")); self.assertTrue(rv["statement"]["fr"].startswith("Incomplet"))
        self.assertIn("au plus 6 leviers", rv["not_evaluated"][0]["reason"]["fr"])

    def test_within_the_limit_and_an_older_package_without_the_fields(self):
        parts, spec, case_ = self.parts(2); rv = PK._verify_research(parts, spec, case_)["recovery"]
        self.assertEqual((rv["status"], rv["complete"], rv["not_evaluated"]), ("REPRODUCED", True, [])); self.assertNotIn("statement", rv)
        old = copy.deepcopy(parts); [old["research.json"]["recovery"].pop(k) for k in ("complete", "not_evaluated")]               # a package written before R03-38
        self.assertEqual(PK._verify_research(old, spec, case_)["recovery"]["status"], "REPRODUCED")


if __name__ == "__main__":
    unittest.main()
