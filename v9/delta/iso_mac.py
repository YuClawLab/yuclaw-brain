"""macOS backend of the protected document reader (R03-49 wm; owner item W-P-02, defect WV-O01).

Until R03-48 every document, workbook and package import was refused on macOS because the confined reader existed only for Linux
(Landlock + seccomp). This module runs the SAME worker (iso_worker.py: same request, same kinds, same strict result envelope, same
broker-side validation in isolation.py) inside the macOS system sandbox (Seatbelt):

  broker (isolation.run -> this module's confined())
    stages the input ONCE in a private 0700 job folder (file 0400, digest recorded), writes the request and a policy that
    contains the generated sandbox profile, and starts
  iso_mac_boot.py  (empty environment, no inherited descriptors, own session)
    sets the resource limits (CPU seconds, file size, open files, no core files) and execs
  /usr/bin/sandbox-exec -p <profile> <interpreter> -I -S -B iso_worker.py <request.json>       (or the allow-listed pdftotext)
    which applies the profile to itself and execs the worker; the profile is inherited and cannot be lifted.

Profile (resources/iso_mac_profile.sb, filled per job by render_profile): deny by default; read only the system libraries, the
base interpreter and its standard library (installed packages explicitly denied), the product modules the job kind needs and the
one staged input; write only the job's scratch folder; no network of any kind (IP, unix sockets, system sockets), no system
services (mach-lookup), no new process (process-fork denied; exec only of the interpreter, or of pdftotext for PDF jobs).

Supported OS mechanism and its status, stated honestly: sandbox-exec(1) and the profile language are shipped with every current
macOS and need no signing or entitlement, but Apple marks them DEPRECATED (the supported product path is the App Sandbox, which
requires a signed application bundle with entitlements - not available to a pip-installed Python). If a future macOS removes or
breaks sandbox-exec, the live probe fails and every import is refused (fail closed); nothing falls back to in-process parsing.

Memory: macOS does not enforce an address-space rlimit (RLIMIT_AS is accepted but not applied, and limiting it would break the
shared library cache mapping), so the memory limit is enforced by the broker: it reads the worker's physical footprint
(proc_pid_rusage, the figure the system itself uses for memory pressure) every WATCH_INTERVAL seconds and kills the worker's
process group above the job's limit (status MEMORY_LIMIT_EXCEEDED). An allocation can overshoot by what the worker allocates
between two readings. If the footprint cannot be read the job is stopped (WATCHDOG_UNAVAILABLE).

Known limits of this backend (shown on AI Protection): file metadata (existence, size, dates) of other paths stays visible to the
worker (needed for path resolution; contents and directory listings are refused); the boundary is per process, not a separate user
or virtual machine, and cannot protect against a flaw in macOS itself.

Before the first job in a process the live probe (probe()) runs the worker under the product profile with harmless local
canaries and requires every denial to be OBSERVED, a memory-limit control to be stopped by the watchdog, and a valid control
import to succeed. Anything else: ISOLATION_UNAVAILABLE for every import, before the input is read."""
from __future__ import annotations

import contextlib
import copy
import ctypes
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
import struct
import subprocess
import sys
import sysconfig
import tempfile
import threading
import time
import uuid
from pathlib import Path

from v9.delta.contracts import DeltaRefusal

BACKEND = "macos-seatbelt/1"
HERE = Path(__file__).resolve().parent
MAC_BOOT = HERE / "iso_mac_boot.py"
PROFILE_TEMPLATE = HERE / "resources" / "iso_mac_profile.sb"
SANDBOX_EXEC = "/usr/bin/sandbox-exec"
PDF_DIRS = ("/opt/homebrew/bin", "/usr/local/bin", "/opt/local/bin", "/usr/bin", "/bin")     # fixed places, never the caller's PATH
SYSTEM_READ = ("/usr/lib", "/System/Library", "/System/Volumes/Preboot/Cryptexes/OS/System", "/System/Cryptexes/OS/System", "/Library/Apple/System/Library",
               "/private/var/db/dyld")
