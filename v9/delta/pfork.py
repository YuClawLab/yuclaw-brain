"""Complete forks of a project checkpoint (V10 R03-15 S3). A fork copies the checkpoint's whole dependency closure — financing
drafts, calendars, funding plans, comparisons, witnesses, context bindings, citation contexts, support packets, briefs —
at the SELECTED versions, using the one record-type registry (rtypes): COPY records get new ids and an explicit old-to-new
map; REFERENCE records (questions, source documents by hash, owner-held drafts, checkpoints) stay referenced; a REFUSE or
UNDECLARED type in the closure refuses the fork. Owner history travels only as inert provenance, never as authority.

Version selection. A checkpoint made from R03-15 on pins its project-scoped records (`closure_pins`). An older checkpoint did
not: its records are resolved as the latest revision of each project record written BEFORE the checkpoint in the append-only
store — never latest-at-read-time — and the preview says that rule was used.

Transaction. FORK_TXN(started) → PROJECT(in progress) → copies → PROJECT(complete, id map) → FORK_TXN(complete). Every write
is deterministic for the same checkpoint, name and closure, so a retry after an interruption re-finds what was written
(the store returns the existing record for an identical save) and completes the same fork; nothing partial is shown as
complete. Equality is checked on canonical financial projections plus separate reference-integrity assertions."""
from __future__ import annotations

import copy

from v9.delta import fplan as FP, research as R, rproject as P, rtypes as RT, workspace as w
from v9.delta.contracts import DeltaRefusal

TXN_SCHEMA = "yuclaw.fork-transaction/1"
PROJECT_SCOPED = ("FINANCING", "FIN_COMPARISON", "WITNESS", "CONTEXT_BINDING", "CITATION_CONTEXT", "SUPPORT_PACKET", "NOTE", "FUNDING_PLAN", "SOURCE_REVISION", "SENSITIVITY", "ETF_HOLDINGS", "COMPANY_LINK")
COPY_ORDER = ("SCHEDULE", "BRIDGE", "RECONCILIATION", "FRONTIER", "WORKPLAN", "CONFLICT_NOTE", "BOARD", "BATCH", "TEMPLATE", "CONTEXT_BINDING", "CITATION_CONTEXT", "FINANCING", "FUNDING_PLAN", "FIN_COMPARISON", "WITNESS", "SUPPORT_PACKET", "NOTE", "ETF_HOLDINGS", "SOURCE_REVISION", "SENSITIVITY", "COMPANY_LINK")
ID_KEYS = ("id", "binding", "alternative", "comparison", "calendar_id", "record")
REV_KEYS = ("rev", "revision")


def _key(r):
    return (r["id"], r["revision"])


def _deps(body) -> list:
    """(id, rev) pairs a stored body points at: any dict carrying an id-like key and a revision."""
    out = []
    if isinstance(body, dict):
        idk = next((k for k in ID_KEYS if isinstance(body.get(k), str) and "-" in body[k]), None)
        rvk = next((k for k in REV_KEYS if isinstance(body.get(k), int)), None)
        if idk and rvk:
            out.append((body[idk], body[rvk]))
        for k, v in body.items():
            if k != "fork":                                                 # a copy's own provenance is not a dependency
                out += _deps(v)
    elif isinstance(body, list):
        for v in body:
            out += _deps(v)
    return out


def _doc_refs(body) -> list:
    out = []
    if isinstance(body, dict):
        for k, v in body.items():
            if k in ("doc_sha256", "sha") and isinstance(v, str) and len(v) == 64:
                out.append(v)
            else:
                out += _doc_refs(v)
    elif isinstance(body, list):
        for v in body:
            out += _doc_refs(v)
    return out


