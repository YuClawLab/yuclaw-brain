"""R03-48 wf round 2 (WA-D4/WA-D5; owner choice FX-D4-D5 open): the stricter option shown next to today's behaviour, read only
(yuclaw.calendar-fx-strict-reading/1). Today's acceptance, answers and digests are unchanged; no save path calls require_strict.
NEW: strict_reading/strict_html/require_strict do not exist on 1b16cc9e (evidence wf/before_1b16cc9e_fx_strict.txt). Worker check (Claude)."""
import copy
import html as _html
import re
import unittest

from v9.delta import fxdisclose as FXD, paycal as PC
from v9.delta.contracts import DeltaRefusal
from test_v10_r0342_lead_fx_input_notes import PAY, cal, rc

N = lambda s: re.sub(r"\s+", " ", _html.unescape(s))  # noqa: E731


class StrictReading(unittest.TestCase):
    def test_ordinary_calendar(self):
        c = cal([rc("RC", "7", "0.625", "to_per_from"), PAY])
        self.assertEqual(FXD.strict_reading(c), {"schema": "yuclaw.calendar-fx-strict-reading/1", "today": "ACCEPTED", "strict_option": "WOULD_ACCEPT", "findings": []})
        self.assertEqual(FXD.strict_html(c, "en"), ""); FXD.require_strict(c)

    def test_unit_and_conflict_both_listed_today_unchanged(self):
        c = cal([rc("A", "7", "1.6", "from_per_to", unit="CAD thousands"), rc("B", "7", "1.6", "to_per_from"), PAY], unit="USD")
        before = PC.run(copy.deepcopy(c))["result"]["result_digest"]
        sr = FXD.strict_reading(c)
        self.assertEqual((sr["today"], sr["strict_option"]), ("ACCEPTED_WITH_NOTES", "WOULD_REFUSE_NEW_SAVE"))
        self.assertEqual([f["code"] for f in sr["findings"]], ["ITEM_UNIT_CONTRADICTS_CALENDAR", "FX_RATE_CONFLICT_SAME_DATE"])
        with self.assertRaises(DeltaRefusal) as ex:
            FXD.require_strict(c)
        self.assertEqual(ex.exception.code, "CALENDAR_FX_STRICT")
        en, fr = N(FXD.strict_html(c, "en")), N(FXD.strict_html(c, "fr"))
        self.assertIn("item A states unit CAD thousands, the calendar is in USD; A, B convert CAD on 2027-01-09 at different rates", en)
        self.assertIn("Saved calendars are never re-judged. Nothing here is applied.", en)
        self.assertIn("Choix du propriétaire FX-D4-D5 : le même calendrier", fr); self.assertIn("ne sont jamais rejugés", fr)
        self.assertEqual(PC.run(copy.deepcopy(c))["result"]["result_digest"], before)

    def test_reciprocal_same_rate_passes_strict(self):
        c = cal([rc("A", "7", "1.6", "from_per_to"), rc("B", "7", "0.625", "to_per_from"), PAY])
        self.assertEqual(FXD.strict_reading(c)["strict_option"], "WOULD_ACCEPT")


class CalendarPage(unittest.TestCase):
    def test_page_shows_option_en_fr(self):
        import test_v10_r0342_wa_fx_disclosure as T
        from v9.delta import project_view2 as PV2
        b = T.Base("setUp"); b.setUp()
        try:
            r = b.existing(T.cal([T.rc("7", "1.6"), dict(T.rc("7", "1.6", "to_per_from"), id="RC2"), T.pay("4.38")], PC.SCHEMA_EXACT), "conflict")
            for lang in ("en", "fr"):
                self.assertIn('data-fx-strict="WOULD_REFUSE_NEW_SAVE"', T.h(PV2.v_calendar(b.d, lang, b.q(pid=b.pj["id"], sc=r["id"]), "x")), lang)
        finally:
            b.tearDown()


if __name__ == "__main__":
    unittest.main()
