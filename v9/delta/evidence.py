"""Claim-to-input-to-source traces and evidence completeness (V10 R03-12 W6/W7). Everything here reads; nothing is adopted or applied.

trace()        one displayed conclusion, through the exact thesis/case version and typed edges, to pinned documents. Edge types are quotes,
               extracts, normalizes, derives, assumes, computes and depends_on. An assumption never becomes an extraction. Traversal is
               finite; a cycle or a depth/node limit is reported, and a missing link stays a visible unresolved item.
completeness() the required inputs of one thesis version (explicit denominator) with independent dimensions: transport integrity, document
               identity, passage location, quantity reconciliation, arithmetic replay, source review, owner acceptance. There is no combined score.
impact()       which drafts a source reaches, reusing the same citations; unrelated controls are named as unaffected; a failed lookup is not "no impact"."""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from v9.delta import cashtrace as CT, chronology as CHR, priority as P, research as R, source_view as SV, srcindex as SI, stress as S, tables as TB, thesis as T, thesis_view as TV, workspace as w
from v9.delta import source_chrono as SC
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.evidence-trace/1"
COMPLETENESS_SCHEMA = "yuclaw.evidence-completeness/1"
EDGE_TYPES = ("quotes", "extracts", "normalizes", "derives", "assumes", "computes", "depends_on", "context_checked_by")
MAX_NODES = 4000
MAX_DEPTH = 12
_doc_cache: dict = {}
_TEXT_AMOUNT = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(billion|million|thousand)\b", re.I)
_TEXT_MAG = {"billion": 1000000000, "million": 1000000, "thousand": 1000}
UNIT_SCALE = {"CAD_million": 1000000, "USD_million": 1000000, "million_shares": 1000000, "CAD_billion": 1000000000, "USD_billion": 1000000000, "CAD_thousand": 1000, "USD_thousand": 1000, "CAD": 1, "USD": 1, "count": 1,
              "EUR_million": 1000000, "GBP_million": 1000000, "EUR_billion": 1000000000, "GBP_billion": 1000000000, "EUR_thousand": 1000, "GBP_thousand": 1000, "EUR": 1, "GBP": 1}   # R03-14: a unit is supported; no amount is converted between currencies
MONEY_CURRENCIES = ("CAD", "USD", "EUR", "GBP")
LEGAL_ENTITY_AXES = ("LegalEntityAxis", "ConsolidatedEntitiesAxis", "ConsolidationItemsAxis")


def walk(start: str, edges: list, *, max_depth: int = MAX_DEPTH, max_nodes: int = MAX_NODES) -> dict:
    """Bounded traversal along edges from `start`. Reports reached nodes, cycles and truncation instead of claiming completeness."""
    out = {}
    for e in edges:
        out.setdefault(e["from"], []).append(e["to"])
    seen, cycles, truncated, order = {start}, [], [], [start]
    def go(n, path, depth):
        if len(seen) > max_nodes:
            truncated.append({"at": n, "reason": "NODE_LIMIT"}); return
        for m in out.get(n, []):
            if m in path:
                cycles.append(path[path.index(m):] + [m]); continue
            if depth + 1 > max_depth:
                truncated.append({"at": m, "reason": "DEPTH_LIMIT"}); continue
            if m not in seen:
                seen.add(m); order.append(m); go(m, path + [m], depth + 1)
    go(start, [start], 0)
    return {"reached": order, "cycles": cycles, "truncated": truncated, "complete": not cycles and not truncated}


def _spec_rows(spec, case) -> list:
    rows = []; ev_by_quote = {c.get("quote"): c for c in SI.case_citations(case) if c.get("quote")}
    for o in spec.get("origins") or []:
        kind = {"SOURCE": "SOURCE", "ASSUMPTION": "ASSUMPTION", "DERIVED": "DERIVED", "CUSTOMER_INPUT": "CUSTOMER_INPUT"}.get(o.get("origin"), "UNKNOWN")
        c = ev_by_quote.get(o.get("quote")) if kind == "SOURCE" else None
        cites = [c] if c else ([{"url": o.get("ref"), "quote": o.get("quote"), "fact_id": None, "value": None, "unit": None, "as_of": o.get("as_of")}] if kind == "SOURCE" else [])
        val = T._get(spec["base"], o["path"]) if o.get("path") else None
        rows.append({"id": f'spec:{o["path"]}', "group": "input", "label": o["path"], "kind": kind, "value": val, "note": o.get("note"), "citations": cites, "decisive": o["path"] in ("opening_usable_cash", "capex", "operating_cash", "distributions")})
    return rows


def required_inputs(spec: dict, case: dict) -> list:
    """The denominator: every input the engine takes for this version, once. Accounts and obligations from the case; assumptions and sourced inputs from the spec."""
    rows = _spec_rows(spec, case); seen_q = {c.get("quote") for r in rows for c in r["citations"] if c.get("quote")}
    for a in case.get("accounts") or []:
        ev = (a.get("opening") or {}).get("evidence")
        if ev and ev.get("quote") not in seen_q:
            rows.append({"id": f'account:{a["key"]}', "group": "restricted_cash" if a.get("kind") != "unrestricted" else "cash", "label": a.get("label"), "kind": "SOURCE", "value": ev.get("value"), "note": None, "citations": [ev], "decisive": True})
        elif not ev and (a.get("opening") or {}).get("value") is None:
            rows.append({"id": f'account:{a["key"]}', "group": "cash", "label": a.get("label"), "kind": "CUSTOMER_INPUT", "value": None, "note": (a.get("opening") or {}).get("carry"), "citations": [], "decisive": True})
    for ob in case.get("obligations") or []:
        ev = ob.get("evidence") or []
        rows.append({"id": f'obligation:{ob.get("key") or ob.get("id") or ob.get("label")}', "group": "obligation", "label": ob.get("label") or ob.get("name") or ob.get("key"), "kind": "SOURCE" if ev else "UNSOURCED", "value": None, "note": ob.get("basis"), "citations": ev, "decisive": True})
    it = case.get("interest") or {}
    if it.get("evidence"):
        rows.append({"id": "interest", "group": "interest", "label": "cash interest", "kind": "SOURCE", "value": None, "note": None, "citations": it["evidence"], "decisive": False})
    rows.append({"id": "threshold", "group": "condition", "label": "tested threshold", "kind": "POLICY", "value": spec.get("threshold"), "note": spec.get("threshold_origin"), "citations": [], "decisive": True})
    return rows


def _money(value, unit):
    try:
        return Decimal(str(value)) * Decimal(UNIT_SCALE[unit])
    except (KeyError, InvalidOperation, TypeError):
        return None


def _doc(raw: bytes) -> dict:
    """R03-52 xp (XP-TWO-WS-01): keyed by the cache scope too (isolation.cache_scope: one per server and workspace), so another workspace's
    evidence check of the same bytes runs its own confined parse; before, this cache sat above the R03-51 scoped one and bypassed it."""
    import hashlib
    from v9.delta import isolation as _iso
    key = (_iso.current_scope(), hashlib.sha256(raw).hexdigest())
    if key not in _doc_cache:
        if len(_doc_cache) > 64:
            _doc_cache.clear()
        _doc_cache[key] = TB.extract(raw)
    return _doc_cache[key]


