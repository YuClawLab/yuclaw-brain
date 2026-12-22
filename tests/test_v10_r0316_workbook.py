"""R03-16 S3 (R16-X01..X03): the funding-plan workbook template, bounded intake, exact numbers, untrusted caches, consumption and
staleness, driven by the FROZEN literal contract (F09, F10, F11). Returned workbooks here are LIBRARY-MADE compatibility fixtures
(the exported bytes edited at the XML level); they are not Microsoft Excel returns (those are APP specimens, tracked under X02/X04)."""
import copy
import io
import json
import pathlib
import re
import subprocess
import tempfile
import unittest
import zipfile
from decimal import Decimal as D
from fractions import Fraction
from unittest import mock

from v9.delta import fplan as F, research as R, rproject as P, wbfund as WB
from v9.delta.contracts import DeltaRefusal

C = json.loads((pathlib.Path(__file__).parent / "fixtures/r0316/FIXTURE_CONTRACT_R03_16_v1.json").read_text())["fixtures"]


class Desk:
    def __init__(self, root):
        self.root = pathlib.Path(root); self.meta = {}


def edit_xml(data: bytes, part: str, fn) -> bytes:
    z = zipfile.ZipFile(io.BytesIO(data)); bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w", zipfile.ZIP_DEFLATED) as o:
        for i in z.infolist():
            b = z.read(i.filename)
            o.writestr(i.filename, fn(b.decode()).encode() if i.filename == part else b)
    return bio.getvalue()


def set_cell(data, ref, inner, attrs=""):
    """Replace cell `ref` of sheet1 (Inputs) or sheet2 (Result)."""
    sheet = "xl/worksheets/sheet1.xml" if not ref.startswith("Result!") else "xl/worksheets/sheet2.xml"; r = ref.split("!")[-1]
    def fn(x):
        m = re.search(rf'<c r="{r}"([^>]*?)(/>|>)', x); keep = re.search(r'\ss="\d+"', m.group(1)) if m else None   # R03-16B-FIX: keep the cell's style like a real application save
        st_ = keep.group(0) if keep and " s=" not in attrs else ""
        new, n = re.subn(rf'<c r="{r}"[^>]*?(/>|>.*?</c>)', f'<c r="{r}"{st_}{attrs}>{inner}</c>', x, count=1, flags=re.S)
        assert n == 1, (ref, x[:300]); return new
    return edit_xml(data, sheet, fn)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.d = Desk(self.tmp.name); R.mark_isolated(self.d.root, "test"); self.st = R.ResearchStore(self.d.root)
        self.proj = P.create(self.d, name="WB", question="q"); self.other = P.create(self.d, name="Other", question="q")
        self.p = C["F09"]["spec"]["plan"]; self.plan = F.save(self.d, self.p, F.preview(self.p)["token"], project=self.proj["id"])
        self.folder = pathlib.Path(self.tmp.name) / "exports"
        self.ex = WB.export(self.d, self.plan, project=self.proj["id"], editable=["EQ10"], lang="en", folder=self.folder)
        self.data = (self.folder / self.ex["body"]["file"]).read_bytes()
        self.cell = next(a["cell"] for a in self.ex["body"]["allowlist"] if a["item"] == "EQ10")

    def tearDown(self):
        self.tmp.cleanup()

    def ret(self, value=None, *, t=None, extra=None):
        d = self.data
        if value is not None:
            d = set_cell(d, self.cell, (f"<v>{value}</v>" if t != "inlineStr" else f"<is><t>{value}</t></is>"), f' t="{t}"' if t else "")
        return extra(d) if extra else d

    def inspect(self, data, project=None):
        return WB.inspect(self.d, data, "returned.xlsx", project=project or self.proj["id"])