def closure(desk, ck: dict) -> dict:
    """The selected versions of everything the checkpoint's project state depends on, each with its registry rule."""
    st = R.ResearchStore(desk.root); recs = st.records(); b = ck["body"]; pid = b["project"]
    idx = next((n for n, r in enumerate(recs) if _key(r) == _key(ck)), None)
    if idx is None:
        raise DeltaRefusal("FORK_INPUT", "the checkpoint is not in this store")
    by = {_key(r): r for r in recs}; rows, unresolved, refused = {}, [], []
    pins = b.get("closure_pins")
    if pins is not None:
        selected = [(p["id"], p["rev"]) for p in pins]; selection_rule = "PINNED_AT_CHECKPOINT"
    else:
        latest = {}; committed = {x["body"]["txn"] for x in recs if x["kind"] == "REVISION_TXN" and x["body"].get("state") == "COMMITTED"}
        for r in recs[:idx]:
            if r["kind"] in PROJECT_SCOPED and (r["body"] or {}).get("project") == pid and not ((r["body"] or {}).get("revision_txn") and r["body"]["revision_txn"] not in committed):
                latest[r["id"]] = r                                                  # R03-16B-FIX: staged children of an incomplete revision are never selected
        superseded = {r["supersedes"]["id"] for r in recs[:idx] if r.get("supersedes")}
        selected = [_key(r) for rid, r in latest.items() if rid not in superseded]; selection_rule = "LATEST_BEFORE_CHECKPOINT_IN_STORE_ORDER (legacy checkpoint without pins)"
    member_refs = []
    for m in b.get("members") or []:
        rk = P.RESEARCH_KIND.get(m["kind"])
        if rk and m.get("rev"):
            selected.append((m["id"], int(m["rev"])))
        else:
            member_refs.append({"kind": m["kind"], "id": m["id"], "rev": m.get("rev"), "rule": RT.rule(m["kind"])})
    todo = list(dict.fromkeys(selected))
    while todo:
        k = todo.pop(0)
        if k in rows:
            continue
        r = by.get(k)
        if r is None:
            unresolved.append({"id": k[0], "rev": k[1], "reason": "REQUIRED_RECORD_MISSING"}); continue
        if (r["body"] or {}).get("revision_txn") and r["body"]["revision_txn"] not in {x["body"]["txn"] for x in recs if x["kind"] == "REVISION_TXN" and x["body"].get("state") == "COMMITTED"}:
            unresolved.append({"id": k[0], "rev": k[1], "reason": "STAGED_BY_INCOMPLETE_REVISION"}); continue          # R03-16B-FIX F15.10: refused, never copied
        rule = RT.rule(r["kind"])
        rows[k] = {"kind": r["kind"], "id": k[0], "rev": k[1], "rule": rule, "name": r["name"]}
        if rule in ("REFUSE", "UNDECLARED"):
            refused.append({"kind": r["kind"], "id": k[0], "rev": k[1], "rule": rule}); continue
        if rule == "COPY" and r["kind"] == "SCHEDULE":
            from v9.delta import paycal as PC
            if PC.undeclared_quotation({k_: v_ for k_, v_ in (r["body"] or {}).items() if k_ not in ("project", "derived_from", "fork")}):
                rows[k]["rule"] = "QUOTATION_NOT_DECLARED"                                                               # IR41-S3-04: the table says refused too
                refused.append({"kind": r["kind"], "id": k[0], "rev": k[1], "rule": "QUOTATION_NOT_DECLARED"}); continue     # R03-41 (IR41-S2-02): a copy is a new save;
                #  a /1 or /2 calendar with an undeclared from_per_to rate is never re-saved undeclared (older builds multiply it); migrate it to /3 first
        if rule == "COPY":
            for d in _deps(r["body"]):
                if d not in rows and d != _key(ck):
                    todo.append(d)
    docs = sorted({h for k, row in rows.items() if row["rule"] == "COPY" for h in _doc_refs(by[k]["body"])})
    for m in member_refs:
        if m["rule"] in ("REFUSE", "UNDECLARED"):
            refused.append(m)
    out = {"checkpoint": {"id": ck["id"], "rev": ck["revision"]}, "project": pid, "selection_rule": selection_rule, "records": sorted(rows.values(), key=lambda x: (COPY_ORDER.index(x["kind"]) if x["kind"] in COPY_ORDER else 99, x["id"], x["rev"])),
           "member_references": member_refs, "source_documents": [{"sha256": h, "rule": RT.rule("SOURCE_DOCUMENT")} for h in docs], "unresolved": unresolved, "refused": refused,
           "registry": RT.REGISTRY_VERSION, "store_records": len(recs)}
    from v9.delta import ppackage as PP
    out["excluded_incomplete_revisions"] = PP.excluded_incomplete(desk, pid)        # R03-16B-FIX F15.10: stated, never copied
    out["state"] = "REFUSED" if (unresolved or refused) else "READY"
    out["closure_digest"] = w.digest({k: out[k] for k in ("checkpoint", "selection_rule", "records", "member_references", "source_documents", "unresolved", "refused")})
    return out


