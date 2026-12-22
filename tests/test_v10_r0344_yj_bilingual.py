"""R03-44 yj (order §22; R0343-XL-ENGINE-FR; A14.*): professional English/French presentation of the served pages. FICTIONAL practice data in a
temp dir (worker check (Claude), not Codex). Each test fails on cb0937ea (R03-43C) by behaviour (the defect shows on the served page):
  YJ-404-01        an address that is no page answered a bare English 'not found' (no language, no next action) -> typed W02 page
  YJ-NONE-01       /thesis 'Case' row showed 'v1 · None ·'
  YJ-EVTRACE-01    /thesis/evidence trace showed a bilingual label as a dict repr ({'en': ..., 'fr': ...}) and edge codes (depends_on)
  YJ-COVERAGE-EN-01, YJ-REVIEWWS-01, YJ-FINMAP-01, YJ-FUNDING-01, YJ-TRACEFX-01, YJ-REBASE-FR-01  English text on French pages
  R0343-XL-ENGINE-FR  French text generated per request by engine modules (brief claims, evidence next questions, statements, form problems)
                   is set in French typography ON THE PAGE; the downloaded/digested bytes (brief.json, evidence.json) do not change and the
                   stored values embedded in a sentence keep their bytes."""
import hashlib
import html
import json
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

NB = " "


def _text(h):
    return re.sub(r"[ \t\r\n]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<(style|script)[^>]*>.*?</\1>", " ", h, flags=re.S))))


class _Served(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from v9.delta import desk as K, practice as PR, rproject as P
        from v9.delta.web import DeltaServer
        cls.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(cls.tmp.name) / "p"); cls.d = K.Desk(o["desk"])
        cls.pid = P.create(cls.d, name="Bilingual check (FICTIONAL)", question="q")["id"]
        cls.srv = DeltaServer(o["workspace"], o["out"], port=0, desk_dir=o["desk"]); threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def go(self, path):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.srv.server_address[1]}{path}", timeout=120) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def page(self, path, status=200):
        st, b = self.go(path); h = b.decode("utf-8")
        self.assertEqual(st, status, path)
        lang = "fr" if "lang=fr" in path else "en"
        self.assertIn(f'<html lang="{lang}"', h[:200], path)
        return h, _text(h)


class NotFound(_Served):
    def test_unknown_address_is_a_typed_page_in_the_request_language(self):
        for lang in ("en", "fr"):
            h, t = self.page(f"/no-such-page?lang={lang}", 404)
            self.assertIn('data-refusal="PAGE_NOT_FOUND"', h); self.assertIn("data-next-action", h)
            self.assertIn(f'href="/desk?lang={lang}"', h)
            self.assertNotIn("Traceback", h); self.assertNotIn(self.tmp.name, h)
        self.assertIn("Cette page n’existe pas", t)
        self.assertIn("Rien n’a été lu ni enregistré", t)

    def test_desk_link_of_the_not_found_page_is_usable(self):
        h, _ = self.page("/desk?lang=fr")
        self.assertIn('lang="fr"', h[:200])


class ThesisPages(_Served):
    def test_case_row_has_no_none(self):
        for lang in ("en", "fr"):
            _, t = self.page(f"/thesis?company=ZZNR&tid=ZZNR-T1&v=1&lang={lang}")
            self.assertNotIn("· None", t, lang)
            self.assertRegex(t, r"\b(Case|Cas) v1 (Specification|Spécification) v1")      # this practice case records neither as-of date nor cutoff

    def test_evidence_trace_shows_labels_in_the_page_language(self):
        h, t = self.page("/thesis/evidence?company=ZZNR&tid=ZZNR-T1&v=1&lang=fr")
        for bad in ("{'en'", '{"en"', "depends_on", "tested threshold"):
            self.assertNotIn(bad, t)
        self.assertIn("Paiement fictif de billet", t); self.assertIn("dépend de", t)
        self.assertIn('data-edge="depends_on"', h)                       # the machine code stays, in an attribute
        _, te = self.page("/thesis/evidence?company=ZZNR&tid=ZZNR-T1&v=1&lang=en")
        self.assertNotIn("{'en'", te); self.assertNotIn('{"en"', te); self.assertIn("Fictional note payment", te)

    def test_restricted_cash_example_is_french_on_the_french_page(self):
        _, t = self.page("/thesis/trace?fixture=base&lang=fr")
        for bad in ("corporate debt payment", "eligible project spending", "operating inflow", "FICTIONAL contract clause"):
            self.assertNotIn(bad, t)
        self.assertIn("paiement de dette de la société", t)
        h, t = self.page("/thesis/trace?fixture=unknown&lang=fr")
        self.assertNotIn("unknown included", t); self.assertNotIn("<caption>Runs</caption>", h)
        _, te = self.page("/thesis/trace?fixture=base&lang=en")
        self.assertIn("corporate debt payment", te)                         # English page unchanged


