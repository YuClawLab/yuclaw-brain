"""R03-51 xw Priority 2 (MASTER s09 returned-copy robustness; FN-100..102; A10.01-A10.05; WB-UNCALC-COPY-01 on the funding return screen).

Fixes (fail on ae3b93ab):
  RECOVERY  13 refusal codes a returned funding workbook can produce (a changed rate/currency, protected cell, formula, format, layout,
            names, date system, added/missing cell, re-export required, stale, export already consumed) showed no next action in
            either language: the return screen said what was wrong but not how to recover. Each now ends with an EN/FR next action.
  UNCALC    the return screen showed an absent workbook result as "None — ignored, untrusted (differs ... or absent)". It now says
            "Totals NOT recalculated in this file" / "Totaux NON recalculés dans ce fichier" for an absent cached result, and that a
            differing cached result is ignored; YUCLAW's own recomputation stays the only answer shown.
Regression locks (already correct on ae3b93ab; kept): the same valid copy twice -> one draft; inspection writes nothing until an explicit
save with its preview id; leaving without saving (cancel) changes nothing and the export stays OPEN; missing sheet, formula change, damaged
file, invalid type, changed identifier, duplicated row, wrong-locale number, empty and negative amounts are refused with nothing written;
a plan revised after export reads STALE; non-editable amounts are exported as numbers.
FICTIONAL figures; worker check (Claude), developer evidence; not independent, not Excel."""
import html
import io
import pathlib
import re
import tempfile
import unittest

from openpyxl import load_workbook

from v9.delta import desk as K, fplan as FP, practice as PR, research as R, rproject as P, wbfund as WB, wbfund_view as WBV, workbook_view as WV
from v9.delta.contracts import DeltaRefusal

import pathlib as _pl  # noqa: E402
import sys as _sys  # noqa: E402
_sys.path.insert(0, str(_pl.Path(__file__).resolve().parent))
from test_v10_r0351_xw_fx_live import edited, plan  # noqa: E402

NEW_CODES = ("WB_FX_OR_CURRENCY_CHANGED", "WB_PROTECTED_CHANGED", "WB_CELL_ADDED", "WB_CELL_MISSING", "WB_FORMULA_CHANGED", "WB_FORMAT_CHANGED", "WB_LAYOUT_CHANGED",
             "WB_NAMES", "WB_NAME_SHADOW", "WB_DATE_SYSTEM", "WB_REEXPORT_REQUIRED", "WB_STALE", "EXPORT_ALREADY_CONSUMED")


def mod(data, fn):
    wb = load_workbook(io.BytesIO(data)); fn(wb); bio = io.BytesIO(); wb.save(bio); return bio.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        o = PR.init(pathlib.Path(self.tmp.name) / "p"); self.d = K.Desk(o["desk"]); self.st = R.ResearchStore(self.d.root)
        self.proj = P.create(self.d, name="xw return (fictional)", question="q")
        p = plan(); self.rec = FP.save(self.d, p, FP.preview(p)["token"], project=self.proj["id"])
        self.inbox = WV.folders(self.d)[0]; self.inbox.mkdir(parents=True, exist_ok=True)

    def export(self, lang="en"):
        ex = WB.export(self.d, self.rec, project=self.proj["id"], editable=["ops", "PAY"], lang=lang)
        return ex, (WB._folder(self.d) / ex["body"]["file"]).read_bytes()

    def inspect(self, data):
        return WB.inspect(self.d, data, "r.xlsx", project=self.proj["id"])

    def snap(self):
        root = pathlib.Path(self.d.root); return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file() and "inbox" not in p.parts}

    def page(self, data, lang, name="r.xlsx"):
        (self.inbox / name).write_bytes(data)
        out = WBV.v_wbfund(self.d, lang, {"pid": [self.proj["id"]], "wf": [name]}, "tok")
        out = out.decode() if isinstance(out, bytes) else out
        return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", out)))


class Recovery(Base):
    def test_every_return_code_has_a_next_action(self):
        for code in NEW_CODES:
            for lang in ("en", "fr"):
                self.assertTrue(K.next_action(code, lang), (code, lang))
                a = K.next_action(code, lang)
                if lang == "fr":
                    self.assertNotRegex(a, r" [:;?!]", (code, a)); self.assertNotIn("'", a)

    def test_refused_return_screen_says_how_to_recover(self):
        _ex, data = self.export()
        for lang, want in (("en", "fresh copy"), ("fr", "nouvelle copie")):
            txt = self.page(edited(data, {"FX!A6": "1.5"}), lang)
            self.assertIn(want, txt, lang)
            txt = self.page(edited(data, {"Inputs!A4": "ops2"}), lang, name="b.xlsx")
            self.assertIn(want, txt, lang)


