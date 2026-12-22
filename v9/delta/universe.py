"""Versioned research-universe membership (order §3). Membership is frozen with an effective date, a selection rule, a
source and explicit exclusions; old versions are never replaced. Membership today is not a historical universe and
implies no allocation, recommendation or profit estimate."""
from __future__ import annotations

import json
import pathlib
from datetime import datetime, timezone

from v3.receipts.contracts import digest

SCHEMA = "yuclaw.delta.universe-membership/1"
POOLS = ("NEOCLOUD_ECOSYSTEM", "MAG7_PLUS_PLTR_AMD", "OIL_US_LISTED")


def succession(previous: dict, issuers: list[dict], exclusions: list[dict], previous_version_digest: str | None) -> dict:
    """R03-45 zh (order s30): a new version keeps every member of the version it follows, or names it in `exclusions` with a reason. A member
    never disappears silently (a smaller denominator must not improve coverage), and the chain names the exact earlier version."""
    if previous.get("schema") != SCHEMA:
        raise ValueError("the previous version is not a membership record")
    if previous_version_digest != previous.get("digest"):
        raise ValueError("previous_version_digest does not name the previous version")
    now = {i["ticker"] for i in issuers}; excl = {x.get("ticker"): x for x in exclusions or []}
    dropped = [i["ticker"] for i in previous.get("issuers") or [] if i["ticker"] not in now]
    silent = [t for t in dropped if t not in excl or not str(excl[t].get("reason") or "").strip()]
    if silent:
        raise ValueError(f"members of version {previous.get('version')} missing without a stated exclusion: {', '.join(sorted(silent))}")
    return {"kept": sorted(now & {i["ticker"] for i in previous.get("issuers") or []}), "excluded": sorted(dropped), "added": sorted(now - {i["ticker"] for i in previous.get("issuers") or []})}


def freeze(issuers: list[dict], *, version: int, effective_date: str, selection_rules: dict, exclusions: list[dict], sources: list[dict], previous_version_digest: str | None, notes: list[str], previous: dict | None = None) -> dict:
    if previous is not None:                                              # R03-45 zh: checked only when the caller supplies the earlier version; the record is unchanged
        succession(previous, issuers, exclusions, previous_version_digest)
    tickers = [i["ticker"] for i in issuers]
    if len(set(tickers)) != len(tickers):
        raise ValueError("duplicate ticker in membership (one issuer once)")
    ciks = [i["cik"] for i in issuers if i.get("cik")]
    if len(set(ciks)) != len(ciks):
        raise ValueError("duplicate CIK in membership (dual-class / ADR double count)")
    rec = {"schema": SCHEMA, "version": version, "effective_date": effective_date, "frozen_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "scope": "US_LISTED_COMMON_OR_US_LISTED_ADR; one issuer once; OTC-only and private companies excluded",
           "selection_rules": selection_rules, "sources": sources, "exclusions": exclusions, "issuer_count": len(issuers), "issuers": issuers,
           "previous_version_digest": previous_version_digest, "notes": notes,
           "non_claims": ["not a market-cap top-ten unless a dated common-close snapshot is attached", "not a return ranking", "not a historical universe for backtests",
                          "no portfolio allocation, trading recommendation or profit estimate follows from membership"]}
    rec["digest"] = digest({k: v for k, v in rec.items() if k != "frozen_at"})
    return rec


def write_version(dir_path, rec: dict) -> pathlib.Path:
    d = pathlib.Path(dir_path); d.mkdir(parents=True, exist_ok=True)
    p = d / f"membership_v{rec['version']}_{rec['effective_date']}.json"
    if p.exists():
        raise FileExistsError(f"{p} exists; membership versions are never overwritten")
    tmp = p.with_suffix(".tmp"); tmp.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n"); tmp.replace(p)
    return p
