"""R03-50 wa (NEXT.md step 2): the macOS private server start - an unconfined launcher, the SERVER under the macOS sandbox (server profile),
and reader jobs started by the launcher as SIBLINGS under the existing reader profile (no nested sandbox). v9/delta/macpriv.py.

READ THIS FIRST - NOTHING HERE IS A macOS RESULT. Spark is Linux; no Mac was used.
  * Protocol*, LauncherValidation*, ServerChild*: the launcher protocol, its strict request validation and the server child's
    fail-closed behaviour, with pipes in this process and FAKE runners / a real Linux launcher subprocess.
  * LaunchRefusals: launch() with FAKE platform objects (no sandbox at all, a child that dies, hangs or sends garbage): every path
    must REFUSE startup with a typed reason and leave no process.
  * LinuxStandInSession: the whole session (launcher -> server child -> reader through the launcher -> AI Protection pages) with the
    Linux outbound lock (Landlock + seccomp, netlock.apply) STANDING IN for the macOS server sandbox. It proves the wiring only.
  * ProtectionWording: EN/FR text of AI Protection with the macOS server-sandbox record (FAKE record) and on a FAKE darwin platform.
Expected texts and refusal sets are written by hand.
Fails on 26be7672: v9.delta.macpriv does not exist and on macOS `--profile private` is refused with EGRESS_LOCK_UNAVAILABLE."""
import contextlib
import copy
import errno
import json
import os
import pathlib
import re
import select
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from unittest import mock

import v9.delta as _v9d

PKG = pathlib.Path(_v9d.__file__).resolve().parents[2]
LINUX = sys.platform == "linux"
SHORT = "/tmp"


def _mp():
    from v9.delta import macpriv
    return macpriv


class _Pipes:
    """Two pipes: server->launcher and launcher->server."""

    def __init__(self):
        self.c2l_r, self.c2l_w = os.pipe(); self.l2c_r, self.l2c_w = os.pipe()

    def close(self):
        for fd in (self.c2l_r, self.c2l_w, self.l2c_r, self.l2c_w):
            with contextlib.suppress(OSError):
                os.close(fd)


# ------------------------------------------------------------------------------------------------ framing
class ProtocolFraming(unittest.TestCase):
    def test_round_trip_and_clean_end(self):
        M = _mp(); r, w = os.pipe()
        try:
            M.send(w, {"v": M.SCHEMA, "id": "ab", "op": "x"}, [b"hello", b""])
            h, blobs = M.recv(r, 100)
            self.assertEqual(h["op"], "x"); self.assertEqual(h["blobs"], [5, 0]); self.assertEqual(blobs, [b"hello", b""])
            os.close(w); w = None
            self.assertIsNone(M.recv(r, 100))
        finally:
            os.close(r)
            if w is not None:
                os.close(w)

    def test_malformed_frames_are_protocol_errors(self):
        M = _mp()
        bad = [b"\x00\x00\x00\x01{",                                   # header length below the minimum
               b"\x7f\xff\xff\xff",                                    # header length above the maximum
               b"\x00\x00\x00\x05nope!",                               # not JSON
               b"\x00\x00\x00\x0d{\"blobs\":NaN}",                     # non-finite number
               b"\x00\x00\x00\x02[]",                                  # not an object
               b"\x00\x00\x00\x0e{\"blobs\":[-1]}",                    # negative blob
               b"\x00\x00\x00\x10{\"blobs\":[1000]}",                  # blob over the cap
               b"\x00\x00\x00\x0f{\"blobs\":[1,2,3]",                  # truncated header
               b"\x00\x00\x00\x0d{\"blobs\":[5]}ab"]                   # truncated blob
        for raw in bad:
            r, w = os.pipe()
            try:
                os.write(w, raw); os.close(w); w = None
                with self.assertRaises(M.ProtocolError, msg=repr(raw)):
                    M.recv(r, 100)
            finally:
                os.close(r)
                if w is not None:
                    os.close(w)


