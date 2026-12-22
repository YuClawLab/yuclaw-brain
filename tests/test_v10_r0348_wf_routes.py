"""R03-48 wf round 2: the debt-terms, search and undated-bound readings as GET pages on a running server (FICTIONAL plans in a temp
workspace, random port), EN and FR. Worker check (Claude), not independent. NEW: the routes do not exist on 30f57341 or on integration
1b16cc9e (evidence wf/before_1b16cc9e_routes.txt: 404).

Checked: reachable from the saved plan page; figures as the reference arithmetic in test_v10_r0348_wf_debt_terms / _search / _undated
(written there by hand); a malformed input is a typed refusal in the page's language with the form kept; nothing is saved (the store holds the
same records and the plan's fingerprint is unchanged); French keeps a no-break space before : and ;."""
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
from test_v10_r0348_wf_search import plan as search_plan  # noqa: E402
from test_v10_r0348_wf_undated import plan as undated_plan  # noqa: E402

U = lambda s: re.sub(r"[ \t\r\n]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s)))  # noqa: E731  (a no-break space is kept)


class Routes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); root = pathlib.Path(cls.tmp.name) / "p"; o = PR.init(root)
        d = K.Desk(o["desk"]); cls.desk = d
        cls.pid = rproject.create(d, name="Sample", question="Test")["id"]
        cls.plans = {}
        for k, p in (("debt", two_loans()), ("search", search_plan()), ("undated", undated_plan())):
            cls.plans[k] = FP.save(d, p, FP.preview(p)["token"], project=cls.pid)["id"]
        cls.srv = DeltaServer(o["workspace"], o["out"], port=0, desk_dir=o["desk"]); threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def go(self, path, **q):
        url = f"http://127.0.0.1:{self.srv.server_address[1]}{path}?" + urllib.parse.urlencode(q)
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                return r.status, r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace")

    def snapshot(self):
        st = R.ResearchStore(self.desk.root)
        return sorted((r_["id"], r_["revision"], FP.digest(FP.plan_body(r_))) for r_ in st.current("FUNDING_PLAN"))

    def test_linked_from_plan_page(self):
        for lang, words in (("en", ("Debt terms (what if)", "Combinations of assumptions", "Undated receipts under stated limits")),
                            ("fr", ("Modalités de dette (et si)", "Combinaisons d’hypothèses", "Encaissements sans date selon des limites indiquées"))):
            st, b = self.go("/project/funding", pid=self.pid, plan=self.plans["debt"], lang=lang); self.assertEqual(st, 200)
            for w in words:
                self.assertIn(w, U(b))
            self.assertIn("/project/funding/debt?", html.unescape(b))

    def test_debt_terms_page(self):
        before = self.snapshot(); d = FP._d
        q = dict(pid=self.pid, plan=self.plans["debt"], go="1", inst_1="A", inst_1_obs="A1,A2", inst_2="B", inst_2_obs="B1", tr_1_ins="A", tr_1_kind="STATED_EVENT",
                 tr_1_date=d(10), tr_1_state="TRUE", tr_1_acc="1", xd="A>B", win=f"{d(1)}..{d(15)},{d(16)}..{d(31)}")
        for lang, words in (("en", (f"A2 moved from {d(20)} to {d(10)} (not counted twice).", f"B accelerated on {d(10)}, read as taking effect that day (path: T1 → A → B).", f"first listed payment not paid: ")),      # R03-52 xd (XD-ACC-05): wording superseded
                            ("fr", (f"A2 déplacé du {d(20)} au {d(10)} (compté une seule fois).", "chemin : T1 → A → B", "premier paiement listé non payé : "))):
            st, b = self.go("/project/funding/debt", lang=lang, **q); self.assertEqual(st, 200)
            for w in words:
                self.assertIn(w, U(b), lang)
        self.assertEqual(self.snapshot(), before)
        st, b = self.go("/project/funding/debt", lang="fr", **q)                        # the same reading as risk-scan findings (original families)
        self.assertIn('data-debt-risks="2"', b); self.assertIn('data-risk="PUT_OR_ACCELERATION_DATE"', b)
        self.assertIn("Risques selon ces modalités (non enregistrés, hors de l’analyse du projet)", U(b))

    def test_debt_terms_refusal_in_french(self):
        st, b = self.go("/project/funding/debt", pid=self.pid, plan=self.plans["debt"], go="1", inst_1="A", inst_1_obs="ZZ", lang="fr")
        self.assertEqual(st, 200); self.assertIn('data-refusal="DEBT_TERMS_INPUT"', b)
        self.assertIn("Ces modalités de dette indiquées ne sont pas valides", U(b)); self.assertIn('name="inst_1_obs" value="ZZ"', b)

    def test_search_page(self):
        before = self.snapshot()
        q = dict(pid=self.pid, plan=self.plans["search"], go="1", sv_1_name="loan", sv_1_where="action", sv_1_id="D", sv_1_field="gross", sv_1_vals="10;30;60",
                 sv_1_where2="obligation", sv_1_id2="LR", sv_1_field2="amount", sv_1_vals2="11;34;85",
                 sv_2_name="opening", sv_2_where="pool", sv_2_id="ops", sv_2_field="amount", sv_2_vals="10;30",
                 sv_3_name="receipt", sv_3_where="receipt", sv_3_id="R", sv_3_field="amount", sv_3_vals="40;50")
        for lang, words in (("en", ("12 combinations tested", f"first listed payment not paid P on {FP._d(5)}", "Not monotone: along loan the results are fails, works, fails.")),
                            ("fr", ("12 combinaisons testées", f"premier paiement listé non payé P le {FP._d(5)}", "Non monotone : selon loan, les résultats sont échoue, fonctionne, échoue."))):
            st, b = self.go("/project/funding/search", lang=lang, **q); self.assertEqual(st, 200)
            for w in words:
                self.assertIn(w, U(b), lang)
        st, b = self.go("/project/funding/search", pid=self.pid, plan=self.plans["search"], go="1", sv_1_where="receipt", sv_1_id="R", sv_1_vals="4x", lang="fr")
        self.assertIn('data-refusal="SEARCH_INPUT"', b); self.assertIn("Cette recherche n’est pas valide", U(b))
        self.assertEqual(self.snapshot(), before)

    def test_undated_page(self):
        before = self.snapshot()
        for lang, bound, word in (("en", "3", "P: still short even if every undated item arrived at its stated maximum"), ("fr", "3", "P : toujours en manque"),
                                  ("en", "15", "P: an undated item within its stated bound could pay it"), ("fr", "", "La réponse reste : un élément de date inconnue peut changer le résultat.")):
            st, b = self.go("/project/funding/undated", pid=self.pid, plan=self.plans["undated"], go="1", ub_U=bound, lang=lang); self.assertEqual(st, 200)
            self.assertIn(word, U(b), (lang, bound))
        st, b = self.go("/project/funding/undated", pid=self.pid, plan=self.plans["undated"], go="1", ub_U="trois", lang="fr")
        self.assertIn('data-refusal="UNDATED_BOUND_INPUT"', b)
        self.assertEqual(self.snapshot(), before)

    def test_plan_of_another_project_is_refused(self):
        st, b = self.go("/project/funding/debt", pid=self.pid, plan="FUNDING_PLAN-999", lang="fr")
        self.assertIn(st, (404, 409)); self.assertIn('data-refusal="FUNDING_PLAN"', b)


if __name__ == "__main__":
    unittest.main()
