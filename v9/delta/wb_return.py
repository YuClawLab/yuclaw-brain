"""Comparing a returned supported workbook with its export (V10 R03-13 W10 and reserve R1). Only template 1 and its named cells: not general Excel support. The file is read as data: macros, external links and formula text are never run, and a cached formula result never counts as recalculation.
A selected numeric edit can become a draft calendar with manual-assumption provenance. It is not a fact review or a workbook approval; files are never written back to.
R03-16B-FIX: DEFAULT DENY. The export stores the complete trusted semantic projection of the bytes it wrote (wbproj) and the set of
editable input cells (the template inputs, THRESHOLD and OPENING); every other cell on every sheet is protected, including the
template identity, entity, currency, unit, period rows and labels. Any protected difference is blocking. An export saved before
this repair is projected from its exported file only when those bytes still hash to the recorded digest (REEXPORT_REQUIRED
otherwise); trust is never rebuilt from a returned file."""
from __future__ import annotations

import copy
import hashlib
import io
import json
import re
from decimal import Decimal as D

from v9.delta import paycal as PC, research as R, rproject as P, thesis as T, thesis_view as TV, workbook_view as WV, workspace as w, xlupdate as X
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.workbook-return/1"
ID_CELL = "A3"
BLOCKING = ("FORMULA_CHANGED", "NAME_MISSING", "NAME_DUPLICATED", "CELL_MOVED", "CURRENCY_OR_UNIT_CHANGED", "PERIOD_CHANGED", "HIDDEN_TARGET", "MERGED_TARGET", "SCALED_DISPLAY", "NOT_A_NUMBER", "NON_FINITE", "FORMULA_IN_INPUT",
            "PROTECTED_CHANGED", "CELL_ADDED", "CELL_MISSING", "FORMAT_CHANGED", "LAYOUT_CHANGED", "NAMES_CHANGED", "NAME_SHADOWED", "STRUCTURE_CHANGED", "DATE_SYSTEM", "AMBIGUOUS", "FORBIDDEN", "REEXPORT_REQUIRED")
PROJ_CODES = {"WB_PROTECTED_CHANGED": "PROTECTED_CHANGED", "WB_CELL_ADDED": "CELL_ADDED", "WB_CELL_MISSING": "CELL_MISSING", "WB_FORMULA_CHANGED": "FORMULA_CHANGED", "WB_FORMAT_CHANGED": "FORMAT_CHANGED",
              "WB_LAYOUT_CHANGED": "LAYOUT_CHANGED", "WB_NAMES": "NAMES_CHANGED", "WB_NAME_SHADOW": "NAME_SHADOWED", "WB_STRUCTURE": "STRUCTURE_CHANGED", "WB_DATE_SYSTEM": "DATE_SYSTEM", "WB_FORBIDDEN": "FORBIDDEN"}


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def _dir(desk):
    return WV.folders(desk)[0].parent / "exports"


def export(desk, rec: dict, tid: str, version: int, schedule: dict, mapping: dict, *, lang: str = "en") -> dict:
    """Writes a template-1 workbook for a project's question and records which named cell corresponds to which calendar item. `mapping` is explicit: {named cell: {item, field}}."""
    st = TV.store_for(desk); r = st.get(tid, version); spec, case = r["spec"], st.case(r["spec"]["case"]["digest"]); f = X.flows(spec, case)
    for n, m in mapping.items():
        if n not in f["values"] or not any(i["id"] == m["item"] for i in schedule["body"]["items"]):
            raise DeltaRefusal("WB_MAPPING", f"{n} → {m.get('item')}: not a template input and calendar item of this project")
    bad = unit_mismatch(spec["currency"], spec["unit"], schedule["body"], mapping)             # R03-43 xw (R0343-XW-01): never read a number in another currency or scale
    if bad:
        raise DeltaRefusal("WB_UNIT_MISMATCH", "; ".join(bad) + "; nothing was exported")
    raw = X.make_template(spec, case, f["values"], f["periods"], title=f'{spec["entity"]} · {schedule["name"]}', lang=lang)
    export_id = w.digest({"p": rec["id"], "pr": rec["revision"], "t": tid, "v": version, "s": schedule["id"], "sr": schedule["revision"], "m": mapping})[:16]
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(raw)); wb["_template"][ID_CELL] = json.dumps({"export_id": export_id, "template": X.TEMPLATE_ID})
    _explain(wb, spec, f, schedule, lang)                                                     # R03-43 xw (R0343-XW-03): which period and test each result covers
    bio = io.BytesIO(); wb.save(bio); data = bio.getvalue()
    name = f"export_{export_id}.xlsx"; _dir(desk).mkdir(parents=True, exist_ok=True); (_dir(desk) / name).write_bytes(data)
    b = baseline(data)
    from v9.delta import wbfund as WB
    body = {"schema": SCHEMA, "kind": "EXPORT", "export_id": export_id, "project": rec["id"], "question": {"id": tid, "version": version}, "schedule": {"id": schedule["id"], "rev": schedule["revision"]}, "mapping": mapping, "file": name, "sha256": _sha(data), "baseline": b, "template": X.TEMPLATE_ID,
            "projection": WB.projection(data), "editable_cells": sorted({b["cells"][n] for n in b["values"]})}
    return R.ResearchStore(desk.root).save("WB_RETURN", body, name=f"Workbook export {export_id[:8]}")


