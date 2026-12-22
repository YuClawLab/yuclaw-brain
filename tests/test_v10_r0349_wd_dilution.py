"""R03-49 wd (order 3C): warrants and variable-price conversions read over a saved plan (yuclaw.dilution-terms/1). FICTIONAL figures.
Worker check (Claude), not independent. NEW on 52b950d9: warrants.reading / DTERMS_SCHEMA do not exist there (evidence
workers/wd/fails_before/DILUTION_on_52b950d9.txt). Expected values are hand arithmetic written here."""
import pathlib
import sys
import unittest
from fractions import Fraction as Fr

from v9.delta import fplan as FP, warrants as W
from v9.delta.contracts import DeltaRefusal

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_v10_r0348_wf_debt_terms import two_loans  # noqa: E402


def wt(**kw):
    return dict({"kind": "WARRANT", "id": "W1", "warrants": "10", "shares_per_warrant": "1", "strike": "2", "expiry": "2027-06-30", "exercise_date": "2027-01-15", "method": "BOTH"}, **kw)


def cv(**kw):
    return dict({"kind": "VARIABLE_CONVERSION", "id": "N1", "principal": "100", "discount": "0.2"}, **kw)


def terms(ins, prices=("5",), **kw):
    return dict({"schema": W.DTERMS_SCHEMA, "basis": "ASSUMPTION", "opening_shares": "100", "cash_before": "50", "prices": list(prices), "instruments": ins}, **kw)


def rows(res, **sel):
    return [r for r in res["rows"] if all(r.get(k) == v for k, v in sel.items())]


class Warrants(unittest.TestCase):
    def test_cash_and_cashless_side_by_side_with_reconciliation(self):
        # 10 warrants x 1 at strike 2, price 5: cash 10 shares + 20 received (50 -> 70); cashless 10 x 3/5 = 6 shares, nothing received
        r = W.reading(terms([wt()]))
        c, n = rows(r, method="CASH")[0], rows(r, method="CASHLESS")[0]
        self.assertEqual((c["new_shares"], c["reconciliation"]["cash_in"], c["reconciliation"]["cash_after"], c["reconciliation"]["shares_after"]), ("10", "20", "70", "110"))
        self.assertEqual((n["new_shares"], n["reconciliation"]["cash_in"], n["reconciliation"]["cash_after"], n["reconciliation"]["shares_after"]), ("6", "0", "50", "106"))
        # cash per share 50/100 -> 70/110 = 7/11 (cash) and 50/106 = 25/53 (cashless)
        self.assertEqual((c["reconciliation"]["cash_per_share_before"], c["reconciliation"]["cash_per_share_after"], n["reconciliation"]["cash_per_share_after"]), ("1/2", "7/11", "25/53"))
        self.assertEqual((c["denominators"]["new_vs_before"], c["denominators"]["new_vs_after"], c["denominators"]["retained"]), ("1/10", "1/11", "10/11"))

    def test_at_or_below_strike_and_after_expiry(self):
        r = W.reading(terms([wt()], prices=("2", "1.5")))
        self.assertEqual({x["state"] for x in r["rows"]}, {"NOT_EXERCISED"}); self.assertEqual({x["new_shares"] for x in r["rows"]}, {"0"})
        r = W.reading(terms([wt(exercise_date="2027-07-01")]))
        self.assertEqual({x["state"] for x in r["rows"]}, {"EXPIRED"})

    def test_fractions_floor_cash_in_lieu_and_unresolved(self):
        # 7 warrants cashless at strike 2, price 5: 7 x 3/5 = 21/5 = 4.2 shares
        base = terms([wt(warrants="7", method="CASHLESS")])
        self.assertEqual(rows(W.reading(base))[0]["state"], "UNRESOLVED"); self.assertIsNone(rows(W.reading(base))[0]["new_shares"])
        fl = W.reading(terms([wt(warrants="7", method="CASHLESS", fraction_policy={"rule": "FLOOR"})]))
        self.assertEqual(rows(fl)[0]["new_shares"], "4")
        cil = rows(W.reading(terms([wt(warrants="7", method="CASHLESS", fraction_policy={"rule": "CASH_IN_LIEU", "reference_price": "5"})])))[0]
        self.assertEqual((cil["new_shares"], cil["reconciliation"]["cash_out"], cil["reconciliation"]["cash_after"]), ("4", "1", "49"))        # 0.2 x 5 = 1 paid out

    def test_share_limit_and_redemption(self):
        # limit 8: cash exercise issues 8 (16 received), 2 above the limit are not issued
        c = rows(W.reading(terms([wt(share_limit={"max_shares": "8"})])), method="CASH")[0]
        self.assertEqual((c["state"], c["new_shares"], c["excess_over_limit"], c["reconciliation"]["cash_in"]), ("LIMITED", "8", "2", "16"))
        # redeemed at 0.5 per warrant: 5 paid out, no shares; UNKNOWN reads both
        r = W.reading(terms([wt(method="CASH", redemption={"state": "UNKNOWN", "price_per_warrant": "0.5"})]))
        by = {x["redemption"]: x for x in r["rows"]}
        self.assertEqual((by["REDEEMED"]["new_shares"], by["REDEEMED"]["reconciliation"]["cash_out"], by["REDEEMED"]["reconciliation"]["cash_after"]), ("0", "5", "45"))
        self.assertEqual(by["NOT_REDEEMED"]["new_shares"], "10")


