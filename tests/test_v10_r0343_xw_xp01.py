"""R03-43 xw: R0343-XP-01 (found by worker xp). A calendar workbook exported, saved in LibreOffice without any edit and returned was
refused CELL_MISSING: LibreOffice drops the empty text cells the export wrote on the "Dated answer" sheet (E15, F15; EN and FR), so the
return could never be previewed or saved. Now an absent cell counts as blank only where the export wrote an empty text cell; a cell
exported with a value and now missing is still CELL_MISSING. Fictional practice data; the two .xlsx specimens in tests/data are the
synthetic ZZNR export and its LibreOffice save (no edit) from the xp evidence (XP01_*). Fails on 95dc2df9; passes after the repair.
Empty-cell scan of every exported kind (worker xw evidence): only the calendar export's explanation sheet has empty text cells among the
workbooks compared cell by cell (calendar, funding template 1/2); the values/receipts/scenario workbooks are view-only."""
import io
import pathlib
import shutil
import subprocess
import tempfile
import unittest

from openpyxl import load_workbook

from test_v10_r0343_xw_workbook import Base, _edit, _tree
from v9.delta import wb_return as WR, wbfund as WB, wbproj as WP

DATA = pathlib.Path(__file__).resolve().parent / "data"


def _drop(sheet, ref):
    def fn(wb):
        ws = wb[sheet]; c = ws[ref]; del ws._cells[(c.row, c.column)]
    return fn


class Specimen(unittest.TestCase):
    def test_xp01_the_libreoffice_save_of_the_export_has_no_difference(self):
        a = WB.projection((DATA / "r0343_xp01_calendar_export_x0.xlsx").read_bytes()); b = WB.projection((DATA / "r0343_xp01_libreoffice_noedit.xlsx").read_bytes())
        self.assertEqual([k for k, c in a["cells"].items() if c["type"] == "TEXT" and c["value"] == ""], ["Dated answer!E15", "Dated answer!F15"])
        self.assertNotIn("Dated answer!E15", b["cells"])                            # LibreOffice dropped them
        self.assertEqual(WP.compare(a, b, set()), [])                              # 95dc2df9: two WB_CELL_MISSING

    def test_a_valued_cell_missing_from_the_libreoffice_save_is_still_refused(self):
        a = WB.projection((DATA / "r0343_xp01_calendar_export_x0.xlsx").read_bytes()); b = WB.projection((DATA / "r0343_xp01_libreoffice_noedit.xlsx").read_bytes())
        k = "Dated answer!B3"; self.assertNotEqual(a["cells"][k].get("value"), ""); del b["cells"][k]
        self.assertEqual(WP.compare(a, b, set()), [("WB_CELL_MISSING", f"{k}: a protected cell is missing")])


class Return(Base):
    def setUp(self):
        super().setUp(); self.sc = self.calendar("CAD")

    def blanks(self, data):
        return sorted(k for k, c in WB.projection(data)["cells"].items() if c["type"] == "TEXT" and c["value"] == "")

    def test_xp01_a_deleted_blank_cell_is_not_a_refusal_en_fr(self):
        for lang, v in (("en", 70), ("fr", 71)):                                     # the export id does not depend on the language: another value per language
            with self.subTest(lang=lang):
                ex, x0, (sh, ref) = self.export(self.sc, lang); blanks = self.blanks(x0); self.assertTrue(blanks)
                def fn(wb):
                    for k in blanks:
                        _drop(*k.split("!"))(wb)
                    wb[sh][ref] = v
                ins = WR.inspect(self.d, _edit(x0, fn), "r.xlsx")
                self.assertEqual((ins["state"], ins["blocking_codes"]), ("MAPPED", []))           # 95dc2df9: ['CELL_MISSING']
                p = WR.preview_scenario(self.d, ins, ["IN_OC_2027"]); s = WR.save_scenario(self.d, ins, ["IN_OC_2027"], p["preview_id"])
                self.assertEqual(s["state"], "SAVED"); self.assertEqual(next(i for i in s["schedule"]["body"]["items"] if i["id"] == "receipt")["amount"], str(v))

    def test_a_deleted_valued_cell_is_still_refused_and_nothing_is_written(self):
        ex, x0, (sh, ref) = self.export(self.sc)
        for k in ("Dated answer!B3", "Dated answer!A15", "Result!A1"):
            with self.subTest(cell=k):
                ins = WR.inspect(self.d, _edit(x0, _drop(*k.split("!"))), "r.xlsx"); t0 = _tree(self.d.root)
                self.assertIn("CELL_MISSING", ins["blocking_codes"])
                with self.assertRaises(Exception):
                    WR.preview_scenario(self.d, ins, ["IN_OC_2027"])
                self.assertEqual(_tree(self.d.root), t0)

    @unittest.skipUnless(shutil.which("soffice"), "LibreOffice not installed")
    def test_xp01_libreoffice_no_edit_return_previews_and_writes_nothing(self):
        for lang in ("en", "fr"):
            with self.subTest(lang=lang), tempfile.TemporaryDirectory() as t:
                ex, x0, _ = self.export(self.sc, lang); t = pathlib.Path(t); (t / "in").mkdir(); (t / "in" / "r.xlsx").write_bytes(x0)
                subprocess.run(["soffice", "--headless", f"-env:UserInstallation=file://{t}/lo", "--convert-to", "xlsx", "--outdir", str(t), str(t / "in" / "r.xlsx")], capture_output=True, timeout=240)
                t0 = _tree(self.d.root); ins = WR.inspect(self.d, (t / "r.xlsx").read_bytes(), "r.xlsx")
                self.assertEqual((ins["state"], ins["blocking_codes"]), ("MAPPED", []))
                self.assertEqual(_tree(self.d.root), t0)


if __name__ == "__main__":
    unittest.main()
