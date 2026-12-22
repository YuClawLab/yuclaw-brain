"""R03-48 worker wj (order s21, s27, s28, s34): defects a customer hit on the connected route, found by walking it in a real browser
(Claude worker check on Linux; not independent). Practice workspace only (fictional ZZNR / ZZFX), throwaway temp folders.

  R0348-WJ-CUTOFF-01     an impossible cutoff date (2026-02-30) was saved as a project's information cutoff
  R0348-WJ-PROJ-BLANK-01 a project without records said "No projects yet." under "Records in this project"
  R0348-WJ-QSAVE-01      a question saved from a project opened with no save confirmation and no way back to the project
  R0348-WJ-QNAME-01      the typed short name of a question travelled in the GET address of the preview (browser history, logs)
  R0348-WJ-NAVV-01       section links of a pinned page (priority, trace) dropped the version, so "Thesis" opened the latest version
  R0348-WJ-TITLE-01      refusal pages were titled "YUCLAW — YUCLAW"
  R0348-WJ-EVID-01       the evidence page showed a per-period input as JSON ({"2027": "0"}) and an input id (interest_override)
  R0348-WJ-SRC-01        "open the passage" from the evidence page opened the source with "no quotation is stored" while the evidence
                         page said the passage was located (the link dropped the quote whenever a fact id was present)
  R0348-WJ-QINPUT-01     the question preview listed engine input paths (capex.2027, opening_usable_cash) as the input names
  R0348-WJ-PKG-01        the package "source status at export" listed codes (LISTED_OBLIGATIONS_COVERED, DUE: SUPPORTED)
  R0348-WJ-TRACEFX-01    the restricted-cash example showed identifiers (project_cash, corporate_debt, PAYMENTS_FIRST)
  R0348-WJ-CMP-01        project comparison opened without a choice said "no draft research record" (an empty id)
  R0348-WJ-FORKNAME-01   the typed name of a forked project travelled in the GET address of the fork preview
  R0348-WJ-PRIOFR-01     the French priority example showed its question and model in English ("value of x", "margin = x + y − 100"), engine
                         input paths as the dependency, and limit phrases without a capital letter
  R0348-WJ-TORN-01       a research history whose last save was cut off listed "No projects yet." with no word about the interrupted save
Expected strings are written here; nothing is computed by product code to make an expectation."""
import html as _html
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

from v9.delta import desk as K, pcheck as CK, practice as PR, project_view2 as PV2, research as R, rproject as P, thesis_view as TV
from v9.delta.contracts import DeltaRefusal
from v9.delta.web import DeltaServer

BASE = {"company": "ZZNR", "cutoff": "2026-12-31T23:59:59Z", "base": "ZZNR-T1.v1", "tpl": "FLOOR", "from": "2027", "through": "2027", "op": ">=", "thr": "10"}


class _NR(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def visible(h):
    h = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", h); h = re.sub(r"(?is)<details\b.*?</details>", " ", h)
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"(?s)<[^>]+>", " ", h)))