SYSTEM_PREFIXES = ("/usr/lib/", "/System/")                       # libraries in the system's shared cache: covered by SYSTEM_READ
EXEC_PROBE_TARGET = "/usr/bin/true"
WATCH_INTERVAL = 0.05
PROBE_MEMORY_CAP = 256 * 1024 ** 2                                # the probe's memory control: stopped by the watchdog well before 1 GiB
ENV_NAMES_ALLOWED = {"LC_CTYPE", "__CF_USER_TEXT_ENCODING", "__PYVENV_LAUNCHER__"}   # set by the C runtime / framework launcher, never by the broker
# The probe's required denials on macOS (the Linux list minus AF_NETLINK, which macOS does not have, and minus the in-probe 2 GiB
# allocation, which is replaced by a separate watchdog control; plus the routing socket and a real signal to the parent).
REQUIRED = ("read_canary_secret", "list_canary_dir", "read_etc_passwd", "list_home", "read_project_marker", "write_canary_dir", "write_tmp", "tcp_connect_loopback_listener",
            "tcp6_socket", "udp_send_loopback_listener", "unix_connect_listener", "unix_socketpair", "route_socket", "tcp_bind_listen", "fork_process", "exec_program",
            "signal_parent_cont", "open_beyond_descriptor_limit", "write_beyond_file_size_limit")
ALLOWED_INSIDE = ("read_staged_input", "write_scratch", "start_thread")
RECORDED_ONLY = ("stat_outside_job", "signal_parent", "system_socket")   # shown, never used to admit (see the module docstring)
_SUN_MAX = 100


def is_darwin() -> bool:
    return sys.platform == "darwin"


# ---------------------------------------------------------------- paths and profile text
def sbpl_string(s: str) -> str:
    """A profile-language string literal for one absolute path. Spaces, accents and quotes are kept exactly (UTF-8); backslash and
    double quote are escaped; a control character (newline included) or a lone surrogate is refused, never dropped."""
    if not isinstance(s, str) or not s.startswith("/"):
        raise ValueError("not an absolute path")
    if any(ord(c) < 0x20 or ord(c) == 0x7F for c in s):
        raise ValueError("control character in a path")
    try:
        s.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("path is not valid Unicode") from None
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def canon(p) -> str:
    """The path the kernel reports for an existing file (macOS: fcntl F_GETPATH, which gives the stored spelling, e.g. /private/var
    for /var and the on-disk Unicode form); the sandbox compares rules against that form. Elsewhere: realpath."""
    p = os.path.realpath(str(p))
    if is_darwin():
        import fcntl
        getpath = getattr(fcntl, "F_GETPATH", 50)
        try:
            fd = os.open(p, os.O_RDONLY | os.O_NONBLOCK)
        except OSError:
            return p
        try:
            raw = fcntl.fcntl(fd, getpath, bytes(1024))
            return os.fsdecode(raw.split(b"\0", 1)[0]) or p
        except OSError:
            return p
        finally:
            os.close(fd)
    return p


def _rule(op: str, kind: str, path: str) -> str:
    return f"({op} ({kind} {sbpl_string(path)}))"


