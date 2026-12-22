"""Dated evidence for a corporate event or a listing line (V10 R03-37 W04). Deterministic; no network; nothing is written here.

Every statement quotes one archived document. Four dates stay separate and never stand in for each other:
  document date    when the document became public (the source index); unknown stays unknown
  event date       a date read inside the quotation (an actual event, or a proposed one, as the role says)
  cutoff           the project's information cutoff
  retrieval        when the copy was archived (never used as publication)

An event is observed only when a document that was public by the cutoff reports it as having happened, on a date not after the document itself.
A proposed date that has passed proves nothing. A document published after the cutoff is named and never settles the answer at the cutoff.
A listing line is established only when all six dimensions are each supported; issuer identity alone never is."""
from __future__ import annotations

import re

from v9.delta import source_chrono as SC, workspace as w
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.dated-evidence/1"
TYPES = ("EVENT", "LISTING")
OUTCOMES = ("PRICED", "COMPLETED", "EXERCISED", "EXPIRED")                       # something that happened
ROLES = ("ANNOUNCED", "PROPOSED_DATE") + OUTCOMES + ("TERMINATED", "DOCUMENT_REPLACED")
DIMENSIONS = ("issuer_identity", "class", "exchange", "symbol", "trading_currency", "effective_interval")
FINAL = ("COMPLETED", "EXERCISED", "EXPIRED")                                    # a pricing is an outcome of its own, not the completion of the event
MAX_STATEMENTS = 12
ALL_DOCUMENTS = "9999-12-31"                                                     # the view over everything on file (no cutoff)


def check(rec: dict) -> dict:
    why = []
    if rec.get("schema") != SCHEMA or rec.get("type") not in TYPES:
        raise DeltaRefusal("DATED_EVIDENCE", "not a dated-evidence record")
    ss = rec.get("statements")
    if not isinstance(ss, list) or not 1 <= len(ss) <= MAX_STATEMENTS:
        raise DeltaRefusal("DATED_EVIDENCE", f"give 1 to {MAX_STATEMENTS} statements")
    allowed = ROLES if rec["type"] == "EVENT" else DIMENSIONS + ("DOCUMENT_REPLACED",)
    for s in ss:
        if s.get("role") not in allowed:
            why.append(f"role {s.get('role')!r}")
        if not s.get("quote") or not (s.get("source") or {}).get("doc_sha256"):
            why.append(f"{s.get('role')}: a quotation and its document are required")
        if s.get("role") == "DOCUMENT_REPLACED" and not s.get("replaces"):
            why.append("DOCUMENT_REPLACED: name the replaced document")
    if why:
        raise DeltaRefusal("DATED_EVIDENCE", "; ".join(why))
    return rec


def _earliest_day(times) -> str | None:
    """IR42-03: the earliest UTC day among several recorded publication times (a bare date is its own day; an unreadable one is skipped:
    the readable ones still show the bytes existed by then); None if none can be read."""
    days = []
    for x in times:
        b = SC.instant_bounds(x)
        days.append(b[0].date().isoformat() if b else (x if SC.real_date(x) else None))
    days = [d for d in days if d]
    return min(days) if days else None


def _doc_day(r: dict) -> str | None:
    """The day a statement's document speaks from: its one recorded date, or (several recorded times) the earliest of them, so a
    statement about a later date is never read as an observation (IR42-03)."""
    if r.get("document_date"):
        return r["document_date"][:10]
    return r.get("document_date_earliest")