class _Server(unittest.TestCase):
    whole = False

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(cls.tmp.name) / "p", f15_whole_units=cls.whole); cls.desk = K.Desk(o["desk"]); cls.o = o
        if cls.whole:
            cls.f15 = PR.seed_f15(cls.desk, o["root"], with_question=True, whole_units=True)
        cls.srv = DeltaServer(pathlib.Path(o["workspace"]), pathlib.Path(o["out"]), port=0, desk_dir=pathlib.Path(o["desk"]))
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start(); cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        cls.op = urllib.request.build_opener(_NR)

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def req(self, path, data=None):
        try:
            with self.op.open(urllib.request.Request(self.base + path, data=urllib.parse.urlencode(data).encode() if data is not None else None), timeout=60) as r:
                return r.status, r.read().decode(), dict(r.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode(), dict(e.headers)

    def csrf(self):
        return re.search(r'name="csrf" value="([^"]+)"', self.req("/projects?lang=en")[1]).group(1)


class ProjectsAndQuestions(_Server):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.case = TV.store_for(cls.desk).get("ZZNR-T1", 1)["spec"]["case"]["digest"]

    # ---- R0348-WJ-CUTOFF-01
    def test_impossible_cutoff_refused(self):
        for bad in ("2026-02-30", "2026-13-01", "2025-02-29"):
            with self.assertRaises(DeltaRefusal) as cm:
                P.create(self.desk, name="x", question="q", cutoff=bad)
            self.assertEqual(cm.exception.code, "PROJECT_INPUT")
        self.assertEqual(P.create(self.desk, name="leap", question="q", cutoff="2024-02-29")["body"]["cutoff"], "2024-02-29")
        rec = P.create(self.desk, name="meta", question="q")
        with self.assertRaises(DeltaRefusal):
            P.set_meta(self.desk, rec, cutoff="2026-04-31")
        n = len(P.current(self.desk))
        st, h, _ = self.req("/projects/create?lang=fr", {"csrf": self.csrf(), "name": "Projet d’essai (FICTIF)", "question": "Quelle marge ?", "cutoff": "2026-02-30"})
        self.assertIn(st, (400, 409)); self.assertEqual(len(P.current(self.desk)), n)
        self.assertIn("Projet d’essai (FICTIF)", _html.unescape(h))                     # what was typed is kept on the refused form

    # ---- R0348-WJ-PROJ-BLANK-01
    def test_project_without_records_says_so(self):
        pid = P.create(self.desk, name="Blank (FICTIONAL)", question="q")["id"]
        for lang, want in (("en", "No records in this project yet."), ("fr", "Aucun enregistrement dans ce projet pour l’instant.")):
            st, h, _ = self.req(f"/project?pid={pid}&lang={lang}"); h = _html.unescape(h)
            self.assertEqual(st, 200); self.assertIn('data-members="0"', h); self.assertIn(want, h)
            self.assertNotIn("No projects yet.", h); self.assertNotIn("Aucun projet pour l'instant.", h)

    def _preview(self, **extra):
        st, h, _ = self.req("/question?" + urllib.parse.urlencode(dict(BASE, case=self.case, lang="en", **extra)))
        self.assertEqual(st, 200)
        m = re.search(r'(?s)<form method="post" action="/question/save[^"]*">(.*?)</form>', h); self.assertIsNotNone(m)
        return h, m.group(1), {k: _html.unescape(v) for k, v in re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)"', m.group(1))}

    # ---- R0348-WJ-QNAME-01
    def test_short_name_is_asked_in_the_post_form_only(self):
        h, save_form, hv = self._preview()
        get_form = re.search(r'(?s)<form method="(?:get|post)" action="/question(?:\?lang=\w+)?">(.*?)</form>', h).group(1)   # R03-51 xp: the builder form is POST now
        self.assertNotIn('name="name"', get_form)                                     # the builder form never carries the typed name
        self.assertIn('<input id="f-name" name="name" value=""', save_form)            # a visible, labelled field of the POST form
        self.assertIn('<label for="f-name">Short name for this draft</label>', save_form)
        self.assertNotIn("name", hv)
        hv["name"] = "Nom typé « ZZNR » (FICTIF)"; hv["csrf"] = self.csrf()
        st, _, hd = self.req("/question/save?lang=en", hv); self.assertEqual(st, 303)
        self.assertNotIn("FICTIF", hd["Location"])
        tid = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(hd["Location"]).query))["tid"]
        self.assertEqual(TV.store_for(self.desk).get(tid)["spec"]["question"]["en"], "Nom typé « ZZNR » (FICTIF)")

    # ---- R0348-WJ-QSAVE-01
    def test_saved_question_confirms_and_links_back_to_its_project(self):
        pid = P.create(self.desk, name="Saved-from project (FICTIONAL)", question="floor?")["id"]
        _, _, hv = self._preview(pid=pid, thr="11"); hv["csrf"] = self.csrf()
        st, _, hd = self.req("/question/save?lang=fr", hv); self.assertEqual(st, 303)
        qs = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(hd["Location"]).query)); self.assertEqual((qs["saved"], qs["pid"], qs["lang"]), ("1", pid, "fr"))
        st, h, _ = self.req(hd["Location"]); h = _html.unescape(h)
        self.assertEqual(st, 200)
        self.assertIn(f'data-saved-question="{qs["tid"]}@1" data-saved-kind="NEW"', h)
        self.assertIn(f"Enregistré : {qs['tid']} v1 est un brouillon.", h)
        self.assertIn("Il fait partie du projet « Saved-from project (FICTIONAL) ».", h)
        self.assertIn(f'<a data-back-project="{pid}" href="/project?pid={pid}&lang=fr">Retour au projet</a>', h)
        st, _, hd2 = self.req("/question/save?lang=en", hv); self.assertEqual(st, 303)      # the same form again: the same draft, said so
        qs2 = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(hd2["Location"]).query)); self.assertEqual((qs2["tid"], qs2["v"], qs2["saved"]), (qs["tid"], "1", "same"))
        st, h, _ = self.req(hd2["Location"]); self.assertIn('data-saved-kind="RESENT"', h); self.assertIn("Nothing new was written.", _html.unescape(h))
        mem = [m for m in P.get(self.desk, pid)["body"]["members"] if m["kind"] == "QUESTION"]; self.assertEqual(len(mem), 1)
        other = P.create(self.desk, name="Other (FICTIONAL)", question="q")["id"]                # a link naming a project the question is not in
        st, h, _ = self.req(f"/thesis?company=ZZNR&tid={qs['tid']}&v=1&pid={other}&lang=en"); h = _html.unescape(h)
        self.assertNotIn("It is in the project", h); self.assertIn("This version is not in the project the link names", h)

    # ---- R0348-WJ-QINPUT-01
    def test_preview_names_inputs_in_words(self):
        h, _, _ = self._preview()
        t = visible(h)
        self.assertIn("Capital spending 2027", t); self.assertIn('data-input-path="capex.2027"', h)
        for raw in ("capex.2027", "opening_usable_cash", "operating_cash.2027"):
            self.assertNotIn(raw, t)

    # ---- R0348-WJ-NAVV-01
    def test_section_links_keep_the_pinned_version(self):
        self.assertEqual(K.keep({"company": "ZZNR", "tid": "ZZNR-T1", "v": 1, "flag": True}), {"company": "ZZNR", "tid": "ZZNR-T1", "v": "1"})
        for path in ("/thesis/priority", "/thesis/trace"):
            st, h, _ = self.req(f"{path}?company=ZZNR&tid=ZZNR-T1&v=1&lang=en"); self.assertEqual(st, 200)
            nav = re.search(r"(?s)<nav[^>]*>(.*?)</nav>", h).group(1)
            self.assertIn('href="/thesis?company=ZZNR&amp;tid=ZZNR-T1&amp;v=1&amp;lang=en"', nav, path)

    # ---- R0348-WJ-TITLE-01
    def test_refusal_pages_have_a_title(self):
        for path, lang, status, title in (("/thesis?company=ZZNR&tid=ZZNR-T1&v=abc", "en", 400, "This page cannot be shown — YUCLAW"),
                                          ("/thesis?company=ZZNR&tid=ZZNR-T1&v=99", "fr", 404, "Cette page ne peut pas être affichée — YUCLAW"),
                                          ("/project?pid=PJ-999", "en", 404, "This page cannot be shown — YUCLAW")):
            st, h, _ = self.req(f"{path}&lang={lang}")
            self.assertEqual(st, status); self.assertIn(f"<title>{title}</title>", h); self.assertIn('role="alert"', h)
        st, h, _ = self.req("/projects?lang=en"); self.assertIn("<title>Research projects — YUCLAW</title>", h)     # ordinary pages unchanged

    # ---- R0348-WJ-TRACEFX-01
    def test_restricted_cash_example_in_words(self):
        for lang, words in (("en", ("restricted project cash", "corporate debt payment", "payments before receipts on the same day")),
                            ("fr", ("trésorerie de projet affectée", "paiement de la dette de la société", "paiements avant encaissements le même jour"))):
            st, h, _ = self.req(f"/thesis/trace?fixture=base&lang={lang}"); t = visible(h); self.assertEqual(st, 200)
            for w_ in words:
                self.assertIn(w_, t)
            for raw in ("project_cash", "project_spend", "corporate_debt", "PAYMENTS_FIRST"):
                self.assertNotIn(raw, t)
            self.assertIn('data-order="PAYMENTS_FIRST"', h)

    # ---- R0348-WJ-CMP-01
    def test_compare_without_a_choice_says_what_to_choose(self):
        pid = P.create(self.desk, name="Compare (FICTIONAL)", question="q")["id"]
        for lang, want in (("en", "Choose two saved checkpoints of this project"), ("fr", "Choisissez deux points de contrôle enregistrés de ce projet")):
            st, h, _ = self.req(f"/project/compare?pid={pid}&lang={lang}"); h = _html.unescape(h)
            self.assertEqual(st, 200); self.assertIn('data-compare-needs="CHOOSE_TWO"', h); self.assertIn(want, h)
            self.assertIn(f'href="/project/checkpoints?pid={pid}&lang={lang}"', h); self.assertNotIn("no draft research record", h)


