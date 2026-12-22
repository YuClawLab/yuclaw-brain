"""Revision impact (B05): everything that depends on a source — facts (directly and through DERIVED chains, across
supersession), assumptions in every model revision, the model rows computed from them, proposals and exports — with the
current state of each. Prior versions, reviews and decisions are listed, never rewritten. A proposal is DIRECT when its
own changes cite the source or an affected fact (its approval is governed by proposal.staleness); BASELINE when only an
unchanged baseline input cites it (reported for review — the proposal's arithmetic is unchanged, the baseline needs its
own revision); UNRELATED proposals are not listed."""
from __future__ import annotations

from v9.delta import model, proposal as prop
from v9.delta.store import DeltaStore, now_ts


def _affected_facts(store: DeltaStore, source_id: str) -> dict:
    facts = store.records("Fact"); hit = {f["fact_id"]: "DIRECT" for f in facts if f["source_id"] == source_id}
    changed = True
    while changed:                                            # supersession and derivation closure
        changed = False
        for f in facts:
            if f["fact_id"] in hit:
                continue
            if f.get("supersedes") in hit:
                hit[f["fact_id"]] = f"SUPERSEDES {f['supersedes']}"; changed = True
            elif any(d in hit for d in f.get("derived_from") or []):
                hit[f["fact_id"]] = "DERIVED_FROM " + ",".join(d for d in f["derived_from"] if d in hit); changed = True
    return hit


def _rows(revision: dict, slots: set) -> list[dict]:
    """Model rows whose dependency set touches an affected slot (ending cash chains forward to later years)."""
    out = []; bad = set(slots)
    for y in model.YEARS:
        yr = revision["outputs"]["years"][y]
        for k in model.OUTPUTS:
            deps = set(yr[k].get("depends_on") or [])
            if deps & bad:
                out.append({"row": f"{y}.{k}", "value": yr[k]["value"], "status": yr[k]["status"], "via": sorted(deps & bad)})
        if any(r["row"] == f"{y}.ending_cash" for r in out):
            bad.add(f"{y}.ending_cash")
    return out


def source_impact(store: DeltaStore, source_id: str) -> dict:
    versions = store.source_versions(source_id)
    facts = _affected_facts(store, source_id); fid = set(facts)
    from v9.delta.review import reviews_for
    from v9.delta.store import current
    live = {f["fact_id"] for f in current(store.records("Fact"), "fact_id")}
    frows = [{"fact_id": f["fact_id"], "link": facts[f["fact_id"]], "metric": f["metric"], "period": f["period"]["label"], "value": f["value"], "unit": f["unit"],
              "source_version": f["source_version"], "current": f["fact_id"] in live, "reviews": [{"review_id": v["review_id"], "decision": v["decision"], "role": v["reviewer_role"], "decided_at": v["decided_at"]} for v in reviews_for(store, f["fact_id"])]}
             for f in store.records("Fact") if f["fact_id"] in fid]
    arows = []; rrows = []
    for rev in store.records("ModelRevision"):
        slots = {a["slot"] for aid, a in rev["assumptions"].items() if source_id in a["source_ids"] or set(a["fact_ids"]) & fid}
        for aid, a in rev["assumptions"].items():
            if a["slot"] in slots:
                arows.append({"revision_id": rev["revision_id"], "assumption_id": aid, "slot": a["slot"], "value": a["value"], "epistemic": a["epistemic"]})
        if slots:
            rrows.append({"revision_id": rev["revision_id"], "rows": _rows(rev, slots)})
    prows = []; affected_props = set()
    for p in store.records("ChangeProposal"):
        direct = any(source_id in c["after"]["source_ids"] or set(c["fact_ids"]) & fid for c in p["changes"])
        base = store.get("ModelRevision", p["baseline_revision_id"])
        via_base = (not direct) and base is not None and any(source_id in a["source_ids"] or set(a["fact_ids"]) & fid for aid, a in base["assumptions"].items() if aid not in p["affected_assumptions"])
        if not (direct or via_base):
            continue
        affected_props.add(p["proposal_id"]); st = prop.state(store, p["proposal_id"])
        prows.append({"proposal_id": p["proposal_id"], "dependency": "DIRECT" if direct else "BASELINE", "state": st["state"], "staleness": st["staleness"], "notes": st["notes"],
                      "decision": (st["decision"] or {}).get("decision"), "recomputed_from": (p.get("recomputation") or {}).get("from_proposal_id"),
                      "action": ("recompute a new draft (proposal.recompute_draft) and review it" if st["state"] == "INVALIDATED" else
                                 "baseline input cites this source: revise the baseline in its own proposal" if not direct else "none — still usable")})
    erows = [{"export_id": e["export_id"], "proposal_id": e["proposal_id"], "packet_path": e["packet_path"], "xlsx_path": e["xlsx_path"],
              "status": "STALE_EXPORT (its proposal is invalidated; the file is kept unchanged as a historical record)" if next((x for x in prows if x["proposal_id"] == e["proposal_id"] and x["state"] == "INVALIDATED"), None) else "CURRENT"}
             for e in store.records("ExportRecord") if e["proposal_id"] in affected_props]
    return {"schema": "yuclaw.delta.source-impact/1", "generated_at": now_ts(), "source_id": source_id,
            "versions": [{"version": s["version"], "sha256": s["sha256"], "available_as_of": s["available_as_of"], "record_id": s["record_id"]} for s in versions],
            "facts": frows, "assumptions": arows, "model_rows": rrows, "proposals": prows, "exports": erows,
            "counts": {"facts": len(frows), "assumptions": len(arows), "proposals": len(prows), "exports": len(erows)},
            "guarantee": "prior versions, reviews, decisions and exports are listed, never rewritten; recomputation creates a new draft and never touches a workbook"}
