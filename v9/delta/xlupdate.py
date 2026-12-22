"""F4 — supported Excel update workflow for ONE documented template ("yuclaw.thesis-inputs/1"); not an importer of arbitrary
workbooks. Flow: filing change → visible financial delta → cell-level proposal → draft download → explicitly approved
copy → independent recalculation.

Template contract (see TEMPLATE_DOC): sheet "Inputs" holds the metadata cells and one literal input cell per declared
slot and period, each a single-cell defined name; sheets "Model" and "Result" hold formulas only; hidden sheet
"_template" lists every declared cell. Validation never executes anything: the package is inspected as a zip first
(macros and external links refused), then read with openpyxl. Entity, currency, unit, periods and template id must
match the thesis; input cells must be literals; formula cells must still be formulas.

Writing a new workbook copy requires an approval bound to the exact proposal digest, workbook baseline (file sha256 and
input-cell digest), cell diff digest and source versions. The original is never opened for writing and is checked
byte-for-byte before and after. Outputs are unique; a repeated delivery under the same approval returns the same copy
(idempotent); an approval cannot be replayed onto another proposal or baseline. Approvals live in an append-only store;
this module never creates one by itself."""
from __future__ import annotations

import contextlib
import csv
import hashlib
import io
import json
import pathlib
import re
import shutil
import subprocess
import zipfile
from decimal import Decimal as D

from v9.delta import thesis as T, workspace as w
from v9.delta.contracts import DeltaRefusal
from v9.delta.store import now_ts

TEMPLATE_ID = "yuclaw.thesis-inputs/1"
SLOTS = (("OC", "operating_cash_before_interest", {"en": "Operating cash before interest", "fr": "Trésorerie d'exploitation avant intérêts"}),
         ("CAPEX", "capex", {"en": "Capital spending", "fr": "Investissements"}),
         ("INT", "cash_interest", {"en": "Cash interest", "fr": "Intérêts payés"}),
         ("PRIN", "principal", {"en": "Scheduled principal", "fr": "Principal prévu"}),
         ("DIST", "distributions", {"en": "Dividends and other distributions", "fr": "Dividendes et autres distributions"}))
META = ("TPL_ID", "ENTITY", "CURRENCY", "UNIT", "THRESHOLD", "OPENING")
TEMPLATE_DOC = {"en": "YUCLAW thesis-input template 1: Inputs!B2:B7 metadata (template id, entity, currency, unit, threshold, opening cash), "
                      "one row per slot (operating cash before interest, capex, cash interest, scheduled principal, distributions) and one column per period; "
                      "Model computes closing cash = previous + operating cash − capex − interest − principal − distributions and margin = closing − threshold; "
                      "Result gives the minimum margin and HOLDS/FAILS. Only Inputs cells may be edited.",
                "fr": "Modèle d'entrées de thèse YUCLAW 1 : Inputs!B2:B7 métadonnées (identifiant, entité, devise, unité, seuil, trésorerie d'ouverture), "
                      "une ligne par poste et une colonne par période ; Model calcule la trésorerie de clôture et la marge ; Result donne la marge minimale et TIENT/ÉCHOUE. "
                      "Seules les cellules Inputs sont modifiables."}
MACRO_PARTS = ("xl/vbaProject.bin", "xl/vbaProjectSignature.bin")
TOL = D("0.0000005")


def _tol(spec) -> D:
    """R03-33: a spec/3 (full exact) question compares workbook inputs exactly — no tolerance hides a cent; legacy keeps its recorded tolerance."""
    return D(0) if T.spec_full(spec) else TOL


