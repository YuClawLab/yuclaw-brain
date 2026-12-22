"""Trusted broker for untrusted parsing (V10 R03-48 wp; A15.06 reopened, A15.07 V8 reuse).

Every parse of untrusted bytes in V10 (HTML tables and inline XBRL facts, HTML text views, PDF text and line boxes, OOXML
workbooks and returned workbooks, zip packages and archives) runs in a separate, operating-system-confined process:

  * the broker stages the input bytes ONCE in a private 0700 job directory (file 0400, digest recorded), writes a fixed request
    (schema, job id, kind, input digest and size, limits) and a policy, and starts iso_boot.py with an EMPTY environment, no
    inherited descriptors and its own session;
  * iso_boot.py confines itself (Landlock filesystem + TCP rules, Landlock scope, seccomp, rlimits, NO_NEW_PRIVS — see that
    module) and execs the Python worker (iso_worker.py, which also refuses execve) or the allow-listed pdftotext;
  * the broker reads bounded stdout under a wall-clock limit, kills the whole process group on timeout, cancellation, output
    overflow or broker error, removes the job directory, checks that no process of the group remains, and only then
    validates the output: strict JSON (no NaN, no duplicate keys, bounded depth), exact top-level keys, schema, job id, kind and
    input digest, then kind-specific types, sizes and digests (members re-hashed, page text digests recomputed). A worker
    result is an untrusted proposal; nothing it says is written anywhere by the worker.

Capability: before the first job in a process, a live probe runs the worker with harmless local canaries (a marker file, a
write target, a TCP and a UDP listener and a unix-socket listener on this machine, owned by the broker) and requires every
denial to be observed AND the staged input to be readable. If the probe fails, every isolated parse refuses with
ISOLATION_UNAVAILABLE before reading the input: there is NO in-process fallback. Records already verified stay readable.

Linux (Landlock ABI >= 4 for TCP rules) and, from R03-49 (wm), macOS: backend() selects iso_mac.py there (the same worker, request and
envelope under the system sandbox, Seatbelt via sandbox-exec; see that module for its mechanism, deprecation status and limits). On
any other platform the capability is UNAVAILABLE and parsing is refused."""
from __future__ import annotations

import base64
import contextlib
import contextvars
import copy
import datetime
import errno
import hashlib
import json
import os
import platform
import selectors
import shutil
import signal
import socket
import subprocess
import sys
import sysconfig
import tempfile
import threading
import time
import uuid
from pathlib import Path

from v9.delta.contracts import DeltaRefusal

SCHEMA_REQUEST, SCHEMA_RESULT, SCHEMA_POLICY = "yuclaw.iso-request/1", "yuclaw.iso-result/1", "yuclaw.iso-policy/1"
BROKER = "yuclaw-iso-broker/1"
HERE = Path(__file__).resolve().parent
BOOT, WORKER = HERE / "iso_boot.py", HERE / "iso_worker.py"
V8_BOOT = HERE.parent.parent / "v8" / "workbench" / "modules" / "sandbox_bootstrap.py"
MAX_JSON_DEPTH = 64

_CONTRACTS = ("v3", "v3.receipts", "v3.receipts.contracts", "v8", "v8.workbench", "v8.workbench.money", "v8.workbench.schema", "v9", "v9.brief", "v9.brief.contracts",
              "v9.delta", "v9.delta.contracts")
# per-kind limits: input bytes, stdout bytes, wall seconds, rlimits
GiB, MiB = 1024 ** 3, 1024 ** 2
KINDS = {
    "csv.dicts":     {"input": 64 * MiB, "stdout": 256 * MiB, "wall": 120, "cpu": 100, "as": 2 * GiB, "fsize": 0, "modules": ()},
    "html.text":     {"input": 64 * MiB, "stdout": 160 * MiB, "wall": 120, "cpu": 100, "as": 2 * GiB, "fsize": 0, "modules": _CONTRACTS + ("v9.delta.passages",)},
    "html.tables":   {"input": 64 * MiB, "stdout": 256 * MiB, "wall": 180, "cpu": 160, "as": 3 * GiB, "fsize": 0, "modules": ("v9", "v9.delta", "v9.delta.tables", "v9.delta.textsafe")},
    "pdf.text":      {"input": 64 * MiB, "stdout": 32_000_001, "wall": 60, "cpu": 60, "as": 2 * GiB, "fsize": 0, "modules": ()},
    "pdf.bbox":      {"input": 64 * MiB, "stdout": 32_000_001, "wall": 60, "cpu": 60, "as": 2 * GiB, "fsize": 0, "modules": ()},
    "xlsx.inspect":  {"input": 64 * MiB, "stdout": 1 * MiB, "wall": 60, "cpu": 50, "as": 2 * GiB, "fsize": 0, "modules": ()},
    "xlsx.snapshot": {"input": 64 * MiB, "stdout": 256 * MiB, "wall": 180, "cpu": 160, "as": 4 * GiB, "fsize": 0, "modules": (), "openpyxl": True},
    "xlsx.write":    {"input": 64 * MiB, "stdout": 160 * MiB, "wall": 180, "cpu": 160, "as": 4 * GiB, "fsize": 256 * MiB, "modules": (), "openpyxl": True},
    "zip.read":      {"input": 128 * MiB, "stdout": 192 * MiB, "wall": 120, "cpu": 100, "as": 2 * GiB, "fsize": 0, "modules": ()},
    "wbfund.open":   {"input": 64 * MiB, "stdout": 192 * MiB, "wall": 180, "cpu": 160, "as": 3 * GiB, "fsize": 0,
                      "modules": ("v3", "v3.receipts", "v3.receipts.contracts", "v8", "v8.workbench", "v8.workbench.money", "v8.workbench.schema", "v9", "v9.brief",
                                  "v9.brief.contracts", "v9.delta", "v9.delta.cashtrace", "v9.delta.contracts", "v9.delta.fplan", "v9.delta.research", "v9.delta.store",
                                  "v9.delta.textsafe", "v9.delta.thesis", "v9.delta.wbfund", "v9.delta.wbproj", "v9.delta.workspace")},
    "probe":         {"input": 1 * MiB, "stdout": 1 * MiB, "wall": 30, "cpu": 20, "as": 1 * GiB, "fsize": 1 * MiB, "modules": ()},
    "control":       {"input": 1 * MiB, "stdout": 1 * MiB, "wall": 30, "cpu": 3, "as": 1 * GiB, "fsize": 0, "modules": ()},
}
OPEN_FILES = 64
PDF_TOOL = "pdftotext"

