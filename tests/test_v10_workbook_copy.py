"""R03-9: the owner's workbook-copy action — preview (writes nothing) → one explicit confirmation → a NEW copy; the original
is never written. No password. Runs on a SYNTHETIC workspace built in a temp dir (tests/ym_fx_g1.py, R03-44 ym; it replaced an
isolated copy of the real desk and ledger): ZZAE-T1 is the fictional stand-in for the AEM example (template-1 workbook made from
thesis v1 in the inbox; thesis v2 is a source correction of case v1 citing two ledger facts recorded PARSER_EXTRACTED) and
ZZRB-T1 the stand-in for CNQ-T2's re-based horizon. Every confirmation here is a test confirmation in that workspace.
Hand arithmetic: evidence_r0344…/ym/expected/G1_EXPECTED.md."""
import http.client
import io
import json
import pathlib
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import zipfile
from decimal import Decimal as D

import pytest

from v9.delta import owner_auth as OA, xlupdate as X
from v9.delta.contracts import DeltaRefusal

try:
    import ym_fx_g1 as YF
except ImportError:                                                     # imported as tests.<module> with only the repo root on sys.path
    from tests import ym_fx_g1 as YF

WB = YF.WB
# Independent expectation (hand-written, G1_EXPECTED.md): the fictional ZZAE case v2 corrects capex 200/1000/1000 -> 250/1050/1050
# and cash interest 5/10/10 -> 6/12/12; closing = previous + OC − capex − interest − principal − dist = 534 / 562 / 590 (HOLDS)
EXPECTED_NEW = {"Inputs!B11": "250", "Inputs!C11": "1050", "Inputs!D11": "1050", "Inputs!B12": "6", "Inputs!C12": "12", "Inputs!D12": "12"}


@pytest.fixture
def iso(tmp_path):
    YF.workbook_root(tmp_path)                                                       # synthetic desk + research/ledger (no real record)
    (tmp_path / "ISOLATED_FICTIONAL_TEST_COPY.txt").write_text("synthetic workspace for R03-9 tests; every confirmation here is FICTIONAL\n")
    return tmp_path


def _files(iso):
    a = iso / "desk/workbooks/approvals"; o = iso / "desk/workbooks/out"
    return sorted(p.name for p in a.glob("*.jsonl")), sorted(p.name for p in o.glob("*.xlsx")) if o.exists() else []


def _sha(p):
    return X._sha(pathlib.Path(p).read_bytes())


@pytest.fixture
def srv(iso):
    from v9.delta import web
    (iso / "srvout").mkdir(); s = web.DeltaServer(str(iso / "research/ledger"), str(iso / "srvout"), port=0, desk_dir=str(iso / "desk"))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s
    s.shutdown()


def _req(s, method, path, form=None, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=120); h = {"Host": "127.0.0.1"}
    if form is not None:
        h["Content-Type"] = "application/x-www-form-urlencoded"
    h.update(headers or {})
    c.request(method, path, body=urllib.parse.urlencode(form) if form is not None else None, headers=h); r = c.getresponse()
    return r.status, r.read(), dict(r.getheaders())


def _preview(s, lang="en", wb=WB, company="ZZAE", tid="ZZAE-T1"):
    st, b, hd = _req(s, "POST", f"/workbook/preview?lang={lang}", {"csrf": s.csrf, "company": company, "tid": tid, "wb": wb})
    m = re.search(rb'action="/workbook/confirm\?lang=\w+"><input type="hidden" name="csrf" value="[^"]+"><input type="hidden" name="op" value="([^"]+)"', b)
    return st, b.decode(), (m.group(1).decode() if m else None), hd


def _independent_results(copy_path):
    """Plain arithmetic over the copy's own Inputs (openpyxl values; neither the YUCLAW engine nor LibreOffice)."""
    from openpyxl import load_workbook
    ws = load_workbook(copy_path, data_only=False)["Inputs"]; cols = [c for c in "BCD" if ws[f"{c}9"].value]
    prev = D(str(ws["B7"].value)); thr = D(str(ws["B6"].value)); out = {}
    for c in cols:
        prev = prev + D(str(ws[f"{c}10"].value)) - D(str(ws[f"{c}11"].value)) - D(str(ws[f"{c}12"].value)) - D(str(ws[f"{c}13"].value)) - D(str(ws[f"{c}14"].value))
        out[f"CLOSE_{X._key(ws[f'{c}9'].value)}"] = prev; out[f"MARGIN_{X._key(ws[f'{c}9'].value)}"] = prev - thr
    out["MIN_MARGIN"] = min(v for k, v in out.items() if k.startswith("MARGIN_")); out["STATUS"] = "HOLDS" if out["MIN_MARGIN"] >= 0 else "FAILS"
    return out