class Uncalculated(Base):
    def test_absent_and_differing_cached_results(self):
        _ex, data = self.export()
        for lang, nr, ign in (("en", "Totals NOT recalculated in this file", "ignored"), ("fr", "Totaux NON recalculés dans ce fichier", "ignoré")):
            txt = self.page(edited(data, {"Inputs!F4": "8000"}), lang)
            self.assertIn(nr, txt, lang); self.assertNotIn("None", txt)
        import sys
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools"))
        import r0351_wb_fx_handoff as H
        stale = H.inject_cache(edited(data, {"Inputs!F4": "8000"}), "Result!B1", "-0.125")          # the R03-50 stale figure
        for lang, word in (("en", "DIFFERS"), ("fr", "DIFFÈRE")):
            txt = self.page(stale, lang, name="s.xlsx")
            self.assertIn(word, txt, lang); self.assertNotIn("NOT recalculated in this file", txt)
        ok = H.inject_cache(edited(data, {"Inputs!F4": "8000"}), "Result!B1", "0.5")
        self.assertIn("matches the independent result", self.page(ok, "en", name="m.xlsx"))


class Robust(Base):
    def test_twice_explicit_cancel(self):
        _ex, data = self.export(); b = edited(data, {"Inputs!F4": "8000"})
        s0 = self.snap(); ins = self.inspect(b)
        self.assertEqual(ins["state"], "PREVIEW"); self.assertEqual(self.snap(), s0)                 # inspection (preview) writes nothing; leaving = cancel
        n0 = len(self.st.records("FUNDING_PLAN"))
        with self.assertRaises(DeltaRefusal):
            WB.save(self.d, ins, "not-the-preview-id", project=self.proj["id"], data=b)             # no save without the explicit preview id
        self.assertEqual(self.snap(), s0)
        WB.save(self.d, ins, ins["preview_id"], project=self.proj["id"], data=b)
        again = self.inspect(b); r2 = WB.save(self.d, again, again["preview_id"], project=self.proj["id"], data=b)
        self.assertEqual(r2["state"], "ALREADY_SAVED"); self.assertEqual(len(self.st.records("FUNDING_PLAN")), n0 + 1)

    def test_refusals_write_nothing(self):
        _ex, data = self.export(); _exf, dataf = self.export("fr")
        cases = {"missing sheet": mod(data, lambda wb: wb.remove(wb["FX"])), "formula": mod(data, lambda wb: wb["Result"].__setitem__("B1", "=FXV_OPS")),
                 "bool": mod(data, lambda wb: setattr(wb["Inputs"]["F4"], "value", True)), "identifier": mod(data, lambda wb: setattr(wb["Inputs"]["A4"], "value", "ops2")),
                 "duplicate row": mod(data, lambda wb: [wb["Inputs"].cell(9, j).__setattr__("value", wb["Inputs"].cell(4, j).value) for j in range(1, 9)]),
                 "fr comma in en": edited(data, {"Inputs!F4": "8000,5"}), "en point in fr": edited(dataf, {"Inputs!F4": "8000.5"}),
                 "empty": mod(data, lambda wb: setattr(wb["Inputs"]["F4"], "value", None)), "negative": edited(data, {"Inputs!F4": "-5"})}
        s0 = self.snap()
        for name, b in cases.items():
            self.assertEqual(self.inspect(b)["state"], "REFUSED", name)
        for name, b in (("damaged", data[: len(data) // 2]), ("changed export id", mod(data, lambda wb: setattr(wb["_template"]["A2"], "value", "0" * 16)))):
            with self.assertRaises(DeltaRefusal, msg=name):
                self.inspect(b)
        self.assertEqual(self.snap(), s0)
        self.assertEqual(self.inspect(edited(dataf, {"Inputs!F4": "8000,5"}))["state"], "PREVIEW")   # the export's own locale is accepted

    def test_stale_and_numeric(self):
        _ex, data = self.export()
        ws = load_workbook(io.BytesIO(data))["Inputs"]
        self.assertEqual((ws["A5"].value, ws["F5"].data_type, ws["F5"].value), ("usd", "n", 2))
        self.assertEqual(ws["F4"].number_format, "@")
        p2 = FP.plan_body(self.rec); p2["opening"]["pools"][1]["amount"] = "3"
        FP.save(self.d, p2, FP.preview(p2, target=self.rec)["token"], project=self.proj["id"], parent=self.rec)
        self.assertEqual(self.inspect(edited(data, {"Inputs!F4": "8000"}))["state"], "STALE")


if __name__ == "__main__":
    unittest.main()


class RowUnits(Base):
    def test_export_form_and_edits_table_name_each_rows_unit(self):
        """Before: '(7,000 USD millions)' for the CAD-thousands pool and 'Changed inputs (USD millions)' over a CAD-thousands edit."""
        _ex, data = self.export()
        for lang in ("en", "fr"):
            out = WBV.v_wbfund(self.d, lang, {"pid": [self.proj["id"]]}, "tok"); out = out.decode() if isinstance(out, bytes) else out
            txt = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", out)))
            self.assertRegex(txt, r"ops — Operating account \(7.000 CAD thousands\)", lang); self.assertRegex(txt, r"\(400 EUR thousands\)", lang)
        txt = self.page(edited(data, {"Inputs!F4": "8000"}), "en", name="u.xlsx")
        self.assertIn("Inputs!F4 CAD thousands 8000", txt); self.assertNotIn("Changed inputs (USD millions)", txt)
