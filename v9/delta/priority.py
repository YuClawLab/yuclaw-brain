"""Evidence priority over explicit alternatives (V10 R03-11 W4). "Which unanswered question should I research next, and what
difference could its answer make?" — answered only over typed alternatives already recorded, by exact evaluation.

Rules: no probabilities, no expected value of information, no single importance score. At most 4 questions and 64 joint
assignments (excluded alternatives are listed). A question is placed in one transparent category:
  STRUCTURAL_BLOCKER   a valid computation is prevented (incompatible unit, incomparable horizon, unsupported policy, a candidate
                       not public by the cutoff, or a candidate the engine refuses). Never ranked as a small financial delta;
  CAN_CHANGE_RESULT    within the declared alternatives, changing it (others held fixed) can change the condition status or
                       the earliest failed payment;
  MARGIN_ONLY          it can change a same-unit margin but not the status or the earliest failure;
  NO_MODELED_EFFECT    it changes nothing the model computes in this domain;
  NOT_ANALYSED         no alternatives are recorded: it stays unknown; nothing is invented.
Every placement carries the witness pair behind it. Questions in the same category stay tied unless a declared deterministic
secondary criterion separates them. Reordering the enumeration cannot change any placement."""
from __future__ import annotations

import copy
import itertools
from decimal import Decimal as D

from v9.delta import source_chrono as SC, stress as S, thesis as T, workspace as w
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.evidence-priority/1"
MAX_QUESTIONS, MAX_ASSIGNMENTS = 4, 64
CATEGORIES = ("STRUCTURAL_BLOCKER", "CAN_CHANGE_RESULT", "MARGIN_ONLY", "NO_MODELED_EFFECT", "NOT_ANALYSED")
QKINDS = ("MISSING_DISCLOSURE", "AMBIGUOUS_INTERPRETATION", "CONTRADICTORY_SOURCES", "MISSING_LOCATION", "OWNER_POLICY_CHOICE")
HOLDS, FAILS = "HOLDS", "FAILS"


def _key(assignment: dict) -> str:
    return ",".join(f"{q}={assignment[q]}" for q in sorted(assignment))


def _blockers(q: dict, ctx: dict) -> list[dict]:
    """Candidate-level structural problems; each names the candidate so the reason can be inspected."""
    out = []; cands = q.get("candidates", [])
    units = {c.get("unit") for c in cands if c.get("unit")}
    if len(units) > 1:
        out.append({"kind": "INCOMPATIBLE_UNITS", "detail": f"candidates use different units: {sorted(units)}"})
    for c in cands:
        if c.get("unit") and ctx.get("unit") and c["unit"] != ctx["unit"]:
            out.append({"kind": "INCOMPATIBLE_UNIT", "candidate": c["id"], "detail": f"{c['unit']} vs the analysis unit {ctx['unit']}"})
        if c.get("horizon") and ctx.get("horizon") and c["horizon"] != ctx["horizon"]:
            out.append({"kind": "INCOMPARABLE_HORIZON", "candidate": c["id"], "detail": f"{c['horizon']} vs {ctx['horizon']}"})
        if c.get("policy") and c["policy"] != ctx.get("policy", "NO_NEW_FINANCING_INFLOWS"):
            out.append({"kind": "UNSUPPORTED_POLICY", "candidate": c["id"], "detail": f"{c['policy']} is not a supported financing policy"})
        if c.get("available_at") and ctx.get("cutoff"):
            # R03-45 zf (ZF-D01): instants, not text order. '2026-12-31T20:00:00-05:00' (01:00Z the next day) read as before a 31 Dec cutoff
            # and was used; '2027-01-01T01:00:00+05:00' (20:00Z on the 31st) read as after it; a bare date or a minute-precision time that
            # only overlaps an instant cutoff (12:00 vs 12:00:30) was used as available. One reading: source_chrono.eligibility on the cutoff
            # as the case gives it (a bare-date cutoff = its whole UTC day; the date-only CHRONO-03 reading is unchanged).
            st_ = SC.eligibility(cutoff=str(ctx.get("cutoff_as_given") or ctx["cutoff"]), published=str(c["available_at"]))["state"]
            if st_ == "NOT_YET_PUBLIC":
                out.append({"kind": "CHRONOLOGY", "candidate": c["id"], "detail": f"available {c['available_at']} is after the cutoff {ctx['cutoff']}"})
            elif st_ != "ELIGIBLE":
                out.append({"kind": "CHRONOLOGY", "candidate": c["id"], "detail": f"available {c['available_at']} is not established at or before the cutoff {ctx.get('cutoff_as_given') or ctx['cutoff']} (the recorded times overlap or cannot be read)"})
    return out


