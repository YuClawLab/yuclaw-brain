"""R03-44 yi (order §21, CH13 remainder / xe limit 'checkpoint package carries no plan replay'): the package page says, BEFORE the
customer downloads, what the chosen package cannot replay and that it is unsigned.

Before (cb0937ea): /project/package?pid=PJ-1&ck=CK-1 (a checkpoint package, format /1) said 'A zip that reopens and recomputes this
project on another machine' and 'Arithmetic replay: Reproduced' while the project's funding plans FP-1..FP-3 were not in the package at
all (verification state NOT_IN_THIS_PACKAGE_FORMAT); the sender page never said the package is unsigned. Now a section names every plan
version the format cannot carry, says the arithmetic check covers the carried records only, and links to the project package (which
carries and replays the plans); every package page says it is unsigned and that a digest alone does not prove the sender's identity.
The package bytes are unchanged. FICTIONAL F15 practice data; local server. worker check (Claude)."""
import html
import io
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import zipfile

from v9.delta import desk as K, pcheck as CK, ppackage as PP, practice as PR, rproject as P
from v9.delta.web import DeltaServer


def _get(url):
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


class PackageScope(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(self.tmp.name) / "p"); self.d = K.Desk(o["desk"]); PR.seed_f15(self.d, o["root"], with_question=True)
        self.ck, _ = CK.checkpoint_and_attach(self.d, P.get(self.d, "PJ-1"), note="fictional checkpoint")
        self.srv = DeltaServer(o["workspace"], o["out"], port=0, desk_dir=o["desk"]); threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def tearDown(self):
        self.srv.shutdown(); self.srv.server_close(); self.tmp.cleanup()

    def test_checkpoint_package_discloses_plans_not_carried_before_download(self):
        self.assertEqual(PP.verify3(PP.export_checkpoint(self.d, P.get(self.d, "PJ-1"), self.ck))["plans"]["state"], "NOT_IN_THIS_PACKAGE_FORMAT")
        for lang, words in (("en", "cannot replay them from it"), ("fr", "ne peut donc pas les rejouer à partir de ce dossier")):
            with self.subTest(lang=lang):
                s, b = _get(f"{self.base}/project/package?pid=PJ-1&ck={self.ck['id']}&lang={lang}"); pg = b.decode(); t = html.unescape(pg)
                self.assertEqual(s, 200)
                self.assertIn('data-package-plans="NOT_IN_THIS_PACKAGE_FORMAT"', pg)                                   # cb0937ea: absent
                self.assertIn('data-package-not-carried="FP-1 v1,FP-2 v1,FP-3 v1"', pg); self.assertIn(words, t)
                self.assertLess(pg.index("data-package-plans"), pg.index("download=1"))                                # said before the download link
                self.assertIn('data-next-action="PACKAGE_PLANS_NOT_CARRIED"', pg); self.assertIn('href="/project/package?pid=PJ-1&amp;lang=' + lang, pg)
                self.assertIn('data-package-authenticity="UNSIGNED"', pg)
                s, z = _get(f"{self.base}/project/package?pid=PJ-1&ck={self.ck['id']}&download=1&lang={lang}")
                self.assertEqual(s, 200); self.assertTrue(zipfile.is_zipfile(io.BytesIO(z)))

    def test_project_package_carries_plans_and_says_unsigned(self):
        for lang, words in (("en", "a digest alone does not prove the sender’s identity"), ("fr", "une empreinte seule ne prouve pas l’identité de l’expéditeur")):
            with self.subTest(lang=lang):
                s, b = _get(f"{self.base}/project/package?pid=PJ-1&lang={lang}"); pg = b.decode()
                self.assertEqual(s, 200); self.assertNotIn("data-package-plans", pg)
                self.assertIn('data-package-authenticity="UNSIGNED"', pg); self.assertIn(words, html.unescape(pg))       # cb0937ea: absent on the sender page
                self.assertNotRegex(html.unescape(pg), r"(?i)\b(authenticated|signed by|authentifié|signé par)\b")
        self.assertEqual(PP.verify3(PP.export3(self.d, P.get(self.d, "PJ-1"), None))["plans"]["state"], "REPRODUCED")


if __name__ == "__main__":
    unittest.main()
