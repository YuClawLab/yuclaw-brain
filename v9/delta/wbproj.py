"""Trusted semantic projection of a template workbook (V10 R03-16B-FIX: F09.01-F09.08). Shared by the funding-workbook route
(wbfund) and the legacy returned-workbook route (wb_return). Default deny: every cell outside the export's explicit editable
allowlist is protected, on every sheet, and a difference that this module cannot classify as one of the documented harmless
rewrites is a refusal. Standard library only (zipfile members already opened by wbfund.safe_open; xml.etree); nothing is run,
fetched or resolved.

Projection (computed from the exact bytes this product wrote at export, stored in the export record with the byte digest):
  workbook  sheet names, order and state (absent = visible); date1904; defined names (name, scope, hidden, reference with only
            quotes around a plain sheet name removed); duplicate names in one scope and a sheet-scoped name shadowing a
            workbook-scoped name refuse; external references / pivot caches / web-publish objects / custom workbook views refuse.
  cells     every non-empty cell, by its explicit address (a row or cell without `r`, a malformed or mismatched address, or a
            duplicate address refuses as ambiguous): TEXT (shared, inline or rich runs joined; phonetic runs excluded; whitespace
            exact), NUMBER (exact Decimal of the OOXML text; canonical fixed point, so 5 = 5.0 = 5E0 and 1E+2 = 100; never a
            float), BOOL, ERROR, DATE_TEXT; the frozen formula text when present (its cached result is EXCLUDED: untrusted); the
            resolved display style (number-format CODE with built-in ids resolved, font colour, fill pattern and colour).
            A cell with neither a value nor a formula is not projected (an empty styled cell an application may add).
  layout    per sheet: hidden or zero-size rows/columns, merged ranges, conditional formats, data validations, hyperlinks,
            auto-filter, custom sheet views, what-if scenarios, consolidation, smart tags, custom properties, drawings,
            pictures, OLE objects, controls, tables, web-publish items, a sheet extLst and sheetView showZeros.
  ignored   (cosmetic, documented): sheetPr, dimension, other sheetView settings and selection, column widths and row heights
            other than zero, sheetFormatPr, sheetCalcPr, sheet/workbook protection (an editing aid, never trust), protected
            ranges, print options, margins, page setup, header/footer, page breaks, ignoredErrors, phoneticPr, cell watches,
            sort state; workbook fileVersion, fileSharing, workbookPr other than date1904, bookViews, calcPr, calcChain,
            revision pointers, the workbook extLst and markup-compatibility blocks (never read into any record); docProps.
  unknown   any other main-namespace sheet element refuses."""
from __future__ import annotations

import re
from decimal import Decimal as D, InvalidOperation

from v9.delta import workspace as w
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.workbook-projection/1"
M = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
RNS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
q = lambda t: f"{{{M}}}{t}"
BUILTIN_FORMATS = {0: "General", 1: "0", 2: "0.00", 3: "#,##0", 4: "#,##0.00", 9: "0%", 10: "0.00%", 11: "0.00E+00", 12: "# ?/?", 13: "# ??/??", 14: "mm-dd-yy", 15: "d-mmm-yy", 16: "d-mmm",
                   17: "mmm-yy", 18: "h:mm AM/PM", 19: "h:mm:ss AM/PM", 20: "h:mm", 21: "h:mm:ss", 22: "m/d/yy h:mm", 37: "#,##0 ;(#,##0)", 38: "#,##0 ;[Red](#,##0)", 39: "#,##0.00;(#,##0.00)",
                   40: "#,##0.00;[Red](#,##0.00)", 45: "mm:ss", 46: "[h]:mm:ss", 47: "mmss.0", 48: "##0.0E+0", 49: "@"}
SHEET_IGNORED = {"sheetPr", "dimension", "sheetFormatPr", "sheetCalcPr", "sheetProtection", "protectedRanges", "printOptions", "pageMargins", "pageSetup", "headerFooter", "rowBreaks", "colBreaks",
                 "ignoredErrors", "phoneticPr", "cellWatches", "sortState"}