def test_preview_shows_the_exact_copy_and_writes_nothing(srv, iso):
    orig = _sha(iso / "desk/workbooks/inbox" / WB); before = _files(iso); ledger_before = (iso / "research/ledger").stat().st_mtime
    for lang, words in (("en", ["Confirm exactly this workbook copy", "Nothing has been written yet", "does not accept the source facts", "Original workbook (never written)", "New copy to be written",
                                "Thesis and case version", "v1 → v2", "ZZAE · ZZAE-T1 v2", "Still unresolved — this copy does not decide these", "Technical details", "Inputs!B11", "draft — read by parser, not reviewed", "2026-10-01", "2026-12-31", "DURATION", "USD millions", "Confirm and create this copy"]),
                        ("fr", ["Confirmer exactement cette copie du classeur", "Rien n’a encore été écrit", "brouillon — lu par l’analyseur", "Confirmer et créer cette copie"])):
        st, body, op, hd = _preview(srv, lang)
        assert st == 200 and op and all(w in body for w in words), [w for w in words if w not in body]
        assert 'type="password"' not in body and "Set-Cookie" not in hd and "mot de passe" not in body.lower().replace("sans mot de passe", "")
        assert hd.get("Referrer-Policy") == "same-origin"                     # no-referrer makes real browsers send Origin: null on their own form posts
    assert _req(srv, "POST", "/workbook/preview?lang=en", {"csrf": srv.csrf, "company": "ZZAE", "tid": "ZZAE-T1", "wb": WB}, headers={"Origin": "null"})[0] == 403   # an opaque origin stays refused
    st, b, _ = _req(srv, "GET", f"/workbook?company=ZZAE&tid=ZZAE-T1&wb={WB}&lang=en"); assert b"Preview this copy" in b and b"Write the approved copy" not in b
    st, b, _ = _req(srv, "GET", f"/workbook/draft?company=ZZAE&tid=ZZAE-T1&wb={WB}&lang=en"); assert st == 200 and b"DRAFT" in zipfile.ZipFile(io.BytesIO(b)).read("README.txt")
    assert _files(iso) == before and _sha(iso / "desk/workbooks/inbox" / WB) == orig and (iso / "research/ledger").stat().st_mtime == ledger_before