_SCALE_WORDS = {"": 1, "thousands": 1000, "millions": 1000000, "billions": 1000000000}


def _money(unit) -> tuple | None:
    """(currency, scale) of a money unit such as 'CAD millions' or 'USD millions; million shares'; None when it cannot be read."""
    m = re.fullmatch(r"([A-Z]{3})(?:\s+(thousands|millions|billions))?", str(unit or "").split(";")[0].strip())
    return (m[1], _SCALE_WORDS[m[2] or ""]) if m else None


def unit_mismatch(currency: str, unit: str, cal: dict, mapping: dict) -> list:
    """R03-43 xw (R0343-XW-01): the workbook's amounts are in the question's currency and unit; a mapped calendar amount is in its item's
    currency at the calendar's scale. Before this repair a CAD-millions workbook number was written into a USD calendar item as is.
    Every mapped item must be in the same currency and scale; a unit that cannot be read is a difference, never a guess."""
    wbm = _money(unit); wbm = (currency, wbm[1]) if wbm and wbm[0] == currency else None; calm = _money(cal.get("unit")); out = []
    items = {i["id"]: i for i in cal.get("items", [])}
    for n, m in sorted(mapping.items()):
        it = items.get(m.get("item")) or {}; ic = it.get("currency") or cal.get("currency")
        got = (ic, calm[1]) if calm and calm[0] == cal.get("currency") else None
        if wbm is None or got is None or got != wbm:
            out.append(f'{n} → {m.get("item")}: the workbook amounts are in {unit} ({currency}) and the calendar item is in {ic} at the calendar unit {cal.get("unit")}; '
                       "a workbook number would be read in another currency or scale")
    return out


EXPLAIN_SHEET = {"en": "Dated answer", "fr": "Réponse datée"}
_XT = {
    "en": {"title": "What each result in this workbook covers", "res": "Result!B1 and Result!B2 (spreadsheet formulas)",
           "res_v": "Annual check over the yearly totals on the Inputs sheet (question {q}; periods {p}). Opening cash plus each period's totals, compared with the threshold ({op} {thr}) at the end of each period. It does not look at payment dates.",
           "ann": "Annual check recorded at export", "ann_v": "{st}: minimum margin {m}", "dated": "Dated answer (YUCLAW, recorded at export)",
           "cal": "Calendar used for the dated answer", "cal_v": "{name} ({id}@{rev}), {unit}; each payment is paid on its due date from the cash available that day; same-day orders tested: {orders}",
           "first": "First unmet payment", "first_v": "{label} ({id}) due {date}: amount {amt}, paid {paid}, unpaid {short}", "none": "none", "count": "Unmet payments",
           "agree": "Do the two results agree at export?", "yes": "Yes: both read {a}.", "no": "No: the annual check reads {a} and the dated answer reads {b}. The dated answer is the YUCLAW decision; the annual status in Result!B2 is not.",
           "why": "Why they can differ", "why_v": "The annual check adds every receipt of the period before comparing; the dated answer pays each payment on its due date with the cash available that day, so a receipt dated after a payment cannot pay it.",
           "static": "These lines are recorded at export and do not change when you edit this workbook; Result!B1 and Result!B2 recalculate in your spreadsheet. Return the workbook to YUCLAW for the dated answer after an edit.",
           "unavail": "The dated answer could not be computed at export: {why}", "rows": "Dated items of the calendar",
           "h": ["Date", "Item", "Kind", "Amount", "Paid", "Unpaid", "Cash after"], "kind": {"payment": "payment", "receipt": "receipt", "transfer": "transfer"},
           "notes": "Input note for the dated answer (read at export)"},
    "fr": {"title": "Ce que couvre chaque résultat de ce classeur", "res": "Result!B1 et Result!B2 (formules du tableur)",
           "res_v": "Contrôle annuel sur les totaux annuels de la feuille Inputs (question {q}\u00a0; périodes {p}). La trésorerie d’ouverture plus les totaux de chaque période, comparés au seuil ({op} {thr}) à la fin de chaque période. Il ne tient pas compte des dates de paiement.",
           "ann": "Contrôle annuel enregistré à l’exportation", "ann_v": "{st}\u00a0: marge minimale {m}", "dated": "Réponse datée (YUCLAW, enregistrée à l’exportation)",
           "cal": "Calendrier utilisé pour la réponse datée", "cal_v": "{name} ({id}@{rev}), {unit}\u00a0; chaque paiement est réglé à son échéance avec la trésorerie disponible ce jour-là\u00a0; ordres du même jour testés\u00a0: {orders}",
           "first": "Premier paiement non réglé", "first_v": "{label} ({id}) exigible le {date}\u00a0: montant {amt}, payé {paid}, non payé {short}", "none": "aucun", "count": "Paiements non réglés",
           "agree": "Les deux résultats concordent-ils à l’exportation\u00a0?", "yes": "Oui\u00a0: les deux indiquent {a}.", "no": "Non\u00a0: le contrôle annuel indique {a} et la réponse datée indique {b}. La réponse datée est la décision de YUCLAW\u00a0; le statut annuel de Result!B2 ne l’est pas.",
           "why": "Pourquoi ils peuvent différer", "why_v": "Le contrôle annuel additionne tous les encaissements de la période avant de comparer\u00a0; la réponse datée règle chaque paiement à son échéance avec la trésorerie disponible ce jour-là, de sorte qu’un encaissement daté après un paiement ne peut pas le régler.",
           "static": "Ces lignes sont enregistrées à l’exportation et ne changent pas quand vous modifiez ce classeur\u00a0; Result!B1 et Result!B2 se recalculent dans votre tableur. Retournez le classeur à YUCLAW pour obtenir la réponse datée après une modification.",
           "unavail": "La réponse datée n’a pas pu être calculée à l’exportation\u00a0: {why}", "rows": "Éléments datés du calendrier",
           "h": ["Date", "Élément", "Nature", "Montant", "Payé", "Non payé", "Trésorerie après"], "kind": {"payment": "paiement", "receipt": "encaissement", "transfer": "virement"},
           "notes": "Note sur les entrées de la réponse datée (lue à l’exportation)"},
}
_WORD = {"fr": {"HOLDS": "TIENT", "FAILS": "ÉCHOUE", "DEPENDS_ON_SAME_DAY_ORDER": "DÉPEND DE L’ORDRE DU MÊME JOUR"}}
_ORDERS = {"en": {"PAYMENTS_FIRST": "payments first", "RECEIPTS_FIRST": "receipts first"}, "fr": {"PAYMENTS_FIRST": "paiements d’abord", "RECEIPTS_FIRST": "encaissements d’abord"}}


