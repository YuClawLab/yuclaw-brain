"""Versioned project checkpoints and comparisons (V10 R03-13 W11). A checkpoint pins, by version, what a project consists of at a moment, including what is unresolved. A later edit adds a revision; an old reference keeps its meaning.
A comparison classifies what changed by substance. A display or translation edit is not a financial change."""
from __future__ import annotations

import copy

from v9.delta import paycal as PC, research as R, rproject as P
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.project-checkpoint/1"
CLASSES = ("SOURCE_IDENTITY_SAME_NUMBER", "NUMERIC_INPUT", "CALENDAR_TIMING", "PERIOD_OR_BASIS", "CONDITION_RESULT", "DRAFT_NOTE", "LANGUAGE_ONLY")
PIN_KINDS = ("SCHEDULE", "BRIDGE", "RECON", "FRONTIER", "WORKPLAN", "WB_RETURN", "BOARD", "SOURCE_REQUEST")


def _pin_member(desk, m):
    if m["kind"] in P.RESEARCH_KIND and not m.get("rev"):
        try:
            return dict(m, rev=R.ResearchStore(desk.root).get(m["id"])["revision"])
        except DeltaRefusal:
            return dict(m)
    if m["kind"] == "QUESTION" and not m.get("rev"):
        s_ = P.member_state(desk, m)
        return dict(m, rev=s_.get("rev")) if s_.get("rev") else dict(m)
    return dict(m)


def results(desk, members: list) -> dict:
    """Calendar outcomes at these exact versions."""
    out = {}
    st = R.ResearchStore(desk.root)
    for m in members:
        if m["kind"] == "SCHEDULE" and m.get("rev"):
            try:
                r = st.get(m["id"], m["rev"]); run = PC.run(_engine_cal(r["body"])); w = run["worst"]
                out[m["id"]] = {"rev": m["rev"], "status": run["status"], "first_failure": w["first_failure"], "slack": w["slack"], "end_total": w["end_total"], "aggregate_end": w["aggregate_end"], "digest": run["calendar_digest"], "result_digest": run["result"]["result_digest"], "unknown_not_simulated": [x["id"] for x in run["unknown_not_simulated"]]}
            except DeltaRefusal as exc:
                out[m["id"]] = {"rev": m["rev"], "status": "NOT_EVALUATED", "reason": str(exc)}
            # R03-43 xc (R0341-FX-01, surface 32 of 32): a stored result computed from a payment-calendar/1 or /2 whose rate is stated from_per_to
            # carries the disclosure beside it (additive field, contracts.ADDITIVE_FIELDS_R0343_XC); every other stored result is byte-identical
            try:
                b_ = _engine_cal(st.get(m["id"], m["rev"])["body"])
            except DeltaRefusal:
                b_ = None
            if b_ is not None and PC.undeclared_quotation(b_):
                out[m["id"]][QND_KEY] = _qnd(b_)
    return out


def _engine_cal(b):
    return {k: v for k, v in b.items() if k not in ("project", "derived_from")}


QND_KEY = "quotation_not_declared"


def _qnd(body) -> dict:
    """R03-43 xc: the disclosure a checkpoint stores beside a result computed from a payment-calendar/1 or /2 whose rate is stated from_per_to:
    the reading used (the rate divided, as stated), the pre-R03-38 reading as history only (never a valid answer), the writer NOT_RECORDED."""
    from v9.delta import fxdisclose as FXD
    s = FXD.summary(body) or {}
    return {"items": s.get("items"), "schema": s.get("schema"), "reading": "AS_STATED_DIVIDED", "before_r03_38": s.get("before_r03_38"),
            "history_is_current_answer": False, "writer": FXD.WRITER_NOT_RECORDED, "explicit_migration_to": s.get("explicit_migration_to")}


