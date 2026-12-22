"""R03-52 xw (MASTER s5 "Reproduce the customer decision with an independent oracle"; FN-100): the funding workbook's OWN balance
(Result!B1, the number a person reads in the spreadsheet) must never show a wrong answer. Found on bc0b96a6 (developer evidence, Claude):

  XW-WB-SCALE-01   a same-currency row in its own scale (a USD-thousands pool in a USD-millions plan) was added RAW to Result!B1 and labelled
                   "USD millions" on the Inputs sheet: 4 + 2000 - 6 = 1998 instead of 4 + 2 - 6 = 0 (the app answered 0).
  XW-WB-SIGN-01    near the decision boundary the spreadsheet's double arithmetic can lose the sign: with a 1,000,000,002 USD-millions pool
                   and a 1,000,000,006 payment (net obligation still 4.5), 7199.99999 CAD thousands (exactly SHORT by 0.00000000625) and
                   7200.00001 (exactly COVERED) both computed 0 in LibreOffice (cancellation); with decimal terms that have no binary form
                   (pool 0.1, payment 4.2, 7360 CAD thousands: exactly 0) strict IEEE arithmetic gives -8.9E-16 (reads SHORT).
  XW-WB-REGION-01  the workbook's arithmetic reads typed text with the SPREADSHEET's number format: a French workbook's "6,125" read in an
                   English-format spreadsheet is 6125 (a silent factor of 1000: Result!B1 -6119.125 instead of -0.25).

Corrected (new exports; older export records keep their own formula and read exactly as before): Result!B1 adds every row in the plan's
unit (a same-currency row in another scale is divided or multiplied by one exact power of ten), rounds the sum to the plan's exact step
(ROUND(sum*K,0)/K: an exact zero is 0 and the sign is the exact sign), and shows a number only when (a) a protected number-format check
cell reads as 1.5 in this spreadsheet and (b) every term is within the bound for which the rounding is proved; otherwise it shows a
protected notice cell (bilingual next step: return the workbook; YUCLAW recalculates exactly). Formulas still use only names, arithmetic
and IF/MAX/ABS/ROUND (no text in a formula).

Independent expectations: Fraction arithmetic written here; the spreadsheet is evaluated by the small evaluator below in strict IEEE-754
double arithmetic (no engine heuristic), with a declared MODEL of how an English-format and a French-format spreadsheet read typed text
(the same behaviour LibreOffice showed on Spark with LANG=C.UTF-8 and fr_FR.UTF-8). A model and LibreOffice are not Excel.
FICTIONAL figures. Worker check (Claude), developer evidence; not independent, not Excel."""
import io
import json
import pathlib
import re
import shutil
import tempfile
import unittest
from decimal import Decimal as Dec, ROUND_HALF_UP
from fractions import Fraction as Fr

from openpyxl import load_workbook

from v9.delta import fplan as FP, research as R, rproject as P, wbfund as WB

FIX = pathlib.Path(__file__).resolve().parent / "fixtures" / "r0352_xw" / "r0351_fx_handoff"
RATES = [{"unit_ccy": "CAD", "per_ccy": "USD", "rate": "1.6", "date": "2027-01-01", "source": "FICTIONAL rate sheet A"},
         {"unit_ccy": "EUR", "per_ccy": "USD", "rate": "0.8", "date": "2027-01-01", "source": "FICTIONAL rate sheet A"}]


def fx_plan(ops="7000", usd="2", pay="6", rent="400", usd_unit=None):
    pools = [dict(FP._pool(ops), currency="CAD", unit="CAD thousands"), FP._pool(usd, key="usd", label="USD account")]
    if usd_unit:
        pools[1]["unit"] = usd_unit
    p = FP._base("R03-52 xw workbook result (FICTIONAL)", opening={"as_of": "2027-01-01", "pools": pools})
    p.update(money_unit="USD millions", currency="USD", semantics="yuclaw.fplan-semantics/4.1", horizon_end="2027-12-31")
    p["obligations"] = [dict(FP._ob("RENT", 1, rent, label="Rent (FICTIONAL, EUR)"), date="2027-02-15", currency="EUR", unit="EUR thousands"),
                        dict(FP._ob("PAY", 2, pay, label="Note payment (FICTIONAL, USD)"), date="2027-03-31")]
    p["fx"] = {"schema": "yuclaw.fplan-fx/1", "rates": [dict(r) for r in RATES]}
    return p