def annual_check(spec: dict, f: dict) -> dict:
    """The template's own annual arithmetic (Model/Result formulas) in exact decimals, for the explanation only; never a decision."""
    v = f["values"]; close = D(v["OPENING"]); thr = D(str(spec["threshold"])); margins = []
    for p in f["periods"]:
        k = X._key(p); close = close + D(v[f"IN_OC_{k}"]) - D(v[f"IN_CAPEX_{k}"]) - D(v[f"IN_INT_{k}"]) - D(v[f"IN_PRIN_{k}"]) - D(v[f"IN_DIST_{k}"]); margins.append(close - thr)
    m = min(margins); ok = m >= 0 if spec["operator"] == ">=" else m > 0
    return {"minimum_margin": m, "status": "HOLDS" if ok else "FAILS", "operator": spec["operator"], "threshold": thr}


def _explain(wb, spec: dict, f: dict, schedule: dict, lang: str) -> None:
    """R03-43 xw (R0343-XW-03): an explanation sheet. The workbook's Result!B2 is an annual formula over yearly totals; the YUCLAW answer
    for a calendar is dated. A reader of the workbook alone could take the annual HOLDS for the dated decision. This sheet states which
    period and which test each result covers, the dated answer recorded at export and the single unmet payment it turns on. Text only:
    no formula is added or changed (the template's formula contract is unchanged), and the sheet is protected like every other cell."""
    from openpyxl.styles import Alignment, Font
    from v9.delta import export as EX
    lg = "fr" if lang == "fr" else "en"; t = _XT[lg]; wd = lambda s_: _WORD.get(lg, {}).get(s_, s_)
    nm = lambda v_: (format(D(str(v_)).normalize(), "f") if v_ is not None else "—").replace(".", "," if lg == "fr" else ".")
    a = annual_check(spec, f); ws = wb.create_sheet(EXPLAIN_SHEET[lg], index=wb.sheetnames.index("Result") + 1); rows = []
    body = {k: v_ for k, v_ in schedule["body"].items() if k not in ("project", "derived_from")}
    try:
        r = PC.run(body); dated = {"status": r["status"], "first": r["worst"].get("first_failure"), "orders": r["orders_tested"], "rows": r["result"]["base"]["rows"], "short": r["result"]["base"].get("shortfalls") or []}
    except DeltaRefusal as exc:
        dated = {"refused": f"{exc.code}: {str(exc)[:300]}"}
    rows.append((t["title"], None)); rows.append((t["res"], t["res_v"].format(q=f'{spec.get("entity", "")}', p=", ".join(f["periods"]), op=a["operator"], thr=nm(a["threshold"]))))
    rows.append((t["ann"], t["ann_v"].format(st=wd(a["status"]), m=nm(a["minimum_margin"]))))
    rows.append((t["cal"], t["cal_v"].format(name=schedule["name"], id=schedule["id"], rev=schedule["revision"], unit=body.get("unit"), orders=", ".join(_ORDERS[lg].get(o, o) for o in dated.get("orders") or []) or "—")))
    from v9.delta import fxdisclose as FXD
    try:                                                                         # R03-43 xf3 (IR43-S3-06): the read-time input notes every other surface
        notes = FXD.input_notes_lines(body, lg, name=schedule["name"])           # shows beside this calendar's answer (ACCOUNT_CURRENCY_NOT_CONVERTED: the
    except Exception:                                                            # noqa: BLE001 — answer may be wrong); none for a calendar without notes
        notes = []
    if "refused" in dated:
        rows.append((t["dated"], t["unavail"].format(why=dated["refused"])))
        rows += [(t["notes"], x_) for x_ in notes]
    else:
        ff = dated["first"]
        rows.append((t["dated"], wd(dated["status"])))
        rows += [(t["notes"], x_) for x_ in notes]
        rows.append((t["first"], t["first_v"].format(label=ff.get("label") or ff["id"], id=ff["id"], date=ff["date"], amt=nm(ff["amount"]), paid=nm(D(str(ff["amount"])) - D(str(ff["shortfall"]))), short=nm(ff["shortfall"])) if ff else t["none"]))
        rows.append((t["count"], str(len(dated["short"]))))
        rows.append((t["agree"], t["yes"].format(a=wd(a["status"])) if a["status"] == dated["status"] else t["no"].format(a=wd(a["status"]), b=wd(dated["status"]))))
    rows.append((t["why"], t["why_v"])); rows.append((t["static"], None))
    for i, (k, v_) in enumerate(rows, start=1):
        EX.put_text(ws, i, 1, k); ws.cell(i, 1).font = Font(bold=True); ws.cell(i, 1).alignment = Alignment(wrap_text=True, vertical="top")
        if v_ is not None:
            EX.put_text(ws, i, 2, v_); ws.cell(i, 2).alignment = Alignment(wrap_text=True, vertical="top")
    if "rows" in dated:
        r0 = len(rows) + 2; EX.put_text(ws, r0, 1, t["rows"]); ws.cell(r0, 1).font = Font(bold=True)
        for j, h in enumerate(t["h"], start=1):
            EX.put_text(ws, r0 + 1, j, h); ws.cell(r0 + 1, j).font = Font(bold=True); ws.cell(r0 + 1, j).alignment = Alignment(wrap_text=True, vertical="top")
        for i, x_ in enumerate(dated["rows"], start=r0 + 2):
            vals = [x_["date"], x_.get("label") or x_["id"], t["kind"].get(x_["kind"], x_["kind"]), nm(x_["amount"]), nm(x_["paid"]) if "paid" in x_ else "", nm(x_["shortfall"]) if "shortfall" in x_ else "", nm(x_["total_cash_after"])]
            for j, v_ in enumerate(vals, start=1):
                EX.put_text(ws, i, j, v_); ws.cell(i, j).alignment = Alignment(wrap_text=True, vertical="top", horizontal="right" if j >= 4 else "left")
    ws.column_dimensions["A"].width = 46; ws.column_dimensions["B"].width = 90
    for c_ in "CDEFG":
        ws.column_dimensions[c_].width = 14


