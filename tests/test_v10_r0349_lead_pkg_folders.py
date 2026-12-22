"""R03-49 lead (R0349-LEAD-PKG-FOLDERS-01; found by the installed journey of R03-49C_abaf632caa61, steps build_identity and
ai_protection_offline, EN and FR): on an INSTALLED copy the AI Protection answer "this build vs the recorded build" listed the compared
package folders (v3/, v4/, v8/, v9/, yuclaw_py/) as prose, so an internal folder name read as page text. They are file paths: shown as code.
The answer is rendered with a stand-in installed-copy status (scope = the package roots), EN and FR. Fails on abaf632c."""
import re
import unittest

from v9.delta import protection_answers as PA


class PackageFolders(unittest.TestCase):
    def test_roots_are_code_not_prose(self):
        ins = {"scope": ["v3", "v9", "yuclaw_py"], "files": 493, "missing": 0}
        for lang in ("en", "fr"):
            bm = PA.q("BM_scope", lang).format(roots="@@YUCLAW_ROOTS@@", n=493, m=0)
            from v9.delta import desk as K
            h = PA._roots_html(K.esc(bm), ins)
            self.assertIn("<code>yuclaw_py/</code>", h, lang)
            self.assertNotIn("@@", h, lang)
            prose = re.sub(r"(?is)<code>.*?</code>", " ", h)
            self.assertNotIn("yuclaw_py", prose, lang)

    def test_installed_page_shows_folders_as_code(self):
        import re as _re, tempfile
        from unittest import mock
        from v9.delta import desk as K, practice as PR, protection_view as PV
        ins = {"state": "OBSERVED", "version": "0.0.1-lead", "record_sha256": "a" * 64, "match": "MATCHES_RECORD", "files": 3, "differing": 0, "missing": 0,
               "scope": ["v3", "v4", "v8", "v9", "yuclaw_py"], "not_compared": {"tools": 1}}
        with tempfile.TemporaryDirectory() as tmp:
            o = PR.init(tmp + "/w"); d = K.Desk(o["desk"])
            with mock.patch.object(PV, "installed", return_value=ins):
                for lang in ("en", "fr"):
                    h = PV.v_protection(d, lang, {}).decode("utf-8")
                    m = _re.search(r'<dd data-answer="this_build"[^>]*>(.*?)</dd>', h, _re.S)
                    self.assertIsNotNone(m, lang); dd = m.group(1)
                    self.assertIn("<code>yuclaw_py/</code>", dd, lang)
                    self.assertNotIn("yuclaw_py", _re.sub(r"(?is)<code>.*?</code>", " ", dd), lang)


if __name__ == "__main__":
    unittest.main()
