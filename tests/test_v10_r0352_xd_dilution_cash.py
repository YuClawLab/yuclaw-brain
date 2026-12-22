"""R03-52 xd (FN-31, FN-30; MASTER s6 item 5 WARRANTS: "Present gross and net issuer cash, incremental diluted shares and cash per diluted share.
Require a valid denominator."; s15 FN-31: "Reconcile diluted cash per share with its numerator and denominator. Test fractional shares, zero
denominator, missing currency and an unknown conversion at the display boundary.").

XD-DIL-CASH-01  The dilution reading gave per-ROW cash (one instrument at a time) but no total over every instrument at a stated price: no gross
cash received, cash paid, net cash, diluted share count or cash per diluted share for the totals the page shows. A reader combining two rows
by hand double counts the cash before. Now each total carries them, reconciled exactly (Fraction), with the denominator named; a total that
is not determined (no fraction rule, unknown redemption, no reference price) gives NO cash per share (never 0); instruments read at
different exercise dates have no common cash before (not combined); the currency is the plan's, stated as such, or "not stated".
Display annex after reading_digest: saved /1 and /2 dilution terms replay to the same digest.
Expected values by hand from the stated terms (docstrings). FICTIONAL figures. Worker check (Claude), not independent."""
import html as _html
import re
import unittest
from fractions import Fraction as Fr

from v9.delta import fplan as FP, fterms_view as FV, warrants as W

U = lambda h: re.sub(r"[ \t\r\n]+", " ", re.sub("<[^>]+>", " ", _html.unescape(h)))  # noqa: E731


def wt(i, **kw):
    return dict({"kind": "WARRANT", "id": i, "warrants": "100", "shares_per_warrant": "1", "strike": "1", "expiry": "2027-06-30", "exercise_date": "2027-01-15", "method": "CASH"}, **kw)


def terms(ins, prices=("2",), cash="50", shares="100", schema=W.DTERMS_SCHEMA):
    t = {"schema": schema, "basis": "ASSUMPTION", "opening_shares": shares, "prices": list(prices), "instruments": ins}
    if cash is not None:
        t["cash_before"] = cash
    return t


def total(res, price, method):
    return next(a for a in res["aggregate_cash"] if a["price"] == price and a["warrant_method"] == method)