def _names(wb) -> dict:
    return {n: list(dn.destinations) for n, dn in wb.defined_names.items()}


def baseline(data: bytes) -> dict:
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(data), data_only=False); decl = json.loads(wb["_template"]["A2"].value); names = _names(wb); values = {}; cells = {}; formulas = {}
    for n in decl["inputs"] + ["THRESHOLD", "OPENING"]:
        sh, ref = names[n][0]; ref = ref.replace("$", ""); values[n] = str(wb[sh][ref].value); cells[n] = f"{sh}!{ref}"
    for n in decl["formulas"]:
        sh, ref = names[n][0]; ref = ref.replace("$", ""); formulas[n] = str(wb[sh][ref].value); cells[n] = f"{sh}!{ref}"
    meta = {k: str(wb["Inputs"][names[k][0][1].replace("$", "")].value) for k in ("TPL_ID", "ENTITY", "CURRENCY", "UNIT")}
    return {"values": values, "cells": cells, "formulas": formulas, "meta": meta, "periods": decl["periods"], "period_rows": _rows(wb["Inputs"], decl["periods"]), "names": sorted(wb.defined_names.keys()), "sheets": wb.sheetnames, "extras_ok": True}


def _rows(ws, periods):
    out = []
    for j in range(len(periods)):
        c = chr(ord("B") + j); out.append({"start": str(ws[f"{c}16"].value), "end": str(ws[f"{c}17"].value), "measure": str(ws[f"{c}18"].value)})
    return out


def _find_export(desk, export_id):
    rs = [r for r in R.ResearchStore(desk.root).records("WB_RETURN") if r["body"].get("kind") == "EXPORT" and r["body"]["export_id"] == export_id]
    return rs[-1] if rs else None


