"""R03-16B-FIX F09.01-F09.08 and F11.01-F11.09: default-deny semantic projection on both workbook routes.

Base files are the METADATA-CLEANED DERIVATIVES of real Microsoft Excel for Mac 16.114.3 saves (tests/fixtures/r0316fix/excel,
lineage in EXCEL_FIXTURES.json); they are not raw saves. Every mutation below is a clearly labelled SYNTHETIC OOXML edit of such a
derivative (an application did not make it)."""
import copy
import io
import json
import pathlib
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest
import zipfile

from v9.delta import fplan as F, research as R, rproject as P, wbfund as WB, wbproj as WP
from v9.delta.contracts import DeltaRefusal

X = pathlib.Path(__file__).parent / "fixtures/r0316fix/excel"
FX = json.loads((X / "EXCEL_FIXTURES.json").read_text())
SPEC = {s["fixture"]: s for s in FX["specimens"]}
MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


class Desk:
    def __init__(self, root):
        self.root = pathlib.Path(root); self.meta = {}


def members(data):
    z = zipfile.ZipFile(io.BytesIO(data)); return [(i, z.read(i.filename)) for i in z.infolist()]


def rezip(data, part, fn, comment=b""):
    """A synthetic edit of one member; every other member and the member order are kept."""
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w", zipfile.ZIP_DEFLATED) as o:
        o.comment = comment
        for i, b in members(data):
            o.writestr(i, fn(b.decode()).encode() if i.filename == part else b)
    return bio.getvalue()


def cell_sub(data, sheet_part, ref, new_xml):
    def fn(x):
        out, n = re.subn(rf'<c r="{ref}"(?:[^>]*?/>|[^>]*?>.*?</c>)', new_xml, x, count=1, flags=re.S)
        assert n == 1, (ref, sheet_part); return out
    return rezip(data, sheet_part, fn)


def style_of(data, sheet_part, ref):
    x = dict((i.filename, b) for i, b in members(data))[sheet_part].decode(); m = re.search(rf'<c r="{ref}"([^>]*?)(/>|>)', x); s = re.search(r'\ss="(\d+)"', m.group(1)) if m else None
    return f' s="{s.group(1)}"' if s else ""


SHEET = {"Inputs": "xl/worksheets/sheet1.xml", "Result": "xl/worksheets/sheet2.xml", "_template": "xl/worksheets/sheet3.xml"}


def mutate(data, key, mode):
    """Four modes on one cell: VALUE (same type, different value), TYPE (text <-> number), FORMULA, DELETE."""
    sh, ref = key.split("!"); part = SHEET[sh]; st = style_of(data, part, ref)
    if mode == "VALUE":
        proj = WB.projection(data)["cells"][key]
        if proj["type"] == "NUMBER":
            new = f'<c r="{ref}"{st}><v>{int(float(proj["value"])) + 1}</v></c>'
        elif proj["type"] == "FORMULA":
            new = f'<c r="{ref}"{st}><f>{proj["formula"]}+1</f><v>0</v></c>'
        else:
            new = f'<c r="{ref}"{st} t="inlineStr"><is><t>{proj["value"]}X</t></is></c>'
    elif mode == "TYPE":
        proj = WB.projection(data)["cells"][key]
        new = f'<c r="{ref}"{st} t="inlineStr"><is><t>{proj.get("value", "1")}</t></is></c>' if proj["type"] == "NUMBER" else f'<c r="{ref}"{st}><v>1</v></c>'
    elif mode == "FORMULA":
        new = f'<c r="{ref}"{st}><f>1+1</f><v>2</v></c>'
    else:
        new = ""
    return cell_sub(data, part, ref, new)


