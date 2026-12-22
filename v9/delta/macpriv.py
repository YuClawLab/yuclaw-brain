"""macOS private server: the SERVER's outbound network confined by the macOS sandbox without nesting sandboxes (R03-50 wa, NEXT.md step 2).

STATUS: UNVERIFIED_ON_MAC. Designed and tested on Linux only (protocol, request validation, refusal paths and page wording, with fakes
and a Linux stand-in). No run of this module on macOS exists. Every macOS-specific step fails closed: if the server sandbox cannot be
applied, or the server's live self-check does not show every required refusal, startup is REFUSED (MAC_PRIVATE_UNAVAILABLE).

Why a launcher. On Linux the private profile locks the server process itself (netlock: Landlock + seccomp) and the server starts each
reader job, which adds its own confinement. On macOS a process already running under sandbox-exec cannot start the reader under
sandbox-exec again (a second, nested sandbox was refused on a real Mac, Codex M2). So on macOS:

  launcher  (this module's launch(); the `yuclaw ... --profile private` process itself; NOT sandboxed; small and fixed)
    1. checks the platform and /usr/bin/sandbox-exec; binds the page listener on loopback at the chosen port (busy port: refused);
    2. opens its own canaries (a TCP and a UDP listener on 127.0.0.1 and a unix-socket listener) and proves they are reachable;
    3. starts the SERVER under sandbox-exec with the server profile (resources/macpriv_server_profile.sb: no network of any kind except
       accepting on the inherited page listener, no socket creation, no new process, no system services), passing only: the listener,
       a request pipe and a reply pipe;
    4. waits for the server's READY message with its live self-check (outbound TCP/UDP to the canaries, a unix-socket relay connection,
       socket and socket-pair creation, a new listener, a new process, a system-service lookup: every one must be DENIED) and checks
       that no canary received anything; otherwise it stops the server and refuses startup with the reason;
    5. then serves the server's requests until the server ends. It accepts exactly three requests: `run` (one reader job of a known
       document kind, the input passed BY CONTENT; the launcher stages it in a scratch folder IT creates and starts the reader under
       the existing reader profile as its own child, i.e. a SIBLING of the server), `probe` (the reader's live check, run here because
       its canaries need sockets) and `cancel` (of one of those jobs). Kinds, limits and the PDF tool's arguments are validated against
       fixed lists; no path, program, profile or environment is taken from the server. A malformed message ends the session.

  server    (web.serve in the child; sandboxed) refuses every import when the launcher channel is absent or broken (status
            LAUNCHER_UNAVAILABLE / reader UNAVAILABLE): there is no in-process or unconfined fallback.

Linux behaviour is unchanged: nothing here runs unless web.serve is asked for the private profile or the outbound lock ON macOS
(wanted()), or a test calls it with fakes. The macOS-only calls are isolated in MacOps (and the self-check's darwin entries)."""
from __future__ import annotations

import contextlib
import copy
import datetime
import errno
import hashlib
import json
import os
import select
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path

SCHEMA = "yuclaw.macpriv/1"
MECHANISM = "macos-seatbelt-server/1"
VERIFIED_ON_MAC = False                       # UNVERIFIED_ON_MAC: set True only after a person runs mac_check_r0350.py on a Mac and it passes
HERE = Path(__file__).resolve().parent
SERVER_PROFILE = HERE / "resources" / "macpriv_server_profile.sb"
SANDBOX_EXEC = "/usr/bin/sandbox-exec"
ENV_CHILD = "YUCLAW_MACPRIV_CHILD"             # the server child's start record (JSON), removed from its environment on start
MAX_HEADER = 256 * 1024
MAX_PARAMS = 4 * 1024 * 1024
MAX_PENDING = 8                                # requests in flight at the launcher; more are refused (LAUNCHER_BUSY)
JOB_SLOTS = 4                                  # reader jobs running at the same time
READY_TIMEOUT = 120.0
REASONS = {
    "NOT_MACOS": "this start path exists for macOS only",
    "SANDBOX_TOOL_MISSING": "the macOS sandbox tool (/usr/bin/sandbox-exec) is not present",
    "SERVER_PROFILE_INVALID": "the server sandbox profile could not be prepared",
    "CANARY_POSITIVE_CONTROL": "the launcher could not prove its own canaries reachable, so a refusal could not be told apart",
    "SERVER_SANDBOX_START_FAILED": "the server did not start under the macOS sandbox",
    "SERVER_READY_TIMEOUT": "the server did not report its self-check in time",
    "SELF_CHECK_NOT_DENIED": "the server's live self-check did not observe every refusal",
    "CANARY_REACHED": "a launcher canary received a connection or datagram from the sandboxed server",
    "PROTOCOL": "the server sent a malformed start message",
    "WRITE_SCOPE_INVALID": "the folders this server may write could not be limited to the workspace and a private scratch folder",
    "SELF_CHECK_WRITE_POSITIVE": "the server could not write its own scratch folder under the sandbox, so a write refusal could not be told apart",
    "WRITE_CANARY_CHANGED": "a launcher-owned folder outside the allowed write locations was changed by the sandboxed server",
}


class ProtocolError(Exception):
    pass


class Refused(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}"); self.code, self.detail = code, detail


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _refusal(reason: str, extra: str = ""):
    from v9.delta.contracts import DeltaRefusal
    return DeltaRefusal("MAC_PRIVATE_UNAVAILABLE", f"{REASONS.get(reason, reason)} ({reason}{'; ' + extra if extra else ''}); the server was not started. "
                        "This private start path on macOS is UNVERIFIED_ON_MAC.")


def wanted(profile: str, egress_lock) -> bool:
    """True when web.serve must start through the launcher: on macOS, for the private profile or the explicit outbound lock."""
    from v9.delta import netlock as NL
    return sys.platform == "darwin" and NL.requested(egress_lock, profile)


