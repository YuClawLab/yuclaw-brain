"""R03-52 xd (XD-UNPAID-RANGE; MASTER s7 "Allocation-aware triggers and risk scan": "Preserve an unavoidable shortfall through every layer";
"First unpaid date: show the amount due, applied, remaining ..."). A payment short under EVERY allocation of the eligible cash is shown with
the unpaid amount the two tested allocation rules leave. That figure can be larger than what the best split leaves: pools a (x) 10,
b (x, p) 10, c (x, y, z) 10; X 15 (use x) on 2027-02-01; P 15 (use p) on 2027-03-01. Both tested rules pay X with 10 from one of a / c and
5 from b, leaving b 5: P short by 10. Paying X with a 10 + c 5 leaves b 10: P short by 5, and no split does better (only b can pay P).
So "short by 10" overstates the unavoidable shortfall: it is at least 5. Now the debt page and the risk-scan alert state the exact minimum beside
the tested rules' figure. Nearby (unchanged): X 5 -> the rules and the best split both leave 5 short: no added sentence, no added field.
The minimum is computed HERE by enumerating every integer split of X (no engine code). FICTIONAL figures. Worker check (Claude), not independent."""
import html as _html
import pathlib
import re
import sys
import unittest

from v9.delta import debtterms as DT, fplan as FP, riskscan as RS, riskscan_view as RV

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_v10_r0352_xd_debt import POOLS, miss_terms, plan_of  # noqa: E402

U = lambda h: re.sub(r"[ \t\r\n]+", " ", re.sub("<[^>]+>", " ", _html.unescape(h)))  # noqa: E731


def least_short(x_amount, p_amount=15):
    """min over every integer split of X between a, b, c (its eligible pools) of P's shortfall, P payable from b only."""
    best = None
    for fa in range(0, 11):
        for fb in range(0, 11):
            fc = x_amount - fa - fb
            if 0 <= fc <= 10:
                s = max(0, p_amount - (10 - fb))
                best = s if best is None else min(best, s)
    return best


def plan(x=15):
    return plan_of(POOLS, [("X", x, "x", "2027-02-01"), ("P", 15, "p", "2027-03-01")])


class UnavoidableShortfallMinimum(unittest.TestCase):
    def test_reference(self):
        self.assertEqual((least_short(15), least_short(5)), (5, 5))

    def test_exact_reading_and_debt_page(self):
        r = FP.run(plan()); x = DT.exact_reading(plan(), r)
        self.assertEqual((x["first_confirmed"]["obligation"], x["first_confirmed_unpaid"]["unpaid"], x["first_confirmed_unpaid_at_least"]), ("P", "10", str(least_short(15))))
        res = DT.run(plan(), miss_terms())
        for lang, w in (("en", "P: under the best split of the eligible cash it is still short by at least 5; the amount above is what the two tested allocation rules leave."),
                        ("fr", "P : avec la meilleure répartition de la trésorerie admissible, il reste à court d’au moins 5 ; le montant ci-dessus est celui que laissent les deux règles d’affectation testées.")):
            h = DT.html(res, lang, esc=_html.escape)
            self.assertIn('data-debt-unpaid-at-least="5"', h)
            self.assertIn(w, U(h))

    def test_risk_alert(self):
        f = next(f for f in RS.scan_plan(plan()) if f["code"] == "FIRST_UNMET_PAYMENT")
        self.assertEqual((f["severity"], f["basis"]["classification"], f["basis"]["unpaid"], f["basis"]["unpaid_at_least_any_allocation"]), ("HIGH", "FAILED_OBLIGATION", "10", "5"))
        self.assertIn("Under the best split of the eligible cash it is still short by at least 5; the unpaid amount above is what the two tested allocation rules leave.", RV.describe(f, "en")["basis"])
        self.assertIn("il reste à court d’au moins 5 ; le montant impayé ci-dessus", RV.describe(f, "fr")["basis"])

    def test_nearby_equal_minimum_adds_nothing(self):
        r = FP.run(plan(5)); x = DT.exact_reading(plan(5), r)
        self.assertEqual((x["first_confirmed_unpaid"]["unpaid"], x["first_confirmed_unpaid_at_least"]), ("5", "5"))
        self.assertNotIn("data-debt-unpaid-at-least", DT.html(DT.run(plan(5), miss_terms()), "en", esc=_html.escape))
        f = next(f for f in RS.scan_plan(plan(5)) if f["code"] == "FIRST_UNMET_PAYMENT")
        self.assertNotIn("unpaid_at_least_any_allocation", f["basis"])


if __name__ == "__main__":
    unittest.main()
