"""R03-43 xl (order §14; R0342-WC-FR-02, R0342-WD-03, R0342-WJ-FR-TYPO, R0342-WK-FR-02; IR42-06/07/08): French pages use the project's French
typography (’ inside words, U+00A0 before ; : ! ?) in PRODUCT-AUTHORED text, and nothing else is touched: a customer-entered name, a stored
French text under review, stored desk metadata and financial values keep their bytes; English pages are unchanged; text written into a
workbook keeps the bytes of earlier builds. FICTIONAL practice data in a temp dir (worker check (Claude), not Codex).
Before (4cfc2a72 / installed R03-42C): FrenchTables and ServedPages.test_french_pages_have_no_straight_apostrophe_or_plain_space fail
(e.g. funding_view WORDS fr "paiements d'abord", /desk?lang=fr "Hypothèse d'intérêts payés", "requiert:" with no space)."""
import html
import importlib
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

L = "A-Za-zÀ-ÖØ-öø-ÿŒœ"
APOS = re.compile(rf"(?<=[{L}])'(?=[{L}])")
PLAIN = re.compile(r"(?<=\S) [;:!?](?=[\s<),»]|$)")
GLUED = re.compile(rf"(?<=[{L})»])[;:!?](?=\s|$)")
PROTECT = re.compile(r"<[^<>]*>|\{[^{}]*\}|&#?\w+;|https?://\S+")
# the French display tables set at import (R03-43 xl) and the one R03-42 wc already set (revision_view)
TABLES = {"binding_view": ("X",), "board_view": ("X",), "brief_links": ("W",), "brief_view": ("X",), "canada_view": ("X", "BASIS"), "cite_view": ("T", "ABST"),
          "content_review_view": ("T", "|REFUSE_FR"), "context_view": ("T", "ABST", "RQ_T"), "correction_view": ("X",),
          "desk": ("S", "UR", "MG", "UV", "WS_PREC", "WS_T", "|MISSING_FR"), "etf_view": ("T", "WORDS", "WHY", "INV", "CODEWORDS"),
          "etfcmp_view": ("T", "WORDS", "REFUSALS"), "events_view": ("T",), "evidence_view": ("X", "CXT", "NAMES"), "fcontrol": ("W",),
          "financing_view": ("X", "KINDS", "STATUS", "REASONS", "LINK", "WORDS", "FSTATE", "RX", "VSTATE", "RUNW", "|REFUSALS_FR"),
          "funding_view": ("T", "WORDS", "CITED", "LIMITS_TXT", "INV", "INVX", "|REFUSALS_FR"), "holdings_view": ("T", "REFUSALS"),
          "inbox_view": ("X", "W", "IX"), "mapping_view": ("M",), "notebook_view": ("X", "STRUCT", "COV_T", "|LIMITS_FR"), "ops_view": ("X",),
          "owner_view": ("X",), "priority_view": ("X",), "project_view": ("X", "LABELS", "_NEXT", "|REFUSALS_FR"),
          "project_view2": ("X", "STATUS", "FINDINGS", "BRIDGE_WHY", "TOQ", "UNSUPPORTED", "CAL_T", "|ROW_WHY_FR"), "proposal_view": ("LIFETIME", "X"),
          "protection_view": ("W",), "qinverse_view": ("X", "J", "|ERR_FR"), "question_view": ("X", "RX", "CALC", "MIG"), "quotecheck_view": ("X",),
          "review_view": ("X", "CX", "SX", "VX", "FIX_T"), "revision_view": ("T", "WORDS"), "source_view": ("X", "XS"),
          "stress_view": ("X", "EX_T", "CX_T"), "thesis_view": ("X", "DW", "DF", "MISS", "PREC_NOTE", "CT"), "trace_view": ("X", "FX"),
          "watch_preflight": ("NEXT",), "wbfund_view": ("T", "|CODES_FR", "|WHY_FR"), "web": ("S",), "workbook_view": ("S",), "workflow_view": ("X",)}


def defects(s):
    bare = PROTECT.sub(lambda m: "\x01" * len(m.group(0)), s)
    return APOS.findall(bare) + PLAIN.findall(bare) + GLUED.findall(bare)


