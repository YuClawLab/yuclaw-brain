"""Consequence-based review workspace (V10 R03-6 N4). Builds on thesis.research_queue (ranking: can a supported reading
flip the condition, then the modeled swing; ties and compound unknowns shown) and adds, per item: entity, metric, unit,
period, source date, the original passage, the competing readings each computed to its first funding gap and margin, the
notebooks and template-1 workbook cells it reaches, and the next permitted source.

Groups on the first screen:
  INTERPRETATION     a real choice between supported readings — needs judgment;
  SOURCE_RESEARCH    a searchable fact (or an unknown range) — research continues without the owner;
  RESOLVED_BY_SOURCE a metadata question settled by a located primary passage — it leaves the research queue but is NOT
                     owner-approved (owner_reviewed stays false).
Draft actions (save draft reading, defer, reject a reading) are append-only records bound to the exact thesis spec and
case digest; a saved draft changes only a DRAFT calculation. Acceptance is not an action of this workspace: it goes
through the existing owner mechanisms, and a draft bound to an older version is STALE and cannot be accepted or applied.
No owner decision or label is ever synthesized; viewing, acknowledging, model confidence and source agreement are not
approvals. Timing figures are observed compute times only."""
from __future__ import annotations

import fcntl
import json
import pathlib
import time

from v9.delta import stress as S, thesis as T, workspace as w
from v9.delta.contracts import DeltaRefusal
from v9.delta.store import now_ts

SCHEMA = "yuclaw.review-workspace/1"
GROUPS = ("INTERPRETATION", "SOURCE_RESEARCH", "RESOLVED_BY_SOURCE")
ACTIONS = ("SAVE_DRAFT", "DEFER", "REJECT_READING")
SLOT = {"operating_cash": "OC", "capex": "CAPEX", "distributions": "DIST", "interest_override": "INT", "additional_principal": "PRIN"}


def _paths(cands):
    return sorted({p for c in cands for ch in c.get("changes", []) for p in ch.get("paths", [])})


def _readings(spec, case, u):
    base = T.engine_assumptions(spec); out = []
    for i, c in enumerate(u.get("candidates", [])):
        a = base
        try:
            for ch in c["changes"]:
                a = T.apply_change(a, ch)
            ev = T.evaluate(spec, case, a); sm = S.summary(spec, case, ev, a)
            out.append({"index": i, "label": c["label"], "status": ev["status"], "first_gap": sm["first_failure"], "min_margin": (sm["min_any"] or {}).get("margin"),
                        "terminal": (sm["terminal"] or {}).get("margin"), "changes": c["changes"],
                        "would_set": [{"path": pth, "from": T._get(spec["base"], pth), "to": ch.get("value")} for ch in c["changes"] for pth in ch.get("paths", []) if not isinstance(ch.get("value"), (dict, list))]})
        except DeltaRefusal as exc:
            out.append({"index": i, "label": c["label"], "status": "REFUSED", "reason": str(exc), "changes": c["changes"]})
    return out


def matter_id(entity: str, uid: str) -> str:
    """Stable identity of one review matter (issuer + open question), shared by every thesis and entry point."""
    return f"M:{entity}:{uid}"


def ledger_facts(store, fact_ids: list[str]) -> list[dict]:
    """The existing ledger records behind a matter: current fact record, its effective review status and every FactReview,
    with whether each review binds the CURRENT record (a review of an earlier record never carries over)."""
    if store is None:
        return [{"fact_id": f, "status": "LEDGER_NOT_AVAILABLE"} for f in fact_ids]
    from v9.delta import review as RV
    from v9.delta.store import current
    live = {f["fact_id"]: f for f in store.records("Fact")}; out = []          # every record; the chain below picks the current one
    for fid in fact_ids:
        f = live.get(fid)
        if f is None:
            out.append({"fact_id": fid, "status": "NOT_IN_LEDGER"}); continue
        chain = [f]                                                     # a new source version is a new fact id that supersedes the old one
        while True:
            nxt = next((x for x in live.values() if x.get("supersedes") == chain[-1]["fact_id"]), None)
            if nxt is None or nxt in chain:
                break
            chain.append(nxt)
        cur = chain[-1]; eff = RV.effective(store, cur)
        revs = [{"review_id": v["review_id"], "decision": v["decision"], "role": v["reviewer_role"], "on_fact": x["fact_id"],
                 "applies_to_current_record": x is cur and v["fact_record_id"] == cur["record_id"]} for x in chain for v in RV.reviews_for(store, x["fact_id"])]
        out.append({"fact_id": fid, "current_fact_id": cur["fact_id"], "superseded_by": [x["fact_id"] for x in chain[1:]], "record_id": cur["record_id"], "value": cur["value"], "unit": cur["unit"],
                    "period": cur["period"]["label"], "source_id": cur["source_id"], "support_review_status": cur["support_review_status"], "effective_status": eff["status"],
                    "owner_label": eff["owner_label"], "reviews": revs})
    return out


