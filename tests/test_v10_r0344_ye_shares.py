"""R03-44 ye (order §10, R0343-XB-05 follow-through). Worker check (Claude), not independent. FICTIONAL funding plans.
The order asks every surface to tell apart ZERO ISSUED, NO CONVERSION REQUESTED, CONVERSION BLOCKED, SHARE COUNT UNKNOWN and SUPPORTED
CONVERSION. On cb0937ea the share reading said DETERMINED/UNDETERMINED with a basis, and a plan with no conversion and a conversion that
issued zero shares both read 'new shares: 0'. fcontrol.share_reading now derives ONE conversion_status (read time only; the engine record,
semantics/1-4 bytes and digests are unchanged: a blocked conversion still records issued 0, which stays the owner's semantics/5 question).
Expected values: evidence ye/EXPECTED/EXPECTED_SHARES_FX_UNITS_R03_44.json (Fractions, written before the run)."""
import copy
import unittest

from v9.delta import fcontrol as FC, fplan as F, funding_view as FV

E_ = "YE Fictional Co"


def pool(a):
    return {"key": "ops", "label": "ops", "amount": a, "entity": E_, "currency": None, "permitted_uses": "ANY", "origin": "ASSUMPTION"}


def note(**kw):
    n = {"id": "N7", "label": "Fictional note", "principal": "1000000", "conversion": {"form": "PRICE", "value": "3", "origin": "ASSUMPTION"}, "share_policy": None, "features": [], "origin": "ASSUMPTION"}
    n.update(kw); return n


def base(**kw):
    p = {"schema": "yuclaw.funding-plan/1", "semantics": "yuclaw.fplan-semantics/4", "fictional": True, "label": "FICTIONAL R03-44 ye", "money_unit": "USD", "currency": "USD",
         "share_unit": "shares", "share_class": "common", "entity": E_, "opening_shares": "100000000", "horizon_end": "2026-12-31",
         "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True}, "operating_uses": {"included": [], "omitted": []},
         "opening": {"as_of": "2026-12-01", "pools": [pool("20")]}, "obligations": [], "receipts": [], "facilities": [], "instruments": [note()], "actions": [], "ordering": {"same_day": "UNKNOWN"}}
    p.update(kw); return copy.deepcopy(p)


def conv(principal="1000000"):
    return {"id": "C1M", "kind": "CONVERT", "instrument": "N7", "principal": principal, "date": "2026-12-03", "entity": E_, "label": "Convert", "origin": "ASSUMPTION"}


def eq(gross, day, **kw):
    a = {"id": "EQ1", "kind": "EQUITY", "gross": gross, "fee": {"amount": "0"}, "price": "3", "date": day, "timing": "CONFIRMED" if day else "UNKNOWN", "pool": "ops", "entity": E_,
         "permitted_uses": "ANY", "share_class": "common", "label": "Equity", "origin": "ASSUMPTION"}
    a.update(kw); return a


