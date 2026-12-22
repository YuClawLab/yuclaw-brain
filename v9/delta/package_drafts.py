"""Draft research objects in a case package (V10 R03-11 W10). Carried as data with explicit schemas, recomputed on verify, imported
only as drafts. A bundle carries the arithmetic to reproduce a result and references to sources; semantic source verification
needs permitted documents and is reported separately. Nothing here can carry an approval, a provider setting or a path."""
from __future__ import annotations

from v9.delta import authoring as A, board as BD, cashtrace as CT, corrections as CO, priority as P, research as R, research_brief as RB, thesis as T, workspace as w, xlupdate as X
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.case.package.drafts/1"
KEYS = ("authored", "corrections", "boards", "priorities", "briefs", "traces", "mappings")
MAX_ITEMS = 64


def collect(desk, thesis_id: str, spec: dict, case: dict, rec) -> dict | None:
    from v9.delta import thesis_view as TV
    st = TV.store_for(desk); out = {k: [] for k in KEYS}; rs = R.ResearchStore(desk.root)
    if thesis_id.startswith("Q-"):
        out["authored"].append({"thesis_id": thesis_id, "version": rec["version"], "spec": spec, "case": case})
    for r_ in rs.records("PRIORITY"):
        t = r_["body"].get("thesis") or {}
        if t.get("id") == thesis_id and t.get("spec_digest") == spec["spec_digest"]:
            out["priorities"].append({"id": r_["id"], "revision": r_["revision"], "name": r_["name"], "body": r_["body"], "spec": spec, "case": case})
    for r_ in rs.records("BOARD"):
        if any(c.get("thesis_id") == thesis_id for c in r_["body"].get("columns", [])):
            out["boards"].append(BD.export_blob(desk, r_))
    from v9.delta import correction_view as CV
    for r_ in rs.records("CORRECTION"):
        if r_["body"].get("thesis_id") == thesis_id:
            body, new_case, _rec, hist = CV.resolve(desk, r_["id"]); out["corrections"].append(CO.export_blob(desk, r_, hist, st.case(spec["case"]["digest"]), new_case, spec))
    for d in CO.prepared(desk):
        if d.get("thesis_id") == thesis_id and d.get("thesis_version") == rec["version"]:
            body = CV._load_prepared(desk, d); out["corrections"].append(CO.export_blob(desk, {"id": d["_file"][:-5], "revision": 1, "parent_revision": None, "supersedes": None, "created_at": None, "record_digest": None, "name": d["_file"], "body": body}, [], case, d["new_case"], spec))
    for r_ in rs.records("WB_MAPPING"):
        if r_["body"].get("thesis_id") == thesis_id:
            out["mappings"].append({"id": r_["id"], "revision": r_["revision"], "body": r_["body"]})
    analysis = next((p["body"] for p in reversed(out["priorities"])), None) or _analysis_safe(spec, case, thesis_id, rec["version"])
    out["briefs"].append({"thesis_id": thesis_id, "version": rec["version"], "spec": spec, "case": case, "brief": RB.compose(spec, case, thesis_id=thesis_id, thesis_version=rec["version"], analysis=analysis), "analysis": analysis})
    tr = CT.trace_engine(spec, case); out["traces"].append({"thesis_id": thesis_id, "version": rec["version"], "trace": dict(tr, assumptions=None), "spec": spec, "case": case})
    return dict(out, schema=SCHEMA, rights="reference only: short quotations travel inside the cases; archived documents are not included", omissions={"source_documents": "not included", "other_issuers": "not included", "ledger_and_unrelated_notes": "not included"}, note="draft research data; no confirmation, approval or provider setting")


def _analysis_safe(spec, case, tid, v):
    try:
        return P.analyse_thesis(spec, case, thesis_id=tid, version=v)
    except DeltaRefusal:
        return None


def _authored_problems(a: dict, bound) -> list[str]:
    """An authored draft is the packaged thesis itself. Re-running it proves nothing unless it is unedited and is the same question as the sealed
    bundle, whose stored answer the thesis component verifies. `bound` is (thesis_id, version, spec, case) from that bundle."""
    spec, out = a["spec"], []
    if spec.get("spec_digest") != T.spec_digest(spec):
        out.append("SPEC_EDITED: the draft does not match its own digest")
    if bound is not None:
        tid, version, b_spec, b_case = bound
        if a["thesis_id"] != tid or a["version"] != version:
            out.append("NOT_THE_PACKAGED_THESIS: the draft names a different thesis or version than the sealed bundle")
        if spec.get("spec_digest") != b_spec.get("spec_digest"):
            out.append("SPEC_DIFFERS_FROM_BUNDLE: the draft is not the question in the sealed bundle")
        if w.digest(a["case"]) != w.digest(b_case):
            out.append("CASE_DIFFERS_FROM_BUNDLE: the draft does not use the case in the sealed bundle")
    return out