class ExcelBase(unittest.TestCase):
    """A desk holding the exact plan and the exact trusted export record behind one real Excel return (ids re-keyed to this desk)."""
    EXPORT = "fb56d9f775bbd3b6"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.d = Desk(self.tmp.name); R.mark_isolated(self.d.root, "test"); self.st = R.ResearchStore(self.d.root)
        self.proj = P.create(self.d, name="WB-fix", question="q"); fx = FX["exports"][self.EXPORT]
        plan = self.st.save("FUNDING_PLAN", dict(fx["plan_record"]["body"], project=self.proj["id"]), name="F09 plan")
        body = copy.deepcopy(fx["export_record"]["body"]); body["project"] = self.proj["id"]; body["fork_lineage"] = None
        body["plan"] = dict(body["plan"], id=plan["id"], revision=plan["revision"]); body["dependencies"]["plan"] = dict(body["plan"])
        self.folder = WB._folder(self.d); self.folder.mkdir(parents=True, exist_ok=True); (self.folder / fx["export_file"]).write_bytes((X / fx["export_file"]).read_bytes())
        self.ex = self.st.save("FUNDING_EXPORT", body, name="export (fixture)"); self.plan = plan
        self.noedit = (X / "f09_noedit_excel_mac_16.114.3_cleaned.xlsx").read_bytes(); self.edit12 = (X / "f09_edit12_excel_mac_16.114.3_cleaned.xlsx").read_bytes()

    def fresh_literal_export(self):
        """Fresh supported export plus library edit for lifecycle tests; not a genuine Excel save."""
        from openpyxl import load_workbook
        self.ex = WB.export(self.d, self.plan, project=self.proj["id"], editable=["EQ10"], lang="en")
        self.EXPORT = self.ex["body"]["export_id"]
        self.noedit = (self.folder / self.ex["body"]["file"]).read_bytes()
        wb = load_workbook(io.BytesIO(self.noedit)); wb["Inputs"]["E3"] = "12"
        out = io.BytesIO(); wb.save(out); self.edit12 = out.getvalue()

    def tearDown(self):
        self.tmp.cleanup()

    def inspect(self, data):
        return WB.inspect(self.d, data, "returned.xlsx", project=self.proj["id"])

    def refused(self, data):
        try:
            r = self.inspect(data)
        except DeltaRefusal as exc:
            return ("RAISED", exc.code)
        return ("STATE", r["state"], [p["code"] for p in r["problems"] + r["refusals"]])


class F0901DefaultDenyProjection(ExcelBase):
    def test_new_exports_store_the_complete_projection_and_byte_digest(self):
        p = F.plan_body(self.plan); rec = F.save(self.d, p, F.preview(p)["token"], project=self.proj["id"])
        ex = WB.export(self.d, rec, project=self.proj["id"], editable=["EQ10"], lang="en")
        b = ex["body"]; data = (self.folder / b["file"]).read_bytes()
        self.assertEqual(b["schema"], "yuclaw.funding-export/2"); self.assertEqual(b["original_sha256"], WB._sha(data)); self.assertEqual(b["projection"], WB.projection(data))
        sheets = {k.split("!")[0] for k in b["projection"]["cells"]}; self.assertEqual(sheets, {"Inputs", "Result", "_template"})
        self.assertIn("Inputs!A3", b["projection"]["cells"]); self.assertIn("_template!A1", b["projection"]["cells"]); self.assertEqual(b["projection"]["cells"]["Result!B1"]["type"], "FORMULA")
        self.assertNotIn("value", b["projection"]["cells"]["Result!B1"])                 # the formula cache is never part of the trusted projection


class F0902RealExcel(ExcelBase):
    def test_real_no_edit_save_is_semantically_the_export(self):
        r = self.inspect(self.noedit); self.assertEqual(r["state"], "NO_EDIT"); self.assertEqual(r["problems"], [])
        self.assertEqual(WP.compare(WB.trusted_projection(self.d, self.ex["body"])[0], WB.projection(self.noedit), set()), [])

    def test_real_edit_changes_only_e3(self):
        r = self.inspect(self.edit12); self.assertEqual(r["state"], "REFUSED"); self.assertEqual([e["cell"] for e in r["edits"]], ["Inputs!E3"])
        self.assertIn("WB_REEXPORT_REQUIRED", [p["code"] for p in r["problems"]])
        a = WB.projection(self.noedit)["cells"]; b = WB.projection(self.edit12)["cells"]
        self.assertEqual(sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k)), ["Inputs!E3"])