class VariableConversion(unittest.TestCase):
    def test_discount_floor_and_cap(self):
        # C = min(cap, max(floor, R (1 - d))): R 5 -> 4 -> 25 shares; floor 5 binds -> 20; cap 3 binds -> 100/3 not whole
        self.assertEqual(rows(W.reading(terms([cv()])))[0]["new_shares"], "25")
        self.assertEqual(rows(W.reading(terms([cv(floor_price="5")])))[0]["new_shares"], "20")
        r = rows(W.reading(terms([cv(cap_price="3", fraction_policy={"rule": "FLOOR"})])))[0]
        self.assertEqual((r["conversion_price"], r["new_shares"], r["bound"]), ("3", "33", "CAP"))

    def test_blocked_conversion_is_never_zero_dilution(self):
        # R 2 -> C 1.6 -> 100 / 1.6 = 62.5: no fraction rule -> NOT DETERMINED; the price total with a warrant is NOT DETERMINED (not 10, not 0)
        r = W.reading(terms([wt(method="CASH", strike="1"), cv()], prices=("2",)))
        n = rows(r, instrument="N1")[0]
        self.assertEqual((n["state"], n["new_shares"], n["reconciliation"]["shares_after"], n["reconciliation"]["cash_after"]), ("SHARES_UNRESOLVED", None, None, None))
        agg = r["aggregate"][0]
        self.assertEqual((agg["state"], agg["new_shares"], agg["blocked"], agg["denominators"]["state"]), ("NOT_DETERMINED", None, ["N1"], "NOT_DETERMINED"))

    def test_share_limit_leaves_principal_outstanding(self):
        # R 2, FLOOR: 62 shares; limit 50 -> 12 not issued -> 12 x 1.6 = 19.2 of principal not converted
        r = rows(W.reading(terms([cv(fraction_policy={"rule": "FLOOR"}, share_limit={"max_shares": "50"})], prices=("2",))))[0]
        self.assertEqual((r["state"], r["new_shares"], r["excess_over_limit"], r["unconverted_principal"]), ("LIMITED", "50", "12", "96/5"))

    def test_overhang_potential_against_issued(self):
        r = W.reading(terms([wt(), cv()]))
        self.assertEqual((r["potential"]["W1"], r["potential"]["N1"]["state"], r["potential_total"], r["potential_unbounded"]), ({"maximum_new_shares": "10", "state": "BOUNDED"}, "UNBOUNDED", None, ["N1"]))
        r = W.reading(terms([wt(), cv(share_limit={"max_shares": "50"})]))
        self.assertEqual((r["potential"]["N1"], r["potential_total"]), ({"maximum_new_shares": "50", "state": "BOUNDED_BY_SHARE_LIMIT"}, "60"))
        self.assertEqual(r["aggregate"][0]["issued_vs_potential"], {"issued_at_this_price": "35", "potential_maximum": "60", "potential_state": "BOUNDED"})     # 10 + 25 issued at 5; potential never added