SHEET_HANDLED = {"sheetViews", "cols", "sheetData", "mergeCells"}
SHEET_PROJECTED_PRESENCE = {"conditionalFormatting", "dataValidations", "hyperlinks", "autoFilter", "customSheetViews", "scenarios", "dataConsolidate", "smartTags", "customProperties", "drawing",
                            "legacyDrawing", "legacyDrawingHF", "drawingHF", "picture", "oleObjects", "controls", "webPublishItems", "tableParts", "extLst"}
WORKBOOK_REFUSED = {"externalReferences", "pivotCaches", "webPublishObjects", "customWorkbookViews"}
_ADDR = re.compile(r"^([A-Z]{1,3})([1-9][0-9]{0,6})$")


class Ambiguous(Exception):
    def __init__(self, code, detail):
        super().__init__(detail); self.code = code; self.detail = detail


def number(text: str) -> str:
    """Canonical exact decimal text of an OOXML number (never through binary float)."""
    t = (text or "").strip()
    if not re.match(r"^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$", t, re.ASCII):
        raise Ambiguous("WB_NUMBER", f"{text!r} is not an OOXML number")
    try:
        d = D(t)
    except InvalidOperation:
        raise Ambiguous("WB_NUMBER", f"{text!r} is not an OOXML number") from None
    if not d.is_finite():
        raise Ambiguous("WB_NUMBER", f"{text!r} is not finite")
    if d == 0:
        return "0"
    return format(d.normalize(), "f")


def _text(el) -> str:
    """Exact text of a shared/inline string item: plain <t> or rich-text runs; phonetic runs (<rPh>) are excluded."""
    out = []
    for ch in el:
        if ch.tag == q("t"):
            out.append(ch.text or "")
        elif ch.tag == q("r"):
            out.extend(t.text or "" for t in ch.findall(q("t")))
    return "".join(out)


def col_index(letters: str) -> int:
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - 64)
    return n


def _norm_ref(t: str) -> str:
    return re.sub(r"'([A-Za-z_][A-Za-z0-9_]*)'!", r"\1!", (t or "").strip())


def _norm_formula(t: str) -> str:
    return _norm_ref((t or "").lstrip("="))


def _styles(parts, xml):
    b = parts.get("xl/styles.xml")
    if not b:
        return {"xfs": [], "codes": {}, "fonts": [], "fills": []}
    x = xml(b, "styles.xml"); codes = {}
    nf = x.find(q("numFmts"))
    for f in (nf if nf is not None else []):
        codes[int(f.get("numFmtId"))] = f.get("formatCode")
    def color(el):
        if el is None:
            return None
        return ";".join(f"{k}={el.get(k)}" for k in ("rgb", "theme", "indexed", "auto", "tint") if el.get(k) is not None) or None
    fonts = [color(f.find(q("color"))) for f in (x.find(q("fonts")) if x.find(q("fonts")) is not None else [])]
    fills = []
    for f in (x.find(q("fills")) if x.find(q("fills")) is not None else []):
        pf = f.find(q("patternFill"))
        fills.append("none" if pf is None or (pf.get("patternType") or "none") == "none" else f'{pf.get("patternType")}:{color(pf.find(q("fgColor")))}')
    xfs = []
    cx = x.find(q("cellXfs"))
    for xf in (cx if cx is not None else []):
        xfs.append({"numFmtId": int(xf.get("numFmtId") or 0), "fontId": int(xf.get("fontId") or 0), "fillId": int(xf.get("fillId") or 0)})
    return {"xfs": xfs, "codes": codes, "fonts": fonts, "fills": fills}


def _style(st, s):
    if s is None:
        s = 0
    if not st["xfs"]:
        return {"fmt": "General", "font": None, "fill": "none"}
    if s >= len(st["xfs"]):
        raise Ambiguous("WB_STYLE", f"style index {s} does not exist")
    xf = st["xfs"][s]; fid = xf["numFmtId"]
    code = st["codes"].get(fid) or BUILTIN_FORMATS.get(fid) or f"BUILTIN:{fid}"
    font = st["fonts"][xf["fontId"]] if xf["fontId"] < len(st["fonts"]) else None
    fill = st["fills"][xf["fillId"]] if xf["fillId"] < len(st["fills"]) else "none"
    return {"fmt": code, "font": font, "fill": fill}


