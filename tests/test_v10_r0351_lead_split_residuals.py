"""R03-51 lead (residual of xf's XF-ALLOC-SPLIT-03): two readers still counted the engine's raw SHORT_WHEN_DUE as a confirmed missed payment
although an exact split of the eligible cash pays it.

Fixture (built on xf's mid(): A (x) 10, B (x, p) 10, C (x, y, z) 10; X 15 (x) on 2027-02-01; P 10 (p) on 2027-03-01) plus a draw D1 of 5 into the
(x, p) account on 2027-02-15 and a payment Q 1 (use q: no account may pay it) on 2027-06-01, so the plan ALREADY fails (Q).
By hand: with D1, both tested rules leave B 5 + 5 = 10 for P -> X, P paid, Q short. Without D1, both rules leave P short 5, but X from A 10 + C 5
leaves B 10 for P -> P is payable by a split; only Q is a confirmed shortfall.
1. riskscan (FINANCING_DEPENDENCE, base already fails): removing D1 must NOT list P as newly unpaid (before: newly_unpaid ['P']).
2. debtterms (observed missed payments of the plan without D1): P must not be listed as observed missed (before: ['P', 'Q'])."""
import unittest

from v9.delta import fplan as FP
from tests.test_v10_r0351_xf_allocation import mid


def plan(with_draw=True):
    p = mid(); p["facilities"] = [FP._fac(capacity="100")]
    p["actions"] = [FP._draw("D1", 1, "5", uses=["x", "p"], date="2027-02-15")] if with_draw else []
    p["obligations"].append(dict(FP._ob("Q", 1, "1", use="q"), date="2027-06-01"))
    return p


class SplitResiduals(unittest.TestCase):
    def test_fixture_by_hand(self):
        self.assertEqual(FP.run(plan())["obligation_states"], {"X": "PAID", "P": "PAID", "Q": "SHORT_WHEN_DUE"})
        self.assertEqual(FP.run(plan(False))["obligation_states"], {"X": "PAID", "P": "SHORT_WHEN_DUE", "Q": "SHORT_WHEN_DUE"})
        from v9.delta import allocexact as AX
        self.assertEqual(AX.confirmed_short(plan(False), FP.run(plan(False))), ["Q"])

    def test_riskscan_removal_does_not_count_a_split_payable_payment(self):
        from v9.delta import riskscan as RS
        cov = {}
        fs = [f for f in RS.scan_plan(plan(), coverage=cov) if f["code"] == "FINANCING_DEPENDENCE"]
        newly = [x for f in fs for x in f["basis"].get("newly_unpaid") or []]
        self.assertNotIn("P", newly)
        fd = next(c for c in cov["checks"] if c["check"] == "FINANCING_DEPENDENCE")
        self.assertEqual(fd["base_state"], "ALREADY_FAILS")
        nc = fd.get("not_confirmed") or []
        self.assertTrue(any("P" in (x.get("payments") or []) and x.get("item") == "D1" for x in nc), nc)   # named, not dropped

    def test_debtterms_observed_missed_is_confirmed_only(self):
        from v9.delta import debtterms as DT
        res = DT.observed_missed(plan(False), FP.run(plan(False)))
        self.assertEqual(res, ["Q"])


if __name__ == "__main__":
    unittest.main()
