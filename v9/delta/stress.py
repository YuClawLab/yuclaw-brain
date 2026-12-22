"""Timing-aware stress and recovery (V10 R03-6 N1). Extends the thesis engine; it is not a second engine.

grid()      a bounded two-axis finite enumeration over NAMED axes of a saved thesis domain (other axes held at a declared
            listed value). Every evaluated cell keeps the chronological checkpoint timeline: the first failing payment or
            period, the minimum resources at tested payment checkpoints AND the terminal (through) period end — the
            terminal balance never stands in for an earlier payment. Capped by evaluations and wall time; a partial run
            reports evaluated / total and leaves the rest NOT_EVALUATED (never passing). Inclusion-minimal failing cells
            are computed under the componentwise order of the listed axis values (listed order = increasing stress, as
            the request declares); no interpolation, no contour, no probability.
witness()   the exact inputs of one cell; replay() recomputes it from the spec and case alone.
recovery()  a small comparison over user-declared, bounded levers (additional operating cash, eligible release, assumed
            deferral of discretionary spending). Contractual obligations cannot be deferred; new financing is a separate
            policy-enabled scenario and never an automatic cure; an UNKNOWN release prerequisite stays UNKNOWN (a scenario
            may visibly assume it). Each row states changed inputs, earliest deficit, minimum and terminal margin and why
            it is infeasible. Pareto dimensions are stated explicitly; dollars and days are never combined into a score.
ledger()    an event-dated cash ledger for cases whose payments and receipts carry dates (receipts / payments on the
            same day are ordered by an explicit, recorded convention). Interval dates give BOUNDS only by the stated
            monotonicity argument (earlier receipts and later payments never lower resources at any checkpoint).
All results are conditional scenarios over stated inputs, not recommended corporate actions."""
from __future__ import annotations

import copy
import datetime
import time
from decimal import Decimal as D

from v9.delta import thesis as T, workspace as w
from v9.delta.contracts import DeltaRefusal

STRESS_SCHEMA = "yuclaw.thesis.stress/1"
LEDGER_SCHEMA = "yuclaw.dated-ledger/1"
LEDGER_SCHEMA_EXACT = "yuclaw.dated-ledger/2"        # R03-34 W02: the exact successor: every amount, balance, shortfall, margin, lever rewrite, reconciliation and
                                                    # witness digest is exact (workspace.exact_calc, yuclaw.calc-precision/exact-1); same stated same-day order and rules
LEDGER_SCHEMAS = (LEDGER_SCHEMA, LEDGER_SCHEMA_EXACT)


def ledger_exact(lg: dict) -> bool:
    return isinstance(lg, dict) and lg.get("schema") == LEDGER_SCHEMA_EXACT


def _by_ledger(fn):
    """Run fn(lg, ...) under its ledger's contract: dated-ledger/2 exact (an inexact operation refuses with CALC_PRECISION, nothing is rounded);
    dated-ledger/1 keeps its recorded 6-decimal serialization."""
    import contextlib, functools

    @functools.wraps(fn)
    def inner(lg, *a, **k):
        if not ledger_exact(lg) or w.exact_active():
            return fn(lg, *a, **k)
        try:
            with w.exact_calc():
                return fn(lg, *a, **k)
        except ArithmeticError:
            raise DeltaRefusal("CALC_PRECISION", "a ledger amount has no exact decimal form under dated-ledger/2; nothing was rounded") from None
    _ = contextlib
    return inner
MAX_CELLS = 64
MAX_SECONDS = 20.0
MAX_LEVERS = 8
LEVER_KINDS = ("ADDITIONAL_OPERATING_CASH", "ELIGIBLE_RELEASE", "DEFER_DISCRETIONARY", "ADVANCE_RECEIPT", "NEW_FINANCING")
LEVER_PATHS = {"ADDITIONAL_OPERATING_CASH": ("operating_cash",),
               "ELIGIBLE_RELEASE": ("project_release", "transfers", "eligible_project_capex", "release_assumptions", "debt_service_release"),
               "DEFER_DISCRETIONARY": ("distributions", "capex")}
CONTRACTUAL_PREFIXES = ("additional_principal", "issues", "obligations", "checkpoints", "interest_override", "interest_case", "option_exercised")
ORDERS = ("RECEIPTS_BEFORE_PAYMENTS", "PAYMENTS_BEFORE_RECEIPTS")
LIMITS = ("Counts are tested cases, not probabilities; nothing is claimed between or beyond the listed values.",
          "Minimal failing cells are minimal among the evaluated points only, under the declared componentwise order.",
          "Allocation of annual flows to a date inside a period is an assumption; alternative allocations are tested alternatives, not bounds.",
          "A later inflow never cures an earlier missed payment; the terminal balance is shown beside, never instead of, payment checkpoints.",
          "Recovery rows are conditional scenarios over declared levers, not recommended corporate actions.")


# ---------------------------------------------------------------- chronological checkpoint timeline (thesis engine)

def timeline(spec: dict, case: dict, ev: dict) -> list[dict]:
    """Period ends and dated payment checkpoints in time order. A checkpoint inside period p comes after p's start and
    before p's end; release-timing checks are dated payment checkpoints too."""
    cp_period = {c["id"]: c["period"] for c in spec.get("checkpoints", [])}
    cp_info = {c["id"]: c for c in ev.get("checkpoints", [])}
    for r in ev.get("release_timing", []):
        cp_period[r["id"]] = r["period"]; cp_info[r["id"]] = {"label": f'{r["payment"]} {r["date"]}', "date": r["date"], "basis": r.get("allocation")}
    rows = ev["periods"]; ends = [r for r in rows if not r.get("checkpoint")]; cps = [r for r in rows if r.get("checkpoint")]
    out = []
    for e_ in ends:
        here = [c for c in cps if cp_period.get(c["period"]) == e_["period"]]
        for c in sorted(here, key=lambda c: str((cp_info.get(c["period"]) or {}).get("date") or c["period"])):
            ci = cp_info.get(c["period"]) or {}
            out.append({"kind": "PAYMENT_CHECKPOINT", "id": c["period"], "period": e_["period"], "date": ci.get("date"), "label": ci.get("label"),
                        "value": c["value"], "margin": c["margin"], "holds": c["holds"], "basis": ci.get("basis"),
                        "tested_alternatives": [{"profile": p["profile"], "undated_before": p["undated_before"], "margin": p["margin"], "holds": p["holds"]} for p in ci.get("profiles", [])]})
        out.append({"kind": "PERIOD_END", "id": e_["period"], "period": e_["period"], "date": T._period_end(case, e_["period"]), "value": e_["value"], "margin": e_["margin"], "holds": e_["holds"]})
    return out


def summary(spec: dict, case: dict, ev: dict, assumptions: dict | None = None) -> dict:
    tl = timeline(spec, case, ev)
    first = next((t for t in tl if t["holds"] is False), None)
    pays = [t for t in tl if t["kind"] == "PAYMENT_CHECKPOINT" and t["margin"] is not None]
    known = [t for t in tl if t["margin"] is not None]
    term = next((t for t in reversed(tl) if t["kind"] == "PERIOD_END" and t["id"] == spec["through"]), None)
    pick = lambda xs: min(xs, key=lambda t: (w.num(t["margin"]), tl.index(t))) if xs else None      # R03-33: exact (a spec/3 margin may be 'p/q')
    slim = lambda t: None if t is None else {k: t.get(k) for k in ("kind", "id", "period", "date", "label", "value", "margin", "holds")}
    dated = []
    if first is not None and assumptions is not None:
        dated = T._dated_payments(case, assumptions, first["period"], exact=T.spec_full(spec))     # R03-33: exact amounts for spec/3
    return {"status": ev["status"], "first_failure": slim(first), "min_payment_checkpoint": slim(pick(pays)), "min_any": slim(pick(known)), "terminal": slim(term),
            "payment_checkpoints_tested": len(pays), "dated_payments_in_failing_period": dated, "missing": ev.get("missing", []), "result_digest": ev["result_digest"], "timeline": tl}


# ---------------------------------------------------------------- C3 extension: bounded two-axis grid

def _axes(spec):
    return {ax["name"]: ax for ax in (spec.get("domain") or {}).get("axes", [])}


