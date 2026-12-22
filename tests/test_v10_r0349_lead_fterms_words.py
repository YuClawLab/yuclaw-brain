"""R03-49 lead (routed by wj, R0349-WJ-R1..R3): the debt and dilution pages
  R1 gave decimal examples with a point on French pages (0.08, 0.005, 0.5, 0.2): French writes 0,08 …;
  R2 named the blocking rule by its stored code (FRACTION_POLICY, CASH_IN_LIEU_PRICE) in the NOT DETERMINED line;
  R3 answered an unknown plan with 409 "choose a current plan" instead of 404 (as /project/funding does since R0349-WJ-404-01).
Real server, fictional plans. Fails on 3611ad3f."""
import html
import pathlib
import re
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

from v9.delta import desk as K, fplan as FP, practice as PR, rproject
from v9.delta.web import DeltaServer

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_v10_r0348_wf_debt_terms import two_loans  # noqa: E402
from test_v10_r0349_wd_pages import DIL_Q  # noqa: E402

U = lambda s: re.sub(r"[ \t\r\n  ]+", " ", html.unescape(re.sub(r"(?is)<(option|textarea)\b.*?</\1>|<[^>]+>", " ", s)))  # noqa: E731


class FtermsWords(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(cls.tmp.name) / "p"); d = K.Desk(o["desk"])
        cls.pid = rproject.create(d, name="Sample", question="Test")["id"]
        p = two_loans(); cls.plan = FP.save(d, p, FP.preview(p)["token"], project=cls.pid)["id"]
        cls.srv = DeltaServer(o["workspace"], o["out"], port=0, desk_dir=o["desk"]); threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def go(self, path, **q):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.srv.server_address[1]}{path}?" + urllib.parse.urlencode(q), timeout=120) as r:
                return r.status, r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace")

    def test_r1_french_decimal_examples(self):
        st, b = self.go("/project/funding/debt", pid=self.pid, plan=self.plan, lang="fr"); v = U(b); self.assertEqual(st, 200)
        for bad in ("=0.08", "p. ex. 0.005", "p. ex. 0.5"):
            self.assertNotIn(bad, v)
        self.assertIn("p. ex. 0,005", v)
        st, b = self.go("/project/funding/dilution", pid=self.pid, plan=self.plan, lang="fr"); self.assertNotIn("p. ex. 0.2", U(b)); self.assertIn("p. ex. 0,2", U(b))
        st, b = self.go("/project/funding/debt", pid=self.pid, plan=self.plan, lang="en"); self.assertIn("e.g. 0.005", U(b))        # English unchanged

    def test_r2_blocking_rule_in_words(self):
        for lang, word in (("en", "no rule for a fraction of a share"), ("fr", "aucune règle pour une fraction d’action")):
            st, b = self.go("/project/funding/dilution", pid=self.pid, plan=self.plan, lang=lang, **DIL_Q); v = U(b)
            self.assertEqual(st, 200); self.assertNotIn("FRACTION_POLICY", v, lang); self.assertIn(word, v, lang)

    def test_r3_unknown_plan_404(self):
        for path in ("/project/funding/debt", "/project/funding/dilution"):
            for lang in ("en", "fr"):
                st, _ = self.go(path, pid=self.pid, plan="FP-99999", lang=lang); self.assertEqual(st, 404, (path, lang))


if __name__ == "__main__":
    unittest.main()