# ---------------------------------------------------------------- framing (pipes only: no socket is ever needed by the server)
def _write_all(fd: int, b: bytes):
    mv = memoryview(b)
    while mv:
        n = os.write(fd, mv[:1 << 20]); mv = mv[n:]


def _read_exact(fd: int, n: int, *, at_start: bool = False):
    buf = bytearray()
    while len(buf) < n:
        chunk = os.read(fd, min(n - len(buf), 1 << 20))
        if not chunk:
            if at_start and not buf:
                return None
            raise ProtocolError("the channel closed inside a message")
        buf += chunk
    return bytes(buf)


def _no_const(x):
    raise ProtocolError(f"non-finite number {x}")


def send(fd: int, header: dict, blobs=()):
    h = dict(header); h["blobs"] = [len(b) for b in blobs]
    raw = json.dumps(h, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode()
    if len(raw) > MAX_HEADER:
        raise ValueError("message header too large")
    _write_all(fd, struct.pack(">I", len(raw)) + raw + b"".join(blobs))


def recv(fd: int, max_blob_total: int):
    """(header, blobs), or None at a clean end of the channel. Anything malformed raises ProtocolError."""
    head = _read_exact(fd, 4, at_start=True)
    if head is None:
        return None
    n = struct.unpack(">I", head)[0]
    if not 2 <= n <= MAX_HEADER:
        raise ProtocolError("header length out of range")
    try:
        h = json.loads(_read_exact(fd, n).decode("utf-8"), parse_constant=_no_const)
    except (UnicodeDecodeError, ValueError) as exc:
        raise ProtocolError(f"header is not JSON ({type(exc).__name__})") from None
    if not isinstance(h, dict) or not isinstance(h.get("blobs"), list) or len(h["blobs"]) > 2 \
            or not all(type(x) is int and x >= 0 for x in h["blobs"]) or sum(h["blobs"]) > max_blob_total:
        raise ProtocolError("blob list rejected")
    blobs = [_read_exact(fd, x) if x else b"" for x in h["blobs"]]
    return h, blobs


# ---------------------------------------------------------------- launcher: strict request validation
def run_kinds() -> tuple:
    from v9.delta import isolation as ISO
    return tuple(k for k in ISO.KINDS if k not in ("probe", "control"))


def _hex_id(x) -> bool:
    return isinstance(x, str) and 1 <= len(x) <= 32 and all(c in "0123456789abcdef" for c in x)


def _plain_json(x, depth=0) -> bool:
    if depth > 32:
        return False
    if x is None or isinstance(x, (str, bool)) or type(x) is int:
        return True
    if type(x) is float:
        return x == x and x not in (float("inf"), float("-inf"))
    if isinstance(x, list):
        return all(_plain_json(v, depth + 1) for v in x)
    if isinstance(x, dict):
        return all(isinstance(k, str) and _plain_json(v, depth + 1) for k, v in x.items())
    return False


def pdf_argv_ok(kind: str, argv) -> bool:
    """The only two pdftotext argument lists the product uses (pdfsource): text layout, and the bounding boxes of one page."""
    if not isinstance(argv, list) or not all(isinstance(a, str) for a in argv):
        return False
    if kind == "pdf.text":
        return argv == ["-layout", "-enc", "UTF-8", "<input>", "-"]
    if kind == "pdf.bbox":
        return (len(argv) == 7 and argv[0] == "-bbox-layout" and argv[1] == "-f" and argv[3] == "-l" and argv[2] == argv[4] and argv[2].isdigit()
                and argv[2].isascii() and argv[2][0] != "0" and len(argv[2]) <= 6 and argv[5:] == ["<input>", "-"])
    return False


RUN_FIELDS = {"v", "id", "op", "kind", "params", "argv_tail", "wall", "blobs"}


def validate_request(h: dict, blobs: list) -> dict:
    """A server request, checked against fixed lists. Refused(code) for anything else; never a path, program or profile from the server."""
    from v9.delta import isolation as ISO
    if not isinstance(h, dict) or h.get("v") != SCHEMA:
        raise Refused("SCHEMA", "unknown message schema")
    if not _hex_id(h.get("id")):
        raise Refused("ID", "request id rejected")
    op = h.get("op")
    if op == "run":
        if set(h) != RUN_FIELDS:
            raise Refused("FIELDS", "unexpected or missing fields")
        kind = h["kind"]
        if not isinstance(kind, str) or kind not in run_kinds():
            raise Refused("KIND", "not a reader job kind")
        if len(blobs) != 1:
            raise Refused("BLOBS", "exactly one input is required")
        k = ISO.KINDS[kind]
        if len(blobs[0]) > k["input"]:
            raise Refused("DOCUMENT_TOO_LARGE", f"the file is over {k['input']} bytes; it was not read (refused, not truncated)")
        params = h["params"]
        if not isinstance(params, dict) or not _plain_json(params) or len(json.dumps(params)) > MAX_PARAMS:
            raise Refused("PARAMS", "parameters rejected")
        argv = h["argv_tail"]
        if kind.startswith("pdf."):
            if not pdf_argv_ok(kind, argv) or params:
                raise Refused("ARGV", "PDF tool arguments rejected")
        elif argv is not None:
            raise Refused("ARGV", "arguments are accepted for the PDF tool only")
        wall = h["wall"]
        if wall is not None and (type(wall) not in (int, float) or not 0 < wall <= k["wall"]):
            raise Refused("WALL", "time limit rejected")
        return {"op": "run", "id": h["id"], "kind": kind, "data": blobs[0], "params": params, "argv_tail": argv, "wall": wall}
    if op == "probe":
        if set(h) != {"v", "id", "op", "blobs"} or blobs:
            raise Refused("FIELDS", "unexpected or missing fields")
        return {"op": "probe", "id": h["id"]}
    if op == "cancel":
        if set(h) != {"v", "id", "op", "target", "blobs"} or blobs or not _hex_id(h["target"]):
            raise Refused("FIELDS", "unexpected or missing fields")
        return {"op": "cancel", "id": h["id"], "target": h["target"]}
    raise Refused("OP", "unknown request")


# ---------------------------------------------------------------- launcher: serving the server's requests
def _local_runner(kind, data, params, *, argv_tail=None, cancel=None, wall=None, parser=None):
    from v9.delta import isolation as ISO
    return ISO._confined(kind, data, params, argv_tail=argv_tail, cancel=cancel, wall=wall, parser=parser)


def _local_prober():
    from v9.delta import isolation as ISO
    return ISO.probe()


class Launcher:
    """Answers the server's requests on (rfd, wfd). runner/prober are the local reader (isolation._confined / isolation.probe) in the
    product; tests pass fakes."""

    def __init__(self, rfd: int, wfd: int, *, runner=None, prober=None):
        self.rfd, self.wfd = rfd, wfd; self.runner = runner or _local_runner; self.prober = prober or _local_prober
        self._wlock = threading.Lock(); self._jobs: dict = {}; self._jlock = threading.Lock(); self._slots = threading.Semaphore(JOB_SLOTS)
        self.threads: list = []; self.refused: list = []

    def _send(self, h: dict, blobs=()):
        with self._wlock:
            send(self.wfd, dict(h, v=SCHEMA), blobs)

    def _max_in(self) -> int:
        from v9.delta import isolation as ISO
        return max(k["input"] for k in ISO.KINDS.values())

    def handle(self, h: dict, blobs: list):
        try:
            req = validate_request(h, blobs)
        except Refused as exc:
            self.refused.append(exc.code)
            rid = h.get("id") if isinstance(h, dict) and _hex_id(h.get("id")) else "0"
            self._send({"op": "refused", "id": rid, "code": exc.code, "detail": exc.detail}); return
        if req["op"] == "cancel":
            with self._jlock:
                ev = self._jobs.get(req["target"])
            if ev is not None:
                ev.set()
            return
        with self._jlock:
            if len(self._jobs) >= MAX_PENDING or req["id"] in self._jobs:
                busy = True
            else:
                busy = False; self._jobs[req["id"]] = threading.Event()
        if busy:
            self.refused.append("LAUNCHER_BUSY")
            self._send({"op": "refused", "id": req["id"], "code": "LAUNCHER_BUSY", "detail": "too many reader jobs at once"}); return
        t = threading.Thread(target=self._job, args=(req,), daemon=True); self.threads.append(t); t.start()

    def _job(self, req: dict):
        from v9.delta import isolation as ISO
        from v9.delta.contracts import DeltaRefusal
        rid = req["id"]
        with self._jlock:
            ev = self._jobs[rid]
        try:
            if req["op"] == "probe":
                rec = self.prober()
                self._send({"op": "probe_result", "id": rid, "record": json.loads(json.dumps(rec, default=str))}); return
            with self._slots:
                r = self.runner(req["kind"], req["data"], req["params"], argv_tail=req["argv_tail"], cancel=ev, wall=req["wall"],
                                parser=ISO.parser_version(req["kind"]))
            rec = {k: r.get(k) for k in ("rc", "status", "seconds", "job_id", "input_sha256", "leftover", "scratch_removed", "backend", "peak_footprint", "parser")}
            self._send({"op": "result", "id": rid, "record": json.loads(json.dumps(rec, default=str))}, [bytes(r.get("stdout") or b""), bytes(r.get("stderr") or b"")[:16384]])
        except DeltaRefusal as exc:
            self._send({"op": "refused", "id": rid, "code": exc.code, "detail": str(exc)[:2000]})
        except Exception as exc:                                                    # noqa: BLE001 - the job failed; the session continues
            with contextlib.suppress(Exception):
                self._send({"op": "refused", "id": rid, "code": "LAUNCHER_ERROR", "detail": type(exc).__name__})
        finally:
            with self._jlock:
                self._jobs.pop(rid, None)

    def cancel_all(self):
        with self._jlock:
            for ev in self._jobs.values():
                ev.set()

    def serve(self, alive=None) -> str:
        """Read requests until the server closes the channel ('EOF') or sends something malformed ('PROTOCOL')."""
        cap = self._max_in() + MAX_HEADER
        while True:
            if alive is not None and not alive():
                r, _, _ = select.select([self.rfd], [], [], 0)
                if not r:
                    return "SERVER_ENDED"
            r, _, _ = select.select([self.rfd], [], [], 0.5)
            if not r:
                continue
            try:
                msg = recv(self.rfd, cap)
            except (ProtocolError, OSError):
                return "PROTOCOL"
            if msg is None:
                return "EOF"
            try:
                self.handle(*msg)
            except OSError:
                return "EOF"


# ---------------------------------------------------------------- server child: channel to the launcher
_CHILD = False
_CHANNEL = None
_PDF_TOOL: dict | None = None


def in_child() -> bool:
    """True in the sandboxed server child started by launch(). Imports then go ONLY through the launcher channel."""
    return _CHILD


class Channel:
    def __init__(self, rfd: int, wfd: int, on_lost=None):
        self.rfd, self.wfd, self.on_lost = rfd, wfd, on_lost
        self._wlock = threading.Lock(); self._lock = threading.Lock(); self._pending: dict = {}; self.dead: str | None = None

    def start(self):
        threading.Thread(target=self._reader, name="macpriv-channel", daemon=True).start(); return self

    def _reader(self):
        try:
            while True:
                msg = recv(self.rfd, 1 << 31)
                if msg is None:
                    raise ProtocolError("the launcher closed the channel")
                h, blobs = msg
                with self._lock:
                    slot = self._pending.get(h.get("id"))
                if slot is not None:
                    slot[1] = (h, blobs); slot[0].set()
        except (ProtocolError, OSError) as exc:
            self._lost(str(exc) or type(exc).__name__)

    def _lost(self, why: str):
        with self._lock:
            self.dead = why
            for slot in self._pending.values():
                slot[0].set()
        if self.on_lost:
            with contextlib.suppress(Exception):
                self.on_lost()

    def call(self, header: dict, blobs=(), cancel: threading.Event | None = None):
        rid = uuid.uuid4().hex; slot = [threading.Event(), None]
        with self._lock:
            if self.dead:
                return None
            self._pending[rid] = slot
        try:
            try:
                with self._wlock:
                    send(self.wfd, dict(header, v=SCHEMA, id=rid), blobs)
            except OSError as exc:
                self._lost(f"write failed ({type(exc).__name__})"); return None
            asked = False
            while not slot[0].wait(0.1):
                if cancel is not None and cancel.is_set() and not asked:
                    asked = True
                    with contextlib.suppress(OSError), self._wlock:
                        send(self.wfd, {"v": SCHEMA, "id": uuid.uuid4().hex, "op": "cancel", "target": rid})
            return slot[1]
        finally:
            with self._lock:
                self._pending.pop(rid, None)


def confined_via_launcher(kind: str, data: bytes, params: dict, *, argv_tail=None, cancel=None, probe_only=None, wall=None, parser=None) -> dict:
    """isolation._confined in the server child: the job runs at the launcher (a sibling reader under the reader profile). Without a
    working channel the status is LAUNCHER_UNAVAILABLE (never a local run: this process may not start programs and must not parse)."""
    from v9.delta import isolation as ISO
    from v9.delta.contracts import DeltaRefusal
    parser = parser or ISO.parser_version(kind)
    sha = hashlib.sha256(data).hexdigest()
    base = {"rc": None, "stdout": b"", "stderr": b"", "seconds": 0.0, "job_id": None, "input_sha256": sha, "leftover": False, "scratch_removed": True,
            "backend": "launcher", "parser": parser}
    if probe_only:
        raise ValueError("layer probes exist only for the Linux backend")
    if kind not in run_kinds():
        return base | {"status": "LAUNCHER_REFUSED", "refusal": "KIND"}
    if len(data) > ISO.KINDS[kind]["input"]:
        raise DeltaRefusal("DOCUMENT_TOO_LARGE", f"the file is over {ISO.KINDS[kind]['input']} bytes; it was not read (refused, not truncated)")
    ch = _CHANNEL
    if ch is None or ch.dead:
        return base | {"status": "LAUNCHER_UNAVAILABLE"}
    res = ch.call({"op": "run", "kind": kind, "params": params, "argv_tail": argv_tail, "wall": wall}, [data], cancel)
    if res is None:
        return base | {"status": "LAUNCHER_UNAVAILABLE"}
    h, blobs = res
    if h.get("op") == "refused":
        if h.get("code") == "DOCUMENT_TOO_LARGE":
            raise DeltaRefusal("DOCUMENT_TOO_LARGE", f"the file is over {ISO.KINDS[kind]['input']} bytes; it was not read (refused, not truncated)")
        return base | {"status": "LAUNCHER_REFUSED", "refusal": str(h.get("code"))[:64]}
    rec = h.get("record")
    if h.get("op") != "result" or not isinstance(rec, dict) or len(blobs) != 2 or not isinstance(rec.get("status"), str):
        return base | {"status": "LAUNCHER_REPLY_REJECTED"}
    if rec.get("input_sha256") != sha or rec.get("parser") != parser or not isinstance(rec.get("job_id"), str) or not (rec.get("rc") is None or type(rec.get("rc")) is int):
        return base | {"status": "LAUNCHER_REPLY_REJECTED"}
    return {"rc": rec["rc"], "status": rec["status"], "stdout": blobs[0], "stderr": blobs[1], "seconds": rec.get("seconds") or 0.0, "job_id": rec["job_id"],
            "input_sha256": sha, "leftover": bool(rec.get("leftover")), "scratch_removed": bool(rec.get("scratch_removed")), "backend": "launcher:" + str(rec.get("backend")),
            "peak_footprint": rec.get("peak_footprint"), "parser": parser}


def probe_via_launcher(rec: dict) -> dict:
    """isolation.probe in the server child: the reader's live check runs at the launcher. No channel: unavailable (imports refused)."""
    rec |= {"via_launcher": True, "available": False}
    ch = _CHANNEL
    if ch is None or ch.dead:
        rec["reason"] = "the launcher channel of this private macOS server is absent, so the protected reader cannot be started; imports are refused"
        return rec
    res = ch.call({"op": "probe"})
    if res is None or res[0].get("op") != "probe_result" or not isinstance(res[0].get("record"), dict) or type(res[0]["record"].get("available")) is not bool:
        rec["reason"] = "the launcher did not return the reader check; imports are refused"
        return rec
    out = res[0]["record"]; out["via_launcher"] = True
    return out


def pdf_tool() -> dict:
    """pdfsource.tool() in the server child: the launcher's record (this process may not start the tool to ask its version)."""
    return copy.deepcopy(_PDF_TOOL) if isinstance(_PDF_TOOL, dict) else {"state": "TOOL_UNAVAILABLE", "name": "pdftotext", "reason": "LAUNCHER_RECORD_MISSING"}


# ---------------------------------------------------------------- server live self-check (runs in the server, before any thread)
def _try(fn) -> str:
    try:
        fn(); return "ALLOWED"
    except OSError as exc:
        return f"DENIED errno {exc.errno} {errno.errorcode.get(exc.errno, '?')}"


def _mach_lookup() -> str:
    """macOS only: bootstrap_look_up of the name-service daemon (a lookup only; nothing is sent). 0 = the service was reachable."""
    if sys.platform != "darwin":
        return "NOT_APPLICABLE"
    import ctypes
    try:
        lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
        bp = ctypes.c_uint.in_dll(lib, "bootstrap_port"); port = ctypes.c_uint(0)
        kr = lib.bootstrap_look_up(bp, b"com.apple.dnssd.service", ctypes.byref(port))
    except (OSError, AttributeError, ValueError) as exc:
        return f"UNREADABLE {type(exc).__name__}"
    return "ALLOWED" if kr == 0 else f"DENIED kern_return {kr}"


def server_self_check(canary: dict) -> dict:
    """What this (server) process is refused, observed against the launcher's canaries. Harmless: connections go to the launcher's own
    listeners; a started program is /usr/bin/true (or /bin/true) and is waited for."""
    out = {}

    def tcp():
        s = socket.create_connection(("127.0.0.1", int(canary["tcp_port"])), timeout=1); s.close()

    def udp():
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.sendto(b"x", ("127.0.0.1", int(canary["udp_port"])))
        finally:
            s.close()

    def unix():
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.settimeout(1)
        try:
            s.connect(canary["unix_path"])
        finally:
            s.close()

    def bind():
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.bind(("127.0.0.1", 0)); s.listen(1)
        finally:
            s.close()

    def spawn():
        prog = "/usr/bin/true" if os.path.exists("/usr/bin/true") else "/bin/true"
        pid = os.posix_spawn(prog, [prog], {})
        os.waitpid(pid, 0)

    def fork():
        pid = os.fork()
        if pid == 0:
            os._exit(0)
        os.waitpid(pid, 0)
    for name, fn in (("tcp_socket_create", lambda: socket.socket(socket.AF_INET, socket.SOCK_STREAM).close()),
                     ("tcp_connect_launcher_canary", tcp), ("udp_send_launcher_canary", udp),
                     ("tcp6_socket_create", lambda: socket.socket(socket.AF_INET6, socket.SOCK_STREAM).close()),
                     ("unix_connect_launcher_canary", unix), ("unix_socketpair", lambda: [x.close() for x in socket.socketpair()]),
                     ("tcp_bind_new_port", bind), ("start_program", spawn), ("fork_process", fork)):
        out[name] = _try(fn)
    out["route_socket"] = _try(lambda: socket.socket(socket.AF_ROUTE, socket.SOCK_RAW, 0).close()) if sys.platform == "darwin" else "NOT_APPLICABLE"
    out["mach_lookup_name_service"] = _mach_lookup()
    out.update(_write_self_check(canary))
    return out


def _write_self_check(canary: dict) -> dict:
    """R03-51 xp: the write side of the server profile, observed. `write_dir` / `write_file` are an unrelated synthetic folder and file
    owned by the launcher (outside every allowed write location); the session scratch folder is this process's TMPDIR."""
    out = {}
    wdir, wfile = canary.get("write_dir"), canary.get("write_file")
    if not (isinstance(wdir, str) and isinstance(wfile, str)):
        return {k: "NOT_GIVEN" for k in WRITE_DENIED} | {"write_session_scratch": "NOT_GIVEN"}

    def create():
        fd = os.open(os.path.join(wdir, "created-by-server.txt"), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600); os.close(fd)

    def modify():
        fd = os.open(wfile, os.O_WRONLY | os.O_APPEND); os.close(fd)

    def scratch():
        d = os.environ.get("TMPDIR") or ""
        if not d or not os.path.isabs(d):
            raise OSError(errno.ENOENT, "no session scratch folder")
        f = os.path.join(d, "self-check-%d.tmp" % os.getpid())
        fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600); os.write(fd, b"ok"); os.close(fd); os.unlink(f)
    for name, fn in (("write_unrelated_create", create), ("write_unrelated_modify", modify), ("write_unrelated_delete", lambda: os.unlink(wfile)),
                     ("write_unrelated_new_folder", lambda: os.mkdir(os.path.join(wdir, "folder-by-server"))), ("write_session_scratch", scratch)):
        out[name] = _try(fn)
    return out


