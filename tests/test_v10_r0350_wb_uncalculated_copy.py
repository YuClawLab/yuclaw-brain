"""R03-50 wb (NEXT.md step 3, first half): uncalculated workbook copies. Worker check (Claude), developer evidence, not independent.

Codex's Mac run (input/m2_archive/broad.xml) had no LibreOffice: the confirmed copy was written, the recalculation returned SKIPPED /
NOT_RECALCULATED, and the page still said "Copy created" with nothing about its totals on the workbook page, the operations page or a later
visit; the CLI returned 0 with no statement either. Here "no LibreOffice" is simulated deterministically on Linux by a PATH with no
soffice (shutil.which, the module's own discovery), and "LibreOffice becomes available" by a FAKE recalculation (monkeypatched
xlupdate.recalc, labelled FAKE below) whose values are computed in this file with Decimal from the copy's own inputs, and by the real
/usr/bin/soffice where installed.

Hand values (G1_EXPECTED.md, synthetic ZZAE-T1): the approved copy's closing cash is 534 / 562 / 590 (USD millions); every margin is
closing - threshold read from the copy's own Inputs!B6. Everything is FICTIONAL and written in pytest's temporary folder."""
import http.client
import io
import json
import pathlib
import re
import subprocess
import sys
import threading
import urllib.parse
from decimal import Decimal as D

import pytest

from v9.delta import xlupdate as X

try:
    import ym_fx_g1 as YF
except ImportError:                                                     # imported as tests.<module> with only the repo root on sys.path
    from tests import ym_fx_g1 as YF

WB = YF.WB
EN_WARN, FR_WARN = "Totals NOT recalculated", "Totaux NON recalculés"


@pytest.fixture
def iso(tmp_path):
    YF.workbook_root(tmp_path / "w")
    return tmp_path / "w"


@pytest.fixture
def no_lo(tmp_path, monkeypatch):
    """No LibreOffice: a PATH holding one empty folder (sys.executable is absolute; nothing else here needs PATH)."""
    empty = tmp_path / "empty_path"; empty.mkdir(); monkeypatch.setenv("PATH", str(empty))
    assert X.shutil.which("soffice") is None
    return str(empty)


@pytest.fixture
def srv(iso):
    from v9.delta import web
    (iso / "srvout").mkdir(); s = web.DeltaServer(str(iso / "research/ledger"), str(iso / "srvout"), port=0, desk_dir=str(iso / "desk"))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s
    s.shutdown()


def _req(s, method, path, form=None):
    c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=120); h = {"Host": "127.0.0.1"}
    if form is not None:
        h["Content-Type"] = "application/x-www-form-urlencoded"
    c.request(method, path, body=urllib.parse.urlencode(form) if form is not None else None, headers=h); r = c.getresponse()
    return r.status, r.read().decode()


def _confirm(s, lang="en"):
    _st, b = _req(s, "POST", f"/workbook/preview?lang={lang}", {"csrf": s.csrf, "company": "ZZAE", "tid": "ZZAE-T1", "wb": WB})
    op = re.search(r'name="op" value="([^"]+)"', b).group(1)
    return _req(s, "POST", f"/workbook/confirm?lang={lang}", {"csrf": s.csrf, "op": op})


def _retry(s, lang="en"):
    return _req(s, "POST", f"/workbook/apply?lang={lang}", {"csrf": s.csrf, "company": "ZZAE", "tid": "ZZAE-T1", "wb": WB})


def _store(iso):
    return X.ApprovalStore(iso / "desk/workbooks/approvals")


def _sha(p):
    return X._sha(pathlib.Path(p).read_bytes())


def _counts(iso):
    st = _store(iso)
    return len(st.approvals()), len(st.applications()), len(list((iso / "desk/workbooks/out").glob("*.xlsx")))


