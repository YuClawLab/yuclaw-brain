"""Convertible-financing scenario calculator (customer-usable, deterministic Decimal arithmetic).

Each convertible issue follows mutually exclusive paths for its principal: PUT for cash (on a put date), CONVERT
(settled in shares or in cash for the principal, by a separate fraction), or HOLD to maturity (cash at maturity).
put + convert <= 1; the remainder is held. The same note is never both repaid and converted. The purchasers' option
principal is a separate on/off case. A capped call offsets share-settled conversions only when a share price at
conversion is supplied (offset = shares x max(0, min(P, cap) - K) / P, K = conversion price). Operating cash and capex
are not inputs: anything that needs them stays UNKNOWN. Every per-share figure names the share baseline it uses."""
from __future__ import annotations

import io
from decimal import Decimal as D, localcontext

from v9.delta.contracts import DeltaRefusal
from v9.delta.textsafe import non_ascii_digit as _nad, has_suspicious as _sus

PREC = 28


def _d(x, field):
    if x is None:
        return None
    if _nad(str(x)) or _sus(str(x)):                                         # R03-17a: ASCII digits only; no invisible character in an amount
        raise DeltaRefusal("SCENARIO_INPUT", f"{field}: write the number with ASCII digits 0-9")
    try:
        v = D(str(x))
    except Exception:                                   # noqa: BLE001
        raise DeltaRefusal("SCENARIO_INPUT", f"{field}: not a number") from None
    if not v.is_finite():
        raise DeltaRefusal("SCENARIO_INPUT", f"{field}: not finite")
    return v


def validate_assumptions(inputs: dict, a: dict) -> dict:
    out = {"option_exercised": bool(a.get("option_exercised", False)), "share_price": _d(a.get("share_price"), "share_price"), "issues": {}}
    if out["share_price"] is not None and out["share_price"] <= 0:
        raise DeltaRefusal("SCENARIO_INPUT", "share_price must be positive")
    for ins in inputs["convertibles"]:
        k = ins["key"]; x = a.get("issues", {}).get(k, {})
        put, conv, settle = (_d(x.get(f, dflt), f"{k}.{f}") for f, dflt in (("put_fraction", 0), ("convert_fraction", 0), ("share_settled_fraction", 1)))
        for name, val in (("put_fraction", put), ("convert_fraction", conv), ("share_settled_fraction", settle)):
            if val < 0 or val > 1:
                raise DeltaRefusal("SCENARIO_INPUT", f"{k}.{name} must be between 0 and 1")
        if put > 0 and not ins.get("put_date"):
            raise DeltaRefusal("SCENARIO_INPUT", f"{k}: no holder put exists")
        if put + conv > 1:
            raise DeltaRefusal("SCENARIO_PATHS", f"{k}: put {put} + convert {conv} > 1 — the same notes cannot be both repaid and converted")
        out["issues"][k] = {"put_fraction": put, "convert_fraction": conv, "share_settled_fraction": settle}
    return out


def compute(inputs: dict, assumptions: dict) -> dict:
    a = validate_assumptions(inputs, assumptions)
    with localcontext() as ctx:
        ctx.prec = PREC
        base = D(inputs["share_baseline"]["value"]); rows = []; conv_shares = D(0); offset = D(0); cash_by_year: dict = {}
        def add(year, amt):
            cash_by_year[year] = cash_by_year.get(year, D(0)) + amt
        for y, amt in inputs["scheduled_principal_other"].items():          # non-convertible scheduled principal (multi-year buckets kept as given)
            add(y, D(amt))
        for ins in inputs["convertibles"]:
            k = ins["key"]; s = a["issues"][k]; principal = D(ins["principal"]) + (D(ins.get("option_principal", 0)) if (ins.get("option_principal") and a["option_exercised"]) else D(0))
            rate = D(ins["conversion_rate_per_1000"]); K = D(1000) / rate
            put_cash = principal * s["put_fraction"]; conv_p = principal * s["convert_fraction"]; held = principal - put_cash - conv_p
            sh = conv_p * s["share_settled_fraction"] * rate / 1000; cash_conv = conv_p * (1 - s["share_settled_fraction"])
            off = D(0)
            if a["share_price"] is not None and ins.get("capped_call_cap") and sh > 0:
                P = a["share_price"]; cap = D(ins["capped_call_cap"])
                off = sh * max(D(0), min(P, cap) - K) / P
            if put_cash:
                add(ins["put_date"][:4], put_cash)
            if held:
                add(ins["maturity"][:4], held)
            if cash_conv:
                add(ins.get("conversion_year", ins["maturity"][:4]), cash_conv)
            conv_shares += sh; offset += off
            rows.append({"issue": k, "principal": principal, "put_cash": put_cash, "converted_principal": conv_p, "share_settled_shares": sh, "cash_settled_principal": cash_conv,
                         "held_to_maturity_cash": held, "capped_call_offset_shares": off, "conversion_price": K,
                         "gross_conversion_exposure_shares": principal * rate / 1000})
        pro_forma = base + conv_shares - offset
        return {"assumptions": a, "issues": rows, "cash_principal_by_year": dict(sorted(cash_by_year.items())), "conversion_shares": conv_shares, "capped_call_offset": offset,
                "share_baseline": inputs["share_baseline"], "pro_forma_shares_after_scenario": pro_forma,
                "per_share": {y: v / pro_forma for y, v in sorted(cash_by_year.items())},
                "per_share_basis": f"divided by the scenario share count = constructed baseline ({inputs['share_baseline']['definition']}) + scenario conversion shares − capped-call offset",
                "operating_cash_and_capex": "UNKNOWN — not inputs; no cash-after-operations figure is produced", "probability": "NOT_ESTIMATED — fractions are user assumptions"}