def _rows(rec: dict, cutoff: str, states: dict | None) -> list:
    """Each statement with whether its document may be used at the cutoff, and why not."""
    rows = []
    for i, s in enumerate(rec["statements"]):
        src = s["source"]; pub = src.get("published"); many = [x for x in (src.get("publications_recorded") or []) if x]
        if len(many) > 1:                                                     # R03-42 wc (R0342-WC-EVENTS-02): the same bytes carry more than one recorded
            if cutoff == ALL_DOCUMENTS:                                       # publication time; each is checked, one answer only when they agree (the
                el = {"state": "ELIGIBLE"}                                    # revision rule R0339-WB-PUBCONFLICT); never chosen by list order
            else:
                sts = {SC.eligibility(cutoff=cutoff, published=x)["state"] for x in many}
                el = {"state": sts.pop() if len(sts) == 1 else "AVAILABILITY_UNKNOWN"}
            pub = None
        else:
            el = {"state": "ELIGIBLE" if pub else "AVAILABILITY_UNKNOWN"} if cutoff == ALL_DOCUMENTS else SC.eligibility(cutoff=cutoff, published=pub)
        bytes_ = (states or {}).get(i, "AS_RECORDED")
        use = "SOURCE_UNAVAILABLE" if bytes_ in ("NO_DOCUMENT", "QUOTE_MISSING") else el["state"]
        rows.append({"n": i, "role": s["role"], "value": s.get("value"), "event_date": s.get("event_date"), "document_date": pub, "doc_sha256": src["doc_sha256"], "source_check": bytes_, "use": use, "replaces": s.get("replaces")})
        if len(many) > 1:
            rows[-1]["document_dates_recorded"] = sorted(many)
            rows[-1]["document_date_earliest"] = _earliest_day(many)          # IR42-03: the bytes existed by the earliest recorded time
    gone = {r["replaces"]: r["n"] for r in rows if r["role"] == "DOCUMENT_REPLACED" and r["use"] == "ELIGIBLE"}
    for r in rows:
        if r["role"] != "DOCUMENT_REPLACED" and r["use"] == "ELIGIBLE" and r["doc_sha256"] in gone:
            r["use"] = "SOURCE_REPLACED"
        if r["role"] in OUTCOMES + ("TERMINATED",) and r["use"] == "ELIGIBLE" and r["event_date"] and _doc_day(r) and r["event_date"] > _doc_day(r):
            r["use"] = "DATE_AFTER_THE_DOCUMENT"                                  # the document speaks about the future: not an observation
    return rows


def event_at(rec: dict, cutoff: str, states: dict | None = None) -> dict:
    """What the documents establish about one event at one cutoff."""
    check(rec); rows = _rows(rec, cutoff, states); ok = [r for r in rows if r["use"] == "ELIGIBLE"]
    done = [r for r in ok if r["role"] in FINAL]; stop = [r for r in ok if r["role"] == "TERMINATED"]; every = [r for r in rows if r["role"] in FINAL + ("TERMINATED",)]
    dates = sorted({r["event_date"] for r in done if r["event_date"]}); kinds = {r["role"] for r in done}
    if (done and stop) or len(dates) > 1 or len(kinds) > 1:
        st, why = "CONFLICTING", "THE_DOCUMENTS_DISAGREE"
    elif done:
        st, why = "OBSERVED", None
    elif stop:
        st, why = "TERMINATED", None
    else:
        uses = {r["use"] for r in every}
        st, why = next(((u, u) for u in ("SOURCE_REPLACED", "SOURCE_UNAVAILABLE") if u in uses), ("PUBLISHED_AFTER_CUTOFF", "LATER_DOCUMENT") if "NOT_YET_PUBLIC" in uses else
                       ("AVAILABILITY_UNKNOWN", "NO_PUBLICATION_DATE") if "AVAILABILITY_UNKNOWN" in uses else ("NOT_EVIDENCED", "DATE_AFTER_THE_DOCUMENT" if uses else "NO_OUTCOME_DOCUMENT"))
        if st in ("SOURCE_REPLACED", "SOURCE_UNAVAILABLE"):
            st = "SOURCE_NO_LONGER_SUPPORTS"
    prop = sorted({r["event_date"] for r in ok if r["role"] == "PROPOSED_DATE" and r["event_date"]})
    passed = bool(prop) and cutoff != ALL_DOCUMENTS and prop[-1] < cutoff[:10]
    return {"cutoff": None if cutoff == ALL_DOCUMENTS else cutoff, "outcome": st, "why": why, "kind": next(iter(kinds)) if len(kinds) == 1 and st == "OBSERVED" else None, "event_date": dates[0] if st == "OBSERVED" and dates else None,
            "event_date_state": "READ_IN_THE_QUOTATION" if st == "OBSERVED" and dates else "NOT_STATED", "announced": [r["document_date"] for r in ok if r["role"] == "ANNOUNCED"], "priced": [r["event_date"] for r in ok if r["role"] == "PRICED"],
            "proposed_dates": prop, "proposed_date_passed": passed, "statements": rows}


