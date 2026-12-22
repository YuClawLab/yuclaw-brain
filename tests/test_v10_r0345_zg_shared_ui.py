"""R03-45 zg — shared-UI repairs found by driving the essential customer journeys on an installed dev build in a real browser (EN/FR,
1280 and 375 px). Worker check (Claude), not independent. FICTIONAL practice workspace only (practice.init + seed_funding).
Expected outcomes: evidence_r0345_*/zg/EXPECTED/EXPECTED_ZG_SHARED_UI.json (written before the fixes).
  ZG-D02  a project's Sources page said "No cited document yet" although the project's saved citations cite a document;
  ZG-D03  "Ask a question" from a project: the company list had no way back, and the back link lost the language (English page);
  ZG-D04  a refused form (e.g. an amount that is not a number) did not say whether anything was saved (R03-39 W02 contract);
  ZG-D05  on an address that is no page, the language switch went to the desk instead of the same address."""
import html
import re
import tempfile
import pathlib
import unittest

try:
    import r0344_ya_helpers as H
except ImportError:
    from tests import r0344_ya_helpers as H

from v9.delta import desk as K, practice as PR, rproject as P

S0 = "676a0230dc3767266bd6b936e6b38f73acd7bf18ab6ba8f2ccbf51e76f11569c"; S1 = "6aa7600f65ad6b73903bedfc9b0e99ab331d87edd0ccc598f2ae2ef43a931536"


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); cls.o = PR.init(pathlib.Path(cls.tmp.name) / "ws"); cls.fund = PR.seed_funding(cls.o["root"])
        cls.d = K.Desk(cls.o["desk"]); cls.s = H.Served(cls.o["workspace"], cls.o["out"], cls.o["desk"])
        cls.empty = P.create(cls.d, name="Empty (FICTIONAL)", question="Nothing yet?")["id"]

    @classmethod
    def tearDownClass(cls):
        cls.s.close(); cls.tmp.cleanup()

    def get(self, path, **q):
        return self.s.req(path, None, **q)


class SourcesListCitedDocuments(Base):
    def test_f15_project_lists_the_document_its_citations_cite(self):
        pid = self.fund["F15"]["project"]
        for lang in ("en", "fr"):
            st, h, _ = self.get("/project/sources", pid=pid, lang=lang)
            self.assertEqual(st, 200)
            self.assertIn(html.escape(f"/project/doc?pid={pid}&sha={S0}&lang={lang}"), h, lang)
            self.assertNotIn(f"sha={S1}", h)
            self.assertNotIn("No cited document yet", h); self.assertNotIn("Aucun document cité", h)

    def test_project_without_citations_unchanged(self):
        st, h, _ = self.get("/project/sources", pid=self.empty, lang="en")
        self.assertEqual(st, 200); self.assertIn("No cited document yet", h)


class AskFromProjectKeepsTheWayBack(Base):
    def test_company_list_links_back_to_the_project_in_its_language(self):
        for lang in ("en", "fr"):
            st, h, _ = self.get("/question", pid=self.empty, back=f"/project?pid={self.empty}", lang=lang)
            self.assertEqual(st, 200)
            self.assertIn(f'href="/project?pid={self.empty}&amp;lang={lang}"', h, lang)

    def test_back_link_after_choosing_a_company_keeps_the_language(self):
        st, h, _ = self.get("/question", company="ZZNR", pid=self.empty, back=f"/project?pid={self.empty}", lang="fr")
        self.assertEqual(st, 200)
        self.assertIn(f'href="/project?pid={self.empty}&amp;lang=fr"', h)
        self.assertNotIn(f'href="/project?pid={self.empty}"', h)

    def test_back_value_that_already_has_a_language_is_kept(self):
        st, h, _ = self.get("/question", company="ZZNR", back="/company?company=ZZNR&lang=fr", lang="fr")
        self.assertIn('href="/company?company=ZZNR&amp;lang=fr"', h)


class RefusedFormSaysWhetherAnythingWasSaved(Base):
    def test_calendar_amount_not_a_number_en_fr(self):
        pid = self.fund["F"]["project"]
        for lang, want in (("en", "No. Nothing was saved: the workspace files are as they were before this request."),
                           ("fr", "Non. Rien n’a été enregistré : les fichiers de l’espace sont tels qu’avant cette demande.")):
            before = H.tree(self.o["root"])
            st, h, _ = self.s.req(f"/project/calendar/new?lang={lang}", {"pid": pid, "label": "bad", "currency": "CAD", "unit": "CAD millions", "opening": "abc"})
            self.assertEqual(st, 409, lang)
            self.assertIn('data-refusal="CALENDAR_INPUT"', h)
            self.assertEqual(h.count("data-saved"), 1, lang); self.assertIn(want, H.text(h), lang)
            self.assertEqual(H.changed(before, H.tree(self.o["root"])), [])

    def test_get_refusal_pages_unchanged(self):
        st, h, _ = self.get("/project", pid="PJ-404", lang="en")
        self.assertEqual(st, 404); self.assertNotIn("data-saved", h)


