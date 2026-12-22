"""R03-52 xw (worker, Claude; developer evidence, not independent, not native): trace the formula graph of a funding-workbook FX export
from the editable named input to Result!B1, reading ONLY the xlsx package XML (zipfile + ElementTree; no spreadsheet library, no product
import), so the trace does not share code with the writer.

For each defined name the trace gives its target, the target cell's kind (formula / number / text) and content; for every formula it lists
the names it references (recursively, cycle-checked). For each converted row of the FX sheet it reads the row's item, currency (col C), the
stated rate text (col D) and the plan-unit cell (col L), finds the input row on the Inputs sheet (col A = item; D = currency, E = unit) and
checks that a live literal equals (input unit scale x 1 / rate) / plan scale computed here with Fraction from the rate and unit TEXT.

usage: python3 -I r0352_wb_fx_trace.py WORKBOOK.xlsx [OUT.json]"""
import io
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from decimal import Decimal as D
from fractions import Fraction as F

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main", "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
SCALES = {"": 1, "thousands": 1000, "millions": 10 ** 6, "billions": 10 ** 9}
FUNCS = {"IF", "MAX", "ABS", "ROUND", "MIN", "SUM"}


def load(data: bytes) -> dict:
    z = zipfile.ZipFile(io.BytesIO(data)); wb = ET.fromstring(z.read("xl/workbook.xml")); rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    tgt = {r.get("Id"): r.get("Target") for r in rels}
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", NS):
            shared.append("".join(t.text or "" for t in si.iter(f"{{{NS['m']}}}t")))
    sheets = {}
    for s in wb.find("m:sheets", NS):
        t = tgt[s.get(f"{{{NS['r']}}}id")].lstrip("/"); t = t if t.startswith("xl/") else "xl/" + t
        cells = {}
        for c in ET.fromstring(z.read(t)).iter(f"{{{NS['m']}}}c"):
            f = c.find("m:f", NS); v = c.find("m:v", NS); is_ = c.find("m:is", NS); typ = c.get("t") or "n"
            if f is not None:
                cells[c.get("r")] = {"kind": "formula", "formula": f.text or "", "cached": v.text if v is not None else None}
            elif typ == "s" and v is not None:
                cells[c.get("r")] = {"kind": "text", "value": shared[int(v.text)]}
            elif typ == "inlineStr" and is_ is not None:
                cells[c.get("r")] = {"kind": "text", "value": "".join(t.text or "" for t in is_.iter(f"{{{NS['m']}}}t"))}
            elif v is not None:
                cells[c.get("r")] = {"kind": "number" if typ == "n" else typ, "value": v.text}
        sheets[s.get("name")] = cells
    names = {}
    dn = wb.find("m:definedNames", NS)
    for n in (dn if dn is not None else []):
        names[n.get("name")] = n.text
    return {"sheets": sheets, "names": names}


def target(book, name):
    m = re.fullmatch(r"'?([^'!]+)'?!\$?([A-Z]+)\$?(\d+)", book["names"].get(name) or "")
    return (m.group(1), m.group(2) + m.group(3)) if m else (None, None)


def refs(formula: str):
    toks = re.findall(r"[A-Za-z_][A-Za-z0-9_.]*(?=\s*\()|[A-Za-z_][A-Za-z0-9_.]*", formula)
    return [t for t in dict.fromkeys(toks) if t.upper() not in FUNCS]


def trace(book, name, seen=()):
    if name in seen:
        return {"name": name, "error": "CYCLE"}
    sh, ref = target(book, name)
    if sh is None:
        return {"name": name, "error": "UNDEFINED_NAME", "defined_as": book["names"].get(name)}
    c = book["sheets"].get(sh, {}).get(ref) or {"kind": "empty"}
    node = {"name": name, "cell": f"{sh}!{ref}", **{k: v for k, v in c.items() if k != "cached"}}
    if c["kind"] == "formula":
        node["references"] = [trace(book, r, seen + (name,)) for r in refs(c["formula"])]
    return node


def row_of(cells, col, value):
    for r, c in cells.items():
        if re.fullmatch(col + r"\d+", r) and c.get("value") == value:
            return int(r[len(col):])
    return None


