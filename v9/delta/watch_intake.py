"""Read-only intake of dated industry-watch reports (order §5). The owner's Codex monitor writes JSON on the Mac; this
module only reads what has actually arrived in a local directory, validates the schema, records hashes and dates, and
marks days without a report NOT_RECEIVED. It never polls a remote host, never claims a bridge exists, and never changes
production or accepted financial assumptions. Decision states: WATCH, TEST, REJECT; ADOPT needs a recorded successful
test and an applicable change approval (recorded elsewhere, never inferred here)."""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
from datetime import date, datetime, timedelta, timezone

REPORT_SCHEMA = "yuclaw.private-watch-report/1"
INDUSTRY_SCHEMA = "yuclaw.private-industry-watch/1"           # the Mac industry-watch report (R03-8): findings with typed source lists
SCHEMAS = (REPORT_SCHEMA, INDUSTRY_SCHEMA)
DECISIONS = ("WATCH", "TEST", "REJECT")
_DATE = re.compile(r"^(\d{4}-\d{2}-\d{2})")


def _reasons_industry(rep: dict) -> list[str]:
    r = []
    if not isinstance(rep.get("observed_at"), str):
        r.append("observed_at: required")
    fs = rep.get("findings")
    if not isinstance(fs, list):
        return r + ["findings: list required"]
    for i, f in enumerate(fs):
        if not isinstance(f, dict) or not isinstance(f.get("id"), str) or not f["id"]:
            r.append(f"findings[{i}].id: required"); continue
        if f.get("recommendation") not in DECISIONS:
            r.append(f"findings[{i}].recommendation: one of {DECISIONS}")
        src = f.get("sources")
        if not isinstance(src, list) or not src:
            r.append(f"findings[{i}].sources: non-empty list required"); continue
        for j, x in enumerate(src):
            if not isinstance(x, dict) or not str(x.get("url", "")).startswith("https://"):
                r.append(f"findings[{i}].sources[{j}].url: https URL required")
            for k in ("publication_date", "event_date"):
                v = (x or {}).get(k)
                if v is not None and not re.match(r"^\d{4}(-\d{2}(-\d{2})?)?$", str(v)):
                    r.append(f"findings[{i}].sources[{j}].{k}: YYYY[-MM[-DD]] or null")
            if x.get("sha256") is not None and not re.fullmatch(r"[0-9a-f]{64}", str(x["sha256"])):
                r.append(f"findings[{i}].sources[{j}].sha256: 64 hex or null")
    return r


def _normalise(rep: dict) -> list[dict]:
    """Receipt-level finding records for either supported schema (inert fields only)."""
    if rep.get("schema") == INDUSTRY_SCHEMA:
        return [{"id": f["id"], "decision": f["recommendation"], "source": f["sources"][0]["url"], "event_date": f["sources"][0].get("event_date"),
                 "publication_date": f["sources"][0].get("publication_date"),
                 "sources": [{k: x.get(k) for k in ("url", "sha256", "publication_date", "event_date", "retrieved_at", "locator")} for x in f["sources"]]} for f in rep["findings"]]
    return [dict(f, sources=[{"url": f["source"], "publication_date": f.get("publication_date"), "event_date": f.get("event_date"), "sha256": None}]) for f in rep["findings"]]


def _reasons_for(rep: dict) -> list[str]:
    r = []
    if rep.get("schema") == INDUSTRY_SCHEMA:
        return _reasons_industry(rep)
    if rep.get("schema") != REPORT_SCHEMA:
        r.append(f"schema: one of {SCHEMAS} required")
    if not isinstance(rep.get("observed_at"), str):
        r.append("observed_at: required")
    fs = rep.get("findings")
    if not isinstance(fs, list):
        r.append("findings: list required"); return r
    for i, f in enumerate(fs):
        if not isinstance(f, dict):
            r.append(f"findings[{i}]: object"); continue
        for k in ("id", "source", "fact", "decision"):
            if not isinstance(f.get(k), str) or not f[k]:
                r.append(f"findings[{i}].{k}: required")
        if f.get("decision") not in DECISIONS:
            r.append(f"findings[{i}].decision: one of {DECISIONS} (ADOPT is never a report decision)")
        if not str(f.get("source", "")).startswith("https://"):
            r.append(f"findings[{i}].source: https URL required")
        for k in ("event_date", "publication_date"):
            v = f.get(k)
            if v is not None and not re.match(r"^\d{4}(-\d{2}(-\d{2})?)?$", str(v)):
                r.append(f"findings[{i}].{k}: YYYY, YYYY-MM or YYYY-MM-DD or null (unknown stays null)")
    return r


