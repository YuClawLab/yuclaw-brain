"""R03-52 xv XV-OBS-SWALLOW-01: the freshness stamp's trading-day tag may never silently disappear.

useful_blocks._is_last_completed_session wrapped the NYSE calendar in `except Exception: return False`, so any calendar failure (the
missing psycopg2 of XV-U350-LAZY-01, a date past the registered calendar, missing time-zone data) printed the SAME stamp as a page whose
data really lags — a silent, different stamp. Now an expected calendar failure (cannot import, unknown time zone, outside the
registered range) is said on the page ("trading-day status unavailable" / FR « statut de la séance boursière indisponible »), and any
other error is not swallowed. A clean calendar keeps today's exact output."""
import unittest
import zoneinfo
from datetime import datetime, timezone
from unittest import mock

from v3.u350 import market_calendar as mc
from v3.web import useful_blocks as UB

GEN = datetime(2026, 9, 15, 2, 0, tzinfo=timezone.utc)                    # Tuesday 02:00 UTC -> last completed session Mon 2026-09-14


class CleanCalendar(unittest.TestCase):
    def test_exact_output_is_unchanged(self):
        self.assertEqual(UB.freshness_strip("2026-09-14", GEN), "Data through 2026-09-14 (last completed U.S. trading day); generated at 2026-09-15 02:00 UTC.")
        self.assertEqual(UB.freshness_strip("2026-09-11", GEN), "Data through 2026-09-11; generated at 2026-09-15 02:00 UTC.")
        self.assertEqual(UB.freshness_strip("2026-09-11", datetime(2026, 9, 12, 3, 0, tzinfo=timezone.utc)),
                         "Data through 2026-09-11 (last completed U.S. trading day); generated at 2026-09-12 03:00 UTC.")

    def test_an_unknown_data_date_gets_no_tag_and_no_note(self):
        self.assertEqual(UB.freshness_strip("unavailable", GEN), "Data through unavailable; generated at 2026-09-15 02:00 UTC.")

    def test_french_stamp_uses_french_typography(self):
        self.assertEqual(UB.freshness_strip("2026-09-14", GEN, lang="fr"),
                         "Données jusqu’au 2026-09-14 (dernière séance boursière américaine terminée) ; générées le 2026-09-15 à 02:00 UTC.")
        self.assertEqual(UB.freshness_strip("2026-09-11", GEN, lang="fr"), "Données jusqu’au 2026-09-11 ; générées le 2026-09-15 à 02:00 UTC.")


class CalendarFailure(unittest.TestCase):
    def test_each_expected_calendar_failure_is_said_on_the_page(self):
        for exc in (ValueError("2031-01-02 outside registered calendar range"), ModuleNotFoundError("No module named 'psycopg2'", name="psycopg2"),
                    zoneinfo.ZoneInfoNotFoundError("No time zone found with key America/New_York")):
            with self.subTest(type(exc).__name__), mock.patch.object(mc, "latest_completed_session", side_effect=exc):
                self.assertEqual(UB.freshness_strip("2026-09-14", GEN),
                                 "Data through 2026-09-14 (trading-day status unavailable); generated at 2026-09-15 02:00 UTC.")
                self.assertEqual(UB.freshness_strip("2026-09-14", GEN, lang="fr"),
                                 "Données jusqu’au 2026-09-14 (statut de la séance boursière indisponible) ; générées le 2026-09-15 à 02:00 UTC.")

    def test_an_unexpected_error_is_not_swallowed(self):
        with mock.patch.object(mc, "latest_completed_session", side_effect=RuntimeError("calendar bug")):
            with self.assertRaises(RuntimeError):
                UB.freshness_strip("2026-09-14", GEN)


class SiteCheckers(unittest.TestCase):
    def test_the_site_checkers_recognise_the_unavailable_stamp_as_the_one_strip(self):
        import sys
        from xv_paths import checkout_root, checkout_tool
        sys.path.insert(0, str(checkout_root() / "tools"))
        stamp = "Data through 2026-09-14 (trading-day status unavailable); generated at 2026-09-15 02:00 UTC."
        for name in ("check_site_walk", "check_header_layout"):
            self.assertEqual(len(checkout_tool(name).RE_STRIP_PHRASE.findall(stamp)), 1, name)
