"""A question's citation bound to typed source context, in an isolated draft (V10 R03-15 S4).

The association is explicit and exact: the citation is chosen by its fact id; the document by its pinned sha256; the cell by
the exact locator the quantity checker already resolved (one cell — several or none abstain). No newest-file, first-
occurrence, same-ticker or text-similarity binding. The proposal reuses ctxbind.propose (cell tag, headers, lead-in) and adds
one source-backed entity mapping only when the SAME document's cover tags state the identifier and the registrant name in one
context (dei:EntityCentralIndexKey + dei:EntityRegistrantName). Which entity the question means is the user's statement
(USER_ASSUMPTION), shown as such. A segment or dimension member is never equated to the borrower, parent or group.

The typed result (ctxbind.check) is attached to the citation inside evidence.completeness, so the evidence page, the gap list,
the trace, the JSON export and the package verifier read one result. A newer binding revision, another question version or a
different document hash makes the association STALE, and every recorded dependent draft is marked stale with it.
Nothing here reviews a fact or accepts a source; the real desk is never written."""
from __future__ import annotations

import copy
import re

from v9.delta import ctxbind as CB, research as R, workspace as w
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.citation-context/1"
STATES = ("SUPPORTED", "CONFLICT", "PARTLY_CHECKED", "STALE", "NO_DOCUMENT", "AMBIGUOUS_PASSAGE", "NO_CELL", "SOURCE_CHANGED", "SOURCE_MISSING", "SOURCE_UNREADABLE", "NOT_CHECKED_LIMIT")


SOURCE_STATES = ("NO_DOCUMENT", "SOURCE_CHANGED", "SOURCE_MISSING", "SOURCE_UNREADABLE", "NOT_CHECKED_LIMIT")   # R03-17a: why pinned bytes were not checked


def _raw(desk, sha, budget=None):
    return _open(desk, sha, budget)[0]


def _open(desk, sha, budget=None):
    """(raw bytes or None, typed source state). The pinned bytes are re-read and re-hashed on every check (never mtime/size or a
    cache across requests); a request-local `budget` bounds the work (srcindex.CHECK_LIMITS)."""
    from v9.delta import srcindex as SI
    op = SI.open_verified(desk.root, sha, budget=budget)
    st_ = SI.source_state(op)
    return (op["raw"] if st_ == "VERIFIED" else None), st_


def dei_mapping(raw: bytes) -> dict:
    """{identifier: {name, origin: SOURCE, where}} only when one context carries both the CIK and the registrant name and that
    context's own identifier is the same CIK. Otherwise {} (no mapping is inferred)."""
    t = raw.decode("utf-8", "replace"); out = {}
    def tag(name):
        return [(m.start(), re.search(r'contextRef="([^"]+)"', m.group(0)).group(1), re.sub(r"<[^>]+>", "", m.group(1)).strip()) for m in re.finditer(r'<ix:nonNumeric[^>]*name="' + re.escape(name) + r'"[^>]*>(.*?)</ix:nonNumeric>', t, re.S) if 'contextRef="' in m.group(0)]
    ciks = tag("dei:EntityCentralIndexKey"); names = tag("dei:EntityRegistrantName")
    for off_c, ctx, cik in ciks:
        same = [n for n in names if n[1] == ctx]
        m = re.search(r'<xbrli:context id="' + re.escape(ctx) + r'">.*?<xbrli:identifier[^>]*>([^<]+)</xbrli:identifier>', t, re.S)
        if len(same) == 1 and m and m.group(1).strip() == cik:
            out[cik] = {"name": same[0][2], "origin": "SOURCE", "where": [{"concept": "dei:EntityCentralIndexKey", "context": ctx, "offset": off_c}, {"concept": "dei:EntityRegistrantName", "context": ctx, "offset": same[0][0]}]}
    return out


def _find_citation(c, fact_id):
    hits = [(r_, ci) for r_ in c["inputs"] for ci in r_["citations"] if ci["citation"].get("fact_id") == fact_id]
    if len(hits) != 1:
        return None, len(hits)
    return hits[0]