class F0903ProtectedEdits(ExcelBase):
    CASES = {"date C3 (D1)": ("Inputs!C3", '<c r="C3" t="inlineStr"><is><t>2027-01-04</t></is></c>'), "item id A3 (D2)": ("Inputs!A3", '<c r="A3" t="inlineStr"><is><t>EQ_DIFFERENT</t></is></c>'),
             "currency D3": ("Inputs!D3", '<c r="D3" t="inlineStr"><is><t>CAD</t></is></c>'), "label B3": ("Inputs!B3", '<c r="B3" t="inlineStr"><is><t>Equity receipt 10 (editable) </t></is></c>'),
             "protected amount E4": ("Inputs!E4", '<c r="E4" s="1"><v>20.5</v></c>'), "protected amount type E2": ("Inputs!E2", '<c r="E2" s="1" t="inlineStr"><is><t>15</t></is></c>'),
             "editable flag F3": ("Inputs!F3", '<c r="F3" t="inlineStr"><is><t>no</t></is></c>'), "header E1 (unit/label)": ("Inputs!E1", '<c r="E1" t="inlineStr"><is><t>Amount (thousands)</t></is></c>'),
             "formula B1": ("Result!B1", '<c r="B1"><f>AMT_POO_OPS+AMT_EQU_EQ10</f><v>25</v></c>'), "template id": ("_template!A1", '<c r="A1" t="inlineStr"><is><t>yuclaw.funding-plan-workbook/1 </t></is></c>'),
             "date serial on C3": ("Inputs!C3", '<c r="C3"><v>46390.5</v></c>')}

    def test_each_protected_edit_refuses_before_preview_and_save(self):
        for label, (key, xml) in self.CASES.items():
            with self.subTest(label):
                data = cell_sub(self.edit12, SHEET[key.split("!")[0]], key.split("!")[1], xml); out = self.refused(data)
                self.assertTrue(out[0] == "RAISED" or out[1] == "REFUSED", (label, out))             # refused at inspection (state or raised refusal)
                r = {"sha256": WB._sha(data), "file": "returned.xlsx", "export_id": self.EXPORT}
                n0 = len(self.st.records())
                with self.assertRaises((DeltaRefusal, KeyError)):
                    WB.save(self.d, dict(r, state="PREVIEW", preview_id="forged", sha256=r["sha256"]), "forged", project=self.proj["id"], data=data)
                self.assertEqual(len(self.st.records()), n0, label)                       # a denial writes nothing

    def test_number_equivalence_is_exact(self):
        tp = WB.trusted_projection(self.d, self.ex["body"])[0]
        for v, ok in (("15", True), ("15.0", True), ("1.5E1", True), ("15.000000000000001", False), ("1E+2", False)):
            got = WB.projection(cell_sub(self.noedit, SHEET["Inputs"], "E2", f'<c r="E2" s="1"><v>{v}</v></c>'))
            self.assertEqual(WP.compare(tp, got, set()) == [], ok, v)


