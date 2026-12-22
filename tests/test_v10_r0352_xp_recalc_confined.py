"""R03-52 xp (XP-RECALC-CONFINED-01; LINUX_CONTROL RECALC-LIBREOFFICE, MASTER §8 Linux item 3): LibreOffice recalculation in the
default profile runs CONFINED, not only network-denied.

Before (bc0b96a6): recalc_isolation installed a seccomp filter that refused IP sockets only; LibreOffice could read and write every file
the user can, and connect to any pathname unix socket (for example a local relay or the session bus).
After: one temporary input copy in a dedicated short scratch folder (profile, pipe, output inside it); Landlock lets it read only the
runtime folders and write only that scratch; Landlock refuses TCP connect/bind and abstract-socket/signal scope; seccomp refuses
connect() of every family, every socket except a local stream socket (its own single-instance pipe, kept in the scratch), datagram
sockets, process creation, ptrace/bpf/mount/namespaces/keyrings/io_uring; write-access queries answer "not writable" so LibreOffice
keeps its pipe in the scratch instead of /tmp. A probe under the SAME policy must observe every refusal (against canaries this test
owns) before LibreOffice starts; the scratch is removed and no process is left afterwards. No fallback when the confinement was
requested or when its probe fails.

Expected recalculated values are hand values of the synthetic ZZAE v1 workbook (tests/ym_fx_g1.py, G1_EXPECTED.md): 585 / 665 / 745."""
import json
import os
import pathlib
import shutil
import socket
import subprocess
import sys
import tempfile
from decimal import Decimal as D

import pytest

from v9.delta import recalc_isolation as RI, xlupdate as X

try:
    import ym_fx_g1 as YF
except ImportError:                                                     # imported as tests.<module> with only the repo root on sys.path
    from tests import ym_fx_g1 as YF

HAND = {"CLOSE_2026Q4": D("585"), "CLOSE_2027": D("665"), "CLOSE_2028": D("745")}


def _supported():
    ok = getattr(RI, "confined_supported", None)
    return bool(shutil.which("soffice")) and ok is not None and ok()[0]


needs = pytest.mark.skipif(not (shutil.which("soffice") and sys.platform.startswith("linux")), reason="LibreOffice / Linux absent (a gap, not a pass)")


def _wb(tmp_path) -> bytes:
    return (YF.workbook_root(tmp_path / "wbsrc") / "desk/workbooks/inbox" / YF.WB).read_bytes()


def _osl_pipes() -> set:
    return {p.name for p in pathlib.Path("/tmp").iterdir() if p.name.startswith("OSL_PIPE_")}


class _Canaries:
    """Owned synthetic canaries: a secret file and a writable folder outside the scratch, a pathname unix listener and a loopback TCP
    listener. Positive controls first: this (unconfined) test process can read the secret and connect to both listeners."""

    def __init__(self):
        self.base = pathlib.Path(tempfile.mkdtemp(prefix="xpc", dir="/tmp"))
        self.secret = self.base / "secret.txt"; self.secret.write_text("CANARY-R0352-XP-SECRET")
        self.wdir = self.base / "w"; self.wdir.mkdir()
        self.upath = str(self.base / "u.sock")
        self.u = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); self.u.bind(self.upath); self.u.listen(4)
        self.t = socket.socket(socket.AF_INET, socket.SOCK_STREAM); self.t.bind(("127.0.0.1", 0)); self.t.listen(4)
        self.port = self.t.getsockname()[1]
        assert self.secret.read_text() == "CANARY-R0352-XP-SECRET"
        for fam, addr, srv in ((socket.AF_UNIX, self.upath, self.u), (socket.AF_INET, ("127.0.0.1", self.port), self.t)):
            c = socket.socket(fam, socket.SOCK_STREAM); c.connect(addr); c.close()
            a, _ = srv.accept(); a.close()

    def received(self) -> int:
        n = 0
        for srv in (self.u, self.t):
            srv.settimeout(0.3)
            try:
                while True:
                    a, _ = srv.accept(); a.close(); n += 1
            except OSError:
                pass
        return n

    def close(self):
        self.u.close(); self.t.close(); shutil.rmtree(self.base, ignore_errors=True)


@needs
def test_confined_probe_observes_every_refusal_with_owned_canaries(tmp_path):
    assert hasattr(RI, "confined_supported"), "no confined recalculation in this build (network-denied filter only)"
    ok, why = RI.confined_supported(); assert ok, why
    cz = _Canaries(); scratch = pathlib.Path(tempfile.mkdtemp(prefix="xps", dir="/tmp"))
    try:
        r = subprocess.run([sys.executable, "-I", RI.__file__, "--confined-probe", str(scratch), str(cz.secret), str(cz.wdir), cz.upath, str(cz.port)],
                           capture_output=True, text=True, timeout=60)
        p = json.loads(r.stdout.strip().splitlines()[-1])
        for k in ("read_outside_file", "list_home", "write_outside_dir", "unix_connect_pathname", "tcp_connect_loopback", "inet_socket", "inet6_socket",
                  "udp_socket", "unix_datagram_socket", "netlink_socket", "process_creation", "ptrace_self", "unshare_user", "io_uring_setup"):
            assert str(p[k]).startswith("DENIED"), (k, p[k])
        for k in ("write_scratch", "read_scratch", "unix_stream_socket", "unix_socketpair", "thread"):
            assert p[k] == "ALLOWED", (k, p[k])
        assert p["write_access_query_tmp"] == "NOT_WRITABLE"                          # LibreOffice keeps its pipe in the scratch
        assert cz.received() == 0                                                      # the owned listeners received nothing
        assert not any(cz.wdir.iterdir()) and cz.secret.read_text() == "CANARY-R0352-XP-SECRET"
        assert (scratch / "probe-ok").read_text() == "ok"                              # the positive control inside the scratch
    finally:
        cz.close(); shutil.rmtree(scratch, ignore_errors=True)