def _text_amounts(quote: str) -> list:
    return [Decimal(m[1].replace(",", "")) * _TEXT_MAG[m[2].lower()] for m in _TEXT_AMOUNT.finditer(quote or "")]


def _textual(quote, v, stored) -> dict:
    if stored is not None and any(abs(a) == abs(stored) for a in _text_amounts(quote)):
        return {"state": "TEXT_VALUE_PRESENT", "basis": "amount and magnitude stated in the sentence"}
    if _digits_in(quote, v) or (stored is not None and _digits_in(quote, stored)):
        return {"state": "TEXT_VALUE_PRESENT", "basis": "the digits appear in the quotation; scale and period come from the sentence, not structure"}
    return {"state": "TEXT_VALUE_NOT_IN_QUOTE", "note": "the stored value was not seen in the quotation at its stated scale; it may be a calculation from it"}


def quantity_check(cite: dict, raw: bytes | None, period: dict | None = None) -> dict:
    """Stored value against the located table row: scale, unit and period read from structure. Two columns holding the digits stay unresolved unless the period selects one."""
    v, u = cite.get("value"), cite.get("unit")
    if v is None:
        return {"state": "NOT_NUMERIC"}
    quote = cite.get("quote") or ""; stored = _money(v, u)
    if stored is None:
        return _textual(quote, v, None) | {"unit": u, "unit_normalized": False}
    if raw is None or raw.startswith(b"%PDF"):
        return _textual(quote, v, stored) | {"structure": "NO_TABLE_STRUCTURE_FOR_THIS_DOCUMENT"}
    d = _doc(raw); rows = TB.match_quote(d, quote)
    if not rows:
        return _textual(quote, v, stored) | {"structure": "NOT_A_TABLE_ROW"}
    return _check_rows(d, raw, rows, stored, cite, period)


def quantity_check_cell(cite: dict, raw: bytes | None, locator: dict, period: dict | None = None) -> dict:
    """R03-44 yz (IR44-S2-12): the same reading as quantity_check, restricted to ONE bound cell (locator table/row/col) of the row the quote
    matches, so another column of that row is never read in its place. {"state": "CELL_NOT_IN_QUOTED_ROW"} when the quote does not locate
    the bound cell's row. Read only; quantity_check is unchanged."""
    v, u = cite.get("value"), cite.get("unit")
    if v is None:
        return {"state": "NOT_NUMERIC"}
    stored = _money(v, u)
    if stored is None or raw is None or raw.startswith(b"%PDF"):
        return {"state": "CELL_NOT_IN_QUOTED_ROW"}
    d = _doc(raw); tb, rw, cl = locator.get("table"), locator.get("row"), locator.get("col")
    keep = [(t, dict(row, values=[c for c in row["values"] if c.get("col") == cl])) for t, row in TB.match_quote(d, cite.get("quote") or "") if t["index"] == tb and row["row"] == rw]
    if not keep or not keep[0][1]["values"]:
        return {"state": "CELL_NOT_IN_QUOTED_ROW"}
    return _check_rows(d, raw, keep[:1], stored, cite, period)


def doc_currency(raw: bytes, d: dict | None = None) -> dict | None:
    """A currency for the whole document only when the document itself pins one: one explicit statement in its text, or exactly one money unit in its tagged data."""
    from v9.delta import ixbrl as IX
    d = d or _doc(raw); found = {u["currency"]: u["text"] for u in d.get("doc_unit_statements") or [] if u.get("currency")}
    if len(found) == 1:
        c, t = next(iter(found.items())); return {"currency": c, "basis": "DOCUMENT_STATEMENT", "statement": t}
    if len(found) > 1:
        return None
    try:
        tagged = {(f.get("unit") or {}).get("measure") for f in IX.resolve(d)["facts"] if f.get("state") == "VALUE"}
    except Exception:                                                    # a document with no usable tagged data simply offers no default
        return None
    money = {m.split(":")[1] for m in tagged if m and m.startswith("iso4217:")}
    return {"currency": next(iter(money)), "basis": "INLINE_XBRL_UNIT", "statement": "the document's tagged amounts use one currency"} if len(money) == 1 else None


def _cell_period_matches(c, period, point, months) -> bool:
    per = c.get("period") or {}
    return per.get("end") == period["end"] and (point or months is None or per.get("months") in (months, None))