def _predict_ids(st, cl) -> dict:
    nxt = {}
    for r in st.records():
        if r["id"].split("-")[0] in R.PREFIX.values():
            n = int(r["id"].split("-")[1]); nxt[r["kind"]] = max(nxt.get(r["kind"], 0), n)
    out = {}
    for row in cl["records"]:
        if row["rule"] == "COPY":
            nxt[row["kind"]] = nxt.get(row["kind"], 0) + 1; out[f'{row["id"]}@{row["rev"]}'] = f'{R.PREFIX[row["kind"]]}-{nxt[row["kind"]]}@1'
    return out


def preview(desk, ck: dict, *, name: str) -> dict:
    """What a fork would copy, reference or refuse, with the predicted id map. Writes nothing. The token binds the closure and the store length."""
    cl = closure(desk, ck); st = R.ResearchStore(desk.root)
    pred = _predict_ids(st, cl) if cl["state"] == "READY" else {}
    tok = w.digest({"closure": cl["closure_digest"], "name": R.clean_text(name, 160), "store_records": cl["store_records"]})
    return {"closure": cl, "predicted_id_map": pred, "token": tok, "note": "ids are predicted from the store as it is now; saving re-checks that nothing changed"}


def _rewrite(o, idmap: dict):
    """Replace (old id, rev) references with the new copy's (id, 1)."""
    if isinstance(o, dict):
        o = {k: _rewrite(v, idmap) for k, v in o.items()}
        idk = next((k for k in ID_KEYS if isinstance(o.get(k), str)), None); rvk = next((k for k in REV_KEYS if isinstance(o.get(k), int)), None)
        if idk and rvk and (o[idk], o[rvk]) in idmap:
            new = idmap[(o[idk], o[rvk])]; o[idk], o[rvk] = new[0], new[1]
        return o
    if isinstance(o, list):
        return [_rewrite(v, idmap) for v in o]
    return o


def fork(desk, ck: dict, *, name: str, token: str, _interrupt_after: int | None = None) -> dict:
    """Create the fork, or complete an interrupted one with the same checkpoint, name and closure."""
    st = R.ResearchStore(desk.root); pv = preview(desk, ck, name=name); cl = pv["closure"]
    if cl["state"] != "READY":
        raise DeltaRefusal("FORK_REFUSED", f"the closure has unresolved or refused records: {[(x.get('kind'), x['id'], x.get('rule')) for x in cl['refused']] + [(x['id'], x['rev'], x.get('reason')) for x in cl['unresolved']]}; nothing was written")
    txn = w.digest({"checkpoint": cl["checkpoint"], "name": R.clean_text(name, 160), "closure": cl["closure_digest"]})[:16]
    existing = [r for r in st.records("FORK_TXN") if r["body"].get("txn") == txn]
    if not existing and token != pv["token"]:
        raise DeltaRefusal("FORK_STALE_PREVIEW", "the store or the closure changed since the preview; preview again (nothing was written)")
    if existing and existing[-1]["body"]["state"] == "COMPLETE":
        return {"state": "ALREADY_COMPLETE", "txn": txn, "project": existing[-1]["body"]["project"], "id_map": existing[-1]["body"]["id_map"]}
    t0 = existing[0] if existing else st.save("FORK_TXN", {"schema": TXN_SCHEMA, "txn": txn, "state": "STARTED", "checkpoint": cl["checkpoint"], "closure_digest": cl["closure_digest"], "copies": [f'{r["id"]}@{r["rev"]}' for r in cl["records"] if r["rule"] == "COPY"]}, name=f"Fork {txn}")
    b = ck["body"]
    proj = P.create(desk, name=name, question=b["question"], cutoff=b.get("cutoff") or "", notes=b.get("notes") or "", members=[], actions=copy.deepcopy(b.get("actions") or []),
                    forked_from={"project": b["project"], "checkpoint": ck["id"], "checkpoint_rev": ck["revision"], "txn": txn, "fork_state": "IN_PROGRESS"})
    idmap, written = {}, 0
    by = {_key(r): r for r in st.records()}
    for row in cl["records"]:
        if row["rule"] != "COPY":
            continue
        src = by[(row["id"], row["rev"])]
        body = _rewrite(copy.deepcopy(src["body"]), idmap)
        if "project" in body or row["kind"] in PROJECT_SCOPED:
            body["project"] = proj["id"]
        body["fork"] = {"txn": txn, "copied_from": {"id": row["id"], "rev": row["rev"]}, "provenance_only": True, "owner_state_at_source": "inert: owner decisions are never inherited"}
        if body.get("revision_txn"):                                         # R03-16: a committed revision's child is an ordinary draft in the fork
            body["fork"]["source_revision_txn"] = body.pop("revision_txn")
        if _interrupt_after is not None and written >= _interrupt_after:
            raise DeltaRefusal("FORK_INTERRUPTED_TEST", f"test interruption after {written} copies")
        body = _refresh(desk, row["kind"], body)
        new = st.save(row["kind"], body, name=src["name"]); idmap[(row["id"], row["rev"])] = (new["id"], new["revision"]); written += 1
    members = []
    for m in b.get("members") or []:
        k = (m["id"], int(m["rev"])) if m.get("rev") and P.RESEARCH_KIND.get(m["kind"]) else None
        members.append(dict(m, id=idmap[k][0], rev=idmap[k][1]) if k in idmap else dict(m))
    pb = copy.deepcopy(proj["body"]); pb["members"] = members; pb["shelf"] = copy.deepcopy(b.get("shelf") or [])
    pb["forked_from"] = dict(pb["forked_from"], fork_state="COMPLETE", id_map={f"{k[0]}@{k[1]}": f"{v[0]}@{v[1]}" for k, v in idmap.items()})
    proj2 = P.revise(desk, proj, pb)
    st.save("FORK_TXN", dict(t0["body"], state="COMPLETE", project=proj2["id"], id_map=pb["forked_from"]["id_map"]), parent=t0, name=t0["name"])
    return {"state": "COMPLETE", "txn": txn, "project": proj2["id"], "project_rev": proj2["revision"], "id_map": pb["forked_from"]["id_map"], "selection_rule": cl["selection_rule"]}


