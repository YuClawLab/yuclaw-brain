"""R03-49 wp (order s4, AI Protection on Linux): the refused kernel surface is now observed, worker output is bound to the parser
version, a locked server refuses local unix sockets (SERVER-UNIX-RELAY) and does not start LibreOffice, and an explicit PRIVATE profile
starts locked (offline, loopback UI only, no silent unlocked fallback) while the customer default is unchanged (owner item W-P-01).

Harmless synthetic controls only, in throwaway directories; the only endpoints are listeners this test opens on 127.0.0.1 or a unix
socket it creates. Every denial is paired with a positive control (the same action succeeding without the confinement or before the lock).

Fails on 52b950d9: the probe has no kernel_surface entry, the worker output carries no parser version (a mismatching one is accepted),
a locked server can still connect to a pathname unix-socket relay and starts LibreOffice, and there is no --profile / private profile."""
import json
import os
import pathlib
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from unittest import mock

import v9.delta as _v9d  # noqa: E402

PKG = pathlib.Path(_v9d.__file__).resolve().parents[2]          # the folder the package was imported from (checkout or installed site)
LINUX = sys.platform == "linux"
SCRATCH = tempfile.gettempdir()

# independent expectation: the nine harmless calls and the EXACT refusal the confinement must give each (seccomp RET_ERRNO EPERM)
KERNEL_CALLS = ("ptrace_peek_self", "bpf_invalid_command", "mount_missing_target", "io_uring_setup_null", "perf_event_open_null", "setns_bad_descriptor",
                "unshare_nothing", "keyctl_invalid_command", "process_vm_readv_self_empty")


def _short_dir():
    """A private directory with a short path (a unix-socket path is limited to 107 bytes)."""
    return tempfile.mkdtemp(prefix="r49-", dir="/tmp" if len(SCRATCH) > 40 else SCRATCH)


@unittest.skipUnless(LINUX, "the confined reader is implemented for Linux")
class KernelSurfaceObserved(unittest.TestCase):
    """PTRACE-BPF-MOUNT-IOURING was ENFORCED_UNOBSERVED: in the deny table, never exercised. Now each call is made inside the worker and
    must be refused with EPERM, while the same call from an unconfined child gets the kernel's own, different answer."""

    def test_every_kernel_call_is_refused_inside_and_answered_differently_outside(self):
        from v9.delta import isolation as I
        rec = I.probe()
        self.assertTrue(rec["available"], rec.get("reason"))
        ks = rec["observed"]["kernel_surface"]
        self.assertEqual(sorted(ks), sorted(KERNEL_CALLS))
        for k in KERNEL_CALLS:
            self.assertEqual(ks[k], "DENIED errno 1 EPERM", k)
        child = ("import importlib.util,json,sys;s=importlib.util.spec_from_file_location('w',sys.argv[1]);m=importlib.util.module_from_spec(s);"
                 "s.loader.exec_module(m);print(json.dumps(m.kernel_surface()))")
        r = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", child, str(PKG / "v9" / "delta" / "iso_worker.py")], capture_output=True, text=True, timeout=30)
        free = json.loads(r.stdout)
        io_uring_off = pathlib.Path("/proc/sys/kernel/io_uring_disabled").read_text().strip() == "2" if pathlib.Path("/proc/sys/kernel/io_uring_disabled").exists() else False
        for k in KERNEL_CALLS:
            if k == "io_uring_setup_null" and io_uring_off:
                continue                                                                 # disabled by the host: no positive control possible
            self.assertNotEqual(free[k], "DENIED errno 1 EPERM", (k, free[k]))          # the kernel itself answers otherwise (EINVAL, ENOENT, ESRCH, 0...)
        self.assertEqual(free["unshare_nothing"], "ALLOWED (returned 0)")
        self.assertEqual(free["mount_missing_target"], "FAILED errno 2 ENOENT")

    def test_no_linux_syscall_number_is_issued_on_another_kernel(self):
        """An x86_64 Mac reports platform.machine() == 'x86_64'; the Linux numbers must not be sent to Darwin (they mean other calls there)."""
        import importlib.util
        from unittest import mock
        spec = importlib.util.spec_from_file_location("iso_worker_t", PKG / "v9" / "delta" / "iso_worker.py"); W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
        calls = []

        class FakeLibc:
            def syscall(self, *a):
                calls.append(a); return 0
        with mock.patch.object(W.sys, "platform", "darwin"), mock.patch.object(W.platform, "machine", return_value="x86_64"), mock.patch.object(W.ctypes, "CDLL", return_value=FakeLibc()):
            out = W.kernel_surface()
        self.assertEqual(out, {"unsupported_platform": "darwin"}); self.assertEqual(calls, [])

    def test_a_kernel_call_that_is_not_refused_makes_the_reader_unavailable(self):
        from v9.delta import isolation as I
        real = I._validate_envelope

        def weakened(r, kind):
            doc = real(r, kind)
            if kind == "probe":
                doc["result"]["kernel_surface"]["bpf_invalid_command"] = "FAILED errno 22 EINVAL"
            return doc
        with mock.patch.object(I, "_validate_envelope", weakened):
            rec = I.probe()
        self.assertFalse(rec["available"])
        self.assertIn("bpf_invalid_command", rec["failed_requirements"])


