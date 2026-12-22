"""R03-40 worker wa — order item 2 (R0340-HIST-01, R0339-LIM-01): a deleted history that surviving records show existed is not an empty
history, and the next save does not silently start a replacement. FICTIONAL practice data in temp dirs only (worker check, not Codex).

Before (3d5ea69a): every case below that expects HISTORY_MISSING / HISTORY_INCOMPLETE read as an empty (or shorter) history and the next save
created a new file. Expected outcomes: run/v10/evidence_r0340_20261211T011000Z/wa/EXPECTED_HISTORY.json (written before the first run)."""
import copy
import hashlib
import json
import os
import pathlib
import re
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v10_r0336_units import case, inputs  # noqa: E402
from v9.delta import changes as CH, content_review as CR, desk as K, notebook as N, owner_auth as OA, practice as PR, research as R  # noqa: E402
from v9.delta import rproject as P, thesis as T, thesis_view as TV, workspace as w  # noqa: E402
from v9.delta.contracts import DeltaRefusal  # noqa: E402

ROOT = os.geteuid() == 0


def sha(p) -> str:
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def tree(root) -> dict:
    out = {}
    for p in sorted(pathlib.Path(root).rglob("*")):
        if p.is_file() and not p.is_symlink() and not p.name.startswith("."):
            try:
                out[str(p.relative_to(root))] = sha(p)
            except PermissionError:
                out[str(p.relative_to(root))] = "<unreadable>"
    return out


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.t = pathlib.Path(t.name)

    def tearDown(self):
        for p in self.t.rglob("*"):
            try:
                os.chmod(p, 0o755 if p.is_dir() else 0o644)
            except OSError:
                pass

    def desk(self):
        return K.Desk(PR.init(self.t / "ws")["desk"])

    def refused(self, code, fn, *a, **k):
        with self.assertRaises(DeltaRefusal) as cm:
            fn(*a, **k)
        self.assertEqual(cm.exception.code, code, str(cm.exception)); self.assertNotIn(str(self.t), str(cm.exception))
        return cm.exception

    def thesis_with_card(self):
        """A practice desk whose thesis ZZNR-T1 has v2 from a case intake, so changes/cards.jsonl cites both versions (the real producer)."""
        d = self.desk(); st = TV.store_for(d); rec = st.get("ZZNR-T1"); c2 = copy.deepcopy(st.case(rec["spec"]["case"]["digest"])); c2["version"] = 2
        self.assertEqual(CH.intake(d.root, "ZZNR-T1", c2, note="fictional R03-40 wa")["status"], "NEW_DRAFT")
        return d, st


class FirstUse(Base):
    """H01–H04: no evidence of an earlier history: exactly as before."""

    def test_first_use_of_each_store(self):
        root = self.t / "fresh"; st = T.ThesisStore(root / "theses"); self.assertEqual(st.records(), [])
        rs = R.ResearchStore(root); self.assertEqual(rs.records(), []); self.assertEqual(rs.save("NOTE", {"text": "first"}, name="n")["id"], "NT-1")
        sc = w.ScenarioStore(root / "scenarios"); self.assertEqual(sc.records(), []); self.assertEqual(sc.save(case("USD units; shares"), "s", inputs())["version"], 1)
        nb = N.NotebookStore(root / "notebooks"); self.assertEqual(nb.records(), [])

    def test_first_use_thesis_save_on_a_practice_desk(self):
        d = self.desk(); self.assertEqual(TV.store_for(d).ids(), ["ZZNR-T1", "ZZCP-T1"])        # PR.init's own saves are first use

    def test_intact_desk_reads_unchanged(self):
        """H17."""
        d, st = self.thesis_with_card(); self.assertEqual([r["version"] for r in st.records() if r["thesis_id"] == "ZZNR-T1"], [1, 2])
        self.assertEqual(len(R.ResearchStore(d.root).records()), len(R.ResearchStore(d.root).records()))


