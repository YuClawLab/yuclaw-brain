"""Local single-user owner confirmation (V10; owner decision 2026-11-06 replaces the R03-8 passphrase). This is the ONE
enforcement point for owner decisions: fact decisions, proposal decisions and applications, real workbook approvals and
evaluation labels all call `require()`. A write without a valid, operation-specific confirmation is refused, whatever
role a form or caller declares.

No password, enrollment, verifier file or browser session exists. The owner chose this for a private single-user
workflow. What remains is explicit confirmation bound to the exact decision:
  * web: `ACTIONS.preview()` binds a short-lived (5 min) pending action to the canonical server-side payload, operation
    and workspace under a random op id that appears only on the preview page. `ACTIONS.confirm()` recomputes the payload
    from current records and refuses on any difference. A confirmation is good for one write: a repeat is the same write.
  * terminal: `terminal_authority()` mints a confirmation only when the caller passes back the confirmation code
    printed by the preview run. The code is a digest of the exact payload, so it cannot confirm a different decision.
Authorities are sealed with a per-process key; a value copied from a file, export or form is never authority.

Limits (stated, not hidden): this is NOT authentication. Anyone or any program that can use this computer account or
reach the loopback port (other local accounts and local processes included) can preview and confirm. Records say so:
method LOCAL_CONFIRMED_*, `authenticated: false`. The server stays loopback-only with Host/Origin checks and a
per-process CSRF token, so another website open in the browser cannot submit a decision. Fixture workspaces
(FIXTURE_OWNER.txt) mint FICTIONAL authorities that never count as owner labels."""
from __future__ import annotations

import hashlib
import hmac
import json
import pathlib
import secrets
import threading
import time
from dataclasses import dataclass

from v9.delta.contracts import DeltaRefusal

MODE = "LOCAL_SINGLE_USER_CONFIRMATION"
OPERATIONS = ("FACT_DECISION", "PROPOSAL_DECISION", "PROPOSAL_APPLY", "WORKBOOK_APPROVAL", "WORKBOOK_APPLY", "EVALUATION_LABEL", "CONTENT_DECISION")
OWNER_METHODS = ("LOCAL_CONFIRMED_WEB", "LOCAL_CONFIRMED_TERMINAL")
ACTION_TTL, MAX_PENDING, CODE_LEN = 300, 256, 12
_PROCESS_KEY = secrets.token_bytes(32)
_LOCK = threading.Lock()


def _now():
    return time.time()


def workspace_id(workspace) -> str:
    return hashlib.sha256(str(pathlib.Path(workspace).resolve()).encode()).hexdigest()[:32]


def canonical_digest(payload: dict) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str).encode()).hexdigest()


def confirmation_code(operation: str, payload: dict, workspace) -> str:
    """What the terminal preview prints and the owner passes back: bound to operation, payload and workspace."""
    return hashlib.sha256(f"{operation}|{canonical_digest(payload)}|{workspace_id(workspace)}".encode()).hexdigest()[:CODE_LEN]


def instance_tag(csrf: str | None) -> str:
    """A pending web confirmation is bound to the serving instance that showed its preview (its per-process form token):
    another server, or a restarted one, never honours it."""
    return hashlib.sha256(("instance|" + str(csrf or "")).encode()).hexdigest()[:16]


def is_fixture(workspace) -> bool:
    return (pathlib.Path(workspace) / "FIXTURE_OWNER.txt").exists()


def status(workspace) -> dict:
    if is_fixture(workspace):
        return {"state": "FIXTURE", "note": "fictional fixture workspace: authorities are FICTIONAL and never owner labels"}
    return {"state": MODE, "authentication": "NONE — no password or enrollment (owner decision 2026-11-06, private single-user workflow)",
            "confirmation": "every decision is previewed with its exact payload and written only by a separate confirmation", "workspace_id": workspace_id(workspace)}


@dataclass(frozen=True)
class Authority:
    operation: str
    payload_digest: str
    workspace_id: str
    op_id: str
    method: str
    seal: str


def _seal(op, dg, wid, op_id, method) -> str:
    return hmac.new(_PROCESS_KEY, f"{op}|{dg}|{wid}|{op_id}|{method}".encode(), hashlib.sha256).hexdigest()


def _mint(operation, dg, wid, op_id, method) -> Authority:
    return Authority(operation, dg, wid, op_id, method, _seal(operation, dg, wid, op_id, method))