class ProjectPages(_Served):
    def test_coverage_register_is_french(self):
        _, t = self.page(f"/project/coverage?pid={self.pid}&lang=fr")
        for bad in ("IMPLEMENTED (", "Linux only", "open the real desk", "load the dated holdings", "owner decisions listed", "source-backed brief"):
            self.assertNotIn(bad, t)
        self.assertIn("Linux seulement", t)
        _, te = self.page(f"/project/coverage?pid={self.pid}&lang=en")
        self.assertIn("Linux only", te); self.assertIn("IMPLEMENTED (card)", te)

    def test_review_workspace_reconciliation_is_french(self):
        _, t = self.page("/review/workspace?lang=fr")
        for bad in ("owner labels", "legacy batch items", "read-only reconciliation"):
            self.assertNotIn(bad, t)
        self.assertIn("étiquettes du propriétaire", t)
        self.assertRegex(t, r"Temps de calcul observé \d+(,\d+)? s")

    def test_financing_map_rule_is_french(self):
        _, t = self.page(f"/project/financing/map?pid={self.pid}&lang=fr")
        self.assertNotIn("every edge is a stored dependency", t)
        self.assertIn("chaque lien est une dépendance enregistrée", t)

    def test_funding_editor_units_and_choices_are_french_values_unchanged(self):
        h, t = self.page(f"/project/funding?pid={self.pid}&fpm=edit&lang=fr")
        self.assertIn('<option value="millions of shares" selected>millions d’actions</option>', h)    # the submitted unit code is unchanged
        self.assertIn('<option value="USD millions" selected>millions de USD</option>', h)
        self.assertNotIn(">no</option>", h); self.assertNotIn(">yes</option>", h); self.assertIn(">non</option>", h)
        self.assertIn(f"1{NB}234,5", t)
        he, _ = self.page(f"/project/funding?pid={self.pid}&fpm=edit&lang=en")
        self.assertIn("<option selected>USD millions</option>", he); self.assertIn("<option selected>millions of shares</option>", he)


class EngineFrench(_Served):
    """R0343-XL-ENGINE-FR: generated per request; the page is typeset, the record bytes are not."""

    def test_brief_page_typeset_and_brief_json_bytes_unchanged(self):
        from v9.delta import research_brief as RB
        for tid, co in (("ZZCP-T1", "ZZCP"), ("ZZNR-T1", "ZZNR")):
            h, t = self.page(f"/thesis/brief?company={co}&tid={tid}&v=1&lang=fr")
            self.assertIn(f"Date limite d’information{NB}:", t)
            self.assertNotIn("Date limite d'information :", t); self.assertNotIn("Fin de l'horizon", t)
            st, raw = self.go(f"/thesis/brief.json?company={co}&tid={tid}&v=1&lang=fr"); self.assertEqual(st, 200)
            b = json.loads(raw); again = RB.build(self.d, tid, 1)
            self.assertEqual(b["brief_digest"], again["brief_digest"])       # the composed record, digest included, is what the engine composes
            self.assertEqual([c["fr"] for c in b["claims"]], [c["fr"] for c in again["claims"]])
            self.assertIn("Date limite d'information : ", json.dumps(b, ensure_ascii=False))   # its bytes keep the earlier form
        _, t = self.page("/thesis/brief?company=ZZCP&tid=ZZCP-T1&v=1&lang=fr")
        self.assertIn("C’est un besoin de financement", t); self.assertIn(f"Fin de l’horizon{NB}:", t)

    def test_evidence_next_question_typeset_and_record_unchanged(self):
        _, t = self.page("/thesis/evidence?company=ZZNR&tid=ZZNR-T1&v=1&lang=fr")
        self.assertIn(f"permet-elle{NB}?", t); self.assertNotIn("permet-elle ?", t)
        st, raw = self.go("/thesis/evidence.json?company=ZZNR&tid=ZZNR-T1&v=1&lang=fr"); self.assertEqual(st, 200)
        self.assertIn("permet-elle ?", raw.decode("utf-8"))

    def test_statement_typeset_on_trace_and_rebase_preview(self):
        _, t = self.page("/thesis/trace?company=ZZNR&tid=ZZNR-T1&v=1&lang=fr")
        self.assertIn(f"ZZNR{NB}: la trésorerie disponible pour l’exploitation", t)
        from v9.delta import thesis_view as TV
        dg = TV.store_for(self.d).get("ZZNR-T1")["spec"]["case"]["digest"]
        _, t = self.page(f"/question/rebase?tid=ZZNR-T1&v=1&to={dg}&company=ZZNR&lang=fr")
        self.assertNotIn("the draft keeps its own inputs", t); self.assertIn("Le brouillon garde ses propres données", t)

    def test_rebase_refusal_is_french_with_status_and_next_action(self):
        h, t = self.page("/question/rebase?tid=ZZNR-T1&v=9&to=abc&company=ZZNR&lang=fr", 404)
        self.assertNotIn("no version 9", t); self.assertIn("aucune version 9", t); self.assertIn("Revenez à la page de liste", t)

    def test_stress_combination_limits_and_reasons_french(self):
        _, t = self.page("/stress?lang=fr")
        self.assertIn("rien n’est affirmé pour d’autres actions", t); self.assertNotIn("rien n'est affirmé pour d'autres", t)
        self.assertNotIn("shown separately, never as a cure", t); self.assertIn("présenté à part, jamais comme remède", t)
        _, te = self.page("/stress?lang=en")
        self.assertIn("shown separately, never as a cure", te)

    def test_question_problem_typeset(self):
        _, t = self.page("/question?company=ZZNR&tpl=FLOOR&thr=abc&lang=fr")
        self.assertIn("Indiquez le plancher en chiffres, dans l’unité du dossier.", t)
        _, te = self.page("/question?company=ZZNR&tpl=FLOOR&thr=abc&lang=en")
        self.assertIn("Enter the floor as a plain number in the case's unit.", te)