def usd_plan(usd_unit="USD thousands"):
    pools = [FP._pool("4"), dict(FP._pool("2000", key="usd", label="USD account (thousands)"), unit=usd_unit)]
    p = FP._base("R03-52 xw scale (FICTIONAL)", opening={"as_of": "2027-01-01", "pools": pools})
    p.update(money_unit="USD millions", currency="USD", semantics="yuclaw.fplan-semantics/4.1", horizon_end="2027-12-31")
    p["obligations"] = [dict(FP._ob("PAY", 2, "6", label="Note payment (FICTIONAL, USD)"), date="2027-03-31")]
    return p


def exact_fx(typed, usd="2", pay="6", rent="400", usd_scale=Fr(1)):
    return Fr(Dec(typed)) / 1600 + Fr(Dec(usd)) * usd_scale - Fr(Dec(rent)) * 1000 / Fr(Dec("0.8")) / 10 ** 6 - Fr(Dec(pay))


# ---------------------------------------------------------------------------------------------- an independent spreadsheet model
class Err(str):
    """A spreadsheet error value (#VALUE!)."""


REGION = {"en": re.compile(r"-?(\d{1,3}(,\d{3})+|\d+)(\.\d+)?"), "fr": re.compile(r"-?(\d{1,3}([   ]\d{3})+|\d+)(,\d+)?")}


def coerce(v, region):
    """MODEL of a spreadsheet reading typed text in arithmetic: an English-format one takes '.' as the decimal and ',' as grouping in threes;
    a French-format one takes ',' as the decimal and a space as grouping; anything else is #VALUE!. Numbers are IEEE doubles."""
    if isinstance(v, Err):
        return v
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    if isinstance(v, str):
        t = v.strip()
        if REGION[region].fullmatch(t):
            t = re.sub(r"[,   ]", "", t) if region == "en" else re.sub(r"[   ]", "", t).replace(",", ".")
            return float(Dec(t))                                     # correctly rounded, as a spreadsheet parses at most 15 digits
        return Err("#VALUE!")
    return Err("#VALUE!")


