"""Transactional multi-change preview (V10 R03-13 W8). Up to ten proposed draft changes to calendars across up to twenty questions. Each row is validated on its own, the selected set is previewed exactly, and only a compatible subset can become a project checkpoint.
Intent and exact selected inputs are recorded before any result is published; publication is one project revision, so a reader sees all of a batch or none of it. Saving reviews no fact and adopts no source. Real watch reports never enter here."""
from __future__ import annotations

import copy
import fcntl
import pathlib
from decimal import Decimal as D

from v9.delta import operations as OP, paycal as PC, pcheck as CK, research as R, rproject as P, srcindex as SI, workspace as w
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.batch-preview/1"
MAX_CHANGES, MAX_QUESTIONS = 10, 20
OUTCOMES = ("NOT_SELECTED", "VALID", "DUPLICATE", "CONFLICTING", "MISSING_SOURCE", "INCOMPATIBLE_PERIOD", "INVALID_VALUE", "UNKNOWN_TARGET", "NO_CHANGE", "MISSING_DEPENDENCY")


def schedules(desk, rec) -> dict:
    st = R.ResearchStore(desk.root); out = {}
    for m in rec["body"]["members"]:
        if m["kind"] == "SCHEDULE":
            r = st.get(m["id"], m.get("rev")); out[m["id"]] = r
    return out


def _row_digest(r):
    return w.digest({k: r.get(k) for k in ("target", "item", "field", "new", "source", "period")})


def _single_row_problem(r, sched, desk) -> tuple | None:
    """What is wrong with this row on its own, before it is compared with any other row."""
    sc = sched.get(r["target"]); it = next((i for i in (sc or {"body": {"items": []}})["body"]["items"] if i["id"] == r["item"]), None)
    if sc is None or it is None:
        return "UNKNOWN_TARGET", f'{r["target"]}/{r["item"]} is not in this project'
    src = r.get("source") or {}
    if not src.get("sha") or not (SI.open_verified(desk.root, src["sha"]) or {}).get("raw"):
        return "MISSING_SOURCE", "the source document is not on file; nothing supports this change yet"
    if r["field"] == "amount":
        try:
            ok = D(str(r["new"])).is_finite() and D(str(r["new"])) >= 0
        except Exception:
            ok = False
        if not ok:
            return "INVALID_VALUE", f'{r["new"]!r} is not a non-negative amount'
    elif r["field"] != "date":
        return "INVALID_VALUE", f'{r["field"]} cannot be changed in a batch'
    if r.get("period") and it.get("period") and r["period"] != it["period"]:
        return "INCOMPATIBLE_PERIOD", f'proposal covers {r["period"]}, this item covers {it["period"]}'
    return None


def validate_rows(desk, rec, rows: list, selected: list | None = None) -> list:
    """Each row is decided on its own first. Only rows that are valid on their own, and selected, can conflict with or duplicate one another; a row is never dropped."""
    if len(rows) > MAX_CHANGES:
        raise DeltaRefusal("BATCH_LIMIT", f"at most {MAX_CHANGES} changes in one batch")
    sched = schedules(desk, rec); outs = []; seen = {}; targets = {}; lone = {r["id"]: _single_row_problem(r, sched, desk) for r in rows}
    counted = [r for r in rows if lone[r["id"]] is None and (selected is None or r["id"] in selected)]
    for r in counted:
        targets.setdefault((r["target"], r["item"], r["field"]), []).append(r)
    for r in rows:
        o = dict(r); p_ = lone[r["id"]]
        if p_:
            o.update(outcome=p_[0], why=p_[1]); outs.append(o); continue
        if selected is not None and r["id"] not in selected:
            o.update(outcome="NOT_SELECTED", why="not part of this selection"); outs.append(o); continue
        vs = {str(x["new"]) for x in targets[(r["target"], r["item"], r["field"])]}
        if len(vs) > 1:
            o.update(outcome="CONFLICTING", why=f'other selected rows set this same item to a different value: {sorted(vs)}'); outs.append(o); continue
        dg = _row_digest(r)
        if dg in seen:
            o.update(outcome="DUPLICATE", why=f'same as row {seen[dg]}'); outs.append(o); continue
        seen[dg] = r["id"]
        it = next(i for i in sched[r["target"]]["body"]["items"] if i["id"] == r["item"])
        if str(it.get(r["field"])) == str(r["new"]):
            o.update(outcome="NO_CHANGE", why="this is already the value in the calendar"); outs.append(o); continue
        o["outcome"] = "VALID"; outs.append(o)
    return outs


def _cal(rec):
    return {k: v for k, v in rec["body"].items() if k not in ("project", "derived_from")}


