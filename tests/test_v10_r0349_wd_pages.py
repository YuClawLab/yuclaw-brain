"""R03-49 wd (order 3C): the debt-terms page (/2 fields, saved with the plan) and the new warrants and conversions page on a running server
(FICTIONAL plans in a temp workspace, random port), EN and FR. Worker check (Claude), not independent. NEW on 52b950d9: /project/funding/dilution
is 404 and the debt page has no save form there (evidence workers/wd/fails_before/PAGES_on_52b950d9.txt).

Checked: reachable from the saved plan page; a GET never writes; preview -> confirm with the CSRF token writes one record and a repeated
confirmation writes nothing more; a stale confirmation is refused (409) in the page's language with the form kept; the page reopens with the
saved terms selected; a blocked conversion shows NOT DETERMINED, never 0; the comparison page reads saved terms on each compared version."""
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


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


DEBT_Q = dict(go="1", pfx="2", basis="ASSUMPTION", inst_1="A", inst_1_obs="A1, A2", inst_2="B", inst_2_obs="B1", tr_1_ins="A", tr_1_kind="STATED_EVENT", tr_1_date=FP._d(10),
              tr_1_state="TRUE", tr_1_acc="1", xd="A>B", unsup="make whole; mystery clause", conc="0.5", win=f"{FP._d(1)}..{FP._d(15)}, {FP._d(16)}..{FP._d(31)}")
DIL_Q = dict(go="1", basis="ASSUMPTION", shares="100", cashb="50", prices="5; 2", d_1_kind="WARRANT", d_1_id="W1", d_1_w="10", d_1_k="1", d_1_x="2", d_1_exp="2027-06-30", d_1_on="2027-01-15", d_1_meth="BOTH",
             d_2_kind="VARIABLE_CONVERSION", d_2_id="N1", d_2_prin="100", d_2_disc="0.2")