def _refresh(desk, kind, body):
    """A comparison or witness fingerprint embeds record ids; in the fork it is recomputed at the same pinned versions (with the new
    ids) and the source fingerprint is kept as provenance. The financial projection check below compares the two."""
    from v9.delta import financing as F, paycal as PC
    st = R.ResearchStore(desk.root)
    if kind == "FIN_COMPARISON":
        cal_rec = st.get(body["calendar"]["id"], body["calendar"]["rev"]); alt_recs = [st.get(a["id"], a["rev"]) for a in body["alternatives"]]
        cal = {k: v for k, v in cal_rec["body"].items() if k not in ("project", "derived_from", "fork")}
        body["fork"]["source_result_digest"] = body["result"]["result_digest"]
        body["result"] = F.compare(cal, [{k: v for k, v in F._alt_body(r).items() if k != "fork"} for r in alt_recs], question=body["question"], basis=body.get("basis"))
        body["calendar"]["digest"] = PC.digest(cal); body["alternatives"] = [{"id": r["id"], "rev": r["revision"], "digest": w.digest({k: v for k, v in F._alt_body(r).items() if k != "fork"})} for r in alt_recs]
    if kind == "NOTE" and body.get("schema") == "yuclaw.funding-brief/1":           # R03-16B-FIX: a saved plan brief is recomposed from the forked plan
        from v9.delta import fbrief as FB
        again = FB.compose(desk, st.get(body["plan"]["id"], body["plan"]["rev"]))
        body["fork"]["source_brief_digest"] = body.get("brief_digest"); body["fork"]["source_result_digest"] = body.get("result_digest")
        body.update({k: v for k, v in again.items() if k != "project"})
    if kind == "NOTE" and body.get("schema") == "yuclaw.plan-financing-terms/1":     # R03-49 wd: saved terms re-pinned to the forked plan version
        from v9.delta import fterms as FTM
        pr = st.get(body["plan"]["id"], body["plan"]["rev"]); again, _rd = FTM.compose(pr, body.get("debt"), body.get("dilution"))
        body["fork"]["source_reading_digest"] = body.get("reading_digest"); body["fork"]["source_plan_digest"] = (body.get("plan") or {}).get("digest")
        body.update({k: v for k, v in again.items() if k not in ("project", "fork")})
    if kind == "WITNESS":
        cal_rec = st.get(body["calendar"]["id"], body["calendar"]["rev"]); cal = {k: v for k, v in cal_rec["body"].items() if k not in ("project", "derived_from", "fork")}
        for a in body["alternatives"]:
            ab = {k: v for k, v in F._alt_body(st.get(a["id"], a["rev"])).items() if k != "fork"}; cal["items"] += F._items_for(ab, F.preview(ab), True, cal.get("horizon_end"))
        again = PC.run(cal); body["fork"]["source_result_digest"] = body.get("result_digest"); body["result_digest"] = again["result"]["result_digest"]; body["calendar_digest"] = again["calendar_digest"]
    return body


