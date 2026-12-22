"""R03-31 W01: returnable funding workbooks in thousands and millions (template yuclaw.funding-plan-workbook/2, option A of
WORKBOOK_SCALE_CONTRACT_DECISION_R03_25). Expected values are stated literally from the proposal's section 8, not computed by the
exporter. Returned files are library-made fixtures (exported bytes edited at the XML level), not Microsoft Excel returns."""
import copy
import io
import json
import pathlib
import re
import tempfile
import unittest
import zipfile
from decimal import Decimal as D

from v9.delta import fplan as F, ppackage as PP, research as R, rproject as P, wbfund as WB
from v9.delta.contracts import DeltaRefusal

C = json.loads((pathlib.Path(__file__).parent / "fixtures/r0316/FIXTURE_CONTRACT_R03_16_v1.json").read_text())["fixtures"]
NBSP, NNBSP = " ", " "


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


def put(data: bytes, ref: str, inner: str, attrs: str = "", sheet: str = "sheet1") -> bytes:
    """Replace one cell's content like an application save (keeps its style index)."""
    def fn(x):
        m = re.search(rf'<c r="{ref}"([^>]*?)(/>|>)', x); keep = re.search(r'\ss="\d+"', m.group(1)) if m else None
        new, n = re.subn(rf'<c r="{ref}"[^>]*?(/>|>.*?</c>)', f'<c r="{ref}"{keep.group(0) if keep else ""}{attrs}>{inner}</c>', x, count=1, flags=re.S)
        assert n == 1, ref; return new
    return rezip(data, f"xl/worksheets/{sheet}.xml", fn)


def text(data, ref, value, sheet="sheet1"):
    return put(data, ref, f"<is><t xml:space=\"preserve\">{value}</t></is>", ' t="inlineStr"', sheet)


class Base(unittest.TestCase):
    unit = "USD millions"; gross = "30"; lang = "en"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.d = Desk(self.tmp.name); R.mark_isolated(self.d.root, "test"); self.st = R.ResearchStore(self.d.root)
        self.proj = P.create(self.d, name="WB2", question="q")
        self.plan = self.make(self.unit, self.gross)
        self.ex, self.data = self.export(self.plan, self.lang)
        self.cell = self.ex["body"]["allowlist"][0]["cell"].split("!")[1]
        self.store = self.d.root / "review/research.jsonl"

    def make(self, unit, gross):
        p = copy.deepcopy(C["F09"]["spec"]["plan"]); p["money_unit"] = unit; p["currency"] = F.money_unit(unit)[0]; p["actions"][0]["gross"] = gross
        return F.save(self.d, p, F.preview(p)["token"], project=self.proj["id"])

    def export(self, plan, lang):
        folder = pathlib.Path(self.tmp.name) / "exports"
        ex = WB.export(self.d, plan, project=self.proj["id"], editable=["EQ10"], lang=lang, folder=folder)
        return ex, (folder / ex["body"]["file"]).read_bytes()

    def inspect(self, data):
        return WB.inspect(self.d, data, "returned.xlsx", project=self.proj["id"])

    def edited(self, value, data=None):
        return text(data or self.data, self.cell, value)

    def save(self, data):
        ins = self.inspect(data); self.assertEqual(ins["state"], "PREVIEW", ins.get("problems") or ins.get("refusals"))
        return WB.save(self.d, ins, ins["preview_id"], project=self.proj["id"], data=data)

    def child(self, res):
        return F.plan_body(self.st.get(res["child"]["id"]))

    def end_cash(self, body):
        return F.run(body)["scenarios"][0]["outcomes"]["end_cash"]

    def refused(self, data, code):
        before = self.store.read_bytes(); ins = self.inspect(data)
        self.assertEqual(ins["state"], "REFUSED"); self.assertIn(code, [x["code"] for x in ins["problems"] + ins["refusals"]])
        self.assertEqual(before, self.store.read_bytes(), "a refusal writes nothing")