class Pages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(cls.tmp.name) / "p"); d = K.Desk(o["desk"]); cls.desk = d
        cls.pid = rproject.create(d, name="Sample", question="Test")["id"]
        p = two_loans(); cls.plan = FP.save(d, p, FP.preview(p)["token"], project=cls.pid)["id"]
        p2 = two_loans(); p2["label"] = "second (fictional)"; cls.plan2 = FP.save(d, p2, FP.preview(p2)["token"], project=cls.pid)["id"]
        cls.srv = DeltaServer(o["workspace"], o["out"], port=0, desk_dir=o["desk"]); threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def url(self, path):
        return f"http://127.0.0.1:{self.srv.server_address[1]}{path}"

    def go(self, path, **q):
        try:
            with urllib.request.urlopen(self.url(path) + "?" + urllib.parse.urlencode(q), timeout=120) as r:
                return r.status, r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace")

    def post(self, path, form, lang):
        req = urllib.request.Request(self.url(path) + "?lang=" + lang, data=urllib.parse.urlencode(form).encode())
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=120) as r:
                return r.status, r.read().decode(), r.headers.get("Location")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace"), e.headers.get("Location")

    def save_form(self, b):
        m = re.search(r'<form method="post" action="([^"]+)" data-fterms-save="1">(.*?)</form>', b, re.S)
        self.assertIsNotNone(m, "no save form")
        f = {k: html.unescape(v) for k, v in re.findall(r'name="([^"]+)" value="([^"]*)"', m[2])}
        f["csrf"] = self.srv.csrf
        return html.unescape(m[1]).split("?")[0], f

    def notes(self):
        return [(r_["id"], r_["revision"]) for r_ in R.ResearchStore(self.desk.root).records("NOTE")]

    def test_1_linked_from_plan_page(self):
        for lang, word in (("en", "Warrants and conversions"), ("fr", "Bons de souscription et conversions")):
            st, b = self.go("/project/funding", pid=self.pid, plan=self.plan, lang=lang); self.assertEqual(st, 200)
            self.assertIn(word, U(b)); self.assertIn("/project/funding/dilution", b)

    def test_2_debt_save_duplicate_reopen(self):
        st, b = self.go("/project/funding/debt", pid=self.pid, plan=self.plan2, lang="fr", **DEBT_Q); self.assertEqual(st, 200)
        u = U(b)
        for w in ("Exigibilité anticipée", "Concentration des échéances", "non modélisé", "Enregistrer ces modalités avec le plan"):
            self.assertIn(w, u)
        self.assertEqual(self.notes(), [])                                                      # a GET writes nothing
        path, f = self.save_form(b)
        st, _, loc = self.post(path, f, "fr"); self.assertEqual(st, 303); self.assertIn("/project/funding/debt", loc)
        st, _, _ = self.post(path, f, "fr"); self.assertEqual(st, 303)                         # repeated confirmation: the same record
        self.assertEqual(len(self.notes()), 1)
        st, b = self.go("/project/funding/debt", pid=self.pid, plan=self.plan2, lang="en"); self.assertEqual(st, 200)
        self.assertIn('data-fterms-replay="REPRODUCED"', b); self.assertIn("mystery clause", b); self.assertIn('value="A1, A2"', b)
        self.assertIn('data-debt-event="ACCELERATION"', b)                                    # reopened with the saved terms, read again

    def test_3_stale_confirmation_refused_with_form_kept(self):
        st, b = self.go("/project/funding/debt", pid=self.pid, plan=self.plan, lang="fr", **DEBT_Q)
        path, f = self.save_form(b); f["token"] = "0" * 64; before = self.notes()
        st, b2, _ = self.post(path, f, "fr"); self.assertEqual(st, 409)
        self.assertIn("Rien n’a été enregistré", U(b2)); self.assertIn('value="A1, A2"', b2); self.assertEqual(self.notes(), before)

    def test_4_dilution_page_save_and_reopen(self):
        st, b = self.go("/project/funding/dilution", pid=self.pid, plan=self.plan, lang="en", **DIL_Q); self.assertEqual(st, 200)
        self.assertIn('data-dil-row="N1" data-dil-state="SHARES_UNRESOLVED" data-dil-new="NOT_DETERMINED"', b)            # 100 / 1.6 = 62.5, no fraction rule
        self.assertIn('data-dil-total="NOT_DETERMINED"', b); self.assertIn("never counted as 0", U(b))
        self.assertIn('data-dil-compare="W1"', b); self.assertIn("data-dil-potential=\"UNBOUNDED\"", b)
        path, f = self.save_form(b); st, _, _ = self.post(path, f, "en"); self.assertEqual(st, 303)
        st, b = self.go("/project/funding/dilution", pid=self.pid, plan=self.plan, lang="fr"); self.assertEqual(st, 200)
        self.assertIn('value="0.2"', b); self.assertIn('data-dil-total="NOT_DETERMINED"', b); self.assertIn("NON DÉTERMINÉ", U(b))
        self.assertIn('data-fterms-replay="REPRODUCED"', b)

    def test_5_compare_page_reads_saved_terms(self):
        q = urllib.parse.urlencode([("pid", self.pid), ("lang", "en"), ("pl", self.plan), ("pl", self.plan2)])
        with urllib.request.urlopen(self.url("/project/funding/compare") + "?" + q, timeout=120) as r:
            b = r.read().decode()
        self.assertIn('data-terms-compare-section="1"', b)
        self.assertIn(f'data-terms-compare="{self.plan2}@1" data-terms-state="READ"', b)

    def test_6_dilution_refusal_in_french(self):
        st, b = self.go("/project/funding/dilution", pid=self.pid, plan=self.plan, lang="fr", **dict(DIL_Q, prices=""))
        self.assertEqual(st, 200); self.assertIn('data-refusal="DILUTION_INPUT"', b); self.assertIn("Rien n’a été calculé", U(b))

    def test_7_stress_page_en_fr_read_only(self):
        # two_loans (FICTIONAL): no draws or equity issues -> 0 candidates; the shock CASH ops 30 leaves 30 - 10 + 30 = 50 on the 6th, A2 50 on the 20th: 0 left, paid (equality);
        # cash 20: 20 - 10 + 30 = 40 < 50 -> A2 short. Listed: as stated (60), 30, 20 -> first failure at 20.
        before = self.notes()
        for lang, word in (("en", "Financing stress"), ("fr", "Tension de financement")):
            st, b = self.go("/project/funding/stress", pid=self.pid, plan=self.plan, lang=lang, go="1", k="2", sh_1_kind="CASH", sh_1_item="ops", sh_1_vals="30; 20")
            self.assertEqual(st, 200); u = U(b); self.assertIn(word, u)
            self.assertIn('data-stress-removals="COMPLETE"', b); self.assertIn('data-stress-shocks="3"', b)
            self.assertIn('data-stress-shock-first="CASH:ops"', b); self.assertIn("A2", u)
        self.assertIn("Aucune probabilité", u); self.assertIn("\u00a0:", html.unescape(b))
        st, b = self.go("/project/funding/stress", pid=self.pid, plan=self.plan, lang="fr", go="1", k="9")
        self.assertIn('data-refusal="FSTRESS_LIMIT"', b)
        self.assertEqual(self.notes(), before)                                                 # read only


if __name__ == "__main__":
    unittest.main()
