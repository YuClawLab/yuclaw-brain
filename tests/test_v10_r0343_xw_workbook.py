"""R03-43 xw: calendar-workbook export correctness (order §13; rows A10.01-A10.05). Fictional practice data only.

R0343-XW-01  a calendar workbook exported from a CAD-millions question could be mapped to a USD calendar item; the returned workbook
             number was then written into the USD calendar as is (read in another currency). Now refused at export and, for an
             export recorded before the repair, at the return preview (WB_UNIT_MISMATCH); nothing is written.
R0343-XW-02  the same edit returned in a second Save As (same values, different bytes) wrote a second, duplicate calendar. Now the
             saved calendar is opened (ALREADY_SAVED) and nothing is written.
R0343-XW-03  the workbook's Result!B2 is an annual formula over yearly totals (HOLDS) while the YUCLAW answer for the calendar is
             dated (FAILS on 2027-02-10); nothing in the workbook said which period and test each covers. Now a text sheet states
             both, the single unmet payment and whether they agree (formulas unchanged).
Each test fails on 4cfc2a72 (behaviour, not import: see the evidence folder xw/logs) and passes after the repair.
Expected values: evidence_r0343_*/xw/EXPECTED_R03_43_XW.json (written before the implementation, without the product).
"""
import copy
import hashlib
import io
import pathlib
import tempfile
import unittest
from unittest import mock

from openpyxl import load_workbook

from v9.delta import desk as K, paycal as PC, practice as PR, research as R, rproject as P, wb_return as WR
from v9.delta.contracts import DeltaRefusal

MAP = {"IN_OC_2027": {"item": "receipt", "field": "amount"}}


def _edit(data, fn):
    wb = load_workbook(io.BytesIO(data)); fn(wb); b = io.BytesIO(); wb.save(b); return b.getvalue()


def _tree(root):
    root = pathlib.Path(root)
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.rglob("*")) if p.is_file()}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.d = d = K.Desk(PR.init(pathlib.Path(self.tmp.name) / "ws")["desk"]); self.st = R.ResearchStore(d.root)
        pj = P.create(d, name="xw (fictional)", question="q"); self.pj = P.add_member(d, pj, {"kind": "QUESTION", "id": "ZZNR-T1", "rev": 1})

    def tearDown(self):
        self.tmp.cleanup()

    def calendar(self, ccy="CAD", receipt_date=None, name="calendar"):
        c = dict(PR.calendar_period_payment(ccy), schema=PC.SCHEMA_EXACT)
        if receipt_date:
            c = copy.deepcopy(c); c["items"][1]["date"] = receipt_date
        sc = PC.save(self.d, c, project=self.pj["id"], name=name); self.pj = P.add_member(self.d, self.pj, {"kind": "SCHEDULE", "id": sc["id"], "rev": sc["revision"]}); return sc

    def export(self, sc, lang="en"):
        ex = WR.export(self.d, self.pj, "ZZNR-T1", 1, sc, MAP, lang=lang)
        return ex, (pathlib.Path(self.d.root) / "workbooks/exports" / ex["body"]["file"]).read_bytes(), ex["body"]["baseline"]["cells"]["IN_OC_2027"].split("!")