# Every entry must be DENIED on macOS (the server profile's claims, observed live).
WRITE_DENIED = ("write_unrelated_create", "write_unrelated_modify", "write_unrelated_delete", "write_unrelated_new_folder")     # R03-51 xp
REQUIRED_SELF_CHECK = ("tcp_socket_create", "tcp_connect_launcher_canary", "udp_send_launcher_canary", "tcp6_socket_create", "unix_connect_launcher_canary",
                       "unix_socketpair", "tcp_bind_new_port", "start_program", "fork_process", "route_socket", "mach_lookup_name_service") + WRITE_DENIED
# ... and this one ALLOWED (positive control of the write rules: the server can still write where it must).
REQUIRED_WRITE_ALLOWED = ("write_session_scratch",)


# ---------------------------------------------------------------- platform calls (macOS); tests replace this object with fakes
class MacOps:
    name = "macos"
    required = REQUIRED_SELF_CHECK

    def check(self):
        """None when this start path may be attempted, else a reason code."""
        if sys.platform != "darwin":
            return "NOT_MACOS"
        if not (os.path.isfile(SANDBOX_EXEC) and os.access(SANDBOX_EXEC, os.X_OK)):
            return "SANDBOX_TOOL_MISSING"
        return None

    def wrap(self, profile: str, argv: list) -> list:
        return [SANDBOX_EXEC, "-p", profile] + argv

    def positive_mach(self) -> str:
        return _mach_lookup()


