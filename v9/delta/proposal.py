"""Revisions, change proposals, review decisions and application. An approval binds the exact proposal digest and the
exact baseline digest; a changed baseline or revised source invalidates it; application is idempotent or refused."""
from __future__ import annotations

from v9.delta import contracts, model, counterevidence
from v9.delta.contracts import DeltaRefusal, assumption_core
from v9.delta.store import DeltaStore, now_ts


def build_revision(store: DeltaStore, *, revision_id: str, task_id: str, entity: str, years: list, assumptions: dict, created_by: str, reason: str,
                   parent_revision_id: str | None = None, applied_proposal_id: str | None = None, op_id: str, created_at: str | None = None) -> dict:
    """Validate assumptions, compute outputs, record a ModelRevision. `assumptions` is {assumption_id: raw Assumption}."""
    checked = {}
    for aid, raw in assumptions.items():
        rec, why = contracts.check_assumption(dict(raw, assumption_id=aid))
        if rec is None:
            raise DeltaRefusal("INVALID_ASSUMPTION", f"{aid}: " + "; ".join(why))
        checked[aid] = rec
    outputs = model.compute(checked)
    unknown_inputs = [f"{a['slot']} ({aid})" for aid, a in checked.items() if a["value"] is None]
    raw = {"revision_id": revision_id, "task_id": task_id, "entity": entity, "parent_revision_id": parent_revision_id, "years": years,
           "assumptions": {aid: {k: v for k, v in a.items() if k not in ("record_id", "kind", "schema", "assumption_id")} for aid, a in checked.items()},
           "calculator_version": model.CALCULATOR, "outputs": outputs, "unknowns": unknown_inputs + outputs["unknown_outputs"],
           "created_at": created_at or now_ts(), "created_by": created_by, "reason": reason, "applied_proposal_id": applied_proposal_id}
    ev, _dup = store.put("ModelRevision", raw, op_id=op_id, actor=created_by)
    return ev["payload"]


def tip_revision(store: DeltaStore, task_id: str, entity: str) -> dict | None:
    revs = [r for r in store.records("ModelRevision") if r["task_id"] == task_id and r["entity"] == entity]
    if not revs:
        return None
    parents = {r["parent_revision_id"] for r in revs if r["parent_revision_id"]}
    tips = [r for r in revs if r["revision_id"] not in parents]
    return tips[-1] if tips else revs[-1]


def _merged(baseline: dict, changes: list[dict], actor: str = "owner") -> dict:
    """Baseline assumptions with the changed ones replaced; everything else survives byte-for-byte. A stored change carries
    only the assumption core, so bookkeeping fields (owner, rationale) are re-attached from the change itself."""
    merged = {aid: dict(a, assumption_id=aid) for aid, a in baseline["assumptions"].items()}
    bound = {a["slot"]: aid for aid, a in merged.items()}
    for ch in changes:
        aid = ch["assumption_id"]
        after = ch["after_record"] if "after_record" in ch else dict(ch["after"], owner=ch.get("owner") or actor, rationale=ch.get("rationale") or "see proposal", review_trigger=None)
        if aid not in merged and after["slot"] in bound:
            raise DeltaRefusal("SLOT_ALREADY_BOUND", f"{after['slot']} is bound by {bound[after['slot']]}; change that assumption instead of adding {aid}")
        merged[aid] = dict(after, assumption_id=aid)
    return merged