def analyse(questions: list, evaluate, *, ctx: dict | None = None, exclusions: list | None = None, max_questions: int = MAX_QUESTIONS, max_assignments: int = MAX_ASSIGNMENTS) -> dict:
    """evaluate(assignment: {qid: cand_id}) -> {status, margin (Decimal-string), first_failure, terminal} or raises DeltaRefusal.
    `assignment` holds every included question exactly once; an empty dict evaluates the record's current assumptions."""
    ctx = ctx or {}; exclusions = exclusions or []
    qs = sorted(questions, key=lambda q: q["id"]); excluded_q = [q["id"] for q in qs[max_questions:]]; qs = qs[:max_questions]
    table = {}; blocked = {}; refused_at = {}
    for q in qs:
        if not q.get("candidates"):
            table[q["id"]] = {"id": q["id"], "category": "NOT_ANALYSED", "reason": "no alternatives are recorded for this question; it stays unknown and no value is invented", "witness": None, "blockers": []}
        else:
            bl = _blockers(q, ctx)
            if bl:
                blocked[q["id"]] = bl
    active = [q for q in qs if q.get("candidates") and q["id"] not in blocked]
    cand_ids = {q["id"]: sorted(c["id"] for c in q["candidates"]) for q in active}; total = 1
    for v in cand_ids.values():
        total *= len(v)
    excl_alts = []; n_alts = {k: len(v) for k, v in cand_ids.items()}
    while total > max_assignments:                              # drop deterministic trailing alternatives until within the cap (listed, never silently)
        biggest = max(sorted(cand_ids), key=lambda k: len(cand_ids[k]))
        excl_alts.append({"question": biggest, "alternative": cand_ids[biggest].pop(), "reason": f"limit of {max_assignments} joint assignments"})
        total = 1
        for v in cand_ids.values():
            total *= len(v)
    rows = {}
    for combo in itertools.product(*[cand_ids[q["id"]] for q in active]) if active else [()]:
        asg = {q["id"]: c for q, c in zip(active, combo)}; k = _key(asg)
        rule = next((ex["rule"] for ex in exclusions if all(asg.get(a) == b for a, b in ex["when"].items())), None)
        if rule:
            rows[k] = {"assignment": asg, "excluded": True, "rule": rule}; continue
        try:
            r = evaluate(asg)
            rows[k] = {"assignment": asg, "excluded": False, **{f: r.get(f) for f in ("status", "margin", "first_failure", "terminal")}}
        except DeltaRefusal as exc:
            rows[k] = {"assignment": asg, "excluded": False, "refused": True, "reason": f"{exc.code}: {exc}"}
            for q in active:
                refused_at.setdefault(q["id"], []).append(k)
    base = None
    try:
        b = evaluate({})
        base = {f: b.get(f) for f in ("status", "margin", "first_failure", "terminal")}
    except DeltaRefusal as exc:
        base = {"refused": True, "reason": str(exc)}
    current = {q["id"]: next((c["id"] for c in q["candidates"] if c.get("current")), None) for q in active}
    done = {k: r for k, r in rows.items() if not r.get("excluded") and not r.get("refused")}
    if refused_at and not done:
        for q in active:
            blocked.setdefault(q["id"], [{"kind": "ENGINE_REFUSED", "detail": next((r["reason"] for r in rows.values() if r.get("refused")), "")}])
    results = []
    for q in qs:
        if q["id"] in table:
            results.append(_row(q, table[q["id"]])); continue
        if q["id"] in blocked:
            results.append(_row(q, {"id": q["id"], "category": "STRUCTURAL_BLOCKER", "reason": "; ".join(b_["kind"] + (f" ({b_['candidate']})" if b_.get("candidate") else "") + ": " + b_["detail"] for b_ in blocked[q["id"]]), "blockers": blocked[q["id"]], "witness": None})); continue
        results.append(_row(q, _classify(q["id"], [c for c in cand_ids[q["id"]]], [q_["id"] for q_ in active], done, base, current)))
    order = {c: i for i, c in enumerate(CATEGORIES)}
    results.sort(key=lambda r: (order[r["category"]], r["id"]))
    for i, r in enumerate(results):
        r["rank"] = 1 + order[r["category"]] if r["category"] != "NOT_ANALYSED" else None
        r["tied_with"] = [x["id"] for x in results if x is not r and x["category"] == r["category"]]
    passing = sum(1 for r in done.values() if r["status"] == HOLDS); complete = not excl_alts and not excluded_q and not refused_at
    out = {"schema": SCHEMA, "questions": results, "assignments_tested": len(done), "assignments_total": total, "assignments_passing": passing, "counts_not_probability": True, "excluded_questions": excluded_q, "excluded_alternatives": excl_alts,
           "excluded_combinations": [r for r in rows.values() if r.get("excluded")], "refused_assignments": [r for r in rows.values() if r.get("refused")], "unavailable": [r["id"] for r in results if r["category"] == "NOT_ANALYSED"], "complete": complete,
           "base": base, "rows": sorted(done.values(), key=lambda r: _key(r["assignment"])), "limits": {"max_questions": max_questions, "max_assignments": max_assignments},
           "ordering": "category order, then ties. No universal score across conditions or currencies.", "statement": f"{passing} of {len(done)} tested assignments pass. A count over a finite list is not a probability.",
           "scope": "exhaustive only over the tested assignments listed; nothing is claimed about any other value"}
    out["analysis_digest"] = w.digest({k: out[k] for k in ("questions", "rows", "assignments_tested", "assignments_total", "excluded_questions", "excluded_alternatives", "base")})
    return out