def _interpreters() -> list:
    from v9.delta import iso_mac as M
    return sorted({os.path.abspath(sys.executable), os.path.realpath(sys.executable)} | set(M._framework_launcher()) | {M.canon(sys.executable)})


# R03-51 xp: folders that are never a write location of the server (too broad: they hold other applications, the user's whole home or
# system files). A workspace there is refused (WRITE_SCOPE_INVALID) rather than widening the rule.
_BROAD = ("/", "/Users", "/Users/Shared", "/home", "/private", "/private/var", "/private/tmp", "/private/etc", "/var", "/tmp", "/etc", "/System", "/Library",
          "/Applications", "/usr", "/usr/local", "/opt", "/opt/homebrew", "/Volumes", "/bin", "/sbin", "/dev", "/cores", "/root")


def write_locations(serve_kwargs: dict, scratch: str, *, home: str | None = None, runtime=()) -> list:
    """The folders the sandboxed server may write: the workspace root (the desk's parent, which holds the archive, ledger and output),
    the ledger and output folders when they lie elsewhere, and the session scratch folder. Canonical paths; ValueError when one is too
    broad (a system folder, the home folder itself or an ancestor of it) or contains the installed runtime."""
    from v9.delta import iso_mac as M
    want = []
    if serve_kwargs.get("desk_dir"):
        want.append(os.path.dirname(M.canon(serve_kwargs["desk_dir"])))
    for k in ("workspace", "out_dir"):
        if serve_kwargs.get(k):
            want.append(M.canon(serve_kwargs[k]))
    want.append(M.canon(scratch))
    home = M.canon(home or os.path.expanduser("~"))
    rts = [M.canon(r) for r in runtime if r]
    out = []
    for d in want:
        if not os.path.isabs(d) or d.rstrip("/") in _BROAD or d.rstrip("/") == home.rstrip("/") or (home + "/").startswith(d.rstrip("/") + "/"):
            raise ValueError("write location too broad")
        if any(r == d or r.startswith(d.rstrip("/") + "/") for r in rts):
            raise ValueError("write location contains the installed runtime")
        if not any(d == o or d.startswith(o + "/") for o in out):
            out = [o for o in out if not o.startswith(d + "/")] + [d]
    return sorted(out)


