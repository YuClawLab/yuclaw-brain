"""Draft context bindings for one source cell (V10 R03-14 W1). A binding records the context the quantity checker needs —
document digest, locator and occurrence, reporting entity, measure, currency, scale, sign convention, period kind,
measurement date or duration, and a separate future payment bucket — with an origin for every populated field:
CELL_TAG, HEADER, LEAD_IN, DOCUMENT_CONVENTION, QUOTATION or USER_ASSUMPTION. Unknown stays NOT_STATED.

A binding is a draft: it reviews nothing and approves nothing. The proposal reads only the table that holds the cell, its
own headers, the cell's own filer tag and the one text block directly above that table (never across a table boundary);
several stated dates or units stay alternatives. Contradicting candidates stay a CONFLICT with both locations. A tag's
entity identifier and a document's named entity are linked only by an explicit mapping; a legal-entity breakdown member is
entity-specific, never the consolidated group. No currency is converted; no zero is assigned to a dash.

The check against a request reuses evidence.quantity_check (the R03-13F2 scope rules) and adds the field-by-field
comparison, so the page, the gap list, the JSON and the package requirement all read one typed result."""
from __future__ import annotations

import copy
import hashlib
import re

from v9.delta import evidence as E, ixbrl as IX, research as R, tables as TB, workspace as w
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.context-binding/1"
CHECK_SCHEMA = "yuclaw.context-check/1"
ORIGINS = ("CELL_TAG", "HEADER", "LEAD_IN", "DOCUMENT_CONVENTION", "QUOTATION", "USER_ASSUMPTION", "NOT_STATED")
FIELDS = ("reporting_entity", "consolidation", "measure", "currency", "scale", "sign_convention", "period_kind", "measurement_date", "duration_start", "duration_end", "payment_bucket", "concept")
PERIOD_KINDS = ("INSTANT", "DURATION")


def _cell(doc, table, row, col):
    t = next((x for x in doc["tables"] if x["index"] == int(table)), None)
    if t is None:
        return None, None, None
    for r in t.get("rows") or []:
        for v in r.get("values") or []:
            if v["row"] == int(row) and v["col"] == int(col):
                return t, r, v
    return t, None, None


def _cand(value, origin, where, **kw) -> dict:
    return {"value": value, "origin": origin, "where": where} | kw