class Section8Examples(Base):
    def test_millions_30_to_28_stays_in_millions(self):
        b = self.ex["body"]; self.assertEqual(b["template"], "yuclaw.funding-plan-workbook/2")
        self.assertEqual(b["scale_contract"]["money_unit"], "USD millions"); self.assertEqual(b["scale_contract"]["scale"], 1000000); self.assertEqual(b["scale_contract"]["conversion"], "NONE")
        cs = WB.cells(WB.safe_open(self.data))
        self.assertEqual(cs[f"Inputs!{self.cell}"]["v"], "30")                                  # the plan's own number, not 30000000
        row = self.cell[1:]; self.assertEqual(cs[f"Inputs!E{row}"]["v"], "USD millions")
        self.assertTrue(cs["Inputs!A1"]["v"].startswith("Amounts in USD millions")); self.assertTrue(cs["Inputs!A2"]["v"].startswith("Montants en millions de dollars US"))
        res = self.save(self.edited("28")); ch = self.child(res)
        self.assertEqual(ch["actions"][0]["gross"], "28"); self.assertEqual(ch["money_unit"], "USD millions")
        self.assertEqual(self.end_cash(ch), "23"); self.assertEqual(self.end_cash(F.plan_body(self.plan)), "25")
        self.assertEqual(ch["derived_from"]["scale_contract"]["money_unit"], "USD millions")

    def test_whole_usd_30_to_28_is_template_1_and_a_different_unit(self):
        whole = self.make("USD", "30"); ex, data = self.export(whole, "en")
        self.assertEqual(ex["body"]["template"], WB.TEMPLATE_ID); self.assertNotIn("scale_contract", ex["body"])
        cell = ex["body"]["allowlist"][0]["cell"].split("!")[1]; self.assertEqual(cell, "E3")      # template 1 layout unchanged
        res = self.save(put(data, cell, "<v>28</v>")); ch = self.child(res)
        self.assertEqual((ch["actions"][0]["gross"], ch["money_unit"], self.end_cash(ch)), ("28", "USD", "23"))
        self.assertNotIn("scale_contract", ch["derived_from"])
        mil = self.child(self.save(self.edited("28")))
        self.assertEqual(self.end_cash(mil), self.end_cash(ch)); self.assertNotEqual(mil["money_unit"], ch["money_unit"])   # same number, unit carries the difference

    def test_millions_precision_boundary(self):
        self.assertEqual(self.child(self.save(self.edited("30.12345678")))["actions"][0]["gross"], "30.12345678")

    def test_millions_nine_decimals_refused_nothing_written(self):
        self.refused(self.edited("30.123456789"), "WB_PRECISION")
        self.assertEqual(self.st.current("FUNDING_EXPORT")[-1]["body"]["state"], "OPEN")

    def test_negative_refused(self):
        self.refused(self.edited("-5"), "WB_SIGN")

    def test_unit_cell_header_and_currency_are_protected(self):
        row = self.cell[1:]
        for ref, v in ((f"E{row}", "USD"), ("A1", "Amounts in USD"), ("A2", "Montants en dollars US"), (f"D{row}", "CAD"), ("A3", "Id2")):
            with self.subTest(ref=ref):
                self.refused(text(self.edited("28"), ref, v), "WB_PROTECTED_CHANGED")

    def test_template_id_changes_refuse(self):
        with self.assertRaises(DeltaRefusal) as cm:
            self.inspect(text(self.data, "A1", WB.TEMPLATE_ID, sheet="sheet3"))
        self.assertEqual(cm.exception.code, "WB_TEMPLATE_MISMATCH")
        with self.assertRaises(DeltaRefusal) as cm:
            self.inspect(text(self.data, "A1", "yuclaw.funding-plan-workbook/3", sheet="sheet3"))
        self.assertEqual(cm.exception.code, "WB_TEMPLATE_UNKNOWN")

    def test_formula_in_amount_cell_and_cached_result_are_not_inputs(self):
        self.refused(put(self.data, self.cell, "<f>27+1</f><v>28</v>"), "WB_EDITABLE_FORMULA")
        ins = self.inspect(put(self.edited("28"), "B1", "<f>" + self.ex["body"]["formulas"]["Result!B1"] + "</f><v>999999</v>", sheet="sheet2"))
        self.assertEqual(ins["state"], "PREVIEW"); self.assertTrue(ins["cache_check"]["Result!B1"].startswith("IGNORED_UNTRUSTED"))

    def test_input_kept_exactly_result_at_engine_precision(self):
        # R03-31 finding ENGINE-6DP: the input is stored exactly; the engine writes results to 6 decimals of the plan unit
        ins = self.inspect(self.edited("30.12345678")); self.assertEqual(ins["edits"][0]["new"], "30.12345678")
        self.assertEqual(ins["result"]["new"]["end_cash"], "25.123457"); self.assertEqual(ins["result"]["new"]["end_cash_display"], "25.123457")