class EvidenceToSource(_Server):
    whole = True

    # ---- R0348-WJ-EVID-01 and R0348-WJ-SRC-01
    def test_evidence_values_and_the_passage_link(self):
        st, h, _ = self.req("/thesis/evidence?company=ZZFX&tid=ZZFX-T1&v=1&lang=fr"); self.assertEqual(st, 200); t = visible(h)
        self.assertNotIn('{"2027"', t); self.assertIn("2027 : 0", _html.unescape(h)); self.assertNotIn("interest_override", t)
        st, h, _ = self.req("/thesis/evidence?company=ZZFX&tid=ZZFX-T1&v=1&lang=en"); self.assertNotIn('{"2027"', visible(h)); self.assertIn("2027: 0", visible(h))
        links = [_html.unescape(u) for u in re.findall(r'href="(/source\?[^"]+)"', h)]
        self.assertTrue(links)
        due = next(u for u in links if "payment-due" in u)
        self.assertEqual(dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(due).query))["q"], "Payment due")
        st, s, _ = self.req(due); self.assertEqual(st, 200); s = _html.unescape(s)
        self.assertNotIn("No quotation is stored for this reference", s)
        self.assertIn("Exact match", s)


class ForkPreviewPosts(_Server):
    # ---- R0348-WJ-FORKNAME-01 (s21: form values never in query strings; s28: fork, retry, safe repeated submission)
    def test_fork_name_never_in_an_address_and_saving_twice_forks_once(self):
        PR.seed_f15(self.desk, self.o["root"]); ck, _ = CK.checkpoint_and_attach(self.desk, P.get(self.desk, "PJ-1"), note="fictional origin")
        st, h, _ = self.req("/project/fork?pid=PJ-1&lang=fr"); self.assertEqual(st, 200)
        self.assertNotIn('<form method="get" action="/project/fork">', h); self.assertIn('<form method="post" action="/project/fork/preview?lang=fr">', h)
        name = "Bifurcation d’essai « Ω » (FICTIF)"
        st, h, _ = self.req("/project/fork/preview?lang=fr", {"csrf": self.csrf(), "pid": "PJ-1", "ck": ck["id"], "name": name, "go": "1"}); h = _html.unescape(h)
        self.assertEqual(st, 200); self.assertIn('data-fork-state="READY"', h); self.assertIn(name, h)
        self.assertNotIn(urllib.parse.quote_plus(name), h); self.assertNotIn(urllib.parse.quote(name), h)          # not in any link of the page
        f = {k: _html.unescape(v) for k, v in re.findall(r'name="([^"]+)" value="([^"]*)"', re.search(r'(?s)<form method="post" action="/project/fork/save[^"]*">(.*?)</form>', h).group(1))}
        n0 = len(R.ResearchStore(self.desk.root).records())
        st1, _, h1 = self.req("/project/fork/save?lang=fr", f); n1 = len(R.ResearchStore(self.desk.root).records())
        st2, _, h2 = self.req("/project/fork/save?lang=fr", f); n2 = len(R.ResearchStore(self.desk.root).records())
        self.assertEqual((st1, st2), (303, 303)); self.assertEqual(h1["Location"], h2["Location"]); self.assertGreater(n1, n0); self.assertEqual(n2, n1)
        self.assertNotIn("FICTIF", h1["Location"]); self.assertEqual([p_["name"] for p_ in P.current(self.desk)].count(name), 1)