def _independent_values(blob: bytes) -> dict:
    """Decimal arithmetic over the copy's own Inputs (openpyxl values): what a correct recalculation must produce."""
    from openpyxl import load_workbook
    ws = load_workbook(io.BytesIO(blob), data_only=False)["Inputs"]; cols = [c for c in "BCD" if ws[f"{c}9"].value]
    prev = D(str(ws["B7"].value)); thr = D(str(ws["B6"].value)); out = {}
    for c in cols:
        prev = prev + D(str(ws[f"{c}10"].value)) - sum(D(str(ws[f"{c}{r}"].value)) for r in (11, 12, 13, 14))
        k = X._key(ws[f"{c}9"].value); out[f"CLOSE_{k}"] = prev; out[f"MARGIN_{k}"] = prev - thr
    out["MIN_MARGIN"] = min(v for k, v in out.items() if k.startswith("MARGIN_")); out["STATUS"] = "HOLDS" if out["MIN_MARGIN"] >= 0 else "FAILS"
    return out


def _fake_recalc(shift=D(0)):
    """FAKE LibreOffice (labelled): returns the independent values of the copy (shift != 0 makes them wrong)."""
    def fake(data, workdir, **k):
        v = _independent_values(data); v["CLOSE_2027"] = v["CLOSE_2027"] + shift
        return {"status": "RECALCULATED", "values": {k_: (str(x) if not isinstance(x, str) else x) for k_, x in v.items()}, "isolation": None, "recalc_state": "RECALCULATED_OUTSIDE_NETWORK_DENIAL", "fake": True}
    return fake


def test_hand_values_of_the_copy():
    """The independent arithmetic used by the FAKE agrees with the hand values before it is trusted as a stand-in."""
    import tempfile
    from v9.delta import desk as K, isolation as ISO, workbook_view as WV
    with tempfile.TemporaryDirectory() as t:
        root = YF.workbook_root(pathlib.Path(t) / "w"); d = K.Desk(root / "desk")
        data, _wbv, p, *_ = WV.build(d, "ZZAE", "ZZAE-T1", WB)
        v = _independent_values(ISO.xlsx_write(data, [(*c["cell"].split("!"), D(c["new"])) for c in p["changes"]]))
    assert [v[f"CLOSE_{k}"] for k in ("2026Q4", "2027", "2028")] == [D("534"), D("562"), D("590")] and v["STATUS"] == "HOLDS"


def test_outcome_rules_written_by_hand():
    """Only a recalculation whose compared values PASS verifies a copy; skipped, locked, failed and differing runs never do."""
    cases = [({"status": "RECALCULATED"}, {"status": "PASS"}, ("VERIFIED_MATCHES_ENGINE", True, None)),
             ({"status": "RECALCULATED"}, {"status": "FAIL", "mismatches": [{}]}, ("RECALCULATED_DIFFERS", False, "VALUES_DIFFER")),
             ({"status": "SKIPPED", "recalc_state": "NOT_RECALCULATED"}, {"status": "SKIPPED"}, ("NOT_RECALCULATED", False, "RECALC_UNAVAILABLE")),
             ({"status": "SKIPPED", "recalc_state": "NOT_RECALCULATED_LOCKED", "code": "RECALC_LOCKED"}, {"status": "SKIPPED"}, ("NOT_RECALCULATED", False, "RECALC_LOCKED")),
             ({"status": "FAILED", "reason": "LibreOffice did not finish within 1 s"}, {"status": "FAILED"}, ("NOT_RECALCULATED", False, "RECALC_FAILED")),
             ({"status": "SKIPPED"}, {"status": "PASS"}, ("NOT_RECALCULATED", False, "RECALC_UNAVAILABLE")),        # a PASS without a recalculation is not a result
             ({}, {}, ("NOT_RECALCULATED", False, "RECALC_FAILED"))]
    for rc, chk, want in cases:
        o = X.recalc_outcome(rc, chk); assert (o["outcome"], o["values_verified"], o["reason_code"]) == want, (rc, chk, o)