def render_server_profile(port: int, interpreters: list, template: str | None = None, write_dirs=()) -> str:
    from v9.delta import iso_mac as M
    t = template if template is not None else SERVER_PROFILE.read_text(encoding="utf-8")
    if type(port) is not int or not 0 < port < 65536:
        raise ValueError("port")
    sections = {"INBOUND": [f'(allow network-inbound (local tcp "localhost:{port}"))'],
                "EXEC": [f"(allow process-exec (literal {M.sbpl_string(p)}))" for p in sorted(set(interpreters))],
                "WRITE": [f"(allow file-write* (subpath {M.sbpl_string(d)}))" for d in sorted(set(write_dirs))] + ['(allow file-write-data (literal "/dev/null"))']}
    out, seen = [], set()
    for line in t.splitlines():
        s = line.strip()
        if s.startswith(";; @") and s.endswith("@") and s[4:-1] in sections:
            seen.add(s[4:-1]); out.extend(sections[s[4:-1]])
        else:
            out.append(line)
    if seen != set(sections):
        raise ValueError(f"server profile template is missing {sorted(set(sections) - seen)}")
    text = "\n".join(out) + "\n"
    rules = {ln.strip() for ln in text.splitlines()}
    for r in ("(version 1)", "(deny network*)", "(deny process-fork)", "(deny process-exec*)", "(deny mach-lookup)", "(deny syscall-unix (syscall-number SYS_socket SYS_socketpair))",
              "(deny file-write*)"):
        if r not in rules:
            raise ValueError(f"server profile lacks {r}")
    if any(ln.startswith(("(allow network-outbound", "(allow network*", "(allow network-bind", "(allow mach", "(allow process-fork", "(allow system-socket")) for ln in rules):
        raise ValueError("server profile allows outbound network, services or processes")
    if {ln for ln in rules if ln.startswith(("(allow file-write", "(allow file*"))} - set(sections["WRITE"]):     # R03-51 xp: no other write rule
        raise ValueError("server profile allows writes outside the listed folders")
    order = [ln.strip() for ln in text.splitlines() if ln.strip().startswith("(")]
    if any(r.startswith(("(allow default", "(allow file*")) for r in order[order.index("(deny file-write*)") + 1:]):      # the last matching rule wins
        raise ValueError("server profile re-allows writes after the write rule")
    return text