# ------------------------------------------------------------------------------------------------ request validation
class LauncherValidation(unittest.TestCase):
    def _req(self, **over):
        M = _mp()
        h = {"v": M.SCHEMA, "id": "0123abcd", "op": "run", "kind": "csv.dicts", "params": {}, "argv_tail": None, "wall": None, "blobs": [3]}
        h.update(over); return h

    def test_accepted_requests(self):
        M = _mp()
        got = M.validate_request(self._req(), [b"a,b"])
        self.assertEqual((got["kind"], got["data"], got["params"], got["argv_tail"], got["wall"]), ("csv.dicts", b"a,b", {}, None, None))
        M.validate_request(self._req(kind="pdf.text", argv_tail=["-layout", "-enc", "UTF-8", "<input>", "-"]), [b"%PDF"])
        M.validate_request(self._req(kind="pdf.bbox", argv_tail=["-bbox-layout", "-f", "12", "-l", "12", "<input>", "-"]), [b"%PDF"])
        M.validate_request(self._req(kind="xlsx.write", params={"changes": [["Sheet1", "A1", "/text that starts with a slash"]]}, wall=30), [b"PK"])
        self.assertEqual(M.validate_request({"v": M.SCHEMA, "id": "ff", "op": "probe", "blobs": []}, [])["op"], "probe")
        self.assertEqual(M.validate_request({"v": M.SCHEMA, "id": "ff", "op": "cancel", "target": "0123abcd", "blobs": []}, [])["target"], "0123abcd")

    def test_every_other_request_is_refused_with_a_code(self):
        M = _mp()
        cases = [
            ("SCHEMA", self._req(v="other/1"), [b"x"]),
            ("ID", self._req(id="../x"), [b"x"]), ("ID", self._req(id="A" * 8), [b"x"]), ("ID", self._req(id=""), [b"x"]), ("ID", self._req(id=7), [b"x"]),
            ("OP", self._req(op="exec"), [b"x"]), ("OP", self._req(op="spawn"), [b"x"]),
            ("FIELDS", dict(self._req(), program="/bin/sh"), [b"x"]), ("FIELDS", dict(self._req(), profile="(allow default)"), [b"x"]),
            ("FIELDS", dict(self._req(), env={"PATH": "/"}), [b"x"]), ("FIELDS", dict(self._req(), scratch="/tmp/x"), [b"x"]),
            ("FIELDS", {k: v for k, v in self._req().items() if k != "wall"}, [b"x"]),
            ("KIND", self._req(kind="probe"), [b"x"]), ("KIND", self._req(kind="control"), [b"x"]), ("KIND", self._req(kind="sh"), [b"x"]), ("KIND", self._req(kind=None), [b"x"]),
            ("BLOBS", self._req(), []), ("BLOBS", self._req(), [b"x", b"y"]),
            ("PARAMS", self._req(params=[1]), [b"x"]), ("PARAMS", self._req(params={"x": float("nan")}), [b"x"]), ("PARAMS", self._req(params={"x": b"raw"}), [b"x"]),
            ("ARGV", self._req(argv_tail=["-x"]), [b"x"]),
            ("ARGV", self._req(kind="pdf.text", argv_tail=["-layout", "-enc", "UTF-8", "<input>", "/tmp/out.txt"]), [b"x"]),
            ("ARGV", self._req(kind="pdf.text", argv_tail=None), [b"x"]),
            ("ARGV", self._req(kind="pdf.text", argv_tail=["-layout", "-enc", "UTF-8", "<input>", "-"], params={"a": 1}), [b"x"]),
            ("ARGV", self._req(kind="pdf.bbox", argv_tail=["-bbox-layout", "-f", "1", "-l", "2", "<input>", "-"]), [b"x"]),
            ("ARGV", self._req(kind="pdf.bbox", argv_tail=["-bbox-layout", "-f", "01", "-l", "01", "<input>", "-"]), [b"x"]),
            ("ARGV", self._req(kind="pdf.bbox", argv_tail=["-bbox-layout", "-f", "-1", "-l", "-1", "<input>", "-"]), [b"x"]),
            ("ARGV", self._req(kind="pdf.bbox", argv_tail=["-bbox-layout", "-f", "1", "-l", "1", "/etc/passwd", "-"]), [b"x"]),
            ("WALL", self._req(wall=0), [b"x"]), ("WALL", self._req(wall=-1), [b"x"]), ("WALL", self._req(wall=121), [b"x"]), ("WALL", self._req(wall=True), [b"x"]),
            ("WALL", self._req(wall="5"), [b"x"]),
        ]
        for code, h, blobs in cases:
            with self.assertRaises(M.Refused, msg=f"{code} {h}") as cm:
                M.validate_request(h, blobs)
            self.assertEqual(cm.exception.code, code, h)

    def test_input_over_the_kind_limit_is_refused_unread(self):
        M = _mp()
        from v9.delta import isolation as I
        big = b"x" * (I.KINDS["csv.dicts"]["input"] + 1)
        with self.assertRaises(M.Refused) as cm:
            M.validate_request(self._req(), [big])
        self.assertEqual(cm.exception.code, "DOCUMENT_TOO_LARGE")
        self.assertNotIn("probe", M.run_kinds()); self.assertNotIn("control", M.run_kinds()); self.assertIn("pdf.text", M.run_kinds())