def status(desk, txn: str) -> dict:
    st = R.ResearchStore(desk.root); ts = [r for r in st.records("FORK_TXN") if r["body"].get("txn") == txn]
    if not ts:
        return {"state": "UNKNOWN_TRANSACTION"}
    last = st.history(ts[0]["id"])[-1]
    if last["body"]["state"] == "COMPLETE":
        return {"state": "COMPLETE", "project": last["body"]["project"]}
    copies = [r for r in st.records() if (r["body"] or {}).get("fork", {}).get("txn") == txn]
    base = {"copies_written": len(copies), "copies_planned": len(last["body"]["copies"])}
    try:                                                                        # R03-42 wb (IR41-S3-05): a retry completes the transaction only when the
        cl = closure(desk, st.get(last["body"]["checkpoint"]["id"], last["body"]["checkpoint"]["rev"]))     # checkpoint's closure is still READY and the same
    except DeltaRefusal as exc:                                                 # one the transaction recorded (fork() derives the transaction id from it)
        from v9.delta.contracts import READ_FAILURES
        if exc.code in READ_FAILURES:
            raise
        return dict(base, state="INCOMPLETE_NOT_RESUMABLE", reason="CHECKPOINT_UNREADABLE", refused=[], code=exc.code, recovery=NOT_RESUMABLE)
    if cl["state"] != "READY":
        return dict(base, state="INCOMPLETE_NOT_RESUMABLE", reason="CLOSURE_REFUSED", refused=[{k: x.get(k) for k in ("kind", "id", "rev", "rule")} for x in cl["refused"]],
                    unresolved=cl["unresolved"], recovery=NOT_RESUMABLE)
    if cl["closure_digest"] != last["body"].get("closure_digest"):
        return dict(base, state="INCOMPLETE_NOT_RESUMABLE", reason="CLOSURE_CHANGED", refused=[], recovery=NOT_RESUMABLE)
    return dict(base, state="INCOMPLETE_TRANSACTION", recovery="run the same fork again: it completes this transaction")


NOT_RESUMABLE = ("this build cannot complete it: what the checkpoint depends on can no longer be copied as it was when the fork started. The records the fork "
                 "already wrote are kept as they are and nothing is deleted; the incomplete project stays marked incomplete. To fork this project, resolve what "
                 "the preview of a new fork lists (an older payment calendar is migrated to payment-calendar/3), save a new checkpoint and fork that one")


def incomplete_projects(desk) -> set:
    out = set()
    for r in P.current(desk):
        if ((r["body"].get("forked_from") or {}).get("fork_state")) == "IN_PROGRESS":
            out.add(r["id"])
    return out