def request(spec: dict, case: dict, *, x: str, y: str, fixed: dict | None = None, max_evaluations: int = MAX_CELLS, max_seconds: float = MAX_SECONDS, levers: list | None = None, thesis_id: str | None = None) -> dict:
    """The typed, saveable stress request. Axis names must be axes of the saved domain; fixed values must be listed values."""
    T.validate(spec, case)
    ax = _axes(spec)
    if x not in ax or y not in ax or x == y:
        raise DeltaRefusal("STRESS_AXES", f"choose two different named axes of the saved domain ({', '.join(ax)})")
    fx = {k: str(v) for k, v in (fixed or {}).items()}
    for k, v in fx.items():
        if k not in ax or k in (x, y):
            raise DeltaRefusal("STRESS_AXES", f"fixed axis {k!r} is not another axis of the domain")
        if v not in [str(z) for z in ax[k]["values"]]:
            raise DeltaRefusal("STRESS_AXES", f"fixed value {v} for {k} is not one of its listed values (no untested point is introduced)")
    for k in ax:
        if k not in (x, y):
            fx.setdefault(k, str(ax[k]["values"][0]))
    n = int(max_evaluations)
    if not 1 <= n <= MAX_CELLS:
        raise DeltaRefusal("STRESS_LIMIT", f"max_evaluations must be 1..{MAX_CELLS}")
    if not 0 < float(max_seconds) <= 120:
        raise DeltaRefusal("STRESS_LIMIT", "max_seconds must be in (0, 120]")
    lv = [validate_lever(l_) for l_ in (levers or [])]
    if len(lv) > MAX_LEVERS:
        raise DeltaRefusal("STRESS_LIMIT", f"at most {MAX_LEVERS} recovery levers")
    return {"schema": STRESS_SCHEMA + "#request", "thesis_id": thesis_id, "spec_version": spec.get("version"), "spec_digest": spec.get("spec_digest"), "case": spec["case"],
            "entity": spec["entity"], "unit": spec["unit"], "condition": {"template": spec["template"], "operator": spec["operator"], "threshold": spec["threshold"], "from": spec["from"], "through": spec["through"]},
            "financing_policy": spec["financing_policy"], "information_cutoff": case.get("information_cutoff") or case.get("as_of"),
            "x": x, "y": y, "x_values": [str(v) for v in ax[x]["values"]], "y_values": [str(v) for v in ax[y]["values"]], "fixed": dict(sorted(fx.items())),
            "order": "componentwise over listed value positions; listed order = increasing stress (declared)", "max_evaluations": n, "max_seconds": str(max_seconds), "levers": lv}


def grid(spec: dict, case: dict, req: dict, *, clock=time.monotonic) -> dict:
    T.validate(spec, case)
    if req.get("spec_digest") != spec.get("spec_digest") or req.get("case") != spec.get("case"):
        raise DeltaRefusal("STRESS_STALE", "the stress request is bound to another thesis or case version (create a new request)")
    xs, ys = req["x_values"], req["y_values"]; cap = int(req["max_evaluations"]); budget = float(req["max_seconds"])
    cells = []; done = 0; stop = None; t0 = clock()
    for j, yv in enumerate(ys):
        for i, xv in enumerate(xs):
            point = dict(req["fixed"], **{req["x"]: xv, req["y"]: yv}); cell = {"cell": f"{i}.{j}", "i": i, "j": j, "point": point}
            if stop is None and done >= cap:
                stop = "MAX_EVALUATIONS"
            if stop is None and clock() - t0 > budget:
                stop = "MAX_SECONDS"
            if stop:
                cells.append(dict(cell, status="NOT_EVALUATED")); continue
            rule = T._excluded(spec, point)
            if rule:
                cells.append(dict(cell, status="EXCLUDED", rule=rule)); continue
            try:
                a = T.point_assumptions(spec, point); ev = T.evaluate(spec, case, a)
            except DeltaRefusal as exc:
                done += 1; cells.append(dict(cell, status="REFUSED", reason=str(exc))); continue
            done += 1; sm = summary(spec, case, ev, a)
            cells.append(dict(cell, status=ev["status"], first_failure=sm["first_failure"], min_payment_checkpoint=sm["min_payment_checkpoint"], min_any=sm["min_any"],
                              terminal=sm["terminal"], missing=sm["missing"], result_digest=sm["result_digest"]))
    fails = [c for c in cells if c["status"] == T.FAILS]
    unsettled = ("NOT_EVALUATED", "REFUSED", T.UNRESOLVED)
    minimal = []
    for c in fails:
        if any(o is not c and o["i"] <= c["i"] and o["j"] <= c["j"] for o in fails):
            continue
        below = [o for o in cells if o is not c and o["i"] <= c["i"] and o["j"] <= c["j"]]
        minimal.append({"cell": c["cell"], "point": c["point"], "margin": (c["min_any"] or {}).get("margin"), "certain": not any(o["status"] in unsettled for o in below)})
    cnt = {k: sum(1 for c in cells if c["status"] == k) for k in (T.HOLDS, T.FAILS, T.UNRESOLVED, "NOT_EVALUATED", "EXCLUDED", "REFUSED")}
    complete = cnt["NOT_EVALUATED"] == 0
    status = T.RUN_CX if fails else (T.RUN_HOLDS if complete and cnt[T.HOLDS] == done and done else T.RUN_UNRES)
    out = {"schema": STRESS_SCHEMA, "request": req, "request_digest": w.digest(req), "status": status, "complete": complete, "stopped": stop,
           "total": len(xs) * len(ys), "evaluated": done, "counts": cnt, "cells": cells, "minimal_failures": minimal,
           "count_statement": {"holds": cnt[T.HOLDS], "of": done, "kind": "TESTED_CASES"}, "probability_claim": False, "interpolation": False, "limits": list(LIMITS)}
    out["grid_digest"] = w.digest({"request": out["request_digest"], "cells": [(c["cell"], c["status"], c.get("result_digest")) for c in cells]})
    return out


def witness(spec: dict, case: dict, g: dict, cell_id: str) -> dict:
    c = next((c for c in g["cells"] if c["cell"] == cell_id), None)
    if c is None or c["status"] in ("NOT_EVALUATED", "EXCLUDED", "REFUSED"):
        raise DeltaRefusal("STRESS_CELL", f"cell {cell_id} has no evaluated result")
    a = T.point_assumptions(spec, c["point"]); ev = T.evaluate(spec, case, a); sm = summary(spec, case, ev, a)
    return {"schema": STRESS_SCHEMA + "#witness", "request_digest": g["request_digest"], "grid_digest": g["grid_digest"], "cell": cell_id, "point": c["point"],
            "assumptions": a, "spec_digest": spec.get("spec_digest"), "case": spec["case"], "summary": sm, "summary_digest": w.digest(sm)}


def replay(spec: dict, case: dict, wit: dict) -> dict:
    """Independent forward replay of a witness from the spec, the case and the witness's own inputs."""
    T.validate(spec, case)
    if wit.get("spec_digest") != spec.get("spec_digest") or wit.get("case") != spec.get("case"):
        return {"status": "NOT_REPRODUCED", "reason": "witness is bound to another spec or case version"}
    ev = T.evaluate(spec, case, wit["assumptions"]); sm = summary(spec, case, ev, wit["assumptions"])
    same = w.digest(sm) == wit["summary_digest"] and T.point_assumptions(spec, wit["point"]) == wit["assumptions"]
    return {"status": "REPRODUCED" if same else "NOT_REPRODUCED", "summary_digest": w.digest(sm), "first_failure": sm["first_failure"], "terminal": sm["terminal"]}


def _path_value(a: dict, path: str):
    cur = a
    for part in path.split("."):
        cur = cur.get(part) if isinstance(cur, dict) else None
    return cur


def before_after(spec: dict, case: dict, point: dict) -> dict:
    """R03-45 ze (order §18): one tested combination against the thesis base, read from the engine (derived; nothing saved).
    changes: every input of the point that differs from the base, with the base value, the tested value and the amount of change at its path;
    before / after: status, first failure, lowest margin (any checkpoint) of the base and of the point; margin_change: after − before."""
    T.validate(spec, case)
    a0 = T.engine_assumptions(spec); a1 = T.point_assumptions(spec, point)
    s0 = summary(spec, case, T.evaluate(spec, case, a0), a0); s1 = summary(spec, case, T.evaluate(spec, case, a1), a1)
    ch = []
    for ax in spec["domain"]["axes"]:
        if ax["name"] not in point:
            continue
        for path in ax["paths"]:
            b_, v_ = _path_value(a0, path), _path_value(a1, path)
            if w.q(v_ if v_ is not None else "0") != w.q(b_ if b_ is not None else "0"):
                ch.append({"axis": ax["name"], "label": ax.get("label"), "path": path, "base": None if b_ is None else str(b_), "value": None if v_ is None else str(v_),
                           "change": w.xs(w.q(v_ or "0") - w.q(b_ or "0"))})
    pick = lambda sm: {"status": sm["status"], "first_failure": sm["first_failure"], "lowest_margin": (sm["min_any"] or {}).get("margin"), "lowest_at": (sm["min_any"] or {}).get("id")}  # noqa: E731
    b, a = pick(s0), pick(s1)
    return {"before": b, "after": a, "changes": ch, "margin_change": w.xs(w.q(a["lowest_margin"]) - w.q(b["lowest_margin"])) if a["lowest_margin"] is not None and b["lowest_margin"] is not None else None,
            "constraint": {"formula": {"en": T.formula(spec, "en"), "fr": T.formula(spec, "fr")}, "operator": spec["operator"], "threshold": spec["threshold"], "from": spec["from"], "through": spec["through"]}}


