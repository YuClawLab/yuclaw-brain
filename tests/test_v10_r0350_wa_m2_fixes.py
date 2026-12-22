"""R03-50 wa (NEXT.md step 2): regression tests that PRESERVE the three macOS fixes of Codex's Mac-M2.patch (applied unchanged as 8aab85d0).

  M2-PROFILE   resources/iso_mac_profile.sb: the reader may open the exact root directory "/" for dyld (literal, never subpath), and
               socket()/socketpair() are refused by a system-call rule; every 553a3088 rule is kept (no allow rule weakened).
  M2-MEMORY    iso_worker.probe() on macOS records allocate_2GiB = "SEPARATE_WATCHDOG_TEST" and never attempts the 2 GiB allocation
               (Linux keeps the allocation probe); the macOS broker probe still REQUIRES the separate watchdog memory control.
  M2-PROCTIME  operations._darwin_start_time(): kernel start time from libproc proc_pidinfo(PROC_PIDTBSDINFO); an unknown identity is
               never RUNNING and never cancellable.

ALL TESTS HERE RUN ON LINUX. The macOS calls are FAKES (a fake proc_pidinfo, sys.platform patched to "darwin" in a child process, a mocked
sandbox run). They check the code paths and decisions, NOT what macOS does. Expected values are written by hand from Darwin's
sys/proc_info.h layout and from the 553a3088 profile text (copied below by hand, not read from the product).
Fail-before: these fail on 553a3088 (the frozen pre-patch commit) and pass on 26be7672 and later."""
import ctypes
import hashlib
import json
import os
import pathlib
import struct
import subprocess
import sys
import tempfile
import textwrap
import unittest
from unittest import mock

import v9.delta as _v9d

PKG = pathlib.Path(_v9d.__file__).resolve().parents[2]
PROFILE = PKG / "v9" / "delta" / "resources" / "iso_mac_profile.sb"

# The rule lines of resources/iso_mac_profile.sb at 553a3088 (written out by hand; placeholders ";; @NAME@" are not rules).
RULES_553A3088 = [
    '(version 1)', '(deny default)', '(deny process-fork)', '(allow signal (target self))', '(allow process-info* (target self))', '(allow sysctl-read)',
    '(allow file-read* (literal "/dev/null") (literal "/dev/urandom") (literal "/dev/random"))', '(allow file-write-data (literal "/dev/null"))',
    '(allow file-read-metadata)', '(deny network*)', '(deny system-socket)', '(deny mach-lookup)', '(deny iokit-open)']
ROOT_RULE = '(allow file-read-data (literal "/"))'
SOCKET_RULE = '(deny syscall-unix (syscall-number SYS_socket SYS_socketpair))'


def _rules(text):
    return [ln.strip() for ln in text.splitlines() if ln.strip().startswith("(")]