# ------------------------------------------------------------------------------------------------ launcher <-> channel, in this process (FAKE runner)
class ProtocolLauncherAndChannel(unittest.TestCase):
    def setUp(self):
        M = _mp(); self.p = _Pipes(); self.calls = []; self.release = threading.Event()

        def runner(kind, data, params, *, argv_tail=None, cancel=None, wall=None, parser=None):          # FAKE reader
            self.calls.append((kind, data, params, argv_tail, wall, parser))
            if params.get("block"):
                t0 = time.monotonic()
                while not cancel.is_set() and time.monotonic() - t0 < 20 and not self.release.is_set():
                    time.sleep(0.02)
                return {"rc": None, "status": "CANCELLED" if cancel.is_set() else "OK", "stdout": b"", "stderr": b"", "seconds": 0.1, "job_id": "j" * 32,
                        "input_sha256": __import__("hashlib").sha256(data).hexdigest(), "leftover": False, "scratch_removed": True, "backend": "fake", "parser": parser}
            if params.get("refuse"):
                from v9.delta.contracts import DeltaRefusal
                raise DeltaRefusal("SOMETHING", "fake refusal")
            return {"rc": 0, "status": "OK", "stdout": b"OUT:" + data, "stderr": b"err", "seconds": 0.1, "job_id": "j" * 32,
                    "input_sha256": __import__("hashlib").sha256(data).hexdigest(), "leftover": False, "scratch_removed": True, "backend": "fake", "parser": parser}
        self.L = M.Launcher(self.p.c2l_r, self.p.l2c_w, runner=runner, prober=lambda: {"available": True, "reason": None, "fake": True})
        self.end = {}
        self.t = threading.Thread(target=lambda: self.end.setdefault("v", self.L.serve()), daemon=True); self.t.start()
        self.ch = M.Channel(self.p.l2c_r, self.p.c2l_w).start()

    def tearDown(self):
        self.release.set(); self.L.cancel_all()
        with contextlib.suppress(OSError):
            os.close(self.p.c2l_w)
        self.t.join(10); self.p.close()

    def test_run_probe_and_the_parser_the_launcher_chooses(self):
        from v9.delta import isolation as I
        h, blobs = self.ch.call({"op": "run", "kind": "csv.dicts", "params": {}, "argv_tail": None, "wall": None}, [b"a,b\n"])
        self.assertEqual(h["op"], "result"); self.assertEqual(blobs, [b"OUT:a,b\n", b"err"])
        self.assertEqual(self.calls[0][5], I.parser_version("csv.dicts"))
        h, _ = self.ch.call({"op": "probe"})
        self.assertEqual(h["op"], "probe_result"); self.assertTrue(h["record"]["fake"])

    def test_refused_requests_never_reach_the_runner(self):
        for hdr in ({"op": "run", "kind": "control", "params": {"control": "spin"}, "argv_tail": None, "wall": None},
                    {"op": "run", "kind": "csv.dicts", "params": {}, "argv_tail": ["/bin/sh"], "wall": None},
                    {"op": "run", "kind": "csv.dicts", "params": {}, "argv_tail": None, "wall": None, "program": "/bin/sh"},
                    {"op": "exec", "argv": ["/bin/sh", "-c", "true"]}):
            h, _ = self.ch.call(hdr, [b"x"] if hdr.get("op") == "run" else [])
            self.assertEqual(h["op"], "refused", hdr)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.L.refused, ["KIND", "ARGV", "FIELDS", "OP"])

    def test_runner_refusal_is_passed_back_typed(self):
        h, _ = self.ch.call({"op": "run", "kind": "csv.dicts", "params": {"refuse": 1}, "argv_tail": None, "wall": None}, [b"x"])
        self.assertEqual((h["op"], h["code"]), ("refused", "SOMETHING"))

    def test_cancel_reaches_the_running_job(self):
        ev = threading.Event(); threading.Timer(0.3, ev.set).start(); t0 = time.monotonic()
        h, _ = self.ch.call({"op": "run", "kind": "csv.dicts", "params": {"block": 1}, "argv_tail": None, "wall": None}, [b"x"], cancel=ev)
        self.assertEqual(h["record"]["status"], "CANCELLED"); self.assertLess(time.monotonic() - t0, 10)

    def test_too_many_jobs_at_once_are_refused_busy(self):
        M = _mp(); res = []
        ths = [threading.Thread(target=lambda: res.append(self.ch.call({"op": "run", "kind": "csv.dicts", "params": {"block": 1}, "argv_tail": None, "wall": None}, [b"x"])))
               for _ in range(M.MAX_PENDING + 2)]
        for t in ths:
            t.start()
        deadline = time.monotonic() + 10
        while self.L.refused.count("LAUNCHER_BUSY") < 2 and time.monotonic() < deadline:
            time.sleep(0.05)
        self.release.set()
        for t in ths:
            t.join(15)
        self.assertEqual(sum(1 for h, _ in res if h["op"] == "refused" and h["code"] == "LAUNCHER_BUSY"), 2)

    def test_garbage_from_the_server_ends_the_session(self):
        os.write(self.p.c2l_w, b"\x00\x00\x00\x05nope!"); self.t.join(10)
        self.assertEqual(self.end.get("v"), "PROTOCOL")


# ------------------------------------------------------------------------------------------------ the server child refuses without the launcher
class ServerChildFailsClosed(unittest.TestCase):
    """macpriv._CHILD = True in this process (as in the sandboxed server). No subprocess may start; imports are refused."""

    def setUp(self):
        from v9.delta import isolation as I
        M = _mp(); self.saved = (M._CHILD, M._CHANNEL, M._PDF_TOOL, copy.deepcopy(I._cap)); I._cap.clear()
        M._CHILD = True; M._CHANNEL = None; M._PDF_TOOL = {"state": "AVAILABLE", "name": "pdftotext", "path": "/opt/homebrew/bin/pdftotext", "version": "24.02.0"}

    def tearDown(self):
        from v9.delta import isolation as I
        M = _mp(); M._CHILD, M._CHANNEL, M._PDF_TOOL, cap = self.saved; I._cap.clear(); I._cap.update(cap)

    def test_no_channel_reader_unavailable_and_imports_refused(self):
        from v9.delta import isolation as I
        with mock.patch("subprocess.Popen", side_effect=AssertionError("the server child must not start a program")):
            cap = I.capability(refresh=True)
            self.assertFalse(cap["available"]); self.assertIn("launcher channel", cap["reason"])
            with self.assertRaises(I.IsolationRefusal) as cm:
                I.run("csv.dicts", b"a,b\n1,2\n", cache=False)
            self.assertEqual(cm.exception.code, "ISOLATION_UNAVAILABLE")
            r = I._confined("csv.dicts", b"a\n", {})
            self.assertEqual(r["status"], "LAUNCHER_UNAVAILABLE"); self.assertIsNone(r["rc"])

    def test_pdf_tool_comes_from_the_launcher_record(self):
        from v9.delta import pdfsource as PS
        with mock.patch("subprocess.run", side_effect=AssertionError("pdftotext -v must not be started by the server child")):
            self.assertEqual(PS.tool()["version"], "24.02.0")
        M = _mp(); M._PDF_TOOL = None
        self.assertEqual(PS.tool()["state"], "TOOL_UNAVAILABLE")

    def test_a_reply_not_bound_to_the_request_is_rejected(self):
        M = _mp(); p = _Pipes()
        stop = threading.Event()

        def fake_launcher():                                  # FAKE launcher: answers every run with a record bound to other bytes or another parser
            n = 0
            while not stop.is_set():
                r, _, _ = select.select([p.c2l_r], [], [], 0.1)
                if not r:
                    continue
                msg = M.recv(p.c2l_r, 1 << 20)
                if msg is None:
                    return
                h, _ = msg; n += 1
                rec = {"rc": 0, "status": "OK", "job_id": "j", "input_sha256": "0" * 64 if n == 1 else __import__("hashlib").sha256(b"x").hexdigest(),
                       "parser": "p" * 64, "leftover": False, "scratch_removed": True}
                M.send(p.l2c_w, {"v": M.SCHEMA, "id": h["id"], "op": "result", "record": rec}, [b"{}", b""])
        t = threading.Thread(target=fake_launcher, daemon=True); t.start()
        M._CHANNEL = M.Channel(p.l2c_r, p.c2l_w).start()
        try:
            self.assertEqual(M.confined_via_launcher("csv.dicts", b"x", {})["status"], "LAUNCHER_REPLY_REJECTED")          # other input digest
            self.assertEqual(M.confined_via_launcher("csv.dicts", b"x", {})["status"], "LAUNCHER_REPLY_REJECTED")          # other parser version
        finally:
            stop.set(); t.join(5); M._CHANNEL = None; p.close()