class F0904AdditionsAmbiguity(ExcelBase):
    def test_added_missing_duplicate_and_unaddressed_cells_and_shadowing_refuse(self):
        s1 = SHEET["Inputs"]
        add = rezip(self.noedit, s1, lambda x: x.replace('</row><row r="3"', '<c r="G2" t="inlineStr"><is><t>note</t></is></c></row><row r="3"', 1))
        newrow = rezip(self.noedit, s1, lambda x: x.replace("</sheetData>", '<row r="9"><c r="A9" t="inlineStr"><is><t>EQ99</t></is></c><c r="E9"><v>5</v></c></row></sheetData>'))
        dup = rezip(self.noedit, s1, lambda x: x.replace('<c r="F2" t="s"><v>10</v></c>', '<c r="F2" t="s"><v>10</v></c><c r="F2" t="s"><v>10</v></c>'))
        noaddr = rezip(self.noedit, s1, lambda x: x.replace('<c r="F2" t="s">', '<c t="s">', 1))
        norow = rezip(self.noedit, s1, lambda x: x.replace('<row r="4" ', '<row ', 1))
        wrongrow = rezip(self.noedit, s1, lambda x: x.replace('<c r="F2" t="s">', '<c r="F7" t="s">', 1))
        missing = mutate(self.noedit, "Inputs!B4", "DELETE")
        shadow = rezip(self.noedit, "xl/workbook.xml", lambda x: x.replace("</definedNames>", '<definedName name="AMT_EQU_EQ10" localSheetId="0">Inputs!$E$2</definedName></definedNames>'))
        dupname = rezip(self.noedit, "xl/workbook.xml", lambda x: x.replace("</definedNames>", '<definedName name="ARITH_END">Result!$B$1</definedName></definedNames>'))
        addname = rezip(self.noedit, "xl/workbook.xml", lambda x: x.replace("</definedNames>", '<definedName name="EXTRA">Inputs!$E$2</definedName></definedNames>'))
        for label, data in (("added cell", add), ("new displayed row", newrow), ("duplicate address", dup), ("cell without address", noaddr), ("row without number", norow), ("cell outside its row", wrongrow),
                            ("missing protected cell", missing), ("sheet-scoped shadow", shadow), ("duplicate defined name", dupname), ("added defined name", addname)):
            with self.subTest(label):
                out = self.refused(data); self.assertIn(out[0], ("RAISED", "STATE")); self.assertTrue(out[0] == "RAISED" or out[1] == "REFUSED", (label, out))