def propose(raw: bytes, table: int, row: int, col: int, *, occurrence: int = 1) -> dict:
    """Candidates for every field of one cell, each with its origin and location. Writes nothing."""
    doc = TB.extract(raw); t, r, v = _cell(doc, table, row, col)
    if v is None:
        raise DeltaRefusal("CONTEXT_LOCATOR", f"no cell at table {table}, row {row}, column {col} in this document; nothing was proposed")
    sha = hashlib.sha256(raw).hexdigest(); loc = {"doc_sha256": sha, "table": int(table), "row": int(row), "col": int(col), "occurrence": int(occurrence), "row_label": r.get("label"), "headers": v.get("headers")}
    c = {f: [] for f in FIELDS}; at = f"table {table}, row {row}, column {col}"
    p = v["parsed"]; per = v.get("period") or {}; u = v.get("unit") or {}
    # the cell's own filer tag
    facts = {f["seq"]: f for f in IX.resolve(doc)["facts"]} if v.get("ix") else {}
    tag = E._tag_of(v, None, facts) if facts else None
    if tag:
        tp = tag.get("period") or {}
        c["concept"].append(_cand(tag["concept"], "CELL_TAG", at, tag_id=tag.get("id")))
        if tag.get("currency"):
            c["currency"].append(_cand(tag["currency"], "CELL_TAG", at, unit=tag.get("unit")))
        if tp.get("type") == "INSTANT":
            c["period_kind"].append(_cand("INSTANT", "CELL_TAG", at)); c["measurement_date"].append(_cand(tp["end"], "CELL_TAG", at))
        elif tp.get("type") == "DURATION":
            c["period_kind"].append(_cand("DURATION", "CELL_TAG", at)); c["duration_start"].append(_cand(tp.get("start"), "CELL_TAG", at)); c["duration_end"].append(_cand(tp["end"], "CELL_TAG", at))
        if tag.get("legal_entity_member"):
            c["reporting_entity"].append(_cand(tag["legal_entity_member"], "CELL_TAG", at, identifier=tag.get("entity_identifier"), kind="LEGAL_ENTITY_MEMBER")); c["consolidation"].append(_cand("ENTITY_SPECIFIC", "CELL_TAG", at))
        elif tag.get("entity_identifier"):
            c["reporting_entity"].append(_cand(tag["entity_identifier"], "CELL_TAG", at, scheme=tag.get("entity_scheme"), kind="TAG_IDENTIFIER", mapping_required=True)); c["consolidation"].append(_cand("CONSOLIDATED", "CELL_TAG", at))
        if tag.get("sign_attribute") == "-":
            c["sign_convention"].append(_cand("TAG_NEGATED", "CELL_TAG", at))
    # the visible column header
    if per.get("end"):
        hk = "INSTANT" if per.get("type") in ("DATE_ONLY", "INSTANT", "POINT") else ("DURATION" if per.get("type") == "DURATION" else None)
        ht = " ".join(v.get("headers") or [])
        if per.get("type") == "YEAR_BUCKET" or (ht.strip().isdigit() and len(ht.strip()) == 4 and not tag):
            c["payment_bucket"].append(_cand(ht.strip(), "HEADER", at))
        elif hk == "DURATION":
            c["period_kind"].append(_cand("DURATION", "HEADER", at, header=ht)); c["duration_end"].append(_cand(per["end"], "HEADER", at, header=ht))
            if per.get("start"):
                c["duration_start"].append(_cand(per["start"], "HEADER", at, header=ht))
        elif hk == "INSTANT":
            c["measurement_date"].append(_cand(per["end"], "HEADER", at, header=ht, note="a bare date header: point or period end is not stated by the header alone"))
    hdr = " ".join(v.get("headers") or []).strip()
    if hdr and (hdr.isdigit() and len(hdr) == 4 or hdr.lower() in ("thereafter", "after 5 years")) and tag and (tag.get("period") or {}).get("type") == "INSTANT":
        c["payment_bucket"].append(_cand(hdr, "HEADER", at, note="the column is a payment-year bucket; the tag's instant is the measurement date, a different role"))
    elif hdr and hdr.lower() == "thereafter":
        c["payment_bucket"].append(_cand(hdr, "HEADER", at))
    elif hdr and hdr.isdigit() and len(hdr) == 4 and not tag and not c["payment_bucket"]:
        c["payment_bucket"].append(_cand(hdr, "HEADER", at, note="an untagged year column is a payment-year bucket; the as-of date is a different role"))
    # unit from the table's own statement (caption, header rows or lead-in) or the document
    if u.get("state") == "SCOPED":
        org = {"TABLE": "HEADER", "DOCUMENT": "DOCUMENT_CONVENTION", "ROW": "HEADER"}.get(u.get("scope"), "HEADER")
        if u.get("currency"):
            c["currency"].append(_cand(u["currency"], org, f"{u.get('scope', '').lower()} statement", statement=u.get("statement")))
        c["scale"].append(_cand(str(u.get("scale") or 1), org, f"{u.get('scope', '').lower()} statement", statement=u.get("statement")))
    # the one block directly above the table
    li = t.get("lead_in") or {}
    for d_ in li.get("as_of") or []:
        c["measurement_date"].append(_cand(d_["end"], "LEAD_IN", "text directly above this table", quote=d_["text"], ambiguous=li.get("state") == "AMBIGUOUS"))
    for us in li.get("units") or []:
        if us.get("currency"):
            c["currency"].append(_cand(us["currency"], "LEAD_IN", "text directly above this table", quote=us["text"]))
    # R03-15: what the amounts measure, only when the text directly above the table (or its caption) says so
    for src_text, org, where_ in ((li.get("text") or "", "LEAD_IN", "text directly above this table"), (t.get("caption") or "", "HEADER", "table caption")):
        low = src_text.lower()
        if re.search(r"principal and (undiscounted )?interest|including (future )?interest|undiscounted contractual (cash flows|payments)", low):
            c["measure"].append(_cand("PRINCIPAL_PLUS_UNDISCOUNTED_INTEREST", org, where_, quote=src_text[:160]))
        elif re.search(r"principal (amounts? )?only|aggregate principal amounts?\b|principal maturities", low):
            c["measure"].append(_cand("PRINCIPAL_ONLY", org, where_, quote=src_text[:160]))
    if p.get("negative"):
        c["sign_convention"].append(_cand("SHOWN_IN_PARENTHESES", "HEADER", at, note="the cell shows parentheses; what they mean is a document convention"))
    if p.get("state") == "DASH_NO_VALUE":
        c["sign_convention"].append(_cand("DASH_SHOWN", "HEADER", at, note="a dash is not a value; no zero is assigned"))
    fields = {}
    for f, cs in c.items():
        vals = {}
        for x in cs:
            vals.setdefault(str(x["value"]), []).append(x)
        if not cs:
            fields[f] = {"state": "NOT_STATED", "candidates": []}
        elif len(vals) == 1:
            fields[f] = {"state": "ONE_VALUE", "value": cs[0]["value"], "candidates": cs, "ambiguous": any(x.get("ambiguous") for x in cs)}
        else:
            alt_only = all(x["origin"] == "LEAD_IN" for x in cs)
            fields[f] = {"state": "ALTERNATIVES" if alt_only else "CONFLICT", "values": sorted(vals), "candidates": cs}
    structure = {"structure_notes": t.get("structure_notes") or [], "lead_in": li or None, "table_unit": u.get("state"), "cell_state": p.get("state")}
    out = {"schema": SCHEMA + "#proposal", "locator": loc, "value": {"raw": p.get("raw"), "state": p.get("state"), "value": p.get("value")}, "fields": fields, "tag": tag, "structure": structure,
           "rules": ["the proposal reads this table, its headers, this cell's tag and the one text block directly above the table only", "several stated dates or units stay alternatives", "a conflict keeps both locations", "a dash is never given a value"]}
    out["proposal_digest"] = w.digest(out)
    return out