def test_every_surface_states_the_uncalculated_copy_en_fr(srv, iso, no_lo):
    orig_p = iso / "desk/workbooks/inbox" / WB; orig = _sha(orig_p)
    st, page = _confirm(srv)
    assert st == 200 and "Copy created" in page and EN_WARN in page and "matches the YUCLAW engine" not in page and "Reason: LibreOffice is not available on this machine" in page
    assert "Download the copy (totals NOT recalculated)" in page and "Retry the recalculation" in page
    for lang, warn, no in (("en", EN_WARN, "matches the YUCLAW engine"), ("fr", FR_WARN, "concordent avec le moteur")):
        st, b = _req(srv, "GET", f"/workbook?company=ZZAE&tid=ZZAE-T1&wb={WB}&lang={lang}")      # a later visit: the state is recorded, not recomputed
        assert st == 200 and warn in b and no not in b and 'action="/workbook/apply' in b, b[-1200:]
        st, b = _req(srv, "POST", f"/workbook/preview?lang={lang}", {"csrf": srv.csrf, "company": "ZZAE", "tid": "ZZAE-T1", "wb": WB})
        assert st == 200 and warn in b                                                      # the preview of an existing copy says it too
        st, b = _req(srv, "GET", f"/operations?lang={lang}")
        assert st == 200 and ("copy exists — totals NOT recalculated" if lang == "en" else "copie présente — totaux NON recalculés") in b and warn in b, b[-1500:]
        assert ("verified output exists" if lang == "en" else "sortie vérifiée présente") not in b
    assert " :" in _req(srv, "GET", f"/workbook?company=ZZAE&tid=ZZAE-T1&wb={WB}&lang=fr")[1].split(FR_WARN, 1)[1][:3]   # French typography
    (ev,) = _store(iso).recalcs()
    assert (ev["schema"], ev["outcome"], ev["values_verified"], ev["reason_code"], ev["original_sha256"]) == ("yuclaw.workbook-copy-recalc/1", "NOT_RECALCULATED", False, "RECALC_UNAVAILABLE", orig)
    assert _sha(orig_p) == orig and _counts(iso) == (1, 1, 1)
    (op,) = [json.loads(x) for x in (iso / "desk/review/ops/operations.jsonl").read_text().splitlines() if '"FINISHED"' in x]
    assert set(op["output"]) == {"path", "sha256"}                                                   # the operation record keeps its format


def test_cli_json_states_it_and_a_retry_without_libreoffice_adds_nothing(iso, no_lo):
    base = [sys.executable, "-m", "v9.delta", "xl-approve", "--desk", str(iso / "desk"), "--company", "ZZAE", "--thesis", "ZZAE-T1", "--workbook", WB]
    orig = _sha(iso / "desk/workbooks/inbox" / WB)
    code = json.loads(subprocess.run(base, capture_output=True, text=True).stdout)["confirmation_code"]
    w = json.loads(subprocess.run(base + ["--confirm", code], capture_output=True, text=True).stdout)
    assert (w["values_verified"], w["recalc_record"]["outcome"], w["check"]["status"], w["original_sha256_after"]) == (False, "NOT_RECALCULATED", "SKIPPED", orig)
    assert EN_WARN in w["recalc_notice"]["en"] and FR_WARN in w["recalc_notice"]["fr"] and "match" not in w["recalc_notice"]["en"]
    pv = json.loads(subprocess.run(base, capture_output=True, text=True).stdout)                      # the preview of the existing copy
    assert pv["already_created"] and pv["already_created_values_verified"] is False and EN_WARN in pv["already_created_recalc_notice"]["en"]
    for _ in range(2):                                                                                  # retries while LibreOffice is still unavailable
        r = subprocess.run([sys.executable, "-m", "v9.delta", "xl-apply", "--desk", str(iso / "desk"), "--company", "ZZAE", "--thesis", "ZZAE-T1", "--workbook", WB], capture_output=True, text=True)
        a = json.loads(r.stdout); assert r.returncode == 0 and a["idempotent"] is True and a["values_verified"] is False and a["original_sha256_after"] == orig
    assert len(_store(iso).recalcs()) == 1 and _counts(iso) == (1, 1, 1)                               # same state: no new event, approval or copy


