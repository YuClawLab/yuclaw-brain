"""R03-52 xf (MASTER §6: preserve the 23 corrected wrong outcomes with DISTINCT regression evidence). Three of the R03-51 regression nodes
fail on the affected old build (R03-50C ae3b93ab) only through a missing key or a parse error, before they reach the wrong outcome the
customer saw. These nodes observe that outcome through an interface the old build already had (the page text), so each fails on ae3b93ab
for the intended reason and passes after. Worker check (Claude), not independent. FICTIONAL plans (USD millions). Expected values by hand.

XD-DEBT-01 (first unpaid payment): opening 10 (any use); O1 30 due on the 10th. By hand: paid 10, unpaid 20, due 30, USD. R03-50 printed
only "unpaid when due: 20"; the customer could not see what was due or paid.
XD-DEBT-02 (minimum cash): minimum 10; opening 20 any use + 30 escrow (capex only); P 15 on the 10th. By hand: total cash after P = 35 (never
below 10); cash free for any use = 5 < 10 on the 10th. R03-50 read total cash only and said nothing (the covenant looked held).
XJ-THR-01 (French floor "0,5"): one half. R03-50 previewed "au moins à 5" (ten times the amount typed) and saved 5."""
import html
import pathlib
import re
import sys
import tempfile
import unittest

from v9.delta import debtterms as DT, desk as K, fplan as FP, practice as PR, question_view as QV

sys.path.insert(0, str(pathlib.Path(__file__).parent))

D = FP._d
U = lambda s: re.sub(r"[ \t\r\n  ]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s)))  # noqa: E731


class DebtPagesShowTheCorrectedOutcome(unittest.TestCase):
    def test_xd_debt_01_first_unpaid_page_names_due_and_paid(self):
        p = FP._base("R03-52 xf trace XD-DEBT-01 (FICTIONAL)", opening={"as_of": D(1), "pools": [FP._pool("10")]}, obligations=[FP._ob("O1", 10, "30")])
        res = DT.run(p, {"schema": DT.SCHEMA, "basis": "ASSUMPTION", "instruments": {"A": {"obligations": ["O1"]}}})
        en = U(DT.html(res, "en", esc=html.escape)); fr = U(DT.html(res, "fr", esc=html.escape))
        self.assertIn("Due 30 USD on " + D(10) + ", paid 10", en)                      # 30 due, 10 paid (by hand)
        self.assertIn("Dû 30 USD le " + D(10) + ", payé 10", fr)

    def test_xd_debt_02_min_cash_page_names_the_any_use_breach(self):
        p = FP._base("R03-52 xf trace XD-DEBT-02 (FICTIONAL)", opening={"as_of": D(1), "pools": [FP._pool("20"), FP._pool("30", uses=["capex"], key="esc", label="Escrow")]},
                     obligations=[FP._ob("P", 10, "15")])
        t = {"schema": DT.SCHEMA, "basis": "ASSUMPTION", "instruments": {"A": {"obligations": ["P"]}},
             "triggers": [{"id": "M", "instrument": "A", "on": {"kind": "MIN_CASH", "amount": "10"}, "accelerates": False}]}
        res = DT.run(p, t)
        for lang, words in (("en", "the terms do not say which cash counts"), ("fr", "les modalités ne disent pas quelle trésorerie compte")):
            page = U(DT.html(res, lang, esc=html.escape))
            self.assertIn(words, page, lang)                                            # any-use cash 5 < 10 on the 10th: never silently held
            self.assertIn(D(10), page, lang)
        t["triggers"][0]["on"]["amount"] = "3"                                          # nearby case: 5 and 35 both >= 3 -> no note
        self.assertNotIn("the terms do not say which cash counts", U(DT.html(DT.run(p, t), "en", esc=html.escape)))


class FrenchFloorPreview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(cls.tmp.name) / "p", f15_whole_units=True); cls.d = K.Desk(o["desk"])
        f = PR.seed_f15(cls.d, o["root"], with_question=True, whole_units=True); cls.tkr = f["Q"]["ticker"]

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def _page(self, lang, thr):
        page = QV.v_question(self.d, lang, {"company": [self.tkr]}); page = page.decode() if isinstance(page, bytes) else page
        case = re.search(r'<select[^>]*name="case"[^>]*>.*?<option value="([0-9a-f]{64})"', page, re.S).group(1)
        q = {"company": [self.tkr], "case": [case], "tpl": ["FLOOR"], "op": [">="], "thr": [thr]}
        page = QV.v_question(self.d, lang, q, csrf="t"); page = page.decode() if isinstance(page, bytes) else page
        base = re.search(r'<select[^>]*name="base"[^>]*>.*?<option value="([^"]+)"', page, re.S)
        per = re.findall(r'<select[^>]*name="from"[^>]*>(.*?)</select>', page, re.S)
        if base:
            q["base"] = [html.unescape(base.group(1))]
        if per:
            p0 = re.findall(r'<option value="([^"]+)"', per[0])[0]; q["from"] = [p0]; q["through"] = [p0]
        page = QV.v_question(self.d, lang, q, csrf="t")
        return U(page.decode() if isinstance(page, bytes) else page)

    def test_xj_thr_01_french_half_is_never_previewed_as_five(self):
        t = self._page("fr", "0,5")
        self.assertNotIn("au moins à 5 ", t)                                            # one half, never ten times the amount typed
        self.assertNotIn("au moins à 5,", t)

    def test_nearby_french_whole_number_unchanged(self):
        t = self._page("fr", "5")                                                       # a whole 5 is still 5
        self.assertIn("au moins à 5", t)


if __name__ == "__main__":
    unittest.main()