@unittest.skipUnless(LINUX, "the confined reader is implemented for Linux")
class ParserVersionBinding(unittest.TestCase):
    """Worker output is bound to the request (job id, kind), the input digest, the schema AND the parser version the broker asked for;
    the cache never reuses a result made by other parser code."""

    def setUp(self):
        from v9.delta import isolation as I
        self.I = I; I.capability(refresh=True); I._cache.clear()

    def test_output_naming_another_parser_version_is_rejected(self):
        with self.assertRaises(self.I.IsolationRefusal) as cm:
            self.I.run("control", b"x", {"control": "wrong_parser"})
        self.assertEqual(cm.exception.code, "WORKER_OUTPUT_REJECTED")
        self.assertIn("parser version", str(cm.exception))

    def test_parser_version_covers_the_parser_modules_and_the_cache_key(self):
        I = self.I
        v1 = I.parser_version("html.tables")
        self.assertRegex(v1, r"^[0-9a-f]{64}$")
        real_sha = I._file_sha
        with mock.patch.object(I, "_file_sha", lambda p: "0" * 64 if str(p).endswith("tables.py") else real_sha(p)):
            self.assertNotEqual(I.parser_version("html.tables"), v1)                     # a changed parser module is another parser version
            self.assertEqual(I.parser_version("csv.dicts"), I.parser_version("csv.dicts"))
        calls = []
        real = I._confined

        def counting(*a, **kw):
            calls.append(kw.get("parser")); return real(*a, **kw)
        with mock.patch.object(I, "_confined", counting):
            raw = b"<p>parser-binding " + os.urandom(8).hex().encode() + b"</p>"
            I.html_text(raw); I.html_text(raw)
            self.assertEqual(len(calls), 1)                                              # same parser version: cached
            with mock.patch.object(I, "parser_version", lambda kind: "f" * 64):
                I.html_text(raw)                                                         # another parser version is not served from the cache ...
            self.assertEqual(len(calls), 2)                                              # ... it ran again, asking the worker for that version
        self.assertEqual(calls[0], I.parser_version("html.text")); self.assertEqual(calls[1], "f" * 64)


LOCK_CHILD = r'''
import json, socket, sys, tempfile
sys.path.insert(0, sys.argv[1]); upath = sys.argv[2]
from v9.delta import netlock, isolation, xlupdate, workbook_view as WV
c0 = socket.socket(socket.AF_UNIX); c0.connect(upath); c0.close(); before = "CONNECTED"       # positive control before the lock
ui = socket.socket(); ui.bind(("127.0.0.1", 0)); ui.listen(4)
st = netlock.apply(ui.getsockname()[1])
def unix():
    try:
        s = socket.socket(socket.AF_UNIX); s.settimeout(1); s.connect(upath); s.close(); return "CONNECTED"
    except OSError as e:
        return "DENIED errno %d" % e.errno
def pair():
    try:
        a, b = socket.socketpair(); a.close(); b.close(); return "ALLOWED"
    except OSError as e:
        return "DENIED errno %d" % e.errno
import threading
res = {}
t = threading.Thread(target=lambda: res.update(thread=unix())); t.start(); t.join()
import subprocess
ch = subprocess.run([sys.executable, "-I", "-c", "import socket,sys;s=socket.socket(socket.AF_UNIX);s.connect(sys.argv[1])", upath], capture_output=True, text=True)
cap = isolation.capability(refresh=True)                     # a re-check under the lock: the broker itself may no longer open its canaries
from v9.delta import tables
parsed = tables.extract(b"<table><tr><th>x</th><th>2025</th></tr><tr><td>Cash</td><td>1</td></tr></table>")["status"]
rc = xlupdate.recalc(b"not-a-workbook", tempfile.mkdtemp())
r = {"check": {"status": rc["status"]}, "recalc": rc}
print(json.dumps({"before": before, "after": unix(), "thread": res["thread"], "child_rc": ch.returncode, "pair": pair(), "self_check": st["self_check"],
                  "passed": st["self_check_passed"], "state": netlock.state(), "reader": cap.get("available"), "reason": cap.get("reason"), "parsed": parsed, "recalc": rc,
                  "en": WV.recalc_text(r, "en"), "fr": WV.recalc_text(r, "fr"), "ui_port": ui.getsockname()[1]}), flush=True)
ui.settimeout(10); c, _ = ui.accept(); c.sendall(b"UI-OK"); c.close()
'''


