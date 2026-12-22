"""R03-40 worker wa — explicit, confirmed restart of a lost history (lead order closing the HIST-01 dead end). FICTIONAL practice data in temp dirs
only (worker check, not Codex). Expected outcomes: run/v10/evidence_r0340_20261211T011000Z/wa/EXPECTED_RESTART.json (written before the first run).
Before (3d5ea69a and 6475fe52): no /history/restart route; a store refusing HISTORY_MISSING stayed refused without a backup."""
import copy
import hashlib
import json
import os
import pathlib
import re
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v10_r0336_units import case, inputs  # noqa: E402
from v9.delta import changes as CH, desk as K, history_restart as HR, practice as PR, research as R, rproject as P, thesis_view as TV, workspace as w  # noqa: E402
from v9.delta.contracts import DeltaRefusal  # noqa: E402

ROOT = os.geteuid() == 0
RJ = "review/research.jsonl"


def tree(root) -> dict:
    out = {}
    for p in sorted(pathlib.Path(root).rglob("*")):
        if p.is_file() and not p.is_symlink() and not p.name.startswith("."):
            out[str(p.relative_to(root))] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.t = pathlib.Path(t.name)
        self.ws = self.t / "ws"; PR.init(self.ws); self.d = K.Desk(self.ws / "desk")

    def tearDown(self):
        for p in self.t.rglob("*"):
            try:
                os.chmod(p, 0o755 if p.is_dir() else 0o644)
            except OSError:
                pass

    def lose_research(self):
        """research.jsonl with an interrupted-save copy beside it, then deleted (no backup)."""
        rs = R.ResearchStore(self.d.root); P.create(self.d, name="p", question="q")
        with open(rs.path, "ab") as f:
            f.write(b'{"partial')
        P.create(self.d, name="p2", question="q2"); orig = rs.path.read_bytes(); rs.path.unlink()
        return rs, orig

    def server(self):
        from v9.delta.web import DeltaServer
        srv = DeltaServer(self.ws / "research/ledger", self.ws / "out", port=0, desk_dir=self.d.root); threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close); self.addCleanup(srv.shutdown); self.srv = srv; return srv

    def go(self, path, data=None, csrf=True):
        url = f"http://127.0.0.1:{self.srv.server_address[1]}{path}"
        req = urllib.request.Request(url, data=urllib.parse.urlencode(dict(data, **({"csrf": self.srv.csrf} if csrf else {}))).encode(), method="POST") if data is not None else url
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()

    def refused(self, code, fn, *a, **k):
        with self.assertRaises(DeltaRefusal) as cm:
            fn(*a, **k)
        self.assertEqual(cm.exception.code, code, str(cm.exception)); return cm.exception