def propose(store: DeltaStore, task: dict, *, proposal_id: str, baseline_revision_id: str, changes: list[dict], actor: str, op_id: str, as_of: str | None = None, created_at: str | None = None,
            recomputed_from: dict | None = None) -> dict:
    """changes: [{assumption_id, after: raw Assumption, fact_ids, rationale}]. Unrelated assumptions of the baseline are
    carried unchanged into the after-model. Facts must be available at or before the task cutoff."""
    baseline = store.get("ModelRevision", baseline_revision_id)
    if baseline is None:
        raise DeltaRefusal("UNKNOWN_BASELINE", baseline_revision_id)
    if baseline["task_id"] != task["task_id"]:
        raise DeltaRefusal("CROSS_TASK", f"baseline {baseline_revision_id} belongs to task {baseline['task_id']}, not {task['task_id']}")
    as_of = as_of or task["as_of"]
    if as_of > task["as_of"]:
        raise DeltaRefusal("AS_OF_AFTER_TASK_CUTOFF", f"{as_of} > {task['as_of']}")
    if not changes:
        raise DeltaRefusal("NO_INPUT_CHANGE", "a proposal changes at least one assumption")
    norm = []
    for ch in changes:
        aid = ch["assumption_id"]
        full = {"owner": ch.get("owner") or actor, "rationale": ch.get("rationale")} | dict(ch["after"]) | {"assumption_id": aid}
        rec, why = contracts.check_assumption(full)
        if rec is None:
            raise DeltaRefusal("INVALID_ASSUMPTION", f"{aid}: " + "; ".join(why))
        before = assumption_core(baseline["assumptions"][aid]) if aid in baseline["assumptions"] else None
        if before is not None and before == assumption_core(rec):
            raise DeltaRefusal("NO_INPUT_CHANGE", f"{aid} is unchanged")
        norm.append({"assumption_id": aid, "before": before, "after": assumption_core(rec), "after_record": rec, "owner": rec["owner"], "fact_ids": list(ch.get("fact_ids") or []), "rationale": ch.get("rationale") or rec.get("rationale")})
    merged = _merged(baseline, norm)
    after_outputs = model.compute(merged)
    if contracts.digest(baseline["outputs"]) != baseline["output_digest"]:
        raise DeltaRefusal("BASELINE_CORRUPT", "stored outputs do not match their digest")
    report = counterevidence.evaluate(store, baseline, norm, as_of)
    source_versions = {}
    for ch in norm:
        for fid in ch["fact_ids"]:
            f = store.get("Fact", fid)
            if f is None:
                raise DeltaRefusal("UNKNOWN_FACT", fid)
            source_versions[f["source_id"]] = max(source_versions.get(f["source_id"], 0), (store.get("Source", f["source_id"]) or {}).get("version", f["source_version"]))
        for sid in ch["after"]["source_ids"]:
            s = store.get("Source", sid)
            if s is None:
                raise DeltaRefusal("UNKNOWN_SOURCE", sid)
            from v9.delta.chronology import source_available
            avail, prec = source_available(s)
            if avail > as_of:
                raise DeltaRefusal("FUTURE_EVIDENCE", f"source {sid} available {avail} ({prec}) after cutoff {as_of}")
            source_versions[sid] = s["version"]
    raw = {"proposal_id": proposal_id, "task_id": task["task_id"], "baseline_revision_id": baseline_revision_id, "baseline_digest": baseline["record_id"],
           "baseline_input_digest": baseline["input_digest"], "changes": [{k: v for k, v in ch.items() if k != "after_record"} | {"after": ch["after"]} for ch in norm],
           "source_versions": source_versions, "after_outputs": after_outputs, "effects": model.compare(baseline["outputs"], after_outputs),
           "unknowns": sorted(set(after_outputs["unknown_outputs"] + report["unknowns"])), "counterevidence": report,
           "state": "REVIEW_REQUIRED", "created_at": created_at or now_ts(), "actor": actor, "as_of": as_of}
    if recomputed_from is not None:
        old = store.get("ChangeProposal", recomputed_from["proposal_id"])
        raw["recomputation"] = {"from_proposal_id": old["proposal_id"], "from_proposal_digest": old["proposal_digest"], "log": recomputed_from["log"],
                                "comparison_old_after_vs_new_after": model.compare(old["after_outputs"], after_outputs),
                                "note": "a new draft for review; the old proposal, its decision and its exports are unchanged; nothing was applied"}
    ev, _dup = store.put("ChangeProposal", raw, op_id=op_id, actor=actor)
    return ev["payload"]


def staleness(store: DeltaStore, proposal: dict) -> list[str]:
    """Why an approval of this proposal would be (or has become) invalid. Empty when the baseline and sources are current."""
    why = []
    baseline = store.get("ModelRevision", proposal["baseline_revision_id"])
    if baseline is None or baseline["record_id"] != proposal["baseline_digest"]:
        why.append("STALE_BASELINE: baseline revision missing or its digest differs")
    else:
        tip = tip_revision(store, baseline["task_id"], baseline["entity"])
        if tip is not None and tip["revision_id"] != baseline["revision_id"]:
            why.append(f"STALE_BASELINE: the model advanced to {tip['revision_id']} after this proposal was built on {baseline['revision_id']}")
    why += source_revision_changes(store, proposal)
    for r in store.records("ModelRevision"):
        if r.get("applied_proposal_id") == proposal["proposal_id"]:
            why.append(f"ALREADY_APPLIED: as {r['revision_id']}")
    why += fact_dependency_changes(store, proposal)
    return why