class PriorityFrench(_Server):
    # ---- R0348-WJ-PRIOFR-01 (order s27: residual English engine text on French priority detail screens, records unchanged)
    def test_priority_example_in_french(self):
        st, h, _ = self.req("/thesis/priority?fixture=interaction&lang=fr"); self.assertEqual(st, 200); t = visible(h)
        for w_ in ("valeur de x", "valeur de y", "Dépend de : marge = x + y − 100", "Ordre des catégories, puis égalités.", "Exhaustif seulement sur les affectations testées listées"):
            self.assertIn(w_, t)
        for en in ("value of x", "margin = x + y"):
            self.assertNotIn(en, t)
        st, h, _ = self.req("/thesis/priority?fixture=interaction&lang=en"); t = visible(h)
        self.assertIn("value of x", t); self.assertIn("Category order, then ties.", t)
        from v9.delta import priority as PRI
        qs, _ev = PRI.fixture_interaction(); self.assertEqual(qs[0]["text"], "value of x")            # the stored/analysed text keeps its English bytes


class TornHistory(_Server):
    # ---- R0348-WJ-TORN-01 (order s28: an interrupted write must not read as an empty history without saying so)
    def test_interrupted_last_save_is_said(self):
        P.create(self.desk, name="Only project (FICTIONAL)", question="q")
        hist = pathlib.Path(self.o["desk"]) / "review" / "research.jsonl"; whole = hist.read_bytes()
        hist.write_bytes(whole[:-40])                                                    # the only record, cut 40 bytes before its end
        try:
            for lang, want in (("en", "The last save to this workspace’s research history was interrupted"), ("fr", "Le dernier enregistrement dans l’historique de recherche de cet espace a été interrompu")):
                st, h, _ = self.req(f"/projects?lang={lang}"); h = _html.unescape(h)
                self.assertEqual(st, 200); self.assertIn(want, h); self.assertIn(f'data-interrupted-save="{len(whole) - 40}"', h)
            self.assertEqual(hist.read_bytes(), whole[:-40])                              # reading changed nothing
        finally:
            hist.write_bytes(whole)
        st, h, _ = self.req("/projects?lang=en"); self.assertNotIn("data-interrupted-save", h)


