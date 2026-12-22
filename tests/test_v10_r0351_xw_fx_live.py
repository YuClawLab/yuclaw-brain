"""R03-51 xw Priority 1 (MASTER s09 "Decision-changing workbook discrepancy"; WB-FX-STALE-RESULT): the funding-workbook FX export wrote
the converted value of an EDITABLE foreign amount as a fixed number (FX!L11 = 4.375), so after a person changed Inputs!F4 from 7000 to
8000 CAD thousands the workbook's own Result!B1 stayed -0.125 even after a recalculation (observed on ae3b93ab with LibreOffice through
the product's confined path; LibreOffice is not Excel). Corrected: such a row gets a LIVE formula reading its own named input with ONE
exact literal that folds the stated rate and both unit scales (7000 CAD thousands at 1.6 CAD per USD into USD millions: =AMT_POO_OPS/1600);
where no exact literal exists or the settlement rule rounds, the row and the balance are SUPPRESSED (a bilingual notice, no number).

Independent expectations (Fraction / Decimal, written here, never copied from product output):
  factor   1000 CAD per CAD thousand / 1.6 CAD per USD / 1,000,000 USD per USD million = 1/1600; 1600 is an integer (exact in a double)
  7000     7000/1600 = 35/8 = 4.375 ; balance 35/8 + 2 - 1/2 - 6 = -1/8 = -0.125   (PAY short)
  8000     8000/1600 = 5 ; balance 5 + 2 - 1/2 - 6 = 1/2 = +0.5                    (PAY paid: the outcome changes)
  7200     7200/1600 = 9/2 = 4.5 ; balance 0 (exactly covered)
  the editable cell accepts at most 8 decimals (precision 0.00000001 CAD thousands); one step either side of 7200:
  7199.99999999 -> balance -1/160000000000 = -6.25E-12 (short) ; 7200.00000001 -> +6.25E-12 (paid)
FICTIONAL figures. Worker check (Claude), developer evidence; not independent, not Excel."""
import io
import pathlib
import re
import shutil
import tempfile
import unittest
import zipfile
from decimal import Decimal as Dec
from fractions import Fraction as Fr

from openpyxl import load_workbook

from v9.delta import fplan as FP, research as R, rproject as P, wbfund as WB

RATES = [{"unit_ccy": "CAD", "per_ccy": "USD", "rate": "1.6", "date": "2027-01-01", "source": "FICTIONAL rate sheet A"},
         {"unit_ccy": "EUR", "per_ccy": "USD", "rate": "0.8", "date": "2027-01-01", "source": "FICTIONAL rate sheet A"}]
FACTOR = Fr(1000) / Fr(Dec("1.6")) / Fr(10 ** 6)
assert FACTOR == Fr(1, 1600)


def plan(rates=RATES, settlement=None, ops="7000", ops_unit="CAD thousands"):
    pools = [dict(FP._pool(ops), currency="CAD", unit=ops_unit), FP._pool("2", key="usd", label="USD account")]
    p = FP._base("R03-51 xw FX live (FICTIONAL)", opening={"as_of": "2027-01-01", "pools": pools})
    p.update(money_unit="USD millions", currency="USD", semantics="yuclaw.fplan-semantics/4.1", horizon_end="2027-12-31")
    p["obligations"] = [dict(FP._ob("RENT", 1, "400", label="Rent (FICTIONAL, EUR)"), date="2027-02-15", currency="EUR", unit="EUR thousands"),
                        dict(FP._ob("PAY", 2, "6", label="Note payment (FICTIONAL, USD)"), date="2027-03-31")]
    p["fx"] = {"schema": "yuclaw.fplan-fx/1", "rates": [dict(r) for r in rates]}
    if settlement:
        p["fx"]["settlement"] = settlement
    return p


class Desk:
    def __init__(self, root):
        self.root = pathlib.Path(root); self.meta = {}


