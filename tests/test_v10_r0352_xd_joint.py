"""R03-52 xd (XD-JOINT-07; MASTER s7: "Preserve an unavoidable shortfall through every layer"; FN-22, FN-42). Found by the R03-52 xd
enumeration challenge (W/challenge/challenge_xd_r0352.py, 8 of 153 generated plans, the same on bc0b96a6).
Plan: a (p, x, y) 5, b (x, y) 1, c (p, x, y) 3; receipt R1 5 into b on 02-08; O1 8 (y) 02-17; O2 6 (p) 03-26; O3 6 (p) 04-16.
By hand: 14 in all; O1 takes 8, at least 2 of it from a or c (b holds 6); O2 + O3 need 12 from a and c, which hold 8 together: at most 6 of
them can be paid. Each of O2, O3 alone is payable by some allocation, so neither is "short under every allocation", and the product said
only "depends on which cash pays first" (MEDIUM, no amount) on the risk scan and nothing on the debt page, although a missed payment is
CERTAIN: every allocation leaves at least 6 unpaid. Now the exact reading, the debt page and the risk alert state it (EN/FR), and the
receipt inverse decides such a value as not met instead of stopping. Nearby: a plan where a split pays everything states nothing more.
The bound is computed HERE by enumerating every split. FICTIONAL figures. Worker check (Claude), not independent."""
import html as _html
import itertools
import pathlib
import re
import sys
import unittest

from v9.delta import allocexact as AX, debtterms as DT, finverse as FI, fplan as FP, riskscan as RS, riskscan_view as RV

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_v10_r0352_xd_debt import miss_terms, plan_of  # noqa: E402

U = lambda h: re.sub(r"[ \t\r\n]+", " ", re.sub("<[^>]+>", " ", _html.unescape(h)))  # noqa: E731
POOLS = [("a", 5, ["p", "x", "y"]), ("b", 1, ["x", "y"]), ("c", 3, ["p", "x", "y"])]


def plan(r1=5):
    return plan_of(POOLS, [("O1", 8, "y", "2027-02-17"), ("O2", 6, "p", "2027-03-26"), ("O3", 6, "p", "2027-04-16")], receipts=[("R1", r1, "b", ["x", "y"], "2027-02-08")])


def least_unpaid(r1=5):
    """min over every integer split of O1 between a, b, c of what O2 + O3 (paid from a and c only) leave unpaid; O1 must be paid in full."""
    best = None
    for fa, fb in itertools.product(range(6), range(1 + r1 + 1)):
        fc = 8 - fa - fb
        if 0 <= fc <= 3 and fb <= 1 + r1:
            left = (5 - fa) + (3 - fc); paid = min(6, left) + min(6, max(0, left - 6))
            best = 12 - paid if best is None else min(best, 12 - paid)
    return best


class JointShortfall(unittest.TestCase):
    def test_reference(self):
        self.assertEqual(least_unpaid(), 6)

    def test_states_and_exact_bound(self):
        r = FP.run(plan())
        self.assertNotIn("SHORT_WHEN_DUE", [v for k, v in r["obligation_states"].items() if k == "O2"])
        self.assertEqual(AX.jointly_short(plan(), r), str(least_unpaid()))
        self.assertEqual(DT.exact_reading(plan(), r)["unpaid_under_every_allocation_at_least"], "6")

    def test_debt_page_and_alert(self):
        h = DT.html(DT.run(plan(), miss_terms(ob="O2")), "en", esc=_html.escape)
        self.assertIn('data-debt-joint="1"', h)
        self.assertIn("at least 6 is left unpaid under every allocation, so a missed payment is certain", U(h))
        self.assertIn("au moins 6 reste impayé quelle que soit l’affectation ; un paiement manqué est donc certain", U(DT.html(DT.run(plan(), miss_terms(ob="O2")), "fr", esc=_html.escape)))
        f = next(f for f in RS.scan_plan(plan()) if f["code"] == "FIRST_UNMET_PAYMENT")
        self.assertEqual(f["basis"]["unpaid_under_every_allocation_at_least"], "6")
        self.assertIn("Yet no allocation pays every listed payment: at least 6 is left unpaid under every allocation", RV.describe(f, "en")["basis"])
        self.assertIn("au moins 6 reste impayé quelle que soit l’affectation", RV.describe(f, "fr")["basis"])

    def test_nearby_split_pays_everything(self):
        p = plan_of(POOLS, [("O1", 8, "y", "2027-02-17"), ("O2", 6, "p", "2027-03-26")], receipts=[("R1", 5, "b", ["x", "y"], "2027-02-08")])
        r = FP.run(p)
        self.assertIsNone(AX.jointly_short(p, r))
        self.assertNotIn("unpaid_under_every_allocation_at_least", DT.exact_reading(p, r))
        self.assertNotIn("data-debt-joint", DT.html(DT.run(p, miss_terms(ob="O2")), "en", esc=_html.escape))

    def test_inverse_decides_not_met(self):
        dec, meets, why = FI._judge(FP.run(plan()), None, plan())
        self.assertEqual((dec, meets, why), (True, False, ""))


if __name__ == "__main__":
    unittest.main()
