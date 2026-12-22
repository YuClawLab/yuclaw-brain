"""R03-49 wr — R0349-WR-LT-PARTIAL-01 / R0349-WR-LT-ROUNDED-01 (order s5: "distinguish a tiny positive holding rounded to 0.00 % from no
position"; "never infer a zero"). Worker check (Claude), not independent. FICTIONAL cards only.

52b950d9: etf.look_through() on a PARTIAL snapshot (top positions only) that does not show the issuer returned status NOT_HELD_IN_SNAPSHOT with
weight "0"; the project ETF table then read "Not held in this snapshot / 0" (FR "Non détenu à cette date") for a fund that may well hold the
company below its top ten (e.g. an equal-weight 40-name gold fund whose ETF Facts list 10). A line the sponsor publishes at "0.00" read exactly
like any other weight, with nothing saying that 0.00 is a rounded positive or zero position, never 'not held'.
Independent expectations are written by hand below (bound = half a unit of the last published decimal)."""
import unittest
from unittest import mock

from v9.delta import etf, project_view as PV, rproject as RP


def card(rows, completeness="COMPLETE", structure="physical_equity", ticker="ZZF"):
    tot = sum(__import__("decimal").Decimal(r["weight"]) for r in rows)
    return {"ticker": ticker, "structure": structure, "holdings": {"as_of": "2026-10-29", "completeness": completeness, "rows": rows, "weight_total": str(tot)}}


def row(t, w, ac="Equity"):
    return {"ticker": t, "name": t, "asset_class": ac, "weight": w, "exchange": "Toronto Stock Exchange", "market_currency": "CAD"}


KEYS = {"AAA": "fict:AAA", "BBB": "fict:BBB", "TINY": "fict:TINY"}


class PartialSnapshotIsNotAZero(unittest.TestCase):
    def test_partial_snapshot_without_the_issuer_is_unknown_not_zero(self):
        c = card([row("AAA", "4.30"), row("BBB", "3.00")], completeness="PARTIAL")
        lt = etf.look_through(c, "fict:ZZZ", KEYS, set())
        self.assertEqual(lt["status"], "NOT_SHOWN_IN_PARTIAL_SNAPSHOT")          # 52b950d9: NOT_HELD_IN_SNAPSHOT
        self.assertIsNone(lt["weight"])                                           # 52b950d9: "0"
        self.assertEqual(lt["not_shown_weight"], "92.70")                         # 100 - 7.30, never rescaled

    def test_complete_file_without_the_issuer_stays_not_held(self):
        lt = etf.look_through(card([row("AAA", "60.00"), row("BBB", "40.00")]), "fict:ZZZ", KEYS, set())
        self.assertEqual((lt["status"], lt["weight"]), ("NOT_HELD_IN_SNAPSHOT", "0"))


class RoundedToZeroIsAPosition(unittest.TestCase):
    def test_published_zero_line_is_listed_and_bounded(self):
        lt = etf.look_through(card([row("AAA", "99.99"), row("TINY", "0.00")]), "fict:TINY", KEYS, set())
        self.assertEqual(lt["status"], "OBSERVED")
        self.assertEqual(lt["weight"], "0.00")
        self.assertEqual(lt["weight_state"], "LISTED_ROUNDED_TO_ZERO")             # 52b950d9: no such field
        self.assertEqual(lt["weight_upper_bound"], "0.005")                       # half of 0.01 (two published decimals)

    def test_one_decimal_bound(self):
        self.assertEqual(etf.rounding_bound("0.0"), "0.05")
        self.assertEqual(etf.rounding_bound("0"), "0.5")
        self.assertEqual(etf.rounding_bound("0.000"), "0.0005")

    def test_ordinary_weight_is_stated(self):
        lt = etf.look_through(card([row("AAA", "60.00"), row("BBB", "40.00")]), "fict:AAA", KEYS, set())
        self.assertEqual((lt["weight"], lt["weight_state"]), ("60.00", "STATED"))
        self.assertNotIn("weight_upper_bound", lt)


class ProjectTableSaysWhatIsKnown(unittest.TestCase):
    def _rows(self, c):
        cat = {"etfs": {"ZZF": c}, "companies": {"ZZZ": {"issuer_key": "fict:ZZZ"}, "TINY": {"issuer_key": "fict:TINY"}}, "issuer_keys": KEYS}
        rec = {"body": {"members": [{"kind": "ETF", "id": "ZZF"}, {"kind": "COMPANY", "id": "ZZZ"}, {"kind": "COMPANY", "id": "TINY"}]}}
        with mock.patch("v9.delta.canada_view.catalog", return_value=cat):
            return {r["ticker"]: r for r in RP.exposure_rows(None, rec)}

    def test_partial_row_is_not_shown_not_not_held(self):
        r = self._rows(card([row("AAA", "4.30")], completeness="PARTIAL"))["ZZZ"]
        self.assertEqual((r["status"], r["weight"]), ("NOT_SHOWN_IN_PARTIAL_SNAPSHOT", None))
        en = PV.lab("link", r["status"], "en"); fr = PV.lab("link", r["status"], "fr")
        self.assertNotEqual(en, r["status"]); self.assertIn("partial", en.lower()); self.assertIn("partiel", fr.lower())
        self.assertNotIn("Not held", en); self.assertNotIn("Non détenu", fr)

    def test_rounded_row_carries_its_bound_in_both_languages(self):
        r = self._rows(card([row("AAA", "99.99"), row("TINY", "0.00")]))["TINY"]
        self.assertEqual((r["status"], r["weight_state"], r["weight_upper_bound"]), ("OBSERVED", "LISTED_ROUNDED_TO_ZERO", "0.005"))
        en = PV.weight_cell(r, "en"); fr = PV.weight_cell(r, "fr")
        self.assertIn("0.005", en); self.assertIn("rounded", en)
        self.assertIn("0,005", fr); self.assertIn("arrondi", fr); self.assertIn(" %", fr)
        self.assertEqual(PV.weight_cell({"weight": "4.30", "weight_state": "STATED"}, "en"), PV.num("4.30", "en"))
        self.assertEqual(PV.weight_cell({"weight": None}, "fr"), PV.x("not_stated", "fr"))


if __name__ == "__main__":
    unittest.main()
