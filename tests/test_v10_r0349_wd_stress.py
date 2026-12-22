"""R03-49 wd (order 3D): simultaneous financing failures and combined shocks (fstress, yuclaw.financing-stress/1). FICTIONAL figures.
Worker check (Claude), not independent. NEW on 52b950d9: v9/delta/fstress.py does not exist there (evidence
workers/wd/fails_before/STRESS_on_52b950d9.txt). Every expected value below is hand cash arithmetic written in the comments."""
import unittest

from v9.delta import fplan as FP, fstress as S
from v9.delta.contracts import DeltaRefusal

D = FP._d


def three(o1="30", o2="25"):
    """opening 10; D1 draw 20 (5th), D2 draw 15 (6th), E1 equity 25 at 2 (8th); O1 on the 10th, O2 on the 20th. In: 70."""
    return FP._base("R03-49 wd stress", opening={"as_of": D(1), "pools": [FP._pool("10")]}, facilities=[FP._fac(capacity="100")],
                    actions=[FP._draw("D1", 5, "20"), FP._draw("D2", 6, "15"), FP._eq("E1", 8, "25")], obligations=[FP._ob("O1", 10, o1), FP._ob("O2", 20, o2)])


def removed(r):
    return [(t["removed"], t["outcome"]) for t in r["tried"]]