class UnitMismatch(Base):
    def test_xw01_export_to_a_calendar_in_another_currency_is_refused(self):
        sc = self.calendar("USD"); t0 = _tree(self.d.root)
        with self.assertRaises(DeltaRefusal) as e:                           # 4cfc2a72: exported; the CAD number became a USD receipt
            WR.export(self.d, self.pj, "ZZNR-T1", 1, sc, MAP)
        self.assertEqual(e.exception.code, "WB_UNIT_MISMATCH"); self.assertIn("CAD millions", str(e.exception)); self.assertIn("USD", str(e.exception))
        self.assertEqual(_tree(self.d.root), t0)

    def test_xw01_an_export_recorded_before_the_repair_is_refused_at_return(self):
        sc = self.calendar("USD")
        with mock.patch.object(WR, "unit_mismatch", return_value=[]):           # the export as builds before R03-43 recorded it
            ex, x0, (sh, ref) = self.export(sc)
        ins = WR.inspect(self.d, _edit(x0, lambda wb: wb[sh].__setitem__(ref, 70)), "r.xlsx"); t0 = _tree(self.d.root)
        with self.assertRaises(DeltaRefusal) as e:                           # 4cfc2a72: previewed and saved 70 as a USD receipt
            WR.preview_scenario(self.d, ins, ["IN_OC_2027"])
        self.assertEqual(e.exception.code, "WB_UNIT_MISMATCH"); self.assertEqual(_tree(self.d.root), t0)

    def test_same_currency_and_unit_still_exports_and_saves_once(self):
        sc = self.calendar("CAD"); ex, x0, (sh, ref) = self.export(sc)
        ins = WR.inspect(self.d, _edit(x0, lambda wb: wb[sh].__setitem__(ref, 70)), "r.xlsx"); p = WR.preview_scenario(self.d, ins, ["IN_OC_2027"])
        s = WR.save_scenario(self.d, ins, ["IN_OC_2027"], p["preview_id"]); self.assertEqual(s["state"], "SAVED")
        self.assertEqual(next(i for i in s["schedule"]["body"]["items"] if i["id"] == "receipt")["amount"], "70")

    def test_unit_reading(self):
        cal = {"currency": "CAD", "unit": "CAD millions", "items": [{"id": "r"}]}
        self.assertEqual(WR.unit_mismatch("CAD", "CAD millions; million shares", cal, {"X": {"item": "r"}}), [])
        self.assertTrue(WR.unit_mismatch("CAD", "CAD thousands", cal, {"X": {"item": "r"}}))           # scale differs
        self.assertTrue(WR.unit_mismatch("CAD", "CAD", dict(cal, unit="millions"), {"X": {"item": "r"}}))   # unreadable: a difference, never a guess
        self.assertTrue(WR.unit_mismatch("CAD", "CAD millions", dict(cal, items=[{"id": "r", "currency": "USD"}]), {"X": {"item": "r"}}))


class DuplicateReturn(Base):
    def test_xw02_a_second_save_as_of_the_same_edit_writes_no_second_calendar(self):
        sc = self.calendar(); ex, x0, (sh, ref) = self.export(sc); a = _edit(x0, lambda wb: wb[sh].__setitem__(ref, 70))
        def resave(wb):
            wb.properties.lastModifiedBy = "second Save As"
        a2 = _edit(a, resave); self.assertNotEqual(a, a2)
        i1 = WR.inspect(self.d, a, "a.xlsx"); s1 = WR.save_scenario(self.d, i1, ["IN_OC_2027"], WR.preview_scenario(self.d, i1, ["IN_OC_2027"])["preview_id"])
        n = len(self.st.records("SCHEDULE")); t0 = _tree(self.d.root)
        i2 = WR.inspect(self.d, a2, "a2.xlsx"); p2 = WR.preview_scenario(self.d, i2, ["IN_OC_2027"]); self.assertEqual(p2["same_edit_saved"]["id"], s1["schedule"]["id"])
        s2 = WR.save_scenario(self.d, i2, ["IN_OC_2027"], p2["preview_id"])      # 4cfc2a72: a second calendar SD-n with the same content
        self.assertEqual(s2["state"], "ALREADY_SAVED"); self.assertEqual(s2["schedule"]["id"], s1["schedule"]["id"])
        self.assertEqual(len(self.st.records("SCHEDULE")), n); self.assertEqual(_tree(self.d.root), t0)

    def test_no_edit_return_and_stale_return_write_nothing(self):
        sc = self.calendar(); ex, x0, (sh, ref) = self.export(sc); t0 = _tree(self.d.root)
        ins = WR.inspect(self.d, x0, "n.xlsx"); self.assertEqual((ins["state"], ins["changes"], ins["blocking"]), ("MAPPED", [], False)); self.assertEqual(_tree(self.d.root), t0)
        with self.assertRaises(DeltaRefusal):                                # no-edit: nothing to preview, so no confirmation
            WR.preview_scenario(self.d, ins, ["IN_OC_2027"])
        ib = WR.inspect(self.d, _edit(x0, lambda wb: wb[sh].__setitem__(ref, 75)), "b.xlsx"); pb = WR.preview_scenario(self.d, ib, ["IN_OC_2027"])
        cal2 = copy.deepcopy({k: v for k, v in sc["body"].items() if k not in ("project", "derived_from")}); cal2["items"][0]["amount"] = "60"
        PC.save(self.d, cal2, parent=sc, project=self.pj["id"]); n = len(self.st.records("SCHEDULE")); t1 = _tree(self.d.root)
        self.assertTrue(WR.preview_scenario(self.d, ib, ["IN_OC_2027"])["stale"])
        with self.assertRaises(DeltaRefusal) as e:
            WR.save_scenario(self.d, ib, ["IN_OC_2027"], pb["preview_id"])
        self.assertEqual(e.exception.code, "WB_RETURN_STALE"); self.assertEqual(len(self.st.records("SCHEDULE")), n); self.assertEqual(_tree(self.d.root), t1)


