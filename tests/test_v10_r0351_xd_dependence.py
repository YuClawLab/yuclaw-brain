"""R03-51 xd (FN-40..43, A06.01..A06.03, LIM-13, LIM-25, LIM-28): financing dependence beyond eight (and beyond the risk scan's 24) sources,
groups with a declared budget, and the bounded inverse at and on either side of its threshold. FICTIONAL plans (USD millions).
Worker check (Claude), not independent. Expected values come from exact enumeration written here (Fraction arithmetic over the stated
amounts and dates; itertools over the candidate sets), never from product output."""
import itertools
import pathlib
import sys
import unittest
from fractions import Fraction as Fr

from v9.delta import fplan as F, fstress as FS, finverse as I, riskscan as RS

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_v10_r0348_wf_debt_terms import rcpt  # noqa: E402


def draws(n, need, sizes=None):
    """Opening 0; n draws D01.. of the stated sizes (default 1 each) on the 2nd; one payment P of `need` on the 3rd."""
    sizes = sizes or ["1"] * n
    return F._base("R03-51 xd dependence", opening={"as_of": F._d(1), "pools": [F._pool("0")]}, facilities=[F._fac()],
                   actions=[F._draw(f"D{i:02d}", 2, sizes[i - 1]) for i in range(1, n + 1)], obligations=[F._ob("P", 3, need)])


def breaks(sizes, removed, need):
    """Independent predicate: the payment is short when the removed draws are missing (no other cash, same day before the payment)."""
    return sum(Fr(s) for i, s in enumerate(sizes, 1) if f"D{i:02d}" not in removed) < Fr(need)


class Dependence(unittest.TestCase):
    def test_thirty_sources_each_needed_all_checked(self):
        # 30 draws of 1, payment 30: every single removal breaks it. The scan checks 24 and NAMES the 6 others; the stress page (k = 1) checks all 30.
        p = draws(30, "30")
        cov = {}; found = [f for f in RS.scan_plan(p, coverage=cov) if f["code"] == "FINANCING_DEPENDENCE"]
        self.assertEqual(len(found), 24)
        fd = next(c for c in cov["checks"] if c["check"] == "FINANCING_DEPENDENCE")
        self.assertEqual((fd["state"], fd["candidates"], fd["checked"], fd["not_checked"]), ("LIMITED", 30, 24, [f"D{i:02d}" for i in range(25, 31)]))
        r = FS.removals(p, k=1)
        want = [f"D{i:02d}" for i in range(1, 31) if breaks(["1"] * 30, {f"D{i:02d}"}, "30")]
        self.assertEqual((r["state"], r["evaluations"]), ("COMPLETE", 30))
        self.assertEqual(sorted(t["removed"][0] for t in r["tried"] if t["breaks"]), want)

    def test_no_single_source_but_every_pair_within_budget(self):
        # 12 draws of 1, payment 11: no single removal breaks (11 left), every pair does (10 left). C(12,2) = 66 pairs.
        sizes = ["1"] * 12; p = draws(12, "11", sizes)
        r1 = FS.removals(p, k=1)
        self.assertEqual([t for t in r1["tried"] if t["breaks"]], [])
        r2 = FS.removals(p, k=2, max_evals=12 + 66)
        enum_pairs = [set(c) for c in itertools.combinations([f"D{i:02d}" for i in range(1, 13)], 2) if breaks(sizes, set(c), "11")]
        self.assertEqual(len(enum_pairs), 66)
        self.assertEqual(r2["state"], "COMPLETE")
        self.assertEqual(sorted(sorted(t["removed"]) for t in r2["tried"] if t["breaks"] and len(t["removed"]) == 2), sorted(sorted(c) for c in enum_pairs))

    def test_budget_below_the_space_is_incomplete_never_a_global_answer(self):
        p = draws(12, "11")
        r = FS.removals(p, k=2, max_evals=20)                                 # 12 singles + 8 of 66 pairs
        self.assertNotEqual(r["state"], "COMPLETE")
        sz2 = next(s for s in r["sizes"] if s["size"] == 2)
        self.assertEqual((sz2["sets"], sz2["tried"] + sz2["not_tried"]), (66, 66))
        self.assertGreater(sz2["not_tried"], 0)

    def test_unequal_sizes_smallest_breaking_sets_match_enumeration(self):
        # draws 5, 4, 3, 2, 1 (total 15), payment 12: breaking sets are those removing more than 3.
        sizes = ["5", "4", "3", "2", "1"]; p = draws(5, "12", sizes); ids = [f"D{i:02d}" for i in range(1, 6)]
        r = FS.removals(p, k=3, max_evals=500)
        brk = [set(c) for n in (1, 2, 3) for c in itertools.combinations(ids, n) if breaks(sizes, set(c), "12")]
        minimal = [s for s in brk if not any(o < s for o in brk)]
        tried_brk = [set(t["removed"]) for t in r["tried"] if t["breaks"]]
        self.assertEqual(sorted(map(sorted, tried_brk)), sorted(map(sorted, brk)))
        self.assertEqual(sorted(map(sorted, r["minimal_breaking"])), sorted(map(sorted, minimal)))      # D01, D02, D03+D04, D03+D05 (2 + 1 = 3 is not > 3)
        self.assertTrue(r["minimal_ties"]); self.assertEqual(r["non_monotone"], [])


def exact_plan(pay="25.37", rday=5):
    return {"schema": F.SCHEMA, "semantics": F.SEMANTICS_V4, "fictional": True, "currency": "USD", "money_unit": "USD millions", "share_unit": "shares", "share_class": "common",
            "entity": F.E0, "opening_shares": "1000", "horizon_end": "2026-12-31", "label": "R03-51 xd inverse (fictional)", "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True},
            "operating_uses": {"included": [], "omitted": []}, "opening": {"as_of": F._d(1), "pools": [F._pool("10")]}, "obligations": [F._ob("P", 10, pay)],
            "receipts": [rcpt("R", rday, "1")], "facilities": [], "instruments": [], "actions": [], "ordering": {"same_day": "UNKNOWN"}}


class InverseBoundary(unittest.TestCase):
    def test_threshold_and_both_neighbours(self):
        # opening 10, receipt R before the payment of 25.37: R must be at least 15.37 (exact). Domain 15.00 .. 16.00 step 0.01.
        need = Fr("25.37") - 10
        r = I.inverse(exact_plan(), "R", "15", "16", 1001, step="0.01")
        self.assertEqual(r["outcome"], "THRESHOLD_FOUND"); self.assertEqual(Fr(r["threshold"]), need)
        for x, paid in ((need - Fr(1, 100), False), (need, True), (need + Fr(1, 100), True)):
            p = exact_plan(); p["receipts"][0]["amount"] = format(float(x), ".2f")
            self.assertEqual(F.run(p)["obligation_states"]["P"] == "PAID", paid, x)

    def test_receipt_after_the_payment_has_no_threshold(self):
        # a discontinuity in time: the receipt arrives on the 12th, the payment is due on the 10th; no amount pays it when due
        r = I.inverse(exact_plan(rday=12), "R", "15", "16", 1001, step="0.01")
        self.assertEqual(r["outcome"], "NO_SOLUTION")


if __name__ == "__main__":
    unittest.main()