MEASURE = ("entity", "metric", "period", "unit", "currency", "value")


def same_measure(a: dict, b: dict) -> bool:
    return all(a.get(k) == b.get(k) for k in MEASURE)


def successor(store: DeltaStore, fact_id: str) -> dict | None:
    """Follow the supersession chain to the current record (None when the fact is unknown)."""
    facts = store.records("Fact"); by_id = {f["fact_id"]: f for f in facts}; nxt = {f["supersedes"]: f["fact_id"] for f in facts if f.get("supersedes")}
    cur = fact_id; seen = set()
    while cur in nxt and cur not in seen:
        seen.add(cur); cur = nxt[cur]
    return by_id.get(cur)


def cited_facts(proposal: dict) -> list[str]:
    return sorted({fid for c in proposal["changes"] for fid in c["fact_ids"]})


def source_revision_changes(store: DeltaStore, proposal: dict) -> list[str]:
    """A newer version of a cited source invalidates only what it actually changes: a cited fact from that source whose
    current record (after re-extraction from the new version) differs in entity, metric, period, unit, currency or value, or
    has not been re-extracted from the new version yet. A source cited only at assumption level is invalidated outright,
    because nothing shows its value survived. Re-ingesting identical bytes creates no new version and changes nothing."""
    out = []; facts = {f["fact_id"]: f for f in store.records("Fact")}
    for sid, ver in proposal["source_versions"].items():
        s = store.get("Source", sid)
        if s is None:
            out.append(f"SOURCE_MISSING: {sid}"); continue
        if any(x.get("supersedes") == sid for x in store.records("Source")):
            out.append(f"SOURCE_SUPERSEDED: {sid}")
        if s["version"] == ver:
            continue
        mine = [fid for fid in cited_facts(proposal) if fid in facts and facts[fid]["source_id"] == sid]
        if not mine:
            out.append(f"SOURCE_REVISED: {sid} is now v{s['version']} (proposal used v{ver}) and is cited without a fact — re-check the assumption"); continue
        for fid in mine:
            cur = successor(store, fid)
            if cur is None or cur["fact_id"] == fid or cur["source_version"] != s["version"]:
                out.append(f"SOURCE_REVISED: {sid} v{s['version']} — cited fact {fid} not yet re-extracted from the new version")
            elif not same_measure(cur, facts[fid]):
                out.append(f"FACT_CHANGED_IN_REVISION: {fid} -> {cur['fact_id']} ({facts[fid]['value']} -> {cur['value']}) in {sid} v{s['version']}")
    return out


def dependency_notes(store: DeltaStore, proposal: dict) -> list[str]:
    """Non-invalidating observations: cited facts re-confirmed (identical measure) by a superseding record or a source revision."""
    notes = []; facts = {f["fact_id"]: f for f in store.records("Fact")}
    for fid in cited_facts(proposal):
        cur = successor(store, fid)
        if cur is not None and cur["fact_id"] != fid and same_measure(cur, facts[fid]):
            notes.append(f"FACT_RECONFIRMED: {fid} superseded by {cur['fact_id']} with the identical measure (source v{cur['source_version']}); approval unaffected")
    return notes


def fact_dependency_changes(store: DeltaStore, proposal: dict) -> list[str]:
    """Dependency invalidation through facts: a cited fact (or an input of a DERIVED cited fact) that was superseded,
    or whose owner/delegate review after the proposal was created rejected it, marked it unresolvable or corrected it
    to a value the proposal does not use. Reviews that CONFIRM the fact do not invalidate anything."""
    from v9.delta import review as _review
    from v9.delta.store import current
    facts = store.records("Fact"); live = {f["fact_id"] for f in current(facts, "fact_id")}; by_id = {f["fact_id"]: f for f in facts}
    out = []; seen = set()

    def check(fid, used_value, via=None):
        if fid in seen:
            return
        seen.add(fid); f = by_id.get(fid)
        if f is None:
            out.append(f"FACT_MISSING: {fid}"); return
        tag = f" (input of {via})" if via else ""
        if fid not in live:
            cur = successor(store, fid)
            if cur is None or not same_measure(cur, f):
                out.append(f"FACT_SUPERSEDED: {fid}{tag} was superseded by {cur['fact_id'] if cur else '?'} with a different measure")
        for v in _review.reviews_for(store, fid):
            if v["decided_at"] < proposal["created_at"]:
                continue
            if v["decision"] in ("REJECTED", "UNRESOLVABLE"):
                out.append(f"FACT_REVIEW_CHANGED: {fid}{tag} was {v['decision']} in review {v['review_id']} after the proposal was built")
            elif v["decision"] == "CORRECTED" and (via is not None or v["corrected_value"] != used_value):
                out.append(f"FACT_REVIEW_CHANGED: {fid}{tag} was corrected to {v['corrected_value']} in review {v['review_id']}")
        for parent in f.get("derived_from") or []:
            if parent in by_id:
                check(parent, None, via=fid)

    for c in proposal["changes"]:
        for fid in c["fact_ids"]:
            check(fid, c["after"]["value"])
    return out