class F09ValidWorkbook(Base):
    def test_export_binds_the_trusted_record(self):
        b = self.ex["body"]; self.assertEqual(b["plan"]["id"], self.plan["id"]); self.assertEqual(b["template"], WB.TEMPLATE_ID); self.assertEqual(len(b["allowlist"]), 1)
        self.assertEqual(b["allowlist"][0]["precision"], "0.01"); self.assertEqual(b["allowlist"][0]["unit"], "USD"); self.assertFalse(b["structure"]["date1904"])
        self.assertEqual(WB._sha(self.data), b["sha256"])

    def test_permitted_change_creates_one_child_and_keeps_the_original(self):
        e = C["F09"]["spec"]["expect"]; ins = self.inspect(self.ret("12"))
        self.assertEqual(ins["state"], "PREVIEW"); self.assertEqual(ins["result"]["old"]["end_cash"], e["baseline_end_cash"]); self.assertEqual(ins["result"]["new"]["end_cash"], e["edit_12"]["end_cash"])
        self.assertEqual(ins["edits"][0]["ratio"], str(D("12") / D("10"))); self.assertEqual(ins["edits"][0]["change"], "2")
        res = WB.save(self.d, ins, ins["preview_id"], project=self.proj["id"]); child = self.st.get(res["child"]["id"])
        self.assertEqual(F.run(F.plan_body(child))["scenarios"][0]["outcomes"]["end_cash"], "7"); self.assertEqual(F.run(F.plan_body(self.st.get(self.plan["id"], 1)))["scenarios"][0]["outcomes"]["end_cash"], "5")
        self.assertEqual(len([r for r in self.st.current("FUNDING_PLAN") if (r["body"].get("derived_from") or {}).get("workbook_return")]), e["edit_12"]["new_drafts"])

    def test_wrong_fork_unknown_export_and_protected_changes_create_no_draft(self):
        n0 = len(self.st.records("FUNDING_PLAN"))
        with self.assertRaises(DeltaRefusal) as cm:
            self.inspect(self.ret("12"), project=self.other["id"])
        self.assertEqual(cm.exception.code, "WB_WRONG_FORK")
        forged = edit_xml(self.ret("12"), "xl/worksheets/sheet3.xml", lambda x: x.replace(self.ex["body"]["export_id"], "ffffffffffffffff"))
        with self.assertRaises(DeltaRefusal) as cm:
            self.inspect(forged)
        self.assertEqual(cm.exception.code, "WB_UNKNOWN_EXPORT")
        ins = self.inspect(self.ret("12", extra=lambda d: edit_xml(d, "xl/worksheets/sheet2.xml", lambda x: x.replace("<f>", "<f>2*", 1))))
        self.assertIn("WB_FORMULA_CHANGED", [p["code"] for p in ins["problems"]])
        ins = self.inspect(self.ret("12", extra=lambda d: edit_xml(d, "xl/worksheets/sheet1.xml", lambda x: x.replace("<t>USD</t>", "<t>CAD</t>", 1))))
        self.assertIn("WB_PROTECTED_CHANGED", [p["code"] for p in ins["problems"]])
        prot = next(c for c in self.ex["body"]["protected_values"])
        ins = self.inspect(set_cell(self.ret("12"), prot, "<v>21</v>")); self.assertIn("WB_PROTECTED_CHANGED", [p["code"] for p in ins["problems"]])
        self.assertEqual(len(self.st.records("FUNDING_PLAN")), n0)