def test_one_confirmation_writes_one_verified_copy_and_repeats_return_it(srv, iso, tmp_path):
    orig_p = iso / "desk/workbooks/inbox" / WB; orig = _sha(orig_p); orig_v = X.validate(orig_p.read_bytes(), *_old(iso))
    st, body, op, _ = _preview(srv)
    st, b, _ = _req(srv, "POST", "/workbook/confirm?lang=en", {"csrf": srv.csrf, "op": op}); page = b.decode()
    lo = _lo_available()                                  # R03-50 wb: decided by this run's PATH (Codex's Mac had no LibreOffice); both states are asserted, never skipped
    assert st == 200 and "Copy created" in page and "Your original is unchanged at" in page, page[-1500:]
    if lo:
        assert "matches the YUCLAW engine" in page and "Totals NOT recalculated" not in page, page[-1500:]
    else:                                                 # the honest state: the copy exists, its totals are NOT recalculated and no match is claimed
        assert "matches the YUCLAW engine" not in page and "Totals NOT recalculated" in page and "Reason: LibreOffice is not available on this machine" in page, page[-1500:]
        assert "Download the copy (totals NOT recalculated)" in page and "Retry the recalculation" in page
    href = re.search(r'href="(/workbook/copy[^"]+)"', page).group(1).replace("&amp;", "&")
    st, blob, hd = _req(srv, "GET", href); assert st == 200 and blob[:2] == b"PK"
    st_ = X.ApprovalStore(iso / "desk/workbooks/approvals"); (a,), (r,) = st_.approvals(), st_.applications()
    assert a["authentication"]["method"] == "LOCAL_CONFIRMED_WEB" and a["authentication"]["authenticated"] is False and a["fictional"] is False and a["binding"]["output"] == pathlib.Path(r["copy"]).name
    assert X._sha(blob) == r["copy_sha256"] and _sha(orig_p) == orig                              # original byte-identical
    v = X.validate(blob, *_old(iso), WB)
    assert v["formula_digest"] == orig_v["formula_digest"] and v["cells"] == orig_v["cells"]        # every formula and mapping kept
    assert {c: str(D(v["inputs"][n])) for n, c in v["cells"].items() if c in EXPECTED_NEW} == {c: str(D(x)) for c, x in EXPECTED_NEW.items()}
    assert all(D(v["inputs"][n]) == D(orig_v["inputs"][n]) for n, c in v["cells"].items() if c not in EXPECTED_NEW)
    exp = _independent_results(io.BytesIO(blob)); rc = X.recalc(blob, tmp_path / "lo")
    assert len([k for k in exp if k.startswith("CLOSE_")]) == 3 and exp["MIN_MARGIN"] != _independent_results(orig_p)["MIN_MARGIN"]
    assert [exp[f"CLOSE_{k}"] for k in ("2026Q4", "2027", "2028")] == [D("534"), D("562"), D("590")] and _independent_results(orig_p)["MIN_MARGIN"] == D("585")   # hand values (G1_EXPECTED.md)
    ev = X.ApprovalStore(iso / "desk/workbooks/approvals").recalcs()
    if lo:
        assert rc["status"] == "RECALCULATED", rc
        assert all(abs(D(str(rc["values"][k])) - exp[k]) <= D("0.0005") for k in exp if k != "STATUS") and rc["values"]["STATUS"] == exp["STATUS"] == "HOLDS"
        assert [(e["outcome"], e["values_verified"]) for e in ev] == [("VERIFIED_MATCHES_ENGINE", True)]
    else:
        assert (rc["status"], rc["recalc_state"]) == ("SKIPPED", "NOT_RECALCULATED") and exp["STATUS"] == "HOLDS"     # hand values above still hold for the copy's inputs
        assert [(e["outcome"], e["values_verified"], e["reason_code"], e["copy_sha256"], e["original_sha256"]) for e in ev] == [("NOT_RECALCULATED", False, "RECALC_UNAVAILABLE", X._sha(blob), orig)]
    _req(srv, "POST", "/workbook/confirm?lang=en", {"csrf": srv.csrf, "op": op})                  # the same confirmation again
    st, body, op2, _ = _preview(srv); assert "already created" in body
    st, b, _ = _req(srv, "POST", "/workbook/confirm?lang=fr", {"csrf": srv.csrf, "op": op2}); assert st == 200 and "Copie créée" in b.decode()
    assert ("Totaux NON recalculés" in b.decode()) is (not lo) and ("concorde avec le moteur YUCLAW" in b.decode()) is lo
    assert len(st_.approvals()) == 1 and len(st_.applications()) == 1 and len(list((iso / "desk/workbooks/out").glob("*.xlsx"))) == 1
    assert len(st_.recalcs()) == 1 and _sha(orig_p) == orig                                         # repeats add no event; the original is unchanged


def _lo_available():
    return shutil.which("soffice") is not None


def _old(iso):
    from v9.delta import desk as K, workbook_view as WV
    (so, co), _n, _c = WV.pair(K.Desk(iso / "desk"), "ZZAE", "ZZAE-T1"); return so, co


def test_concurrent_confirmations_create_one_approval_and_one_copy(srv, iso):
    st, body, op, _ = _preview(srv); out = []
    ths = [threading.Thread(target=lambda: out.append(_req(srv, "POST", "/workbook/confirm?lang=en", {"csrf": srv.csrf, "op": op})[0])) for _ in range(4)]
    [t.start() for t in ths]; [t.join() for t in ths]
    st_ = X.ApprovalStore(iso / "desk/workbooks/approvals")
    assert out == [200] * 4 and len(st_.approvals()) == 1 and len(st_.applications()) == 1


