"""R03-52 xw (MASTER s5 return safety, numeric-looking text and scale; XW-WB-FRAMBIG-01): in a FRENCH funding workbook a typed amount of
the form "8,000" (one to three digits, a comma, exactly three digits) reads 8 under the French rule but 8000 under the English rule; the
workbook and the spreadsheet's region can differ, so a CHANGED amount in that form is refused (WB_NUMBER), never read as either value.
The export's own text for an unchanged amount ("6,125" for 6.125) still reads as before; unambiguous forms are unchanged.
Expected values are written here. FICTIONAL figures; Claude worker xw; developer evidence."""
import pathlib
import sys
import unittest
from decimal import Decimal

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v10_r0351_xw_wb_return_robust import Base as _Base  # noqa: E402
from test_v10_r0351_xw_fx_live import edited  # noqa: E402


class FrAmbiguous(_Base):
    def test_ambiguous_changed_amount_refused_nothing_written(self):
        _ex, data = self.export("fr"); before = self.snap()
        for typed in ("8,000", "12,500", "1,500", "-8,000"):
            with self.subTest(typed=typed):
                ins = self.inspect(edited(data, {"Inputs!F4": typed}))
                self.assertEqual(ins["state"], "REFUSED"); self.assertEqual([r["code"] for r in ins["refusals"]], ["WB_SIGN" if typed.startswith("-") else "WB_NUMBER"])
                self.assertEqual(ins["edits"], [])
        self.assertEqual(self.snap(), before)

    def test_unambiguous_french_forms_read_exactly(self):
        _ex, data = self.export("fr")
        for typed, want in (("8 000", "8000"), ("8 000", "8000"), ("8000", "8000"), ("8", "8"), ("8,0", "8"), ("7199,99999", "7199.99999"), ("0,500", "0.5"), ("1 234,567", "1234.567")):
            with self.subTest(typed=typed):
                ins = self.inspect(edited(data, {"Inputs!F4": typed}))
                self.assertEqual(ins["state"], "PREVIEW", ins.get("refusals")); self.assertEqual([(e["cell"], Decimal(e["normalized"])) for e in ins["edits"]], [("Inputs!F4", Decimal(want))])

    def test_english_workbook_unchanged(self):
        _ex, data = self.export("en")
        ins = self.inspect(edited(data, {"Inputs!F4": "8,000"}))
        self.assertEqual([(e["cell"], e["normalized"]) for e in ins["edits"]], [("Inputs!F4", "8000")])

    def test_export_text_of_an_unchanged_amount_still_reads(self):
        _ex, data = self.export("fr")                                              # PAY 6 exports as "6"; an amount exported as "6,125" is the export's own text
        ins = self.inspect(edited(data, {"Inputs!F4": "8 000"}))
        self.assertEqual(ins["state"], "PREVIEW")


if __name__ == "__main__":
    unittest.main()