class F10NumbersAndCaches(Base):
    def val(self, v, t=None, lang="en"):
        if lang != "en":
            self.ex = WB.export(self.d, self.st.history(self.plan["id"])[-1], project=self.proj["id"], editable=["EQ10"], lang=lang, folder=self.folder)
            self.data = (self.folder / self.ex["body"]["file"]).read_bytes()
        ins = self.inspect(self.ret(v, t=t))
        return ins["state"], (ins["edits"][0]["normalized"] if ins["edits"] else None), [r["code"] for r in ins["refusals"]]

    def test_text_locales_and_numeric_ooxml(self):
        self.assertEqual(self.val("1,234.50", "inlineStr")[1], "1234.50")
        self.assertEqual(self.val("1 234,50", "inlineStr", lang="fr")[1], "1234.50")
        self.assertEqual(self.val("1,234.50", "inlineStr", lang="fr")[0], "REFUSED")
        self.assertEqual(self.val("1234.5")[1], "1234.5"); self.assertEqual(D(self.val("1.2345E3")[1]), D("1234.5"))

    def test_strict_cent_precision_and_sign(self):
        for bad in ("1.234", "12.100000000000001"):
            st, _v, codes = self.val(bad); self.assertEqual((st, codes), ("REFUSED", ["WB_PRECISION"]), bad)
        for ok in ("12.10", "1.21E1"):
            self.assertEqual(D(self.val(ok)[1]), D("12.10"), ok)
        self.assertEqual(self.val("-5")[2], ["WB_SIGN"])

    def test_editable_formula_refused_and_forged_cache_never_used(self):
        ins = self.inspect(set_cell(self.data, self.cell, "<f>10+2</f><v>12</v>")); self.assertEqual([r["code"] for r in ins["refusals"]], ["WB_EDITABLE_FORMULA"])
        forged = set_cell(self.ret("12"), "Result!B1", f"<f>{self.ex['body']['formulas']['Result!B1']}</f><v>999</v>")
        ins = self.inspect(forged); self.assertEqual(ins["result"]["new"]["end_cash"], "7"); self.assertIn("IGNORED_UNTRUSTED", ins["cache_check"]["Result!B1"])
        self.assertEqual(ins["process_spawned"], 0)

    def test_rational_display_and_half_even(self):
        self.assertEqual(WB.display(Fraction(1, 3)), "0.33"); self.assertEqual(WB.display(D("0.125")), "0.12"); self.assertEqual(WB.display(D("-0.125")), "-0.12")