def application_eligibility(store: DeltaStore, proposal_id: str) -> dict:
    """COMPUTED eligibility to apply a proposal to a workbook copy — separate from the owner's decision. Ineligible when
    the dependency rules find staleness, or when a ProvenanceNote records that the proposal depends on evidence it does
    not cite (e.g. a value derived from a superseded record). Never creates or implies an owner decision."""
    p = store.get("ChangeProposal", proposal_id)
    if p is None:
        raise DeltaRefusal("UNKNOWN_PROPOSAL", proposal_id)
    reasons = list(staleness(store, p))
    for n in store.records("ProvenanceNote"):
        why = (n.get("ineligible_for_application") or {}).get(proposal_id)
        if why:
            reasons.append(f"PROVENANCE: {why} ({n['note_id']})")
    return {"proposal_id": proposal_id, "eligible": not reasons, "reasons": reasons}


def latest_decision(store: DeltaStore, proposal_id: str) -> dict | None:
    ds = [d for d in store.records("ReviewDecision") if d["proposal_id"] == proposal_id]
    return ds[-1] if ds else None


def decision_payload(store: DeltaStore, *, proposal_id: str, decision: str, reason: str) -> dict:
    p = store.get("ChangeProposal", proposal_id)
    if p is None:
        raise DeltaRefusal("UNKNOWN_PROPOSAL", proposal_id)
    return {"operation": "PROPOSAL_DECISION", "proposal_id": proposal_id, "proposal_digest": p["proposal_digest"], "baseline_digest": p["baseline_digest"], "decision": decision, "reason": reason,
            "scope": "this model proposal only — not a fact decision, a workbook approval or an evaluation label"}


def _authority(store, operation, payload, authority, label):
    from v9.delta import owner_auth as OA
    if authority is None and OA.is_fixture(store.root):
        authority = OA.fixture_authority(store.root, operation, payload, f"FICTIONAL {label}")
    return OA.require(authority, operation, payload, store.root)


def review(store: DeltaStore, *, proposal_id: str, decision_id: str, reviewer_label: str, decision: str, reason: str, op_id: str, review_minutes: str | None = None, decided_at: str | None = None,
           authority=None) -> dict:
    p = store.get("ChangeProposal", proposal_id)
    if p is None:
        raise DeltaRefusal("UNKNOWN_PROPOSAL", proposal_id)
    if not reviewer_label or decision not in contracts.DECISIONS:
        raise DeltaRefusal("EXPLICIT_REVIEW_REQUIRED", "a reviewer label and an explicit decision are required")
    stale = staleness(store, p)
    if any(w["proposal_id"] == proposal_id for w in store.records("ProposalWithdrawal")):
        raise DeltaRefusal("WITHDRAWN", f"{proposal_id} was withdrawn by its drafter")
    if decision == "approve" and stale:
        raise DeltaRefusal("STALE_PROPOSAL", "; ".join(stale))
    auth = _authority(store, "PROPOSAL_DECISION", decision_payload(store, proposal_id=proposal_id, decision=decision, reason=reason), authority, reviewer_label)
    done = next((v for v in store.records("ReviewDecision") if isinstance(v.get("authentication"), dict) and v["authentication"]["op_id"] == auth["op_id"]), None)
    if done is not None and auth["method"] != "FIXTURE_FICTIONAL":
        return done
    raw = {"decision_id": decision_id, "proposal_id": proposal_id, "proposal_digest": p["proposal_digest"], "baseline_digest": p["baseline_digest"],
           "reviewer_label": reviewer_label, "decision": decision, "reason": reason, "decided_at": decided_at or now_ts(), "review_minutes": review_minutes, "authentication": auth}
    ev, _dup = store.put("ReviewDecision", raw, op_id=op_id, actor=reviewer_label)
    return ev["payload"]


