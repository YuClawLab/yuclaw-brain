"""R03-50 wf (B): Codex's challenge.py (yuclaw-v10-r0349-codex-M2/challenge.py, M2 archive) as regression coverage on the SOURCE tree.

Ported unchanged in its cases and expectations: the same six groups, the same inputs, the same rational/decimal expectations computed here with
Fraction and Decimal (never product output). Dropped: the installed-wheel byte assertion and the JSON trace file (this runs against the
checkout). Each of the 252 cases is one subtest; the per-group counts are pinned (Timing 135, FX direction 40, Warrants 30, Interest 24,
Rounding 18, FX guard 5). A refusal is compared by its code, as challenge.py does.

Author of the original cases: Codex. Port: Claude (worker wf). Developer evidence, not independent."""
import collections
import datetime
import unittest
from decimal import ROUND_DOWN, ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal
from fractions import Fraction as F

from v9.delta import fplan as f, fterms as t, fxcarry as x, warrants as W
from v9.delta.contracts import DeltaRefusal

WANT_COUNTS = {"Timing": 135, "FX direction": 40, "Warrants": 30, "Interest": 24, "Rounding": 18, "FX guard": 5}


def rate(r, d="2028-01-25", reverse=False):
    return dict(unit_ccy="USD" if reverse else "CAD", per_ccy="CAD" if reverse else "USD", rate=r, date=d, source="Fictional")


def cases():
    """(group, inputs, expected, fn) exactly as challenge.py builds them (closures bound per case)."""
    out = []
    for a in ["0.21", "9.6875", "101", "17.08", "12509.10004"]:
        for direct, reverse in [("0.8", "1.25"), ("1.25", "0.8"), ("3.125", "0.32"), ("2.5", "0.4")]:
            want = F(a) / F(direct)
            for q in [rate(direct), rate(reverse, reverse=True)]:
                out.append(("FX direction", [a, q], want, lambda a=a, q=q: F(x.convert(a, "CAD", "USD", [q], "2028-02-03")["value"])))
    for rates, age, expected in [([rate("3")], None, "FX_PRECISION"), ([rate("2")], 8, "FX_RATE_STALE"), ([rate("2")], 9, F(1, 2)), ([rate("2"), rate("1.2")], None, "FX_RATE_CONFLICT"),
                                 ([rate("1.2", "2028-02-04")], None, "FX_RATE_MISSING")]:
        out.append(("FX guard", [rates, age], expected, lambda rates=rates, age=age: F(x.convert("1", "CAD", "USD", rates, "2028-02-03", max_age_days=age)["value"])))
    for b in (1, 3, 7, 15, 19):
        for r in (2, 5, 11):
            for y in [b, b + r, b + r + 1]:
                for day in (9, 10, 11):
                    p = f._base("Synthetic", opening={"as_of": f._d(1), "pools": [f._pool(str(b))]}, obligations=[f._ob("P", 10, str(y))])
                    p["receipts"] = [dict(id="R", amount=str(r), date=f._d(day), origin="ASSUMPTION", permitted_uses="ANY")]
                    result = "PAID" if b >= y or (day < 10 and b + r >= y) else "ORDER_DEPENDENT" if day == 10 and b + r >= y else "SHORT_WHEN_DUE"
                    out.append(("Timing", [b, r, y, day], result, lambda p=p: f.run(p)["obligation_states"]["P"]))
    for a, b in [("2027-12-19", "2028-02-29"), ("2028-02-28", "2028-03-01"), ("2028-11-27", "2029-01-02"), ("2026-01-01", "2027-01-01")]:
        days = (datetime.date.fromisoformat(b) - datetime.date.fromisoformat(a)).days
        for basis, n in [("ACT/365F", 365), ("ACT/360", 360)]:
            for rateval in ["0.017", "0.0645", "0.1"]:
                out.append(("Interest", [a, b, basis, rateval], F(631) * F(rateval) * days / n,
                            lambda a=a, b=b, basis=basis, rateval=rateval: F(t.accrue(start=a, end=b, principal_start=F(631), principal_changes=[], rates=[{"from": a, "rate": rateval}], day_count=basis, pay_dates=[b])["payments"][0]["amount"])))
    for mode, r in [("HALF_UP", ROUND_HALF_UP), ("HALF_EVEN", ROUND_HALF_EVEN), ("DOWN", ROUND_DOWN)]:
        for amt in ["11.155", "11.145", "0.005", "1.9999", "0", "31.0001"]:
            out.append(("Rounding", [mode, amt], F(Decimal(amt).quantize(Decimal("0.01"), rounding=r)), lambda amt=amt, mode=mode: F(t.round_amount(F(amt), {"places": 2, "rule": mode})[0])))
    for price in [4, 5, 8, 10, 12]:
        for exercise in (1, 2, 3):
            instrument = dict(kind="WARRANT", id="W", warrants="120", shares_per_warrant="1", strike=str(exercise), expiry="2027-11-30", exercise_date="2027-02-15", method="BOTH")
            data = dict(schema=W.DTERMS_SCHEMA, basis="ASSUMPTION", opening_shares="351", cash_before="252", prices=[str(price)], instruments=[instrument])
            for kind in ("CASH", "CASHLESS"):
                issued = F(120) if kind == "CASH" else F(120 * (price - exercise), price)
                cash = 252 + (120 * exercise if kind == "CASH" else 0)

                def compute(data=data, kind=kind):
                    row = next(v for v in W.reading(data)["rows"] if v["method"] == kind)
                    return (F(row["new_shares"]), F(row["denominators"]["new_vs_after"]), F(row["reconciliation"]["cash_per_share_after"]))
                out.append(("Warrants", [price, exercise, kind], (issued, issued / (351 + issued), cash / (351 + issued)), compute))
    return out


def seen(fn):
    try:
        return fn()
    except DeltaRefusal as e:
        return e.code


class Challenge(unittest.TestCase):
    def test_252_cases_as_subtests(self):
        cs = cases()
        self.assertEqual(len(cs), 252)
        self.assertEqual(dict(collections.Counter(g for g, *_ in cs)), WANT_COUNTS)
        for group, inputs, want, fn in cs:
            with self.subTest(group=group, inputs=repr(inputs)):
                self.assertEqual(seen(fn), want)


if __name__ == "__main__":
    unittest.main()
