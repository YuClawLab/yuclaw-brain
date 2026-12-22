"""Owner fact review (B03). Facts are immutable; a FactReview binds the exact fact record_id and records CONFIRMED,
CORRECTED (with the corrected value and an error class), REJECTED or UNRESOLVABLE. The effective support status of a
fact is derived from its latest review; nothing here approves on the owner's behalf. A review queue lists unreviewed
facts with their source passage or table cell, unit, period, proposed value, proposed model use and explicit
uncertainty, as JSON and as a formula-safe xlsx. A review is written only under owner_auth.require() (explicit confirmation of the exact payload); a confirmed
OWNER review is an owner decision on that fact record, NOT an evaluation label (labels are a separate operation)."""
from __future__ import annotations

import io
import json

from openpyxl import Workbook

from v9.delta import identity
from v9.delta.contracts import DeltaRefusal
from v9.delta.store import DeltaStore, new_op_id, now_ts

STATUS_FROM_DECISION = {"CONFIRMED": "OWNER_REVIEWED", "CORRECTED": "OWNER_CORRECTED", "REJECTED": "DISPUTED", "UNRESOLVABLE": "UNRESOLVABLE"}
SLOT_HINTS = {"operating_cash_flow_reported": "Y?.operating_cash_before_interest (only after + interest paid, reconciled)", "capex_ppe_payments": "Y?.capex",
              "cash_interest_paid_net": "Y?.cash_interest", "cash_interest_paid": "Y?.cash_interest (gross; check capitalized interest)", "debt_repayments": "Y?.mandatory_principal (NOT directly: mixes scheduled and voluntary)",
              "shares_weighted_average_diluted": "Y?.shares_weighted_average", "dividends_paid": "Y?.dividends", "dividends_paid_common": "Y?.dividends", "buybacks_paid": "Y?.buybacks",
              "debt_issuance_proceeds": "Y?.debt_drawdown (gross; check issuance costs)", "equity_issuance_proceeds": "Y?.equity_proceeds"}


def reviews_for(store: DeltaStore, fact_id: str) -> list[dict]:
    return [v for v in store.records("FactReview") if v["fact_id"] == fact_id]


def effective(store: DeltaStore, fact: dict) -> dict:
    rs = [v for v in reviews_for(store, fact["fact_id"]) if v["fact_record_id"] == fact["record_id"]]
    if not rs:
        return {"status": fact["support_review_status"], "value": fact["value"], "review_id": None, "owner_label": False}
    v = rs[-1]
    val = v["corrected_value"] if v["decision"] == "CORRECTED" and v["corrected_value"] is not None else (None if v["decision"] in ("REJECTED", "UNRESOLVABLE") else fact["value"])
    return {"status": STATUS_FROM_DECISION[v["decision"]], "value": val, "review_id": v["review_id"], "owner_label": bool(v.get("owner_confirmed")), "decision": v["decision"]}


def decision_payload(store: DeltaStore, *, fact_id: str, decision: str, reason: str, corrected_value=None, corrected_fields=None, error_codes=None) -> dict:
    """The canonical payload an owner authorises: the exact fact record (value, unit, period, source version) and decision."""
    fact = store.get("Fact", fact_id)
    if fact is None:
        raise DeltaRefusal("UNKNOWN_FACT", fact_id)
    from v9.delta.proposal import successor
    cur = successor(store, fact_id)
    if cur is not None and cur["fact_id"] != fact_id:
        raise DeltaRefusal("FACT_SUPERSEDED", f"{fact_id} is superseded by {cur['fact_id']} (newer source version): decide on the current record")
    return {"operation": "FACT_DECISION", "fact_id": fact_id, "fact_record_id": fact["record_id"], "value": fact["value"], "unit": fact["unit"], "period": fact["period"]["label"],
            "source_id": fact["source_id"], "source_version": fact.get("source_version"), "decision": decision, "corrected_value": corrected_value,
            "corrected_fields": corrected_fields, "error_codes": list(error_codes or []), "reason": reason,
            "scope": "this fact record only — not a workbook approval, a case-policy choice or an evaluation label"}


