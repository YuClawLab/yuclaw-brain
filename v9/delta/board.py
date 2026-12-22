"""A pinned comparison board for one research question (V10 R03-11 W6). Up to four columns, each a named thesis version with an
optional recorded reading. Saving pins every version and the method; reopening recomputes from the pins and never substitutes
a newer version. Differences are shown numerically only on a common basis (bridge.compare_versions decides); otherwise the
blocking reason is named and no arithmetic is shown. Columns that use the same document are not independent corroboration.
Annotations are separate plain-text notes (research.NOTE), so a board never changes after saving."""
from __future__ import annotations

import copy

from v9.delta import bridge as BR, research as R, review_ws as RW, stress as S, thesis as T, thesis_view as TV, workspace as w
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.comparison-board/1"
EXPORT_SCHEMA = SCHEMA + "#export"
MAX_COLUMNS, MAX_NOTES, NOTE_LEN = 4, 50, 1000


def _column(desk, ref: dict) -> dict:
    """ref = {name, thesis_id, version, selection?}. The derived spec never gets saved; a selection is one recorded reading per question."""
    st = TV.store_for(desk); rec = st.get(ref["thesis_id"], int(ref["version"])); spec = rec["spec"]; case = st.case(spec["case"]["digest"])
    return _build(ref, spec, case)


def _build(ref, spec, case) -> dict:
    sel = ref.get("selection") or {}
    if sel:
        qs = {u["id"]: u for u in spec.get("unknowns", [])}
        for uid, i in sel.items():
            if uid not in qs or not 0 <= int(i) < len(qs[uid].get("candidates", [])):
                raise DeltaRefusal("BOARD_COLUMN", f"{ref['thesis_id']} v{ref['version']}: no recorded reading {uid}:{i}")
        s2 = BR.scenario_spec(spec, case, sel)
    else:
        s2 = copy.deepcopy(spec)
    a = T.engine_assumptions(s2); ev = T.evaluate(s2, case, a); sm = S.summary(s2, case, ev, a)
    slim = lambda t: None if not t else {k: t.get(k) for k in ("kind", "id", "period", "date", "margin")}
    src = sorted({s_.get("url") for s_ in case.get("sources", []) if s_.get("url")})
    return {"name": R.clean_text(ref.get("name") or ref["thesis_id"], 120), "thesis_id": ref["thesis_id"], "version": int(ref["version"]), "selection": sel, "spec_digest": spec["spec_digest"], "derived_spec_digest": s2.get("spec_digest"), "case_digest": spec["case"]["digest"], "case_version": case.get("version"),
            "cutoff": str(case.get("information_cutoff") or case.get("as_of") or ""), "horizon": [spec["from"], spec["through"]], "policy": spec["financing_policy"], "unit": spec["unit"], "currency": spec["currency"], "entity": spec["entity"], "operator": spec["operator"], "threshold": spec["threshold"],
            "result": {"status": sm["status"], "first_unmet": slim(sm["first_failure"]), "tightest": slim(sm["min_any"]), "terminal": slim(sm["terminal"]), "missing": sm["missing"]}, "sources": src, "review_state": "PENDING_OWNER_REVIEW",
            "changed_inputs": _changed(spec, case, a) if sel else [], "_spec": s2, "_case": case}


def _changed(spec, case, a):
    base = T.engine_assumptions(spec); out = []
    for k in ("opening_usable_cash", "operating_cash", "capex", "distributions", "interest_override", "additional_principal"):
        av, bv = a.get(k), base.get(k)
        if av == bv:
            continue
        if isinstance(av, dict) or isinstance(bv, dict):
            out += [{"path": f"{k}.{p}", "from": (bv or {}).get(p), "to": (av or {}).get(p)} for p in sorted(set(av or {}) | set(bv or {})) if (av or {}).get(p) != (bv or {}).get(p)]
        else:
            out.append({"path": k, "from": bv, "to": av})
    return out


def _pair(a: dict, b: dict) -> dict:
    """One comparison, column a → b. A numeric difference only on a common basis; otherwise the reason and no arithmetic."""
    cmp_ = BR.compare_versions({"thesis_id": a["thesis_id"], "version": a["version"]}, a["_spec"], a["_case"], {"thesis_id": b["thesis_id"], "version": b["version"]}, b["_spec"], b["_case"])
    comp = cmp_["compatibility"]; ma, mb = (a["result"]["tightest"] or {}).get("margin"), (b["result"]["tightest"] or {}).get("margin")
    return {"a": a["name"], "b": b["name"], "comparable": comp["comparable"], "blocking": comp["blocking"], "kind": cmp_["classification"]["kind"], "information": cmp_["classification"]["information"], "cutoff_audit": {k: v["status"] for k, v in cmp_["cutoff_audit"].items()},
            "margin_delta": (w.xdiff(mb, ma) if T.spec_full(a["_spec"]) else w.s(__import__("decimal").Decimal(mb) - __import__("decimal").Decimal(ma))) if comp["comparable"] and ma is not None and mb is not None else None, "suppressed": None if comp["comparable"] else "not on a common basis: no arithmetic between these columns",
            "bridge": {k: v for k, v in (cmp_.get("bridge") or {}).items() if k in ("status", "total", "start", "end", "order", "forward", "reverse", "statement", "reconciles")}, "case_inputs_changed": cmp_["classification"]["case_inputs_changed"], "thesis_inputs_changed": cmp_["classification"]["thesis_inputs_changed"]}