# R03-48 wr (R0348-WR-CHRONO-STAGE-01, order s26): the summary named the announcement but never the pricing, so 'announced and priced, not
# closed' read like 'announced only'. Read-time only: computed from an event_at() result, never stored, never part of a result digest.
STAGES = ("ANNOUNCED", "PRICED", "OUTCOME")


def stages(at: dict) -> dict:
    """Each stage of one event at one cutoff (from event_at): ANNOUNCED (document dates), PRICED (pricing dates), OUTCOME (completed,
    exercised, expired or terminated, as established) — EVIDENCED or NOT_EVIDENCED, and the first stage without evidence (None when the
    outcome is established). A stage that a given kind of event never has (a merger is not priced) is still shown, never inferred."""
    ok = [r for r in at.get("statements") or [] if r.get("use") == "ELIGIBLE"]
    ann = sorted({r.get("document_date") or "" for r in ok if r["role"] == "ANNOUNCED"} - {""})
    ann_n = sum(1 for r in ok if r["role"] == "ANNOUNCED")
    prc = sorted({r["event_date"] for r in ok if r["role"] == "PRICED" and r.get("event_date")})
    prc_n = sum(1 for r in ok if r["role"] == "PRICED")
    done = at.get("outcome") in ("OBSERVED", "TERMINATED")
    out = [{"stage": "ANNOUNCED", "state": "EVIDENCED" if ann_n else "NOT_EVIDENCED", "dates": ann},
           {"stage": "PRICED", "state": "EVIDENCED" if prc_n else "NOT_EVIDENCED", "dates": prc},
           {"stage": "OUTCOME", "state": "EVIDENCED" if done else "NOT_EVIDENCED", "dates": [at["event_date"]] if done and at.get("event_date") else [], "outcome": at.get("outcome")}]
    return {"stages": out, "first_missing": None if done else "OUTCOME"}


def listing_at(rec: dict, cutoff: str, states: dict | None = None) -> dict:
    """The six dimensions of one listing line, each with its own status and documents."""
    check(rec); rows = _rows(rec, cutoff, states); dims = {}
    for d in DIMENSIONS:
        mine = [r for r in rows if r["role"] == d]; ok = [r for r in mine if r["use"] == "ELIGIBLE"]; vals = sorted({str(r["value"]) for r in ok}); why = None
        if not mine:
            st, why = "UNKNOWN", "NO_DOCUMENT_STATES_IT"
        elif not ok:
            st, why = "NOT_ESTABLISHED", mine[0]["use"]
        elif d != "effective_interval" and len(vals) > 1:
            st, why = "NOT_ESTABLISHED", "DOCUMENTS_DISAGREE"
        elif d == "effective_interval":
            reach = max((min(r["event_date"] or "", _doc_day(r) or "") for r in ok), default="")       # a future date in an earlier document is not continuity
            st, why = ("SUPPORTED", None) if reach and (cutoff == ALL_DOCUMENTS or reach >= cutoff[:10]) else ("NOT_ESTABLISHED", "DOES_NOT_REACH_THE_CUTOFF" if reach else "NO_DATE_IN_THE_QUOTATION")
        else:
            st = "SUPPORTED"
        dims[d] = {"state": st, "why": why, "values": vals, "statements": [r["n"] for r in mine]}
    sup = [d for d in DIMENSIONS if dims[d]["state"] == "SUPPORTED"]
    state = "LISTING_ESTABLISHED" if len(sup) == 6 else "ISSUER_ONLY" if sup == ["issuer_identity"] else "PARTIAL" if sup else "NOTHING_SUPPORTED"
    return {"cutoff": None if cutoff == ALL_DOCUMENTS else cutoff, "state": state, "supported": sup, "open": [d for d in DIMENSIONS if d not in sup], "dimensions": dims, "statements": rows}


def evaluate(rec: dict, states: dict | None = None) -> dict:
    """The stored result: at the record's cutoff, and over every document on file. A missing cutoff stays missing (no date is assumed)."""
    fn = event_at if rec["type"] == "EVENT" else listing_at; cut = rec.get("cutoff")
    out = {"schema": SCHEMA + "#result", "at_cutoff": fn(rec, cut, states) if cut else None, "all_documents": fn(rec, ALL_DOCUMENTS, states),
           "rule": "a passed proposed date is not completion; a document after the cutoff does not settle the answer at the cutoff" if rec["type"] == "EVENT" else "issuer identity alone is not a listing line; nothing is inferred from a present-day listing"}
    out["result_digest"] = w.digest(out); return out