def apply(store: DeltaStore, *, proposal_id: str, decision_id: str, new_revision_id: str, actor: str, op_id: str, authority=None) -> tuple[dict, bool]:
    """Apply an approved proposal: a new ModelRevision whose parent is the baseline. Idempotent by op_id; otherwise a second
    application is refused (ALREADY_APPLIED) — replay never creates a second child."""
    p = store.get("ChangeProposal", proposal_id)
    if p is None:
        raise DeltaRefusal("UNKNOWN_PROPOSAL", proposal_id)
    d = store.get("ReviewDecision", decision_id)
    if d is None or d["proposal_id"] != proposal_id:
        raise DeltaRefusal("UNKNOWN_DECISION", decision_id)
    if d["proposal_digest"] != p["proposal_digest"] or d["baseline_digest"] != p["baseline_digest"]:
        raise DeltaRefusal("STALE_APPROVAL", "the decision binds a different proposal or baseline digest")
    if d["decision"] != "approve":
        raise DeltaRefusal("NOT_APPROVED", f"decision is {d['decision']}")
    if not isinstance(d.get("authentication"), dict):
        raise DeltaRefusal("DECISION_NOT_CONFIRMED", "the approval was recorded without an explicit owner confirmation (legacy); review again")
    for r in store.records("ModelRevision"):
        if r.get("applied_proposal_id") == proposal_id and r["revision_id"] == new_revision_id:
            return r, True
    _authority(store, "PROPOSAL_APPLY", {"operation": "PROPOSAL_APPLY", "proposal_id": proposal_id, "decision_id": decision_id, "new_revision_id": new_revision_id,
                                         "proposal_digest": p["proposal_digest"]}, authority, actor)
    for r in store.records("ModelRevision"):
        if r.get("applied_proposal_id") == proposal_id:
            if r["revision_id"] == new_revision_id:
                return r, True
            raise DeltaRefusal("ALREADY_APPLIED", f"as {r['revision_id']}")
    stale = staleness(store, p)
    if stale:
        code = "STALE_BASELINE" if any(s.startswith("STALE_BASELINE") for s in stale) else ("SOURCE_REVISED" if any(s.startswith(("SOURCE_", "FACT_CHANGED_IN_REVISION")) for s in stale) else "FACT_DEPENDENCY_CHANGED")
        raise DeltaRefusal(code, "; ".join(stale))
    baseline = store.get("ModelRevision", p["baseline_revision_id"])
    merged = _merged(baseline, p["changes"], actor)
    recomputed = model.compute(merged)
    if contracts.digest(recomputed) != p["output_digest"]:
        raise DeltaRefusal("INCONSISTENT_DERIVATION", "recomputing the after-model does not reproduce the proposal's outputs")
    rev = build_revision(store, revision_id=new_revision_id, task_id=p["task_id"], entity=baseline["entity"], years=baseline["years"],
                         assumptions={aid: {k: v for k, v in a.items() if k not in ("assumption_id", "record_id", "kind", "schema")} for aid, a in merged.items()},
                         created_by=actor, reason=f"applied proposal {proposal_id} under decision {decision_id}", parent_revision_id=baseline["revision_id"],
                         applied_proposal_id=proposal_id, op_id=op_id)
    if rev["output_digest"] != p["output_digest"]:
        raise DeltaRefusal("INCONSISTENT_DERIVATION", "applied revision outputs differ from the proposal")
    return rev, False


def rebase(store: DeltaStore, task: dict, *, proposal_id: str, new_proposal_id: str, actor: str, op_id: str) -> dict:
    """Carry an un-applied proposal onto the current tip when none of its affected assumptions changed in between. The
    result is a NEW proposal (new digest) that needs its own review — an old approval never survives a rebase."""
    p = store.get("ChangeProposal", proposal_id)
    if p is None:
        raise DeltaRefusal("UNKNOWN_PROPOSAL", proposal_id)
    old = store.get("ModelRevision", p["baseline_revision_id"]); tip = tip_revision(store, p["task_id"], old["entity"])
    if tip["revision_id"] == old["revision_id"]:
        raise DeltaRefusal("NOT_STALE", "the proposal already targets the tip")
    changed_between = {aid for aid in set(old["assumptions"]) | set(tip["assumptions"]) if assumption_core(old["assumptions"].get(aid, {})) != assumption_core(tip["assumptions"].get(aid, {}))} if all(k in a for a in list(old["assumptions"].values()) + list(tip["assumptions"].values()) for k in ("slot",)) else set()
    overlap = sorted(changed_between & set(p["affected_assumptions"]))
    if overlap:
        raise DeltaRefusal("REBASE_CONFLICT", "assumptions changed on both sides: " + ", ".join(overlap))
    return propose(store, task, proposal_id=new_proposal_id, baseline_revision_id=tip["revision_id"], actor=actor, op_id=op_id, as_of=p["as_of"],
                   changes=[{"assumption_id": c["assumption_id"], "after": c["after"], "fact_ids": c["fact_ids"], "rationale": c["rationale"]} for c in p["changes"]])


