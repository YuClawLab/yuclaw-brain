"""Material-change inbox (V10 R03-6 N3): what changed an answer, what depends on it, and what stayed the same.

A change card compares two journal versions of ONE thesis under the SAME condition and binds the chain
  source (title / url / publication time / retrieval time) → case input diff → condition result (old answer, new draft,
  first changed checkpoint) → dependent views (saved notebooks bound to the old version, stress requests, workbook
  proposals and their historical approvals)
with an explicit relation for each link (a binding found in a record, never a thematic guess). Other theses in the same
notebooks are reported as UNAFFECTED with their unchanged result digest when their cases cite none of the change's sources.

Classification: NEW_DISCLOSURE (later information cutoff), SOURCE_CORRECTION / METHOD_EXTENSION (same cutoff, the case's
own revision record), SCENARIO_POLICY_EDIT (same case, different scenario inputs), NO_FINANCIAL_CHANGE (different bytes or
metadata, identical financial inputs and result). Publication, period, retrieval and computation times are kept apart; a
page retrieved later does not prove it was available at an earlier cutoff.

intake() adds a new case version for one thesis: it computes first and writes only after the computation succeeded
(content-addressed case, idempotent journal), so a failed computation leaves no partial version, and repeating the same
intake creates no duplicate case, spec version or card. Old approvals are listed as historical records bound to their own
proposal; they are never revoked, rewritten or applied to a new draft."""
from __future__ import annotations

import copy

import fcntl
import json
import pathlib

from v9.delta import stress as S, thesis as T, workspace as w
from v9.delta.contracts import DeltaRefusal
from v9.delta.store import now_ts

CARD_SCHEMA = "yuclaw.change-card/1"
KINDS = ("NEW_DISCLOSURE", "SOURCE_CORRECTION", "METHOD_EXTENSION", "SCENARIO_POLICY_EDIT", "NO_FINANCIAL_CHANGE")
META = ("version", "as_of", "information_cutoff", "revision", "sources", "limitations", "label", "case_digest", "notes", "built_by", "built_at", "method")
COND = ("template", "operator", "threshold", "from", "through", "share_basis", "financing_policy")


def _cutoff(c):
    return c.get("information_cutoff") or c.get("as_of")


def _cutoff_later(a, b) -> bool:
    """R03-43 xa (IR42-09): cutoffs compared as instants (an offset or a fraction is not text); unreadable text keeps the text order."""
    from v9.delta import source_chrono as SC
    r_ = SC.cutoff_later(a, b)
    return str(a) > str(b) if r_ is None else r_


def _deep(x, pre=""):
    """Leaves of nested dicts AND lists (accounts.0.opening.value), so a change card names the changed number itself
    instead of a truncated serialisation of the whole list."""
    if isinstance(x, dict):
        for k, v in x.items():
            yield from _deep(v, f"{pre}.{k}" if pre else str(k))
    elif isinstance(x, list) and x and all(isinstance(v, (dict, list)) for v in x):
        for i, v in enumerate(x):
            yield from _deep(v, f"{pre}.{i}")
    else:
        yield pre, x


def input_diff(a: dict, b: dict, skip=META, limit=60) -> list[dict]:
    la = dict(_deep({k: v for k, v in a.items() if k not in skip})); lb = dict(_deep({k: v for k, v in b.items() if k not in skip}))
    fmt = lambda v: v if isinstance(v, (str, int, type(None))) else json.dumps(v, ensure_ascii=False, sort_keys=True)[:160]
    out = [{"path": p, "old": fmt(la.get(p)), "new": fmt(lb.get(p))} for p in sorted(set(la) | set(lb)) if la.get(p) != lb.get(p)]
    return out[:limit] + ([{"path": f"… {len(out) - limit} more", "old": None, "new": None}] if len(out) > limit else [])