def card_listing(cc: dict) -> dict:
    """R03-37 W04: the six dimensions of a catalog company's line, read only from the evidence its card carries. A sponsor's holdings file states
    the exchange, currency and symbol of a line on one date; an issuer quotation states what its own words say. Nothing is filled in."""
    import re
    dims = {d: {"state": "UNKNOWN", "why": "NO_DOCUMENT_STATES_IT", "values": [], "cite": None} for d in DIMENSIONS}
    def put(d, v, cite):
        dims[d] = {"state": "SUPPORTED", "why": None, "values": [v], "cite": cite}
    sym = str(cc.get("ticker") or "")
    for ev in (cc.get("listing") or {}).get("evidence") or []:
        if ev.get("exchange") and ev.get("trading_currency"):
            cite = f'{ev.get("fund")} holdings file, {ev.get("as_of")}'
            put("exchange", ev["exchange"], cite); put("trading_currency", ev["trading_currency"], cite); put("symbol", sym, cite)
            dims["effective_interval"] = {"state": "NOT_ESTABLISHED", "why": "ONE_DATE_ONLY", "values": [str(ev.get("as_of"))], "cite": cite}
        elif ev.get("quote"):
            q = ev["quote"]; cite = q; first = str(cc.get("name") or "").split(" ")[0]
            words = str(cc.get("name") or "").split(" "); who = " ".join(words[:2]) if len(first) <= 2 and len(words) > 1 else first   # R03-39 (H-WD-01): "TC Energy", not "TC" alone and not nothing
            for d, pat in (("exchange", r"Toronto Stock Exchange|\bTSX\b"), ("symbol", r"\b" + re.escape(sym) + r"\b" if sym else r"(?!)"), ("class", r"(?i:common shares|class [A-Z] \w+ shares|subordinate voting shares)"), ("issuer_identity", r"\b" + re.escape(who) + r"\b" if len(who) > 2 else r"(?!)")):
                m = re.search(pat, q)
                if m:
                    put(d, m.group(0), cite)
            m = re.search(r"\bTSX:" + re.escape(sym) + r"\s+(CAD|USD)\b", q) if sym else None          # a price quoted for this very line; "amounts are in Canadian dollars" is about the report
            if m:
                put("trading_currency", m.group(1), cite)
            if dims["effective_interval"]["state"] == "UNKNOWN":
                dims["effective_interval"] = {"state": "NOT_ESTABLISHED", "why": "NO_DATE_IN_THE_QUOTATION", "values": [], "cite": cite}
    if dims["issuer_identity"]["state"] == "UNKNOWN" and cc.get("issuer_key"):
        dims["issuer_identity"] = {"state": "NOT_ESTABLISHED", "why": "NUMBER_WITHOUT_A_CITED_DOCUMENT", "values": [cc["issuer_key"]], "cite": None}
    sup = [d for d in DIMENSIONS if dims[d]["state"] == "SUPPORTED"]
    return {"state": "LISTING_ESTABLISHED" if len(sup) == 6 else "PARTIAL" if sup else "NOTHING_SUPPORTED", "dimensions": dims, "supported": sup}


# ---------------------------------------------------------------- ETF performance figures published on different bases (cards)
BASIS_DIMENSIONS = ("period", "currency", "return_basis", "distribution_treatment", "fee_basis")


