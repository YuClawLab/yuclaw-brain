"""Peer comparisons only where compatible: same metric, same period (type and dates), same unit and currency, same
accounting basis. Anything else is shown with the reason it is NOT comparable instead of a number side by side.
No ranking, no ordering by value, no scores."""
from __future__ import annotations


def basis(fact: dict) -> str:
    c = (fact.get("locator") or {}).get("xbrl_concept") or ""
    return c.split(":", 1)[0] if ":" in c else (fact.get("accounting_basis") or "us-gaap")


def key(fact: dict) -> tuple:
    p = fact["period"]
    return (fact["metric"], p.get("type"), p.get("start"), p.get("end"), fact["unit"], fact.get("currency"), basis(fact))


def table(metric_label: str, facts: dict) -> dict:
    """facts: {ticker: fact or None}, in the caller's (alphabetical) order. The first ticker with a fact is the reference;
    every other ticker is COMPARABLE only when its key matches the reference key exactly."""
    ref = next((f for f in facts.values() if f), None); rows = []
    for tk, f in facts.items():
        if f is None:
            rows.append({"ticker": tk, "value": None, "status": "NO_FACT", "reason": "no sourced fact for this metric"}); continue
        if ref is None or key(f) == key(ref):
            rows.append({"ticker": tk, "value": f["value"], "period": f["period"].get("label"), "status": "COMPARABLE", "fact_id": f["fact_id"]}); continue
        diffs = [n for n, a, b in zip(("metric", "period type", "period start", "period end", "unit", "currency", "accounting basis"), key(f), key(ref)) if a != b]
        rows.append({"ticker": tk, "value": None, "period": f["period"].get("label"), "status": "NOT_COMPARABLE", "reason": "differs in " + ", ".join(diffs), "fact_id": f["fact_id"]})
    return {"metric": metric_label, "rows": rows, "ranking": "NONE"}
