"""R03-40 worker wa -- regression tests for the second internal review (44eafc52..a6217f1a): FX-01, FX-02, FX-03, FX-06, FX-07 and questions
(a)/(b). FICTIONAL practice data in temp dirs only (worker check, not Codex, not independent). Expected outcomes:
run/v10/evidence_r0340_20261211T011000Z/wa/EXPECTED_FX.json (written before these tests). Each test fails on d366e3bd."""
import copy
import hashlib
import json
import pathlib
import re
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v10_r0340_wa_restart import RJ, Base  # noqa: E402
from v9.delta import changes as CH, history_presence as HP, history_restart as HR, practice as PR, research as R, review_ws as RW, rproject as P, thesis_view as TV  # noqa: E402
from v9.delta.contracts import DeltaRefusal  # noqa: E402

PUT_BACK_CLAIMS = ("was put back", "a été remis en place", "is in the file again", "figurent de nouveau")


class FX(Base):
    def restart(self, label=RJ, scenarios=None):
        a = HR.assess(self.d.root, label, scenarios); self.assertEqual(a["state"], "LOST")
        return HR.restart(self.d.root, label, typed=label, digest=a["history"]["evidence_digest"], scenarios=scenarios)

    def no_claim(self):
        for lang in ("en", "fr"):
            h = HR.notice_html(self.d.root, lang)
            for c in PUT_BACK_CLAIMS:
                self.assertNotIn(c, h.replace("unless the original file is put back", "").replace("sauf si le fichier d’origine est remis en place", ""))

    def test_x01_second_loss_preview(self):
        rs = R.ResearchStore(self.d.root); P.create(self.d, name="p", question="q"); first = rs.path.read_bytes(); P.create(self.d, name="p2", question="q2")
        with open(rs.path, "ab") as f:
            f.write(b'{"partial')
        P.create(self.d, name="p3", question="q3"); rs.path.write_bytes(first); self.restart()
        P.create(self.d, name="after", question="q"); rs.path.unlink(); self.server()
        for lang, word in (("en", "the restart acknowledgement review/research.jsonl.history-restart-1.json records"), ("fr", "l’accusé de reprise review/research.jsonl.history-restart-1.json indique")):
            s, h = self.go(f"/history/restart?file=review%2Fresearch.jsonl&lang={lang}"); self.assertEqual(s, 200, h[:300])
            self.assertIn('data-restart-preview="LOST"', h); self.assertIn(word, h); self.assertIn('name="digest"', h)
        dg = re.search(r'name="digest" value="([0-9a-f]{64})"', h).group(1)
        s, h = self.go("/history/restart/confirm?lang=fr", {"file": RJ, "typed": RJ, "digest": dg, "lang": "fr"}); self.assertEqual(s, 200, h[:300])
        self.assertTrue((self.d.root / "review/research.jsonl.history-restart-2.json").exists()); self.assertEqual(R.ResearchStore(self.d.root).records(), [])

    def test_x02_revision_resave_keeps_restart(self):
        rs = R.ResearchStore(self.d.root); r1 = P.create(self.d, name="p", question="q"); first = rs.path.read_bytes()
        r2 = P.revise(self.d, r1, dict(r1["body"], notes="fictional rev 2")); P.revise(self.d, r2, dict(r2["body"], notes="fictional rev 3"))
        (self.d.root / "review/content_decisions.jsonl").write_text("".join(json.dumps({"item": r1["id"], "revision": n, "fictional": True}) + "\n" for n in (2, 3)))
        rs.path.write_bytes(first); self.restart()
        cur = P.get(self.d, r1["id"]); P.revise(self.d, cur, dict(cur["body"], notes="re-entered after the loss"))
        R.ResearchStore(self.d.root).records(); self.assertEqual(HR.assess(self.d.root, RJ)["state"], "RESTARTED")
        self.assertIn('data-restart-state="RECORDED"', HR.notice_html(self.d.root, "fr")); self.no_claim()

    def test_x03_thesis_resave_keeps_restart(self):
        st = TV.store_for(self.d); v1 = st.get("ZZNR-T1"); c2 = copy.deepcopy(st.case(v1["spec"]["case"]["digest"])); c2["version"] = 2
        CH.intake(self.d.root, "ZZNR-T1", c2, note="fictional"); st.path.unlink(); TJ = "theses/theses.jsonl"; self.restart(TJ)
        TV.store_for(self.d).save(v1["spec"], thesis_id="ZZNR-T1", note="re-entered by hand after the loss")
        self.assertEqual(len(TV.store_for(self.d).records()), 1); self.assertEqual(HR.assess(self.d.root, TJ)["state"], "RESTARTED")
        self.assertIn('data-restart-state="RECORDED"', HR.notice_html(self.d.root, "en")); self.no_claim()

    def test_x04_import_old_time_keeps_restart(self):
        LBL = "review/scenarios.jsonl"; S = RW.ScenarioStore(self.d.root / "review")

        def rec(i, created):
            return {"schema": RW.SCENARIO_SCHEMA, "scenario_id": "SC-NEW", "revision": 1, "parent_revision": None, "name": f"fictional {i}", "record_digest": f"fict-{i}", "created_at": created, "fictional": True}
        S._write(rec(1, "2026-12-01T00:00:00Z")); first = S.path.read_bytes(); r2 = rec(2, "2026-12-01T00:00:01Z"); r2["note"] = "fictional padding " * 200; S._write(r2)
        with open(S.path, "ab") as f:
            f.write(b'{"partial')
        S._write(rec(3, "2026-12-01T00:00:02Z")); S.path.write_bytes(first); self.restart(LBL)
        old = rec(9, "2026-11-15T10:00:00Z"); old["name"] = "imported draft from a package made last month"; S._write(old)
        S.records(); self.assertIn(HR.assess(self.d.root, LBL)["state"], ("RESTARTED", "SUPERSEDED")); self.no_claim()
        self.assertFalse(hasattr(HP, "put_back")); self.assertFalse(hasattr(HP, "TS_FIELDS"))

    def test_x05_original_put_back(self):
        rs, orig = self.lose_research(); self.restart(); P.create(self.d, name="new", question="q"); rs.path.write_bytes(orig)
        self.assertEqual([r["name"] for r in R.ResearchStore(self.d.root).records("PROJECT")], ["p", "p2"])
        self.assertEqual(HR.assess(self.d.root, RJ)["state"], "SUPERSEDED")
        self.assertIn("is no longer seen", HR.notice_html(self.d.root, "en")); self.assertIn("n’est plus visible", HR.notice_html(self.d.root, "fr"))

    def test_x06_concurrent_confirmations(self):
        self.lose_research(); dg = HR.assess(self.d.root, RJ)["history"]["evidence_digest"]; orig = HP.acks; res = {}

        def slow(*a, **k):
            out = orig(*a, **k)
            if threading.current_thread().name == "B" and not getattr(slow, "done", False):
                slow.done = True; time.sleep(1.5)
            return out

        def run(name):
            try:
                res[name] = ("OK", HR.restart(self.d.root, RJ, typed=RJ, digest=dg)["file"])
            except DeltaRefusal as e:
                res[name] = (e.code, str(e))
        HP.acks = slow
        try:
            tb = threading.Thread(target=run, args=("B",), name="B", daemon=True); ta = threading.Thread(target=run, args=("A",), name="A", daemon=True)
            tb.start(); time.sleep(0.2); ta.start(); ta.join(60); tb.join(60)
        finally:
            HP.acks = orig
        self.assertEqual(sorted(p.name for p in (self.d.root / "review").iterdir() if ".history-restart-" in p.name), ["research.jsonl.history-restart-1.json"])
        self.assertEqual(sorted(v[0] for v in res.values()), ["HISTORY_RESTART_ALREADY", "OK"], res)

    def test_x08_ack_without_lines_fails_safe(self):
        rs = R.ResearchStore(self.d.root); P.create(self.d, name="p", question="q"); first = rs.path.read_bytes(); P.create(self.d, name="p2", question="q2")
        with open(rs.path, "ab") as f:
            f.write(b'{"partial')
        P.create(self.d, name="p3", question="q3"); rs.path.write_bytes(first)
        h = HR.assess(self.d.root, RJ)["history"]
        old = {"schema": "yuclaw.history-restart/1", "journal": RJ, "state_at_restart": h["state"], "evidence": h["evidence_keys"], "evidence_digest": h["evidence_digest"],
               "present_at_restart": {"exists": True, "bytes": len(first), "sha256": hashlib.sha256(first).hexdigest()}, "restarted_at": "2026-12-11T02:00:00Z", "earlier_records": "UNAVAILABLE"}
        (self.d.root / "review/research.jsonl.history-restart-1.json").write_text(json.dumps(old))
        self.refused("HISTORY_INCOMPLETE", R.ResearchStore(self.d.root).records)
        a = HP.acks(self.d.root / RJ); self.assertEqual([(x["state"], x.get("reason")) for x in a], [("UNREADABLE", "PRESENT_AT_RESTART_INCOMPLETE")])
        self.assertIn('data-restart-state="UNREADABLE"', HR.notice_html(self.d.root, "en")); self.assertNotIn("SUPERSEDED", HR.notice_html(self.d.root, "en"))

    def test_x09_no_stale_state(self):
        self.assertFalse(hasattr(HP, "_have"))
        st = TV.store_for(self.d); v1 = st.get("ZZNR-T1"); c2 = copy.deepcopy(st.case(v1["spec"]["case"]["digest"])); c2["version"] = 2
        CH.intake(self.d.root, "ZZNR-T1", c2, note="fictional"); st.path.unlink(); TJ = "theses/theses.jsonl"; self.restart(TJ)
        TV.store_for(self.d).save(v1["spec"], thesis_id="ZZNR-T1", note="fictional")
        self.assertEqual([a["state"] for a in HP.acks(self.d.root / TJ)], ["RECORDED"]); self.assertEqual(HR.assess(self.d.root, TJ)["state"], "RESTARTED")