@unittest.skipUnless(LINUX, "the launcher subprocess runs the real Linux confined reader")
class ServerChildThroughARealLauncher(unittest.TestCase):
    """This process plays the sandboxed server child (macpriv._CHILD = True, NOT sandboxed here); a launcher subprocess answers with the
    REAL Linux confined reader (Landlock + seccomp), standing in for the macOS reader. Reader and server in the same session; then the
    launcher is killed and imports are refused (no fallback)."""

    LAUNCHER = ("import sys; sys.path.insert(0, sys.argv[1]); from v9.delta import macpriv as M; "
                "L = M.Launcher(int(sys.argv[2]), int(sys.argv[3])); print(L.serve(), flush=True)")

    def setUp(self):
        from v9.delta import isolation as I
        M = _mp(); self.saved = (M._CHILD, M._CHANNEL, copy.deepcopy(I._cap)); I._cap.clear()
        self.p = _Pipes()
        self.proc = subprocess.Popen([sys.executable, "-B", "-c", self.LAUNCHER, str(PKG), str(self.p.c2l_r), str(self.p.l2c_w)], pass_fds=(self.p.c2l_r, self.p.l2c_w),
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=dict(os.environ, TMPDIR=SHORT))
        os.close(self.p.c2l_r); os.close(self.p.l2c_w)
        M._CHILD = True; M._CHANNEL = M.Channel(self.p.l2c_r, self.p.c2l_w).start()

    def tearDown(self):
        from v9.delta import isolation as I
        M = _mp()
        with contextlib.suppress(OSError):
            os.close(self.p.c2l_w)
        try:
            self.proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            self.proc.kill(); self.proc.wait(10)
        with contextlib.suppress(OSError):
            os.close(self.p.l2c_r)
        M._CHILD, M._CHANNEL, cap = self.saved; I._cap.clear(); I._cap.update(cap)

    def test_probe_and_imports_through_the_launcher_then_refused_without_it(self):
        from v9.delta import isolation as I
        with mock.patch("subprocess.Popen", side_effect=AssertionError("the server child must not start a program")):
            cap = I.capability(refresh=True)
            self.assertTrue(cap["available"], cap.get("reason")); self.assertTrue(cap["via_launcher"])
            res = I.run("csv.dicts", b"a,b\n1,2\n", cache=False)
            self.assertEqual(res, {"fieldnames": ["a", "b"], "rows": [[["a", "1"], ["b", "2"]]]})
            self.assertEqual(I.html_text(b"<p>Bonjour <b>monde</b></p>").split(), ["Bonjour", "monde"])
            self.proc.kill(); self.proc.wait(10)
            deadline = time.monotonic() + 10
            while not _mp()._CHANNEL.dead and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertTrue(_mp()._CHANNEL.dead)
            with self.assertRaises(I.IsolationRefusal) as cm:
                I.run("csv.dicts", b"c,d\n3,4\n", cache=False)
            self.assertEqual(cm.exception.code, "WORKER_FAILED")
            cap = I.capability(refresh=True)
            self.assertFalse(cap["available"])
            with self.assertRaises(I.IsolationRefusal) as cm:
                I.run("csv.dicts", b"e,f\n5,6\n", cache=False)
            self.assertEqual(cm.exception.code, "ISOLATION_UNAVAILABLE")


# ------------------------------------------------------------------------------------------------ launch(): refusals with FAKE platform objects
class _FakeOps:
    """FAKE platform object: NO sandbox is applied (the child runs as given)."""
    name = "FAKE-no-sandbox"

    def __init__(self, child_code=None, required=None):
        self.child_code = child_code; self.wrapped = []
        self.required = required or _mp().REQUIRED_SELF_CHECK

    def check(self):
        return None

    def wrap(self, profile, argv):
        self.wrapped.append(profile)
        return argv if self.child_code is None else [sys.executable, "-B", "-c", self.child_code]

    def positive_mach(self):
        return "ALLOWED"


