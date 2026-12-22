"""R03-43 xr: the "Risks found" panel on the project first screen and the company page, /project/risks (filter, language switch keeps
the selection), /project/risks.json and the labelled computed section of the project report. FICTIONAL practice workspace in a temp
dir (riskscan_fixtures.seed_practice). worker check (Claude). Before: on 4cfc2a72 /project shows no such panel and /project/risks is 404."""
import html
import json
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from v9.delta import desk as K, practice as PR, riskscan as RS, riskscan_fixtures as RF, riskscan_view as RSV
from v9.delta.web import DeltaServer

U = lambda s: html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s)))  # noqa: E731
NB = " "


class Routes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); root = pathlib.Path(cls.tmp.name) / "p"; o = PR.init(root); cls.s = RF.seed_practice(root)
        cls.ledger = sorted((root / "research").rglob("*")); cls.root = root
        cls.srv = DeltaServer(o["workspace"], o["out"], port=0, desk_dir=o["desk"]); threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def go(self, path):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.srv.server_address[1]}{path}", timeout=120) as r:
                return r.status, r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace")

    def test_project_first_screen_shows_risks_in_both_languages(self):
        px = self.s["X"]["project"]; out = {}
        for lang in ("en", "fr"):
            st, b = self.go(f"/project?pid={px}&lang={lang}"); self.assertEqual(st, 200)
            m = re.search(r'data-risk-counts="(\d+):(\d+):(\d+)"', b); self.assertIsNotNone(m); out[lang] = m.groups()
            self.assertIn('href="/project/risks?pid=' + px, b)
            self.assertEqual(len(re.findall(r'<li data-risk="', b)), 6)                                  # the six most severe, first
        self.assertEqual(out["en"], out["fr"]); self.assertEqual(int(out["en"][0]), 5)
        t = U(self.go(f"/project?pid={px}&lang=en")[1])
        self.assertIn("Cash runs out before the horizon", t); self.assertIn("covered through 2026-12-03 only", t)
        t = U(self.go(f"/project?pid={px}&lang=fr")[1])
        self.assertIn("La trésorerie s’épuise avant la fin de l’horizon", t); self.assertIn("Risques relevés", t)

    def test_fully_funded_project_shows_no_false_risk(self):
        st, b = self.go(f"/project?pid={self.s['Y']['project']}&lang=en"); self.assertEqual(st, 200)
        self.assertIn('data-risk-counts="0:0:0"', b); self.assertIn('data-risk-none="1"', b)
        self.assertIn("This is not a statement that there is no risk", U(b))

    def test_risks_page_filter_proof_links_and_language_switch(self):
        px = self.s["X"]["project"]
        st, b = self.go(f"/project/risks?pid={px}&lang=en&sev=MEDIUM"); self.assertEqual(st, 200)
        sevs = set(re.findall(r'<article data-risk="[A-Z_]+" data-sev="([A-Z]+)"', b)); self.assertEqual(sevs, {"MEDIUM"})
        self.assertIn('<option value="MEDIUM" selected>', b)
        sw = re.search(r'href="([^"]+)" lang="fr"', b).group(1)
        self.assertIn("sev=MEDIUM", html.unescape(sw)); self.assertIn("pid=" + px, html.unescape(sw))
        st2, b2 = self.go(html.unescape(sw)); self.assertEqual(st2, 200)
        self.assertEqual(set(re.findall(r'<article data-risk="[A-Z_]+" data-sev="([A-Z]+)"', b2)), {"MEDIUM"})
        for href in set(re.findall(r'<a href="(/(?:project/funding|project/calendar|thesis)[^"]*)">', b)):
            self.assertEqual(self.go(html.unescape(href))[0], 200, href)                                 # every proof link opens
        t = U(b2); self.assertIn("Ce qui le lèverait", t); self.assertIn("Prochain document à vérifier", t)

    def test_json_export_is_labelled_computed_and_bilingual(self):
        st, b = self.go(f"/project/risks.json?pid={self.s['X']['project']}&lang=en"); self.assertEqual(st, 200)
        d = json.loads(b); self.assertEqual(d["schema"], RS.SCHEMA); self.assertIs(d["saved"], False); self.assertIn("computed_at", d); self.assertIn("build", d)
        self.assertTrue(all(set(f["text"]) == {"en", "fr"} for f in d["findings"]))
        codes = {f["code"] for f in d["findings"]}
        self.assertTrue({"DILUTION_OVERHANG", "FINANCING_DEPENDENCE", "FX_QUOTATION_CONFLICT", "UNDATED_INPUT_DECIDES", "PUT_OR_ACCELERATION_DATE"} <= codes)

    def test_company_page_and_report_section(self):
        st, b = self.go("/company?company=ZZCP&lang=fr"); self.assertEqual(st, 200)
        t = U(b); self.assertIn("Risques relevés pour cette société", t); self.assertIn("Projets qui suivent cette société", t)
        st, b = self.go(f"/project/report?pid={self.s['X']['project']}&lang=en"); self.assertEqual(st, 200)
        self.assertIn('data-risk-scan-section="computed"', b); self.assertIn("Computed section (not part of any saved record)", U(b))

    def test_reading_writes_nothing(self):
        for p in (f"/project?pid={self.s['X']['project']}&lang=en", f"/project/risks?pid={self.s['X']['project']}&lang=fr", f"/project/risks.json?pid={self.s['X']['project']}"):
            self.go(p)
        self.assertEqual(sorted((self.root / "research").rglob("*")), self.ledger)

    def test_unknown_project_is_a_typed_page_not_a_trace(self):
        st, b = self.go("/project/risks?pid=PJ-999&lang=fr")
        self.assertGreaterEqual(st, 400); self.assertNotIn("Traceback", b); self.assertNotIn(str(self.root), b)


class Parity(unittest.TestCase):
    def test_every_code_and_finding_is_worded_in_both_languages(self):
        for lang in ("en", "fr"):
            self.assertEqual(set(RSV.TITLE[lang]), set(RS.CODES))
        self.assertEqual(set(RSV.RULE_FR), set(RS.CODES))
        for name in RF.NAMES:
            for f in RF.scan(name):
                en, fr = RSV.describe(f, "en"), RSV.describe(f, "fr")
                for k in ("title", "basis", "clears", "next", "evidence"):
                    self.assertTrue(en[k] and fr[k], (name, f["code"], k)); self.assertNotEqual(en[k], fr[k], (name, f["code"], k))
                    self.assertNotIn("'", fr[k], (name, k, fr[k]))                                        # typographic apostrophes
                    self.assertIsNone(re.search(r"[^ ] [:;!?](\s|$)", fr[k] + " "), (name, k, fr[k]))   # no ordinary space before : ; ! ?
                    self.assertNotIn("{", en[k] + fr[k])


if __name__ == "__main__":
    unittest.main()