def intake(report_dir, *, since: str, until: str | None = None) -> dict:
    """Scan `report_dir` for YYYY-MM-DD*.json reports between `since` and `until` (inclusive, ISO dates). Returns per-day
    status RECEIVED / INVALID / NOT_RECEIVED with hashes; no network."""
    d = pathlib.Path(report_dir); until = until or datetime.now(timezone.utc).date().isoformat()
    s, u = date.fromisoformat(since), date.fromisoformat(until)
    found: dict = {}
    if d.is_dir():
        for p in sorted(d.glob("*.json")):
            m = _DATE.match(p.name)
            if not m:
                continue
            raw = p.read_bytes()
            try:
                rep = json.loads(raw); why = _reasons_for(rep)
            except ValueError as exc:
                rep, why = None, [f"unparseable JSON: {exc}"]
            found.setdefault(m.group(1), []).append({"file": p.name, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(), "retrieved_at": datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                                      "status": "RECEIVED" if not why else "INVALID", "problems": why,
                                                      "findings": [{k: f.get(k) for k in ("id", "decision", "event_date", "publication_date", "source")} for f in (rep or {}).get("findings", [])] if not why else []})
    days = []
    cur = s
    while cur <= u:
        k = cur.isoformat(); days.append({"date": k, "status": "RECEIVED" if any(x["status"] == "RECEIVED" for x in found.get(k, [])) else ("INVALID" if found.get(k) else "NOT_RECEIVED"), "reports": found.get(k, [])})
        cur += timedelta(days=1)
    return {"schema": "yuclaw.delta.watch-intake/1", "report_dir": str(d), "since": since, "until": until, "days": days,
            "received": sum(x["status"] == "RECEIVED" for x in days), "not_received": sum(x["status"] == "NOT_RECEIVED" for x in days), "invalid": sum(x["status"] == "INVALID" for x in days),
            "bridge_status": "NO_AUTOMATIC_BRIDGE; files appear here only when the owner copies them", "monitoring_claim": "none — this is intake of delivered files, not evidence that monitoring ran"}


def evaluation_record(finding: dict, *, affected: str | None, experiment: str | None, baseline: str | None, acceptance_metric: str | None, cost_licence_privacy: str | None, result: str | None, decision: str, rollback: str | None, evaluated_at: str | None = None) -> dict:
    if decision not in DECISIONS + ("ADOPT",):
        raise ValueError("decision must be WATCH, TEST, REJECT or ADOPT")
    if decision == "ADOPT" and not (result and result.upper().startswith("PASS")):
        raise ValueError("ADOPT requires a recorded successful test result (and a separate applicable change approval)")
    return {"schema": "yuclaw.private-watch-evaluation/1", "finding_id": finding["id"], "source": finding.get("source"), "evaluated_at": evaluated_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "affected_feature_or_assumption": affected, "proposed_experiment": experiment, "baseline": baseline, "acceptance_metric": acceptance_metric,
            "cost_licence_privacy": cost_licence_privacy, "result": result, "decision": decision, "rollback": rollback,
            "note": "news alone changes neither production nor accepted financial assumptions"}


# ------------------------------------------------------------------ one-way bridge: content-addressed delivered reports
_BRIDGE = re.compile(r"^report-([0-9a-f]{64})\.json$")