def _without_qnd(results: dict) -> dict:
    """The stored results without the R03-43 additive disclosure (a checkpoint stored by an earlier build has none): used only to recognise a repeat."""
    return {k: ({f: x for f, x in v.items() if f != QND_KEY} if isinstance(v, dict) else v) for k, v in (results or {}).items()}


def save(desk, rec: dict, *, note: str = "", batch: str | None = None, members: list | None = None, shelf: list | None = None, parent_ck: dict | None = None) -> dict:
    return R.ResearchStore(desk.root).save("CHECKPOINT", _body(desk, rec, note=note, batch=batch, members=members, shelf=shelf, parent_ck=parent_ck), name=f'Checkpoint of {rec["name"]}')


def _body(desk, rec: dict, *, note: str = "", batch: str | None = None, members: list | None = None, shelf: list | None = None, parent_ck: dict | None = None) -> dict:
    ms = [_pin_member(desk, m) for m in (members if members is not None else rec["body"]["members"])]
    states = {f'{m["kind"]}:{m["id"]}': P.member_state(desk, m) for m in ms}; broken = [k for k, v in states.items() if v["state"] == "BROKEN"]
    body = {"schema": SCHEMA, "project": rec["id"], "project_rev": rec["revision"], "question": rec["body"]["question"], "cutoff": rec["body"]["cutoff"], "members": ms, "shelf": copy.deepcopy(rec["body"]["shelf"] if shelf is None else shelf), "notes": rec["body"]["notes"], "actions": copy.deepcopy(rec["body"]["actions"]), "results": results(desk, ms), "broken_references": broken, "note": R.clean_text(note, 2000), "batch": batch, "supersedes_checkpoint": (parent_ck or {}).get("id") if parent_ck else None, "draft": True,
            "closure_pins": _closure_pins(desk, rec["id"])}
    return body


def _closure_pins(desk, pid) -> list:
    """R03-15: the exact revisions of the project's financing and research drafts at this checkpoint, so a fork resolves them, not the latest."""
    from v9.delta import pfork as PF
    st = R.ResearchStore(desk.root)
    return [{"kind": r["kind"], "id": r["id"], "rev": r["revision"]} for k in PF.PROJECT_SCOPED for r in st.current(k) if (r["body"] or {}).get("project") == pid]


def attach(desk, rec: dict, ck: dict, *, members: list | None = None, shelf: list | None = None) -> dict:
    b = copy.deepcopy(rec["body"]); b["checkpoints"] = list(b.get("checkpoints") or []) + [{"id": ck["id"], "rev": ck["revision"], "note": ck["body"].get("note") or ""}]
    if members is not None:
        b["members"] = members
    if shelf is not None:
        b["shelf"] = shelf
    return P.revise(desk, rec, b)


def checkpoint_and_attach(desk, rec, *, note="", batch=None, members=None, shelf=None) -> tuple:
    parent = None
    if rec["body"].get("checkpoints"):
        last = rec["body"]["checkpoints"][-1]; parent = R.ResearchStore(desk.root).get(last["id"], last["rev"])
    if parent is not None and batch is None and members is None and shelf is None and parent["body"].get("project_rev") == rec["revision"] - 1:
        # R0338-CK-01: the same request again right after its own attach (a retry after a restart, a second click) found a new project
        # revision and wrote a second, identical checkpoint. When nothing but that attach changed, the attached checkpoint is returned.
        same = lambda b: {k: (_without_qnd(v) if k == "results" else v) for k, v in b.items() if k not in ("project_rev", "supersedes_checkpoint")}      # noqa: E731
        if same(_body(desk, rec, note=note, parent_ck=parent)) == same(parent["body"]) and _only_attach(desk, rec, parent):
            return parent, rec
    ck = save(desk, rec, note=note, batch=batch, members=members, shelf=shelf, parent_ck=parent)
    return ck, attach(desk, rec, ck, members=members, shelf=shelf)


