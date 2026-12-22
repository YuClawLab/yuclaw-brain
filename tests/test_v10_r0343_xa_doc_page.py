"""R03-43 xa (order §07 A02.02/A02.04; intake findings F1-01, F1-02). Worker check (Claude), not independent. FICTIONAL documents only.
F1-01: /project/doc listed only the tables it read; a table the reader abstained on (span or column limit) disappeared without a word, so an
unsupported layout looked like 'no table'. It is now listed with its reason, EN/FR, and still offers no value.
F1-02: /project/doc for a document not on file answered 200 with a flash; it is now a typed refusal (R03-39 W02): 404, data-refusal."""
import html
import pathlib
import re
import tempfile
import unittest
from unittest import mock

from v9.delta import desk as K, practice as PR, project_view as PV, rproject as P

SHA = "ab" * 32
SPAN = '<table><caption>(in millions of Canadian dollars)</caption><tr><td colspan="61">Wide merged heading</td></tr><tr><td>Cash</td><td>77</td></tr></table>'
COLS = "<table><caption>Wide table</caption><tr>" + "".join(f"<td>{i}</td>" for i in range(301)) + "</tr><tr><td>Cash</td>" + "<td>77</td>" * 300 + "</tr></table>"
GOOD = '<table><caption>(in millions of Canadian dollars)</caption><tr><th>Line</th><th>2026</th></tr><tr><td>Cash</td><td>12</td></tr></table>'


def text(h):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h)))


class DocPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(cls.tmp.name) / "w"); cls.d = K.Desk(o["desk"])
        cls.pid = P.create(cls.d, name="doc page (fictional)", question="q")["id"]

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def page(self, body, lang="en"):
        raw = f"<html><body><p>FICTIONAL.</p>{body}</body></html>".encode()
        with mock.patch.object(PV.SI, "open_verified", lambda root, sha: {"raw": raw}):
            return PV.v_doc(self.d, lang, {"pid": [self.pid], "sha": [SHA], "lang": [lang]}, "csrf")

    def test_abstained_tables_are_listed_with_their_reason(self):
        for body, code, en, fr in ((SPAN + GOOD, "SPAN_OVER_LIMIT", "a merged cell spans more rows or columns than the reader supports", "une cellule fusionnée couvre plus de lignes"),
                                   (COLS, "TOO_MANY_COLUMNS", "more columns than the reader supports", "plus de colonnes que le lecteur n’en prend en charge")):
            for lang, words, head in (("en", en, "Tables not read (no value is offered from them)"), ("fr", fr, "Tableaux non lus (aucune valeur n’en est proposée)")):
                h = self.page(body, lang).decode() if isinstance(self.page(body, lang), bytes) else self.page(body, lang)
                self.assertIn(f'data-table-not-read="{code}"', h); t = text(h); self.assertIn(head, t); self.assertIn(words, t)
                self.assertNotIn(">77<", h.replace(" ", "")); self.assertNotIn('value="77"', h)
        h = self.page(GOOD); h = h.decode() if isinstance(h, bytes) else h
        self.assertNotIn("data-table-not-read", h)                                       # a fully read document says nothing extra

    def test_reader_overflow_says_nothing_is_offered(self):
        with mock.patch.object(PV.TB, "extract", lambda raw: {"status": "TOO_MANY_CELLS", "tables": []}):
            h = self.page(GOOD, "fr"); h = h.decode() if isinstance(h, bytes) else h
        self.assertIn('data-tables-not-read="TOO_MANY_CELLS"', h); self.assertIn("aucune valeur n’en est proposée", text(h))

    def test_document_not_on_file_is_a_typed_refusal(self):
        for lang, words in (("en", "That document is not on file; nothing was changed."), ("fr", "rien n’a été modifié.")):
            with mock.patch.object(PV.SI, "open_verified", lambda root, sha: None):
                b = PV.v_doc(self.d, lang, {"pid": [self.pid], "sha": [SHA], "lang": [lang]}, "csrf")
            self.assertIsInstance(b, K.RefusedPage); self.assertEqual(b.status, 404)
            h = b.decode(); self.assertIn('data-refusal="SOURCE_MISSING"', h); self.assertIn(words, text(h))

    def test_new_french_strings_typography(self):
        for v in PV._NOT_READ["fr"].values():
            self.assertIsNone(re.search(r"'| [;:!?]", v), v)


if __name__ == "__main__":
    unittest.main()
