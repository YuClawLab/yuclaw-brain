"""A project's source-question work plan (V10 R03-13 W7). Each task names what is missing, the document needed, what it could affect and the alternatives recorded. Consequences come from exact evaluations of a saved calendar through the existing priority analysis, never from a score.
Parking, notes and links change the plan only. Nothing here accepts a fact, opens a website or contacts anyone."""
from __future__ import annotations

import copy
import csv
import io
import itertools
from decimal import Decimal as D

from v9.delta import paycal as PC, priority as PR, research as R, workspace as w
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.work-plan/1"
MAX_TASKS, MAX_QUESTIONS, MAX_EVALS, MAX_ALTS = 40, 10, 400, 6
STATUSES = ("OPEN", "PARKED", "LINKED", "DONE")
PURPOSE = ("CHANGES_CONDITION", "TIGHTENS_DOCUMENTATION", "UNIT_OR_SCALE_ONLY", "POLICY_NOT_DECIDABLE")


def _by_calendar(fn):
    from v9.delta import paycal as _PC                                        # R03-34 W03: follow the calendar's contract (exact for payment-calendar/2)
    return _PC.by_calendar(fn)


def blank(project: str, calendar: dict | None) -> dict:
    return {"schema": SCHEMA, "project": project, "calendar": calendar, "tasks": [], "evaluation": None}


def add_task(plan: dict, *, field: str, document: str, affects: str, alternatives: list | None = None, boundary: str = "", purpose: str = "CHANGES_CONDITION", availability: str = "") -> dict:
    p = copy.deepcopy(plan)
    if len(p["tasks"]) >= MAX_TASKS:
        raise DeltaRefusal("WORKPLAN_LIMIT", f"at most {MAX_TASKS} tasks; nothing was added")
    if not field.strip() or not document.strip() or not affects.strip():
        raise DeltaRefusal("WORKPLAN_INPUT", "name the unresolved field, the document needed and the result it could affect")
    if purpose not in PURPOSE:
        raise DeltaRefusal("WORKPLAN_INPUT", f"unknown purpose {purpose!r}")
    alts = alternatives or []
    if len(alts) > MAX_ALTS:
        raise DeltaRefusal("WORKPLAN_LIMIT", f"at most {MAX_ALTS} alternatives per task")
    n = 1 + max([int(t["id"][1:]) for t in p["tasks"]] or [0])
    p["tasks"].append({"id": f"t{n}", "field": R.clean_text(field, 200), "document": R.clean_text(document, 400), "affects": R.clean_text(affects, 300), "boundary": R.clean_text(boundary, 400), "availability": R.clean_text(availability, 300), "purpose": purpose, "alternatives": alts, "status": "OPEN", "note": "", "candidate": None})
    return p


def edit_task(plan: dict, tid: str, *, status=None, note=None, candidate=None) -> dict:
    p = copy.deepcopy(plan); t = next((x for x in p["tasks"] if x["id"] == tid), None)
    if t is None:
        raise DeltaRefusal("WORKPLAN_INPUT", f"no task {tid}")
    if status is not None:
        if status not in STATUSES:
            raise DeltaRefusal("WORKPLAN_INPUT", f"unknown status {status!r}")
        t["status"] = status
    if note is not None:
        t["note"] = str(note)[:4000]
    if candidate is not None:
        t["candidate"] = candidate or None
        if candidate:
            t["status"] = "LINKED"
    return p


def _apply(cal, changes):
    c = copy.deepcopy(cal)
    for ch in changes:
        it = next((i for i in c["items"] if i["id"] == ch["item"]), None)
        if it is None:
            raise DeltaRefusal("WORKPLAN_ALT", f"alternative refers to no item {ch['item']!r}")
        it[ch["field"]] = ch["value"]
    return c


@_by_calendar
def evaluate(cal: dict, tasks: list, *, op=">=", threshold="0", max_evals: int = 256) -> dict:
    """The exact evaluation of declared alternatives. Tasks with no alternatives are listed as not analysed; nothing is invented for them."""
    if max_evals > MAX_EVALS:
        raise DeltaRefusal("WORKPLAN_LIMIT", f"the evaluation cap is {MAX_EVALS}")
    qs = []
    for t in tasks:
        if t.get("status") == "PARKED":
            continue
        alts = [{"id": "asis", "label": "as drafted", "current": True}] + [{"id": a["id"], "label": a["label"]} for a in t.get("alternatives") or []] if t.get("alternatives") else []
        qs.append({"id": t["id"], "text": t["field"], "kind": "MISSING_DISCLOSURE", "kind_basis": "DECLARED", "candidates": alts, "depends": {"model": "payment calendar"}})
    by = {t["id"]: {a["id"]: a["changes"] for a in t.get("alternatives") or []} for t in tasks}
    engine = {}                                                                # R03-44 yz (IR44-S2-13): the engine's own status, kept beside the binary row (never stored)

    def ev(asg):
        c = cal
        for q, a in sorted(asg.items()):
            if a != "asis":
                c = _apply(c, by[q][a])
        r = PC.run(c, op=op, threshold=threshold); wst = r["worst"]; ff = wst["first_failure"]
        engine[tuple(sorted(asg.items()))] = r["status"]
        return {"status": "HOLDS" if r["status"] == "HOLDS" else "FAILS", "margin": wst["slack"], "first_failure": None if not ff else f'{ff["id"]}@{ff["date"]}', "terminal": wst["aggregate_end"]}
    res = PR.analyse(qs, ev, max_questions=MAX_QUESTIONS, max_assignments=max_evals)
    res["consequences"] = {q["id"]: consequence(q, res) for q in res["questions"]}
    res["interactions"] = interactions(res, engine_status=engine); res["untested_interactions"] = not res["complete"]; res["condition"] = {"op": op, "threshold": str(threshold)}; res["cap"] = max_evals
    return res