def find(ws, value, col=None):
    for row in ws.iter_rows():
        for c in row:
            if c.value == value and (col is None or c.column == col):
                return c
    return None


def edited(data: bytes, cells: dict) -> bytes:
    """A person typing into the text-formatted editable cell: the value is stored as text (openpyxl never calculates)."""
    wb = load_workbook(io.BytesIO(data))
    for ref, v in cells.items():
        sh, c = ref.split("!"); wb[sh][c].value = v
    bio = io.BytesIO(); wb.save(bio); return bio.getvalue()


def evaluate(wb, ref: str, inputs: dict):
    """An independent evaluator for the only formula shapes the template writes (NAME op literal, and +/- chains of names), in IEEE
    double arithmetic left to right as a spreadsheet does. Text operands are coerced as a spreadsheet coerces typed text."""
    dn = {n: list(wb.defined_names[n].destinations)[0] for n in wb.defined_names}

    def val(name):
        sh, cell = dn[name]; c = wb[sh][cell.replace("$", "")]
        if f"{sh}!{cell.replace('$', '')}" in inputs:
            return float(inputs[f"{sh}!{cell.replace('$', '')}"])
        if isinstance(c.value, str) and c.value.startswith("="):
            return evaluate(wb, f"{sh}!{cell.replace('$', '')}", inputs)
        return float(c.value)
    sh, cell = ref.split("!"); f = wb[sh][cell].value
    assert isinstance(f, str) and f.startswith("="), f
    m = re.fullmatch(r"=([A-Z0-9_]+)([*/])(\d+(?:\.\d+)?)", f)
    if m:
        a = val(m.group(1)); k = float(m.group(3))
        return a / k if m.group(2) == "/" else a * k
    toks = re.findall(r"([+-]?)([A-Z0-9_]+)", f[1:]); acc = 0.0
    for sign, name in toks:
        acc = acc - val(name) if sign == "-" else acc + val(name)
    return acc


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.d = Desk(self.tmp.name); R.mark_isolated(self.d.root, "test"); self.proj = P.create(self.d, name="xw FX live (fictional)", question="q")

    def export(self, p, editable=("ops", "PAY"), lang="en"):
        rec = FP.save(self.d, p, FP.preview(p)["token"], project=self.proj["id"]); folder = pathlib.Path(self.tmp.name) / "exports"
        ex = WB.export(self.d, rec, project=self.proj["id"], editable=list(editable), lang=lang, folder=folder)
        return ex, (folder / ex["body"]["file"]).read_bytes()

    def inspect(self, data):
        return WB.inspect(self.d, data, "returned.xlsx", project=self.proj["id"])


