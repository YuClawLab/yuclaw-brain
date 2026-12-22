"""Bounded boundary exploration over a saved payment calendar (V10 R03-13 W6). The researcher names one or two typed inputs, the exact values to try and a cap on evaluations. Every tested point is kept with its failure, slack and end balance, and can be reopened as a draft.
A finite grid says nothing about values it did not try: the interior stays unknown, a truncated search says so, and counts are not probabilities."""
from __future__ import annotations

import copy
import itertools
from decimal import Decimal as D

from v9.delta import paycal as PC, research as R, workspace as w
from v9.delta.contracts import DeltaRefusal

ENGINE = "yuclaw.frontier/1"
MAX_AXES, MAX_VALUES, MAX_EVALS = 2, 25, 400


def _axis_check(cal: dict, a: dict) -> dict:
    """Whether a parameter can be explored. Returns None, or the named reason it cannot."""
    it = next((i for i in cal["items"] if i["id"] == a.get("item")), None)
    if it is None:
        return {"reason": "NO_SUCH_ITEM", "item": a.get("item")}
    if a.get("field") not in ("amount", "date"):
        return {"reason": "FIELD_NOT_SUPPORTED", "item": a["item"]}
    if a.get("unit") and a["unit"] != cal["unit"]:
        return {"reason": "WRONG_UNIT", "item": a["item"], "axis_unit": a["unit"], "calendar_unit": cal["unit"]}
    if (it.get("currency") or cal["currency"]) != cal["currency"]:
        return {"reason": "WRONG_UNIT", "item": a["item"], "note": "converted amounts are not explored"}
    if it.get("unknown_prerequisite") or it.get("recurrence"):
        return {"reason": "CONDITIONAL_DEPENDENCY", "item": a["item"]}
    if not a.get("values"):
        return {"reason": "NO_RECORDED_INTERVAL", "item": a["item"]}
    return None


def request(cal: dict, axes: list, *, op: str = ">=", threshold: str = "0", max_evaluations: int = 100) -> dict:
    if op not in (">=", ">"):
        raise DeltaRefusal("FRONTIER_INPUT", "condition must be >= or >")
    if not axes or len(axes) > MAX_AXES:
        raise DeltaRefusal("FRONTIER_INPUT", f"choose one or two inputs (at most {MAX_AXES})")
    if int(max_evaluations) < 1 or int(max_evaluations) > MAX_EVALS:
        raise DeltaRefusal("FRONTIER_LIMIT", f"the evaluation cap must be between 1 and {MAX_EVALS}")
    probs = []; clean = []
    for a in axes:
        p = _axis_check(cal, a)
        if p:
            probs.append(p); continue
        vals = list(dict.fromkeys(str(v).strip() for v in a["values"] if str(v).strip()))
        if len(vals) > MAX_VALUES:
            raise DeltaRefusal("FRONTIER_LIMIT", f'{a["item"]}: at most {MAX_VALUES} values per input')
        for v in vals:
            if a["field"] == "amount":
                d = D(v) if _is_num(v) else None
                if d is None or not d.is_finite() or d < 0:
                    raise DeltaRefusal("FRONTIER_INPUT", f'{a["item"]}: {v!r} is not a non-negative amount')
            else:
                PC._date(v, a["item"])
        clean.append({"item": a["item"], "field": a["field"], "values": vals, "unit": cal["unit"] if a["field"] == "amount" else None})
    return {"engine": ENGINE, "axes": clean, "unsupported": probs, "op": op, "threshold": str(D(str(threshold))), "max_evaluations": int(max_evaluations)}


def _is_num(v) -> bool:
    try:
        D(v); return True
    except Exception:
        return False


def apply(cal: dict, axes: list, values: tuple) -> dict:
    c = copy.deepcopy(cal)
    for a, v in zip(axes, values):
        it = next(i for i in c["items"] if i["id"] == a["item"]); it[a["field"]] = v
    return c


def explore(cal: dict, req: dict) -> dict:
    axes = req["axes"]; combos = list(itertools.product(*[a["values"] for a in axes])) if axes else []; total = len(combos); run_ = combos[:req["max_evaluations"]]; pts = []
    for i, vals in enumerate(run_):
        ca = apply(cal, axes, vals); r = PC.run(ca, op=req["op"], threshold=req["threshold"]); wst = r["worst"]
        pts.append({"point": i, "inputs": dict(zip([f'{a["item"]}.{a["field"]}' for a in axes], vals)), "status": r["status"], "slack": wst["slack"], "first_failure": wst["first_failure"], "end_total": wst["end_total"], "aggregate_end": wst["aggregate_end"], "calendar_digest": r["calendar_digest"], "result_digest": r["result"]["result_digest"]})
    holds = sum(1 for p in pts if p["status"] == "HOLDS"); fails = sum(1 for p in pts if p["status"] == "FAILS"); other = len(pts) - holds - fails
    out = {"engine": ENGINE, "axes": axes, "unsupported": req["unsupported"], "condition": {"op": req["op"], "threshold": req["threshold"]}, "points": pts, "evaluated": len(pts), "total_grid": total, "unevaluated": total - len(pts), "limit": req["max_evaluations"], "stop": "SEARCH_LIMIT_REACHED" if total > len(pts) else ("COMPLETE_OVER_DECLARED_GRID" if axes else "NOTHING_TO_EVALUATE"), "holds": holds, "fails": fails, "order_dependent": other, "counts_not_probability": True,
           "interior": "UNTESTED" if axes else None, "statement": f"{holds} of {len(pts)} tested points hold; values between tested points are not tested and stay unknown", "boundaries": _boundaries(axes, pts)}
    out["result_digest"] = w.digest({k: out[k] for k in ("axes", "points", "condition", "evaluated", "total_grid")})
    return out