def test_retry_upgrades_only_after_a_successful_recalculation_new_event_old_kept(srv, iso, no_lo, monkeypatch):
    orig_p = iso / "desk/workbooks/inbox" / WB; orig = _sha(orig_p)
    _confirm(srv); recf = iso / "desk/workbooks/approvals/recalculations.jsonl"; first = recf.read_bytes()
    (app,) = _store(iso).applications(); copy_sha = app["copy_sha256"]
    monkeypatch.setattr(X, "recalc", _fake_recalc())                                                   # FAKE LibreOffice now "available"
    st, b = _retry(srv)
    assert st == 200 and "Same delivery as before" in b and "they match the YUCLAW engine" in b and EN_WARN not in b, b[-1500:]
    evs = _store(iso).recalcs()
    assert recf.read_bytes().startswith(first) and [e["outcome"] for e in evs] == ["NOT_RECALCULATED", "VERIFIED_MATCHES_ENGINE"]   # appended; the old line kept byte for byte
    assert evs[1]["supersedes"] == {"outcome": "NOT_RECALCULATED", "at": evs[0]["at"]} and evs[1]["copy_sha256"] == copy_sha == evs[0]["copy_sha256"]
    assert _counts(iso) == (1, 1, 1) and _store(iso).applications()[0] == app and _sha(orig_p) == orig       # no new approval, no new copy, original unchanged
    st, b = _req(srv, "GET", f"/workbook?company=ZZAE&tid=ZZAE-T1&wb={WB}&lang=fr")
    assert "concordent avec le moteur YUCLAW" in b and FR_WARN not in b and "Télécharger la copie (totaux NON recalculés)" not in b
    monkeypatch.undo(); monkeypatch.setenv("PATH", no_lo)                                              # LibreOffice gone again: a verified copy stays verified
    st, b = _retry(srv); assert "they match the YUCLAW engine" in b
    assert len(_store(iso).recalcs()) == 2 and _counts(iso) == (1, 1, 1)


def test_a_differing_recalculation_never_claims_a_match(srv, iso, no_lo, monkeypatch):
    _confirm(srv)
    monkeypatch.setattr(X, "recalc", _fake_recalc(D("1")))                                             # FAKE, wrong by 1 at CLOSE_2027
    st, b = _retry(srv)
    assert "DIFFER from the YUCLAW engine" in b and "they match the YUCLAW engine" not in b and "Download the copy (totals DIFFER from the engine)" in b
    assert [(e["outcome"], e["values_verified"], e["mismatches"]) for e in _store(iso).recalcs()] == [("NOT_RECALCULATED", False, 0), ("RECALCULATED_DIFFERS", False, 1)]


def test_store_written_before_r0350_reads_as_before_and_is_not_verified(srv, iso, no_lo):
    _confirm(srv); a = iso / "desk/workbooks/approvals"
    before = {n: (a / n).read_bytes() for n in ("approvals.jsonl", "applications.jsonl", "attempts.jsonl")}
    (a / "recalculations.jsonl").unlink()                                                              # a store as an earlier build left it
    (app,) = _store(iso).applications()
    assert set(app) == {"approval_id", "proposal_digest", "original_sha256", "copy", "copy_sha256", "written", "fictional_approval", "applied_at"}   # format unchanged
    st, b = _req(srv, "GET", f"/workbook?company=ZZAE&tid=ZZAE-T1&wb={WB}&lang=en")
    assert EN_WARN in b and "no recalculation is recorded for this copy" in b
    assert {n: (a / n).read_bytes() for n in before} == before                                         # reading writes nothing


@pytest.mark.skipif(not X.shutil.which("soffice"), reason="real LibreOffice absent: the FAKE retry test above covers the upgrade rule; this real run is NOT_RUN here")
def test_real_libreoffice_retry_after_it_becomes_available(srv, iso, tmp_path, monkeypatch):
    real_path = __import__("os").environ["PATH"]
    empty = tmp_path / "e"; empty.mkdir(); monkeypatch.setenv("PATH", str(empty))
    orig = _sha(iso / "desk/workbooks/inbox" / WB)
    _confirm(srv); assert [e["outcome"] for e in _store(iso).recalcs()] == ["NOT_RECALCULATED"]
    monkeypatch.setenv("PATH", real_path)                                                              # LibreOffice installed now
    st, b = _retry(srv)
    assert "they match the YUCLAW engine" in b, b[-1500:]
    assert [e["outcome"] for e in _store(iso).recalcs()] == ["NOT_RECALCULATED", "VERIFIED_MATCHES_ENGINE"] and _counts(iso) == (1, 1, 1)
    assert _sha(iso / "desk/workbooks/inbox" / WB) == orig