def classify(so, co, sn, cn, ev_o, ev_n) -> tuple[str, str]:
    same_case = w.digest(co) == w.digest(cn)
    if same_case:
        return ("SCENARIO_POLICY_EDIT", "same case; the scenario inputs differ") if input_diff(so["base"], sn["base"], skip=()) else ("NO_FINANCIAL_CHANGE", "same case and inputs")
    if not input_diff(co, cn) and ev_o == ev_n:
        return "NO_FINANCIAL_CHANGE", "the case record changed only in metadata or bytes; financial inputs and the result are identical"
    rv = (cn.get("revision") or {}).get("kind", "")
    if _cutoff(cn) and _cutoff(co) and _cutoff_later(_cutoff(cn), _cutoff(co)):
        return "NEW_DISCLOSURE", f"information cutoff {_cutoff(co)} → {_cutoff(cn)}"
    if rv.startswith("CORRECTION"):
        return "SOURCE_CORRECTION", f"same cutoff; case revision {rv} (corrects v{(cn.get('revision') or {}).get('corrects_version')})"
    if rv.startswith("METHOD"):
        return "METHOD_EXTENSION", f"same cutoff; case revision {rv}"
    return "SOURCE_CORRECTION", "same or unstated cutoff; the case inputs differ (no revision kind recorded — treated as a correction for review)"


def result_digest(sm: dict) -> str:
    """Digest of the evaluated answer (status, timeline margins, first failure, terminal) — distinguishes two conditions on one case."""
    return w.digest({k: sm[k] for k in ("status", "first_failure", "terminal", "timeline")})


def _same_condition(old_spec, new_spec, old_case):
    ps = json.loads(json.dumps(old_spec))
    for k in COND:
        if k in new_spec:
            ps[k] = new_spec[k]
    if new_spec.get("from") not in [p["key"] for p in old_case["periods"]]:
        ps["from"] = old_spec["from"]
    ps.pop("spec_digest", None); ps["spec_digest"] = T.spec_digest(ps)
    return ps


def _first_changed(tl_o, tl_n):
    by = {(t["kind"], t.get("date") or t["id"]): t for t in tl_o}
    for t in tl_n:
        o = by.get((t["kind"], t.get("date") or t["id"]))
        if o is None or o.get("margin") != t.get("margin") or o.get("holds") != t.get("holds"):
            return {"checkpoint": t["id"], "date": t.get("date"), "old_margin": (o or {}).get("margin"), "new_margin": t.get("margin"), "old_holds": (o or {}).get("holds"), "new_holds": t.get("holds")}
    return None