def _boundaries(axes, pts) -> dict:
    """Between adjacent tested points on one input, where the outcome changes. More than one change is reported as such, with no single safe interval."""
    if len(axes) != 1 or len(pts) < 2:
        return {"available": False, "reason": "boundary location is given for one input only" if len(axes) != 1 else "too few points"}
    key = f'{axes[0]["item"]}.{axes[0]["field"]}'; order = pts
    if axes[0]["field"] == "amount":
        order = sorted(pts, key=lambda p: D(p["inputs"][key]))
    else:
        order = sorted(pts, key=lambda p: p["inputs"][key])
    flips = []
    for a, b in zip(order, order[1:]):
        if a["status"] != b["status"]:
            flips.append({"between": [a["inputs"][key], b["inputs"][key]], "from": a["status"], "to": b["status"]})
    ties = [p["inputs"][key] for p in order if p["slack"] is not None and D(p["slack"]) == 0]
    return {"available": True, "input": key, "changes": flips, "ties_at_zero_slack": ties, "monotonic_within_tested_points": len(flips) <= 1, "single_interval_claim": False, "note": "the outcome changes between these tested values; the exact change point inside them is not tested"}


def cache_key(cal_digest: str, req: dict, policy_digest: str = "") -> str:
    return w.digest({"calendar": cal_digest, "request": {k: req[k] for k in ("axes", "op", "threshold", "max_evaluations")}, "engine": ENGINE, "policy": policy_digest})


def save(desk, cal_rec: dict, req: dict, *, project: str | None = None, name: str = "") -> dict:
    """Saved with its exact calendar, source and engine identity. The same request against the same identity returns the same record."""
    cal = cal_rec["body"]; dg = PC.digest({k: v for k, v in cal.items() if k not in ("project", "derived_from")}); key = cache_key(dg, req)
    store = R.ResearchStore(desk.root)
    for r in store.records("FRONTIER"):
        if r["body"].get("cache_key") == key:
            return r
    res = explore({k: v for k, v in cal.items() if k not in ("project", "derived_from")}, req)
    return store.save("FRONTIER", {"schema": "yuclaw.frontier-draft/1", "project": project, "calendar": {"id": cal_rec["id"], "rev": cal_rec["revision"]}, "calendar_digest": dg, "request": req, "cache_key": key, "result": res}, name=name or "Boundary exploration")


def is_current(desk, fr: dict) -> dict:
    """A saved exploration is valid only for its exact calendar identity, including source pins. A newer calendar revision makes it stale even if every displayed value is the same."""
    store = R.ResearchStore(desk.root); pin = fr["body"]["calendar"]; latest = store.history(pin["id"])[-1]
    dg = PC.digest({k: v for k, v in latest["body"].items() if k not in ("project", "derived_from")})
    return {"current": dg == fr["body"]["calendar_digest"], "latest_rev": latest["revision"], "pinned_rev": pin["rev"]}


def reopen_point(desk, fr: dict, point: int, *, name: str = "") -> dict:
    """Any tested point as an ordinary draft calendar with exactly those inputs and its provenance. Its own run must reproduce the stored result digest."""
    store = R.ResearchStore(desk.root); pin = fr["body"]["calendar"]; src = store.get(pin["id"], pin["rev"]); res = fr["body"]["result"]
    pt = next((p for p in res["points"] if p["point"] == int(point)), None)
    if pt is None:
        raise DeltaRefusal("FRONTIER_POINT", f"no tested point {point}")
    vals = tuple(pt["inputs"][f'{a["item"]}.{a["field"]}'] for a in res["axes"])
    cal = apply({k: v for k, v in src["body"].items() if k not in ("project", "derived_from")}, res["axes"], vals)
    again = PC.run(cal, op=res["condition"]["op"], threshold=res["condition"]["threshold"])
    if again["result"]["result_digest"] != pt["result_digest"]:
        raise DeltaRefusal("FRONTIER_REPLAY", "this point did not reproduce; nothing was saved")
    return PC.save(desk, cal, derived_from={"frontier": fr["id"], "point": int(point), "from_calendar": pin}, name=name or f'Point {point} of {fr["name"]}', project=fr["body"].get("project"))
