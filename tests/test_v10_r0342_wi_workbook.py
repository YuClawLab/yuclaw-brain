"""R03-42 wi: workbook round-trip repairs found on fictional scratch data (order §09 Spark part, rows A10.01-A10.05, X-EXPORT-01).

R0342-WI-01  a returned workbook with a template sheet deleted crashed (KeyError -> HTTP 500 / an untyped exception) instead of a typed refusal
R0342-WI-02  a mapped template-1 copy whose Model formula TEXT was changed (still a formula) was offered for confirmation and a copy was written
R0342-WI-03  a calendar return exported from a calendar revision that has since been revised was previewed and saved against the old revision
R0342-WI-04  the values workbook displayed 109.99999999 as 110 (General format, 11 characters)
R0342-WI-05  the French values workbook kept English labels and status words
R0342-WI-06  the values workbook had no column widths and no print fit (labels clipped, 18-page PDF)
R0342-WI-07  the values workbook's Case row said "(as of None)"
Every test fails on 3dee21eb and passes after the repair. Fictional data only.
"""
import copy
import io
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from openpyxl import load_workbook  # noqa: E402

from xl_case_helper import case_and_spec  # noqa: E402  (pytest-free helper)
from v9.delta import desk as K, paycal as PC, practice as PR, research as R, rproject as P, thesis as T, thesis_export as XP, wb_return as WR, xlupdate as X  # noqa: E402
from v9.delta.contracts import DeltaRefusal  # noqa: E402


def _edit(data, fn):
    wb = load_workbook(io.BytesIO(data)); fn(wb); b = io.BytesIO(); wb.save(b); return b.getvalue()


def _tree(root):
    root = pathlib.Path(root)
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


class MappedTemplateCopy(unittest.TestCase):
    def setUp(self):
        self.c, self.s = case_and_spec(); f = X.flows(self.s, self.c)
        self.data = X.make_template(self.s, self.c, f["values"], f["periods"], title="FICTIONAL")

    def test_wi01_a_deleted_sheet_is_a_typed_refusal(self):
        for sheet in ("Result", "Model"):
            bad = _edit(self.data, lambda wb: wb.remove(wb[sheet]))
            with self.assertRaises(DeltaRefusal) as e:                       # 3dee21eb: KeyError ("Worksheet Result does not exist.")
                X.validate(bad, self.s, self.c)
            self.assertEqual(e.exception.code, "TEMPLATE_INVALID"); self.assertIn("SHEET_MISSING", str(e.exception))

    def test_wi02_a_changed_formula_text_is_refused(self):
        bad = _edit(self.data, lambda wb: wb["Model"].__setitem__("B1", "=OPENING"))
        with self.assertRaises(DeltaRefusal) as e:                           # 3dee21eb: accepted (only "is it still a formula" was checked)
            X.validate(bad, self.s, self.c)
        self.assertEqual(e.exception.code, "TEMPLATE_INVALID"); self.assertIn("FORMULA_CHANGED: CLOSE_P1", str(e.exception))
        bad2 = _edit(self.data, lambda wb: wb["Result"].__setitem__("B2", '=IF(MIN_MARGIN>=-1,"HOLDS","FAILS")'))
        with self.assertRaises(DeltaRefusal):
            X.validate(bad2, self.s, self.c)

    def test_unchanged_formulas_still_validate(self):
        v = X.validate(self.data, self.s, self.c); self.assertEqual(set(v["formulas"]), set(X.expected_formulas(["P1", "P2", "P3"], ">=")))
        spaced = _edit(self.data, lambda wb: wb["Result"].__setitem__("B1", "= MIN(MARGIN_P1, MARGIN_P2, MARGIN_P3)"))
        X.validate(spaced, self.s, self.c)                                   # whitespace only: the same formula