class AggregateCash(unittest.TestCase):
    def test_two_instruments_cash_and_cashless(self):
        """A 100 warrants CASH strike 1; B 50 warrants CASHLESS strike 1; price 2; 100 shares and cash 50 before (stated).
        Label CASH: A 100 shares + 100 received; B (cashless only) 50 x (2-1)/2 = 25 shares, nothing received -> 125 new shares, gross 100,
        paid 0, net 100, cash after 150, shares after 225, cash per diluted share 150/225 = 2/3 (before: 50/100 = 1/2)."""
        r = W.reading(terms([wt("A"), wt("B", warrants="50", method="CASHLESS")]))
        a = total(r, "2", "CASH")
        self.assertEqual((a["state"], a["new_shares"], a["gross_cash_in"], a["cash_out"], a["net_cash"], a["cash_before"], a["cash_after"], a["shares_after"]),
                         ("DETERMINED", "125", "100", "0", "100", "50", "150", "225"))
        self.assertEqual((a["cash_per_share_before"], a["cash_per_diluted_share"]), ("1/2", "2/3"))
        self.assertEqual(Fr(a["cash_after"]) / Fr(a["shares_after"]), Fr(2, 3))
        self.assertEqual(a["denominator"], {"shares_before": "100", "new_shares": "125", "shares_after": "225"})

    def test_fraction_policy_floor_counts_whole_shares_and_their_cash(self):
        """3 warrants x 0.5 share, strike 2, FLOOR: 1 share (1.5 rounded down), strike paid for 1 share = 2; 10 before, cash 0 before:
        cash after 2, shares after 11 -> 2/11 per diluted share. Nearby: no fraction rule -> NOT DETERMINED, no cash per share (never 0)."""
        r = W.reading(terms([wt("F", warrants="3", shares_per_warrant="0.5", strike="2", fraction_policy={"rule": "FLOOR"})], prices=("5",), cash="0", shares="10"))
        a = total(r, "5", "CASH")
        self.assertEqual((a["new_shares"], a["gross_cash_in"], a["cash_after"], a["cash_per_diluted_share"]), ("1", "2", "2", "2/11"))
        r = W.reading(terms([wt("F", warrants="3", shares_per_warrant="0.5", strike="2")], prices=("5",), cash="0", shares="10"))
        a = total(r, "5", "CASH")
        self.assertEqual((a["state"], a["cash_after"], a["cash_per_diluted_share"], a["why"]), ("NOT_DETERMINED", None, None, "SHARE_COUNT_NOT_DETERMINED"))

    def test_zero_denominator(self):
        """0 shares before, the warrant at or below its strike (price 1, strike 1): 0 new, 0 after -> no cash per share (ZERO_DENOMINATOR).
        Nearby: price 2 -> 100 new shares on 0 before: after 100, cash 50 + 100 = 150 -> 3/2 per diluted share; no 'before' figure."""
        r = W.reading(terms([wt("A")], prices=("1", "2"), shares="0"))
        a = total(r, "1", "CASH")
        self.assertEqual((a["shares_after"], a["cash_per_diluted_share"], a["why"]), ("0", None, "ZERO_DENOMINATOR"))
        b = total(r, "2", "CASH")
        self.assertEqual((b["shares_after"], b["cash_per_diluted_share"], b["cash_per_share_before"]), ("100", "3/2", None))

    def test_unknown_redemption_and_unknown_conversion(self):
        """Redemption UNKNOWN (100 warrants, 0.1 per warrant if redeemed): exercised 100 shares + 100 received, or redeemed 0 shares and 10 paid:
        the total stays open, so no cash per share. A conversion with no reference price: no share count, no cash per share."""
        r = W.reading(terms([wt("A", redemption={"state": "UNKNOWN", "price_per_warrant": "0.1"})]))
        a = total(r, "2", "CASH")
        self.assertEqual((a["state"], a["cash_per_diluted_share"], a["why"]), ("NOT_DETERMINED", None, "SHARE_COUNT_NOT_DETERMINED"))
        # conversion: principal 100, discount 0.2, reference 2 -> price 1.6 -> 62.5 shares: no fraction rule -> not determined (no cash per share);
        # FLOOR -> 62 shares, no cash moves: cash after 50 on 100 + 62 = 162 shares -> 50/162 = 25/81
        r = W.reading(terms([{"kind": "VARIABLE_CONVERSION", "id": "N", "principal": "100", "discount": "0.2"}], prices=("2",)))
        a = next(x for x in r["aggregate_cash"] if x["price"] == "2")
        self.assertEqual((a["state"], a["cash_per_diluted_share"], a["why"]), ("NOT_DETERMINED", None, "SHARE_COUNT_NOT_DETERMINED"))
        r = W.reading(terms([{"kind": "VARIABLE_CONVERSION", "id": "N", "principal": "100", "discount": "0.2", "fraction_policy": {"rule": "FLOOR"}}], prices=("2",)))
        a = next(x for x in r["aggregate_cash"] if x["price"] == "2")
        self.assertEqual((a["new_shares"], a["gross_cash_in"], a["cash_after"], a["cash_per_diluted_share"]), ("62", "0", "50", str(Fr(50, 162))))

    def test_different_exercise_dates_have_no_common_cash(self):
        """Cash before read from the plan at each exercise date: two dates give two plan cash figures -> no combined cash, no cash per share."""
        plan = FP._base("R03-52 xd dilution (FICTIONAL)", opening={"as_of": "2027-01-01", "pools": [FP._pool("50")]}, horizon_end="2027-12-31", opening_shares="100", share_unit="shares", money_unit="USD")
        plan["obligations"] = [dict(FP._ob("O", 1, "10"), date="2027-02-01")]
        r = W.reading(terms([wt("A"), wt("B", exercise_date="2027-03-01")], cash=None), plan)
        a = total(r, "2", "CASH")
        self.assertEqual((a["new_shares"], a["cash_after"], a["cash_per_diluted_share"], a["why"]), ("200", None, None, "NO_COMMON_CASH_BEFORE"))
        self.assertEqual(a["currency"], {"code": "USD", "basis": "PLAN_CURRENCY"})
        r = W.reading(terms([wt("A"), wt("B")], cash=None), plan)                 # nearby: one date (2027-01-15): plan cash 50, combined
        a = total(r, "2", "CASH")
        self.assertEqual((a["cash_before"], a["cash_after"], a["cash_per_diluted_share"]), ("50", "250", str(Fr(250, 300))))

    def test_digest_unchanged_and_currency_not_stated_without_a_plan(self):
        t = terms([wt("A")])
        r = W.reading(t)
        self.assertEqual(total(r, "2", "CASH")["currency"], {"code": None, "basis": "NOT_STATED"})
        body = {k: v for k, v in r.items() if k not in ("reading_digest", "corrections", "aggregate_cash")}
        from v9.delta import workspace as w
        old = W._reading(t, None, r0351=False, memo={})
        self.assertEqual(r["reading_digest"], old["reading_digest"])             # /1: the R03-50 digest, as before
        t2 = dict(t, schema=W.DTERMS_SCHEMA2); r2 = W.reading(t2)
        self.assertEqual(w.digest({k: v for k, v in r2.items() if k not in ("reading_digest", "aggregate_cash")}), r2["reading_digest"])   # /2: the annex is outside
        self.assertTrue(body)

    def test_page_en_fr(self):
        r = W.reading(terms([wt("A"), wt("B", warrants="50", method="CASHLESS")]))
        for lang, ws in (("en", ("At 2, warrants cash exercise: received 100, paid 0, net 100; cash 50 before and 150 after; 225 shares after (100 before + 125 new): ≈ 0.666667 (2/3) per diluted share (150 ÷ 225), against ≈ 0.500000 (1/2) before; currency not stated",)),
                         ("fr", ("À 2, bons exercice en espèces : reçu 100, payé 0, net 100 ; trésorerie 50 avant et 150 après ; 225 actions après (100 avant + 125 nouvelles) : ≈ 0,666667 (2/3) par action diluée (150 ÷ 225), contre ≈ 0,500000 (1/2) avant ; devise non indiquée",))):
            h = U(FV.dil_html(r, lang))
            for w_ in ws:
                self.assertIn(w_, h)
        r = W.reading(terms([wt("F", warrants="3", shares_per_warrant="0.5", strike="2")], prices=("5",), cash="0", shares="10"))
        for lang, w_ in (("en", "no cash per diluted share: the share count is not determined"), ("fr", "aucune trésorerie par action diluée : le nombre d’actions n’est pas déterminé")):
            self.assertIn(w_, U(FV.dil_html(r, lang)))


if __name__ == "__main__":
    unittest.main()