def _check_rows(d, raw, rows, stored, cite, period) -> dict:
    """Period first, then the cell: a requested date is never replaced by another column. Signed comparison; currency compared when the record states one. Each failure keeps its own state."""
    u = cite.get("unit") or ""; want_cur = u.split("_")[0] if u[:3] in ("USD", "CAD", "EUR", "GBP") else None
    cells = [(t, c) for t, row in rows for c in row["values"] if c["role"] == "VALUE" or c["parsed"]["state"] == "DASH_NO_VALUE"]
    point = (period or {}).get("type") == "POINT"; months = {"Q": 3, "H": 6, "9M": 9, "FY": 12}.get(((period or {}).get("label") or "").split(":")[0])
    want_end = (period or {}).get("end")
    period_not_stated = False
    if want_end:
        chosen = [(t, c) for t, c in cells if _cell_period_matches(c, period, point, months)]
        if not chosen:
            stated = [c for _t, c in cells if (c.get("period") or {}).get("end")]
            if stated:                                                        # columns that state a date, and none is the requested one: never use another date instead
                found = sorted({(c.get("period") or {}).get("end") for c in stated})
                return {"state": "PERIOD_NOT_FOUND", "requested_end": want_end, "found_ends": found, "stored_normalized": format(stored, "f"), "note": "no column for the requested date; another date is not used in its place"}
            chosen = cells if _row_label_is_year(rows, want_end) else []
            if not chosen:                                                    # the table states no date at all for these cells: a qualified find, not a match
                period_not_stated = True; chosen = cells
        cells = chosen
    fx = _cell_tags(d) if any(c.get("ix") for _t, c in cells) else {}
    labels = {(t["index"], row["row"]): row.get("label") for t, row in rows}
    hits, opposite, unknown, dash_cells = [], [], False, []
    for t, c in cells:
        p = c["parsed"]
        if p["state"] == "DASH_NO_VALUE":
            if stored == 0:
                dash_cells.append((t, c))
            continue
        if p["state"] != "VALUE" or c["role"] != "VALUE":
            continue
        if (c.get("unit") or {}).get("state") != "SCOPED":
            unknown = True; continue
        amount = Decimal(p["value"]) * Decimal(c["unit"].get("scale") or 1)
        rec = _rec(t, c, amount, fx, labels)
        if amount == stored:
            hits.append(rec)
        elif amount == -stored:
            opposite.append(rec)
    if period_not_stated:                                                 # the table states no date; the cell's own tag may
        tagged = [h for h in hits + opposite if h["tag"]]
        ok = [h for h in tagged if _tag_period_matches(h["tag"], period)]
        if ok:
            for h in ok:
                h["period_basis"] = "CELL_TAG"
            hits = [h for h in hits if h in ok]; opposite = [h for h in opposite if h in ok]; period_not_stated = False
        elif tagged and len(tagged) == len(hits) + len(opposite) and all(_tag_period_comparable(h["tag"], period) and (h["tag"]["period"] or {}).get("end") != want_end for h in tagged):
            return {"state": "PERIOD_NOT_FOUND", "basis": "CELL_TAG", "requested_end": want_end, "found_ends": sorted({(h["tag"]["period"] or {}).get("end") for h in tagged}), "stored_normalized": format(stored, "f"), "note": "the table states no date, and the filer's tag on this cell dates it differently"}
    period_status = ("CHECKED" if not period_not_stated else "NOT_STATED") if want_end else "NOT_REQUESTED"
    # 1. What the source shows for this amount (the interpretation), kept apart from 2. whether date and currency are the requested ones.
    if hits:
        out, used = {"state": "COMPATIBLE_PERIOD_NOT_STATED", "unresolved": True, "requested_end": want_end, "note": "the amount was found in this row, but the table does not state a date for it"} if period_not_stated else {"state": "COMPATIBLE", "note": "stored amount found under these headers; this does not establish the amount is the intended metric"}, hits
        interp = "VALUE_SHOWN"
    elif dash_cells:
        used = [_rec(t, c, Decimal(0), fx, labels) | {"sign": "DASH"} for t, c in dash_cells]
        zero = _zero_support(d, raw, cite, period); tags = [h["tag"] for h in used]
        if zero:
            out, interp = {"state": "DASH_ZERO_BY_PINNED_CONVENTION", "support": zero, "note": "the source shows a dash, and the document itself says what a dash means"}, "ZERO_STATED_BY_DOCUMENT"
        elif want_end and not period_not_stated and tags and all(g and g["format"] in _zero_formats() for g in tags):
            out, interp = {"state": "DASH_ZERO_BY_PINNED_CONVENTION", "support": {"kind": "CELL_TAG_FIXED_ZERO", "tags": tags}, "note": "the period selects this dash, and the filer tagged this very cell as zero"}, "ZERO_TAGGED_ON_CELL"
        else:
            foot = _row_total_support(rows, dash_cells, fx)
            if foot:
                out, interp = {"state": "DASH_SUM_BOUNDED_BY_ROW_TOTAL", "unresolved": True, "support": foot, "note": "the row's total equals the sum of its shown amounts, so the dashes together add to about zero; that does not show that any one dash is zero"}, "DASH_UNKNOWN_SUM_BOUNDED"
            else:
                out, interp = {"state": "DASH_CELL_STORED_AS_ZERO", "unresolved": True, "note": "the source shows a dash; the record reads it as zero, which is an interpretation the document does not establish"}, "DASH_UNKNOWN"
    elif opposite:
        same = [h for h in opposite if h["tag"] and Decimal(h["tag"]["value"]) == stored and _tag_period_matches(h["tag"], period)] if want_end else []
        conv = cite.get("sign_convention")
        if same:                                                          # the filer's own tag on this cell records the amount with the stored sign
            for h in same:
                h["sign_basis"] = "CELL_TAG"
            out, used, interp = {"state": "COMPATIBLE_UNDER_TAGGED_SIGN", "note": "shown in parentheses, but the filer's own tag on this cell records the amount with the stored sign under the named concept; the raw cell is unchanged"}, same, "SIGN_BY_FILER_TAG"
        elif conv and conv.get("id") and conv.get("statement") and conv.get("source"):
            out, used, interp = {"state": "COMPATIBLE_UNDER_SIGN_CONVENTION", "transform": {"op": "NEGATE", "convention": conv}, "note": "matches after the stated sign convention; the raw value is unchanged"}, opposite, "SIGN_BY_RECORDED_CONVENTION"
        else:
            out, used, interp = {"state": "SIGN_OPPOSITE", "unresolved": True, "note": "the amount has the opposite sign in the source; no sign convention is recorded for this value"}, opposite, "SIGN_OPPOSITE"
    else:
        return {"state": "UNIT_NOT_ESTABLISHED" if unknown else "INCONSISTENT", "stored_normalized": format(stored, "f"), "rows": len(rows)}
    scope = _scope(used, cite, period, want_cur, d, raw, stored, period_status)
    out |= {"interpretation": interp, "scope": scope, "cells": used[:4], "cells_found": len(used), "stored_normalized": format(stored, "f"), "period_checked": period_status == "CHECKED"}
    problems = scope_problems(scope) + (["PERIOD_NOT_CHECKED"] if period_status != "CHECKED" and out["state"] != "COMPATIBLE_PERIOD_NOT_STATED" else []) + (["ENTITY_NOT_CHECKED"] if scope.get("entity") == "NOT_CHECKED" else [])
    if out.get("unresolved"):                                             # the reading itself is open: it keeps its own state, and any date or currency problem is listed beside it
        return out | {"also": problems}
    if problems and problems[0] not in ("PERIOD_NOT_CHECKED", "ENTITY_NOT_CHECKED"):   # an accepted reading never hides a date, currency, entity or unit contradiction
        first = problems[0]
        return out | {"state": first, "interpretation_state": out["state"], "unresolved": True, "also": problems[1:], "requested": {"currency": want_cur, "unit": cite.get("unit"), "period": {k: (period or {}).get(k) for k in ("type", "start", "end")}},
                      "found_currency": scope.get("found_currency"), "stored_currency": want_cur}
    periods = {((h["period"] or {}).get("end") if point else ((h["period"] or {}).get("type"), (h["period"] or {}).get("months"), (h["period"] or {}).get("end"))) for h in used}
    if interp in ("VALUE_SHOWN", "SIGN_BY_FILER_TAG") and len(periods) != 1:
        return out | {"state": "COMPATIBLE_PERIOD_NOT_SELECTED", "interpretation_state": out["state"]}
    if problems:                                                          # a reading the source supports, for a date nobody has checked: not a fully scoped match
        return out | {"unresolved": True, "also": problems}
    return out


SCOPE_PROBLEM_ORDER = ("PERIOD_CONFLICT", "CURRENCY_CONFLICT", "ENTITY_CONFLICT", "UNIT_CONFLICT", "CONCEPT_CONFLICT", "CURRENCY_MISMATCH", "COMPATIBLE_CURRENCY_NOT_STATED")


def scope_problems(scope: dict) -> list:
    """Date and currency problems of one quantity, worst first. Missing metadata (not stated) is kept apart from contradicting metadata (conflict, mismatch)."""
    p = []
    if scope.get("period_conflicts"):
        p.append("PERIOD_CONFLICT")
    cur = scope.get("currency")
    if cur in ("CONFLICT", "MIXED"):
        p.append("CURRENCY_CONFLICT")
    kinds = {c["kind"] for c in scope.get("identity_conflicts") or []}
    p += [k for k in ("ENTITY_CONFLICT", "UNIT_CONFLICT", "CONCEPT_CONFLICT") if k in kinds]
    if cur == "MISMATCH":
        p.append("CURRENCY_MISMATCH")
    if cur == "NOT_STATED":
        p.append("COMPATIBLE_CURRENCY_NOT_STATED")
    return p


def _where(h) -> dict:
    return {"table": h["table"], "row": h["row"], "col": h["col"], "row_label": h.get("row_label"), "headers": h["headers"]}


def _rec(t, c, amount, fx, labels) -> dict:
    p = c["parsed"]
    return {"table": t["index"], "row": c["row"], "col": c["col"], "row_label": labels.get((t["index"], c["row"])), "headers": c["headers"], "period": c["period"], "sign": "NEGATIVE" if p.get("negative") else "POSITIVE", "unit": c["unit"], "footnote": c.get("footnote"), "tag": _tag_of(c, amount, fx)}


