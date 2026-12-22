"""R03-26 W04 (R0326-LANG-01): the language switch keeps page-scoped state only on the page that owns it."""
import unittest

from v9.delta import desk as K


class PageKeep(unittest.TestCase):
    Q = {"pid": ["PJ-1"], "sha": ["a" * 64], "t": ["27"], "r": ["2"], "c": ["4"], "tid": ["CIFR-P1"], "v": ["2"], "fact": ["fact:CIFR:x"], "en_name": ["Cipher Digital Inc."], "cur": ["USD"], "go": ["1"], "bucket": ["coûts « courus »"], "lang": ["en"]}

    def _keep(self, path):
        K.LANG_PATH.cur = path
        try:
            return K.keep(self.Q)
        finally:
            K.LANG_PATH.cur = None

    def test_cite_keeps_cell_and_statement(self):
        k = self._keep("/project/cite")
        for key in ("sha", "t", "r", "c", "tid", "v", "fact", "en_name", "cur", "go", "bucket"):
            self.assertEqual(k[key], self.Q[key][0], key)
        self.assertNotIn("lang", k)

    def test_doc_keeps_highlighted_cell_only(self):
        k = self._keep("/project/doc")
        self.assertEqual((k["r"], k["c"]), ("2", "4"))
        self.assertNotIn("en_name", k)
        self.assertNotIn("go", k)

    def test_other_pages_unchanged(self):
        for path in (None, "/project/funding", "/canada/etf"):
            k = self._keep(path) if path else K.keep(self.Q)
            self.assertNotIn("r", k); self.assertNotIn("c", k); self.assertNotIn("en_name", k)
            self.assertEqual(k["sha"], "a" * 64)

    def test_language_link_carries_cell(self):
        K.LANG_PATH.cur = "/project/cite"
        try:
            html = K.shell("en", "t", "projects", "<p>x</p>", self.Q).decode()
        finally:
            K.LANG_PATH.cur = None
        import re
        link = re.search(r'<a href="([^"]+)" lang="fr"', html).group(1)
        self.assertIn("r=2", link); self.assertIn("c=4", link); self.assertIn("lang=fr", link); self.assertTrue(link.startswith("/project/cite?"))


if __name__ == "__main__":
    unittest.main()