# ---------------------------------------------------------------- equality: canonical projections + reference integrity
def projection_of(rec: dict) -> dict:
    b = {k: v for k, v in rec["body"].items() if k not in ("project", "fork", "revision_txn")}             # R03-16: a transaction tag is provenance, not content
    if rec["kind"] == "FUNDING_PLAN":                     # R03-16: an item's association record id/rev is a reference (checked separately), not financial content
        b = copy.deepcopy(b)
        for x in FP._context_items(b):
            for fld in ("context_ref", "context_detached", "ref"):                 # R03-16B-FIX: a SOURCE item's {id, rev} reference too
                if isinstance(x.get(fld), dict):
                    x[fld] = {k: v for k, v in x[fld].items() if k not in ("id", "rev")}
            if isinstance(x.get("context_warning"), dict):                        # R03-16B-FIX: the warning's references are provenance, not content
                x["context_warning"] = {k: v for k, v in x["context_warning"].items() if k not in ("from", "to")}
        for a in b.get("actions") or []:                                           # R03-22: a sourced amount's / event evidence's {id, rev} is a reference too
            if isinstance(a.get("amount_sources"), list):
                a["amount_sources"] = [dict(s_, id="@ref", rev=1) if isinstance(s_, dict) else s_ for s_ in a["amount_sources"]]      # shape kept: the plan still validates
            for part, v_ in list((a.get("event_support") or {}).items()):
                if isinstance(v_, dict) and isinstance(v_.get("ref"), dict):
                    a["event_support"][part] = dict(v_, ref=dict(v_["ref"], id="@ref", rev=1))
            if isinstance(a.get("chronology"), list):
                a["chronology"] = [dict(ev, ref=dict(ev["ref"], id="@ref", rev=1)) if isinstance(ev, dict) and isinstance(ev.get("ref"), dict) else ev for ev in a["chronology"]]
        return {"kind": rec["kind"], "projection": FP.projection(FP.plan_body({"body": b}))["projection_digest"]}
    if rec["kind"] == "FINANCING":
        from v9.delta import financing as F
        a = {k: v for k, v in b.items() if k not in ("preview_digest",)}
        return {"kind": rec["kind"], "projection": F.preview(a)["preview_digest"]}
    if rec["kind"] == "SCHEDULE":
        from v9.delta import paycal as PC
        cal = {k: v for k, v in b.items() if k not in ("derived_from",)}
        return {"kind": rec["kind"], "projection": w.digest({"calendar": FP._strip(cal), "result": PC.run(cal)["result"]["result_digest"]})}
    if rec["kind"] == "NOTE" and b.get("schema") in ("yuclaw.funding-brief/1", "yuclaw.plan-financing-terms/1"):      # R03-16B-FIX (R03-49 wd: saved terms too): plan digests embed the forked plan's references; the plan itself is compared on its own row
        b = dict(b, plan={k: v for k, v in (b.get("plan") or {}).items() if k not in ("digest", "fin_digest")})
    if rec["kind"] in ("FIN_COMPARISON", "WITNESS", "NOTE"):
        # record digests here (an alternative's digest, a result digest) embed record ids; the values they summarise are compared directly
        return {"kind": rec["kind"], "projection": w.digest(FP._strip(_unlink(_no_record_digests(b))))}
    return {"kind": rec["kind"], "projection": w.digest(FP._strip(_unlink(b)))}


def _no_record_digests(o, parent=""):
    if isinstance(o, dict):
        return {k: _no_record_digests(v, k) for k, v in o.items() if not (k in ("result_digest", "calendar_digest", "brief_digest", "trace_digest") or (k == "digest" and parent == "alternatives"))}
    if isinstance(o, list):
        return [_no_record_digests(v, parent) for v in o]
    return o


def _unlink(o):
    """Reference ids/revisions are checked by the reference-integrity assertions, not by the projection."""
    if isinstance(o, dict):
        return {k: _unlink(v) for k, v in o.items() if not (k in ID_KEYS + REV_KEYS and isinstance(v, (str, int)) and not isinstance(v, bool))}
    if isinstance(o, list):
        return [_unlink(v) for v in o]
    return o


def verify(desk, result: dict) -> dict:
    """After a fork, before any edit: every copy's canonical projection equals its source's; the id map is total and injective;
    references resolve; provenance names the checkpoint; no owner authority was copied."""
    st = R.ResearchStore(desk.root); rows = []; ok = True
    imap = result["id_map"]; news = list(imap.values())
    injective = len(set(news)) == len(news)
    for old, new in imap.items():
        a = st.get(*old.split("@")); b_ = st.get(*new.split("@"))
        pa, pb = projection_of(a), projection_of(b_)
        prov = (b_["body"].get("fork") or {}).get("copied_from") == {"id": a["id"], "rev": a["revision"]}
        refs_ok = not any(f"{d[0]}@{d[1]}" in imap for d in _deps(b_["body"]))
        same = pa == pb
        rows.append({"old": old, "new": new, "kind": a["kind"], "projection_equal": same, "provenance_ok": prov, "references_rewritten": refs_ok, "owner_decision": b_["is_owner_decision"]})
        ok = ok and same and prov and refs_ok and not b_["is_owner_decision"]
    proj = P.get(desk, result["project"]); ff = proj["body"]["forked_from"]
    return {"state": "PASS" if ok and injective and ff.get("fork_state") == "COMPLETE" else "FAIL", "rows": rows, "id_map_injective": injective, "fork_state": ff.get("fork_state"), "checkpoint": {"id": ff["checkpoint"], "rev": ff["checkpoint_rev"]}}