def _scope(used, cite, period, want_cur, d, raw, stored, period_status) -> dict:
    """Whether the cells used are the requested date and currency. Each cell's own tag is compared with the request and with its visible header; a contradiction is listed with where it is.
    A schedule's as-of instant and a payment-year bucket are different kinds of period: neither confirms nor contradicts the other."""
    want_ent = cite.get("entity") if isinstance(cite.get("entity"), dict) else ({"name": cite["entity"]} if cite.get("entity") else None)
    s = {"period": period_status, "period_conflicts": [], "currency": "NOT_REQUESTED", "currency_conflicts": [], "identity_conflicts": [], "identity_not_checked": [] if want_ent else ["entity: the citation names none, so it is not compared"], "entity": "NOT_REQUESTED" if not want_ent else "NOT_CHECKED"}
    ent_states = set()
    want_end = (period or {}).get("end"); u = cite.get("unit") or ""; money_request = bool(want_cur)
    for h in used:
        tg = h.get("tag")
        if not tg:
            continue
        tp = tg.get("period") or {}; hp = h.get("period") or {}; at = _where(h) | {"tag_context": tg.get("context"), "tag_id": tg.get("id")}
        if want_end and _tag_period_comparable(tg, period) and not _tag_period_matches(tg, period):
            s["period_conflicts"].append({"against": "REQUESTED", "requested": {k: (period or {}).get(k) for k in ("type", "start", "end")}, "tagged": tp, "cell": at})
        elif hp.get("end") and tp.get("end") and hp["end"] != tp["end"] and ((tp.get("type") == "INSTANT" and hp.get("type") == "DATE_ONLY") or (tp.get("type") == "DURATION" and hp.get("type") == "DURATION")):
            s["period_conflicts"].append({"against": "VISIBLE_HEADER", "header": hp.get("text"), "header_end": hp["end"], "tagged": tp, "cell": at})
        m = tg.get("unit")
        if m and money_request and not tg.get("currency"):
            s["identity_conflicts"].append({"kind": "UNIT_CONFLICT", "requested_unit": u, "tagged_unit": m, "cell": at})
        elif m and not money_request and tg.get("currency") and u in UNIT_SCALE:
            s["identity_conflicts"].append({"kind": "UNIT_CONFLICT", "requested_unit": u, "tagged_unit": m, "cell": at})
        if cite.get("concept") and tg.get("concept") and cite["concept"] != tg["concept"]:
            s["identity_conflicts"].append({"kind": "CONCEPT_CONFLICT", "requested_concept": cite["concept"], "tagged_concept": tg["concept"], "cell": at})
        if want_ent:
            es, detail = entity_reading(tg, want_ent, cite.get("entity_map") or {})
            ent_states.add(es)
            if es == "CONFLICT":
                s["identity_conflicts"].append({"kind": "ENTITY_CONFLICT", "requested_entity": want_ent, "tagged": detail, "cell": at})
            elif es == "NOT_CHECKED":
                s["identity_not_checked"].append(f'entity: {detail["why"]} (table {h["table"]} row {h["row"]})')
        if tg.get("dimensions") and not (want_ent and tg.get("legal_entity_member")):
            s["identity_not_checked"].append(f'dimension: the tag on table {h["table"]} row {h["row"]} belongs to a breakdown member, which the citation does not name')
    if want_ent:
        if not any(h.get("tag") for h in used):
            s["identity_not_checked"].append("entity: no cell used carries a filer tag, so the reporting entity is not established by structure")
        s["entity"] = "CONFLICT" if "CONFLICT" in ent_states else ("MATCH" if ent_states == {"MATCH"} else "NOT_CHECKED")
    if want_cur:
        dc = doc_currency(raw, d); tagged = _tagged_currency(d, stored, want_end) if stored != 0 else None; states = set()
        for h in used:
            tab = (h["unit"] or {}).get("currency"); own = (h.get("tag") or {}).get("currency")
            if tab and own and tab != own:
                s["currency_conflicts"].append({"table_currency": tab, "table_statement": (h["unit"] or {}).get("statement"), "table_scope": (h["unit"] or {}).get("scope"), "tag_currency": own, "tag_unit": (h["tag"] or {}).get("unit"), "requested": want_cur, "cell": _where(h) | {"tag_context": h["tag"].get("context"), "tag_id": h["tag"].get("id")}})
                h["currency_used"] = None; h["currency_basis"] = "CONFLICT"; continue
            cur = tab or own or tagged or (dc or {}).get("currency")
            h["currency_used"] = cur; h["currency_basis"] = "TABLE" if tab else ("CELL_TAG" if own else ("TAGGED_FACT" if tagged else (dc or {}).get("basis")))
            states.add("MATCH" if cur == want_cur else ("UNSTATED" if cur is None else "MISMATCH"))
        s["currency"] = "CONFLICT" if s["currency_conflicts"] else ("MIXED" if {"MATCH", "MISMATCH"} <= states else ("MISMATCH" if "MISMATCH" in states else ("MATCH" if "MATCH" in states else "NOT_STATED")))
        s["requested_currency"] = want_cur
        s["found_currency"] = next((h.get("currency_used") for h in used if h.get("currency_used")), None)
    return s

def _cell_tags(d) -> dict:
    from v9.delta import ixbrl as IX
    try:
        return {f["seq"]: f for f in IX.resolve(d)["facts"]}
    except Exception:                                                     # no usable tagged data: no cell has a tag to read
        return {}


def _zero_formats():
    from v9.delta import ixbrl as IX
    return IX.FORMATS_ZERO


def _tag_of(c, amount, fx) -> dict | None:
    """The filer's inline-XBRL tag on this very cell: used only when it is the cell's one value tag and its magnitude equals the visible amount at the table's scale.
    A reading of the same document, not independent corroboration."""
    vals = [fx[s_] for s_ in c.get("ix") or [] if s_ in fx and fx[s_].get("state") == "VALUE"]
    if len(vals) != 1 or (amount is not None and abs(Decimal(vals[0]["value"])) != abs(amount)):
        return None
    f = vals[0]; m = (f.get("unit") or {}).get("measure")
    dims = f.get("dimensions") or []; le = next((x["member"] for x in dims if any(ax in (x.get("dimension") or "") for ax in LEGAL_ENTITY_AXES)), None)
    return {"concept": f.get("concept"), "value": f["value"], "period": f.get("period"), "unit": m, "currency": m.split(":")[1] if m and m.startswith("iso4217:") else None,
            "sign_attribute": f.get("sign"), "format": f.get("format"), "context": f.get("context_ref"), "id": f.get("id"), "dimensions": bool(dims),
            "entity_identifier": (f.get("entity") or {}).get("id"), "entity_scheme": (f.get("entity") or {}).get("scheme"), "legal_entity_member": le, "dims": [{"dimension": x.get("dimension"), "member": x.get("member")} for x in dims]}