def test_expired_changed_forged_and_cross_origin_confirmations_refuse(srv, iso, monkeypatch):
    orig_p = iso / "desk/workbooks/inbox" / WB; orig = orig_p.read_bytes()
    assert _req(srv, "POST", "/workbook/preview?lang=en", {"csrf": "x", "company": "ZZAE", "tid": "ZZAE-T1", "wb": WB})[0] == 403
    st, body, op, _ = _preview(srv)
    assert _req(srv, "POST", "/workbook/confirm?lang=en", {"csrf": srv.csrf, "op": op}, headers={"Origin": "https://evil.example"})[0] == 403
    assert _req(srv, "POST", "/workbook/confirm?lang=en", {"csrf": srv.csrf, "op": "act-forged"})[0] == 403
    t = time.time(); monkeypatch.setattr(OA, "_now", lambda: t + OA.ACTION_TTL + 5)
    st, b, _ = _req(srv, "POST", "/workbook/confirm?lang=en", {"csrf": srv.csrf, "op": op}); assert st == 409 and b"OWNER_ACTION_EXPIRED" in b
    monkeypatch.undo()
    st, body, op, _ = _preview(srv)                                              # the original changes after the preview
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(orig)); wb["Inputs"]["B10"].value = D("1"); bio = io.BytesIO(); wb.save(bio); orig_p.write_bytes(bio.getvalue())
    st, b, _ = _req(srv, "POST", "/workbook/confirm?lang=en", {"csrf": srv.csrf, "op": op})
    assert st == 409 and b"OWNER_ACTION_STALE" in b and b"press Preview this copy" in b, b[-400:]   # the payload binds the workbook fingerprint; the next step is named
    orig_p.write_bytes(orig)
    pay = {"operation": "FACT_DECISION", "fact_id": YF.FACT_CAPEX}           # a fact-decision confirmation is not a workbook approval
    fp = OA.ACTIONS.preview(iso / "desk/workbooks/approvals", "FACT_DECISION", pay)
    st, b, _ = _req(srv, "POST", "/workbook/confirm?lang=en", {"csrf": srv.csrf, "op": fp["op_id"]}); assert st == 403
    assert not X.ApprovalStore(iso / "desk/workbooks/approvals").approvals() and orig_p.read_bytes() == orig


def test_cli_two_runs_and_bindings(iso):
    base = [sys.executable, "-m", "v9.delta", "xl-approve", "--desk", str(iso / "desk"), "--company", "ZZAE", "--thesis", "ZZAE-T1", "--workbook", WB]
    r = subprocess.run(base, capture_output=True, text=True); o = json.loads(r.stdout)
    assert r.returncode == 0 and o["written"] is False and o["you_are_approving"]["case_versions"] == [1, 2] and not X.ApprovalStore(iso / "desk/workbooks/approvals").approvals()
    assert any(s[2] == "PARSER_EXTRACTED" for s in o["you_are_approving"]["sources"])                  # draft facts are shown as drafts
    fact_code = OA.confirmation_code("FACT_DECISION", {"operation": "FACT_DECISION"}, iso / "desk/workbooks/approvals")
    for bad in ("0" * 12, fact_code):
        r = subprocess.run(base + ["--confirm", bad], capture_output=True, text=True); assert r.returncode == 1 and "OWNER_CONFIRMATION_REQUIRED" in r.stderr
    orig_sha = _sha(iso / "desk/workbooks/inbox" / WB)                                   # the original's bytes before the confirmation
    r = subprocess.run(base + ["--confirm", o["confirmation_code"]], capture_output=True, text=True); w = json.loads(r.stdout)
    lo = _lo_available()                                  # R03-50 wb: PATH decides; both states asserted (the Mac run had no LibreOffice)
    assert r.returncode == 0 and w["idempotent"] is False and w["original_sha256_after"] == orig_sha
    if lo:
        assert w["check"]["status"] == "PASS" and w["values_verified"] is True and w["recalc_record"]["outcome"] == "VERIFIED_MATCHES_ENGINE", w
    else:
        assert (w["check"]["status"], w["recalc_state"], w["values_verified"], w["recalc_record"]["outcome"]) == ("SKIPPED", "NOT_RECALCULATED", False, "NOT_RECALCULATED"), w
        assert "Totals NOT recalculated" in w["recalc_notice"]["en"] and "Totaux NON recalculés" in w["recalc_notice"]["fr"]
    a = X.ApprovalStore(iso / "desk/workbooks/approvals").approvals()[0]
    assert a["authentication"]["method"] == "LOCAL_CONFIRMED_TERMINAL" and a["approver_label"] == "owner (local confirmation)"
    r = subprocess.run([sys.executable, "-m", "v9.delta", "xl-apply", "--desk", str(iso / "desk"), "--company", "ZZAE", "--thesis", "ZZAE-T1", "--workbook", WB], capture_output=True, text=True)
    w2 = json.loads(r.stdout)
    assert r.returncode == 0 and w2["idempotent"] is True and w2["values_verified"] is lo and w2["original_sha256_after"] == orig_sha
    assert len(X.ApprovalStore(iso / "desk/workbooks/approvals").recalcs()) == 1 and len(X.ApprovalStore(iso / "desk/workbooks/approvals").approvals()) == 1


