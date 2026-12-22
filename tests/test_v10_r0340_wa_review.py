"""R03-40 worker wa -- regression tests for the internal review of integration 44eafc52 (IR40-01, IR40-04, question 1; IR40-03 as a check of
wd's fix on the merged tree). FICTIONAL practice data in temp dirs only (worker check, not Codex, not independent). Expected outcomes:
run/v10/evidence_r0340_20261211T011000Z/wa/EXPECTED_REVIEW_FIXES.json (written before these tests). Each test fails on 44eafc52."""
import json
import os
import pathlib
import re
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v10_r0340_wa_restart import RJ, Base, tree  # noqa: E402
from v9.delta import desk as K, history_presence as HP, history_restart as HR, practice as PR, research as R, rproject as P  # noqa: E402
from v9.delta.contracts import DeltaRefusal  # noqa: E402

ROOT = os.geteuid() == 0


class _Lost(Base):
    def incomplete(self, wait=True):
        """research.jsonl: p, then p2, an interrupted save, p3 (an interrupted-save copy is made); then an OLDER copy (only p) is put back."""
        rs = R.ResearchStore(self.d.root); P.create(self.d, name="p", question="q"); first = rs.path.read_bytes()
        P.create(self.d, name="p2", question="q2")
        with open(rs.path, "ab") as f:
            f.write(b'{"partial')
        P.create(self.d, name="p3", question="q3"); full = rs.path.read_bytes(); rs.path.write_bytes(first)
        if wait:
            import time
            time.sleep(1.2)                                                            # the restart comes later than the saves (V01) ...
        return rs, full                                                                # ... or within the same second (V02, wait=False)

    def acks(self):
        return sorted(p.name for p in (self.d.root / "review").iterdir() if ".history-restart-" in p.name)

    def restart(self):
        a = HR.assess(self.d.root, RJ); self.assertEqual(a["state"], "LOST"); return HR.restart(self.d.root, RJ, typed=RJ, digest=a["history"]["evidence_digest"])



class Incomplete(_Lost):
    def _takes_effect(self, wait):
        self.incomplete(wait); self.refused("HISTORY_INCOMPLETE", R.ResearchStore(self.d.root).records)
        self.restart(); self.assertEqual(HR.assess(self.d.root, RJ)["state"], "RESTARTED")
        self.assertEqual([r["name"] for r in R.ResearchStore(self.d.root).records("PROJECT")], ["p"])
        P.create(self.d, name="after", question="q"); self.assertEqual([r["name"] for r in R.ResearchStore(self.d.root).records("PROJECT")], ["p", "after"])
        self.assertEqual([a["state"] for a in HP.acks(self.d.root / RJ)], ["RECORDED"])
        dg = "0" * 64
        e = self.refused("HISTORY_RESTART_ALREADY", HR.restart, self.d.root, RJ, typed=RJ, digest=dg); self.assertEqual(K.refusal_status(e), 409)
        self.assertEqual(self.acks(), ["research.jsonl.history-restart-1.json"])

    def test_v01_incomplete_restart_takes_effect(self):
        self._takes_effect(True)

    def test_v02_same_second(self):
        self._takes_effect(False)

    def test_v01_web(self):
        self.incomplete(); self.server()
        s, h = self.go(f"/history/restart?file={RJ.replace('/', '%2F')}&lang=en"); self.assertEqual(s, 200); dg = re.search(r'name="digest" value="([0-9a-f]{64})"', h).group(1)
        s, h = self.go("/history/restart/confirm?lang=en", {"file": RJ, "typed": RJ, "digest": dg, "lang": "en"}); self.assertEqual(s, 200, h[:300]); self.assertIn("data-restart-done", h)
        for lang, word in (("en", "was restarted on"), ("fr", "a été repris le")):
            s, h = self.go(f"/projects?lang={lang}"); self.assertEqual(s, 200, h[:400]); self.assertIn('data-restart-state="RECORDED"', h); self.assertIn(word, h)
            self.assertNotIn('data-restart-state="SUPERSEDED"', h)
        s, h = self.go("/history/restart/confirm?lang=en", {"file": RJ, "typed": RJ, "digest": dg, "lang": "en"}); self.assertEqual(s, 409); self.assertNotIn("data-restart-done", h)
        self.assertEqual(self.acks(), ["research.jsonl.history-restart-1.json"])

    def test_v03_never_reports_success_that_did_not_happen(self):
        """V03 as superseded by the lead's RS order (third review): a restart that could not take effect is refused BEFORE anything is written
        (dry run of the store's own read), HISTORY_RESTART_IMPOSSIBLE, instead of written-then-removed (V03's NOT_WRITTEN). Still: no success
        reported, no acknowledgement left, tree unchanged, FR translated."""
        self.incomplete(); before = tree(self.ws)
        with mock.patch.object(HP, "continues", lambda pr, p: False):
            e = self.refused("HISTORY_RESTART_IMPOSSIBLE", self.restart)
        self.assertEqual(K.refusal_status(e), 409); self.assertIn("nothing was written", str(e)); self.assertEqual(self.acks(), []); self.assertEqual(tree(self.ws), before)
        fr = K.refusal_parts(e, "fr")["text"]; self.assertIn("ne peut pas être repris ici", fr); self.assertIn("rien n’a été écrit", fr)

    def test_v04_original_put_back(self):
        rs, full = self.incomplete(); self.restart(); P.create(self.d, name="after", question="q")
        rs.path.write_bytes(full)
        self.assertEqual([r["name"] for r in R.ResearchStore(self.d.root).records("PROJECT")], ["p", "p2", "p3"])
        self.assertEqual(HR.assess(self.d.root, RJ)["state"], "SUPERSEDED"); self.assertIn('data-restart-state="SUPERSEDED"', HR.notice_html(self.d.root, "en"))