def entity_reading(tg: dict, want: dict, emap: dict) -> tuple:
    """R03-14 W1: the reporting entity of one tagged cell against the requested entity. A tag's identifier and a document's named entity are linked only by an
    explicit mapping; a legal-entity breakdown member is entity-specific, never the consolidated group; with no mapping the entity is NOT_CHECKED, not assumed."""
    member, ident = tg.get("legal_entity_member"), tg.get("entity_identifier")
    want_cons = (want.get("consolidation") or "CONSOLIDATED") == "CONSOLIDATED"
    if member:
        if want_cons and not want.get("member"):
            return "CONFLICT", {"kind": "ENTITY_SPECIFIC_MEMBER", "member": member, "identifier": ident, "why": "the tag belongs to one legal entity inside the group, not the consolidated group"}
        name = emap.get(member)
        if name is None:
            return "NOT_CHECKED", {"member": member, "why": f"no explicit mapping from member {member} to a named entity"}
        return ("MATCH" if name == want.get("name") else "CONFLICT"), {"kind": "MAPPED_MEMBER", "member": member, "mapped_to": name}
    if not ident:
        return "NOT_CHECKED", {"why": "the tag carries no entity identifier"}
    if want.get("consolidation") == "ENTITY_SPECIFIC" and want.get("member"):
        return "CONFLICT", {"kind": "CONSOLIDATED_CONTEXT", "identifier": ident, "why": "the tag is the filer's consolidated context, not the requested legal entity"}
    name = emap.get(ident)
    if name is None:
        return "NOT_CHECKED", {"identifier": ident, "why": f"no explicit mapping from identifier {ident} to a named entity"}
    return ("MATCH" if name == want.get("name") else "CONFLICT"), {"kind": "MAPPED_IDENTIFIER", "identifier": ident, "mapped_to": name}


def _tag_period_matches(tag, period) -> bool:
    tp = tag.get("period") or {}; end = (period or {}).get("end")
    if not end or tp.get("end") != end:
        return False
    if (period or {}).get("type") == "POINT":
        return tp.get("type") == "INSTANT"
    return tp.get("type") == "DURATION" and (not period.get("start") or tp.get("start") == period["start"])


def _tag_period_comparable(tag, period) -> bool:
    """A tag can contradict a stored date only for the same kind of period: an instant against a point, a duration against a duration.
    A schedule's as-of instant against a payment-year bucket is neither a confirmation nor a contradiction."""
    tt = (tag.get("period") or {}).get("type")
    return tt == "INSTANT" if (period or {}).get("type") == "POINT" else tt == "DURATION"


_TOTAL_HEADER = re.compile(r"^total$", re.I)


def _row_total_support(rows, dash_cells, fx=None) -> dict | None:
    """An arithmetic observation, not a value: when a row has exactly one cell headed Total and it equals the sum of the row's shown amounts (one scale),
    the row's dashes together add to zero within the rounding of the shown figures. One sum does not fix several unknowns (+5 and -5 also add to zero),
    and no sign domain is assumed from a label. A dash with its own zero tag is counted as tagged, not as unknown."""
    keys = {(t["index"], c["row"]) for t, c in dash_cells}; out = []; zf = _zero_formats(); fx = fx or {}
    for t, row in rows:
        if (t["index"], row["row"]) not in keys:
            continue
        vals = [c for c in row["values"] if c["role"] == "VALUE" or c["parsed"]["state"] == "DASH_NO_VALUE"]
        tot = [c for c in vals if any(_TOTAL_HEADER.match((h or "").strip()) for h in c["headers"])]
        if len(tot) != 1 or tot[0]["parsed"]["state"] != "VALUE":
            return None
        others = [c for c in vals if c is not tot[0]]; nums = [c for c in others if c["parsed"]["state"] == "VALUE"]
        if not nums or any(c["parsed"]["state"] not in ("VALUE", "DASH_NO_VALUE") or c["parsed"].get("percent") for c in vals):
            return None
        units = {((c.get("unit") or {}).get("state"), (c.get("unit") or {}).get("scale"), (c.get("unit") or {}).get("currency")) for c in nums + tot}
        if len(units) != 1 or next(iter(units))[0] != "SCOPED":
            return None
        sc = Decimal(next(iter(units))[1] or 1); total = Decimal(tot[0]["parsed"]["value"]) * sc; s_ = sum(Decimal(c["parsed"]["value"]) for c in nums) * sc
        if s_ != total:
            return None
        dashes = [c for c in others if c["parsed"]["state"] == "DASH_NO_VALUE"]
        tagged0 = [c for c in dashes if (g := _tag_of(c, Decimal(0), fx)) and g["format"] in zf]
        bound = sc * Decimal(len(nums) + 1) / 2
        out.append({"table": t["index"], "row": row["row"], "label": row.get("label"), "total": format(total, "f"), "sum_of_other_cells": format(s_, "f"), "total_headers": tot[0]["headers"], "dash_headers": [c["headers"] for c in dashes],
                    "dashes_in_row": len(dashes), "dashes_tagged_zero": len(tagged0), "unknown_dashes": len(dashes) - len(tagged0), "rounded_figures": len(nums) + 1, "display_unit": format(sc, "f"), "max_rounding_error": format(bound, "f"),
                    "establishes": f"the {len(dashes) - len(tagged0)} untagged dash(es) in this row add up to between -{format(bound, 'f')} and +{format(bound, 'f')}, if each shown figure is rounded to the nearest {format(sc, 'f')}",
                    "does_not_establish": "that any one dash is zero: " + ("several unknowns can cancel, and nothing here shows they cannot be negative" if len(dashes) - len(tagged0) > 1 else "the single unknown is bounded by rounding, not proved zero")})
    if not out or {(o["table"], o["row"]) for o in out} != keys:
        return None
    return {"kind": "ROW_TOTAL_OBSERVATION", **out[0], "rows": len(out)} if len(out) == 1 else {"kind": "ROW_TOTAL_OBSERVATION", "rows": len(out), "detail": out, "total": out[0]["total"], "sum_of_other_cells": out[0]["sum_of_other_cells"]}

def _row_label_is_year(rows, want_end) -> bool:
    """A maturity schedule often states the year in the row label, not a column: the requested year must equal that label exactly."""
    y = want_end[:4]
    return any(re.sub(r"\s*\(.*?\)\s*$", "", (row.get("label") or "").strip()) == y for _t, row in rows)


def _tagged_currency(d, stored, end) -> str | None:
    """A currency for one amount only when exactly one money unit is tagged for that amount on that date."""
    if end is None:
        return None
    from v9.delta import ixbrl as IX
    try:
        hits = {(f.get("unit") or {}).get("measure") for f in IX.resolve(d)["facts"] if f.get("state") == "VALUE" and Decimal(f["value"]) == stored and (f.get("period") or {}).get("end") == end}
    except Exception:                                                     # a document with no usable tagged data offers no currency
        return None
    money = {m.split(":")[1] for m in hits if m and m.startswith("iso4217:")}
    return next(iter(money)) if len(money) == 1 else None


_DASH_STATEMENT = re.compile(r'(?:a\s+)?(?:dash|hyphen|["“]?[—–-]["”]?)\s+(?:indicates|represents|means|denotes)\s+(?:nil|zero|no\s+amount|none|\$0)', re.I)