def propose(desk, tid: str, version: int, fact_id: str) -> dict:
    """What the source supports for this citation, field by field with origins, or a precise abstention. Writes nothing."""
    from v9.delta import evidence as E
    c = E.completeness(desk, tid, version, _contexts=False); r_, ci = _find_citation(c, fact_id)
    if r_ is None:
        return {"schema": SCHEMA + "#proposal", "question": {"tid": tid, "version": version}, "citation": {"fact_id": fact_id}, "state": "AMBIGUOUS_CITATION", "why": f"{ci} citations carry this fact id in this question version; exactly one is required (no fallback)"}
    cit = ci["citation"]; q = ci["quantity_reconciliation"]
    base = {"schema": SCHEMA + "#proposal", "question": {"tid": tid, "version": version}, "citation": {k: cit.get(k) for k in ("fact_id", "sha256", "url", "quote", "value", "unit")}, "input_label": r_["label"]}
    if not cit.get("sha256"):
        return base | {"state": "NO_DOCUMENT", "why": "the citation pins no document hash; nothing can be checked"}
    raw = _raw(desk, cit["sha256"])
    if raw is None:
        return base | {"state": "NO_DOCUMENT", "why": "the pinned document is not in this desk's archive; nothing is checked against another file"}
    cells = q.get("cells") or []
    if len(cells) != 1:
        return base | {"state": "AMBIGUOUS_PASSAGE" if cells else "NO_CELL", "why": f"the quoted passage resolves to {len(cells)} cells; one exact cell is required (no first-occurrence choice)", "cells": [{k: h.get(k) for k in ("table", "row", "col", "row_label")} for h in cells[:6]]}
    h = cells[0]; pr = CB.propose(raw, h["table"], h["row"], h["col"])
    return base | {"state": "PROPOSED", "proposal": pr, "dei_mapping": dei_mapping(raw), "quantity_state": q.get("state")}


def propose_at(desk, tid: str, version: int, fact_id: str, sha: str, table: int, row: int, col: int) -> dict:
    """R03-25: the same proposal, from a cell the user chose on the archived document page. The chosen cell is used only when the
    citation pins that very document AND the quantity check reads the citation's quoted value in that very cell; several such cells
    are resolved by the explicit choice, never by a first match. A guessed fact id, another document or a cell that does not hold
    the cited value abstains with the existing typed states (AMBIGUOUS_CITATION, NO_DOCUMENT, STALE, NO_CELL). Writes nothing."""
    from v9.delta import evidence as E
    c = E.completeness(desk, tid, version, _contexts=False); r_, ci = _find_citation(c, fact_id)
    chosen = {"doc_sha256": sha, "table": int(table), "row": int(row), "col": int(col)}
    if r_ is None:
        return {"schema": SCHEMA + "#proposal", "question": {"tid": tid, "version": version}, "citation": {"fact_id": fact_id}, "chosen": chosen, "state": "AMBIGUOUS_CITATION", "why": f"{ci} citations carry this fact id in this question version; exactly one is required (no fallback)"}
    cit = ci["citation"]; q = ci["quantity_reconciliation"]
    base = {"schema": SCHEMA + "#proposal", "question": {"tid": tid, "version": version}, "citation": {k: cit.get(k) for k in ("fact_id", "sha256", "url", "quote", "value", "unit")}, "input_label": r_["label"], "chosen": chosen}
    if not cit.get("sha256"):
        return base | {"state": "NO_DOCUMENT", "why": "the citation pins no document hash; nothing can be checked"}
    if sha != cit["sha256"]:
        return base | {"state": "STALE", "stale": [{"what": "document", "pinned": cit["sha256"], "chosen": sha}], "why": "this cell is in another document than the one the citation pins; nothing is bound to it"}
    raw = _raw(desk, sha)
    if raw is None:
        return base | {"state": "NO_DOCUMENT", "why": "the pinned document is not in this desk's archive; nothing is checked against another file"}
    cells = q.get("cells") or []
    if not any((h.get("table"), h.get("row"), h.get("col")) == (int(table), int(row), int(col)) for h in cells):
        return base | {"state": "NO_CELL", "why": f"the chosen cell does not hold the cited value as the quantity check reads it ({len(cells)} cell(s) do); nothing is bound to another cell",
                       "cells": [{k: h.get(k) for k in ("table", "row", "col", "row_label")} for h in cells[:6]]}
    pr = CB.propose(raw, int(table), int(row), int(col))
    return base | {"state": "PROPOSED", "proposal": pr, "dei_mapping": dei_mapping(raw), "quantity_state": q.get("state"), "cells_holding_value": len(cells),
                   "locator_basis": "EXPLICIT_CELL_AMONG_SEVERAL" if len(cells) > 1 else "EXPLICIT_CELL"}