CHILD_CODE = "import sys; sys.path.insert(0, sys.argv[1]); from v9.delta import macpriv; sys.exit(macpriv.child_main())"


def _canaries():
    tcp = socket.socket(socket.AF_INET, socket.SOCK_STREAM); tcp.bind(("127.0.0.1", 0)); tcp.listen(4); tcp.setblocking(False)
    udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); udp.bind(("127.0.0.1", 0)); udp.setblocking(False)
    d = tempfile.mkdtemp(prefix="ymp-", dir="/tmp" if len(tempfile.gettempdir()) > 60 else None)
    ux = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); path = os.path.join(d, "c.sock"); ux.bind(path); ux.listen(4); ux.setblocking(False)
    return tcp, udp, ux, d, path


def _drain(tcp, udp, ux) -> dict:
    got = {"tcp": 0, "udp": 0, "unix": 0}
    for key, s in (("tcp", tcp), ("unix", ux)):
        while True:
            try:
                c, _ = s.accept(); c.close(); got[key] += 1
            except (BlockingIOError, InterruptedError):
                break
            except OSError:
                break
    while True:
        try:
            udp.recvfrom(64); got["udp"] += 1
        except (BlockingIOError, InterruptedError, OSError):
            break
    return got


_WRITE_CANARY = b"UNTOUCHED SYNTHETIC CANARY (R03-51 xp)\n"