class OwnerRoutes(unittest.TestCase):
    def test_x07_owner_routes_echain(self):
        import urllib.error
        import urllib.parse
        import urllib.request
        from v9.delta import fixtures
        from v9.delta.store import DeltaStore
        from v9.delta.web import DeltaServer
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); ws = pathlib.Path(t.name) / "ws"; PR.init(ws); led = ws / "research/ledger"
        DeltaStore(led).put("Source", fixtures._source("src:fx", "fictional source", "text"), op_id="wa:fx:0001")
        raw = (led / "delta.jsonl").read_bytes(); (led / "delta.jsonl").write_bytes(b"[1]\n" + raw)
        srv = DeltaServer(led, ws / "out", port=0, desk_dir=ws / "desk"); threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close); self.addCleanup(srv.shutdown)

        def go(path, data):
            req = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}{path}", data=urllib.parse.urlencode(dict(data, csrf=srv.csrf)).encode(), method="POST")
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    return r.status, r.read().decode()
            except urllib.error.HTTPError as e:
                return e.code, e.read().decode()
        for path, form in (("/review/decide?lang=en", {"proposal_id": "p1"}), ("/review/fact?lang=fr", {"fact_id": "f1"})):
            s, h = go(path, form); self.assertEqual(s, 503, (path, h[:300])); self.assertIn('data-refusal="E_CHAIN"', h); self.assertIn('data-next-action="E_CHAIN"', h); self.assertIn("data-saved", h)
        s, h = go("/owner/confirm?lang=en", {"op": "x"}); self.assertEqual(s, 403); self.assertIn("OWNER_CONFIRMATION_REQUIRED", h)


if __name__ == "__main__":
    unittest.main()