def fx_rows(book):
    fx = book["sheets"].get("FX") or {}; inp = book["sheets"].get("Inputs") or {}; out = []
    res = book["sheets"].get("Result", {}); plan_unit = None
    m = re.search(r"— (.+)$", (res.get("A1") or {}).get("value") or "")
    plan_unit = m.group(1) if m else None
    pscale = SCALES[(plan_unit.split(" ", 1) + [""])[1]] if plan_unit else None
    for r, c in sorted(fx.items(), key=lambda kv: (int(re.sub(r"\D", "", kv[0])), kv[0])):
        if not r.startswith("L") or r == "L1":
            continue
        n = int(r[1:]); item = (fx.get(f"A{n}") or {}).get("value"); rate = (fx.get(f"D{n}") or {}).get("value") or ""
        if not item or not re.match(r"^\d", rate):
            continue
        k = row_of(inp, "A", item); unit = (inp.get(f"E{k}") or {}).get("value") if k else None; ccy = (inp.get(f"D{k}") or {}).get("value") if k else None
        rm = re.fullmatch(r"([\d.]+) ([A-Z]{3}) per ([A-Z]{3})", rate)
        row = {"item": item, "fx_cell": f"FX!L{n}", "fx_content": c, "rate_text": rate, "from_ccy_fx_sheet": (fx.get(f"C{n}") or {}).get("value"), "input_row": f"Inputs!A{k}" if k else None,
               "input_cell": f"Inputs!F{k}" if k else None, "input_currency": ccy, "input_unit": unit, "plan_unit": plan_unit, "operation": (fx.get(f"E{n}") or {}).get("value")}
        if rm and unit and pscale:
            r_, unit_ccy, per_ccy = F(D(rm.group(1))), rm.group(2), rm.group(3)
            iscale = SCALES[(unit.split(" ", 1) + [""])[1]]
            full = F(iscale) / r_ if ccy == unit_ccy else F(iscale) * r_                 # rate reads "r UNIT per 1 PER": from UNIT divide, from PER multiply
            row["factor_from_text"] = f"{(full / pscale).numerator}/{(full / pscale).denominator}"
            row["rate_cell"] = next((f"FX!A{int(rr[1:])}" for rr, cc in fx.items() if rr.startswith("A") and cc.get("value") == rm.group(1)
                                     and (fx.get(f"B{rr[1:]}") or {}).get("value") == unit_ccy and (fx.get(f"C{rr[1:]}") or {}).get("value") == per_ccy), None)
            amt = (inp.get(f"F{k}") or {}).get("value")
            if c["kind"] in ("number", "text") and amt is not None:
                try:
                    row["fixed_value_matches_input_times_factor"] = F(D(c["value"].replace(",", "."))) == F(D(str(amt).replace(",", "."))) * full / pscale
                except Exception:                                                # noqa: BLE001
                    row["fixed_value_matches_input_times_factor"] = None
            if c["kind"] == "formula":
                fm = re.fullmatch(r"([A-Z0-9_]+)([*/])([\d.]+)", c["formula"])
                if fm:
                    lit = F(D(fm.group(3))); got = 1 / lit if fm.group(2) == "/" else lit
                    row["formula_input_name"] = fm.group(1); row["formula_input_target"] = "!".join(target(book, fm.group(1)))
                    row["literal_matches_rate_and_units"] = got == full / pscale
                    row["formula_reads_its_own_input"] = row["formula_input_target"] == f"Inputs!F{k}"
                    row["literal_exact_in_double"] = F(float(lit)) == lit
        out.append(row)
    return out


def report(data: bytes) -> dict:
    book = load(data); b1 = (book["sheets"].get("Result") or {}).get("B1") or {}
    tr = {"cell": "Result!B1", **{k: v for k, v in b1.items() if k != "cached"}}
    if b1.get("kind") == "formula":
        tr["references"] = [trace(book, r) for r in refs(b1["formula"])]
    flat = []

    def walk(n):
        flat.append(n)
        for x in n.get("references") or []:
            walk(x)
    walk(tr)
    return {"schema": "r0352-xw-formula-trace/1", "author": "Claude worker xw; reads package XML only (no product code)", "defined_names": book["names"], "result_b1": tr,
            "undefined_or_cyclic": [n for n in flat if n.get("error")], "external_or_sheet_refs_in_formulas": [n.get("formula") for n in flat if n.get("kind") == "formula" and re.search(r"!|\[", n["formula"])],
            "fx_rows": fx_rows(book), "names_reached_from_b1": sorted({n["name"] for n in flat if n.get("name")})}


if __name__ == "__main__":
    r = report(open(sys.argv[1], "rb").read()); s = json.dumps(r, indent=1, ensure_ascii=False) + "\n"
    if len(sys.argv) > 2:
        open(sys.argv[2], "w").write(s)
    print(json.dumps({"names_reached": r["names_reached_from_b1"], "problems": r["undefined_or_cyclic"], "fx": [{k: x.get(k) for k in ("item", "fx_cell", "input_cell", "input_unit", "rate_text", "literal_matches_rate_and_units", "formula_reads_its_own_input")} for x in r["fx_rows"]]}, ensure_ascii=False))
