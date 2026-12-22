"""R03-45 worker ze (order §20): inverse questions against a separate small-domain reference that does not call the production solver.
FICTIONAL data only. Worker check (Claude), not independent.

The reference (REF below and ze/EXPECTED/make_expected_s20.py, written before the product ran) is a hand cash model in fractions.Fraction,
brute-forced over a small domain. For each reported threshold the forward engine (fplan.run / thesis.evaluate) is run immediately below, at and
above it and must agree with the reference; the reported witness must reproduce on the forward engine."""
import pathlib
import sys
import unittest
from fractions import Fraction as Fr

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v9.delta import finverse as FI, fplan as F, qinverse as Q, thesis as T  # noqa: E402

E0 = "ZE (FICTIONAL)"


def ref_meets(x, d_r, target):
    """Hand model (no product code): receipts before payments on a day; a payment is paid only when the cash covers it in full."""
    ev = sorted([("2027-01-04", "p", 30, "P1"), ("2027-01-06", "r", 5, "R2"), ("2027-01-08", "p", 15, "P2"), (d_r, "r", Fr(x), "R1")], key=lambda e: (e[0], e[1] == "p"))
    cash, paid = Fr(10), {}
    for _d, k, a, n in ev:
        if k == "r":
            cash += a
        elif cash >= a:
            cash -= a; paid[n] = True
        else:
            paid[n] = False
    return paid["P1"] if target == "P1" else all(paid.values())


def plan(d_r):
    rc = lambda i, d, a: {"id": i, "date": d, "amount": str(a), "entity": E0, "pool": "ops", "permitted_uses": "ANY", "label": f"Receipt {i}", "origin": "ASSUMPTION", "timing": "CONFIRMED"}  # noqa: E731
    return {"schema": F.SCHEMA, "semantics": F.SEMANTICS_V4, "fictional": True, "currency": "USD", "money_unit": "USD millions", "share_unit": "millions of shares", "share_class": "common", "entity": E0,
            "opening_shares": "100", "horizon_end": "2027-12-31", "label": "R03-45 ze inverse (fictional)", "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True},
            "operating_uses": {"included": [], "omitted": []},
            "opening": {"as_of": "2027-01-01", "pools": [{"key": "ops", "label": "Operating account", "amount": "10", "entity": E0, "permitted_uses": "ANY", "origin": "ASSUMPTION"}]},
            "obligations": [{"id": "P1", "date": "2027-01-04", "amount": "30", "use": "debt", "entity": E0, "label": "Payment 1", "origin": "ASSUMPTION"},
                            {"id": "P2", "date": "2027-01-08", "amount": "15", "use": "debt", "entity": E0, "label": "Payment 2", "origin": "ASSUMPTION"}],
            "receipts": [rc("R1", d_r, 0), rc("R2", "2027-01-06", 5)], "facilities": [], "instruments": [], "actions": [], "ordering": {"same_day": "RECEIPTS_FIRST", "basis": "ASSUMPTION"}}


def fwd_meets(p, x, target):
    r = F.run(FI._with(p, "R1", x)); st = r["obligation_states"]
    return st.get("P1") == "PAID" if target == "P1" else all(v == "PAID" for v in st.values())


class ReceiptInverse(unittest.TestCase):
    def test_threshold_equals_the_reference_and_boundaries_agree(self):
        cases = {("2027-01-02", "ALL"): 30, ("2027-01-02", "P1"): 20, ("2027-01-05", "ALL"): None, ("2027-01-05", "P1"): None}   # EXPECTED_S20.json A
        for (d_r, tg), exp in cases.items():
            with self.subTest(d_r=d_r, target=tg):
                ref = next((x for x in range(0, 61) if ref_meets(x, d_r, tg)), None)
                self.assertEqual(ref, exp)                                            # the reference reproduces the written expectation
                p = plan(d_r); res = FI.inverse(p, "R1", "0", "60", "100", target=None if tg == "ALL" else tg)
                if exp is None:
                    self.assertEqual(res["outcome"], "NO_SOLUTION"); continue
                self.assertEqual((res["outcome"], res["threshold"]), ("THRESHOLD_FOUND", str(exp)))
                for x in (exp - 1, exp, exp + 1):                                   # immediately below, at and above
                    self.assertEqual(fwd_meets(p, x, tg), ref_meets(x, d_r, tg), x)
                self.assertEqual(F.run(FI._with(p, "R1", exp))["result_digest"], res["forward_result"]["result_digest"])   # the witness reproduces
                self.assertEqual({t_["status"] for t_ in res["tested"][:-1]}, {"DOES_NOT_MEET"}); self.assertEqual(len(res["tested"]), exp + 1)   # every value below was evaluated


def _q_helpers():
    import test_v10_r0337_w02_inverse as W  # the R03-37 question builders (fictional case, one period 2027, 70.125 due)
    return W


class QuestionInverse(unittest.TestCase):
    def setUp(self):
        W = _q_helpers(); self.W = W
        self.c = W.case("USD thousands; million shares", 1, 1, [W.due(**{"2027": "70.125"})])

    def _holds(self, base, path, v):
        b = {k: (dict(v_) if isinstance(v_, dict) else v_) for k, v_ in base.items()}; root, per = path.split(".")
        b[root] = dict(b[root], **{per: v}); s = self.W.q(self.c, b)
        return T.evaluate(s, self.c, T.engine_assumptions(s))["status"] == "HOLDS"

    def test_operating_cash_needed_matches_the_reference_below_at_above(self):
        ref = next(Fr(n, 1000) for n in range(60000, 61001) if 10 + Fr(n, 1000) - Fr("70.125") >= 0)
        self.assertEqual(ref, Fr("60.125"))
        r = Q.solve(self.W.q(self.c), self.c, "operating_cash.2027", "0", "100", increment="0.001")
        self.assertEqual((r["outcome"], Fr(r["required"])), ("SOLVED", ref)); self.assertTrue(r["forward_check"])
        for v, exp in (("60.124", False), ("60.125", True), ("60.126", True)):
            self.assertEqual(self._holds(self.W.BASE, "operating_cash.2027", v), exp, v)

    def test_greatest_cost_that_still_holds_matches_the_reference(self):
        base = dict(self.W.BASE, operating_cash={"2027": "70.125"}, capex={"2027": "20"})
        ref = max(Fr(n, 1000) for n in range(0, 20001) if 10 + Fr("70.125") - Fr(n, 1000) - Fr("70.125") >= 0)
        r = Q.solve(self.W.q(self.c, base), self.c, "capex.2027", "0", "50", increment="0.001")
        self.assertEqual((Fr(r["required"]), r["direction"]), (ref, "DECREASE"))
        for v, exp in (("9.999", True), ("10", True), ("10.001", False)):
            self.assertEqual(self._holds(base, "capex.2027", v), exp, v)


if __name__ == "__main__":
    unittest.main()
