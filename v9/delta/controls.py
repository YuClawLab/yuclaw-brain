"""Research controls (V10 R03-6 N6): what this workspace holds, which operations would need the network, whether hosted
inference is enabled, where evidence can be exported — stated from the actual configuration and from OBSERVED test
records, never as an unverified badge. Offline mode (YUCLAW_OFFLINE=1) defers a public-source fetch visibly while every
local replay keeps working. The cloud development assistant that builds this software is separate from product runtime."""
from __future__ import annotations

import json
import os

from v9.delta.store import now_ts
from v9.delta import jsonl_tail as JT

SCHEMA = "yuclaw.research-controls/1"
OPERATIONS = [
    {"operation": "open a saved thesis, stress grid, notebook, change card or review item", "network": "none", "where": "this machine"},
    {"operation": "replay / verify a case package (package-verify, thesis-verify)", "network": "none", "where": "this machine"},
    {"operation": "export workbooks, bundles and case packages", "network": "none", "where": "this machine (download to the browser on loopback)"},
    {"operation": "recalculate a workbook copy (LibreOffice, if installed)", "network": "none (local IPC only)", "where": "this machine"},
    {"operation": "fetch a new public filing or sponsor page", "network": "required", "where": "operator research tools only (not the product server): SEC EDGAR with the operator's configured identity; issuer/sponsor sites with a generic client name; one request per document per action; after a connection failure, HTTP 429 or 5xx the request is retried at most twice, with a pause; a refused address (other HTTP 4xx) is not retried; a cached copy is reused without a request"},   # R03-43 xn: states the transient retries sec.fetch makes (was 'one request, no retry of refused endpoints')
    {"operation": "hosted model inference", "network": "would be required", "where": "DISABLED — no hosted provider is configured or permitted"}]


def offline() -> bool:
    return os.environ.get("YUCLAW_OFFLINE", "") == "1"


def request_public_fetch(url: str) -> dict:
    """The product server never fetches. In offline mode the request is visibly deferred; otherwise it is handed to the
    operator research tools (separately run and recorded)."""
    if offline():
        return {"url": url, "status": "DEFERRED_OFFLINE", "note": "offline mode: no network request was made; local replay continues"}
    return {"url": url, "status": "NOT_PERFORMED_BY_RUNTIME", "note": "public-source retrieval is an operator research step, recorded with its own access log"}


def observed(root) -> dict:
    """The recorded rehearsal as this page and an exported package show it: bounded, typed, without local paths (R03-37 W05)."""
    from v9.delta import protection_view as PV
    st, d = PV._json_file(root, (PV.EVIDENCE_FILE,)); sx = PV.safe_text
    if st == "MISSING":
        return {"status": "NO_RECORDED_REHEARSAL"}
    if st != "OK" or not isinstance(d, dict) or not isinstance(d.get("checks"), list):
        return {"status": "RECORD_UNREADABLE"}
    return {"checks": [{"check": sx(c.get("check"), "en", 200), "pass": c.get("pass") is True} for c in d["checks"][:200] if isinstance(c, dict)], "limits": [sx(x, "en", 200) for x in (d.get("limits") if isinstance(d.get("limits"), list) else [])[:12]],
            **{k: sx(d[k], "en", 200) for k in ("evidence", "environment", "computed_at", "observed_at") if isinstance(d.get(k), str)}}


def status(desk) -> dict:
    r = desk.root
    from v9.delta import history_presence as HP, thesis as T
    T.ThesisStore(r / "theses").records()           # R03-40 lead (RS2-01): a lost thesis journal is not 'thesis versions 0'; R03-41 (IR41-S1-04): nor is
    #                                                 an older copy put back without the versions other records cite (the store's own history decision)

    def cnt(p):                                     # R0338-IR-02: records are "\n" lines
        HP.check(p)                                 # IR41-S1-04 / IR41-S2-01: the history decision for this journal, present or absent: a lost one is not 0,
        if not p.exists():                          # and one cut short (fewer records than other records cite) is not complete
            return 0
        return len(JT.split(p.read_text()))
    return {"schema": SCHEMA, "generated_at": now_ts(), "mode": "OFFLINE" if offline() else "LOCAL (loopback server; no outbound requests from the runtime)",
            "saved": {"thesis_versions": cnt(r / "theses/theses.jsonl"), "stress_requests": cnt(r / "theses/stress/requests.jsonl"), "notebook_versions": cnt(r / "notebooks/notebooks.jsonl"),
                      "change_cards": cnt(r / "changes/cards.jsonl"), "review_drafts": cnt(r / "review/drafts.jsonl"), "workbook_approvals": cnt(r / "workbooks/approvals/approvals.jsonl")},
            "operations": OPERATIONS, "hosted_inference": {"enabled": False, "providers_permitted": [], "note": "routing and extraction are deterministic; a local fixture adapter exists for tests only"},
            "egress": {"product_runtime_destinations": [], "content_classes_sent": [], "operator_research": ["public filings and sponsor pages (download only)"]},
            "exports": {"desk": "this workspace folder", "case_package": "/thesis/export?kind=package", "workbooks": "workbooks/", "notebooks": "notebooks/"},      # names inside the workspace: a package never carries a local path
            "observed": observed(r),
            "not_claimed": ["Canadian data residency or hosting", "government endorsement or certification", "all-offline development (the development assistant is a cloud service)", "a public open-source release"]}