class CalendarReturn(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); init = PR.init(pathlib.Path(self.tmp.name) / "ws"); self.d = d = K.Desk(init["desk"])
        pj = P.create(d, name="wi calendar return (fictional)", question="q"); pj = P.add_member(d, pj, {"kind": "QUESTION", "id": "ZZNR-T1", "rev": 1})
        self.sc = PC.save(d, dict(PR.calendar_period_payment("CAD"), schema=PC.SCHEMA_EXACT), project=pj["id"], name="calendar"); self.pj = P.add_member(d, pj, {"kind": "SCHEDULE", "id": self.sc["id"], "rev": self.sc["revision"]})  # R03-43 xw: CAD like ZZNR-T1 (R0343-XW-01)
        ex = WR.export(d, self.pj, "ZZNR-T1", 1, self.sc, {"IN_OC_2027": {"item": "receipt", "field": "amount"}}, lang="en")
        self.x0 = (pathlib.Path(d.root) / "workbooks/exports" / ex["body"]["file"]).read_bytes(); self.sh, self.ref = ex["body"]["baseline"]["cells"]["IN_OC_2027"].split("!")

    def tearDown(self):
        self.tmp.cleanup()

    def test_wi01_a_deleted_sheet_is_blocking_not_a_crash(self):
        bad = _edit(self.x0, lambda wb: (wb[self.sh].__setitem__(self.ref, 70), wb.remove(wb["Result"])))
        t0 = _tree(self.d.root)
        ins = WR.inspect(self.d, bad, "missing_result.xlsx")                 # 3dee21eb: KeyError in wb_return._diff
        self.assertTrue(ins["blocking"]); self.assertIn("NAME_MISSING", ins["blocking_codes"])
        with self.assertRaises(DeltaRefusal):
            WR.preview_scenario(self.d, ins, ["IN_OC_2027"])
        self.assertEqual(t0, _tree(self.d.root))

    def test_wi03_a_return_from_a_superseded_calendar_revision_is_not_saved(self):
        edit = _edit(self.x0, lambda wb: wb[self.sh].__setitem__(self.ref, 70))
        cal2 = copy.deepcopy({k: v for k, v in self.sc["body"].items() if k not in ("project", "derived_from")}); cal2["items"][0]["amount"] = "60"
        sc2 = PC.save(self.d, cal2, parent=self.sc, project=self.pj["id"], name="calendar revised")
        ins = WR.inspect(self.d, edit, "edit.xlsx"); p = WR.preview_scenario(self.d, ins, ["IN_OC_2027"])
        self.assertEqual(p.get("stale"), {"export_based_on": f'{self.sc["id"]}@1', "current": f'{sc2["id"]}@2'})   # 3dee21eb: no such statement
        n0 = len(R.ResearchStore(self.d.root).records()); t0 = _tree(self.d.root)
        with self.assertRaises(DeltaRefusal) as e:                           # 3dee21eb: saved an alternative carrying the outdated payment 100
            WR.save_scenario(self.d, ins, ["IN_OC_2027"], p["preview_id"])
        self.assertEqual(e.exception.code, "WB_RETURN_STALE"); self.assertIn("nothing was saved", str(e.exception))
        self.assertEqual(n0, len(R.ResearchStore(self.d.root).records())); self.assertEqual(t0, _tree(self.d.root))
        self.assertTrue(K.next_action("WB_RETURN_STALE", "fr")); self.assertTrue(K.next_action("WB_RETURN_STALE", "en"))
        fr = K.refusal_plain(e.exception, "fr"); self.assertIn("révisé", fr); self.assertNotIn("/tmp", fr)

    def test_a_current_return_still_saves_once(self):
        edit = _edit(self.x0, lambda wb: wb[self.sh].__setitem__(self.ref, 70))
        ins = WR.inspect(self.d, edit, "edit.xlsx"); p = WR.preview_scenario(self.d, ins, ["IN_OC_2027"]); self.assertIsNone(p.get("stale"))
        a = WR.save_scenario(self.d, ins, ["IN_OC_2027"], p["preview_id"]); b = WR.save_scenario(self.d, ins, ["IN_OC_2027"], p["preview_id"])
        self.assertEqual((a["schedule"]["id"], a["schedule"]["revision"]), (b["schedule"]["id"], b["schedule"]["revision"]))