CIL = {"reference_price": "3", "rule": "fictional: fraction x 3 paid in cash", "origin": "ASSUMPTION"}
CASES = {   # name: (plan, conversion_status, issued, after, end cash)
    "none": (base(), "NO_CONVERSION_REQUESTED", "0", "100000000", "20"),
    "dc06e_blocked": (base(actions=[conv()]), "CONVERSION_BLOCKED", None, None, "20"),
    "pik_blocked": (base(instruments=[note(share_policy="FLOOR_NO_CASH", features=["PIK_INTEREST"])], actions=[conv()]), "CONVERSION_BLOCKED", None, None, "20"),
    "zero_issued": (base(instruments=[note(principal="2", share_policy="FLOOR_NO_CASH")], actions=[conv("2")]), "ZERO_ISSUED", "0", "100000000", "20"),
    "zero_issued_cash_in_lieu": (base(instruments=[note(principal="2", share_policy="FLOOR_CASH_IN_LIEU", cash_in_lieu=CIL)], actions=[conv("2")]), "ZERO_ISSUED", "0", "100000000", "18"),
    "supported_floor": (base(instruments=[note(share_policy="FLOOR_NO_CASH")], actions=[conv()]), "SUPPORTED_CONVERSION", "333333", "100333333", "20"),
    "supported_cash_in_lieu": (base(instruments=[note(share_policy="FLOOR_CASH_IN_LIEU", cash_in_lieu=CIL)], actions=[conv()]), "SUPPORTED_CONVERSION", "333333", "100333333", "19"),
    "equity_timing_unknown": (base(instruments=[], actions=[eq("900000", None)]), "SHARE_COUNT_UNKNOWN", None, None, "20"),
    "opening_unknown": (base(opening_shares=None, instruments=[note(share_policy="FLOOR_NO_CASH")], actions=[conv()]), "SHARE_COUNT_UNKNOWN", "333333", None, "20"),
    "blocked_before_equity": (base(actions=[conv(), eq("900000", "2026-12-10", share_policy="FLOOR_NO_CASH")]), "CONVERSION_BLOCKED", None, None, "900020"),
    "equity_only": (base(instruments=[], actions=[eq("1000000", "2026-12-03", share_policy="FLOOR_NO_CASH")]), "NO_CONVERSION_REQUESTED", "333333", "100333333", "1000020"),
}


def end_cash(res):
    rows = res["scenarios"][0]["outcomes"]["rows"]
    return rows[-1]["total_cash_after"] if rows else None


class ConversionStatus(unittest.TestCase):
    def test_five_statuses_and_counts(self):
        for name, (plan, status, issued, after, cash) in CASES.items():
            with self.subTest(name):
                res = F.run(plan); rd = FC.share_reading(res, plan)
                self.assertEqual(rd["conversion_status"], status)
                self.assertEqual((rd["issued"], rd["after"]), (issued, after))
                if cash is not None and res["scenarios"][0]["outcomes"]["rows"]:
                    self.assertEqual(str(end_cash(res)), cash)

    def test_engine_record_is_unchanged_for_a_blocked_conversion(self):
        plan = CASES["dc06e_blocked"][0]; res = F.run(plan)
        self.assertEqual((res["shares"]["issued"], res["shares"]["after"]), ("0", "100000000"))      # semantics/4 record (R0343-XB-05): not rewritten
        self.assertEqual(FC.share_reading(res, plan)["engine_recorded"], {"issued": "0", "after": "100000000"})

    def test_zero_issued_and_none_requested_read_differently(self):
        for lang, a, b in (("en", "No conversion requested", "issued zero shares"), ("fr", "Aucune conversion demandée", "n’a émis aucune action")):
            h0 = FV.result_html(lang, F.run(CASES["none"][0]), CASES["none"][0]); h1 = FV.result_html(lang, F.run(CASES["zero_issued"][0]), CASES["zero_issued"][0])
            self.assertIn('data-conversion-status="NO_CONVERSION_REQUESTED"', h0); self.assertIn(a, h0)
            self.assertIn('data-conversion-status="ZERO_ISSUED"', h1); self.assertIn(b, h1)

    def test_blocked_page_gives_no_count_and_says_why(self):
        plan = CASES["dc06e_blocked"][0]
        for lang, words in (("en", "Conversion blocked"), ("fr", "Conversion bloquée")):
            h = FV.result_html(lang, F.run(plan), plan)
            self.assertIn('data-conversion-status="CONVERSION_BLOCKED"', h); self.assertIn(words, h); self.assertIn("C1M", h)
            self.assertIn('data-shares-after=""', h); self.assertNotIn("100,333,333", h); self.assertNotIn("100 333 333", h)
        fr = FV.result_html("fr", F.run(plan), plan)
        self.assertIn("État de la conversion :", fr); self.assertNotIn("'", fr.split('data-conversion-status')[1].split("</p>")[0])

    def test_supported_conversion_names_the_new_shares(self):
        plan = CASES["supported_floor"][0]; h = FV.result_html("en", F.run(plan), plan)
        self.assertIn('data-conversion-status="SUPPORTED_CONVERSION"', h); self.assertIn("333,333 new shares from C1M", h)


if __name__ == "__main__":
    unittest.main()