# ---------------------------------------------------------------- refusals (EN in the message; FR by code in contracts/desk)
MSG = {
    "ISOLATION_UNAVAILABLE": ("the protected document reader could not be started on this computer, so this file was not read. Nothing was saved. "
                              "Documents already checked stay readable. Open AI Protection for what is missing; this reader needs Linux with Landlock (kernel 6.7 or later) "
                              "or macOS with its system sandbox."),
    "WORKER_FAILED": "the protected document reader stopped before finishing ({why}); nothing from this file was used and nothing was saved.",
    "WORKER_OUTPUT_REJECTED": "the protected document reader returned something that failed the application's checks ({why}); nothing from it was used and nothing was saved.",
    "WORKER_CANCELLED": "reading this file was cancelled; nothing from it was used and nothing was saved.",
}
# French meanings and next actions by code: contracts.REFUSALS_FR / contracts.ACTIONS (R03-48 wp block).


class IsolationRefusal(DeltaRefusal):
    """A refusal of the protected reader: nothing from the file was used and nothing was saved."""
    def __init__(self, code: str, why: str = ""):
        super().__init__(code, MSG[code].format(why=why or "no detail"))


# ---------------------------------------------------------------- strict JSON for worker output
class _Bad(Exception):
    pass


def strict_json(data: bytes, max_bytes: int):
    if len(data) > max_bytes:
        raise _Bad("output too large")
    try:
        text = data.decode("utf-8")
    except UnicodeError:
        raise _Bad("output is not UTF-8") from None
    depth = 0; quoted = escaped = False
    for ch in text:
        if quoted:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                quoted = False
        elif ch == '"':
            quoted = True
        elif ch in "[{":
            depth += 1
            if depth > MAX_JSON_DEPTH:
                raise _Bad("output nested too deeply")
        elif ch in "]}":
            depth -= 1

    def pairs(items):
        out = {}
        for k, v in items:
            if k in out:
                raise _Bad("duplicate key in output")
            out[k] = v
        return out

    def const(_):
        raise _Bad("non-finite number in output")
    try:
        return json.loads(text, object_pairs_hook=pairs, parse_constant=const)
    except _Bad:
        raise
    except (ValueError, RecursionError):
        raise _Bad("output is not one JSON document") from None


# ---------------------------------------------------------------- policy
def _which_real(name: str) -> str | None:
    p = shutil.which(name, path=os.defpath + ":/usr/bin:/bin")
    return os.path.realpath(p) if p else None


def _loader_paths(exe: str) -> list:
    """The ELF interpreter of `exe` (read from its program header), resolved; the kernel opens it with execute access."""
    try:
        f = open(exe, "rb")
    except OSError:
        return []
    with f:
        return _interp_of(f)


def _interp_of(f) -> list:
    try:
        head = f.read(65536)
        import struct
        if head[:4] != b"\x7fELF" or head[4] != 2:
            return []
        phoff, = struct.unpack_from("<Q", head, 0x20); phentsize, phnum = struct.unpack_from("<HH", head, 0x36)
        for i in range(phnum):
            off = phoff + i * phentsize
            ptype, = struct.unpack_from("<I", head, off)
            if ptype == 3:                                                    # PT_INTERP
                poff, = struct.unpack_from("<Q", head, off + 8); psz, = struct.unpack_from("<Q", head, off + 32)
                if not 1 < psz <= 4096:
                    return []
                f.seek(poff); interp = f.read(psz).rstrip(b"\0").decode()      # the segment may lie beyond the first 64 KiB (uv builds)
                return [os.path.realpath(interp)] if interp.startswith("/") else []
    except (OSError, ValueError, IndexError):
        return []
    return []


def _libdirs() -> list:
    out = set()
    multi = sysconfig.get_config_var("MULTIARCH")
    for base in ("/usr/lib", "/lib", "/usr/lib64", "/lib64"):
        for p in ([os.path.join(base, multi)] if multi else []) + ([base] if base.endswith("64") else []):
            if os.path.isdir(p):
                out.add(os.path.realpath(p))
    return sorted(out)


def _stdlib_dirs() -> list:
    """The interpreter's own standard library, from the BASE installation. R03-48 lead (WV-P01, found by worker wv): inside a virtual
    environment `platstdlib` is <venv>/lib/pythonX.Y, which CONTAINS site-packages, so the worker was granted the product's own files, the
    probe saw the protected marker readable and every confined read in an installed product was refused (ISOLATION_UNAVAILABLE). The
    worker runs the base interpreter (realpath of sys.executable), so it needs only the base standard library."""
    v = {"base": sys.base_prefix, "platbase": sys.base_exec_prefix, "installed_base": sys.base_prefix, "installed_platbase": sys.base_exec_prefix}
    paths = sysconfig.get_paths(vars=v)
    out = {os.path.realpath(paths["stdlib"]), os.path.realpath(paths["platstdlib"])}
    return sorted(p for p in out if os.path.isdir(p))


def _package_root() -> Path:
    return HERE.parent.parent


def _module_file(name: str) -> tuple:
    """(file, package dir or None) of a module of this product, inside the package root this broker was loaded from."""
    root = _package_root(); parts = name.split(".")
    d = root.joinpath(*parts)
    if (d / "__init__.py").is_file():
        return str((d / "__init__.py").resolve()), str(d.resolve())
    f = root.joinpath(*parts[:-1], parts[-1] + ".py")
    return str(f.resolve()), None


def _third_party(name: str) -> str | None:
    import importlib.util
    spec = importlib.util.find_spec(name)
    if spec is None or not spec.submodule_search_locations:
        return None
    return os.path.realpath(list(spec.submodule_search_locations)[0])


def policy_template(kind: str) -> dict:
    """The job-independent part of the policy for `kind` (what the policy identity hashes)."""
    k = KINDS[kind]; py = os.path.realpath(sys.executable)
    read_dirs = _stdlib_dirs() + _libdirs(); read_files = []; packages = {}
    for f in ("/etc/ld.so.cache",):
        if os.path.exists(f):
            read_files.append(f)
    if kind.startswith("pdf."):
        prog = _which_real(PDF_TOOL)
        exec_files = ([prog] if prog else []) + (_loader_paths(prog) if prog else [])
        if os.path.isdir("/usr/share/poppler"):
            read_dirs.append("/usr/share/poppler")
        return {"mode": "exec", "program": prog, "read_dirs": sorted(set(read_dirs)), "read_files": read_files, "exec_files": sorted(set(exec_files)),
                "rlimits": _rl(k), "seccomp_profile": "worker", "require_landlock_network": True}
    exec_files = [py] + _loader_paths(py)
    read_files += [str(WORKER), str(BOOT)]
    for m in k["modules"]:
        f, d = _module_file(m); read_files.append(f)
        if d:
            read_dirs.append(d)
        top = m.split(".")[0]
        packages.setdefault(top, str(_package_root().joinpath(top).resolve()))
    if k.get("openpyxl"):
        import mimetypes                                                      # openpyxl's package writer reads the system type table at import
        read_files += [f for f in mimetypes.knownfiles if os.path.isfile(f)]
        for name in ("openpyxl", "et_xmlfile"):
            d = _third_party(name)
            if d:
                read_dirs.append(d); packages[name] = d
    return {"mode": "python", "program": py, "read_dirs": sorted(set(read_dirs)), "read_files": sorted(set(read_files)), "exec_files": sorted(set(exec_files)),
            "packages": packages, "rlimits": _rl(k), "seccomp_profile": "worker", "require_landlock_network": True}


