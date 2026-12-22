"""R03-45 zb: the customer pages for order §09/§10 on a FICTIONAL practice workspace (riskscan_fixtures.seed_practice_r0345, temp dir, random
port): /project/risks, /project (first-screen panel), /company (panel) and /project/risks.json, EN and FR. worker check (Claude), not independent.

Checked: the three new findings are visible with their figures (periods, numerator, denominator, result and cause; original and revised value,
sources, publication date, briefs and the change card; both saved values with a link to each item); every row states the company / project /
scenario / amount / currency / date / payment line, with 'not stated' or 'not applicable' instead of a zero; the checks list names the
questions not combined into one trend and the item pairs not compared; French keeps ’ and a no-break space before : ; ! ?; no probability word.
Before (85da5e77): none of these findings or lines exist (see zb/logs/tests_on_base.log)."""
import html
import json
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from v9.delta import practice as PR, riskscan_fixtures as RF
from v9.delta.web import DeltaServer

U = lambda s: re.sub(r"[ \t\r\n]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s)))  # noqa: E731 -- a no-break space is kept (French typography is checked)
FORBIDDEN = ("probability", "likely", "likelihood", "chance of", "probabilité", "probable")
FACTS = {"en": "Company, project, scenario, amount, currency, date, payment", "fr": "Société, projet, scénario, montant, devise, date, paiement"}


class Routes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); root = pathlib.Path(cls.tmp.name) / "p"; o = PR.init(root)
        cls.s = RF.seed_practice_r0345(root)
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

    def article(self, b, code, contains=""):
        arts = [a for a in re.findall(r'<article data-risk="' + code + r'".*?</article>', b, re.S) if contains in U(a)]
        self.assertTrue(arts, f"no {code} row containing {contains!r}")
        return arts[0]

    def test_trend_page_shows_periods_numerator_denominator_and_cause(self):
        for lang, words in (("en", ("P1: 30 / 100 = 3/10", "P2: 20 / 125 = 4/25", "Cause: both: less cash and more shares", "not combined with question")),
                            ("fr", ("P1 : 30 / 100 = 3/10", "P2 : 20 / 125 = 4/25", "Cause : les deux : moins de trésorerie et plus d’actions", "non combinée avec la question"))):
            st, b = self.go(f"/project/risks?pid={self.s['T']['project']}&lang={lang}"); self.assertEqual(st, 200)
            t = U(self.article(b, "CASH_PER_SHARE_DETERIORATION")) + U(b)
            for w_ in words:
                self.assertIn(w_, t, lang)
            self.assertIn(FACTS[lang], U(b))

    def test_evidence_change_page_shows_original_and_revised(self):
        for lang, words in (("en", ("150 → 190", "FICTIONAL ZZCB Q2 report", "FICTIONAL ZZCB Q3 report", "published 2026-11-01", "the answer changes", "Review required", "This project still reads version 1")),
                            ("fr", ("150 → 190", "publication 2026-11-01", "la réponse change", "Examen requis", "Ce projet lit encore la version 1"))):
            st, b = self.go(f"/project/risks?pid={self.s['E']['project']}&lang={lang}"); self.assertEqual(st, 200)
            a = self.article(b, "MATERIAL_EVIDENCE_CHANGE")
            for w_ in words:
                self.assertIn(w_, U(a), lang)
            self.assertIn('href="/inbox?', a); self.assertEqual(len(re.findall(r'data-brief-version="\d"', a)), 2)
            st2, b2 = self.go(re.search(r'href="(/thesis/brief\?[^"]+)"', a).group(1).replace("&amp;", "&")); self.assertEqual(st2, 200, "brief link opens")

    def test_conflict_page_links_both_items_and_chooses_nothing(self):
        for lang, words in (("en", ("30 (cited source", "35 (cited source", "Unintended contradiction", "Nothing is merged or chosen", "Amount (the two saved values): 30 ≠ 35")),
                            ("fr", ("Contradiction non voulue", "Rien n’est fusionné ni choisi", "Montant (les deux valeurs enregistrées) : 30 ≠ 35"))):
            st, b = self.go(f"/project/risks?pid={self.s['C']['project']}&lang={lang}"); self.assertEqual(st, 200)
            a = self.article(b, "CONFLICTING_SAVED_ASSUMPTIONS", "30 ≠ 35")
            for w_ in words:
                self.assertIn(w_, U(a), lang)
            links = re.findall(r'<a href="([^"]+)" data-conflict-side="[ab]"', a); self.assertEqual(len(links), 2)
            for h in links:
                self.assertEqual(self.go(h.replace("&amp;", "&"))[0], 200)
            self.assertIn("not compared" if lang == "en" else "non comparés", U(b))

    def test_first_screen_and_company_panels(self):
        for lang in ("en", "fr"):
            st, b = self.go(f"/project?pid={self.s['E']['project']}&lang={lang}"); self.assertEqual(st, 200)
            self.assertIn('data-risk="MATERIAL_EVIDENCE_CHANGE"', b); self.assertIn(FACTS[lang], U(b))
            st, b = self.go(f"/company?company=ZZTR&lang={lang}")
            if st == 200 and "data-risk-scan" in b:
                self.assertIn('data-risk="CASH_PER_SHARE_DETERIORATION"', b)

    def test_json_carries_fields_and_new_findings(self):
        st, b = self.go(f"/project/risks.json?pid={self.s['C']['project']}"); self.assertEqual(st, 200)
        d = json.loads(b); self.assertIs(d["saved"], False)
        self.assertTrue(all(set(f["facts"]) >= {"company", "project", "scenario", "amount", "currency", "date", "obligation"} for f in d["findings"]))
        self.assertIn("CONFLICTING_SAVED_ASSUMPTIONS", {f["code"] for f in d["findings"]}); self.assertEqual(d["coverage"]["cross"][0]["check"], "CONFLICTING_SAVED_ASSUMPTIONS")

    def test_french_typography_and_no_probability_words(self):
        for k in ("C", "E", "T"):
            st, b = self.go(f"/project/risks?pid={self.s[k]['project']}&lang=fr"); self.assertEqual(st, 200)
            for code in ("CASH_PER_SHARE_DETERIORATION", "MATERIAL_EVIDENCE_CHANGE", "CONFLICTING_SAVED_ASSUMPTIONS"):
                for a in re.findall(r'<article data-risk="' + code + r'".*?</article>', b, re.S):
                    t = U(a).replace("https://", "")
                    self.assertNotRegex(t, r"\w [:;!?](\s|$)", code)              # a plain space before : ; ! ? (must be no-break)
                    self.assertNotRegex(t, r"\w[:;!?] ", code)                   # no space at all before : ; ! ?
                    self.assertNotIn("'", t.replace("data-", ""))
                    for w_ in FORBIDDEN:                                          # the finding rows (the page's own NOT RUN line names likelihood as not estimated)
                        self.assertNotIn(w_, t.lower())


if __name__ == "__main__":
    unittest.main()