class SecondLoss(_Lost):
    def test_v05_second_loss_after_restart_with_records(self):
        rs, _ = self.incomplete(); self.restart(); P.create(self.d, name="after", question="q"); rs.path.unlink()
        e = self.refused("HISTORY_MISSING", R.ResearchStore(self.d.root).records)
        kinds = {(x["kind"], x["file"]) for x in e.history["evidence"]}; self.assertIn(("RESTART", "review/research.jsonl.history-restart-1.json"), kinds)
        self.assertEqual([a["state"] for a in HP.acks(self.d.root / RJ)], ["REPLACED"])
        self.assertIn("no longer applies", HR.notice_html(self.d.root, "en")); self.assertIn("ne s’applique plus", HR.notice_html(self.d.root, "fr"))
        self.assertIn('data-restart-state="REPLACED"', HR.notice_html(self.d.root, "fr"))
        why = DeltaRefusal("HISTORY_MISSING", "review/research.jsonl is missing although the restart acknowledgement review/research.jsonl.history-restart-1.json records 1234 bytes of saved "
                           "records it held when it was restarted; it was not read as an empty history and nothing was saved; restore the file from a copy, then try again")
        fr = K.refusal_parts(why, "fr")["text"]; self.assertIn("l’accusé de reprise review/research.jsonl.history-restart-1.json indique 1234 octets", fr)
        self.restart(); self.assertEqual(R.ResearchStore(self.d.root).records(), []); self.assertEqual(HR.assess(self.d.root, RJ)["state"], "RESTARTED")
        self.assertEqual([a["state"] for a in HP.acks(self.d.root / RJ)], ["REPLACED", "RECORDED"])

    def test_v06_documented_limit(self):
        rs, _ = self.lose_research(); self.restart(); P.create(self.d, name="after", question="q"); rs.path.unlink()
        # R03-52 xr: the limit no longer holds for the research history: its head (research-record/2) records what was saved after the
        # restart, so the second loss is refused with HEAD evidence (before, a cached evaluation of the absent file still read it as [])
        self.assertIn("HEAD", [e["kind"] for e in self.refused("HISTORY_MISSING", R.ResearchStore(self.d.root).records).history["evidence"]])

    def test_v07_no_cited_id_reused(self):
        root = self.d.root / "review"; root.mkdir(parents=True, exist_ok=True)
        (root / "content_decisions.jsonl").write_text(json.dumps({"item": "PJ-2", "revision": 1, "fictional": True}) + "\n")
        self.refused("HISTORY_MISSING", R.ResearchStore(self.d.root).records); self.restart()
        self.assertEqual([P.create(self.d, name=n, question="q")["id"] for n in ("a", "b")], ["PJ-3", "PJ-4"])
        self.assertEqual(HR.assess(self.d.root, RJ)["state"], "RESTARTED")