def workspace(desk_root, theses: list[str], *, overlay: dict | None = None, catalog: dict | None = None, routes: dict | None = None, store=None) -> dict:
    t0 = time.perf_counter(); root = pathlib.Path(desk_root); st = T.ThesisStore(root / "theses"); overlay = overlay or {}
    from v9.delta import notebook as N
    nst = N.NotebookStore(root / "notebooks"); nbs = [nst.get(i) for i in nst.ids()]
    drafts = DraftStore(root / "review")
    items = []
    for tid in theses:
        rec = st.get(tid); spec = rec["spec"]; case = st.case(spec["case"]["digest"]); q = T.research_queue(spec, case)
        units = {u["id"]: u for u in spec.get("unknowns", [])}
        for r in q["queue"]:
            if r.get("queue") == "RESOLVED" or r["id"] not in units:
                continue
            u = units[r["id"]]; ov = overlay.get(f"{tid}:{r['id']}", {})
            group = ov.get("group") or ("SOURCE_RESEARCH" if r.get("queue") in ("UNRESOLVED_RANGE_UNKNOWN", "SOURCE_UNAVAILABLE") or u.get("source_to_seek") else "INTERPRETATION")
            if group not in GROUPS:
                raise DeltaRefusal("REVIEW_OVERLAY", f"{tid}:{r['id']}: unknown group {group}")
            rd = _readings(spec, case, u) if u.get("candidates") else []
            paths = _paths(u.get("candidates", []))
            cells = sorted({f'IN_{SLOT[p.split(".")[0]]}_{p.split(".")[1]}' for p in paths if p.split(".")[0] in SLOT and "." in p})
            fids = list(dict.fromkeys(list(ov.get("facts", [])) + [p_["fact_id"] for p_ in ov.get("passages", []) if p_.get("fact_id")]))
            items.append({"item_id": f"{tid}:{r['id']}", "matter_id": matter_id(spec["entity"], r["id"]), "ledger": ledger_facts(store, fids), "group": group, "thesis_id": tid, "thesis_version": rec["version"], "spec_digest": spec["spec_digest"], "case_digest": spec["case"]["digest"],
                          "entity": spec["entity"], "metric": ov.get("metric") or r.get("affects"), "unit": spec["unit"], "periods": sorted({p.split(".")[1] for p in paths if "." in p}),
                          "source_date": case.get("information_cutoff") or case.get("as_of"), "question": r.get("question"), "scope": ov.get("scope"), "passages": ov.get("passages", []),
                          "readings": rd, "flips_condition": bool(r.get("can_switch_condition")), "modeled_swing": r.get("modeled_swing"), "rank": r.get("rank"), "tied_with": r.get("tied_with", []),
                          "compound": [x["id"] for x in q["queue"] if x.get("queue") == "OPEN_COMPOUND" and r["id"] in x["id"].split("+")],
                          "candidate_values_known": bool(u.get("candidates")), "next_source": u.get("source_to_seek"), "resolves_when": u.get("resolves_when"),
                          "research_note": ov.get("research_note"), "affected": {"notebooks": [n["notebook_id"] for n in nbs if tid in (n.get("bindings") or {})], "template_cells": cells, "paths": paths},
                          "owner_reviewed": False, "drafts": drafts.for_item(f"{tid}:{r['id']}", spec["spec_digest"])})
    for t, co in ((catalog or {}).get("companies") or {}).items():          # source-settled metadata (e.g. IVN reporting currency)
        ce = co.get("currency_evidence")
        if ce and str(co.get("field_status", {}).get("reporting_currency")) == "SOURCED":
            items.append({"item_id": f"{t}:reporting_currency", "matter_id": matter_id(t, "reporting_currency"), "ledger": [{"fact_id": None, "status": "CATALOG_EVIDENCE_NOT_A_LEDGER_FACT"}], "group": "RESOLVED_BY_SOURCE", "entity": t, "metric": "reporting currency", "unit": None, "periods": [],
                          "source_date": ce.get("effective_date"), "question": {"en": f"In which currency does {co.get('name')} report, given its CAD TSX listing?",
                                                                                 "fr": f"Dans quelle devise {co.get('name')} présente-t-elle ses résultats, malgré sa cotation au TSX en CAD ?"},
                          "scope": {"en": "CAD trading line versus USD reporting currency", "fr": "ligne de négociation en CAD ou devise de présentation en USD"},
                          "resolution": {"value": co.get("reporting_currency"), "quote": ce.get("quote"), "quote_lang": "en", "url": ce.get("url"), "page": ce.get("page"), "note": ce.get("note")},
                          "status": "LEFT_RESEARCH_QUEUE — source-resolved, NOT owner-approved", "owner_reviewed": False, "flips_condition": False, "readings": []})
    if routes:                                                             # typed deterministic routing (no provider): why it selected or abstained
        from v9.delta import routing as RT
        rt = RT.Router()
        for it in items:
            rs = routes.get(it["item_id"]) or []
            it["routing"] = [dict(rt.route(r), task=r["task"], criteria=r["criteria"], options=[{k: o.get(k) for k in ("id", "label", "value")} for o in r["options"]],
                                  source_available_at=r["binding"]["source_available_at"], source_digest=r["binding"]["source_digest"]) for r in rs]
    order = {g: i for i, g in enumerate(GROUPS)}
    items.sort(key=lambda it: (order[it["group"]], not it.get("flips_condition"), -w.num(it.get("modeled_swing") or "0"), it["item_id"]))
    out = {"schema": SCHEMA, "generated_at": now_ts(), "items": items, "counts": {g: sum(1 for i in items if i["group"] == g) for g in GROUPS},
           "ordering": "within a group: a supported reading flips the condition first, then modeled swing; ties listed; no universal importance score",
           "observed": {"compute_seconds": round(time.perf_counter() - t0, 3), "theses": len(theses), "note": "observed compute time of this build; human review time is not measured"},
           "owner_actions_synthesized": 0}
    return out


