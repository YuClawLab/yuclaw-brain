"""R03-52 xp (XP-START-KIND-01 for FN-01 / A15.01 / U01; XP-PRIVATE-DEFAULT-01 for owner item G3.OUTBOUND-DEFAULT).

FN-01: AI Protection must tell apart an ordinary start, a REQUESTED private start, the protection actually IN EFFECT and a REFUSED
start, before and after a restart; a failed private start can never be shown as a successful private session.
G3: the release default stays ordinary (owner decision pending); a separately testable option makes NEW synthetic installations start
private by default (`practice-init --private-by-default`), while existing installations start exactly as before.

Before (bc0b96a6): the page showed only the running profile and lock (memory); nothing said what was requested, by which means, or that
an earlier private start had been refused; practice-init had no private-by-default option and no workspace start setting existed.
Every case here runs the real `start` command on a fresh FICTIONAL practice workspace and reads the served page (EN and FR).
YUCLAW_EGRESS_LOCK_FORCE_UNAVAILABLE=1 is a fail-closed test control (it can only make the lock fail; it never enables anything)."""
import json
import os
import pathlib
import re
import signal
import subprocess
import sys
import time
import urllib.request

import pytest

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="the outbound lock is Linux-only (macOS: separate checklist)")
ROOT = pathlib.Path(__file__).resolve().parents[1]


def _env(**kw):
    e = {k: v for k, v in os.environ.items() if k not in ("YUCLAW_PROFILE", "YUCLAW_EGRESS_LOCK", "YUCLAW_OFFLINE", "YUCLAW_EGRESS_LOCK_FORCE_UNAVAILABLE")}
    e.update({"PYTHONDONTWRITEBYTECODE": "1"}); e.update(kw)
    return e


def _init(ws, *extra):
    r = subprocess.run([sys.executable, "-B", "-m", "v9.delta", "practice-init", str(ws), *extra], capture_output=True, text=True, timeout=180, env=_env(), cwd=ROOT)
    return r