def draft(prop: dict, request: dict, *, use_source_mapping: bool, request_origin: str = "USER_ASSUMPTION", name: str = "") -> dict:
    """The association body. `request` is the user's statement of what the question means (entity, consolidation, currency,
    measure, period, payment bucket); `use_source_mapping` adds the document-stated identifier→name mapping, nothing else."""
    if prop["state"] != "PROPOSED":
        raise DeltaRefusal("CITECTX_ABSTAIN", f"no association can be drafted: {prop['state']} — {prop.get('why')}")
    emap = {k: v["name"] for k, v in prop["dei_mapping"].items()} if use_source_mapping else {}
    binding = CB.draft(prop["proposal"], entity_map=emap, name=name)
    origins = {f: (binding["fields"][f].get("origin") or "NOT_STATED") for f in CB.FIELDS}
    out = {"schema": SCHEMA, "question": prop["question"], "citation": prop["citation"], "locator": prop["proposal"]["locator"], "proposal_digest": prop["proposal"]["proposal_digest"],
           "request": copy.deepcopy(request), "request_origin": request_origin, "entity_mapping": {k: v for k, v in prop["dei_mapping"].items()} if use_source_mapping else {}, "field_origins": origins,
           "binding_body": binding, "dependents": [], "review": "DRAFT — an association, not a fact review and not an acceptance"}
    if prop.get("locator_basis"):                                                     # R03-25: the cell was chosen explicitly on the document page
        out["locator_basis"] = prop["locator_basis"]; out["cells_holding_value"] = prop.get("cells_holding_value")
    return out


# R03-52 xj (R0352-XJ-CCNAME-01): the name of a citation-context association (and of its context binding) is GENERATED by the product in English
# when it is saved (save() below, cite_view, srcrev, practice); no form lets a customer type it. A French page showed it as stored
# ('Citation context: fact:ZZFX:… (table 0, row 1, column 1)'). The page shows the product's words in French; the value part (fact id,
# row label, fixture marker) keeps its bytes, and the stored record name is unchanged. A name of any other shape is shown as stored.
_NAME_FR = (
    (re.compile(r"Citation context: (.+) \(table (\d+), row (\d+), column (\d+)\)", re.S), "Contexte source\u00a0: {0} (tableau {1}, ligne {2}, colonne {3})"),
    (re.compile(r"Citation context \(revised source\): (.+)", re.S), "Contexte source (source révisée)\u00a0: {0}"),
    (re.compile(r"Citation context: (.+)", re.S), "Contexte source\u00a0: {0}"),
    (re.compile(r"Citation context \((.+)\)", re.S), "Contexte source ({0})"),
    (re.compile(r"Context of (.+)", re.S), "Contexte de {0}"),
)


def display_name(name, lang) -> str:
    """The record name as a page shows it in `lang` (French: the product's generated words in French, values verbatim)."""
    if lang != "fr" or not isinstance(name, str):
        return name
    for rx, tpl in _NAME_FR:
        m = rx.fullmatch(name)
        if m:
            return tpl.format(*m.groups())
    return name


def save(desk, body: dict, *, project: str | None = None, parent: dict | None = None, name: str = "") -> dict:
    """Isolated workspaces only. Saves the context binding and the association that pins it."""
    R.require_isolated(desk.root, "saving a citation-context association")
    st = R.ResearchStore(desk.root); b = copy.deepcopy(body)
    cb = CB.save(desk, b.pop("binding_body"), project=project, name=name or f'Context of {b["citation"]["fact_id"]}')
    b["binding"] = {"id": cb["id"], "rev": cb["revision"]}; b["project"] = project
    return st.save("CITATION_CONTEXT", b, parent=parent, name=name or f'Citation context: {b["citation"]["fact_id"]}')