def inspect(desk, data: bytes, filename: str) -> dict:
    """The difference report. Package-level hazards (macros, external links) refuse the file; everything else is reported finding by finding. The input bytes are hashed before and after."""
    from v9.delta import isolation as ISO
    before = _sha(data)
    X.inspect_package(data, filename)
    wb = ISO.load_workbook(data, data_only=False, keep_links=False)              # R03-48 wp: read by the protected reader
    out = {"filename": filename, "sha256": before, "macros": "none", "external_links": "none", "recalculation": "NOT_RECALCULATED", "cached_values": "not used as a result"}
    if "_template" not in wb.sheetnames or wb["_template"]["A1"].value != X.TEMPLATE_ID:
        return out | {"state": "UNMAPPED", "reason": "not a recognised template-1 export", "next": "open the mapping page; no guess is made from sheet names or values", "findings": [], "changes": [], "blocking": True}
    idc = wb["_template"][ID_CELL].value
    try:
        exp_id = json.loads(idc)["export_id"] if idc else None
    except (ValueError, TypeError, KeyError):
        exp_id = None
    rec = _find_export(desk, exp_id) if exp_id else None
    if rec is None:
        return out | {"state": "UNMAPPED", "reason": "this workbook has no export identity known to this desk", "next": "open the mapping page; no guess is made from sheet names or values", "findings": [], "changes": [], "blocking": True}
    return out | _with_projection(desk, data, rec, _diff(wb, rec)) | {"state": "MAPPED", "export": {"id": rec["id"], "export_id": exp_id, "sha256": rec["body"]["sha256"], "question": rec["body"]["question"], "schedule": rec["body"]["schedule"], "project": rec["body"]["project"]}, "export_record": rec["id"]}


def _diff(wb, rec) -> dict:
    b = rec["body"]["baseline"]; names = _names(wb); findings = []; changes = []; mapping = rec["body"]["mapping"]
    add = lambda code, name, **kw: findings.append({"code": code, "name": name} | kw)
    for ws in wb.worksheets:
        for n in (ws.defined_names or {}):
            if n in b["names"]:
                add("NAME_DUPLICATED", n, where=ws.title)
    inputs = [n for n in b["values"]]
    for n in inputs + list(b["formulas"]):
        if n not in names:
            add("NAME_MISSING", n); continue
        d_ = names[n]
        if len(d_) != 1 or ":" in d_[0][1]:
            add("NAME_DUPLICATED", n); continue
        sh, ref = d_[0]; ref = ref.replace("$", ""); here = f"{sh}!{ref}"
        if sh not in wb.sheetnames:                                         # R03-42 wi (R0342-WI-01): a deleted sheet is blocking, never a crash
            add("NAME_MISSING", n, cell=b["cells"][n], detail=f"the sheet {sh!r} is not in this workbook"); continue
        if here != b["cells"][n]:
            add("CELL_MOVED", n, was=b["cells"][n], now=here); continue
        ws = wb[sh]; c = ws[ref]
        if ws.sheet_state != "visible":
            add("HIDDEN_TARGET", n, cell=here)
        for p_ in X._display_problems(ws, ref, c, n):
            add("SCALED_DISPLAY" if p_.startswith("INPUT_DISPLAY_SCALED") else "HIDDEN_TARGET", n, detail=p_)
        if any(ref in rng for rng in ws.merged_cells.ranges):
            add("MERGED_TARGET", n, cell=here)
        if n in b["formulas"]:
            if c.data_type != "f":
                add("FORMULA_CHANGED", n, was=b["formulas"][n], now=str(c.value), cell=here)
            elif str(c.value) != b["formulas"][n]:
                add("FORMULA_CHANGED", n, was=b["formulas"][n], now=str(c.value), cell=here)
            continue
        if c.data_type == "f":
            add("FORMULA_IN_INPUT", n, cell=here, now=str(c.value)); continue
        if c.value is None:
            add("NOT_A_NUMBER", n, cell=here, now=""); continue
        try:
            v = D(str(c.value))
        except Exception:
            add("NOT_A_NUMBER", n, cell=here, now=str(c.value)); continue
        if not v.is_finite():
            add("NON_FINITE", n, cell=here, now=str(c.value)); continue
        if v != D(b["values"][n]):
            changes.append({"name": n, "cell": here, "old": b["values"][n], "new": str(v), "mapped": mapping.get(n)})
    ins = wb["Inputs"] if "Inputs" in wb.sheetnames else None
    if ins is not None:
        for k in ("ENTITY", "CURRENCY", "UNIT"):
            if k in names and str(ins[names[k][0][1].replace("$", "")].value) != b["meta"][k]:
                add("CURRENCY_OR_UNIT_CHANGED", k, was=b["meta"][k], now=str(ins[names[k][0][1].replace("$", "")].value))
        now = _rows(ins, b["periods"])
        for j, (x, y) in enumerate(zip(b["period_rows"], now)):
            if x != y:
                add("PERIOD_CHANGED", b["periods"][j], was=x, now=y)
    extras = [s_ for s_ in wb.sheetnames if s_ not in b["sheets"]] + [f"name:{n}" for n in names if n not in b["names"]]
    other = []
    known = set(b["cells"].values())
    for ws in wb.worksheets:
        if ws.title in ("_template",) + tuple(EXPLAIN_SHEET.values()) or ws.title not in b["sheets"]:          # R03-43 xw: the explanation sheet is text (protected by the projection)
            continue
        for row in ws.iter_rows():
            for c in row:
                if c.value is None:
                    continue
                addr = f"{ws.title}!{c.coordinate}"
                if addr in known or c.coordinate in ("A1",) or (ws.title == "Inputs" and (c.row in (9, 16, 17, 18, 19) or c.column == 1 or c.coordinate in ("B2", "B3", "B4", "B5"))) or (ws.title == "Model" and c.column == 1) or (ws.title == "Result" and c.column == 1):
                    continue
                other.append(addr)
    blocking = sorted({f["code"] for f in findings if f["code"] in BLOCKING})
    return {"findings": findings, "changes": changes, "unsupported_additions": extras + other, "blocking": bool(blocking), "blocking_codes": blocking}