def shared_and_differs(cols: list[dict]) -> dict:
    srcs = [set(c["sources"]) for c in cols]; shared = sorted(set.intersection(*srcs)) if srcs else []
    same_case = len({c["case_digest"] for c in cols}) == 1; only_assumptions = same_case and any(c["selection"] for c in cols)
    return {"shared_sources": shared, "shared_count": len(shared), "independent_sources": sorted(set.union(*srcs) - set(shared)) if srcs else [], "same_case": same_case,
            "statement": ("These columns use the same documents; they are not independent corroboration of each other." if shared and same_case else
                          ("Some documents are shared; only the listed documents are independent between columns." if shared else "The columns share no document.")),
            "policy_only": bool(only_assumptions), "differs": [{"name": c["name"], "selection": c["selection"], "changed_inputs": c["changed_inputs"]} for c in cols]}


def build_board(desk, refs: list[dict]) -> dict:
    if not 1 <= len(refs) <= MAX_COLUMNS:
        raise DeltaRefusal("BOARD_COLUMNS", f"choose between 1 and {MAX_COLUMNS} drafts to compare")
    cols = [_column(desk, r) for r in refs]
    pairs = [_pair(cols[0], c) for c in cols[1:]]
    return _finish(cols, pairs)


def _finish(cols, pairs):
    public = [{k: v for k, v in c.items() if not k.startswith("_")} for c in cols]
    body = {"schema": SCHEMA, "columns": public, "reference": public[0]["name"], "pairs": pairs, "shared": shared_and_differs(cols), "method": {"bridge": BR.SCHEMA, "scenario_spec": "bridge.scenario_spec", "max_columns": MAX_COLUMNS}, "status": "DRAFT_NOT_A_DECISION", "not_a": "portfolio recommendation or approved model"}
    body["board_digest"] = w.digest({k: v for k, v in body.items() if k != "board_digest"})
    return body


def reopen(desk, record: dict) -> dict:
    """Recompute from the pins. Identical columns and results or NOT_REPRODUCED; missing pins are named, never replaced."""
    b = record["body"]; st = TV.store_for(desk); cols = []
    for c in b["columns"]:
        try:
            rec = st.get(c["thesis_id"], c["version"])
        except DeltaRefusal:
            return {"status": "PARENT_MISSING", "missing": c["name"], "reason": f"{c['thesis_id']} v{c['version']} is not in this workspace; nothing is substituted"}
        if rec["spec"]["spec_digest"] != c["spec_digest"]:
            return {"status": "PARENT_MISSING", "missing": c["name"], "reason": "the pinned version no longer matches its digest"}
        cols.append(_build({"name": c["name"], "thesis_id": c["thesis_id"], "version": c["version"], "selection": c.get("selection")}, rec["spec"], st.case(rec["spec"]["case"]["digest"])))
    again = _finish(cols, [_pair(cols[0], c) for c in cols[1:]])
    return {"status": "REPRODUCED" if again["board_digest"] == b["board_digest"] else "NOT_REPRODUCED", "board_digest": again["board_digest"], "columns": again["columns"], "pairs": again["pairs"], "shared": again["shared"]}


def rebase_preview(desk, record: dict) -> dict:
    """Which columns have newer drafts, what would become incompatible, which questions moved. Writes nothing."""
    b = record["body"]; st = TV.store_for(desk); out = []
    for c in b["columns"]:
        cur = st.get(c["thesis_id"])
        if cur["version"] == c["version"]:
            out.append({"column": c["name"], "state": "CURRENT", "pinned": c["version"], "latest": cur["version"]}); continue
        pinned = st.get(c["thesis_id"], c["version"])["spec"]; old_case = st.case(pinned["case"]["digest"]); nw = cur["spec"]; new_case = st.case(nw["case"]["digest"])
        comp = BR.compatibility(pinned, old_case, nw, new_case)
        unk_old, unk_new = {u["id"] for u in pinned.get("unknowns", [])}, {u["id"] for u in nw.get("unknowns", [])}
        sel_issue = [k for k in (c.get("selection") or {}) if k not in unk_new]
        res = T.evaluate(nw, new_case, T.engine_assumptions(nw))
        out.append({"column": c["name"], "state": "NEWER_DRAFT_AVAILABLE", "pinned": c["version"], "latest": cur["version"], "comparable_with_pin": comp["comparable"], "blocking": comp["blocking"], "new_status": res["status"], "new_binding_margin": res["binding_margin"], "questions_added": sorted(unk_new - unk_old), "questions_removed": sorted(unk_old - unk_new), "selections_no_longer_available": sel_issue})
    return {"schema": SCHEMA + "#rebase-preview", "board_id": record["id"], "columns": out, "any_newer": any(r["state"] != "CURRENT" for r in out), "statement": "the saved board is unchanged; accepting a rebase of a draft board would not accept its financial facts"}


