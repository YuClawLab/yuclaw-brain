"""Version and assumption comparison workbench (V10 R03-10 T3). Uses the thesis engine; it is not a second engine.

compare_versions(A, B) answers "did the answer change because of a new disclosure, a correction, or because the question
changed?" in three steps:
  1. compatibility — entity, currency, unit, condition (template, operator, threshold), financing policy, horizon (from /
     through, period keys) and the derived period intervals must match before any numeric bridge; otherwise the two
     results are shown side by side and the blocking binding is named (a coincidentally equal label is not a basis);
  2. classification — NEW_DISCLOSURE (later information cutoff), CORRECTION (same cutoff, the case differs),
     METHOD_EXTENSION (same cutoff, the method was extended), ASSUMPTION_OR_POLICY (same case, the thesis inputs differ),
     HORIZON_OR_CONDITION (not comparable numerically — the information dimension is reported separately),
     PRESENTATION_ONLY (no computational input differs);
  3. an attribution bridge — engine input groups of B substituted into A one group at a time in a DECLARED order, and
     again in the REVERSE order. Every intermediate is a full engine evaluation (an invalid mix is reported INVALID, never
     forced). Both orders reconcile to the same total; when a group's contribution differs between the orders the bridge
     is ORDER_DEPENDENT and no contribution is presented as a uniquely established effect.
At most 8 groups and the two declared orders; no other permutations are enumerated. Restricted and unrestricted cash,
principal and carrying amounts, undrawn capacity and cash are never merged: the groups follow the engine's own inputs."""
from __future__ import annotations

import copy
from decimal import Decimal as D

from v9.delta import stress as S, thesis as T, workspace as w
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.version-comparison/1"
TOL = D("0.000001")
MAX_GROUPS = 8
# engine input groups: (id, label EN, label FR, thesis-base keys, case keys)
GROUPS = (("opening", "opening cash", "trésorerie d'ouverture", ("opening_usable_cash",), ()),
          ("operating_cash", "operating cash", "trésorerie d'exploitation", ("operating_cash",), ()),
          ("capex", "capital spending", "investissements", ("capex", "capex_override"), ()),
          ("interest", "interest", "intérêts", ("interest_override",), ("interest",)),
          ("principal", "scheduled principal", "principal prévu", ("additional_principal",), ("obligations", "long_obligations")),
          ("distributions", "distributions", "distributions", ("distributions",), ()),
          ("release", "restricted cash, release eligibility and transfers", "trésorerie affectée, déblocage et transferts",
           ("project_release", "transfers", "eligible_project_capex", "release_assumptions", "debt_service_release"), ("accounts", "release_conditions")),
          ("shares", "shares, issuance and conversion", "actions, émissions et conversions", ("issues", "option_exercised", "conversions", "share_issuance"), ("shares",)))
COMPUTATIONAL_CASE = {k for g in GROUPS for k in g[4]} | {"periods", "window_years", "window_choices"}
HORIZON = ("from", "through")
CONDITION = ("template", "operator", "threshold", "financing_policy", "currency", "unit", "entity")