def verify(drafts: dict, bound=None) -> dict:
    """Recompute every draft object from the package alone; report arithmetic status per object. Sources are a separate question."""
    out = {k: [] for k in KEYS}
    for k in KEYS:
        if len(drafts.get(k, [])) > MAX_ITEMS:
            raise DeltaRefusal("PACKAGE_TOO_LARGE", f"{k}: at most {MAX_ITEMS} entries")
    seen = set()
    for a in drafts.get("authored", []):
        key = ("authored", a["thesis_id"], a["version"])
        if key in seen:
            raise DeltaRefusal("PACKAGE_DUPLICATE_IDENTITY", f"duplicate {key}")
        seen.add(key)
        try:
            T.validate(a["spec"], a["case"]); res = T.run_thesis(a["spec"], a["case"])
        except DeltaRefusal as exc:                                              # R03-30 W03 d: a derived input this reader cannot validate is named, not guessed or skipped
            if "DERIVED_INPUT_" not in str(exc):
                raise                                                            # every other refusal keeps its existing outright behaviour
            out["authored"].append({"thesis_id": a["thesis_id"], "version": a["version"], "status": "UNREPLAYABLE", "reason": exc.code, "detail": str(exc)[:600], "bound_to_sealed_bundle": False, "problems": [str(exc)[:600]]}); continue
        problems = _authored_problems(a, bound)
        out["authored"].append({"thesis_id": a["thesis_id"], "version": a["version"], "status": "NOT_REPRODUCED" if problems else "REPRODUCED", "result_status": res["base"]["status"], "bound_to_sealed_bundle": bound is not None and not problems, "problems": problems})
    for c in drafts.get("corrections", []):
        r = CO.replay_export(c); out["corrections"].append({"id": c["record"]["id"], "status": r["status"], "classification": r["classification"], "history_revisions": r["history_revisions"], "unresolved": r["unresolved_citations"]})
    for b in drafts.get("boards", []):
        r = BD.replay_export(b); out["boards"].append({"id": b["record"]["id"], "status": r["status"], "notes": r["notes"]})
    for p in drafts.get("priorities", []):
        r = P.replay(p["spec"], p["case"], p["body"]); out["priorities"].append({"id": p["id"], "status": r["status"]})
    for b in drafts.get("briefs", []):
        again = RB.compose(b["spec"], b["case"], thesis_id=b["thesis_id"], thesis_version=b["version"], analysis=b.get("analysis"))
        out["briefs"].append({"thesis_id": b["thesis_id"], "status": "REPRODUCED" if again["claims"] == b["brief"]["claims"] and again["input_bundle"] == b["brief"]["input_bundle"] else "NOT_REPRODUCED", "claims": len(b["brief"]["claims"])})
    for t in drafts.get("traces", []):
        r = CT.replay_engine(t["spec"], t["case"], t["trace"]); out["traces"].append({"thesis_id": t["thesis_id"], "status": r["status"]})
    for m in drafts.get("mappings", []):
        d = m["body"]["mapping"]; ok = X.mapping_digest(d) == d.get("mapping_digest")
        out["mappings"].append({"id": m["id"], "status": "MAPPING_DIGEST_OK" if ok else "MAPPING_DIGEST_MISMATCH", "note": "read only here; it cannot write anything without its workbook and a fresh local confirmation"})
    flags = [e["status"] in ("REPRODUCED", "MAPPING_DIGEST_OK") for lst in out.values() for e in lst]
    return {"schema": SCHEMA + "#verify", "status": "REPRODUCED" if all(flags) else "NOT_REPRODUCED", "arithmetic_replay": out, "semantic_source_verification": "NOT_PERFORMED — source documents are not in the package; quoted passages are shown as recorded", "omissions": drafts.get("omissions"), "rights": drafts.get("rights"), "authority": "NONE"}


def import_drafts(drafts: dict, desk_root) -> dict:
    """Recreate draft records in this workspace. Idempotent; a clashing identity gets a named independent id. Creates no decision."""
    import pathlib
    root = pathlib.Path(desk_root); st = T.ThesisStore(root / "theses"); rs = R.ResearchStore(root); out = {"authored": [], "records": [], "refused": []}
    for a in drafts.get("authored", []):
        tid = a["thesis_id"]; have = None
        try:
            have = st.get(tid, a["version"])
        except DeltaRefusal:
            have = None
        if have and have["spec_digest"] == a["spec"]["spec_digest"]:
            out["authored"].append({"id": tid, "state": "ALREADY_PRESENT"}); continue
        if have:
            tid = f'{tid}-imported-{a["spec"]["spec_digest"][:8]}'
            try:
                st.get(tid); out["authored"].append({"id": tid, "state": "ALREADY_PRESENT"}); continue
            except DeltaRefusal:
                pass
        try:
            st.save_case(a["case"]); s_ = T.loads(T.dumps(a["spec"])); s_["status"] = "DRAFT"; s_.pop("spec_digest", None); rr = st.save(s_, thesis_id=tid, note="imported draft (not owner-accepted)"); out["authored"].append({"id": tid, "state": "IMPORTED_AS_DRAFT", "version": rr["version"]})
        except DeltaRefusal as exc:
            out["refused"].append({"id": a["thesis_id"], "reason": str(exc)})
    for kind, key, get in (("CORRECTION", "corrections", lambda x: x["body"]), ("BOARD", "boards", lambda x: x["body"]), ("PRIORITY", "priorities", lambda x: x["body"]), ("WB_MAPPING", "mappings", lambda x: x["body"])):
        for item in drafts.get(key, []):
            try:
                rec = rs.save(kind, get(item), name=f'imported {item.get("id") or (item.get("record") or {}).get("id") or kind}'); out["records"].append({"kind": kind, "id": rec["id"], "revision": rec["revision"]})
            except DeltaRefusal as exc:
                out["refused"].append({"kind": kind, "reason": str(exc)})
    return out