def _zero_support(d, raw, cite, period) -> dict | None:
    """Zero from a dash only with the document's own statement of the convention, or an exact tagged fact of zero for the same concept and date."""
    m = _DASH_STATEMENT.search(d.get("text") or "")
    if m:
        return {"kind": "DOCUMENT_CONVENTION", "statement": m.group(0)}
    con, end = cite.get("concept"), (period or {}).get("end")
    if con and end:
        from v9.delta import ixbrl as IX
        for f in IX.resolve(d)["facts"]:
            if f.get("state") == "VALUE" and f.get("concept") == con and (f.get("period") or {}).get("end") == end and not f.get("dimensions") and Decimal(f["value"]) == 0:
                return {"kind": "TAGGED_FACT", "concept": con, "context": f.get("context_ref")}
    return None


def _digits_in(quote: str, value) -> bool:
    try:
        d = Decimal(str(value))
    except InvalidOperation:
        return False
    forms = {format(d.normalize(), "f"), f"{d:,}", format(d, "f").rstrip("0").rstrip("."), f"{d.normalize():,f}"}
    q = quote.replace("​", "")
    return any(f and re.search(r"(?<![\d,.])" + re.escape(f) + r"(?![\d])", q) for f in forms)


def _dims(desk, cite: dict, led: dict, period_end=None, cutoff=None) -> dict:
    r = SV.reference(desk, cite.get("url"), cite.get("quote"), cite.get("sha256"), fact_id=cite.get("fact_id")) if (cite.get("url") or cite.get("fact_id")) else {"status": "NO_SOURCE_RECORD", "pin": {"state": "NO_SOURCE_RECORD"}}
    pin = r.get("pin") or {}; st = r.get("status"); loc = (r.get("location") or {}).get("status")
    integrity = {"ARCHIVED": "HASH_VERIFIED", "UNPINNED": "SEVERAL_VERSIONS_NONE_SELECTED", "SOURCE_MISSING_FOR_PIN": "SOURCE_FILE_MISSING", "PIN_BYTES_MISMATCH": "BYTES_DIFFER", "SOURCE_PENDING": "SOURCE_NOT_ARCHIVED", "NO_SOURCE_RECORD": "NO_SOURCE_RECORD"}.get(st, st)
    raw = None
    if st == "ARCHIVED":
        snaps = [s_ for s_ in SV.snapshots(desk, r["url"]) if s_["sha256"] == r["sha256"]]
        raw = SV._read(desk, snaps[0])[0] if snaps else (SI.open_verified(desk.root, r["sha256"]) or {}).get("raw")
    f = led["facts"].get(cite.get("fact_id") or "")
    return {"citation": {k: cite.get(k) for k in ("fact_id", "url", "unit", "value", "date", "available_at")} | {"quote": (cite.get("quote") or "")[:300], "sha256": r.get("sha256") or pin.get("sha256")}, "transport_integrity": integrity, "document_identity": pin.get("state"), "identity_basis": pin.get("basis"), "passage_location": loc or "NOT_ATTEMPTED",
            "quantity_reconciliation": quantity_check(cite, raw, period_end or (f or {}).get("period")) if st == "ARCHIVED" else {"state": "NOT_CHECKED_NO_DOCUMENT"}, "source_review": (f or {}).get("support_review_status") or "NO_LEDGER_FACT", "publication": r.get("publication"), "chronology": _chrono(r, cite, cutoff), "owner_acceptance": _owner(led, cite.get("fact_id"))}


def _chrono(r, cite, cutoff) -> dict | None:
    """Availability of one citation at the question's cutoff, from recorded publication evidence or the citing record's stated time; never from a retrieval."""
    if not cutoff:
        return None
    pub = r.get("publication") or {}; obs = pub.get("published_at") if pub.get("published_at_status") == "OBSERVED" else None
    e_ = SC.eligibility(cutoff=str(cutoff), published=obs or cite.get("available_at"), period_end=cite.get("date"), retrieved=r.get("retrieved_at"))
    return {"state": e_["state"], "reason": e_.get("reason"), "publication_basis": "RECORDED_FILING_TIME" if obs else ("STATED_BY_CITING_RECORD" if cite.get("available_at") else None)}


def _owner(led, fid) -> str:
    return next((f'{rv.get("decision")}' for rv in led.get("reviews", {}).get(fid or "", []) if rv.get("reviewer_role") == "owner"), "NOT_GRANTED")


ACCEPTED_QUANTITY_STATES = ("COMPATIBLE", "COMPATIBLE_UNDER_SIGN_CONVENTION", "COMPATIBLE_UNDER_TAGGED_SIGN", "DASH_ZERO_BY_PINNED_CONVENTION", "TEXT_VALUE_PRESENT", "NOT_NUMERIC")


def quantity_gaps(q: dict) -> list:
    """Every open point of one quantity check: its own state when that is not an accepted reading, and each date or currency problem listed beside it.
    An accepted reading whose date was not checked keeps PERIOD_NOT_CHECKED, so the missing support cannot disappear downstream."""
    g = [] if q["state"] in ACCEPTED_QUANTITY_STATES else [q["state"]]
    if q["state"] in ACCEPTED_QUANTITY_STATES and q.get("unresolved") and not q.get("also"):
        g.append("QUANTITY_UNRESOLVED")
    return list(dict.fromkeys(g + list(q.get("also") or [])))


