"""Owner decision 2026-11-06: no password or enrollment in the private single-user workflow; explicit confirmation of the
exact payload stays the one enforcement point. Isolated temporary workspaces only; no credential of any kind."""
import http.client
import json
import os
import pathlib
import re
import subprocess
import sys
import threading
import time
import urllib.parse

import pytest

from v9.delta import evaluation, fixtures, owner_auth as OA, proposal as prop, review as rv, xlupdate as X
from v9.delta.contracts import DeltaRefusal
from v9.delta.store import DeltaStore

FID = "fact:exp:Y3:capex"


@pytest.fixture
def ws(tmp_path):
    (tmp_path / "out").mkdir(); fixtures.run(str(tmp_path / "ws"), str(tmp_path / "out"))
    (tmp_path / "ws" / "FIXTURE_OWNER.txt").unlink()                      # a NON-fixture workspace: decisions need an owner confirmation
    return DeltaStore(tmp_path / "ws", create=False)


def test_no_password_state_and_no_credential_surface(ws, tmp_path):
    st = OA.status(ws.root)
    assert st["state"] == OA.MODE and st["authentication"].startswith("NONE")
    for gone in ("enroll", "verify", "rotate", "SESSIONS", "cli_authority", "auth_root"):
        assert not hasattr(OA, gone)
    r = subprocess.run([sys.executable, "-m", "v9.delta", "owner-enroll", "--workspace", str(ws.root)], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert r.returncode == 2 and "invalid choice" in r.stderr                 # the enrollment command no longer exists
    r = subprocess.run([sys.executable, "-m", "v9.delta", "owner-status", "--workspace", str(ws.root)], capture_output=True, text=True)
    assert r.returncode == 0 and OA.MODE in r.stdout
    assert not (pathlib.Path.home() / ".config/yuclaw").exists()


def test_every_owner_write_still_requires_an_explicit_confirmation(ws, tmp_path):
    with pytest.raises(DeltaRefusal, match="OWNER_CONFIRMATION_REQUIRED"):
        rv.record(ws, fact_id=FID, decision="CONFIRMED", reviewer_label="x", reviewer_role="OWNER", reason="r")
    with pytest.raises(DeltaRefusal, match="OWNER_CONFIRMATION_REQUIRED"):
        prop.review(ws, proposal_id="prop:dividend:rebased", decision_id="d1", reviewer_label="owner", decision="approve", reason="r", op_id="t:a1")
    f = ws.get("Fact", FID)
    with pytest.raises(DeltaRefusal, match="INVALID_RECORD"):           # a forged OWNER review written straight to the ledger
        ws.put("FactReview", {"review_id": "frv:forged", "fact_id": FID, "fact_record_id": f["record_id"], "decision": "CONFIRMED", "reviewer_label": "x", "reviewer_role": "OWNER",
                              "reason": "r", "decided_at": "2026-11-06T00:00:00Z"}, op_id="t:forged:owner-review")
    with pytest.raises(DeltaRefusal, match="INVALID_RECORD"):           # … or one claiming to be authenticated
        ws.put("FactReview", {"review_id": "frv:forged2", "fact_id": FID, "fact_record_id": f["record_id"], "decision": "CONFIRMED", "reviewer_label": "x", "reviewer_role": "OWNER",
                              "reason": "r", "decided_at": "2026-11-06T00:00:00Z", "authentication": {"method": "LOCAL_CONFIRMED_WEB", "principal": "owner", "authenticated": True,
                              "workspace_id": "w", "op_id": "o", "operation": "FACT_DECISION", "payload_digest": "p"}}, op_id="t:forged:owner-review2")
    with pytest.raises(DeltaRefusal, match="OWNER_CONFIRMATION_REQUIRED"):
        X.ApprovalStore(tmp_path / "appr").record({"proposal_digest": "a" * 64, "workbook": {"sha256": "b" * 64, "inputs_digest": "c" * 64}, "cell_diff_digest": "d" * 64, "source_versions": {}},
                                                  approval_id="A", approver_label="owner", fictional=False, workspace=ws.root)
    assert evaluation.score({"tasks": [{"labels": [{"reviewer_role": "OWNER"}] * 200}]})["status"] == "LABELS_PENDING"     # forged labels in a file are not labels
    assert not ws.records("FactReview")


def test_one_enforcement_point_cannot_be_bypassed(ws):
    pay = rv.decision_payload(ws, fact_id=FID, decision="CONFIRMED", reason="r")
    forged = OA.Authority("FACT_DECISION", OA.canonical_digest(pay), OA.workspace_id(ws.root), "op-forged", "LOCAL_CONFIRMED_WEB", "0" * 64)
    with pytest.raises(DeltaRefusal, match="OWNER_CONFIRMATION_REQUIRED"):
        rv.record(ws, fact_id=FID, decision="CONFIRMED", reviewer_label="x", reason="r", authority=forged)
    with pytest.raises(DeltaRefusal, match="OWNER_CONFIRMATION_REQUIRED"):
        OA.terminal_authority(ws.root, "FACT_DECISION", pay, "000000000000")
    good = OA.terminal_authority(ws.root, "FACT_DECISION", pay, OA.confirmation_code("FACT_DECISION", pay, ws.root))
    with pytest.raises(DeltaRefusal, match="OWNER_CONFIRMATION_REQUIRED"):     # a confirmation for one operation never covers another
        prop.review(ws, proposal_id="prop:dividend:rebased", decision_id="d", reviewer_label="o", decision="approve", reason="r", op_id="t:a3", authority=good)
    with pytest.raises(DeltaRefusal, match="STALE"):                         # nor another payload
        rv.record(ws, fact_id=FID, decision="REJECTED", error_codes=["WRONG_VALUE"], reviewer_label="x", reason="r", authority=good)
    with pytest.raises(DeltaRefusal, match="OWNER_CONFIRMATION_REQUIRED"):
        OA.fixture_authority(ws.root, "FACT_DECISION", pay, "FICTIONAL x")
    r = rv.record(ws, fact_id=FID, decision="CONFIRMED", reviewer_label="x", reason="r", authority=good)
    assert r["reviewer_role"] == "OWNER" and r["owner_confirmed"] and r["counts_as_evaluation_label"] is False
    assert r["authentication"]["method"] == "LOCAL_CONFIRMED_TERMINAL" and r["authentication"]["authenticated"] is False
    assert rv.effective(ws, ws.get("Fact", FID))["owner_label"] is True


def test_web_confirmation_expires(ws, monkeypatch):
    pay = rv.decision_payload(ws, fact_id=FID, decision="CONFIRMED", reason="r")
    pv = OA.ACTIONS.preview(ws.root, "FACT_DECISION", pay); t = time.time()
    monkeypatch.setattr(OA, "_now", lambda: t + OA.ACTION_TTL + 1)
    with pytest.raises(DeltaRefusal, match="OWNER_ACTION_EXPIRED"):
        OA.ACTIONS.confirm(ws.root, pv["op_id"], pay)
    with pytest.raises(DeltaRefusal, match="OWNER_CONFIRMATION_REQUIRED"):    # another workspace never confirms it
        OA.ACTIONS.confirm(ws.root.parent / "other", pv["op_id"], pay)


# ---------------------------------------------------------------- live loopback server
@pytest.fixture
def srv(ws, tmp_path):
    from v9.delta import web
    (tmp_path / "out2").mkdir(exist_ok=True); s = web.DeltaServer(str(ws.root), str(tmp_path / "out2"), port=0); threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s
    s.shutdown()


def _req(s, method, path, form=None, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=60); h = {"Host": "127.0.0.1"}
    if form is not None:
        h["Content-Type"] = "application/x-www-form-urlencoded"
    h.update(headers or {})
    c.request(method, path, body=urllib.parse.urlencode(form) if form is not None else None, headers=h); r = c.getresponse()
    return r.status, r.read().decode("utf-8", "replace"), dict(r.getheaders())


def test_web_mode_page_and_browser_boundaries(srv, ws):
    for lang, word in (("en", "Single-user local mode — no password"), ("fr", "sans mot de passe ni connexion")):
        st, body, hd = _req(srv, "GET", f"/owner?lang={lang}")
        assert st == 200 and word in body and 'type="password"' not in body and "Set-Cookie" not in hd and "owner-enroll" not in body
    assert "not authentication" in _req(srv, "GET", "/owner?lang=en")[1]
    for gone in ("/owner/login", "/owner/logout"):
        assert _req(srv, "POST", f"{gone}?lang=en", {"csrf": srv.csrf})[0] == 404
    form = {"csrf": srv.csrf, "fact_id": FID, "decision": "CONFIRMED", "reason": "r"}
    assert _req(srv, "POST", "/review/fact?lang=en", form, headers={"Origin": "https://evil.example"})[0] == 403    # another website
    assert _req(srv, "POST", "/review/fact?lang=en", form, headers={"Host": "evil.example"})[0] == 400              # DNS rebinding
    assert _req(srv, "POST", "/review/fact?lang=en", dict(form, csrf="x"))[0] == 403                               # no form token
    st, body, _ = _req(srv, "POST", "/owner/confirm?lang=en", {"csrf": srv.csrf, "op": "act-forged"})
    assert st == 403 and "OWNER_CONFIRMATION_REQUIRED" in body
    assert not ws.records("FactReview")


def test_preview_writes_nothing_one_confirmation_writes_exactly_one(srv, ws, tmp_path):
    before = ws.tip()
    st, body, hd = _req(srv, "POST", "/review/fact?lang=en", {"csrf": srv.csrf, "fact_id": FID, "decision": "CONFIRMED", "reason": "matches the note", "role": "DELEGATE"})
    assert st == 200 and "Confirm exactly this decision" in body and FID in body and "this fact record only" in body and ws.tip() == before and "Set-Cookie" not in hd
    op = re.search(r'name="op" value="([^"]+)"', body).group(1)
    st, body, _ = _req(srv, "POST", "/owner/confirm?lang=en", {"csrf": srv.csrf, "op": op})
    assert st == 200 and "Recorded: CONFIRMED" in body
    _req(srv, "POST", "/owner/confirm?lang=en", {"csrf": srv.csrf, "op": op})          # a repeat of the same confirmation
    recs = [v for v in ws.records("FactReview") if v["fact_id"] == FID]
    assert len(recs) == 1 and recs[0]["reviewer_role"] == "OWNER" and recs[0]["authentication"]["method"] == "LOCAL_CONFIRMED_WEB" and recs[0]["authentication"]["authenticated"] is False
    assert recs[0]["counts_as_evaluation_label"] is False and not list(tmp_path.rglob("approvals.jsonl"))
    # the fact changes between preview and confirm → refused
    st, body, _ = _req(srv, "POST", "/review/fact?lang=en", {"csrf": srv.csrf, "fact_id": "fact:exp:Y2:capex", "decision": "CONFIRMED", "reason": "r"})
    op2 = re.search(r'name="op" value="([^"]+)"', body).group(1)
    f = ws.get("Fact", "fact:exp:Y2:capex")
    ws.put("Fact", dict({k: v for k, v in f.items() if k not in ("record_id",)}, fact_id="fact:exp:Y2:capex.v2", supersedes="fact:exp:Y2:capex", supersede_reason="FICTIONAL newer source (test)"), op_id="t:b2:newer")
    st, body, _ = _req(srv, "POST", "/owner/confirm?lang=en", {"csrf": srv.csrf, "op": op2})
    assert st == 409 and "FACT_SUPERSEDED" in body and not [v for v in ws.records("FactReview") if v["fact_id"].startswith("fact:exp:Y2:capex")]


def test_proposal_decision_preview_then_confirm(srv, ws):
    pid = next(p["proposal_id"] for p in ws.records("ChangeProposal") if not prop.staleness(ws, p) and not [d for d in ws.records("ReviewDecision") if d["proposal_id"] == p["proposal_id"]])
    n0 = len(ws.records("ReviewDecision"))
    st, body, _ = _req(srv, "POST", "/review/decide?lang=fr", {"csrf": srv.csrf, "proposal_id": pid, "decision": "approve", "reason": "ok", "reviewer": "anyone", "role": "OWNER"})
    assert st == 200 and "Confirmer exactement cette décision" in body and len(ws.records("ReviewDecision")) == n0
    op = re.search(r'name="op" value="([^"]+)"', body).group(1)
    st, body, _ = _req(srv, "POST", "/owner/confirm?lang=fr", {"csrf": srv.csrf, "op": op}); assert st == 200 and "Enregistré" in body
    d = [d for d in ws.records("ReviewDecision") if d["proposal_id"] == pid]
    assert len(d) == 1 and d[0]["authentication"]["method"] == "LOCAL_CONFIRMED_WEB" and d[0]["reviewer_label"] == "owner (local confirmation)"


def test_concurrent_confirm_writes_at_most_one(srv, ws):
    st, body, _ = _req(srv, "POST", "/review/fact?lang=en", {"csrf": srv.csrf, "fact_id": "fact:exp:Y1:capex", "decision": "CONFIRMED", "reason": "r"})
    op = re.search(r'name="op" value="([^"]+)"', body).group(1); out = []
    ths = [threading.Thread(target=lambda: out.append(_req(srv, "POST", "/owner/confirm?lang=en", {"csrf": srv.csrf, "op": op})[0])) for _ in range(4)]
    [t.start() for t in ths]; [t.join() for t in ths]
    assert len([v for v in ws.records("FactReview") if v["fact_id"] == "fact:exp:Y1:capex"]) == 1


def test_cli_two_step_confirmation(ws):
    base = [sys.executable, "-m", "v9.delta", "review-fact", "--workspace", str(ws.root), "--fact", FID, "--decision", "CONFIRMED", "--reviewer", "owner", "--reason", "r"]
    r = subprocess.run(base, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    out = json.loads(r.stdout); assert r.returncode == 0 and out["written"] is False and not ws.records("FactReview")
    code = out["confirmation_code"]
    r = subprocess.run(base[:-1] + ["a different reason", "--confirm", code], capture_output=True, text=True)
    assert r.returncode == 1 and "OWNER_CONFIRMATION_REQUIRED" in r.stderr and not DeltaStore(ws.root, create=False).records("FactReview")   # the code binds the payload
    for _ in range(2):                                                        # the same confirmation twice writes once
        r = subprocess.run(base + ["--confirm", code], capture_output=True, text=True); assert r.returncode == 0 and '"LOCAL_CONFIRMED_TERMINAL"' in r.stdout
    assert [v["authentication"]["method"] for v in DeltaStore(ws.root, create=False).records("FactReview")] == ["LOCAL_CONFIRMED_TERMINAL"]