class LaunchRefusals(unittest.TestCase):
    def setUp(self):
        from v9.delta import practice as PR
        self.tmp = tempfile.mkdtemp(prefix="r50wa-", dir=SHORT); self.root = pathlib.Path(self.tmp) / "w"; PR.init(self.root)
        self.kw = {"workspace": str(self.root / "research" / "ledger"), "out_dir": str(self.root / "out"), "port": 0, "host": "127.0.0.1", "batch_file": None,
                   "brief_dir": None, "desk_dir": str(self.root / "desk"), "egress_lock": None}
        self.procs = []
        real = subprocess.Popen

        def track(*a, **k):
            p = real(*a, **k); self.procs.append(p); return p
        self.patch = mock.patch.object(_mp().subprocess, "Popen", side_effect=track); self.patch.start()

    def tearDown(self):
        self.patch.stop()
        for p in self.procs:
            if p.poll() is None:
                p.kill(); p.wait(10)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _refused(self, ops, **kw):
        from v9.delta.contracts import DeltaRefusal
        out = open(os.devnull, "w")
        try:
            with self.assertRaises(DeltaRefusal) as cm:
                _mp().launch(self.kw, profile="private", ops=ops, out=out, **kw)
        finally:
            out.close()
        self.assertEqual(cm.exception.code, "MAC_PRIVATE_UNAVAILABLE")
        for p in self.procs:
            self.assertIsNotNone(p.poll(), "a started server was left running")
        return str(cm.exception)

    def test_real_mac_ops_refuse_on_linux_before_anything_starts(self):
        M = _mp()
        if sys.platform != "darwin":
            with mock.patch.object(M, "_listener", side_effect=AssertionError("nothing may be bound")):
                msg = self._refused(M.MacOps())
            self.assertIn("NOT_MACOS", msg); self.assertEqual(self.procs, [])
        with mock.patch.object(M.sys, "platform", "darwin"), mock.patch.object(M.os.path, "isfile", return_value=False), \
             mock.patch.object(M, "_listener", side_effect=AssertionError("nothing may be bound")):
            self.assertIn("SANDBOX_TOOL_MISSING", self._refused(M.MacOps()))

    def test_no_sandbox_at_all_is_seen_by_the_self_check_and_refused(self):
        ops = _FakeOps(); msg = self._refused(ops)
        self.assertIn("SELF_CHECK_NOT_DENIED", msg); self.assertIn("tcp_connect_launcher_canary", msg); self.assertIn("unix_socketpair", msg)
        self.assertEqual(sum(1 for p in self.procs if _mp().CHILD_CODE in p.args), 1)                 # one server child (the PDF tool's version check may add one)
        prof = ops.wrapped[0]
        self.assertIn("UNVERIFIED_ON_MAC", prof); self.assertIn("(deny network*)", prof)

    def test_a_single_entry_not_denied_refuses(self):
        M = _mp()
        for allowed in M.REQUIRED_SELF_CHECK:
            chk = {k: "DENIED errno 1 EPERM" for k in M.REQUIRED_SELF_CHECK}; chk[allowed] = "ALLOWED"
            code = ("import json,os,sys; sys.path.insert(0, %r); from v9.delta import macpriv as M; s=json.loads(os.environ[M.ENV_CHILD]);"
                    "M.send(s['fds'][1], {'v': M.SCHEMA, 'id': '0', 'op': 'ready', 'self_check': %r});"
                    "import time; time.sleep(30)") % (str(PKG), chk)
            msg = self._refused(_FakeOps(child_code=code))
            self.assertIn("SELF_CHECK_NOT_DENIED", msg); self.assertIn(allowed, msg)

    def test_child_that_exits_hangs_or_sends_garbage(self):
        self.assertIn("SERVER_SANDBOX_START_FAILED", self._refused(_FakeOps(child_code="import sys; sys.exit(7)")))
        t0 = time.monotonic()
        self.assertIn("SERVER_READY_TIMEOUT", self._refused(_FakeOps(child_code="import time; time.sleep(60)"), ready_timeout=1.0))
        self.assertLess(time.monotonic() - t0, 20)
        garbage = "import json,os; s=json.loads(os.environ['YUCLAW_MACPRIV_CHILD']); os.write(s['fds'][1], b'\\x00\\x00\\x00\\x05nope!'); import time; time.sleep(30)"
        self.assertIn("PROTOCOL", self._refused(_FakeOps(child_code=garbage)))
        wrong = ("import json,os,sys; sys.path.insert(0, %r); from v9.delta import macpriv as M; s=json.loads(os.environ[M.ENV_CHILD]);"
                 "M.send(s['fds'][1], {'v': M.SCHEMA, 'id': '0', 'op': 'hello'}); import time; time.sleep(30)") % str(PKG)
        self.assertIn("PROTOCOL", self._refused(_FakeOps(child_code=wrong)))

    def test_canary_reached_refuses_even_when_the_report_says_denied(self):
        M = _mp()
        chk = {k: "DENIED errno 1 EPERM" for k in M.REQUIRED_SELF_CHECK}
        liar = ("import json,os,sys,socket; sys.path.insert(0, %r); from v9.delta import macpriv as M; s=json.loads(os.environ[M.ENV_CHILD]);"
                "socket.create_connection(('127.0.0.1', s['canary']['tcp_port']), timeout=2).close();"
                "M.send(s['fds'][1], {'v': M.SCHEMA, 'id': '0', 'op': 'ready', 'self_check': %r}); import time; time.sleep(30)") % (str(PKG), chk)
        msg = self._refused(_FakeOps(child_code=liar))
        self.assertIn("CANARY_REACHED", msg); self.assertIn("tcp", msg)

    def test_busy_port_is_an_os_error_and_nothing_starts(self):
        s = socket.socket(); s.bind(("127.0.0.1", 0)); s.listen(1); port = s.getsockname()[1]
        try:
            with self.assertRaises(OSError) as cm:
                _mp().launch(dict(self.kw, port=port), profile="private", ops=_FakeOps())
            self.assertEqual(cm.exception.errno, errno.EADDRINUSE); self.assertFalse([p for p in self.procs if _mp().CHILD_CODE in p.args])
        finally:
            s.close()

    def test_cli_answers_port_in_use_on_a_fake_mac(self):
        from v9.delta import cli, macpriv as M
        from v9.delta.contracts import DeltaRefusal
        with mock.patch.object(M.sys, "platform", "darwin"), mock.patch.object(M, "launch", side_effect=OSError(errno.EADDRINUSE, "in use")):
            with self.assertRaises(DeltaRefusal) as cm:
                cli._serve_checked(self.kw["workspace"], self.kw["out_dir"], 8123, "127.0.0.1", desk_dir=self.kw["desk_dir"], profile="private")
        self.assertEqual(cm.exception.code, "PORT_IN_USE")