def project(parts: dict, xml) -> dict:
    """The projection of already safe-opened members (`xml` is the bounded parser of wbfund). Raises Ambiguous for
    ambiguous/duplicate addresses, unknown elements and malformed numbers."""
    wbx = xml(parts["xl/workbook.xml"], "workbook.xml"); rels = xml(parts["xl/_rels/workbook.xml.rels"], "workbook.xml.rels")
    rid = {r.get("Id"): r.get("Target") for r in rels}
    for ch in wbx:
        local = ch.tag.split("}")[-1]
        if ch.tag.startswith("{" + M) and local in WORKBOOK_REFUSED:
            raise Ambiguous("WB_FORBIDDEN", f"workbook element {local} is refused")
    sheets, seen_names = [], set()
    se = wbx.find(q("sheets"))
    for s in (se if se is not None else []):
        nm = s.get("name")
        if nm is None or nm in seen_names:
            raise Ambiguous("WB_STRUCTURE", f"duplicate or missing sheet name {nm!r}")
        seen_names.add(nm)
        tgt = (rid.get(s.get(f"{{{RNS}}}id")) or "").lstrip("/")
        sheets.append({"name": nm, "state": s.get("state") or "visible", "path": tgt if tgt.startswith("xl/") else "xl/" + tgt})
    pr = wbx.find(q("workbookPr")); d1904 = (pr.get("date1904") if pr is not None else None) in ("1", "true")
    names, keys = [], set()
    dns = wbx.find(q("definedNames"))
    for x in (dns if dns is not None else []):
        lsid = x.get("localSheetId"); scope = None
        if lsid is not None:
            try:
                scope = sheets[int(lsid)]["name"]
            except (ValueError, IndexError):
                raise Ambiguous("WB_STRUCTURE", f"defined name {x.get('name')!r} has an invalid sheet scope {lsid!r}") from None
        k = (x.get("name"), scope)
        if k in keys:
            raise Ambiguous("WB_STRUCTURE", f"defined name {x.get('name')!r} is duplicated in one scope")
        keys.add(k); names.append({"name": x.get("name"), "scope": scope, "hidden": x.get("hidden") in ("1", "true"), "ref": _norm_ref(x.text or "")})
    glob = {n["name"] for n in names if n["scope"] is None}
    shadow = sorted(n["name"] + "@" + n["scope"] for n in names if n["scope"] is not None and n["name"] in glob)
    sst = []
    if parts.get("xl/sharedStrings.xml"):
        sst = [_text(si) for si in xml(parts["xl/sharedStrings.xml"], "sharedStrings.xml").findall(q("si"))]
    st = _styles(parts, xml)
    cells, layout = {}, {}
    for s in sheets:
        if s["path"] not in parts:
            raise Ambiguous("WB_STRUCTURE", f"sheet part {s['path']} is missing")
        x = xml(parts[s["path"]], s["path"]); lay = {"hidden_rows": [], "hidden_cols": [], "merged": [], "present": {}, "show_zeros": True}
        for ch in x:
            local = ch.tag.split("}")[-1]
            if not ch.tag.startswith("{" + M):
                raise Ambiguous("WB_STRUCTURE", f"{s['name']}: an unrecognised element {ch.tag} (refused by default)")
            if local in SHEET_IGNORED:
                continue
            if local in SHEET_PROJECTED_PRESENCE:
                lay["present"].setdefault(local, []).append(w.digest(_canon_el(ch)))
                continue
            if local not in SHEET_HANDLED:
                raise Ambiguous("WB_STRUCTURE", f"{s['name']}: an unrecognised element {local} (refused by default)")
        sv = x.find(q("sheetViews"))
        for v in (sv if sv is not None else []):
            if v.get("showZeros") in ("0", "false"):
                lay["show_zeros"] = False
        cols = x.find(q("cols"))
        for c in (cols if cols is not None else []):
            try:
                lo, hi = int(c.get("min")), int(c.get("max")); width = c.get("width")
            except (TypeError, ValueError):
                raise Ambiguous("WB_STRUCTURE", f"{s['name']}: a column range without bounds") from None
            if c.get("hidden") in ("1", "true") or (width is not None and D(width) == 0):
                lay["hidden_cols"].append([lo, hi])
        mc = x.find(q("mergeCells"))
        lay["merged"] = sorted(m.get("ref") for m in (mc if mc is not None else []))
        sd = x.find(q("sheetData")); seen = set()
        for row in (sd if sd is not None else []):
            rr = row.get("r")
            if rr is None or not rr.isdigit():
                raise Ambiguous("WB_AMBIGUOUS", f"{s['name']}: a row without an explicit number")
            if row.get("hidden") in ("1", "true") or (row.get("customHeight") in ("1", "true") and row.get("ht") is not None and D(row.get("ht")) == 0):
                lay["hidden_rows"].append(int(rr))
            for c in row:
                if c.tag != q("c"):
                    raise Ambiguous("WB_STRUCTURE", f"{s['name']}!row {rr}: unexpected element {c.tag}")
                a = c.get("r"); m = _ADDR.match(a or "")
                if not m or m.group(2) != rr:
                    raise Ambiguous("WB_AMBIGUOUS", f"{s['name']}: cell address {a!r} is missing or not in row {rr}")
                key = f"{s['name']}!{a}"
                if key in seen:
                    raise Ambiguous("WB_AMBIGUOUS", f"{key} appears twice")
                seen.add(key)
                cell = _cell(c, sst, s["name"], a)
                if cell is None:
                    continue                                                            # empty styled cell: not projected (documented)
                si = c.get("s")
                try:
                    cell.update(_style(st, int(si) if si is not None else 0))
                except ValueError:
                    raise Ambiguous("WB_STYLE", f"{key}: style index {si!r} is not a number") from None
                cells[key] = cell
        layout[s["name"]] = lay
    proj = {"schema": SCHEMA, "sheets": [{"name": s["name"], "state": s["state"]} for s in sheets], "date1904": d1904, "names": sorted(names, key=lambda n: (n["name"], n["scope"] or "")),
            "shadowed_names": shadow, "cells": dict(sorted(cells.items())), "layout": layout}
    proj["digest"] = w.digest({k: v for k, v in proj.items() if k != "digest"})
    return proj


