"""R03-42 lead (WA-D4, WA-D5): inputs every build accepts but does not use as a reader may expect are now stated where the calendar's result
is shown, without changing any answer, digest or saved format. Expected values: evidence_r0342_…/lead/fx_input_notes/EXPECTED.json (written
before the implementation). Fictional data only. Author check (Claude), not independent.
On 3dee21eb (before) input_notes does not exist and the calendar page shows nothing for either input."""
import copy
import unittest
from fractions import Fraction

from v9.delta import fxdisclose as FXD, paycal as PC


def cal(items, unit="USD"):
    return {"schema": PC.SCHEMA_EXACT, "currency": "USD", "unit": unit, "fictional": True, "label": "FICTIONAL", "accounts": [{"key": "ops", "opening": "0", "allowed_uses": ["debt"], "restriction_basis": "SCENARIO_POLICY"}], "items": items}


def rc(i, amt, rate, conv, rd="2027-01-09", **k):
    return {"id": i, "kind": "receipt", "status": "ASSUMED", "amount": amt, "account": "ops", "date": "2027-01-10", "label": "r", "currency": "CAD", "fx": {"rate": rate, "rate_date": rd, "rate_source": "FICTIONAL", "convention": conv}, **k}


PAY = {"id": "PAY", "kind": "payment", "status": "ASSUMED", "amount": "4.38", "use": "debt", "date": "2027-01-20", "label": "p"}


class InputNotes(unittest.TestCase):
    def check_unchanged(self, c):
        a = PC.run(copy.deepcopy(c)); FXD.note_html(c, "en"); FXD.note_html(c, "fr"); b = PC.run(copy.deepcopy(c))
        self.assertEqual(a["result"]["result_digest"], b["result"]["result_digest"]); self.assertEqual(PC.digest(c), PC.digest(copy.deepcopy(c)))

    def test_ordinary_calendar_has_no_note(self):
        c = cal([rc("RC", "7", "0.625", "to_per_from"), PAY])
        n = FXD.input_notes(c); self.assertTrue({"unit_ignored", "conflicting_rates"} <= set(n) and not any(n.values()), n); self.assertEqual(FXD.note_html(c, "en"), ""); self.check_unchanged(c)

    def test_item_unit_the_calendar_does_not_use(self):
        c = cal([rc("RC", "7", "1.6", "from_per_to", unit="CAD thousands"), PAY], unit="USD millions")
        self.assertEqual(FXD.input_notes(c)["unit_ignored"], [{"item": "RC", "item_unit": "CAD thousands", "calendar_unit": "USD millions"}])
        en, fr = FXD.input_notes_html(c, "en"), FXD.input_notes_html(c, "fr")
        self.assertIn('data-item-unit-ignored="RC"', en); self.assertIn("is not used", en); self.assertIn("n’est pas utilisée", fr); self.assertIn(" :", fr)
        self.check_unchanged(c)

    def test_conflicting_effective_rates_same_rate_date(self):
        c = cal([rc("A", "7", "1.6", "from_per_to"), rc("B", "7", "1.6", "to_per_from"), PAY])
        n = FXD.input_notes(c)["conflicting_rates"]
        self.assertEqual(n, [{"currency": "CAD", "rate_date": "2027-01-09", "items": ["A", "B"], "effective_calendar_per_item": sorted([str(1 / Fraction("1.6")), str(Fraction("1.6"))], key=Fraction)}])
        en = FXD.note_html(c, "en"); self.assertIn('data-conflicting-rates="A,B"', en); self.assertIn("0.625 / 1.6 USD per CAD", en)
        self.check_unchanged(c)

    def test_same_rate_stated_both_ways_is_not_a_conflict(self):
        c = cal([rc("A", "7", "1.6", "from_per_to"), rc("B", "7", "0.625", "to_per_from"), PAY])
        self.assertEqual(FXD.input_notes(c)["conflicting_rates"], [])

    def test_different_rate_dates_are_not_compared(self):
        c = cal([rc("A", "7", "1.6", "from_per_to"), rc("B", "7", "1.6", "to_per_from", rd="2027-02-01"), PAY])
        self.assertEqual(FXD.input_notes(c)["conflicting_rates"], [])


class CalendarPage(unittest.TestCase):
    def test_calendar_page_shows_the_conflict_en_fr(self):
        import test_v10_r0342_wa_fx_disclosure as T
        from v9.delta import project_view2 as PV2
        b = T.Base("setUp"); b.setUp()
        try:
            r = b.existing(T.cal([T.rc("7", "1.6"), dict(T.rc("7", "1.6", "to_per_from"), id="RC2"), T.pay("4.38")], PC.SCHEMA_EXACT), "conflict")
            for lang in ("en", "fr"):
                self.assertIn('data-conflicting-rates="RC,RC2"', T.h(PV2.v_calendar(b.d, lang, b.q(pid=b.pj["id"], sc=r["id"]), "x")), lang)
        finally:
            b.tearDown()


if __name__ == "__main__":
    unittest.main()