class LiveFormula(Base):
    def test_editable_foreign_row_is_live_and_exact(self):
        for lang in ("en", "fr"):
            ex, data = self.export(plan(), lang=lang)
            wb = load_workbook(io.BytesIO(data)); fx = wb["FX"]; c = find(fx, "ops", 1)
            self.assertEqual(fx.cell(c.row, 12).value, "=AMT_POO_OPS/1600", lang)            # was the fixed number 4.375
            self.assertEqual(Fr(Dec("1600")), 1 / FACTOR)                                       # the literal is exactly 1/factor
            self.assertEqual(Fr(float(Dec("1600"))), Fr(1600))                                  # and exactly representable in a double
            rent = find(fx, "RENT", 1); self.assertEqual(fx.cell(rent.row, 12).value, 0.5)      # a non-editable foreign row stays a fixed number
            # R03-52 xw (XW-WB-SIGN-01): B1 is now the rounded, guarded form of this sum (tests/test_v10_r0352_xw_wb_result.py)
            self.assertEqual(ex["body"]["result_rule"]["sum"], "FXV_OPS+AMT_POO_USD-FXV_RENT-AMT_OBL_PAY")
            self.assertIn("ROUND((FXV_OPS+AMT_POO_USD-FXV_RENT-AMT_OBL_PAY)*", wb["Result"]["B1"].value)
            live = ex["body"]["fx"]["live"]
            self.assertEqual(ex["body"]["fx"]["schema"], "yuclaw.funding-export-fx/2")
            self.assertEqual([(x["item"], x["cell"], x["formula"]) for x in live], [("ops", f"FX!L{c.row}", "AMT_POO_OPS/1600")])

    def test_spreadsheet_arithmetic_matches_exact_values(self):
        ex, data = self.export(plan())
        wb = load_workbook(io.BytesIO(data)); f4 = "Inputs!F4"
        wb["Result"]["B1"].value = "=" + ex["body"]["result_rule"]["sum"]                     # R03-52 xw: the unrounded sum inside the guarded B1
        self.assertEqual(wb["Inputs"]["A4"].value, "ops")
        for typed, conv, bal in (("7000", Fr(35, 8), Fr(-1, 8)), ("8000", Fr(5), Fr(1, 2)), ("7200", Fr(9, 2), Fr(0))):
            self.assertEqual(Fr(Dec(typed)) * FACTOR, conv)
            self.assertEqual(conv + 2 - Fr(1, 2) - 6, bal)
            self.assertEqual(Fr(evaluate(wb, "Result!B1", {f4: typed})), bal, typed)            # exact in IEEE double
        for typed, bal in (("7199.99999999", Fr(-1, 160000000000)), ("7200.00000001", Fr(1, 160000000000))):
            self.assertEqual(Fr(Dec(typed)) * FACTOR + 2 - Fr(1, 2) - 6, bal)
            got = evaluate(wb, "Result!B1", {f4: typed})
            self.assertEqual(got > 0, bal > 0, typed); self.assertLess(abs(Fr(got) - bal), Fr(1, 10 ** 15), typed)

    def test_fixed_rows_and_non_foreign_plans_unchanged(self):
        ex, data = self.export(plan(), editable=("PAY",))                                       # ops not editable: stays a fixed number
        fx = load_workbook(io.BytesIO(data))["FX"]; c = find(fx, "ops", 1)
        self.assertEqual(fx.cell(c.row, 12).value, 4.375); self.assertEqual(ex["body"]["fx"]["live"], [])


class Suppressed(Base):
    def test_no_exact_literal_suppresses_row_and_balance(self):
        rates = [dict(RATES[0], rate="1.3"), RATES[1]]                                          # 1000 / 1.3 / 10^6 = 1/1300 -> /1300 is exact ...
        ex, data = self.export(plan(rates=rates, ops="6500"))
        fx = load_workbook(io.BytesIO(data))["FX"]; c = find(fx, "ops", 1)
        self.assertEqual(fx.cell(c.row, 12).value, "=AMT_POO_OPS/1300")
        rates = [dict(RATES[0], rate="1.37"), RATES[1]]                                         # ... 1/1370 likewise; a rate in whole units is not
        p = plan(rates=rates, ops="13.7", ops_unit="CAD millions")                              # 10^6 / 1.37 / 10^6 = 100/137: no exact literal
        self.assertNotEqual(Fr(float(Fr(100, 137))), Fr(100, 137)); self.assertNotEqual(Fr(float(Fr(137, 100))), Fr(137, 100))
        ex, data = self.export(p)
        wb = load_workbook(io.BytesIO(data)); fx = wb["FX"]; c = find(fx, "ops", 1)
        for col in (2, 9, 10, 12):
            v = fx.cell(c.row, col).value
            self.assertIsInstance(v, str); self.assertNotRegex(v, r"^=|^-?\d")                   # no formula and no number shown
        self.assertIn("NOT CALCULATED", fx.cell(c.row, 12).value)
        self.assertIn("NOT CALCULATED", wb["Result"]["B1"].value)
        self.assertEqual(ex["body"]["formulas"], {}); self.assertEqual([x["item"] for x in ex["body"]["fx"]["suppressed"]], ["ops"])
        ins = self.inspect(edited(data, {"Inputs!F4": "27.4"}))                                 # the app still answers exactly on return
        self.assertEqual(ins["state"], "PREVIEW", ins.get("problems"))
        self.assertEqual(Fr(ins["independent_arithmetic"]), Fr(274, 10) / Fr(137, 100) + 2 - Fr(1, 2) - 6)
        _ex, data_fr = self.export(p, lang="fr")
        wb = load_workbook(io.BytesIO(data_fr)); self.assertIn("NON CALCULÉ", wb["Result"]["B1"].value); self.assertIn(" :", wb["Result"]["B1"].value)

    def test_rounding_settlement_suppresses(self):
        ex, data = self.export(plan(settlement={"increment": "0.01", "mode": "HALF_UP"}))
        wb = load_workbook(io.BytesIO(data)); c = find(wb["FX"], "ops", 1)
        self.assertIn("NOT CALCULATED", wb["FX"].cell(c.row, 12).value); self.assertIn("NOT CALCULATED", wb["Result"]["B1"].value)
        self.assertEqual(ex["body"]["fx"]["suppressed"][0]["why"], "SETTLEMENT_ROUNDS")