class Thousands(Base):
    unit = "USD thousands"; gross = "507066"

    def test_507066_thousands_edit_is_exact(self):
        cs = WB.cells(WB.safe_open(self.data)); self.assertEqual(cs[f"Inputs!{self.cell}"]["v"], "507066")
        ch = self.child(self.save(self.edited("507066.125")))
        self.assertEqual((ch["actions"][0]["gross"], ch["money_unit"], self.end_cash(ch)), ("507066.125", "USD thousands", "507061.125"))

    def test_thousands_boundary(self):
        self.assertEqual(self.inspect(self.edited("507066.12345"))["state"], "PREVIEW")
        self.refused(self.edited("507066.123456"), "WB_PRECISION")

    def test_unit_cell_edited_to_whole_dollars_refuses(self):
        self.refused(text(self.edited("28"), f"E{self.cell[1:]}", "USD"), "WB_PROTECTED_CHANGED")


class FrenchCadMillions(Base):
    unit = "CAD millions"; gross = "30.5"; lang = "fr"

    def test_french_cell_and_parsing(self):
        cs = WB.cells(WB.safe_open(self.data)); self.assertEqual(cs[f"Inputs!{self.cell}"]["v"], "30,5")
        self.assertEqual(cs["Inputs!F3"]["v"], "Montant"); self.assertTrue(cs["Inputs!A2"]["v"].startswith("Montants en millions de dollars canadiens"))
        self.assertEqual(self.inspect(self.edited("28,75"))["edits"][0]["new"], "28.75")
        for sep in (" ", NBSP, NNBSP):
            with self.subTest(sep=hex(ord(sep))):
                self.assertEqual(self.inspect(self.edited(f"1{sep}234,5"))["edits"][0]["new"], "1234.5")
        self.refused(self.edited("28.75"), "WB_NUMBER")

    def test_saved_child_keeps_cad_millions(self):
        ch = self.child(self.save(self.edited("28,75")))
        self.assertEqual((ch["actions"][0]["gross"], ch["money_unit"]), ("28.75", "CAD millions"))


class Lifecycle(Base):
    def test_no_edit_writes_nothing(self):
        before = self.store.read_bytes(); ins = self.inspect(self.data)
        self.assertEqual(ins["state"], "NO_EDIT"); self.assertEqual(before, self.store.read_bytes())

    def test_duplicate_submission_one_child(self):
        data = self.edited("28"); first = self.save(data)
        ins = self.inspect(data); second = WB.save(self.d, ins, ins["preview_id"], project=self.proj["id"], data=data)
        self.assertEqual((first["state"], second["state"]), ("SAVED", "ALREADY_SAVED")); self.assertEqual(first["child"], second["child"])
        self.assertEqual(len([r for r in self.st.current("FUNDING_PLAN") if (r["body"].get("derived_from") or {}).get("workbook_return")]), 1)

    def test_stale_return_refused_before_saving(self):
        b = copy.deepcopy(F.plan_body(self.plan)); b["opening"]["pools"][0]["amount"] = "16"
        F.save(self.d, b, F.preview(b, target=self.plan)["token"], project=self.proj["id"], parent=self.plan)
        n0 = len(self.st.records("FUNDING_PLAN")); ins = self.inspect(self.edited("28"))
        self.assertEqual(ins["state"], "STALE"); self.assertEqual(n0, len(self.st.records("FUNDING_PLAN")))

    def tampered_record(self, **changes):
        ex = self.st.current("FUNDING_EXPORT")[-1]; b = copy.deepcopy(ex["body"])
        for k, v in changes.items():
            b[k] = v(b) if callable(v) else v
        self.st.save("FUNDING_EXPORT", b, parent=ex, name=ex["name"])

    def test_unsupported_record_template_refused(self):
        self.tampered_record(template="yuclaw.funding-plan-workbook/3")
        with self.assertRaises(DeltaRefusal) as cm:
            self.inspect(self.edited("28"))
        self.assertIn(cm.exception.code, ("WB_TEMPLATE_UNSUPPORTED",))

    def test_mixed_unit_record_refused_never_converted(self):
        self.tampered_record(allowlist=lambda b: [dict(a, scale=1, precision="0.01") for a in b["allowlist"]])
        with self.assertRaises(DeltaRefusal) as cm:
            self.inspect(self.edited("28"))
        self.assertEqual(cm.exception.code, "WB_UNIT")