class ServeDispatch(unittest.TestCase):
    """web.serve: macOS private/locked start goes to the launcher (never netlock.apply, never an unconfined server); Linux unchanged."""

    def setUp(self):
        from v9.delta import practice as PR
        self.tmp = tempfile.mkdtemp(prefix="r50wd-", dir=SHORT); self.root = pathlib.Path(self.tmp) / "w"; PR.init(self.root)
        self.args = (str(self.root / "research" / "ledger"), str(self.root / "out"), 0, "127.0.0.1")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_wanted_only_on_macos_and_only_when_locked(self):
        M = _mp()
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("YUCLAW_PROFILE", None); os.environ.pop("YUCLAW_EGRESS_LOCK", None)
            with mock.patch.object(M.sys, "platform", "linux"):
                self.assertFalse(M.wanted("private", None)); self.assertFalse(M.wanted("default", True))
            with mock.patch.object(M.sys, "platform", "darwin"):
                self.assertTrue(M.wanted("private", None)); self.assertTrue(M.wanted("default", True)); self.assertFalse(M.wanted("default", None))

    def test_fake_mac_private_goes_to_the_launcher_only(self):
        from v9.delta import macpriv as M, netlock as NL, web
        with mock.patch.object(M.sys, "platform", "darwin"), mock.patch.object(M, "launch", return_value=0) as L, \
             mock.patch.object(NL, "apply", side_effect=AssertionError("no Linux lock on macOS")), \
             mock.patch.object(web.DeltaServer, "__init__", side_effect=AssertionError("no server in the launcher")), mock.patch.dict(os.environ, {}, clear=False):
            web.serve(*self.args, desk_dir=str(self.root / "desk"), profile="private")
        kw = L.call_args.args[0]
        self.assertEqual(L.call_args.kwargs, {"profile": "private"}); self.assertEqual(kw["host"], "127.0.0.1"); self.assertEqual(kw["desk_dir"], str(self.root / "desk"))

    @unittest.skipUnless(LINUX, "Linux behaviour")
    def test_linux_private_never_uses_the_launcher(self):
        from v9.delta import macpriv as M, netlock as NL, web
        with mock.patch.object(M, "launch", side_effect=AssertionError("launcher on Linux")), mock.patch.object(NL, "apply", side_effect=OSError("synthetic")), \
             mock.patch.object(web.DeltaServer, "serve_forever", side_effect=AssertionError("served unlocked")), mock.patch.dict(os.environ, {}, clear=False):
            with self.assertRaises(Exception) as cm:
                web.serve(*self.args, desk_dir=str(self.root / "desk"), profile="private")
        self.assertEqual(getattr(cm.exception, "code", None), "EGRESS_LOCK_UNAVAILABLE")


class ServerProfileText(unittest.TestCase):
    def test_render_and_guards(self):
        M = _mp()
        t = M.render_server_profile(8123, ["/opt/py/bin/python3.12", "/opt/py/Resources/Python.app/Contents/MacOS/Python"])
        rules = [ln.strip() for ln in t.splitlines() if ln.strip().startswith("(")]
        self.assertEqual(rules[:2], ["(version 1)", "(allow default)"])
        for r in ("(deny network*)", "(deny system-socket)", '(allow network-inbound (local tcp "localhost:8123"))', "(deny syscall-unix (syscall-number SYS_socket SYS_socketpair))",
                  "(deny process-fork)", "(deny process-exec*)", '(allow process-exec (literal "/opt/py/bin/python3.12"))', "(deny mach-lookup)", "(deny appleevent-send)", "(deny iokit-open)"):
            self.assertIn(r, rules, r)
        self.assertLess(rules.index("(deny network*)"), rules.index('(allow network-inbound (local tcp "localhost:8123"))'))
        self.assertLess(rules.index("(deny process-exec*)"), rules.index('(allow process-exec (literal "/opt/py/bin/python3.12"))'))
        self.assertFalse([r for r in rules if r.startswith(("(allow network-outbound", "(allow network-bind", "(allow network*", "(allow mach", "(allow process-fork"))])
        self.assertIn("UNVERIFIED_ON_MAC", t); self.assertFalse(M.VERIFIED_ON_MAC)
        for bad in (0, 65536, "80", True):
            with self.assertRaises(ValueError):
                M.render_server_profile(bad, ["/x"])
        tpl = M.SERVER_PROFILE.read_text(encoding="utf-8")
        with self.assertRaises(ValueError):
            M.render_server_profile(80, ["/x"], tpl + "\n(allow network-outbound (remote ip \"localhost:*\"))\n")
        with self.assertRaises(ValueError):
            M.render_server_profile(80, ["/x"], tpl.replace(";; @INBOUND@", ""))
        with self.assertRaises(ValueError):
            M.render_server_profile(80, ["/x"], tpl.replace("(deny mach-lookup)", ""))
        with self.assertRaises(ValueError):
            M.render_server_profile(80, ['/x"(allow default)'.replace('"', "\n")])