class F0905FormatsAndVisibility(ExcelBase):
    def numfmt(self, data, code):
        """Add a custom number format and point the editable style (cellXfs 2) at it."""
        def fn(x):
            x = x.replace("<fonts", f'<numFmts count="1"><numFmt numFmtId="164" formatCode="{code}"/></numFmts><fonts', 1)
            return re.sub(r'(<cellXfs count="3">(?:<xf [^>]*?/>|<xf [^>]*?>.*?</xf>){2})<xf numFmtId="4"', r'\1<xf numFmtId="164"', x, count=1, flags=re.S)
        return rezip(data, "xl/styles.xml", fn)

    def test_percent_date_currency_and_scaling_formats_refuse(self):
        for label, code in (("percent", "0.00%"), ("date", "yyyy-mm-dd"), ("currency only in the format", "[$CAD] #,##0.00"), ("scaling", "#,##0,"), ("hidden ;;;", ";;;")):
            with self.subTest(label):
                r = self.inspect(self.numfmt(self.edit12, code)); self.assertEqual(r["state"], "REFUSED"); self.assertIn("WB_FORMAT_CHANGED", [p["code"] for p in r["problems"]])
        builtin_pct = rezip(self.edit12, "xl/styles.xml", lambda x: x.replace('<xf numFmtId="4" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyProtection="1">', '<xf numFmtId="9" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyProtection="1">'))
        self.assertIn("WB_FORMAT_CHANGED", [p["code"] for p in self.inspect(builtin_pct)["problems"]])

    def test_hidden_rows_columns_sheets_and_layout_refuse(self):
        s1 = SHEET["Inputs"]
        cases = {"hidden row": rezip(self.noedit, s1, lambda x: x.replace('<row r="3" ', '<row r="3" hidden="1" ', 1)),
                 "zero-height row": rezip(self.noedit, s1, lambda x: x.replace('<row r="3" ', '<row r="3" customHeight="1" ht="0" ', 1)),
                 "hidden column": rezip(self.noedit, s1, lambda x: x.replace("<sheetData>", '<cols><col min="1" max="1" width="8" hidden="1" customWidth="1"/></cols><sheetData>', 1)),
                 "zero-width column": rezip(self.noedit, s1, lambda x: x.replace("<sheetData>", '<cols><col min="5" max="5" width="0" customWidth="1"/></cols><sheetData>', 1)),
                 "Result sheet hidden": rezip(self.noedit, "xl/workbook.xml", lambda x: x.replace('<sheet name="Result" sheetId="2"', '<sheet name="Result" sheetId="2" state="hidden"', 1)),
                 "_template unhidden": rezip(self.noedit, "xl/workbook.xml", lambda x: x.replace(' state="hidden"', "", 1)),
                 "sheets reordered": rezip(self.noedit, "xl/workbook.xml", lambda x: x.replace('<sheet name="Inputs" sheetId="1" r:id="rId1"/><sheet name="Result" sheetId="2" r:id="rId2"/>', '<sheet name="Result" sheetId="2" r:id="rId2"/><sheet name="Inputs" sheetId="1" r:id="rId1"/>')),
                 "merged contract cells": rezip(self.noedit, s1, lambda x: x.replace("</sheetData>", '</sheetData><mergeCells count="1"><mergeCell ref="A3:B3"/></mergeCells>', 1)),
                 "conditional format": rezip(self.noedit, s1, lambda x: x.replace("<sheetProtection", '<conditionalFormatting sqref="E2"><cfRule type="cellIs" dxfId="0" priority="1" operator="greaterThan"><formula>0</formula></cfRule></conditionalFormatting><sheetProtection', 1)),
                 "zeros hidden": rezip(self.noedit, s1, lambda x: x.replace('<sheetView workbookViewId="0"/>', '<sheetView showZeros="0" workbookViewId="0"/>', 1)),
                 "date1904": rezip(self.noedit, "xl/workbook.xml", lambda x: x.replace("<workbookPr/>", '<workbookPr date1904="1"/>', 1)),
                 "unknown sheet element": rezip(self.noedit, s1, lambda x: x.replace("<sheetProtection", "<sparkle/><sheetProtection", 1))}
        for label, data in cases.items():
            with self.subTest(label):
                out = self.refused(data); self.assertTrue(out[0] == "RAISED" or out[1] == "REFUSED", (label, out))


class F0906MutationSweep(ExcelBase):
    def test_every_protected_cell_in_four_modes_on_both_bases(self):
        tp = WB.trusted_projection(self.d, self.ex["body"])[0]; editable = {a["cell"] for a in self.ex["body"]["allowlist"]}
        protected = [k for k in tp["cells"] if k not in editable]; rows = []
        for base_name, base in (("no_edit", self.noedit), ("edit12", self.edit12)):
            for key in protected:
                for mode in ("VALUE", "TYPE", "FORMULA", "DELETE"):
                    out = self.refused(mutate(base, key, mode)); rows.append((base_name, key, mode, out))
        self.assertEqual(len(rows), 2 * len(protected) * 4); self.assertGreaterEqual(len(protected), 25)
        bad = [r for r in rows if not (r[3][0] == "RAISED" or r[3][1] == "REFUSED")]
        self.assertEqual(bad, [])


class F0907OldExports(ExcelBase):
    def test_old_export_is_rebuilt_only_from_verified_original_bytes(self):
        self.assertNotIn("projection", self.ex["body"])                                    # the fixture is an R03-16B (/1) record
        self.assertEqual(self.inspect(self.noedit)["state"], "NO_EDIT")
        self.assertEqual(self.inspect(self.edit12)["state"], "REFUSED")
        self.assertIn("WB_REEXPORT_REQUIRED", [p["code"] for p in self.inspect(self.edit12)["problems"]])
        f = self.folder / FX["exports"][self.EXPORT]["export_file"]; f.write_bytes(f.read_bytes() + b"\0")
        r = self.inspect(self.edit12); self.assertEqual(r["state"], "REFUSED"); self.assertEqual([p["code"] for p in r["problems"]], ["WB_REEXPORT_REQUIRED"])
        f.unlink(); self.assertEqual([p["code"] for p in self.inspect(self.edit12)["problems"]], ["WB_REEXPORT_REQUIRED"])