def _ctx(iso):
    from v9.delta import desk as K, workbook_view as WV, thesis_view as TV
    d = K.Desk(iso / "desk"); data, wbv, p, st, out_dir, old, new = WV.build(d, "ZZAE", "ZZAE-T1", WB)
    return d, WV, data, wbv, p, st, out_dir, old, TV.store_for(d).get("ZZAE-T1")["spec"]["case"]["digest"]


def _auth(st, p, wbv):
    pay = X.approval_payload(p, wbv, X.output_name(WB, p, X.approval_id_for(p)))
    return OA.terminal_authority(st.root, "WORKBOOK_APPROVAL", pay, OA.confirmation_code("WORKBOOK_APPROVAL", pay, st.root))


def test_interrupted_and_failed_writes_resolve_deterministically(iso, monkeypatch):
    d, WV, data, wbv, p, st, out_dir, old, cur = _ctx(iso); orig = bytes(data); kw = dict(spec=old[0], case=old[1], current_case_digest=cur)
    real_append = st._append
    def crash(n, rec):                                                                    # power loss after the copy reached disk, before its record
        if n == "applications.jsonl":
            raise KeyboardInterrupt("simulated interruption")
        return real_append(n, rec)
    monkeypatch.setattr(st, "_append", crash)
    with pytest.raises(KeyboardInterrupt):
        X.confirm_copy(data, WB, p, wbv, st, out_dir, authority=_auth(st, p, wbv), approver_label="owner (local confirmation)", **kw)
    monkeypatch.setattr(st, "_append", real_append)
    assert not st.applications() and [t["status"] for t in st.attempts()] == ["STARTED"] and len(st.approvals()) == 1   # no success claim
    r = X.confirm_copy(data, WB, p, wbv, st, out_dir, authority=_auth(st, p, wbv), approver_label="owner (local confirmation)", **kw)   # explicit retry
    assert r["resolved_interrupted"] is True and [t["status"] for t in st.attempts()] == ["STARTED", "RESOLVED_INTERRUPTED"] and len(st.applications()) == 1
    assert X.apply(data, WB, p, st, out_dir, **kw)["idempotent"] is True and data == orig and (iso / "desk/workbooks/inbox" / WB).read_bytes() == orig
    # a failing write (exception) is recorded as FAILED, leaves no copy and no application; the retry then succeeds once
    d2 = iso / "desk2"; shutil.copytree(iso / "desk", d2); shutil.rmtree(d2 / "workbooks/approvals"); shutil.rmtree(d2 / "workbooks/out")
    from v9.delta import desk as K
    _, wbv2, p2, st2, out2, old2, _n = WV.build(K.Desk(d2), "ZZAE", "ZZAE-T1", WB)
    monkeypatch.setattr(X, "_verify_copy", lambda *a, **k: ["simulated verification failure"])
    with pytest.raises(DeltaRefusal, match="COPY_VERIFY_FAILED"):
        X.confirm_copy(data, WB, p2, wbv2, st2, out2, authority=_auth(st2, p2, wbv2), approver_label="owner (local confirmation)", spec=old2[0], case=old2[1], current_case_digest=cur)
    monkeypatch.undo()
    assert [t["status"] for t in st2.attempts()] == ["STARTED", "FAILED"] and not st2.applications() and not list(out2.glob("*.xlsx")) and not list(out2.glob(".*.tmp"))
    r = X.confirm_copy(data, WB, p2, wbv2, st2, out2, authority=_auth(st2, p2, wbv2), approver_label="owner (local confirmation)", spec=old2[0], case=old2[1], current_case_digest=cur)
    assert r["idempotent"] is False and len(st2.applications()) == 1 and len(st2.approvals()) == 1


