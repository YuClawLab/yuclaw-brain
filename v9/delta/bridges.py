"""Period bridges (V10 R03-13 W4). A bounded set of operations over reporting intervals, each decided from typed scope before any arithmetic: subtract a nested cumulative interval, add contiguous flows, or compare a balance at two dates.
Dates are inclusive at both ends. A balance change is its own kind of quantity and cannot fill an operating-cash input. Nothing here annualizes, interpolates, overwrites a source or moves an accepted cutoff."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from v9.delta import observation as O, research as R, rproject as P, workspace as w
from v9.delta.contracts import DeltaRefusal

ENGINE = "yuclaw.period-bridge/1"
OPS = ("SUBTRACT_NESTED", "ADD_CONTIGUOUS", "BALANCE_CHANGE")
UNSUPPORTED = ("ANNUALIZE", "INTERPOLATE", "AVERAGE")


def _d(s: str) -> date:
    y, m, d_ = (int(x) for x in s.split("-")); return date(y, m, d_)


def _refuse(code, **kw):
    return {"state": "REFUSED", "reason": code} | kw


def _scope(a: dict, b: dict, *, flows: bool, recon: dict | None):
    for k, o in (("a", a), ("b", b)):
        if o.get("state") != "VALUE":
            return _refuse("OPERAND_HAS_NO_VALUE", operand=k)
    miss = sorted(set(O.missing_scope(a)) | set(O.missing_scope(b)))
    if miss:
        return _refuse("SCOPE_NOT_ESTABLISHED", missing=miss)
    if flows and "BALANCE" in (a.get("measure"), b.get("measure")):
        return _refuse("BALANCE_NOT_FLOW")
    if (a.get("epistemic") == "FORECAST") != (b.get("epistemic") == "FORECAST"):
        return _refuse("REALIZED_AND_FORECAST_MIXED")
    for k in ("unit", "entity", "metric", "currency", "segment", "scenario"):
        if a.get(k) != b.get(k):
            return _refuse(f"{k.upper()}_DIFFERS", a=a.get(k), b=b.get(k))
    if a.get("basis") != b.get("basis"):
        ok = recon and recon.get("action") == "EXPLAIN_CONVENTION" and (recon.get("spec") or {}).get("kind") in ("RESTATEMENT", "DEFINITION")
        if not ok:
            return _refuse("BASIS_DIFFERS_NEEDS_SOURCE_BACKED_RECONCILIATION", a=a.get("basis"), b=b.get("basis"))
    return None


def _norm(a: dict, b: dict):
    sa, sb = Decimal(a["scale"]), Decimal(b["scale"]); s = min(sa, sb)
    return Decimal(a["value"]) * sa / s, Decimal(b["value"]) * sb / s, s


def _result(raw, v: Decimal, s: Decimal, a: dict, period: dict, measure: str, inputs: list) -> dict:
    return O.make(raw, value=format(v, "f"), scale=format(s, "f"), currency=a.get("currency"), unit=a.get("unit"), measure=measure, entity=a.get("entity"), metric=a.get("metric"), period=period, basis=a.get("basis"), segment=a.get("segment"), scenario=a.get("scenario"), origin="period_bridge", epistemic="DERIVED", source={"operands": inputs})


def compute(op: str, a: dict, b: dict, *, recon: dict | None = None) -> dict:
    base = {"engine": ENGINE, "op": op, "operands": [a.get("digest"), b.get("digest")]}
    if op in UNSUPPORTED:
        return base | _refuse("UNSUPPORTED_OPERATION", note="annualization, interpolation and averaging are not offered")
    if op not in OPS:
        return base | _refuse("UNKNOWN_OPERATION")
    ia, ib = O.interval(a.get("period")), O.interval(b.get("period")); flows = op != "BALANCE_CHANGE"
    if flows and ("BALANCE" in (a.get("measure"), b.get("measure"))):
        return base | _refuse("BALANCE_NOT_FLOW", note="choose Compare balances: subtracting two balances does not produce an operating flow")
    bad = _scope(a, b, flows=flows, recon=recon)
    if bad:
        return base | bad
    if op == "SUBTRACT_NESTED":
        lng, sht = (a, b) if ia["end"] >= ib["end"] else (b, a); il, si = O.interval(lng["period"]), O.interval(sht["period"])
        if il["kind"] != "DURATION" or si["kind"] != "DURATION" or not il["start"] or not si["start"]:
            return base | _refuse("INTERVAL_NOT_ESTABLISHED", a=ia, b=ib)
        if il["start"] != si["start"]:
            return base | _refuse("NOT_NESTED_FROM_SAME_START", longer_start=il["start"], shorter_start=si["start"])
        if si["end"] >= il["end"]:
            return base | _refuse("NOT_NESTED", longer_end=il["end"], shorter_end=si["end"])
        vl, vs, s = _norm(lng, sht); start = (_d(si["end"]) + timedelta(days=1)).isoformat(); per = {"type": "DURATION", "start": start, "end": il["end"]}
        val = vl - vs
        return base | {"state": "DERIVED", "equation": f'{format(vl, "f")} − {format(vs, "f")} = {format(val, "f")}', "interval_rule": "both end dates inclusive; the residual begins the day after the shorter interval ends", "result": _result(f'{lng["raw"]} − {sht["raw"]}', val, s, lng, per, "FLOW", [lng["digest"], sht["digest"]]), "long": lng["digest"], "short": sht["digest"]}
    if op == "ADD_CONTIGUOUS":
        first, second = (a, b) if ia["start"] and ib["start"] and ia["start"] <= ib["start"] else (b, a); i1, i2 = O.interval(first["period"]), O.interval(second["period"])
        if i1["kind"] != "DURATION" or i2["kind"] != "DURATION" or not i1["start"] or not i2["start"]:
            return base | _refuse("INTERVAL_NOT_ESTABLISHED", a=ia, b=ib)
        next_day = _d(i1["end"]) + timedelta(days=1); start2 = _d(i2["start"])
        if start2 < next_day:
            return base | _refuse("INTERVALS_OVERLAP", first_end=i1["end"], second_start=i2["start"])
        if start2 > next_day:
            return base | _refuse("INTERVALS_LEAVE_A_GAP", first_end=i1["end"], second_start=i2["start"])
        v1, v2, s = _norm(first, second); per = {"type": "DURATION", "start": i1["start"], "end": i2["end"]}; val = v1 + v2
        return base | {"state": "DERIVED", "equation": f'{format(v1, "f")} + {format(v2, "f")} = {format(val, "f")}', "interval_rule": "contiguous: the second begins the day after the first ends", "result": _result(f'{first["raw"]} + {second["raw"]}', val, s, first, per, "FLOW", [first["digest"], second["digest"]])}
    # BALANCE_CHANGE
    if a.get("measure") != "BALANCE" or b.get("measure") != "BALANCE" or ia["kind"] != "INSTANT" or ib["kind"] != "INSTANT":
        return base | _refuse("NOT_TWO_BALANCES", a=ia, b=ib)
    earlier, later = (a, b) if ia["end"] < ib["end"] else (b, a); ie, il = O.interval(earlier["period"]), O.interval(later["period"])
    if ie["end"] == il["end"]:
        return base | _refuse("SAME_DATE")
    v1, v2, s = _norm(earlier, later); val = v2 - v1; per = {"type": "CHANGE_BETWEEN", "start": ie["end"], "end": il["end"]}
    return base | {"state": "BALANCE_COMPARISON", "equation": f'{format(v2, "f")} − {format(v1, "f")} = {format(val, "f")}', "interval_rule": "difference between two balance dates; not a cash-flow statement figure", "result": _result(f'{later["raw"]} − {earlier["raw"]}', val, s, later, per, "BALANCE_CHANGE", [earlier["digest"], later["digest"]]), "cannot_fill": ["operating_cash"]}


def _avail(rows) -> dict:
    vals = [P.availability(r) for r in rows]
    if any(v is None for v in vals):
        return {"date": None, "state": "UNKNOWN", "note": "an input has no known availability date"}
    return {"date": max(vals), "state": "AT_LATEST_INPUT", "basis": sorted({r.get("availability_basis") for r in rows})}


def preview(desk, rec, oids: list, op: str, *, recon_id: str | None = None, entity=None) -> dict:
    from v9.delta import recon as RC, source_chrono as SC                  # R03-42 wc (R0342-WC-CHRONO-04): a date cutoff covers its whole UTC day
    if len(oids) != 2:
        raise DeltaRefusal("BRIDGE_INPUT", "a bridge takes exactly two observations")
    rows = RC.read_all(desk, rec, oids, entity=entity)
    missing = [r["oid"] for r in rows if r["state"] != "OK"]
    recon = None
    if recon_id:
        rr = R.ResearchStore(desk.root).get(recon_id)
        if {i["oid"] for i in rr["body"]["inputs"]} >= set(oids):
            recon = {"action": rr["body"]["action"], "spec": rr["body"]["operation"]["spec"], "id": rr["id"]}
    res = {"state": "UNRESOLVED", "reason": "INPUT_MISSING", "missing": missing} if missing else compute(op, rows[0]["observation"], rows[1]["observation"], recon=recon)
    ident = {"inputs": [(r["oid"], (r.get("observation") or {}).get("digest"), r["state"]) for r in rows], "op": op, "recon": recon_id}
    cut = (rec or {}).get("body", {}).get("cutoff"); av = _avail(rows) if not missing else {"date": None, "state": "UNKNOWN"}
    return {"rows": rows, "result": res, "op": op, "availability": av, "after_cutoff": bool(cut and av["date"] and SC.later_than(av["date"], cut)), "cutoff": cut, "recon": recon, "preview_id": w.digest(ident)}


def save(desk, rec, oids, op, preview_id, *, recon_id=None, note="", name="", entity=None) -> dict:
    p = preview(desk, rec, oids, op, recon_id=recon_id, entity=entity)
    if p["preview_id"] != preview_id:
        raise DeltaRefusal("PREVIEW_STALE", "an input changed after this preview; review the new preview before saving")
    if p["result"]["state"] not in ("DERIVED", "BALANCE_COMPARISON"):
        raise DeltaRefusal("BRIDGE_REFUSED", f'this bridge is refused: {p["result"].get("reason")}')
    body = {"schema": "yuclaw.period-bridge-draft/1", "engine": ENGINE, "project": rec["id"] if rec else None, "op": op, "inputs": [{"oid": r["oid"], "observation": r["observation"], "url": r.get("url"), "published_at": r.get("published_at"), "retrieved_at": r.get("retrieved_at"), "availability_basis": r.get("availability_basis")} for r in p["rows"]], "result": p["result"], "availability": p["availability"], "recon": recon_id, "note": R.clean_text(note, 4000), "adopts_nothing": True}
    return R.ResearchStore(desk.root).save("BRIDGE", body, name=name or f'{op} bridge')


def reopen(desk, r: dict) -> dict:
    """A saved bridge with its pinned inputs. A missing or changed input leaves it unresolved; the stored result is shown, not silently recomputed."""
    b = r["body"]; states = []
    for i in b["inputs"]:
        o = i["oid"]; ob = i["observation"]; g = P.observe(desk, o, {k: ob.get(k) for k in ("entity", "metric", "basis", "measure") if ob.get(k)})
        same = g["state"] == "OK" and {k: g["observation"].get(k) for k in ("raw", "value", "scale", "currency")} == {k: ob.get(k) for k in ("raw", "value", "scale", "currency")}
        states.append({"oid": o, "state": "OK" if same else ("INPUT_MISSING" if g["state"] != "OK" else "INPUT_CHANGED")})
    bad = [s for s in states if s["state"] != "OK"]
    again = compute(b["op"], b["inputs"][0]["observation"], b["inputs"][1]["observation"], recon={"action": "EXPLAIN_CONVENTION", "spec": {"kind": "RESTATEMENT"}} if b.get("recon") else None)
    return {"state": "UNRESOLVED_INPUT_MISSING" if any(s["state"] == "INPUT_MISSING" for s in states) else ("UNRESOLVED_INPUT_CHANGED" if bad else "RECOMPUTED_SAME" if again.get("result", {}).get("digest") == b["result"]["result"]["digest"] else "RESULT_DIFFERS"), "inputs": states, "result": b["result"], "availability": b["availability"]}