def card(desk_root, thesis_id: str, old_version: int, new_version: int) -> dict:
    root = pathlib.Path(desk_root); st = T.ThesisStore(root / "theses")
    ro, rn = st.get(thesis_id, old_version), st.get(thesis_id, new_version)
    so, sn = ro["spec"], rn["spec"]; co, cn = st.case(so["case"]["digest"]), st.case(sn["case"]["digest"])
    ps = _same_condition(so, sn, co)
    ev_o = T.evaluate(ps, co, T.engine_assumptions(ps)); ev_n = T.evaluate(sn, cn, T.engine_assumptions(sn))
    sm_o, sm_n = S.summary(ps, co, ev_o), S.summary(sn, cn, ev_n)
    kind, why = classify(so, co, sn, cn, result_digest(sm_o), result_digest(sm_n))
    old_src = {s_.get("url") or s_.get("title") for s_ in co.get("sources", [])}
    new_src = [s_ for s_ in cn.get("sources", []) if (s_.get("url") or s_.get("title")) not in old_src]
    times = {"old": {"information_cutoff": _cutoff(co), "case_as_of": co.get("as_of"), "case_version": co.get("version")},
             "new": {"information_cutoff": _cutoff(cn), "case_as_of": cn.get("as_of"), "case_version": cn.get("version")},
             "sources": [{"title": s_.get("title"), "url": s_.get("url"), "published_or_available": s_.get("available_at"), "retrieved": s_.get("retrieved_at"), "period": s_.get("period")} for s_ in new_src],
             "computed_at": now_ts(),
             "rule": "publication/availability, period, retrieval and computation times are separate; retrieval after the cutoff does not prove availability at the cutoff"}
    late = [s_["title"] for s_ in times["sources"] if s_["retrieved"] and _cutoff(cn) and s_["published_or_available"] is None]
    if late:
        times["unproven_availability"] = late
    rp = root / "theses" / "replays" / f"{thesis_id}.json"; attribution = None
    if rp.exists():
        r_ = json.loads(rp.read_text())
        if sn.get("spec_digest") in r_.get("specs", []):
            attribution = {"steps": [{"step": s_["step"], "contribution": s_["contribution"]} for s_ in r_["attribution"]["steps"]], "total": r_["attribution"]["total"], "replay_file": rp.name}
    rv = cn.get("revision") or {}
    passages = [{"title": s_.get("title"), "url": s_.get("url"), "available_at": s_.get("available_at")} for s_ in (new_src or cn.get("sources", []))]
    for ob in cn.get("obligations", []):
        for e_ in ob.get("evidence", [])[:2]:
            if e_.get("quote") and e_.get("fact_id"):
                passages.append({"fact_id": e_["fact_id"], "quote": e_["quote"][:300], "url": e_.get("url")})
    c_ = {"schema": CARD_SCHEMA, "thesis_id": thesis_id, "entity": sn["entity"], "kind": kind, "kind_reason": why,
          "old": {"version": ro["version"], "spec_digest": so["spec_digest"], "case_digest": so["case"]["digest"], "status": ev_o["status"], "binding": [ev_o["binding_period"], ev_o["binding_margin"]],
                  "first_failure": sm_o["first_failure"], "terminal": sm_o["terminal"], "result_digest": result_digest(sm_o), "same_condition_spec": ps["spec_digest"]},
          "new": {"version": rn["version"], "spec_digest": sn["spec_digest"], "case_digest": sn["case"]["digest"], "status": ev_n["status"], "binding": [ev_n["binding_period"], ev_n["binding_margin"]],
                  "first_failure": sm_n["first_failure"], "terminal": sm_n["terminal"], "result_digest": result_digest(sm_n), "draft": True},
          "first_changed": _first_changed(sm_o["timeline"], sm_n["timeline"]), "case_input_changes": input_diff(co, cn), "scenario_input_changes": input_diff(so["base"], sn["base"], skip=()),
          "revision_note": {"en": " ".join(x for x in (rv.get("en"), (rv.get("changes") or {}).get("en") if isinstance(rv.get("changes"), dict) else rv.get("changes")) if x) or rn.get("note"),
                            "fr": " ".join(x for x in (rv.get("fr"), (rv.get("changes") or {}).get("fr") if isinstance(rv.get("changes"), dict) else None) if x) or None},
          "attribution": attribution, "controlling_passages": passages[:12], "times": times, "dependents": dependents(root, thesis_id, so, sn, new_src)}
    c_["card_key"] = w.digest({"thesis": thesis_id, "old": so["spec_digest"], "new": sn["spec_digest"]})
    return c_


def dependents(root, thesis_id, so, sn, new_src) -> dict:
    from v9.delta import notebook as N
    out = {"notebooks": [], "stress_requests": [], "workbook_approvals": [], "unaffected": []}
    nst = N.NotebookStore(root / "notebooks"); others = {}
    for nid in nst.ids():
        nb = nst.get(nid); b = (nb.get("bindings") or {}).get(thesis_id)
        if not b:
            continue
        stale = b.get("spec_digest") != sn["spec_digest"]
        out["notebooks"].append({"notebook_id": nid, "version": nb["version"], "bound_version": b.get("version"), "relation": "notebook binding names this thesis version",
                                 "status": "NEW_DRAFT_AVAILABLE" if stale else "CURRENT", "allocation_changed": False})
        for t2, b2 in (nb.get("bindings") or {}).items():
            if t2 != thesis_id:
                others.setdefault(t2, []).append(nid)
    ss = S.StressStore(root / "theses" / "stress")
    for r in ss.records():
        if r["request"].get("thesis_id") == thesis_id:
            out["stress_requests"].append({"stress_id": r["stress_id"], "bound_spec": r["request"]["spec_digest"][:12],
                                           "status": "BOUND_TO_THIS_VERSION" if r["request"]["spec_digest"] == sn["spec_digest"] else "BOUND_TO_ANOTHER_VERSION (kept; a new request is needed for the new draft)"})
    ap = root / "workbooks" / "approvals"
    if ap.exists():
        from v9.delta import xlupdate as X
        for a in X.ApprovalStore(ap, create=False).approvals():
            out["workbook_approvals"].append({"approval_id": a["approval_id"], "proposal_digest": a["proposal_digest"][:16], "fictional": a["fictional"],
                                              "status": "HISTORICAL — binds only its own proposal, workbook baseline and source versions; it cannot authorize a new draft"})
    st = T.ThesisStore(root / "theses"); srcs = {s_.get("url") for s_ in new_src if s_.get("url")}
    for t2, nids in sorted(others.items()):
        try:
            r2 = st.get(t2); s2 = r2["spec"]; c2 = st.case(s2["case"]["digest"])
        except DeltaRefusal:
            continue
        if s2["entity"] == sn["entity"]:
            continue                                                      # another thesis of the same company is not an independent comparison
        cites = srcs & {s_.get("url") for s_ in c2.get("sources", [])}
        ev2 = T.evaluate(s2, c2, T.engine_assumptions(s2))
        out["unaffected"].append({"thesis_id": t2, "entity": s2["entity"], "notebooks": sorted(set(nids)), "version": r2["version"], "result_digest": result_digest(S.summary(s2, c2, ev2)), "status": ev2["status"],
                                  "bound_spec_unchanged": (nst.get(sorted(set(nids))[0]).get("bindings") or {}).get(t2, {}).get("spec_digest") == s2["spec_digest"],
                                  "relation": "shares a notebook only" if not cites else "cites a source of this change", "affected": bool(cites)})
    return out


