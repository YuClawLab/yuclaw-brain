"""R03-52 xr (ENG-R0352-08 follow-up, lead usability defect): when review/research.head.json or review/research.identity.json of a
research-record/2 history is removed, the history was refused with NO restart offered, so one lost small file locked the customer out
unless a backup existed. Now the loss is evidence of the existing owner restart flow (typed code HISTORY_MARKER_MISSING, restart link,
preview + typed confirmation, nothing written before it). The head is NEVER rebuilt from the journal (a cut-back journal plus a deleted
head must not read as complete): after the confirmed restart the existing journal bytes stay unchanged and unread, and new records are
saved after them as a new history. Expected values are written from the order text. All data FICTIONAL (temporary folders only)."""
import hashlib
import json
import pathlib
import shutil
import tempfile
import unittest

from v9.delta import contracts as C, desk as K, history_restart as HR, research as R
from v9.delta.contracts import DeltaRefusal

RJ = "review/research.jsonl"
BODY = lambda n: {"text": f"fictional note {n}", "about": "ZZFIX (fictional)"}                     # noqa: E731


class _Base(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0352xr_mk_")); self.a = self.tmp / "deskA"; self.a.mkdir()
        st = R.ResearchStore(self.a)
        for i in range(3):
            st.save("NOTE", BODY(i))
        self.rv = self.a / "review"; self.j = self.rv / "research.jsonl"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def files(self):
        return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(self.rv.iterdir()) if p.is_file() and p.name != ".research.lock"}

    def refused(self):
        with self.assertRaises(DeltaRefusal) as cm:
            R.ResearchStore(self.a).records()
        return cm.exception

    def restart(self):
        a = HR.assess(self.a, RJ); self.assertEqual(a["state"], "LOST")
        self.assertIsNone(HR.dry_run(self.a, RJ, a))                                                   # the store would read after it
        return HR.restart(self.a, RJ, typed=RJ, digest=a["history"]["evidence_digest"])


class Refusal(_Base):
    def test_head_removed_is_restartable_and_nothing_is_written(self):
        (self.rv / "research.head.json").unlink(); before = self.files()
        e = self.refused(); self.assertEqual(e.code, "HISTORY_MARKER_MISSING")
        self.assertEqual(e.history["journal"], RJ); self.assertEqual([x["kind"] for x in e.history["evidence"]], ["MARKER"])
        with self.assertRaises(DeltaRefusal):
            R.ResearchStore(self.a).save("NOTE", BODY(9))
        self.assertEqual(self.files(), before)                                                         # never rebuilt, nothing written
        self.assertEqual(C.READ_FAILURES.get("HISTORY_MARKER_MISSING"), 503)

    def test_identity_removed_is_restartable(self):
        (self.rv / "research.identity.json").unlink()
        e = self.refused(); self.assertEqual((e.code, [x["kind"] for x in e.history["evidence"]]), ("HISTORY_MARKER_MISSING", ["MARKER"]))

    def test_page_says_what_was_lost_journal_kept_and_two_ways_en_fr(self):
        (self.rv / "research.head.json").unlink(); e = self.refused()
        en, fr = K.refusal_html(e, "en"), K.refusal_html(e, "fr")
        for h in (en, fr):
            self.assertIn('data-refusal="HISTORY_MARKER_MISSING"', h); self.assertIn('data-restart-link="1"', h)
        for s in ("research.head.json", "was not changed", "backup", "start a new history"):
            self.assertIn(s, en)
        for s in ("research.head.json", "n’a pas été modifié", "sauvegarde", "nouvel historique"):
            self.assertIn(s, fr)
        self.assertNotIn(" :", fr.replace(" :", "")); self.assertNotIn("'", fr.replace("&#x27;", "’").replace("&#39;", "’"))


class Restart(_Base):
    def test_confirmed_restart_keeps_the_journal_unread_and_starts_a_new_history(self):
        old = self.j.read_bytes(); (self.rv / "research.head.json").unlink()
        self.restart()
        self.assertEqual(R.ResearchStore(self.a).records(), [])                                        # earlier records unavailable, not rebuilt
        self.assertEqual(self.j.read_bytes(), old)                                                     # the journal is kept untouched
        r = R.ResearchStore(self.a).save("NOTE", BODY(7))
        self.assertEqual((r["id"], r["chain"]["seq"]), ("NT-4", 1))                                    # ids of the kept records are never reused
        self.assertTrue(self.j.read_bytes().startswith(old))
        self.assertEqual([x["id"] for x in R.ResearchStore(self.a).records()], ["NT-4"])
        self.assertEqual(json.loads((self.rv / "research.head.json").read_text())["base"], len(old))

    def test_identity_restart_gets_a_new_identity(self):
        wid = json.loads((self.rv / "research.identity.json").read_text())["workspace"]; (self.rv / "research.identity.json").unlink()
        self.restart(); R.ResearchStore(self.a).save("NOTE", BODY(7))
        self.assertNotEqual(json.loads((self.rv / "research.identity.json").read_text())["workspace"], wid)
        self.assertEqual([x["id"] for x in R.ResearchStore(self.a).records()], ["NT-4"])

    def test_cut_back_plus_head_removed_never_reads_as_complete(self):
        ls = self.j.read_bytes().split(b"\n"); self.j.write_bytes(b"\n".join(ls[:2]) + b"\n"); (self.rv / "research.head.json").unlink()
        self.assertEqual(self.refused().code, "HISTORY_MARKER_MISSING")
        self.restart(); self.assertEqual(R.ResearchStore(self.a).records(), [])                        # the two surviving lines are not read

    def test_restart_bytes_bound_then_tampered_prefix_is_refused(self):
        (self.rv / "research.head.json").unlink(); self.restart(); R.ResearchStore(self.a).save("NOTE", BODY(7))
        b = self.j.read_bytes(); self.j.write_bytes(b.replace(b'"fictional note 0"', b'"fictional note X"', 1))
        with self.assertRaises(DeltaRefusal):
            R.ResearchStore(self.a).records()


class ServedProjectPage(unittest.TestCase):
    """The project pages answered a history refusal without the restart link (refusal_html had it, the project routes did not)."""
    def test_project_page_offers_the_restart_en_fr(self):
        import threading
        import urllib.error
        import urllib.request
        from v9.delta import practice as PR, rproject as P
        from v9.delta.web import DeltaServer
        t = pathlib.Path(tempfile.mkdtemp(prefix="r0352xr_srv_")); self.addCleanup(shutil.rmtree, t, True)
        o = PR.init(t / "w"); d = K.Desk(o["desk"]); pid = P.create(d, name="x (fictional)", question="q")["id"]
        (d.root / "review" / "research.head.json").unlink()
        srv = DeltaServer(o["workspace"], o["out"], port=0, desk_dir=o["desk"]); threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close); self.addCleanup(srv.shutdown)
        op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        for lang in ("en", "fr"):
            with self.assertRaises(urllib.error.HTTPError) as cm:
                op.open(f"http://127.0.0.1:{srv.server_address[1]}/project/events?pid={pid}&lang={lang}", timeout=60)
            h = cm.exception.read().decode("utf-8")
            self.assertEqual(cm.exception.code, 503); self.assertIn('data-refusal="HISTORY_MARKER_MISSING"', h); self.assertIn('data-restart-link="1"', h)


if __name__ == "__main__":
    unittest.main()