class UnknownAddressSwitchesInPlace(Base):
    def test_switch_goes_to_the_same_address(self):
        for lang, other in (("en", "fr"), ("fr", "en")):
            st, h, _ = self.get("/no/such/page", lang=lang)
            self.assertEqual(st, 404)
            self.assertIn(f'href="/no/such/page?lang={other}" lang="{other}"', h)

    def test_odd_paths_still_switch_to_the_desk(self):
        for path in ("/a%22b", "/a;b", "/" + "x" * 200):
            st, h, _ = self.get(path, lang="en")
            self.assertEqual(st, 404, path)
            self.assertIn('href="/desk?lang=fr" lang="fr"', h, path)

    def test_never_a_link_to_another_host(self):
        st, h, _ = self.get("//example.invalid/x", lang="en")              # the server reads it as the local path /example.invalid/x
        self.assertEqual(st, 404); self.assertNotIn('href="//', h)


class CiteSaysWhyNoCellCanBeProposed(Base):
    """ZG-D06: a project whose question cites a document by quote only was told 'No question in this project cites this document'."""
    def test_quote_only_citation_is_named_with_its_evidence_link(self):
        pj = P.create(self.d, name="Cite (FICTIONAL)", question="Which cell?"); pid = P.add_member(self.d, pj, {"kind": "QUESTION", "id": "ZZNR-T1", "rev": 1})["id"]
        doc = "7ff3868372a1adedadffa265204532a93accc4f51e6bfc843add200302daf7bc"; before = H.tree(self.o["root"])
        for lang, want in (("en", "ZZNR-T1 v1 cites this document by its words only, without a fact identifier"),
                           ("fr", "ZZNR-T1 v1 cite ce document par ses mots seulement, sans identifiant de fait\u00a0;")):
            st, h, _ = self.get("/project/cite", pid=pid, sha=doc, t="0", r="1", c="1", lang=lang)
            self.assertEqual(st, 200); self.assertIn(want, H.text(h), lang)
            self.assertNotIn('data-no-citations="1"', h)
            self.assertIn(html.escape(f"/thesis/evidence?company=ZZNR&tid=ZZNR-T1&v=1&lang={lang}"), h)
        self.assertEqual(H.changed(before, H.tree(self.o["root"])), [])

    def test_document_no_question_cites_keeps_the_sentence(self):
        doc = "7ff3868372a1adedadffa265204532a93accc4f51e6bfc843add200302daf7bc"
        st, h, _ = self.get("/project/cite", pid=self.empty, sha=doc, t="0", r="1", c="1", lang="en")
        self.assertIn('data-no-citations="1"', h); self.assertNotIn("data-quote-only-citations", h)


class CompanyPageLinksItsSavedQuestions(Base):
    """ZG-D07 (first use: desk -> company -> its question): the company page named its saved question only as text."""
    def test_links_en_fr(self):
        before = H.tree(self.o["root"])
        for lang, head in (("en", "Saved questions for this company"), ("fr", "Questions enregistrées pour cette société")):
            st, h, _ = self.get("/company", company="ZZNR", lang=lang)
            self.assertEqual(st, 200); self.assertIn(head, H.text(h))
            self.assertIn(f'href="/thesis?company=ZZNR&amp;tid=ZZNR-T1&amp;v=1&amp;lang={lang}"', h)
            self.assertIn(f'href="/question?company=ZZNR&amp;back=%2Fcompany%3Fcompany%3DZZNR%26lang%3D{lang}&amp;lang={lang}"', h)
        self.assertEqual(H.changed(before, H.tree(self.o["root"])), [])