class ChangeStore:
    """Append-only change cards (desk/changes/cards.jsonl), one per (thesis, old spec, new spec); repeats return the existing card."""

    def __init__(self, root):
        self.root = pathlib.Path(root); self.path = self.root / "cards.jsonl"

    def records(self):
        from v9.delta import jsonl_tail as JT                                    # R0338-IR-02/IR-08: "\n" lines only; a torn last line is not a record
        return JT.records(self.path)

    def save(self, c_: dict) -> dict:
        self.root.mkdir(parents=True, exist_ok=True)                        # R03-37: the folder is created by the first write, never by reading
        with open(self.root / ".lock", "a+") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            try:
                old = next((r for r in self.records() if r["card"]["card_key"] == c_["card_key"]), None)
                if old:
                    return old
                n = len(self.records()) + 1
                rec = {"card_id": f"CH-{n}", "saved_at": now_ts(), "card": c_}
                from v9.delta import jsonl_tail as JT
                JT.seal(self.path)                                                 # R0338-IR-08: never glued onto a torn last line
                with open(self.path, "a") as f:
                    f.write(json.dumps(rec, sort_keys=True, ensure_ascii=False, default=str) + "\n")
                return rec
            finally:
                fcntl.flock(fh, fcntl.LOCK_UN)

    def get(self, card_id):
        r = next((r for r in self.records() if r["card_id"] == card_id), None)
        if r is None:
            raise DeltaRefusal("CHANGES", f"no change card {card_id}")
        return r


def _with_updates(spec: dict, case: dict, updates: list) -> dict:
    """Apply declared thesis-assumption updates (source rule `spec_path`) to a rebound spec: value + SOURCE origin."""
    if not updates:
        return spec
    new = copy.deepcopy(spec)
    for u in updates:
        parts = u["path"].split("."); cur = new["base"]
        for k in parts[:-1]:
            cur = cur[k]
        cur[parts[-1]] = u["value"]
        new["origins"] = [o for o in new.get("origins", []) if o.get("path") != u["path"]] + [u["origin"]]
    new.pop("spec_digest", None); T.validate(new, case); new["spec_digest"] = T.spec_digest(new)
    return new