def verify_displayed(spec: dict, case: dict, g: dict, cell_ids=None) -> dict:
    """R03-45 ze (order §18): every displayed failure witness (the minimal failing cells, plus any cell named) is re-run by applying its own
    assumptions to the engine (thesis.evaluate); the status, first failure and lowest margin shown must be what the engine gives.
    Returns {checked, reproduced, rows: [{cell, status REPRODUCED | NOT_REPRODUCED, shown, engine}]}."""
    ids = list(dict.fromkeys([m_["cell"] for m_ in g.get("minimal_failures") or []] + list(cell_ids or [])))
    byc = {c["cell"]: c for c in g["cells"]}; rows = []
    for cid in ids:
        c = byc.get(cid)
        if c is None or c["status"] not in (T.HOLDS, T.FAILS):
            continue
        a = T.point_assumptions(spec, c["point"]); sm = summary(spec, case, T.evaluate(spec, case, a), a)
        shown = {"status": c["status"], "first_failure": (c.get("first_failure") or {}).get("margin"), "lowest_margin": (c.get("min_any") or {}).get("margin")}
        eng = {"status": sm["status"], "first_failure": (sm["first_failure"] or {}).get("margin"), "lowest_margin": (sm["min_any"] or {}).get("margin")}
        rows.append({"cell": cid, "status": "REPRODUCED" if shown == eng else "NOT_REPRODUCED", "shown": shown, "engine": eng})
    return {"checked": len(rows), "reproduced": sum(1 for r_ in rows if r_["status"] == "REPRODUCED"), "rows": rows}


# ---------------------------------------------------------------- recovery comparison over declared levers

def validate_lever(lv: dict) -> dict:
    k = lv.get("kind")
    if k not in LEVER_KINDS:
        raise DeltaRefusal("STRESS_LEVER", f"lever kind {k!r} is not supported ({', '.join(LEVER_KINDS)})")
    if not lv.get("id") or not lv.get("label"):
        raise DeltaRefusal("STRESS_LEVER", "a lever needs an id and a label")
    b = lv.get("binding") or {}
    if b.get("origin") not in T.ORIGINS or not (b.get("note") or b.get("ref")):
        raise DeltaRefusal("STRESS_LEVER", f"{lv['id']}: state the lever's origin ({', '.join(T.ORIGINS)}) and its note or source")
    if lv.get("approved") or b.get("approved"):
        raise DeltaRefusal("STRESS_LEVER", f"{lv['id']}: approvals are owner actions recorded elsewhere, never in a lever")
    if k == "DEFER_DISCRETIONARY" and not lv.get("discretionary_basis"):
        raise DeltaRefusal("STRESS_LEVER", f"{lv['id']}: say why the spending is discretionary (contractual obligations cannot be deferred)")
    for ch in lv.get("changes", []):
        for p in ch.get("paths", []):
            if p.startswith(CONTRACTUAL_PREFIXES):
                raise DeltaRefusal("CONTRACTUAL_NOT_DEFERRABLE" if k == "DEFER_DISCRETIONARY" else "STRESS_LEVER", f"{lv['id']}: {p} is a contractual / sourced obligation input and cannot be changed by a recovery lever")
            if k in LEVER_PATHS and not p.startswith(LEVER_PATHS[k]):
                raise DeltaRefusal("STRESS_LEVER", f"{lv['id']}: a {k} lever may change only {', '.join(LEVER_PATHS[k])} (not {p})")
    if k == "ADDITIONAL_OPERATING_CASH" and any(ch.get("op") != "add" or T._num(ch.get("value"), "lever") <= 0 for ch in lv.get("changes", [])):
        raise DeltaRefusal("STRESS_LEVER", f"{lv['id']}: additional operating cash is a positive 'add'")
    if k == "DEFER_DISCRETIONARY" and any(ch.get("op") != "add" or T._num(ch.get("value"), "lever") >= 0 for ch in lv.get("changes", [])):
        raise DeltaRefusal("STRESS_LEVER", f"{lv['id']}: a deferral is a negative 'add' to the spending line in the window")
    if k in ("ADDITIONAL_OPERATING_CASH", "ELIGIBLE_RELEASE", "DEFER_DISCRETIONARY") and not lv.get("changes"):
        raise DeltaRefusal("STRESS_LEVER", f"{lv['id']}: no changed input")
    return copy.deepcopy(lv)


def _diff(a: dict, b: dict) -> list[dict]:
    la, lb = dict(T._leaves(a)), dict(T._leaves(b))
    return [{"path": p, "before": la.get(p), "after": lb.get(p)} for p in sorted(set(la) | set(lb)) if la.get(p) != lb.get(p)]


def _pareto(rows, dims):
    pts = [r for r in rows if all(r.get(d) is not None for d in dims)]
    nd = []
    for r in pts:
        v = [w.num(r[d]) for d in dims]
        if not any(all(w.num(o[d]) >= x for d, x in zip(dims, v)) and any(w.num(o[d]) > x for d, x in zip(dims, v)) for o in pts if o is not r):
            nd.append(r["id"])
    return nd


def recovery(spec: dict, case: dict, base_assumptions: dict, levers: list) -> dict:
    T.validate(spec, case)
    base_ev = T.evaluate(spec, case, base_assumptions); base = summary(spec, case, base_ev, base_assumptions)
    rows = []
    for raw in levers[:MAX_LEVERS]:                                       # R0339-WB-LEVER-CAP: levers past the cap are listed in not_evaluated (below)
        lv = validate_lever(raw); r = {"id": lv["id"], "kind": lv["kind"], "label": lv["label"], "binding": lv["binding"]}
        if lv["kind"] == "NEW_FINANCING":
            rows.append(dict(r, status="SEPARATE_POLICY_SCENARIO", evaluated=False, changed_inputs=[], infeasibility=[
                f"the condition's policy is {spec['financing_policy']}: new financing is evaluated only as a separate policy-enabled scenario, never as an automatic cure"])); continue
        if lv["kind"] == "ADVANCE_RECEIPT":
            rows.append(dict(r, status="UNSUPPORTED_FOR_THIS_CASE", evaluated=False, changed_inputs=[], infeasibility=[
                "this case has annual flows: receipt timing inside a period is an allocation assumption (see the tested allocations), not a dated receipt to move"])); continue
        a = copy.deepcopy(base_assumptions)
        try:
            for ch in lv["changes"]:
                a = T.apply_change(a, ch)
            ev = T.evaluate(spec, case, a)
        except DeltaRefusal as exc:
            rows.append(dict(r, status="REFUSED", evaluated=False, changed_inputs=[], infeasibility=[str(exc)])); continue
        sm = summary(spec, case, ev, a); why = []
        assumed = []
        for g in ev.get("release_gates", []):
            if g["kind"] == "allocation":
                continue
            if g["allowed"] == "0" and g["requested"] not in ("0", None):
                why.append(f'{g["kind"]} {g["account"]} {g["period"]}: {g["status"]}' + (f' ({g["binding"]["id"]}: {g["binding"].get("status")})' if g.get("binding") else ""))
            for p in g.get("prerequisites", []):
                if p["status"] == "ASSUMED_MET":
                    assumed.append({"condition": g.get("condition"), "prerequisite": p["id"], "observed": p["observed"], "scenario": "ASSUMED_MET"})
        if sm["missing"]:
            why.append("missing inputs: " + ", ".join(sm["missing"]))
        st = {"HOLDS": "RESTORES_IN_THIS_CASE", "FAILS": "NOT_SUFFICIENT", "UNRESOLVED": "UNRESOLVED"}[ev["status"]]
        if st == "RESTORES_IN_THIS_CASE" and any(p["status"] == "ASSUMED_MET" for g in ev.get("release_gates", []) for p in g.get("prerequisites", [])):
            st = "RESTORES_ONLY_IF_ASSUMPTION_HOLDS"
        if st == "NOT_SUFFICIENT" and sm["first_failure"]:
            why.append(f'earliest deficit {sm["first_failure"]["id"]}: {sm["first_failure"]["margin"]}')
        assumed = list({(x_["condition"], x_["prerequisite"]): x_ for x_ in assumed}.values())
        rows.append(dict(r, status=st, evaluated=True, changed_inputs=_diff(base_assumptions, a), earliest_deficit=sm["first_failure"], min_margin=(sm["min_any"] or {}).get("margin"),
                         min_payment_checkpoint=sm["min_payment_checkpoint"], terminal_margin=(sm["terminal"] or {}).get("margin"), infeasibility=why,
                         assumed_prerequisites=assumed, conditional_on_assumption=bool(assumed), result_digest=sm["result_digest"]))
    dims = ["min_margin", "terminal_margin"]
    return {"schema": STRESS_SCHEMA + "#recovery", "base": {k: base[k] for k in ("status", "first_failure", "min_payment_checkpoint", "min_any", "terminal", "result_digest")},
            "rows": rows, "pareto": {"dimensions": ["minimum margin over all tested checkpoints (higher is better)", "terminal margin (higher is better)"],
                                     "non_dominated": _pareto([x_ for x_ in rows if x_.get("evaluated")], dims), "not_a_score": "levers are compared on these two margins only; amounts and dates are never combined into one score"},
            "note": "Conditional scenarios over declared levers, not recommended corporate actions. Unknown prerequisites stay UNKNOWN; a row that assumes one says so.", **_lever_cap(levers)}