def _row(q: dict, placement: dict) -> dict:
    return {"id": q["id"], "text": q.get("text"), "kind": q.get("kind"), "kind_basis": q.get("kind_basis"), "candidates": sorted(({k: c.get(k) for k in ("id", "label", "current", "unit", "available_at", "sources")} for c in q.get("candidates", [])), key=lambda c: str(c["id"])), "dependency": q.get("depends"), "domain": sorted(str(c.get("id")) for c in q.get("candidates", [])),
            "next_source": q.get("next_source"), "matter": q.get("matter"), **placement}


def _classify(qid, values, active_ids, done, base, current) -> dict:
    others = [q for q in active_ids if q != qid]; status_w = None; first_w = None; margin_w = None; terminal_only = True; any_margin = False; n_pairs = 0; later_with_failure = True
    groups = {}
    for k, r in done.items():
        groups.setdefault(tuple(r["assignment"][o] for o in others), {})[r["assignment"][qid]] = r
    for g in sorted(groups):
        for a_, b_ in itertools.combinations(sorted(groups[g]), 2):
            n_pairs += 1; ra, rb = groups[g][a_], groups[g][b_]
            if ra["status"] != rb["status"] and status_w is None:
                status_w = (ra, rb)
            if ra["first_failure"] != rb["first_failure"] and first_w is None:
                first_w = (ra, rb)
            ma, mb = ra.get("margin"), rb.get("margin"); tb = ra.get("terminal"), rb.get("terminal")
            if ma is not None and mb is not None and w.num(ma) != w.num(mb):
                any_margin = True; terminal_only = False
                if margin_w is None:
                    margin_w = (ra, rb)
            if tb[0] is not None and tb[1] is not None and w.num(tb[0]) != w.num(tb[1]):
                if ma is None or mb is None or w.num(ma) == w.num(mb):
                    any_margin = any_margin or True
                    if margin_w is None:
                        margin_w = (ra, rb)
                    if not (ra["first_failure"] and ra["first_failure"] == rb["first_failure"]):
                        later_with_failure = False
    # one-at-a-time from the current reading
    one_flips = None
    if current.get(qid) is not None and all(current.get(o) is not None for o in others):
        base_k = {**{o: current[o] for o in others}, qid: current[qid]}; base_r = next((r for r in done.values() if r["assignment"] == base_k), None)
        if base_r:
            one_flips = any(groups.get(tuple(current[o] for o in others), {}).get(v, {}).get("status") not in (None, base_r["status"]) for v in values)
    witness = lambda p: None if p is None else {"a": {"assignment": p[0]["assignment"], "status": p[0]["status"], "margin": p[0].get("margin"), "first_failure": p[0].get("first_failure")},
                                                "b": {"assignment": p[1]["assignment"], "status": p[1]["status"], "margin": p[1].get("margin"), "first_failure": p[1].get("first_failure")}}
    if status_w or first_w:
        base_flips = one_flips
        interaction = bool(status_w) and one_flips is False
        return {"id": qid, "category": "CAN_CHANGE_RESULT", "reason": ("changing this answer changes the condition status" if status_w else "changing this answer changes the earliest failed payment"), "witness": witness(status_w or first_w), "changes_status": bool(status_w), "changes_earliest_failure": bool(first_w),
                "interaction": {"joint_only": interaction, "one_at_a_time_status_change": one_flips}, "blockers": [], "pairs_compared": n_pairs}
    if any_margin:
        exp = "MARGIN_ONLY" if not terminal_only else ("TERMINAL_ONLY_CANNOT_CURE_EARLIER_FAILURE" if later_with_failure else "END_BALANCE_ONLY")
        reason = {"TERMINAL_ONLY_CANNOT_CURE_EARLIER_FAILURE": "it moves the end balance but cannot repair an earlier failed payment", "END_BALANCE_ONLY": "it moves the end balance; the tightest tested point does not change", "MARGIN_ONLY": "it moves a margin but not the status or the earliest failure"}[exp]
        return {"id": qid, "category": "MARGIN_ONLY", "reason": reason, "explanation": exp, "witness": witness(margin_w), "blockers": [], "pairs_compared": n_pairs}
    return {"id": qid, "category": "NO_MODELED_EFFECT", "reason": "its alternatives produce identical modeled values in this domain", "explanation": "DESCRIPTION_ONLY", "witness": None, "blockers": [], "pairs_compared": n_pairs}