def intake(desk_root, thesis_id: str, new_case: dict, *, note: str, fail_after: str | None = None, spec_updates: list | None = None) -> dict:
    """Bind a new case version to the latest spec of one thesis and record its change card. Computes before writing.
    `fail_after` ('case_saved' | 'spec_saved') injects a failure for recovery tests; a later call completes the same
    version once (the case file is content-addressed, the journal idempotent, a missing card is recreated)."""
    root = pathlib.Path(desk_root); st = T.ThesisStore(root / "theses"); cur = st.get(thesis_id); old = cur["spec"]
    if w.digest(new_case) == old["case"]["digest"]:
        cs = ChangeStore(root / "changes")
        prev = next((r for r in cs.records() if r["card"]["thesis_id"] == thesis_id and r["card"]["new"]["spec_digest"] == old["spec_digest"]), None)
        if prev is None and cur["version"] > 1 and st.get(thesis_id, cur["version"] - 1)["spec"]["case"]["digest"] != old["case"]["digest"]:
            prev = cs.save(card(root, thesis_id, cur["version"] - 1, cur["version"]))           # recovery: the card of an interrupted intake
            return {"status": "RECOVERED_CARD", "thesis_version": cur["version"], "card_id": prev["card_id"], "kind": prev["card"]["kind"]}
        return {"status": "ALREADY_CURRENT", "thesis_version": cur["version"], "card_id": prev["card_id"] if prev else None}
    new = _with_updates(T.rebind(old, new_case, note), new_case, spec_updates or [])     # validates against the new case
    T.evaluate(new, new_case, T.engine_assumptions(new))                  # a failing computation raises here: nothing written
    st.save_case(new_case)
    if fail_after == "case_saved":
        raise RuntimeError("injected failure after the case file was written (test)")
    rec = st.save(new, thesis_id=thesis_id, note=note)
    if fail_after == "spec_saved":
        raise RuntimeError("injected failure after the thesis version was written (test)")
    c_ = card(root, thesis_id, cur["version"], rec["version"])
    saved = ChangeStore(root / "changes").save(c_)
    return {"status": "NEW_DRAFT", "thesis_version": rec["version"], "card_id": saved["card_id"], "kind": c_["kind"]}


def watch_bindings(desk_root, receipts_dir) -> list[dict]:
    """Delivered industry-watch findings (watch_intake receipts) next to the change inbox. A finding is BOUND to a thesis
    only when a case of that thesis cites the very same document URL; otherwise it is UNBOUND — never attached by topic or
    ticker. A finding is a signal for research, not a source change: it creates no draft, case version or card."""
    root = pathlib.Path(desk_root); rd = pathlib.Path(receipts_dir); st = T.ThesisStore(root / "theses")
    cited = {}
    for tid in st.ids():
        c = st.case(st.get(tid)["spec"]["case"]["digest"])
        urls = {s_.get("url") for s_ in c.get("sources", [])} | {e_.get("url") for ob in c.get("obligations", []) for e_ in ob.get("evidence", [])}
        for u in urls - {None}:
            cited.setdefault(u, set()).add(tid)
    out = []
    for p in sorted(rd.glob("*.json")) if rd.is_dir() else []:
        rec = json.loads(p.read_text())
        if rec.get("ingested") != "INGESTED":
            continue
        for f in rec.get("findings", []):
            b = sorted(cited.get(f["source"], set()))
            out.append({"finding_id": f["id"], "source": f["source"], "publication_date": f.get("publication_date"), "event_date": f.get("event_date"), "evaluated": f.get("evaluated"),
                        "receipt": rec.get("intake_id"), "bound_theses": b, "status": "BOUND_SAME_DOCUMENT" if b else "UNBOUND",
                        "effect": "none until the cited filing itself is ingested as a new case version" if b else "no case cites this document: not attached by topic or ticker"})
    return out


# ---------------------------------------------------------------- R03-10 T6: live impact of a change card (computed when viewed; stored cards unchanged)
_ENGINE_CASE = {"accounts", "interest", "obligations", "long_obligations", "release_conditions", "shares", "periods", "window_years", "window_choices"}


