"""R03-51 xd (MASTER s05 WARRANTS; FN-30, FN-31, A05.04, LIM-22): warrant totals, unknown redemption, fractional cash exercise, partial
exercise and exercise windows. FICTIONAL figures. Worker check (Claude), not independent.
Expected values are written by hand or computed here with Fraction from the stated terms, never copied from product output (the two
digest pins in Compat are byte-compatibility pins captured on ae3b93ab, not financial expectations)."""
import unittest
from fractions import Fraction as Fr

from v9.delta import warrants as W
from v9.delta.contracts import DeltaRefusal


def wt(**kw):
    return dict({"kind": "WARRANT", "id": "W1", "warrants": "10", "shares_per_warrant": "1", "strike": "2", "expiry": "2027-06-30", "exercise_date": "2027-01-15", "method": "BOTH"}, **kw)


def terms(ins, prices=("5",), schema=None, **kw):
    return dict({"schema": schema or W.DTERMS_SCHEMA, "basis": "ASSUMPTION", "opening_shares": "1000", "cash_before": "0", "prices": list(prices), "instruments": ins}, **kw)


def fs(x):
    x = Fr(x)
    return str(x.numerator) if x.denominator == 1 else f"{x.numerator}/{x.denominator}"


class Totals(unittest.TestCase):
    def test_mixed_stated_methods_are_all_counted(self):
        # XD-WARR-01. A: 100 warrants, CASH only, strike 1; B: 50 warrants, CASHLESS only, strike 1; price 2.
        # A issues 100; B issues 50 x (2 - 1) / 2 = 25. Whatever label the total carries, it must hold both instruments: 125.
        want = Fr(100) + Fr(50) * (2 - 1) / 2
        r = W.reading(terms([wt(id="A", warrants="100", strike="1", method="CASH"), wt(id="B", warrants="50", strike="1", method="CASHLESS")], prices=("2",)))
        self.assertTrue(r["aggregate"])
        for a in r["aggregate"]:
            self.assertEqual((a["state"], a["new_shares"]), ("DETERMINED", fs(want)), a)
            self.assertEqual(a["denominators"]["after"], fs(1000 + want))

    def test_both_methods_instrument_follows_the_label_and_single_method_stays(self):
        # A: BOTH (100 warrants strike 1), B: CASHLESS only (50, strike 1); price 2: cash label 100 + 25, cashless label 50 + 25
        r = W.reading(terms([wt(id="A", warrants="100", strike="1"), wt(id="B", warrants="50", strike="1", method="CASHLESS")], prices=("2",)))
        got = {a["warrant_method"]: a["new_shares"] for a in r["aggregate"]}
        self.assertEqual(got, {"CASH": fs(Fr(125)), "CASHLESS": fs(Fr(75))})

    def test_unknown_redemption_leaves_the_total_open_with_bounds(self):
        # XD-WARR-02. Redeemed -> 0 new shares; not redeemed -> 100. Unknown is not a determined 100: NOT_DETERMINED, bounds 0..100.
        r = W.reading(terms([wt(id="A", warrants="100", strike="1", method="CASH", redemption={"state": "UNKNOWN", "price_per_warrant": "0.1"})], prices=("2",)))
        a = r["aggregate"][0]
        self.assertEqual((a["state"], a["new_shares"], a["blocked"]), ("NOT_DETERMINED", None, ["A"]))
        self.assertEqual(a["bounds"], {"low": "0", "high": "100", "why": "REDEMPTION_UNKNOWN"})

    def test_stated_redemption_counts_the_redeemed_branch(self):
        # Redemption stated TRUE: no shares from A, a determined 0 from it; B still counted (CASH, 10 warrants strike 2 at 5 -> 10)
        r = W.reading(terms([wt(id="A", warrants="100", strike="1", method="CASH", redemption={"state": "TRUE", "price_per_warrant": "0.1"}), wt(id="B", method="CASH")]))
        a = r["aggregate"][0]
        self.assertEqual((a["state"], a["new_shares"]), ("DETERMINED", "10"))


