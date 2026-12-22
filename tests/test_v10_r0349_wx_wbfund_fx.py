"""R03-49 wx (order s3A + s7, gap 2): exchange rates in the funding workbook export (templates 1 and 2). Each row keeps its own currency and
unit; a protected FX sheet carries every stated rate (ASSUMPTION) and every conversion (DERIVED: rate, direction, date, age, source, exact
and settled value, value in the plan's unit); the arithmetic Result uses the DERIVED converted value, never a raw foreign amount, and leaves
out an item that is not converted (never zero). A returned workbook that changes a rate or a currency is refused (WB_FX_OR_CURRENCY_CHANGED)
and nothing is created. No native Excel run (none available on this machine): openpyxl reads of exported bytes and XML-level edits only.
FICTIONAL figures; worker check (Claude), not independent.

Before (05967578): a CAD pool was written with the plan's currency (Currency "USD", Unit "USD millions") and the Result formula added
7 CAD to USD amounts (7 - 4.38 = 2.62 labelled USD); no rate, direction, date or source reached the workbook.

Independent expectations: 7 CAD / 1.6 = 35/8 = 4.375 USD; Result 4.375 - 4.38 = -0.005. 7000 CAD thousands = 7,000,000 CAD / 1.6 =
4,375,000 USD = 4.375 USD millions; Result 4.375 - 1 = 3.375 (USD millions). Edited return 8 CAD: 8 / 1.6 = 5 >= 4.38 -> PAID."""
import io
import pathlib
import re
import sys
import tempfile
import unittest
import zipfile
from fractions import Fraction as Fr

from openpyxl import load_workbook

from v9.delta import fplan as FP, research as R, rproject as P, wbfund as WB

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_v10_r0349_wx_fx_surfaces import LATER, plan_a, plan_c  # noqa: E402


class Desk:
    def __init__(self, root):
        self.root = pathlib.Path(root); self.meta = {}


def rezip(data: bytes, part: str, fn) -> bytes:
    z = zipfile.ZipFile(io.BytesIO(data)); bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w", zipfile.ZIP_DEFLATED) as o:
        for i in z.infolist():
            b = z.read(i.filename)
            o.writestr(i.filename, fn(b.decode()).encode() if i.filename == part else b)
    return bio.getvalue()


def put_text(data: bytes, ref: str, value: str, sheet: str) -> bytes:
    def fn(x):
        m = re.search(rf'<c r="{ref}"([^>]*?)(/>|>)', x); keep = re.search(r'\ss="\d+"', m.group(1)) if m else None
        new, n = re.subn(rf'<c r="{ref}"[^>]*?(/>|>.*?</c>)', f'<c r="{ref}"{keep.group(0) if keep else ""} t="inlineStr"><is><t xml:space="preserve">{value}</t></is></c>', x, count=1, flags=re.S)
        assert n == 1, ref; return new
    return rezip(data, f"xl/worksheets/{sheet}.xml", fn)


def find(ws, value):
    for row in ws.iter_rows():
        for c in row:
            if c.value == value:
                return c
    return None


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.d = Desk(self.tmp.name); R.mark_isolated(self.d.root, "test"); self.proj = P.create(self.d, name="wx FX workbook (fictional)", question="q")

    def export(self, plan, editable, lang="en"):
        rec = FP.save(self.d, plan, FP.preview(plan)["token"], project=self.proj["id"]); folder = pathlib.Path(self.tmp.name) / "exports"
        ex = WB.export(self.d, rec, project=self.proj["id"], editable=editable, lang=lang, folder=folder)
        return ex, (folder / ex["body"]["file"]).read_bytes()

    def inspect(self, data):
        return WB.inspect(self.d, data, "returned.xlsx", project=self.proj["id"])