class Sheet:
    """Strict IEEE evaluator for the formula shapes the template writes: names, numbers, + - * /, comparisons, IF, MAX, ABS, ROUND."""
    TOK = re.compile(r"\s*(?:(\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)|([A-Za-z_][A-Za-z0-9_.]*)|(<=|>=|<>|[-+*/(),=<>]))")

    def __init__(self, data: bytes, region="en", inputs=None):
        self.wb = load_workbook(io.BytesIO(data)); self.region = region; self.inputs = inputs or {}
        self.names = {n: list(self.wb.defined_names[n].destinations)[0] for n in self.wb.defined_names}

    def cell(self, sheet, ref):
        ref = ref.replace("$", "")
        if f"{sheet}!{ref}" in self.inputs:
            return self.inputs[f"{sheet}!{ref}"]
        v = self.wb[sheet][ref].value
        if isinstance(v, str) and v.startswith("="):
            return self.formula(v[1:])
        return v

    def ref(self, sheet_ref):
        sh, c = sheet_ref.split("!"); return self.cell(sh, c)

    def formula(self, f):
        saved = (getattr(self, "toks", None), getattr(self, "i", None))       # a referenced formula is evaluated with its own tokens
        self.toks = [m for m in self.TOK.findall(f)]; self.i = 0
        assert "".join(a or b or c for a, b, c in self.toks) == re.sub(r"\s", "", f), f
        v = self.cmp(); assert self.i == len(self.toks), f
        self.toks, self.i = saved; return v

    def peek(self):
        return self.toks[self.i] if self.i < len(self.toks) else ("", "", "")

    def take(self, op=None):
        t = self.toks[self.i]; self.i += 1
        if op is not None:
            assert t[2] == op, (t, op)
        return t

    def cmp(self):
        a = self.add()
        while self.peek()[2] in ("=", "<", ">", "<=", ">=", "<>"):
            op = self.take()[2]; b = self.add()
            if isinstance(a, Err) or isinstance(b, Err):
                a = a if isinstance(a, Err) else b; continue
            a = {"=": a == b, "<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b, "<>": a != b}[op]
        return a

    def add(self):
        a = self.mul()
        while self.peek()[2] in ("+", "-"):
            op = self.take()[2]; b = self.mul(); a, b = coerce(a, self.region), coerce(b, self.region)
            a = a if isinstance(a, Err) else (b if isinstance(b, Err) else (a + b if op == "+" else a - b))
        return a

    def mul(self):
        a = self.unary()
        while self.peek()[2] in ("*", "/"):
            op = self.take()[2]; b = self.unary(); a, b = coerce(a, self.region), coerce(b, self.region)
            a = a if isinstance(a, Err) else (b if isinstance(b, Err) else (a * b if op == "*" else (a / b if b else Err("#DIV/0!"))))
        return a

    def unary(self):
        if self.peek()[2] == "-":
            self.take(); v = coerce(self.unary(), self.region); return v if isinstance(v, Err) else -v
        return self.atom()

    def atom(self):
        num, name, op = self.take()
        if num:
            return float(num)
        if op == "(":
            v = self.cmp(); self.take(")"); return v
        if self.peek()[2] == "(":
            self.take("("); args = []
            if self.peek()[2] != ")":
                args.append(self.cmp())
                while self.peek()[2] == ",":
                    self.take(); args.append(self.cmp())
            self.take(")"); return self.call(name.upper(), args)
        return self.ref(f"{self.names[name][0]}!{self.names[name][1]}")

    def call(self, fn, args):
        if fn == "IF":
            c = args[0]
            if isinstance(c, Err):
                return c
            return args[1] if c else (args[2] if len(args) > 2 else False)
        vals = [coerce(a, self.region) for a in args]
        bad = [v for v in vals if isinstance(v, Err)]
        if bad:
            return bad[0]
        if fn == "MAX":
            return max(vals)
        if fn == "ABS":
            return abs(vals[0])
        if fn == "ROUND":                                                # half away from zero on the exact binary value
            q = Dec(1).scaleb(-int(vals[1])); return float(Dec(vals[0]).quantize(q, rounding=ROUND_HALF_UP))
        raise AssertionError(fn)


def b1(data, typed=None, region="en", cell="Inputs!F4"):
    return Sheet(data, region, {cell: typed} if typed is not None else {}).ref("Result!B1")


def is_number(v):
    return isinstance(v, float) and not isinstance(v, bool)


class Desk:
    def __init__(self, root):
        self.root = pathlib.Path(root); self.meta = {}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.d = Desk(self.tmp.name); R.mark_isolated(self.d.root, "test"); self.proj = P.create(self.d, name="xw result (fictional)", question="q")

    def export(self, p, editable=("ops", "PAY"), lang="en"):
        rec = FP.save(self.d, p, FP.preview(p)["token"], project=self.proj["id"]); folder = pathlib.Path(self.tmp.name) / "exports"
        ex = WB.export(self.d, rec, project=self.proj["id"], editable=list(editable), lang=lang, folder=folder)
        return ex, (folder / ex["body"]["file"]).read_bytes()

    def inspect(self, data):
        return WB.inspect(self.d, data, "returned.xlsx", project=self.proj["id"])

    def edited(self, data, cells):
        wb = load_workbook(io.BytesIO(data))
        for ref, v in cells.items():
            sh, c = ref.split("!"); wb[sh][c].value = v
        bio = io.BytesIO(); wb.save(bio); return bio.getvalue()


class ScaledRow(Base):
    """XW-WB-SCALE-01"""
    def test_same_currency_row_in_thousands_without_fx(self):
        for lang in ("en", "fr"):
            ex, data = self.export(usd_plan(), editable=("ops", "usd"), lang=lang)
            wb = load_workbook(io.BytesIO(data)); r = [c.value for c in wb["Inputs"][5]]
            self.assertEqual((r[0], r[4], r[5]), ("usd", "USD thousands", "2000"), lang)            # was labelled "USD millions"
            region = "fr" if lang == "fr" else "en"
            self.assertEqual(Fr(b1(data, region=region)), 4 + Fr(2000, 1000) - 6, lang)             # 0 exactly (was 1998)
            self.assertEqual(Fr(b1(data, "2500", region, "Inputs!F5")), 4 + Fr(2500, 1000) - 6, lang)  # +0.5 after an edit of the thousands row
            a = {x["item"]: x for x in ex["body"]["allowlist"]}["usd"]
            self.assertEqual((a["scale"], a["precision"], a.get("money_unit")), (1000, "0.00001", "USD thousands"), lang)
            ins = self.inspect(self.edited(data, {"Inputs!F5": "2500"}))
            self.assertEqual(ins["state"], "PREVIEW", ins.get("problems")); self.assertEqual(Fr(ins["independent_arithmetic"]), Fr(1, 2))

    def test_same_currency_row_in_thousands_with_fx(self):
        _ex, data = self.export(fx_plan(usd="2000", usd_unit="USD thousands"))
        for typed in ("7000", "8000", "7200"):
            self.assertEqual(Fr(b1(data, typed)), exact_fx(typed, usd="2000", usd_scale=Fr(1, 1000)), typed)

    def test_plan_unit_rows_unchanged(self):
        """nearby case: a plan whose rows are all in its own unit keeps the same labels and balance"""
        p = usd_plan(usd_unit="USD millions"); p["opening"]["pools"][1]["amount"] = "2"
        ex, data = self.export(p, editable=("ops", "usd"))
        wb = load_workbook(io.BytesIO(data)); self.assertEqual(wb["Inputs"]["E5"].value, "USD millions")
        self.assertEqual(Fr(b1(data)), Fr(0)); self.assertEqual(Fr(b1(data, "2.5", "en", "Inputs!F5")), Fr(1, 2))


class Sign(Base):
    """XW-WB-SIGN-01: the workbook's balance is never a number with the wrong sign, and an exact zero is 0."""
    def test_boundary_table_exact_in_both_languages(self):
        for lang, region in (("en", "en"), ("fr", "fr")):
            _ex, data = self.export(fx_plan(), lang=lang)
            for typed, want in (("7000", Fr(-1, 8)), ("7199.99999", Fr(-1, 160000000)), ("7200", Fr(0)), ("7200.00001", Fr(1, 160000000)), ("8000", Fr(1, 2))):
                self.assertEqual(exact_fx(typed), want)
                got = b1(data, typed.replace(".", ",") if lang == "fr" else typed, region)
                self.assertTrue(is_number(got), (lang, typed, got))
                self.assertEqual((got > 0) - (got < 0), (want > 0) - (want < 0), (lang, typed, got))
                self.assertLessEqual(abs(Fr(got) - want), Fr(1, 10 ** 15), (lang, typed, got))
                if want == 0:
                    self.assertEqual(got, 0.0)

    def test_large_magnitude_never_a_wrong_sign(self):
        _ex, data = self.export(fx_plan(usd="1000000002", pay="1000000006"))
        for typed in ("7199.99999", "7200", "7200.00001"):
            want = exact_fx(typed, usd="1000000002", pay="1000000006"); got = b1(data, typed)
            self.assertFalse(is_number(got) and (got > 0) - (got < 0) != (want > 0) - (want < 0), (typed, got, want))
            self.assertFalse(is_number(got) and abs(Fr(got) - want) > Fr(1, 10 ** 15), (typed, got, want))
        got = b1(data, "7200.00001")
        self.assertIsInstance(got, str); self.assertIn("NOT CALCULATED", got)                     # the bilingual next step, not a number

    def test_decimal_terms_exact_zero(self):
        _ex, data = self.export(fx_plan(usd="0.1", pay="4.2"))
        for typed, want in (("7359.99999", -1), ("7360", 0), ("7360.00001", 1)):
            self.assertEqual((exact_fx(typed, usd="0.1", pay="4.2") > 0) - (exact_fx(typed, usd="0.1", pay="4.2") < 0), want)
            got = b1(data, typed)
            self.assertTrue(is_number(got), (typed, got)); self.assertEqual((got > 0) - (got < 0), want, (typed, got))
        self.assertEqual(b1(data, "7360"), 0.0)


class Region(Base):
    """XW-WB-REGION-01: a workbook read with another number format shows a notice, never a silently different number."""
    def test_french_workbook_in_english_format(self):
        _ex, data = self.export(fx_plan(pay="6.125"), lang="fr")
        self.assertEqual(load_workbook(io.BytesIO(data))["Inputs"]["F7"].value, "6,125")
        want = exact_fx("7000", pay="6.125")
        self.assertEqual(Fr(b1(data, region="fr")), want)                                       # its own format: exact
        got = b1(data, region="en")                                                             # English format: "6,125" would be 6125
        self.assertFalse(is_number(got), got)

    def test_english_workbook_in_french_format(self):
        _ex, data = self.export(fx_plan(pay="6.125"))
        self.assertEqual(Fr(b1(data, region="en")), exact_fx("7000", pay="6.125"))
        self.assertFalse(is_number(b1(data, region="fr")))

    def test_fixed_converted_amount_without_binary_form(self):
        """nearby case: 400.4 EUR thousands / 0.8 = 0.5005 USD millions (no binary form) is read in both languages in their own format"""
        for lang in ("en", "fr"):
            _ex, data = self.export(fx_plan(rent="400.4"), lang=lang); want = exact_fx("7000", rent="400.4"); got = b1(data, region=lang)
            self.assertTrue(is_number(got), got); self.assertLess(got, 0); self.assertLessEqual(abs(Fr(got) - want), Fr(1, 10 ** 15), (lang, got))


class Notices(Base):
    def test_notice_cells_bilingual_and_protected(self):
        for lang, word in (("en", "NOT CALCULATED"), ("fr", "NON CALCULÉ")):
            ex, data = self.export(fx_plan(), lang=lang)
            wb = load_workbook(io.BytesIO(data)); rs = wb["Result"]
            texts = [c.value for row in rs.iter_rows() for c in row if isinstance(c.value, str)]
            self.assertTrue(any(word in t for t in texts), (lang, texts))
            if lang == "fr":
                self.assertFalse([t for t in texts if re.search(r"\S[:;?!]", t) and "NON CALCULÉ" in t], texts)   # U+00A0 before : ; ? !
            self.assertTrue(rs.protection.sheet)
            rule = ex["body"]["result_rule"]
            self.assertEqual(rule["schema"], "yuclaw.funding-result-rule/1")
            self.assertEqual(Fr(rule["step"]), Fr(1, 800000000))                                 # gcd of 1/160000000 (ops), 1/10^8 (PAY), 2, 1/2


class Return(Base):
    def test_app_answer_unchanged_and_formula_protected(self):
        ex, data = self.export(fx_plan())
        ins = self.inspect(self.edited(data, {"Inputs!F4": "8000"}))
        self.assertEqual(ins["state"], "PREVIEW", ins.get("problems")); self.assertEqual(Fr(ins["independent_arithmetic"]), Fr(1, 2))
        self.assertEqual(self.inspect(data)["state"], "NO_EDIT")
        ins = self.inspect(self.edited(data, {"Inputs!F4": "8000", "Result!B1": "=FXV_OPS+AMT_POO_USD-FXV_RENT-AMT_OBL_PAY"}))   # the old unguarded formula typed back
        self.assertEqual(ins["state"], "REFUSED")
        probe = ex["body"]["result_rule"]["region_probe"]["cell"]
        ins = self.inspect(self.edited(data, {"Inputs!F4": "8000", probe: "1.5"}))
        self.assertEqual(ins["state"], "REFUSED")

    def test_r0351_export_reads_exactly_as_before(self):
        """an R03-51 export record (old formula, no result rule) and its specimens, copied from the R03-51 handoff fixture"""
        ws = pathlib.Path(self.tmp.name) / "old"; shutil.copytree(FIX / "workspace", ws); d = Desk(ws)
        st = R.ResearchStore(ws); ex = [r for r in st.current("FUNDING_EXPORT") if r["body"]["lang"] == "en"][-1]
        self.assertNotIn("result_rule", ex["body"]); self.assertEqual(ex["body"]["formulas"], {"Result!B1": "FXV_OPS+AMT_POO_USD-FXV_RENT-AMT_OBL_PAY"})
        data = (FIX / "FX_EN.xlsx").read_bytes()
        ins = WB.inspect(d, self.edited(data, {"Inputs!F4": "8000"}), "r.xlsx", project=ex["body"]["project"])
        self.assertEqual(ins["state"], "PREVIEW", ins.get("problems")); self.assertEqual(Fr(ins["independent_arithmetic"]), Fr(1, 2))
        self.assertEqual(WB.inspect(d, data, "r.xlsx", project=ex["body"]["project"])["state"], "NO_EDIT")


if __name__ == "__main__":
    unittest.main()
