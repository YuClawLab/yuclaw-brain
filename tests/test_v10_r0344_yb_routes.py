"""R03-44 yb: the first screens of /project and /company, /project/risks, /project/risks.json and the report section, on a FICTIONAL practice
workspace (riskscan_fixtures.seed_practice + seed_practice_r0344, temp dir, random port). EN and FR. worker check (Claude), not independent.

Checked: the kind of every finding (observed / potential / hypothetical / incomplete) is visible and the four kinds are separate sections;
every row states what happened, why it matters, the trigger, the source, the assumptions, the unknowns and the next step with a working link;
the empty list says it is not proof that no risk exists and lists the checks run and not run; a plan the engine cannot compute is a finding,
never an empty list (YB-D01); the company page states which questions and projects were read and what was not; no probability wording.
Before (cb0937ea): no kind, no checks list, no per-share / financing-alternative / superseded-pin findings, and Route W read 'No risk found'."""
import html
import json
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from v9.delta import practice as PR, riskscan as RS, riskscan_fixtures as RF
from v9.delta.web import DeltaServer

U = lambda s: html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s)))  # noqa: E731
NB = " "
FORBIDDEN = ("probability", "likely", "likelihood", "chance of", "probabilité", "probable")
SEVEN = {"en": ("What happened", "Why it matters", "Which value or date triggered it", "Which source supports it", "Which assumptions were used", "What remains unknown", "What you can do next"),
         "fr": ("Ce qui s’est produit", "Pourquoi c’est important", "Quelle valeur ou quelle date l’a déclenché", "Quelle source l’appuie", "Quelles hypothèses ont été utilisées", "Ce qui reste inconnu", "Ce que vous pouvez faire ensuite")}
KINDS = {"en": ("Observed financial problem", "Potential risk", "Hypothetical stress result", "Incomplete data"),
         "fr": ("Problème financier observé", "Risque potentiel", "Résultat de simulation hypothétique", "Données incomplètes")}