class PackageStatusWords(unittest.TestCase):
    # ---- R0348-WJ-PKG-01 (renderer only; the report shape is the stored one)
    def test_codes_in_words_kept_as_data(self):
        rep = {"source_status_at_export": {"observation": {"checked_at": "2026-12-15T00:00:00+00:00", "rows": [
            {"plan": "FP-1@1", "claim": "LISTED_OBLIGATIONS_COVERED", "contexts": [{"item": "DUE", "state": "SUPPORTED"}, {"item": "FEE", "state": "SOURCE_CHANGED"}]},
            {"plan": "FP-2@1", "claim": "NOT_SHOWN", "contexts": []}]}}}
        en = _html.unescape(PV2.package_source_status("en", rep)); fr = _html.unescape(PV2.package_source_status("fr", rep))
        self.assertIn("FP-1@1 — listed obligations covered — DUE: supported by the source, FEE: the source changed after this was saved", en)
        self.assertIn("FP-2@1 — not shown — No citations", en)
        self.assertIn("FP-1@1 — obligations listées couvertes — DUE : étayé par la source, FEE : la source a changé depuis l’enregistrement", fr)
        self.assertIn('data-claim="LISTED_OBLIGATIONS_COVERED" data-states="DUE:SUPPORTED,FEE:SOURCE_CHANGED"', en)
        for raw in ("LISTED_OBLIGATIONS_COVERED —", ": SUPPORTED", "SOURCE_CHANGED<"):
            self.assertNotIn(raw, re.sub(r'data-[a-z-]+="[^"]*"', "", en))


if __name__ == "__main__":
    unittest.main()