class SimultaneousRemovals(unittest.TestCase):
    def test_single_failures_equality_and_order(self):
        # need 30 + 25 = 55. Without D1: 50 (O2 short); without D2: 55 = 55 exactly (paid: equality works); without E1: 45 (O2 short).
        r = S.removals(three(), k=2)
        self.assertEqual(r["candidates"], ["D1", "D2", "E1"])                                   # by date
        self.assertEqual(removed(r), [(["D1"], "FAILS"), (["D2"], "WORKS"), (["E1"], "FAILS"), (["D1", "D2"], "FAILS"), (["D1", "E1"], "FAILS"), (["D2", "E1"], "FAILS")])
        self.assertEqual([(s["size"], s["sets"], s["tried"], s["not_tried"]) for s in r["sizes"]], [(1, 3, 3, 0), (2, 3, 3, 0)])
        self.assertEqual(r["minimal_breaking"], [["D1"], ["E1"]])                               # {D2,E1} breaks but contains E1
        self.assertEqual((r["first_breaking"], r["counterexample"]["first_shortfall"], r["counterexample"]["replayed"]), (["D1"], {"obligation": "O2", "date": D(20)}, True))
        self.assertEqual(r["smallest_tested_repair"], {"put_back": [["D1"]], "size": 1, "ties": False})
        self.assertEqual((r["controlling_items"], r["non_monotone"], r["state"]), ([], [], "COMPLETE"))

    def test_only_pairs_break_with_tied_repairs(self):
        # need 30 + 10 = 40; singles leave 50 / 55 / 45 (all work); pairs leave 35 (O2: 5 < 10), 25 (O1 short), 30 (O1 paid, O2 short)
        r = S.removals(three(o2="10"), k=2)
        self.assertEqual([o for _, o in removed(r)], ["WORKS"] * 3 + ["FAILS"] * 3)
        self.assertEqual(r["minimal_breaking"], [["D1", "D2"], ["D1", "E1"], ["D2", "E1"]]); self.assertTrue(r["minimal_ties"])
        self.assertEqual(r["counterexample"]["first_shortfall"], {"obligation": "O2", "date": D(20)})
        self.assertEqual(r["smallest_tested_repair"], {"put_back": [["D1"], ["D2"]], "size": 1, "ties": True})
        self.assertEqual(r["controlling_items"], [])                                            # no item is in every minimal set
        r1 = S.removals(three(o2="10"), k=1)
        self.assertEqual((r1["first_breaking"], r1["minimal_breaking"], r1["state"]), (None, [], "COMPLETE"))     # single removals alone never break it

    def test_controlling_item(self):
        # need 30 + 36 = 66 of 70: D1, D2 and E1 each break alone except... D2 (-15 -> 55), D1 (-20 -> 50), E1 (-25 -> 45): all break -> every single is minimal
        r = S.removals(three(o2="36"), k=1)
        self.assertEqual(r["minimal_breaking"], [["D1"], ["D2"], ["E1"]])
        # need 30 + 20 = 50: only E1 (45) breaks alone; pairs with E1 contain it; D1+D2 leaves 35 -> breaks too: controlling none, minimal {E1},{D1,D2}
        r = S.removals(three(o2="20"), k=2)
        self.assertEqual(r["minimal_breaking"], [["E1"], ["D1", "D2"]]); self.assertEqual(r["controlling_items"], [])
        r = S.removals(three(o2="20"), k=1)
        self.assertEqual((r["minimal_breaking"], r["controlling_items"]), ([["E1"]], ["E1"]))

    def test_bound_abstains_explicitly(self):
        r = S.removals(three(o2="10"), k=2, max_evals=4)
        self.assertEqual(r["state"], "ABSTAINED_PAST_BOUND"); self.assertEqual(r["evaluations"], 4)
        self.assertEqual([(s["size"], s["tried"], s["not_tried"]) for s in r["sizes"]], [(1, 3, 0), (2, 1, 2)])
        self.assertEqual(r["stopped"], {"at_size": 2, "first_not_tried": ["D1", "E1"]})
        self.assertIn("nothing is said about them", r["statement"])

    def test_already_failing_plan_counts_only_new_shortfalls(self):
        # O0 15 on the 3rd > opening 10: short as stated (the engine pays the 10 it has: 5 unpaid, cash 0). Then 60 arrives (20 + 15 + 25); O1 30 and
        # O2 10 need 40. Without D1: 40 = 40 (equality, no new shortfall). Without D2: 45 (none). Without E1: 35 -> O1 paid, 5 < 10 -> O2 newly short.
        p = three(o2="10"); p["obligations"].append(FP._ob("O0", 3, "15")); r = S.removals(p, k=1)
        self.assertEqual(r["base"]["short"], ["O0"])
        self.assertEqual([(t["removed"], t["breaks"], t["newly_short"]) for t in r["tried"]], [(["D1"], False, []), (["D2"], False, []), (["E1"], True, ["O2"])])

    def test_limits_and_inputs(self):
        for kw, code in (({"k": 0}, "FSTRESS_INPUT"), ({"k": 5}, "FSTRESS_LIMIT"), ({"max_evals": 0}, "FSTRESS_INPUT"), ({"max_evals": 10 ** 6}, "FSTRESS_LIMIT")):
            with self.assertRaises(DeltaRefusal) as cm:
                S.removals(three(), **kw)
            self.assertEqual(cm.exception.code, code)


def shock_plan():
    """opening 10; R1 30 (5th); E1 equity 20 at price 2 = 10 shares (8th); O1 50 (10th), O2 5 (20th): needs 55 of 60."""
    return FP._base("R03-49 wd shocks", opening={"as_of": D(1), "pools": [FP._pool("10")]}, receipts=[{"id": "R1", "date": D(5), "amount": "30", "timing": "CONFIRMED", "pool": "ops", "entity": FP.E0, "permitted_uses": FP.ANY, "label": "R1", "origin": "ASSUMPTION"}],
                    actions=[FP._eq("E1", 8, "20", price="2")], obligations=[FP._ob("O1", 10, "50"), FP._ob("O2", 20, "5")])


SHOCKS = [{"kind": "CASH", "pool": "ops", "values": ["6", "4"]}, {"kind": "FX", "receipt": "R1", "values": ["0.9"]}, {"kind": "DILUTION", "action": "E1", "shares": "10", "values": ["1.5"]}]