# ---------------------------------------------------------------- a real thesis
def questions_from_spec(spec: dict, case: dict, *, kinds: dict | None = None, overlay: dict | None = None, thesis_id: str | None = None) -> list[dict]:
    """Open questions of one thesis version. Candidates are those recorded in the spec; nothing is added."""
    out = []; base_a = T.engine_assumptions(spec); kinds = kinds or {}; overlay = overlay or {}; cutoff = _cut(case)
    for u in spec.get("unknowns", []):
        if u.get("status") == "RESOLVED":
            continue
        cands = []
        for i, c in enumerate(u.get("candidates", [])):
            try:
                a = base_a
                for ch in c["changes"]:
                    a = T.apply_change(a, ch)
                is_current = T.canonical(a) == T.canonical(base_a)
            except DeltaRefusal:
                is_current = False
            lb = c["label"] if isinstance(c["label"], str) else c["label"].get("en", str(i))
            cands.append({"id": f"r{i}", "label": c["label"], "changes": c["changes"], "current": is_current, "available_at": c.get("available_at"), "sources": c.get("sources") or c.get("source"), "unit": c.get("unit")})
            _ = lb
        ov = overlay.get(f"{thesis_id}:{u['id']}", {}) if thesis_id else {}
        declared = kinds.get(u["id"])
        kind = declared or ("OWNER_POLICY_CHOICE" if u.get("question_kind") == "OWNER_POLICY_CHOICE" else ("MISSING_DISCLOSURE" if not cands else ("AMBIGUOUS_INTERPRETATION" if ov.get("group") != "SOURCE_RESEARCH" else "MISSING_DISCLOSURE")))
        if kind not in QKINDS:
            raise DeltaRefusal("PRIORITY_INPUT", f"{u['id']}: unknown question kind {kind!r}")
        paths = sorted({p for c in cands for ch in c.get("changes", []) for p in ch.get("paths", [])})
        out.append({"id": u["id"], "text": u.get("question"), "kind": kind, "kind_basis": "DECLARED" if declared else "DERIVED_FROM_THE_RECORD", "candidates": cands, "depends": {"engine_inputs": paths, "affects": u.get("affects")}, "matter": {"entity": spec["entity"], "uid": u["id"]},
                    "next_source": {"needed": u.get("question"), "entity": spec["entity"], "metric": u.get("affects"), "period": sorted({p.split(".")[1] for p in paths if "." in p}), "source_class": u.get("source_to_seek"), "relevant_answer": u.get("resolves_when")}})
    return out


