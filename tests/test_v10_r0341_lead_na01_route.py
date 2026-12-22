"""R03-41 lead — R0340-NA-01 completed: a scenario-bound download (/workspace/package, /workspace/export, /print) opened without a scenario,
or with one that is not there (a stale link), refuses with a next action that leads to choosing or creating a scenario (a link to this
company's scenarios page), EN and FR; a stored-data failure on the same route (HISTORY_MISSING: the scenarios journal deleted while evidence
shows it existed) keeps its own put-back action and restart link (the case the first R03-40 fix overrode). FICTIONAL practice data in temp
dirs (author check, not Codex). Before (6f74d0c3): test_no_scenario_gives_a_scenario_route fails (generic list action, desk link)."""
import html
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v10_r0340_wa_restart import Base  # noqa: E402
from v9.delta import desk as K  # noqa: E402

FORM = {"en": "submit the form again", "fr": "envoyez de nouveau le formulaire"}


class ScenarioRoute(unittest.TestCase):
    """A fictional company with a scenario case and one saved scenario (the R03-37 W01 MIXD fixture pattern)."""
    @classmethod
    def setUpClass(cls):
        import json, tempfile, threading
        from test_v10_r0336_units import case, inputs
        from test_v9_delta_desk import BRIEF
        from v9.delta.store import DeltaStore
        from v9.delta.web import DeltaServer
        cls.tmp = tempfile.TemporaryDirectory(); d = pathlib.Path(cls.tmp.name); root = d / "desk"; c = case("USD thousands; million shares", 1000, 10 ** 6, entity="MIXD")
        (root / "M/files").mkdir(parents=True); (root / "M/case.json").write_text(json.dumps(c)); (root / "M/brief.json").write_text(json.dumps(BRIEF))
        meta = {"MIXD": {"name": "MIXD", "pool": "neocloud", "case": "M/case.json", "brief": "M/brief.json", "files_dir": "M/files", "files": [],
                         "coverage": {"state": "BRIEF", "detail": {"en": "d", "fr": "d"}}, "freshness": {"label": {"en": "c", "fr": "c"}}}}
        (root / "DESK.json").write_text(json.dumps({"schema": "yuclaw.delta.desk/1", "pools": {"neocloud": ["MIXD"]}, "freshness_note": {"en": "f", "fr": "f"}, "companies": meta}))
        DeltaStore(d / "ws", create=True); (d / "out").mkdir()
        cls.srv = DeltaServer(d / "ws", d / "out", port=0, desk_dir=root); cls.sid = cls.srv.desk.store.save(c, "Saved", inputs(1000))["scenario_id"]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def go(self, path):
        import urllib.error, urllib.request
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.srv.server_address[1]}{path}", timeout=60) as r:
                return r.status, r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()

    def check_route(self, url, lang, pick_action=True):
        s, h = self.go(url)
        self.assertEqual(s, 404, h[:600]); m = re.search(r'<p data-next-action="([A-Z_]+)">(.*?)</p>', h, re.S)
        self.assertIsNotNone(m, h[-2000:]); self.assertNotIn(FORM[lang], html.unescape(h))
        if pick_action:
            self.assertEqual(html.unescape(m.group(2)), K.SCENARIO_PICK_ACTION[lang])
        link = re.search(r'<a href="([^"]+)">' + re.escape(K.esc(K.SCENARIO_PICK[lang])) + "</a>", h); self.assertIsNotNone(link, h[-2500:])
        href = html.unescape(link.group(1)); self.assertTrue(href.startswith("/workspace?"), href); self.assertIn(f"lang={lang}", href); self.assertIn("company=MIXD", href)
        s2, h2 = self.go(href); self.assertEqual(s2, 200, h2[:600]); self.assertIn(f'<html lang="{lang}"', h2[:200])     # the route works and keeps the language
        self.assertIn(f"sid={self.sid}", h2)                                                                        # select: the saved scenario is listed
        self.assertIn('action="/workspace/save?lang=' + lang, h2)                                                    # create: the save form is there
        s3, h3 = self.go(f"/workspace?company=MIXD&sid={self.sid}&lang={lang}"); self.assertEqual(s3, 200); self.assertIn("/workspace/package?", h3)   # its package link
        return h

    def test_no_scenario_gives_a_scenario_route(self):
        for lang in ("en", "fr"):
            self.check_route(f"/workspace/package?lang={lang}&company=MIXD", lang)

    def test_stale_scenario_link(self):
        for lang in ("en", "fr"):
            self.check_route(f"/workspace/package?lang={lang}&company=MIXD&sid=scn-gone&v=3", lang)
            for p in ("/workspace/export", "/print"):                                                               # these work without a saved scenario;
                self.check_route(f"{p}?lang={lang}&company=MIXD&sid=scn-gone", lang, pick_action=False)            # a stale one still leads back to the list

    def test_no_company_leads_to_the_desk(self):
        for lang in ("en", "fr"):
            s, h = self.go(f"/workspace/package?lang={lang}"); self.assertEqual(s, 404); self.assertIn('data-refusal="DESK"', h); self.assertIn(f'href="/desk?lang={lang}"', h)


class MissingHistory(Base):
    def test_missing_history_keeps_its_own_action(self):
        from v9.delta import jsonl_tail as JT
        p = self.d.root / "scenarios" / "scenarios.jsonl"; p.parent.mkdir(parents=True, exist_ok=True); rec = b'{"a": 1}\n'
        p.write_bytes(rec + b'{"partial'); JT.quarantine(p, len(rec), b'{"partial'); p.unlink()                  # deleted, interrupted-save copy beside it
        self.server()
        for lang in ("en", "fr"):
            s, h = self.go(f"/workspace/package?lang={lang}&company=ZZNR&sid=S1")
            self.assertEqual(s, 404); self.assertIn('data-refusal="HISTORY_MISSING"', h)
            self.assertIn(K.esc(K.NEXT_ACTION["HISTORY_MISSING"][lang]), h); self.assertIn('data-restart-link="1"', h)
            self.assertNotIn(K.esc(K.SCENARIO_PICK_ACTION[lang]), h); self.assertIn("data-saved", h)
        self.assertFalse(p.exists())

    def test_record_not_found_classification(self):
        from v9.delta.contracts import DeltaRefusal, READ_FAILURES
        self.assertTrue(K.record_not_found(DeltaRefusal("SCENARIO_STORE", "unknown scenario")))
        self.assertTrue(K.record_not_found(DeltaRefusal("SCENARIO_UNKNOWN", "x")))
        self.assertFalse(K.record_not_found(DeltaRefusal("SCENARIO_STORE", "selection must name an uncertainty")))
        for c in READ_FAILURES:
            self.assertFalse(K.record_not_found(DeltaRefusal(c, "unknown scenario")))


if __name__ == "__main__":
    unittest.main()