def test_unrelated_output_paths_and_imported_or_forged_authority_refuse(iso, srv):
    d, WV, data, wbv, p, st, out_dir, old, cur = _ctx(iso); kw = dict(spec=old[0], case=old[1], current_case_digest=cur)
    out = out_dir / X.output_name(WB, p, X.approval_id_for(p)); out_dir.mkdir(parents=True, exist_ok=True); out.write_bytes(b"someone else's file")
    with pytest.raises(DeltaRefusal, match="OUTPUT_EXISTS"):
        X.confirm_copy(data, WB, p, wbv, st, out_dir, authority=_auth(st, p, wbv), approver_label="owner (local confirmation)", **kw)
    assert out.read_bytes() == b"someone else's file" and not st.applications()
    out.unlink()
    for bad in ("../DESK.json", "x.xlsm", "ZZAE.xls"):
        st_, body, op, _ = _preview(srv, wb=bad); assert op is None and "not allowed" in body
    # an approval line imported from a package/report, or a fact decision's confirmation pasted into the store, is not authority
    fact_auth = {"method": "LOCAL_CONFIRMED_WEB", "principal": "owner", "authenticated": False, "workspace_id": OA.workspace_id(st.root), "op_id": "x", "operation": "FACT_DECISION", "payload_digest": "0" * 64}
    pay = X.approval_payload(p, wbv, out.name)
    for forged in (fact_auth, dict(fact_auth, operation="WORKBOOK_APPROVAL"), None):
        (st.root / "approvals.jsonl").write_text(X._canon({"approval_id": X.approval_id_for(p), "proposal_digest": p["proposal_digest"], "workbook_sha256": p["workbook"]["sha256"],
                                                            "inputs_digest": p["workbook"]["inputs_digest"], "cell_diff_digest": p["cell_diff_digest"], "source_versions_digest": X.digest(p["source_versions"]),
                                                            "approver_label": "imported", "fictional": False, "decision": "approve", "decided_at": "2026-11-06T00:00:00Z", "authentication": forged, "binding": pay}) + "\n")
        with pytest.raises(DeltaRefusal, match="APPROVAL_NOT_CONFIRMED|APPROVAL_MISMATCH"):
            X.apply(data, WB, p, st, out_dir, **kw)
    assert not out.exists() and not st.applications()


def test_cnq_jul_jun_workbook_offered_oct_sep_values_is_refused(srv, iso):
    """Synthetic stand-in (R03-44 ym) for CNQ-T2: ZZRB-T1 v1 has Jul–Jun years (opening 2026-06-30), v2 is re-based to Oct–Sep
    (opening 2026-09-30) and v3 corrects case v2. A template from v1 offered to the desk fails on dates, not labels."""
    from v9.delta import desk as K, workbook_view as WV
    d = K.Desk(iso / "desk"); data, _ct, _fn = WV.template_file(d, "en", "ZZRB", {"tid": ["ZZRB-T1"], "v": ["1"]})
    (iso / "desk/workbooks/inbox/ZZRB_v1_basis_FICTIONAL_copy.xlsx").write_bytes(data)
    for lang in ("en", "fr"):
        st, body, op, _ = _preview(srv, lang, wb="ZZRB_v1_basis_FICTIONAL_copy.xlsx", company="ZZRB", tid="ZZRB-T1")
        assert op is None and "PERIOD_IDENTITY_MISMATCH" in body, body[-600:]          # the desk compares v3 with v2 (Oct–Sep): the Jul–Jun file fails on dates, not labels
        assert ("What to do next" if lang == "en" else "Que faire ensuite") in body and "/workbook/template?company=ZZRB&amp;tid=ZZRB-T1" in body   # the next feasible action
    assert "Y1 start: 2026-07-01 → 2026-10-01" in body and "Y2 end: 2028-06-30 → 2028-09-30" in body
    assert not X.ApprovalStore(iso / "desk/workbooks/approvals").approvals()


def test_recalc_handles_paths_with_spaces_and_timeouts(tmp_path):
    """R03-9 rev2 defect: a raw file:// profile path containing a space hung LibreOffice (and left soffice.bin behind)."""
    import shutil as _sh
    if not _sh.which("soffice"):
        pytest.skip("LibreOffice not installed (recalculation unavailable — reported as a gap, not a pass)")
    data = (YF.workbook_root(tmp_path / "w") / "desk/workbooks/inbox" / WB).read_bytes()          # the synthetic ZZAE v1 template workbook
    r = X.recalc(data, tmp_path / "dir with spaces" / "lo", timeout=90)
    assert r["status"] == "RECALCULATED" and r["values"]["STATUS"] in ("HOLDS", "FAILS")
    r = X.recalc(data, tmp_path / "dir with spaces" / "lo2", timeout=0.01)
    assert r["status"] == "FAILED" and "did not finish" in r["reason"]
    time.sleep(0.5)
    left = subprocess.run(["pgrep", "-f", str(tmp_path / "dir with spaces")], capture_output=True, text=True).stdout.split()
    assert not left, left                                                 # no orphaned soffice.bin