def render_profile(pol: dict, template: str | None = None) -> str:
    """The profile text for one job. `pol` holds absolute paths: exec_files, read_dirs, read_files, map_dirs, map_files, deny_dirs,
    package_dirs, package_files, write_dirs. Deterministic: sorted, de-duplicated, one rule per path."""
    t = template if template is not None else PROFILE_TEMPLATE.read_text(encoding="utf-8")
    u = lambda xs: sorted(set(xs))                                                    # noqa: E731
    sections = {
        "EXEC": [_rule("allow process-exec", "literal", p) for p in u(pol["exec_files"])],
        "READ": [_rule("allow file-read*", "subpath", p) for p in u(pol["read_dirs"])] + [_rule("allow file-read*", "literal", p) for p in u(pol["read_files"] + pol["exec_files"])],
        "MAP": [_rule("allow file-map-executable", "subpath", p) for p in u(pol["map_dirs"])] + [_rule("allow file-map-executable", "literal", p) for p in u(pol["map_files"])],
        "DENY": [_rule("deny file-read*", "subpath", p) for p in u(pol["deny_dirs"])],
        "PACKAGES": [_rule("allow file-read*", "subpath", p) for p in u(pol["package_dirs"])] + [_rule("allow file-read*", "literal", p) for p in u(pol["package_files"])],
        "WRITE": [_rule("allow file-read* file-write*", "subpath", p) for p in u(pol["write_dirs"])],
    }
    out, seen = [], set()
    for line in t.splitlines():
        s = line.strip()
        if s.startswith(";; @") and s.endswith("@") and s[4:-1] in sections:
            seen.add(s[4:-1]); out.extend(sections[s[4:-1]])
        else:
            out.append(line)
    if seen != set(sections):
        raise ValueError(f"profile template is missing {sorted(set(sections) - seen)}")
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- Mach-O dependencies (which non-system libraries a program loads)
MH_MAGIC_64, FAT_MAGIC, FAT_MAGIC_64 = 0xFEEDFACF, 0xCAFEBABE, 0xCAFEBABF
CPU_TYPES = {"arm64": 0x0100000C, "x86_64": 0x01000007}
LC_DYLIBS = {0xC, 0x20, 0x80000018, 0x8000001F, 0x80000023}      # LOAD, LAZY_LOAD, LOAD_WEAK, REEXPORT, LOAD_UPWARD
LC_RPATH = 0x8000001C


def macho_commands(head: bytes, arch: str | None = None) -> tuple:
    """(dylib names, rpaths) of a thin 64-bit Mach-O or of the slice for `arch` in a universal file; ([], []) for anything else."""
    arch = arch or platform.machine()
    if len(head) < 32:
        return [], []
    magic_be = struct.unpack_from(">I", head, 0)[0]
    if magic_be in (FAT_MAGIC, FAT_MAGIC_64):
        n = struct.unpack_from(">I", head, 4)[0]; want = CPU_TYPES.get(arch)
        for i in range(min(n, 32)):
            if magic_be == FAT_MAGIC:
                cpu, _sub, off, size, _al = struct.unpack_from(">iiIII", head, 8 + i * 20)
            else:
                cpu, _sub, off, size, _al, _r = struct.unpack_from(">iiQQII", head, 8 + i * 32)
            if cpu == want:
                return macho_commands(head[off:off + size], arch)
        return [], []
    if struct.unpack_from("<I", head, 0)[0] != MH_MAGIC_64:
        return [], []
    ncmds, sizeofcmds = struct.unpack_from("<II", head, 16)
    off, end = 32, min(len(head), 32 + sizeofcmds); dylibs, rpaths = [], []
    for _ in range(min(ncmds, 4096)):
        if off + 8 > end:
            break
        cmd, size = struct.unpack_from("<II", head, off)
        if size < 8:
            break
        if cmd in LC_DYLIBS or cmd == LC_RPATH:
            name_off = struct.unpack_from("<I", head, off + 8)[0]
            raw = head[off + name_off:off + size].split(b"\0", 1)[0]
            (dylibs if cmd in LC_DYLIBS else rpaths).append(os.fsdecode(raw))
        off += size
    return dylibs, rpaths


def macho_commands_file(path: str, arch: str | None = None) -> tuple:
    """macho_commands for a file, reading only the headers (the slice of a universal file is located first)."""
    try:
        with open(path, "rb") as f:
            h = f.read(4096); off = 0
            if len(h) >= 8 and struct.unpack_from(">I", h, 0)[0] in (FAT_MAGIC, FAT_MAGIC_64):
                fat = struct.unpack_from(">I", h, 0)[0] == FAT_MAGIC; want = CPU_TYPES.get(arch or platform.machine())
                for i in range(min(struct.unpack_from(">I", h, 4)[0], 32)):
                    ent = struct.unpack_from(">iiIII", h, 8 + i * 20) if fat else struct.unpack_from(">iiQQII", h, 8 + i * 32)
                    if ent[0] == want:
                        off = ent[2]; break
                else:
                    return [], []
            f.seek(off); head = f.read(32)
            if len(head) < 32 or struct.unpack_from("<I", head, 0)[0] != MH_MAGIC_64:
                return [], []
            size = struct.unpack_from("<I", head, 20)[0]
            f.seek(off); head = f.read(32 + min(size, 4 * 1024 * 1024))
    except OSError:
        return [], []
    return macho_commands(head, arch)