def french_strings(v, under_fr=False):
    if isinstance(v, str):
        if under_fr:
            yield v
    elif isinstance(v, dict):
        for k, x in v.items():
            yield from french_strings(x, under_fr or k == "fr")
    elif isinstance(v, (list, tuple)):
        for i, x in enumerate(v):
            if not (isinstance(v, tuple) and i == 0 and len(v) == 2):     # (English key/pattern, French text)
                yield from french_strings(x, under_fr)


class FrenchTables(unittest.TestCase):
    def test_every_french_display_table_value_follows_the_rule(self):
        bad = []
        for mod, names in TABLES.items():
            m = importlib.import_module(f"v9.delta.{mod}")
            for n in names:
                fr_only = n.startswith("|"); obj = getattr(m, n.lstrip("|"))
                for s in french_strings(obj, under_fr=fr_only):
                    if defects(s):
                        bad.append((mod, n, s[:90]))
        self.assertEqual(bad, [], f"{len(bad)} French table values with a straight apostrophe or a plain space before ; : ! ?")

    def test_named_surfaces(self):
        from v9.delta import funding_view as FV, fcontrol as FC, financing_view as FIN
        self.assertEqual(FC.W["fr"]["order"]["PAYMENTS_FIRST"], "paiements d’abord")                          # R0342-WD-03 shared funding state words
        self.assertFalse([w for w in FV.WORDS["fr"].values() if isinstance(w, str) and defects(w)])
        h = FIN.received_runs_html("fr", [{"kind": "SOURCE_REVISION", "record": "NOTE-1@1", "state": "NOT_REPRODUCED", "disagreements": [
            {"key": "k1", "child": "FP-1@2", "item": "P1", "stated": "10", "carried": "12"}, {"key": "k2", "child": "FP-1@2", "item": "P2", "stated": "1", "carried": "2"}]}])
        t = html.unescape(re.sub(r"<[^>]+>", " ", h))                                                         # IR42-06 (repaired in R03-42 d27b25d2): separators of the joined list
        self.assertIn("FP-1@2 P1 : l’enregistrement indique 10, l’élément transmis contient 12 ; k2", t)
        self.assertNotRegex(t, r"\S [;:](?=\s)")

    def test_text_written_into_a_workbook_keeps_its_bytes(self):
        from v9.delta import desk as K, i18n_fr as I, thesis_view as TV
        en = "any purpose (cash available for operations)"
        self.assertEqual(K.L(en, "fr", False), I.EXACT[en]); self.assertIn("'", K.L(en, "fr", False))            # file text: as in earlier builds
        self.assertEqual(K.L(en, "fr"), "tout usage (trésorerie disponible pour l’exploitation)")                 # page text: French typography
        q = "Was the initial purchasers' $150m option on the 2032 notes exercised?"
        self.assertEqual(TV.tr(q, "fr", page=False), TV.QFR[q]); self.assertTrue(TV.tr(q, "fr").endswith("exercée ?"))
        self.assertEqual(K.L(en, "en"), en)