class _Actions:
    def __init__(self):
        self._a = {}

    def preview(self, workspace, operation: str, payload: dict, request: dict | None = None) -> dict:
        if operation not in OPERATIONS:
            raise DeltaRefusal("OWNER_OPERATION", f"unknown operation {operation}")
        op_id = "act-" + secrets.token_urlsafe(16)
        with _LOCK:
            self._a = {k: v for k, v in self._a.items() if v["expires"] > _now() - ACTION_TTL}     # bounded: old previews dropped
            if len(self._a) >= MAX_PENDING:
                raise DeltaRefusal("OWNER_PENDING_LIMIT", "too many pending confirmations; wait a few minutes")
            self._a[op_id] = {"wid": workspace_id(workspace), "operation": operation, "payload": payload, "request": dict(request or {}),
                              "digest": canonical_digest(payload), "expires": _now() + ACTION_TTL, "consumed": None}
        return {"op_id": op_id, "operation": operation, "payload": payload, "expires_in_s": ACTION_TTL}

    def pending(self, workspace, op_id) -> dict | None:
        with _LOCK:
            a = self._a.get(op_id)
            return dict(operation=a["operation"], payload=dict(a["payload"]), request=dict(a["request"])) if a and a["wid"] == workspace_id(workspace) else None

    def confirm(self, workspace, op_id: str, current_payload: dict) -> Authority:
        with _LOCK:
            a = self._a.get(op_id)
            if a is None or a["wid"] != workspace_id(workspace):
                raise DeltaRefusal("OWNER_CONFIRMATION_REQUIRED", "no pending confirmation with this id for this workspace (expired, restarted or never previewed)")
            if a["expires"] < _now():
                raise DeltaRefusal("OWNER_ACTION_EXPIRED", "the confirmation window passed; preview the action again")
            if canonical_digest(current_payload) != a["digest"]:
                raise DeltaRefusal("OWNER_ACTION_STALE", "the records changed since the preview (source, value, unit, period, proposal or workbook): review again")
            if a["consumed"] is None:
                a["consumed"] = _now()
        return _mint(a["operation"], a["digest"], a["wid"], op_id, "LOCAL_CONFIRMED_WEB")      # same op id on a repeat → the write is idempotent


ACTIONS = _Actions()


def terminal_authority(workspace, operation: str, payload: dict, code: str | None) -> Authority:
    """Terminal: the owner ran the preview, read the payload and passed back its confirmation code."""
    if operation not in OPERATIONS:
        raise DeltaRefusal("OWNER_OPERATION", f"unknown operation {operation}")
    want = confirmation_code(operation, payload, workspace)
    if not code or not hmac.compare_digest(code.strip().lower(), want):
        raise DeltaRefusal("OWNER_CONFIRMATION_REQUIRED", "pass --confirm with the code printed by the preview for exactly this decision (the records may have changed)")
    dg = canonical_digest(payload)
    return _mint(operation, dg, workspace_id(workspace), f"cli-{want}-{dg[:12]}", "LOCAL_CONFIRMED_TERMINAL")   # deterministic: a re-run writes once


def fixture_authority(workspace, operation: str, payload: dict, label: str) -> Authority:
    if not is_fixture(workspace) or not label.startswith("FICTIONAL"):
        raise DeltaRefusal("OWNER_CONFIRMATION_REQUIRED", "fictional authorities exist only in fixture workspaces (FIXTURE_OWNER.txt) with a FICTIONAL label")
    dg = canonical_digest(payload); op_id = "fixture-" + secrets.token_urlsafe(8)
    return _mint(operation, dg, workspace_id(workspace), op_id, "FIXTURE_FICTIONAL")


def require(authority, operation: str, payload: dict, workspace) -> dict:
    """THE enforcement point. Returns the confirmation record to store with the write; raises otherwise."""
    if not isinstance(authority, Authority):
        raise DeltaRefusal("OWNER_CONFIRMATION_REQUIRED", f"{operation}: an explicit owner confirmation of this exact payload is required; a declared role is not authority")
    a = authority
    if a.operation != operation or a.workspace_id != workspace_id(workspace) or not hmac.compare_digest(a.seal, _seal(a.operation, a.payload_digest, a.workspace_id, a.op_id, a.method)):
        raise DeltaRefusal("OWNER_CONFIRMATION_REQUIRED", f"{operation}: the confirmation does not match this operation or workspace")
    if a.payload_digest != canonical_digest(payload):
        raise DeltaRefusal("OWNER_ACTION_STALE", f"{operation}: the confirmed payload differs from what is being written")
    if a.method == "FIXTURE_FICTIONAL" and not is_fixture(workspace):
        raise DeltaRefusal("OWNER_CONFIRMATION_REQUIRED", "fictional authority outside a fixture workspace")
    if a.method not in OWNER_METHODS + ("FIXTURE_FICTIONAL",):
        raise DeltaRefusal("OWNER_CONFIRMATION_REQUIRED", f"{operation}: unknown confirmation method")
    return {"method": a.method, "principal": "owner (single-user, not authenticated)" if a.method != "FIXTURE_FICTIONAL" else "FICTIONAL_FIXTURE",
            "authenticated": False, "workspace_id": a.workspace_id, "op_id": a.op_id, "operation": operation, "payload_digest": a.payload_digest}
