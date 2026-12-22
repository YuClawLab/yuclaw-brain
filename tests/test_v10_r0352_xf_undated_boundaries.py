"""R03-52 xf (MASTER §6.4 TIMING-UNDATED: "Include a leap day, period boundary and a same-day source whose publication time is unknown.")

Stated-bound reading of an undated receipt (undated.reading). FICTIONAL plans (USD millions), one unrestricted account.

XF52-UNDATED-SAMEDAY-01 (misleading on bc0b96a6): opening 0; A 5 due 2028-02-28, P 5 due 2028-02-29 (leap day); undated receipt U, stated
maximum 5. By hand, per placement date of U (one account; a payment takes min(due, balance)):
  * on or before 2028-02-27: U pays A on 02-28, nothing is left for P.
  * on 2028-02-28 (A's day): receipt first -> A paid, P short; A first -> A short, U then pays P. P is paid only in one same-day order.
  * on 2028-02-29 (P's day; the leap day): receipt first -> P paid; P first -> P short.
  * there is no day between 02-28 and 02-29: no date pays P in EVERY same-day order.
So P may be cured, but only if U arrives on 02-28 after A's payment or on 02-29 before P's: the date AND the same-day order decide (a source
published that day without a time cannot say which). bc0b96a6 said "P: an undated item within its stated bound could pay it; the date
decides" with witness 2028-02-28, silent on the order.
Nearby (must stay): the same plan with A due 2028-02-27 -> U on 2028-02-28 pays P in every order: MAY_BE_CURED, the date decides.
Boundaries also checked (already correct, kept as evidence): maximum 4.99 against P 5 on the leap day -> CANNOT_CURE (5 > 4.99 on every
date); P due on the horizon end 2028-12-31 is read, a payment due 2029-01-01 after the horizon is not.

Independent reference: every placement day from the opening date to the payment's due date, both same-day orders (receipt before or
after that day's payments), written here from the stated amounts."""
import html
import unittest
from datetime import date, timedelta
from fractions import Fraction as Fr

from v9.delta import fplan as FP, undated as U


def plan(opening, pays, bound, as_of="2028-02-01", horizon="2028-12-31"):
    p = FP._base("R03-52 xf undated boundaries (FICTIONAL)", opening={"as_of": as_of, "pools": [FP._pool(str(opening))]})
    p["horizon_end"] = horizon; p["semantics"] = FP.NEW_DRAFT_SEMANTICS
    p["obligations"] = [dict(FP._ob(i, 1, str(a)), date=d) for i, a, d in pays]
    p["receipts"] = [{"id": "U", "date": None, "amount": str(bound), "pool": "ops", "entity": FP.E0, "permitted_uses": "ANY", "label": "U", "origin": "ASSUMPTION", "timing": "UNKNOWN"}]
    return p


def bounds(m):
    return {"U": {"max_amount": str(m), "basis": "ASSUMPTION"}}


def reference(opening, pays, bound, target, as_of="2028-02-01"):
    """{placement date: set of paid-in-full booleans over both same-day orders} for the target, U at its maximum."""
    due = date.fromisoformat(next(d for i, _a, d in pays if i == target)); d0 = date.fromisoformat(as_of); out = {}
    day = d0
    while day <= due:
        for receipt_first in (True, False):
            bal = Fr(opening); ev = [(day, 0 if receipt_first else 1, "R", Fr(str(bound)))] + [(date.fromisoformat(d), 1 if receipt_first else 0, i, Fr(str(a))) for i, a, d in pays]
            for _d, _o, k, a in sorted(ev, key=lambda t: (t[0], t[1])):
                if k == "R":
                    bal += a
                else:
                    t = min(bal, a); bal -= t
                    if k == target:
                        out.setdefault(day.isoformat(), set()).add(t == a)
        day += timedelta(1)
    return out


class LeapDaySameDayOrder(unittest.TestCase):
    PAYS = [("A", 5, "2028-02-28"), ("P", 5, "2028-02-29")]

    def test_reference(self):
        r = reference(0, self.PAYS, 5, "P")
        self.assertFalse(any(v == {True} for v in r.values()))                   # no date pays P in every order
        self.assertEqual({d for d, v in r.items() if True in v}, {"2028-02-28", "2028-02-29"})
        r2 = reference(0, [("A", 5, "2028-02-27"), ("P", 5, "2028-02-29")], 5, "P")
        self.assertEqual(r2["2028-02-28"], {True})                               # nearby: a date that pays P in every order

    def test_reading_names_the_order(self):
        rd = U.reading(plan(0, self.PAYS, 5), bounds(5))
        self.assertEqual(rd["obligations"]["P"], "MAY_BE_CURED")
        d = rd["detail"]["P"]
        self.assertIn(d["witness_date"], ("2028-02-28", "2028-02-29"))
        self.assertEqual(d.get("witness_needs_same_day_order"), True)
        for lang, words in (("en", "same-day order"), ("fr", "l’ordre le même jour")):
            t = html.unescape(U.html(rd, lang, esc=html.escape))
            self.assertIn(words, t, lang)

    def test_nearby_date_alone_decides(self):
        rd = U.reading(plan(0, [("A", 5, "2028-02-27"), ("P", 5, "2028-02-29")], 5), bounds(5))
        self.assertEqual(rd["obligations"]["P"], "MAY_BE_CURED")
        self.assertFalse(rd["detail"]["P"].get("witness_needs_same_day_order"))
        self.assertEqual(reference(0, [("A", 5, "2028-02-27"), ("P", 5, "2028-02-29")], 5, "P")[rd["detail"]["P"]["witness_date"]], {True})
        self.assertNotIn("same-day order", html.unescape(U.html(rd, "en", esc=html.escape)))


class OtherBoundaries(unittest.TestCase):
    def test_leap_day_cannot_cure_below_the_amount(self):
        rd = U.reading(plan(0, [("P", 5, "2028-02-29")], "4.99"), bounds("4.99"))
        self.assertEqual(rd["obligations"], {"P": "CANNOT_CURE_WITHIN_STATED_BOUNDS"})
        self.assertFalse(any(True in v for v in reference(0, [("P", 5, "2028-02-29")], "4.99", "P").values()))

    def test_horizon_end_is_read_after_horizon_is_not(self):
        rd = U.reading(plan(0, [("A", 5, "2028-12-31"), ("P", 5, "2029-01-01")], 5), bounds(5))
        self.assertEqual(set(rd["obligations"]), {"A"})
        self.assertEqual(rd["obligations"]["A"], "MAY_BE_CURED")


if __name__ == "__main__":
    unittest.main()