def _trusted(desk, rec):
    b = rec["body"]
    if b.get("projection"):
        return b["projection"], set(b.get("editable_cells") or [])
    from v9.delta import wbfund as WB
    try:
        data = (_dir(desk) / b["file"]).read_bytes()
    except OSError:
        return None, None
    if _sha(data) != b["sha256"]:
        return None, None
    return WB.projection(data), {b["baseline"]["cells"][n] for n in b["baseline"]["values"]}


def _with_projection(desk, data, rec, d: dict) -> dict:
    """Default-deny comparison with the trusted projection; its findings are blocking and also cover what the named-cell diff
    above does not look at (template identity, labels, any sheet, any cell)."""
    from v9.delta import wbfund as WB, wbproj as WP
    trusted, editable = _trusted(desk, rec); fs = list(d["findings"])
    if trusted is None:
        fs.append({"code": "REEXPORT_REQUIRED", "name": "export", "detail": "this export has no trusted projection and its original file is not available unchanged; export the workbook again"})
    else:
        from v9.delta import isolation as ISO
        try:
            got = WB.returned_projection(data)                                  # R03-48 wp: computed by the protected reader
            probs = WP.compare(trusted, got, editable)
        except WP.Ambiguous as exc:
            probs = [(exc.code, exc.detail)]
        except ISO.IsolationRefusal:
            raise                                                                # the reader is unavailable or failed: refuse, never a guessed finding
        except DeltaRefusal as exc:
            probs = [("WB_FORBIDDEN", str(exc))]
        for code, detail in probs:
            fs.append({"code": PROJ_CODES.get(code, "AMBIGUOUS"), "name": detail.split(":", 1)[0], "detail": detail})
    blocking = sorted({f["code"] for f in fs if f["code"] in BLOCKING})
    return dict(d, findings=fs, blocking=bool(blocking), blocking_codes=blocking)


def preview_scenario(desk, ins: dict, names: list) -> dict:
    """Selected compatible edits on the saved calendar through the existing engine. Source-backed values replaced by these edits are listed with their originals."""
    if ins.get("state") != "MAPPED":
        raise DeltaRefusal("WB_RETURN", "this workbook is not linked to an export, so no scenario can be built")
    if ins["blocking"]:
        raise DeltaRefusal("WB_RETURN", "the workbook is refused for adoption: " + ", ".join(ins["blocking_codes"]) + ". Nothing was built; fix the listed cells or use the original export.")
    chosen = [c for c in ins["changes"] if c["name"] in names]
    missing = [n for n in names if n not in {c["name"] for c in ins["changes"]}]
    if missing or not chosen:
        raise DeltaRefusal("WB_RETURN", f"choose at least one changed input; not changed or unknown: {missing}")
    unmapped = [c["name"] for c in chosen if not c["mapped"]]
    if unmapped:
        raise DeltaRefusal("WB_RETURN", f"no calendar item is mapped to: {unmapped}")
    sc = R.ResearchStore(desk.root).get(ins["export"]["schedule"]["id"], ins["export"]["schedule"]["rev"]); cal = {k: v for k, v in sc["body"].items() if k not in ("project", "derived_from")}; new = copy.deepcopy(cal); replaced = []
    exr = R.ResearchStore(desk.root).get(ins["export_record"]) if ins.get("export_record") else None
    if exr is not None:                                                    # R03-43 xw (R0343-XW-01): an export made before the repair is checked at return
        meta = exr["body"]["baseline"]["meta"]; bad = unit_mismatch(meta["CURRENCY"], meta["UNIT"], cal, {c["name"]: c["mapped"] for c in chosen})
        if bad:
            raise DeltaRefusal("WB_UNIT_MISMATCH", "; ".join(bad) + "; nothing was built or saved")
    for c in chosen:
        it = next(i for i in new["items"] if i["id"] == c["mapped"]["item"]); replaced.append({"name": c["name"], "item": it["id"], "field": c["mapped"]["field"], "original": it.get(c["mapped"]["field"]), "original_status": it.get("status"), "original_source": it.get("source"), "new": c["new"]})
        new = PC.set_field(new, it["id"], c["mapped"]["field"], c["new"]); nit = next(i for i in new["items"] if i["id"] == c["mapped"]["item"]); nit["status"] = "ASSUMED"; nit["source"] = {"manual_assumption_from_workbook": ins["sha256"], "cell": c["cell"], "replaces": {"value": replaced[-1]["original"], "source": replaced[-1]["original_source"]}}
    a, b = PC.run(cal), PC.run(new)
    latest = max(R.ResearchStore(desk.root).history(sc["id"]), key=lambda r_: r_["revision"])                   # R03-42 wi (R0342-WI-03): a return of a superseded calendar revision is said, and not saved
    stale = None if latest["revision"] == sc["revision"] else {"export_based_on": f'{sc["id"]}@{sc["revision"]}', "current": f'{latest["id"]}@{latest["revision"]}'}
    edit = _edit_key(ins, names); earlier = earlier_saves(desk, ins["export"]["export_id"])
    return {"schedule": {"id": sc["id"], "rev": sc["revision"]}, "name": sc["name"], "replaced": replaced, "old": {"status": a["status"], "worst": a["worst"]}, "new": {"status": b["status"], "worst": b["worst"]}, "calendar": new, "preview_id": w.digest({"cal": PC.digest(new), "from": ins["sha256"], "names": sorted(names)}),
            "stale": stale, "same_edit_saved": next((x_ for x_ in earlier if x_["edit"] == edit), None),
            "other_edits_saved": [x_ for x_ in earlier if x_["edit"] != edit], "edit": edit}               # R03-44 yi (R0343-XW-06): shown before a second, different edit is saved