class CombinedShocks(unittest.TestCase):
    def test_grid_by_hand(self):
        # total = cash + R + E with cash {10,6,4}, R {30, 27}, E {20, 15}: works iff total >= 55 (O1 short below 50, O2 short from 50 to 54)
        r = S.shocks(shock_plan(), SHOCKS)
        exp_w = sum(1 for c in (10, 6, 4) for x in (30, 27) for e in (20, 15) if c + x + e >= 55)
        self.assertEqual((r["explored"], r["counts"]["WORKS"], r["counts"]["FAILS"], r["pruned"]), (12, exp_w, 12 - exp_w, 0)); self.assertEqual(exp_w, 4)
        # listed order (cash slowest): 10/30/20 = 60, 10/30/15 = 55 (equality: works), 10/27/20 = 57, 10/27/15 = 52 -> first failure, O2 short
        f = r["first_failure"]
        self.assertEqual((f["moved"], f["first_shortfall"], f["replayed"]), (["FX:R1", "DILUTION:E1"], {"obligation": "O2", "date": D(20)}, True))
        self.assertEqual(r["smallest_tested_repair"], {"revert": [["FX:R1"], ["DILUTION:E1"]], "size": 1, "ties": True})      # 55 and 57 both work
        # one shock alone: cash 6 -> 56 works; cash 4 -> 54 fails; FX alone 57; dilution alone 55
        self.assertEqual([x["shocks"]["CASH:ops"] for x in r["smallest_failing"]], ["4"])
        self.assertEqual([(c["variable"], c["to"]) for c in r["controlling"]], [("CASH:ops", "4")])
        self.assertEqual(r["base"]["outcome"], "WORKS")

    def test_timing_and_acceleration(self):
        # R1 moved to the 12th: on the 10th cash 10 + 20 = 30 < 50 -> O1 short; O2 accelerated to the 9th: 60 - 5 = 55 >= 50 -> works
        r = S.shocks(shock_plan(), [{"kind": "TIMING", "receipt": "R1", "values": [D(12)]}, {"kind": "DEBT", "obligation": "O2", "values": [D(9)]}])
        self.assertEqual([x["shocks"] for x in r["smallest_failing"]], [{"TIMING:R1": D(12), "DEBT:O2": f"{D(20)} (as stated)"}])
        self.assertEqual(r["first_failure"]["first_shortfall"], {"obligation": "O1", "date": D(10)})

    def test_listed_order_not_monotone_is_reported(self):
        # R1 dates listed 5th (as stated, works), 12th (fails), 3rd (works): works, fails, works along the listed order
        r = S.shocks(shock_plan(), [{"kind": "TIMING", "receipt": "R1", "values": [D(12), D(3)]}])
        self.assertEqual([x["outcomes_in_listed_order"] for x in r["non_monotone"]], [["WORKS", "FAILS", "WORKS"]])

    def test_refusals(self):
        bad = [[{"kind": "WEATHER", "values": ["1"]}], [{"kind": "CASH", "pool": "nope", "values": ["1"]}], [{"kind": "FX", "receipt": "R1", "values": ["1/7"]}],
               [{"kind": "DEBT", "obligation": "O1", "values": [D(25)]}], [{"kind": "DILUTION", "action": "E1", "values": ["1"]}], []]
        for b in bad:
            with self.assertRaises(DeltaRefusal) as cm:
                S.shocks(shock_plan(), b)
            self.assertEqual(cm.exception.code, "FSTRESS_INPUT", b)
        with self.assertRaises(DeltaRefusal) as cm:
            S.shocks(shock_plan(), [{"kind": "CASH", "pool": "ops", "values": [str(i) for i in range(1, 70)]}, {"kind": "FX", "receipt": "R1", "values": [str(i) for i in range(1, 70)]}])
        self.assertEqual(cm.exception.code, "FSTRESS_LIMIT")


if __name__ == "__main__":
    unittest.main()