def check(desk, rec: dict, *, question_version: int | None = None, cited_sha256: str | None = None, budget=None) -> dict:
    """The typed result for one saved association. STALE when the binding has a newer revision, the question version differs or
    the pinned document no longer verifies; a stale result never shows its old (possibly favourable) state as current."""
    st = R.ResearchStore(desk.root); b = rec["body"]
    stale = []
    latest_b = st.history(b["binding"]["id"])[-1]
    if latest_b["revision"] != b["binding"]["rev"]:
        stale.append({"what": "context binding", "pinned": b["binding"]["rev"], "latest": latest_b["revision"]})
    latest_cc = st.history(rec["id"])[-1]
    if latest_cc["revision"] != rec["revision"]:
        stale.append({"what": "association", "pinned": rec["revision"], "latest": latest_cc["revision"]})
    if question_version is not None and question_version != b["question"]["version"]:
        stale.append({"what": "question version", "pinned": b["question"]["version"], "latest": question_version})
    if cited_sha256 is not None and cited_sha256 != b["citation"].get("sha256"):    # R03-18: another document than the one this question version cites
        stale.append({"what": "document", "pinned": b["citation"].get("sha256"), "cited_by_question": cited_sha256})
    raw, sstate = _open(desk, b["citation"]["sha256"], budget)
    if raw is None:                                                                  # R03-17a: changed / missing / unreadable / not checked (limit) are distinct
        return {"schema": SCHEMA + "#check", "association": {"id": rec["id"], "rev": rec["revision"]}, "state": sstate, "fields": {}, "stale": stale,
                "pinned_sha256": b["citation"]["sha256"], "support": "NOT_CURRENT: the pinned bytes could not be rechecked; any earlier result is historical"}
    binding = st.get(b["binding"]["id"], b["binding"]["rev"])["body"]
    res = CB.check(binding, b["request"], raw, cite_value=b["citation"].get("value"), cite_unit=b["citation"].get("unit"), quote=b["citation"].get("quote"))
    out = {"schema": SCHEMA + "#check", "association": {"id": rec["id"], "rev": rec["revision"]}, "binding": b["binding"], "state": "STALE" if stale else res["state"], "state_if_current": res["state"],
           "fields": res["fields"], "conflicts": res["conflicts"], "not_checked": res["not_checked"], "gaps": sorted(set(res["gaps"] + (["CONTEXT_STALE"] if stale else []))), "stale": stale,
           "request_origin": b["request_origin"], "entity_mapping": b["entity_mapping"], "field_origins": b["field_origins"], "locator": b["locator"], "check_digest": res["check_digest"],
           "quantity": res.get("quantity"),                                           # R03-44 yf: shown on reopen (not part of result_digest)
           "review": "DRAFT — a check of the stated context, not a fact review; source inspection by this tool is not independent review"}
    out["result_digest"] = w.digest({k: out[k] for k in ("association", "state", "fields", "gaps", "stale")})
    return out


def for_question(desk, tid: str, version: int, cited: dict | None = None) -> dict:
    """{fact_id: [typed results]} for the current associations of this question (isolated workspaces only). `cited` maps each of the
    question version's fact ids to the document hash its citation pins; an association pinned to another document is STALE."""
    if not R.is_isolated(desk.root):
        return {}
    st = R.ResearchStore(desk.root); out = {}
    for rec in st.current("CITATION_CONTEXT"):
        if rec["body"]["question"]["tid"] == tid:
            fid = rec["body"]["citation"]["fact_id"]
            out.setdefault(fid, []).append(check(desk, rec, question_version=version, cited_sha256=(cited or {}).get(fid)))
    return out


def dependents(desk, rec: dict) -> list:
    """Drafts that recorded this association (a plan item's `context_ref`): each is STALE when the association or its binding
    moved on or the current check is no longer the state the draft recorded."""
    st = R.ResearchStore(desk.root); res = check(desk, st.history(rec["id"])[-1]); out = []
    for kind in ("FUNDING_PLAN",):
        for r_ in st.current(kind):
            refs = [x for coll in ("obligations", "receipts", "actions") for x in (r_["body"].get(coll) or []) if (x.get("context_ref") or {}).get("id") == rec["id"]] + [p for p in ((r_["body"].get("opening") or {}).get("pools") or []) if (p.get("context_ref") or {}).get("id") == rec["id"]]
            for x in refs:
                cr = x["context_ref"]; why = []
                if cr.get("rev") != st.history(rec["id"])[-1]["revision"]:
                    why.append("association revised")
                if cr.get("recorded_state") and cr["recorded_state"] != res["state"]:
                    why.append(f'recorded {cr["recorded_state"]}, now {res["state"]}')
                out.append({"kind": kind, "id": r_["id"], "rev": r_["revision"], "item": x.get("id") or x.get("key"), "state": "STALE" if why else "CURRENT", "why": why})
    return out


