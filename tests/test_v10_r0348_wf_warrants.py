"""R03-48 wf round 2 (order s12; owner choice WARRANTS open): warrants (cash vs cashless exercise, exercise conditional on a stated price,
expiry) and variable-price conversion (discount, floor, cap) as exact readings with their denominators (yuclaw.dilution-reading/1).
Expected values are hand arithmetic here. NEW: the module does not exist on 1b16cc9e (evidence wf/before_1b16cc9e_warrants.txt).
Worker check (Claude), not independent."""
import html as _html
import re
import unittest
from fractions import Fraction as Fr

from v9.delta import warrants as WR
from v9.delta.contracts import DeltaRefusal

N = lambda s: re.sub(r"\s+", " ", _html.unescape(s))  # noqa: E731
BASE = {"warrants": "10", "shares_per_warrant": "1", "strike": "2", "opening_shares": "100", "expiry": "2027-06-30", "exercise_date": "2027-03-31"}


def row(res, price, method):
    return next(r for r in res["rows"] if r["price"] == price and r["method"] == method)


class Warrants(unittest.TestCase):
    def test_cash_versus_cashless(self):
        res = WR.warrant(dict(BASE, prices=["5"]))
        c = row(res, "5", "CASH"); n = row(res, "5", "CASHLESS")
        self.assertEqual((c["new_shares"], c["cash"]), (str(10 * 1), str(10 * 1 * 2)))                       # W k ; W k X
        self.assertEqual((n["new_shares"], n["cash"]), (str(Fr(10 * 1 * (5 - 2), 5)), "0"))                   # W k (P - X) / P = 6
        self.assertEqual((c["denominators"]["new_vs_before"], c["denominators"]["new_vs_after"], c["denominators"]["retained"]), ("1/10", "1/11", "10/11"))
        self.assertEqual((n["denominators"]["new_vs_before"], n["denominators"]["new_vs_after"]), (str(Fr(6, 100)), str(Fr(6, 106))))
        self.assertEqual(res["potential_max"], "10")

    def test_exercise_conditional_on_price_and_expiry(self):
        res = WR.warrant(dict(BASE, prices=["2", "1.5"]))
        self.assertEqual({r["state"] for r in res["rows"]}, {"NOT_EXERCISED"}); self.assertEqual({r["new_shares"] for r in res["rows"]}, {"0"})
        late = WR.warrant(dict(BASE, prices=["5"], exercise_date="2027-07-01"))
        self.assertEqual({r["state"] for r in late["rows"]}, {"EXPIRED"})

    def test_fraction_never_a_placeholder(self):
        res = WR.warrant(dict(BASE, prices=["3"], method="CASHLESS"))                                       # 10 (3 - 2) / 3 = 10/3
        r = res["rows"][0]
        self.assertEqual((r["state"], r["new_shares"], r["detail"]["exact_single"]), ("UNRESOLVED", None, "10/3"))
        self.assertEqual(r["denominators"]["state"], "NOT_DETERMINED")
        fl = WR.warrant(dict(BASE, prices=["3"], method="CASHLESS", fraction_policy={"rule": "FLOOR"}))["rows"][0]
        self.assertEqual((fl["new_shares"], fl["detail"]["fraction"]), ("3", "1/3"))
        cil = WR.warrant(dict(BASE, prices=["3"], method="CASHLESS", fraction_policy={"rule": "CASH_IN_LIEU", "reference_price": "3"}))["rows"][0]
        self.assertEqual(cil["cash"], str(-Fr(1, 3) * 3))                                                   # 1/3 share × 3 paid out

    def test_denominators_zero_and_negative(self):
        z = WR.warrant(dict(BASE, prices=["5"], method="CASH", opening_shares="0"))["rows"][0]["denominators"]
        self.assertEqual((z["new_vs_before"], z["new_vs_before_reason"], z["new_vs_after"]), (None, "ZERO_DENOMINATOR", "1"))
        for bad in (dict(BASE, prices=["5"], opening_shares="-1"), dict(BASE, prices=[]), dict(BASE, prices=["0"]), dict(BASE, prices=["5"], method="PIK")):
            with self.assertRaises(DeltaRefusal) as ex:
                WR.warrant(bad)
            self.assertEqual(ex.exception.code, "DILUTION_INPUT")


class VariableConversion(unittest.TestCase):
    def test_discount_floor_cap(self):
        v = WR.variable_conversion({"principal": "100", "opening_shares": "100", "discount": "0.2", "reference_prices": ["5"]})
        r = v["rows"][0]                                                                                     # C = 5 × 0.8 = 4 ; 100 / 4 = 25
        self.assertEqual((r["conversion_price"], r["new_shares"]), ("4", "25"))
        self.assertEqual((r["denominators"]["new_vs_before"], r["denominators"]["new_vs_after"], r["denominators"]["retained"]), ("1/4", "1/5", "4/5"))   # 25 %, 20 %, 80 %
        self.assertEqual(v["maximum_state"], "UNBOUNDED")
        f = WR.variable_conversion({"principal": "100", "opening_shares": "100", "discount": "0.2", "reference_prices": ["5"], "floor_price": "4.5"})
        self.assertEqual((f["rows"][0]["bound"], f["rows"][0]["state"], f["rows"][0]["exact_single"]), ("FLOOR", "SHARES_UNRESOLVED", str(Fr(100) / Fr(9, 2))))
        self.assertEqual(f["maximum_shares"], str(Fr(100) / Fr(9, 2)))
        c = WR.variable_conversion({"principal": "100", "opening_shares": "100", "discount": "0", "reference_prices": ["10"], "cap_price": "5"})
        self.assertEqual((c["rows"][0]["bound"], c["rows"][0]["new_shares"]), ("CAP", "20"))

    def test_missing_reference_price_is_not_a_count(self):
        v = WR.variable_conversion({"principal": "100", "opening_shares": "100", "discount": "0.2"})
        self.assertEqual((v["rows"][0]["state"], v["rows"][0]["new_shares"], v["rows"][0]["denominators"]["after"]), ("CONVERSION_TERMS_MISSING", None, "100"))
        with self.assertRaises(DeltaRefusal):
            WR.variable_conversion({"principal": "100", "opening_shares": "100", "discount": "1", "reference_prices": ["5"]})

    def test_en_fr(self):
        v = WR.variable_conversion({"principal": "100", "opening_shares": "100", "discount": "0.2", "reference_prices": ["5"]})
        en, fr = N(WR.html(v, "en", esc=_html.escape)), N(WR.html(v, "fr", esc=_html.escape))
        self.assertIn("25 new shares: 25 % of the 100 before (25/100), 20 % of the 125 after (25/125); existing holders keep 80 %.", en)
        self.assertIn("25 actions nouvelles : 25 % des 100 actions avant (25/100), 20 % des 125 actions après (25/125) ; les porteurs actuels gardent 80 %.", fr)
        self.assertIn("No floor is stated: there is no maximum number of shares.", en)
        w = WR.warrant(dict(BASE, prices=["2"], method="CASH"))
        self.assertIn("non exercés (cours égal ou inférieur au prix d’exercice)", N(WR.html(w, "fr", esc=_html.escape)))


if __name__ == "__main__":
    unittest.main()