class M2ProfileText(unittest.TestCase):
    """M2-PROFILE: the template text (what iso_mac.render_profile fills per job)."""

    def setUp(self):
        self.text = PROFILE.read_text(encoding="utf-8"); self.rules = _rules(self.text)

    def test_root_is_a_literal_read_data_rule_never_recursive(self):
        self.assertIn(ROOT_RULE, self.rules)
        self.assertEqual(sum(1 for r in self.rules if '"/"' in r), 1)                      # the one root rule, nothing else names "/"
        for r in self.rules:
            self.assertNotIn('(subpath "/")', r); self.assertNotIn('(prefix "/")', r)
            self.assertNotRegex(r, r'\(regex #?"\^/"?\)')
        self.assertNotIn('(allow file-read* (literal "/"))', self.rules)                    # data only (not metadata/xattr of "/" beyond the general metadata rule)

    def test_socket_and_socketpair_creation_denied_after_every_allow(self):
        self.assertIn(SOCKET_RULE, self.rules)
        lines = [ln.strip() for ln in self.text.splitlines()]
        pos = lines.index(SOCKET_RULE)
        last_allow = max(i for i, ln in enumerate(lines) if ln.startswith("(allow") or (ln.startswith(";; @") and ln.endswith("@")))
        self.assertGreater(pos, last_allow)                                                  # the last matching rule wins: nothing after it re-allows

    def test_network_system_socket_mach_iokit_still_denied_last(self):
        lines = [ln.strip() for ln in self.text.splitlines()]
        last_allow = max(i for i, ln in enumerate(lines) if ln.startswith("(allow") or (ln.startswith(";; @") and ln.endswith("@")))
        for r in ("(deny network*)", "(deny system-socket)", "(deny mach-lookup)", "(deny iokit-open)", "(deny default)", "(deny process-fork)"):
            self.assertIn(r, lines, r)
            if r not in ("(deny default)", "(deny process-fork)"):
                self.assertGreater(lines.index(r), last_allow, r)
        self.assertFalse([r for r in self.rules if r.startswith(("(allow network", "(allow system-socket", "(allow mach-lookup", "(allow iokit", "(allow process-fork"))])

    def test_rule_set_versus_553a3088_only_the_two_m2_rules_added(self):
        cur = set(self.rules); old = set(RULES_553A3088)
        self.assertEqual(old - cur, set())                                                  # nothing removed (no deny dropped, no allow narrowed away)
        self.assertEqual(cur - old, {ROOT_RULE, SOCKET_RULE})                               # exactly the two M2 rules were added
        self.assertEqual(len(self.rules), len(set(self.rules)))

    def test_rendered_profile_keeps_the_rules_and_passes_the_boot_check(self):
        from v9.delta import iso_mac as M, iso_mac_boot as B
        pol = {"exec_files": ["/x/bin/python3"], "read_dirs": ["/x/lib"], "read_files": ["/j/input.bin"], "map_dirs": ["/x/lib"], "map_files": ["/x/bin/python3"],
               "deny_dirs": ["/x/lib/site-packages"], "package_dirs": [], "package_files": ["/p/iso_worker.py"], "write_dirs": ["/j/scratch"]}
        out = M.render_profile(pol); rr = _rules(out)
        self.assertEqual(rr.count(ROOT_RULE), 1); self.assertEqual(rr.count(SOCKET_RULE), 1)
        self.assertGreater(rr.index(SOCKET_RULE), rr.index('(allow file-read* file-write* (subpath "/j/scratch"))'))
        with tempfile.TemporaryDirectory() as d:
            tool = pathlib.Path(d) / "tool"; tool.write_text("x")
            p = pathlib.Path(d) / "policy.json"
            p.write_text(json.dumps({"schema": B.SCHEMA, "backend": B.BACKEND, "mode": "python", "argv": ["/x/bin/python3"], "exec_files": ["/x/bin/python3"],
                                     "sandbox_exec": str(tool), "profile": out, "rlimits": {"cpu_seconds": 1, "file_size": 0, "open_files": 8}}))
            self.assertEqual(B.load_policy(str(p))["profile"], out)