def _first_changed(a_rows, b_rows):
    for x, y in zip(a_rows, b_rows):
        if (x["id"], x["date"], x.get("balances_after")) != (y["id"], y["date"], y.get("balances_after")):
            return {"event": y["id"], "date": y["date"], "was": x.get("balances_after"), "now": y.get("balances_after")}
    if len(a_rows) != len(b_rows):
        return {"event": "count differs", "date": None}
    return None


def preview(desk, rec, rows: list, selected: list | None = None) -> dict:
    """What the selected rows would do. `composition` is ALL_VALID only if every selected row is VALID and the selection includes every declared dependency. Everything else is listed, not dropped."""
    if sum(1 for m in rec["body"]["members"] if m["kind"] == "QUESTION") > MAX_QUESTIONS:
        raise DeltaRefusal("BATCH_LIMIT", f"at most {MAX_QUESTIONS} linked questions")
    v = validate_rows(desk, rec, rows, selected); sel_ids = [r["id"] for r in v] if selected is None else list(selected)
    by = {r["id"]: r for r in v}; bad_sel = [i for i in sel_ids if i not in by]
    if bad_sel:
        raise DeltaRefusal("BATCH_SELECT", f"unknown rows selected: {bad_sel}")
    for r in v:
        if r["id"] in sel_ids and r["outcome"] == "VALID":
            miss = [d for d in r.get("depends_on") or [] if d not in sel_ids]
            if miss:
                r["outcome"] = "MISSING_DEPENDENCY"; r["why"] = f"depends on rows not selected: {miss}"
    chosen = [by[i] for i in sel_ids]; invalid = [r for r in chosen if r["outcome"] != "VALID"]; apply_ = [r for r in chosen if r["outcome"] == "VALID"]
    sched = schedules(desk, rec); questions = []
    for sid, sc in sched.items():
        chg = [r for r in apply_ if r["target"] == sid]; base = _cal(sc); new = copy.deepcopy(base)
        for r in chg:
            new = PC.set_field(new, r["item"], r["field"], r["new"])
            if r.get("source"):
                next(i for i in new["items"] if i["id"] == r["item"])["source"] = r["source"]
        a, b = PC.run(base), PC.run(new)
        row = {"schedule": sid, "rev": sc["revision"], "name": sc["name"], "affected": bool(chg), "changes": [{"row": r["id"], "item": r["item"], "field": r["field"], "old": next(i for i in base["items"] if i["id"] == r["item"]).get(r["field"]), "new": r["new"], "source": r.get("source")} for r in chg], "old_digest": a["calendar_digest"], "new_digest": b["calendar_digest"], "old_status": a["status"], "new_status": b["status"], "old_worst": a["worst"], "new_worst": b["worst"], "first_changed_checkpoint": _first_changed(a["result"]["base"]["rows"], b["result"]["base"]["rows"]) if chg else None}
        questions.append(row)
    unlinked = [m for m in rec["body"]["members"] if m["kind"] == "QUESTION"]
    composition = "ALL_VALID" if chosen and not invalid else ("EMPTY" if not chosen else "INTERNALLY_INCONSISTENT")
    ident = {"project": rec["id"], "rev": rec["revision"], "rows": [{k: r.get(k) for k in ("id", "target", "item", "field", "new", "source", "period")} for r in chosen], "pins": sorted((q["schedule"], q["rev"], q["old_digest"]) for q in questions), "composition": composition}
    return {"schema": SCHEMA, "rows": v, "selected": sel_ids, "composition": composition, "invalid": [{"id": r["id"], "outcome": r["outcome"], "why": r.get("why")} for r in invalid], "questions": questions, "unaffected": [q["schedule"] for q in questions if not q["affected"]], "questions_not_linked_to_a_calendar": [m["id"] for m in unlinked], "preview_id": w.digest(ident), "note": "A draft preview. Saving it creates a project checkpoint only; no source is adopted and no fact is reviewed."}


def _lock(desk, rec):
    p = pathlib.Path(desk.root) / "review" / f".batch.{rec['id']}.lock"; p.parent.mkdir(parents=True, exist_ok=True); return open(p, "a+")


