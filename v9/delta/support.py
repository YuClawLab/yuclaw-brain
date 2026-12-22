"""Draft source-support packets (V10 R03-14 W6). For one incomplete financing term or source-context field, a packet shows the exact
archived passage (bytes, digest, locator), the proposed typed metadata beside the previous metadata, the calculations that depend
on it and the consequence of leaving it unresolved. It reduces review work; it decides nothing.

Source research (what a document states: an amount, a date, a currency, an entity) is kept apart from owner interpretation and
financial-policy choices (which account pays, which alternative to pursue, a sign convention the document does not state). No
choice is preselected and nothing is applied: a proposal is not a correction, and the packet carries no authority."""
from __future__ import annotations

import copy
import hashlib

from v9.delta import financing as F, research as R, srcindex as SI, workspace as w
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.support-packet/1"
OWNER_POLICY_FIELDS = ("receiving_account", "paying_use", "fractional_share_policy", "sign_convention", "allocation_policy", "selected_alternative")
SOURCE_FIELDS = ("amount", "fees", "availability_date", "maturity", "rate_percent", "reference_percent", "spread_percent", "cash_interest_events", "repayments", "gross_proceeds", "issue_price", "existing_shares", "settlement_date",
                 "original_principal", "redemption_amount", "redemption_basis", "cash_interest_due", "conversion_price", "conversion_rate_per_1000", "date", "interest_date", "facility_capacity", "authorized_shares_available",
                 "reporting_entity", "consolidation", "currency", "scale", "measurement_date", "duration_start", "duration_end", "payment_bucket", "period_kind", "concept", "measure", "borrower", "instrument", "coupon_basis", "share_class")


def classify(field: str) -> str:
    return "OWNER_POLICY" if field in OWNER_POLICY_FIELDS else ("SOURCE_RESEARCH" if field in SOURCE_FIELDS else "SOURCE_RESEARCH")


def passage(desk, sha: str | None, quote: str | None) -> dict:
    """The archived bytes of the passage, located by quotation, or the precise reason it is not available."""
    if not sha:
        return {"state": "NO_DOCUMENT_PINNED", "request": "name the document (and its content hash) that states this term"}
    op = SI.open_verified(desk.root, sha)
    if not op or op.get("raw") is None:
        return {"state": "DOCUMENT_NOT_IN_ARCHIVE", "doc_sha256": sha, "request": f"supply the document with sha256 {sha}"}
    raw = op["raw"]
    if not quote:
        return {"state": "DOCUMENT_AVAILABLE_NO_QUOTATION", "doc_sha256": sha, "bytes": len(raw)}
    from v9.delta import source_view as SV
    v = SV.text_view_for(raw); n = v["text"].count(quote)
    if n == 0:
        return {"state": "QUOTATION_NOT_FOUND", "doc_sha256": sha, "quote": quote}
    i = v["text"].index(quote); b0 = len(v["text"][:i].encode("utf-8")); qb = quote.encode("utf-8")
    return {"state": "LOCATED" if n == 1 else "AMBIGUOUS_OCCURRENCES", "doc_sha256": sha, "text_view_sha256": v.get("sha256"), "byte_start": b0, "byte_end": b0 + len(qb), "occurrences": n, "quote": quote, "quote_sha256": hashlib.sha256(qb).hexdigest()}


