"""R03-45 zf — order s24/s33: an unavailable (removed) or altered source still shows the saved research that depends on it, and what that
means for each item. Worker check (Claude). FICTIONAL practice workspace (practice.init: ZZNR-T1 cites zznr_q3.htm twice).
ZF-D06 on d0a28e7c: /source answered 'Source file missing' (or 'does not match its hash') and returned before the 'Saved research that
cites this document version' section, so the customer lost the way to the question and citation contexts exactly when the document
became unavailable. Expected (by hand, before running): present -> the section lists ZZNR-T1 v1; removed -> the same list plus the
effect line SOURCE_MISSING_FOR_PIN; altered bytes -> the same list plus PIN_BYTES_MISMATCH; no page writes anything."""
import hashlib
import pathlib
import tempfile
import unittest

from v9.delta import desk as K, practice as PRA, source_view as SV

URL = "https://fictional.invalid/zznr/q3.htm"


def tree(root):
    return hashlib.sha256(b"".join(p.relative_to(root).as_posix().encode() + p.read_bytes() for p in sorted(pathlib.Path(root).rglob("*")) if p.is_file())).hexdigest()


class SourceUnavailable(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = pathlib.Path(self.tmp.name) / "p"; o = PRA.init(self.root); self.d = K.Desk(o["desk"])
        self.sha = o["documents"]["zznr_q3.htm"]; self.file = self.root / PRA.SRC / "zznr_q3.htm"

    def tearDown(self):
        self.tmp.cleanup()

    def page(self, lang):
        return SV.v_source(self.d, lang, {"url": [URL], "sha": [self.sha], "q": ["Cash and cash equivalents 80"]}).decode()

    def test_present_removed_altered(self):
        h = self.page("en"); self.assertIn('data-cited-by-question="ZZNR-T1" data-cited-by-version="1"', h); self.assertNotIn("data-cited-by-effect", h)
        for change, state in ((lambda: self.file.unlink(), "SOURCE_MISSING_FOR_PIN"), (lambda: self.file.write_text("<html>FICTIONAL altered copy</html>"), "PIN_BYTES_MISMATCH")):
            change(); before = tree(self.root)
            for lang, words in (("en", "Their saved answers are kept as they were" if state == "SOURCE_MISSING_FOR_PIN" else "keep their saved answers"),
                                ("fr", "conservées telles quelles" if state == "SOURCE_MISSING_FOR_PIN" else "gardent leurs réponses enregistrées")):
                h = self.page(lang)
                self.assertIn('data-cited-by-question="ZZNR-T1" data-cited-by-version="1"', h, (state, lang))
                self.assertIn(f'data-cited-by-effect="{state}"', h); self.assertIn(words, h)
            self.assertEqual(tree(self.root), before)                                          # viewing writes nothing


if __name__ == "__main__":
    unittest.main()
