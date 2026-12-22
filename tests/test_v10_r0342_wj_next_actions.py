"""R03-42 wj (R0342-WJ-NA-02): following the next action of a stale or later-build record keeps the company. Before (3dee21eb):
  - /thesis with a version that is not there (a stale link to a known question) answered 400 (a "bad request") and its only link went to
    the research desk, so the customer had to find the company and the question again;
  - a scenario saved by a later build (UNSUPPORTED_VERSION, 409) offered only the research desk, not this company's scenarios.
After: the stale version is 404 (record not there) and both pages link back to this company's page (the thesis's latest saved version /
the company's scenarios), EN and FR. An unknown company keeps the desk link. FICTIONAL practice data in a temp dir (worker check (Claude)).
R0342-WJ-NA-03: a saved question whose stored case file (theses/cases/<digest>.json) was deleted or altered answered 400 with "Go back to
the list page ... the link may be out of date" — the wrong family (a stale link) and an action that cannot work. Now 404 (gone) / 503
(altered) with the put-back action, EN and FR; restoring the file and reopening the same address answers 200 with the same result.
Before: every test except test_unknown_company_keeps_desk fails on 3dee21eb (status 400 / desk-only link / stale-link action)."""
import html
import json
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from v9.delta import desk as K, fixtures as FX, practice as PR, workspace as w
from v9.delta.web import DeltaServer


