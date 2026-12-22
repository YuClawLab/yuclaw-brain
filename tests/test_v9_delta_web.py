"""v9.delta three-view local UI: loopback only, Host/Origin/CSRF checks, EN/FR parity, approve/stale refusal, export."""
import http.client
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.parse

from v9.delta import fixtures, web
from v9.delta.store import DeltaStore


class Web(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="yuclaw-delta-web-"); root = pathlib.Path(cls.tmp.name)
        (root / "out").mkdir(); fixtures.run(str(root / "ws"), str(root / "out"))
        # one more open proposal on the current tip, for a live approve
        store = DeltaStore(root / "ws", create=False); task = store.get("TaskSetup", fixtures.TASK_ID)
        from v9.delta import proposal as prop
        prop.propose(store, task, proposal_id="prop:open", baseline_revision_id="rev:expansion", actor="owner", op_id="t:web:open01",
                     changes=[{"assumption_id": "A.Y3.capex", "after": dict(fixtures._assumption("Y3.capex", "18", period="FY2029", source_ids=["src:expansion"])), "fact_ids": [], "rationale": "<script>alert(1)</script>"}])
        cls.srv = web.DeltaServer(root / "ws", root / "out", "127.0.0.1", 0); cls.port = cls.srv.server_address[1]
        cls.th = threading.Thread(target=cls.srv.serve_forever, daemon=True); cls.th.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.th.join(timeout=10); cls.tmp.cleanup()

    def req(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        h = {"Host": f"127.0.0.1:{self.port}"}; h.update(headers or {})
        if body is not None:
            body = urllib.parse.urlencode(body); h["Content-Type"] = "application/x-www-form-urlencoded"
        c.request(method, path, body=body, headers=h); r = c.getresponse(); data = r.read().decode("utf-8"); c.close()
        return r.status, data, dict(r.getheaders())

    def test_three_views_en_fr(self):
        for lang in ("en", "fr"):
            for v in ("setup", "review", "export"):
                st, body, hdr = self.req("GET", f"/{v}?lang={lang}")
                self.assertEqual(st, 200); self.assertIn("default-src 'none'", hdr["Content-Security-Policy"]); self.assertNotIn("<script", body)
                self.assertIn(web.esc(web.t(v, lang)), body)
        st, body, _ = self.req("GET", "/review?lang=fr&p=prop:expansion")
        self.assertIn("Contre-preuves", body); self.assertIn("CONFLICTING_VALUE", body); self.assertIn("DONNÉES FICTIVES", body)
        self.assertEqual(set(web.S["en"]), set(web.S["fr"]))

    def test_escaping(self):
        st, body, _ = self.req("GET", "/review?p=prop:open")
        self.assertEqual(st, 200); self.assertNotIn("<script>alert(1)</script>", body)

    def test_host_origin_csrf(self):
        self.assertEqual(self.req("GET", "/setup", headers={"Host": "evil.example"})[0], 400)
        self.assertEqual(self.req("POST", "/review/decide", {"proposal_id": "prop:open", "csrf": "wrong", "reviewer": "x", "decision": "approve"})[0], 403)
        self.assertEqual(self.req("POST", "/review/decide", {"proposal_id": "prop:open", "csrf": self.srv.csrf, "reviewer": "x", "decision": "approve"}, headers={"Origin": "https://evil.example"})[0], 403)

    def test_stale_refused_then_live_approve_and_export(self):
        # a POSTed decision never writes by itself: it only previews; a separate confirmation writes
        st, body, _ = self.req("POST", "/review/decide", {"proposal_id": "prop:open", "csrf": self.srv.csrf, "reviewer": "owner", "role": "OWNER", "decision": "approve", "reason": "ok", "minutes": "3"})
        self.assertEqual(st, 200); self.assertIn("Confirm exactly this decision", body)
        self.assertFalse([d for d in self.srv.store.records("ReviewDecision") if d["proposal_id"] == "prop:open"])
        from v9.delta import proposal as prop                    # the library path in this FICTIONAL fixture workspace: a FICTIONAL authority
        with self.assertRaises(Exception):
            prop.review(self.srv.store, proposal_id="prop:dividend", decision_id="dw", reviewer_label="owner", decision="approve", reason="x", op_id="t:web:stale")
        prop.review(self.srv.store, proposal_id="prop:open", decision_id="d:open", reviewer_label="FICTIONAL owner", decision="approve", reason="ok", op_id="t:web:open")
        st, body, _ = self.req("POST", "/export/build?lang=fr", {"proposal_id": "prop:open", "csrf": self.srv.csrf})
        self.assertEqual(st, 200); self.assertTrue(re.search(r"integrity=PASS arithmetic=PASS approval=BOUND_APPROVE", body), body[-800:])

    def test_fact_review_page_and_post(self):
        st, body, _ = self.req("GET", "/review/facts?lang=fr&entity=FICT")
        self.assertEqual(st, 200); self.assertIn("File de revue des faits", body); self.assertIn("capex 24", body); self.assertIn('<option value="">—</option>', body)
        st, body, _ = self.req("POST", "/review/fact", {"fact_id": "fact:exp:Y3:capex", "csrf": self.srv.csrf, "decision": "CORRECTED", "corrected": "21", "error_class": "WRONG_VALUE", "reviewer": "delegate-x", "role": "OWNER", "reason": "r"})
        self.assertEqual(st, 200); self.assertIn("Confirm exactly this decision", body)     # a preview only; a declared role is not authority
        self.assertFalse([v for v in self.srv.store.records("FactReview") if v["fact_id"] == "fact:exp:Y3:capex"])
        from v9.delta import review as rv
        rec = rv.record(self.srv.store, fact_id="fact:exp:Y3:capex", decision="CORRECTED", corrected_value="21", error_codes=["WRONG_VALUE"], reviewer_label="delegate-x", reviewer_role="OWNER", reason="r")
        self.assertEqual(rec["reviewer_role"], "TEST_FIXTURE"); self.assertFalse(rec["counts_as_evaluation_label"]); self.assertFalse(rec["owner_confirmed"])

    def test_impact_view_en_fr(self):
        for lang, word in (("en", "Dependent proposals"), ("fr", "Propositions dépendantes")):
            st, body, _ = self.req("GET", f"/review/impact?lang={lang}&source=src:expansion")
            self.assertEqual(st, 200); self.assertIn(word, body); self.assertIn("prop:expansion", body)
            if lang == "fr":
                self.assertNotIn("never rewritten", body); self.assertIn("jamais réécrits", body)

    def test_batch_view_shows_competing_reading_without_preselection(self):
        import json as _j
        bf = pathlib.Path(self.tmp.name) / "batch.json"
        bf.write_text(_j.dumps({"items": [{"fact_id": "fact:alt:Y1:capex", "proposed_reading": "capex 25 from the second note", "competing_interpretation": "capex 24 from the expansion note",
                                           "difference_between_readings_usd_million": "1", "affected_model_result": "Y1 cash after committed uses ±1"}]}))
        self.srv.batch = _j.loads(bf.read_text())
        try:
            for lang, word in (("en", "Competing interpretation"), ("fr", "Interprétation concurrente")):
                st, body, _ = self.req("GET", f"/review/facts?lang={lang}&batch=1")
                self.assertEqual(st, 200); self.assertIn(word, body); self.assertIn("capex 24 from the expansion note", body)
                self.assertNotIn("selected", body)                                  # no decision pre-selected
        finally:
            self.srv.batch = None

    def test_healthz_identity(self):
        import json as _j, os as _os
        st, body, hdr = self.req("GET", "/healthz")
        d = _j.loads(body)
        self.assertEqual(st, 200); self.assertEqual(d["app"], web.APP_ID); self.assertEqual(d["pid"], _os.getpid())
        self.assertEqual(d["workspace"], str(self.srv.store.root)); self.assertEqual(d["port"], self.port); self.assertEqual(d["instance"], self.srv.instance)

    def test_non_loopback_bind_refused(self):
        with self.assertRaises(ValueError):
            web.DeltaServer(pathlib.Path(self.tmp.name) / "ws", pathlib.Path(self.tmp.name) / "out", "0.0.0.0", 0)


if __name__ == "__main__":
    unittest.main()