def completeness(desk, tid: str, version: int | None = None, *, analysis: dict | None = None, _contexts: bool = True) -> dict:
    st = TV.store_for(desk); rec = st.get(tid, version); spec = rec["spec"]; case = st.case(spec["case"]["digest"]); led = SI.ledger_records(SI.ledger_file_for(desk.root))
    rows = required_inputs(spec, case); ev = T.evaluate(spec, case, T.engine_assumptions(spec)); tr = CT.trace_engine(spec, case)
    try:
        ana = analysis if analysis is not None else P.analyse_thesis(spec, case, thesis_id=tid, version=rec["version"])
    except DeltaRefusal:
        ana = {"questions": []}
    out = []
    ctx = {}
    if _contexts:                                                       # R03-15: saved citation-context associations (isolated drafts only)
        from v9.delta import citectx as CX
        pins = [(c.get("fact_id"), c.get("sha256")) for r_ in rows for c in r_["citations"] if c.get("fact_id")]
        ctx = CX.for_question(desk, tid, rec["version"], cited={f_: s_ for f_, s_ in pins if [x for x, _ in pins].count(f_) == 1})
    for r_ in rows:
        dims = [_dims(desk, c, led, cutoff=case.get("information_cutoff") or case.get("as_of")) for c in r_["citations"]]
        for d in dims:
            if d["citation"].get("fact_id") in ctx:
                d["context_check"] = ctx[d["citation"]["fact_id"]]
        q_ids = [q["id"] for q in ana.get("questions", []) if r_["label"] in ((q.get("depends") or q.get("dependency") or {}).get("engine_inputs") or [])]
        kind = r_["kind"]; gaps = []
        if kind == "SOURCE":
            if not dims:
                gaps.append("NO_CITATION_RECORDED")
            for d in dims:
                if d["transport_integrity"] != "HASH_VERIFIED":
                    gaps.append(d["transport_integrity"])
                elif d["passage_location"] not in ("EXACT", "EXACT_SELECTED", "NORMALIZED_MATCH"):
                    gaps.append(d["passage_location"])
                else:
                    gaps += quantity_gaps(d["quantity_reconciliation"])
                for cx in d.get("context_check") or []:
                    gaps += cx.get("gaps") or []
        elif kind in ("UNSOURCED", "UNKNOWN"):
            gaps.append("NO_SOURCE_RECORD")
        out.append(r_ | {"citations": dims, "gaps": sorted(set(gaps)), "research_priority_refs": q_ids, "next_question": _next_question(r_, spec, sorted(set(gaps)), q_ids) if gaps else None})
    for u in tr.get("unknown_prerequisites") or []:
        out.append({"id": f'prerequisite:{u["condition"]}:{u["prerequisite"]}', "group": "prerequisite", "label": f'{u["condition"]}: {u["prerequisite"]}', "kind": "UNKNOWN", "value": None, "note": "release prerequisite not established by any reviewed source", "citations": [], "decisive": True, "gaps": ["UNKNOWN_PREREQUISITE"], "research_priority_refs": [], "next_question": {"text": {"en": f'What document establishes prerequisite {u["prerequisite"]} of condition {u["condition"]}?', "fr": f'Quel document établit le préalable {u["prerequisite"]} de la condition {u["condition"]} ?'}, "needs": {"entity": spec["entity"], "metric": u["condition"]}, "effect": "UNASSESSED"}})
    src = [r_ for r_ in out if r_["kind"] == "SOURCE"]
    def n(pred):
        return sum(1 for r_ in src if r_["citations"] and all(pred(d) for d in r_["citations"]))
    counts = {"required_inputs": len(out), "source_inputs": len(src), "with_archived_bytes": n(lambda d: d["transport_integrity"] == "HASH_VERIFIED"), "with_pinned_identity": n(lambda d: d["document_identity"] == "PINNED"), "with_located_passage": n(lambda d: d["passage_location"] in ("EXACT", "EXACT_SELECTED", "NORMALIZED_MATCH")), "with_compatible_quantity": n(lambda d: d["quantity_reconciliation"]["state"] in ("COMPATIBLE", "NOT_NUMERIC") and not d["quantity_reconciliation"].get("unresolved")),
              "scenario_or_customer_assumptions": sum(1 for r_ in out if r_["kind"] in ("ASSUMPTION", "DERIVED", "CUSTOMER_INPUT", "POLICY")), "unresolved": sum(1 for r_ in out if r_["gaps"]), "source_reviewed": n(lambda d: d["source_review"] not in ("PARSER_EXTRACTED", "MODEL_EXTRACTED", "NO_LEDGER_FACT")), "owner_accepted": n(lambda d: d["owner_acceptance"] != "NOT_GRANTED")}
    doc = {"schema": COMPLETENESS_SCHEMA, "thesis": {"id": tid, "version": rec["version"], "spec_digest": spec["spec_digest"], "case_digest": spec["case"]["digest"], "entity": spec["entity"], "cutoff": case.get("information_cutoff") or case.get("as_of")},
           "arithmetic_replay": {"state": "REPRODUCED" if not tr.get("mismatches") else "MISMATCH", "input_bundle": tr["input_bundle_digest"], "result_digest": ev["result_digest"], "meaning": "the stated calculation was re-run on the stated inputs; it says nothing about whether the inputs are right"},
           "chronology": CHR.case_cutoff_audit(case), "draft_attribution": _attribution(desk, tid, rec["version"]), "counts": counts, "denominator_note": "required_inputs counts each engine input once for this frozen version; other counts are about source_inputs only", "inputs": out, "no_score": True,
           "states_are_independent": ["transport_integrity", "document_identity", "passage_location", "quantity_reconciliation", "arithmetic_replay", "source_review", "owner_acceptance"]}
    sd = CHR.same_day_citations(case)                                  # R03-52 xr: only when present, so other documents keep their bytes
    if sd:
        doc["chronology_same_day"] = {"cutoff": CHR.cutoff_as_given(case), "citations": sd, "owner_rule": {"id": "G6.SAME-DAY-SOURCE", "decision": None}}
    doc["completeness_digest"] = w.digest({k: v for k, v in doc.items()})
    return doc


def _next_question(r_, spec, gaps, q_ids) -> dict:
    missing = any(g in ("SOURCE_FILE_MISSING", "SOURCE_NOT_ARCHIVED", "BYTES_DIFFER", "NO_SOURCE_RECORD", "NO_CITATION_RECORDED") for g in gaps)
    dated = not missing and all(g in ("PERIOD_NOT_CHECKED", "PERIOD_CONFLICT", "COMPATIBLE_PERIOD_NOT_STATED", "PERIOD_NOT_FOUND") for g in gaps)
    le = r_["label"] if isinstance(r_["label"], str) else (r_["label"] or {}).get("en"); lf = r_["label"] if isinstance(r_["label"], str) else (r_["label"] or {}).get("fr")
    en = f'Which primary document states {le} for {spec["entity"]}?' if missing else (f'Which date or period does the source give for {le}?' if dated else f'Which reading of {le} does the source support?')
    fr = f'Quel document primaire indique {lf} pour {spec["entity"]} ?' if missing else (f'Quelle date ou période la source donne-t-elle pour {lf} ?' if dated else f'Quelle lecture de {lf} la source permet-elle ?')
    return {"text": {"en": en, "fr": fr}, "gaps": list(gaps), "needs": {"entity": spec["entity"], "metric": r_["label"], "date": "the period the input describes"}, "effect": "UNASSESSED" if not q_ids else "SEE_RESEARCH_PRIORITY", "research_priority_refs": q_ids}


def _attribution(desk, tid, version):
    """A recorded replay decomposition is shown as a draft: it adds up, which does not make it a verified cause of anything."""
    import json, pathlib
    p = pathlib.Path(desk.root) / "theses" / "replays" / f"{tid}.json"
    if not p.is_file():
        return None
    d = json.loads(p.read_text()); a = d.get("attribution") or {}
    return {"status": "DRAFT_NOT_A_VERIFIED_CAUSAL_ATTRIBUTION", "comparison": d.get("comparison"), "steps": a.get("steps"), "limits": d.get("limits")}