def _lever_cap(levers) -> dict:
    """R0339-WB-LEVER-CAP: recovery() and ledger_recovery() compared only the first MAX_LEVERS levers and dropped the rest without a word
    (the same defect R0338-COMBO-01 fixed for combinations). The rest are listed as not evaluated, and the comparison says it is incomplete."""
    why = {"en": f"not evaluated: at most {MAX_LEVERS} levers are compared one by one", "fr": f"non évalué : au plus {MAX_LEVERS} leviers sont comparés un par un"}
    rest = [dict({k: (lv or {}).get(k) for k in ("id", "kind", "label")}, status="NOT_EVALUATED_LIMIT", reason=why) for lv in levers[MAX_LEVERS:]]
    return {"cap": MAX_LEVERS, "levers_listed": len(levers), "not_evaluated": rest, "complete": not rest}


# ---------------------------------------------------------------- event-dated ledger (receipts / payments with dates)

def _date(s, f):
    try:
        return datetime.date.fromisoformat(str(s)).isoformat()
    except ValueError:
        raise DeltaRefusal("LEDGER_INPUT", f"{f}: not an ISO date ({s!r})") from None


def validate_ledger(lg: dict) -> dict:
    from v9.delta.contracts import require_supported
    require_supported("dated-ledger", lg.get("schema"), "this dated ledger")                   # R03-39 W06
    if lg.get("schema") not in LEDGER_SCHEMAS:
        raise DeltaRefusal("LEDGER_INPUT", "not a dated ledger")
    if lg.get("same_day_order") not in ORDERS:
        raise DeltaRefusal("LEDGER_INPUT", f"state the same-day ordering convention explicitly ({', '.join(ORDERS)})")
    if lg.get("financing_policy") != "NO_NEW_FINANCING_INFLOWS":
        raise DeltaRefusal("LEDGER_INPUT", "only NO_NEW_FINANCING_INFLOWS is supported")
    T._num(lg["opening"]["value"], "opening"); _date(lg["opening"]["date"], "opening date"); T._num(lg.get("floor", "0"), "floor")
    ids = set()
    for e_ in lg["events"]:
        if e_.get("id") in ids or not e_.get("id"):
            raise DeltaRefusal("LEDGER_INPUT", f"event id missing or duplicated: {e_.get('id')!r}")
        ids.add(e_["id"])
        if e_.get("kind") not in ("receipt", "payment"):
            raise DeltaRefusal("LEDGER_INPUT", f"{e_['id']}: kind must be receipt or payment")
        if e_.get("amount") is None:
            raise DeltaRefusal("LEDGER_INPUT", f"{e_['id']}: amount missing (a missing input is never zero)")
        if T._num(e_["amount"], e_["id"]) < 0:
            raise DeltaRefusal("LEDGER_INPUT", f"{e_['id']}: amounts are positive; the kind gives the direction")
        if ("date" in e_) == ("window" in e_):
            raise DeltaRefusal("LEDGER_INPUT", f"{e_['id']}: give a date or a window [earliest, latest]")
        if "window" in e_ and _date(e_["window"][0], e_["id"]) > _date(e_["window"][1], e_["id"]):
            raise DeltaRefusal("LEDGER_INPUT", f"{e_['id']}: window earliest after latest")
        if "date" in e_:
            _date(e_["date"], e_["id"])
        if e_.get("origin") not in T.ORIGINS:
            raise DeltaRefusal("LEDGER_INPUT", f"{e_['id']}: origin must be one of {', '.join(T.ORIGINS)}")
    return lg


def _run(opening, odate, events, order, floor):
    by = {}
    for e_ in events:
        by.setdefault(e_["date"], []).append(e_)
    bal = D(opening); rows = []
    for d in sorted(by):
        rec = sum((D(e_["amount"]) for e_ in by[d] if e_["kind"] == "receipt"), D(0)); pay = sum((D(e_["amount"]) for e_ in by[d] if e_["kind"] == "payment"), D(0))
        if order == "RECEIPTS_BEFORE_PAYMENTS":
            bal += rec - pay; at_pay = bal
        else:
            at_pay = bal - pay; bal = at_pay + rec
        rows.append({"date": d, "receipts": w.s(rec), "payments": w.s(pay), "resources_after": w.s(bal), "at_payment": w.s(at_pay) if pay else None,
                     "events": [e_["id"] for e_ in by[d]], "checkpoint": pay > 0, "holds": (at_pay >= floor) if pay else None})
    cps = [r for r in rows if r["checkpoint"]]
    first = next((r for r in cps if not r["holds"]), None)
    mn = min(cps, key=lambda r: (D(r["at_payment"]), r["date"])) if cps else None
    return {"rows": rows, "first_deficit": None if first is None else {"date": first["date"], "resources": first["at_payment"], "shortfall": w.s(floor - D(first["at_payment"]))},
            "min_at_payment": None if mn is None else {"date": mn["date"], "resources": mn["at_payment"], "margin": w.s(D(mn["at_payment"]) - floor)},
            "terminal": {"date": rows[-1]["date"] if rows else odate, "resources": w.s(bal), "margin": w.s(bal - floor)}, "status": "FAILS" if first else "HOLDS"}


@_by_ledger
def ledger(lg: dict) -> dict:
    """Resources after each dated event, minimum resources at payment checkpoints, first deficit and terminal result.
    Window-dated events: the two analytic extremes (receipts latest + payments earliest; and the reverse) are BOUNDS for
    every checkpoint because each checkpoint's resources are monotone in each event date with fixed amounts."""
    validate_ledger(lg); floor = T._num(lg.get("floor", "0"), "floor"); ev = lg["events"]; o = lg["opening"]
    win = [e_ for e_ in ev if "window" in e_]
    pin = lambda worst: [dict(e_, date=e_["date"] if "date" in e_ else e_["window"][(1 if e_["kind"] == "receipt" else 0) if worst else (0 if e_["kind"] == "receipt" else 1)]) for e_ in ev]
    out = {"schema": (LEDGER_SCHEMA_EXACT if ledger_exact(lg) else LEDGER_SCHEMA) + "#result", "same_day_order": lg["same_day_order"], "floor": w.s(floor), "unit": lg.get("unit"), "label": lg.get("label")}
    if ledger_exact(lg):
        out["precision"] = w.PRECISION_EXACT
    if not win:
        out.update(_run(o["value"], o["date"], ev, lg["same_day_order"], floor)); out["timing"] = "FIXED_DATES"
    else:
        lo, hi = _run(o["value"], o["date"], pin(True), lg["same_day_order"], floor), _run(o["value"], o["date"], pin(False), lg["same_day_order"], floor)
        out.update(lo); out["timing"] = "BOUNDS_ANALYTIC"
        out["bounds"] = {"worst": {k: lo[k] for k in ("first_deficit", "min_at_payment", "terminal", "status")}, "best": {k: hi[k] for k in ("first_deficit", "min_at_payment", "terminal", "status")},
                         "justification": "amounts fixed; at every checkpoint resources fall as a receipt moves later or a payment moves earlier, so these extremes bound all dates in the windows"}
    out["result_digest"] = w.digest({k: out[k] for k in ("rows", "first_deficit", "min_at_payment", "terminal", "status", "same_day_order")})
    return out