def plan_context_states(desk, plan: dict) -> list:
    """For a plan: every item that cites an association, with the association's current typed state."""
    from v9.delta import srcindex as SI
    st = R.ResearchStore(desk.root); out = []; budget = SI.CheckBudget()               # R03-17a: one bounded recheck per request
    items = [x for coll in ("obligations", "receipts", "actions") for x in (plan.get(coll) or [])] + list(((plan.get("opening") or {}).get("pools") or []))       # R03-16: actions (draws, transfers) too
    refs = [(x.get("id") or x.get("key"), x.get("context_ref")) for x in items]
    for a in plan.get("actions") or []:                                                # R03-22 W01 (semantics/3): each sourced action amount and each
        for s_ in a.get("amount_sources") or []:                                      # evidenced occurrence/date is checked as its own row
            refs.append((f'{a["id"]}:{s_.get("target")}', s_))
        for part, v in (a.get("event_support") or {}).items():
            if isinstance(v, dict) and v.get("basis") == "SOURCE" and isinstance(v.get("ref"), dict):
                refs.append((f'{a["id"]}:{part}', dict(v["ref"], recorded_state=v.get("recorded_state"))))
        for ev in a.get("chronology") or []:
            if isinstance(ev, dict) and ev.get("basis") == "SOURCE" and isinstance(ev.get("ref"), dict):
                refs.append((f'{a["id"]}:{str(ev.get("event")).lower()}', dict(ev["ref"], recorded_state=ev.get("recorded_state"))))
    for item, cr in refs:
        x = {"id": item}
        if not cr:
            continue
        try:
            rec = st.get(cr["id"], cr["rev"]); res = check(desk, rec, budget=budget)
        except DeltaRefusal:
            out.append({"item": x.get("id") or x.get("key"), "state": "MISSING", "ref": cr}); continue
        moved = st.history(cr["id"])[-1]["revision"] != cr["rev"]
        if res["state"] in SOURCE_STATES:                                              # the pinned bytes were not rechecked: say exactly why
            out.append({"item": x.get("id") or x.get("key"), "ref": cr, "state": res["state"], "current": res["state"], "recorded": cr.get("recorded_state")}); continue
        out.append({"item": x.get("id") or x.get("key"), "ref": cr, "state": "STALE" if (moved or res["state"] == "STALE" or (cr.get("recorded_state") and cr["recorded_state"] != res["state"])) else res["state"], "current": res["state"]})
    if budget.exceeded:
        out.append({"item": "(request limit)", "state": "NOT_CHECKED_LIMIT", "limits": budget.limits, "exceeded": budget.exceeded[:20], "scope": "documents beyond the request-local recheck bounds were not checked"})
    # A valid passage does not support an arbitrary amount carrying its ID.
    # Recheck explicit equality even for drafts saved by older runtimes.
    from v9.delta import fplan as F, srcrev as SR
    for binding in F.cited_amount_bindings(plan):
        ref = binding["ref"]; cr = binding.get("context_ref") or {}
        reason = None
        try:
            rec = st.get(ref["id"], ref["rev"])
            citation = rec["body"].get("citation") or {}
            if rec["kind"] != "CITATION_CONTEXT" or (cr.get("id"), cr.get("rev")) != (ref["id"], ref["rev"]):
                reason = "AMOUNT_SOURCE_REFERENCE_MISMATCH"
            elif SR._unit_pair(citation.get("unit")) != F.money_unit(plan["money_unit"]):
                reason = "AMOUNT_SOURCE_UNIT_MISMATCH"
            elif F._num(binding["value"], "plan amount") != F._num(citation.get("value"), "cited amount"):
                reason = "AMOUNT_SOURCE_VALUE_MISMATCH"
        except (DeltaRefusal, KeyError, TypeError, ValueError):
            reason = "AMOUNT_SOURCE_UNRESOLVED"
        if reason:
            out.append({"item": str(binding["item"]) + ":" + binding["target"], "ref": ref,
                        "state": "CONFLICT", "reason": reason})
    return out