class Missing(Base):
    def test_thesis_journal_deleted_while_a_change_card_cites_it(self):
        """H05."""
        d, st = self.thesis_with_card(); cards = d.root / "changes/cards.jsonl"; ev = sha(cards); st.path.unlink()
        e = self.refused("HISTORY_MISSING", TV.store_for(d).records); self.assertIn("theses/theses.jsonl is missing", str(e)); self.assertIn("changes/cards.jsonl", str(e))
        self.refused("HISTORY_MISSING", TV.store_for(d).ids)
        self.refused("HISTORY_MISSING", TV.store_for(d).save, {"template": "x"}, thesis_id="ZZNR-T9")
        self.assertFalse(st.path.exists(), "no replacement journal was created"); self.assertEqual(sha(cards), ev)
        self.assertEqual(K.refusal_status(e), 404)

    def test_research_journal_deleted_with_an_interrupted_copy_beside_it(self):
        """H06."""
        d = self.desk(); rs = R.ResearchStore(d.root); rs.save("NOTE", {"text": "one"}, name="n1")
        with open(rs.path, "ab") as f:
            f.write('{"schema": "yuclaw.research-record/1", "body": "é'.encode()[:-1])                    # killed inside a multibyte character
        rs.save("NOTE", {"text": "two"}, name="n2")
        q = [x for x in rs.root.iterdir() if ".interrupted-" in x.name]; self.assertEqual(len(q), 1); qb = q[0].read_bytes()
        before = tree(d.root); rs.path.unlink(); before.pop("review/research.jsonl")
        e = self.refused("HISTORY_MISSING", R.ResearchStore(d.root).records); self.assertIn(".interrupted-", str(e))
        self.refused("HISTORY_MISSING", R.ResearchStore(d.root).save, "NOTE", {"text": "three"}, name="n3")
        self.refused("HISTORY_MISSING", P.current, d)
        self.assertFalse(rs.path.exists()); self.assertEqual(q[0].read_bytes(), qb); self.assertEqual(tree(d.root), before)

    def test_research_journal_deleted_while_a_content_decision_cites_it(self):
        """H07."""
        d = self.desk(); pj = P.create(d, name="Content review (fictional)", question="q")["id"]
        item = {"key": "T0X", "content_kind": "BRIEF", "entity": "ZZNR", "title": {"en": "t", "fr": "t"}, "fictional": True, "texts": {"en": {"current": "a", "proposed": "b"}, "fr": {"current": "a", "proposed": "b"}},
                "sources": [], "scope": {"en": "s", "fr": "s"}, "assumptions": [], "unresolved": []}
        r0 = CR.save(d, item, project=pj); p = CR.payload(d, r0["id"], r0["revision"], "ACCEPT", ""); op = OA.ACTIONS.preview(d.root, CR.OPERATION, p)["op_id"]
        CR.record(d, p, OA.ACTIONS.confirm(d.root, op, CR.payload(d, r0["id"], r0["revision"], "ACCEPT", "")))
        dec = CR._journal(d); ev = sha(dec); (d.root / "review/research.jsonl").unlink()
        e = self.refused("HISTORY_MISSING", R.ResearchStore(d.root).records); self.assertIn("review/content_decisions.jsonl", str(e))
        self.refused("HISTORY_MISSING", P.create, d, name="new", question="q")
        self.assertFalse((d.root / "review/research.jsonl").exists()); self.assertEqual(sha(dec), ev)

    def test_scenario_journal_of_earlier_versions_deleted(self):
        """H08."""
        c = case("USD units; shares"); st = w.ScenarioStore(self.t / "s"); v1 = st.save(c, "s", inputs(), contract="legacy")
        v2 = st.save(c, "s", inputs(op=2000000), scenario_id=v1["scenario_id"], contract="exact"); self.assertEqual((v2["version"], v2["schema"]), (2, w.SCENARIO_SCHEMA_EXACT))
        ex = sha(st.path_exact); st.path.unlink()
        e = self.refused("HISTORY_INCOMPLETE", w.ScenarioStore(st.root).records); self.assertIn("s/scenarios*.jsonl lacks saved records", str(e))
        self.refused("HISTORY_INCOMPLETE", w.ScenarioStore(st.root).save, c, "t", inputs())
        self.assertFalse(st.path.exists()); self.assertEqual(sha(st.path_exact), ex); self.assertEqual(K.refusal_status(e), 503)

    def test_scenario_journal_deleted_with_an_interrupted_copy(self):
        c = case("USD units; shares"); st = w.ScenarioStore(self.t / "s"); st.save(c, "a", inputs())
        with open(st.path_exact, "ab") as f:
            f.write(b'{"partial')
        st.save(c, "b", inputs()); self.assertTrue([x for x in st.root.iterdir() if ".interrupted-" in x.name]); st.path_exact.unlink()
        self.refused("HISTORY_MISSING", w.ScenarioStore(st.root).records); self.refused("HISTORY_MISSING", w.ScenarioStore(st.root).save, c, "c", inputs())
        self.assertFalse(st.path_exact.exists())

    def test_truncated_below_an_interrupted_offset(self):
        """H15."""
        d = self.desk(); rs = R.ResearchStore(d.root); rs.save("NOTE", {"text": "one"}, name="n1"); rs.save("NOTE", {"text": "two"}, name="n2")
        with open(rs.path, "ab") as f:
            f.write(b'{"partial')
        rs.save("NOTE", {"text": "three"}, name="n3"); b = rs.path.read_bytes(); rs.path.write_bytes(b[:b.index(b"\n") + 1])
        self.refused("HISTORY_INCOMPLETE", R.ResearchStore(d.root).records)