def _only_attach(desk, rec, ck) -> bool:
    """True when the project's previous revision plus the attach of `ck` is exactly this revision."""
    try:
        prev = P.get(desk, rec["id"], rec["revision"] - 1)
    except DeltaRefusal:
        return False
    b = copy.deepcopy(prev["body"]); b["checkpoints"] = list(b.get("checkpoints") or []) + [{"id": ck["id"], "rev": ck["revision"], "note": ck["body"].get("note") or ""}]
    return b == rec["body"] and prev["name"] == rec["name"]


def open_(desk, ck: dict) -> dict:
    """The exact state saved: each member at its pinned version. Latest versions are never substituted."""
    st = R.ResearchStore(desk.root); out = []
    for m in ck["body"]["members"]:
        s_ = P.member_state(desk, m); row = {"member": m, "state": s_["state"], "reason": s_.get("reason")}
        if m["kind"] in P.RESEARCH_KIND and s_["state"] == "OK":
            row["record"] = st.get(m["id"], m["rev"])
        out.append(row)
    return {"checkpoint": ck, "members": out, "unresolved": ck["body"]["broken_references"] + [f'{k}:{x}' for k, v in ck["body"]["results"].items() for x in v.get("unknown_not_simulated", [])]}


def _items(desk, m):
    r = R.ResearchStore(desk.root).get(m["id"], m["rev"])
    return r, {i["id"]: i for i in r["body"]["items"]}


def _classify_item(i_a, i_b):
    out = []
    for f, c in (("amount", "NUMERIC_INPUT"), ("date", "CALENDAR_TIMING")):
        if str(i_a.get(f)) != str(i_b.get(f)):
            out.append({"class": c, "field": f, "a": i_a.get(f), "b": i_b.get(f)})
    if i_a.get("period") != i_b.get("period") or i_a.get("basis") != i_b.get("basis"):
        out.append({"class": "PERIOD_OR_BASIS", "field": "period_or_basis", "a": i_a.get("period") or i_a.get("basis"), "b": i_b.get("period") or i_b.get("basis")})
    if i_a.get("source") != i_b.get("source") and str(i_a.get("amount")) == str(i_b.get("amount")):
        out.append({"class": "SOURCE_IDENTITY_SAME_NUMBER", "field": "source", "a": i_a.get("source"), "b": i_b.get("source")})
    if i_a.get("label") != i_b.get("label"):
        out.append({"class": "LANGUAGE_ONLY", "field": "label", "a": i_a.get("label"), "b": i_b.get("label")})
    return out