class Routes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); root = pathlib.Path(cls.tmp.name) / "p"; o = PR.init(root)
        cls.s = RF.seed_practice(root); cls.s.update(RF.seed_practice_r0344(root))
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

    def rows(self, b):
        return re.findall(r'<(?:li|article) data-risk="[A-Z_]+".*?</(?:li|article)>', b, re.S)

    def test_project_first_screen_kinds_trigger_and_checks(self):
        pz = self.s["Z"]["project"]
        for lang in ("en", "fr"):
            st, b = self.go(f"/project?pid={pz}&lang={lang}"); self.assertEqual(st, 200)
            self.assertIn('data-risk-classes="4:2:4:2"', b)                                             # observed : potential : hypothetical : incomplete
            self.assertIn('data-risk-counts="4:6:2"', b)
            rows = self.rows(b); self.assertEqual(len(rows), 6)
            for r_ in rows:
                self.assertRegex(r_, r'data-class="(OBSERVED|POTENTIAL|HYPOTHETICAL|INCOMPLETE)"')
                t = U(r_)
                self.assertIn(SEVEN[lang][2], t); self.assertIn(SEVEN[lang][6], t)                      # trigger and next on the row itself
                for lab in SEVEN[lang][1:6]:
                    self.assertIn(lab, t)                                                               # the other parts one click away (<details>)
                self.assertTrue(any(k in t for k in KINDS[lang]))
                self.assertFalse(any(x in t.lower() for x in FORBIDDEN), t)
                self.assertNotIn("None", t)
            t = U(b)
            self.assertIn("Checks run and not run" if lang == "en" else "Vérifications faites et non faites", t)
            self.assertIn("1 project member(s) of kind BRIEF: not read by these checks." if lang == "en" else f"1 élément(s) du projet de type BRIEF{NB}: non lus par ces vérifications.", t)
            self.assertIn("Acceleration and cross-default clauses" if lang == "en" else "Clauses d’exigibilité anticipée et de défaut croisé", t)

    def test_risks_page_separates_the_four_kinds_and_states_seven_parts(self):
        pz = self.s["Z"]["project"]
        for lang in ("en", "fr"):
            st, b = self.go(f"/project/risks?pid={pz}&lang={lang}"); self.assertEqual(st, 200)
            self.assertEqual(re.findall(r'<section data-risk-class="([A-Z]+)"', b), list(RS.CLASSES))
            arts = re.findall(r'<article data-risk="([A-Z_]+)" data-sev="[A-Z]+" data-class="([A-Z]+)".*?</article>', b, re.S)
            self.assertEqual(len(arts), 12)
            for a in re.findall(r'<article data-risk=.*?</article>', b, re.S):
                dts = re.findall(r"<dt>(.*?)</dt>", a)
                for lab in SEVEN[lang]:
                    self.assertIn(html.escape(lab, quote=False), dts)
            t = U(b)
            if lang == "en":
                self.assertIn("The project pins the calendar", t); self.assertIn("version 2 has been saved since", t)
                self.assertIn("would issue 20 new shares", t); self.assertIn("exact ratio 1/6", t)
                self.assertIn("= 0.2 USD per share", t); self.assertIn("already fails with the draw D20 (observed)", t)
                self.assertIn("Dated payment engine (observed): first unmet payment P40 on 2026-12-10, unpaid 35", t)
            for href in set(re.findall(r'<a href="(/(?:project/funding|project/calendar|project/financing|thesis)[^"]*)">', b)):
                self.assertEqual(self.go(html.unescape(href))[0], 200, href)                             # every proof link opens

    def test_empty_list_is_not_proof_and_lists_the_checks(self):
        py = self.s["Y"]["project"]
        st, b = self.go(f"/project?pid={py}&lang=en"); self.assertEqual(st, 200)
        self.assertIn('data-risk-none="1"', b); self.assertIn('data-risk-checks="1" open', b)
        t = U(b)
        self.assertIn("No finding recorded by these checks", t); self.assertIn("this is not proof that no risk exists", t)
        self.assertIn("funding plan X08_FULLY_FUNDED", t); self.assertIn("Obligations in the horizon exceed usable cash and undrawn facilities", t)
        self.assertIn("Not covered by any check here", t)
        st, b = self.go(f"/project?pid={py}&lang=fr"); t = U(b)
        self.assertIn("Aucun constat enregistré par ces vérifications", t); self.assertIn("ce n’est pas la preuve qu’il n’existe aucun risque", t)
        st, b = self.go(f"/project/risks?pid={py}&lang=fr"); t = U(b)
        self.assertIn("ce n’est pas la preuve qu’il n’existe aucun risque", t); self.assertIn("Vérifications faites et non faites", t)

    def test_plan_the_engine_cannot_compute_is_never_an_empty_list(self):      # YB-D01
        pw = self.s["W"]["project"]
        for lang in ("en", "fr"):
            st, b = self.go(f"/project?pid={pw}&lang={lang}"); self.assertEqual(st, 200)
            self.assertNotIn('data-risk-none="1"', b); self.assertIn('data-risk-counts="0:1:0"', b)
            self.assertIn('data-risk="RESULT_NOT_DETERMINED"', b)
            t = U(b)
            self.assertIn("CAPACITY_EXCEEDED", t)
            self.assertIn("not run: the plan cannot be computed" if lang == "en" else f"non faite{NB}: le plan ne peut pas être calculé", t)

    def test_company_page_states_what_was_read(self):
        for lang in ("en", "fr"):
            st, b = self.go(f"/company?company=ZZNR&lang={lang}"); self.assertEqual(st, 200)
            t = U(b)
            self.assertIn("Cash per share is below the stated threshold" if lang == "en" else "La trésorerie par action est sous le seuil indiqué", t)
            self.assertIn("3 saved project(s) that do not list this company as a member: not read." if lang == "en" else f"3 projet(s) enregistré(s) qui ne listent pas cette société{NB}: non lus.", t)
            self.assertIn("Filed figures in the company catalog" if lang == "en" else "Chiffres déposés du catalogue de la société", t)
            self.assertIn(f'data-risk-project="{self.s["Z"]["project"]}"', b)

    def test_json_carries_kind_coverage_and_seven_parts(self):
        st, b = self.go(f"/project/risks.json?pid={self.s['Z']['project']}"); self.assertEqual(st, 200)
        d = json.loads(b); self.assertIs(d["saved"], False)
        self.assertEqual(d["classes"], {"OBSERVED": 4, "POTENTIAL": 2, "HYPOTHETICAL": 4, "INCOMPLETE": 2})
        self.assertTrue(all(f["class"] in RS.CLASSES for f in d["findings"]))
        self.assertTrue(all({"why", "trigger", "source", "assumptions", "unknown", "next"} <= set(f["text"]["en"]) for f in d["findings"]))
        kinds = {it["source"]["kind"] for it in d["coverage"]["items"]}
        self.assertEqual(kinds, {"FUNDING_PLAN", "FINANCING", "SCHEDULE", "THESIS"})

    def test_report_section_lists_checks(self):
        st, b = self.go(f"/project/report?pid={self.s['Z']['project']}&lang=en"); self.assertEqual(st, 200)
        self.assertIn('data-risk-scan-section="computed"', b); self.assertIn('data-risk-checks="1" open', b)

    def test_reading_writes_nothing(self):
        for p in (f"/project?pid={self.s['Z']['project']}&lang=en", f"/project/risks?pid={self.s['Z']['project']}&lang=fr", f"/project/risks.json?pid={self.s['Z']['project']}", "/company?company=ZZNR&lang=en"):
            self.go(p)
        self.assertEqual(sorted((self.root / "research").rglob("*")), self.ledger)


if __name__ == "__main__":
    unittest.main()