def state(store: DeltaStore, proposal_id: str) -> dict:
    p = store.get("ChangeProposal", proposal_id)
    if p is None:
        raise DeltaRefusal("UNKNOWN_PROPOSAL", proposal_id)
    d = latest_decision(store, proposal_id); stale = staleness(store, p)
    applied = next((r for r in store.records("ModelRevision") if r.get("applied_proposal_id") == proposal_id), None)
    wd = next((w for w in store.records("ProposalWithdrawal") if w["proposal_id"] == proposal_id), None)
    if applied:
        st = "APPLIED"
    elif wd:
        st = "WITHDRAWN"
    elif any(s.startswith(("STALE_BASELINE", "SOURCE_", "FACT_")) for s in stale):  # FACT_RECONFIRMED is a note, never in `stale`
        st = "INVALIDATED"
    elif d is None:
        st = "REVIEW_REQUIRED"
    elif d["decision"] == "approve":
        st = "APPROVED" if d["proposal_digest"] == p["proposal_digest"] else "INVALIDATED"
    elif d["decision"] == "reject":
        st = "REJECTED"
    else:
        st = "REVIEW_REQUIRED"
    return {"proposal_id": proposal_id, "state": st, "decision": d, "staleness": stale, "notes": dependency_notes(store, p), "applied_revision_id": applied["revision_id"] if applied else None,
            "withdrawal": wd}



def recompute_draft(store: DeltaStore, task: dict, *, proposal_id: str, new_proposal_id: str, actor: str, op_id: str) -> dict:
    """After a source revision or fact correction: a NEW draft proposal on the current tip in which every change that cited a
    changed fact takes the fact's current value (or its reviewed correction), with an explicit comparison to the old proposal.
    Nothing is approved or applied; the old proposal, its decision and its exports are left as they were."""
    from v9.delta import review as _review
    old = store.get("ChangeProposal", proposal_id)
    if old is None:
        raise DeltaRefusal("UNKNOWN_PROPOSAL", proposal_id)
    base = store.get("ModelRevision", old["baseline_revision_id"]); tip = tip_revision(store, old["task_id"], base["entity"])
    changes = []; log = []
    for c in old["changes"]:
        after = dict(c["after"]); fids = []
        for fid in c["fact_ids"]:
            cur = successor(store, fid) or {}
            eff = _review.effective(store, cur) if cur else {"value": None, "status": "UNKNOWN"}
            if cur.get("fact_id") != fid:
                log.append(f"{c['assumption_id']}: cites {fid}; current record is {cur.get('fact_id')}")
            new_val = eff["value"]
            if eff["status"] in ("DISPUTED", "UNRESOLVABLE"):
                after.update(value=None, epistemic="UNKNOWN"); log.append(f"{c['assumption_id']}: {cur.get('fact_id')} is {eff['status']} -> value UNKNOWN")
            elif new_val != after["value"] and after["epistemic"] in ("OBSERVED", "DERIVED") and len(c["fact_ids"]) == 1:
                log.append(f"{c['assumption_id']}: {after['value']} -> {new_val} from {cur.get('fact_id')} ({eff['status']})"); after["value"] = new_val
            fids.append(cur.get("fact_id", fid))
        after["fact_ids"] = fids
        changes.append({"assumption_id": c["assumption_id"], "after": after, "fact_ids": fids, "rationale": (c.get("rationale") or "") + " [recomputed draft]"})
    newp = propose(store, task, proposal_id=new_proposal_id, baseline_revision_id=tip["revision_id"], changes=changes, actor=actor, op_id=op_id,
                   recomputed_from={"proposal_id": proposal_id, "proposal_digest": old["proposal_digest"], "log": log,
                                    })
    return newp