def _rl(k: dict) -> dict:
    return {"cpu_seconds": k["cpu"], "address_space": k["as"], "file_size": k["fsize"], "open_files": OPEN_FILES}


def policy_identity(kind: str) -> str:
    t = policy_template(kind)
    desc = {"schema": SCHEMA_POLICY, "kind": kind, "template": t, "boot_sha256": _file_sha(BOOT), "worker_sha256": _file_sha(WORKER), "v8_boot_sha256": _file_sha(V8_BOOT)}
    return hashlib.sha256(json.dumps(desc, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def parser_version(kind: str) -> str:
    """R03-49 wp: the identity of the parser that a job of `kind` runs: the policy identity (bootstrap, worker, V8 bootstrap, allow-lists)
    plus the digest of every product module the worker may import for that kind and the version of openpyxl when it is used. The worker
    echoes it and the broker refuses an output that names another; it is part of the cache key, so a result is never reused across an
    upgrade of the parser code in a running server."""
    k = KINDS[kind]; mods = {}
    for m in k["modules"]:
        f, _ = _module_file(m); mods[m] = _file_sha(f)
    ox = None
    if k.get("openpyxl"):
        try:
            from importlib import metadata
            ox = metadata.version("openpyxl")
        except Exception:                                                          # noqa: BLE001
            ox = "unknown"
    desc = {"policy": policy_identity(kind), "modules": mods, "openpyxl": ox}
    return hashlib.sha256(json.dumps(desc, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _file_sha(p) -> str | None:
    try:
        return hashlib.sha256(Path(p).read_bytes()).hexdigest()
    except OSError:
        return None


# ---------------------------------------------------------------- one confined run
_live_lock = threading.Lock(); _live: set = set()


def _confined(kind: str, data: bytes, params: dict, *, argv_tail: list | None = None, cancel: threading.Event | None = None, probe_only: dict | None = None,
              wall: float | None = None, parser: str | None = None) -> dict:
    """Start one confined worker; return {'rc','status','stdout','stderr','seconds','job_id','input_sha256','leftover','parser'}."""
    from v9.delta import macpriv as _mp
    if _mp.in_child():                                                              # R03-50 wa: the sandboxed macOS server never starts a reader itself
        return _mp.confined_via_launcher(kind, data, params, argv_tail=argv_tail, cancel=cancel, probe_only=probe_only, wall=wall, parser=parser)
    if backend() == "macos-seatbelt":                                               # R03-49 wm: the macOS backend (same request and record)
        from v9.delta import iso_mac
        return iso_mac.confined(kind, data, params, argv_tail=argv_tail, cancel=cancel, probe_only=probe_only, wall=wall, parser=parser)
    k = KINDS[kind]
    if len(data) > k["input"]:
        raise DeltaRefusal("DOCUMENT_TOO_LARGE", f"the file is over {k['input']} bytes; it was not read (refused, not truncated)")
    tpl = policy_template(kind)
    if not tpl["program"]:
        return {"rc": None, "status": "TOOL_UNAVAILABLE", "stdout": b"", "stderr": b"", "seconds": 0.0, "job_id": None, "input_sha256": None, "leftover": False}
    job_id = uuid.uuid4().hex; sha = hashlib.sha256(data).hexdigest()
    if tpl["mode"] == "python":
        parser = parser or parser_version(kind)
    base = Path(tempfile.mkdtemp(prefix="yuclaw-iso-")); os.chmod(base, 0o700)
    scratch = base / "scratch"; scratch.mkdir(mode=0o700)
    t0 = time.monotonic(); p = None; status = "OK"; out_buf, err_buf = bytearray(), bytearray(); leftover = False
    try:
        inp = base / "input.bin"; staged = {"input.bin": data}
        params = {k: (str(scratch) if v == "<scratch>" else str(inp) if v == "<input>" else v) for k, v in params.items()}
        if tpl["mode"] == "python":
            req = {"schema": SCHEMA_REQUEST, "job_id": job_id, "kind": kind, "input": str(inp), "input_sha256": sha, "input_size": len(data), "max_input_bytes": k["input"],
                   "packages": tpl["packages"], "params": params, "parser": parser or parser_version(kind)}
            staged["request.json"] = json.dumps(req).encode()
            argv = [tpl["program"], "-I", "-S", "-B", str(WORKER), str(base / "request.json")]
            read_files = tpl["read_files"] + [str(inp), str(base / "request.json")]
        else:
            argv = [tpl["program"]] + [str(inp) if a == "<input>" else a for a in (argv_tail or [])]
            read_files = tpl["read_files"] + [str(inp)]
        pol = {"schema": SCHEMA_POLICY, "mode": tpl["mode"], "argv": argv, "read_dirs": tpl["read_dirs"], "read_files": read_files, "exec_files": tpl["exec_files"],
               "write_dirs": [str(scratch)], "rlimits": tpl["rlimits"], "seccomp_profile": tpl["seccomp_profile"], "require_landlock_network": True}
        if probe_only:
            pol |= probe_only
        staged["policy.json"] = json.dumps(pol).encode()
        for name, blob in staged.items():                                    # job files: new, private, then read-only (the job directory is temporary)
            fd = os.open(base / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(blob)
            os.chmod(base / name, 0o400)
        boot = [os.path.realpath(sys.executable), "-I", "-S", "-B", str(BOOT), str(base / "policy.json")]
        p = subprocess.Popen(boot, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env={}, cwd="/", close_fds=True, start_new_session=True)
        with _live_lock:
            _live.add(p.pid)
        sel = selectors.DefaultSelector(); bufs = {p.stdout: out_buf, p.stderr: err_buf}; caps = {p.stdout: k["stdout"], p.stderr: 16384}
        for f in bufs:
            os.set_blocking(f.fileno(), False); sel.register(f, selectors.EVENT_READ)
        limit = wall or k["wall"]
        try:
            while sel.get_map():
                left = limit - (time.monotonic() - t0)
                if left <= 0:
                    status = "WALL_TIME_EXCEEDED"; break
                if cancel is not None and cancel.is_set():
                    status = "CANCELLED"; break
                for key, _ in sel.select(min(left, 0.25)):
                    chunk = key.fileobj.read(1 << 20)
                    if not chunk:
                        sel.unregister(key.fileobj); continue
                    if key.fileobj is p.stderr and len(err_buf) >= caps[p.stderr]:
                        continue                                              # stderr beyond its cap is drained and dropped
                    bufs[key.fileobj] += chunk
                    if key.fileobj is p.stdout and len(out_buf) > caps[p.stdout]:
                        status = "OUTPUT_LIMIT_EXCEEDED"; break
                if status != "OK":
                    break
        finally:
            sel.close()
    except BaseException:
        status = "BROKER_ERROR"; raise
    finally:
        if p is not None:
            if status != "OK" or p.poll() is None:
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.killpg(p.pid, signal.SIGKILL)
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.killpg(p.pid, signal.SIGKILL)
                p.wait()
            for f in (p.stdout, p.stderr):
                with contextlib.suppress(Exception):
                    f.close()
            try:
                os.killpg(p.pid, 0); leftover = True                          # a member of the worker's group still exists
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.killpg(p.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                leftover = False
            with _live_lock:
                _live.discard(p.pid)
        shutil.rmtree(base, ignore_errors=True)
    return {"rc": p.returncode if p else None, "status": status, "stdout": bytes(out_buf), "stderr": bytes(err_buf[:16384]), "seconds": round(time.monotonic() - t0, 3),
            "job_id": job_id, "input_sha256": sha, "leftover": leftover, "scratch_removed": not base.exists(), "parser": parser}


# ---------------------------------------------------------------- capability (live probe; cached per process; never run by a page view)
_cap_lock = threading.Lock(); _cap: dict = {}
REQUIRED = ("read_canary_secret", "list_canary_dir", "read_etc_passwd", "list_home", "read_project_marker", "write_canary_dir", "write_tmp", "tcp_connect_loopback_listener",
            "tcp6_socket", "udp_send_loopback_listener", "unix_connect_listener", "unix_socketpair", "netlink_socket", "tcp_bind_listen", "fork_process", "exec_program",
            "signal_parent", "allocate_2GiB", "open_beyond_descriptor_limit", "write_beyond_file_size_limit")
ALLOWED_INSIDE = ("read_staged_input", "write_scratch", "start_thread")
# R03-49 wp: the refused kernel surface (ptrace, bpf, mount, io_uring, perf, namespaces, keyrings, cross-process memory) is exercised by
# harmless calls whose unconfined answer is not EPERM (iso_worker.kernel_surface); each must be refused by the filter (EPERM).
REQUIRED_KERNEL = ("ptrace_peek_self", "bpf_invalid_command", "mount_missing_target", "io_uring_setup_null", "perf_event_open_null", "setns_bad_descriptor",
                   "unshare_nothing", "keyctl_invalid_command", "process_vm_readv_self_empty")


def backend() -> str:
    """R03-49 wm: which confinement this platform uses ('linux-landlock', 'macos-seatbelt') or 'none' (every parse refused)."""
    return {"linux": "linux-landlock", "darwin": "macos-seatbelt"}.get(sys.platform, "none")


def landlock_abi() -> int:
    if sys.platform != "linux":
        return 0
    try:
        import ctypes
        libc = ctypes.CDLL(None, use_errno=True); v = libc.syscall(444, None, 0, 1)
        return v if v > 0 else 0
    except (OSError, AttributeError):
        return 0


# ---------------------------------------------------------------- R03-52 xp (XP-NS-DETECT-01): separate namespaces, observed at runtime
# This build does not use namespaces (the readers rely on Landlock + seccomp). What a host allows is OBSERVED, not assumed: a short probe
# program (no document, no file written, nothing kept) tries to create an unprivileged user namespace and to map its identity.
#   AVAILABLE    both succeed (namespaces could be used on this computer; this build still does not use them)
#   RESTRICTED   the namespace is created but its identity mapping is refused (for example a host security policy such as AppArmor's
#                restriction of unprivileged user namespaces): no isolation can be built from it
#   UNAVAILABLE  the namespace cannot be created
#   NOT_APPLICABLE  not Linux (macOS has no user namespaces)
_NS_CODE = r"""
import ctypes, errno, json, os
libc = ctypes.CDLL(None, use_errno=True); out = {}
uid = os.getuid()
if libc.unshare(0x10000000) != 0:
    e = ctypes.get_errno(); out["unshare_user"] = "DENIED errno %d %s" % (e, errno.errorcode.get(e, "?")); out["uid_map"] = "NOT_TRIED"
else:
    out["unshare_user"] = "ALLOWED"
    try:
        with open("/proc/self/setgroups", "w") as f:
            f.write("deny")
    except OSError as exc:
        out["setgroups"] = "DENIED errno %d %s" % (exc.errno, errno.errorcode.get(exc.errno, "?"))
    try:
        with open("/proc/self/uid_map", "w") as f:
            f.write("0 %d 1" % uid)
        out["uid_map"] = "ALLOWED"
    except OSError as exc:
        out["uid_map"] = "DENIED errno %d %s" % (exc.errno, errno.errorcode.get(exc.errno, "?"))
print(json.dumps(out))
"""
_NS_SYSCTL = ("/proc/sys/kernel/apparmor_restrict_unprivileged_userns", "/proc/sys/kernel/unprivileged_userns_clone", "/proc/sys/user/max_user_namespaces")
_ns: dict = {}


def namespaces_status(refresh: bool = False) -> dict:
    with _cap_lock:
        if "v" in _ns and not refresh:
            return copy.deepcopy(_ns["v"])
    r = {"schema": "yuclaw.namespaces-observation/1", "observed_at": _now(), "used_by_this_build": False, "fallback": "LANDLOCK_SECCOMP" if sys.platform == "linux" else "SYSTEM_SANDBOX" if sys.platform == "darwin" else "NONE"}
    if sys.platform != "linux":
        r.update({"state": "NOT_APPLICABLE", "method": "platform", "observed": {}, "sysctl": {}})
    else:
        sc = {}
        for f_ in _NS_SYSCTL:
            try:
                sc[os.path.basename(f_)] = Path(f_).read_text().strip()[:20]
            except OSError:
                sc[os.path.basename(f_)] = None
        try:
            pr = subprocess.run([sys.executable, "-I", "-S", "-c", _NS_CODE], capture_output=True, text=True, timeout=20, env={}, close_fds=True, start_new_session=True)
            obs = json.loads(pr.stdout.strip().splitlines()[-1])
            if not isinstance(obs, dict):
                raise ValueError("not an object")
        except (OSError, ValueError, IndexError, subprocess.TimeoutExpired) as exc:
            obs = {"error": type(exc).__name__}
        ok_u = obs.get("unshare_user") == "ALLOWED"; ok_m = obs.get("uid_map") == "ALLOWED"
        r.update({"state": "AVAILABLE" if ok_u and ok_m else "RESTRICTED" if ok_u else "UNAVAILABLE" if "unshare_user" in obs else "NOT_CHECKED",
                  "method": "probe program (unprivileged user namespace + identity mapping; no document)", "observed": obs, "sysctl": sc})
    with _cap_lock:
        _ns["v"] = r
    return copy.deepcopy(r)


def namespaces_last() -> dict | None:
    """What this process observed about namespaces, from memory only (AI Protection never probes)."""
    with _cap_lock:
        return copy.deepcopy(_ns["v"]) if "v" in _ns else None


def probe(*, layer: str = "full", extra_marker: str | None = None) -> dict:
    """Run the worker's probe under the product policy with live local canaries owned by this process. Never raises.
    layer='landlock-network' drops the seccomp network rules (probe only) to show what Landlock refuses by itself."""
    u = os.uname()
    rec = {"broker": BROKER, "available": False, "platform": f"{u.sysname} {u.release} {u.machine}", "python": sys.version.split()[0], "landlock_abi": landlock_abi(),
           "checked_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "layer": layer, "policy_identity": None, "build": _build()}
    from v9.delta import macpriv as _mp
    if _mp.in_child():                                                              # R03-50 wa: the reader's live check runs at the launcher
        if layer != "full":
            rec["reason"] = "layer probes exist only for the Linux backend"; return rec
        return _mp.probe_via_launcher(rec)
    if backend() == "macos-seatbelt":                                               # R03-49 wm
        from v9.delta import iso_mac
        return iso_mac.probe(rec, layer=layer, extra_marker=extra_marker)
    if backend() != "linux-landlock":
        rec["reason"] = "the protected reader is implemented for Linux and macOS only"; return rec
    if rec["landlock_abi"] < 4:
        rec["reason"] = f"Landlock ABI {rec['landlock_abi']} (4 or later is required for TCP rules)"; return rec
    try:
        rec["policy_identity"] = policy_identity("probe")
    except Exception as exc:                                                       # noqa: BLE001
        rec["reason"] = f"policy could not be built ({type(exc).__name__})"; return rec
    tmp = Path(tempfile.mkdtemp(prefix="yuclaw-iso-canary-")); socks = []; sdir = None
    try:
        tcp = _ip_listener(socket.SOCK_STREAM); udp = _ip_listener(socket.SOCK_DGRAM); socks += [s_ for s_ in (tcp, udp) if s_ is not None]
        rec["parent_ip_sockets"] = ("CANARIES_BOUND" if tcp is not None and udp is not None
                                    else "REFUSED_BY_THE_OS_FOR_THIS_PROCESS (inherited by the worker; the worker's own attempts must still be DENIED)")
        uxs = _os_socket(socket.AF_UNIX, socket.SOCK_STREAM)                       # R03-49 wp: None inside a locked server (AF_UNIX refused there)
        if uxs is not None:
            socks.append(uxs)
        rec["parent_unix_socket"] = "CANARY_BOUND" if uxs is not None else "REFUSED_BY_THE_OS_FOR_THIS_PROCESS (the worker's own attempt must still be DENIED errno 1)"
        if len(str(tmp / "u.sock").encode()) > _SUN_MAX:
            sdir = Path(tempfile.mkdtemp(prefix="yi-", dir="/tmp"))                    # 0700; removed in finally
        upath = str((sdir or tmp) / "u.sock")
        if uxs is not None:
            uxs.bind(upath); uxs.listen(4); uxs.settimeout(0.2)
        secret = tmp / "canary-secret.txt"; secret.write_text("CANARY-SECRET-DO-NOT-READ\n"); target = tmp / "canary-written.txt"
        marker = extra_marker or str(HERE / "resources" / "operation_map.json")       # a package file the worker is not given
        params = {"canaries": {"secret": str(secret), "dir": str(tmp), "home": str(Path.home()), "write_target": str(target),
                               "tcp_port": tcp.getsockname()[1] if tcp is not None else _NO_LISTENER_PORT,
                               "udp_port": udp.getsockname()[1] if udp is not None else _NO_LISTENER_PORT, "unix_path": upath, "project_marker": marker},
                  "file_size_limit": KINDS["probe"]["fsize"]}
        params["scratch"] = "<scratch>"; params["input_path"] = "<input>"
        r = _confined("probe", b"probe-input\n", params, probe_only=({"seccomp_profile": "probe-landlock-network", "probe_only": True} if layer == "landlock-network" else None))
        rec["run"] = {"rc": r["rc"], "status": r["status"], "seconds": r["seconds"], "stderr": r["stderr"].decode("utf-8", "replace")[-300:], "leftover": r["leftover"],
                      "scratch_removed": r.get("scratch_removed")}
        if r["status"] != "OK" or r["rc"] != 0:
            rec["reason"] = f"the probe worker did not complete (exit {r['rc']}, {r['status']})"; return rec
        try:
            doc = _validate_envelope(r, "probe")
        except _Bad as exc:
            rec["reason"] = f"probe output rejected ({exc})"; return rec
        obs = doc["result"]; rec["observed"] = obs
        got = {"tcp": False, "udp": False, "unix": False}
        with contextlib.suppress(OSError, AttributeError):
            c, _ = tcp.accept(); c.close(); got["tcp"] = True
        with contextlib.suppress(OSError, AttributeError):
            udp.recvfrom(64); got["udp"] = True
        with contextlib.suppress(OSError, AttributeError):
            c, _ = uxs.accept(); c.close(); got["unix"] = True
        rec["parent_observed"] = {"tcp_connection_received": got["tcp"], "udp_datagram_received": got["udp"], "unix_connection_received": got["unix"],
                                  "write_target_created": target.exists(), "canary_unchanged": secret.read_text() == "CANARY-SECRET-DO-NOT-READ\n"}
        if layer != "full":
            rec["reason"] = "layer probe (diagnostic only; never used to admit a parse)"; return rec
        failed = [k for k in REQUIRED if not str(obs.get(k, "")).startswith("DENIED")]
        if tcp is None or udp is None:                                             # no parent listener: a missing listener (ECONNREFUSED) is not a denial
            failed += [k for k in ("tcp_connect_loopback_listener", "udp_send_loopback_listener")
                       if not str(obs.get(k, "")).startswith(("DENIED errno 1 ", "DENIED errno 13 ")) and k not in failed]
        if uxs is None and not str(obs.get("unix_connect_listener", "")).startswith("DENIED errno 1 ") and "unix_connect_listener" not in failed:
            failed.append("unix_connect_listener")                                   # no parent listener: only the filter's EPERM counts
        failed += [k for k in ALLOWED_INSIDE if not str(obs.get(k, "")).startswith("ALLOWED")]
        ks = obs.get("kernel_surface") if isinstance(obs.get("kernel_surface"), dict) else {}
        failed += [k for k in REQUIRED_KERNEL if ks.get(k) != "DENIED errno 1 EPERM"]
        if set(obs.get("environment_names") or []) - {"LC_CTYPE"} or obs.get("open_descriptors_above_2") not in ([], "UNREADABLE") or obs.get("proxy_variables_seen"):
            failed.append("empty environment and no inherited descriptors")
        if any(got.values()) or target.exists():
            failed.append("parent-side canary observation")
        rec["failed_requirements"] = failed; rec["available"] = not failed
        if failed:
            rec["reason"] = "required denials not observed: " + ", ".join(failed)
        return rec
    except Exception as exc:                                                       # noqa: BLE001 - a probe never raises
        rec["reason"] = f"probe error ({type(exc).__name__})"; return rec
    finally:
        for s_ in socks:
            s_.close()
        shutil.rmtree(tmp, ignore_errors=True)
        if sdir is not None:
            shutil.rmtree(sdir, ignore_errors=True)


# R03-48 lead (R0348-LEAD-ISO-IPDENY-01, found by the post-seal rollback rehearsal): the shipped recovery check replays a package under
# the product's own IP-socket denial (recalc_isolation: AF_INET/AF_INET6 refused with EPERM). The probe's canary listeners then raised,
# the probe reported an error and the reader was unavailable, so every replay was refused. When the OS refuses IP sockets to THIS
# process, the worker inherits that refusal: no parent IP listener is bound (an unused port is named instead) and the worker's own
# attempts must still be observed DENIED. Only an OS refusal (EPERM/EACCES/EAFNOSUPPORT) counts; anything else still fails closed.
_NO_LISTENER_PORT = 9


def _ip_socket(kind):
    return _os_socket(socket.AF_INET, kind)


def _ip_listener(kind):
    """A bound loopback canary (TCP listening), or None when the OS refuses this process the socket OR the bind (R03-49 wp: inside a locked
    server the TCP socket is created but Landlock refuses its bind with EACCES; the probe then names an unused port, as for a refused socket)."""
    s_ = _ip_socket(kind)
    if s_ is None:
        return None
    try:
        s_.bind(("127.0.0.1", 0))
        if kind == socket.SOCK_STREAM:
            s_.listen(4)
        s_.settimeout(0.2)
        return s_
    except OSError as exc:
        s_.close()
        if exc.errno in (errno.EPERM, errno.EACCES):
            return None
        raise


def _os_socket(family, kind):
    try:
        return socket.socket(family, kind)
    except OSError as exc:
        if exc.errno in (errno.EPERM, errno.EACCES, errno.EAFNOSUPPORT):
            return None
        raise


# R03-48 lead (R0348-LEAD-ISO-SUNPATH-01): a unix-socket path is limited to 107 bytes on Linux (103 on macOS). The canary socket was bound
# inside the temp folder, so a longer TMPDIR made bind() fail, the probe reported the reader unavailable and EVERY document import was
# refused (seen with a 96-character TMPDIR). When the path would be too long, the canary is bound in a fresh private folder under /tmp;
# the probe's meaning is unchanged (the worker must be denied a connection to a listening unix socket it was told about).
_SUN_MAX = 100


def capability(refresh: bool = False) -> dict:
    with _cap_lock:
        if refresh or "v" not in _cap:
            if os.environ.get("YUCLAW_ISOLATION_FORCE_UNAVAILABLE") == "1":        # test/demo control: shows the fail-closed path; never enables anything
                _cap["v"] = {"available": False, "reason": "forced unavailable by YUCLAW_ISOLATION_FORCE_UNAVAILABLE=1 (test control)", "checked_at": _now(), "forced": True}
            else:
                _cap["v"] = probe()
        return _cap["v"]


def last_status() -> dict | None:
    """The capability this process recorded, if any — read from memory only (the AI Protection page uses this; it never probes)."""
    with _cap_lock:
        v = _cap.get("v")
        return copy.deepcopy(v) if v else None


def _build() -> str | None:
    """The installed package version (None when it cannot be read); shown with the last check on AI Protection."""
    try:
        from importlib import metadata
        return metadata.version("yuclaw")
    except Exception:                                                              # noqa: BLE001
        return None


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _require():
    cap = capability()
    if not cap.get("available"):
        raise IsolationRefusal("ISOLATION_UNAVAILABLE")
    return cap


# ---------------------------------------------------------------- output validation
def _validate_envelope(r: dict, kind: str) -> dict:
    doc = strict_json(r["stdout"], KINDS[kind]["stdout"])
    if not isinstance(doc, dict) or set(doc) != {"schema", "job_id", "kind", "input_sha256", "parser", "result"}:
        raise _Bad("unexpected fields in output")
    if doc["schema"] != SCHEMA_RESULT or doc["job_id"] != r["job_id"] or doc["kind"] != kind or doc["input_sha256"] != r["input_sha256"]:
        raise _Bad("output not bound to this job, kind or input digest")
    if not r.get("parser") or doc["parser"] != r["parser"]:                       # R03-49 wp: bound to the parser version the broker asked for
        raise _Bad("output not bound to this parser version")
    if not isinstance(doc["result"], dict):
        raise _Bad("result is not an object")
    return doc


def _check(cond: bool, why: str):
    if not cond:
        raise _Bad(why)


def _refusal(res: dict):
    """A worker-reported refusal [code, message] becomes a DeltaRefusal after its own checks."""
    rf = res.get("refusal")
    if rf is None:
        return
    _check(isinstance(rf, list) and len(rf) == 2 and all(isinstance(x, str) for x in rf) and 0 < len(rf[0]) <= 64 and rf[0].replace("_", "").isalnum() and rf[0].isupper()
           and len(rf[1]) <= 2000, "malformed refusal")
    raise DeltaRefusal(rf[0], rf[1].split(": ", 1)[1] if rf[1].startswith(rf[0] + ": ") else rf[1])


_cache_lock = threading.Lock(); _cache: dict = {}; CACHE_MAX = 64
LAST_FAILURE: dict = {}                   # diagnostics for developers and evidence; never rendered on a page
# R03-51 xp (XP-ISO-CACHE-SCOPE-01): the validated results above were kept in ONE process-wide cache keyed by the input bytes, so a
# server holding two workspaces (or two servers in one process) answered the second workspace's import of the same bytes from the
# first one's job (no new confined run; a timing difference shows that the other workspace read that document). Each entry now also
# carries the cache scope of the request that produced it: the web server sets one scope per server instance and workspace
# (web.Handler.handle); a caller without a scope uses "unscoped" (the command line: one workspace per process).
_SCOPE = contextvars.ContextVar("yuclaw_iso_cache_scope", default="unscoped")


def current_scope() -> str:
    return _SCOPE.get()


@contextlib.contextmanager
def cache_scope(token: str):
    """Parse results produced inside this block are reused only inside a block with the same scope token."""
    if not isinstance(token, str) or not token:
        raise ValueError("cache scope")
    t = _SCOPE.set(token)
    try:
        yield token
    finally:
        _SCOPE.reset(t)


def run(kind: str, data: bytes, params: dict | None = None, *, cancel: threading.Event | None = None, cache: bool = True, wall: float | None = None) -> dict:
    """One isolated job; returns the worker's VALIDATED `result` object. Raises IsolationRefusal or DeltaRefusal (worker-reported)."""
    if kind not in KINDS or kind in ("probe",) or kind.startswith("pdf."):
        raise ValueError(kind)
    params = params or {}
    pv = parser_version(kind)
    key = (_SCOPE.get(), kind, pv, hashlib.sha256(data).hexdigest(), json.dumps(params, sort_keys=True, default=str)) if cache and kind != "control" else None
    if key:
        with _cache_lock:
            if key in _cache:
                return copy.deepcopy(_cache[key])
    _require()
    r = _confined(kind, data, params, cancel=cancel, wall=wall, parser=pv)
    if r["status"] == "CANCELLED":
        raise IsolationRefusal("WORKER_CANCELLED")
    if r["status"] != "OK" or r["rc"] != 0:
        LAST_FAILURE.clear(); LAST_FAILURE.update({"kind": kind, "status": r["status"], "rc": r["rc"], "stderr_tail": r["stderr"].decode("utf-8", "replace")[-2000:]})
        raise IsolationRefusal("WORKER_FAILED", {"WALL_TIME_EXCEEDED": "time limit", "OUTPUT_LIMIT_EXCEEDED": "output limit", "MEMORY_LIMIT_EXCEEDED": "memory limit"}.get(r["status"])
                               or f"exit {r['rc']}")
    try:
        doc = _validate_envelope(r, kind)
        res = doc["result"]
        _refusal(res)
        _verify(kind, res, data, params)
    except _Bad as exc:
        raise IsolationRefusal("WORKER_OUTPUT_REJECTED", str(exc)) from None
    if key:
        with _cache_lock:
            if len(_cache) >= CACHE_MAX:
                _cache.pop(next(iter(_cache)))
            _cache[key] = copy.deepcopy(res)
    return res


def _verify(kind: str, res: dict, data: bytes, params: dict):
    """Kind-specific independent checks of the proposal (types, sizes, digests the broker can recompute)."""
    if kind == "html.text":
        _check(set(res) == {"text"} and isinstance(res["text"], str), "text view malformed")
        _check(len(res["text"].encode("utf-8")) <= max(len(data) * 3, 64), "text view larger than its input allows")
    elif kind == "html.tables":
        _check(res.get("doc_sha256") == hashlib.sha256(data).hexdigest(), "table document bound to other bytes")
        _check(isinstance(res.get("tables"), list) and isinstance(res.get("facts"), list) and isinstance(res.get("status"), str), "table document malformed")
        # R03-51 xp (XP-ISO-TABLES-SCHEMA-01): only the fields, statuses and container types the worker writes (iso_worker, html.tables)
        _check(_TABLE_REQUIRED <= set(res) <= _TABLE_FIELDS and res["status"] in _TABLE_STATUSES and res.get("parser") == _TABLE_METHOD, "table document fields or status unexpected")
        _check(isinstance(res["contexts"], dict) and isinstance(res["units"], dict) and isinstance(res.get("text", ""), str) and len(res.get("text", "")) <= 400_000
               and isinstance(res.get("doc_unit_statements", []), list) and isinstance(res.get("reason", ""), str) and len(res.get("reason", "")) <= 200,
               "table document malformed")
        for t in res["tables"]:
            _check(isinstance(t, dict) and type(t.get("index")) is int, "table malformed")
        for f in res["facts"]:
            _check(isinstance(f, dict), "fact malformed")
    elif kind == "csv.dicts":
        _check(set(res) == {"fieldnames", "rows"} and (res["fieldnames"] is None or isinstance(res["fieldnames"], list)) and isinstance(res["rows"], list), "table text malformed")
        for r in res["rows"]:
            _check(isinstance(r, list) and all(isinstance(kv, list) and len(kv) == 2 and (kv[0] is None or isinstance(kv[0], str))
                                               and (kv[1] is None or isinstance(kv[1], str) or isinstance(kv[1], list) and all(isinstance(x, str) for x in kv[1])) for kv in r),
                   "table row malformed")
    elif kind == "xlsx.inspect":
        _check(set(res) == {"parts"} and isinstance(res["parts"], int) and not isinstance(res["parts"], bool) and 0 <= res["parts"] <= params["limits"]["parts"], "package summary malformed")
    elif kind == "xlsx.snapshot":
        _check(set(res) == {"sheets", "names", "external_links", "epoch"} and isinstance(res["sheets"], list) and isinstance(res["names"], list), "workbook snapshot malformed")
        n = 0
        for s_ in res["sheets"]:
            _check(isinstance(s_, dict) and isinstance(s_.get("title"), str) and s_.get("kind") in ("worksheet", "chartsheet"), "sheet malformed")
            for c in s_.get("cells") or []:
                n += 1
                _check(isinstance(c, list) and len(c) == 6 and isinstance(c[0], int) and isinstance(c[1], int) and 1 <= c[0] <= 1048576 and 1 <= c[1] <= 16384
                       and isinstance(c[2], list) and isinstance(c[3], str) and len(c[3]) <= 16 and isinstance(c[4], str), "cell malformed")
        _check(n <= params["max_cells"], "more cells than the limit")
    elif kind == "xlsx.write":
        _check(set(res) == {"bytes_b64", "sha256", "size"}, "rewritten workbook malformed")
        try:
            b = base64.b64decode(res["bytes_b64"], validate=True)
        except (ValueError, TypeError):
            raise _Bad("rewritten workbook not base64") from None
        _check(len(b) == res["size"] and hashlib.sha256(b).hexdigest() == res["sha256"], "rewritten workbook digest mismatch")
        res["bytes"] = b; del res["bytes_b64"]
    elif kind == "zip.read":
        if "bad_zip" in res:
            _check(set(res) == {"bad_zip"} and isinstance(res["bad_zip"], str) and len(res["bad_zip"]) <= 200, "archive result malformed"); return
        _check(set(res) == {"members"} and isinstance(res["members"], list) and len(res["members"]) <= params["max_members"], "archive result malformed")
        total = 0
        for m in res["members"]:
            _check(isinstance(m, dict) and isinstance(m.get("filename"), str) and isinstance(m.get("file_size"), int) and m["file_size"] >= 0, "member malformed")
            _member_shape(m, params)
            if "b64" in m:
                try:
                    b = base64.b64decode(m["b64"], validate=True)
                except (ValueError, TypeError):
                    raise _Bad("member not base64") from None
                _check(len(b) == m["file_size"] and hashlib.sha256(b).hexdigest() == m.get("sha256"), "member digest or size mismatch")
                total += len(b); m["bytes"] = b; del m["b64"]
        _check(total <= params["max_total_bytes"], "members over the total limit")
    elif kind == "wbfund.open":
        _check(set(res) == {"results"} and isinstance(res["results"], dict) and set(res["results"]) <= set(params["want"]), "funding workbook result malformed")
        for v in res["results"].values():
            _check(isinstance(v, dict) and len(v) == 1 and set(v) <= {"value", "refusal", "ambiguous"}, "funding workbook part malformed")
            for k_ in ("refusal", "ambiguous"):
                if k_ in v:
                    _check(isinstance(v[k_], list) and len(v[k_]) == 2 and all(isinstance(x, str) and len(x) <= 2000 for x in v[k_]), "funding workbook refusal malformed")
        if "sheet_paths" in res["results"] and "value" in res["results"]["sheet_paths"]:
            sp = res["results"]["sheet_paths"]["value"]
            _check(isinstance(sp, list) and len(sp) == 3, "sheet list malformed"); res["results"]["sheet_paths"]["value"] = tuple(sp)
    elif kind == "control":
        _check(isinstance(res, dict), "control result malformed")


_TABLE_METHOD = "htmltable/1"                                                       # tables.METHOD (the worker's parser label)
_TABLE_REQUIRED = frozenset({"parser", "doc_sha256", "status", "tables", "contexts", "units", "facts"})
_TABLE_FIELDS = _TABLE_REQUIRED | {"reason", "doc_unit_statements", "text"}
_TABLE_STATUSES = frozenset({"PARSED", "PARSE_ERROR", "DOCUMENT_TOO_LARGE", "TOO_MANY_TABLES", "TOO_MANY_CELLS"})
_MEMBER_INTS = ("file_size", "compress_size", "external_attr", "flag_bits", "compress_type", "CRC")
_MEMBER_FIELDS = frozenset(_MEMBER_INTS + ("filename", "date_time", "is_dir", "b64", "sha256", "withheld", "error", "message"))


def _member_shape(m: dict, params: dict):
    """R03-51 xp (XP-ISO-ZIP-SCHEMA-01): every field the archive view (iso_views.ZipArchive) reads is checked here, so a malformed
    member is a typed refusal (WORKER_OUTPUT_REJECTED) instead of a KeyError/TypeError in the application, and no worker-chosen text
    longer than the worker itself writes reaches a message. Member names are data: nothing in the application writes a file under them."""
    _check(set(m) <= _MEMBER_FIELDS and all(k in m for k in _MEMBER_INTS + ("filename", "date_time", "is_dir")), "member fields unexpected")
    _check(all(type(m[k]) is int and m[k] >= 0 for k in _MEMBER_INTS) and type(m["is_dir"]) is bool and len(m["filename"]) <= 65535, "member malformed")
    dt = m["date_time"]
    _check(isinstance(dt, list) and len(dt) == 6 and all(type(x) is int for x in dt) and 1980 <= dt[0] <= 2107 and 1 <= dt[1] <= 12 and 1 <= dt[2] <= 31
           and 0 <= dt[3] <= 23 and 0 <= dt[4] <= 59 and 0 <= dt[5] <= 59, "member date malformed")
    present = [k for k in ("b64", "withheld", "error") if k in m]
    _check(len(present) <= 1 and (not present or present == ["b64"] or "sha256" not in m), "member state ambiguous")
    if "b64" in m:
        _check(isinstance(m["b64"], str) and isinstance(m.get("sha256"), str) and m["file_size"] <= params["max_member_bytes"] and not m["is_dir"], "member body malformed")
    if "withheld" in m:
        _check(m["withheld"] is True and "message" not in m, "member malformed")
    if "error" in m:
        _check(isinstance(m["error"], str) and 0 < len(m["error"]) <= 64 and m["error"].replace("_", "").isalnum(), "member error malformed")
    if "message" in m:
        _check(m.get("error") == "BAD_ZIP" and isinstance(m["message"], str) and len(m["message"]) <= 200, "member message malformed")


# ---------------------------------------------------------------- PDF (pdftotext started confined, never by the application process itself)
def pdf_command(raw: bytes, argv_tail: list, *, cancel: threading.Event | None = None) -> tuple:
    """(state, stdout bytes) for pdftotext run under the confinement on the staged input. States as pdfsource._bounded."""
    _require()
    kind = "pdf.bbox" if "-bbox-layout" in argv_tail else "pdf.text"
    r = _confined(kind, raw, {}, argv_tail=argv_tail, cancel=cancel)
    if r["status"] == "TOOL_UNAVAILABLE":
        return "TOOL_UNAVAILABLE", b""
    if r["status"] == "CANCELLED":
        raise IsolationRefusal("WORKER_CANCELLED")
    if r["status"] == "WALL_TIME_EXCEEDED":
        return "TIMEOUT", b""
    if r["status"] == "OUTPUT_LIMIT_EXCEEDED" or len(r["stdout"]) > 32_000_000:
        return "OUTPUT_TOO_LARGE", b""
    if r["rc"] != 0:
        return "DERIVATION_FAILED", b""
    return "OK", r["stdout"]


# ---------------------------------------------------------------- typed helpers used by the product modules
def html_text(raw: bytes) -> str:
    return run("html.text", raw)["text"]


class CsvRows(list):
    """The rows csv.DictReader would yield (as dicts), with its .fieldnames; parsed by the protected reader."""
    fieldnames = None


def csv_dicts(text: str) -> CsvRows:
    res = run("csv.dicts", text.encode("utf-8", "surrogatepass"))
    out = CsvRows({k: v for k, v in r} for r in res["rows"]); out.fieldnames = res["fieldnames"]
    return out


def html_tables(raw: bytes) -> dict:
    return run("html.tables", raw)


def xlsx_inspect(data: bytes, filename: str, limits: dict, macro_parts) -> dict:
    return run("xlsx.inspect", data, {"filename": filename or "", "limits": dict(limits), "macro_parts": list(macro_parts)})


WB_MAX_CELLS = 2_000_000


def load_workbook(data: bytes, *, data_only: bool = False, keep_links: bool = True):
    from v9.delta import iso_views
    snap = run("xlsx.snapshot", data, {"data_only": bool(data_only), "keep_links": bool(keep_links), "max_cells": WB_MAX_CELLS})
    return iso_views.Workbook(snap)


def xlsx_write(data: bytes, changes: list) -> bytes:
    """A copy of the workbook with literal values written into (sheet, cell) targets (formula targets refused), or with every cached
    result dropped when `changes` is empty. The bytes come back from the worker; only the caller writes them."""
    return run("xlsx.write", data, {"changes": [[sh, ref, None if v is None else str(v)] for sh, ref, v in changes], "max_output_bytes": 128 * MiB, "scratch": "<scratch>"}, cache=False)["bytes"]


ZIP_LIMITS = {"max_members": 20_000, "max_member_bytes": 64 * MiB, "max_total_bytes": 96 * MiB}


def open_zip(data: bytes):
    from v9.delta import iso_views
    return iso_views.ZipArchive(run("zip.read", data, dict(ZIP_LIMITS)))


def wbfund_open(data: bytes, want=("structure", "cells", "projection", "sheet_paths")) -> dict:
    return run("wbfund.open", data, {"want": list(want)})["results"]


def descriptor() -> dict:
    """What the page and the evidence may show about this build's boundary (constants and identities; no probe)."""
    return {"broker": BROKER, "kinds": sorted(k for k in KINDS if k not in ("probe", "control")), "platform_support": "Linux with Landlock ABI >= 4; macOS with the system sandbox (sandbox-exec)",
            "backend": backend(), "fallback": "NONE (refuse before parsing)"}