def as_text(x, n=3):
    if isinstance(x, (int, D)) and not isinstance(x, bool):
        return format(D(x).quantize(D(1).scaleb(-n)), ",f")
    return "" if x is None else str(x)


def export_xlsx(inputs: dict, before: dict, after: dict) -> bytes:
    """Assumptions + recalculated results (computed by YUCLAW, literal values) + source trail."""
    from openpyxl import Workbook
    from v9.delta.export import _put
    wb = Workbook(); ws = wb.active; ws.title = "Scenario results"
    rows = [("Calculated by", "YUCLAW scenario calculator (Python Decimal); literal values, no formulas"), ("Share baseline", inputs["share_baseline"]["definition"]), ("", ""), ("Item", "Default", "Scenario", "Change")]
    for y in sorted(set(before["cash_principal_by_year"]) | set(after["cash_principal_by_year"])):
        b, s_ = before["cash_principal_by_year"].get(y, D(0)), after["cash_principal_by_year"].get(y, D(0))
        rows.append((f"Cash principal {y} ($m)", as_text(b), as_text(s_), as_text(s_ - b)))
    rows += [("Conversion shares (m)", as_text(before["conversion_shares"]), as_text(after["conversion_shares"]), as_text(after["conversion_shares"] - before["conversion_shares"])),
             ("Capped-call offset (m)", as_text(before["capped_call_offset"]), as_text(after["capped_call_offset"]), as_text(after["capped_call_offset"] - before["capped_call_offset"])),
             ("Scenario share count (m)", as_text(before["pro_forma_shares_after_scenario"]), as_text(after["pro_forma_shares_after_scenario"]), as_text(after["pro_forma_shares_after_scenario"] - before["pro_forma_shares_after_scenario"])),
             ("Operating cash and capex", "UNKNOWN", "UNKNOWN", "")]
    for i, r in enumerate(rows, 1):
        for j, v in enumerate(r, 1):
            _put(ws, i, j, v)
    a = wb.create_sheet("Assumptions")
    _put(a, 1, 1, "issue"); _put(a, 1, 2, "put fraction"); _put(a, 1, 3, "convert fraction"); _put(a, 1, 4, "share-settled fraction")
    for i, (k, s) in enumerate(after["assumptions"]["issues"].items(), 2):
        _put(a, i, 1, k); _put(a, i, 2, str(s["put_fraction"])); _put(a, i, 3, str(s["convert_fraction"])); _put(a, i, 4, str(s["share_settled_fraction"]))
    _put(a, i + 2, 1, "option exercised"); _put(a, i + 2, 2, str(after["assumptions"]["option_exercised"])); _put(a, i + 3, 1, "share price at conversion"); _put(a, i + 3, 2, "not set" if after["assumptions"]["share_price"] is None else str(after["assumptions"]["share_price"]))
    t = wb.create_sheet("Source trail")
    for i, s in enumerate(inputs["sources"], 1):
        _put(t, i, 1, s["what"]); _put(t, i, 2, s["value"]); _put(t, i, 3, s["status"]); _put(t, i, 4, s["url"])
    buf = io.BytesIO(); wb.save(buf); return buf.getvalue()