class OverAPlan(unittest.TestCase):
    def test_shares_and_cash_from_the_plan(self):
        # two_loans: 100 million shares; cash on 2026-12-10 = 60 - 10 + 30 = 80 (USD millions) -> 80,000,000; cash exercise of 10 warrants at 2 -> +20
        t = {"schema": W.DTERMS_SCHEMA, "basis": "ASSUMPTION", "prices": ["5"], "instruments": [wt(method="CASH", exercise_date=FP._d(10), expiry="2027-06-30")]}
        r = W.reading(t, two_loans())["rows"][0]["reconciliation"]
        self.assertEqual((r["shares_before"], r["shares_before_source"], r["cash_before"], r["cash_before_source"], r["cash_after"]), ("100000000", "FROM_PLAN", "80000000", "FROM_PLAN", "80000020"))

    def test_input_refusals(self):
        for bad in ({"basis": "SOURCE"}, {"prices": []}, {"instruments": [wt(), wt()]}, {"instruments": [wt(share_limit={"x": 1})]}, {"instruments": [wt(redemption={"state": "MAYBE"})]}):
            with self.assertRaises(DeltaRefusal):
                W.reading(terms([wt()]) | bad)


class BlockedNeverZero(unittest.TestCase):
    """DC06e precedent: a blocked conversion never reads as zero dilution in storage, comparison or export (package replay)."""

    def test_storage_compare_and_export(self):
        import io, json, tempfile, zipfile  # noqa: E401
        from v9.delta import fterms as FTM, fterms_view as FTV, ppackage as PP, rproject as P
        sys.path.insert(0, str(pathlib.Path(__file__).parent))
        from test_v10_r0349_wd_terms import desk_with_plan
        t = terms([wt(method="CASH", strike="1"), cv()], prices=("2",))           # N1 at 2: 100 / 1.6 = 62.5, no fraction rule -> blocked
        with tempfile.TemporaryDirectory() as tmp:
            d, pid, rec = desk_with_plan(tmp); s1 = FTM.save(d, rec, None, t, FTM.preview(d, rec, None, t)["token"])
            body = json.dumps(s1["body"])
            self.assertNotIn('"new_shares"', body)                                 # storage: the terms and digests only, no share total
            row = FTV.compare_terms(d, [rec])[0]
            self.assertEqual(row["dilution_totals"], [("2", "CASH", "NOT_DETERMINED")]); self.assertEqual(row["potential_total"], "UNBOUNDED")
            html_ = FTV.compare_terms_html(d, [rec], "fr"); self.assertIn("non déterminé", html_); self.assertNotIn("actions nouvelles 0", html_)
            data = PP.export3(d, P.get(d, pid))
            r = [x for x in PP.verify3(data)["drafts16"]["rows"] if x.get("what") == "FINANCING_TERMS"][0]
            self.assertEqual((r["state"], r["dilution_totals"], r["potential_total"]), ("REPRODUCED", [{"price": "2", "method": "CASH", "new_shares": "NOT_DETERMINED"}], "UNBOUNDED"))
            from v9.delta import desk as K, financing_view as FNV, practice as PR
            o2 = PR.init(pathlib.Path(tmp) / "recipient"); rd = K.Desk(o2["desk"]); ib = rd.root / "packages" / "inbox"; ib.mkdir(parents=True); (ib / "p.zip").write_bytes(data)
            for lang, w_ in (("en", "not determined (never counted as 0)"), ("fr", "non déterminé (jamais compté comme 0)")):
                h = FNV.v_received(rd, lang, {"f": ["p.zip"]}, "c"); h = h.decode() if isinstance(h, bytes) else h
                self.assertIn('data-d16-dilution="NOT_DETERMINED"', h); self.assertIn(w_, h); self.assertIn('data-d16-potential="UNBOUNDED"', h)


if __name__ == "__main__":
    unittest.main()
