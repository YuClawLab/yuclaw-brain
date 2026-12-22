"""R03-52 xp (XP-NS-DETECT-01; LINUX_CONTROL NAMESPACES, MASTER §8 Linux item 2): separate namespaces are DETECTED at runtime and the
effective fallback is labelled honestly, in EN and FR, from the observation of this computer (never hard-coded, never claimed as used).

Before (bc0b96a6): the platform text said "uses no separate namespaces on this computer" whatever the computer; the OS-isolation tool
hard-coded NAMESPACES = UNAVAILABLE. Nothing observed whether a user namespace could be created or mapped.
After: isolation.namespaces_status() observes, in a separate short-lived probe program (no document, nothing written), whether an
unprivileged user namespace can be created and whether its identity mapping is accepted; the server records it at start; AI Protection
shows the observed state, the time, that namespaces are NOT used by this build, and the fallback (Landlock + seccomp).
The expected state is computed independently here with util-linux `unshare` (a different program from the product's probe)."""
import shutil
import subprocess
import sys

import pytest

from v9.delta import isolation as ISO, protection_view as PV

linux = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux only")


def _independent() -> str | None:
    if not shutil.which("unshare"):
        return None
    if subprocess.run(["unshare", "-Ur", "true"], capture_output=True, timeout=10).returncode == 0:
        return "AVAILABLE"
    if subprocess.run(["unshare", "-U", "true"], capture_output=True, timeout=10).returncode == 0:
        return "RESTRICTED"
    return "UNAVAILABLE"


@linux
def test_runtime_detection_matches_an_independent_observation():
    assert hasattr(ISO, "namespaces_status"), "no runtime namespace detection in this build"
    ns = ISO.namespaces_status(refresh=True)
    exp = _independent()
    if exp is None:
        pytest.skip("util-linux unshare absent: no independent observation (a gap, not a pass)")
    assert ns["state"] == exp, ns
    assert ns["used_by_this_build"] is False and ns["fallback"] == "LANDLOCK_SECCOMP"
    assert ns["observed_at"] and ns["method"].startswith("probe program")
    assert set(ns["observed"]) >= {"unshare_user", "uid_map"}
    assert ISO.namespaces_last() == ns                                              # kept in memory for the page (no probe there)


def test_page_states_the_observed_namespace_state_in_en_and_fr(monkeypatch):
    assert hasattr(ISO, "namespaces_last")
    obs = {"state": "RESTRICTED", "observed_at": "2026-12-21T05:00:00Z", "used_by_this_build": False, "fallback": "LANDLOCK_SECCOMP",
           "method": "probe program (fake for this test)", "observed": {"unshare_user": "ALLOWED", "uid_map": "DENIED errno 1 EPERM"}, "sysctl": {}}
    monkeypatch.setattr(ISO, "namespaces_last", lambda: obs)
    en = PV.runtime_html("en"); fr = PV.runtime_html("fr")
    assert 'data-namespaces="RESTRICTED"' in en and 'data-namespaces-used="NO"' in en
    assert "user namespace can be created" in en and "identity mapping" in en and "Landlock and seccomp instead" in en and "2026-12-21T05:00:00Z" in en
    assert "uses no separate namespaces on this computer" not in en                 # the old fixed sentence is gone
    assert "espace de noms utilisateur" in fr and "Landlock et seccomp" in fr and " :" in fr
    monkeypatch.setattr(ISO, "namespaces_last", lambda: None)                        # not observed by this server: said so, never assumed
    en0 = PV.runtime_html("en")
    assert 'data-namespaces="NOT_CHECKED"' in en0 and "not checked by this server" in en0
    monkeypatch.setattr(ISO, "namespaces_last", lambda: obs | {"state": "AVAILABLE"})  # even where available, this build does not use them
    en1 = PV.runtime_html("en")
    assert 'data-namespaces="AVAILABLE"' in en1 and "not used by this version" in en1


@linux
def test_server_start_records_the_observation(tmp_path):
    """The real start path (practice workspace, default profile) records the observation before serving; read from the running server."""
    import json
    import os
    import re
    import signal
    import time
    import urllib.request
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    ws = tmp_path / "w"
    subprocess.run([sys.executable, "-B", "-c", "import sys;from v9.delta import practice as P;P.init(sys.argv[1])", str(ws)], check=True, timeout=120, env=env)
    p = subprocess.Popen([sys.executable, "-B", "-m", "v9.delta", "start", str(ws), "--port", "0"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env, start_new_session=True)
    try:
        url = None; t0 = time.time()
        while time.time() - t0 < 60 and url is None:
            line = p.stdout.readline()
            m = re.search(r"(http://127\.0\.0\.1:\d+/)", line or "")
            url = m.group(1) if m else None
        assert url, "server did not start"
        page = urllib.request.urlopen(url + "protection?lang=en", timeout=30).read().decode()
        exp = _independent()
        m = re.search(r'data-namespaces="([A-Z_]+)"', page); assert m, "no namespace state on the page"
        assert m.group(1) != "NOT_CHECKED" and (exp is None or m.group(1) == exp)
    finally:
        os.killpg(p.pid, signal.SIGINT)
        try:
            p.wait(timeout=20)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL); p.wait(timeout=10)