def record(store: DeltaStore, *, fact_id: str, decision: str, reviewer_label: str, reviewer_role: str = "OWNER", reason: str, corrected_value: str | None = None,
           corrected_fields: dict | None = None, error_codes: list | None = None, review_minutes: str | None = None, op_id: str | None = None, authority=None) -> dict:
    """Write one fact decision. `reviewer_role` from a caller is IGNORED: the role follows the authority (OWNER for an
    explicitly confirmed owner decision, TEST_FIXTURE in a fixture workspace). Without it the write is refused (owner_auth.require)."""
    from v9.delta import owner_auth as OA
    payload = decision_payload(store, fact_id=fact_id, decision=decision, reason=reason, corrected_value=corrected_value, corrected_fields=corrected_fields, error_codes=error_codes)
    if authority is None and OA.is_fixture(store.root):
        authority = OA.fixture_authority(store.root, "FACT_DECISION", payload, f"FICTIONAL {reviewer_label}")
    auth = OA.require(authority, "FACT_DECISION", payload, store.root)
    done = next((v for v in store.records("FactReview") if isinstance(v.get("authentication"), dict) and v["authentication"]["op_id"] == auth["op_id"]), None)
    if done is not None:
        return done                                           # a retry of the same authorised action: one record
    role = "TEST_FIXTURE" if auth["method"] == "FIXTURE_FICTIONAL" else "OWNER"
    raw = {"review_id": f"frv:{auth['op_id'][-16:]}", "fact_id": fact_id, "fact_record_id": payload["fact_record_id"], "decision": decision, "corrected_value": corrected_value,
           "corrected_fields": corrected_fields, "error_codes": error_codes or [], "reviewer_label": reviewer_label, "reviewer_role": role, "reason": reason,
           "review_minutes": review_minutes, "decided_at": now_ts(), "authentication": auth}
    ev, _ = store.put("FactReview", raw, op_id=op_id or f"fact-review:{auth['op_id']}", actor=reviewer_label)     # the authorisation's op id: a retry writes once
    return ev["payload"]


def _uncertainty(fact: dict, ent: dict | None, definition_notes: list) -> list[str]:
    u = []
    if fact["support_review_status"] in ("PARSER_EXTRACTED", "MODEL_EXTRACTED"):
        u.append(f"{fact['support_review_status']}: value read by a {'deterministic parser' if fact['support_review_status'] == 'PARSER_EXTRACTED' else 'model'}; source support not yet confirmed by a reviewer")
    if fact["period"]["type"] in ("H", "CUSTOM"):
        u.append(f"period type {fact['period']['type']} (year-to-date or non-standard); not an annual figure and not a quarter")
    if ent is not None:
        u += ent["reasons"]
    if fact["epistemic"] == "DERIVED":
        u.append("DERIVED value: check the derivation inputs, not only the result")
    if fact["value"] is None:
        u.append("value UNKNOWN in the source passage")
    loc = fact["locator"]
    if loc.get("quote") and not loc.get("byte_start"):
        u.append("quote locator without byte offsets: confirm the passage by text search")
    u += [n["detail"] for n in definition_notes if fact["fact_id"] in n.get("fact_ids", [])]
    notes = fact.get("notes") or ""
    if "approximately" in notes.lower() or "'approximately'" in notes:
        u.append("source says 'approximately': the stated figure is rounded by the issuer")
    if "estimate" in notes.lower():
        u.append("issuer ESTIMATE, not a realized amount")
    if "conditional" in notes.lower():
        u.append("CONDITIONAL: depends on events or elections that have not occurred")
    if "in thousands" in notes.lower():
        u.append("table stated in thousands; converted exactly to USD millions")
    if "scale" in notes.lower():
        u.append("scale stated in the table header was applied — confirm 'in millions' vs 'in thousands'")
    return u


def queue(store: DeltaStore, *, entity: str | None = None, metrics: set | None = None, period_types: set | None = None, from_period_end: str | None = None,
          limit: int = 500, ledger: DeltaStore | None = None, definition_notes: list | None = None) -> dict:
    idl = ledger or store
    regs = identity.registrants_for(idl, entity) if entity else []; evs = identity.succession_for(idl, entity) if entity else []
    from v9.delta.store import current
    items = []; skipped_reviewed = 0
    for f in current(store.records("Fact"), "fact_id"):
        if entity and f["entity"] != entity:
            continue
        if metrics and f["metric"] not in metrics:
            continue
        if period_types and f["period"]["type"] not in period_types:
            continue
        if from_period_end and (f["period"]["end"] or "") < from_period_end:
            continue
        eff = effective(store, f)
        if eff["review_id"] is not None:
            skipped_reviewed += 1; continue
        ent = identity.check_fact_entity(f, regs, evs) if regs else None
        src = store.get("Source", f["source_id"]) or {}
        items.append({"fact_id": f["fact_id"], "fact_record_id": f["record_id"], "entity": f["entity"], "reporting_cik": f.get("reporting_cik"), "metric": f["metric"],
                      "period": f["period"], "proposed_value": f["value"], "unit": f["unit"], "currency": f.get("currency"), "epistemic": f["epistemic"],
                      "proposed_model_use": SLOT_HINTS.get(f["metric"], "reference only (no cash-bridge slot)"),
                      "source": {"source_id": f["source_id"], "url": src.get("url"), "form": src.get("form"), "accession": src.get("accession"), "available_at": f["available_at"], "rights": src.get("rights")},
                      "passage": f["locator"].get("quote"), "locator": f["locator"], "uncertainty": _uncertainty(f, ent, definition_notes or []),
                      "entity_check": ent["model_use"] if ent else "NOT_CHECKED (no identity records for this entity)",
                      "current_status": f["support_review_status"], "decision_options": ["CONFIRMED", "CORRECTED", "REJECTED", "UNRESOLVABLE"]})
        if len(items) >= limit:
            break
    return {"schema": "yuclaw.delta.review-queue/1", "generated_at": now_ts(), "entity": entity, "items": items, "count": len(items), "already_reviewed_skipped": skipped_reviewed,
            "instructions": "Each item needs an owner decision. Nothing here is approved. CORRECTED and REJECTED need an error class. Only a decision recorded by the owner counts as an evaluation label.",
            "owner_labels_recorded": sum(1 for v in store.records("FactReview") if v["counts_as_evaluation_label"])}