def rebase(desk, record: dict, picks: dict | None = None, *, name=None) -> dict:
    """A new board revision pointing columns at their latest drafts (only those chosen). Earlier revisions stay. Draft only."""
    refs = []
    st = TV.store_for(desk)
    for c in record["body"]["columns"]:
        newest = st.get(c["thesis_id"])["version"]; use = newest if (picks is None or c["name"] in picks) else c["version"]
        refs.append({"name": c["name"], "thesis_id": c["thesis_id"], "version": use, "selection": c.get("selection")})
    body = build_board(desk, refs)
    return R.ResearchStore(desk.root).save("BOARD", body, parent=record, name=name or record.get("name", ""))


def annotate(desk, board_id: str, *, target: dict, text: str, label: str = "draft note") -> dict:
    """A plain-text note attached to one column, field or comparison. Never HTML; never a source statement."""
    st = R.ResearchStore(desk.root); rec = st.get(board_id)
    if rec["kind"] != "BOARD":
        raise DeltaRefusal("BOARD_NOTE", f"{board_id} is not a board")
    notes = [n for n in st.records("NOTE") if n["body"].get("board") == board_id]
    if len(notes) >= MAX_NOTES:
        raise DeltaRefusal("BOARD_NOTE", f"at most {MAX_NOTES} notes per board")
    txt = R.clean_text(text, NOTE_LEN)
    if not txt:
        raise DeltaRefusal("BOARD_NOTE", "the note is empty")
    allowed = {"column", "field", "comparison"}
    if not isinstance(target, dict) or not set(target) <= allowed or not target:
        raise DeltaRefusal("BOARD_NOTE", f"a note targets a {sorted(allowed)}")
    return st.save("NOTE", {"board": board_id, "board_revision": rec["revision"], "target": target, "text": txt, "label": R.clean_text(label, 60), "note_kind": "DRAFT_RESEARCH_NOTE", "is_evidence": False}, name="board note")


def notes(desk, board_id):
    return [n for n in R.ResearchStore(desk.root).records("NOTE") if n["body"].get("board") == board_id]


def export_blob(desk, record: dict) -> dict:
    b = record["body"]; st = TV.store_for(desk); bundles = []
    for c in b["columns"]:
        rec = st.get(c["thesis_id"], c["version"])
        bundles.append({"name": c["name"], "spec": rec["spec"], "case": st.case(rec["spec"]["case"]["digest"])})
    return {"schema": EXPORT_SCHEMA, "record": {k: record.get(k) for k in ("id", "revision", "parent_revision", "name", "created_at", "record_digest")}, "body": b, "bundles": bundles, "notes": [{"target": n["body"]["target"], "text": n["body"]["text"], "label": n["body"].get("label")} for n in notes(desk, record["id"])], "authority": "NONE — notes are research text; no approval travels with a board"}


def replay_export(blob: dict) -> dict:
    if blob.get("schema") != EXPORT_SCHEMA:
        raise DeltaRefusal("BOARD_EXPORT", f"unsupported board export {blob.get('schema')!r}")
    bad = R.authority_fields({k: blob.get(k) for k in ("body", "record", "notes")})
    if bad:
        raise DeltaRefusal("BOARD_AUTHORITY_REFUSED", f"authority-like fields in a board export: {bad[:5]}")
    by = {b["name"]: b for b in blob["bundles"]}; cols = [_build({"name": c["name"], "thesis_id": c["thesis_id"], "version": c["version"], "selection": c.get("selection")}, by[c["name"]]["spec"], by[c["name"]]["case"]) for c in blob["body"]["columns"]]
    again = _finish(cols, [_pair(cols[0], c) for c in cols[1:]])
    return {"status": "REPRODUCED" if again["board_digest"] == blob["body"]["board_digest"] else "NOT_REPRODUCED", "board_digest": again["board_digest"], "notes": len(blob.get("notes", []))}
