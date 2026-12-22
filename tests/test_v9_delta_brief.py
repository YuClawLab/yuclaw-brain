"""Customer brief: conclusion first, no internal identifiers outside the details, EN/FR, whitelisted downloads."""
import http.client
import json
import pathlib
import re
import tempfile
import threading
import unittest

from v9.delta import brief, fixtures, web
from v9.delta.export import xlsx_has_no_formulas


def doc():
    return {"schema": brief.SCHEMA, "as_of": "2026-10-29", "entity": "FICT", "title": {"en": "Fict financing", "fr": "Financement fictif"},
            "status": {"en": "RESEARCH DRAFT — pending review", "fr": "BROUILLON DE RECHERCHE — en attente"},
            "conclusion": {"en": ["FICT raised $850m of 0% notes."], "fr": ["FICT a levé 850 M$ d'obligations à 0 %."]},
            "implications": [{"item": {"en": "New notes", "fr": "Nouvelles obligations"}, "value": "$850.0m", "note": {"en": "issued", "fr": "émises"}, "basis": {"en": "pending review", "fr": "en attente"}}],
            "sections": [{"sheet": "Debt", "title": {"en": "Debt", "fr": "Dette"}, "table": {"columns": {"en": ["Instrument", "Principal"], "fr": ["Instrument", "Principal"]}, "rows": [["=HYPERLINK(1)", "850.0"]]}}],
            "downloads": [{"name": "a.md", "label": {"en": "Brief", "fr": "Note"}, "kind": "md"}],
            "sources": [{"label": {"en": "8-K", "fr": "8-K"}, "url": "https://www.sec.gov/x", "date": "2026-10-16"}],
            "limitations": {"en": ["Draft."], "fr": ["Brouillon."]}, "evidence": [{"what": "notes", "value": "850.0", "unit": "USD_million", "status": "PARSER_EXTRACTED (pending)", "id": "fact:FICT:x", "passage": "issued $850.0 million"}]}


class Render(unittest.TestCase):
    def test_check_rejects_ids_in_customer_view_and_missing_draft_status(self):
        d = doc(); self.assertEqual(brief.check(d), [])
        d["conclusion"]["en"].append("see fact:FICT:x"); self.assertTrue(any("internal identifier" in x for x in brief.check(d)))
        d = doc(); d["status"]["en"] = "Final"; self.assertTrue(any("DRAFT" in x for x in brief.check(d)))

    def test_french_numbers_and_translated_cells(self):
        self.assertEqual(brief.fr_numbers("2030: 1,391.7 M$ ; 30.4 % ; 2026-10-29"), "2030: 1\u202f391,7 M$ ; 30,4 % ; 2026-10-29")
        d = doc(); d["sections"][0]["table"]["rows"] = [[{"en": "Notes due 2032", "fr": "Obligations 2032"}, "1,300.0"]]
        h = brief.render_html(d, "fr"); self.assertIn("Obligations 2032", h); self.assertIn("1\u202f300,0", h)
        self.assertIn("Notes due 2032", brief.render_html(d, "en")); self.assertEqual(brief.check(d), [])

    def test_order_and_details_and_formula_safety(self):
        h = brief.render_html(doc(), "en")
        self.assertLess(h.index("Conclusion"), h.index("Financial implications")); self.assertLess(h.index("Financial implications"), h.index("<details>"))
        self.assertNotIn("fact:FICT:x", h[:h.index("<details>")]); self.assertIn("fact:FICT:x", h[h.index("<details>"):])
        self.assertIn("Incidences financières", brief.render_html(doc(), "fr"))
        self.assertTrue(xlsx_has_no_formulas(brief.render_xlsx(doc())))
        self.assertIn("| Instrument | Principal |", brief.render_markdown(doc()))


class Serve(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); root = pathlib.Path(cls.tmp.name); (root / "out").mkdir(); (root / "brief").mkdir()
        fixtures.run(str(root / "ws"), str(root / "out"))
        (root / "brief" / "X_brief.json").write_text(json.dumps(doc())); (root / "brief" / "a.md").write_text("# brief")
        import sys as _s; _s.path.insert(0, str(pathlib.Path(__file__).parent)); from test_v9_delta_scenario import INPUTS
        (root / "brief" / "X_scenario_inputs.json").write_text(json.dumps(INPUTS))
        (root / "secret.txt").write_text("nope")
        cls.srv = web.DeltaServer(root / "ws", root / "out", "127.0.0.1", 0, brief_dir=root / "brief"); cls.port = cls.srv.server_address[1]
        cls.th = threading.Thread(target=cls.srv.serve_forever, daemon=True); cls.th.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.th.join(timeout=10); cls.tmp.cleanup()

    def get(self, path):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30); c.request("GET", path, headers={"Host": f"127.0.0.1:{self.port}"}); r = c.getresponse(); b = r.read(); c.close(); return r.status, b, dict(r.getheaders())

    def test_scenario_page_recalculates_exports_and_refuses_double_paths(self):
        st, b, _ = self.get("/scenario?lang=en"); self.assertEqual(st, 200); self.assertIn(b"Default (no put, no conversion)", b); self.assertIn(b"UNKNOWN", b)
        st, b, _ = self.get("/scenario?lang=en&notes2032_put=1"); self.assertEqual(st, 200)
        self.assertIn("2,241.694".encode(), b)                                        # 1,391.694 + 850 in 2030 under the full put
        st, b, _ = self.get("/scenario?lang=fr&notes2032_put=1"); self.assertIn("2\u202f241,694".encode(), b); self.assertIn("Votre scénario".encode(), b)
        st, b, _ = self.get("/scenario?lang=en&notes2032_put=0.7&notes2032_conv=0.5"); self.assertEqual(st, 400); self.assertIn(b"cannot be both repaid and converted", b)
        st, data, h = self.get("/scenario/export?notes2032_put=1"); self.assertEqual(st, 200)
        from openpyxl import load_workbook
        import io
        wb = load_workbook(io.BytesIO(data)); self.assertIn("Assumptions", wb.sheetnames); self.assertTrue(xlsx_has_no_formulas(data))
        self.assertIn(b'href="/scenario?lang=en"', self.get("/brief?lang=en")[1])

    def test_brief_page_and_downloads(self):
        for lang, word in (("en", "Conclusion"), ("fr", "Incidences financières")):
            st, b, _ = self.get(f"/brief?lang={lang}"); self.assertEqual(st, 200); self.assertIn(word, b.decode())
        st, b, _ = self.get("/"); self.assertEqual(st, 200); self.assertIn(b"Fict financing", b)
        st, b, h = self.get("/brief/download/a.md"); self.assertEqual((st, b), (200, b"# brief")); self.assertIn("attachment", h["Content-Disposition"])
        for bad in ("/brief/download/X_brief.json", "/brief/download/..%2Fsecret.txt", "/brief/download/%2E%2E/secret.txt", "/brief/download/missing.md"):
            self.assertEqual(self.get(bad)[0], 404, bad)
        st, b, _ = self.get("/review?lang=en"); self.assertIn(b'href="/brief?lang=en"', b)


if __name__ == "__main__":
    unittest.main()