class F11IdentityAndSafety(Base):
    def test_no_edit_return_writes_nothing_and_does_not_consume(self):
        n0 = len(self.st.records()); ins = self.inspect(self.data); self.assertEqual(ins["state"], "NO_EDIT"); self.assertEqual(len(self.st.records()), n0)
        with self.assertRaises(DeltaRefusal):
            WB.save(self.d, ins, "x", project=self.proj["id"])

    def test_same_edit_twice_one_child_different_edit_refused_fresh_export_allowed(self):
        a = self.ret("12"); ins = self.inspect(a); r1 = WB.save(self.d, ins, ins["preview_id"], project=self.proj["id"])
        b = edit_xml(a, "docProps/core.xml", lambda x: x.replace("</cp:coreProperties>", "<dc:description>zip metadata only</dc:description></cp:coreProperties>")) if "docProps/core.xml" in zipfile.ZipFile(io.BytesIO(a)).namelist() else a + b""
        ins2 = self.inspect(b); r2 = WB.save(self.d, ins2, ins2["preview_id"] if ins2["state"] == "PREVIEW" else "", project=self.proj["id"]) if ins2["state"] == "PREVIEW" else None
        self.assertEqual(r2["state"], "ALREADY_SAVED"); self.assertEqual(r2["child"], r1["child"])
        exb = [r for r in self.st.current("FUNDING_EXPORT") if r["body"]["export_id"] == self.ex["body"]["export_id"]][0]["body"]
        self.assertEqual(len(exb["consumed"]["input_digests"]), 2 if WB._sha(a) != WB._sha(b) else 1)
        ins3 = self.inspect(self.ret("13"))
        with self.assertRaises(DeltaRefusal) as cm:
            WB.save(self.d, ins3, ins3["preview_id"], project=self.proj["id"])
        self.assertEqual(cm.exception.code, "EXPORT_ALREADY_CONSUMED")
        ex2 = WB.export(self.d, self.st.history(self.plan["id"])[-1], project=self.proj["id"], editable=["EQ10"], folder=self.folder)
        d2 = set_cell((self.folder / ex2["body"]["file"]).read_bytes(), self.cell, "<v>13</v>"); ins4 = self.inspect(d2)
        self.assertEqual(WB.save(self.d, ins4, ins4["preview_id"], project=self.proj["id"])["state"], "SAVED")

    def test_interrupted_save_retries_to_one_visible_child(self):
        ins = self.inspect(self.ret("12"))
        with self.assertRaises(DeltaRefusal):
            WB.save(self.d, ins, ins["preview_id"], project=self.proj["id"], _interrupt="after_child")
        self.assertFalse([r for r in self.st.current("FUNDING_PLAN") if (r["body"].get("derived_from") or {}).get("workbook_return")])   # staged, invisible
        r = WB.save(self.d, ins, ins["preview_id"], project=self.proj["id"]); self.assertEqual(r["state"], "SAVED")
        self.assertEqual(len([x for x in self.st.records("FUNDING_PLAN") if (x["body"].get("derived_from") or {}).get("workbook_return")]), 1)
        self.assertEqual(len([x for x in self.st.current("FUNDING_PLAN") if (x["body"].get("derived_from") or {}).get("workbook_return")]), 1)

    def test_changed_dependency_is_a_separate_stale_refusal(self):
        b = self.st.get(self.plan["id"]); nb = copy.deepcopy(b["body"]); nb["label"] = "edited"; self.st.save("FUNDING_PLAN", nb, parent=b, name=b["name"])
        self.assertEqual(self.inspect(self.ret("12"))["state"], "STALE")

    def test_forbidden_content_refused(self):
        cases = {"1904": lambda d: edit_xml(d, "xl/workbook.xml", lambda x: re.sub(r"<workbookPr([^/]*)/>", r'<workbookPr\1 date1904="1"/>', x) if "<workbookPr" in x else x.replace("<sheets>", '<workbookPr date1904="1"/><sheets>')),
                 "macro": lambda d: d[:0] + _add(d, "xl/vbaProject.bin", b"\x00"), "external": lambda d: _add(d, "xl/externalLinks/externalLink1.xml", b"<x/>"),
                 "connection": lambda d: _add(d, "xl/connections.xml", b"<connections/>"), "ole": lambda d: _add(d, "xl/embeddings/oleObject1.bin", b"\x00"),
                 "traversal": lambda d: _add(d, "../evil.xml", b"<x/>"), "external_rel": lambda d: edit_xml(d, "xl/_rels/workbook.xml.rels", lambda x: x.replace("</Relationships>", '<Relationship Id="rX" Type="http://x/hyperlink" Target="https://example.invalid/a" TargetMode="External"/></Relationships>')),
                 "dtd": lambda d: edit_xml(d, "xl/workbook.xml", lambda x: '<!DOCTYPE x [<!ENTITY a "b">]>' + x)}
        for k, fn in cases.items():
            try:
                ins = self.inspect(fn(self.ret("12")))
                self.assertEqual(ins["state"], "REFUSED", k); self.assertIn("WB_DATE_SYSTEM", [p["code"] for p in ins["problems"]], k)
            except DeltaRefusal as exc:
                self.assertIn(exc.code, ("WB_FORBIDDEN", "WB_INVALID"), k)

    def test_intake_spawns_no_process_and_reads_only_the_given_bytes(self):
        with mock.patch.object(subprocess, "Popen", side_effect=AssertionError("process spawned")), mock.patch("builtins.open", side_effect=AssertionError("file opened")):
            ins = WB.safe_open(self.ret("12")); self.assertIn("xl/workbook.xml", ins)


def _add(data, name, b):
    z = zipfile.ZipFile(io.BytesIO(data)); bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w") as o:
        for i in z.infolist():
            o.writestr(i.filename, z.read(i.filename))
        o.writestr(name, b)
    return bio.getvalue()


if __name__ == "__main__":
    unittest.main()