def owner_packet(ws: dict) -> dict:
    """Critical-path packet for a later owner session: only items whose supported readings flip a condition. Labels and
    historical items are not prerequisites for engineering."""
    crit = [i for i in ws["items"] if i["group"] in ("INTERPRETATION", "SOURCE_RESEARCH") and i.get("flips_condition")]
    return {"schema": SCHEMA + "#owner-packet", "generated_at": now_ts(), "status": "PREPARED_NOT_SUBMITTED — no owner decision recorded",
            "items": [{k: i.get(k) for k in ("item_id", "group", "entity", "metric", "unit", "periods", "source_date", "question", "scope", "next_source", "thesis_id", "thesis_version", "spec_digest", "case_digest")}
                      | {"readings": [{k: r.get(k) for k in ("label", "status", "first_gap", "min_margin", "terminal")} for r in i["readings"]]} for i in crit],
            "decisions": [], "note": "A decision, if any, is made later by the owner through the existing review mechanisms; this packet records none."}


class DraftStore:
    """Append-only draft review actions (desk/review/drafts.jsonl) bound to the exact spec and case."""

    def __init__(self, root):
        self.root = pathlib.Path(root); self.path = self.root / "drafts.jsonl"

    def records(self):
        from v9.delta import jsonl_tail as JT                                    # R0338-IR-02/IR-08: "\n" lines only; a torn last line is not a record
        return JT.records(self.path)

    def for_item(self, item_id, spec_digest):
        recs = [r for r in self.records() if r["item_id"] == item_id]; later = {r.get("supersedes") for r in self.records() if r.get("supersedes")}
        st = lambda r: ("STALE — bound to an earlier thesis version; it cannot be accepted or applied" if r["spec_digest"] != spec_digest else
                        "SUPERSEDED by a later draft (kept)" if r["key"] in later else "CURRENT")
        return [dict(r, state=st(r)) for r in recs]

    def act(self, desk_root, *, item_id: str, action: str, reading: int | None, actor_label: str, note: str = "") -> dict:
        if action == "ACCEPT":
            raise DeltaRefusal("ACCEPT_REQUIRES_OWNER", "acceptance is an owner action through the existing review mechanisms; this workspace records drafts only")
        if action not in ACTIONS:
            raise DeltaRefusal("REVIEW_ACTION", f"action must be one of {', '.join(ACTIONS)}")
        if ":" not in (item_id or ""):                                       # R03-40 wb: a malformed item id is the same refusal as an unknown one (was a bare ValueError)
            raise DeltaRefusal("REVIEW_ACTION", f"{item_id}: no such open question")
        tid, uid = item_id.split(":", 1); st = T.ThesisStore(pathlib.Path(desk_root) / "theses"); rec = st.get(tid); spec = rec["spec"]
        u = next((x for x in spec.get("unknowns", []) if x["id"] == uid), None)
        if u is None:
            raise DeltaRefusal("REVIEW_ACTION", f"{item_id}: no such open question")
        if action in ("SAVE_DRAFT", "REJECT_READING") and (reading is None or not 0 <= reading < len(u.get("candidates", []))):
            raise DeltaRefusal("REVIEW_ACTION", f"{item_id}: choose one of the supported readings")
        r = {"item_id": item_id, "matter_id": matter_id(spec["entity"], uid), "action": action, "reading": reading, "spec_digest": spec["spec_digest"], "case_digest": spec["case"]["digest"], "thesis_version": rec["version"],
             "actor_label": actor_label, "note": note, "is_owner_decision": False}
        key = w.digest({k: r[k] for k in ("item_id", "action", "reading", "spec_digest")})
        self.root.mkdir(parents=True, exist_ok=True)                        # R03-37: the folder is created by the first write, never by reading
        with open(self.root / ".lock", "a+") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            try:
                old = next((x for x in self.records() if x["key"] == key), None)
                if old:
                    return old
                prev = [x for x in self.records() if x.get("matter_id") == r["matter_id"]]
                r["supersedes"] = prev[-1]["key"] if prev else None               # explicit, append-only; the earlier draft is kept
                if action == "SAVE_DRAFT":
                    case = st.case(spec["case"]["digest"]); rd = _readings(spec, case, {"candidates": [u["candidates"][reading]]})[0]
                    r["draft_calculation"] = {k: rd.get(k) for k in ("status", "first_gap", "min_margin", "terminal")} | {"accepted_baseline_unchanged": True}
                rec_ = dict(r, key=key, recorded_at=now_ts())
                from v9.delta import jsonl_tail as JT
                JT.seal(self.path)                                                 # R0338-IR-08: never glued onto a torn last line
                with open(self.path, "a") as f:
                    f.write(json.dumps(rec_, sort_keys=True, ensure_ascii=False) + "\n")
                return rec_
            finally:
                fcntl.flock(fh, fcntl.LOCK_UN)