class AnnualVersusDated(Base):
    def sheet(self, sc, lang):
        ex, x0, _ = self.export(sc, lang); wb = load_workbook(io.BytesIO(x0)); name = WR.EXPLAIN_SHEET[lang]
        self.assertIn(name, wb.sheetnames)                                    # 4cfc2a72: no such sheet (Inputs, Model, Result, _template only)
        ws = wb[name]; cells = {(c.row, c.column): c for row in ws.iter_rows() for c in row if c.value is not None}
        self.assertFalse(any(c.data_type == "f" for c in cells.values()))     # text only: no formula added
        self.assertEqual(wb["Result"]["B2"].value, '=IF(MIN_MARGIN>=0,"HOLDS","FAILS")')   # the template's formula contract is unchanged
        return x0, {r: " | ".join(str(c.value) for (rr, _c), c in sorted(cells.items()) if rr == r) for r in sorted({k[0] for k in cells})}

    def test_xw03_the_workbook_says_which_period_and_test_each_result_covers(self):
        sc = self.calendar(); x0, rows = self.sheet(sc, "en"); txt = "\n".join(rows.values())
        self.assertIn("periods 2027", txt); self.assertIn("It does not look at payment dates", txt)
        self.assertIn("Annual check recorded at export | HOLDS: minimum margin 30", txt)
        self.assertIn("Dated answer (YUCLAW, recorded at export) | FAILS", txt)
        self.assertIn("First unmet payment | Note payment (payment) due 2027-02-10: amount 100, paid 50, unpaid 50", txt)
        self.assertIn("Unmet payments | 1", txt)
        self.assertIn("No: the annual check reads HOLDS and the dated answer reads FAILS. The dated answer is the YUCLAW decision", txt)
        self.assertIn("2027-02-20 | Customer receipt | receipt | 80 | 80", txt)
        ins = WR.inspect(self.d, x0, "n.xlsx"); self.assertEqual((ins["blocking"], ins["unsupported_additions"]), (False, []))   # the sheet does not disturb a return
        bad = _edit(x0, lambda wb: wb[WR.EXPLAIN_SHEET["en"]].__setitem__("B5", "HOLDS"))
        self.assertIn("PROTECTED_CHANGED", WR.inspect(self.d, bad, "b.xlsx")["blocking_codes"])            # and it cannot be edited into a different answer

    def test_xw03_french(self):
        sc = self.calendar(); _x, rows = self.sheet(sc, "fr"); txt = "\n".join(rows.values())
        self.assertIn("Contrôle annuel enregistré à l’exportation | TIENT : marge minimale 30", txt)
        self.assertIn("Réponse datée (YUCLAW, enregistrée à l’exportation) | ÉCHOUE", txt)
        self.assertIn("exigible le 2027-02-10 : montant 100, payé 50, non payé 50", txt)
        self.assertNotIn(" :", txt.replace(" :", ""))

    def test_agreement_control(self):
        sc = self.calendar(receipt_date="2027-02-05", name="receipt first"); _x, rows = self.sheet(sc, "en"); txt = "\n".join(rows.values())
        self.assertIn("Dated answer (YUCLAW, recorded at export) | HOLDS", txt); self.assertIn("First unmet payment | none", txt)
        self.assertIn("Yes: both read HOLDS.", txt); self.assertIn("Unmet payments | 0", txt)

    def test_annual_arithmetic_matches_the_template_formulas(self):
        from v9.delta import thesis_view as TV, xlupdate as X
        r = TV.store_for(self.d).get("ZZNR-T1", 1); a = WR.annual_check(r["spec"], X.flows(r["spec"], TV.store_for(self.d).case(r["spec"]["case"]["digest"])))
        self.assertEqual((str(a["minimum_margin"]), a["status"]), ("30", "HOLDS"))


if __name__ == "__main__":
    unittest.main()
