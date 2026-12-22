"""R03-35: readable scenario workbooks (R34-NATIVE-LAYOUT-01) with unchanged figures, and the calendar-return save repeated. FICTIONAL data."""
import io
import math
import pathlib
import tempfile
import textwrap
import unittest

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from v9.delta import desk as K, finbook as FB, paycal as PC, practice as PR, project_view2 as PV2, research as R, rproject as P, wb_return as WR, workbook_view as WV, workspace as w


def case(unit="USD millions; million shares", shares="3"):
    ys = ["2027", "2028", "2029"]
    return {"schema": w.CASE_SCHEMA, "entity": "ZZWS", "label": "FICTIONAL", "as_of": "2026-12-31", "unit": unit, "version": 1, "periods": [{"key": y, "from": y} for y in ys], "window_years": ys, "window_choices": ys,
            "shares": {"observations": [], "baseline": {"value": shares, "what": "fictional", "definition": "fictional"}}, "obligations": [], "interest": {"by_period": {y: {"reference": "0"} for y in ys}, "basis": "fictional"},
            "cash": {"reported": []}, "long_obligations": [], "limitations": [], "status": {"en": "FICTIONAL", "fr": "FICTIF"}}


def book(lang, unit="USD millions; million shares", cash="1", shares="3"):
    a = {"opening_usable_cash": "0", "operating_cash": {"2027": cash}, "capex": {"2027": "0", "2028": "0"}}
    c = case(unit, shares)
    with w.exact_full():
        return load_workbook(io.BytesIO(FB.financing_workbook(c, w.run(c, a), scenario_name="s", lang=lang)))


class Layout(unittest.TestCase):
    def test_no_text_is_clipped_and_figures_share_one_edge_en_fr(self):
        for lang in ("en", "fr"):
            wb = book(lang)
            for ws in wb.worksheets:
                for row in ws.iter_rows():
                    for c in row:
                        if not isinstance(c.value, str) or c.value.startswith("="):
                            continue
                        wd = ws.column_dimensions[get_column_letter(c.column)].width; self.assertGreaterEqual(wd, 14, (ws.title, c.coordinate)); self.assertTrue(c.alignment.wrap_text, (ws.title, c.coordinate))
                        need = len(textwrap.wrap(c.value, int(wd))) or 1; ht = ws.row_dimensions[c.row].height or 15
                        self.assertGreaterEqual(ht, min(409, 15 * need), (lang, ws.title, c.coordinate, c.value))
            cb = wb["Cash bridge"]
            for r in range(3, cb.max_row + 1):
                self.assertEqual((cb.cell(r, 2).alignment.horizontal, cb.cell(r, 3).alignment.horizontal) if isinstance(cb.cell(r, 3).value, str) else ("right", "right"), ("right", "right"))
                self.assertTrue(cb.cell(r, 4).value, r)                                        # every cash-bridge figure states its unit

    def test_values_types_and_editable_cells_are_kept(self):
        wb = book("fr"); cb = wb["Cash bridge"]; row = next(r for r in range(1, cb.max_row + 1) if str(cb.cell(r, 1).value).startswith("2027 Par action"))
        self.assertEqual((cb.cell(row, 3).value, cb.cell(row, 3).data_type, cb.cell(row, 4).value), ("1/3", "s", "USD par action"))
        self.assertTrue(str(cb.cell(row, 2).value).startswith("=IF(ISNUMBER("))
        self.assertIn("approximatif", cb["B1"].value); self.assertIn("pas une formule", cb["C1"].value)
        for ws in wb.worksheets:
            self.assertTrue(ws.protection.sheet, ws.title)
            self.assertTrue(all(ws.title == "Assumptions" and c.column == 2 for r in ws.iter_rows() for c in r if c.protection.locked is False))

    def test_a_case_in_units_is_not_labelled_in_millions(self):
        wb = book("en", "USD units; shares", "1000000", "3000000"); vals = {str(c.value) for ws in wb.worksheets for r in ws.iter_rows() for c in r if c.value is not None}
        self.assertIn("USD units", vals); self.assertFalse([v for v in vals if v in ("USD m", "USD millions", "million shares") or v.endswith("(m)")])


class CalendarReturnRetry(unittest.TestCase):
    def test_repeated_save_opens_the_same_calendar_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as t:
            d = K.Desk(PR.init(pathlib.Path(t) / "ws")["desk"]); pj = P.create(d, name="p (fictional)", question="q"); pj = P.add_member(d, pj, {"kind": "QUESTION", "id": "ZZNR-T1", "rev": 1})
            sc = PC.save(d, dict(PR.calendar_period_payment("CAD"), schema=PC.SCHEMA_EXACT), project=pj["id"]); pj = P.add_member(d, pj, {"kind": "SCHEDULE", "id": sc["id"], "rev": sc["revision"]})  # R03-43 xw: CAD like the question ZZNR-T1 (a USD calendar is now refused: R0343-XW-01)
            ex = WR.export(d, pj, "ZZNR-T1", 1, sc, {"IN_OC_2027": {"item": "receipt", "field": "amount"}}); b = (pathlib.Path(d.root) / "workbooks/exports" / ex["body"]["file"]).read_bytes()
            wb = load_workbook(io.BytesIO(b)); sh, ref = ex["body"]["baseline"]["cells"]["IN_OC_2027"].split("!"); wb[sh][ref] = 80.00000001; bio = io.BytesIO(); wb.save(bio)
            box = WV.folders(d)[0]; box.mkdir(parents=True, exist_ok=True); (box / "r.xlsx").write_bytes(bio.getvalue())
            ins = WR.inspect(d, bio.getvalue(), "r.xlsx"); pv = WR.preview_scenario(d, ins, ["IN_OC_2027"]); form = {"pid": pj["id"], "wf": "r.xlsx", "names_csv": "IN_OC_2027", "preview_id": pv["preview_id"]}
            first = PV2.post(d, "/project/workbook/save", dict(form), {}, "en", ""); n = len(R.ResearchStore(d.root).records())
            again = PV2.post(d, "/project/workbook/save", dict(form), {}, "en", "")
            self.assertEqual(first, again); self.assertEqual(len(R.ResearchStore(d.root).records()), n)


if __name__ == "__main__":
    unittest.main()
