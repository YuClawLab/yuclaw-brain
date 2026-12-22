"""R03-10 T8: recalculation under a verified network-denial filter, truthful states, and failure modes that can never be
reported as success. Fake 'soffice' programs simulate a corrupt, an empty and a hung output.
R03-44 ym: the workbook and desk are SYNTHETIC (tests/ym_fx_g1.py: the ZZAE-T1 v1 template-1 workbook, stand-in for the real
AEM example; closing 585 / 665 / 745 by hand) instead of the real desk's inbox file."""
import io
import os
import pathlib
import shutil
import stat
import subprocess
import sys
import time
import zipfile
from decimal import Decimal as D

import pytest

from v9.delta import recalc_isolation as RI, xlupdate as X
from v9.delta.contracts import DeltaRefusal

try:
    import ym_fx_g1 as YF
except ImportError:                                                     # imported as tests.<module> with only the repo root on sys.path
    from tests import ym_fx_g1 as YF

needs = pytest.mark.skipif(not (shutil.which("soffice") and RI.supported()), reason="LibreOffice / supported platform absent (a gap, not a pass)")


def _wb(tmp_path) -> bytes:
    """The synthetic ZZAE v1 template-1 workbook (USD millions, 2026Q4 / 2027 / 2028) from a fresh synthetic workspace."""
    return (YF.workbook_root(tmp_path / "wbsrc") / "desk/workbooks/inbox" / YF.WB).read_bytes()


def test_t8a_probe_proves_ip_sockets_refused_inside_the_filter():
    if not RI.supported():
        pytest.skip("unsupported platform")
    r = subprocess.run([sys.executable, "-I", RI.__file__, "--probe"], capture_output=True, text=True, timeout=30)
    import json
    p = json.loads(r.stdout)
    assert p["AF_INET"].startswith("DENIED") and p["AF_INET6"].startswith("DENIED") and p["outbound_tcp"].startswith("DENIED") and p["AF_UNIX"] == "ALLOWED" and p["socketpair(AF_UNIX)"] == "ALLOWED"


@needs
def test_t8a_recalculated_under_the_tested_restriction_with_spaces_and_non_ascii(tmp_path):
    from openpyxl import load_workbook
    data = _wb(tmp_path); r = X.recalc(data, tmp_path / "répertoire é avec espaces" / "lo", timeout=120)
    assert r["status"] == "RECALCULATED" and r["recalc_state"] == "RECALCULATED_UNDER_TESTED_RESTRICTION" and r["isolation_probe"]["AF_INET"].startswith("DENIED")
    ws = load_workbook(io.BytesIO(data))["Inputs"]; prev = D(str(ws["B7"].value))                  # independent arithmetic from the inputs
    for c in "BCD":
        prev = prev + D(str(ws[f"{c}10"].value)) - sum(D(str(ws[f"{c}{k}"].value)) for k in (11, 12, 13, 14))
        assert abs(D(str(r["values"][f"CLOSE_{X._key(ws[f'{c}9'].value)}"])) - prev) <= D("0.0005")
    assert {k: D(str(r["values"][k])) for k in ("CLOSE_2026Q4", "CLOSE_2027", "CLOSE_2028")} == {"CLOSE_2026Q4": D("585"), "CLOSE_2027": D("665"), "CLOSE_2028": D("745")}   # hand values (G1_EXPECTED.md)
    o = X.recalc(data, tmp_path / "plain", isolation="NONE"); assert o["recalc_state"] == "RECALCULATED_OUTSIDE_NETWORK_DENIAL"   # the state says which happened


def _fake(tmp_path, body):
    b = tmp_path / "fakebin"; b.mkdir(exist_ok=True); f = b / "soffice"; f.write_text("#!/bin/sh\n" + body + "\n"); f.chmod(f.stat().st_mode | stat.S_IEXEC)
    return str(b)


@needs
def test_t8b_corrupt_empty_and_hung_outputs_are_failures_and_external_links_refused(tmp_path, monkeypatch):
    data = _wb(tmp_path)
    # corrupt: writes a non-xlsx file where the output belongs
    monkeypatch.setenv("PATH", _fake(tmp_path, 'for a; do last="$a"; done; out=""; prev=""; for a; do [ "$prev" = "--outdir" ] && out="$a"; prev="$a"; done; mkdir -p "$out"; echo garbage > "$out/book.xlsx"') + os.pathsep + os.environ["PATH"])
    r = X.recalc(data, tmp_path / "c1", isolation="NONE"); assert r["status"] == "FAILED" and r["recalc_state"] == "NOT_RECALCULATED" and "unreadable" in r["reason"]
    monkeypatch.setenv("PATH", _fake(tmp_path, "exit 0") + os.pathsep + os.environ["PATH"].split(os.pathsep, 1)[1])
    r = X.recalc(data, tmp_path / "c2", isolation="NONE"); assert r["status"] == "FAILED" and r["recalc_state"] == "NOT_RECALCULATED"
    monkeypatch.setenv("PATH", _fake(tmp_path, "sleep 30") + os.pathsep + os.environ["PATH"].split(os.pathsep, 1)[1])
    t0 = time.time(); r = X.recalc(data, tmp_path / "c3", timeout=1, isolation="NONE")
    assert r["status"] == "FAILED" and "did not finish" in r["reason"] and time.time() - t0 < 10
    time.sleep(0.3); assert not subprocess.run(["pgrep", "-f", str(tmp_path / "fakebin")], capture_output=True, text=True).stdout.split()
    z = zipfile.ZipFile(io.BytesIO(data)); buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as o:
        for n in z.namelist():
            o.writestr(n, z.read(n))
        o.writestr("xl/externalLinks/externalLink1.xml", "<externalLink/>")
    with pytest.raises(DeltaRefusal, match="EXTERNAL_LINKS"):
        X.inspect_package(buf.getvalue(), "book.xlsx")                                               # links are never followed or refreshed


@needs
def test_t8c_restart_never_resumes_a_write_without_a_current_confirmation(tmp_path):
    import http.client, re, threading, urllib.parse
    from v9.delta import web
    YF.workbook_root(tmp_path); (tmp_path / "o").mkdir()                                  # synthetic desk + research/ledger (no real record)
    def srv():
        s = web.DeltaServer(str(tmp_path / "research/ledger"), str(tmp_path / "o"), port=0, desk_dir=str(tmp_path / "desk")); threading.Thread(target=s.serve_forever, daemon=True).start(); return s
    def req(s, path, form):
        c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=120); c.request("POST", path, body=urllib.parse.urlencode(form), headers={"Host": "127.0.0.1", "Content-Type": "application/x-www-form-urlencoded"}); r = c.getresponse(); return r.status, r.read().decode()
    s = srv(); st, body = req(s, "/workbook/preview?lang=en", {"csrf": s.csrf, "company": YF.AE, "tid": YF.AE_TID, "wb": YF.WB}); op = re.search(r'name="op" value="([^"]+)"', body).group(1); s.shutdown()
    s2 = srv(); st, body = req(s2, "/workbook/confirm?lang=en", {"csrf": s2.csrf, "op": op}); s2.shutdown()
    assert st == 403 and not (tmp_path / "desk/workbooks/approvals/approvals.jsonl").exists() and not (tmp_path / "desk/workbooks/out").exists()