class F0908SaveBindsBytes(ExcelBase):
    def setUp(self):
        super().setUp(); self.fresh_literal_export()

    def test_different_bytes_or_dependencies_need_a_new_preview(self):
        r = self.inspect(self.edit12); benign = rezip(self.edit12, "docProps/app.xml", lambda x: x, comment=b"benign")       # same members, different ZIP bytes
        self.assertNotEqual(WB._sha(benign), r["sha256"])
        n0 = len(self.st.records())
        with self.assertRaises(DeltaRefusal) as cm:
            WB.save(self.d, r, r["preview_id"], project=self.proj["id"], data=benign)
        self.assertEqual(cm.exception.code, "WB_STALE"); self.assertEqual(len(self.st.records()), n0)
        bad = cell_sub(self.edit12, SHEET["Inputs"], "C3", '<c r="C3" t="inlineStr"><is><t>2027-01-04</t></is></c>')
        with self.assertRaises(DeltaRefusal):
            WB.save(self.d, dict(r, _staged_bytes=bad), r["preview_id"], project=self.proj["id"])         # swapped staged bytes
        self.assertEqual(len(self.st.records()), n0)
        b = self.st.get(self.plan["id"]); self.st.save("FUNDING_PLAN", dict(b["body"], label="changed"), parent=b, name=b["name"])
        with self.assertRaises(DeltaRefusal) as cm:
            WB.save(self.d, r, r["preview_id"], project=self.proj["id"])
        self.assertEqual(cm.exception.code, "WB_NOT_SAVABLE"); self.assertEqual(len(self.st.records()), n0 + 1)   # only the plan edit itself

    def test_the_exact_previewed_bytes_save_once(self):
        r = self.inspect(self.edit12); res = WB.save(self.d, r, r["preview_id"], project=self.proj["id"]); self.assertEqual(res["state"], "SAVED")
        r2 = self.inspect(self.edit12); self.assertEqual(WB.save(self.d, r2, r2["preview_id"], project=self.proj["id"])["state"], "ALREADY_SAVED")