def _edit_key(ins: dict, names: list) -> list:
    """The semantic identity of a return: which named inputs were adopted and their new values (not the file's bytes)."""
    return sorted([c["name"], c["new"]] for c in ins["changes"] if c["name"] in names)


def earlier_saves(desk, export_id: str) -> list:
    """R03-43 xw (R0343-XW-02): every calendar already saved from returns of this export, with its identity and edit, so that the same
    edit returned again in another file (a second Save As: different bytes, same values) opens the saved calendar instead of writing a
    duplicate. R03-44 yi (R0343-XW-06): a DIFFERENT edit of the same export is previewed with these identities listed (preview_scenario
    'other_edits_saved'); saving it still creates a separate alternative calendar and never replaces one of them."""
    out = {}
    for r_ in R.ResearchStore(desk.root).records("WB_RETURN"):
        b_ = r_["body"]
        if b_.get("kind") != "RETURN" or (b_.get("export") or {}).get("export_id") != export_id:
            continue
        ed = sorted([c["name"], c["new"]] for c in b_.get("changes", []) if c["name"] in (b_.get("selected") or []))
        key = (b_["scenario"]["id"], b_["scenario"]["rev"])
        if key not in out:
            sc_ = R.ResearchStore(desk.root).get(*key)
            out[key] = {"schedule": f"{key[0]}@{key[1]}", "id": key[0], "rev": key[1], "name": sc_["name"], "edit": ed, "returned_sha256": [b_["returned_sha256"]]}
        elif b_["returned_sha256"] not in out[key]["returned_sha256"]:
            out[key]["returned_sha256"].append(b_["returned_sha256"])
    return list(out.values())


STALE_TEXT = {"en": "This workbook was exported from revision {a} of the calendar; the calendar is now at {b}. The comparison above is against the older revision, and nothing can be saved from it. Export a new workbook from the current calendar and enter the change there.",
              "fr": "Ce classeur a été exporté à partir de la révision {a} du calendrier ; le calendrier en est maintenant à {b}. La comparaison ci-dessus porte sur l’ancienne révision, et rien ne peut en être enregistré. Exportez un nouveau classeur à partir du calendrier actuel et saisissez-y la modification."}


def require_project(ins: dict, pid: str) -> None:
    """R03-49 wp (wrong-project input, order s4): a returned workbook is read and saved only from the project its trusted export record
    names. Before, opening it from another project's page previewed it there and Save wrote the calendar into the exporting project and
    listed it as a member of the project on screen. The funding route already refuses this (WB_WRONG_FORK)."""
    exp = (ins.get("export") or {}).get("project")
    if exp is not None and exp != pid:
        raise DeltaRefusal("WB_RETURN_OTHER_PROJECT", f"this workbook was exported from project {exp}, not {pid}; open it from project {exp}; nothing was saved")


def save_scenario(desk, ins: dict, names: list, preview_id: str, *, name: str = "") -> dict:
    p = preview_scenario(desk, ins, names)
    if p["preview_id"] != preview_id:
        raise DeltaRefusal("PREVIEW_STALE", "the workbook or the selected cells changed after this preview")
    if p.get("same_edit_saved"):                                             # R03-43 xw (R0343-XW-02): the same edit in another Save As (different bytes) is not a second calendar
        x_ = p["same_edit_saved"]; sc0 = R.ResearchStore(desk.root).get(x_["id"], x_["rev"])
        return {"schedule": sc0, "record": None, "state": "ALREADY_SAVED"}
    if p.get("stale"):
        raise DeltaRefusal("WB_RETURN_STALE", f'the calendar was revised after this workbook was exported ({p["stale"]["export_based_on"]} is now {p["stale"]["current"]}); export a new workbook from the current calendar and enter the change there; nothing was saved')
    sc = PC.save(desk, p["calendar"], derived_from={"workbook_return": ins["sha256"], "from_calendar": p["schedule"]}, name=name or f'{p["name"]} (from returned workbook)', project=ins["export"]["project"])
    rt = R.ResearchStore(desk.root).save("WB_RETURN", {"schema": SCHEMA, "kind": "RETURN", "project": ins["export"]["project"], "export": ins["export"], "returned_sha256": ins["sha256"], "filename": ins["filename"], "findings": ins["findings"], "changes": ins["changes"], "selected": names, "scenario": {"id": sc["id"], "rev": sc["revision"]}, "recalculation": ins["recalculation"], "not_a_fact_review": True, "not_a_workbook_approval": True}, name=f'Returned workbook {ins["sha256"][:8]}')
    return {"schedule": sc, "record": rt, "state": "SAVED"}