def _excel_exact(spec, values: dict):
    """R03-33: under the full exact contract a value a spreadsheet number cannot hold exactly (a fraction, or more than 15 significant
    digits) is refused with a reason instead of being written as a rounded binary double."""
    if not T.spec_full(spec):
        return
    bad = [k for k, v in values.items() if v is not None and ("/" in str(v) or len(str(v).replace("-", "").replace(".", "").lstrip("0") or "0") > 15)]
    if bad:
        raise DeltaRefusal("TEMPLATE_PRECISION", f"these exact values cannot be held by a spreadsheet number without rounding: {', '.join(sorted(bad)[:6])}; the workbook was not written (the YUCLAW result stays exact)")


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _canon(x) -> str:
    return json.dumps(x, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def digest(x) -> str:
    return _sha(_canon(x).encode("utf-8"))


def _key(p: str) -> str:
    if not re.match(r"^[A-Za-z0-9]+$", p):
        raise DeltaRefusal("TEMPLATE_PERIOD", f"period key {p!r} cannot be used in a defined name")
    return p


# ---------------------------------------------------------------- values from the thesis engine

def flows(spec: dict, case: dict, assumptions: dict | None = None) -> dict:
    """Per-period template inputs from the engine run of a thesis (base scenario unless assumptions are given).
    Only single-account cases are supported: restricted accounts need the full YUCLAW model, not this template."""
    if [a_["kind"] for a_ in case.get("accounts", [])] != ["unrestricted"]:
        raise DeltaRefusal("TEMPLATE_UNSUPPORTED_CASE", "this template models one unrestricted cash account; cases with restricted accounts stay in the YUCLAW model")
    a = assumptions or T.engine_assumptions(spec); ev = T.evaluate(spec, case, a); res = ev["_res"]
    years = [p["period"] for p in ev["periods"] if not p.get("checkpoint")]
    vals = {"OPENING": str(D(a["opening_usable_cash"]))}
    for code, fld, _ in SLOTS:
        for y in years:
            wf = res["waterfall"][y]
            v = (a.get("distributions") or {}).get(y, "0") if fld == "distributions" else wf[fld]
            vals[f"IN_{code}_{_key(y)}"] = str(D(v))
    closing = {y: res["waterfall"][y]["closing_usable_cash"] for y in years}
    return {"periods": years, "values": vals, "closing": closing, "status": ev["status"], "binding_margin": ev["binding_margin"], "binding_period": ev["binding_period"]}


# ---------------------------------------------------------------- period identity (R03-8 P1): what interval each column stands for

PERIOD_SCHEMA = "yuclaw.period-identity/1"
FLOW_SLOTS = {code for code, _f, _l in SLOTS}                    # every per-period slot is a flow over the column's interval


def _iso(d):
    import datetime as _dt
    try:
        return _dt.date.fromisoformat(str(d)) if d else None
    except ValueError:
        return None


def _plus_months(d, n):
    import calendar, datetime as _dt
    y, m = divmod(d.month - 1 + n, 12); y += d.year; m += 1
    return _dt.date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def _months(a, b):
    """Whole months from a (first day) through b (last day), else None."""
    import datetime as _dt
    if a is None or b is None or a.day != 1 or (b + _dt.timedelta(days=1)).day != 1:
        return None
    return (b.year - a.year) * 12 + b.month - a.month + 1


def _currency_unit(u) -> tuple:
    """('CAD', 'million') from 'CAD millions', 'CAD_million', 'CAD millions; million shares' or 'USD (financial statements)'."""
    s = str(u or "").split(";")[0]
    cur = (re.search(r"\b([A-Z]{3})\b", s.replace("_", " ")) or [None, None])[1]
    sc = next((k for k in ("thousand", "million", "billion") if k in s.lower()), "unit" if cur else None)
    return cur, sc


def period_identity(spec: dict, case: dict, keys: list) -> dict:
    """Interval, measure, unit/currency, entity and scenario of each template column, derived from the case — never from a
    label. Dates come from an explicit start/end, a calendar key (2027, 2026Q4, 2026H2, 2026R) or a relative key
    (Y1, Y3..Y5 after the opening balance date); a declared end that disagrees with the derived one is a problem, not a fix."""
    import datetime as _dt
    one = _dt.timedelta(days=1); probs = []
    acct = next((a_ for a_ in case.get("accounts", []) if a_["kind"] == "unrestricted"), {}) or {}
    odate = _iso((acct.get("opening") or {}).get("date"))
    cc = case.get("currency"); ccur = _currency_unit(cc.get("reporting") if isinstance(cc, dict) else cc)[0] if cc else None
    scur, sscale = _currency_unit(spec.get("unit")); kcur, kscale = _currency_unit(case.get("unit"))
    if spec.get("currency") and scur and spec["currency"] != scur:
        probs.append(f"CURRENCY_MISMATCH: thesis currency {spec['currency']} vs thesis unit {spec.get('unit')!r}")
    if ccur and ccur != spec.get("currency"):
        probs.append(f"CURRENCY_MISMATCH: case reports {ccur}, thesis is in {spec.get('currency')}")
    if kcur and (kcur, kscale) != (scur, sscale):
        probs.append(f"UNIT_MISMATCH: case unit {case.get('unit')!r} vs thesis unit {spec.get('unit')!r}")
    byk = {p_["key"]: p_ for p_ in case.get("periods", [])}; rows = []; prev_end = odate
    for k in keys:
        p = byk.get(k, {}); start = _iso(p.get("start")); end = None; how = "EXPLICIT" if start else None
        measure = "POINT_IN_TIME" if (p.get("checkpoint") or p.get("measure") == "POINT_IN_TIME") else (p.get("measure") or "DURATION")
        m = re.match(r"^(\d{4})(?:(Q)([1-4])|(H)([12])|(R))?$", str(k)); ry = re.match(r"^Y(\d+)$", str(p.get("from") or k))
        if m:
            y = int(m.group(1))
            if m.group(2):
                s_ = _dt.date(y, 3 * int(m.group(3)) - 2, 1); e_ = _plus_months(s_, 3) - one
            elif m.group(4):
                s_ = _dt.date(y, 6 * int(m.group(5)) - 5, 1); e_ = _plus_months(s_, 6) - one
            elif m.group(6):
                s_ = (prev_end + one) if prev_end else None; e_ = _dt.date(y, 12, 31)
            else:
                s_ = _dt.date(y, 1, 1); e_ = _dt.date(y, 12, 31)
            start = start or s_; end = e_; how = how or "CALENDAR_KEY"
        elif ry:
            to = re.match(r"^Y(\d+)$", str(p.get("to") or p.get("from") or k)); n = int(to.group(1)) - int(ry.group(1)) + 1 if to else 1
            start = start or ((prev_end + one) if prev_end else None); end = (_plus_months(start, 12 * n) - one) if start else None; how = how or "RELATIVE_TO_OPENING"
        dend = _iso(p.get("end"))
        if dend and end and dend != end:
            probs.append(f"PERIOD_END_INCONSISTENT: {k} declares end {dend} but its interval ends {end}")
        end = end or dend
        if start and prev_end and start != prev_end + one:
            probs.append(f"PERIOD_GAP_OR_OVERLAP: {k} starts {start}, previous interval ends {prev_end}")
        if start and end and end < start:
            probs.append(f"PERIOD_EMPTY: {k} ends before it starts")
        if measure != "DURATION":
            probs.append(f"PERIOD_MEASURE_MISMATCH: {k} is {measure}; template columns hold flows over an interval")
        rows.append({"key": k, "start": start.isoformat() if start else None, "end": end.isoformat() if end else None, "days": (end - start).days + 1 if start and end else None,
                     "months": _months(start, end), "measure": measure, "derived_from": how or "UNDATED", "label": p.get("label")})
        prev_end = end
    dated = bool(rows) and all(r_["start"] and r_["end"] for r_ in rows)
    return {"schema": PERIOD_SCHEMA, "entity": spec.get("entity"), "currency": spec.get("currency"), "unit": spec.get("unit"), "scenario": "BASE (the thesis's base assumptions)",
            "opening": {"measure": "POINT_IN_TIME", "date": odate.isoformat() if odate else None}, "threshold": {"measure": "POINT_IN_TIME", "at": "each column's end"},
            "flow_slots": sorted(FLOW_SLOTS), "periods": rows, "dated": dated, "problems": probs}


def identity_differences(a: dict, b: dict) -> list:
    """Why two identities do not describe the same columns. Labels are compared only when the intervals are undated —
    they are never accepted as proof of the same interval."""
    d = [f"{k}: {a.get(k)!r} → {b.get(k)!r}" for k in ("entity", "currency", "unit", "scenario") if a.get(k) != b.get(k)]
    if a["opening"]["date"] != b["opening"]["date"]:
        d.append(f"opening balance date: {a['opening']['date']} → {b['opening']['date']}")
    if a["dated"] != b["dated"]:
        d.append("one side has dated intervals, the other does not")
    if [r_["key"] for r_ in a["periods"]] != [r_["key"] for r_ in b["periods"]]:
        d.append(f"columns {[r_['key'] for r_ in a['periods']]} → {[r_['key'] for r_ in b['periods']]}")
    for x, y in zip(a["periods"], b["periods"]):
        for f in ("start", "end", "measure") + (() if a["dated"] and b["dated"] else ("label",)):
            if x.get(f) != y.get(f):
                d.append(f"{x['key']} {f}: {x.get(f)} → {y.get(f)}")
    return d


def _identity_core(i: dict) -> dict:
    return {k: v for k, v in i.items() if k != "periods"} | {"periods": [{k: v for k, v in r_.items() if k != "label"} for r_ in i["periods"]]}


def source_context_problems(src: dict, slot: str, col: dict | None, ident: dict) -> list:
    """A source may declare what it measures: measure, period {start, end}, as_of date, currency/unit. A declared context that
    does not fit the target cell (a balance into a flow, nine months into a year, another currency/scale) is refused."""
    out = []; ctx = src.get("context") or {}
    if not ctx:
        return out
    want = "POINT_IN_TIME" if slot == "OPENING" else "DURATION"
    if ctx.get("measure") and ctx["measure"] != want:
        out.append(f"{src.get('source_id')}: a {ctx['measure']} value cannot fill a {want} cell ({slot})")
    if want == "DURATION" and col and ctx.get("period"):
        if (ctx["period"].get("start"), ctx["period"].get("end")) != (col["start"], col["end"]):
            out.append(f"{src.get('source_id')}: measures {ctx['period'].get('start')}–{ctx['period'].get('end')}, the column {col['key']} is {col['start']}–{col['end']}")
    if want == "POINT_IN_TIME" and ctx.get("as_of") and ctx["as_of"] != ident["opening"]["date"]:
        out.append(f"{src.get('source_id')}: a balance at {ctx['as_of']}, the opening balance date is {ident['opening']['date']}")
    if ctx.get("unit") and _currency_unit(ctx["unit"]) != _currency_unit(ident["unit"]):
        out.append(f"{src.get('source_id')}: unit {ctx['unit']!r} is not {ident['unit']!r}")
    return out


# ---------------------------------------------------------------- template writer (existing openpyxl writer path)

def make_template(spec: dict, case: dict, values: dict, periods: list, *, title: str, lang: str = "en") -> bytes:
    from openpyxl import Workbook
    from openpyxl.workbook.defined_name import DefinedName
    wb = Workbook(); ws = wb.active; ws.title = "Inputs"; L = (lambda d: d["fr" if lang == "fr" else "en"])
    names = {}
    def name(n, sheet, ref):
        aref = re.sub(r"(\d+)", r"$\1", ref); wb.defined_names[n] = DefinedName(n, attr_text=f"'{sheet}'!${aref}"); names[n] = f"{sheet}!{ref}"   # no backslash inside the f-string (py3.10)
    from v9.delta import export as EX                                  # R03-17a: untrusted text is written through the shared typed writer
    EX.put_text(ws, 1, 1, title)
    _excel_exact(spec, dict(values, THRESHOLD=str(spec["threshold"])))
    meta = {"TPL_ID": TEMPLATE_ID, "ENTITY": spec["entity"], "CURRENCY": spec["currency"], "UNIT": spec["unit"], "THRESHOLD": D(str(spec["threshold"])), "OPENING": D(values["OPENING"])}
    for i, k in enumerate(META, start=2):
        ws[f"A{i}"] = k; name(k, "Inputs", f"B{i}")
        (EX.put_text(ws, i, 2, meta[k]) if isinstance(meta[k], str) else ws.cell(row=i, column=2, value=meta[k]))
    ws["A9"] = "period"
    cols = [chr(ord("B") + j) for j in range(len(periods))]
    for j, (c, p) in enumerate(zip(cols, periods)):
        EX.put_text(ws, 9, 2 + j, p)
    inputs = []
    for r, (code, _f, lab) in enumerate(SLOTS, start=10):
        ws[f"A{r}"] = L(lab)
        for c, p in zip(cols, periods):
            n = f"IN_{code}_{_key(p)}"; ws[f"{c}{r}"] = D(values[n]); name(n, "Inputs", f"{c}{r}"); inputs.append(n)
    ident = period_identity(spec, case, periods)           # visible interval rows (informational; the declaration below is checked against the case)
    ws["A16"] = L({"en": "period start", "fr": "début de période"}); ws["A17"] = L({"en": "period end", "fr": "fin de période"}); ws["A18"] = L({"en": "measure", "fr": "mesure"})
    for c, r_ in zip(cols, ident["periods"]):
        ci = ord(c) - ord("A") + 1; EX.put_text(ws, 16, ci, r_["start"] or "undated"); EX.put_text(ws, 17, ci, r_["end"] or "undated"); EX.put_text(ws, 18, ci, r_["measure"])
    ws["A19"] = L({"en": "opening balance date", "fr": "date du solde d'ouverture"}); EX.put_text(ws, 19, 2, ident["opening"]["date"] or "undated")
    m = wb.create_sheet("Model"); m["A1"] = "closing cash"; m["A2"] = "margin"
    formulas = []
    for j, (c, p) in enumerate(zip(cols, periods)):
        prev = "OPENING" if j == 0 else f"CLOSE_{_key(periods[j - 1])}"
        k = _key(p)
        m[f"{c}1"] = f"={prev}+IN_OC_{k}-IN_CAPEX_{k}-IN_INT_{k}-IN_PRIN_{k}-IN_DIST_{k}"; name(f"CLOSE_{k}", "Model", f"{c}1")
        m[f"{c}2"] = f"=CLOSE_{k}-THRESHOLD"; name(f"MARGIN_{k}", "Model", f"{c}2"); formulas += [f"CLOSE_{k}", f"MARGIN_{k}"]
    rs = wb.create_sheet("Result"); rs["A1"] = "minimum margin"; rs["A2"] = "status"
    rs["B1"] = "=MIN(" + ",".join(f"MARGIN_{_key(p)}" for p in periods) + ")"; name("MIN_MARGIN", "Result", "B1")
    rs["B2"] = '=IF(MIN_MARGIN>=0,"HOLDS","FAILS")' if spec["operator"] == ">=" else '=IF(MIN_MARGIN>0,"HOLDS","FAILS")'; name("STATUS", "Result", "B2"); formulas += ["MIN_MARGIN", "STATUS"]
    for s_ in (ws, m, rs):                                               # R03-35: readable labels; widths only (cosmetic for the return check)
        s_.column_dimensions["A"].width = 44
        for c in cols or ["B"]:
            s_.column_dimensions[c].width = 24
    t = wb.create_sheet("_template"); t.sheet_state = "hidden"
    t["A1"] = TEMPLATE_ID; t["A2"] = _canon({"meta": list(META), "inputs": inputs, "formulas": formulas, "periods": periods, "doc": TEMPLATE_DOC["en"], "period_identity": _identity_core(ident)})
    bio = io.BytesIO(); wb.save(bio); return bio.getvalue()


# ---------------------------------------------------------------- validation (no execution)

# R03-21: the legacy (template-1 and mapped) workbook contract declared no size bound before. These bounds sit far above every
# workbook this contract writes or has accepted (template-1 exports are about 10 KB; the largest supplied Excel-saved fixture
# is 8.4 KB) and above the stricter funding-return contract (wbfund.LIMITS: 2 MB / 20 MB), so no previously supported
# workbook is refused by them; they exist so that a file, a pipe or an inflating part cannot be read without limit.
# zipfile stops inflating a member at its declared size, so the declared total bounds what any parser can inflate.
LIMITS = {"file_bytes": 25_000_000, "uncompressed_bytes": 250_000_000, "parts": 10_000, "ratio": 200, "ratio_floor_bytes": 10_000_000}


def inspect_package(data: bytes, filename: str = "") -> dict:
    if filename and not filename.lower().endswith(".xlsx"):
        raise DeltaRefusal("WORKBOOK_TYPE", f"{pathlib.Path(filename).suffix or '(none)'} refused: only .xlsx (no macro-enabled or legacy formats)")
    if len(data) > LIMITS["file_bytes"]:
        raise DeltaRefusal("WORKBOOK_LIMIT", f"the workbook is over {LIMITS['file_bytes']} bytes (refused, not truncated)")
    # R03-48 wp (A15.06): the package itself (zip directory, [Content_Types].xml) is opened only by the protected reader, which applies
    # the same limits and refusals in the same order (iso_worker.xlsx_inspect) and reports them as the same DeltaRefusal codes.
    from v9.delta import isolation as ISO
    return ISO.xlsx_inspect(data, filename, LIMITS, MACRO_PARTS)


_SCALE_FMT = re.compile(r'[0#?],+(?=$|;|\s|\\|_|\*|\)|\[)')


def _display_problems(ws, ref: str, c, name: str) -> list:
    """Display formatting is not metadata: a format that scales (#,##0,, shows 6 for 6,000,000; % multiplies by 100) would make
    the visible number differ from the stored one, so it is refused on mapped cells; so is a hidden row or column."""
    from openpyxl.utils.cell import coordinate_from_string
    out = []; fmt = re.sub(r'"[^"]*"', "", str(c.number_format or "General"))
    if _SCALE_FMT.search(fmt) or "%" in fmt:
        out.append(f"INPUT_DISPLAY_SCALED: {name} ({ws.title}!{ref}) uses the display format {c.number_format!r}, which shows a scaled value; "
                   f"store the amount in the declared UNIT and use a plain number format")
    col, row = coordinate_from_string(ref)
    if (ws.row_dimensions[row].hidden if row in ws.row_dimensions else False) or (ws.column_dimensions[col].hidden if col in ws.column_dimensions else False):
        out.append(f"CELL_HIDDEN: {name} ({ws.title}!{ref}) is in a hidden row or column; unhide it so the reviewed value is the visible one")
    return out


def validate(data: bytes, spec: dict, case: dict, filename: str = "workbook.xlsx") -> dict:
    from v9.delta import isolation as ISO
    inspect_package(data, filename)
    wb = ISO.load_workbook(data, data_only=False, keep_links=False)          # R03-48 wp: read by the protected reader
    if "_template" not in wb.sheetnames or wb["_template"]["A1"].value != TEMPLATE_ID:
        raise DeltaRefusal("TEMPLATE_UNKNOWN", f"not a {TEMPLATE_ID} workbook")
    decl = json.loads(wb["_template"]["A2"].value)
    if "Inputs" not in wb.sheetnames:
        raise DeltaRefusal("TEMPLATE_INVALID", "INPUTS_SHEET_MOVED: this workbook has no sheet named Inputs; if you moved the input table, map it explicitly (workbook mapping)")
    def cell(n):
        dn = wb.defined_names.get(n)
        if dn is None:
            raise DeltaRefusal("TEMPLATE_CELL_MISSING", n)
        dests = list(dn.destinations)
        if len(dests) != 1 or ":" in dests[0][1]:
            raise DeltaRefusal("TEMPLATE_CELL_NOT_SINGLE", n)
        sh, ref = dests[0]; ref = ref.replace("$", "")
        if sh not in wb.sheetnames:                                  # R03-42 wi (R0342-WI-01): a deleted template sheet is a typed refusal, never a crash
            raise DeltaRefusal("TEMPLATE_INVALID", f"SHEET_MISSING: {n} refers to the sheet {sh!r}, which is not in this workbook; the template's Inputs, Model and Result sheets are all required (download a fresh template)")
        return sh, ref, wb[sh][ref]
    why = []; inputs = {}; formulas = {}
    meta = {k: cell(k)[2].value for k in META}
    exp = {"TPL_ID": TEMPLATE_ID, "ENTITY": spec["entity"], "CURRENCY": spec["currency"], "UNIT": spec["unit"]}
    for k, v in exp.items():
        if str(meta[k]) != v:
            why.append(f"{k}_MISMATCH: workbook {meta[k]!r} vs thesis {v!r}")
    want = [p["period"] for p in T.evaluate(spec, case, T.engine_assumptions(spec))["periods"] if not p.get("checkpoint")]
    if decl["periods"] != want:
        why.append(f"PERIOD_MISMATCH: workbook {decl['periods']} vs thesis {want}")
    for shn in ("Inputs", "Model", "Result"):
        if shn in wb.sheetnames and wb[shn].sheet_state != "visible":
            why.append(f"SHEET_HIDDEN: {shn} is {wb[shn].sheet_state}; a hidden sheet's cells cannot be reviewed — unhide it")
    for n in decl["inputs"] + ["THRESHOLD", "OPENING"]:
        sh, ref, c = cell(n)
        if sh != "Inputs":
            why.append(f"INPUT_OUTSIDE_INPUTS_SHEET: {n} at {sh}!{ref}")
        if c.data_type == "f":
            why.append(f"INPUT_IS_FORMULA: {n} ({sh}!{ref}) must be a literal")
        if c.data_type in ("s", "b") and c.value is not None:
            why.append(f"INPUT_NOT_NUMBER: {n} ({sh}!{ref}) holds {'text' if c.data_type == 's' else 'a true/false value'} {c.value!r}; enter a number (an empty cell means 'no value')")
        why += _display_problems(wb[sh], ref, c, n)
        try:
            inputs[n] = str(D(str(c.value))) if c.value is not None else None
        except Exception:                                                  # noqa: BLE001
            why.append(f"INPUT_NOT_NUMBER: {n} = {c.value!r}")
    exp_f = expected_formulas(decl["periods"], spec["operator"]) if isinstance(decl.get("periods"), list) else {}
    for n in decl["formulas"]:
        sh, ref, c = cell(n)
        why += [p_ for p_ in _display_problems(wb[sh], ref, c, n) if p_.startswith("CELL_HIDDEN")]
        if c.data_type != "f":
            why.append(f"FORMULA_REPLACED: {n} ({sh}!{ref}) no longer holds a formula")
        elif _formula_text(c.value) != _formula_text(exp_f.get(n)):         # R03-42 wi (R0342-WI-02); IR42-210: layout whitespace only
            why.append(f"FORMULA_CHANGED: {n} ({sh}!{ref}) differs from the template formula; a copy is written only into the template's own formulas (download a fresh template)")
        formulas[n] = {"cell": f"{sh}!{ref}", "formula": str(c.value)}
    ident = period_identity(spec, case, want); declared = decl.get("period_identity")
    why += ident["problems"]
    if declared is not None:                                  # a workbook written since R03-8 states its intervals; they must be the case's
        why += [f"PERIOD_IDENTITY_MISMATCH: {d_}" for d_ in identity_differences(declared, _identity_core(ident))]
        isht = wb["Inputs"]
        for j, r_ in enumerate(declared["periods"]):
            col = chr(ord("B") + j)
            if (str(isht[f"{col}16"].value), str(isht[f"{col}17"].value), str(isht[f"{col}18"].value)) != (r_["start"] or "undated", r_["end"] or "undated", r_["measure"]):
                why.append(f"PERIOD_ROWS_EDITED: the visible interval of {r_['key']} differs from the template declaration")
    if why:
        raise DeltaRefusal("TEMPLATE_INVALID", "; ".join(why))
    cells = {n: (lambda t_: f"{t_[0]}!{t_[1]}")(cell(n)) for n in inputs}
    return {"template": TEMPLATE_ID, "filename": pathlib.Path(filename).name, "sha256": _sha(data), "bytes": len(data), "entity": meta["ENTITY"], "currency": meta["CURRENCY"],
            "unit": meta["UNIT"], "periods": decl["periods"], "inputs": inputs, "cells": cells, "inputs_digest": digest(inputs), "formulas": formulas,
            "formula_digest": digest(formulas), "macros": "none", "external_links": "none",
            "period_identity": _identity_core(ident), "period_identity_declared": declared is not None}


# ---------------------------------------------------------------- explicit mapping for a relocated template-1 copy (R03-11 W9)
MAPPING_SCHEMA = "yuclaw.workbook-mapping/1"
MAPPING_FIELDS = {"target", "metric", "period", "flow_or_balance", "scenario"}


def _formula_text(f) -> str:
    """R03-42 wi: formula text compared without the leading '=' and without layout whitespace (a spreadsheet application may store
    either); every other character, name and operator must be the template's. IR42-210: whitespace inside a string literal is kept,
    and a space between two references (Excel's intersection operator) is kept as one space; only whitespace next to an operator,
    parenthesis or separator is layout."""
    t = str(f or "").lstrip(); t = t[1:] if t.startswith("=") else t; out = []; i = 0; ops = set("+-*/^&=<>,;:%{}")   # IR42-311: one '=' only
    while i < len(t):
        ch = t[i]
        if ch in ('"', "'"):                                                  # a string literal or a quoted sheet name; a doubled quote escapes it
            j = i + 1
            while j < len(t):
                if t[j] == ch and (j + 1 >= len(t) or t[j + 1] != ch):
                    break
                j += 2 if t[j] == ch else 1
            out.append(t[i:j + 1]); i = j + 1; continue
        if ch.isspace():
            j = i
            while j < len(t) and t[j].isspace():
                j += 1
            prev = out[-1][-1] if out and out[-1] else ""; nxt = t[j] if j < len(t) else ""
            if prev and nxt and prev not in ops and prev != "(" and nxt not in ops and nxt != ")":   # after "(" or before ")" is layout; before "(" is not
                out.append(" ")
            i = j; continue
        out.append(ch); i += 1
    return "".join(out)


def expected_formulas(periods: list, operator: str) -> dict:
    """The exact template-1 formula text (Model and Result) for these periods; anything else is an altered workbook."""
    out = {}
    for j, p in enumerate(periods):
        k = _key(p); prev = "OPENING" if j == 0 else f"CLOSE_{_key(periods[j - 1])}"
        out[f"CLOSE_{k}"] = f"={prev}+IN_OC_{k}-IN_CAPEX_{k}-IN_INT_{k}-IN_PRIN_{k}-IN_DIST_{k}"
        out[f"MARGIN_{k}"] = f"=CLOSE_{k}-THRESHOLD"
    out["MIN_MARGIN"] = "=MIN(" + ",".join(f"MARGIN_{_key(p)}" for p in periods) + ")"
    out["STATUS"] = '=IF(MIN_MARGIN>=0,"HOLDS","FAILS")' if operator == ">=" else '=IF(MIN_MARGIN>0,"HOLDS","FAILS")'
    return out


def _load_named(wb, name):
    dn = wb.defined_names.get(name)
    if dn is None:
        return None
    dests = list(dn.destinations)
    if len(dests) != 1 or ":" in dests[0][1]:
        return "MULTI"
    return dests[0][0], dests[0][1].replace("$", "")


def name_targets(data: bytes) -> dict:
    """What each template name currently resolves to, as a starting point the user must confirm. Never trusted by itself."""
    from v9.delta import isolation as ISO
    inspect_package(data)
    wb = ISO.load_workbook(data, data_only=False, keep_links=False)          # R03-48 wp: read by the protected reader
    if "_template" not in wb.sheetnames or wb["_template"]["A1"].value != TEMPLATE_ID:
        raise DeltaRefusal("TEMPLATE_UNKNOWN", f"not a {TEMPLATE_ID} workbook")
    decl = json.loads(wb["_template"]["A2"].value); out = {}
    for n in list(META) + decl["inputs"]:
        r = _load_named(wb, n); out[n] = None if r in (None, "MULTI") else f"{r[0]}!{r[1]}"
    return {"fields": out, "periods": decl["periods"], "inputs": decl["inputs"], "period_identity": decl.get("period_identity")}


def mapping_digest(m: dict) -> str:
    return digest({k: v for k, v in m.items() if k != "mapping_digest"})


def validate_mapping(data: bytes, spec: dict, case: dict, filename: str, m: dict, *, verify_bytes: bool = True) -> dict:
    """A relocated copy of the same logical template, read through an explicit mapping. Refuses rather than infers: every declared
    input maps exactly once, the template name resolves to exactly the mapped cell (a visible label is never enough), and the
    existing cell policy applies. Returns the same shape as validate() plus mapping_digest."""
    from v9.delta import isolation as ISO
    inspect_package(data, filename)
    if m.get("schema") != MAPPING_SCHEMA:
        raise DeltaRefusal("MAPPING_INVALID", "not a workbook mapping")
    if m.get("mapping_digest") != mapping_digest(m):
        raise DeltaRefusal("MAPPING_INVALID", "the mapping does not match its digest")
    if verify_bytes and m.get("workbook_sha256") != _sha(data):
        raise DeltaRefusal("MAPPING_STALE", "the mapping was made for different workbook bytes; check it against this file")
    if m.get("template_id") != TEMPLATE_ID:
        raise DeltaRefusal("MAPPING_INVALID", f"unsupported template {m.get('template_id')!r}")
    wb = ISO.load_workbook(data, data_only=False, keep_links=False)          # R03-48 wp: read by the protected reader
    if "_template" not in wb.sheetnames or wb["_template"]["A1"].value != TEMPLATE_ID:
        raise DeltaRefusal("TEMPLATE_UNKNOWN", f"not a {TEMPLATE_ID} workbook")
    decl = json.loads(wb["_template"]["A2"].value); fields = m.get("fields") or {}; why = []
    needed = list(META) + decl["inputs"]
    missing = [n for n in needed if n not in fields]; extra = [n for n in fields if n not in needed]
    if missing:
        why.append(f"MAPPING_INCOMPLETE: not mapped: {', '.join(missing[:6])}")
    if extra:
        why.append(f"MAPPING_UNKNOWN_FIELD: {', '.join(extra[:6])}")
    for k, v in (("entity", spec["entity"]), ("currency", spec["currency"]), ("unit", spec["unit"])):
        if m.get(k) != v:
            why.append(f"{k.upper()}_MISMATCH: mapping {m.get(k)!r} vs thesis {v!r}")
    want = [p["period"] for p in T.evaluate(spec, case, T.engine_assumptions(spec))["periods"] if not p.get("checkpoint")]
    if decl["periods"] != want:
        why.append(f"PERIOD_MISMATCH: workbook {decl['periods']} vs thesis {want}")
    ident = period_identity(spec, case, want)
    if decl.get("period_identity") is not None:
        why += [f"PERIOD_IDENTITY_MISMATCH: {d_}" for d_ in identity_differences(decl["period_identity"], _identity_core(ident))]
    expected_slot = lambda n: (n.split("_")[1], n.split("_", 2)[2]) if n.startswith("IN_") else ("META", None)
    seen = {}; inputs = {}; cells = {}
    for n, f in fields.items():
        if not isinstance(f, dict) or set(f) - MAPPING_FIELDS or not f.get("target"):
            why.append(f"MAPPING_FIELD: {n}: only {sorted(MAPPING_FIELDS)} with a target"); continue
        tgt = f["target"]; slot, per = expected_slot(n)
        if n.startswith("IN_") and (f.get("metric") != slot or f.get("period") != per):
            why.append(f"MAPPING_SEMANTICS: {n} is {slot} for {per}; the mapping says {f.get('metric')} for {f.get('period')}")
        if n.startswith("IN_") and f.get("flow_or_balance") != "flow":
            why.append(f"MAPPING_SEMANTICS: {n}: every per-period input is a flow over its interval")
        if tgt in seen:
            why.append(f"DUPLICATE_TARGET: {n} and {seen[tgt]} both map to {tgt}")
        seen[tgt] = n
        if "!" not in tgt:
            why.append(f"MAPPING_TARGET: {n}: give Sheet!Cell, not {tgt!r}"); continue
        sh, ref = tgt.rsplit("!", 1); ref = ref.replace("$", "")
        if sh not in wb.sheetnames:
            why.append(f"MAPPING_TARGET: {n}: no sheet named {sh!r}"); continue
        ws = wb[sh]
        if not re.fullmatch(r"[A-Z]{1,3}[1-9][0-9]*", ref):
            why.append(f"MAPPING_TARGET: {n}: {ref!r} is not a single cell"); continue
        if ws.sheet_state != "visible":
            why.append(f"SHEET_HIDDEN: {n} targets the {ws.sheet_state} sheet {sh}"); continue
        if any(ref in rng for rng in ws.merged_cells.ranges):
            why.append(f"CELL_MERGED: {n} ({tgt}) is inside a merged range")
        resolved = _load_named(wb, n)
        if resolved is None:
            why.append(f"MAPPING_NAME_MISSING: the template name {n} does not exist in this workbook; a visible label cannot stand in for it")
        elif resolved == "MULTI" or (resolved[0], resolved[1]) != (sh, ref):
            why.append(f"MAPPING_NAME_DISAGREES: {n} resolves to {resolved if resolved == 'MULTI' else resolved[0] + '!' + resolved[1]}, the mapping says {tgt}")
        c = ws[ref]
        if n in decl["inputs"] or n in ("THRESHOLD", "OPENING"):
            if c.data_type == "f":
                why.append(f"INPUT_IS_FORMULA: {n} ({tgt}) must be a literal; a formula cell cannot become an input")
            if c.data_type in ("s", "b") and c.value is not None:
                why.append(f"INPUT_NOT_NUMBER: {n} ({tgt}) holds {c.value!r}")
            why += _display_problems(ws, ref, c, n)
            try:
                inputs[n] = str(D(str(c.value))) if c.value is not None else None
            except Exception:                                              # noqa: BLE001
                why.append(f"INPUT_NOT_NUMBER: {n} = {c.value!r}")
        else:
            if str(c.value) != {"TPL_ID": TEMPLATE_ID, "ENTITY": spec["entity"], "CURRENCY": spec["currency"], "UNIT": spec["unit"]}[n]:
                why.append(f"{n}_MISMATCH: cell {tgt} holds {c.value!r}")
        cells[n] = f"{sh}!{ref}"
    rows = m.get("period_rows") or {}
    if ident["problems"]:
        why += ident["problems"]
    for r_ in ident["periods"]:
        pr = rows.get(r_["key"]) or {}
        for fld, val in (("start", r_["start"] or "undated"), ("end", r_["end"] or "undated"), ("measure", r_["measure"])):
            tg = pr.get(fld)
            if not tg or "!" not in tg or tg.rsplit("!", 1)[0] not in wb.sheetnames or str(wb[tg.rsplit("!", 1)[0]][tg.rsplit("!", 1)[1]].value) != val:
                why.append(f"PERIOD_ROWS_EDITED: {r_['key']} {fld}: the mapped visible row does not state {val}")
    exp = expected_formulas(want, spec["operator"]); formulas = {}
    for n in decl["formulas"]:
        r = _load_named(wb, n)
        if r in (None, "MULTI"):
            why.append(f"FORMULA_REPLACED: {n} is not a single named cell"); continue
        if r[0] not in wb.sheetnames:                                      # R03-42 wi (R0342-WI-01): a deleted sheet is a finding, never a crash
            why.append(f"SHEET_MISSING: {n} refers to the sheet {r[0]!r}, which is not in this workbook"); continue
        c = wb[r[0]][r[1]]
        if c.data_type != "f" or str(c.value) != exp.get(n):
            why.append(f"FORMULA_CHANGED: {n} ({r[0]}!{r[1]}) differs from the template formula; a mapped workbook needs the template's formulas")
        why += [p_ for p_ in _display_problems(wb[r[0]], r[1], c, n) if p_.startswith("CELL_HIDDEN")]
        formulas[n] = {"cell": f"{r[0]}!{r[1]}", "formula": str(c.value)}
    if why:
        raise DeltaRefusal("MAPPING_INVALID", "; ".join(why))
    return {"template": TEMPLATE_ID, "filename": pathlib.Path(filename).name, "sha256": _sha(data), "bytes": len(data), "entity": spec["entity"], "currency": spec["currency"], "unit": spec["unit"], "periods": decl["periods"], "inputs": inputs, "cells": cells, "inputs_digest": digest(inputs), "formulas": formulas, "formula_digest": digest(formulas),
            "macros": "none", "external_links": "none", "period_identity": _identity_core(ident), "period_identity_declared": True, "mapping_digest": mapping_digest(m), "mapping": m}


# ---------------------------------------------------------------- proposal from a filing change

def propose(wbv: dict, *, thesis_id: str, old: tuple, new: tuple, reason: dict, sources: list, threshold_note: str = "") -> dict:
    """old/new = (spec, case) before and after the filing change, under the SAME condition. Each changed input cell carries
    old/new value, source, reason, affected condition and the calculated consequence (engine margins before/after)."""
    (so, co), (sn, cn) = old, new
    for k in ("template", "from", "through", "operator", "threshold", "financing_policy"):
        if so[k] != sn[k]:
            raise DeltaRefusal("CONDITION_CHANGED", f"{k} differs between the two specs: a proposal compares one condition")
    io_, in_ = period_identity(so, co, wbv["periods"]), period_identity(sn, cn, wbv["periods"])   # only the columns this workbook holds
    if io_["problems"] or in_["problems"]:
        raise DeltaRefusal("PERIOD_IDENTITY_INCONSISTENT", "; ".join(io_["problems"] + in_["problems"]))
    if wbv.get("period_identity") is not None and identity_differences(wbv["period_identity"], _identity_core(io_)):
        raise DeltaRefusal("WORKBOOK_PERIOD_IDENTITY", "the workbook was validated against another case than the proposal's 'before' case: " + "; ".join(identity_differences(wbv["period_identity"], _identity_core(io_))))
    diff = identity_differences(io_, in_)
    if diff:                                                 # same keys or labels can mean different intervals (e.g. Jul–Jun re-based to Oct–Sep)
        raise DeltaRefusal("PERIOD_BASIS_CHANGED", "the new case's columns are not the workbook's intervals (" + "; ".join(diff) + "): "
                           "start a new template-1 workbook from the new case instead of updating this one; the existing file is left untouched")
    fo, fn = flows(so, co), flows(sn, cn)
    if fn["periods"] != wbv["periods"]:
        raise DeltaRefusal("PERIOD_MISMATCH", "workbook periods differ from the thesis periods")
    changes = []; mism = []
    for n, newv in sorted(fn["values"].items()):
        cur = wbv["inputs"].get(n)
        if cur is not None and fo["values"].get(n) is not None and abs(D(cur) - D(fo["values"][n])) > _tol(sn):
            mism.append({"name": n, "workbook": cur, "yuclaw_before": fo["values"][n]})
        if cur is None or abs(D(cur) - D(newv)) > _tol(sn):
            slot = n.split("_")[1] if n.startswith("IN_") else n
            colk = n.split("_", 2)[2] if n.startswith("IN_") else None; col = next((r_ for r_ in in_["periods"] if r_["key"] == colk), None)
            bad = [m_ for s_ in sources if slot in s_.get("slots", [slot]) for m_ in source_context_problems(s_, slot, col, in_)]
            if bad:
                raise DeltaRefusal("SOURCE_CONTEXT_MISMATCH", "; ".join(bad))
            changes.append({"name": n, "cell": wbv["cells"][n], "slot": slot, "period": n.split("_", 2)[2] if n.startswith("IN_") else None, "old": cur, "new": newv,
                            "delta": str(D(newv) - D(cur or "0")), "source": [s_ for s_ in sources if slot in s_.get("slots", [slot])], "reason": reason})
    if not changes:
        raise DeltaRefusal("NO_CELL_CHANGE", "the filing change moves no template input")
    cons = {"thesis_id": thesis_id, "condition": {"en": f"cash available ≥ {sn['threshold']} {sn['unit']} at every period end {sn['from']}–{sn['through']}", "fr": f"trésorerie disponible ≥ {sn['threshold']} {sn['unit']} à chaque fin de période {sn['from']}–{sn['through']}"},
            "before": {"status": fo["status"], "binding": [fo["binding_period"], fo["binding_margin"]], "closing": fo["closing"]},
            "after": {"status": fn["status"], "binding": [fn["binding_period"], fn["binding_margin"]], "closing": fn["closing"]},
            "margin_delta": str(D(fn["binding_margin"]) - D(fo["binding_margin"])) if fo["binding_margin"] is not None and fn["binding_margin"] is not None else None}
    core = ({"mapping_digest": wbv["mapping_digest"]} if wbv.get("mapping_digest") else {}) | {"template": TEMPLATE_ID, "workbook": {"filename": wbv["filename"], "sha256": wbv["sha256"], "inputs_digest": wbv["inputs_digest"], "formula_digest": wbv["formula_digest"]},
            "thesis": {"id": thesis_id, "old_spec": so.get("spec_digest"), "new_spec": sn.get("spec_digest"), "old_case": w.digest(co), "new_case": w.digest(cn), "entity": sn["entity"],
                       "currency": sn["currency"], "unit": sn["unit"]},
            "period_identity": _identity_core(in_), "period_identity_source": "WORKBOOK_DECLARATION_AND_CASE" if wbv.get("period_identity_declared") else "CASE_ONLY (workbook written before R03-8 declares no intervals)",
            "source_versions": {"case_version": cn.get("version"), "case_digest": w.digest(cn), "sources": sorted({s_["source_id"] for s_ in sources})},
            "changes": changes, "cell_diff_digest": digest([{k: c[k] for k in ("name", "cell", "old", "new")} for c in changes]), "consequence": cons,
            "workbook_vs_yuclaw_before": mism}
    return core | {"proposal_digest": digest(core), "status": "DRAFT_NOT_APPROVED", "created_at": now_ts(),
                   "note": {"en": "Draft proposal. Nothing is approved; the workbook is unchanged. Writing a copy requires an approval bound to this exact proposal.",
                            "fr": "Proposition provisoire. Rien n'est approuvé ; le classeur est inchangé. Écrire une copie exige une approbation liée à cette proposition exacte."}}


def draft_zip(p: dict, lang: str = "en") -> bytes:
    bio = io.BytesIO(); s = io.StringIO(); wr = csv.writer(s)
    wr.writerow(["name", "cell", "old", "new", "delta", "reason", "sources"])
    for c in p["changes"]:
        from v9.delta.workplan import neutralize as _nz                  # R03-17a: CSV text that a spreadsheet would read as a formula
        _n = lambda x: x if re.fullmatch(r"-?[0-9]+(\.[0-9]+)?", str(x if x is not None else ""), re.ASCII) else _nz(x)     # numbers stay numbers
        wr.writerow([_nz(c["name"]), _nz(c["cell"]), _n(c["old"]), _n(c["new"]), _n(c["delta"]), _nz(c["reason"].get(lang) or c["reason"].get("en")), _nz(" | ".join(f'{s_["source_id"]} {s_.get("url", "")}' for s_ in c["source"]))])
    with zipfile.ZipFile(bio, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("PROPOSAL.json", json.dumps(p, indent=1, ensure_ascii=False, default=str)); z.writestr("CELL_DIFF.csv", s.getvalue())
        z.writestr("EVIDENCE.json", json.dumps(sorted({json.dumps(s_, sort_keys=True, ensure_ascii=False) for c in p["changes"] for s_ in c["source"]}), indent=1, ensure_ascii=False))
        z.writestr("README.txt", ("BROUILLON — NON APPROUVÉ. " if lang == "fr" else "DRAFT — NOT APPROVED. ") + p["note"]["fr" if lang == "fr" else "en"] + "\n" + TEMPLATE_DOC["fr" if lang == "fr" else "en"] + "\n")
    return bio.getvalue()


# ---------------------------------------------------------------- approvals and application

def approval_id_for(p: dict) -> str:
    """One owner approval per exact proposal: a repeated or concurrent confirmation finds the same record."""
    return "copy-" + p["proposal_digest"][:16]


def output_name(filename: str, p: dict, approval_id: str) -> str:
    return f"{pathlib.Path(filename).stem}__yuclaw_{p['proposal_digest'][:12]}__{approval_id}.xlsx"


def approval_payload(p: dict, wbv: dict | None = None, output: str | None = None) -> dict:
    """What a workbook-copy confirmation binds. With the validated workbook and the intended output (R03-9) it also binds
    the template mapping, formulas, period identity, case/spec versions and the output name."""
    base = {"operation": "WORKBOOK_APPROVAL", "proposal_digest": p["proposal_digest"], "workbook_sha256": p["workbook"]["sha256"], "inputs_digest": p["workbook"]["inputs_digest"],
            "cell_diff_digest": p["cell_diff_digest"], "source_versions_digest": digest(p["source_versions"]),
            "scope": "writing this workbook copy only — not a fact decision, a case-policy choice or an evaluation label"}
    if wbv is None:
        return base
    return base | {"template": p["template"], "workbook_filename": p["workbook"]["filename"], "formula_digest": p["workbook"]["formula_digest"],
                   "mapping_digest": digest(wbv["cells"]), "period_identity_digest": digest(p.get("period_identity")), **({"mapping_contract_digest": wbv["mapping_digest"]} if wbv.get("mapping_digest") else {}),
                   "case": {k: p["thesis"][k] for k in ("id", "old_spec", "new_spec", "old_case", "new_case", "entity", "currency", "unit")},
                   "case_version": p["source_versions"]["case_version"], "output": output}


class _StoreLock:
    """Exclusive lock on one approval store (threads and processes): record + apply never interleave."""
    def __init__(self, root):
        self.path = pathlib.Path(root) / ".lock"

    def __enter__(self):
        import fcntl, os
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.fd = os.open(self.path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600); fcntl.flock(self.fd, fcntl.LOCK_EX)
        return self

    def __exit__(self, *exc):
        import fcntl, os
        fcntl.flock(self.fd, fcntl.LOCK_UN); os.close(self.fd)


class ApprovalStore:
    """Append-only approvals, applications and application attempts. A store whose root holds FIXTURE.txt accepts only
    fictional approvals. A real approval exists only through owner_auth.require() (an explicit local confirmation)."""
    def __init__(self, root, *, create=True):
        self.root = pathlib.Path(root)
        if create:                                                              # R03-37: pages that only read pass create=False
            self.root.mkdir(parents=True, exist_ok=True)
        self.fixture = (self.root / "FIXTURE.txt").exists()

    def _read(self, n):
        f = self.root / n
        from v9.delta import jsonl_tail as JT                                    # R0338-IR-02/IR-08: "\n" lines only; a torn last line is not a record
        return JT.records(f)

    def _append(self, n, rec):
        """Called only under self.lock() (record, apply and confirm_copy take it)."""
        import os
        from v9.delta import jsonl_tail as JT
        self.root.mkdir(parents=True, exist_ok=True)
        JT.seal(self.root / n)                                                 # R0338-IR-08: never glued onto a torn last line
        with open(self.root / n, "a") as fh:
            fh.write(_canon(rec) + "\n"); fh.flush(); os.fsync(fh.fileno())

    def approvals(self):
        return self._read("approvals.jsonl")

    def applications(self):
        return self._read("applications.jsonl")

    def attempts(self):
        return self._read("attempts.jsonl")

    def recalcs(self):
        """R03-50 wb: append-only recalculation events of written copies (RECALC_SCHEMA); absent in stores written before R03-50."""
        return self._read(RECALC_FILE)

    def lock(self):
        return _StoreLock(self.root)

    def record(self, p: dict, *, approval_id: str, approver_label: str, fictional: bool, decided_at: str | None = None, authority=None, workspace=None, payload: dict | None = None) -> dict:
        with self.lock():
            return self._record(p, approval_id=approval_id, approver_label=approver_label, fictional=fictional, decided_at=decided_at, authority=authority, workspace=workspace, payload=payload)

    def _record(self, p, *, approval_id, approver_label, fictional, decided_at=None, authority=None, workspace=None, payload=None):
        if self.fixture and not (fictional and approver_label.startswith("FICTIONAL")):
            raise DeltaRefusal("FIXTURE_STORE", "this store holds fictional fixture approvals only (label must start with FICTIONAL)")
        if not self.fixture and fictional:
            raise DeltaRefusal("FIXTURE_STORE", "fictional approvals belong in a fixture store")
        auth = None; binding = payload or approval_payload(p)
        if not self.fixture:                                  # a real workbook approval is an owner decision of its own scope
            from v9.delta import owner_auth as OA
            auth = OA.require(authority, "WORKBOOK_APPROVAL", binding, workspace or self.root)
        if any(a["approval_id"] == approval_id for a in self.approvals()):
            raise DeltaRefusal("APPROVAL_EXISTS", approval_id)
        rec = {"approval_id": approval_id, "proposal_digest": p["proposal_digest"], "workbook_sha256": p["workbook"]["sha256"], "inputs_digest": p["workbook"]["inputs_digest"],
               "cell_diff_digest": p["cell_diff_digest"], "source_versions_digest": digest(p["source_versions"]), "approver_label": approver_label, "fictional": fictional,
               "decision": "approve", "decided_at": decided_at or now_ts(), "authentication": auth}
        if payload is not None:
            rec["binding"] = payload
        self._append("approvals.jsonl", rec); return rec

    def current(self, p: dict):
        for a in reversed(self.approvals()):
            if a["proposal_digest"] == p["proposal_digest"]:
                return a
        return None


def _directory_nofollow(path, *, create=False):
    """Open and pin a directory, refusing links in every component (including parents).
    Relative paths are anchored to the current directory; no directory link is resolved.
    Caller owns the returned descriptor. Creation is relative to already pinned parents.
    """
    import os
    parts = pathlib.Path(os.path.abspath(path)).parts
    fd = os.open(parts[0], os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in parts[1:]:
            if create:
                try:
                    os.mkdir(part, dir_fd=fd)
                except FileExistsError:
                    pass
            nxt = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
            os.close(fd); fd = nxt
        return fd
    except BaseException:
        os.close(fd); raise


def _read_nofollow(path, max_bytes: int | None = None):
    """Bounded regular-file read; never follow a symlink in any path component."""
    import os
    try:
        parent = _directory_nofollow(pathlib.Path(path).parent)
    except OSError:
        return None
    try:
        data = _read_at(parent, pathlib.Path(path).name, max_bytes)
        return data if _same_directory(pathlib.Path(path).parent, parent) else None
    finally:
        os.close(parent)


def _read_at(parent, name, max_bytes=None):
    import os, stat as st_
    max_bytes = LIMITS["file_bytes"] if max_bytes is None else max_bytes
    if pathlib.Path(name).name != name or name in ("", ".", ".."):
        return None
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
    except OSError:
        return None
    try:
        s0 = os.fstat(fd)
        if not st_.S_ISREG(s0.st_mode) or s0.st_size > max_bytes:
            return None
        out = []; n = 0
        while True:
            b = os.read(fd, min(65536, max_bytes + 1 - n))
            if not b:
                break
            out.append(b); n += len(b)
            if n > max_bytes:
                return None
        s1 = os.fstat(fd)
        named = os.stat(name, dir_fd=parent, follow_symlinks=False)
        if (s1.st_dev, s1.st_ino) != (named.st_dev, named.st_ino):
            return None
        if (s0.st_size, s0.st_mtime_ns, s0.st_ctime_ns) != (s1.st_size, s1.st_mtime_ns, s1.st_ctime_ns) or n != s1.st_size:
            return None
        return b"".join(out)
    except OSError:
        return None
    finally:
        os.close(fd)


def _same_directory(path, fd):
    import os
    try:
        fresh = _directory_nofollow(path)
    except OSError:
        return False
    try:
        a, b = os.fstat(fd), os.fstat(fresh)
        return (a.st_dev, a.st_ino) == (b.st_dev, b.st_ino)
    finally:
        os.close(fresh)


def _attempt(store, appr_id, p, out, status, reason=None):
    store._append("attempts.jsonl", {"approval_id": appr_id, "proposal_digest": p["proposal_digest"], "output": out.name, "status": status, "reason": reason, "at": now_ts()})


def _verify_copy(blob: bytes, filename: str, p: dict, spec: dict, case: dict, orig: dict, mapping: dict | None = None) -> list:
    """The written copy must be the same template-1 workbook with exactly the proposed inputs changed and every formula kept."""
    try:
        v = validate(blob, spec, case, filename) if mapping is None else validate_mapping(blob, spec, case, filename, mapping, verify_bytes=False)
    except DeltaRefusal as exc:
        return [f"copy does not validate: {exc}"]
    why = []
    if v["formula_digest"] != orig["formula_digest"] or v["cells"] != orig["cells"]:
        why.append("formulas or the cell mapping differ from the original")
    want = dict(orig["inputs"]) | {c["name"]: c["new"] for c in p["changes"]}
    for n, x in want.items():
        got = v["inputs"].get(n)
        if (got is None) != (x is None) or (got is not None and abs(D(got) - D(x)) > _tol(spec)):
            why.append(f"{n} holds {got}, expected {x}")
    return why


def _check_real_approval(appr: dict, store, p: dict, wbv: dict, out_name: str):
    from v9.delta import contracts as C, owner_auth as OA
    a = appr.get("authentication")
    if not isinstance(a, dict) or a.get("method") not in C.OWNER_METHODS or a.get("authenticated") is not False or a.get("operation") != "WORKBOOK_APPROVAL" \
            or a.get("workspace_id") != OA.workspace_id(store.root):
        raise DeltaRefusal("APPROVAL_NOT_CONFIRMED", "a real workbook approval must carry an explicit local owner confirmation for this store (legacy, imported or forged approvals are refused)")
    want = approval_payload(p, wbv, out_name)
    if appr.get("binding") != want or a.get("payload_digest") != OA.canonical_digest(want):
        diff = sorted(k for k in want if (appr.get("binding") or {}).get(k) != want[k])
        raise DeltaRefusal("APPROVAL_MISMATCH", f"approval {appr['approval_id']} does not bind this workbook, mapping, period identity, case or output ({', '.join(diff) or 'confirmation digest'})")


def apply(data: bytes, filename: str, p: dict, store: ApprovalStore, out_dir, *, spec: dict, case: dict, current_case_digest: str, approval_id: str | None = None, mapping: dict | None = None) -> dict:
    """Write the approved values into a NEW copy. Refuses: no/foreign approval, stale sources, changed original, wrong mapping."""
    with store.lock():
        return _apply(data, filename, p, store, out_dir, spec=spec, case=case, current_case_digest=current_case_digest, approval_id=approval_id, mapping=mapping)


def _apply(data, filename, p, store, out_dir, *, spec, case, current_case_digest, approval_id=None, mapping=None):
    from contextlib import ExitStack
    with ExitStack() as resources:
        return _apply_at(data, filename, p, store, out_dir, resources, spec=spec, case=case,
                         current_case_digest=current_case_digest, approval_id=approval_id, mapping=mapping)


def _apply_at(data, filename, p, store, out_dir, resources, *, spec, case, current_case_digest, approval_id=None, mapping=None):
    import os
    from v9.delta import isolation as ISO
    if digest({k: v for k, v in p.items() if k not in ("proposal_digest", "status", "created_at", "note")}) != p["proposal_digest"]:
        raise DeltaRefusal("PROPOSAL_ALTERED", "the proposal does not match its digest")
    appr = next((a for a in store.approvals() if a["approval_id"] == approval_id), None) if approval_id else store.current(p)
    if appr is None:
        raise DeltaRefusal("NOT_APPROVED", "no approval is recorded for this exact proposal")
    out_dir = pathlib.Path(out_dir); out = out_dir / output_name(filename, p, appr["approval_id"])
    try:
        bind = {"proposal_digest": p["proposal_digest"], "workbook_sha256": p["workbook"]["sha256"], "inputs_digest": p["workbook"]["inputs_digest"],
                "cell_diff_digest": p["cell_diff_digest"], "source_versions_digest": digest(p["source_versions"])}
        bad = [k for k, v in bind.items() if appr.get(k) != v]
        if bad:
            raise DeltaRefusal("APPROVAL_MISMATCH", f"approval {appr['approval_id']} binds a different {', '.join(bad)} (an approval cannot be replayed onto another proposal)")
        if current_case_digest != p["source_versions"]["case_digest"]:
            raise DeltaRefusal("STALE_SOURCES", "the thesis case changed after this proposal was drafted; draft a new proposal")
        if _sha(data) != p["workbook"]["sha256"]:
            raise DeltaRefusal("ORIGINAL_CHANGED", "the workbook bytes differ from the proposal's baseline")
        wbv = validate(data, spec, case, filename) if mapping is None else validate_mapping(data, spec, case, filename, mapping)
        if "period_identity" in p:                                 # proposals since R03-8: the columns must still be the proposal's intervals
            d_ = identity_differences(p["period_identity"], wbv["period_identity"])
            if d_:
                raise DeltaRefusal("PERIOD_BASIS_CHANGED", "the workbook's intervals differ from the proposal's: " + "; ".join(d_))
        for c in p["changes"]:
            if wbv["cells"].get(c["name"]) != c["cell"]:
                raise DeltaRefusal("WRONG_MAPPING", f"{c['name']} maps to {wbv['cells'].get(c['name'])}, proposal says {c['cell']}")
            if wbv["inputs"].get(c["name"]) != c["old"]:
                raise DeltaRefusal("WRONG_MAPPING", f"{c['name']} holds {wbv['inputs'].get(c['name'])}, proposal expected {c['old']}")
        if not appr.get("fictional"):
            _check_real_approval(appr, store, p, wbv, out.name)
        # Validate approval, original and source binding before creating any output directory.
        try:
            out_fd = _directory_nofollow(out_dir, create=True)
        except OSError as exc:
            raise DeltaRefusal("OUTPUT_EXISTS", "output directory must contain only real directories, never links") from exc
        resources.callback(os.close, out_fd)
        for r in store.applications():
            if r["approval_id"] == appr["approval_id"]:
                have = _read_at(out_fd, pathlib.Path(r["copy"]).name) if pathlib.Path(r["copy"]).parent == out_dir and _same_directory(out_dir, out_fd) else None                       # never follow a link put where the recorded copy was
                if r["proposal_digest"] == p["proposal_digest"] and have is not None and _sha(have) == r["copy_sha256"]:
                    return r | {"idempotent": True}                    # the same delivery again: the same copy, nothing rewritten
                raise DeltaRefusal("APPROVAL_ALREADY_USED", f"approval {appr['approval_id']} was already used for {r['copy']}")
        if out.name in os.listdir(out_fd):
            ours = any(t["approval_id"] == appr["approval_id"] and t["output"] == out.name and t["status"] == "STARTED" for t in store.attempts())
            if not ours:
                raise DeltaRefusal("OUTPUT_EXISTS", f"{out} exists and was not started by this approval; nothing is overwritten")
            blob = _read_at(out_fd, out.name)                                 # an interrupted earlier attempt of THIS operation
            if blob is None:
                raise DeltaRefusal("OUTPUT_EXISTS", f"{out.name} is not a readable regular file; nothing is overwritten")
            if not _verify_copy(blob, filename, p, spec, case, wbv, mapping):
                return _commit_at(store, appr, p, out, blob, out_fd, resolved="RESOLVED_INTERRUPTED") | {"idempotent": False, "resolved_interrupted": True}
            aside = out.with_name(out.name + f".interrupted-{now_ts().replace(':', '')}")
            os.replace(out.name, aside.name, src_dir_fd=out_fd, dst_dir_fd=out_fd); _attempt(store, appr["approval_id"], p, out, "FAILED", f"interrupted copy did not verify; moved to {aside.name}")
    except DeltaRefusal as exc:
        _attempt(store, appr["approval_id"], p, out, "REFUSED", f"{exc.code}: {exc}"); raise
    for stale in os.listdir(out_fd):
        if stale.startswith(f".{out.name}.") and stale.endswith(".tmp"):
            os.unlink(stale, dir_fd=out_fd)
    _attempt(store, appr["approval_id"], p, out, "STARTED")
    tmp = out.with_name(f".{out.name}.{os.getpid()}.tmp")
    try:
        # R03-48 wp: the copy is made by the protected reader (formula targets refused there, TARGET_IS_FORMULA); only its bytes come back
        blob = ISO.xlsx_write(data, [(*c["cell"].split("!"), D(c["new"])) for c in p["changes"]])
        why = _verify_copy(blob, filename, p, spec, case, wbv, mapping)
        if why:
            raise DeltaRefusal("COPY_VERIFY_FAILED", "; ".join(why))
        fd = os.open(tmp.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644, dir_fd=out_fd)
        with os.fdopen(fd, "wb") as fh:
            fh.write(blob); fh.flush(); os.fsync(fh.fileno())
        # Link publication cannot overwrite an entry created after the earlier check.
        try:
            os.link(tmp.name, out.name, src_dir_fd=out_fd, dst_dir_fd=out_fd, follow_symlinks=False)
        except FileExistsError as exc:
            raise DeltaRefusal("OUTPUT_EXISTS", str(out)) from exc
        os.unlink(tmp.name, dir_fd=out_fd)
        if _sha(data) != p["workbook"]["sha256"]:
            raise DeltaRefusal("ORIGINAL_CHANGED", "original bytes changed during apply")
        return _commit_at(store, appr, p, out, blob, out_fd) | {"idempotent": False}
    except Exception as exc:                                         # a crash (KeyboardInterrupt, power loss) leaves only STARTED: the retry resolves it
        try:
            os.unlink(tmp.name, dir_fd=out_fd)
        except FileNotFoundError:
            pass
        _attempt(store, appr["approval_id"], p, out, "FAILED", f"{getattr(exc, 'code', type(exc).__name__)}: {exc}"[:500]); raise


def _commit_at(store, appr, p, out, blob, out_fd, resolved=None):
    if not _same_directory(out.parent, out_fd):
        raise DeltaRefusal("COPY_VERIFY_AFTER_WRITE", "output directory changed during copy; no successful application is recorded")
    actual = _read_at(out_fd, out.name)
    if actual is None or _sha(actual) != _sha(blob):
        raise DeltaRefusal("COPY_VERIFY_AFTER_WRITE", "output bytes changed during copy; no successful application is recorded")
    return _commit(store, appr, p, out, blob, resolved=resolved)


def _commit(store, appr, p, out, blob, resolved=None) -> dict:
    rec = {"approval_id": appr["approval_id"], "proposal_digest": p["proposal_digest"], "original_sha256": p["workbook"]["sha256"], "copy": str(out), "copy_sha256": _sha(blob),
           "written": [{"cell": c["cell"], "old": c["old"], "new": c["new"]} for c in p["changes"]], "fictional_approval": appr["fictional"], "applied_at": now_ts()}
    store._append("applications.jsonl", rec); _attempt(store, appr["approval_id"], p, out, resolved or "APPLIED")
    return rec


def confirm_copy(data: bytes, filename: str, p: dict, wbv: dict, store: ApprovalStore, out_dir, *, spec: dict, case: dict, current_case_digest: str, authority, approver_label: str, mapping: dict | None = None) -> dict:
    """ONE owner action: record the approval for exactly this proposal/workbook/output (if not already recorded) and write
    the copy. A repeated or concurrent confirmation returns the same approval and the same copy."""
    if store.fixture:
        raise DeltaRefusal("FIXTURE_STORE", "fixture stores take FICTIONAL approvals (xl-approve-fixture), not owner confirmations")
    aid = approval_id_for(p); payload = approval_payload(p, wbv, output_name(filename, p, aid))
    with store.lock():
        from v9.delta import owner_auth as OA
        OA.require(authority, "WORKBOOK_APPROVAL", payload, store.root)            # checked even when the approval already exists
        have = next((a for a in store.approvals() if a["approval_id"] == aid), None)
        if have is None:
            store._record(p, approval_id=aid, approver_label=approver_label, fictional=False, authority=authority, workspace=store.root, payload=payload)
        elif have.get("binding") != payload:
            raise DeltaRefusal("APPROVAL_MISMATCH", f"approval {aid} already binds a different workbook, mapping or output")
        return _apply(data, filename, p, store, out_dir, spec=spec, case=case, current_case_digest=current_case_digest, approval_id=aid, mapping=mapping)


def recalc(data: bytes, workdir, *, timeout=180, isolation: str = "AUTO", read_names=()) -> dict:
    """Recalculate a template copy with LibreOffice (headless, private profile) and read the Model/Result formulas.
    isolation AUTO: R03-52 xp (XP-RECALC-CONFINED-01) CONFINED when this computer supports it (recalc_isolation.confined_supported:
    files, network, local connections and process creation confined, verified by a probe under the same policy against owned
    canaries before LibreOffice starts; no fallback once chosen); otherwise the network-denied filter (recalc_isolation: AF_UNIX
    only, every IP socket refused), and the result SAYS which ("confinement": level NETWORK_DENIED_ONLY and why). "CONFINED" requires
    the confinement (else FAILED, not recalculated); "NONE" runs without any filter. The result states which happened (recalc_state,
    unchanged vocabulary); a cache is never read, a missing or unreadable output is FAILED, never a pass. R03-51 xw: `read_names` adds
    further defined names to read (e.g. ARITH_END, FXV_* of a funding export); the default reads exactly what it read before."""
    import os, signal, sys as _sys
    from v9.delta import netlock as _NL, recalc_isolation as RI
    if _NL.locked():                                                  # R03-49 wp (SERVER-UNIX-RELAY): LibreOffice needs local unix sockets, which a locked server refuses
        return {"status": "SKIPPED", "reason": "the outbound lock of this server is on; LibreOffice needs local connections between its own processes and was not started",
                "code": "RECALC_LOCKED", "recalc_state": "NOT_RECALCULATED_LOCKED"}
    if not shutil.which("soffice"):
        return {"status": "SKIPPED", "reason": "LibreOffice not installed", "recalc_state": "NOT_RECALCULATED"}
    d = pathlib.Path(workdir).resolve(); d.mkdir(parents=True, exist_ok=True); src = d / "book.xlsx"
    from v9.delta import isolation as ISO
    src.write_bytes(ISO.xlsx_write(data, []))                       # R03-48 wp: the round trip is made by the protected reader                                  # formulas kept, every cached result dropped: LibreOffice must calculate (a cache is not proof)
    conf = {"level": "NONE"}
    if isolation in ("AUTO", "CONFINED"):
        ok, why = RI.confined_supported()
        if ok:
            return _recalc_confined(src.read_bytes(), d, timeout, read_names)
        if isolation == "CONFINED":
            return {"status": "FAILED", "reason": f"the confined recalculation is not available on this computer ({why}); not recalculated", "recalc_state": "NOT_RECALCULATED",
                    "confinement": {"level": "UNAVAILABLE", "reason": why}}
        conf = {"level": "NETWORK_DENIED_ONLY", "reason": why}
    prof = (d / "lo-profile").as_uri()                       # percent-encoded: a raw file:// path with a space hangs LibreOffice (R03-9 rev2 defect)
    argv = ["soffice", "--headless", f"-env:UserInstallation={prof}", "--convert-to", "xlsx", "--outdir", str(d / "recalc"), str(src)]
    iso = None
    if isolation == "AUTO" and RI.supported():
        pr0 = subprocess.run([_sys.executable, "-I", RI.__file__, "--probe"], capture_output=True, text=True, timeout=30)
        try:
            iso = json.loads(pr0.stdout.strip().splitlines()[-1])
        except Exception:                                                 # noqa: BLE001
            iso = {"error": (pr0.stderr or "")[-200:]}
        if not (iso.get("AF_INET", "").startswith("DENIED") and iso.get("AF_INET6", "").startswith("DENIED") and iso.get("outbound_tcp", "").startswith("DENIED")):
            return {"status": "FAILED", "reason": f"the network-denial filter could not be verified ({iso}); not recalculated", "recalc_state": "NOT_RECALCULATED", "confinement": conf}
        argv = [_sys.executable, "-I", RI.__file__, "--"] + argv
    pr = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    try:
        _o, err = pr.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(pr.pid, signal.SIGKILL); pr.communicate()      # its own process group: soffice.bin is not left behind
        return {"status": "FAILED", "reason": f"LibreOffice did not finish within {timeout} s", "recalc_state": "NOT_RECALCULATED", "confinement": conf}
    out = d / "recalc" / "book.xlsx"
    if not out.exists():
        return {"status": "FAILED", "stderr": err.decode(errors="replace")[-400:], "recalc_state": "NOT_RECALCULATED", "confinement": conf}
    got = _recalc_values(out.read_bytes(), read_names)
    if got.get("status") == "FAILED":
        return got | {"confinement": conf}
    return {"status": "RECALCULATED", "values": got["values"], "isolation": iso and "NETWORK_DENIED (AF_UNIX only; every IP socket refused)", "isolation_probe": iso,
            "recalc_state": "RECALCULATED_UNDER_TESTED_RESTRICTION" if iso else "RECALCULATED_OUTSIDE_NETWORK_DENIAL", "confinement": conf}


RECALC_OUTPUT_MAX = 64 * 1024 * 1024
CONFINED_LABEL = "CONFINED (reads only LibreOffice's runtime; writes only its own temporary folder; no network; no local connection; no new program)"


def _recalc_values(raw: bytes, read_names=()) -> dict:
    """LibreOffice's output, read by the protected reader as DATA only: bounded size, computed values only (numbers, text, booleans)."""
    from v9.delta import isolation as ISO
    if raw is None or len(raw) > RECALC_OUTPUT_MAX:
        return {"status": "FAILED", "reason": "LibreOffice output missing or larger than allowed", "recalc_state": "NOT_RECALCULATED"}
    try:
        wb = ISO.load_workbook(raw, data_only=True); vals = {}         # R03-48 wp: LibreOffice's output is read by the protected reader
        for n in wb.defined_names:
            if n.startswith(("CLOSE_", "MARGIN_")) or n in ("MIN_MARGIN", "STATUS") or n in tuple(read_names):
                sh, ref = list(wb.defined_names[n].destinations)[0]; vals[n] = wb[sh][ref.replace("$", "")].value
    except Exception as exc:                                              # noqa: BLE001 — an unreadable output is a failure, not a result
        return {"status": "FAILED", "reason": f"LibreOffice output unreadable ({type(exc).__name__})", "recalc_state": "NOT_RECALCULATED"}
    if any(v is None for v in vals.values()):
        return {"status": "FAILED", "reason": "LibreOffice output lacks computed values", "recalc_state": "NOT_RECALCULATED"}
    if any(not isinstance(v, (int, float, str, bool, D)) or isinstance(v, str) and len(v) > 4096 for v in vals.values()):
        return {"status": "FAILED", "reason": "LibreOffice output holds a value that is not plain data", "recalc_state": "NOT_RECALCULATED"}
    return {"status": "OK", "values": vals}


def _short_tmp() -> str | None:
    """A folder for the confined scratch whose path keeps LibreOffice's pipe address short enough (unix socket address limit)."""
    import os, tempfile as _tf
    for c in (_tf.gettempdir(), "/tmp", "/var/tmp"):
        r = os.path.realpath(c)
        if len(r) <= 30 and os.path.isdir(r) and os.access(r, os.W_OK | os.X_OK):
            return r
    return None


class _Canaries:
    """Owned, synthetic canaries for the confinement probe: a secret file and a folder outside the scratch, a pathname unix listener
    and a loopback TCP listener (nothing else is contacted). received() counts connections that reached them."""

    def __init__(self, base: str):
        import os, socket, tempfile as _tf
        self.base = os.path.realpath(_tf.mkdtemp(prefix="yrk", dir=base))
        self.secret = os.path.join(self.base, "c.txt"); self.wdir = os.path.join(self.base, "w"); os.mkdir(self.wdir)
        with open(self.secret, "w") as f:
            f.write("canary")
        self.upath = os.path.join(self.base, "u.s")
        self.u = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); self.u.bind(self.upath); self.u.listen(4)
        self.t = socket.socket(socket.AF_INET, socket.SOCK_STREAM); self.t.bind(("127.0.0.1", 0)); self.t.listen(4); self.port = self.t.getsockname()[1]

    def received(self) -> int:
        n = 0
        for srv in (self.u, self.t):
            srv.setblocking(False)
            while True:
                try:
                    c, _ = srv.accept(); c.close(); n += 1
                except OSError:
                    break
        return n

    def untouched(self) -> bool:
        import os
        try:
            with open(self.secret) as f:
                return f.read() == "canary" and not os.listdir(self.wdir)
        except OSError:
            return False

    def close(self):
        self.u.close(); self.t.close(); shutil.rmtree(self.base, ignore_errors=True)


def _group_left(pgid: int) -> int:
    import os
    n = 0
    for p_ in os.listdir("/proc"):
        if p_.isdigit():
            try:
                with open(f"/proc/{p_}/stat") as f:
                    st_ = f.read()
                if int(st_[st_.rindex(")") + 2:].split()[2]) == pgid:
                    n += 1
            except (OSError, ValueError, IndexError):
                continue
    return n


def _recalc_confined(book: bytes, d: pathlib.Path, timeout, read_names) -> dict:
    """R03-52 xp: probe the CONFINED policy against owned canaries, then run LibreOffice's own binary under it on ONE copy of the input
    in a dedicated scratch; read the output as data; remove the scratch and verify no process of its group is left."""
    import os, signal, sys as _sys, tempfile as _tf, time as _t
    from v9.delta import recalc_isolation as RI
    base = _short_tmp()
    if base is None:
        return {"status": "FAILED", "reason": "no short temporary folder for the confined recalculation; not recalculated", "recalc_state": "NOT_RECALCULATED",
                "confinement": {"level": "UNAVAILABLE", "reason": "no short temporary folder"}}
    scratch = os.path.realpath(_tf.mkdtemp(prefix="yrc", dir=base)); conf = {"level": "CONFINED", "scratch": scratch, "probe_verified": False}; groups = []; cz = None
    fail = lambda why: {"status": "FAILED", "reason": why, "recalc_state": "NOT_RECALCULATED", "confinement": conf}      # noqa: E731
    try:
        cz = _Canaries(base)
        pr0 = subprocess.run([_sys.executable, "-I", RI.__file__, "--confined-probe", scratch, cz.secret, cz.wdir, cz.upath, str(cz.port)],
                             capture_output=True, text=True, timeout=30, start_new_session=True)
        try:
            probe = json.loads(pr0.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            probe = {"error": (pr0.stderr or "")[-200:]}
        ok, why = RI.confined_verify(probe); n = cz.received()
        if n or not cz.untouched():
            ok, why = False, f"a canary outside the confinement was reached ({n} connection(s))"
        conf["probe"] = probe
        if not ok:
            return fail(f"the recalculation confinement could not be verified ({why}); not recalculated")
        conf["probe_verified"] = True
        os.unlink(os.path.join(scratch, "probe-ok"))
        with open(os.path.join(scratch, "book.xlsx"), "wb") as f:              # the single temporary input copy
            f.write(book)
        os.mkdir(os.path.join(scratch, "out"))
        exe = RI.soffice_bin()
        argv = [_sys.executable, "-I", RI.__file__, "--confined", scratch, "--", exe, "--headless", "--norestore", "--nolockcheck", "--nologo", "--nodefault",
                f"-env:UserInstallation={pathlib.Path(scratch, 'prof').as_uri()}", "--convert-to", "xlsx", "--outdir", os.path.join(scratch, "out"), os.path.join(scratch, "book.xlsx")]
        end = _t.monotonic() + float(timeout); err = b""
        for _attempt in (1, 2):                                                 # exit 81: LibreOffice restarts itself once after creating its profile
            pr = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True, close_fds=True); groups.append(pr.pid)
            try:
                _o, err = pr.communicate(timeout=max(0.01, end - _t.monotonic()))
            except subprocess.TimeoutExpired:
                os.killpg(pr.pid, signal.SIGKILL); pr.communicate()
                return fail(f"LibreOffice did not finish within {timeout} s")
            if pr.returncode != 81:
                break
        raw = _read_nofollow(os.path.join(scratch, "out", "book.xlsx"), RECALC_OUTPUT_MAX + 1)
        if raw is None:
            return fail("LibreOffice wrote no output (" + err.decode(errors="replace")[-200:].strip() + ")") | {"stderr": err.decode(errors="replace")[-400:]}
        got = _recalc_values(raw, read_names)
        if got.get("status") == "FAILED":
            return got | {"confinement": conf}
        (d / "recalc").mkdir(exist_ok=True); (d / "recalc" / "book.xlsx").write_bytes(raw)     # the same place as before, for callers that keep the output
        return {"status": "RECALCULATED", "values": got["values"], "isolation": CONFINED_LABEL, "isolation_probe": probe,
                "recalc_state": "RECALCULATED_UNDER_TESTED_RESTRICTION", "confinement": conf}
    finally:
        left = 0
        for g in groups:
            with contextlib.suppress(OSError):
                os.killpg(g, signal.SIGKILL)
        for _i in range(50):
            left = sum(_group_left(g) for g in groups)
            if not left:
                break
            _t.sleep(0.02)
        shutil.rmtree(scratch, ignore_errors=True)
        if cz is not None:
            cz.close()
        conf["cleanup"] = {"scratch_removed": not os.path.exists(scratch), "processes_left": left}


# ---------------------------------------------------------------- R03-50 wb: recalculation state of a written copy (versioned, append-only)
# Before R03-50 the recalculation result of a copy was computed per request and never kept: a copy written while LibreOffice was
# unavailable showed "Copy created" on every later page with no word about its totals. Now every confirmation and every retry records
# what happened to THAT copy (approval id + copy sha256) in workbooks/approvals/recalculations.jsonl. The approval, application and
# attempt records keep their formats; a store without the new file reads as before and its copies show NOT_RECORDED (never verified).
RECALC_SCHEMA = "yuclaw.workbook-copy-recalc/1"
RECALC_FILE = "recalculations.jsonl"
RECALC_RESULTS = ("VERIFIED_MATCHES_ENGINE", "RECALCULATED_DIFFERS")       # a recalculation happened and its values were compared
RECALC_OUTCOMES = RECALC_RESULTS + ("NOT_RECALCULATED",)


def recalc_outcome(rc: dict, check: dict) -> dict:
    """What a recalculation attempt established about a copy's computed values. Only a recalculation whose values match the engine
    at every closing and margin cell verifies them; a skipped, locked, failed or unreadable run never does."""
    rc = rc or {}; check = check or {}
    if rc.get("status") == "RECALCULATED" and check.get("status") == "PASS":
        return {"outcome": "VERIFIED_MATCHES_ENGINE", "values_verified": True, "reason_code": None}
    if rc.get("status") == "RECALCULATED":
        return {"outcome": "RECALCULATED_DIFFERS", "values_verified": False, "reason_code": "VALUES_DIFFER"}
    code = ("RECALC_LOCKED" if rc.get("recalc_state") == "NOT_RECALCULATED_LOCKED" else
            "RECALC_UNAVAILABLE" if rc.get("status") == "SKIPPED" else "RECALC_FAILED")
    return {"outcome": "NOT_RECALCULATED", "values_verified": False, "reason_code": code}


def copy_recalc_status(store, app: dict) -> dict:
    """The current recalculation state of one recorded copy. The latest RESULT (verified or differing) wins over any later attempt that
    could not recalculate; without a result the latest attempt is shown; a copy with no event (written before R03-50, or a record lost)
    is NOT_RECORDED. Never verified without a recorded matching recalculation of exactly these copy bytes."""
    evs = [e for e in store.recalcs() if e.get("schema") == RECALC_SCHEMA and e.get("approval_id") == app.get("approval_id") and e.get("copy_sha256") == app.get("copy_sha256")]
    res = [e for e in evs if e.get("outcome") in RECALC_RESULTS]
    cur = res[-1] if res else (evs[-1] if evs else {"outcome": "NOT_RECORDED", "values_verified": False, "reason_code": "NOT_RECORDED"})
    return dict(cur, values_verified=cur.get("outcome") == "VERIFIED_MATCHES_ENGINE" and cur.get("values_verified") is True, events=len(evs))


def record_recalc(store, app: dict, rc: dict, check: dict) -> dict:
    """Record one recalculation attempt of a recorded copy as a NEW event when it changes what is known; earlier events are never
    rewritten. An attempt that could not recalculate never replaces a recalculation result, and the same state is not repeated."""
    new = recalc_outcome(rc, check)
    with store.lock():
        cur = copy_recalc_status(store, app)
        same = cur.get("outcome") == new["outcome"] and (cur.get("reason_code") == new["reason_code"] or new["outcome"] in RECALC_RESULTS)
        if same or (new["outcome"] == "NOT_RECALCULATED" and cur.get("outcome") in RECALC_RESULTS):
            return cur | {"recorded": False}
        ev = {"schema": RECALC_SCHEMA, "approval_id": app["approval_id"], "proposal_digest": app.get("proposal_digest"), "copy": pathlib.Path(app["copy"]).name,
              "copy_sha256": app["copy_sha256"], "original_sha256": app.get("original_sha256"), **new, "recalc_state": (rc or {}).get("recalc_state"),
              "recalc_status": (rc or {}).get("status"), "check_status": (check or {}).get("status"), "reason": ((rc or {}).get("reason") or "")[:300] or None,
              "mismatches": len((check or {}).get("mismatches") or []), "isolation": (rc or {}).get("isolation") or None,
              "supersedes": None if cur.get("outcome") == "NOT_RECORDED" else {"outcome": cur.get("outcome"), "at": cur.get("at")}, "at": now_ts()}
        store._append(RECALC_FILE, ev)
        return ev | {"recorded": True, "events": cur["events"] + 1}


def compare_expected(values: dict, expected: dict, tol=D("0.0005")) -> dict:
    bad = []
    for k, v in expected.items():
        got = values.get(k)
        if isinstance(v, str) and not re.match(r"^-?\d", v):
            ok = got == v
        else:
            ok = got is not None and abs(D(str(got)) - D(str(v))) <= tol
        if not ok:
            bad.append({"cell": k, "expected": v, "got": got})
    return {"status": "PASS" if not bad else "FAIL", "checked": len(expected), "mismatches": bad}
