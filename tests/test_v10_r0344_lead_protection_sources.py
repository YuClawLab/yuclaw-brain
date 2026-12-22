"""R03-44 lead: journey H (AI Protection -> source status and customer controls) had no link from /protection to a source-status page."""
import re
import tempfile
import unittest


class ProtectionLinksSourceStatus(unittest.TestCase):
    def test_protection_links_inbox_changes_controls_en_fr(self):
        from v9.delta import practice as PR, desk as K, protection_view as PV
        with tempfile.TemporaryDirectory() as td:
            o = PR.init(td + "/w")
            d = K.Desk(o["desk"])
            for lang in ("en", "fr"):
                html = PV.v_protection(d, lang, {}).decode("utf-8") if hasattr(PV, "v_protection") else None
                self.assertIsNotNone(html)
                sec = re.search(r'<section data-protection="source-status">(.*?)</section>', html, re.S)
                self.assertIsNotNone(sec, lang)
                for path in ("/inbox", "/controls"):
                    self.assertIn(f'href="{path}', sec.group(1), (lang, path))
                self.assertIn("aucun projet" if lang == "fr" else "no saved project", sec.group(1))
            from v9.delta import rproject as RP
            pid = RP.create(d, name="Sources (fictional)", question="q")["id"]
            import os
            before = sorted((r, f, os.path.getmtime(os.path.join(r, f))) for r, _ds, fs in os.walk(o["desk"]) for f in fs)
            for lang in ("en", "fr"):
                html = PV.v_protection(d, lang, {}).decode("utf-8")
                sec = re.search(r'<section data-protection="source-status">(.*?)</section>', html, re.S)
                self.assertIn(f'href="/project/sources?', sec.group(1)); self.assertIn(pid, sec.group(1)); self.assertIn("Sources (fictional)", sec.group(1))
                if lang == "fr":
                    self.assertNotIn("'", re.sub(r"<[^>]+>", "", sec.group(1)))
            after = sorted((r, f, os.path.getmtime(os.path.join(r, f))) for r, _ds, fs in os.walk(o["desk"]) for f in fs)
            self.assertEqual(before, after)                                     # opening Protection writes nothing


if __name__ == "__main__":
    unittest.main()