@_by_ledger
def ledger_recovery(lg: dict, levers: list) -> dict:
    validate_ledger(lg); base = ledger(lg); byid = {e_["id"]: e_ for e_ in lg["events"]}; rows = []
    for lv in levers[:MAX_LEVERS]:
        k = lv.get("kind"); r = {"id": lv.get("id"), "kind": k, "label": lv.get("label"), "binding": lv.get("binding")}
        b = lv.get("binding") or {}
        if k not in LEVER_KINDS or b.get("origin") not in T.ORIGINS or not (b.get("note") or b.get("ref")):
            rows.append(dict(r, status="REFUSED", evaluated=False, infeasibility=["unsupported lever or missing origin/note"], changed_inputs=[])); continue
        if k == "NEW_FINANCING":
            rows.append(dict(r, status="SEPARATE_POLICY_SCENARIO", evaluated=False, changed_inputs=[], infeasibility=["new financing is a separate policy-enabled scenario, never an automatic cure"])); continue
        g = copy.deepcopy(lg); why = []; changed = []
        try:
            if k == "ADVANCE_RECEIPT":
                e_ = byid.get(lv["event"])
                if e_ is None or e_["kind"] != "receipt" or "date" not in e_:
                    raise DeltaRefusal("LEDGER_LEVER", "advance applies to a dated receipt of the ledger")
                amt = T._num(lv["amount"], "amount"); to = _date(lv["to_date"], "to_date")
                if amt <= 0 or amt > T._num(e_["amount"], "amount") or to >= e_["date"]:
                    raise DeltaRefusal("LEDGER_LEVER", "advance moves 0 < amount ≤ the receipt to an earlier date")
                g["events"] = [dict(x_, amount=w.s(D(x_["amount"]) - amt)) if x_["id"] == e_["id"] else x_ for x_ in g["events"]] + [
                    {"id": f'{e_["id"]}~{lv["id"]}', "kind": "receipt", "date": to, "amount": w.s(amt), "origin": b["origin"], "label": f'{e_.get("label", e_["id"])} (advanced)'}]
                changed = [{"path": f'{e_["id"]}.amount', "before": e_["amount"], "after": w.s(D(e_["amount"]) - amt)}, {"path": f'{e_["id"]}~{lv["id"]}', "before": None, "after": f"{w.s(amt)} on {to}"}]
            elif k == "ADDITIONAL_OPERATING_CASH":
                amt = T._num(lv["amount"], "amount"); to = _date(lv["date"], "date")
                if amt <= 0:
                    raise DeltaRefusal("LEDGER_LEVER", "additional cash is positive")
                g["events"] = g["events"] + [{"id": lv["id"], "kind": "receipt", "date": to, "amount": w.s(amt), "origin": b["origin"], "label": lv["label"]}]
                changed = [{"path": lv["id"], "before": None, "after": f"{w.s(amt)} on {to}"}]
            elif k == "DEFER_DISCRETIONARY":
                e_ = byid.get(lv["event"])
                if e_ is None or e_["kind"] != "payment":
                    raise DeltaRefusal("LEDGER_LEVER", "deferral applies to a payment of the ledger")
                if e_.get("contractual") or not e_.get("discretionary"):
                    raise DeltaRefusal("CONTRACTUAL_NOT_DEFERRABLE", f'{e_["id"]} is not a declared discretionary payment; contractual obligations cannot be postponed')
                to = _date(lv["to_date"], "to_date")
                g["events"] = [dict(x_, date=to) if x_["id"] == e_["id"] else x_ for x_ in g["events"]]
                changed = [{"path": f'{e_["id"]}.date', "before": e_.get("date"), "after": to}]
            elif k == "ELIGIBLE_RELEASE":
                pre = lv.get("prerequisites", [])
                unk = [p for p in pre if p.get("observed") != "MET" and not p.get("assumed_met")]
                if unk:
                    rows.append(dict(r, status="BLOCKED_UNKNOWN", evaluated=False, changed_inputs=[], infeasibility=[f'prerequisite {p["id"]}: {p.get("observed")}' for p in unk])); continue
                g["events"] = g["events"] + [{"id": lv["id"], "kind": "receipt", "date": _date(lv["date"], "date"), "amount": w.s(T._num(lv["amount"], "amount")), "origin": b["origin"], "label": lv["label"]}]
                changed = [{"path": lv["id"], "before": None, "after": f'{lv["amount"]} on {lv["date"]}'}]
                r["assumed_prerequisites"] = [{"prerequisite": p["id"], "observed": p.get("observed"), "scenario": "ASSUMED_MET"} for p in pre if p.get("assumed_met")]
            res = ledger(g)
        except DeltaRefusal as exc:
            rows.append(dict(r, status="REFUSED", evaluated=False, changed_inputs=[], infeasibility=[str(exc)])); continue
        if res["first_deficit"]:
            why.append(f'earliest deficit {res["first_deficit"]["date"]}: shortfall {res["first_deficit"]["shortfall"]}')
        rows.append(dict(r, status=("RESTORES_ONLY_IF_ASSUMPTION_HOLDS" if r.get("assumed_prerequisites") else "RESTORES_IN_THIS_CASE") if res["status"] == "HOLDS" else "NOT_SUFFICIENT", evaluated=True, changed_inputs=changed,
                         earliest_deficit=res["first_deficit"], min_margin=(res["min_at_payment"] or {}).get("margin"), terminal_margin=res["terminal"]["margin"],
                         infeasibility=why, conditional_on_assumption=bool(r.get("assumed_prerequisites")), result_digest=res["result_digest"], rows_after=res["rows"]))
    return {"schema": LEDGER_SCHEMA + "#recovery", "base": {k: base[k] for k in ("first_deficit", "min_at_payment", "terminal", "status", "result_digest")}, "rows": rows,
            "pareto": {"dimensions": ["minimum resources margin at payment checkpoints (higher is better)", "terminal margin (higher is better)"],
                       "non_dominated": _pareto([x_ for x_ in rows if x_.get("evaluated")], ["min_margin", "terminal_margin"])},
            "note": "Conditional scenarios over declared levers, not recommended actions. A later inflow never erases an earlier missed payment.", **_lever_cap(levers)}


# ---------------------------------------------------------------- saved stress requests (append-only journal)

class StressStore:
    """Saved stress requests, one journal per desk (`theses/stress/requests.jsonl`). A request is bound to an exact thesis
    spec and case; saving identical content returns the existing record (no duplicate); nothing is ever rewritten."""

    def __init__(self, root):
        import pathlib
        self.root = pathlib.Path(root); self.path = self.root / "requests.jsonl"

    def records(self) -> list[dict]:
        import json
        from v9.delta import jsonl_tail as JT                                    # R0338-TORN-01: a torn last line is not a request
        return JT.records(self.path)                                            # R0339-WB-JOURNAL: a damaged line is JOURNAL_DAMAGED

    def save(self, req: dict, *, note: str = "") -> dict:
        import fcntl, json
        dg = w.digest(req)
        self.root.mkdir(parents=True, exist_ok=True)                        # R03-37: the folder is created by the first write, never by reading
        with open(self.root / ".lock", "a+") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            try:
                old = next((r for r in self.records() if r["request_digest"] == dg), None)
                if old:
                    return old
                n = sum(1 for r in self.records() if r["request"].get("thesis_id") == req.get("thesis_id")) + 1
                rec = {"stress_id": f'STR-{req.get("thesis_id")}-{n}', "request_digest": dg, "saved_at": T.now_ts(), "note": note, "request": req}
                from v9.delta import jsonl_tail as JT
                JT.seal(self.path)
                with open(self.path, "a") as f:
                    f.write(T.canonical(rec) + "\n")
                return rec
            finally:
                fcntl.flock(fh, fcntl.LOCK_UN)

    def for_spec(self, thesis_id: str, spec_digest: str) -> list[dict]:
        return [r for r in self.records() if r["request"].get("thesis_id") == thesis_id and r["request"].get("spec_digest") == spec_digest and w.digest(r["request"]) == r["request_digest"]]

    def get(self, stress_id: str) -> dict:
        r = next((r for r in self.records() if r["stress_id"] == stress_id), None)
        if r is None or w.digest(r["request"]) != r["request_digest"]:
            raise DeltaRefusal("STRESS", f"no intact stress request {stress_id}")
        return r


