"""R03-51 xf (MASTER §05 TIMING-UNDATED): the stated-bound reading of undated receipts (yuclaw.undated-bound-reading/1, saved as
yuclaw.fplan-undated-bounds/1 on /4.1 plans) must not call a payment uncurable when some date within the bounds pays it.

XF-UNDATED-01 (wrong answer on ae3b93ab): opening 0; A 5 due 2027-02-01, P 5 due 2027-03-01; undated receipt U, stated maximum 5. The
reading placed U at its maximum on the opening date only: U then pays A and P is short, so it said "P: still short even if every undated
item arrived at its stated maximum on 2027-01-01" (CANNOT_CURE_WITHIN_STATED_BOUNDS). By hand: U on 2027-02-02 (after A) leaves 5 for P
on 2027-03-01: P is paid. P may be cured; the date decides. With a maximum of 4.99 neither payment can be paid on any date (5 > 4.99).

Independent reference: every placement day of every undated receipt from the opening date to the payment's due date, both same-day
orders, one unrestricted pool, payments in date order taking min(due, balance) — written here from the stated amounts, not engine code."""
import itertools
import random
import unittest
from datetime import date, timedelta
from fractions import Fraction as Fr

from v9.delta import fplan as FP, undated as U

E0 = FP.E0
D0 = date(2027, 1, 1)


def plan(opening, pays, und):
    p = FP._base("R03-51 xf undated (FICTIONAL)", opening={"as_of": D0.isoformat(), "pools": [FP._pool(str(opening))]})
    p["horizon_end"] = "2027-12-31"; p["semantics"] = FP.NEW_DRAFT_SEMANTICS
    p["obligations"] = [dict(FP._ob(i, 1, str(a), use="debt"), date=(D0 + timedelta(d)).isoformat()) for i, a, d in pays]
    p["receipts"] = [{"id": i, "date": None, "amount": str(b), "pool": "ops", "entity": E0, "permitted_uses": "ANY", "label": i, "origin": "ASSUMPTION", "timing": "UNKNOWN"} for i, b in und]
    return p


def curable(opening, pays, und, target):
    """True when some placement (day 0..due of the target, each undated receipt at its maximum: more cash never leaves less) pays the target."""
    due = next(d for i, _a, d in pays if i == target)
    for days in itertools.product(range(due + 1), repeat=len(und)):
        for receipts_first in (True, False):
            bal = Fr(opening); ev = [(d, 0 if receipts_first else 1, "R", b) for (_i, b), d in zip(und, days)] + [(d, 1 if receipts_first else 0, i, a) for i, a, d in pays]
            for _d, _r, k, a in sorted(ev, key=lambda t: (t[0], t[1])):
                if k == "R":
                    bal += Fr(str(a))
                else:
                    take = min(bal, Fr(str(a))); bal -= take
                    if k == target and take == Fr(str(a)):
                        return True
    return False


class Counterexample(unittest.TestCase):
    def test_reference(self):
        pays = [("A", 5, 31), ("P", 5, 59)]
        self.assertTrue(curable(0, pays, [("U", 5)], "P")); self.assertTrue(curable(0, pays, [("U", 5)], "A"))
        self.assertFalse(curable(0, pays, [("U", "4.99")], "P"))

    def test_reading(self):
        pays = [("A", 5, 31), ("P", 5, 59)]
        rd = U.reading(plan(0, pays, [("U", 5)]), {"U": {"max_amount": "5", "basis": "ASSUMPTION"}})
        self.assertEqual(rd["obligations"], {"A": "MAY_BE_CURED", "P": "MAY_BE_CURED"})
        self.assertIsNotNone(rd["detail"]["P"]["witness_date"]); self.assertGreaterEqual(rd["detail"]["P"]["witness_date"], "2027-02-01")
        rd = U.reading(plan(0, pays, [("U", "4.99")]), {"U": {"max_amount": "4.99", "basis": "ASSUMPTION"}})
        self.assertEqual(rd["obligations"], {"A": "CANNOT_CURE_WITHIN_STATED_BOUNDS", "P": "CANNOT_CURE_WITHIN_STATED_BOUNDS"})
        self.assertEqual(rd["detail"]["P"], {"unpaid_least": "5", "bounds_total": "4.99"})

    def test_words_en_fr(self):
        import html as h
        rd = U.reading(plan(0, [("A", 5, 31), ("P", 5, 59)], [("U", "4.99")]), {"U": {"max_amount": "4.99", "basis": "ASSUMPTION"}})
        self.assertIn("P: still short even if every undated item arrived at its stated maximum on 2027-01-01 or on any other date", h.unescape(U.html(rd, "en", esc=h.escape)))
        self.assertIn("P : toujours en manque même si chaque élément sans date arrivait à son maximum indiqué le 2027-01-01 ou à toute autre date", h.unescape(U.html(rd, "fr", esc=h.escape)))


class AgainstEnumeration(unittest.TestCase):
    def test_generated(self):
        rnd = random.Random(51051); n = 0
        while n < 50:
            opening = rnd.randint(0, 6); k = rnd.randint(2, 3); days = sorted(rnd.sample(range(1, 9), k))
            pays = [(f"P{i}", rnd.randint(1, 6), d) for i, d in enumerate(days)]
            und = [(f"U{i}", rnd.randint(0, 6)) for i in range(rnd.randint(1, 2))]
            p = plan(opening, pays, und); rd = U.reading(p, {i: {"max_amount": str(b), "basis": "ASSUMPTION"} for i, b in und})
            if rd["state"] != "READ":
                continue
            n += 1
            for oid, st in rd["obligations"].items():
                with self.subTest(opening=opening, pays=pays, und=und, oid=oid):
                    ref = curable(opening, pays, und, oid)
                    self.assertEqual(st, "MAY_BE_CURED" if ref else "CANNOT_CURE_WITHIN_STATED_BOUNDS")


if __name__ == "__main__":
    unittest.main()