class Ledger(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.ws = pathlib.Path(t.name) / "ws"; PR.init(self.ws); self.led = self.ws / "research/ledger"
        from v9.delta import fixtures
        from v9.delta.store import DeltaStore
        DeltaStore(self.led).put("Source", fixtures._source("src:wa", "fictional source", "text"), op_id="wa:r0340:review:0001")
        self.raw = (self.led / "delta.jsonl").read_bytes()

    def test_v08_non_object_line(self):
        from v9.delta.store import DeltaStore
        from v9.delta.web import DeltaServer
        for bad in (b"[1]", b"1", b'"x"'):
            (self.led / "delta.jsonl").write_bytes(bad + b"\n" + self.raw)
            with self.assertRaises(DeltaRefusal) as cm:
                DeltaStore(self.led, create=False).events()
            self.assertEqual(cm.exception.code, "E_CHAIN"); self.assertIn("is not a whole record", str(cm.exception))
        srv = DeltaServer(self.led, self.ws / "out", port=0, desk_dir=self.ws / "desk"); threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close); self.addCleanup(srv.shutdown)
        for path in ("/review?lang=en", "/review?lang=fr", "/export?lang=en", "/setup?lang=en", "/setup?lang=fr"):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}{path}", timeout=120) as r:
                    s, b = r.status, r.read().decode()
            except urllib.error.HTTPError as e:
                s, b = e.code, e.read().decode()
            self.assertEqual(s, 503, (path, b[:300])); self.assertIn('data-refusal="E_CHAIN"', b); self.assertIn('data-next-action="E_CHAIN"', b); self.assertNotIn("UNEXPECTED", b)

    def test_v09_ledger_source_events_chain(self):
        from test_v10_r0340_wd_publication_evidence import URL, _WS
        from v9.delta import srcindex as SI
        from v9.delta.store import DeltaStore
        ws = _WS(self); sha, b = ws.doc("corr"); led = DeltaStore(ws.root / "research/ledger")
        led.put("Source", {"source_id": "fictional-corr", "title": "corr v1", "issuer": "FICTIONAL", "url": URL, "rights": "FICTIONAL", "fictional": True, "published_at": "2026-11-21T09:00:00Z",
                           "observed_at": "2026-11-22T00:00:00Z", "available_as_of": "2026-11-22T00:00:00Z", "version": 1, "sha256": sha, "bytes": len(b)}, op_id="wa:corr:v1")
        built = SI.build(ws.root, ledger_file=SI.ledger_file_for(ws.d.root)); ip = SI.index_path(ws.d.root); idx = json.loads(ip.read_text())
        idx["documents"][sha] = built["documents"][sha]; ip.write_text(json.dumps(idx, sort_keys=True))
        lf = SI.ledger_file_for(ws.d.root); lines = lf.read_text().splitlines(); ev = json.loads(lines[0]); ev["actor"] = "FORGED-ACTOR"; ev["recorded_at"] = "1999-01-01T00:00:00Z"
        lines[0] = json.dumps(ev, sort_keys=True); lf.write_text("\n".join(lines) + "\n")
        self.assertNotEqual(SI.ledger_source_events(lf)["state"], "PRESENT")
        for lang in ("en", "fr"):
            try:
                _, h = ws.source(sha, lang=lang)
            except DeltaRefusal:
                continue
            self.assertNotIn("FORGED-ACTOR", h); self.assertNotIn("1999-01-01", h)


if __name__ == "__main__":
    unittest.main()
