"""R03-51 xd (FN-40, FN-43, A06.01, A06.04, LIM-25, LIM-28; XD-SRCH-01): the combined-shock stress page and the bounded search called a
single switch from works to fails "not monotone" (a cash shock listed 60 as stated, 30, 20 reads works, works, fails: one switch, monotone),
and the stress page printed only the variable's name. Now one switch in either direction is monotone; the listed order stays the reported
contract (R03-49 wd), and a one-number or one-date option is also read in increasing value, so a reader sees when the listed order alone
makes it look non-monotone. Sentences in words EN/FR. A full small grid is compared with an independent enumeration.
FICTIONAL plans. Worker check (Claude), not independent. Expected outcomes are hand cash arithmetic written here."""
import html
import itertools
import re
import pathlib
import sys
import unittest

from v9.delta import fplan as FP, fstress as FS, fterms_view as FV, msearch as MS

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_v10_r0348_wf_debt_terms import rcpt, two_loans  # noqa: E402

D = FP._d
U = lambda s: re.sub(r"[ \t\r\n]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).replace("\u00a0 ", "\u00a0")  # noqa: E731


class Monotone(unittest.TestCase):
    def test_cash_shock_one_switch_is_monotone(self):
        # two_loans: opening 60; A1 10 (5th), R30 (6th), A2 50 (20th), R70 (22nd), B1 60 (25th). Cash c: the 20th needs c - 10 + 30 >= 50 -> c >= 30.
        # values as stated 60, 30, 20: works, works, fails -> ONE switch: monotone
        want = ["WORKS" if c >= 30 else "FAILS" for c in (60, 30, 20)]
        self.assertEqual(want, ["WORKS", "WORKS", "FAILS"])
        r = FS.shocks(two_loans(), [{"kind": "CASH", "pool": "ops", "values": ["30", "20"]}])
        self.assertEqual([c["outcome"] for c in r["cases"]], want)
        self.assertEqual(r["non_monotone"], [])

    def test_unsorted_values_are_read_in_value_order(self):
        # values as stated 60, then 20, 45: listed 60 W, 20 F, 45 W (two switches, reported); in value order 20 F, 45 W, 60 W: one switch
        r = FS.shocks(two_loans(), [{"kind": "CASH", "pool": "ops", "values": ["20", "45"]}])
        self.assertEqual([c["outcome"] for c in r["cases"]], ["WORKS", "FAILS", "WORKS"])
        x, = r["non_monotone"]
        self.assertEqual((x["outcomes_in_value_order"], x["monotone_in_value_order"]), (["FAILS", "WORKS", "WORKS"], True))
        self.assertIn("In increasing value (20, 45, 60 (as stated)) the results are fails, works, works: one switch, monotone.", MS.nm_text(x, "en"))
        self.assertIn("Par valeur croissante (20, 45, 60 (as stated)), les résultats sont échoue, fonctionne, fonctionne\u00a0: un seul changement, monotone.", MS.nm_text(x, "fr"))

    def test_genuinely_non_monotone_bundle_is_still_reported_in_words(self):
        # opening 10, loan draw X on the 3rd repaid L on the 20th, payment 30 on the 5th, receipt 40 on the 15th:
        # (10, 11) fails on the 5th; (30, 34) works; (60, 85) fails on the 20th (10 + 60 - 30 + 40 - 85 = -5): fails, works, fails
        p = FP._base("xd search", opening={"as_of": D(1), "pools": [FP._pool("10")]}, facilities=[FP._fac("F", capacity="100")], actions=[FP._draw("D", 3, "10")],
                     obligations=[FP._ob("P", 5, "30"), FP._ob("LR", 20, "11")], receipts=[rcpt("R", 15, "40")])
        sp = {"schema": MS.SCHEMA, "variables": [{"name": "loan", "current": 0, "options": [{"label": f"{x}/{l_}", "set": [{"where": "action", "id": "D", "field": "gross", "value": x},
                                                                                                                         {"where": "obligation", "id": "LR", "field": "amount", "value": l_}]} for x, l_ in (("10", "11"), ("30", "34"), ("60", "85"))]}]}
        r = MS.run(p, sp)
        self.assertEqual([(x["variable"], x["outcomes_in_listed_order"], "outcomes_in_value_order" in x) for x in r["non_monotone"]], [("loan", ["FAILS", "WORKS", "FAILS"], False)])
        self.assertIn("Not monotone: along loan the results are fails, works, fails.", MS.html(r, "en", esc=str))
        self.assertIn("Non monotone : selon loan, les résultats sont échoue, fonctionne, échoue.", MS.html(r, "fr", esc=str))

    def test_value_order_non_monotone_one_number(self):
        # receipt R on the 15th of amount a; payment 30 on the 5th from opening 30 (always paid); LR 20 on the 20th; a stated cap makes nothing
        # non-monotone in money, so use a DATE-free single-number variable whose larger value FAILS: the payment P amount itself.
        p = FP._base("xd one number", opening={"as_of": D(1), "pools": [FP._pool("30")]}, obligations=[FP._ob("P", 5, "10")])
        sp = {"schema": MS.SCHEMA, "variables": [{"name": "P", "current": 0, "options": [{"label": v, "set": [{"where": "obligation", "id": "P", "field": "amount", "value": v}]} for v in ("10", "40", "20", "35")]}]}
        r = MS.run(p, sp)
        want = {v: ("WORKS" if int(v) <= 30 else "FAILS") for v in ("10", "40", "20", "35")}
        self.assertEqual([MS.evaluate(p, sp, (i,))["outcome"] for i in range(4)], [want[v] for v in ("10", "40", "20", "35")])
        x, = r["non_monotone"]                                                         # listed order W, F, W, F (3 switches); by value 10 20 35 40: W W F F
        self.assertEqual((x["labels_in_value_order"], x["outcomes_in_value_order"], x["monotone_in_value_order"]), (["10", "20", "35", "40"], ["WORKS", "WORKS", "FAILS", "FAILS"], True))


class DateOrder(unittest.TestCase):
    def test_receipt_dates_in_date_order(self):
        # R70 (70, as stated on the 22nd) moved to the 26th, then the 24th: B1 60 on the 25th has 60 - 10 + 30 - 50 = 30 without it -> it must
        # arrive by the 25th. listed: 22nd W, 26th F, 24th W (two switches, reported); by date: 22nd W, 24th W, 26th F (one switch)
        r = FS.shocks(two_loans(), [{"kind": "TIMING", "receipt": "R70", "values": [D(26), D(24)]}])
        self.assertEqual([c["outcome"] for c in r["cases"]], ["WORKS", "FAILS", "WORKS"])
        x, = r["non_monotone"]
        self.assertEqual((x["outcomes_in_value_order"], x["monotone_in_value_order"]), (["WORKS", "WORKS", "FAILS"], True))


class StressPageWords(unittest.TestCase):
    def test_stress_page_sentence_not_bare_name(self):
        r = FS.shocks(two_loans(), [{"kind": "CASH", "pool": "ops", "values": ["20", "45"]}])
        for lang, w in (("en", "Not monotone: along CASH:ops the results are works, fails, works."), ("fr", "Non monotone\u00a0: selon CASH:ops, les résultats sont fonctionne, échoue, fonctionne.")):
            h = U(FV.stress_html({"removals": None, "shocks": r}, lang))
            self.assertIn(w, h)


class FullGrid(unittest.TestCase):
    def test_two_shocks_full_grid_against_enumeration(self):
        # cash c in {60, 30, 20, 10}; receipt R70 (22nd) x {1, 0.5}: the 20th needs c - 10 + 30 >= 50 -> c >= 30; the 25th needs c - 10 + 30 - 50 + 70 r - 60 >= 0 -> c + 70 r >= 90
        cs, rs = (60, 30, 20, 10), (1, "0.5")
        r = FS.shocks(two_loans(), [{"kind": "CASH", "pool": "ops", "values": ["30", "20", "10"]}, {"kind": "FX", "receipt": "R70", "values": ["0.5"]}])
        from fractions import Fraction as Fr
        want = ["WORKS" if c >= 30 and c + 70 * Fr(str(x)) >= 90 else "FAILS" for c, x in itertools.product(cs, rs)]
        self.assertEqual([c["outcome"] for c in r["cases"]], want)
        self.assertEqual((r["explored"], r["pruned"]), (8, 0))


if __name__ == "__main__":
    unittest.main()