def _cut(case) -> str:
    c = str(case.get("information_cutoff") or case.get("as_of") or "")
    return c + "T23:59:59Z" if len(c) == 10 else c


def thesis_evaluator(spec: dict, case: dict, questions: list):
    base_a = T.engine_assumptions(spec); by = {q["id"]: {c["id"]: c for c in q["candidates"]} for q in questions}

    def ev(asg: dict) -> dict:
        a = base_a
        for qid, cid in asg.items():
            for ch in by[qid][cid]["changes"]:
                a = T.apply_change(a, ch)
        r = T.evaluate(spec, case, a); sm = S.summary(spec, case, r, a)
        first = (sm.get("first_failure") or {})
        return {"status": r["status"], "margin": (sm.get("min_any") or {}).get("margin"), "first_failure": first.get("id") or first.get("period"), "terminal": (sm.get("terminal") or {}).get("margin")}
    return ev


def analyse_thesis(spec: dict, case: dict, *, thesis_id: str, version: int, kinds: dict | None = None, overlay: dict | None = None, domain: dict | None = None, exclusions: list | None = None) -> dict:
    """Analysis pinned to one thesis version and engine. A declared domain unit, horizon or policy that disagrees is refused here."""
    T.validate(spec, case)
    if domain:
        if domain.get("unit") and domain["unit"] != spec["unit"]:
            raise DeltaRefusal("PRIORITY_MIXED_UNITS", f"the domain is in {domain['unit']} but this thesis is in {spec['unit']}: the alternatives cannot be compared")
        if domain.get("horizon") and domain["horizon"] != [spec["from"], spec["through"]]:
            raise DeltaRefusal("PRIORITY_HORIZON", f"the domain horizon {domain['horizon']} differs from this thesis {[spec['from'], spec['through']]}: not comparable")
        if domain.get("policy") and domain["policy"] != spec["financing_policy"]:
            raise DeltaRefusal("PRIORITY_POLICY", f"{domain['policy']} is not the supported financing policy of this thesis")
    qs = questions_from_spec(spec, case, kinds=kinds, overlay=overlay, thesis_id=thesis_id)
    if not qs:
        raise DeltaRefusal("PRIORITY_EMPTY", "this thesis has no open questions to analyse")
    out = analyse(qs, thesis_evaluator(spec, case, qs), ctx={"unit": spec["unit"], "horizon": f'{spec["from"]}..{spec["through"]}', "policy": spec["financing_policy"], "cutoff": _cut(case), "cutoff_as_given": str(case.get("information_cutoff") or case.get("as_of") or "")}, exclusions=exclusions)
    out["thesis"] = {"id": thesis_id, "version": version, "spec_digest": spec["spec_digest"], "case_digest": spec["case"]["digest"], "entity": spec["entity"], "unit": spec["unit"], "condition": {k: spec[k] for k in ("operator", "threshold", "from", "through")}}
    out["engine"] = {"thesis": T.SPEC_SCHEMA, "result": T.RESULT_SCHEMA, "stress": S.STRESS_SCHEMA, "priority": SCHEMA}
    return out