def _canon_el(el):
    return {"tag": el.tag, "attrib": dict(sorted(el.attrib.items())), "text": (el.text or "").strip(), "children": [_canon_el(c) for c in el]}


def _cell(c, sst, sheet, a):
    t = c.get("t") or "n"; f = c.find(q("f")); v = c.find(q("v")); is_ = c.find(q("is"))
    if f is not None:
        kind = f.get("t") or "normal"
        if kind == "shared" and not (f.text or "").strip():
            return {"type": "FORMULA", "formula": f"SHARED_REFERENCE:{f.get('si')}"}                # never equal to a frozen formula: refuses
        return {"type": "FORMULA", "formula": ("ARRAY:" if kind == "array" else "") + _norm_formula(f.text or "")}
    if t == "s":
        if v is None or not (v.text or "").strip().isdigit() or int(v.text) >= len(sst):
            raise Ambiguous("WB_AMBIGUOUS", f"{sheet}!{a}: shared-string index {getattr(v, 'text', None)!r} does not resolve")
        return {"type": "TEXT", "value": sst[int(v.text)]}
    if t == "inlineStr":
        return {"type": "TEXT", "value": _text(is_) if is_ is not None else ""}
    if t == "str":
        return {"type": "TEXT", "value": v.text or ""} if v is not None else None
    if v is None or v.text is None:
        return None
    if t == "b":
        return {"type": "BOOL", "value": v.text.strip()}
    if t == "e":
        return {"type": "ERROR", "value": v.text.strip()}
    if t == "d":
        return {"type": "DATE_TEXT", "value": v.text.strip()}
    if t == "n":
        return {"type": "NUMBER", "value": number(v.text)}
    raise Ambiguous("WB_AMBIGUOUS", f"{sheet}!{a}: unknown cell type {t!r}")