class SourcesSayWhichVersionIsCited(unittest.TestCase):
    """ZG-D08 (practice-init --question-journey): three archived versions of one address were listed alike under the question's id."""
    def test_only_the_cited_version_says_cited(self):
        from v9.delta import cite_view as CV
        with tempfile.TemporaryDirectory() as t:
            o = PR.init(pathlib.Path(t) / "ws", f15_whole_units=True); d = K.Desk(o["desk"])
            f = PR.seed_f15(d, o["root"], with_question=True, whole_units=True); pid = f["project"]
            P.add_member(d, P.get(d, pid), {"kind": "QUESTION", "id": "ZZFX-T1", "rev": 1})
            cited = {c[4]["sha256"] for c in CV.citations(d, P.get(d, pid))}
            self.assertEqual(len(cited), 1)
            srv = H.Served(o["workspace"], o["out"], o["desk"])
            try:
                for lang, yes, other in (("en", "cited by ZZFX-T1 v1", "same address, another version"), ("fr", "cité par ZZFX-T1 v1", "même adresse, autre version")):
                    st, h, _ = srv.req("/project/sources", None, pid=pid, lang=lang)
                    rows = re.findall(r'<tr><th scope="row"><a href="/project/doc\?pid=[^"]*?sha=([0-9a-f]{64})[^"]*">[^<]*</a></th><td>([^<]*)</td></tr>', h)
                    self.assertGreaterEqual(len(rows), 2, lang)
                    marked = [sha for sha, why in rows if html.unescape(why) == yes]
                    self.assertEqual(marked, list(cited), lang)
                    self.assertEqual(rows[0][0], marked[0], lang)                     # the cited version first
                    self.assertTrue(all(html.unescape(why).startswith(other) for sha, why in rows if sha not in cited), lang)
            finally:
                srv.close()


class OneTopLevelHeading(Base):
    """ZG-D09: views that repeated the page title as a second h1 inside main."""
    def test_pages_have_one_h1(self):
        pid = self.fund["F"]["project"]; f15 = self.fund["F15"]["project"]
        for path, q in (("/project/cite", {"pid": f15}), ("/project/funding/compare", {"pid": pid}), ("/project/funding/recovery", {"pid": pid}), ("/project/fork", {"pid": pid}),
                        ("/project/etf", {"pid": self.fund["E"]["project"]}), ("/project/revisions", {"pid": f15}), ("/project/wbfund", {"pid": self.fund["W"]["project"]}), ("/desk", {})):
            for lang in ("en", "fr"):
                st, h, _ = self.get(path, lang=lang, **q)
                self.assertEqual(st, 200, path)
                self.assertEqual(len(re.findall(r"<h1[\s>]", h)), 1, (path, lang))
        st, h, _ = self.get("/project/cite", pid=f15, lang="en")
        self.assertIn("<h1>Propose a citation from an archived cell</h1>", h)


class RefusedCalendarFormKeepsWhatWasTyped(Base):
    """ZG-D10 (journey i): the refused 'New payment calendar' form came back empty, before and after the language switch."""
    def form_values(self, h):
        m = re.search(r'<form[^>]*action="/project/calendar/new[^"]*"[^>]*>(.*?)</form>', h, re.S)
        return {k: html.unescape(v) for k, v in re.findall(r'<input name="(label|currency|unit|opening)"(?: value="([^"]*)")?', m.group(1))}

    def test_refused_then_switched_en_fr(self):
        pid = self.fund["F"]["project"]; typed = {"label": "keep-me-zg <&>", "currency": "CAD", "unit": "CAD millions", "opening": "abc"}
        for lang, other in (("en", "fr"), ("fr", "en")):
            before = H.tree(self.o["root"])
            st, h, _ = self.s.req(f"/project/calendar/new?lang={lang}", dict(typed, pid=pid))
            self.assertEqual(st, 409); self.assertEqual(self.form_values(h), typed, lang)
            sw = re.search(r'<form[^>]*data-lang-switch="POST">(.*?)</form>', h, re.S).group(1)
            carried = {k: html.unescape(v) for k, v in re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)"', sw)}
            self.assertEqual(carried["to"], "/project/calendar")
            st, h2, _ = self.s.req(f"/lang/switch?lang={other}", carried)
            self.assertEqual(st, 200); self.assertIn(f'<html lang="{other}"', h2); self.assertEqual(self.form_values(h2), typed, lang)
            self.assertEqual(H.changed(before, H.tree(self.o["root"])), [])

    def test_plain_page_keeps_its_defaults(self):
        st, h, _ = self.get("/project/calendar", pid=self.empty, lang="en")
        self.assertEqual(self.form_values(h), {"label": "", "currency": "CAD", "unit": "CAD millions", "opening": ""})


class TableLinksWrapOnSmallScreens(Base):
    """ZG-D15: at 375 px a long address in a table cell pushed the next column off-screen (Sources 'why' column at x=446 > 375).
    Measured in a real browser (evidence zg/observed/ZG-D15_table_links_375.json); here: the shared style lets a link in a cell wrap."""
    def test_cell_links_may_wrap(self):
        st, h, _ = self.get("/project/sources", pid=self.fund["F15"]["project"], lang="en")
        css = re.search(r"<style>(.*?)</style>", h, re.S).group(1)
        rules = [sel for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css) if "overflow-wrap:anywhere" in body]
        sels = {x.strip() for sel in rules for x in sel.split(",")}
        self.assertIn("td a", sels); self.assertIn("th a", sels)


if __name__ == "__main__":
    unittest.main()