def consequence(q: dict, res: dict) -> dict:
    c = q["category"]
    if c == "CAN_CHANGE_RESULT":
        kind = "CHANGES_ONLY_TOGETHER" if (q.get("interaction") or {}).get("joint_only") else ("CHANGES_CONDITION" if q.get("changes_status", True) and "status" in q.get("reason", "") else "CHANGES_FIRST_MISSED_PAYMENT")
    elif c == "MARGIN_ONLY":
        kind = "CHANGES_ENDPOINT_ONLY"
    elif c == "NO_MODELED_EFFECT":
        kind = "IRRELEVANT_WITHIN_TESTED"
    elif c == "STRUCTURAL_BLOCKER":
        kind = "BLOCKED"
    else:
        kind = "UNTESTED"
    return {"kind": kind, "reason": q.get("reason"), "witness": q.get("witness"), "domain": {"tested": res["assignments_tested"], "total": res["assignments_total"]}}


BINARY_STATUSES = ("HOLDS", "FAILS")


def interactions(res: dict, *, engine_status: dict | None = None) -> list:
    """Pairs of questions where neither change alone reverses the outcome and both together do (in either direction: rescue or failure). A bounded
    check over the declared alternatives. R03-44 yz (IR44-S2-13): the rows are binary (anything not HOLDS is FAILS); a direction is stated only
    when the engine's own status of all four rows is HOLDS or FAILS proper (an allow-list); otherwise it is NOT_DETERMINED (e.g. a pair that
    only makes the result depend on the same-day order). `engine_status` maps an assignment to paycal's status; without it the rows' own
    status is taken as stated."""
    rows = res["rows"]; base = res["base"]; out = []
    if not rows or not base or base.get("refused"):
        return out
    by = {tuple(sorted(r["assignment"].items())): r for r in rows}
    ids = sorted(rows[0]["assignment"]); asis = {i: "asis" for i in ids}
    if any(tuple(sorted(asis.items())) not in by for _ in [0]):
        return out
    for a, b in itertools.combinations(ids, 2):
        alts_a = sorted({r["assignment"][a] for r in rows if r["assignment"][a] != "asis"}); alts_b = sorted({r["assignment"][b] for r in rows if r["assignment"][b] != "asis"})
        for x, y in itertools.product(alts_a, alts_b):
            one = dict(asis, **{a: x}); two = dict(asis, **{b: y}); both = dict(asis, **{a: x, b: y}); g = lambda m: by.get(tuple(sorted(m.items())))
            r0, r1, r2, r3 = g(asis), g(one), g(two), g(both)
            # R03-44 yf (§15): either direction — two answers that rescue the result only together, or two adverse answers that break it only together
            if all((r0, r1, r2, r3)) and r0["status"] == r1["status"] == r2["status"] != r3["status"]:
                es = [(engine_status or {}).get(tuple(sorted(r_["assignment"].items())), None if engine_status is not None else r_["status"]) for r_ in (r0, r1, r2, r3)]
                dirn = ("BREAKS_ONLY_TOGETHER" if r0["status"] == "HOLDS" else "RESCUES_ONLY_TOGETHER") if all(x_ in BINARY_STATUSES for x_ in es) else "NOT_DETERMINED"
                out.append({"tasks": [a, b], "alternatives": [x, y], "base_margin": r0["margin"], "a_alone": r1["margin"], "b_alone": r2["margin"], "both": r3["margin"],
                            "direction": dirn})   # R03-44 lead (IR44-S1-07): declared; older saves lack it and are rescue-only
    return out