def draft(proposal: dict, choices: dict | None = None, assumptions: dict | None = None, *, name: str = "", entity_map: dict | None = None) -> dict:
    """A binding from a proposal. `choices` picks one candidate value for a field with ALTERNATIVES (a CONFLICT is kept as a conflict even
    when a value is chosen); `assumptions` adds USER_ASSUMPTION values for fields the source does not state. Writes nothing."""
    choices = choices or {}; assumptions = assumptions or {}; fields = {}
    for f in FIELDS:
        pf = proposal["fields"].get(f) or {"state": "NOT_STATED", "candidates": []}
        if pf["state"] == "ONE_VALUE":
            c0 = pf["candidates"][0]; fields[f] = {"value": pf["value"], "origin": c0["origin"], "where": [x["where"] for x in pf["candidates"]], "state": "SUPPORTED" if not pf.get("ambiguous") else "CHOSEN_FROM_ALTERNATIVES"}
        elif pf["state"] == "ALTERNATIVES":
            ch = choices.get(f)
            if ch is None:
                fields[f] = {"value": None, "origin": "NOT_STATED", "state": "ALTERNATIVES_NOT_CHOSEN", "alternatives": pf["values"]}
            elif str(ch) not in pf["values"]:
                raise DeltaRefusal("CONTEXT_CHOICE", f"{f}: {ch!r} is not one of the stated alternatives {pf['values']}; nothing was saved")
            else:
                c0 = next(x for x in pf["candidates"] if str(x["value"]) == str(ch)); fields[f] = {"value": c0["value"], "origin": c0["origin"], "where": [c0["where"]], "quote": c0.get("quote"), "state": "CHOSEN_FROM_ALTERNATIVES", "alternatives": pf["values"]}
        elif pf["state"] == "CONFLICT":
            fields[f] = {"value": None, "origin": "NOT_STATED", "state": "CONFLICT", "values": pf["values"], "locations": [{"value": x["value"], "origin": x["origin"], "where": x["where"]} for x in pf["candidates"]]}
        else:
            fields[f] = {"value": None, "origin": "NOT_STATED", "state": "NOT_STATED"}
        if f in assumptions and assumptions[f] not in (None, ""):
            if fields[f]["state"] in ("SUPPORTED", "CHOSEN_FROM_ALTERNATIVES") and str(fields[f]["value"]) != str(assumptions[f]):
                fields[f]["assumption_contradicts_source"] = {"assumed": assumptions[f]}
                fields[f]["state"] = "CONFLICT"
            elif fields[f]["state"] in ("NOT_STATED", "ALTERNATIVES_NOT_CHOSEN"):
                fields[f] = {"value": R.clean_text(assumptions[f], 120), "origin": "USER_ASSUMPTION", "state": "ASSUMED", "where": ["your own input"]}
    if fields["period_kind"]["value"] not in (None,) + PERIOD_KINDS:
        raise DeltaRefusal("CONTEXT_INPUT", "period kind must be INSTANT or DURATION")
    body = {"schema": SCHEMA, "locator": proposal["locator"], "proposal_digest": proposal["proposal_digest"], "fields": fields, "entity_map": {str(k).strip(): R.clean_text(v, 120) for k, v in (entity_map or {}).items() if v},
            "choices": {k: str(v) for k, v in choices.items() if v not in (None, "")}, "assumptions": {k: R.clean_text(v, 120) for k, v in assumptions.items() if v not in (None, "")},
            "value": proposal["value"], "structure": proposal["structure"], "review": "DRAFT — not a fact review and not an approval"}
    return body