def reconcile(store, ws: dict, batch_files: list) -> dict:
    """What the existing records say, without changing them: ledger reviews by role, matters whose evidence is not a ledger
    fact, and legacy owner-review batch items that map (or do not map) to a current ledger fact record."""
    import collections
    from v9.delta.store import current
    fr = store.records("FactReview") if store is not None else []
    live = {f["fact_id"]: f for f in current(store.records("Fact"), "fact_id")} if store is not None else {}
    unmapped_matters = [i["matter_id"] for i in ws["items"] if all(l.get("status") in ("NOT_IN_LEDGER", "CATALOG_EVIDENCE_NOT_A_LEDGER_FACT", "LEDGER_NOT_AVAILABLE") for l in i.get("ledger") or [{}]) and i.get("ledger")]
    legacy = []
    for bf in batch_files:
        b = json.loads(pathlib.Path(bf).read_text())
        for it in b.get("items", []):
            f = live.get(it.get("fact_id"))
            legacy.append({"batch": pathlib.Path(bf).name, "fact_id": it.get("fact_id"), "owner_decision": it.get("owner_decision"),
                           "maps_to_current_record": bool(f), "note": None if f else "fact not in the current ledger: kept, not mapped"})
    return {"fact_reviews": dict(collections.Counter(f"{r['reviewer_role']}:{r['decision']}" for r in fr)), "owner_labels": sum(1 for r in fr if r.get("counts_as_evaluation_label")),
            "matters_without_ledger_facts": unmapped_matters, "legacy_batch_items": legacy, "legacy_unmapped": sum(1 for x in legacy if not x["maps_to_current_record"]),
            "legacy_pending_owner_decision": sum(1 for x in legacy if not x["owner_decision"] or str(x["owner_decision"]).upper().startswith("PENDING")),
            "note": "read-only reconciliation; nothing is deleted, mapped by guess or approved"}


# ---------------------------------------------------------------- R03-9 rev2: draft comparison of supported readings
COMPARE_SCHEMA = "yuclaw.reading-comparison/1"
MAX_PER_QUESTION, MAX_COMBINATIONS = 3, 27
_SLOTS = ("opening_usable_cash", "operating_cash", "capex", "distributions", "interest_override", "additional_principal")