class ServedPages(unittest.TestCase):
    NAME = "Projet d'essai: l'été ; fin"                                                                       # typed by the customer: kept as typed
    QUESTION = "Une question d'essai ?"                                                                         # typed by the customer
    STORED_FR = "Texte d'origine : cité ; tel quel !"                                                          # a stored French text under review

    @classmethod
    def setUpClass(cls):
        from v9.delta import content_review as CR, desk as K, practice as PR, rproject as P
        from v9.delta.web import DeltaServer
        cls.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(cls.tmp.name) / "p"); d = K.Desk(o["desk"])
        cls.pid = P.create(d, name=cls.NAME, question=cls.QUESTION)["id"]
        pair = lambda en, fr: {"en": en, "fr": fr}
        cls.item = CR.save(d, {"key": "XL1", "content_kind": "BRIEF", "entity": "ZZNR", "title": pair("Fictional XL1", "Fictif XL1"), "fictional": True,
                               "texts": {"en": {"current": "Cash was 80.", "proposed": "Cash was 80; fine."}, "fr": {"current": "La trésorerie était de 80.", "proposed": cls.STORED_FR}},
                               "sources": [], "scope": pair("One sentence (fictional).", "Une phrase (fictive)."), "assumptions": [], "unresolved": []}, project=cls.pid)["id"]
        cls.srv = DeltaServer(o["workspace"], o["out"], port=0, desk_dir=o["desk"]); threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def go(self, path):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.srv.server_address[1]}{path}", timeout=60) as r:
                return r.status, r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8")

    @staticmethod
    def text(h):
        return re.sub(r"[ \t\r\n]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<(style|script)[^>]*>.*?</\1>", " ", h, flags=re.S))))

    def test_french_pages_have_no_straight_apostrophe_or_plain_space(self):
        for p in ("/protection", "/controls", "/projects", "/thesis?company=ZZNR&tid=ZZNR-T1&v=1", "/workspace?company=ZZNR"):
            st, h = self.go(p + ("&" if "?" in p else "?") + "lang=fr"); self.assertEqual(st, 200, p)
            t = self.text(h).replace(self.NAME, "").replace(self.QUESTION, "").replace("DONNÉES D'EXERCICE FICTIVES : ", "")       # customer input / stored desk metadata: not product text
            t = re.sub(r"FICTIONAL PRACTICE DATA: no real company, fund or filing", "", t)
            hits = [t[max(0, m.start() - 30):m.end() + 20] for m in re.finditer(rf"(?<=[{L}])'(?=[{L}])|(?:(?<=[{L}0-9)»] )|(?<=[{L})»]))[;:!?](?=\s)", t)]
            self.assertEqual(hits, [], p)

    def test_english_pages_unchanged_by_the_french_rule(self):
        for p in ("/protection", "/controls", "/thesis?company=ZZNR&tid=ZZNR-T1&v=1"):
            st, h = self.go(p + ("&" if "?" in p else "?") + "lang=en"); self.assertEqual(st, 200)
            self.assertNotIn(" :", h, p); self.assertNotIn(" ;", h, p)

    def test_customer_entered_text_keeps_its_bytes(self):
        st, h = self.go("/projects?lang=fr"); self.assertEqual(st, 200)
        self.assertIn(html.escape(self.NAME), h)                                                               # "Projet d&#x27;essai: l&#x27;été ; fin"
        self.assertNotIn("Projet d’essai", h); self.assertNotIn("essai :", h)

    def test_stored_french_text_under_review_keeps_its_bytes(self):
        st, h = self.go(f"/project/content?item={self.item}&pid={self.pid}&lang=fr"); self.assertEqual(st, 200)
        self.assertIn(html.escape(self.STORED_FR), h); self.assertNotIn("Texte d’origine", h)

    def test_financial_values_unchanged(self):
        for lang, m30, m10 in (("fr", "30,000", "10,000"), ("en", "30.000", "10.000")):
            _, h = self.go(f"/thesis?company=ZZNR&tid=ZZNR-T1&v=1&lang={lang}"); self.assertIn(m30, html.unescape(h))
            _, h = self.go(f"/thesis?company=ZZNR&tid=ZZNR-T1&v=1&thr=40&lang={lang}"); self.assertIn(m10, html.unescape(h))


class Helper(unittest.TestCase):
    def test_rule_cases(self):
        from v9.delta import frtypo as F
        nb, ap = " ", "’"
        for a, b in (("Relation:", "Relation" + nb + ":"), ("paiements d'abord", "paiements d" + ap + "abord"), ("Y a-t-il plus récent ?", "Y a-t-il plus récent" + nb + "?"),
                     ("{label} : {value}", "{label}" + nb + ": {value}"), ("{o}{nb}: payé", "{o}{nb}: payé"), ("à 12:00 UTC", "à 12:00 UTC"),
                     ('<a href="/x?lang=fr" title=\'d\'>l\'aide</a>', '<a href="/x?lang=fr" title=\'d\'>l' + ap + 'aide</a>'),
                     ("voir https://example.invalid/a?b=c : fin", "voir https://example.invalid/a?b=c" + nb + ": fin"), ("0,625 × 4 = 2,5", "0,625 × 4 = 2,5")):
            self.assertEqual(F.fr(a), b); self.assertEqual(F.fr(b), b)
        self.assertEqual((F.colon("en"), F.colon("fr"), F.sep("en"), F.sep("fr")), (":", nb + ":", "; ", nb + "; "))


if __name__ == "__main__":
    unittest.main()
