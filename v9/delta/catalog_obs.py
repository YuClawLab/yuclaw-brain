"""Current-period selection for SEC companyfacts observations on catalog cards. A concept a company stopped using must
not supply an old period: annual flows must be full fiscal years ending on/after `annual_from`; balances must be dated
on/after `point_from`. Otherwise the next concept is tried and, failing that, the observation stays missing."""
from __future__ import annotations

import datetime

FORMS = ("40-F", "10-K", "10-Q", "6-K", "20-F")


def _days(a: str, b: str) -> int:
    return (datetime.date.fromisoformat(b) - datetime.date.fromisoformat(a)).days


def pick_current(facts: dict, concepts: list, *, annual: bool, annual_from: str = "2025-01-01", point_from: str = "2025-06-30"):
    for tax, con in concepts:
        c = facts.get(tax, {}).get(con)
        if not c:
            continue
        for unit, rows in c["units"].items():
            rows = [r for r in rows if r.get("form") in FORMS]
            if annual:
                rows = [r for r in rows if r.get("start") and _days(r["start"], r["end"]) > 300 and r["end"] >= annual_from]
            else:
                rows = [r for r in rows if not r.get("start") and r["end"] >= point_from]
            if rows:
                return tax, con, unit, max(rows, key=lambda r: (r["end"], r["filed"]))
    return None


def reporting_is_independent_of_listing(card: dict) -> list:
    """A CAD TSX line never changes the currency of what the issuer reports: every observation keeps its source unit."""
    bad = []
    rc = str(card.get("reporting_currency", ""))
    for o in card.get("observations", []):
        u = str(o.get("unit", ""))
        if rc.startswith("USD") and u.startswith("CAD"):
            bad.append(f"{o.get('what')}: CAD unit on a USD-reporting issuer")
        if o.get("converted") or "fx" in str(o.get("source_kind", "")).lower():
            bad.append(f"{o.get('what')}: converted amount without an approved dated FX method")
    return bad