def parse_selection(sel: str) -> dict:
    """'U-capex:0.1.2,U-ocbase:0.1' → {'U-capex': [0, 1, 2], 'U-ocbase': [0, 1]} (order kept, duplicates dropped)."""
    out = {}
    for part in [p for p in (sel or "").split(",") if p.strip()]:
        uid, _, idx = part.partition(":")
        try:
            vals = [int(i) for i in idx.split(".") if i != ""]
        except ValueError:
            raise DeltaRefusal("COMPARE_SELECTION", f"{part!r}: reading numbers expected") from None
        out[uid.strip()] = list(dict.fromkeys(vals))
    return out


def selection_str(selection: dict) -> str:
    return ",".join(f"{u}:{'.'.join(str(i) for i in v)}" for u, v in selection.items())


def _row(spec, case, a, base_a):
    ev = T.evaluate(spec, case, a); sm = S.summary(spec, case, ev, a)
    slim = lambda t: None if t is None else {k: t.get(k) for k in ("kind", "id", "period", "date", "label", "margin", "holds")}
    changed = []
    for k in _SLOTS:
        av, bv = a.get(k), base_a.get(k)
        if av == bv:
            continue
        if isinstance(av, dict) or isinstance(bv, dict):
            changed += [{"path": f"{k}.{p}", "from": (bv or {}).get(p), "to": (av or {}).get(p)} for p in sorted(set(av or {}) | set(bv or {})) if (av or {}).get(p) != (bv or {}).get(p)]
        else:
            changed.append({"path": k, "from": bv, "to": av})
    return {"status": ev["status"], "first_unmet_payment": slim(sm["first_failure"]), "lowest_payment_checkpoint": slim(sm["min_payment_checkpoint"]), "terminal": slim(sm["terminal"]),
            "missing": sm["missing"], "changed_inputs": changed, "witness": {"assumptions": a, "assumptions_digest": w.digest(a), "summary_digest": w.digest({k: sm[k] for k in ("status", "first_failure", "min_payment_checkpoint", "terminal", "missing")})}}