class StaleRecords(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(cls.tmp.name) / "p"); dd = pathlib.Path(o["desk"]); d = K.Desk(dd)
        (dd / "c/ZZJY").mkdir(parents=True, exist_ok=True); (dd / "c/ZZJY/case.json").write_text(json.dumps(FX.financing_case()))
        meta = json.loads((dd / "DESK.json").read_text()); meta["pools"]["practice"].append("ZZJY")
        meta["companies"]["ZZJY"] = {"name": "Journey Co (FICTIONAL)", "pool": "practice", "case": "c/ZZJY/case.json", "files_dir": "c/ZZJY", "files": [],
                                     "coverage": {"state": "BRIEF", "detail": {"en": "d", "fr": "d"}}, "freshness": {"label": {"en": "c", "fr": "c"}}, "latest_filing": None}
        (dd / "DESK.json").write_text(json.dumps(meta, ensure_ascii=False)); d = K.Desk(dd)
        cls.sid = d.store.save(d.case("ZZJY"), "Readable (FICTIONAL)", {})["scenario_id"]
        sd = dd / "scenarios"; base = [json.loads(x) for x in (sd / "scenarios_exact.jsonl").read_text().splitlines() if x.strip()][-1]
        later = dict(base, schema="yuclaw.delta.scenario/4", scenario_id="scn-a4a4a4a4a4a4", version=1, name="Later (FICTIONAL)", prev="0" * 64, seq=1); later.pop("digest", None); later["digest"] = w.digest(later)
        (sd / "scenarios_later.jsonl").write_text(json.dumps(later, sort_keys=True) + "\n")
        cls.srv = DeltaServer(o["workspace"], o["out"], port=0, desk_dir=o["desk"]); threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def go(self, path):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.srv.server_address[1]}{path}", timeout=60) as r:
                return r.status, r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace")

    def links(self, h):
        m = re.search(r"<main[^>]*>(.*)</main>", h, re.S)
        return [html.unescape(x) for x in re.findall(r'<a href="(/[^"]*)"', m.group(1))]

    def test_stale_version_is_not_there_and_leads_to_the_question(self):
        for lang, holds in (("en", "Holds in the case tested"), ("fr", "Tient dans le cas testé")):
            s, h = self.go(f"/thesis?company=ZZNR&tid=ZZNR-T1&v=99&lang={lang}")
            self.assertEqual(s, 404)
            self.assertIn('data-next-action="THESIS"', h)
            ln = self.links(h); self.assertIn(f"/thesis?company=ZZNR&tid=ZZNR-T1&lang={lang}", ln)
            s2, h2 = self.go(f"/thesis?company=ZZNR&tid=ZZNR-T1&lang={lang}")
            self.assertEqual(s2, 200); self.assertIn(holds, html.unescape(h2))

    def test_unknown_question_leads_to_the_company_thesis(self):
        for lang in ("en", "fr"):
            s, h = self.go(f"/thesis?company=ZZNR&tid=ZZNR-T9&v=1&lang={lang}")
            self.assertEqual(s, 404); self.assertIn(f"/thesis?company=ZZNR&lang={lang}", self.links(h))
            self.assertEqual(self.go(f"/thesis?company=ZZNR&lang={lang}")[0], 200)

    def test_later_build_scenario_leads_to_the_company_scenarios(self):
        for lang in ("en", "fr"):
            s, h = self.go(f"/workspace?company=ZZJY&sid=scn-a4a4a4a4a4a4&lang={lang}")
            self.assertEqual(s, 409); self.assertIn('data-refusal="UNSUPPORTED_VERSION"', h); self.assertNotIn("777", h)
            self.assertIn(f"/workspace?company=ZZJY&lang={lang}", self.links(h))
            s2, h2 = self.go(f"/workspace?company=ZZJY&lang={lang}")
            self.assertEqual(s2, 200); self.assertIn(self.sid, h2); self.assertIn('data-scenario-state="UNSUPPORTED_VERSION"', h2)

    def test_case_file_missing_or_altered_is_stored_data(self):
        cases = sorted((pathlib.Path(self.srv.desk.root) / "theses" / "cases").glob("*.json"))
        f = next(p for p in cases if '"ZZNR"' in p.read_text()); raw = f.read_bytes()
        try:
            f.unlink()
            for lang, put in (("en", "Put the file back from a copy or backup"), ("fr", "Remettez le fichier en place depuis une copie ou une sauvegarde")):
                s, h = self.go(f"/thesis?company=ZZNR&tid=ZZNR-T1&v=1&lang={lang}"); t = html.unescape(h)
                self.assertEqual(s, 404); self.assertIn(put, t); self.assertNotIn("out of date", t); self.assertNotIn("périmé", t)
                self.assertIn("data-saved", h); self.assertIn('data-stored-failure="THESIS_CASE_MISSING"', h)         # the measured 'Was anything saved?' line
            f.write_bytes(raw.replace(b'"50"', b'"51"', 1))
            s, h = self.go("/thesis?company=ZZNR&tid=ZZNR-T1&v=1&lang=en"); t = html.unescape(h)
            self.assertEqual(s, 503); self.assertIn("restore it from your backup", t); self.assertNotIn("out of date", t)
        finally:
            f.write_bytes(raw)
        s, h = self.go("/thesis?company=ZZNR&tid=ZZNR-T1&v=1&lang=en")
        self.assertEqual(s, 200); self.assertIn("Holds in the case tested", html.unescape(h))

    def test_unknown_company_keeps_desk(self):
        s, h = self.go("/thesis?company=ZZQQ&tid=X&lang=en")
        self.assertEqual(s, 404); self.assertIn("/desk?lang=en", self.links(h))

    def test_status_rule(self):
        from v9.delta.contracts import DeltaRefusal
        self.assertEqual(K.refusal_status(DeltaRefusal("THESIS", "ZZNR-T1: no version 99")), 404)
        self.assertTrue(K.record_not_found(DeltaRefusal("THESIS", "ZZNR-T1: no version 99")))
        self.assertEqual(K.refusal_status(DeltaRefusal("THESIS", "ZZNR-T1: spec digest does not match")), 400)       # other THESIS refusals unchanged
        self.assertEqual(K.refusal_status(DeltaRefusal("SCENARIO", "X: no version 9")), 400)                        # only the thesis store's wording
        self.assertEqual(K.refusal_status(DeltaRefusal("THESIS", "bound case 0123456789ab is not stored with the thesis journal")), 404)
        self.assertEqual(K.refusal_status(DeltaRefusal("THESIS", "bound case 0123456789ab on disk does not match its address")), 503)
        self.assertFalse(K.record_not_found(DeltaRefusal("THESIS", "bound case 0123456789ab is not stored with the thesis journal")))


if __name__ == "__main__":
    unittest.main()