@_by_calendar
def minimal_sets(cal: dict, options: list, *, op=">=", threshold="0", max_evals: int = 256, apply=None, feasible=None, target: str | None = None) -> dict:
    """R2: among an explicitly listed set of recovery alternatives, the smallest selections that meet the condition, with ties, and how much of the search ran. Not a financing plan.
    R03-14: `apply(cal, combo)` builds the tested calendar (default: each option's item changes); `feasible(combo)` returns a reason when the options cannot happen together (that row is
    kept as INFEASIBLE and never counts as working); `target` names one payment: a set meets it when that payment has no shortfall, and the whole-horizon result is reported beside it."""
    n = len(options); total = 2 ** n; rows = []; evaluated = 0; stopped = False; infeasible = 0
    for size in range(0, n + 1):
        for combo in itertools.combinations(options, size):
            if evaluated >= max_evals:
                stopped = True; break
            why = feasible(list(combo)) if feasible else None
            if why:
                rows.append({"set": [o["id"] for o in combo], "size": size, "status": "INFEASIBLE", "reason": why, "slack": None, "meets": False}); infeasible += 1; continue
            if apply is not None:
                c = apply(cal, list(combo))
            else:
                c = cal
                for o in combo:
                    c = _apply(c, o["changes"])
            r = PC.run(c, op=op, threshold=threshold); evaluated += 1
            row = {"set": [o["id"] for o in combo], "size": size, "status": r["status"], "slack": r["worst"]["slack"], "first_failure": r["worst"]["first_failure"]}
            if target:
                from v9.delta import cashtrace as CT
                per_order = [next((x for x in CT._simulate(r["ledger"], o_, frozenset(), {})["rows"] if x["id"] == target), None) for o_ in r["orders_tested"]]
                trow = per_order[0]
                row["target_met"] = all(t_ is not None and "shortfall" not in t_ for t_ in per_order)
                row["target_shortfall"] = (trow or {}).get("shortfall"); row["horizon"] = r["status"]; row["meets"] = row["target_met"]
            else:
                row["meets"] = r["status"] == "HOLDS"
            rows.append(row)
        if stopped:
            break
    holds = [r for r in rows if r["meets"]]; smallest = min((r["size"] for r in holds), default=None)
    sets = [r["set"] for r in holds if r["size"] == smallest] if holds else []
    claim = "MINIMAL_AMONG_TESTED" if not stopped else "SMALLEST_FOUND_SEARCH_INCOMPLETE"
    whole = {tuple(r["set"]): r.get("horizon", r["status"]) for r in holds if r["size"] == smallest}
    return {"evaluated": evaluated, "infeasible": infeasible, "total_sets": total, "complete": not stopped, "smallest_size": smallest, "smallest_sets": sets, "ties": len(sets) > 1, "claim": claim,
            "smallest_sets_horizon": [{"set": list(k), "whole_horizon": v, "restores_whole_horizon": v == "HOLDS"} for k, v in whole.items()],
            "statement": "over the listed alternatives only; not a global optimal financing plan", "rows": rows}


def save(desk, plan: dict, *, parent: dict | None = None, name: str = "Work plan") -> dict:
    return R.ResearchStore(desk.root).save("WORKPLAN", plan, parent=parent, name=name)


FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def neutralize(v) -> str:
    """CSV has no typed cells: the only protection is a leading apostrophe on text a spreadsheet would read as a formula (also after
    leading whitespace), with control and invisible characters made visible (R03-17a). The stored value is never altered."""
    from v9.delta.textsafe import reveal
    s = reveal("" if v is None else str(v))
    return "'" + s if s.lstrip(" \u00a0\t").startswith(FORMULA_START) or s.startswith(("\t", "\r")) else s


def to_csv(plan: dict, *, project_id: str = "") -> bytes:
    """A private checklist. Text that a spreadsheet would read as a formula gets a leading apostrophe in this file only; the stored note is not altered."""
    cols = ["project", "task", "field", "document_needed", "affects", "boundary", "status", "note", "candidate_source", "purpose", "consequence", "unresolved_reason"]
    out = io.StringIO(); wr = csv.writer(out); wr.writerow(cols); ev = plan.get("evaluation") or {}; cons = ev.get("consequences") or {}
    for t in plan["tasks"]:
        c = cons.get(t["id"]) or {}
        wr.writerow([neutralize(x) for x in (project_id, t["id"], t["field"], t["document"], t["affects"], t["boundary"], t["status"], t["note"], t["candidate"], t["purpose"], c.get("kind", "UNTESTED"), c.get("reason") or "")])
    return out.getvalue().encode("utf-8")


def to_json(plan: dict, project_id: str = "") -> bytes:
    import json
    return (json.dumps({"project": project_id, "tasks": plan["tasks"], "evaluation_summary": {k: (plan.get("evaluation") or {}).get(k) for k in ("assignments_tested", "assignments_total", "complete", "statement", "interactions", "consequences", "condition", "cap")}, "note": "private checklist; nothing is sent anywhere"}, indent=1, ensure_ascii=False, default=str) + "\n").encode("utf-8")