@needs
def test_confined_wrapper_starts_only_libreoffice(tmp_path):
    """The program to start is fixed (LibreOffice's own binary); the wrapper refuses any other program instead of running it."""
    assert hasattr(RI, "confined_supported")
    scratch = pathlib.Path(tempfile.mkdtemp(prefix="xps", dir="/tmp"))
    try:
        r = subprocess.run([sys.executable, "-I", RI.__file__, "--confined", str(scratch), "--", "/bin/sh", "-c", "echo RAN"], capture_output=True, text=True, timeout=30)
        assert r.returncode != 0 and "RAN" not in r.stdout
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


@needs
def test_auto_recalc_is_confined_hand_values_and_cleanup(tmp_path):
    data = _wb(tmp_path); before = _osl_pipes()
    r = X.recalc(data, tmp_path / "répertoire é avec espaces" / "lo", timeout=120)
    assert r["status"] == "RECALCULATED", r
    assert r["recalc_state"] == "RECALCULATED_UNDER_TESTED_RESTRICTION"              # stored vocabulary unchanged
    c = r.get("confinement") or {}
    assert c.get("level") == "CONFINED" and c.get("probe_verified") is True, c
    assert {k: D(str(r["values"][k])) for k in HAND} == HAND
    assert c["cleanup"]["scratch_removed"] is True and c["cleanup"]["processes_left"] == 0
    assert not pathlib.Path(c["scratch"]).exists()
    # nothing of THIS run left in /tmp: a confined LibreOffice cannot read the account database, so its pipe name has no user number
    # ("OSL_PIPE_SingleOfficeIPC_…"); other LibreOffice programs of this account (other test runs) may add "OSL_PIPE_<uid>_…" meanwhile
    assert not {n for n in _osl_pipes() - before if n.startswith("OSL_PIPE_SingleOfficeIPC_")}
    assert r["isolation_probe"]["AF_INET"].startswith("DENIED")                      # the earlier field keeps its meaning


@needs
def test_confined_requested_or_failed_probe_never_falls_back(tmp_path, monkeypatch):
    assert hasattr(RI, "confined_supported")
    data = _wb(tmp_path)
    monkeypatch.setattr(RI, "confined_supported", lambda: (False, "FAKE: Landlock unavailable"))
    r = X.recalc(data, tmp_path / "a", isolation="CONFINED")
    assert r["status"] == "FAILED" and r["recalc_state"] == "NOT_RECALCULATED" and "FAKE: Landlock unavailable" in r["reason"]
    a = X.recalc(data, tmp_path / "b")                                                # AUTO without confinement: the network-only filter, SAID so
    assert a["status"] == "RECALCULATED" and a["confinement"]["level"] == "NETWORK_DENIED_ONLY" and "FAKE" in a["confinement"]["reason"]
    monkeypatch.undo()
    monkeypatch.setattr(RI, "confined_verify", lambda p: (False, "FAKE: a canary was reachable"))
    f = X.recalc(data, tmp_path / "c")
    assert f["status"] == "FAILED" and f["recalc_state"] == "NOT_RECALCULATED" and "FAKE: a canary was reachable" in f["reason"]


@needs
def test_confined_timeout_kills_the_group_and_removes_the_scratch(tmp_path):
    data = _wb(tmp_path)
    r = X.recalc(data, tmp_path / "t", timeout=0.05)
    assert r["status"] == "FAILED" and r["recalc_state"] == "NOT_RECALCULATED" and "did not finish" in r["reason"]
    c = r.get("confinement") or {}
    assert c.get("level") == "CONFINED" and c["cleanup"]["scratch_removed"] is True and c["cleanup"]["processes_left"] == 0


def test_confined_recalculation_is_named_in_en_and_fr():
    from v9.delta import workbook_view as WV
    rc = {"status": "RECALCULATED", "recalc_state": "RECALCULATED_UNDER_TESTED_RESTRICTION", "confinement": {"level": "CONFINED"}}
    en = WV.recalc_text({"check": {"status": "PASS"}, "recalc": rc}, "en"); fr = WV.recalc_text({"check": {"status": "PASS"}, "recalc": rc}, "fr")
    assert "only its own temporary folder" in en and "no network" in en and "no local connection" in en
    assert "que dans son propre dossier temporaire" in fr and "sans réseau" in fr and "aucune connexion locale" in fr
    old = {"status": "RECALCULATED", "recalc_state": "RECALCULATED_UNDER_TESTED_RESTRICTION"}       # a result without the new field reads as before
    assert "every IP socket refused" in WV.recalc_text({"check": {"status": "PASS"}, "recalc": old}, "en")