class F1101To1106Lifecycle(ExcelBase):
    def test_no_edit_genuine_return_writes_nothing_and_keeps_the_export_open(self):
        n0 = len(self.st.records()); r = self.inspect(self.noedit); self.assertEqual(r["state"], "NO_EDIT")
        with self.assertRaises(DeltaRefusal):
            WB.save(self.d, r, "", project=self.proj["id"])
        self.assertEqual(len(self.st.records()), n0); self.assertEqual(WB._find_export(self.d, self.EXPORT)["body"]["state"], "OPEN")

    def test_first_edit_consumes_and_benign_rewrite_returns_the_same_child_with_both_digests(self):
        self.fresh_literal_export()
        r = self.inspect(self.edit12); a = WB.save(self.d, r, r["preview_id"], project=self.proj["id"])
        ex = WB._find_export(self.d, self.EXPORT); self.assertEqual(ex["body"]["state"], "CONSUMED")
        benign = rezip(self.edit12, "docProps/app.xml", lambda x: x, comment=b"benign"); r2 = self.inspect(benign); b = WB.save(self.d, r2, r2["preview_id"], project=self.proj["id"])
        self.assertEqual(b["child"], a["child"]); self.assertEqual(sorted(WB._find_export(self.d, self.EXPORT)["body"]["consumed"]["input_digests"]), sorted({r["sha256"], r2["sha256"]}))
        other = cell_sub(self.edit12, SHEET["Inputs"], "E3", f'<c r="E3"{style_of(self.edit12, SHEET["Inputs"], "E3")}><v>13</v></c>'); r3 = self.inspect(other)
        with self.assertRaises(DeltaRefusal) as cm:
            WB.save(self.d, r3, r3["preview_id"], project=self.proj["id"])
        self.assertEqual(cm.exception.code, "EXPORT_ALREADY_CONSUMED")
        self.assertEqual(len([x for x in self.st.records("FUNDING_PLAN") if (x["body"].get("derived_from") or {}).get("workbook_return")]), 1)

    def test_package_level_hazards_still_refuse(self):
        for label, data in (("macro", rezip(self.noedit, "[Content_Types].xml", lambda x: x.replace("</Types>", '<Override PartName="/xl/vbaProject.bin" ContentType="application/vnd.ms-office.vbaProject"/></Types>'))),
                            ("external relationship", rezip(self.noedit, "xl/_rels/workbook.xml.rels", lambda x: x.replace("</Relationships>", '<Relationship Id="rX" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/externalLink" Target="http://example.invalid/x" TargetMode="External"/></Relationships>'))),
                            ("connection", rezip(self.noedit, "[Content_Types].xml", lambda x: x.replace("</Types>", '<Override PartName="/xl/connections.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.connections+xml"/></Types>')))):
            with self.subTest(label):
                with self.assertRaises(DeltaRefusal):
                    self.inspect(data)


AUDIT_CHILD = textwrap.dedent('''
    import sys, json, pathlib
    sys.path.insert(0, sys.argv[3])
    events = []
    root, py = sys.argv[1], sys.argv[3]
    allowed = (root, sys.prefix, sys.base_prefix, py) + tuple(p for p in sys.path if p)
    import tempfile
    job_dirs = tempfile.gettempdir().rstrip("/") + "/yuclaw-iso-"           # R03-48 wp: the broker's private job directories
    confined = []
    def hook(ev, args):
        if ev == "subprocess.Popen" and any(str(a).endswith("/v9/delta/iso_boot.py") for a in (args[1] or [])):
            confined.append(ev); return                                          # R03-48 wp: the confined reader, started by design
        if ev in ("subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.fork", "pty.spawn"):
            events.append(["PROCESS", ev])
        elif ev in ("socket.connect", "socket.getaddrinfo", "urllib.Request"):
            events.append(["NETWORK", ev])
        elif ev == "open" and isinstance(args[0], (str, bytes, pathlib.Path)):
            p = str(args[0] if not isinstance(args[0], bytes) else args[0].decode())
            if p.startswith("/") and not any(p.startswith(a) for a in allowed) and not p.startswith(("/dev/urandom", "/proc/self", "/etc/localtime", "/usr/share/zoneinfo", job_dirs, "/dev/null")):          # /dev/null: the confined reader's stdin
                events.append(["OUTSIDE_ROOT_READ", p])
    from v9.delta import desk as K, wbfund as WB
    sys.addaudithook(hook)
    data = pathlib.Path(sys.argv[2]).read_bytes()
    r = WB.inspect(K.Desk(pathlib.Path(root)), data, "returned.xlsx", project=sys.argv[4])
    out = {"state": r["state"], "events": events, "confined_reader_starts": len(confined)}
    if r["state"] == "PREVIEW":
        s = WB.save(K.Desk(pathlib.Path(root)), r, r["preview_id"], project=sys.argv[4]); out["save"] = s["state"]
    out["events"] = list(events); n = len(events)
    try:
        open("/etc/hostname").close()                                                    # positive control: the hook must see this
    except OSError:
        pass
    out["control_detected"] = events[n:] == [["OUTSIDE_ROOT_READ", "/etc/hostname"]]
    print(json.dumps(out))
''')


