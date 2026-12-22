"""Bounded Inline XBRL reader (V10 R03-12 W3), over the facts tables.extract() collects. A declared subset, not a conformant processor.
Reference: Inline XBRL Part 1 1.1 (2013-11-18), consulted and archived in the R03-12 evidence.

Implemented for ix:nonFraction: scale (the value is multiplied by ten to that power), sign ("-" negates), xsi:nil, contextRef with
instant or duration periods and dimensions, unitRef with a measure or a divide. `decimals` and `precision` are precision metadata:
preserved, and used only to tell whether two reported duplicates agree after rounding; never used as a multiplier.
Supported formats: none (plain decimal), ixt:num-dot-decimal, ixt:numdotdecimal, ixt:fixed-zero, ixt:zerodash. Anything else is
UNSUPPORTED_TRANSFORM. A missing context or unit, a nested numeric tag, or two values for one concept/context/unit is explicit, never defaulted."""
from __future__ import annotations

import re
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation

from v9.delta import tables as TB

METHOD = "ixbrl-subset/1"
FORMATS_DOT = {"ixt:num-dot-decimal", "ixt:numdotdecimal"}
FORMATS_ZERO = {"ixt:fixed-zero", "ixt:zerodash"}
MAX_FACTS = 50_000


def _period(c: dict) -> dict:
    if c.get("instant"):
        return {"type": "INSTANT", "end": c["instant"]}
    if c.get("start") and c.get("end"):
        return {"type": "DURATION", "start": c["start"], "end": c["end"]}
    return {"type": "UNRESOLVED"}


def _unit(u: dict) -> dict:
    if u.get("num") or u.get("den"):
        return {"kind": "DIVIDE", "numerator": u["num"], "denominator": u["den"], "label": "/".join(u["num"] + u["den"])}
    m = u.get("measures") or []
    return {"kind": "MEASURE", "measure": m[0] if len(m) == 1 else None, "label": ",".join(m)}


def _rounds_equal(rs: list) -> bool:
    """Whether duplicates agree once all are rounded to the coarsest `decimals` among them. Used only to compare; a stated figure is never changed by this."""
    ds = []
    for x in rs:
        d = x.get("decimals")
        if d in (None, "INF"):
            continue
        try:
            ds.append(int(d))
        except ValueError:
            return False
    if not ds:
        return False
    exp = Decimal(1).scaleb(-min(ds))
    return len({Decimal(x["value"]).quantize(exp, rounding=ROUND_HALF_EVEN) for x in rs}) == 1