def comparison_basis(cards: list) -> dict:
    """Which of the five dimensions two to three published performance tables share. A dimension counts only when the card records it
    (performance.basis_fields); the period's end is also read from the table's own date. Figures are never adjusted."""
    cols = []
    for c in cards:
        p = c.get("performance") or {}; bf = p.get("basis_fields") or {}
        bf = {d: (None if placeholder(bf.get(d)) else bf.get(d)) for d in BASIS_DIMENSIONS}       # R03-48 wr (R0348-WR-HEDGE-01): a placeholder states no basis
        cols.append({"fund": c["ticker"], "as_of": p.get("as_of"), "has_figures": bool(p.get("rows")), "fields": {d: bf.get(d) for d in BASIS_DIMENSIONS} | ({} if bf.get("period") else {"period": p.get("as_of")})})
    dims = {}
    for d in BASIS_DIMENSIONS:
        vs = [c["fields"][d] for c in cols]
        dims[d] = {"values": vs, "state": "DIFFERENT" if len({v for v in vs if v}) > 1 else "NOT_STATED" if any(not v for v in vs) else "SAME"}
    missing = [c["fund"] for c in cols if not c["has_figures"]]
    st = "NO_FIGURES" if missing else "INCOMPATIBLE" if any(v["state"] == "DIFFERENT" for v in dims.values()) else "NOT_ESTABLISHED" if any(v["state"] == "NOT_STATED" for v in dims.values()) else "SAME_BASIS"
    hv = [hedging_policy(c.get("fx_policy")) for c in cards]                         # R03-43 xk (WF-06): the card's stated currency-hedging policy
    hst = "NOT_STATED" if any(v is None for v in hv) else ("SAME" if len(set(hv)) == 1 else "DIFFERENT")
    overall = st if st != "SAME_BASIS" else {"SAME": "SAME_BASIS", "DIFFERENT": "INCOMPATIBLE", "NOT_STATED": "NOT_ESTABLISHED"}[hst]
    return {"state": st, "dimensions": dims, "no_figures": missing, "funds": [c["fund"] for c in cols],
            "hedging": {"state": hst, "values": hv}, "overall": overall}


_HEDGE_UNSTATED = ("NOT_STATED", "N/A")


# R03-48 wr (R0348-WR-HEDGE-01): a field holding only a placeholder states nothing. Before, '—', 'N.A.', 'not applicable' or a sheet's
# 'Currency Hedging N/A' were read as stated words, so two cards printing '—' had the SAME hedging policy and compared SAME_BASIS.
_PLACEHOLDER = re.compile(r"^(?:currency\s+hedging\s*:?\s*)?(?:n\.?\s*/?\s*a\.?|not\s+(?:applicable|available|stated|disclosed)|unknown|tbd|[-\u2010-\u2015\u2212]+)$", re.I)


def placeholder(v) -> bool:
    """True when a published field holds no statement at all (empty, a dash, N/A, not applicable / available / stated / disclosed)."""
    if v is None:
        return True
    return isinstance(v, str) and (not v.strip() or bool(_PLACEHOLDER.match(" ".join(v.split()))))


def hedging_policy(v):
    """A card's currency-hedging policy as stated, or None when the card records none (empty, NOT_STATED…, 'N/A (as published; the page
    does not say…)', or a placeholder such as '—'). Trading in CAD never implies hedging, and a missing policy is never read as 'unhedged'.
    Two stated policies count as the same only when their words are identical."""
    v = (v or "").strip() if isinstance(v, str) else ""
    return None if not v or v.upper().startswith(_HEDGE_UNSTATED) or placeholder(v) else v


# ---------------------------------------------------------------- the fixed coverage register: why a numerator moved, or did not
def numerator(status26: dict) -> dict:
    """24 of 26 and the reason for any change. The denominator never moves; a changed total must be explained by named claims."""
    den = int(status26.get("denominator") or 26); prior, now = status26.get("prior_totals") or {}, status26.get("checker_now_totals") or status26.get("totals") or {}
    if den != 26 or sum(now.values()) != den or (prior and sum(prior.values()) != den):
        raise DeltaRefusal("COVERAGE_DENOMINATOR", f"the claim sample has 26 claims; found {now} (never shortened)")
    changed = list(status26.get("checker_changed") or []); moved = bool(prior) and prior != now
    if moved and not changed:
        raise DeltaRefusal("COVERAGE_NUMERATOR", f"the matched count moved from {prior} to {now} but no changed claim is named")
    open_ = [{"claim": r["claim_id"], "why": (r.get("checker_now") or {}).get("quantity_state")} for r in status26.get("rows") or [] if (r.get("checker_now") or {}).get("outcome") == "UNRESOLVED"]
    return {"denominator": den, "matched": now.get("MATCHED", 0), "prior_matched": prior.get("MATCHED") if prior else None, "changed_claims": changed, "reason": "CHANGED_CLAIMS" if moved else "UNCHANGED", "unresolved": open_}
