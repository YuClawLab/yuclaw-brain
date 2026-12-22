"""Issuer identity across registrants (ticker ≠ legal entity). Linked Registrant and SuccessionEvent records keep a
predecessor and a successor apart, with their accessions, reporting scope and effective dates; original filings are never
relabelled. Before model use, each fact's reporting entity is checked against those records; facts reported by both
registrants for the same accession/concept/period are counted once; a debt obligor and its parent guarantor are never
interchangeable. Primary-source verification is recorded as such — it is not owner review and not an evaluation label."""
from __future__ import annotations

from v9.delta.contracts import DeltaRefusal


def registrants_for(store, ticker: str) -> list[dict]:
    return [g for g in store.records("Registrant") if ticker in g["tickers"]]


def succession_for(store, ticker: str) -> list[dict]:
    return [e for e in store.records("SuccessionEvent") if e["ticker"] == ticker]


def check_fact_entity(fact: dict, registrants: list[dict], events: list[dict]) -> dict:
    """Returns {model_use: ALLOWED | REVIEW_REQUIRED | REFUSED, reasons}. Never mutates the fact."""
    rc = fact.get("reporting_cik")
    if rc is None:
        return {"model_use": "REVIEW_REQUIRED", "reasons": ["UNVERIFIED_REPORTING_ENTITY: the fact carries no reporting_cik; the ticker alone does not identify the registrant"]}
    ciks = {g["cik"] for g in registrants}
    if rc not in ciks:
        return {"model_use": "REFUSED", "reasons": [f"WRONG_ENTITY: reporting CIK {rc} is not a registrant linked to {fact['entity']} ({sorted(ciks)})"]}
    reasons = []; use = "ALLOWED"
    end = (fact.get("period") or {}).get("end"); acc = fact["source_id"].rsplit(":", 1)[1]
    for e in events:
        eff = e["effective_date"]
        joint = next((x for x in e["reporting_scope"] if x.get("rule") == "JOINT_LISTING_COUNT_ONCE" and x.get("accession") == acc), None)
        if joint is not None:
            if end == joint["period_end"]:
                reasons.append(f"JOINT_FILING: {acc} ({joint['form']} for {joint['period_end']}) is one filing listed under both CIKs; SEC companyfacts attributes it to {rc}; counted once")
            else:
                use = "REVIEW_REQUIRED"; reasons.append(f"COMPARATIVE_PERIOD: {acc} reports {joint['period_end']}; this value for a period ending {end} is a comparative — use one value per period (select_for_model), never add it")
            continue
        if rc == e["predecessor_cik"] and end and end >= eff:
            use = "REVIEW_REQUIRED"; reasons.append(f"PREDECESSOR_AFTER_SUCCESSION: predecessor-reported period ends {end}, on/after the {eff} succession; check which registrant's consolidated scope applies")
        if rc == e["successor_cik"] and end and end < eff:
            use = "REVIEW_REQUIRED"; reasons.append(f"SUCCESSOR_REPORTS_PREDECESSOR_PERIOD: successor-reported value for a period ending {end}, before the {eff} succession — a comparative, not an additional amount")
    return {"model_use": use, "reasons": reasons}


def merge_registrant_facts(fact_lists: list[list[dict]]) -> dict:
    """Combine facts parsed from several registrants' companyfacts. The same (metric, period, accession) is ONE fact,
    whichever CIK's file it came from; the other copies are recorded as duplicates, never summed."""
    kept: dict = {}; dups = []
    for facts in fact_lists:
        for f in facts:
            acc = f["source_id"].rsplit(":", 1)[1]
            key = (f["metric"], f["period"]["type"], f["period"]["start"], f["period"]["end"], acc)
            if key in kept:
                k = kept[key]
                if k["value"] != f["value"]:
                    raise DeltaRefusal("CROSS_REGISTRANT_VALUE_CONFLICT", f"{key}: {k['value']} ({k.get('reporting_cik')}) vs {f['value']} ({f.get('reporting_cik')})")
                dups.append({"key": list(key), "kept_reporting_cik": k.get("reporting_cik"), "duplicate_reporting_cik": f.get("reporting_cik")})
            else:
                kept[key] = f
    return {"facts": list(kept.values()), "duplicates": dups}


def obligor_role(event: dict, cik: str) -> str:
    dt = event["debt_treatment"]
    if cik == dt["primary_obligor_cik"]:
        return "PRIMARY_OBLIGOR"
    if cik == dt["guarantor_cik"]:
        return "PARENT_GUARANTOR"
    return "NOT_A_PARTY"


def select_for_model(facts: list[dict]) -> dict:
    """One value per (metric, period): the latest-available report wins; earlier reports of the same period are kept as
    alternates (restatement check), never summed. Differing values are surfaced as RESTATED_OR_CONFLICTING for review."""
    groups: dict = {}
    for f in facts:
        groups.setdefault((f["entity"], f["metric"], f["period"]["type"], f["period"]["start"], f["period"]["end"]), []).append(f)
    chosen = []; conflicts = []; overlaps = 0
    for k, fs in groups.items():
        fs = sorted(fs, key=lambda f: (f["available_at"], f["source_id"]))
        pick = fs[-1]; chosen.append(pick)
        if len(fs) > 1:
            overlaps += 1
            vals = {f["value"] for f in fs}
            if len(vals) > 1:
                conflicts.append({"key": list(k), "chosen": {"fact_id": pick["fact_id"], "value": pick["value"]}, "alternates": [{"fact_id": f["fact_id"], "value": f["value"], "available_at": f["available_at"]} for f in fs[:-1]],
                                  "code": "RESTATED_OR_CONFLICTING"})
    return {"facts": chosen, "overlapping_periods": overlaps, "conflicts": conflicts}