class Return(Base):
    def test_edit_previews_app_answer_and_protected_formula_refused(self):
        ex, data = self.export(plan())
        ins = self.inspect(edited(data, {"Inputs!F4": "8000"}))
        self.assertEqual(ins["state"], "PREVIEW", ins.get("problems"))
        self.assertEqual(Fr(ins["independent_arithmetic"]), Fr(1, 2)); self.assertEqual(ins["result"]["new"]["states"], {"RENT": "PAID", "PAY": "PAID"})
        self.assertEqual(ins["application_caches"], {"Result!B1": None})                         # never trusted; absent here
        c = ex["body"]["fx"]["live"][0]["cell"]
        for bad in ("=AMT_POO_OPS/1500", "5"):                                                   # a changed live formula, or a number typed over it
            ins = self.inspect(edited(data, {"Inputs!F4": "8000", c: bad}))
            self.assertEqual(ins["state"], "REFUSED"); self.assertEqual(ins["problems"][0]["code"], "WB_FX_OR_CURRENCY_CHANGED")
            self.assertIn(c, ins["problems"][0]["detail"])
        ins = self.inspect(edited(data, {"FX!A6": "1.5"}))
        self.assertEqual((ins["state"], ins["problems"][0]["code"]), ("REFUSED", "WB_FX_OR_CURRENCY_CHANGED"))
        self.assertEqual(len(R.ResearchStore(self.d.root).records("FUNDING_PLAN")), 1)


@unittest.skipUnless(shutil.which("soffice"), "LibreOffice is not installed")
class LibreOfficeRecalc(Base):
    """The product's own confined recalculation path (xlupdate.recalc). LIBREOFFICE, never Excel."""
    def test_edit_changes_the_balance_after_recalculation(self):
        from v9.delta import xlupdate as X
        _ex, data = self.export(plan())
        for typed, want in (("8000", Fr(1, 2)), ("7000", Fr(-1, 8)), ("7200", Fr(0))):
            with tempfile.TemporaryDirectory(prefix="xwlo") as t:
                rc = X.recalc(edited(data, {"Inputs!F4": typed}), t, read_names=("ARITH_END", "FXV_OPS"))
            if rc["status"] != "RECALCULATED":
                self.skipTest(f"LibreOffice did not recalculate here: {rc.get('reason') or rc.get('status')}")
            self.assertEqual(Fr(rc["values"]["ARITH_END"]), want, typed)
            self.assertEqual(Fr(rc["values"]["FXV_OPS"]), Fr(Dec(typed)) * FACTOR, typed)


if __name__ == "__main__":
    unittest.main()