class Template1(Base):
    def test_rows_keep_currency_and_fx_sheet_carries_the_rate(self):
        ex, data = self.export(plan_a(), ["PAY"])
        wb = load_workbook(io.BytesIO(data)); ws = wb["Inputs"]
        ops = find(ws, "ops"); self.assertEqual(ws.cell(ops.row, 4).value, "CAD")                     # was "USD"
        fx = wb["FX"]
        r = find(fx, "1.6"); self.assertEqual([fx.cell(r.row, j).value for j in range(2, 8)], ["CAD", "USD", "1.6 CAD per 1 USD", "2027-01-01", "FICTIONAL rate sheet", "ASSUMPTION"])
        c = find(fx, "ops"); row = [fx.cell(c.row, j).value for j in range(1, 14)]
        self.assertEqual(row[1:6], ["7", "CAD", "1.6 CAD per USD", "divided", "2027-01-01"])
        self.assertEqual((Fr(row[8]), Fr(row[9]), Fr(str(row[11])), row[12]), (Fr(35, 8), Fr(35, 8), Fr(35, 8), "DERIVED"))
        f = wb["Result"]["B1"].value; self.assertEqual(ex["body"]["result_rule"]["sum"], "FXV_OPS-AMT_OBL_PAY")   # never AMT_POO_OPS (7 CAD) added to USD
        self.assertIn("ROUND((FXV_OPS-AMT_OBL_PAY)*", f)                                                   # R03-52 xw: rounded and guarded (XW-WB-SIGN-01)
        self.assertEqual(Fr(str(row[11])) - Fr("4.38"), Fr(-1, 200))
        b = ex["body"]["fx"]; self.assertEqual((b["labels"], b["conversions"][0]["exact"], b["rates"][0]["rate"]), ({"rates": "ASSUMPTION", "conversions": "DERIVED"}, "4.375", "1.6"))

    def test_not_converted_row_is_left_out_never_zero(self):
        ex, data = self.export(plan_a((LATER,)), ["PAY"])
        wb = load_workbook(io.BytesIO(data)); fx = wb["FX"]
        c = find(fx, "NOT CONVERTED"); self.assertEqual(fx.cell(c.row, 1).value, "ops")
        self.assertEqual(ex["body"]["result_rule"]["sum"], "0-AMT_OBL_PAY"); self.assertIn("ROUND((0-AMT_OBL_PAY)*", wb["Result"]["B1"].value)   # R03-52 xw: guarded
        self.assertEqual(ex["body"]["fx"]["not_converted"][0]["code"], "FX_RATE_MISSING")

    def test_french_export(self):
        _ex, data = self.export(plan_a(), ["PAY"], lang="fr")
        fx = load_workbook(io.BytesIO(data))["FX"]
        self.assertIsNotNone(find(fx, "HYPOTHÈSE")); self.assertIsNotNone(find(fx, "DÉRIVÉ")); self.assertIsNotNone(find(fx, "1.6 CAD pour 1 USD"))

    def test_plan_without_foreign_rows_has_no_fx_sheet(self):
        p = plan_a(); del p["fx"]; p["semantics"] = FP.SEMANTICS_V4; p["opening"]["pools"][0]["currency"] = None
        ex, data = self.export(p, ["PAY"])
        self.assertNotIn("FX", load_workbook(io.BytesIO(data)).sheetnames); self.assertNotIn("fx", ex["body"])


class Returns(Base):
    def test_changed_rate_or_currency_is_refused(self):
        ex, data = self.export(plan_a(), ["PAY", "ops"])
        wb = load_workbook(io.BytesIO(data)); r = find(wb["FX"], "1.6"); ops = find(wb["Inputs"], "ops")
        for bad in (put_text(data, r.coordinate, "1.5", "sheet3"), put_text(data, f"D{ops.row}", "USD", "sheet1")):
            ins = self.inspect(bad)
            self.assertEqual(ins["state"], "REFUSED"); self.assertEqual(ins["problems"][0]["code"], "WB_FX_OR_CURRENCY_CHANGED")
        self.assertEqual(len(R.ResearchStore(self.d.root).records("FUNDING_PLAN")), 1)                # nothing created

    def test_edited_foreign_amount_keeps_currency_and_is_reconverted(self):
        ex, data = self.export(plan_a(), ["PAY", "ops"])
        cell = [a["cell"] for a in ex["body"]["allowlist"] if a["item"] == "ops"][0]
        self.assertEqual([a["unit"] for a in ex["body"]["allowlist"] if a["item"] == "ops"], ["CAD"])
        ins = self.inspect(put_text(data, cell.split("!")[1], "8", "sheet1"))
        self.assertEqual(ins["state"], "PREVIEW", ins.get("problems"))
        child = ins["child_body"]; self.assertEqual((child["opening"]["pools"][0]["amount"], child["opening"]["pools"][0]["currency"]), ("8", "CAD"))
        self.assertEqual(ins["result"]["new"]["states"], {"PAY": "PAID"})                                # 8 / 1.6 = 5 >= 4.38


class Template2(Base):
    def test_own_unit_and_plan_unit_value(self):
        ex, data = self.export(plan_c(), ["PAY"])
        wb = load_workbook(io.BytesIO(data)); ws = wb["Inputs"]
        ops = find(ws, "ops"); self.assertEqual((ws.cell(ops.row, 4).value, ws.cell(ops.row, 5).value), ("CAD", "CAD thousands"))
        fx = wb["FX"]; c = find(fx, "ops")
        self.assertEqual((Fr(fx.cell(c.row, 9).value), Fr(str(fx.cell(c.row, 12).value))), (Fr(4375000), Fr(35, 8)))   # exact USD; USD millions
        self.assertEqual(ex["body"]["result_rule"]["sum"], "FXV_OPS-AMT_OBL_PAY"); self.assertIn("ROUND((FXV_OPS-AMT_OBL_PAY)*", wb["Result"]["B1"].value)   # R03-52 xw: guarded
        self.assertEqual(Fr(str(fx.cell(c.row, 12).value)) - 1, Fr(27, 8))


if __name__ == "__main__":
    unittest.main()