def queue_xlsx(q: dict) -> bytes:
    from v9.delta.export import _put
    wb = Workbook(); ws = wb.active; ws.title = "Review queue"
    cols = ["fact_id", "entity", "reporting_cik", "metric", "period", "proposed_value", "unit", "currency", "proposed_model_use", "source_url", "accession", "available_at", "passage_or_cell", "uncertainty", "entity_check", "DECISION (owner)", "CORRECTED VALUE", "ERROR CLASS", "REASON", "MINUTES"]
    for i, c in enumerate(cols, 1):
        _put(ws, 1, i, c)
    for r, it in enumerate(q["items"], 2):
        vals = [it["fact_id"], it["entity"], it["reporting_cik"], it["metric"], it["period"]["label"], "UNKNOWN" if it["proposed_value"] is None else it["proposed_value"], it["unit"], it["currency"],
                it["proposed_model_use"], it["source"]["url"], it["source"]["accession"], it["available_at"] if "available_at" in it else it["source"]["available_at"],
                it["passage"] or it["locator"].get("table_cell") or json.dumps(it["locator"], sort_keys=True), " | ".join(it["uncertainty"]), it["entity_check"], "", "", "", "", ""]
        for c, v in enumerate(vals, 1):
            _put(ws, r, c, v)
    ws2 = wb.create_sheet("About")
    for r, line in enumerate([q["instructions"], f"generated_at {q['generated_at']}", f"items {q['count']}", "Formula calculation support: NONE (values only).",
                              "Decisions typed here are not recorded until entered through the workbench (v9.delta review) — the sheet is a worklist, not a ledger."], 1):
        _put(ws2, r, 1, line)
    buf = io.BytesIO(); wb.save(buf); return buf.getvalue()



def _usd_magnitude(item) -> float:
    try:
        v = abs(float(item["proposed_value"])) if item["proposed_value"] is not None else 0.0
    except ValueError:
        return 0.0
    return v if item["unit"].endswith("_million") else 0.0


def prioritize(q: dict, *, interpretations: dict | None = None) -> list[dict]:
    """Order queue items by decision relevance: (1) whether the fact can feed a cash-bridge slot (cashdef classification),
    (2) a curated competing interpretation with a quantified effect, (3) money magnitude (log-scaled), (4) uncertainty
    count and non-observed stage. The score orders work; it decides nothing and approves nothing."""
    import math
    from v9.delta import cashdef
    interpretations = interpretations or {}; out = []
    for it in q["items"]:
        cls = cashdef.classify(it["metric"]); feeds = any(cls in acc for acc in cashdef.ACCEPTS.values()) or cls in ("CFO", "CASH_INTEREST_CAPITALIZED", "PRINCIPAL_BUCKET", "PRINCIPAL_CONDITIONAL_PUT", "SHARES_CONDITIONAL", "SHARES_ISSUED")
        alt = interpretations.get(it["fact_id"])
        mag = _usd_magnitude(it); eff = float(alt["effect_usd_million"]) if alt and alt.get("effect_usd_million") is not None else 0.0
        score = (3.0 if feeds else 0.0) + (3.0 if alt else 0.0) + math.log10(1 + max(mag, eff)) + 0.3 * len(it["uncertainty"])
        out.append(dict(it, priority_score=round(score, 3), classification=cls, competing_interpretation=alt))
    return sorted(out, key=lambda x: -x["priority_score"])
