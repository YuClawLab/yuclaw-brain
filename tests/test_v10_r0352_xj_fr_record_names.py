"""R03-52 xj (worker-authored; developer evidence by Claude, not independent). R0352-XJ-CCNAME-01 (MASTER s4 "Correct what customers see"
item 2 "inherited English generated titles such as Citation context"; s17 rows cite_cell / cite_saved / cite_saved_again FN-52,
cite_check_preview FN-53; NF-R0351-01).

Found by the installed-app journey (R03-51 lead/journeys_6e4d5347; DOM in W/before_bc0b96a6/pages/N51_fr_1280_015_cite_cell.html and
_017_cite_saved.html): French pages show the stored, product-generated English record name of a citation-context association:
  /project/cite?lang=fr   'Associations déjà enregistrées pour cette cellule' > li: 'Citation context: Payment due (fictional S0) (v1) — …'
  /thesis/context?lang=fr section[data-reopened] h2: 'Citation context: fact:ZZFX:payment-due (fictional) (table 0, row 1, column 1) (v1)'
Classification: a stored generated label (the product writes the name in English at save time; no form lets a customer type it).

Expected (by hand): the French page shows 'Contexte source : <value>' (the product's own French term for this record, U+00A0 before ':'),
'(tableau t, ligne r, colonne c)'; the value part keeps its bytes; the stored record name is unchanged; English pages unchanged."""
import html as _html
import json
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

from v9.delta import citectx as CX, desk as K, practice as PR, research as R
from v9.delta.web import DeltaServer

NB = " "


class NameMapping(unittest.TestCase):
    def test_generated_names(self):
        self.assertEqual(CX.display_name("Citation context: fact:ZZFX:payment-due (fictional) (table 0, row 1, column 1)", "fr"),
                         "Contexte source" + NB + ": fact:ZZFX:payment-due (fictional) (tableau 0, ligne 1, colonne 1)")
        self.assertEqual(CX.display_name("Citation context: Payment due (fictional S0)", "fr"), "Contexte source" + NB + ": Payment due (fictional S0)")
        self.assertEqual(CX.display_name("Citation context (revised source): fact:A:b", "fr"), "Contexte source (source révisée)" + NB + ": fact:A:b")
        self.assertEqual(CX.display_name("Citation context (fictional F6 cell)", "fr"), "Contexte source (fictional F6 cell)")
        self.assertEqual(CX.display_name("Context of fact:A:b", "fr"), "Contexte de fact:A:b")

    def test_english_and_other_names_unchanged(self):
        n = "Citation context: fact:ZZFX:payment-due (fictional) (table 0, row 1, column 1)"
        self.assertEqual(CX.display_name(n, "en"), n)
        for other in ("Trésorerie « N51 » d’essai (FICTIF)", "citation context: lower case", "Citation context:", None):
            self.assertEqual(CX.display_name(other, "fr"), other)


class _NR(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def vis(h):
    return re.sub(r"[ \t\r\n]+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style|code|pre)\b.*?</\1>", " ", h))))     # U+00A0 kept (\s would match it)


class FrenchPages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(cls.tmp.name) / "p", f15_whole_units=True)
        cls.d = K.Desk(o["desk"]); cls.f = PR.seed_f15(cls.d, o["root"], with_question=True, whole_units=True)
        cls.srv = DeltaServer(pathlib.Path(o["workspace"]), pathlib.Path(o["out"]), port=0, desk_dir=pathlib.Path(o["desk"]))
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start(); cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        cls.op = urllib.request.build_opener(_NR, urllib.request.ProxyHandler({}))
        cls.cc = [r for r in R.ResearchStore(cls.d.root).current("CITATION_CONTEXT") if r["name"].startswith("Citation context: ")]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def get(self, path):
        try:
            with self.op.open(self.base + path, timeout=60) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()

    def test_cite_page_saved_associations_in_french(self):
        self.assertTrue(self.cc, "the practice workspace has a generated citation-context name")
        rec = self.cc[0]; loc = rec["body"]["locator"]; raw = R.ResearchStore(self.d.root).get(rec["id"])["name"]
        q = {"pid": rec["body"].get("project") or "", "sha": loc["doc_sha256"], "t": loc["table"], "r": loc["row"], "c": loc["col"]}
        for lang, want, bad in (("fr", "Contexte source" + NB + ": ", "Citation context: "), ("en", "Citation context: ", "Contexte source")):
            with self.subTest(lang=lang):
                st, h = self.get("/project/cite?" + urllib.parse.urlencode(dict(q, lang=lang))); self.assertEqual(st, 200, h[:300])
                li = re.search(r'(?s)<li data-saved-assoc="' + re.escape(rec["id"]) + r'"[^>]*>(.*?)</li>', h)
                self.assertIsNotNone(li, "the saved association is listed")
                t = vis(li.group(1)); self.assertIn(want, t); self.assertNotIn(bad, t)
                self.assertIn(raw.split(": ", 1)[1], t)                                      # the value part keeps its bytes
        self.assertEqual(R.ResearchStore(self.d.root).get(rec["id"])["name"], raw)        # the stored name is unchanged

    def test_context_page_heading_in_french(self):
        # a synthetic association of the practice's SAVED question, named the way cite_view names a cell association (throwaway workspace)
        import copy
        rec = self.cc[0]; q_ = self.f["Q"]; body = copy.deepcopy(rec["body"]); body["question"] = dict(body["question"], tid=q_["question"]["tid"], version=q_["question"]["version"])
        name = "Citation context: fact:ZZFX:payment-due (fictional) (table 0, row 1, column 1)"
        new = R.ResearchStore(self.d.root).save("CITATION_CONTEXT", body, name=name)
        for lang, want in (("fr", "Contexte source" + NB + ": fact:ZZFX:payment-due (fictional) (tableau 0, ligne 1, colonne 1) (v1)"), ("en", name + " (v1)")):
            with self.subTest(lang=lang):
                st, h = self.get("/thesis/context?" + urllib.parse.urlencode({"company": q_["ticker"], "tid": q_["question"]["tid"], "v": q_["question"]["version"], "cc": new["id"], "lang": lang}))
                self.assertEqual(st, 200, h[:400])
                h2 = re.search(r'(?s)<section data-reopened="' + re.escape(new["id"]) + r'"[^>]*><h2>(.*?)</h2>', h)
                self.assertIsNotNone(h2); self.assertEqual(vis(h2.group(1)).strip(), want)
                li = re.search(r'(?s)<li><a href="[^"]*cc=' + re.escape(new["id"]) + r'[^"]*">(.*?)</a></li>', h)      # the list of saved associations
                self.assertIsNotNone(li); self.assertEqual(vis(li.group(1)).strip(), want)
        self.assertEqual(R.ResearchStore(self.d.root).get(new["id"])["name"], name)

if __name__ == "__main__":
    unittest.main()