class Fractions(unittest.TestCase):
    def test_cash_exercise_fraction_needs_a_rule(self):
        # XD-WARR-03. 3 warrants x 0.5 share = 3/2 shares: no fraction rule -> not determined (never 3/2 shares issued, never 0)
        r = W.reading(terms([wt(warrants="3", shares_per_warrant="0.5", method="CASH")]))
        row = r["rows"][0]
        self.assertEqual((row["state"], row["new_shares"], row["blocked_by"]), ("UNRESOLVED", None, "FRACTION_POLICY"))
        self.assertIsNone(row["reconciliation"]["cash_after"])
        self.assertEqual(r["aggregate"][0]["state"], "NOT_DETERMINED")

    def test_cash_exercise_floor(self):
        # FLOOR: floor(3/2) = 1 share issued; the holder pays the strike for the whole share only: 1 x 2 = 2 received
        row = W.reading(terms([wt(warrants="3", shares_per_warrant="0.5", method="CASH", fraction_policy={"rule": "FLOOR"})]))["rows"][0]
        self.assertEqual((row["new_shares"], row["reconciliation"]["cash_in"], row["reconciliation"]["cash_after"]), ("1", "2", "2"))

    def test_whole_cash_exercise_unchanged(self):
        row = W.reading(terms([wt(warrants="4", shares_per_warrant="0.5", method="CASH")]))["rows"][0]
        self.assertEqual((row["state"], row["new_shares"], row["reconciliation"]["cash_in"]), ("EXERCISED", "2", "4"))


class PartialAndWindow(unittest.TestCase):
    S2 = "yuclaw.dilution-terms/2"

    def test_partial_exercise(self):
        # XD-WARR-04. 100 warrants, 40 exercised, strike 1, price 2: cash 40 shares + 40 received; cashless 40 x 1/2 = 20 shares; 60 outstanding
        r = W.reading(terms([wt(warrants="100", strike="1", exercised_warrants="40")], prices=("2",), schema=self.S2))
        by = {x["method"]: x for x in r["rows"]}
        self.assertEqual((by["CASH"]["new_shares"], by["CASH"]["reconciliation"]["cash_in"]), ("40", "40"))
        self.assertEqual(by["CASHLESS"]["new_shares"], fs(Fr(40) * (2 - 1) / 2))
        self.assertEqual({x["warrants_outstanding_after"] for x in r["rows"]}, {"60"})
        self.assertEqual(r["potential"]["W1"]["maximum_new_shares"], "100")          # the unexercised 60 stay potential; the maximum is still W x k

    def test_partial_exercise_needs_schema_2_and_a_valid_count(self):
        with self.assertRaises(DeltaRefusal):                                        # an older reader would ignore it: /1 refuses the field
            W.reading(terms([wt(exercised_warrants="4")]))
        for bad in ("11", "-1", "x"):
            with self.assertRaises(DeltaRefusal):
                W.reading(terms([wt(exercised_warrants=bad)], schema=self.S2))

    def test_exercise_window(self):
        # XD-WARR-05. Exercisable from 2027-02-01: a 2027-01-15 exercise is not yet possible (0 shares, 0 cash); on 2027-02-01 it is
        r = W.reading(terms([wt(exercisable_from="2027-02-01")], schema=self.S2))
        self.assertEqual({(x["state"], x["new_shares"], x["reconciliation"]["cash_in"]) for x in r["rows"]}, {("NOT_YET_EXERCISABLE", "0", "0")})
        r = W.reading(terms([wt(exercisable_from="2027-02-01", exercise_date="2027-02-01", method="CASH")], schema=self.S2))
        self.assertEqual((r["rows"][0]["state"], r["rows"][0]["new_shares"]), ("EXERCISED", "10"))
        with self.assertRaises(DeltaRefusal):                                        # a window opening after expiry
            W.reading(terms([wt(exercisable_from="2027-07-01")], schema=self.S2))
        with self.assertRaises(DeltaRefusal):
            W.reading(terms([wt(exercisable_from="2027-02-01")]))                    # /1 refuses the field


class Compat(unittest.TestCase):
    """Saved terms store the reading digest; an unaffected reading keeps the R03-50 digest (pins captured on ae3b93ab), and a corrected one
    keeps the R03-50 digest too while listing what changed (so saved terms replay and the correction is shown, never silent)."""

    def test_unaffected_digest_pins(self):
        t = dict(schema=W.DTERMS_SCHEMA, basis="ASSUMPTION", opening_shares="100", cash_before="50", prices=["5", "1.5"],
                 instruments=[wt(), dict(kind="VARIABLE_CONVERSION", id="N1", principal="100", discount="0.2")])
        r = W.reading(t)
        self.assertEqual(r["reading_digest"], "555afc17c67ba4cf63274068d2cdbbb542e33986e06d645f41e0580c45bef789")
        self.assertNotIn("corrections", r)

    def test_corrected_reading_lists_the_change(self):
        r = W.reading(terms([wt(id="A", warrants="100", strike="1", method="CASH"), wt(id="B", warrants="50", strike="1", method="CASHLESS")], prices=("2",)))
        ch = [c for c in r["corrections"] if c["what"] == "aggregate"]
        self.assertEqual(sorted((c["warrant_method"], c["r0350"], c["now"]) for c in ch), [("CASH", "100", "125"), ("CASHLESS", "25", "125")])


if __name__ == "__main__":
    unittest.main()