# ------------------------------------------------------------------------------------------------ the whole session with a Linux STAND-IN
STANDIN = ("import sys; sys.path.insert(0, sys.argv[1]); from v9.delta import netlock as NL; NL.apply(0, profile='private'); NL.STATE.clear(); "
           "from v9.delta import macpriv; sys.exit(macpriv.child_main())")
DRIVER = r'''
import json, sys
sys.path.insert(0, sys.argv[1])
from v9.delta import macpriv as MP
STANDIN = sys.argv[3]
class StandIn(MP.MacOps):
    name = "linux-standin-FAKE"          # the Linux outbound lock stands in for the macOS server sandbox: NOT a macOS result
    required = ("tcp_connect_launcher_canary", "udp_send_launcher_canary", "unix_connect_launcher_canary", "unix_socketpair", "tcp_bind_new_port")
    def check(self):
        return None
    def wrap(self, profile, argv):
        open(sys.argv[4], "w").write(profile)
        return [sys.executable, "-B", "-c", STANDIN, sys.argv[1]]
try:
    rc = MP.launch(json.loads(sys.argv[2]), profile="private", ops=StandIn())
except Exception as exc:
    print("REFUSED", getattr(exc, "code", type(exc).__name__), str(exc), flush=True); sys.exit(3)
print("LAUNCHER_END", rc, flush=True)
sys.exit(0)
'''


def _wait_line(p, rx, timeout=120):
    """Read p.stdout lines in a thread (a select() on a buffered text pipe misses lines already buffered) until one matches rx."""
    import queue
    q = getattr(p, "_lines_q", None)
    if q is None:
        q = p._lines_q = queue.Queue()
        threading.Thread(target=lambda: [q.put(ln) for ln in iter(p.stdout.readline, "")] + [q.put(None)], daemon=True).start()
    lines, t_end = [], time.monotonic() + timeout
    while time.monotonic() < t_end:
        try:
            ln = q.get(timeout=0.5)
        except queue.Empty:
            continue
        if ln is None:
            break
        lines.append(ln); m = re.search(rx, ln)
        if m:
            return m, lines
    return None, lines