# ---------------------------------------------------------------- the generic algorithm (shared with the fixture)
def substitution_bridge(groups: list, value, order: list) -> dict:
    """value(frozenset of groups taken from B) → Decimal metric (or raises DeltaRefusal for an invalid mix). Returns the
    forward (declared order) and reverse bridges, their totals and whether contributions depend on the order."""
    if len(groups) > MAX_GROUPS:
        raise DeltaRefusal("BRIDGE_LIMIT", f"at most {MAX_GROUPS} input groups")
    if sorted(order) != sorted(groups):
        raise DeltaRefusal("BRIDGE_ORDER", "the declared order must list each group once")
    memo = {}

    def v(sset):
        k = frozenset(sset)
        if k not in memo:
            try:
                memo[k] = {"value": w.num(str(value(k))) if w.full_active() else D(str(value(k))), "valid": True}       # R03-33: exact under spec/3
            except DeltaRefusal as exc:
                memo[k] = {"value": None, "valid": False, "reason": str(exc)}
        return memo[k]

    def run(seq):
        steps = []; taken = set(); prev = v(taken)
        for g in seq:
            taken = taken | {g}; cur = v(taken)
            steps.append({"group": g, "after": None if cur["value"] is None else w.s(cur["value"]), "valid": cur["valid"], "reason": cur.get("reason"),
                          "contribution": w.s(cur["value"] - prev["value"]) if cur["valid"] and prev["valid"] else None})
            prev = cur
        return steps

    start, end = v(set()), v(set(groups))
    if not start["valid"] or not end["valid"]:
        raise DeltaRefusal("BRIDGE_ENDPOINT", "one of the compared versions does not evaluate: " + (start.get("reason") or end.get("reason") or ""))
    fwd, rev = run(order), run(list(reversed(order)))
    total = end["value"] - start["value"]
    ok = lambda st: all(s_["valid"] for s_ in st)
    P_, tol = (w.num, 0) if w.full_active() else (D, TOL)                       # R03-33: spec/3 bridges reconcile exactly (no tolerance)
    recon = lambda st: ok(st) and abs(sum((P_(s_["contribution"]) for s_ in st), P_(0)) - total) <= tol
    by = lambda st: {s_["group"]: s_["contribution"] for s_ in st}
    dep = ok(fwd) and ok(rev) and any(abs(P_(by(fwd)[g]) - P_(by(rev)[g])) > tol for g in groups)
    return {"start": w.s(start["value"]), "end": w.s(end["value"]), "total": w.s(total), "order": list(order), "forward": fwd, "reverse": rev,
            "reconciles": {"forward": recon(fwd), "reverse": recon(rev)},
            "status": "INCOMPLETE_INVALID_INTERMEDIATE" if not (ok(fwd) and ok(rev)) else ("ORDER_DEPENDENT" if dep else "ORDER_INDEPENDENT"),
            "statement": ("Contributions depend on the substitution order: each order's numbers are one valid decomposition, neither is a uniquely established effect." if dep else
                          "Both declared orders give the same contributions for every group (within tolerance) — still a decomposition of this model's inputs, not a causal claim.")}


# ---------------------------------------------------------------- real thesis versions
def _metric(spec, case):
    a = T.engine_assumptions(spec); ev = T.evaluate(spec, case, a); sm = S.summary(spec, case, ev, a)
    return ev, sm


def _period_keys(spec, case):
    return [p["period"] for p in T.evaluate(spec, case, T.engine_assumptions(spec))["periods"] if not p.get("checkpoint")]


def compatibility(sa, ca, sb, cb) -> dict:
    why = [f"{k}: {sa.get(k)!r} → {sb.get(k)!r}" for k in CONDITION if str(sa.get(k)) != str(sb.get(k))]
    if T.contract_of(sa) != T.contract_of(sb) and (T.spec_full(sa) or T.spec_full(sb)):     # R03-33: no arithmetic across calculation contracts
        why.append(f"calculation contract: {T.contract_of(sa)} → {T.contract_of(sb)}")
    hz = [f"{k}: {sa.get(k)} → {sb.get(k)}" for k in HORIZON if sa.get(k) != sb.get(k)]
    try:
        ka, kb = _period_keys(sa, ca), _period_keys(sb, cb)
    except DeltaRefusal as exc:
        return {"comparable": False, "blocking": [f"a version does not evaluate: {exc}"], "kind": "UNSUPPORTED"}
    if ka != kb:
        hz.append(f"period keys {ka} → {kb}")
    else:
        from v9.delta import xlupdate as X
        try:
            ia, ib = X.period_identity(sa, ca, ka), X.period_identity(sb, cb, kb)
            hz += [d_ for d_ in X.identity_differences(ia, ib) if not d_.startswith(("entity", "currency", "unit", "scenario"))]
        except Exception:                                                 # noqa: BLE001 — intervals not derivable: keys only
            pass
    blocking = why + hz
    return {"comparable": not blocking, "blocking": blocking, "kind": "HORIZON_OR_CONDITION" if blocking else None, "period_keys": [ka, kb]}