def _values_spec():
    """The bundle's TH_VALUES fixture (R03-41 build_bundle_r0341.py): project release 109.99999999, tested points 109.99999998 and 110."""
    c = dict(PR._case("ZZRX", opening="0", obligation="150", ccy="USD", ev={"ob": [], "cash": None})); c["entity"] = "ZZRX"
    c["accounts"] = c["accounts"] + [{"key": "project", "kind": "project", "label": {"en": "Project cash (fictional)", "fr": "Trésorerie de projet (fictive)"}, "uses": {"en": "eligible capex", "fr": "investissements admissibles"}, "opening": {"value": "200", "date": "2026-12-31"}}]
    s = PR._spec("ZZRX", c, ccy="USD", opening="120", inflow="100"); s["base"].update(capex={"2027": "180"}, eligible_project_capex={"2027": "180"}, project_release={"2027": "109.99999999"})
    s["origins"] += [{"path": p, "origin": "ASSUMPTION", "note": PR.LABEL} for p in ("eligible_project_capex", "project_release")]
    s["domain"] = {"axes": [{"name": "release", "label": {"en": "Project release", "fr": "Déblocage du projet"}, "op": "set", "paths": ["project_release.2027"], "values": ["109.99999998", "110"], "unit": "USD millions", "origin": "ASSUMPTION", "bounds": ["0", "180"], "rule": "fictional"}], "max_evaluations": 10}
    s["schema"] = T.SPEC_SCHEMA_FULL; s.pop("spec_digest", None); s["spec_digest"] = T.spec_digest(s); T.validate(s, c)
    return s, c


class ValuesWorkbook(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s, cls.c = _values_spec(); cls.books = {}
        for lang in ("en", "fr"):
            r = T.run_thesis(cls.s, cls.c, lang=lang)
            try:
                b = XP.thesis_workbook(cls.s, r, lang, case=cls.c)
            except TypeError:                                                # 3dee21eb has no case= argument: its workbook is what the export route served
                b = XP.thesis_workbook(cls.s, r, lang)
            cls.books[lang] = load_workbook(io.BytesIO(XP.fr_workbook(b) if lang == "fr" else b))

    def _cells(self, wb, value):
        return [c for ws in wb.worksheets for row in ws.iter_rows() for c in row if c.value is not None and str(c.value) == value]

    def test_wi04_every_recorded_decimal_is_displayed(self):
        for lang, wb in self.books.items():
            for v, fmt in (("109.99999999", "0.00000000"), ("109.99999998", "0.00000000")):
                cs = self._cells(wb, v); self.assertTrue(cs, (lang, v))
                self.assertTrue(all(c.number_format == fmt for c in cs), (lang, v, [c.number_format for c in cs]))   # 3dee21eb: General -> "110"
                self.assertTrue(all(c.data_type == "n" for c in cs))                                                  # still a number, value unchanged

    def test_wi05_french_labels(self):
        cond = {r[0]: r[1] for r in self.books["fr"]["Condition"].iter_rows(values_only=True)}
        for en in ("Field", "Entity", "Currency / unit", "Period", "Formula", "Financing policy", "Case", "Base result", "Binding period / margin", "Status", "Limit"):
            self.assertNotIn(en, cond)                                                                                 # 3dee21eb: all 11 in English
        self.assertIn("Entité", cond); self.assertTrue(str(cond["Résultat de base"]).startswith(("ÉCHOUE", "TIENT")))
        self.assertIn("Field", {r[0] for r in self.books["en"]["Condition"].iter_rows(values_only=True)})            # English unchanged

    def test_wi06_readable_and_printable(self):
        for wb in self.books.values():
            for ws in wb.worksheets:
                self.assertTrue(ws.column_dimensions["A"].width and ws.column_dimensions["A"].width >= 10, ws.title)     # 3dee21eb: no widths (default 8.43)
                self.assertEqual((ws.page_setup.orientation, ws.page_setup.fitToWidth, bool(ws.sheet_properties.pageSetUpPr.fitToPage)), ("landscape", 1, True), ws.title)
            lab = [c for c in wb["Condition"]["A"] if c.value]
            self.assertTrue(all(len(str(c.value)) + 2 <= wb["Condition"].column_dimensions["A"].width or c.alignment.wrap_text for c in lab))

    def test_wi07_case_row_states_the_as_of_date(self):
        for lang, key in (("en", "Case"), ("fr", "Cas")):
            cond = {r[0]: r[1] for r in self.books[lang]["Condition"].iter_rows(values_only=True)}
            self.assertNotIn("None", cond[key]); self.assertIn(str(self.c["as_of"]), cond[key])                       # 3dee21eb: "(as of None)"


if __name__ == "__main__":
    unittest.main()