class F1107NoProcessNoOutsideRead(ExcelBase):
    def test_independent_audit_hook_sees_no_process_network_or_outside_root_read(self):
        """Instrumentation independent of the intake: CPython audit events in a separate interpreter."""
        import v9
        self.fresh_literal_export()
        (pathlib.Path(self.tmp.name) / "DESK.json").write_text("{}")
        f = pathlib.Path(self.tmp.name) / "inbox_copy.xlsx"; f.write_bytes(self.edit12)
        r = subprocess.run([sys.executable, "-c", AUDIT_CHILD, self.tmp.name, str(f), str(pathlib.Path(v9.__file__).parents[1]), self.proj["id"]], capture_output=True, text=True,
                           env={"PYTHONPATH": str(pathlib.Path(v9.__file__).parents[1]), "PATH": "/usr/bin:/bin"}, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:]); out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["state"], "PREVIEW"); self.assertEqual(out["save"], "SAVED"); self.assertEqual(out["events"], []); self.assertTrue(out["control_detected"])
        self.assertGreaterEqual(out["confined_reader_starts"], 1)                 # R03-48 wp: the workbook was read by the confined reader, not here


class LegacyRouteDefaultDeny(unittest.TestCase):
    """wb_return (R03-13 template 1): the Stage A TPL_ID analogue and other protected labels now block."""
    def test_template_identity_entity_unit_and_label_changes_block(self):
        from openpyxl import load_workbook
        from v9.delta import desk as K, paycal as PC, practice as PR, wb_return as WR
        with tempfile.TemporaryDirectory() as t:
            o = PR.init(pathlib.Path(t) / "fictional"); d = K.Desk(o["desk"]); p = P.create(d, name="legacy", question="q"); sc = PC.save(d, PR.calendar_period_payment())
            p = P.add_member(d, p, {"kind": "SCHEDULE", "id": sc["id"], "rev": sc["revision"]}); p = P.add_member(d, p, {"kind": "QUESTION", "id": "ZZNR-T1", "rev": 1})
            ex = WR.export(d, p, "ZZNR-T1", 1, sc, {"IN_OC_2027": {"item": "receipt", "field": "amount"}}); data = (pathlib.Path(d.root) / "workbooks/exports" / ex["body"]["file"]).read_bytes()
            self.assertIn("projection", ex["body"])
            def edit(fn):
                wb = load_workbook(io.BytesIO(data)); fn(wb); bio = io.BytesIO(); wb.save(bio); return WR.inspect(d, bio.getvalue(), "r.xlsx")
            def nm(wb, n):
                sh, ref = list(wb.defined_names[n].destinations)[0]; return wb[sh], ref.replace("$", "")
            ok = edit(lambda wb: nm(wb, "IN_OC_2027")[0].__setitem__(nm(wb, "IN_OC_2027")[1], 60)); self.assertFalse(ok["blocking"], ok["blocking_codes"]); outcomes, previewed = {}, {}
            for label, fn in (("TPL_ID", lambda wb: nm(wb, "TPL_ID")[0].__setitem__(nm(wb, "TPL_ID")[1], "COUNTERFEIT_TEMPLATE")), ("ENTITY", lambda wb: nm(wb, "ENTITY")[0].__setitem__(nm(wb, "ENTITY")[1], "OTHER")),
                              ("a label", lambda wb: wb["Inputs"].__setitem__("A1", "changed title")), ("a new cell", lambda wb: wb["Inputs"].__setitem__("Z40", 5))):
                r = edit(fn); outcomes[label] = r["blocking"]
                try:
                    WR.preview_scenario(d, r, ["IN_OC_2027"]); previewed[label] = True
                except DeltaRefusal:
                    previewed[label] = False
            self.assertEqual(outcomes, {k: True for k in outcomes}, "every protected change must block (one assertion, no subtests, so a seeded defect is visible)")
            self.assertEqual(previewed, {k: False for k in previewed})


if __name__ == "__main__":
    unittest.main()
