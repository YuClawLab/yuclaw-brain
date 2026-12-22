"""R03-50 wf (E): the stress and debt pages named the first unmet payment and its date but not its unpaid amount (R03-49 wx remaining item).
They now show the unpaid amount, EN and FR, from the engine's own outcome in every tested scenario: one figure when every scenario agrees,
otherwise each scenario's figure side by side and no single headline. Saved debt terms replay exactly as before (the reading digest is unchanged).

FICTIONAL plans (USD millions, December 2026). Worker check (Claude), not independent. Every expected amount is hand cash arithmetic written in
the comments, never product output."""
import html
import pathlib
import re
import sys
import unittest
from fractions import Fraction as Fr

from v9.delta import debtterms as DT, fplan as FP, fstress as FS, fterms as FTM, fterms_view as FV, workspace as w

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_v10_r0348_wf_debt_terms import rcpt  # noqa: E402

D = FP._d
U = lambda s: re.sub(r"[ \t\r\n]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s)))  # noqa: E731
NB = " "


def three():
    """opening 10; D1 draw 20 (5th), D2 draw 15 (6th), E1 equity 25 (8th); O1 30 on the 10th, O2 25 on the 20th (as in R03-49 wd)."""
    return FP._base("R03-50 wf unpaid", opening={"as_of": D(1), "pools": [FP._pool("10")]}, facilities=[FP._fac(capacity="100")],
                    actions=[FP._draw("D1", 5, "20"), FP._draw("D2", 6, "15"), FP._eq("E1", 8, "25")], obligations=[FP._ob("O1", 10, "30"), FP._ob("O2", 20, "25")])


def same_day(opening="45"):
    """opening `opening`; receipt R 20 on the 10th; payment P 40 on the 10th (same day: both orders are tested)."""
    return FP._base("R03-50 wf same day", opening={"as_of": D(1), "pools": [FP._pool(opening)]}, receipts=[rcpt("R", 10, "20")], obligations=[FP._ob("P", 10, "40")])


class Stress(unittest.TestCase):
    def test_removal_counterexample_carries_its_unpaid_amount(self):
        # without D1: 10 + 15 + 25 = 50; O1 30 paid -> 20; O2 25 -> paid 20, unpaid 25 - 20 = 5 (no same-day events: every scenario agrees)
        r = FS.removals(three(), k=1)
        c = r["counterexample"]
        self.assertEqual(c["first_shortfall"], {"obligation": "O2", "date": D(20)})               # R03-49 shape unchanged
        u = c["first_shortfall_unpaid"]
        self.assertEqual(Fr(u["unpaid"]), Fr(25) - (Fr(10) + 15 + 25 - 30))
        self.assertTrue(u["same_in_every_scenario"]); self.assertTrue(all(Fr(p["unpaid"]) == 5 for p in u["by_scenario"]))
        en, fr = U(FV.stress_html({"removals": r}, "en")), U(FV.stress_html({"removals": r}, "fr"))
        self.assertIn("without D1, O2 is not paid in full on 2026-12-20 (re-run: same result). Unpaid when due: 5.", en)
        self.assertIn(f"Impayé à l’échéance{NB}: 5.", fr)

    def test_combined_shock_with_a_split_by_same_day_order(self):
        # as stated: 45 >= 40 in both orders -> WORKS. Shock cash to 5: payments first: P paid 5, unpaid 35; receipts first: 5 + 20 = 25 -> unpaid 15.
        r = FS.shocks(same_day(), [{"kind": "CASH", "pool": "ops", "values": ["5"]}])
        f = r["first_failure"]; u = f["first_shortfall_unpaid"]
        self.assertEqual(f["first_shortfall"], {"obligation": "P", "date": D(10)})
        self.assertIsNone(u["unpaid"]); self.assertFalse(u["same_in_every_scenario"])
        got = {p["order"]: Fr(p["unpaid"]) for p in u["by_scenario"]}
        self.assertEqual(got, {"PAYMENTS_FIRST": Fr(40) - 5, "RECEIPTS_FIRST": Fr(40) - (5 + 20)})
        en, fr = U(FV.stress_html({"shocks": r}, "en")), U(FV.stress_html({"shocks": r}, "fr"))
        self.assertIn("Unpaid when due depends on the tested order: 35 (payments first) / 15 (receipts first); no single figure is given.", en)
        self.assertIn(f"L’impayé à l’échéance dépend de l’ordre testé{NB}: 35 (paiements d’abord) / 15 (encaissements d’abord){NB}; aucun chiffre unique n’est donné.", fr)

    def test_nothing_breaks_nothing_shown(self):
        r = FS.removals(same_day("100"), k=1)
        self.assertIsNone(r["counterexample"]); self.assertNotIn("data-stress-unpaid", FV.stress_html({"removals": r}, "en"))


def debt_plan(opening="10"):
    """opening 10; receipt R 15 on the 7th; A1 30 on the 10th (instrument A); B1 5 on the 20th (instrument B)."""
    return FP._base("R03-50 wf debt", opening={"as_of": D(1), "pools": [FP._pool(opening)]}, receipts=[rcpt("R", 7, "15")], obligations=[FP._ob("A1", 10, "30"), FP._ob("B1", 20, "5")])


def debt_terms():
    return {"schema": DT.SCHEMA, "basis": "ASSUMPTION", "instruments": {"A": {"obligations": ["A1"]}, "B": {"obligations": ["B1"]}},
            "triggers": [{"id": "EV", "instrument": "A", "on": {"kind": "STATED_EVENT", "date": D(5), "state": "TRUE"}, "accelerates": True}]}


class Debt(unittest.TestCase):
    def test_plan_and_counterfactual_first_unpaid_amounts(self):
        # plan: 10 + 15 = 25 on the 7th; A1 30 on the 10th -> paid 25, unpaid 5; B1 5 on the 20th -> unpaid 5 (first: A1, 5)
        # EV accelerates A on the 5th: A1 30 due with 10 -> paid 10, unpaid 20; +15 on the 7th -> 15; B1 5 paid (first: A1 on the 5th, 20)
        res = DT.run(debt_plan(), debt_terms())
        self.assertEqual(res["plan"]["first_shortfall"]["obligation"], "A1")
        self.assertEqual(Fr(res["plan"]["first_shortfall_unpaid"]["unpaid"]), Fr(30) - (10 + 15))
        c = res["counterfactuals"][0]
        self.assertEqual((c["first_shortfall"]["obligation"], c["first_shortfall"]["date"]), ("A1", D(5)))
        self.assertEqual(Fr(c["first_shortfall_unpaid"]["unpaid"]), Fr(30) - 10)
        en = U(DT.html(res, "en", esc=html.escape)); fr = U(DT.html(res, "fr", esc=html.escape))
        self.assertIn("Plan as entered: first listed payment not paid: A1 (2026-12-10, unpaid when due: 5).", en)
        self.assertIn("first listed payment not paid: A1 (2026-12-05, unpaid when due: 20).", en)
        self.assertIn(f"premier paiement listé non payé{NB}: A1 (2026-12-10, impayé à l’échéance{NB}: 5).", fr)

    def test_split_when_the_same_day_order_decides(self):
        # opening 10, R 20 and A1 40 both on the 10th (B1 removed from the plan): payments first 40 - 10 = 30 unpaid; receipts first 40 - 30 = 10
        p = FP._base("R03-50 wf debt split", opening={"as_of": D(1), "pools": [FP._pool("10")]}, receipts=[rcpt("R", 10, "20")], obligations=[FP._ob("A1", 10, "40")])
        t = {"schema": DT.SCHEMA, "basis": "ASSUMPTION", "instruments": {"A": {"obligations": ["A1"]}},
             "triggers": [{"id": "EV", "instrument": "A", "on": {"kind": "STATED_EVENT", "date": D(5), "state": "TRUE"}, "accelerates": True}]}
        res = DT.run(p, t); u = res["plan"]["first_shortfall_unpaid"]
        self.assertIsNone(u["unpaid"]); self.assertEqual({x["order"]: Fr(x["unpaid"]) for x in u["by_scenario"]}, {"PAYMENTS_FIRST": Fr(30), "RECEIPTS_FIRST": Fr(10)})
        en = U(DT.html(res, "en", esc=html.escape))
        self.assertIn("A1 (2026-12-10, unpaid when due depends on the tested order: 30 (payments first) / 10 (receipts first); no single figure is given)", en)
        # accelerated to the 5th: only the opening 10 is there in both orders -> 30 unpaid, one figure
        self.assertEqual(Fr(res["counterfactuals"][0]["first_shortfall_unpaid"]["unpaid"]), Fr(40) - 10)
        self.assertNotIn('data-debt-plan-unpaid="30"', DT.html(res, "en", esc=html.escape))     # no headline figure when the order decides


class SameDayPriorityUnknown(unittest.TestCase):
    def test_the_day_is_the_unit_no_per_payment_figure(self):
        # R03-48 two_loans with A accelerated on the 10th and cross-default A>B: A2 50 and B1 60 both due on the 10th. Cash on the 10th:
        # 60 - 10 (A1 on the 5th) + 30 (6th) = 80 against 110 -> the day is short by 30 together; which of A2/B1 is unpaid is not stated.
        # The engine's listed-order row says A2 paid in full (unpaid 0): that per-payment figure must never be shown.
        sys.path.insert(0, str(pathlib.Path(__file__).parent))
        from test_v10_r0348_wf_debt_terms import two_loans
        t = {"schema": DT.SCHEMA, "basis": "ASSUMPTION", "instruments": {"A": {"obligations": ["A1", "A2"]}, "B": {"obligations": ["B1"]}},
             "triggers": [{"id": "EV", "instrument": "A", "on": {"kind": "STATED_EVENT", "date": D(10), "state": "TRUE"}, "accelerates": True}], "cross_default": [{"from": "A", "to": "B"}]}
        c = DT.run(two_loans(), t)["counterfactuals"][0]
        self.assertEqual(c["first_shortfall"]["obligation"], "A2")
        u = c["first_shortfall_unpaid"]
        self.assertIsNone(u["unpaid"]); self.assertEqual(u["basis"], "SAME_DAY_PRIORITY_UNKNOWN")
        self.assertEqual((u["day"]["payments"], Fr(u["day"]["day_shortfall"])), (["A2", "B1"], Fr(50 + 60) - (60 - 10 + 30)))
        en = U(DT.html(DT.run(two_loans(), t), "en", esc=html.escape)); fr = U(DT.html(DT.run(two_loans(), t), "fr", esc=html.escape))
        self.assertIn("A2 (2026-12-10, the payments due that day (A2, B1) are short by 30 together; which of them is unpaid depends on a priority that is not stated)", en)
        self.assertIn(f"les paiements dus ce jour-là (A2, B1) manquent ensemble de 30{NB}; lequel reste impayé dépend d’une priorité non indiquée", fr)
        self.assertNotIn("unpaid when due: 0", en)

    def test_other_states_give_no_figure(self):
        res = {"scenarios": [{"name": "S", "outcomes": {"obligations": [{"id": "X", "unpaid": "4"}]}}], "obligation_states": {"X": "NOT_DETERMINED_ELIGIBILITY_UNKNOWN"}}
        self.assertIsNone(DT.unpaid_when_due(res, "X")); self.assertEqual(DT.unpaid_text(None, "en"), "")


def loan_plan():
    """As R03-49 wd: facility F; draw 40 on the 3rd; opening 0.2; principal O2 40 due on the 31st."""
    return FP._base("R03-50 wf loan", opening={"as_of": D(1), "pools": [FP._pool("0.2")]}, facilities=[FP._fac(capacity="100")], actions=[FP._draw("D1", 3, "40")],
                    obligations=[FP._ob("O2", 31, "40")])


INTEREST = {"day_count": "ACT/365F", "rates": [{"from": D(1), "rate": "0.08"}], "start": D(3), "end": D(30), "pay_dates": [D(30)], "cash_run": "ADD_AS_PAYMENTS", "payment_rounding": {"places": 6, "rule": "HALF_EVEN"}}
T2 = {"schema": FTM.SCHEMA2, "basis": "ASSUMPTION", "instruments": {"L": {"obligations": ["O2"], "principal_source": {"facility": "F"}, "interest": INTEREST}}}
R0349_KEYS = {"schema", "terms_schema", "basis", "ref", "derived", "plan", "with_interest", "interest_not_added", "interest", "mapped_v2", "computed_cures", "observed_missed_payments",
              "covenant_headroom_min_cash", "counterfactuals", "unknown", "concentration", "conditional_funding", "legal_terms", "unsupported_terms", "limits", "reading_digest"}


class WithInterest(unittest.TestCase):
    def test_with_interest_first_payment_unpaid_amount(self):
        # interest 40 x 0.08 x 27/365 = 432/1825 = 0.23671232... -> 0.236712 (HALF_EVEN, 6 places), paid on the 30th.
        # cash 0.2 + 40 - 0.236712 = 39.963288 on the 31st; O2 40 -> unpaid 40 - 39.963288 = 0.036712
        res = FTM.run(loan_plan(), T2)
        inter = (Fr(40) * Fr("0.08") * 27 / 365)
        self.assertEqual(inter, Fr(432, 1825))
        rounded = Fr("0.236712"); self.assertLess(abs(inter - rounded), Fr(1, 2 * 10 ** 6))
        want = Fr(40) - (Fr("0.2") + 40 - rounded)
        self.assertIsNone(res["first_unpaid"]["plan"])                                            # the plan as entered pays everything
        self.assertEqual(Fr(res["first_unpaid"]["with_interest"]["unpaid"]), want); self.assertEqual(want, Fr("0.036712"))
        en, fr = U(FV.html2(res, "en")), U(FV.html2(res, "fr"))
        self.assertIn("Plan plus the stated interest payments: first listed payment not paid: O2 (2026-12-31, unpaid when due: 0.036712).", en)
        self.assertIn(f"O2 (2026-12-31, impayé à l’échéance{NB}: 0,036712)", fr)

    def test_saved_terms_replay_exactly_as_before(self):
        """The display annex sits outside reading_digest: the digest covers exactly the R03-49 keys, so a record saved by R03-49 replays."""
        res = FTM.run(loan_plan(), T2)
        self.assertEqual(set(res) - {"first_unpaid", "fx", "withheld", "min_cash_definition", "allocation_exact", "corrections"}, R0349_KEYS)   # R03-51 xd: min_cash_definition; R03-52 xd: allocation_exact, corrections (display annexes)
        body = {k: v for k, v in res.items() if k not in ("reading_digest", "first_unpaid", "min_cash_definition", "allocation_exact", "corrections")}
        self.assertEqual(w.digest(body), res["reading_digest"])
        self.assertNotIn("first_shortfall_unpaid", str(res["plan"])); self.assertNotIn("first_shortfall_unpaid", str(res["with_interest"]))


if __name__ == "__main__":
    unittest.main()


class ServedPages(unittest.TestCase):
    """The same figures on the running pages (/project/funding/stress and /project/funding/debt), EN and FR. FICTIONAL practice workspace."""
    @classmethod
    def setUpClass(cls):
        import tempfile
        import threading
        from v9.delta import desk as K, practice as PR, rproject
        from v9.delta.web import DeltaServer
        from test_v10_r0348_wf_debt_terms import two_loans
        cls.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(cls.tmp.name) / "p"); d = K.Desk(o["desk"])
        cls.pid = rproject.create(d, name="Sample", question="Test")["id"]
        p = two_loans(); cls.plan = FP.save(d, p, FP.preview(p)["token"], project=cls.pid)["id"]
        cls.srv = DeltaServer(o["workspace"], o["out"], port=0, desk_dir=o["desk"]); threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def go(self, path, **q):
        import urllib.parse
        import urllib.request
        with urllib.request.urlopen(f"http://127.0.0.1:{self.srv.server_address[1]}{path}?" + urllib.parse.urlencode(q), timeout=120) as r:
            return r.status, r.read().decode("utf-8")

    def test_stress_page(self):
        # two_loans: opening shocked to 20: 20 - 10 (A1, 5th) + 30 (6th) = 40 on the 20th against A2 50 -> unpaid 10 (R70 arrives on the 22nd)
        for lang, words in (("en", "Unpaid when due: 10."), ("fr", f"Impayé à l’échéance{NB}: 10.")):
            st, b = self.go("/project/funding/stress", pid=self.pid, plan=self.plan, lang=lang, go="1", k="1", sh_1_kind="CASH", sh_1_item="ops", sh_1_vals="20")
            self.assertEqual(st, 200); self.assertIn(words, U(b)); self.assertIn('data-stress-unpaid="10"', b)
            self.assertEqual(Fr(50) - (20 - 10 + 30), 10)

    def test_debt_page(self):
        # trigger EV accelerates A on the 10th (no cross-default): A2 50 moves to the 10th: 60 - 10 + 30 = 80 -> paid, 30 left; B1 60 on the 25th:
        # 30 + 70 (22nd) = 100 -> paid. No counterfactual shortfall; the plan as entered pays everything -> "none", no unpaid figure.
        q = dict(go="1", pfx="2", basis="ASSUMPTION", inst_1="A", inst_1_obs="A1, A2", inst_2="B", inst_2_obs="B1", tr_1_ins="A", tr_1_kind="STATED_EVENT", tr_1_date=D(10), tr_1_state="TRUE", tr_1_acc="1")
        st, b = self.go("/project/funding/debt", pid=self.pid, plan=self.plan, lang="en", **q); self.assertEqual(st, 200)
        self.assertNotIn("unpaid when due", U(b))
        # with cross-default A>B, A2 and B1 are both due on the 10th: the day is short by 110 - 80 = 30 together (no per-payment figure)
        for lang, words in (("en", "the payments due that day (A2, B1) are short by 30 together"), ("fr", f"les paiements dus ce jour-là (A2, B1) manquent ensemble de 30{NB};")):
            st, b = self.go("/project/funding/debt", pid=self.pid, plan=self.plan, lang=lang, **dict(q, xd="A>B")); self.assertEqual(st, 200)
            self.assertIn(words, U(b))