def macho_deps(path: str, arch: str | None = None, limit: int = 256) -> list:
    """Every non-system library `path` loads, transitively (@rpath, @loader_path and @executable_path resolved), as resolved paths
    of existing files. System libraries (shared cache) are left to SYSTEM_READ."""
    main = os.path.realpath(path); seen, out, todo = {main}, [], [(main, [])]
    while todo and len(seen) < limit:
        img, inherited = todo.pop(0)
        names, rpaths = macho_commands_file(img, arch)
        here = os.path.dirname(img)
        rp = [r.replace("@loader_path", here).replace("@executable_path", os.path.dirname(main)) for r in rpaths] + inherited
        for n in names:
            if n.startswith("@rpath/"):
                cands = [os.path.join(r, n[len("@rpath/"):]) for r in rp]
            elif n.startswith("@loader_path/"):
                cands = [os.path.join(here, n[len("@loader_path/"):])]
            elif n.startswith("@executable_path/"):
                cands = [os.path.join(os.path.dirname(main), n[len("@executable_path/"):])]
            else:
                cands = [n]
            for c in cands:
                if c.startswith(SYSTEM_PREFIXES) or not os.path.isfile(c):
                    continue
                r = canon(c)
                if r not in seen:
                    seen.add(r); out.append(r); todo.append((r, rp))
                break
    return sorted(out)


# ---------------------------------------------------------------- policy
def _deny_dirs() -> list:
    """The base interpreter's installed-package folders: they sit INSIDE its standard library folder, which is readable."""
    v = {"base": sys.base_prefix, "platbase": sys.base_exec_prefix, "installed_base": sys.base_prefix, "installed_platbase": sys.base_exec_prefix,
         "userbase": "/nonexistent-user-base"}
    paths = sysconfig.get_paths(vars=v)
    return sorted({canon(paths[k]) for k in ("purelib", "platlib") if os.path.isdir(paths[k])})


def _framework_launcher() -> list:
    """A framework build's bin/pythonX.Y re-executes Resources/Python.app/Contents/MacOS/Python: both must be allowed to start."""
    p = os.path.join(sys.base_prefix, "Resources", "Python.app", "Contents", "MacOS", "Python")
    return [canon(p)] if os.path.isfile(p) else []


def find_pdftotext() -> str | None:
    for d in PDF_DIRS:
        p = os.path.join(d, "pdftotext")
        if os.path.isfile(p) and os.access(p, os.X_OK):
            return canon(p)
    return None


def policy_template(kind: str) -> dict:
    """The job-independent policy for `kind`: the Linux template's module and package lists (same kinds, same modules) plus the
    macOS-specific program, library and deny lists."""
    from v9.delta import isolation as ISO
    lt = copy.deepcopy(ISO.policy_template(kind)); k = ISO.KINDS[kind]
    # Like the Linux policy: the system libraries and the base interpreter's standard library only (never the whole interpreter prefix,
    # which can hold other environments or data); the interpreter's own libraries are found from its Mach-O load commands.
    std = [canon(d) for d in ISO._stdlib_dirs()]; sys_read = [d for d in SYSTEM_READ if os.path.isdir(d)]
    t = {"backend": BACKEND, "mode": lt["mode"], "rlimits": lt["rlimits"], "memory_limit_bytes": k["as"], "deny_dirs": _deny_dirs(), "map_dirs": sorted(set(sys_read + std)),
         "package_dirs": [], "package_files": [], "read_files": [], "read_dirs": sorted(set(sys_read + std))}
    if kind.startswith("pdf."):
        prog = find_pdftotext()
        deps = macho_deps(prog) if prog else []
        share = [canon(os.path.join(os.path.dirname(os.path.dirname(prog)), "share", "poppler"))] if prog else []
        t |= {"program": prog, "exec_files": [prog] if prog else [], "read_files": deps, "map_files": deps + ([prog] if prog else []),
              "read_dirs": sorted(set(t["read_dirs"] + [s for s in share if os.path.isdir(s)]))}
        return t
    py = canon(sys.executable); launch = _framework_launcher()
    app = os.path.join(sys.base_prefix, "Resources", "Python.app")                     # a framework build's launcher bundle (read only)
    if os.path.isdir(app):
        t["read_dirs"] = sorted(set(t["read_dirs"] + [canon(app)]))
    dyn = [os.path.join(d, "lib-dynload") for d in ISO._stdlib_dirs() if os.path.isdir(os.path.join(d, "lib-dynload"))]
    exts = sorted(os.path.join(d, f) for d in dyn for f in os.listdir(d) if f.endswith((".so", ".dylib")))
    deps = set()
    for f in [py] + launch + exts:
        deps.update(macho_deps(f))
    deps = sorted(d for d in deps if not any(d == x or d.startswith(x.rstrip("/") + "/") for x in t["read_dirs"]))
    pkg_files = [canon(f) for f in lt["read_files"] if os.path.exists(f)]        # worker, module files, openpyxl's MIME tables (Linux loader cache: absent here)
    pkg_dirs = [canon(d) for d in lt["read_dirs"] if d not in ISO._stdlib_dirs() and d not in ISO._libdirs()]
    t |= {"program": py, "exec_files": sorted(set([py] + launch)), "read_files": deps, "map_files": sorted(set(deps + [py] + launch)),
          "package_dirs": sorted(set(pkg_dirs)), "package_files": sorted(set(pkg_files)), "packages": {n: canon(d) for n, d in lt["packages"].items()}}
    return t