class Failures(Base):
    @unittest.skipIf(ROOT, "running as root: chmod 000 does not deny reading")
    def test_denied_history_is_never_empty(self):
        """H09."""
        d, st = self.thesis_with_card(); b = st.path.read_bytes(); os.chmod(st.path, 0)
        with self.assertRaises(PermissionError):
            TV.store_for(d).records()
        os.chmod(st.path, 0o644); self.assertEqual(st.path.read_bytes(), b)

    @unittest.skipIf(ROOT, "running as root: chmod 000 does not deny reading")
    def test_denied_evidence_is_not_taken_as_no_evidence(self):
        """H10."""
        d, st = self.thesis_with_card(); st.path.unlink(); cards = d.root / "changes/cards.jsonl"; os.chmod(cards, 0)
        with self.assertRaises(PermissionError):
            TV.store_for(d).records()
        with self.assertRaises(PermissionError):
            TV.store_for(d).save({"template": "x"}, thesis_id="ZZNR-T9")
        self.assertFalse(st.path.exists())

    def test_malformed_history_and_partly_malformed_evidence(self):
        """H11, H12."""
        d, st = self.thesis_with_card(); good = st.path.read_bytes(); lines = good.split(b"\n"); lines.insert(1, b'{"thesis_id": not json')
        st.path.write_bytes(b"\n".join(lines)); dmg = st.path.read_bytes()
        self.refused("JOURNAL_DAMAGED", TV.store_for(d).records); self.assertEqual(st.path.read_bytes(), dmg)
        st.path.unlink(); cards = d.root / "changes/cards.jsonl"; cards.write_bytes(b"garbage line\n" + cards.read_bytes())
        self.refused("HISTORY_MISSING", TV.store_for(d).records)

    def test_torn_multibyte_final_write_then_deletion(self):
        """H13: the interrupted copy alone (no other evidence) shows the history existed."""
        st = T.ThesisStore(self.t / "theses"); recs = TV.store_for(self.desk()).records()
        st.root.mkdir(parents=True); st.path.write_bytes((T.canonical(recs[0]) + "\n").encode() + '{"thesis_id": "é'.encode()[:-1])
        self.assertEqual(len(st.records()), 1)                                                       # the torn tail is not a record; no refusal
        from v9.delta import jsonl_tail as JT
        with st._locked():
            JT.seal(st.path)                                                                        # what the next save does first
        q = [x for x in st.root.iterdir() if ".interrupted-" in x.name]; self.assertEqual(len(q), 1); qb = q[0].read_bytes()
        st.path.unlink(); e = self.refused("HISTORY_MISSING", T.ThesisStore(st.root).records); self.assertIn("interrupted-save copy", str(e))
        self.assertEqual(q[0].read_bytes(), qb)

    def test_restart_after_failed_recovery(self):
        """H14: each attempt is read by a NEW store object (a restart); the evidence never changes."""
        d, st = self.thesis_with_card(); full = st.path.read_bytes(); cards = d.root / "changes/cards.jsonl"; ev = sha(cards); st.path.unlink()
        self.refused("HISTORY_MISSING", TV.store_for(d).records)
        st.path.write_bytes(b"")                                                                     # (a) an empty file put back
        self.refused("HISTORY_INCOMPLETE", TV.store_for(d).records); self.refused("HISTORY_INCOMPLETE", TV.store_for(d).save, {"template": "x"}, thesis_id="ZZNR-T9")
        self.assertEqual(st.path.read_bytes(), b"")
        keep = [x for x in full.split(b"\n") if x and not (json.loads(x)["thesis_id"] == "ZZNR-T1" and json.loads(x)["version"] == 2)]
        older = b"".join(x + b"\n" for x in keep); self.assertEqual(len(keep), len([x for x in full.split(b"\n") if x]) - 1)
        st.path.write_bytes(older)                                                                   # (b) an older copy without ZZNR-T1 v2
        self.refused("HISTORY_INCOMPLETE", TV.store_for(d).records)
        st.path.write_bytes(full[:full.index(b"\n") + 1] + b"{damaged\n" + full[full.index(b"\n") + 1:])                     # (c) a damaged copy
        self.refused("JOURNAL_DAMAGED", TV.store_for(d).records)
        st.path.write_bytes(full)                                                                    # (d) the complete copy
        self.assertEqual([(r["thesis_id"], r["version"]) for r in TV.store_for(d).records()], [(r["thesis_id"], r["version"]) for r in (json.loads(x) for x in full.split(b"\n") if x)])
        self.assertEqual(sha(cards), ev)