def compare(desk, a: dict, b: dict) -> dict:
    """Two checkpoints, by what changed. Each schedule is matched by id, or through the record it was derived from."""
    rows = []; ma = {m["id"]: m for m in a["body"]["members"] if m["kind"] == "SCHEDULE"}; mb = {m["id"]: m for m in b["body"]["members"] if m["kind"] == "SCHEDULE"}
    st = R.ResearchStore(desk.root)
    origin = {}
    for mid, m in mb.items():
        d = (st.get(mid, m["rev"])["body"].get("derived_from") or {}).get("from_calendar") if m.get("rev") else None
        origin[mid] = d["id"] if d else None
    paired = []
    for mid, m in mb.items():
        pair = ma.get(mid) or ma.get(origin.get(mid) or "")
        if pair:
            paired.append((pair, m))
    first_changed = None
    for pa, pb in paired:
        ra, ia = _items(desk, pa); rb, ib = _items(desk, pb)
        for k in sorted(set(ia) | set(ib)):
            if k not in ia or k not in ib:
                rows.append({"class": "CALENDAR_TIMING", "schedule": pb["id"], "item": k, "field": "presence", "a": ia.get(k), "b": ib.get(k)}); continue
            rows += [dict(x, schedule=pb["id"], item=k) for x in _classify_item(ia[k], ib[k])]
        rsa, rsb = a["body"]["results"].get(pa["id"]) or {}, b["body"]["results"].get(pb["id"]) or {}
        if rsa and rsb and (rsa.get("status"), (rsa.get("first_failure") or {}).get("id"), rsa.get("slack")) != (rsb.get("status"), (rsb.get("first_failure") or {}).get("id"), rsb.get("slack")):
            row = {"class": "CONDITION_RESULT", "schedule": pb["id"], "item": None, "field": "condition", "a": rsa.get("status"), "b": rsb.get("status"), "slack_a": rsa.get("slack"), "slack_b": rsb.get("slack"), "first_failure_a": rsa.get("first_failure"), "first_failure_b": rsb.get("first_failure")}
            if (pa["id"], pa.get("rev")) == (pb["id"], pb.get("rev")):              # R03-42 wa (R0341-FX-01): the same pinned calendar version on both sides: no input
                row["basis"] = "SAME_CALENDAR_VERSION"                                 # changed; the stored results were computed under different readings (writer not recorded)
                from v9.delta import fxdisclose as FXD
                q_ = FXD.summary(rb["body"])
                if q_:
                    row["quotation_not_declared"] = {k: q_[k] for k in ("schema", "items", "current", "before_r03_38", "history_is_current_answer", "writer")}
            rows.append(row)
            first_changed = first_changed or {"schedule": pb["id"], "from": rsa.get("first_failure"), "to": rsb.get("first_failure")}
    plan_pairs, plans_only = _plan_rows(desk, a, b, rows)                    # R03-22 A03.02: funding plans pinned at each checkpoint are compared too
    if (a["body"].get("notes") or "") != (b["body"].get("notes") or "") or (a["body"].get("note") or "") != (b["body"].get("note") or ""):
        rows.append({"class": "DRAFT_NOTE", "schedule": None, "item": None, "field": "note", "a": a["body"].get("note"), "b": b["body"].get("note")})
    ma_ids, mb_ids = set(ma), set(mb)
    return {"a": a["id"], "b": b["id"], "rows": rows, "by_class": {c: sum(1 for r in rows if r["class"] == c) for c in CLASSES}, "first_changed": first_changed, "only_in_a": sorted(ma_ids - mb_ids - set(origin.values())), "only_in_b": sorted(x for x in mb_ids - ma_ids if not origin.get(x)), "plans_compared": plan_pairs, "plans_only": plans_only, "financial_change": any(r["class"] in ("NUMERIC_INPUT", "CALENDAR_TIMING", "CONDITION_RESULT", "PERIOD_OR_BASIS") for r in rows)}


_PLAN_FIELDS = ("amount", "gross", "principal", "cash_principal", "share_principal", "total_principal")


def _plan_items(body) -> dict:
    out = {}
    for p in (body.get("opening") or {}).get("pools") or []:
        out[f'pool {p.get("key")}'] = p
    for coll in ("obligations", "receipts", "actions"):
        for x in body.get(coll) or []:
            out[x.get("id")] = x
    return out


def _ref_of(x, f):
    refs = [x.get("context_ref"), x.get("ref") if isinstance(x.get("ref"), dict) else None] + [s_ for s_ in x.get("amount_sources") or [] if s_.get("target") == f]
    return [f'{r.get("id")}@{r.get("rev")}' for r in refs if isinstance(r, dict) and r.get("id")]