def formula_workbook(inputs: dict) -> bytes:
    """A customer workbook with PROTECTED source inputs, EDITABLE assumptions and LABELED formulas. YUCLAW does not
    calculate these formulas; Excel/LibreOffice calculates them on open. A literal 'YUCLAW default' column lets the user
    check the formulas against the default scenario computed by this module."""
    from openpyxl import Workbook
    from openpyxl.styles import Protection
    from openpyxl.worksheet.datavalidation import DataValidation
    from openpyxl.workbook.protection import WorkbookProtection
    from v9.delta.export import _put
    default = compute(inputs, {})
    wb = Workbook(); rd = wb.active; rd.title = "README"
    for i, line in enumerate(["FORMULA-BASED SCENARIO WORKBOOK — research draft, pending owner review.", "Edit only the yellow cells on 'Assumptions'. 'Inputs' are source facts and are protected (no password; unprotect deliberately if you must).",
                              "Formulas are calculated by your spreadsheet application, not by YUCLAW. Compare 'Scenario' with the literal 'YUCLAW default' column to check them.",
                              f"Share baseline: {inputs['share_baseline']['definition']}", "Paths per issue are exclusive: put + convert must not exceed 1; the rest is held to maturity.",
                              "Operating cash and capital spending are not modelled; no cash-after-operations figure exists here.", "Not investment advice; fractions are assumptions, not probabilities."], 1):
        _put(rd, i, 1, line)
    inp = wb.create_sheet("Inputs"); _put(inp, 1, 1, "name"); _put(inp, 1, 2, "value"); _put(inp, 1, 3, "unit"); _put(inp, 1, 4, "status"); _put(inp, 1, 5, "source")
    names = {}; r = 2
    def addin(name, value, unit, status, src):
        nonlocal r
        _put(inp, r, 1, name); c = inp.cell(row=r, column=2); c.value = D(str(value)); _put(inp, r, 3, unit); _put(inp, r, 4, status); _put(inp, r, 5, src)
        names[name] = f"Inputs!$B${r}"; r += 1
    addin("baseline_shares_m", inputs["share_baseline"]["value"], "million shares", "constructed pro-forma", inputs["share_baseline"]["definition"])
    for y, amt in inputs["scheduled_principal_other"].items():
        addin(f"other_principal_{y}", amt, "USD m", "pending review", "issuer schedule, convertibles removed")
    for ins in inputs["convertibles"]:
        k = ins["key"]
        addin(f"{k}_principal", ins["principal"], "USD m", "pending review", ins["source"]); addin(f"{k}_rate", ins["conversion_rate_per_1000"], "shares per $1,000", "pending review", ins["source"])
        addin(f"{k}_option", ins.get("option_principal", 0) or 0, "USD m", "pending review", ins["source"]); addin(f"{k}_cap", ins.get("capped_call_cap") or 0, "USD per share (0 = not retrieved)", "pending review", ins["source"])
    inp.protection.sheet = True
    asm = wb.create_sheet("Assumptions"); _put(asm, 1, 1, "issue"); _put(asm, 1, 2, "put fraction (0-1)"); _put(asm, 1, 3, "convert fraction (0-1)"); _put(asm, 1, 4, "share-settled fraction (0-1)"); _put(asm, 1, 5, "check: put+convert <= 1")
    from openpyxl.styles import PatternFill
    yellow = PatternFill("solid", fgColor="FFF2CC"); dv = DataValidation(type="decimal", operator="between", formula1="0", formula2="1", allow_blank=False); asm.add_data_validation(dv)
    arow = {}
    for i, ins in enumerate(inputs["convertibles"], 2):
        k = ins["key"]; _put(asm, i, 1, k); arow[k] = i
        for col, val in ((2, 0), (3, 0), (4, 1)):
            c = asm.cell(row=i, column=col); c.value = val; c.fill = yellow; c.protection = Protection(locked=False); dv.add(c)
        asm.cell(row=i, column=5).value = f'=IF(B{i}+C{i}<=1,"OK","ERROR: put + convert > 1")'
    oi = len(inputs["convertibles"]) + 3; _put(asm, oi, 1, "option exercised (0/1)"); c = asm.cell(row=oi, column=2); c.value = 0; c.fill = yellow; c.protection = Protection(locked=False)
    dv01 = DataValidation(type="whole", operator="between", formula1="0", formula2="1"); asm.add_data_validation(dv01); dv01.add(c)
    _put(asm, oi + 1, 1, "share price at conversion (0 = not applied)"); c = asm.cell(row=oi + 1, column=2); c.value = 0; c.fill = yellow; c.protection = Protection(locked=False)
    asm.protection.sheet = True
    sc = wb.create_sheet("Scenario"); _put(sc, 1, 1, "issue / item"); _put(sc, 1, 2, "formula result"); _put(sc, 1, 3, "YUCLAW default (literal)"); _put(sc, 1, 4, "formula used")
    row = 2; conv_cells = []; off_cells = []; cash_cells: dict = {}
    for ins in inputs["convertibles"]:
        k = ins["key"]; i = arow[k]; P, R, O, C = names[f"{k}_principal"], names[f"{k}_rate"], names[f"{k}_option"], names[f"{k}_cap"]
        principal = f"({P}+IF(Assumptions!$B${oi}=1,{O},0))"; put, conv, settle = f"Assumptions!$B${i}", f"Assumptions!$C${i}", f"Assumptions!$D${i}"
        dflt = next(x for x in default["issues"] if x["issue"] == k)
        lines = [(f"{k}: put cash ({ins.get('put_date') or 'no put'})", f"={principal}*{put}", dflt["put_cash"]),
                 (f"{k}: converted principal", f"={principal}*{conv}", dflt["converted_principal"]),
                 (f"{k}: share-settled conversion shares (m)", f"={principal}*{conv}*{settle}*{R}/1000", dflt["share_settled_shares"]),
                 (f"{k}: cash-settled converted principal", f"={principal}*{conv}*(1-{settle})", dflt["cash_settled_principal"]),
                 (f"{k}: held to maturity ({ins['maturity']})", f"={principal}*(1-{put}-{conv})", dflt["held_to_maturity_cash"]),
                 (f"{k}: capped-call offset shares (m)", f"=IF(AND(Assumptions!$B${oi + 1}>0,{C}>0),B{row + 2}*MAX(0,MIN(Assumptions!$B${oi + 1},{C})-1000/{R})/Assumptions!$B${oi + 1},0)", dflt["capped_call_offset_shares"])]
        for lab, f, d in lines:
            _put(sc, row, 1, lab); sc.cell(row=row, column=2).value = f; _put(sc, row, 3, as_text(d, 6)); _put(sc, row, 4, f[1:])
            row += 1
        conv_cells.append(f"B{row - 4}"); off_cells.append(f"B{row - 1}")
        cash_cells.setdefault((ins.get("put_date") or "")[:4], []).append(f"B{row - 6}") if ins.get("put_date") else None
        cash_cells.setdefault(ins["maturity"][:4], []).append(f"B{row - 2}"); cash_cells.setdefault(ins.get("conversion_year", ins["maturity"][:4]), []).append(f"B{row - 3}")
    row += 1; _put(sc, row, 1, "Total conversion shares (m)"); sc.cell(row=row, column=2).value = "=" + "+".join(conv_cells); _put(sc, row, 3, as_text(default["conversion_shares"], 6)); row += 1
    _put(sc, row, 1, "Capped-call offset (m)"); sc.cell(row=row, column=2).value = "=" + "+".join(off_cells); _put(sc, row, 3, as_text(default["capped_call_offset"], 6)); row += 1
    _put(sc, row, 1, "Scenario share count (m)"); sc.cell(row=row, column=2).value = f"={names['baseline_shares_m']}+B{row - 2}-B{row - 1}"; _put(sc, row, 3, as_text(default["pro_forma_shares_after_scenario"], 6)); share_row = row; row += 2
    for y in sorted(set(inputs["scheduled_principal_other"]) | set(cash_cells)):
        parts = ([names[f"other_principal_{y}"]] if y in inputs["scheduled_principal_other"] else []) + cash_cells.get(y, [])
        _put(sc, row, 1, f"Cash principal {y} ($m)"); sc.cell(row=row, column=2).value = "=" + ("+".join(parts) if parts else "0"); _put(sc, row, 3, as_text(default["cash_principal_by_year"].get(y, D(0)), 6))
        _put(sc, row, 5, f"per scenario share ($): "); sc.cell(row=row, column=6).value = f"=B{row}/B{share_row}"; row += 1
    _put(sc, row + 1, 1, "Operating cash and capex"); _put(sc, row + 1, 2, "UNKNOWN (not modelled)")
    sc.protection.sheet = True
    wb.security = WorkbookProtection(lockStructure=True)
    buf = io.BytesIO(); wb.save(buf); return buf.getvalue()