class Pages(Base):
    """H16: the typed page (W02 contract) in EN and FR."""

    def test_projects_page_and_save_with_research_journal_missing(self):
        from v9.delta.web import DeltaServer
        ws = self.t / "ws"; PR.init(ws); d = K.Desk(ws / "desk"); rs = R.ResearchStore(d.root); P.create(d, name="p", question="q")
        with open(rs.path, "ab") as f:
            f.write(b'{"partial')
        P.create(d, name="p2", question="q2"); rs.path.unlink(); before = tree(ws)
        srv = DeltaServer(ws / "research/ledger", ws / "out", port=0, desk_dir=d.root); threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close); self.addCleanup(srv.shutdown)
        base = f"http://127.0.0.1:{srv.server_address[1]}"

        def go(req):
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    return r.status, r.read().decode()
            except urllib.error.HTTPError as e:
                return e.code, e.read().decode()
        for lang in ("en", "fr"):
            s, h = go(f"{base}/projects?lang={lang}"); self.assertEqual(s, 404, h[:400]); self.assertIn('data-refusal="HISTORY_MISSING"', h)
            self.assertIn('data-next-action="HISTORY_MISSING"', h); self.assertIn(f'<html lang="{lang}"', h); self.assertNotIn(str(self.t), h); self.assertNotIn("Traceback", h)
            if lang == "fr":
                self.assertIn("Remettez le fichier en place", h); self.assertIn("review/research.jsonl est absent", h); sec = h[h.index("data-refusal"):h.index("</main>")]; self.assertNotIn(" ;", sec); self.assertNotIn(" :", sec)
                self.assertNotIn("is missing although", h.split("<details>")[0])
            else:
                self.assertIn("Put the file back from a copy", h)
            body = urllib.parse.urlencode({"lang": lang, "name": "n", "question": "q", "csrf": srv.csrf}).encode()
            s, h = go(urllib.request.Request(f"{base}/projects/create?lang={lang}", data=body, method="POST")); self.assertEqual(s, 404); self.assertIn('data-refusal="HISTORY_MISSING"', h)
        self.assertEqual(tree(ws), before, "nothing was created or changed")


if __name__ == "__main__":
    unittest.main()