def intake_bridge(inbox_dir, receipts_dir, *, evaluations_dir=None, ledger=None, bridge_receipts: list | None = None) -> list[dict]:
    """Process each delivered report-<sha256>.json exactly once. States are kept apart:
    DELIVERED   — the file is present and its bytes hash to the name (and to a bridge receipt, if one is given);
    INGESTED    — the report validated against the schema and its findings were indexed (one WatchIntake ledger record);
    EVALUATED   — per finding, only when an evaluation record exists (WATCH/TEST/REJECT/ADOPT), otherwise NOT_EVALUATED.
    A rerun finds the saved receipt and returns ALREADY_PROCESSED without writing. A later outage never erases a receipt."""
    inbox, rdir = pathlib.Path(inbox_dir), pathlib.Path(receipts_dir); rdir.mkdir(parents=True, exist_ok=True)
    out = []
    for p in sorted(inbox.glob("report-*.json")) if inbox.is_dir() else []:
        r = process_one(p, rdir, evaluations_dir=evaluations_dir, ledger=ledger, bridge_receipts=bridge_receipts)
        if r is not None:
            out.append(r)
    return out


def process_one(p, receipts_dir, *, evaluations_dir=None, ledger=None, bridge_receipts: list | None = None):
    """One delivered report-<sha256>.json (the body of intake_bridge, unchanged in behaviour). None if the name is not a report."""
    p = pathlib.Path(p); rdir = pathlib.Path(receipts_dir); rdir.mkdir(parents=True, exist_ok=True)
    m = _BRIDGE.match(p.name)
    if not m:
        return None
    sha = m.group(1); rp = rdir / f"{sha}.json"
    if rp.exists():
        return dict(json.loads(rp.read_text()), this_run="ALREADY_PROCESSED")
    raw = p.read_bytes(); h = hashlib.sha256(raw).hexdigest()
    rec = {"schema": "yuclaw.delta.watch-intake-receipt/1", "intake_id": f"watch:{sha}", "file": str(p), "bytes": len(raw), "sha256": h,
           "processed_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    br = next((b for b in bridge_receipts or [] if b.get("sha256") == sha), None)
    rec["bridge_receipt"] = {"status": br.get("status"), "checked_at_utc": br.get("checked_at_utc"), "mode": br.get("mode")} if br else None
    if h != sha:
        rec.update(delivered="HASH_MISMATCH", ingested="NOT_INGESTED", findings=[])
    else:
        rec["delivered"] = "DELIVERED_HASH_VERIFIED"
        try:
            rep = json.loads(raw); why = _reasons_for(rep)
        except ValueError as exc:
            rep, why = None, [f"unparseable JSON: {exc}"]
        rec["ingested"] = "INGESTED" if not why else "INVALID"; rec["problems"] = why
        rec["report_observed_at"] = (rep or {}).get("observed_at"); rec["coverage"] = (rep or {}).get("coverage"); rec["report_schema"] = (rep or {}).get("schema")
        fs = []
        for f in (_normalise(rep) if not why else []):
            ev = None
            if evaluations_dir is not None and (pathlib.Path(evaluations_dir) / f"{f['id']}.json").exists():
                ev = json.loads((pathlib.Path(evaluations_dir) / f"{f['id']}.json").read_text())
            fs.append({"id": f["id"], "report_decision": f["decision"], "source": f["source"], "sources": f["sources"], "event_date": f.get("event_date"), "publication_date": f.get("publication_date"),
                       "evaluated": "EVALUATED" if ev and ev.get("result") else ("EVALUATION_IN_PROGRESS" if ev else "NOT_EVALUATED"),
                       "evaluation_decision": (ev or {}).get("decision"), "evaluation_result": (ev or {}).get("result")})
        rec["findings"] = fs
    rec["adoption"] = "NONE — a delivered report is evidence for a private evaluation, never a command"
    if ledger is not None and rec.get("ingested") == "INGESTED":
        ledger.put("WatchIntake", {k: v for k, v in rec.items() if k != "processed_at"}, op_id=f"watch-intake:{sha[:40]}")
    tmp = rp.with_suffix(".tmp"); tmp.write_text(json.dumps(rec, indent=2) + "\n"); tmp.replace(rp)
    return dict(rec, this_run="PROCESSED")