def save(desk, rec, rows: list, selected: list, preview_id: str, *, note: str = "", fail_after: str | None = None) -> dict:
    """Publishes a compatible subset as one new draft checkpoint. Re-computes the preview; records the intent before writing. If interrupted, retrying reuses the same identity; two retries cannot publish two checkpoints or a mix."""
    store = R.ResearchStore(desk.root); req = {"project": rec["id"], "preview_id": preview_id}
    if not any(r_["body"].get("preview_id") == preview_id for r_ in store.records("BATCH")):      # R03-44 yf (XA-INT-B4): an inconsistent or stale request is
        cur0 = P.get(desk, rec["id"]); p0 = preview(desk, cur0 if cur0["revision"] == rec["revision"] else rec, rows, selected)       # refused BEFORE anything is
        if p0["composition"] != "ALL_VALID":                                                       # created (not even the lock file); the same checks run
            raise DeltaRefusal("BATCH_INCONSISTENT", "this selection is not internally consistent: " + "; ".join(f'{x["id"]}: {x["outcome"]}' for x in p0["invalid"]) + ". Nothing was saved. Choose a compatible subset and preview it.")
        if p0["preview_id"] != preview_id or cur0["revision"] != rec["revision"]:                  # again under the lock below
            raise DeltaRefusal("PREVIEW_STALE", "the project or a selected row changed after this preview; preview this selection again")
    with _lock(desk, rec) as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            cur = P.get(desk, rec["id"]); bt_old = next((r_ for r_ in reversed(store.records("BATCH")) if r_["body"]["preview_id"] == preview_id), None)
            if bt_old is not None:
                ck_old = next((c for c in reversed(store.records("CHECKPOINT")) if c["body"].get("batch") == bt_old["id"]), None)
                last_old = store.history(bt_old["id"])[-1]
                if (ck_old is not None and not last_old["body"].get("published") and cur["revision"] == last_old["body"].get("project_rev_before")
                        and not any(x["id"] == ck_old["id"] for x in cur["body"].get("checkpoints") or [])):
                    # R03-44 yf (XA-INT-B8b): killed after its checkpoint was written, before the project listed it. The retry completes THAT
                    # attempt (same checkpoint identity, as the save contract states) instead of writing a second checkpoint and leaving the
                    # first one unattached. A different note on the retry is a new revision of the same checkpoint (history kept).
                    p = preview(desk, cur, rows, selected)
                    if p["preview_id"] != preview_id or p["composition"] != "ALL_VALID":
                        raise DeltaRefusal("PREVIEW_STALE", "the project or a selected row changed after this preview; preview this selection again")
                    ck_old = store.history(ck_old["id"])[-1]; want = R.clean_text(note or f'batch {preview_id[:8]}', 2000)
                    if note and ck_old["body"].get("note") != want:
                        ck_old = store.save("CHECKPOINT", dict(ck_old["body"], note=want), parent=ck_old, name=ck_old.get("name") or "")
                    members = copy.deepcopy(cur["body"]["members"])
                    for sid, f_ in (last_old["body"].get("forks") or {}).items():
                        fr_ = store.get(f_["id"], f_["rev"])
                        for m in members:
                            if m["kind"] == "SCHEDULE" and m["id"] == sid:
                                m["id"] = fr_["id"]; m["rev"] = fr_["revision"]; m["label"] = fr_["name"]
                    after = CK.attach(desk, cur, ck_old, members=members)
                    pub = store.save("BATCH", dict(last_old["body"], published=True, checkpoint={"id": ck_old["id"], "rev": ck_old["revision"]}, project_rev_after=after["revision"], completed_on_retry=True), parent=last_old)
                    return {"batch": pub, "checkpoint": ck_old, "project": after, "reused": False, "completed_stopped_attempt": True}     # published now
                if ck_old is not None and any(x["id"] == ck_old["id"] for x in cur["body"].get("checkpoints") or []):
                    last = store.history(bt_old["id"])[-1]
                    if not last["body"].get("published"):                    # R0338-BATCH-01: killed after the attach, before its own record said so
                        # R0338-IR-10: the revision in which ck_old was attached (the first project version listing it), not the revision at retry time
                        rev_after = next((h["revision"] for h in store.history(cur["id"]) if any(x["id"] == ck_old["id"] for x in h["body"].get("checkpoints") or [])), cur["revision"])
                        last = store.save("BATCH", dict(last["body"], published=True, checkpoint={"id": ck_old["id"], "rev": ck_old["revision"]}, project_rev_after=rev_after, completed_on_retry=True), parent=last)
                    return {"batch": last, "checkpoint": ck_old, "project": cur, "reused": True}
            p = preview(desk, cur if cur["revision"] == rec["revision"] else rec, rows, selected)
            if p["preview_id"] != preview_id:
                raise DeltaRefusal("PREVIEW_STALE", "the project or a selected row changed after this preview; preview this selection again")
            if p["composition"] != "ALL_VALID":
                raise DeltaRefusal("BATCH_INCONSISTENT", "this selection is not internally consistent: " + "; ".join(f'{x["id"]}: {x["outcome"]}' for x in p["invalid"]) + ". Nothing was saved. Choose a compatible subset and preview it.")
            if cur["revision"] != rec["revision"]:
                raise DeltaRefusal("PREVIEW_STALE", "the project changed after this preview; preview this selection again")
            with OP.track(desk.root, "BATCH_CHECKPOINT", req, label=f'batch for {rec["id"]} preview {preview_id}') as t:
                t.phase("CALCULATING"); sched = schedules(desk, cur); new_members = copy.deepcopy(cur["body"]["members"]); forks = {}
                for q in p["questions"]:
                    if not q["affected"]:
                        continue
                    base = sched[q["schedule"]]; cal = _cal(base)
                    for ch in q["changes"]:
                        cal = PC.set_field(cal, ch["item"], ch["field"], ch["new"])
                        if ch.get("source"):
                            next(i for i in cal["items"] if i["id"] == ch["item"])["source"] = ch["source"]
                    f = PC.save(desk, cal, derived_from={"batch": preview_id, "from_calendar": {"id": base["id"], "rev": base["revision"]}}, name=f'{base["name"]} · {preview_id[:8]}', project=cur["id"])
                    forks[q["schedule"]] = f
                    for m in new_members:
                        if m["kind"] == "SCHEDULE" and m["id"] == q["schedule"]:
                            m["id"] = f["id"]; m["rev"] = f["revision"]; m["label"] = f["name"]
                    if fail_after == "first_fork":
                        raise RuntimeError("simulated crash after the first draft fork")
                t.phase("PUBLISHING")
                if fail_after == "computed":
                    raise RuntimeError("simulated crash before publication")
                bt = store.save("BATCH", {"schema": SCHEMA + "#record", "project": cur["id"], "project_rev_before": cur["revision"], "preview_id": preview_id, "selected": selected, "rows": [{k: r.get(k) for k in ("id", "target", "item", "field", "new", "source", "period", "outcome")} for r in p["rows"]], "result": {"questions": p["questions"]}, "forks": {k: {"id": v["id"], "rev": v["revision"]} for k, v in forks.items()}, "note": R.clean_text(note, 2000), "adopts_nothing": True, "published": False}, name=f'Batch {preview_id[:8]}')
                ck = CK.save(desk, cur, note=note or f'batch {preview_id[:8]}', batch=bt["id"], members=new_members, parent_ck=_last_ck(store, cur))
                if fail_after == "before_publish":
                    raise RuntimeError("simulated crash before project publication")
                after = CK.attach(desk, cur, ck, members=new_members)                  # the one write that makes this batch visible
                if fail_after == "after_publish":
                    raise RuntimeError("simulated crash after publication")
                pub = store.save("BATCH", dict(bt["body"], published=True, checkpoint={"id": ck["id"], "rev": ck["revision"]}, project_rev_after=after["revision"]), parent=bt)
                t.done({"batch": pub["id"], "checkpoint": ck["id"]})
                return {"batch": pub, "checkpoint": ck, "project": after, "reused": False}
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def _last_ck(store, rec):
    cks = rec["body"].get("checkpoints") or []
    return store.get(cks[-1]["id"], cks[-1]["rev"]) if cks else None