class Pages(Base):
    def test_link_preview_confirm_notice_en_fr(self):
        """R01, R02, R03 (web)."""
        self.lose_research(); self.server(); before = tree(self.ws)
        for lang in ("en", "fr"):
            s, h = self.go(f"/projects?lang={lang}"); self.assertEqual(s, 404); self.assertIn('data-restart-link="1"', h)
            m = re.search(r'href="(/history/restart\?[^"]+)"', h); self.assertTrue(m); self.assertIn("file=review%2Fresearch.jsonl", m.group(1)); self.assertIn(f"lang={lang}", m.group(1))
            s, h = self.go(m.group(1).replace("&amp;", "&")); self.assertEqual(s, 200); self.assertIn('data-restart-preview="LOST"', h); self.assertIn(f'<html lang="{lang}"', h)
            self.assertIn(".interrupted-", h); self.assertIn("research.jsonl.history-restart-1.json", h); self.assertNotIn(str(self.t), h)
            self.assertIn("R03-40", h)                                                                              # older builds stated
            if lang == "fr":
                sec = h[h.index("<main"):h.index("</main>")]; self.assertNotIn(" ;", sec); self.assertNotIn(" :", sec); self.assertIn("Reprendre cet historique", h)
        self.assertEqual(tree(self.ws), before, "the preview writes nothing")
        dg = re.search(r'name="digest" value="([0-9a-f]{64})"', h).group(1)
        s, h = self.go("/history/restart/confirm?lang=fr", {"file": RJ, "typed": RJ, "digest": dg, "lang": "fr"}); self.assertEqual(s, 200, h[:300]); self.assertIn("data-restart-done", h)
        after = tree(self.ws); new = set(after) - set(before); self.assertEqual(new, {"desk/review/research.jsonl.history-restart-1.json"})
        self.assertEqual({k: v for k, v in after.items() if k in before}, before, "journal and evidence unchanged")
        ack = json.loads((self.d.root / "review/research.jsonl.history-restart-1.json").read_text())
        self.assertEqual((ack["schema"], ack["journal"], ack["earlier_records"], ack["present_at_restart"]), ("yuclaw.history-restart/1", RJ, "UNAVAILABLE", {"exists": False}))
        for lang, word in (("en", "was restarted on"), ("fr", "a été repris le")):
            s, h = self.go(f"/projects?lang={lang}"); self.assertEqual(s, 200); self.assertIn('data-history-restart="1"', h); self.assertIn(word, h)
            s, h = self.go(f"/desk?lang={lang}"); self.assertIn('data-history-restart="1"', h)
        s, h = self.go("/projects/create?lang=en", {"lang": "en", "name": "after restart", "question": "q"}); self.assertIn(s, (200, 303))
        self.assertEqual([r["name"] for r in R.ResearchStore(self.d.root).records("PROJECT")], ["after restart"])

    def test_csrf_and_typed_name(self):
        """R07."""
        self.lose_research(); self.server(); dg = HR.assess(self.d.root, RJ)["history"]["evidence_digest"]; before = tree(self.ws)
        s, _ = self.go("/history/restart/confirm?lang=en", {"file": RJ, "typed": RJ, "digest": dg, "csrf": "wrong"}, csrf=False); self.assertEqual(s, 403)
        for lang in ("en", "fr"):
            s, h = self.go(f"/history/restart/confirm?lang={lang}", {"file": RJ, "typed": "research.jsonl", "digest": dg, "lang": lang}); self.assertEqual(s, 400)
            self.assertIn('data-refusal="HISTORY_RESTART_NAME"', h)
        self.assertEqual(tree(self.ws), before)

    def test_mobile_375(self):
        """R02 at 375 px: the preview and the notice page have no horizontal page scroll."""
        py = pathlib.Path("/nonexistent/yuclaw-test-home/.local/share/yuclaw/pwvenv/bin/python")
        if not py.exists():
            self.skipTest("Playwright venv not present")
        self.lose_research(); self.server(); base = f"http://127.0.0.1:{self.srv.server_address[1]}"
        script = ("import sys\nfrom playwright.sync_api import sync_playwright\nwith sync_playwright() as p:\n b=p.chromium.launch(); pg=b.new_page(viewport={'width':375,'height':800})\n"
                  " out=[]\n for u in sys.argv[1:]:\n  pg.goto(u); out.append(pg.evaluate('document.documentElement.scrollWidth'))\n print(out); b.close()\n")
        import subprocess
        urls = [f"{base}/history/restart?file=review%2Fresearch.jsonl&lang={lg}" for lg in ("en", "fr")]
        r = subprocess.run([str(py), "-c", script, *urls], capture_output=True, text=True, timeout=300); self.assertEqual(r.returncode, 0, r.stderr[-500:])
        self.assertTrue(all(x <= 375 for x in json.loads(r.stdout.strip())), r.stdout)
        HR.restart(self.d.root, RJ, typed=RJ, digest=HR.assess(self.d.root, RJ)["history"]["evidence_digest"])
        r = subprocess.run([str(py), "-c", script, f"{base}/projects?lang=fr", f"{base}/projects?lang=en"], capture_output=True, text=True, timeout=300); self.assertEqual(r.returncode, 0, r.stderr[-500:])
        self.assertTrue(all(x <= 375 for x in json.loads(r.stdout.strip())), r.stdout)


