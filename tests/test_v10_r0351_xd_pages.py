"""R03-51 xd: the warrants page (/project/funding/dilution) on a running server (FICTIONAL plan in a temp workspace, random port), EN and FR:
the corrected totals and the correction list are shown; a partial exercise and an exercise window (yuclaw.dilution-terms/2) are typed on the
page, previewed, saved, reopened with the fields kept, and replay as REPRODUCED. Worker check (Claude), not independent.
Expected figures are hand arithmetic: A 100 warrants CASH strike 1, B 50 warrants CASHLESS strike 1, price 2 -> 100 + 50 x 1/2 = 125."""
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

from v9.delta import desk as K, fplan as FP, practice as PR, research as R, rproject
from v9.delta.web import DeltaServer

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_v10_r0348_wf_debt_terms import two_loans  # noqa: E402

U = lambda s: re.sub(r"[ \t\r\n]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s)))  # noqa: E731
MIX = dict(go="1", basis="ASSUMPTION", shares="1000", cashb="0", prices="2", d_1_kind="WARRANT", d_1_id="A", d_1_w="100", d_1_k="1", d_1_x="1", d_1_exp="2027-12-31", d_1_on="2027-06-30",
           d_1_meth="CASH", d_2_kind="WARRANT", d_2_id="B", d_2_w="50", d_2_k="1", d_2_x="1", d_2_exp="2027-12-31", d_2_on="2027-06-30", d_2_meth="CASHLESS")
PART = dict(go="1", basis="ASSUMPTION", shares="1000", cashb="0", prices="2", d_1_kind="WARRANT", d_1_id="A", d_1_w="100", d_1_k="1", d_1_x="1", d_1_exp="2027-12-31", d_1_on="2027-06-30",
            d_1_meth="CASH", d_1_part="40", d_1_from="2027-03-01")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


class Pages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(cls.tmp.name) / "p"); d = K.Desk(o["desk"]); cls.desk = d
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

    def post(self, path, form, lang):
        req = urllib.request.Request(f"http://127.0.0.1:{self.srv.server_address[1]}{path}?lang={lang}", data=urllib.parse.urlencode(form).encode())
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=120) as r:
                return r.status, r.read().decode(), r.headers.get("Location")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace"), e.headers.get("Location")

    def test_1_mixed_methods_total_and_correction_en_fr(self):
        for lang, words in (("en", ("125 new shares in total", "Corrected in this version", "previously 100, now 125")),
                            ("fr", ("125 actions nouvelles au total", "Corrigé dans cette version", "auparavant 100, maintenant 125"))):
            st, b = self.go("/project/funding/dilution", pid=self.pid, plan=self.plan, lang=lang, **MIX); self.assertEqual(st, 200)
            self.assertEqual(re.findall(r'data-dil-total="([^"]+)"', b), ["125", "125"])
            for w in words:
                self.assertIn(w, U(b))
            self.assertIn('data-dil-corrections="2"', b)

    def test_2_partial_exercise_window_save_reopen_replay(self):
        st, b = self.go("/project/funding/dilution", pid=self.pid, plan=self.plan, lang="en", **PART); self.assertEqual(st, 200)
        self.assertIn('data-dil-row="A" data-dil-state="EXERCISED" data-dil-new="40"', b)                 # 40 of 100 exercised, x 1 share
        m = re.search(r'<form method="post" action="([^"]+)" data-fterms-save="1">(.*?)</form>', b, re.S); self.assertIsNotNone(m)
        f = {k: html.unescape(v) for k, v in re.findall(r'name="([^"]+)" value="([^"]*)"', m[2])}; f["csrf"] = self.srv.csrf
        st, _, _ = self.post(html.unescape(m[1]).split("?")[0], f, "en"); self.assertEqual(st, 303)
        notes = [r_ for r_ in R.ResearchStore(self.desk.root).current("NOTE") if (r_["body"] or {}).get("schema") == "yuclaw.plan-financing-terms/1"]
        self.assertEqual([n["body"]["dilution"]["schema"] for n in notes], ["yuclaw.dilution-terms/2"])
        self.assertEqual(notes[0]["body"]["dilution"]["instruments"][0]["exercised_warrants"], "40")
        st, b = self.go("/project/funding/dilution", pid=self.pid, plan=self.plan, lang="fr"); self.assertEqual(st, 200)
        self.assertIn('value="40"', b); self.assertIn('value="2027-03-01"', b); self.assertIn('data-fterms-replay="REPRODUCED"', b)
        self.assertIn("bons exercés", U(b))
        st, b = self.go("/project/funding/dilution", pid=self.pid, plan=self.plan, lang="en", **dict(PART, d_1_on="2027-02-01"))
        self.assertIn('data-dil-state="NOT_YET_EXERCISABLE"', b); self.assertIn("not yet exercisable on that date", U(b))


if __name__ == "__main__":
    unittest.main()