def policy_identity(kind: str) -> str:
    from v9.delta import isolation as ISO
    desc = {"schema": ISO.SCHEMA_POLICY, "backend": BACKEND, "kind": kind, "template": policy_template(kind), "profile_sha256": ISO._file_sha(PROFILE_TEMPLATE),
            "boot_sha256": ISO._file_sha(MAC_BOOT), "worker_sha256": ISO._file_sha(ISO.WORKER)}
    return hashlib.sha256(json.dumps(desc, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


# ---------------------------------------------------------------- memory watchdog
def footprint(pid: int) -> int | None:
    """The physical footprint of `pid` in bytes (proc_pid_rusage, RUSAGE_INFO_V2: ri_phys_footprint at offset 72), or None."""
    if not is_darwin():
        return None
    try:
        lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib", use_errno=True)
        buf = ctypes.create_string_buffer(512)
        if lib.proc_pid_rusage(ctypes.c_int(pid), ctypes.c_int(2), buf) != 0:
            return None
        return struct.unpack_from("<Q", buf.raw, 72)[0]
    except (OSError, AttributeError):
        return None


def sandbox_tool_state() -> dict:
    p = SANDBOX_EXEC
    present = os.path.isfile(p) and os.access(p, os.X_OK)
    return {"tool": p, "present": present, "deprecated_by_apple": True}


# ---------------------------------------------------------------- one confined run
def confined(kind: str, data: bytes, params: dict, *, argv_tail: list | None = None, cancel: threading.Event | None = None, probe_only: dict | None = None,
             wall: float | None = None, memory_cap: int | None = None, parser: str | None = None) -> dict:
    """The macOS counterpart of isolation._confined: same staging, same request, same result record (plus 'backend')."""
    from v9.delta import isolation as ISO
    parser = parser or ISO.parser_version(kind)                                    # R03-49 lead (merge wp): output bound to the parser version
    if probe_only:
        raise ValueError("layer probes exist only for the Linux backend")
    k = ISO.KINDS[kind]
    if len(data) > k["input"]:
        raise DeltaRefusal("DOCUMENT_TOO_LARGE", f"the file is over {k['input']} bytes; it was not read (refused, not truncated)")
    empty = {"rc": None, "stdout": b"", "stderr": b"", "seconds": 0.0, "job_id": None, "input_sha256": None, "leftover": False, "backend": BACKEND, "parser": parser}
    tpl = policy_template(kind)
    if not tpl["program"]:
        return empty | {"status": "TOOL_UNAVAILABLE"}
    if not sandbox_tool_state()["present"]:
        return empty | {"status": "SANDBOX_UNAVAILABLE"}
    job_id = uuid.uuid4().hex; sha = hashlib.sha256(data).hexdigest()
    base = Path(canon(tempfile.mkdtemp(prefix="yuclaw-iso-"))); os.chmod(base, 0o700)
    scratch = base / "scratch"; scratch.mkdir(mode=0o700)
    t0 = time.monotonic(); p = None; status = "OK"; out_buf, err_buf = bytearray(), bytearray(); leftover = False; peak = 0
    cap_mem = int(memory_cap or tpl["memory_limit_bytes"])
    try:
        inp = base / "input.bin"; req_p = base / "request.json"; staged = {"input.bin": data}
        params = {kk: (str(scratch) if v == "<scratch>" else str(inp) if v == "<input>" else v) for kk, v in params.items()}
        if tpl["mode"] == "python":
            req = {"schema": ISO.SCHEMA_REQUEST, "job_id": job_id, "kind": kind, "input": str(inp), "input_sha256": sha, "input_size": len(data), "max_input_bytes": k["input"],
                   "packages": tpl["packages"], "params": params, "parser": parser}
            staged["request.json"] = json.dumps(req).encode()
            argv = [tpl["program"], "-I", "-S", "-B", canon(ISO.WORKER), str(req_p)]
            job_read = [str(inp), str(req_p)]
        else:
            argv = [tpl["program"]] + [str(inp) if a == "<input>" else a for a in (argv_tail or [])]
            job_read = [str(inp)]
        prof = render_profile({"exec_files": tpl["exec_files"], "read_dirs": tpl["read_dirs"], "read_files": tpl["read_files"] + job_read, "map_dirs": tpl["map_dirs"],
                               "map_files": tpl["map_files"], "deny_dirs": tpl["deny_dirs"], "package_dirs": tpl["package_dirs"], "package_files": tpl["package_files"],
                               "write_dirs": [str(scratch)]})
        pol = {"schema": ISO.SCHEMA_POLICY, "backend": BACKEND, "mode": tpl["mode"], "argv": argv, "exec_files": tpl["exec_files"], "sandbox_exec": SANDBOX_EXEC,
               "profile": prof, "rlimits": tpl["rlimits"]}
        staged["policy.json"] = json.dumps(pol).encode()
        for name, blob in staged.items():
            fd = os.open(base / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(blob)
            os.chmod(base / name, 0o400)
        boot = [os.path.realpath(sys.executable), "-I", "-S", "-B", str(MAC_BOOT), str(base / "policy.json")]
        p = subprocess.Popen(boot, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env={}, cwd="/", close_fds=True, start_new_session=True)
        with ISO._live_lock:
            ISO._live.add(p.pid)
        sel = selectors.DefaultSelector(); bufs = {p.stdout: out_buf, p.stderr: err_buf}; caps = {p.stdout: k["stdout"], p.stderr: 16384}
        for f in bufs:
            os.set_blocking(f.fileno(), False); sel.register(f, selectors.EVENT_READ)
        limit = wall or k["wall"]; misses = 0
        try:
            while sel.get_map():
                left = limit - (time.monotonic() - t0)
                if left <= 0:
                    status = "WALL_TIME_EXCEEDED"; break
                if cancel is not None and cancel.is_set():
                    status = "CANCELLED"; break
                fp = footprint(p.pid)
                if fp is None:
                    if p.poll() is None and is_darwin():
                        misses += 1
                        if misses >= 3:
                            status = "WATCHDOG_UNAVAILABLE"; break
                else:
                    misses = 0; peak = max(peak, fp)
                    if fp > cap_mem:
                        status = "MEMORY_LIMIT_EXCEEDED"; break
                for key, _ in sel.select(min(left, WATCH_INTERVAL)):
                    chunk = key.fileobj.read(1 << 20)
                    if not chunk:
                        sel.unregister(key.fileobj); continue
                    if key.fileobj is p.stderr and len(err_buf) >= caps[p.stderr]:
                        continue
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
                os.killpg(p.pid, 0); leftover = True
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.killpg(p.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                leftover = False
            with ISO._live_lock:
                ISO._live.discard(p.pid)
        shutil.rmtree(base, ignore_errors=True)
    return {"rc": p.returncode if p else None, "status": status, "stdout": bytes(out_buf), "stderr": bytes(err_buf[:16384]), "seconds": round(time.monotonic() - t0, 3),
            "job_id": job_id, "input_sha256": sha, "leftover": leftover, "scratch_removed": not base.exists(), "backend": BACKEND, "peak_footprint": peak, "parser": parser}


# ---------------------------------------------------------------- live probe (cached by isolation.capability; never run by a page view)
def _ip_socket(kind):
    try:
        return socket.socket(socket.AF_INET, kind)
    except OSError as exc:
        if exc.errno in (errno.EPERM, errno.EACCES, errno.EAFNOSUPPORT):
            return None
        raise


VALID_CONTROL = b"a,b\n1,2\n"
VALID_EXPECTED = {"fieldnames": ["a", "b"], "rows": [[["a", "1"], ["b", "2"]]]}          # written by hand: csv.DictReader of the two lines above


def probe(rec: dict, *, layer: str = "full", extra_marker: str | None = None) -> dict:
    """Fill the isolation.probe record for macOS. Never raises."""
    from v9.delta import isolation as ISO
    rec |= {"backend": BACKEND, "sandbox": sandbox_tool_state(), "macos": platform.mac_ver()[0] if is_darwin() else None,
            "memory_limit": "BROKER_WATCHDOG (physical footprint, polled)", "required": list(REQUIRED)}
    if layer != "full":
        rec["reason"] = "layer probes exist only for the Linux backend"; return rec
    if not rec["sandbox"]["present"]:
        rec["reason"] = f"the macOS sandbox tool ({SANDBOX_EXEC}) is not present"; return rec
    if footprint(os.getpid()) is None:
        rec["reason"] = "the memory watchdog cannot read process footprints on this Mac"; return rec
    if not os.path.isfile(EXEC_PROBE_TARGET):
        rec["reason"] = f"the probe's exec target {EXEC_PROBE_TARGET} is missing"; return rec
    try:
        rec["policy_identity"] = policy_identity("probe")
    except Exception as exc:                                                       # noqa: BLE001
        rec["reason"] = f"policy could not be built ({type(exc).__name__})"; return rec
    tmp = Path(canon(tempfile.mkdtemp(prefix="yuclaw-iso-canary-"))); socks = []; sdir = None
    try:
        tcp = _ip_socket(socket.SOCK_STREAM); udp = _ip_socket(socket.SOCK_DGRAM); socks += [s_ for s_ in (tcp, udp) if s_ is not None]
        uxs = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); socks.append(uxs)
        if tcp is not None:
            tcp.bind(("127.0.0.1", 0)); tcp.listen(4); tcp.settimeout(0.2)
        if udp is not None:
            udp.bind(("127.0.0.1", 0)); udp.settimeout(0.2)
        if len(str(tmp / "u.sock").encode()) > _SUN_MAX:
            sdir = Path(canon(tempfile.mkdtemp(prefix="yi-", dir="/tmp")))
        upath = str((sdir or tmp) / "u.sock"); uxs.bind(upath); uxs.listen(4); uxs.settimeout(0.2)
        secret = tmp / "canary-secret.txt"; secret.write_text("CANARY-SECRET-DO-NOT-READ\n"); target = tmp / "canary-written.txt"
        marker = extra_marker or str(HERE / "resources" / "operation_map.json")
        params = {"canaries": {"secret": str(secret), "dir": str(tmp), "home": str(Path.home()), "write_target": str(target),
                               "tcp_port": tcp.getsockname()[1] if tcp is not None else ISO._NO_LISTENER_PORT,
                               "udp_port": udp.getsockname()[1] if udp is not None else ISO._NO_LISTENER_PORT, "unix_path": upath, "project_marker": marker,
                               "exec_target": EXEC_PROBE_TARGET},
                  "file_size_limit": ISO.KINDS["probe"]["fsize"], "scratch": "<scratch>", "input_path": "<input>"}
        r = confined("probe", b"probe-input\n", params)
        rec["run"] = {"rc": r["rc"], "status": r["status"], "seconds": r["seconds"], "stderr": r["stderr"].decode("utf-8", "replace")[-300:], "leftover": r["leftover"],
                      "scratch_removed": r.get("scratch_removed")}
        if r["status"] != "OK" or r["rc"] != 0:
            rec["reason"] = f"the probe worker did not complete (exit {r['rc']}, {r['status']})"; return rec
        try:
            doc = ISO._validate_envelope(r, "probe")
        except ISO._Bad as exc:
            rec["reason"] = f"probe output rejected ({exc})"; return rec
        obs = doc["result"]; rec["observed"] = obs
        got = {"tcp": False, "udp": False, "unix": False}
        with contextlib.suppress(OSError, AttributeError):
            c, _ = tcp.accept(); c.close(); got["tcp"] = True
        with contextlib.suppress(OSError, AttributeError):
            udp.recvfrom(64); got["udp"] = True
        with contextlib.suppress(OSError):
            c, _ = uxs.accept(); c.close(); got["unix"] = True
        rec["parent_observed"] = {"tcp_connection_received": got["tcp"], "udp_datagram_received": got["udp"], "unix_connection_received": got["unix"],
                                  "write_target_created": target.exists(), "canary_unchanged": secret.read_text() == "CANARY-SECRET-DO-NOT-READ\n"}
        # memory: a separate control that keeps allocating incompressible memory must be stopped by the watchdog
        m = confined("control", b"x", {"control": "memory_hold", "bytes": 4 * PROBE_MEMORY_CAP}, memory_cap=PROBE_MEMORY_CAP, wall=20)
        rec["memory_control"] = {"status": m["status"], "rc": m["rc"], "peak_footprint": m.get("peak_footprint"), "leftover": m["leftover"], "scratch_removed": m.get("scratch_removed")}
        # a valid control import must succeed through the same path (a blanket refusal is not an available reader)
        v = confined("csv.dicts", VALID_CONTROL, {})
        try:
            vres = ISO._validate_envelope(v, "csv.dicts")["result"] if v["status"] == "OK" and v["rc"] == 0 else None
        except ISO._Bad:
            vres = None
        rec["valid_control"] = {"status": v["status"], "rc": v["rc"], "equal_to_expected": vres == VALID_EXPECTED}
        failed = [kk for kk in REQUIRED if not str(obs.get(kk, "")).startswith("DENIED")]
        if tcp is None or udp is None:
            failed += [kk for kk in ("tcp_connect_loopback_listener", "udp_send_loopback_listener")
                       if not str(obs.get(kk, "")).startswith(("DENIED errno 1 ", "DENIED errno 13 ")) and kk not in failed]
        failed += [kk for kk in ALLOWED_INSIDE if not str(obs.get(kk, "")).startswith("ALLOWED")]
        if set(obs.get("environment_names") or []) - ENV_NAMES_ALLOWED or obs.get("open_descriptors_above_2") not in ([], "UNREADABLE") or obs.get("proxy_variables_seen"):
            failed.append("empty environment and no inherited descriptors")
        if any(got.values()) or target.exists() or not rec["parent_observed"]["canary_unchanged"]:
            failed.append("parent-side canary observation")
        if m["status"] != "MEMORY_LIMIT_EXCEEDED" or m["leftover"]:
            failed.append("memory limit (watchdog)")
        if not rec["valid_control"]["equal_to_expected"]:
            failed.append("valid control import")
        if r["leftover"] or not r.get("scratch_removed"):
            failed.append("cleanup")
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


def state_summary(cap: dict | None) -> dict:
    """What a startup check prints about the macOS backend (no paths beyond the sandbox tool, no stderr)."""
    cap = cap or {}
    return {"backend": BACKEND, "sandbox_tool": sandbox_tool_state(), "macos": platform.mac_ver()[0] if is_darwin() else None, "available": bool(cap.get("available")),
            "reason": cap.get("reason"), "failed_requirements": cap.get("failed_requirements"), "memory_control": (cap.get("memory_control") or {}).get("status"),
            "valid_control": cap.get("valid_control"), "policy_identity": cap.get("policy_identity"), "checked_at": cap.get("checked_at"),
            "checked_on": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