@unittest.skipUnless(LINUX, "the outbound lock is implemented for Linux")
class LockedServerLocalSockets(unittest.TestCase):
    """SERVER-UNIX-RELAY was MISSING: AF_UNIX stayed allowed in a locked server, so a pathname unix-socket relay on this computer was
    reachable. Now socket(AF_UNIX) and socketpair() are refused in the server, its threads and children; the UI socket keeps serving; the
    confined reader still works; LibreOffice (which needs unix sockets) is not started and the customer is told why, in EN and FR."""

    def test_unix_relay_refused_ui_kept_reader_kept_recalc_not_started(self):
        d = _short_dir(); upath = os.path.join(d, "relay.sock")
        relay = socket.socket(socket.AF_UNIX); relay.bind(upath); relay.listen(8); relay.settimeout(0.3)
        try:
            p = subprocess.Popen([sys.executable, "-B", "-c", LOCK_CHILD, str(PKG), upath], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            line = p.stdout.readline()
            if not line:
                self.fail(p.stderr.read()[-2000:])
            out = json.loads(line)
            s_ = socket.create_connection(("127.0.0.1", out["ui_port"]), timeout=5); data = s_.recv(16); s_.close(); p.wait(20)
            accepted = 0
            while True:
                try:
                    c, _ = relay.accept(); c.close(); accepted += 1
                except OSError:
                    break
        finally:
            relay.close(); shutil.rmtree(d, ignore_errors=True)
        self.assertEqual(out["before"], "CONNECTED")
        self.assertEqual(accepted, 1)                                                        # only the positive control before the lock reached the relay
        self.assertEqual(out["after"], "DENIED errno 1"); self.assertEqual(out["thread"], "DENIED errno 1"); self.assertNotEqual(out["child_rc"], 0)
        self.assertEqual(out["pair"], "DENIED errno 1")
        self.assertEqual(out["self_check"]["unix_socket"], "DENIED errno 1 EPERM"); self.assertEqual(out["self_check"]["unix_socketpair"], "DENIED errno 1 EPERM")
        self.assertTrue(out["passed"]); self.assertEqual(out["state"]["unix_sockets"], "REFUSED")
        self.assertEqual(data, b"UI-OK")
        self.assertTrue(out["reader"], out["reason"]); self.assertEqual(out["parsed"], "PARSED")
        self.assertEqual(out["recalc"]["recalc_state"], "NOT_RECALCULATED_LOCKED"); self.assertEqual(out["recalc"]["status"], "SKIPPED")
        self.assertIn("outbound lock", out["en"]); self.assertIn("NOT confirmed", out["en"]); self.assertNotIn("not available on this machine", out["en"])
        self.assertIn("verrou de sortie", out["fr"]); self.assertIn("LibreOffice n’a donc pas été lancé", out["fr"])
        self.assertNotIn("RECALC_LOCKED", out["en"] + out["fr"])                            # no stored code on the customer line

    def test_default_process_still_allows_unix_sockets_and_recalc_path(self):
        from v9.delta import netlock
        self.assertFalse(netlock.locked())                                                   # the test process itself is never locked
        a, b = socket.socketpair(); a.close(); b.close()


def _wait_line(p, pat, timeout=60):
    t0 = time.monotonic(); lines = []
    while time.monotonic() - t0 < timeout:
        line = p.stdout.readline()
        if not line:
            break
        lines.append(line)
        m = re.search(pat, line)
        if m:
            return m, lines
    return None, lines


@unittest.skipUnless(LINUX, "the outbound lock is implemented for Linux")
class PrivateProfile(unittest.TestCase):
    """An explicit private profile starts locked from the first request (offline, loopback UI only, outbound lock required); the default
    profile is unchanged; an unknown profile is refused, never treated as the default."""

    def setUp(self):
        from v9.delta import practice as PR
        self.tmp = tempfile.mkdtemp(prefix="r49p-"); self.root = pathlib.Path(self.tmp) / "w"; PR.init(self.root)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _start(self, *extra, env=None):
        code = "import sys;sys.path.insert(0,sys.argv[1]);from v9.delta.cli import main;sys.exit(main(sys.argv[2:]))"
        e = {"HOME": os.environ.get("HOME", "/tmp"), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "TMPDIR": SCRATCH} | (env or {})
        return subprocess.Popen([sys.executable, "-B", "-c", code, str(PKG), "start", str(self.root), "--port", "0", *extra], stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, env=e)

    def _get(self, port, path):
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{port}{path}", timeout=30) as r:
            return r.read().decode("utf-8")

    def test_private_profile_starts_locked_offline_and_shows_it(self):
        p = self._start("--profile", "private")
        try:
            m, lines = _wait_line(p, r"http://127\.0\.0\.1:(\d+)/")
            self.assertIsNotNone(m, "".join(lines) + p.stderr.read() if p.poll() is not None else "".join(lines))
            text = "".join(lines)
            self.assertIn("egress lock applied", text); self.assertIn("private profile: offline", text); self.assertIn("protected reader available", text)
            port = int(m.group(1))
            en = self._get(port, "/protection?lang=en"); fr = self._get(port, "/protection?lang=fr")
        finally:
            p.kill(); p.wait(10)
        for h in (en, fr):
            self.assertIn('data-profile="private"', h); self.assertIn('data-egress-lock="ON"', h); self.assertIn('data-offline-setting="1"', h)
            self.assertIn('data-unix-sockets="REFUSED"', h); self.assertIn('data-recalculation="NOT_STARTED_WHILE_LOCKED"', h)
            self.assertIn('data-reader-check="AVAILABLE"', h)
        self.assertIn("This server: private profile", en); self.assertIn("Ce serveur\u00a0: profil privé", fr)

    def test_default_profile_is_unchanged_and_unknown_profile_is_refused(self):
        from v9.delta import netlock as NL
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("YUCLAW_PROFILE", None); os.environ.pop("YUCLAW_EGRESS_LOCK", None)
            self.assertEqual(NL.profile_of(None), "default"); self.assertFalse(NL.requested(None, None))
            self.assertTrue(NL.requested(None, "private"))
            with self.assertRaises(ValueError):
                NL.profile_of("privat")
            os.environ["YUCLAW_PROFILE"] = "nonsense"
            with self.assertRaises(ValueError):
                NL.profile_of(None)
        p = self._start(env={"YUCLAW_PROFILE": "nonsense"})
        out, err = p.communicate(timeout=60)
        self.assertNotEqual(p.returncode, 0); self.assertIn("PROFILE_UNKNOWN", out + err); self.assertNotIn("http://127.0.0.1", out)
        p = self._start()                                                                         # default: not locked, no private line
        try:
            m, lines = _wait_line(p, r"http://127\.0\.0\.1:(\d+)/")
            self.assertIsNotNone(m, "".join(lines))
            text = "".join(lines); self.assertNotIn("egress lock applied", text); self.assertNotIn("private profile", text)
            h = self._get(int(m.group(1)), "/protection?lang=en")
        finally:
            p.kill(); p.wait(10)
        self.assertIn('data-profile="default"', h); self.assertIn('data-egress-lock="OFF"', h)

    def test_private_profile_refuses_to_start_when_the_lock_cannot_be_applied(self):
        from v9.delta import netlock as NL, web
        with mock.patch.object(NL, "apply", side_effect=OSError("synthetic: lock not available")), mock.patch.object(web.DeltaServer, "serve_forever",
                                                                                                                 side_effect=AssertionError("served unlocked")), \
             mock.patch.dict(os.environ, {}, clear=False):
            with self.assertRaises(Exception) as cm:
                web.serve(str(self.root / "research" / "ledger"), str(self.root / "out"), 0, "127.0.0.1", desk_dir=str(self.root / "desk"), profile="private")
        self.assertEqual(getattr(cm.exception, "code", None), "EGRESS_LOCK_UNAVAILABLE")


if __name__ == "__main__":
    unittest.main()