def classify(sa, ca, sb, cb, comp) -> dict:
    cut = lambda c: str(c.get("information_cutoff") or c.get("as_of") or "")
    case_diff = sorted(k for k in set(ca) | set(cb) if k in COMPUTATIONAL_CASE and ca.get(k) != cb.get(k))
    base_diff = sorted(k for k in set(sa["base"]) | set(sb["base"]) if sa["base"].get(k) != sb["base"].get(k))
    meta_diff = sorted(k for k in set(ca) | set(cb) if k not in COMPUTATIONAL_CASE and ca.get(k) != cb.get(k))
    rk = str((cb.get("revision") or {}).get("kind") or "")
    if not comp["comparable"]:
        kind = "HORIZON_OR_CONDITION"
    elif rk.startswith("METHOD_EXTENSION") and cut(cb) == cut(ca):
        kind = "METHOD_EXTENSION"
    elif cut(cb) > cut(ca) and (case_diff or base_diff):
        kind = "NEW_DISCLOSURE"
    elif case_diff or (base_diff and w.digest(ca) != w.digest(cb)):
        kind = "CORRECTION"                                                # same information cutoff, the reading/extraction changed
    elif base_diff:
        kind = "ASSUMPTION_OR_POLICY"
    else:
        kind = "PRESENTATION_ONLY"
    return {"kind": kind, "information": "NEW_DISCLOSURE" if cut(cb) > cut(ca) else ("SAME_CUTOFF" if cut(cb) == cut(ca) else "EARLIER_INFORMATION_SET"), "revision_kind": rk or None,
            "information_cutoff": [cut(ca), cut(cb)], "case_inputs_changed": case_diff, "thesis_inputs_changed": base_diff, "metadata_changed": meta_diff,
            "revision_note": (cb.get("revision") or {}).get("en") or (cb.get("revision") or {}).get("kind")}


def _period_layer(ca, cb):
    """Periods outside the compared window: when B's period list strictly extends A's (common entries identical), every
    hybrid uses B's list so B's obligations can be placed (the compared window is identical by the compatibility gate)."""
    pa, pb = {p["key"]: p for p in ca.get("periods", [])}, {p["key"]: p for p in cb.get("periods", [])}
    if pa != pb and all(pb.get(k) == v for k, v in pa.items()):
        return {k: copy.deepcopy(cb[k]) for k in ("periods", "window_choices") if k in cb}
    return {}


def _hybrid(sa, ca, sb, cb, taken):
    spec = copy.deepcopy(sa); case = copy.deepcopy(ca); case.update(_period_layer(ca, cb))
    if "principal" in taken:                                               # periods beyond the window exist to place scheduled principal (e.g. 2029+ → 2029…2032)
        case.update({k: copy.deepcopy(cb[k]) for k in ("periods", "window_choices") if k in cb})
    for gid, _en, _fr, bkeys, ckeys in GROUPS:
        if gid in taken:
            for k in bkeys:
                if k in sb["base"]:
                    spec["base"][k] = copy.deepcopy(sb["base"][k])
                else:
                    spec["base"].pop(k, None)
            for k in ckeys:
                if k in cb:
                    case[k] = copy.deepcopy(cb[k])
                else:
                    case.pop(k, None)
    return spec, case