def from_current(spec: dict, case: dict, analysis: dict) -> dict:
    """R03-45 zf (order s23, ZF-D03): what each recorded answer does ALONE from the current record (every other input as recorded now),
    with the current value of each input it changes. Read-time only: never stored, never part of analysis_digest. The witness pair of
    the analysis may sit in another corner of the tested grid (a fee of 5 shown at release 0: -110 to -115); this is the reading at the
    customer's own base (+30 to +25). Empty when the analysis is pinned to another thesis version."""
    t = analysis.get("thesis") or {}
    if not t or t.get("spec_digest") != spec.get("spec_digest"):
        return {}
    qs = questions_from_spec(spec, case); ev = thesis_evaluator(spec, case, qs); base_a = T.engine_assumptions(spec)
    try:
        base = ev({})
    except DeltaRefusal:
        return {}
    shown = {q["id"] for q in analysis.get("questions", []) if q.get("category") in ("CAN_CHANGE_RESULT", "MARGIN_ONLY", "NO_MODELED_EFFECT")}
    out = {"base": {"status": base["status"], "margin": base.get("margin")}, "questions": {}}
    for q in qs:
        if q["id"] not in shown:
            continue
        rows = []
        for c in sorted(q["candidates"], key=lambda c_: c_["id"]):
            try:
                r = ev({q["id"]: c["id"]})
            except DeltaRefusal as exc:
                rows.append({"candidate": c["id"], "label": c["label"], "refused": exc.code}); continue
            m, bm = r.get("margin"), base.get("margin")
            delta = str(w.num(m) - w.num(bm)) if m is not None and bm is not None else None
            rows.append({"candidate": c["id"], "label": c["label"], "status": r["status"], "margin": m, "delta": delta, "current": bool(c.get("current")), "reverses": r["status"] != base["status"]})
        paths = (q.get("depends") or {}).get("engine_inputs") or []
        out["questions"][q["id"]] = {"current_values": [{"path": p_, "value": T._get(base_a, p_)} for p_ in paths], "alone": rows,
                                     "any_alone_reverses": any(r_.get("reverses") for r_ in rows)}
    return out


def replay(spec, case, blob, overlay: dict | None = None) -> dict:
    """`overlay`: the review overlay the draft is read against (R03-45 lead, ZG-D14: the local page passes the workspace's current overlay,
    as saving does; without it a draft saved under an overlay that re-groups a question never reproduced). A package recipient has none."""
    t = blob["thesis"]
    if spec["spec_digest"] != t["spec_digest"]:
        return {"status": "STALE", "reason": "this analysis is pinned to another thesis version; open the current version and analyse it separately"}
    again = analyse_thesis(spec, case, thesis_id=t["id"], version=t["version"], kinds=blob.get("declared_kinds"), overlay=overlay)
    if again["analysis_digest"] == blob["analysis_digest"]:
        return {"status": "REPRODUCED", "analysis_digest": again["analysis_digest"]}
    return {"status": "NOT_REPRODUCED", "analysis_digest": again["analysis_digest"], "differences": differences(blob, again)}