def export(spec: dict, case: dict, req: dict, g: dict, cell_id: str | None, rec: dict | None = None) -> dict:
    """Everything needed to replay the selection independently: request, grid digests, selected witness, recovery rows."""
    cid = cell_id or next((m["cell"] for m in g["minimal_failures"]), None) or next((c["cell"] for c in g["cells"] if c["status"] in (T.HOLDS, T.FAILS)), None)
    wit = witness(spec, case, g, cid) if cid else None
    rv = recovery(spec, case, wit["assumptions"], req.get("levers", [])) if wit and req.get("levers") else None
    return {"schema": STRESS_SCHEMA + "#export", "exported_at": T.now_ts(), "stress_id": (rec or {}).get("stress_id"), "request": req, "request_digest": g["request_digest"],
            "grid": {k: g[k] for k in ("status", "complete", "stopped", "total", "evaluated", "counts", "minimal_failures", "count_statement", "grid_digest")},
            "cells": [{k: c.get(k) for k in ("cell", "point", "status", "result_digest")} for c in g["cells"]], "selected_cell": cid, "witness": wit, "recovery": rv,
            "spec": spec, "case": case, "probability_claim": False, "limits": list(LIMITS)}


def replay_export(blob: dict) -> dict:
    """Independent replay from an export alone: recompute the grid, the witness and the recovery rows and compare."""
    spec, case, req = blob["spec"], blob["case"], blob["request"]
    if w.digest(case) != spec["case"]["digest"]:
        return {"status": "NOT_REPRODUCED", "checks": {"case_digest": False}}
    g = grid(spec, case, req)
    checks = {"request_digest": g["request_digest"] == blob["request_digest"], "grid_digest": g["grid_digest"] == blob["grid"]["grid_digest"],
              "minimal": [m["cell"] for m in g["minimal_failures"]] == [m["cell"] for m in blob["grid"]["minimal_failures"]]}
    if blob.get("witness"):
        checks["witness"] = replay(spec, case, blob["witness"])["status"] == "REPRODUCED"
    if blob.get("recovery"):
        rv = recovery(spec, case, blob["witness"]["assumptions"], req.get("levers", []))
        checks["recovery"] = [(r["id"], r["status"], r.get("result_digest")) for r in rv["rows"]] == [(r["id"], r["status"], r.get("result_digest")) for r in blob["recovery"]["rows"]]
    return {"status": "REPRODUCED" if all(checks.values()) else "NOT_REPRODUCED", "checks": checks}


# ---------------------------------------------------------------- R03-10 T4: timing-aware recovery COMBINATIONS (finite, displayed domain)
MAX_COMBO_LEVERS = 6                                                      # ≤ 2**6 = 64 evaluated combinations
COMBO_LIMITS = ({"en": "Minimality is among the displayed combinations of the listed levers only; nothing is claimed for other actions, amounts or dates.",
                 "fr": "La minimalité vaut seulement parmi les combinaisons affichées des leviers listés ; rien n'est affirmé pour d'autres actions, montants ou dates."},
                {"en": "No combination is a recommendation, an optimum, a probability or a forecast of what the issuer will do.",
                 "fr": "Aucune combinaison n'est une recommandation, un optimum, une probabilité ni une prévision de ce que fera l'émetteur."},
                {"en": "New financing is outside a no-new-financing condition: it is listed as a separate policy scenario, never combined in as a cure.",
                 "fr": "Un nouveau financement sort d'une condition sans nouveau financement : il est listé comme scénario de politique distinct, jamais combiné comme remède."},
                {"en": "Help that arrives after the failed payment does not repair it, even when the final balance improves.",
                 "fr": "Une aide qui arrive après le paiement non couvert ne le répare pas, même si le solde final s'améliore."})


def _minimal(sets):
    sets = sorted(sets, key=len)
    return [s for i, s in enumerate(sets) if not any(set(o) < set(s) for o in sets[:i] if set(o) != set(s))]


def _costs(levers_by_id, sset):
    cs = [levers_by_id[i].get("cost") for i in sset]
    if not cs or any(not c or not c.get("unit") or c.get("amount") is None for c in cs) or len({c["unit"] for c in cs}) != 1:
        return None
    return {"unit": cs[0]["unit"], "amount": w.s(sum(T._num(c["amount"], "cost") for c in cs))}


def _split_at_limit(combinable):
    """R03-38 W04 (R0338-COMBO-01): levers past the combination limit were dropped silently, so a lever that alone removes the gap could
    vanish and the smallest sets read as complete. They are now listed as not evaluated, and the report says it is incomplete."""
    why = {"en": f"not combined: at most {MAX_COMBO_LEVERS} levers are combined; a smaller set that uses this lever may exist",
           "fr": f"non combiné : au plus {MAX_COMBO_LEVERS} leviers sont combinés ; un plus petit ensemble utilisant ce levier peut exister"}
    return combinable[:MAX_COMBO_LEVERS], [dict({k: lv.get(k) for k in ("id", "kind", "label")}, status="NOT_EVALUATED_LIMIT", reason=why) for lv in combinable[MAX_COMBO_LEVERS:]]


def _combo_report(levers, results, base_failure, kind, not_evaluated=()):
    ok = [tuple(sorted(r_["levers"])) for r_ in results if r_["status"] == "HOLDS"]
    mins = _minimal(ok); by = {lv["id"]: lv for lv in levers}
    rank = {"basis": None, "non_dominated": None}
    cm = {m: _costs(by, m) for m in mins}
    if mins and all(cm.values()) and len({c["unit"] for c in cm.values()}) == 1:
        lo = min(T._num(c["amount"], "c") for c in cm.values())
        u_ = next(iter(cm.values()))["unit"]
        rank = {"basis": {"en": f"declared cost ({u_}) — the only dimension compared", "fr": f"coût déclaré ({u_}) — la seule dimension comparée"}, "non_dominated": [list(m) for m, c in cm.items() if T._num(c["amount"], "c") == lo]}
    return {"schema": STRESS_SCHEMA + "#combinations", "kind": kind, "base_failure": base_failure, "levers": [{k: lv.get(k) for k in ("id", "kind", "label", "binding", "effective", "cost")} for lv in levers],
            "evaluated": len(results), "results": results,
            # R0339-WB-COMBO-CAP: the cap, how many combinable levers were listed and whether minimality is established are part of the structure,
            # and the domain sentence no longer calls the first six "the combinable levers" when more were listed
            "cap": MAX_COMBO_LEVERS, "combinable_listed": len(levers) + len(not_evaluated), "combined": len(levers),
            "minimality": "AMONG_TESTED_COMBINATIONS_ONLY" if not_evaluated else "ESTABLISHED_FOR_THE_LISTED_LEVERS",
            "domain": ({"en": f"all subsets of the {len(levers)} combinable levers ({2 ** len(levers)} combinations)", "fr": f"tous les sous-ensembles des {len(levers)} leviers combinables ({2 ** len(levers)} combinaisons)"} if not not_evaluated else
                       {"en": f"all subsets of the first {len(levers)} of the {len(levers) + len(not_evaluated)} combinable levers ({2 ** len(levers)} combinations; at most {MAX_COMBO_LEVERS} levers are combined, {len(not_evaluated)} not evaluated)",
                        "fr": f"tous les sous-ensembles des {len(levers)} premiers des {len(levers) + len(not_evaluated)} leviers combinables ({2 ** len(levers)} combinaisons ; au plus {MAX_COMBO_LEVERS} leviers sont combinés, {len(not_evaluated)} non évalués)"}),
            "minimal_successful_sets": [{"levers": list(m), "cost": cm[m]} for m in mins], "ranking": rank if rank["basis"] else {"basis": {"en": "not ranked: the levers have no comparable declared cost", "fr": "non classé : les leviers n'ont pas de coût déclaré comparable"}},
            "limits": list(COMBO_LIMITS)}