def compare(spec: dict, case: dict, selection: dict, *, thesis_id: str, thesis_version: int) -> dict:
    """A DRAFT side-by-side of supported readings already recorded in the thesis (its open questions' candidates), under the
    thesis's own condition, horizon and financing policy. Nothing is written; no reading is accepted. Questions without a
    recorded alternative stay UNRESOLVED (no value or range is invented). At most 3 readings per question, 27 combinations."""
    import itertools
    T.validate(spec, case)
    qs = {u["id"]: u for u in spec.get("unknowns", [])}
    axes = []
    for uid, idxs in selection.items():
        u = qs.get(uid)
        if u is None:
            raise DeltaRefusal("COMPARE_SELECTION", f"{uid}: not an open question of {thesis_id} v{thesis_version}")
        if not u.get("candidates"):
            raise DeltaRefusal("COMPARE_SELECTION", f"{uid}: no supported alternative is recorded; it stays unresolved")
        if not idxs or len(idxs) > MAX_PER_QUESTION or any(not 0 <= i < len(u["candidates"]) for i in idxs):
            raise DeltaRefusal("COMPARE_SELECTION", f"{uid}: choose 1–{MAX_PER_QUESTION} of its {len(u['candidates'])} recorded readings")
        axes.append({"question": uid, "readings": [{"index": i, "label": u["candidates"][i]["label"], "changes": u["candidates"][i]["changes"]} for i in idxs],
                     "question_text": u.get("question"), "source_to_seek": u.get("source_to_seek"), "matter_id": matter_id(spec["entity"], uid)})
    total = 1
    for ax in axes:
        total *= len(ax["readings"])
    if not axes:
        raise DeltaRefusal("COMPARE_SELECTION", "select at least one open question with recorded readings")
    if total > MAX_COMBINATIONS:
        raise DeltaRefusal("COMPARE_LIMIT", f"{total} combinations requested; at most {MAX_COMBINATIONS} are evaluated")
    base_a = T.engine_assumptions(spec); base = _row(spec, case, base_a, base_a)
    rows = []
    for combo in itertools.product(*[ax["readings"] for ax in axes]):
        point = {ax["question"]: r_["index"] for ax, r_ in zip(axes, combo)}
        touched = [set(p for ch in r_["changes"] for p in ch.get("paths", [])) for r_ in combo]
        clash = sorted(set.intersection(*touched)) if len(touched) > 1 else []
        if clash:
            rows.append({"point": point, "labels": [r_["label"] for r_ in combo], "status": "REFUSED", "reason": f"the readings set the same input ({', '.join(clash)})"}); continue
        a = base_a
        try:
            for r_ in combo:
                for ch in r_["changes"]:
                    a = T.apply_change(a, ch)
            rows.append({"point": point, "labels": [r_["label"] for r_ in combo]} | _row(spec, case, a, base_a))
        except DeltaRefusal as exc:
            rows.append({"point": point, "labels": [r_["label"] for r_ in combo], "status": "REFUSED", "reason": str(exc)})
    evaluated = [r_ for r_ in rows if r_["status"] != "REFUSED"]
    fixed = {k: base_a.get(k) for k in _SLOTS if base_a.get(k) is not None and not any(p.split(".")[0] == k for ax in axes for r_ in ax["readings"] for ch in r_["changes"] for p in ch.get("paths", []))}
    out = {"schema": COMPARE_SCHEMA, "status": "DRAFT_NOT_A_DECISION" if evaluated else "ABSTAINED_NO_SUPPORTED_COMBINATION", "is_owner_decision": False,
           "thesis_id": thesis_id, "thesis_version": thesis_version, "spec_digest": spec["spec_digest"], "case": spec["case"], "case_version": case.get("version"),
           "information_cutoff": case.get("information_cutoff") or case.get("as_of"),
           "condition": {"operator": spec["operator"], "threshold": spec["threshold"], "from": spec["from"], "through": spec["through"], "unit": spec["unit"]},
           "financing_policy": spec["financing_policy"], "selection": selection_str({ax["question"]: [r_["index"] for r_ in ax["readings"]] for ax in axes}),
           "axes": [{k: ax[k] for k in ("question", "question_text", "readings", "source_to_seek", "matter_id")} for ax in axes], "combinations": total,
           "current_assumption": base, "rows": rows, "fixed_assumptions": fixed,
           "unresolved": [{"question": uid, "question_text": u.get("question"), "recorded_readings": len(u.get("candidates", [])),
                           "status": "NO_SUPPORTED_ALTERNATIVE_RECORDED" if not u.get("candidates") else "NOT_SELECTED_IN_THIS_COMPARISON", "source_to_seek": u.get("source_to_seek")}
                          for uid, u in qs.items() if uid not in selection],
           "count_statement": {"holds": sum(1 for r_ in evaluated if r_["status"] == T.HOLDS), "of": len(evaluated), "kind": "TESTED_COMBINATIONS (not a probability)"},
           "notes": {"en": ["Every row uses the same condition, horizon and financing policy as this thesis version; only the listed inputs differ.",
                            "The first unmet payment is shown before the period-end balance: a positive balance later does not cure an earlier shortfall.",
                            "A shortfall is an unmet funding requirement under the stated inputs, not a reported negative bank balance.",
                            "Undrawn facilities are not cash; drawing them would be new financing, which this condition excludes.",
                            "Readings come from the thesis's recorded alternatives; nothing between or beyond them is claimed."],
                     "fr": ["Chaque ligne utilise la même condition, le même horizon et la même politique de financement que cette version de la thèse ; seules les données indiquées diffèrent.",
                            "Le premier paiement non couvert est montré avant le solde de fin de période : un solde positif plus tard ne corrige pas un manque antérieur.",
                            "Un manque est un besoin de financement non couvert selon les données posées, pas un solde bancaire négatif publié.",
                            "Les facilités non tirées ne sont pas de la trésorerie ; les tirer serait un nouveau financement, que cette condition exclut.",
                            "Les lectures proviennent des alternatives enregistrées de la thèse ; rien n'est affirmé entre ou au-delà."]}}
    out["comparison_digest"] = w.digest({k: v for k, v in out.items() if k != "notes"})
    return out


def replay_comparison(spec: dict, case: dict, blob: dict) -> dict:
    """Recompute a downloaded comparison from the thesis spec and case alone. A comparison bound to another version is STALE
    (its historical branch is kept as it was, never rewritten)."""
    if blob.get("spec_digest") != spec.get("spec_digest") or blob.get("case") != spec.get("case"):
        return {"status": "STALE", "reason": "the thesis or case changed since this draft comparison; it stays as recorded for its own version"}
    again = compare(spec, case, parse_selection(blob["selection"]), thesis_id=blob["thesis_id"], thesis_version=blob["thesis_version"])
    return {"status": "REPRODUCED" if again["comparison_digest"] == blob.get("comparison_digest") else "NOT_REPRODUCED", "comparison_digest": again["comparison_digest"]}


# ---------------------------------------------------------------- R03-10 T2: persistent named DRAFT scenarios
SCENARIO_SCHEMA = "yuclaw.draft-scenario/1"
MAX_NAME, MAX_NOTE = 120, 1000