def _plan_rows(desk, a, b, rows) -> tuple:
    """Pairs each funding plan pinned at checkpoint b with the same plan (or the plan it was derived from) at checkpoint a, and adds rows
    for changed amounts (with the cited source version before and after), dates and results (end cash, payment states, statement)."""
    from v9.delta import fplan as F
    st = R.ResearchStore(desk.root)
    pa = {x["id"]: x for x in a["body"].get("closure_pins") or [] if x["kind"] == "FUNDING_PLAN"}; pb = {x["id"]: x for x in b["body"].get("closure_pins") or [] if x["kind"] == "FUNDING_PLAN"}
    pairs, used = [], set()
    for pid_, x in sorted(pb.items()):
        body_b = st.get(pid_, x["rev"])["body"]; dfb = body_b.get("derived_from") or {}
        par = (dfb.get("plan") or {}).get("id") or ((dfb.get("from_record") or {}).get("id") if (dfb.get("recovery_witness") or dfb.get("inverse")) else None)   # R0327-CKCMP-01: recovery/inverse drafts pair with their source plan
        y = pa.get(pid_) or pa.get(par or "")
        if not y:
            continue
        used.add(y["id"])
        if (y["id"], y["rev"]) == (pid_, x["rev"]):
            continue
        body_a = st.get(y["id"], y["rev"])["body"]; where = f'{body_b.get("label") or pid_} ({y["id"]} v{y["rev"]} → {pid_} v{x["rev"]})'
        ia, ib = _plan_items(body_a), _plan_items(body_b)
        for k in sorted(set(ia) | set(ib), key=str):
            if k not in ia or k not in ib:
                rows.append({"class": "NUMERIC_INPUT", "schedule": where, "item": k, "field": "presence", "a": bool(k in ia), "b": bool(k in ib)}); continue
            for f in _PLAN_FIELDS:
                va, vb = ia[k].get(f), ib[k].get(f)
                if va is None and vb is None:
                    continue
                ra, rb = _ref_of(ia[k], f), _ref_of(ib[k], f)
                if str(va) != str(vb):
                    rows.append({"class": "NUMERIC_INPUT", "schedule": where, "item": k, "field": f, "a": va, "b": vb, "source_a": ra, "source_b": rb, "origin_b": ib[k].get("origin")})
                elif ra != rb:
                    rows.append({"class": "SOURCE_IDENTITY_SAME_NUMBER", "schedule": where, "item": k, "field": f, "a": ra, "b": rb})
            if ia[k].get("date") != ib[k].get("date"):
                rows.append({"class": "CALENDAR_TIMING", "schedule": where, "item": k, "field": "date", "a": ia[k].get("date"), "b": ib[k].get("date")})
        try:
            r_a, r_b = F.run(F.plan_body({"body": body_a})), F.run(F.plan_body({"body": body_b}))
            s_a = (r_a.get("scenarios") or [{}])[0].get("outcomes") or {}; s_b = (r_b.get("scenarios") or [{}])[0].get("outcomes") or {}
            for fld, va, vb in (("end_cash", s_a.get("end_cash"), s_b.get("end_cash")), ("payment_states", r_a.get("obligation_states"), r_b.get("obligation_states")), ("statement", r_a["claim"]["state"], r_b["claim"]["state"])):
                if va != vb:
                    rows.append({"class": "CONDITION_RESULT", "schedule": where, "item": None, "field": fld, "a": va, "b": vb})
        except Exception as exc:                                                  # noqa: BLE001 — a plan that no longer runs is a stated result, never hidden
            rows.append({"class": "CONDITION_RESULT", "schedule": where, "item": None, "field": "run", "a": None, "b": f"NOT_RUN: {getattr(exc, 'code', type(exc).__name__)}"})
        pairs.append({"a": f'{y["id"]}@{y["rev"]}', "b": f'{pid_}@{x["rev"]}'})
    only = {"a": sorted(set(pa) - used), "b": sorted(k for k in pb if k not in pa and not any(p["b"].startswith(k + "@") for p in pairs))}
    return pairs, only


def fork(desk, ck: dict, *, name: str) -> dict:
    """A new draft project from an earlier checkpoint. The current project, its members and historical records are not touched."""
    b = ck["body"]
    r = P.create(desk, name=name, question=b["question"], cutoff=b.get("cutoff") or "", notes=b.get("notes") or "", members=b["members"], actions=copy.deepcopy(b.get("actions") or []), forked_from={"project": b["project"], "checkpoint": ck["id"], "checkpoint_rev": ck["revision"]})
    bb = copy.deepcopy(r["body"]); bb["shelf"] = copy.deepcopy(b.get("shelf") or [])
    return P.revise(desk, r, bb)