def from_term(desk, alt_rec: dict, field: str, *, proposed: dict | None = None, sha: str | None = None, quote: str | None = None) -> dict:
    """A packet for one term of a saved alternative. `proposed` = {value, origin, ref}; nothing is written to the alternative."""
    a = F._alt_body(alt_rec); pv = F.preview(a); before = F.term(a, field)
    if field not in F.KIND_FIELDS[a["kind"]]:
        raise DeltaRefusal("SUPPORT_INPUT", f"{field} is not a term of a {a['kind']} alternative")
    blocks = next((m["blocks"] for m in pv["missing"] if m["field"] == field), [])
    deps = []
    st = R.ResearchStore(desk.root)
    for c in st.current("FIN_COMPARISON"):
        if any(x["id"] == alt_rec["id"] for x in c["body"]["alternatives"]):
            col = next((x for x in c["body"]["result"]["columns"] if x["id"] == alt_rec["id"]), {})
            deps.append({"record": c["id"], "revision": c["revision"], "kind": "FIN_COMPARISON", "name": c["name"], "column_status": col.get("status"), "first_unmet_date": col.get("first_unmet_date"), "uses_revision": next(x["rev"] for x in c["body"]["alternatives"] if x["id"] == alt_rec["id"])})
    for wt in st.current("WITNESS"):
        if any(x["id"] == alt_rec["id"] for x in wt["body"]["alternatives"]):
            deps.append({"record": wt["id"], "revision": wt["revision"], "kind": "WITNESS", "name": wt["name"]})
    after = None
    if proposed:
        after = {"value": proposed.get("value"), "origin": proposed.get("origin") or "SOURCE", "ref": proposed.get("ref") or ({"doc_sha256": sha, "quote": quote} if sha else None)}
        trial = copy.deepcopy(a); trial.setdefault("terms", {})[field] = after
        try:
            pv2 = F.preview(trial); effect = {"outputs_before": {k: v for k, v in pv["outputs"].items() if k in ("net_proceeds", "new_shares", "post_shares", "cash_due", "obligations")}, "outputs_after": {k: v for k, v in pv2["outputs"].items() if k in ("net_proceeds", "new_shares", "post_shares", "cash_due", "obligations")}, "unblocked": [b for b in blocks if b not in sum((m["blocks"] for m in pv2["missing"]), [])]}
        except DeltaRefusal as exc:
            effect = {"refused": str(exc)}
    else:
        effect = None
    body = {"schema": SCHEMA, "subject": {"kind": "FIN_TERM", "alternative": alt_rec["id"], "revision": alt_rec["revision"], "field": field, "label": a.get("label")}, "category": classify(field),
            "passage": passage(desk, sha, quote), "before": before, "proposed": after, "effect_if_adopted_in_a_new_draft": effect, "dependent_records": deps,
            "if_left_unresolved": {"blocks": blocks, "statement": (f"{field} stays {before['origin'].lower()}: " + (f"it blocks {', '.join(blocks)}" if blocks else "the computed outputs keep the current value, which is " + ("a hypothetical input" if before["origin"] == "ASSUMPTION" else "stated as above")))},
            "owner_items": [{"field": field, "question": "a modeling or policy choice for the owner, not a source fact", "choices": None, "selected": None}] if classify(field) == "OWNER_POLICY" else [],
            "source_items": [{"field": field, "document_request": (passage(desk, sha, quote) or {}).get("request") or "the passage above, or a document that states it", "state": "PROPOSED" if after else "OPEN"}] if classify(field) == "SOURCE_RESEARCH" else [],
            "applied": False, "authority": "NONE — a proposal; nothing is applied, reviewed or approved", "no_default_selection": True}
    body["packet_digest"] = w.digest(body)
    return body


def from_binding(desk, b_rec: dict, field: str, *, proposed_value=None, sha: str | None = None, quote: str | None = None) -> dict:
    b = b_rec["body"]; before = b["fields"].get(field)
    if before is None:
        raise DeltaRefusal("SUPPORT_INPUT", f"{field} is not a field of a context binding")
    after = {"value": proposed_value, "origin": "QUOTATION" if quote else "USER_ASSUMPTION", "where": [quote] if quote else ["proposed"]} if proposed_value is not None else None
    body = {"schema": SCHEMA, "subject": {"kind": "CONTEXT_BINDING", "binding": b_rec["id"], "revision": b_rec["revision"], "field": field, "locator": b["locator"]}, "category": classify(field),
            "passage": passage(desk, sha or b["locator"]["doc_sha256"], quote), "before": before, "proposed": after, "dependent_records": [], "if_left_unresolved": {"statement": f"{field} stays {before.get('state', '').lower().replace('_', ' ')}; a check that needs it reports it as not checked"},
            "owner_items": [{"field": field, "question": "an interpretation the document does not state", "selected": None}] if classify(field) == "OWNER_POLICY" else [],
            "source_items": [{"field": field, "document_request": "a passage that states it for this cell", "state": "PROPOSED" if after else "OPEN"}] if classify(field) != "OWNER_POLICY" else [],
            "applied": False, "authority": "NONE — a proposal; nothing is applied, reviewed or approved", "no_default_selection": True}
    body["packet_digest"] = w.digest(body)
    return body


def save(desk, body: dict, *, project: str | None = None, name: str = "") -> dict:
    b = copy.deepcopy(body); b["project"] = project
    if b.get("applied"):
        raise DeltaRefusal("SUPPORT_AUTHORITY", "a support packet cannot record an applied change")
    return R.ResearchStore(desk.root).save("SUPPORT_PACKET", b, name=name or f"Support: {body['subject'].get('field')}")