def _clean_text(v, n) -> str:
    """User text is stored as plain text (escaped on display), never interpreted as code, a fact or permission."""
    return "".join(ch for ch in str(v or "") if ch == "\n" or ch >= " ")[:n].strip()


def scenario_computation(spec: dict, case: dict, selection: dict) -> dict:
    """The computation a scenario pins: one recorded reading per selected question on ONE thesis version. Its identity
    (computation_digest) depends only on the spec, the case and the selection — never on the scenario's name or note."""
    if not selection or any(len(v) != 1 for v in selection.values()):
        raise DeltaRefusal("SCENARIO_SELECTION", "a scenario selects exactly one recorded reading per chosen question")
    c = compare(spec, case, selection, thesis_id="scenario", thesis_version=0)
    row = c["rows"][0]
    if row["status"] == "REFUSED":
        raise DeltaRefusal("SCENARIO_SELECTION", row.get("reason", "the readings cannot be combined"))
    periods = []
    try:
        from v9.delta import xlupdate as X
        keys = [p["period"] for p in T.evaluate(spec, case, T.engine_assumptions(spec))["periods"] if not p.get("checkpoint")]
        periods = [{k: r_[k] for k in ("key", "start", "end", "measure")} for r_ in X.period_identity(spec, case, keys)["periods"]]
    except Exception:                                                     # noqa: BLE001 — period identity is shown when derivable, never guessed
        periods = []
    res = {k: row.get(k) for k in ("status", "first_unmet_payment", "lowest_payment_checkpoint", "terminal", "missing")}
    return {"selection": {u: v[0] for u, v in selection.items()}, "labels": row["labels"], "changed_inputs": row["changed_inputs"], "result": res,
            "witness": {k: row["witness"][k] for k in ("assumptions_digest", "summary_digest")}, "periods": periods,
            "unresolved": [{k: u[k] for k in ("question", "status")} for u in c["unresolved"]],
            "computation_digest": w.digest({"spec": spec["spec_digest"], "case": spec["case"]["digest"], "selection": {u: v[0] for u, v in selection.items()}})}


