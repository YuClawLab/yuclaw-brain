"""R03-48 wf (order s14): bounded multi-variable search (yuclaw.fplan-search/1). FICTIONAL figures (USD millions, December 2026). Worker
check (Claude), not independent. NEW: the module does not exist on 30f57341 (evidence wf/before_30f57341_search.txt).

Reference (hand arithmetic, independent of the product): opening O on the 1st; loan draw X on the 3rd with its own stated repayment L on
the 20th; payment 30 on the 5th; receipt R on the 15th.  The 5th: O + X - 30 >= 0;  the 20th: O + X - 30 + R - L >= 0.
Loan options (X, L): (10, 11), (30, 34), (60, 85) — the largest loan carries a repayment that breaks the 20th: a larger loan increases a later
payment, and the outcome along the loan options is fails, works, fails (not monotone)."""
import html as _html
import itertools
import re
import unittest

from v9.delta import fplan as FP, msearch as MS
from v9.delta.contracts import DeltaRefusal

LOANS = [("10", "11"), ("30", "34"), ("60", "85")]
OPEN = ["10", "30"]
RCPT = ["40", "50"]


def ref(o, x, l_, r):
    o, x, l_, r = map(int, (o, x, l_, r))
    return "WORKS" if o + x - 30 >= 0 and o + x - 30 + r - l_ >= 0 else "FAILS"


def plan():
    return FP._base("R03-48 wf search", opening={"as_of": FP._d(1), "pools": [FP._pool("10")]}, facilities=[FP._fac("F", capacity="100")], actions=[FP._draw("D", 3, "10")],
                    obligations=[FP._ob("P", 5, "30"), FP._ob("LR", 20, "11", label="Loan repayment")],
                    receipts=[{"id": "R", "date": FP._d(15), "amount": "40", "pool": "ops", "entity": FP.E0, "permitted_uses": FP.ANY, "label": "Receipt", "origin": "ASSUMPTION", "timing": "CONFIRMED"}])


def spec(**kw):
    return dict({"schema": MS.SCHEMA, "variables": [
        {"name": "loan", "current": 0, "options": [{"label": f"{x} (repay {l_})", "set": [{"where": "action", "id": "D", "field": "gross", "value": x}, {"where": "obligation", "id": "LR", "field": "amount", "value": l_}]} for x, l_ in LOANS]},
        {"name": "opening", "current": 0, "options": [{"label": o, "set": [{"where": "pool", "id": "ops", "field": "amount", "value": o}]} for o in OPEN]},
        {"name": "receipt", "current": 0, "options": [{"label": r, "set": [{"where": "receipt", "id": "R", "field": "amount", "value": r}]} for r in RCPT]}]}, **kw)


class BoundedSearch(unittest.TestCase):
    def test_every_combination_matches_the_reference(self):
        res = MS.run(plan(), spec())
        want = {(li, oi, ri): ref(OPEN[oi], *LOANS[li], RCPT[ri]) for li, oi, ri in itertools.product(range(3), range(2), range(2))}
        got = {idx: MS.evaluate(plan(), spec(), idx)["outcome"] for idx in want}
        self.assertEqual(got, want)
        self.assertEqual((res["searched"], res["pruned"], res["counts"]["WORKS"], res["counts"]["FAILS"]), (12, 0, sum(v == "WORKS" for v in want.values()), sum(v == "FAILS" for v in want.values())))

    def test_witness_recovery_ties_and_forward_replay(self):
        res = MS.run(plan(), spec())
        self.assertEqual(ref("10", "10", "11", "40"), "FAILS")                       # 10 + 10 - 30 = -10 on the 5th
        self.assertEqual(res["failure_witness"]["first_shortfall"], {"obligation": "P", "date": FP._d(5)})
        self.assertEqual(sorted(tuple(r_["changed"]) for r_ in res["recovery"]), [("loan",), ("opening",)])   # one change each; a tie
        self.assertTrue(res["recovery_ties"]); self.assertTrue(all(r_["verified"] for r_ in res["recovery"]))
        self.assertEqual(res["global_result"], "NOT_ESTABLISHED")

    def test_larger_loan_increases_later_payment(self):
        self.assertEqual([ref("10", x, l_, "40") for x, l_ in LOANS], ["FAILS", "WORKS", "FAILS"])          # 30 + 40 - 85 = -15 on the 20th
        res = MS.run(plan(), spec())
        nm = [x for x in res["non_monotone"] if x["variable"] == "loan" and x["others"] == {"opening": "10", "receipt": "40"}]
        self.assertEqual(nm[0]["outcomes_in_listed_order"], ["FAILS", "WORKS", "FAILS"])
        biggest = MS.evaluate(plan(), spec(), (2, 0, 0))
        self.assertEqual(biggest["detail"], {"obligation": "LR", "date": FP._d(20)})
        ctl = {(c["variable"], c["to"]) for c in res["controls"]}
        self.assertIn(("loan", "30 (repay 34)"), ctl); self.assertNotIn(("loan", "60 (repay 85)"), ctl); self.assertNotIn(("receipt", "50"), ctl)

    def test_limits_and_inputs(self):
        with self.assertRaises(DeltaRefusal) as ex:
            MS.run(plan(), spec(limit=11))
        self.assertEqual(ex.exception.code, "SEARCH_LIMIT")
        bad = spec(); bad["variables"][0]["options"][0]["set"][0]["id"] = "NOPE"
        with self.assertRaises(DeltaRefusal) as ex:
            MS.run(plan(), bad)
        self.assertEqual(ex.exception.code, "SEARCH_INPUT")

    def test_en_fr(self):
        res = MS.run(plan(), spec())
        vis = lambda h: re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", h)))  # noqa: E731
        en, fr = vis(MS.html(res, "en", esc=_html.escape)), vis(MS.html(res, "fr", esc=_html.escape))
        self.assertIn(f"The plan as stated fails: first listed payment not paid P on {FP._d(5)}.", en)
        self.assertIn("12 combinations tested", en); self.assertIn("Not monotone: along loan the results are fails, works, fails.", en)
        self.assertIn(f"Le plan tel qu’indiqué échoue : premier paiement listé non payé P le {FP._d(5)}.", fr)
        self.assertIn("Non monotone : selon loan, les résultats sont échoue, fonctionne, échoue.", fr)


if __name__ == "__main__":
    unittest.main()