def resolve(doc: dict) -> dict:
    """Typed facts with explicit states. VALUE facts carry the exact decimal; other states carry the reason."""
    out = []; ctxs, units = doc.get("contexts") or {}, doc.get("units") or {}
    for f in (doc.get("facts") or [])[:MAX_FACTS]:
        if f["tag"] != "ix:nonfraction":
            continue
        a = f["attrs"]; rec = {"seq": f["seq"], "concept": a.get("name"), "context_ref": a.get("contextref"), "unit_ref": a.get("unitref"), "format": a.get("format"), "scale": a.get("scale"), "sign": a.get("sign"), "decimals": a.get("decimals"), "precision": a.get("precision"), "raw": f["text"], "id": a.get("id"), "table": f.get("table")}
        c = ctxs.get(a.get("contextref")); u = units.get(a.get("unitref")) if a.get("unitref") else None
        if f.get("has_numeric_child"):
            out.append(rec | {"state": "UNSUPPORTED_NESTED_TAG"}); continue
        if c is None:
            out.append(rec | {"state": "UNRESOLVED_CONTEXT"}); continue
        rec |= {"entity": c.get("entity"), "period": _period(c), "dimensions": c.get("dims") or []}
        if rec["period"]["type"] == "UNRESOLVED":
            out.append(rec | {"state": "UNRESOLVED_CONTEXT"}); continue
        if str(a.get("xsi:nil", "")).lower() == "true":
            out.append(rec | {"state": "NIL_FACT", "unit": _unit(u) if u else None}); continue
        if u is None:
            out.append(rec | {"state": "MISSING_UNIT"}); continue
        rec["unit"] = _unit(u)
        fm = a.get("format"); t = f["text"]
        if len(t) > TB.MAX_NUMERIC_CHARS:
            out.append(rec | {"state": "NUMERIC_TOO_LONG"}); continue
        if fm in FORMATS_ZERO:
            n = Decimal(0)
        elif fm is None or fm in FORMATS_DOT:
            s_ = t.replace(",", "") if fm in FORMATS_DOT else t
            if not re.fullmatch(r"\d+(\.\d+)?|\.\d+", s_.strip()):
                out.append(rec | {"state": "VALUE_NOT_PARSEABLE"}); continue
            try:
                n = Decimal(s_.strip())
            except InvalidOperation:
                out.append(rec | {"state": "VALUE_NOT_PARSEABLE"}); continue
        else:
            out.append(rec | {"state": "UNSUPPORTED_TRANSFORM"}); continue
        try:
            sc = int(a.get("scale") or 0)
        except ValueError:
            out.append(rec | {"state": "VALUE_NOT_PARSEABLE"}); continue
        if abs(sc) > 30:
            out.append(rec | {"state": "VALUE_NOT_PARSEABLE"}); continue
        v = n.scaleb(sc)
        if a.get("sign") == "-":
            v = -v
        out.append(rec | {"state": "VALUE", "value": format(v, "f")})
    # duplicates: same concept, context and unit
    groups: dict = {}
    for r in out:
        if r["state"] == "VALUE":
            groups.setdefault((r["concept"], r["context_ref"], r["unit_ref"]), []).append(r)
    conflicts = []
    for k, rs in groups.items():
        vals = {Decimal(x["value"]) for x in rs}
        if len(rs) > 1:
            st = "DUPLICATE_CONSISTENT" if len(vals) == 1 else ("DUPLICATE_ROUNDING_CONSISTENT" if _rounds_equal(rs) else "DUPLICATE_CONFLICT")
            for x in rs:
                x["duplicate"] = st
            if st == "DUPLICATE_CONFLICT":
                conflicts.append({"concept": k[0], "context": k[1], "unit": k[2], "values": sorted(str(x) for x in vals)})
    return {"method": METHOD, "facts": out, "conflicts": conflicts, "counts": {s_: sum(1 for r in out if r["state"] == s_) for s_ in sorted({r["state"] for r in out})}}


def compare(visible: dict, tagged: dict | None, *, table_unit_scale=None) -> dict:
    """Visible table cell against an Inline XBRL fact from the same filing. Selects neither: agreement is reconciliation between two
    representations of one document, not independent corroboration."""
    if not visible or visible.get("parsed", {}).get("state") != "VALUE":
        return {"state": "UNAVAILABLE", "reason": "NO_VISIBLE_NUMERIC_CELL", "independence": "SAME_FILING"}
    if not tagged or tagged.get("state") != "VALUE":
        return {"state": "UNAVAILABLE", "reason": "NO_TAGGED_FACT" if not tagged else tagged.get("state"), "independence": "SAME_FILING"}
    unit = visible.get("unit") or {}
    if unit.get("state") != "SCOPED":
        return {"state": "UNAVAILABLE", "reason": "VISIBLE_UNIT_NOT_ESTABLISHED", "tagged": tagged["value"], "independence": "SAME_FILING"}
    vis = Decimal(visible["parsed"]["value"]) * Decimal(unit.get("scale") or 1); tag = Decimal(tagged["value"])
    cur = (tagged.get("unit") or {}).get("measure") or ""; expect = {"USD": "iso4217:USD", "CAD": "iso4217:CAD"}.get(unit.get("currency"))
    if expect and cur and cur != expect:
        return {"state": "DISCREPANCY", "reason": "CURRENCY_DIFFERS", "visible": str(vis), "tagged": str(tag), "independence": "SAME_FILING"}
    return {"state": "AGREE" if vis == tag else "DISCREPANCY", "reason": None if vis == tag else "VALUE_DIFFERS", "visible": str(vis), "tagged": str(tag), "independence": "SAME_FILING", "note": "two representations of one filing; not an independent source and not proof the figure is right"}