def answer_kinds(rv: dict) -> dict:
    """R03-45 ze (order §19): the six kinds of recovery answer, read from a recovery_sets / ledger_recovery_sets report (derived when it is read;
    never saved and never part of an export or digest). Each kind is named separately so no one of them reads as another:
      fewest_changes          successful tested sets of the smallest size (size + sets)
      inclusion_minimal       successful tested sets none of whose proper subsets succeeded (the report's minimal_successful_sets)
      lowest_tested_cost      inclusion-minimal sets of the lowest DECLARED cost, when every one has a cost in one unit; otherwise not compared
      best_tested_improvement tested sets (successful or not) with the highest lowest margin at a payment checkpoint, its change from the base
      exhaustive              True only when every subset of every combinable lever was evaluated (the stated domain); False = search incomplete
    Nothing is claimed outside the listed levers, amounts and dates."""
    res = [r_ for r_ in rv.get("results") or [] if r_.get("status") in ("HOLDS", "FAILS")]
    ok = [r_ for r_ in res if r_["status"] == "HOLDS"]
    k = min((len(r_["levers"]) for r_ in ok), default=None)
    mins = [list(m["levers"]) for m in rv.get("minimal_successful_sets") or []]
    srt = lambda xs: sorted(xs, key=lambda m: (len(m), [int(i[1:]) if i[1:].isdigit() else i for i in m]))  # noqa: E731
    marg = lambda r_: (r_.get("min_payment_checkpoint") or r_.get("min_at_payment") or {}).get("margin")  # noqa: E731
    scored = [(w.q(marg(r_)), r_) for r_ in res if marg(r_) is not None]
    base = next((r_ for r_ in res if not r_["levers"]), None)
    best = max((v for v, _ in scored), default=None)
    rk = (rv.get("ranking") or {})
    return {"fewest_changes": None if k is None else {"size": k, "sets": srt([sorted(r_["levers"]) for r_ in ok if len(r_["levers"]) == k])},
            "inclusion_minimal": srt(mins),
            "lowest_tested_cost": ({"basis": rk.get("basis"), "sets": srt([list(m) for m in rk["non_dominated"]]),
                                    "amount": min((m["cost"]["amount"] for m in rv.get("minimal_successful_sets") or [] if m.get("cost")), key=w.q, default=None)} if rk.get("non_dominated") else None),
            "best_tested_improvement": None if best is None else {"lowest_margin": w.xs(best),
                                                                   "base_lowest_margin": marg(base) if base else None,
                                                                   "change": w.xs(best - w.q(marg(base))) if base and marg(base) is not None else None,
                                                                   "holds": sorted({r_["status"] for v, r_ in scored if v == best}) == ["HOLDS"],
                                                                   "sets": srt([sorted(r_["levers"]) for v, r_ in scored if v == best])},
            "exhaustive": bool(rv.get("complete")) and not rv.get("not_evaluated"), "evaluated": rv.get("evaluated"), "domain": rv.get("domain"),
            "not_evaluated": [x["id"] for x in rv.get("not_evaluated") or []]}


@_by_ledger
def ledger_recovery_sets(lg: dict, levers: list) -> dict:
    """Dated ledger: every subset of ≤ 6 levers, forward-replayed. Lever kinds: ADDITIONAL_OPERATING_CASH (amount, date),
    ADVANCE_RECEIPT, DEFER_DISCRETIONARY, ELIGIBLE_RELEASE (pool, prerequisites), RESCHEDULE_OBLIGATION (part of a dated payment
    moved to a later date — needs a SOURCE right or an explicitly hypothetical binding; principal is moved, never reduced),
    NEW_FINANCING (separate policy). Each lever reports whether it arrives too late for the first failed payment."""
    validate_ledger(lg); base = ledger(lg); bf = base["first_deficit"]; byid = {e_["id"]: e_ for e_ in lg["events"]}
    total_pay = lambda g: sum((D(e_["amount"]) for e_ in g["events"] if e_["kind"] == "payment"), D(0))
    combinable, separate, refused = [], [], []
    for lv in levers:
        k = lv.get("kind"); b = lv.get("binding") or {}
        if k == "NEW_FINANCING":
            separate.append(dict(lv, status="SEPARATE_POLICY_SCENARIO", reason=f"outside the {lg['financing_policy']} condition: shown separately, never as a cure")); continue
        if k not in LEVER_KINDS + ("RESCHEDULE_OBLIGATION",) or b.get("origin") not in T.ORIGINS or not (b.get("note") or b.get("ref")):
            refused.append(dict(lv, status="REFUSED", reason="unsupported lever or missing origin/note")); continue
        if k == "RESCHEDULE_OBLIGATION" and not ((b.get("origin") == "SOURCE" and b.get("ref")) or b.get("hypothetical") is True):
            refused.append(dict(lv, status="REFUSED", reason="moving a contractual payment needs a cited contractual right (SOURCE + ref) or an explicitly hypothetical binding")); continue
        if k == "ELIGIBLE_RELEASE" and [p for p in lv.get("prerequisites", []) if p.get("observed") != "MET" and not p.get("assumed_met")]:
            refused.append(dict(lv, status="BLOCKED_UNKNOWN", reason="; ".join(f'prerequisite {p["id"]}: {p.get("observed")}' for p in lv["prerequisites"] if p.get("observed") != "MET" and not p.get("assumed_met")))); continue
        eff = lv.get("date") or lv.get("to_date")
        late = bool(bf and eff and k in ("ADDITIONAL_OPERATING_CASH", "ELIGIBLE_RELEASE", "ADVANCE_RECEIPT") and eff > bf["date"])
        combinable.append(dict(lv, effective=eff, too_late_for_first_failure=late))
    import itertools
    combinable, not_evaluated = _split_at_limit(combinable); results = []
    for n in range(0, len(combinable) + 1):
        for sub in itertools.combinations(combinable, n):
            g = copy.deepcopy(lg); why = None; pools = {}
            try:
                for lv in sub:
                    k = lv["kind"]; b = lv["binding"]
                    if k == "RESCHEDULE_OBLIGATION":
                        e_ = next((x for x in g["events"] if x["id"] == lv["event"]), None)
                        amt = T._num(lv["amount"], "amount"); to = _date(lv["to_date"], "to_date")
                        if e_ is None or e_["kind"] != "payment" or "date" not in e_ or amt <= 0 or amt > D(e_["amount"]) or to <= e_["date"]:     # R03-34: a window-dated payment is refused (was a KeyError)
                            raise DeltaRefusal("LEDGER_LEVER", "reschedule moves 0 < amount ≤ the payment to a LATER date")
                        e_["amount"] = w.s(D(e_["amount"]) - amt)
                        g["events"].append({"id": f'{e_["id"]}~{lv["id"]}', "kind": "payment", "date": to, "amount": w.s(amt), "origin": b["origin"], "label": f'{e_.get("label", e_["id"])} (rescheduled)', "contractual": True})
                    elif k == "ELIGIBLE_RELEASE" and lv.get("pool"):
                        pools[lv["pool"]] = pools.get(lv["pool"], D(0)) + T._num(lv["amount"], "amount")
                        if pools[lv["pool"]] > T._num(lv["pool_amount"], "pool"):
                            raise DeltaRefusal("RESTRICTED_DOUBLE_SPEND", f'restricted pool {lv["pool"]} would be spent twice ({w.s(pools[lv["pool"]])} > {lv["pool_amount"]})')
                        g["events"].append({"id": lv["id"], "kind": "receipt", "date": _date(lv["date"], "date"), "amount": w.s(T._num(lv["amount"], "amount")), "origin": b["origin"], "label": lv["label"]})
                    else:
                        one = ledger_recovery(g, [lv])["rows"][0]
                        if not one.get("evaluated"):
                            raise DeltaRefusal("LEDGER_LEVER", "; ".join(one.get("infeasibility") or [one["status"]]))
                        if k == "ADDITIONAL_OPERATING_CASH" or k == "ELIGIBLE_RELEASE":
                            g["events"].append({"id": lv["id"], "kind": "receipt", "date": _date(lv["date"], "date"), "amount": w.s(T._num(lv["amount"], "amount")), "origin": b["origin"], "label": lv["label"]})
                        elif k == "DEFER_DISCRETIONARY":
                            g["events"] = [dict(x, date=_date(lv["to_date"], "to_date")) if x["id"] == lv["event"] else x for x in g["events"]]
                        elif k == "ADVANCE_RECEIPT":
                            e_ = next(x for x in g["events"] if x["id"] == lv["event"]); amt = T._num(lv["amount"], "amount")
                            e_["amount"] = w.s(D(e_["amount"]) - amt); g["events"].append({"id": f'{e_["id"]}~{lv["id"]}', "kind": "receipt", "date": _date(lv["to_date"], "to_date"), "amount": w.s(amt), "origin": b["origin"]})
                if total_pay(g) != total_pay(lg):
                    raise DeltaRefusal("RECONCILIATION", "payments changed in total: a lever may move an obligation, never erase it")
                res = ledger(g)
                rec = D(lg["opening"]["value"]) + sum((D(e_["amount"]) * (1 if e_["kind"] == "receipt" else -1) for e_ in g["events"]), D(0))
                if rec != D(res["terminal"]["resources"]):
                    raise DeltaRefusal("RECONCILIATION", f"terminal {res['terminal']['resources']} ≠ opening + receipts − payments {w.s(rec)}")
            except DeltaRefusal as exc:
                results.append({"levers": [lv["id"] for lv in sub], "status": "REFUSED", "reason": str(exc)}); continue
            results.append({"levers": [lv["id"] for lv in sub], "status": res["status"], "first_deficit": res["first_deficit"], "min_at_payment": res["min_at_payment"], "terminal": res["terminal"],
                            "conditional_on": [lv["id"] for lv in sub if lv["kind"] == "RESCHEDULE_OBLIGATION" and lv["binding"].get("hypothetical")] + [lv["id"] for lv in sub if lv.get("prerequisites")],
                            "result_digest": res["result_digest"], "witness": {"levers": [lv["id"] for lv in sub], "ledger_digest": w.digest(g)}})
    out = _combo_report(combinable, results, bf, "DATED_LEDGER", not_evaluated)
    out.update(base={k: base[k] for k in ("first_deficit", "min_at_payment", "terminal", "status", "result_digest")}, separate_policy=separate, refused=refused, not_evaluated=not_evaluated, complete=not not_evaluated,
               timing=[{"lever": lv["id"], "effective": lv.get("effective"), "too_late_for_first_failure": lv["too_late_for_first_failure"]} for lv in combinable])
    return out