class CitedRowsInMillions(unittest.TestCase):
    """F15 P1 (USD millions): opening ops 30 is an assumption, DUE 30 is the cited value of CC-1 v1."""
    def setUp(self):
        from v9.delta import desk as K, practice as PR
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        init = PR.init(pathlib.Path(self.tmp.name) / "fictional"); self.d = K.Desk(init["desk"]); self.fx = PR.seed_f15(self.d, init["root"])
        self.st = R.ResearchStore(self.d.root); self.rec = self.st.get(self.fx["P1"], 1); self.pid = self.fx["project"]

    def test_changed_assumption_saved_cited_row_keeps_its_citation(self):
        self.assertEqual(self.rec["body"]["money_unit"], "USD millions")
        with self.assertRaises(DeltaRefusal) as cm:
            WB.export(self.d, self.rec, project=self.pid, editable=["DUE"])
        self.assertEqual(cm.exception.code, "WB_SOURCED_NOT_EDITABLE")
        ex = WB.export(self.d, self.rec, project=self.pid, editable=["ops"]); raw = (WB._folder(self.d) / ex["body"]["file"]).read_bytes()
        data = text(raw, ex["body"]["allowlist"][0]["cell"].split("!")[1], "28")
        ins = WB.inspect(self.d, data, "r.xlsx", project=self.pid); res = WB.save(self.d, ins, ins["preview_id"], project=self.pid, data=data)
        ch = F.plan_body(self.st.get(res["child"]["id"])); due = ch["obligations"][0]; ops = ch["opening"]["pools"][0]
        self.assertEqual((ops["amount"], ops["origin"]), ("28", "ASSUMPTION"))
        self.assertEqual((due["amount"], due["origin"], due["ref"]), ("30", "SOURCE", {"field": "citation.value", "id": "CC-1", "rev": 1}))
        self.assertEqual(due["context_ref"], self.rec["body"]["obligations"][0]["context_ref"])
        s0 = F.run(ch)["scenarios"][0]["outcomes"]; self.assertEqual(s0["unpaid_total"], "2")


class PrintableBriefUnit(Base):
    """R03-31 W06 finding BRIEF-UNIT-01: the printable plan brief printed amounts without the plan's unit."""
    def test_brief_states_the_money_unit_en_fr(self):
        from v9.delta import funding_view as FV
        for lang, needle in (("en", "Amounts in USD millions"), ("fr", "Montants en USD millions")):
            b = FV.v_funding(self.d, lang, {"pid": [self.proj["id"]], "plan": [self.plan["id"]], "rev": ["1"], "fpm": ["brief"]}, "tok")
            page = b.decode() if isinstance(b, bytes) else b
            self.assertIn('data-plan-unit="USD millions"', page); self.assertIn(needle, page)


class Replay(Base):
    def test_package_replay_carries_the_unit_and_contract(self):
        res = self.save(self.edited("28")); ch = self.st.get(res["child"]["id"])
        rows = [PP.scale_check(F.plan_body(ch)), PP.scale_check(F.plan_body(self.plan))]
        self.assertEqual(rows[0], {"money_unit": "USD millions", "workbook_scale_contract": dict(rows[0]["workbook_scale_contract"], state="CONSISTENT", money_unit="USD millions")})
        self.assertEqual(rows[1], {"money_unit": "USD millions"})
        bad = copy.deepcopy(F.plan_body(ch)); bad["derived_from"]["scale_contract"]["money_unit"] = "USD"
        self.assertEqual(PP.scale_check(bad)["workbook_scale_contract"]["state"], "MISMATCH")
        bad2 = copy.deepcopy(F.plan_body(ch)); bad2["derived_from"]["scale_contract"]["template"] = "yuclaw.funding-plan-workbook/9"
        self.assertEqual(PP.scale_check(bad2)["workbook_scale_contract"]["state"], "MISMATCH")

    def test_verify3_rows_state_the_unit(self):
        res = self.save(self.edited("28"))
        pkg = PP.export3(self.d, P.get(self.d, self.proj["id"]))
        v = PP.verify3(pkg); rows = {r["plan"]: r for r in v["plans"]["rows"]}
        row = rows[f'{res["child"]["id"]}@{res["child"]["revision"]}']
        self.assertEqual((row["state"], row["money_unit"], row["workbook_scale_contract"]["state"]), ("REPRODUCED", "USD millions", "CONSISTENT"))


if __name__ == "__main__":
    unittest.main()
