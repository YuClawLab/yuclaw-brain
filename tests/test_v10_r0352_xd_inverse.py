"""R03-52 xd (XD-INV-03; MASTER s7 "Test inverse thresholds below, at and above"; FN-42). The bounded receipt inverse (every listed payment
paid) stopped with INVALID_CANDIDATE (PREDICATE_UNDECIDABLE) at the stated plan whenever ANY payment was short under the two tested allocation
rules but payable by a split, even when another payment is short under EVERY allocation, which already decides "every listed payment paid"
as not met. The search then gave no threshold at all. Found by the R03-52 xd enumeration challenge (W/challenge/challenge_xd_r0352.py).
Plan: accounts a (x, y) 5, b (x) 5, c (p, x) 4, r (any use) 0; O1 10 (x) on 02-18; receipt R1 into r on 03-17 (varied); O2 3 (y) on 03-21;
O3 5 (p) on 04-06. By hand: O1 takes all of b (5) and 5 more from a / c; O2 needs a, O3 needs c or r. Best: O1 = b 5 + a 2 + c 3, leaving a 3
for O2 and c 1 + R1 for O3: every payment is paid iff R1 >= 4. Below 4, O3 is short under every allocation (DOES_NOT_MEET); at 4 a split pays
everything (the tested rules may not: not decided, the search stops there: never a threshold above 4); above (domain from 5): from 5.
Nearby (unchanged): with a target payment the predicate keeps the R03-51 rule. Expected values by enumeration HERE. FICTIONAL figures.
Worker check (Claude), not independent."""
import itertools
import unittest

from v9.delta import finverse as FI, fplan as FP

USE = {"a": {"x", "y"}, "b": {"x"}, "c": {"p", "x"}, "r": {"x", "y", "p"}}


def all_paid(r1):
    """Enumerate every integer split of O1 (10) over a, b, c; then O2 (3, y) from a or r; O3 (5, p) from c or r. True iff some split pays all."""
    for fa, fb in itertools.product(range(6), range(6)):
        fc = 10 - fa - fb
        if not 0 <= fc <= 4:
            continue
        a, c, r = 5 - fa, 4 - fc, r1
        for ga in range(0, min(a, 3) + 1):                       # O2 from a then r
            gr = 3 - ga
            if gr <= r and c + (r - gr) >= 5:
                return True
    return False


def plan():
    pools = [("a", "5", ["x", "y"]), ("b", "5", ["x"]), ("c", "4", ["p", "x"]), ("r", "0", FP.ANY)]
    p = FP._base("R03-52 xd inverse (FICTIONAL)", opening={"as_of": "2027-01-01", "pools": [FP._pool(a, uses=u, key=k, label=k.upper()) for k, a, u in pools]})
    p["horizon_end"] = "2027-12-31"; p["semantics"] = FP.NEW_DRAFT_SEMANTICS
    p["obligations"] = [dict(FP._ob(i, 1, a, use=u), date=d) for i, a, u, d in (("O1", "10", "x", "2027-02-18"), ("O2", "3", "y", "2027-03-21"), ("O3", "5", "p", "2027-04-06"))]
    p["receipts"] = [{"id": "R1", "date": "2027-03-17", "amount": "0", "pool": "r", "entity": FP.E0, "permitted_uses": FP.ANY, "label": "R1", "origin": "ASSUMPTION", "timing": "CONFIRMED"}]
    return p


class InverseBelowAtAbove(unittest.TestCase):
    def test_reference(self):
        self.assertEqual(next(x for x in range(41) if all_paid(x)), 4)

    def test_below_at_and_above(self):
        r = FI.inverse(plan(), "R1", 0, 40, 60)
        self.assertEqual([(t["value"], t["status"]) for t in r["tested"]][:4], [("0", "DOES_NOT_MEET"), ("1", "DOES_NOT_MEET"), ("2", "DOES_NOT_MEET"), ("3", "DOES_NOT_MEET")])
        at = r["tested"][4]
        self.assertEqual(at["value"], "4")
        self.assertIn((r["outcome"], at["status"]), (("THRESHOLD_FOUND", "MEETS"), ("INVALID_CANDIDATE", "INVALID")))
        self.assertNotEqual(r.get("threshold"), None) if r["outcome"] == "THRESHOLD_FOUND" else self.assertIsNone(r.get("threshold"))
        self.assertEqual(FI.inverse(plan(), "R1", 0, 3, 60)["outcome"], "NO_SOLUTION")                    # below: every value fails, decided
        hi = FI.inverse(plan(), "R1", 5, 7, 60)                                                         # above: the first value of the domain
        self.assertEqual((hi["outcome"], hi.get("threshold") or hi["tested"][0]["value"]), (hi["outcome"], "5"))
        self.assertIn(hi["outcome"], ("THRESHOLD_FOUND", "INVALID_CANDIDATE"))

    def test_nearby_target_rule_unchanged(self):
        r = FI.inverse(plan(), "R1", 0, 3, 60, target="O2")                    # O2 alone: payable by a split at 0: not decided (R03-51 rule)
        self.assertEqual(r["outcome"], "INVALID_CANDIDATE")


if __name__ == "__main__":
    unittest.main()