def compare_versions(ref_a: dict, sa, ca, ref_b: dict, sb, cb, order: list | None = None) -> dict:
    """ref_* = {"thesis_id", "version"} (or a scenario reference). Writes nothing.
    R03-33: two spec/3 versions are bridged under the full exact contract (exact contributions, no tolerance); versions under different
    calculation contracts are not on a common basis for arithmetic (see compatibility)."""
    if T.spec_full(sa) and T.spec_full(sb) and not w.full_active():
        with w.exact_full():
            return compare_versions(ref_a, sa, ca, ref_b, sb, cb, order)
    T.validate(sa, ca); T.validate(sb, cb)
    eva, sma = _metric(sa, ca); evb, smb = _metric(sb, cb)
    comp = compatibility(sa, ca, sb, cb); cl = classify(sa, ca, sb, cb, comp)
    slim = lambda sm: {k: sm[k] for k in ("status", "first_failure", "min_payment_checkpoint", "min_any", "terminal", "missing")}
    out = {"schema": SCHEMA, "a": dict(ref_a, spec_digest=sa["spec_digest"], case_digest=sa["case"]["digest"], case_version=ca.get("version")),
           "b": dict(ref_b, spec_digest=sb["spec_digest"], case_digest=sb["case"]["digest"], case_version=cb.get("version")),
           "results": {"a": slim(sma), "b": slim(smb)}, "compatibility": comp, "classification": cl, "bridge": None, "writes": "NONE"}
    from v9.delta import chronology as CH                                    # every comparison states whether each side cites only what was public by its cutoff
    out["cutoff_audit"] = {k: CH.case_cutoff_audit(c_) for k, c_ in (("a", ca), ("b", cb))}
    if comp["comparable"]:
        used = [g[0] for g in GROUPS if any(sa["base"].get(k) != sb["base"].get(k) for k in g[3]) or any(ca.get(k) != cb.get(k) for k in g[4])]
        if used:
            seq = [g for g in (order or [x[0] for x in GROUPS]) if g in used]
            def value(taken):
                s_, c_ = _hybrid(sa, ca, sb, cb, taken)
                ev = T.evaluate(s_, c_, T.engine_assumptions(s_)); sm = S.summary(s_, c_, ev, T.engine_assumptions(s_))
                if (sm["min_any"] or {}).get("margin") is None:
                    raise DeltaRefusal("BRIDGE_UNRESOLVED", "the mixed inputs leave the binding margin unresolved")
                return sm["min_any"]["margin"]
            br = substitution_bridge(used, value, seq)
            actual_b = (smb["min_any"] or {}).get("margin")
            resid = None if actual_b is None else (w.num(actual_b) - w.num(br["end"]) if w.full_active() else D(actual_b) - D(br["end"]))
            br["end_matches_version_b"] = resid is not None and abs(resid) <= (0 if w.full_active() else TOL)
            if not br["end_matches_version_b"]:                           # never hide inputs the groups do not cover
                br["unexplained_residual"] = None if resid is None else w.s(resid)
                br["status"] = "INCOMPLETE_UNGROUPED_INPUTS"
            labels = {g[0]: {"en": g[1], "fr": g[2]} for g in GROUPS}
            out["bridge"] = br | {"metric": "binding (lowest) margin over every payment checkpoint and period end", "group_labels": {g: labels[g] for g in used},
                                  "method": "sequential substitution of B's engine inputs into A, group by group, in the declared order and in reverse"}
        else:
            out["bridge"] = {"status": "NO_COMPUTATIONAL_CHANGE", "statement": "no engine input differs: the results are identical by construction" if eva["result_digest"] == evb["result_digest"] else "inputs identical but results differ — inspect"}
    else:
        out["unresolved_basis"] = {"blocking": comp["blocking"], "needed": "a common horizon and condition: compare like-for-like on one basis (for a re-based horizon, a separately computed same-basis replay), or keep the two results side by side"}
    out["comparison_digest"] = w.digest({k: v for k, v in out.items() if k != "writes"})
    return out


def scenario_spec(spec: dict, case: dict, selection: dict) -> dict:
    """The thesis version with one saved scenario's recorded readings applied to its base (a derived DRAFT spec, never saved)."""
    qs = {u["id"]: u for u in spec.get("unknowns", [])}; a = T.engine_assumptions(spec)
    for uid, i in selection.items():
        for ch in qs[uid]["candidates"][int(i)]["changes"]:
            a = T.apply_change(a, ch)
    s2 = copy.deepcopy(spec); s2["base"] = {k: v for k, v in a.items() if k not in ("window_start", "window_end")}
    s2["status"] = "DRAFT_SCENARIO"; s2.pop("spec_digest", None); s2["spec_digest"] = T.spec_digest(s2)
    return s2


def compare_scenarios(rec_a: dict, rec_b: dict, store, order: list | None = None) -> dict:
    """Two saved draft scenarios: each is rebuilt on ITS pinned thesis version, then compared like two versions."""
    def build(r):
        rec_t = store.get(r["thesis"]["id"], r["thesis"]["version"])
        if rec_t is None or rec_t["spec"]["spec_digest"] != r["thesis"]["spec_digest"]:
            raise DeltaRefusal("SCENARIO_PARENT_MISSING", f'{r["scenario_id"]}: pinned thesis version unavailable')
        case = store.case(rec_t["spec"]["case"]["digest"])
        return scenario_spec(rec_t["spec"], case, r["selection"]), case
    (sa, ca), (sb, cb) = build(rec_a), build(rec_b)
    ref = lambda r: {"scenario_id": r["scenario_id"], "revision": r["revision"], "name": r["name"], "thesis_id": r["thesis"]["id"], "version": r["thesis"]["version"]}
    return compare_versions(ref(rec_a), sa, ca, ref(rec_b), sb, cb, order)