@unittest.skipUnless(LINUX, "uses the Linux outbound lock as a stand-in for the macOS server sandbox")
class LinuxStandInSession(unittest.TestCase):
    def setUp(self):
        from v9.delta import practice as PR
        self.tmp = tempfile.mkdtemp(prefix="r50ws-", dir=SHORT); self.root = pathlib.Path(self.tmp) / "w"; PR.init(self.root)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _get(self, port, path):
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{port}{path}", timeout=60) as r:
            return r.read().decode("utf-8")

    def test_launcher_server_and_reader_in_one_private_session(self):
        kw = {"workspace": str(self.root / "research" / "ledger"), "out_dir": str(self.root / "out"), "port": 0, "host": "127.0.0.1", "batch_file": None, "brief_dir": None,
              "desk_dir": str(self.root / "desk"), "egress_lock": None}
        prof = pathlib.Path(self.tmp) / "profile.sb"
        env = {"HOME": os.environ.get("HOME", "/tmp"), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "TMPDIR": SHORT}
        p = subprocess.Popen([sys.executable, "-B", "-c", DRIVER, str(PKG), json.dumps(kw), STANDIN, str(prof)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
        try:
            m, lines = _wait_line(p, r"http://127\.0\.0\.1:(\d+)/")
            self.assertIsNotNone(m, "".join(lines) + (p.stderr.read() if p.poll() is not None else ""))
            text = "".join(lines)
            self.assertIn("macOS private start (linux-standin-FAKE)", text); self.assertIn("server sandbox (macOS, UNVERIFIED_ON_MAC) applied", text)
            self.assertIn("protected reader available", text)
            port = int(m.group(1))
            en = self._get(port, "/protection?lang=en"); fr = self._get(port, "/protection?lang=fr")
        finally:
            p.send_signal(signal.SIGTERM)
            m2, rest = _wait_line(p, r"LAUNCHER_END", timeout=60)
            try:
                p.wait(timeout=30)
            except subprocess.TimeoutExpired:
                p.kill(); p.wait(10)
            err = p.stderr.read()
        self.assertIsNotNone(m2, "".join(rest) + err[-2000:])
        spid = int(re.search(r"server pid=(\d+)", text).group(1))
        with self.assertRaises(ProcessLookupError):                                                  # the server child was stopped and reaped by the launcher
            os.kill(spid, 0)
        for h in (en, fr):
            self.assertIn('data-egress-lock="ON"', h); self.assertIn('data-lock-mechanism="macos-seatbelt-server/1"', h)
            self.assertIn('data-server-profile-verified-on-mac="NO"', h); self.assertIn('data-reader-check="AVAILABLE"', h); self.assertIn('data-offline-setting="1"', h)
        self.assertIn("UNVERIFIED ON MAC", en); self.assertIn("NON VÉRIFIÉ SUR MAC", fr)
        self.assertIn("This server: private profile on macOS", en); self.assertIn("Ce serveur : profil privé sur macOS", fr)
        self.assertIn('(allow network-inbound (local tcp "localhost:%d"))' % port, prof.read_text())


# ------------------------------------------------------------------------------------------------ AI Protection wording (EN/FR)
class ProtectionWording(unittest.TestCase):
    def setUp(self):
        from v9.delta import netlock as NL
        self.saved = copy.deepcopy(NL.STATE); NL.STATE.clear()

    def tearDown(self):
        from v9.delta import netlock as NL
        NL.STATE.clear(); NL.STATE.update(self.saved)

    def _mac_record(self):
        M = _mp()
        return {"mechanism": M.MECHANISM, "applied_at": "2026-12-20T12:00:00Z", "profile": "private", "ui_port": 8123, "self_check": {"x": "DENIED errno 1 EPERM"},
                "self_check_passed": True, "verified_on_mac": False}

    def test_adopt_external_only_a_passed_macos_record(self):
        from v9.delta import netlock as NL
        for bad in ({}, dict(self._mac_record(), mechanism="linux"), dict(self._mac_record(), self_check_passed=False), dict(self._mac_record(), self_check=None),
                    dict(self._mac_record(), self_check_passed="yes")):
            with self.assertRaises(ValueError):
                NL.adopt_external(bad)
        self.assertFalse(NL.locked())
        st = NL.adopt_external(self._mac_record())
        self.assertTrue(st["applied"]); self.assertTrue(NL.locked())
        with self.assertRaises(OSError):
            NL.adopt_external(self._mac_record())

    def test_pages_name_the_macos_server_sandbox_and_say_unverified(self):
        from v9.delta import netlock as NL, protection_view as PV
        NL.adopt_external(self._mac_record())
        en, fr = PV.runtime_html("en"), PV.runtime_html("fr")
        pen, pfr = PV.parsers_html("en"), PV.parsers_html("fr")
        for h in (en, fr):
            self.assertIn('data-lock-mechanism="macos-seatbelt-server/1"', h); self.assertIn('data-server-profile-verified-on-mac="NO"', h)
            self.assertIn('data-profile="private"', h); self.assertIn('data-egress-lock="ON"', h)
        self.assertIn("This server: private profile on macOS", en); self.assertIn("inside the macOS system sandbox (sandbox-exec, server profile)", en)
        self.assertIn("UNVERIFIED ON MAC", en); self.assertIn("started by a small launcher outside this server", en)
        self.assertIn("Ce serveur : profil privé sur macOS", fr); self.assertIn("NON VÉRIFIÉ SUR MAC", fr); self.assertIn("lancés par un petit lanceur en dehors de ce serveur", fr)
        self.assertIn("applied by the macOS system sandbox (server profile)", pen); self.assertIn("UNVERIFIED ON MAC", pen)
        self.assertIn("appliqués par le bac à sable du système macOS (profil serveur)", pfr); self.assertIn("NON VÉRIFIÉ SUR MAC", pfr)
        self.assertIn("Outbound behaviour with the private profile (or --egress-lock) on macOS", en)
        self.assertNotIn("in all its threads and in the programs it starts", en)                    # the Linux outbound-lock line is not shown for macOS
        self.assertIn("Comportement sortant avec le profil privé (ou --egress-lock) sur macOS", fr)

    def test_fake_darwin_offline_setting_is_never_reported_as_os_enforcement(self):
        from v9.delta import protection_view as PV
        with mock.patch.dict(os.environ, {"YUCLAW_OFFLINE": "1"}), mock.patch.object(sys, "platform", "darwin"):
            en, fr = PV.runtime_html("en"), PV.runtime_html("fr"); pen = PV.parsers_html("en")
        for h in (en, fr):
            self.assertIn('data-egress-lock="OFF"', h); self.assertIn('data-lock-mechanism="NONE"', h); self.assertIn('data-unix-sockets="ALLOWED"', h)
            self.assertNotIn("since 2026", h)
        self.assertIn("This server: default profile on macOS — nothing in the operating system blocks its outbound connections.", en)
        self.assertIn("it is not enforced by the operating system", en)
        self.assertIn("il n’est pas imposé par le système d’exploitation", fr)
        self.assertIn("Outbound lock of this server: off", pen)

    @unittest.skipUnless(LINUX, "Linux behaviour")
    def test_linux_text_unchanged(self):
        from v9.delta import protection_view as PV
        en = PV.runtime_html("en")
        self.assertNotIn("data-lock-mechanism", en); self.assertNotIn("macOS", en.split('data-observed="kernel"')[0].split("<li data-observed=\"memory\">")[1])
        self.assertIn("This server: default profile, outbound lock off (the standard start).", en)
        self.assertIn("UDP, raw, netlink and local (unix) sockets", en)


if __name__ == "__main__":
    unittest.main()