class Restart(Base):
    def test_restart_without_copy_then_original_restored(self):
        """R03 (API), R04."""
        rs, orig = self.lose_research()                                                      # FX-03: no record time is compared any more
        dg = HR.assess(self.d.root, RJ)["history"]["evidence_digest"]; HR.restart(self.d.root, RJ, typed=RJ, digest=dg)
        self.assertEqual(R.ResearchStore(self.d.root).records(), []); self.assertEqual(HR.assess(self.d.root, RJ)["state"], "RESTARTED")
        P.create(self.d, name="new", question="q")
        self.assertEqual(HR.assess(self.d.root, RJ)["state"], "SUPERSEDED")   # FX-02/03: the new file grew past the interrupted-save offset, so that evidence
        # is no longer seen; the page says so without claiming a put-back (the earlier RESTARTED here relied on record identities/times, now removed)
        rs.path.write_bytes(orig)                                                            # the original comes back
        self.assertEqual([r["name"] for r in R.ResearchStore(self.d.root).records("PROJECT")], ["p", "p2"])
        self.assertEqual(HR.assess(self.d.root, RJ)["state"], "SUPERSEDED"); self.assertIn('data-restart-state="SUPERSEDED"', HR.notice_html(self.d.root, "en"))

    def test_duplicate_and_stale(self):
        """R05, R06."""
        rs, _ = self.lose_research(); dg = HR.assess(self.d.root, RJ)["history"]["evidence_digest"]
        (rs.root / f"research.jsonl.interrupted-20261210T000000Z-9-{hashlib.sha256(b'x').hexdigest()[:12]}").write_bytes(b"x")     # more evidence after the preview
        before = tree(self.ws); e = self.refused("HISTORY_RESTART_STALE", HR.restart, self.d.root, RJ, typed=RJ, digest=dg)
        self.assertEqual(K.refusal_status(e), 409); self.assertEqual(tree(self.ws), before)
        dg2 = HR.assess(self.d.root, RJ)["history"]["evidence_digest"]; HR.restart(self.d.root, RJ, typed=RJ, digest=dg2)
        before = tree(self.ws); e = self.refused("HISTORY_RESTART_ALREADY", HR.restart, self.d.root, RJ, typed=RJ, digest=dg2)
        self.assertEqual(K.refusal_status(e), 409); self.assertEqual(tree(self.ws), before)

    def test_new_evidence_after_restart_refuses_again(self):
        """R10."""
        rs, _ = self.lose_research(); HR.restart(self.d.root, RJ, typed=RJ, digest=HR.assess(self.d.root, RJ)["history"]["evidence_digest"])
        R.ResearchStore(self.d.root).records()
        (rs.root / f"research.jsonl.interrupted-20261210T000000Z-99999-{hashlib.sha256(b'y').hexdigest()[:12]}").write_bytes(b"y")
        self.refused("HISTORY_MISSING", R.ResearchStore(self.d.root).records)                  # nothing saved since the restart: the journal is still absent
        self.assertIn('data-restart-state="RECORDED"', HR.notice_html(self.d.root, "en"))

    def test_restart_after_failed_recovery(self):
        """R08: an empty copy put back (HISTORY_INCOMPLETE) can be restarted; what was present is recorded."""
        rs, _ = self.lose_research(); rs.path.write_bytes(b"")
        a = HR.assess(self.d.root, RJ); self.assertEqual(a["history"]["state"], "HISTORY_INCOMPLETE")
        rec = HR.restart(self.d.root, RJ, typed=RJ, digest=a["history"]["evidence_digest"])
        self.assertEqual({k: rec["present_at_restart"][k] for k in ("exists", "bytes", "sha256")}, {"exists": True, "bytes": 0, "sha256": hashlib.sha256(b"").hexdigest()})   # IR40-01 added lines_* fields
        self.assertEqual(P.create(self.d, name="n", question="q")["id"], "PJ-1")

    @unittest.skipIf(ROOT, "running as root: a read-only folder can still be written")
    def test_denied_acknowledgement_write(self):
        """R09."""
        rs, _ = self.lose_research(); dg = HR.assess(self.d.root, RJ)["history"]["evidence_digest"]; os.chmod(rs.root, 0o555); before = tree(self.ws)
        e = self.refused("HISTORY_RESTART_NOT_WRITTEN", HR.restart, self.d.root, RJ, typed=RJ, digest=dg); self.assertEqual(K.refusal_status(e), 503)
        os.chmod(rs.root, 0o755); self.assertEqual(tree(self.ws), before); self.assertEqual(HR.notices(self.d.root), [])
        self.refused("HISTORY_MISSING", R.ResearchStore(self.d.root).records)
        fr = K.refusal_parts(e, "fr")["text"]; self.assertIn("n’a pas pu être enregistrée", fr); self.assertIn("reste refusé", fr)

    def test_thesis_and_scenarios(self):
        """R12."""
        st = TV.store_for(self.d); rec = st.get("ZZNR-T1"); c2 = copy.deepcopy(st.case(rec["spec"]["case"]["digest"])); c2["version"] = 2
        CH.intake(self.d.root, "ZZNR-T1", c2, note="fictional"); st.path.unlink(); TJ = "theses/theses.jsonl"
        HR.restart(self.d.root, TJ, typed=TJ, digest=HR.assess(self.d.root, TJ)["history"]["evidence_digest"]); self.assertEqual(TV.store_for(self.d).records(), [])
        sc = w.ScenarioStore(self.d.root / "scenarios"); c = case("USD units; shares"); v1 = sc.save(c, "s", inputs(), contract="legacy")
        sc.save(c, "s", inputs(op=2000000), scenario_id=v1["scenario_id"], contract="exact"); sc.path.unlink(); SJ = "scenarios/scenarios*.jsonl"
        a = HR.assess(self.d.root, SJ, sc); self.assertEqual(a["state"], "LOST"); HR.restart(self.d.root, SJ, typed=SJ, digest=a["history"]["evidence_digest"], scenarios=sc)
        self.assertEqual(len(w.ScenarioStore(self.d.root / "scenarios").records()), 1); self.assertEqual(sc.save(c, "t", inputs())["version"], 1)
        self.assertTrue((self.d.root / "scenarios/scenarios_all.jsonl.history-restart-1.json").exists())

    def test_unknown_file_and_not_needed(self):
        self.refused("HISTORY_RESTART_UNKNOWN", HR.restart, self.d.root, "../etc/passwd", typed="x", digest="0")
        self.refused("HISTORY_RESTART_NOT_NEEDED", HR.restart, self.d.root, RJ, typed=RJ, digest="0")


if __name__ == "__main__":
    unittest.main()