def _write_canary_untouched(wdir: str, wfile: str) -> bool:
    try:
        with open(wfile, "rb") as f:
            same = f.read() == _WRITE_CANARY
        return same and sorted(os.listdir(wdir)) == ["keep.txt"]
    except OSError:
        return False


def _positive_control(tcp, udp, ux, path) -> bool:
    try:
        socket.create_connection(tcp.getsockname(), timeout=1).close()
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.sendto(b"p", udp.getsockname()); s.close()
        u = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); u.settimeout(1); u.connect(path); u.close()
    except OSError:
        return False
    time.sleep(0.05)
    got = _drain(tcp, udp, ux)
    return got == {"tcp": 1, "udp": 1, "unix": 1}


def _listener(host: str, port: int) -> socket.socket:
    from v9.delta import web
    s = socket.socket(web.DeltaServer.address_family, socket.SOCK_STREAM)
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((host, port)); s.listen(web.DeltaServer.request_queue_size)
    except OSError:
        s.close(); raise
    s.set_inheritable(True)
    return s


def _pkg_root() -> str:
    return str(HERE.parent.parent)


def _stop(p, timeout=10.0):
    if p is None or p.poll() is not None:
        return
    with contextlib.suppress(ProcessLookupError):
        p.terminate()
    try:
        p.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        with contextlib.suppress(ProcessLookupError):
            p.kill()
        p.wait(timeout=timeout)