class GeneratedTypography(unittest.TestCase):
    def test_template_words_set_values_kept(self):
        from v9.delta import frtypo as F
        en = "capex: 0 — assumption: the company's note; ok"; fr = "capex : 0 — hypothèse : the company's note; ok"
        self.assertEqual(F.fr_generated(fr, en), f"capex{NB}: 0 — hypothèse{NB}: the company's note; ok")
        lab = "Trésorerie d'exploitation"                                  # a stored label inserted in the French sentence
        s = f"Quelle lecture de {lab} la source permet-elle ?"
        self.assertEqual(F.fr_generated(s, "Which reading of Operating cash does the source support?", (lab,)), f"Quelle lecture de {lab} la source permet-elle{NB}?")
        q = "Note : « Last Trade: d'accord »"
        self.assertEqual(F.fr_generated(q, "Note: « Last Trade: d'accord »"), f"Note{NB}: « Last Trade: d'accord »")
        self.assertEqual(F.fr_generated(F.fr_generated(s, None, (lab,)), None, (lab,)), F.fr_generated(s, None, (lab,)))     # idempotent

    def test_stored_strings_collects_values_only(self):
        from v9.delta import frtypo as F
        got = F.stored_strings({"a's": "x", "n": {"l": ["l'été", 3, None]}, "k": "no mark"})
        self.assertEqual(got, ("l'été",))


if __name__ == "__main__":
    unittest.main()


class ReferenceWording(unittest.TestCase):
    """IR43-S6-05: a mid-path '..' folder has its own reason; a cited name that only ends with an attached name says so (FICTIONAL names)."""

    def shown(self, text, attached, lang="en"):
        import html as _h
        from v9.delta import content_review as C, content_review_view as V
        body = {"texts": {"en": {"proposed": text}, "fr": {"proposed": ""}}, "sources": [{"document": attached, "sha256": "b" * 64}]}
        h = V._refs_html(lang, C.resolve_references(body), lambda sha: "/x")
        self.assertNotIn("data-open-cited", h)
        return _h.unescape(re.sub("<[^>]+>", "", h))

    def test_dot_folder_reason(self):
        t = self.shown("See a/../x/CLAIM_AUDIT.json.", "x/CLAIM_AUDIT.json")
        self.assertIn("'.' or '..' folder", t); self.assertNotIn("look-alike slash", t)
        self.assertIn("dossier « . » ou « .. »", self.shown("See a/../x/CLAIM_AUDIT.json.", "x/CLAIM_AUDIT.json", "fr"))

    def test_suffix_match_is_not_called_the_same_name(self):
        t = self.shown("See Q3–CLAIM_AUDIT.json.", "CLAIM_AUDIT.json")
        self.assertIn("only ends with the name of an attached source", t); self.assertNotIn("a source with this file name", t)
        t = self.shown("See FY2025∕CLAIM_AUDIT.json.", "CLAIM_AUDIT.json")
        self.assertIn("look-alike slash", t)