def migrate_ledger(lg: dict) -> dict:
    """R03-34 W02 (explicit, opt-in): the same ledger under dated-ledger/2 and a before/after preview. Nothing is saved or changed; the recorded
    dated-ledger/1 ledger stays as it is; the same-day order, events, origins, windows and levers are carried unchanged (no reverse migration)."""
    validate_ledger(lg)
    if ledger_exact(lg):
        raise DeltaRefusal("LEDGER_INPUT", "already under the exact contract (dated-ledger/2)")
    new = copy.deepcopy(lg); new["schema"] = LEDGER_SCHEMA_EXACT; new["migration"] = {"from": LEDGER_SCHEMA, "to": LEDGER_SCHEMA_EXACT, "precision_to": w.PRECISION_EXACT}
    a, b = ledger(lg), ledger(new)
    pick = lambda r: {"status": r["status"], "first_deficit": r["first_deficit"], "min_at_payment": r["min_at_payment"], "terminal": r["terminal"]}
    diffs = []
    for k in ("status", "first_deficit", "min_at_payment", "terminal"):
        if pick(a)[k] != pick(b)[k]:
            diffs.append({"field": k, "recorded": pick(a)[k], "exact": pick(b)[k]})
    rows = [{"date": x["date"], "recorded": x.get("at_payment"), "exact": y.get("at_payment")} for x, y in zip(a["rows"], b["rows"]) if x.get("at_payment") != y.get("at_payment") or x["resources_after"] != y["resources_after"]]
    return {"ledger": new, "before": pick(a), "after": pick(b), "differences": diffs, "rows_changed": rows, "same_day_order": lg["same_day_order"],
            "note": "a preview: the exact ledger is a new record; the recorded dated-ledger/1 result is unchanged"}


@_by_ledger
def replay_ledger_combination(lg: dict, levers: list, witness: dict) -> dict:
    """Forward-replay one reported combination from the ledger and the lever definitions alone."""
    again = ledger_recovery_sets(lg, [lv for lv in levers if lv["id"] in witness["levers"] or lv.get("kind") == "NEW_FINANCING"])
    row = next((r_ for r_ in again["results"] if sorted(r_["levers"]) == sorted(witness["levers"])), None)
    return {"status": "REPRODUCED" if row and row.get("witness", {}).get("ledger_digest") == witness["ledger_digest"] else "NOT_REPRODUCED", "result": row}


def _declared_dividend_period(spec, case):
    import re as _re
    txt = str((case.get("dividends") or {}).get("declared_at_cutoff") or "")
    m = _re.search(r"payable (\d{1,2} [A-Z][a-z]{2,8} \d{4})", txt)
    if not m:
        return None
    try:
        pay = datetime.datetime.strptime(m.group(1), "%d %b %Y").date()
    except ValueError:
        try:
            pay = datetime.datetime.strptime(m.group(1), "%d %B %Y").date()
        except ValueError:
            return None
    from v9.delta import xlupdate as X
    keys = [p["period"] for p in T.evaluate(spec, case, T.engine_assumptions(spec))["periods"] if not p.get("checkpoint")]
    for r_ in X.period_identity(spec, case, keys)["periods"]:
        if r_["start"] and r_["end"] and r_["start"] <= pay.isoformat() <= r_["end"]:
            return r_["key"], pay.isoformat()
    return None


def recovery_sets(spec: dict, case: dict, base_assumptions: dict, levers: list) -> dict:
    """Annual-flow thesis: every subset of ≤ 6 combinable levers through the engine. A lever acting only in periods AFTER the
    first failed checkpoint's period is too late for it; a deferral of distributions in the period of a dividend already
    declared is refused (a declared dividend is not freely cancellable); new financing stays a separate policy scenario."""
    import itertools
    T.validate(spec, case)
    base_ev = T.evaluate(spec, case, base_assumptions); base = summary(spec, case, base_ev, base_assumptions); bf = base["first_failure"]
    order = [p["period"] for p in base_ev["periods"] if not p.get("checkpoint")]
    dd = _declared_dividend_period(spec, case)
    combinable, separate, refused = [], [], []
    for raw in levers:
        try:
            lv = validate_lever(raw)
        except DeltaRefusal as exc:
            refused.append(dict(raw, status="REFUSED", reason=str(exc))); continue
        if lv["kind"] == "NEW_FINANCING":
            separate.append(dict(lv, status="SEPARATE_POLICY_SCENARIO", reason=f"outside the {spec['financing_policy']} condition: shown separately, never as a cure")); continue
        if lv["kind"] == "ADVANCE_RECEIPT":
            refused.append(dict(lv, status="UNSUPPORTED_FOR_THIS_CASE", reason="annual flows: timing inside a year is an allocation assumption, not a dated receipt")); continue
        periods = sorted({p.split(".")[1] for ch in lv.get("changes", []) for p in ch.get("paths", []) if "." in p}, key=lambda k: order.index(k) if k in order else 99)
        if dd and lv["kind"] == "DEFER_DISCRETIONARY" and any(p.startswith("distributions.") and p.split(".")[1] == dd[0] for ch in lv.get("changes", []) for p in ch.get("paths", [])):
            refused.append(dict(lv, status="REFUSED", reason=f"a dividend already declared is payable {dd[1]} (period {dd[0]}): it is not freely cancellable by a recovery lever")); continue
        late = bool(bf and periods and all(order.index(p) > order.index(bf["period"]) for p in periods if p in order))
        combinable.append(dict(lv, effective=", ".join(periods), too_late_for_first_failure=late))
    combinable, not_evaluated = _split_at_limit(combinable); results = []
    for n in range(0, len(combinable) + 1):
        for sub in itertools.combinations(combinable, n):
            a = copy.deepcopy(base_assumptions)
            try:
                for lv in sub:
                    for ch in lv["changes"]:
                        a = T.apply_change(a, ch)
                ev = T.evaluate(spec, case, a); sm = summary(spec, case, ev, a)
            except DeltaRefusal as exc:
                results.append({"levers": [lv["id"] for lv in sub], "status": "REFUSED", "reason": str(exc)}); continue
            assumed = sorted({p["id"] for g in ev.get("release_gates", []) for p in g.get("prerequisites", []) if p["status"] == "ASSUMED_MET"})
            results.append({"levers": [lv["id"] for lv in sub], "status": ev["status"], "first_failure": sm["first_failure"], "min_payment_checkpoint": sm["min_payment_checkpoint"], "terminal": sm["terminal"],
                            "conditional_on": assumed, "result_digest": sm["result_digest"], "witness": {"levers": [lv["id"] for lv in sub], "assumptions_digest": w.digest(a)}})
    out = _combo_report(combinable, results, bf, "ANNUAL_THESIS", not_evaluated)
    out.update(base={k: base[k] for k in ("status", "first_failure", "min_payment_checkpoint", "terminal", "result_digest")}, separate_policy=separate, refused=refused, not_evaluated=not_evaluated, complete=not not_evaluated,
               timing=[{"lever": lv["id"], "effective": lv.get("effective"), "too_late_for_first_failure": lv["too_late_for_first_failure"]} for lv in combinable])
    return out