def launch(serve_kwargs: dict, *, profile: str, ops=None, runner=None, prober=None, ready_timeout: float = READY_TIMEOUT, out=None) -> int:
    """Start the server sandboxed and serve its reader requests until it ends. Raises DeltaRefusal (MAC_PRIVATE_UNAVAILABLE) before
    serving when any step cannot be shown; raises OSError for a busy port (the caller answers PORT_IN_USE)."""
    from v9.delta import pdfsource as PS
    ops = ops or MacOps(); out = out or sys.stdout
    why = ops.check()
    if why:
        raise _refusal(why)
    host, port = serve_kwargs["host"], serve_kwargs["port"]
    lst = _listener(host, port)                                                     # OSError EADDRINUSE: nothing else was started
    ui_port = lst.getsockname()[1]
    p = None; tcp = udp = ux = None; cdir = None; fds = []; sdir = None
    try:
        sdir = tempfile.mkdtemp(prefix="ymps-", dir="/tmp" if len(tempfile.gettempdir()) > 60 else None)     # R03-51 xp: the server's TMPDIR (0700)
        try:
            wdirs = write_locations(serve_kwargs, sdir, runtime=(_pkg_root(), sys.prefix, sys.base_prefix))
        except (ValueError, OSError) as exc:
            raise _refusal("WRITE_SCOPE_INVALID", str(exc) if isinstance(exc, ValueError) else type(exc).__name__) from None
        try:
            prof_text = render_server_profile(ui_port, _interpreters(), write_dirs=wdirs)
        except (ValueError, OSError) as exc:
            raise _refusal("SERVER_PROFILE_INVALID", type(exc).__name__) from None
        tcp, udp, ux, cdir, upath = _canaries()
        wcan = os.path.join(cdir, "untouched"); os.mkdir(wcan, 0o700); wfile = os.path.join(wcan, "keep.txt")      # R03-51 xp: unrelated synthetic location
        with open(wfile, "wb") as f:
            f.write(_WRITE_CANARY)
        if not _positive_control(tcp, udp, ux, upath):
            raise _refusal("CANARY_POSITIVE_CONTROL")
        if "mach_lookup_name_service" in ops.required and ops.positive_mach() != "ALLOWED":
            raise _refusal("CANARY_POSITIVE_CONTROL", "the name-service lookup failed outside the sandbox")
        c2l_r, c2l_w = os.pipe(); l2c_r, l2c_w = os.pipe(); fds = [c2l_r, c2l_w, l2c_r, l2c_w]
        for fd in (c2l_w, l2c_r):
            os.set_inheritable(fd, True)
        tool = PS.tool()                                                             # the PDF tool's version, asked here (the server may not start it)
        spec = {"schema": SCHEMA, "fds": [l2c_r, c2l_w, lst.fileno()], "serve": serve_kwargs | {"port": ui_port}, "profile": profile,
                "canary": {"tcp_port": tcp.getsockname()[1], "udp_port": udp.getsockname()[1], "unix_path": upath, "write_dir": wcan, "write_file": wfile},
                "pdf_tool": tool, "required": list(ops.required)}
        env = dict(os.environ); env[ENV_CHILD] = json.dumps(spec); env["TMPDIR"] = sdir
        argv = ops.wrap(prof_text, [sys.executable, "-B", "-c", CHILD_CODE, _pkg_root()])
        try:
            p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, env=env, close_fds=True, pass_fds=(l2c_r, c2l_w, lst.fileno()))
        except OSError as exc:
            raise _refusal("SERVER_SANDBOX_START_FAILED", type(exc).__name__) from None
        os.close(l2c_r); os.close(c2l_w); fds = [c2l_r, l2c_w]
        lst.close()                                                                  # the server holds the listener now
        # READY with the self-check
        t_end = time.monotonic() + ready_timeout; ready = None
        while ready is None:
            if time.monotonic() > t_end:
                raise _refusal("SERVER_READY_TIMEOUT")
            r, _, _ = select.select([c2l_r], [], [], 0.2)
            if r:
                try:
                    ready = recv(c2l_r, 0)
                except ProtocolError:
                    raise _refusal("PROTOCOL") from None
                if ready is None:
                    p.wait(timeout=10)
                    raise _refusal("SERVER_SANDBOX_START_FAILED", f"exit {p.returncode}")
            elif p.poll() is not None:
                raise _refusal("SERVER_SANDBOX_START_FAILED", f"exit {p.returncode}")
        h = ready[0]
        chk = h.get("self_check") if h.get("op") == "ready" and h.get("v") == SCHEMA else None
        if not isinstance(chk, dict):
            raise _refusal("PROTOCOL")
        time.sleep(0.1)
        got = _drain(tcp, udp, ux)
        not_denied = [k for k in ops.required if not str(chk.get(k, "")).startswith("DENIED")]
        if not_denied:
            raise _refusal("SELF_CHECK_NOT_DENIED", ", ".join(not_denied))
        if any(got.values()):
            raise _refusal("CANARY_REACHED", ", ".join(k for k, v in got.items() if v))
        untouched = _write_canary_untouched(wcan, wfile)
        if any(k in ops.required for k in WRITE_DENIED):                            # R03-51 xp: the write scope, both sides observed
            if not all(str(chk.get(k, "")).startswith("ALLOWED") for k in REQUIRED_WRITE_ALLOWED):
                raise _refusal("SELF_CHECK_WRITE_POSITIVE")
            if not untouched:
                raise _refusal("WRITE_CANARY_CHANGED")
        state = {"mechanism": MECHANISM, "applied_at": _now(), "profile": profile, "ui_port": ui_port, "self_check": chk, "self_check_passed": True,
                 "required": list(ops.required), "launcher_observed": {"canary_connections_received": got, "positive_control_before_start": "RECEIVED",
                                                                       "unrelated_write_location_untouched": untouched},
                 "write_scope": {"rule": "WORKSPACE_AND_SESSION_SCRATCH_ONLY" if any(k in ops.required for k in WRITE_DENIED) else "NOT_REQUIRED_BY_THIS_PLATFORM_OBJECT",
                                 "locations": len(wdirs), "session_scratch": "REMOVED_AT_END"},
                 "verified_on_mac": VERIFIED_ON_MAC, "ops": ops.name, "unix_sockets": "REFUSED", "recalculation": "NOT_STARTED_WHILE_LOCKED",
                 "reader_jobs": "STARTED_BY_LAUNCHER_AS_SIBLINGS", "launcher_pid": os.getpid(), "server_pid": p.pid}
        send(l2c_w, {"v": SCHEMA, "id": "0", "op": "go", "state": state})
        out.write(f"macOS private start ({ops.name}): server pid={p.pid} confined by the server sandbox profile (UNVERIFIED_ON_MAC); its live self-check observed "
                  f"every refusal; reader jobs are started by this launcher (pid={os.getpid()}) under the reader profile, not inside the server\n"); out.flush()
        for s_ in (tcp, udp, ux):
            s_.close()
        tcp = udp = ux = None
        L = Launcher(c2l_r, l2c_w, runner=runner, prober=prober)
        prev = None
        if threading.current_thread() is threading.main_thread():
            prev = signal.signal(signal.SIGTERM, lambda *_: _stop(p))
        try:
            end = L.serve(alive=lambda: p.poll() is None)
        except KeyboardInterrupt:
            end = "INTERRUPTED"
        finally:
            L.cancel_all()
            if prev is not None:
                signal.signal(signal.SIGTERM, prev)
        if end == "PROTOCOL":
            out.write("macOS private start: the server sent a malformed request; the session was ended\n"); out.flush()
        _stop(p)
        for t in L.threads:
            t.join(timeout=15)
        return p.returncode if p.returncode is not None else 1
    finally:
        _stop(p)
        with contextlib.suppress(OSError):
            lst.close()
        for s_ in (tcp, udp, ux):
            if s_ is not None:
                s_.close()
        import shutil
        for d_ in (cdir, sdir):
            if d_:
                shutil.rmtree(d_, ignore_errors=True)
        for fd in fds:
            with contextlib.suppress(OSError):
                os.close(fd)


def child_main() -> int:
    """The server child (sandboxed by the launcher). Self-check before any thread, then READY, then serve through web.serve."""
    global _CHILD, _CHANNEL, _PDF_TOOL
    _CHILD = True                                                                    # from here on, imports go through the launcher only
    try:
        spec = json.loads(os.environ.pop(ENV_CHILD))
        l2c_r, c2l_w, lfd = (int(x) for x in spec["fds"])
    except (KeyError, ValueError, TypeError):
        sys.stderr.write("[macpriv] start record missing or malformed\n"); return 3
    _PDF_TOOL = spec.get("pdf_tool")
    chk = server_self_check(spec["canary"])
    send(c2l_w, {"v": SCHEMA, "id": "0", "op": "ready", "self_check": chk, "pid": os.getpid()})
    try:
        go = recv(l2c_r, 0)
    except (ProtocolError, OSError):
        go = None
    if go is None or go[0].get("op") != "go" or not isinstance(go[0].get("state"), dict):
        sys.stderr.write("[macpriv] the launcher refused this start\n"); return 4
    from v9.delta import netlock as NL, web
    NL.adopt_external(go[0]["state"])
    srv_box = {}

    def lost():
        srv = srv_box.get("srv")
        if srv is not None:
            threading.Thread(target=srv.shutdown, daemon=True).start()
    _CHANNEL = Channel(l2c_r, c2l_w, on_lost=lost).start()
    kw = dict(spec["serve"]); kw["_listen_fd"] = lfd; kw["_on_server"] = lambda s: srv_box.__setitem__("srv", s); kw["profile"] = spec["profile"]
    web.serve(**kw)
    return 0