def save(desk, body: dict, *, parent: dict | None = None, project: str | None = None, name: str = "") -> dict:
    b = copy.deepcopy(body); b["project"] = project or b.get("project")
    return R.ResearchStore(desk.root).save("CONTEXT_BINDING", b, parent=parent, name=name or f"Context of table {body['locator']['table']} row {body['locator']['row']}")


def check(binding: dict, request: dict, raw: bytes | None, *, cite_value=None, cite_unit=None, quote=None) -> dict:
    """The binding against a request {entity:{name, consolidation, member?}, currency, measure, period:{type: POINT|DURATION, start?, end}, payment_bucket?}.
    Each field: SUPPORTED, CONFLICT (with both locations), NOT_CHECKED (the binding or the request does not state it) or MAPPING_REQUIRED.
    When a value and the source bytes are available, the R03-13F2 quantity check runs on the same cell with the requested context."""
    f = binding["fields"]; rows = {}; per = request.get("period") or {}

    def val(k):
        x = f.get(k) or {}
        return x.get("value") if x.get("state") in ("SUPPORTED", "CHOSEN_FROM_ALTERNATIVES", "ASSUMED") else None

    def conflict_in_binding(k):
        x = f.get(k) or {}
        return x.get("state") == "CONFLICT"
    # currency
    want = request.get("currency")
    if conflict_in_binding("currency"):
        rows["currency"] = {"state": "CONFLICT", "why": "the source states two currencies for this cell", "locations": f["currency"].get("locations")}
    elif not want:
        rows["currency"] = {"state": "NOT_REQUESTED"}
    elif val("currency") is None:
        rows["currency"] = {"state": "NOT_CHECKED", "why": "no currency is stated for this cell"}
    else:
        rows["currency"] = {"state": "SUPPORTED" if val("currency") == want else "CONFLICT", "requested": want, "bound": val("currency"), "origin": f["currency"]["origin"], "no_conversion": True}
    # entity
    we = request.get("entity")
    if not we:
        rows["entity"] = {"state": "NOT_REQUESTED"}
    elif conflict_in_binding("reporting_entity"):
        rows["entity"] = {"state": "CONFLICT", "locations": f["reporting_entity"].get("locations")}
    elif val("reporting_entity") is None:
        rows["entity"] = {"state": "NOT_CHECKED", "why": "no reporting entity is established for this cell"}
    else:
        tg = {"legal_entity_member": val("reporting_entity") if val("consolidation") == "ENTITY_SPECIFIC" else None, "entity_identifier": val("reporting_entity") if val("consolidation") != "ENTITY_SPECIFIC" else None}
        if f["reporting_entity"]["origin"] == "USER_ASSUMPTION":
            es, detail = ("MATCH" if val("reporting_entity") == we.get("name") else "CONFLICT"), {"assumed": val("reporting_entity")}
        else:
            es, detail = E.entity_reading(tg, we if isinstance(we, dict) else {"name": we}, binding.get("entity_map") or {})
        rows["entity"] = {"state": {"MATCH": "SUPPORTED", "CONFLICT": "CONFLICT", "NOT_CHECKED": "MAPPING_REQUIRED"}[es], "requested": we, "bound": val("reporting_entity"), "consolidation": val("consolidation"), "detail": detail, "origin": f["reporting_entity"]["origin"]}
    # measure
    wm = request.get("measure")
    if not wm:
        rows["measure"] = {"state": "NOT_REQUESTED"}
    elif val("concept") is None and val("measure") is None:
        rows["measure"] = {"state": "NOT_CHECKED", "why": "no concept or measure is stated for this cell"}
    else:
        bound = val("concept") or val("measure"); rows["measure"] = {"state": "SUPPORTED" if bound == wm else "CONFLICT", "requested": wm, "bound": bound}
    # period: kind first; a duration is not an instant because its end date matches
    if not per:
        rows["period"] = {"state": "NOT_REQUESTED"}
    elif conflict_in_binding("period_kind") or conflict_in_binding("measurement_date") or conflict_in_binding("duration_end"):
        k_ = next(k for k in ("period_kind", "measurement_date", "duration_end") if conflict_in_binding(k))
        rows["period"] = {"state": "CONFLICT", "why": "the source dates this cell two ways", "locations": f[k_].get("locations")}
    else:
        kind = val("period_kind"); want_kind = "INSTANT" if per.get("type") == "POINT" else "DURATION"
        end = val("measurement_date") if kind == "INSTANT" or (kind is None and val("measurement_date")) else val("duration_end")
        if kind is None and end is None:
            rows["period"] = {"state": "NOT_CHECKED", "why": "no date is stated for this cell"}
        elif kind is not None and kind != want_kind:
            rows["period"] = {"state": "CONFLICT", "why": f"the request is {'a point in time' if want_kind == 'INSTANT' else 'a period'}; the source states {'a point in time' if kind == 'INSTANT' else 'a period'}" + (" (the end dates match, which does not make them the same)" if end == per.get("end") else ""), "requested": per, "bound": {"kind": kind, "end": end, "start": val("duration_start")}}
        elif end != per.get("end"):
            rows["period"] = {"state": "CONFLICT", "requested": per, "bound": {"kind": kind, "end": end}, "origin": (f.get("measurement_date") or f.get("duration_end") or {}).get("origin")}
        elif kind is None:
            rows["period"] = {"state": "NOT_CHECKED", "why": "the date matches but the source does not say whether it is a point or a period end", "bound_end": end}
        elif want_kind == "DURATION" and per.get("start") and val("duration_start") and val("duration_start") != per["start"]:
            rows["period"] = {"state": "CONFLICT", "requested": per, "bound": {"kind": kind, "start": val("duration_start"), "end": end}}
        else:
            rows["period"] = {"state": "SUPPORTED", "requested": per, "bound": {"kind": kind, "end": end, "start": val("duration_start")}, "origin": (f.get("measurement_date") if kind == "INSTANT" else f.get("duration_end"))["origin"]}
    # payment bucket: its own role, never the measurement date
    wb = request.get("payment_bucket")
    if not wb:
        rows["payment_bucket"] = {"state": "NOT_REQUESTED"} if val("payment_bucket") is None else {"state": "NOT_REQUESTED", "bound": val("payment_bucket"), "note": "this cell is a payment bucket; its measurement date is a different role"}
    elif val("payment_bucket") is None:
        rows["payment_bucket"] = {"state": "NOT_CHECKED", "why": "no payment bucket is stated for this cell"}
    else:
        rows["payment_bucket"] = {"state": "SUPPORTED" if str(val("payment_bucket")) == str(wb) else "CONFLICT", "requested": wb, "bound": val("payment_bucket")}
    q = None
    if raw is not None and cite_value is not None and cite_unit:
        cite = {"value": cite_value, "unit": cite_unit, "quote": quote or binding.get("quote") or ""}
        if we:
            cite["entity"] = we if isinstance(we, dict) else {"name": we}; cite["entity_map"] = binding.get("entity_map") or {}
        q = E.quantity_check(cite, raw, per or None) if cite["quote"] else None
    conflicts = [k for k, r_ in rows.items() if r_["state"] == "CONFLICT"]; unchecked = [k for k, r_ in rows.items() if r_["state"] in ("NOT_CHECKED", "MAPPING_REQUIRED")]
    gaps = (E.quantity_gaps(q) if q and q.get("state") else []) + [f"{k.upper()}_NOT_CHECKED" for k in unchecked] + [f"{k.upper()}_CONFLICT" for k in conflicts]
    out = {"schema": CHECK_SCHEMA, "locator": binding["locator"], "request": request, "fields": rows, "conflicts": conflicts, "not_checked": unchecked, "quantity": q, "gaps": sorted(set(gaps)),
           "state": "CONFLICT" if conflicts else ("PARTLY_CHECKED" if unchecked else "SUPPORTED"), "review": "DRAFT — a check of the stated context, not a fact review",
           "note": "a check failure is not proof that a real filing number is wrong"}
    out["check_digest"] = w.digest({k: out[k] for k in ("locator", "request", "fields", "conflicts", "not_checked", "state")})
    return out