class ScenarioStore:
    """desk/review/scenarios.jsonl — append-only. A revision is a NEW record (parent_revision); nothing is rewritten.
    A scenario is research data: is_owner_decision is always false and it never touches the case, the ledger, notebooks
    or workbooks."""

    def __init__(self, root):
        self.root = pathlib.Path(root); self.path = self.root / "scenarios.jsonl"

    def records(self):
        out = []
        if not self.path.exists():                                              # R03-40 lead (RS2-01 class): an absent journal that an interrupted-save
            from v9.delta import history_presence as HP                           # copy shows existed is HISTORY_MISSING, not an empty list
            HP.check(self.path)
        if self.path.exists():
            from v9.delta import jsonl_tail as JT                                # R0338-IR-02/IR-08: "\n" lines only; a torn last line is not a record
            for r in JT.records(self.path):                                       # R0339-WB-JOURNAL: an unreadable line is JOURNAL_DAMAGED
                if r.get("schema") != SCENARIO_SCHEMA:
                    raise DeltaRefusal("SCENARIO_SCHEMA", f"unsupported scenario schema {r.get('schema')!r} (refused, not skipped)")
                out.append(r)
        return out

    def get(self, scenario_id, revision=None):
        rs = [r for r in self.records() if r["scenario_id"] == scenario_id]
        if revision is not None:
            rs = [r for r in rs if r["revision"] == int(revision)]
        if not rs:
            raise DeltaRefusal("SCENARIO_UNKNOWN", f"no saved scenario {scenario_id}" + (f" revision {revision}" if revision is not None else ""))
        return rs[-1]

    def latest(self, limit=20):
        last = {}
        for r in self.records():
            last[r["scenario_id"]] = r
        return sorted(last.values(), key=lambda r: r["created_at"], reverse=True)[:limit]

    def _write(self, rec):
        self.root.mkdir(parents=True, exist_ok=True)                        # R03-37: the folder is created by the first write, never by reading
        with open(self.root / ".scenarios.lock", "a+") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            try:
                dup = next((r for r in self.records() if r["record_digest"] == rec["record_digest"]), None)
                if dup:
                    return dup                                                   # the same save twice: one record
                if rec["revision"] == 1:
                    n = 1 + max([int(r["scenario_id"].split("-")[1]) for r in self.records()] or [0]); rec = dict(rec, scenario_id=f"SC-{n}")
                elif any(r["scenario_id"] == rec["scenario_id"] and r["revision"] == rec["revision"] for r in self.records()):
                    raise DeltaRefusal("SCENARIO_REVISION_EXISTS", f"{rec['scenario_id']} revision {rec['revision']} already exists: revise the latest revision")
                from v9.delta import jsonl_tail as JT
                JT.seal(self.path)                                                 # R0338-IR-08: never glued onto a torn last line
                with open(self.path, "a") as f:
                    f.write(json.dumps(rec, sort_keys=True, ensure_ascii=False) + "\n")
                return rec
            finally:
                fcntl.flock(fh, fcntl.LOCK_UN)

    def save(self, desk_root, *, thesis_id, thesis_version, selection, name, note="", parent=None) -> dict:
        st = T.ThesisStore(pathlib.Path(desk_root) / "theses")
        try:
            rec_t = st.get(thesis_id, int(thesis_version))
        except Exception:                                                 # noqa: BLE001
            rec_t = None
        if rec_t is None:
            raise DeltaRefusal("SCENARIO_PARENT_MISSING", f"{thesis_id} v{thesis_version} is not a recorded thesis version (no substitution with the current one)")
        spec = rec_t["spec"]; case = st.case(spec["case"]["digest"]); comp = scenario_computation(spec, case, selection)
        nm = _clean_text(name, MAX_NAME)
        if not nm:
            raise DeltaRefusal("SCENARIO_NAME", "give the scenario a name")
        base = {"schema": SCENARIO_SCHEMA, "scenario_id": parent["scenario_id"] if parent else "SC-NEW", "revision": parent["revision"] + 1 if parent else 1,
                "parent_revision": parent["revision"] if parent else None, "name": nm, "note": _clean_text(note, MAX_NOTE),
                "thesis": {"id": thesis_id, "version": rec_t["version"], "spec_digest": spec["spec_digest"], "case_digest": spec["case"]["digest"], "case_version": case.get("version"),
                           "entity": spec["entity"], "currency": spec["currency"], "unit": spec["unit"]},
                "evidence_cutoff": case.get("information_cutoff") or case.get("as_of"), "financing_policy": spec["financing_policy"],
                "condition": {k: spec[k] for k in ("operator", "threshold", "from", "through")},
                "sources": [{k: s_.get(k) for k in ("title", "url", "available_at", "sha256") if s_.get(k)} for s_ in case.get("sources", [])][:40],
                "is_owner_decision": False, "pinned": True} | comp
        base["record_digest"] = w.digest({k: v for k, v in base.items() if k not in ("scenario_id",)})
        rec = dict(base, created_at=now_ts())
        return self._write(rec)

    def revise(self, desk_root, scenario_id, *, from_revision, name=None, note=None, selection=None, thesis_version=None) -> dict:
        cur = self.get(scenario_id)
        if cur["revision"] != int(from_revision):
            raise DeltaRefusal("SCENARIO_REVISION_STALE", f"{scenario_id} is at revision {cur['revision']}: revise from the latest revision")
        sel = selection if selection is not None else {u: [i] for u, i in cur["selection"].items()}
        return self.save(desk_root, thesis_id=cur["thesis"]["id"], thesis_version=thesis_version or cur["thesis"]["version"], selection=sel,
                         name=cur["name"] if name is None else name, note=cur["note"] if note is None else note, parent=cur)

    def reopen(self, desk_root, scenario_id, revision=None) -> dict:
        """Recompute the pinned scenario from its own thesis version; never substitutes the current version."""
        r = self.get(scenario_id, revision); st = T.ThesisStore(pathlib.Path(desk_root) / "theses")
        try:
            rec_t = st.get(r["thesis"]["id"], r["thesis"]["version"])
        except Exception:                                                 # noqa: BLE001
            rec_t = None
        if rec_t is None or rec_t["spec"]["spec_digest"] != r["thesis"]["spec_digest"]:
            return {"record": r, "status": "PARENT_MISSING", "reason": "the pinned thesis version is not available here; nothing is substituted"}
        spec = rec_t["spec"]; comp = scenario_computation(spec, st.case(spec["case"]["digest"]), {u: [i] for u, i in r["selection"].items()})
        same = comp["computation_digest"] == r["computation_digest"] and comp["witness"] == r["witness"]
        latest = st.get(r["thesis"]["id"])
        return {"record": r, "status": "REPRODUCED" if same else "NOT_REPRODUCED", "recomputed": comp,
                "newer_version": latest["version"] if latest["version"] != r["thesis"]["version"] else None}
