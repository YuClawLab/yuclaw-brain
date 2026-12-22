"""Load parser-extracted facts into a DeltaStore, and reconcile a reported annual cash-flow anchor.

ingest_parsed: one Source per filing accession (SEC_PUBLIC_FILING, locator-only — no text in the ledger; publication time
UNKNOWN unless the submissions index gives the acceptance time; available_as_of = the filing date), then every Fact.
Idempotent by op_id. Facts stay PARSER_EXTRACTED until an owner review changes their support status.

reported_anchor: for one fiscal year end, gather reported CFO, cash interest paid and capex, and DERIVE operating cash
BEFORE interest = CFO + cash interest paid (US GAAP classifies interest paid in operating activities; IFRS issuers may
not — the anchor refuses to derive when the classification is unknown). Interest is then subtracted exactly once in the
model. Every missing input stays UNKNOWN; the anchor is a reported-history reference, not a forecast."""
from __future__ import annotations

import hashlib
import json
import pathlib
from decimal import Decimal

from v8.workbench import money
from v9.delta.contracts import DeltaRefusal
from v9.delta.store import DeltaStore, now_ts

INTEREST_IN_OPERATING = {"us-gaap": "US GAAP ASC 230: interest paid is an operating cash outflow (unless capitalized)"}


def ingest_parsed(store: DeltaStore, parsed_path, *, filings_index: dict | None = None, observed_at: str | None = None, limit_period_end_from: str | None = None) -> dict:
    data = json.loads(pathlib.Path(parsed_path).read_text()); ticker = data["ticker"].split("_")[0]
    facts = data["facts"]
    if limit_period_end_from:
        facts = [f for f in facts if (f["period"]["end"] or "") >= limit_period_end_from]
    # deterministic: the observation time of a source is the parser run's observation time (same for every fact of the file),
    # so a replay of the same file reproduces byte-identical records and is a no-op
    obs = observed_at or (facts[0]["observed_at"] if facts else now_ts()); added = {"sources": 0, "facts": 0, "duplicates": 0}
    accs = {}
    for f in facts:
        accs.setdefault(f["source_id"], f["available_at"])
    for sid, avail in sorted(accs.items()):
        acc = sid.rsplit(":", 1)[1]; meta = (filings_index or {}).get(acc, {})
        cik = meta.get("cik")
        raw = {"source_id": sid, "title": f"{ticker} {meta.get('form', 'filing')} {acc}", "issuer": ticker,
               "url": f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}/" if cik else None,
               "form": meta.get("form"), "accession": acc, "rights": "SEC_PUBLIC_FILING", "fictional": False,
               "published_at": meta.get("published_at"), "observed_at": obs, "available_as_of": max(avail, meta.get("published_at") or avail), "version": 1,
               "notes": "locator-only; values come from SEC companyfacts (XBRL) for this accession"}
        _, dup = store.put("Source", raw, op_id="ingest:src:" + hashlib.sha256(sid.encode()).hexdigest()[:40])
        added["duplicates" if dup else "sources"] += 1
    for f in facts:
        _, dup = store.put("Fact", f, op_id="ingest:fact:" + hashlib.sha256(f["fact_id"].encode()).hexdigest()[:40])
        added["duplicates" if dup else "facts"] += 1
    return added


def _pick(facts, metric, end):
    """Latest-filed FY value for `metric` with period end `end` (an amendment or later comparative supersedes an earlier filing)."""
    c = [f for f in facts if f["metric"] == metric and f["period"]["type"] == "FY" and f["period"]["end"] == end]
    return max(c, key=lambda f: f["available_at"]) if c else None


def reported_anchor(facts: list[dict], fy_end: str, *, taxonomy: str = "us-gaap") -> dict:
    cfo = _pick(facts, "operating_cash_flow_reported", fy_end)
    intr = _pick(facts, "cash_interest_paid_net", fy_end) or _pick(facts, "cash_interest_paid", fy_end)
    capex = _pick(facts, "capex_ppe_payments", fy_end)
    shares = _pick(facts, "shares_weighted_average_diluted", fy_end)
    v = lambda f: None if f is None or f["value"] is None else money.parse_amount(f["value"])
    row = lambda f: None if f is None else {"fact_id": f["fact_id"], "value": f["value"], "unit": f["unit"], "available_at": f["available_at"], "locator": f["locator"]}
    out = {"fy_end": fy_end, "inputs": {"cfo_reported": row(cfo), "cash_interest_paid": row(intr), "capex_ppe_payments": row(capex), "shares_weighted_average_diluted": row(shares)},
           "classification_basis": INTEREST_IN_OPERATING.get(taxonomy, "UNKNOWN")}
    if taxonomy not in INTEREST_IN_OPERATING:
        out["operating_cash_before_interest"] = {"value": None, "status": "UNKNOWN", "reason": "interest-paid classification unknown for this taxonomy (IFRS allows operating or financing)"}
    elif cfo is None or intr is None:
        out["operating_cash_before_interest"] = {"value": None, "status": "UNKNOWN", "reason": "missing " + ", ".join(k for k, f in (("CFO", cfo), ("interest paid", intr)) if f is None) + " (missing is not zero)"}
    else:
        val = money.exact(lambda: v(cfo) + v(intr))
        out["operating_cash_before_interest"] = {"value": format(val, "f"), "status": "DERIVED", "formula": "CFO_reported + cash_interest_paid", "derived_from": [cfo["fact_id"], intr["fact_id"]]}
    if out["operating_cash_before_interest"]["value"] is not None and capex is not None and intr is not None:
        oc = Decimal(out["operating_cash_before_interest"]["value"])
        out["cash_after_capex_and_interest_before_principal"] = {"value": format(money.exact(lambda: oc - v(capex) - v(intr)), "f"), "status": "DERIVED",
                                                                 "note": "equals CFO − capex; principal repayments are NOT included because scheduled vs voluntary repayment is not separable from companyfacts"}
    else:
        out["cash_after_capex_and_interest_before_principal"] = {"value": None, "status": "UNKNOWN"}
    gross = _pick(facts, "cash_interest_paid", fy_end); net = _pick(facts, "cash_interest_paid_net", fy_end)
    out["definition_notes"] = []
    if gross is not None and net is not None and gross["value"] != net["value"]:
        out["definition_notes"].append({"code": "INTEREST_DEFINITION_DIFFERS", "severity": "MEDIUM",
                                        "detail": f"InterestPaidNet={net['value']} (net of capitalized interest; the amount inside CFO) vs InterestPaid={gross['value']} (gross). The add-back uses the net figure; capitalized interest sits in investing cash flow and is a real cash cost the reviewer must place explicitly.",
                                        "fact_ids": [net["fact_id"], gross["fact_id"]]})
    out["mandatory_principal"] = {"value": None, "status": "UNKNOWN", "reason": "debt maturity ladder is in the notes; RepaymentsOfLongTermDebt mixes scheduled and voluntary repayment"}
    out["not_a_forecast"] = True
    return out