def trace(desk, tid: str, version: int | None = None, comp: dict | None = None) -> dict:
    st = TV.store_for(desk); rec = st.get(tid, version); spec = rec["spec"]; case = st.case(spec["case"]["digest"]); c = comp or completeness(desk, tid, version)
    res = T.run_thesis(spec, case); base = res["base"]; tr = CT.trace_engine(spec, case); fu = tr.get("first_unmet") or {}
    nodes = {}; edges = []
    def node(i, kind, **kw):
        nodes.setdefault(i, {"id": i, "kind": kind} | kw); return i
    def edge(a, b, typ):
        assert typ in EDGE_TYPES
        edges.append({"from": a, "to": b, "type": typ})
    concl = node("conclusion", "CONCLUSION", status=base.get("status"), binding_period=base.get("binding_period"), binding_margin=base.get("binding_margin"), first_unmet=fu)
    cs = node(f'case:{spec["case"]["digest"][:16]}', "CASE_VERSION", digest=spec["case"]["digest"], cutoff=c["thesis"]["cutoff"], thesis_version=rec["version"])
    edge(concl, cs, "computes")
    for r_ in c["inputs"]:
        k = r_["kind"]; n = node(f'input:{r_["id"]}', "ASSUMPTION" if k in ("ASSUMPTION", "POLICY", "CUSTOMER_INPUT") else ("DERIVED_INPUT" if k == "DERIVED" else ("UNRESOLVED" if k in ("UNKNOWN", "UNSOURCED") else "SOURCE_INPUT")), label=r_["label"], value=r_["value"], gaps=r_["gaps"])
        edge(cs, n, "assumes" if k in ("ASSUMPTION", "POLICY", "CUSTOMER_INPUT") else ("derives" if k == "DERIVED" else "depends_on"))
        for d in r_["citations"]:
            ci = d["citation"]; o = node(f'obs:{ci.get("fact_id") or ci.get("url")}', "OBSERVATION", fact_id=ci.get("fact_id"), value=ci.get("value"), unit=ci.get("unit"), date=ci.get("date"), source_review=d["source_review"], quantity=d["quantity_reconciliation"]["state"], quantity_open=quantity_gaps(d["quantity_reconciliation"]))
            edge(n, o, "extracts")
            for cx in d.get("context_check") or []:
                cn = node(f'ctx:{cx["association"]["id"]}@{cx["association"]["rev"]}', "CONTEXT_CHECK", state=cx["state"], conflicts=cx.get("conflicts"), not_checked=cx.get("not_checked"), stale=cx.get("stale"))
                edge(o, cn, "context_checked_by")
            if ci.get("sha256"):
                doc = node(f'doc:{ci["sha256"]}', "DOCUMENT", sha256=ci["sha256"], url=ci.get("url"), identity=d["document_identity"], integrity=d["transport_integrity"], location=d["passage_location"], terminal=True)
                edge(o, doc, "quotes")
            else:
                node(f'gap:{ci.get("fact_id") or ci.get("url")}', "UNRESOLVED", reason=d["transport_integrity"]); edge(o, f'gap:{ci.get("fact_id") or ci.get("url")}', "depends_on")
    w_ = walk(concl, edges)
    decisive = [{"id": r_["id"], "group": r_["group"], "label": r_["label"], "kind": r_["kind"], "value": r_["value"], "first_citation": (r_["citations"] or [None])[0], "gaps": r_["gaps"]} for r_ in c["inputs"] if r_["decisive"]][:12]
    return {"schema": SCHEMA, "thesis": c["thesis"], "conclusion": nodes[concl], "decisive": decisive, "nodes": list(nodes.values()), "edges": edges, "edge_types": EDGE_TYPES, "traversal": w_, "reached_all_nodes": len(w_["reached"]) == len(nodes), "unresolved": [r_["id"] for r_ in c["inputs"] if r_["gaps"]], "limits": {"max_nodes": MAX_NODES, "max_depth": MAX_DEPTH}, "authority": "NONE — a trace adopts nothing"}


def _citing(desk, sha, url):
    """Latest version of each thesis that cites this content hash or URL, by JSON path. Earlier versions stay as they are."""
    st = TV.store_for(desk); led = SI.ledger_records(SI.ledger_file_for(desk.root)); hits = {}; all_ids = sorted(st.ids())
    for tid in all_ids:
        rec = st.get(tid); case = st.case(rec["spec"]["case"]["digest"]); paths = []
        for c in SI.case_citations(case):
            b = SV.fact_binding(desk, c["fact_id"]) if c.get("fact_id") else None
            if (sha and b and b.get("sha256") == sha) or (url and (c.get("url") == url or (b and b.get("url") == url))):
                paths.append({"path": c["path"], "fact_id": c.get("fact_id")})
        if paths:
            hits[tid] = {"thesis_id": tid, "version": rec["version"], "case_digest": rec["spec"]["case"]["digest"], "paths": paths}
    return hits, all_ids


def impact(desk, *, sha: str | None = None, url: str | None = None, change: str = "SOURCE_CHANGED") -> dict:
    """Deterministic impact set of one source. `change` is CITATION_CHANGED, AMOUNT_CHANGED, SOURCE_CHANGED or SOURCE_WITHDRAWN."""
    consequences = {"CITATION_CHANGED": "CITATION_ONLY_REVIEW", "AMOUNT_CHANGED": "RECOMPUTE_DRAFT_REQUIRED", "SOURCE_CHANGED": "REQUIRES_REVIEW", "SOURCE_WITHDRAWN": "EVIDENCE_WITHDRAWN_REQUIRES_REVIEW"}
    if change not in consequences:
        raise DeltaRefusal("IMPACT", f"unknown change kind {change!r}")
    if sha:
        known = (SI.load(desk.root) or {}).get("documents", {}).get(sha) is not None or any(SV.fact_binding(desk, f) and SV.fact_binding(desk, f).get("sha256") == sha for f in SI.ledger_records(SI.ledger_file_for(desk.root))["facts"])
    else:
        known = bool(SV.snapshots(desk, url))
    hits, all_ids = _citing(desk, sha, url)
    if not hits and not known:
        return {"schema": "yuclaw.evidence-impact/1", "state": "LOOKUP_FAILED", "sha256": sha, "url": url, "impact_known": False, "note": "the source could not be identified, so no impact can be stated; this is not a no-impact result"}
    aff = [v | {"consequence": consequences[change]} for _k, v in sorted(hits.items())]
    store = R.ResearchStore(desk.root); tids = {a["thesis_id"] for a in aff}; ver = {a["thesis_id"]: a["version"] for a in aff}
    down = []
    for kind, field in (("BOARD", "pins"), ("PRIORITY", "thesis")):
        for rec in store.current(kind):
            body = rec["body"]; touched = sorted(tids & set(_thesis_ids(body)))
            if touched:
                down.append({"record": rec["id"], "kind": kind, "revision": rec["revision"], "theses": touched, "state": "REQUIRES_REVIEW"})
    return {"schema": "yuclaw.evidence-impact/1", "state": "OK", "impact_known": True, "change": change, "sha256": sha, "url": url, "affected_theses": aff, "affected_records": down, "unaffected_theses": [t_ for t_ in all_ids if t_ not in tids], "authority": "NONE — nothing here adopts a source, applies an update or changes a case", "versions": ver}


def _thesis_ids(o) -> list:
    out = []
    if isinstance(o, dict):
        for k, v in o.items():
            if k in ("thesis_id", "tid", "id") and isinstance(v, str) and re.match(r"^[A-Z.]+-T\d", v):
                out.append(v)
            else:
                out += _thesis_ids(v)
    elif isinstance(o, list):
        for v in o:
            out += _thesis_ids(v)
    return out


def save_reconciliation(desk, a: dict, b: dict, *, links: dict | None = None, name: str = "") -> dict:
    """A reconciliation as a draft research record, with both observations and the result. Only in an isolated workspace; it adopts nothing and changes no fact, binding or decision."""
    from v9.delta import observation as OB
    R.require_isolated(desk.root, "saving a reconciliation record")
    for o in (a, b):
        if OB.verify(o)["state"] != "OK":
            raise DeltaRefusal("OBSERVATION_DIGEST_MISMATCH", "an observation does not match its own digest")
    return R.ResearchStore(desk.root).save("RECONCILIATION", {"a": a, "b": b, "result": OB.reconcile(a, b), "links": links or {}, "note": "draft comparison; adopts nothing"}, name=name)