def differences(saved: dict, again: dict) -> list:
    """R03-45 zg (ZG-D01): which questions read differently now than when the draft was saved (derived at reading; never saved).
    A question is listed when its category, its kind (R03-45 lead, ZG-D14), its blockers or its reason changed; one missing on either side is listed with None."""
    read = lambda q: None if q is None else {"category": q.get("category"), "kind": q.get("kind"), "blockers": [{k: b.get(k) for k in ("kind", "candidate", "detail")} for b in (q.get("blockers") or [])], "reason": q.get("reason")}  # noqa: E731
    now = {q["id"]: q for q in again.get("questions") or []}; was = {q["id"]: q for q in saved.get("questions") or []}
    out = []
    for qid in list(was) + [k for k in now if k not in was]:
        a, b = read(was.get(qid)), read(now.get(qid))
        if a != b:
            q = was.get(qid) or now.get(qid)
            out.append({"id": qid, "text": q.get("text"), "saved": a, "now": b})
    return out


# ---------------------------------------------------------------- fictional fixtures (arithmetic only; no company)
def fixture_interaction():
    qx = {"id": "x", "text": "value of x", "kind": "AMBIGUOUS_INTERPRETATION", "kind_basis": "DECLARED", "candidates": [{"id": "60", "label": "60", "value": "60", "current": True}, {"id": "80", "label": "80", "value": "80"}], "depends": {"model": "margin = x + y − 100"}}
    qy = {"id": "y", "text": "value of y", "kind": "AMBIGUOUS_INTERPRETATION", "kind_basis": "DECLARED", "candidates": [{"id": "10", "label": "10", "value": "10", "current": True}, {"id": "30", "label": "30", "value": "30"}], "depends": {"model": "margin = x + y − 100"}}
    vals = {"x": {"60": 60, "80": 80}, "y": {"10": 10, "30": 30}}

    def ev(asg):
        if not asg:
            asg = {"x": "60", "y": "10"}
        m = D(vals["x"][asg["x"]]) + D(vals["y"][asg["y"]]) - D(100)
        return {"status": HOLDS if m >= 0 else FAILS, "margin": str(m), "first_failure": None if m >= 0 else "the single test", "terminal": str(m)}
    return [qx, qy], ev


def fixture_effects():
    """Fictional two-period model: terminal question moves period 2 only; the first period already fails; description-only keeps values."""
    q_term = {"id": "terminal", "text": "later inflow", "kind": "MISSING_DISCLOSURE", "kind_basis": "DECLARED", "candidates": [{"id": "low", "label": "low", "current": True}, {"id": "high", "label": "high"}], "depends": {"model": "period 2 only"}}
    q_desc = {"id": "describe", "text": "how the source describes it", "kind": "MISSING_LOCATION", "kind_basis": "DECLARED", "candidates": [{"id": "a", "label": "wording A", "current": True}, {"id": "b", "label": "wording B"}], "depends": {"model": "none"}}
    q_block = {"id": "units", "text": "a value in another currency", "kind": "CONTRADICTORY_SOURCES", "kind_basis": "DECLARED", "candidates": [{"id": "usd", "label": "USD", "unit": "USD millions"}, {"id": "eur", "label": "EUR", "unit": "EUR millions"}], "depends": {"model": "not combinable"}}
    q_none = {"id": "absent", "text": "nothing recorded yet", "kind": "MISSING_DISCLOSURE", "kind_basis": "DECLARED", "candidates": [], "depends": {"model": "unknown"}}

    def ev(asg):
        p1 = D(-5); inflow = D({"low": 10, "high": 90}.get(asg.get("terminal", "low"), 10)); p2 = p1 + inflow
        status = FAILS if p1 < 0 or p2 < 0 else HOLDS
        return {"status": status, "margin": str(p1), "first_failure": "period 1" if p1 < 0 else None, "terminal": str(p2)}
    return [q_term, q_desc, q_block, q_none], ev
