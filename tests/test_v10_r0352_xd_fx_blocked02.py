"""R03-52 xd (XF52-FX-BLOCKED-02, joint with xf XF52-FX-BLOCKED-01; MASTER s6.3 "Do not count unconverted CAD as USD"; FN-10, FN-28).
A /1-/4 one-currency plan (no fx block: no rate stated at all) holding an item in another currency: the engine leaves that item out of the
run (never zero, never plan currency), so the shortfall it leaves is not decided. R03-49..51 and xf's 53a2833d (scoped to plans with an fx
block) still read it as a confirmed failure: risk scan FIRST_UNMET_PAYMENT HIGH, "4.38 unpaid when due", RUNWAY_BELOW_HORIZON HIGH, and
allocexact.confirmed_short kept the payment (debt terms: observed missed payment).
Plan: opening CAD 7 in the only account, USD 4.38 due 2027-01-20, money unit USD, semantics /4, no rates. By hand: whether 7 CAD pays 4.38 USD
depends on a rate the plan does not state (it does at any rate above 4.38/7 = 0.6257 USD per CAD), so the payment is not decided.
Now: MEDIUM, not a confirmed failure (unpaid None, computed 4.38 kept as unpaid_computed, depends on FX_NOT_CONVERTED, the foreign item
named, clears when each foreign item is restated in USD from a source); no RUNWAY_BELOW_HORIZON; not in confirmed_short; EN/FR words.
Nearby (stay confirmed): the foreign item is a receipt dated AFTER the due date (it cannot pay it), or the only foreign item is an outflow.
FICTIONAL figures. Worker check (Claude), not independent."""
import pathlib
import sys
import unittest

from v9.delta import allocexact as AX, fplan as FP, riskscan as RS, riskscan_view as RV

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_v10_r0349_wx_fx_surfaces import plan_a  # noqa: E402


def one_ccy(p):
    del p["fx"]; p["semantics"] = FP.SEMANTICS_V4
    return p


def fu(p):
    return [f for f in RS.scan_plan(p) if f["code"] == "FIRST_UNMET_PAYMENT"]


class ForeignItemInOneCurrencyPlan(unittest.TestCase):
    def test_not_a_confirmed_failure(self):
        p = one_ccy(plan_a()); r = FP.run(p)
        self.assertEqual(r["obligation_states"]["PAY"], "SHORT_WHEN_DUE")                  # the recorded engine state is unchanged
        self.assertEqual(AX.confirmed_short(p, r), [])
        fs = RS.scan_plan(p)
        f = next(f for f in fs if f["code"] == "FIRST_UNMET_PAYMENT")
        b = f["basis"]
        self.assertEqual((f["severity"], b["classification"], b["unpaid"], b["unpaid_computed"], b["depends_on"], [x["item"] for x in b["fx_items"]]),
                         ("MEDIUM", "UNKNOWN_INPUT", None, "4.38", "FX_NOT_CONVERTED", ["ops"]))
        self.assertNotIn("RUNWAY_BELOW_HORIZON", [f["code"] for f in fs])
        self.assertNotIn("fx", b)                                                           # no rate context exists on a /4 plan
        en, fr = RV.describe(f, "en"), RV.describe(f, "fr")
        self.assertIn("is in another currency and was not converted (no usable rate)", en["basis"])
        self.assertIn("so this is not a finding that the payment fails", en["basis"])
        self.assertIn("n’a pas été converti (aucun taux utilisable)", fr["basis"])
        self.assertIn("Each foreign item restated in USD", en["clears"])

    def test_nearby_foreign_receipt_after_the_due_date_stays_confirmed(self):
        p = one_ccy(plan_a()); p["opening"]["pools"] = [FP._pool("0")]
        p["receipts"] = [{"id": "RC", "date": "2027-02-01", "amount": "7", "pool": "ops", "entity": FP.E0, "permitted_uses": FP.ANY, "label": "RC", "origin": "ASSUMPTION", "timing": "CONFIRMED", "currency": "CAD"}]
        (f,) = fu(p)
        self.assertEqual((f["severity"], f["basis"]["classification"], f["basis"]["unpaid"]), ("HIGH", "FAILED_OBLIGATION", "4.38"))

    def test_nearby_no_foreign_item_unchanged(self):
        p = one_ccy(plan_a()); p["opening"]["pools"] = [FP._pool("3")]                    # USD 3 < 4.38: confirmed, 1.38 unpaid
        (f,) = fu(p)
        self.assertEqual((f["severity"], f["basis"]["classification"], f["basis"]["unpaid"]), ("HIGH", "FAILED_OBLIGATION", "1.38"))


if __name__ == "__main__":
    unittest.main()