# ---------------------------------------------------------------- a fictional fixture document (F6), labelled
FIXTURE_HTML = """<!doctype html><html lang=en><meta charset=utf-8><title>FICTIONAL FIXTURE R03-14 F6</title>
<body><p>FICTIONAL PRACTICE DOCUMENT — Parent A Holdings (fictional). Not an issuer document.</p>
<div style="display:none"><ix:header><ix:resources>
<xbrli:context id="c_parent_i"><xbrli:entity><xbrli:identifier scheme="http://fictional.invalid/id">ZZPA-0001</xbrli:identifier></xbrli:entity><xbrli:period><xbrli:instant>2026-09-30</xbrli:instant></xbrli:period></xbrli:context>
<xbrli:context id="c_subb_i"><xbrli:entity><xbrli:identifier scheme="http://fictional.invalid/id">ZZPA-0001</xbrli:identifier><xbrli:segment><xbrldi:explicitMember dimension="dei:LegalEntityAxis">zz:SubsidiaryBMember</xbrldi:explicitMember></xbrli:segment></xbrli:entity><xbrli:period><xbrli:instant>2026-09-30</xbrli:instant></xbrli:period></xbrli:context>
<xbrli:context id="c_parent_d"><xbrli:entity><xbrli:identifier scheme="http://fictional.invalid/id">ZZPA-0001</xbrli:identifier></xbrli:entity><xbrli:period><xbrli:startDate>2026-01-01</xbrli:startDate><xbrli:endDate>2026-09-30</xbrli:endDate></xbrli:period></xbrli:context>
<xbrli:unit id="usd"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit></ix:resources></ix:header></div>
<p>Cash by legal entity (in millions of U.S. dollars)</p>
<table><tr><th></th><th>September 30, 2026</th></tr>
<tr><td>Subsidiary B restricted cash</td><td><ix:nonFraction name="zz:RestrictedCash" contextRef="c_subb_i" unitRef="usd" scale="6" decimals="-6">60</ix:nonFraction></td></tr>
<tr><td>Parent A cash</td><td><ix:nonFraction name="zz:Cash" contextRef="c_parent_i" unitRef="usd" scale="6" decimals="-6">10</ix:nonFraction></td></tr></table>
<p>Cash flow (in millions of U.S. dollars)</p>
<table><tr><th></th><th>Nine months ended September 30, 2026</th></tr>
<tr><td>Net change in cash</td><td><ix:nonFraction name="zz:CashPeriodIncrease" contextRef="c_parent_d" unitRef="usd" scale="6" decimals="-6">12</ix:nonFraction></td></tr></table>
<p>Long-term debt maturities as of September 30, 2026 (in millions of U.S. dollars)</p>
<table><tr><th></th><th>2027</th><th>2030</th><th>Thereafter</th></tr>
<tr><td>Finance leases</td><td>&mdash;</td><td>&mdash;</td><td>&mdash;</td></tr>
<tr><td>Senior notes</td><td><ix:nonFraction name="zz:DebtMaturity" contextRef="c_parent_i" unitRef="usd" scale="6" decimals="-6">5</ix:nonFraction></td><td><ix:nonFraction name="zz:DebtMaturity" contextRef="c_parent_i" unitRef="usd" scale="6" decimals="-6">40</ix:nonFraction></td><td>8</td></tr>
<tr><td>Total</td><td>5</td><td>40</td><td>8</td></tr></table>
<p>Amounts in the following table are as of June 30, 2026 or as of September 30, 2026 as indicated in millions of U.S. dollars</p>
<table><tr><th></th><th>Amount</th></tr><tr><td>Other commitments</td><td>7</td></tr></table>
<p>Untagged schedule</p>
<table><tr><th></th><th>2027</th><th>2028</th><th>2029</th><th>Total</th></tr><tr><td>Notes</td><td>1</td><td>2</td><td>1</td><td>4</td></tr><tr><td>Leases</td><td>&mdash;</td><td>2</td><td>&mdash;</td><td>2</td></tr></table>
</body></html>"""


