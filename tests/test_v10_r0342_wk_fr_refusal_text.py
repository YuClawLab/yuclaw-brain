"""R03-42 wk (R0342-WK-FR-01): three French messages on the company-to-fund and source-document pages were missing their apostrophe
("rien n a été enregistré", "rien n a été modifié", "aucun chiffre n est attribué") and used an ordinary space before the colon.
Fictional inputs only (the R03-26 fictional fund documents)."""
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v10_r0326_etf_workflows import ws_with_docs  # noqa: E402

NBSP = " "


def _txt(b):
    s = b.decode() if isinstance(b, bytes) else b
    return re.sub(r"<[^>]+>", " ", s)


class FrenchRefusalText(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from v9.delta import holdings_view as HV
        cls.tmp, cls.ws, cls.d, cls.rec, cls.sha = ws_with_docs()
        q = {"sha": cls.sha["HA"], "mode": "CSV", "fund": "HA", "mic": "XTSE", "cls": "units", "ccy": "CAD", "basis": "MARKET_VALUE", "cov": "COMPLETE", "map": "QQ=Q", "pid": cls.rec["id"]}
        s = HV.snapshot(cls.d, {k: [v] for k, v in q.items()}); q["token"] = HV._token(s)
        assert HV.post(cls.d, "/project/holdings/save", q, {}, "en", "x")[0] == "redirect"

    def link_page(self, lang):
        from v9.delta import etf_view as EV
        q = {"pid": self.rec["id"], "go": "1", "fund": "HA", "company": "Q", "cond": "STATEMENT", "csha": self.sha["FA"], "cq": "a sentence that is not in the document", "cdate": "2027-01-15"}
        return _txt(EV.v_etf(self.d, lang, {k: [v] for k, v in q.items()}, "x"))

    def test_quote_not_in_document_fr(self):
        fr = self.link_page("fr")
        self.assertIn(f"Citation introuvable dans le document{NBSP}: rien n’a été enregistré.", fr)
        self.assertNotIn("n a été", fr)
        self.assertIn("The quotation is not in the document: nothing was saved.", self.link_page("en"))

    def test_document_not_on_file_fr(self):
        from v9.delta import project_view as PV
        q = {"pid": [self.rec["id"]], "sha": ["0" * 64]}
        fr = _txt(PV.v_doc(self.d, "fr", q, "x"))
        self.assertIn(f"Document introuvable{NBSP}: rien n’a été modifié.", fr); self.assertNotIn("n a été", fr)
        self.assertIn("That document is not on file; nothing was changed.", _txt(PV.v_doc(self.d, "en", q, "x")))

    def test_no_unapostrophed_elision_left_in_these_views(self):
        import inspect
        from v9.delta import etf_view as EV, project_view as PV
        for mod in (EV, PV):
            src = inspect.getsource(mod)
            self.assertEqual(re.findall(r"\b(?:rien|aucun chiffre) n (?:a|est)\b", src), [], mod.__name__)


if __name__ == "__main__":
    unittest.main()