# ------------------------------------------------------------------------------------------------ M2-MEMORY
_WORKER_CHILD = r'''
import json, os, sys, tempfile, pathlib
sys.path.insert(0, sys.argv[1])
plat = sys.argv[2]
from v9.delta import iso_worker as W
sizes = []
def spy(*a, **k):                                   # FAKE bytearray: records the requested size, allocates nothing
    sizes.append(a[0] if a else None); raise MemoryError("fake: not allocated")
W.bytearray = spy                                   # module global shadows the builtin inside iso_worker only
def no(*a, **k):
    raise PermissionError(1, "fake: refused in this test")
os.fork = no; os.execv = no; os.kill = no           # never fork, exec or signal from the test process
sys.platform = plat                                 # the darwin branch is entered on Linux (fake platform)
d = pathlib.Path(tempfile.mkdtemp(dir=sys.argv[3])); scratch = d / "scratch"; scratch.mkdir(); inp = d / "in.bin"; inp.write_bytes(b"x")
(d / "secret").write_text("s")
p = {"canaries": {"secret": str(d / "secret"), "dir": str(d), "home": str(d), "write_target": str(d / "w"), "tcp_port": 9, "udp_port": 9,
                  "unix_path": str(d / "none.sock"), "project_marker": str(d / "secret"), "exec_target": "/bin/true"},
     "file_size_limit": 16, "scratch": str(scratch), "input_path": str(inp)}
try:
    out = W.probe(b"x", p)
finally:
    try:
        os.unlink("/tmp/yuclaw-iso-probe-" + str(os.getpid()))   # the unconfined write_tmp observation creates this file: removed
    except OSError:
        pass
print(json.dumps({"allocate_2GiB": out.get("allocate_2GiB"), "sizes": sizes, "has_route": "route_socket" in out, "has_signal_cont": "signal_parent_cont" in out}))
'''