def interrupted_state(desk, rec) -> dict | None:
    """Whether an operation for this project stopped before publishing. Diagnosable, retry-safe."""
    log = OP.OperationLog(pathlib.Path(desk.root) / "review" / "ops")
    key = f'batch for {rec["id"]} preview '; seen = set()
    # R0338-BATCH-01: only the latest attempt for a preview counts, and a published batch is never shown as interrupted (a killed attempt
    # that a retry completed kept the warning for ever).
    published = {r_["body"].get("preview_id") for r_ in R.ResearchStore(desk.root).records("BATCH") if r_["body"].get("published")}
    for st in reversed(log.all_states(200)):
        if st.get("kind") == "BATCH_CHECKPOINT" and str(st.get("label") or "").startswith(key):
            pv = str(st["label"]).rsplit(" ", 1)[-1]
            if pv in seen:
                continue
            seen.add(pv)
            if st.get("state") != "COMPLETED" and pv not in published:
                out = {"op_id": st.get("op_id"), "state": st.get("state"), "phase": st.get("phase"), "preview_id": pv, "unattached_checkpoints": []}
                store = R.ResearchStore(desk.root); attached = {c["id"] for c in rec["body"].get("checkpoints") or []}       # R03-44 yf (XA-INT-B8b): what the
                bts = {r_["id"] for r_ in store.records("BATCH") if r_["body"].get("preview_id") == pv}                    # stopped attempt left, named
                out["unattached_checkpoints"] = sorted({c["id"] for c in store.records("CHECKPOINT") if c["body"].get("batch") in bts and c["id"] not in attached})
                return out
    return None