class _Server:
    def __init__(self, ws, *args, env=None):
        self.p = subprocess.Popen([sys.executable, "-B", "-m", "v9.delta", "start", str(ws), "--port", "0", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, env=env or _env(), cwd=ROOT, start_new_session=True)
        self.url = None; self.lines = []; t0 = time.time()
        while time.time() - t0 < 60:
            line = self.p.stdout.readline()
            if not line:
                break
            self.lines.append(line)
            m = re.search(r"(http://127\.0\.0\.1:\d+/)", line)
            if m:
                self.url = m.group(1); break
        if self.url is None:
            self.p.wait(timeout=30); self.err = self.p.stderr.read()

    def page(self, lang="en"):
        return urllib.request.urlopen(f"{self.url}protection?lang={lang}", timeout=30).read().decode()

    def stop(self):
        if self.p.poll() is None:
            os.killpg(self.p.pid, signal.SIGINT)
            try:
                self.p.wait(timeout=20)
            except subprocess.TimeoutExpired:
                os.killpg(self.p.pid, signal.SIGKILL); self.p.wait(timeout=10)


def _attr(page, name):
    m = re.search(rf'{name}="([^"]*)"', page)
    return m.group(1) if m else None


def _start_section(page):
    m = re.search(r'<section data-protection="start".*?</section>', page, re.S)
    assert m, "no start section on AI Protection"
    return m.group(0)


def test_fn01_ordinary_refused_private_and_restart_are_told_apart(tmp_path):
    ws = tmp_path / "ws"; assert _init(ws).returncode == 0
    s = _Server(ws)                                                                    # 1. ordinary start
    try:
        assert s.url, s.lines
        en = _start_section(s.page("en")); fr = _start_section(s.page("fr"))
        assert _attr(en, "data-start-outcome") == "ORDINARY" and _attr(en, "data-start-requested") == "default" and _attr(en, "data-start-requested-by") == "NONE"
        assert "Ordinary start" in en and "not blocked" in en and "Démarrage ordinaire" in fr
        assert _attr(en, "data-last-refused-at") in (None, "")
    finally:
        s.stop()
    bad = _Server(ws, "--profile", "private", env=_env(YUCLAW_EGRESS_LOCK_FORCE_UNAVAILABLE="1"))   # 2. requested private start, refused
    assert bad.url is None and bad.p.returncode != 0 and "EGRESS_LOCK_UNAVAILABLE" in bad.err
    s = _Server(ws)                                                                    # 3. ordinary restart after the refusal
    try:
        en = _start_section(s.page("en")); fr = _start_section(s.page("fr"))
        assert _attr(en, "data-start-outcome") == "ORDINARY"                          # never shown as private
        assert _attr(en, "data-last-refused-at") and _attr(en, "data-last-refused-requested") == "private"
        assert "was refused" in en and "this session is not private" in en.lower()
        assert "a été refusé" in fr and "n’est pas privée" in fr
        assert str(tmp_path) not in en and str(tmp_path) not in fr                     # no local path in the refusal text
    finally:
        s.stop()
    s = _Server(ws, "--profile", "private")                                            # 4. private start in effect
    try:
        full = s.page("en"); en = _start_section(full); fr = _start_section(s.page("fr"))
        assert _attr(en, "data-start-outcome") == "PRIVATE_EFFECTIVE" and _attr(en, "data-start-requested") == "private" and _attr(en, "data-start-requested-by") == "COMMAND_LINE"
        assert _attr(full, "data-egress-lock") == "ON" and _attr(en, "data-reader") in ("AVAILABLE", "UNAVAILABLE") and _attr(en, "data-provider") is not None
        assert "Private start requested" in en and "in effect" in en and "Démarrage privé demandé" in fr
        assert _attr(en, "data-last-check-at")                                         # the last observed check, with its time
    finally:
        s.stop()


def test_g3_private_by_default_for_new_installs_only(tmp_path):
    new = tmp_path / "new"; old = tmp_path / "old"
    r = _init(new, "--private-by-default"); assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["start_default"]["profile"] == "private"
    assert _init(old).returncode == 0
    d = json.loads((new / "desk" / "START_DEFAULTS.json").read_text())
    assert d["schema"] == "yuclaw.start-defaults/1" and d["default_profile"] == "private"
    assert not (old / "desk" / "START_DEFAULTS.json").exists()                          # an existing/ordinary install has no setting
    s = _Server(new)                                                                   # new install, no flag: private
    try:
        full = s.page("en"); en = _start_section(full)
        assert _attr(en, "data-start-outcome") == "PRIVATE_EFFECTIVE" and _attr(en, "data-start-requested-by") == "WORKSPACE_SETTING"
        assert _attr(full, "data-egress-lock") == "ON" and _attr(full, "data-profile") == "private"
        assert _attr(en, "data-workspace-default") == "private" and "starts private by default" in en
    finally:
        s.stop()
    s = _Server(old)                                                                   # existing install: unchanged ordinary start
    try:
        full = s.page("en"); en = _start_section(full)
        assert _attr(en, "data-start-outcome") == "ORDINARY" and _attr(full, "data-egress-lock") == "OFF" and _attr(en, "data-workspace-default") == "NONE"
    finally:
        s.stop()
    s = _Server(new, "--profile", "default")                                           # explicit ordinary start of the new install: allowed, said so
    try:
        en = _start_section(s.page("en"))
        assert _attr(en, "data-start-outcome") == "ORDINARY" and _attr(en, "data-start-requested-by") == "COMMAND_LINE" and _attr(en, "data-workspace-default") == "private"
        assert "explicit" in en
    finally:
        s.stop()


def test_g3_unreadable_start_setting_refuses_instead_of_guessing(tmp_path):
    ws = tmp_path / "ws"; assert _init(ws, "--private-by-default").returncode == 0
    (ws / "desk" / "START_DEFAULTS.json").write_text('{"schema": "yuclaw.start-defaults/1", "default_profile": "privat"}')
    s = _Server(ws)
    assert s.url is None and s.p.returncode != 0 and "START_DEFAULTS_UNREADABLE" in s.err and str(tmp_path) not in s.err
    (ws / "desk" / "START_DEFAULTS.json").write_text("not json")
    s = _Server(ws)
    assert s.url is None and "START_DEFAULTS_UNREADABLE" in s.err