# ---------------------------------------------------------------- R03-15 K11 fictional fixture: 52/53-week fiscal period, principal plus interest
FIXTURE_K11_HTML = """<!doctype html><html lang=en><meta charset=utf-8><title>FICTIONAL FIXTURE R03-15 K11</title>
<body><p>FICTIONAL PRACTICE DOCUMENT — ZZ Retail Holdings (fictional). Not an issuer document.</p>
<div style="display:none"><ix:header><ix:resources>
<xbrli:context id="fy52"><xbrli:entity><xbrli:identifier scheme="http://fictional.invalid/id">ZZRH-0001</xbrli:identifier></xbrli:entity><xbrli:period><xbrli:startDate>2025-12-28</xbrli:startDate><xbrli:endDate>2026-12-26</xbrli:endDate></xbrli:period></xbrli:context>
<xbrli:context id="i1226"><xbrli:entity><xbrli:identifier scheme="http://fictional.invalid/id">ZZRH-0001</xbrli:identifier></xbrli:entity><xbrli:period><xbrli:instant>2026-12-26</xbrli:instant></xbrli:period></xbrli:context>
<xbrli:unit id="usd"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit></ix:resources></ix:header></div>
<p>Operating results (in millions of U.S. dollars)</p>
<table><tr><th></th><th>52 weeks ended December 26, 2026</th></tr>
<tr><td>Net cash provided by operating activities</td><td><ix:nonFraction name="zz:NetCashOperating" contextRef="fy52" unitRef="usd" scale="6" decimals="-6">310</ix:nonFraction></td></tr></table>
<p>Contractual obligations as of December 26, 2026, undiscounted principal and interest (in millions of U.S. dollars)</p>
<table><tr><th></th><th>2027</th><th>2028</th><th>Thereafter</th></tr>
<tr><td>Senior notes</td><td>45</td><td>45</td><td>540</td></tr></table>
<p>Long-term debt principal maturities as of December 26, 2026 (in millions of U.S. dollars)</p>
<table><tr><th></th><th>2027</th><th>2028</th><th>Thereafter</th></tr>
<tr><td>Senior notes</td><td>&mdash;</td><td>&mdash;</td><td>500</td></tr><tr><td>Total</td><td>&mdash;</td><td>&mdash;</td><td>500</td></tr></table>
</body></html>"""