def impact(desk, card: dict, limit: int = 8) -> dict:
    """What a change touches NOW: the source → condition path, bound notebooks (pinned selections and weights are never
    rewritten), saved draft scenarios, review records, workbook proposals, saved stress requests, and a bounded list of
    unaffected saved questions recomputed against the result stored on the card. Writes nothing."""
    from v9.delta import canada_view as CV, notebook as N, review_view as RV, review_ws as RW, workbook_view as WV
    root = desk.root; st = T.ThesisStore(root / "theses"); tid = card["thesis_id"]; newv = card["new"]["version"]; cur = st.get(tid)
    sn = st.get(tid, newv)["spec"]; ent = sn["entity"]
    out = {"schema": CARD_SCHEMA + "#impact", "thesis_id": tid, "card_new_version": newv, "current_version": cur["version"],
           "path": {"case_inputs": [i["path"] for i in card.get("case_input_changes", []) if i["path"].split(".")[0] in _ENGINE_CASE][:12],
                    "evidence_or_metadata_paths": sum(1 for i in card.get("case_input_changes", []) if i["path"].split(".")[0] not in _ENGINE_CASE),
                    "thesis_inputs": [i["path"] for i in card.get("scenario_input_changes", [])][:12],
                    "result": {"old": card["old"].get("status"), "new": card["new"].get("status"), "old_binding": card["old"].get("binding"), "new_binding": card["new"].get("binding")}},
           "notebooks": [], "scenarios": [], "review_records": [], "workbook_proposals": [], "stress_requests": [], "unaffected": [], "writes": "NONE"}
    cat = CV.catalog(desk); nst = N.NotebookStore(root / "notebooks")
    for nid in nst.ids():
        nb = nst.get(nid); b = (nb.get("bindings") or {}).get(tid)
        if not b:
            continue
        view = N.build(nb, cat, N.conditions_from_desk(root, cat))
        key = next((r_["issuer"] for r_ in view["matrix"] if any(c_.get("thesis_id") == tid for c_ in r_.get("conditions", []))), None)
        row = next((r_ for r_ in view["matrix"] if r_["issuer"] == key), None) if key else None
        out["notebooks"].append({"notebook_id": nid, "bound_version": b.get("version"), "status": "PINNED — newer draft available" if b.get("version") != cur["version"] else "CURRENT",
                                 "weights_unchanged": True, "issuer": key, "exposure_by_fund_and_basis": (row or {}).get("cells"), "snapshot_dates": view["dates"],
                                 "combined_status": (view.get("combined") or {}).get("status"), "note": "exposure is the issuer's weight in each fund's own basis (not a price effect or a loss)"})
    for r_ in RW.ScenarioStore(root / "review").latest(200):
        if r_["thesis"]["id"] == tid:
            out["scenarios"].append({"scenario_id": r_["scenario_id"], "revision": r_["revision"], "name": r_["name"], "pinned_version": r_["thesis"]["version"],
                                     "status": "PINNED — newer draft available" if r_["thesis"]["version"] != cur["version"] else "ON_CURRENT_VERSION"})
    if tid in RV.THESES:
        for it in RV.build(desk)["items"]:
            if it.get("thesis_id") == tid:
                stale = [d_ for d_ in it.get("drafts", []) if str(d_.get("state", "")).startswith("STALE")]
                out["review_records"].append({"matter_id": it["matter_id"], "thesis_version": it["thesis_version"], "stale_drafts": len(stale), "owner_reviewed": it.get("owner_reviewed")})
    inbox = root / "workbooks" / "inbox"
    for f in sorted(inbox.glob("*.xlsx")) if inbox.exists() else []:
        try:
            _d, wbv, p, *_r = WV.build(desk, ent, tid, f.name)
            out["workbook_proposals"].append({"workbook": f.name, "status": "PROPOSAL_AVAILABLE", "cells": len(p["changes"]), "proposal_digest": p["proposal_digest"][:16]})
        except DeltaRefusal as exc:
            if exc.code not in ("TEMPLATE_INVALID", "TEMPLATE_UNKNOWN") or ent in f.name:
                out["workbook_proposals"].append({"workbook": f.name, "status": exc.code, "reason": str(exc)[:240]})
    for r_ in S.StressStore(root / "theses" / "stress").records():
        if r_["request"].get("thesis_id") == tid:
            out["stress_requests"].append({"stress_id": r_["stress_id"], "status": "BOUND_TO_CURRENT" if r_["request"]["spec_digest"] == cur["spec"]["spec_digest"] else "BOUND_TO_ANOTHER_VERSION (kept)"})
    for u in (card.get("dependents") or {}).get("unaffected", [])[:limit]:
        try:
            r2 = st.get(u["thesis_id"]); s2 = r2["spec"]; c2 = st.case(s2["case"]["digest"])
            now = result_digest(S.summary(s2, c2, T.evaluate(s2, c2, T.engine_assumptions(s2))))
            out["unaffected"].append({"thesis_id": u["thesis_id"], "result_unchanged_since_card": now == u["result_digest"], "relation": u.get("relation")})
        except DeltaRefusal:
            continue
    return out