def compare(trusted: dict, got: dict, editable: set) -> list:
    """[(code, detail)] differences that are refusals. Editable cells are compared on style only (their value is the caller's)."""
    out = []
    if got["sheets"] != trusted["sheets"]:
        out.append(("WB_STRUCTURE", f"sheet names, order or visibility changed: {[(s['name'], s['state']) for s in got['sheets']]}"))
    if got["date1904"] != trusted["date1904"]:
        out.append(("WB_DATE_SYSTEM", "the 1904 date system flag changed (refused even if displayed dates look unchanged)"))
    if got["names"] != trusted["names"]:
        a = {(n["name"], n["scope"]): n for n in trusted["names"]}; b = {(n["name"], n["scope"]): n for n in got["names"]}
        diff = sorted({f"{k[0]}{'@' + k[1] if k[1] else ''}" for k in set(a) | set(b) if a.get(k) != b.get(k)})
        out.append(("WB_NAMES", f"defined names changed: {diff[:6]}"))
    if got["shadowed_names"]:
        out.append(("WB_NAME_SHADOW", f"a sheet-scoped name shadows a workbook name: {got['shadowed_names'][:4]}"))
    tc, gc = trusted["cells"], got["cells"]
    for k in sorted(set(tc) | set(gc)):
        a, b = tc.get(k), gc.get(k)
        if k in editable:
            if a is None or b is None:
                out.append(("WB_CELL_MISSING" if b is None else "WB_CELL_ADDED", f"{k}: the editable cell is missing"))
            elif (a["fmt"], a["font"], a["fill"]) != (b["fmt"], b["font"], b["fill"]):
                out.append(("WB_FORMAT_CHANGED", f"{k}: display format {b['fmt']!r} is not the exported {a['fmt']!r} (a percent, date, currency or scaling format changes what the number means)"))
            continue
        if a is None:
            out.append(("WB_CELL_ADDED", f"{k}: a new value or formula outside the editable cells ({b.get('value', b.get('formula'))!r})"))
        elif b is None:
            if a["type"] == "TEXT" and a.get("value") == "":
                continue                                                        # R03-43 xw (R0343-XP-01): exported as an empty text cell; a spreadsheet application may drop it on save (LibreOffice does): absent = the blank exported
            out.append(("WB_CELL_MISSING", f"{k}: a protected cell is missing"))
        elif a["type"] == "FORMULA" or b["type"] == "FORMULA":
            if a != b:
                out.append(("WB_FORMULA_CHANGED", f"{k}: the protected formula is not the exported one ({b.get('formula', b.get('value'))!r})" if a["type"] == "FORMULA" else f"{k}: a protected input now holds a formula"))
        elif (a["type"], a.get("value")) != (b["type"], b.get("value")):
            out.append(("WB_PROTECTED_CHANGED", f"{k}: protected {a['type'].lower()} {a.get('value')!r} became {b['type'].lower()} {b.get('value')!r}"))
        elif (a["fmt"], a["font"], a["fill"]) != (b["fmt"], b["font"], b["fill"]):
            out.append(("WB_FORMAT_CHANGED", f"{k}: the protected cell's display changed ({b['fmt']!r}, font {b['font']!r}, fill {b['fill']!r})"))
    for sh in sorted(set(trusted["layout"]) | set(got["layout"])):
        a, b = trusted["layout"].get(sh), got["layout"].get(sh)
        if a is None or b is None:
            continue                                                            # covered by the sheet list
        for fld in ("hidden_rows", "hidden_cols", "merged", "present", "show_zeros"):
            if a[fld] != b[fld]:
                out.append(("WB_LAYOUT_CHANGED", f"{sh}: {fld.replace('_', ' ')} changed ({b[fld] if fld != 'present' else sorted(b[fld])})"))
    return out