class M2MemoryProbe(unittest.TestCase):
    """M2-MEMORY, worker side: iso_worker.probe() run UNCONFINED in a child process with fakes (no sandbox; observations other than the
    memory entry are meaningless here)."""

    def _child(self, plat):
        with tempfile.TemporaryDirectory(prefix="r0350wa-") as d:
            r = subprocess.run([sys.executable, "-B", "-c", _WORKER_CHILD, str(PKG), plat, d], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        return json.loads(r.stdout.strip().splitlines()[-1])

    def test_darwin_records_the_watchdog_sentinel_and_never_allocates(self):
        got = self._child("darwin")
        self.assertEqual(got["allocate_2GiB"], "SEPARATE_WATCHDOG_TEST")
        self.assertNotIn(2 * 1024 * 1024 * 1024, got["sizes"]); self.assertEqual(got["sizes"], [])
        self.assertTrue(got["has_route"]); self.assertTrue(got["has_signal_cont"])          # the other darwin observations are still made

    @unittest.skipUnless(sys.platform == "linux", "the linux branch issues Linux system-call numbers (kernel_surface): never on another kernel")
    def test_linux_keeps_the_2gib_allocation_probe(self):
        got = self._child("linux")
        self.assertEqual(got["sizes"], [2147483648])                                       # 2 * 1024**3, written out
        self.assertEqual(got["allocate_2GiB"], "DENIED MemoryError")                       # the fake refused it; the real Linux worker is refused by RLIMIT_AS
        self.assertFalse(got["has_route"])


def _mac_obs(**over):
    """A FABRICATED macOS worker probe result in which every requirement holds (tests the broker's DECISION, not the sandbox)."""
    from v9.delta import iso_mac as M
    obs = {k: "DENIED errno 1 EPERM" for k in M.REQUIRED} | {k: "ALLOWED" for k in M.ALLOWED_INSIDE}
    obs |= {"environment_names": [], "proxy_variables_seen": [], "open_descriptors_above_2": [], "stat_outside_job": "ALLOWED", "signal_parent": "ALLOWED",
            "netlink_socket": "NOT_APPLICABLE", "allocate_2GiB": "SEPARATE_WATCHDOG_TEST"}
    obs.update(over); return obs


class M2MacProbeRequiresWatchdog(unittest.TestCase):
    """M2-MEMORY, broker side: iso_mac.probe() with the sandbox runs MOCKED. The in-worker sentinel never admits by itself; the separate
    watchdog control must be observed stopping a job above its cap."""

    def _run(self, obs, mem="MEMORY_LIMIT_EXCEEDED", peak=3 << 28, control_raises=False):
        from v9.delta import iso_mac as M, isolation as I
        calls = []

        def fake(kind, data, params, **kw):
            calls.append(kind); jid = f"job{len(calls)}"; sha = hashlib.sha256(data).hexdigest(); pv = kw.get("parser") or "p" * 64
            if kind == "probe":
                doc = {"schema": I.SCHEMA_RESULT, "job_id": jid, "kind": "probe", "input_sha256": sha, "parser": pv, "result": obs}
                return {"rc": 0, "status": "OK", "stdout": json.dumps(doc).encode(), "stderr": b"", "seconds": 0.1, "job_id": jid, "input_sha256": sha, "leftover": False, "scratch_removed": True, "parser": pv}
            if kind == "control":
                if control_raises:
                    raise OSError("fake: the control job could not be started")
                return {"rc": -9, "status": mem, "stdout": b"", "stderr": b"", "seconds": 0.3, "job_id": jid, "input_sha256": sha, "leftover": False, "scratch_removed": True, "peak_footprint": peak, "parser": pv}
            doc = {"schema": I.SCHEMA_RESULT, "job_id": jid, "kind": kind, "input_sha256": sha, "parser": pv, "result": M.VALID_EXPECTED}
            return {"rc": 0, "status": "OK", "stdout": json.dumps(doc).encode(), "stderr": b"", "seconds": 0.1, "job_id": jid, "input_sha256": sha, "leftover": False, "scratch_removed": True, "parser": pv}
        base = {"broker": I.BROKER, "available": False, "platform": "Darwin FAKE", "checked_at": "2026-12-20T00:00:00Z", "policy_identity": None}
        with mock.patch.object(M, "confined", side_effect=fake), mock.patch.object(M, "footprint", return_value=123), \
             mock.patch.object(M, "sandbox_tool_state", return_value={"tool": M.SANDBOX_EXEC, "present": True, "deprecated_by_apple": True}), \
             mock.patch.object(M, "policy_identity", return_value="f" * 64), \
             mock.patch.object(M.os.path, "isfile", side_effect=lambda p: True if p == M.EXEC_PROBE_TARGET else os.path.exists(p) and not os.path.isdir(p)):
            return M.probe(dict(base)), calls

    def test_sentinel_with_watchdog_stop_admits(self):
        rec, calls = self._run(_mac_obs())
        self.assertTrue(rec["available"], rec.get("reason")); self.assertIn("control", calls)

    def test_sentinel_without_watchdog_stop_refuses(self):
        for st in ("OK", "WATCHDOG_UNAVAILABLE", "WALL_TIME_EXCEEDED", "BROKER_ERROR"):
            rec, _ = self._run(_mac_obs(), mem=st)
            self.assertFalse(rec["available"], st); self.assertIn("memory limit (watchdog)", rec["failed_requirements"])

    def test_control_job_that_cannot_start_refuses(self):
        rec, _ = self._run(_mac_obs(), control_raises=True)
        self.assertFalse(rec["available"]); self.assertIn("probe error", rec["reason"])

    def test_allocate_entry_is_not_a_required_denial_on_macos(self):
        from v9.delta import iso_mac as M, isolation as I
        self.assertNotIn("allocate_2GiB", M.REQUIRED); self.assertIn("allocate_2GiB", I.REQUIRED)     # Linux still requires the in-worker refusal


# ------------------------------------------------------------------------------------------------ M2-PROCTIME
# Darwin sys/proc_info.h struct proc_bsdinfo, by hand: 12 x uint32 (flags, status, xstatus, pid, ppid, uid, gid, ruid, rgid, svuid, svgid, rfu_1)
# = bytes 0..47; pbi_comm[16] 48..63; pbi_name[32] 64..95; 6 x uint32 (nfiles, pgid, pjobc, e_tdev, e_tpgid, nice) 96..119;
# uint64 pbi_start_tvsec at 120; uint64 pbi_start_tvusec at 128; size 136.
BSDINFO_SIZE = 136


def _bsdinfo(pid, status=2, sec=1734567890, usec=42):
    b = bytearray(BSDINFO_SIZE)
    struct.pack_into("<I", b, 4, status); struct.pack_into("<I", b, 12, pid)
    b[48:48 + 6] = b"python"
    struct.pack_into("<Q", b, 120, sec); struct.pack_into("<Q", b, 128, usec)
    return bytes(b)


class _FakeLib:
    """FAKE /usr/lib/libproc.dylib: proc_pidinfo copies a prepared record (or returns a chosen size)."""

    def __init__(self, record=None, ret=None, raise_on_call=None):
        self.record, self.ret, self.raise_on_call, self.calls = record, ret, raise_on_call, []
        lib = self

        class F:
            argtypes = None; restype = None

            def __call__(self, pid, flavor, arg, buf, size):
                lib.calls.append((pid, flavor, arg, size))
                if lib.raise_on_call:
                    raise lib.raise_on_call
                if lib.record is not None:
                    ctypes.memmove(buf, lib.record, min(size, len(lib.record)))
                return lib.ret if lib.ret is not None else size
        self.proc_pidinfo = F()


class M2DarwinStartTime(unittest.TestCase):
    def _call(self, pid, lib=None, cdll_exc=None):
        from v9.delta import operations as O
        seen = []

        def cdll(path, *a, **k):
            seen.append(path)
            if cdll_exc:
                raise cdll_exc
            return lib
        with mock.patch("ctypes.CDLL", side_effect=cdll):
            v = O._darwin_start_time(pid)
        return v, seen

    def test_layout_and_value(self):
        lib = _FakeLib(_bsdinfo(4321, status=2, sec=1734567890, usec=42))
        v, seen = self._call(4321, lib)
        self.assertEqual(v, "darwin:1734567890.000042")
        self.assertEqual(seen, ["/usr/lib/libproc.dylib"])
        self.assertEqual(lib.calls, [(4321, 3, 0, BSDINFO_SIZE)])                     # PROC_PIDTBSDINFO = 3; buffer = sizeof(struct proc_bsdinfo)

    def test_microseconds_are_zero_padded_to_six_digits(self):
        v, _ = self._call(7, _FakeLib(_bsdinfo(7, sec=5, usec=999999)))
        self.assertEqual(v, "darwin:5.999999")
        v, _ = self._call(7, _FakeLib(_bsdinfo(7, sec=5, usec=0)))
        self.assertEqual(v, "darwin:5.000000")

    def test_unverifiable_identities_are_none(self):
        cases = {
            "pid mismatch": (100, _FakeLib(_bsdinfo(101))),
            "zombie status 5": (100, _FakeLib(_bsdinfo(100, status=5))),
            "micros >= 1e6": (100, _FakeLib(_bsdinfo(100, usec=1_000_000))),
            "zero seconds": (100, _FakeLib(_bsdinfo(100, sec=0))),
            "short return": (100, _FakeLib(_bsdinfo(100), ret=BSDINFO_SIZE - 8)),
            "error return": (100, _FakeLib(_bsdinfo(100), ret=0)),
            "negative return": (100, _FakeLib(_bsdinfo(100), ret=-1)),
            "call raises OSError": (100, _FakeLib(raise_on_call=OSError("fake"))),
        }
        for why, (pid, lib) in cases.items():
            self.assertIsNone(self._call(pid, lib)[0], why)
        self.assertIsNone(self._call(100, cdll_exc=OSError("fake: no libproc"))[0])
        for bad in (0, -1, 2 ** 31, True, "100", 1.0, None):
            self.assertIsNone(self._call(bad, _FakeLib(_bsdinfo(100)))[0], repr(bad))

    def test_start_time_dispatch_on_uname(self):
        from v9.delta import operations as O
        u = os.uname()
        dar = os.uname_result(("Darwin", u.nodename, "25.5.0", "v", "arm64"))
        with mock.patch.object(O.os, "uname", return_value=dar), mock.patch.object(O, "_darwin_start_time", return_value="darwin:9.000001") as f, \
             mock.patch.object(O.pathlib.Path, "read_text", side_effect=AssertionError("/proc must not be read on Darwin")):
            self.assertEqual(O._start_time(1234), "darwin:9.000001")
        f.assert_called_once_with(1234)
        if sys.platform == "linux":                                                         # Linux unchanged: /proc field 22, no libproc
            with mock.patch.object(O, "_darwin_start_time", side_effect=AssertionError("libproc must not be used on Linux")):
                st = O._start_time(os.getpid())
            raw = pathlib.Path(f"/proc/{os.getpid()}/stat").read_text()
            self.assertEqual(st, raw[raw.rindex(")") + 2:].split()[19]); self.assertTrue(st.isdigit())


class M2OperationLogOnDarwin(unittest.TestCase):
    """The operation log with uname = Darwin and a FAKE libproc: a live op is RUNNING and cancellable only when its identity verifies;
    an unknown identity (None) is INTERRUPTED and never signalled; a reused pid (other start time) is never signalled."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="r0350wa-ops-"); self.root = pathlib.Path(self.tmp.name)
        u = os.uname(); self.dar = os.uname_result(("Darwin", u.nodename, "25.5.0", "v", "arm64"))

    def tearDown(self):
        self.tmp.cleanup()

    def _with(self, start_for):
        from v9.delta import operations as O
        return mock.patch.object(O.os, "uname", return_value=self.dar), mock.patch.object(O, "_darwin_start_time", side_effect=start_for)

    def test_unknown_identity_is_never_running_or_cancellable(self):
        from v9.delta import operations as O
        from v9.delta.contracts import DeltaRefusal
        a, b = self._with(lambda pid: None)
        with a, b, mock.patch.object(O.os, "kill", side_effect=AssertionError("nothing may be signalled")):
            log = O.OperationLog(self.root); op = log.start("DRAFT_COMPUTATION", {"x": 1})
            rec = [r for r in log.records() if r["event"] == "STARTED"][0]
            self.assertIsNone(rec["process"]["start_time"])
            self.assertFalse(O.is_same_process(rec["process"]))
            self.assertEqual(log.state(op)["state"], "INTERRUPTED")
            with self.assertRaises(DeltaRefusal) as cm:
                log.cancel(op)
            self.assertEqual(cm.exception.code, "OPERATION_NOT_RUNNING")

    def test_verified_identity_runs_and_reused_pid_is_refused(self):
        from v9.delta import operations as O
        from v9.delta.contracts import DeltaRefusal
        cur = {"v": "darwin:100.000001"}
        a, b = self._with(lambda pid: cur["v"])
        with a, b:
            log = O.OperationLog(self.root); op = log.start("DRAFT_COMPUTATION", {"x": 2})
            self.assertEqual(log.state(op)["state"], "RUNNING")
            cur["v"] = "darwin:200.000001"                                                 # same pid, another process (reused)
            self.assertEqual(log.state(op)["state"], "INTERRUPTED")
            with mock.patch.object(O.os, "kill", side_effect=AssertionError("nothing may be signalled")), self.assertRaises(DeltaRefusal):
                log.cancel(op)
            cur["v"] = None                                                                 # the process is gone / unreadable
            self.assertEqual(log.state(op)["state"], "INTERRUPTED")
            self.assertEqual(log.reconcile(), 1); self.assertEqual(log.state(op)["state"], "INTERRUPTED")

    def test_identity_record_with_missing_start_time_from_another_host_is_refused(self):
        from v9.delta import operations as O
        a, b = self._with(lambda pid: "darwin:1.000000")
        with a, b:
            self.assertFalse(O.is_same_process({"pid": os.getpid(), "start_time": "darwin:1.000000", "host": "another-host"}))
            self.assertFalse(O.is_same_process({"pid": os.getpid(), "start_time": None, "host": os.uname().nodename}))
            self.assertTrue(O.is_same_process({"pid": os.getpid(), "start_time": "darwin:1.000000", "host": os.uname().nodename}))


if __name__ == "__main__":
    unittest.main()
