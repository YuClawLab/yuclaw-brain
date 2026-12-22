"""Typed quantity observations and explicit reconciliation (V10 R03-12 W5). One contract above the source readers.

An observation keeps the raw text, the state (a value, a dash, not applicable, a range), and each scope separately: currency, unit kind, display
scale, sign, entity, metric, period, scenario and segment, plus the source snapshot and locator. Missing is not zero.

reconcile() asks first whether two observations are comparable, and only then compares numbers. Digits never identify a quantity.
derive_flow() subtracts a shorter cumulative flow from a longer one when they share a start date, entity, metric, currency and basis; it refuses
everything else, including balances. Nothing here writes, selects or overwrites: results are records for a person to read.

A tolerance is only ever derived from the precision the observation itself displays."""
from __future__ import annotations

import calendar
import hashlib
import json
from datetime import date, timedelta
from decimal import Decimal

SCHEMA = "yuclaw.observation/1"
STATES = ("VALUE", "RANGE", "DASH_NO_VALUE", "NOT_APPLICABLE", "EMPTY", "MISSING")
_SCOPE = ("unit", "currency", "entity", "metric", "period", "scenario", "segment", "basis")


def _digest(o) -> str:
    return hashlib.sha256(json.dumps(o, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()


def make(raw, *, state="VALUE", value=None, low=None, high=None, scale=1, currency=None, unit="money", measure="UNKNOWN", entity=None, metric=None, period=None, scenario=None, segment=None, basis=None, source=None, origin=None, epistemic="REPORTED", notes=None, footnote=None) -> dict:
    if state not in STATES:
        raise ValueError(f"unknown observation state {state!r}")
    if state != "VALUE" and value is not None:
        raise ValueError("only a VALUE observation may carry a value")
    if state == "VALUE" and value is None:
        raise ValueError("a VALUE observation needs a value")
    o = {"schema": SCHEMA, "raw": raw, "state": state, "value": str(value) if value is not None else None, "low": str(low) if low is not None else None, "high": str(high) if high is not None else None, "scale": str(scale), "currency": currency, "unit": unit, "measure": measure,
         "entity": entity, "metric": metric, "period": period, "scenario": scenario, "segment": segment, "basis": basis, "source": source, "origin": origin, "epistemic": epistemic, "notes": notes, "footnote": footnote}
    o["normalized"] = format(Decimal(str(value)) * Decimal(str(scale)), "f") if state == "VALUE" else None
    o["digest"] = _digest({k: v for k, v in o.items() if k != "digest"})
    return o


def verify(o: dict) -> dict:
    """Recompute an observation's own arithmetic and digest. A changed quantity with the old provenance is reported at this layer."""
    body = {k: v for k, v in o.items() if k != "digest"}
    if _digest(body) != o.get("digest"):
        return {"state": "OBSERVATION_DIGEST_MISMATCH"}
    if o.get("state") == "VALUE" and format(Decimal(o["value"]) * Decimal(o["scale"]), "f") != o.get("normalized"):
        return {"state": "OBSERVATION_DIGEST_MISMATCH", "reason": "normalized value does not follow from value and scale"}
    return {"state": "OK"}


def _measure(label: str, period: dict) -> str:
    low = (label or "").lower()
    if any(w in low for w in ("balance", "end of period", "beginning of period", "outstanding", "as at ")):
        return "BALANCE"
    if (period or {}).get("type") == "INSTANT":
        return "BALANCE"
    if (period or {}).get("type") == "DURATION":
        return "FLOW"
    return "UNKNOWN"


def from_cell(doc: dict, tbl: dict, row: dict, v: dict, *, entity=None, metric=None, basis=None) -> dict:
    """One table cell as an observation. A cell with no established unit keeps unit state UNIT_ABSTAINED and carries no scale claim."""
    p = v["parsed"]; u = v.get("unit") or {}; established = u.get("state") == "SCOPED"; per = v.get("period") or {}
    state = {"VALUE": "VALUE", "DASH_NO_VALUE": "DASH_NO_VALUE", "NOT_APPLICABLE": "NOT_APPLICABLE"}.get(p["state"], "EMPTY")
    src = {"doc_sha256": doc["doc_sha256"], "locator": {"kind": "TABLE_CELL", "parser": doc["parser"], "table": tbl["index"], "row": v["row"], "col": v["col"]}, "headers": v.get("headers"), "label": row.get("label")}
    return make(p.get("raw"), state=state, value=p.get("value") if state == "VALUE" else None, scale=u.get("scale", 1) if established else 1, currency=u.get("currency") if established else None, unit=(u.get("unit") or "money") if established else "UNIT_ABSTAINED",
                measure=_measure(row.get("label"), per), entity=entity, metric=metric, period=per, basis=basis, source=src, origin="visible_table", footnote=v.get("footnote") or (row.get("footnotes") or [None])[0], notes={"unit_scope": u.get("scope"), "unit_state": u.get("state"), "unit_statement": u.get("statement")})


def from_ixbrl(doc: dict, f: dict, *, metric=None, basis=None) -> dict | None:
    if f.get("state") != "VALUE":
        return None
    m = (f.get("unit") or {}).get("measure") or ""; cur = m.split(":")[1] if m.startswith("iso4217:") else None; kind = "money" if cur else ("shares" if m == "xbrli:shares" else "OTHER")
    p = f.get("period") or {}; per = {"type": p.get("type"), "start": p.get("start"), "end": p.get("end")}
    return make(f["raw"], value=f["value"], scale=1, currency=cur, unit=kind, measure="BALANCE" if p.get("type") == "INSTANT" else "FLOW", entity=(f.get("entity") or {}).get("id"), metric=metric or f.get("concept"), period=per, segment=f.get("dimensions") or None, basis=basis, source={"doc_sha256": doc["doc_sha256"], "locator": {"kind": "IXBRL_FACT", "parser": "ixbrl-subset/1", "seq": f["seq"], "context": f["context_ref"], "unit": f["unit_ref"]}, "concept": f.get("concept")}, origin="inline_xbrl", notes={"format": f.get("format"), "scale_attribute": f.get("scale"), "decimals": f.get("decimals")})


def _ulp(o: dict):
    raw = (o.get("raw") or "").replace(",", ""); digits = "".join(ch for ch in raw if ch.isdigit() or ch == ".")
    if "." in digits:
        return Decimal(1).scaleb(-len(digits.split(".")[1])) * Decimal(o["scale"])
    return Decimal(1) * Decimal(o["scale"])


def _last_day(y: int, m: int) -> int:
    return calendar.monthrange(y, m)[1]


def interval(p) -> dict:
    """One identity for a reporting period. kind DURATION (start and end, both inclusive), INSTANT (a balance date) or UNKNOWN. A header that gives months and a month-end date
    yields a start date marked INFERRED_FROM_MONTHS; a non-month-end date with months only leaves the start unknown (a 52/53-week year is not guessed)."""
    if not p:
        return {"kind": "UNKNOWN", "start": None, "end": None, "basis": "NO_PERIOD"}
    t, st, en, mo = p.get("type"), p.get("start"), p.get("end"), p.get("months")
    if t in ("INSTANT", "POINT") or (st is None and mo is None and t == "BALANCE"):
        return {"kind": "INSTANT", "start": None, "end": en, "basis": "STATED"} if en else {"kind": "UNKNOWN", "start": None, "end": None, "basis": "NO_DATE"}
    if st and en:
        return {"kind": "DURATION", "start": st, "end": en, "basis": "STATED"}
    if mo and en:
        y, m, d = (int(x) for x in en.split("-"))
        if d == _last_day(y, m):
            mm = m - int(mo) + 1; yy = y
            while mm <= 0:
                mm += 12; yy -= 1
            return {"kind": "DURATION", "start": f"{yy:04d}-{mm:02d}-01", "end": en, "basis": "INFERRED_FROM_MONTHS", "months": int(mo)}
        return {"kind": "DURATION", "start": None, "end": en, "basis": "START_NOT_STATED", "months": int(mo)}
    if en:
        return {"kind": "DATE_ONLY", "start": None, "end": en, "basis": "BARE_DATE"}
    return {"kind": "UNKNOWN", "start": None, "end": None, "basis": "NO_DATE"}


def _period_key(p):
    i = interval(p)
    return None if i["kind"] == "UNKNOWN" else (i["kind"], i["start"], i["end"], i.get("months") if not i["start"] else None)


REQUIRED_SCOPE = ("entity", "metric", "period", "measure", "unit")


def missing_scope(o: dict) -> list:
    """Which of the fields needed to say two numbers are the same quantity are unknown. Unknown is reported, never treated as equal to another unknown."""
    out = []
    for k in REQUIRED_SCOPE:
        v = o.get(k)
        if k == "period":
            if interval(v)["kind"] == "UNKNOWN":
                out.append("period")
        elif k == "measure":
            if v not in ("FLOW", "BALANCE"):
                out.append("measure")
        elif k == "unit":
            if v in (None, "UNIT_ABSTAINED"):
                out.append("unit")
        elif v in (None, ""):
            out.append(k)
    if o.get("unit") == "money" and not o.get("currency"):
        out.append("currency")
    return out


def _scope_diff(a: dict, b: dict) -> list:
    out = []
    for k in _SCOPE + ("measure",):
        va, vb = a.get(k), b.get(k)
        if k == "period":
            va, vb = _period_key(va), _period_key(vb)
        if va != vb:
            out.append({"field": k, "a": a.get(k), "b": b.get(k)})
    return out


def _numeric(a: dict, b: dict) -> str:
    """Equality of the signed normalized numbers, stated apart from whether comparing them means anything."""
    if a.get("state") != "VALUE" or b.get("state") != "VALUE":
        return "NOT_COMPARED"
    na, nb = Decimal(a["normalized"]), Decimal(b["normalized"])
    if na == nb:
        return "SCALE_EQUAL" if Decimal(a["scale"]) != Decimal(b["scale"]) else "EQUAL"
    return "OPPOSITE_SIGN" if na == -nb else "DIFFERENT"


def reconcile(a: dict, b: dict) -> dict:
    """Four separate answers: identity (same place in the same document?), numeric (same signed amount?), comparability (the same quantity?), suitability (may this result feed the engine?). `state` combines them for display:
    SAME_OBSERVATION, LOCATOR_CONFLICT, SAME_AMOUNT, SCALE_EQUIVALENT, ROUNDING_COMPATIBLE, CONFLICT, DIFFERENT_SCOPE or INSUFFICIENT_INFORMATION. Scope is decided before numbers, and digits never establish identity."""
    out = {"schema": "yuclaw.reconciliation/2", "a": a["digest"], "b": b["digest"], "a_display": f'{a.get("raw")} × {a.get("scale")}', "b_display": f'{b.get("raw")} × {b.get("scale")}'}
    sa, sb = (a.get("source") or {}), (b.get("source") or {})
    same_doc = bool(sa.get("doc_sha256")) and sa.get("doc_sha256") == sb.get("doc_sha256"); same_loc = same_doc and sa.get("locator") is not None and sa.get("locator") == sb.get("locator")
    out["origin"] = "SAME_DOCUMENT" if same_doc else ("SEPARATE_DOCUMENTS" if sa.get("doc_sha256") and sb.get("doc_sha256") else "ORIGIN_NOT_RECORDED")
    out["corroboration"] = "NOT_INDEPENDENT_SAME_DOCUMENT" if same_doc else "INDEPENDENCE_NOT_ESTABLISHED"
    out["identity"] = "SAME_LOCATOR" if same_loc else ("SAME_DOCUMENT" if same_doc else ("DIFFERENT_DOCUMENT" if out["origin"] == "SEPARATE_DOCUMENTS" else "UNKNOWN"))
    out["numeric"] = _numeric(a, b); out["suitability"] = "NOT_ESTABLISHED"
    if same_loc:
        same_all = a.get("state") == b.get("state") and a.get("normalized") == b.get("normalized") and not _scope_diff(a, b)
        if same_all:
            return out | {"state": "SAME_OBSERVATION", "comparability": "SAME_OBSERVATION"}
        return out | {"state": "LOCATOR_CONFLICT", "comparability": "CONFLICT", "reason": "one location cannot hold two different observations", "differences": _scope_diff(a, b) or [{"field": "value", "a": a.get("normalized"), "b": b.get("normalized")}]}
    if a["state"] != "VALUE" or b["state"] != "VALUE":
        return out | {"state": "INSUFFICIENT_INFORMATION", "comparability": "UNRESOLVED", "reason": f'{a["state"]} / {b["state"]}'}
    if "UNIT_ABSTAINED" in (a.get("unit"), b.get("unit")):
        return out | {"state": "INSUFFICIENT_INFORMATION", "comparability": "UNRESOLVED", "reason": "UNIT_NOT_ESTABLISHED"}
    if a.get("unit") == "money" and b.get("unit") == "money" and (a.get("currency") is None or b.get("currency") is None):
        return out | {"state": "INSUFFICIENT_INFORMATION", "comparability": "UNRESOLVED", "reason": "CURRENCY_NOT_STATED"}
    miss = sorted(set(missing_scope(a)) | set(missing_scope(b)))
    if miss:
        return out | {"state": "INSUFFICIENT_INFORMATION", "comparability": "UNRESOLVED", "reason": "MISSING_SCOPE", "missing": miss}
    diff = _scope_diff(a, b)
    if diff:
        return out | {"state": "DIFFERENT_SCOPE", "comparability": "NOT_COMPARABLE", "differences": diff}
    out = out | {"comparability": "COMPARABLE"}
    na, nb = Decimal(a["normalized"]), Decimal(b["normalized"])
    if na == nb:
        return out | {"state": "SCALE_EQUIVALENT" if Decimal(a["scale"]) != Decimal(b["scale"]) else "SAME_AMOUNT", "normalized": format(na, "f"), "suitability": "COMPARABLE_DRAFT_ONLY"}
    ua, ub = _ulp(a) / 2, _ulp(b) / 2
    if abs(na - nb) <= ua + ub:
        return out | {"state": "ROUNDING_COMPATIBLE", "interval_a": [format(na - ua, "f"), format(na + ua, "f")], "interval_b": [format(nb - ub, "f"), format(nb + ub, "f")], "tolerance_basis": "half of the last displayed digit of each observation", "note": "compatible with rounding; not equal"}
    return out | {"state": "CONFLICT", "a_normalized": format(na, "f"), "b_normalized": format(nb, "f")}


def transform_sign(o: dict, convention: dict) -> dict:
    """A sign flip only under a stated convention: {id, statement, source}. The result is a new observation that keeps the raw value and names the transformation; it does not replace the original."""
    if not (convention or {}).get("id") or not convention.get("statement") or not convention.get("source"):
        raise ValueError("a sign change needs a named convention, its statement and its source")
    if o.get("state") != "VALUE":
        raise ValueError("only a stated value can be transformed")
    return make(o["raw"], value=format(-Decimal(o["value"]), "f"), scale=o["scale"], currency=o.get("currency"), unit=o.get("unit"), measure=o.get("measure"), entity=o.get("entity"), metric=o.get("metric"), period=o.get("period"), scenario=o.get("scenario"), segment=o.get("segment"), basis=o.get("basis"), source=o.get("source"), origin="sign_convention", epistemic="TRANSFORMED", notes={"from": o["digest"], "transform": {"op": "NEGATE", "convention": convention}})


def transform_scale(o: dict, to_scale) -> dict:
    """Restate a value at another display scale when the division is exact. Currency, period and raw text stay; the input keeps its own identity."""
    if o.get("state") != "VALUE":
        raise ValueError("only a stated value can be transformed")
    to = Decimal(str(to_scale)); val = Decimal(o["value"]) * Decimal(o["scale"]) / to
    if to <= 0 or (val * to) != Decimal(o["value"]) * Decimal(o["scale"]):
        raise ValueError("scale change is not exact")
    return make(o["raw"], value=format(val.normalize(), "f"), scale=format(to, "f"), currency=o.get("currency"), unit=o.get("unit"), measure=o.get("measure"), entity=o.get("entity"), metric=o.get("metric"), period=o.get("period"), scenario=o.get("scenario"), segment=o.get("segment"), basis=o.get("basis"), source=o.get("source"), origin="scale_transform", epistemic="TRANSFORMED", notes={"from": o["digest"], "transform": {"op": "RESCALE", "from_scale": o["scale"], "to_scale": format(to, "f")}})


def admit(o: dict, *, currency=None, unit="money", measure=None, period_kind=None) -> dict:
    """May this observation feed the engine for a requirement? Scope first; a missing field is an unresolved state, never a default."""
    if o.get("state") != "VALUE":
        return {"state": "NOT_ADMITTED", "reason": f'NO_VALUE:{o.get("state")}'}
    miss = missing_scope(o)
    if miss:
        return {"state": "UNRESOLVED", "reason": "MISSING_SCOPE", "missing": miss}
    if o.get("epistemic") == "FORECAST" and measure != "FORECAST":
        return {"state": "NOT_ADMITTED", "reason": "FORECAST_NOT_REALIZED"}
    for k, want in (("currency", currency), ("unit", unit), ("measure", measure)):
        if want is not None and o.get(k) != want:
            return {"state": "NOT_ADMITTED", "reason": f"{k.upper()}_DIFFERS", "wanted": want, "found": o.get(k)}
    if period_kind and interval(o.get("period"))["kind"] != period_kind:
        return {"state": "NOT_ADMITTED", "reason": "PERIOD_KIND_DIFFERS", "wanted": period_kind}
    return {"state": "ADMITTED"}


def derive_flow(longer: dict, shorter: dict) -> dict:
    """longer − shorter, for cumulative flows from one start date. Returns a DERIVED record with both operands, or a refusal with a reason."""
    base = {"schema": "yuclaw.derived-quantity/1", "operands": {"longer": longer["digest"], "shorter": shorter["digest"]}}
    for k, o in (("longer", longer), ("shorter", shorter)):
        if o["state"] != "VALUE":
            return base | {"state": "REFUSED", "reason": "OPERAND_HAS_NO_VALUE", "operand": k}
        if o.get("measure") == "BALANCE" or (o.get("period") or {}).get("type") != "DURATION":
            return base | {"state": "REFUSED", "reason": "BALANCE_NOT_FLOW", "operand": k}
    miss = sorted(set(missing_scope(longer)) | set(missing_scope(shorter)))
    if miss:
        return base | {"state": "REFUSED", "reason": "SCOPE_NOT_ESTABLISHED", "missing": miss}
    for k in ("unit", "currency", "entity", "metric", "basis", "segment", "scenario"):
        if longer.get(k) != shorter.get(k):
            return base | {"state": "REFUSED", "reason": f"{k.upper()}_DIFFERS"}
    pa, pb = interval(longer["period"]), interval(shorter["period"])
    if pa.get("start") != pb.get("start") or not pa.get("start"):
        return base | {"state": "REFUSED", "reason": "START_DATE_DIFFERS_OR_MISSING"}
    if not pa.get("end") or not pb.get("end") or pb["end"] >= pa["end"]:
        return base | {"state": "REFUSED", "reason": "PERIODS_NOT_NESTED"}
    if Decimal(longer["scale"]) != Decimal(shorter["scale"]):
        return base | {"state": "REFUSED", "reason": "SCALE_DIFFERS_CONVERT_EXPLICITLY"}
    v = Decimal(longer["value"]) - Decimal(shorter["value"]); y, m, d = (int(x) for x in pb["end"].split("-")); start = (date(y, m, d) + timedelta(days=1)).isoformat()
    period = {"type": "DURATION", "start": start, "end": pa["end"]}
    obs = make(f'{longer.get("raw")} − {shorter.get("raw")}', value=format(v, "f"), scale=longer["scale"], currency=longer.get("currency"), unit=longer.get("unit"), measure="FLOW", entity=longer.get("entity"), metric=longer.get("metric"), period=period, basis=longer.get("basis"), origin="derived", epistemic="DERIVED", source={"operands": [longer["digest"], shorter["digest"]]})
    return base | {"state": "DERIVED", "formula": f'{longer["value"]} − {shorter["value"]}', "value": format(v, "f"), "period": period, "observation": obs, "limits": "a later restatement of an operand makes a new derivation; this one is unchanged. The result is not annualized."}