def recalc_compare(data: bytes, expected: dict, workdir) -> dict:
    """LibreOffice under the existing network-denied filter, compared with a separately written expectation. If it cannot run, the state says so and no result is implied."""
    r = X.recalc(data, workdir)
    if r["status"] != "RECALCULATED":
        return {"state": "NOT_RECALCULATED", "reason": r.get("reason") or r.get("status")}
    return {"state": "RECALCULATED", "isolation": r.get("isolation"), "check": X.compare_expected(r["values"], expected), "values": r["values"]}


# ---------------------------------------------------------------- R1: formula lineage inside the declared template grammar
_TOK = re.compile(r'\s*(?:(?P<num>\d+(?:\.\d+)?)|(?P<name>[A-Za-z_][A-Za-z0-9_.]*)|(?P<str>"[^"]*")|(?P<op>>=|<=|<>|[-+*/(),>=<]|\[))')
_FUNCS = {"MIN", "IF"}
_CELL = re.compile(r"^[A-Z]{1,3}\d+$")


def _names_in(formula: str) -> tuple:
    s = (formula or "").lstrip("="); i = 0; names = []; bad = None; prev_name = None
    while i < len(s):
        m = _TOK.match(s, i)
        if not m:
            return names, f"UNPARSED:{s[i:i + 12]}"
        i = m.end(); name = m.group("name"); op = m.group("op")
        if op == "[":
            return names, "EXTERNAL_REFERENCE"
        if op == "(" and prev_name is not None:
            if prev_name not in _FUNCS:
                bad = f"UNKNOWN_FUNCTION:{prev_name}"
            prev_name = None; continue
        if prev_name is not None:
            if not _CELL.match(prev_name):
                names.append(prev_name)
            else:
                bad = bad or f"CELL_REFERENCE:{prev_name}"
            prev_name = None
        if name:
            prev_name = name
    if prev_name is not None:
        if _CELL.match(prev_name):
            bad = bad or f"CELL_REFERENCE:{prev_name}"
        else:
            names.append(prev_name)
    return names, bad


def trace(desk, data: bytes, name: str) -> dict:
    """From one named result back to the inputs it depends on, parsing only the template's own formula grammar. Unknown functions, cell references, external references and cycles are not reported as a verified lineage."""
    from v9.delta import isolation as ISO
    X.inspect_package(data)
    wb = ISO.load_workbook(data, data_only=False, keep_links=False); names = _names(wb); idv = wb["_template"][ID_CELL].value if "_template" in wb.sheetnames else None
    exp = _find_export(desk, json.loads(idv)["export_id"]) if idv else None; mapping = (exp or {"body": {"mapping": {}}})["body"]["mapping"]
    sc = None
    if exp:
        s_ = exp["body"]["schedule"]; sc = R.ResearchStore(desk.root).get(s_["id"], s_["rev"])
    chain = []; inputs = []; problems = []
    def visit(n, path):
        if n in path:
            problems.append({"code": "CYCLE", "at": n}); return
        if n not in names:
            problems.append({"code": "UNKNOWN_NAME", "at": n}); return
        sh, ref = names[n][0]
        if sh not in wb.sheetnames:                                          # R03-42 wi (R0342-WI-01): not a verified lineage, never a crash
            problems.append({"code": "SHEET_MISSING", "at": n}); return
        c = wb[sh][ref.replace("$", "")]
        if c.data_type == "f":
            refs, bad = _names_in(str(c.value)); chain.append({"name": n, "cell": f'{sh}!{ref.replace("$", "")}', "formula": str(c.value), "depends_on": refs})
            if bad:
                problems.append({"code": bad, "at": n})
            for r in refs:
                visit(r, path | {n})
        else:
            m = mapping.get(n); it = next((i for i in (sc or {"body": {"items": []}})["body"]["items"] if m and i["id"] == m["item"]), None)
            inputs.append({"name": n, "cell": f'{sh}!{ref.replace("$", "")}', "value": str(c.value), "calendar_item": (m or {}).get("item"), "status": (it or {}).get("status"), "source": (it or {}).get("source")})
    visit(name, frozenset())
    uniq = {}
    for i in inputs:
        uniq[i["name"]] = i
    return {"name": name, "chain": chain, "inputs": list(uniq.values()), "problems": problems, "verified_lineage": not problems, "state": "LINEAGE_OK" if not problems else "UNSUPPORTED_LINEAGE"}
