"""Self-applied outbound-connection lock for the offline product server (R03-48 wp, order s17 last bullet; U01/L04 rows).

Opt-in (`serve --egress-lock` or YUCLAW_EGRESS_LOCK=1; the default is unchanged pending the owner's decision W-P-01). Applied by the
server process to ITSELF after it has bound its loopback UI socket and before it starts any thread, so every request thread and
every program it starts later inherits it; nothing on the machine outside this process changes (no firewall rule, no setting).

  Landlock network (ABI >= 4)  TCP connect and TCP bind are refused for every port. The UI socket was bound before the lock, so
                               the server keeps accepting browser connections on it; it can open no new listener and no outbound
                               TCP connection, including to a local relay or proxy on 127.0.0.1 (for example a port-1082 proxy).
  Landlock scope (ABI >= 6)    connecting to an abstract unix socket outside this process tree is refused.
  seccomp (TSYNC, all threads) socket() is allowed only for AF_INET/AF_INET6 SOCK_STREAM with protocol 0 or TCP (Landlock then
                               refuses their connect and bind); AF_UNIX (R03-49 wp: a pathname unix-socket relay on this computer is
                               no longer reachable), UDP, raw, netlink, packet and every other family return EPERM; socketpair() and
                               io_uring return EPERM.
What stays possible, stated: the already-bound UI listener (accept() on it). Workbook recalculation with LibreOffice needs local unix
sockets between its own processes, so a locked server does not start it (xlupdate.recalc refuses with RECALC_LOCKED, EN/FR); the copy is
still written and checked, and its formulas are recalculated when opened in a spreadsheet program. Explicitly authorized public-source retrieval is a
separate operator command run in its own process; a locked server cannot perform it. After the lock a live self-check runs against
a canary listener this process opened before locking; the result is kept in memory and shown on AI Protection with its time."""
from __future__ import annotations

import contextlib
import copy
import ctypes
import datetime
import errno
import platform
import socket
import struct
import sys
import threading

SCHEMA = "yuclaw.egress-lock/1"
_SYS_CREATE, _SYS_ADD_RULE, _SYS_RESTRICT = 444, 445, 446
# R03-52 xp (XP-SRV-WRITE-01): Landlock filesystem rights that WRITE or REMOVE (reading and executing are not restricted by this rule set)
_FS_WRITE_FILE, _FS_REMOVE_DIR, _FS_REMOVE_FILE = 1 << 1, 1 << 4, 1 << 5
_FS_MAKE = (1 << 6) | (1 << 7) | (1 << 8) | (1 << 9) | (1 << 10) | (1 << 11) | (1 << 12)       # char, dir, reg, sock, fifo, block, sym
_FS_REFER, _FS_TRUNCATE = 1 << 13, 1 << 14
_RULE_PATH_BENEATH = 1
_NET_BIND_TCP, _NET_CONNECT_TCP, _SCOPE_ABSTRACT_UNIX = 1 << 0, 1 << 1, 1 << 0
NR = {"aarch64": {"socket": 198, "socketpair": 199, "io_uring_setup": 425}, "x86_64": {"socket": 41, "socketpair": 53, "io_uring_setup": 425}}
AUDIT = {"aarch64": 0xC00000B7, "x86_64": 0xC000003E}
ALLOW, KILL, EPERM = 0x7FFF0000, 0x80000000, 0x00050000 | errno.EPERM
SECCOMP_SET_MODE_FILTER, SECCOMP_FILTER_FLAG_TSYNC = 1, 1
NR_SECCOMP = {"aarch64": 277, "x86_64": 317}
STATE: dict = {}
_lock = threading.Lock()


def _now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def requested(flag: bool | None = None, profile: str | None = None) -> bool:
    import os
    return bool(flag) or os.environ.get("YUCLAW_EGRESS_LOCK") == "1" or profile_of(profile) == "private"


# R03-49 wp (order s4, owner item W-P-01 still open): a PRIVATE profile, selected explicitly (`start/serve --profile private` or
# YUCLAW_PROFILE=private), that is locked from the first request: the outbound lock is REQUIRED (the server is not started when it
# cannot be applied: no silent fallback to an unlocked server), the UI listens on loopback only, the process runs with YUCLAW_OFFLINE=1
# (public-source retrieval deferred), local unix sockets are refused and LibreOffice recalculation is not started. The customer default
# ("default") is unchanged: no lock unless --egress-lock is given. An unknown profile name is refused, never treated as default.
PROFILES = ("default", "private")


def profile_of(profile: str | None = None) -> str:
    import os
    v = profile if profile is not None else (os.environ.get("YUCLAW_PROFILE") or "default")
    if v not in PROFILES:
        raise ValueError(f"unknown profile {v!r} (known: {', '.join(PROFILES)})")
    return v


def program(arch: str) -> bytes:
    nr = NR[arch]; LD, JEQ, JSET, RET = 0x20, 0x15, 0x45, 0x06
    ins = [(LD, 0, 0, 4), (JEQ, 1, 0, AUDIT[arch]), (RET, 0, 0, KILL), (LD, 0, 0, 0)]
    if arch == "x86_64":
        ins += [(0x35, 0, 1, 0x40000000), (RET, 0, 0, KILL)]
    ins += [(JEQ, 0, 1, nr["io_uring_setup"]), (RET, 0, 0, EPERM)]
    ins += [(JEQ, 0, 1, nr["socketpair"]), (RET, 0, 0, EPERM)]           # R03-49 wp: no local socket pairs
    ins += [(JEQ, 1, 0, nr["socket"]), (RET, 0, 0, ALLOW)]                # not socket(): allowed (Landlock governs connect/bind)
    # socket(domain=args[0], type=args[1], protocol=args[2]); R03-49 wp: AF_UNIX is no longer allowed (SERVER-UNIX-RELAY)
    ins += [(LD, 0, 0, 16),
            (JEQ, 1, 0, socket.AF_INET), (JEQ, 0, 6, socket.AF_INET6),
            (LD, 0, 0, 24), (0x54, 0, 0, 0xF), (JEQ, 0, 3, socket.SOCK_STREAM),     # type & 0xf == SOCK_STREAM (flags masked)
            (LD, 0, 0, 32), (JEQ, 2, 0, 0), (JEQ, 1, 0, socket.IPPROTO_TCP),
            (RET, 0, 0, EPERM), (RET, 0, 0, ALLOW)]
    return b"".join(struct.pack("HBBI", *i) for i in ins)


def fs_write_mask(abi: int) -> int:
    return _FS_WRITE_FILE | _FS_REMOVE_DIR | _FS_REMOVE_FILE | _FS_MAKE | (_FS_REFER if abi >= 2 else 0) | (_FS_TRUNCATE if abi >= 3 else 0)


class WriteLimitError(OSError):
    """R03-52 xp: the file-write limit could not be established or its self-check saw a forbidden write succeed."""


def _add_path_rules(libc, rfd: int, abi: int, dirs, files) -> list:
    import os
    mask = fs_write_mask(abi); file_mask = _FS_WRITE_FILE | (_FS_TRUNCATE if abi >= 3 else 0); added = []
    for path, m, flags in [(d, mask, os.O_DIRECTORY) for d in dirs] + [(f, file_mask, 0) for f in files]:
        try:
            pfd = os.open(path, os.O_PATH | os.O_CLOEXEC | flags)
        except OSError as exc:
            raise WriteLimitError(f"write location not openable ({type(exc).__name__})") from None
        try:
            attr = struct.pack("=Qi", m, pfd)
            if libc.syscall(_SYS_ADD_RULE, rfd, _RULE_PATH_BENEATH, ctypes.c_char_p(attr), 0) != 0:
                raise WriteLimitError(f"landlock_add_rule failed (errno {ctypes.get_errno()})")
        finally:
            os.close(pfd)
        added.append(path)
    return added


def _landlock(libc, write_scope: dict | None = None) -> dict:
    abi = libc.syscall(_SYS_CREATE, None, 0, 1)
    if abi < 4:
        raise OSError(f"Landlock ABI {max(abi, 0)} cannot restrict TCP (4 or later is required)")
    scoped = _SCOPE_ABSTRACT_UNIX if abi >= 6 else 0
    fs = fs_write_mask(abi) if write_scope is not None else 0
    attr = struct.pack("QQQ", fs, _NET_BIND_TCP | _NET_CONNECT_TCP, scoped)[: 16 if abi < 6 else 24]
    fd = libc.syscall(_SYS_CREATE, ctypes.c_char_p(attr), ctypes.c_size_t(len(attr)), 0)
    if fd < 0:
        raise OSError(f"landlock_create_ruleset failed (errno {ctypes.get_errno()})")
    added = []
    try:
        if write_scope is not None:
            added = _add_path_rules(libc, fd, abi, write_scope["dirs"], write_scope.get("files", ()))
        if libc.prctl(38, 1, 0, 0, 0) != 0:
            raise OSError("PR_SET_NO_NEW_PRIVS failed")
        if libc.syscall(_SYS_RESTRICT, fd, 0) != 0:
            raise OSError(f"landlock_restrict_self failed (errno {ctypes.get_errno()})")
    finally:
        import os
        os.close(fd)
    return {"landlock_abi": abi, "tcp_rules": True, "abstract_unix_scope": bool(scoped)} | ({"fs_write_rules": True, "fs_write_mask": fs, "write_locations": len(added)} if write_scope is not None else {})


def _seccomp(libc, arch: str):
    raw = program(arch); buf = ctypes.create_string_buffer(raw, len(raw))

    class Fprog(ctypes.Structure):
        _fields_ = [("len", ctypes.c_ushort), ("filter", ctypes.c_void_p)]
    fp = Fprog(len(raw) // 8, ctypes.cast(buf, ctypes.c_void_p))
    if libc.prctl(38, 1, 0, 0, 0) != 0:
        raise OSError("PR_SET_NO_NEW_PRIVS failed")
    if libc.syscall(NR_SECCOMP[arch], SECCOMP_SET_MODE_FILTER, SECCOMP_FILTER_FLAG_TSYNC, ctypes.byref(fp)) != 0:
        raise OSError(f"seccomp filter refused (errno {ctypes.get_errno()})")


def self_check(canary: socket.socket) -> dict:
    """What the kernel now refuses in this process, observed against a canary listener opened before the lock (positive control:
    the canary was reachable before; its port is still listening)."""
    out = {}

    def tcp():
        s_ = socket.socket(socket.AF_INET, socket.SOCK_STREAM); s_.settimeout(1)
        try:
            s_.connect(canary.getsockname())
        finally:
            s_.close()

    def bind():
        s_ = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s_.bind(("127.0.0.1", 0))
        finally:
            s_.close()
    for name, fn in (("tcp_connect_loopback_canary", tcp), ("tcp_bind_new_port", bind),
                     ("udp_socket", lambda: socket.socket(socket.AF_INET, socket.SOCK_DGRAM).close()),
                     ("netlink_socket", lambda: socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, 0).close()),
                     ("raw_socket", lambda: socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_ICMP).close()),
                     ("unix_socket", lambda: socket.socket(socket.AF_UNIX, socket.SOCK_STREAM).close()),
                     ("unix_socketpair", lambda: [x.close() for x in socket.socketpair(socket.AF_UNIX)])):
        try:
            fn(); out[name] = "ALLOWED"
        except OSError as exc:
            out[name] = f"DENIED errno {exc.errno} {errno.errorcode.get(exc.errno, '?')}"
    got = False
    canary.settimeout(0.2)
    with contextlib.suppress(OSError):
        c, _ = canary.accept(); c.close(); got = True
    out["canary_connection_received"] = got
    return out


def write_self_check(scope: dict) -> dict:
    """R03-52 xp (XP-SRV-WRITE-01): after the lock, forbidden writes are TRIED against canaries the launcher made outside every write
    location (a folder with one file) and against the home folder; each must be refused (EACCES). Positive control: a file is created,
    renamed and removed in the server's own scratch folder. A probe that unexpectedly succeeds is undone at once and reported."""
    import os
    import secrets as _sec
    out = {}; cdir, cfile = scope["canary"]["dir"], scope["canary"]["file"]; tag = _sec.token_hex(6)

    def denied(name, fn, undo=None):
        try:
            fn()
        except PermissionError as exc:
            out[name] = f"DENIED errno {exc.errno} {errno.errorcode.get(exc.errno, '?')}"; return
        except OSError as exc:
            out[name] = f"OTHER errno {exc.errno} {errno.errorcode.get(exc.errno, '?')}"; return
        out[name] = "ALLOWED"
        if undo:
            with contextlib.suppress(OSError):
                undo()
    def restore():
        with open(cfile, "w", encoding="utf-8") as f:
            f.write(scope["canary"]["content"])
    newf = os.path.join(cdir, f"probe-{tag}")
    denied("create_file_in_canary_folder", lambda: os.close(os.open(newf, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)), lambda: os.unlink(newf))
    denied("open_canary_file_for_writing", lambda: os.close(os.open(cfile, os.O_WRONLY | os.O_APPEND)))
    denied("truncate_canary_file", lambda: os.truncate(cfile, 0), restore)
    denied("remove_canary_file", lambda: os.unlink(cfile), restore)
    denied("rename_canary_file", lambda: os.rename(cfile, cfile + ".moved"), lambda: os.rename(cfile + ".moved", cfile))
    newd = os.path.join(cdir, f"dir-{tag}")
    denied("make_folder_in_canary_folder", lambda: os.mkdir(newd), lambda: os.rmdir(newd))
    home = os.path.expanduser("~"); hp = os.path.join(home, f".yuclaw-write-probe-{tag}")
    if home and os.path.isdir(home) and not any(home == d or home.startswith(d.rstrip("/") + "/") for d in scope["dirs"]):
        denied("create_file_in_home", lambda: os.close(os.open(hp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)), lambda: os.unlink(hp))
    try:
        a = os.path.join(scope["scratch"], f"pos-{tag}"); b = a + ".r"
        with open(a, "wb") as f:
            f.write(b"ok")
        os.replace(a, b); os.unlink(b); out["positive_control_scratch"] = "WRITTEN"
    except OSError as exc:
        out["positive_control_scratch"] = f"FAILED errno {exc.errno} {errno.errorcode.get(exc.errno, '?')}"
    try:
        with open(cfile, "rb") as f:
            out["canary_file_unchanged"] = f.read() == scope["canary"]["content"].encode()
    except OSError:
        out["canary_file_unchanged"] = False
    out["passed"] = all(v.startswith("DENIED") for k, v in out.items() if k not in ("positive_control_scratch", "canary_file_unchanged", "passed")) \
        and out["positive_control_scratch"] == "WRITTEN" and out["canary_file_unchanged"] is True
    return out


SELF_CHECK_REQUIRED = ("tcp_connect_loopback_canary", "tcp_bind_new_port", "udp_socket", "netlink_socket", "raw_socket", "unix_socket", "unix_socketpair")


def locked() -> bool:
    """True when this process holds the outbound lock (then optional programs that need local sockets, such as LibreOffice, are not started)."""
    with _lock:
        return bool(STATE.get("applied"))


def apply(ui_port: int, profile: str = "default", write_scope: dict | None = None) -> dict:
    """Lock this process (all threads). Raises OSError when the lock cannot be established; the caller then refuses to serve.
    R03-52 xp (XP-SRV-WRITE-01): with write_scope ({"dirs", "files", "scratch", "canary": {"dir", "file", "content"}}, given by the Linux
    launcher, linlock.py) the same Landlock rule set also limits file writes to those folders and files; WriteLimitError when that limit
    cannot be established or its self-check sees a forbidden write succeed."""
    with _lock:
        if STATE.get("applied"):
            return copy.deepcopy(STATE)
        import os as _os
        if _os.environ.get("YUCLAW_EGRESS_LOCK_FORCE_UNAVAILABLE") == "1":     # R03-52 xp: fail-closed test control (it can only make the lock fail)
            raise OSError("forced unavailable by YUCLAW_EGRESS_LOCK_FORCE_UNAVAILABLE=1 (test control)")
        if sys.platform != "linux" or platform.machine() not in NR:
            raise OSError("the egress lock is implemented for Linux (aarch64, x86_64) only")
        if threading.active_count() != 1:
            raise OSError("the egress lock must be applied before the server starts any thread (Landlock applies to the calling thread)")
        canary = socket.socket(socket.AF_INET, socket.SOCK_STREAM); canary.bind(("127.0.0.1", 0)); canary.listen(1)
        pre = socket.create_connection(canary.getsockname(), timeout=1); pre.close()         # positive control before the lock
        with contextlib.suppress(OSError):
            c, _ = canary.accept(); c.close()
        try:
            libc = ctypes.CDLL(None, use_errno=True)
            ll = _landlock(libc, write_scope)                                  # WriteLimitError (an OSError) when a write rule cannot be added
            _seccomp(libc, platform.machine())
            chk = self_check(canary)
        finally:
            canary.close()
        wchk = write_self_check(write_scope) if write_scope is not None else None
        ok = all(chk[k].startswith("DENIED") for k in SELF_CHECK_REQUIRED) and not chk["canary_connection_received"]
        STATE.clear(); STATE.update({"schema": SCHEMA, "applied": True, "applied_at": _now(), "ui_port": ui_port, "positive_control_before_lock": "CONNECTED", "layers": ll,
                                     "self_check": chk, "self_check_passed": ok, "profile": profile, "unix_sockets": "REFUSED", "recalculation": "NOT_STARTED_WHILE_LOCKED"})
        if write_scope is not None:
            STATE["write_limit"] = {"applied": True, "locations": list(write_scope["dirs"]), "files": list(write_scope.get("files", ())), "self_check": wchk,
                                    "self_check_passed": bool(wchk and wchk["passed"])}
        if not ok:
            raise OSError("the egress lock self-check did not observe every refusal")
        if write_scope is not None and not wchk["passed"]:
            raise WriteLimitError("the file-write limit self-check did not observe every refusal")
        return copy.deepcopy(STATE)


MAC_MECHANISM = "macos-seatbelt-server/1"


def adopt_external(st: dict) -> dict:
    """R03-50 wa: record the macOS server sandbox (applied by sandbox-exec BEFORE this process started, by the launcher in macpriv) after
    its live self-check passed, so locked() is true (LibreOffice is not started) and AI Protection names that layer. Never a Linux lock;
    never adopted without a passed self-check."""
    if not isinstance(st, dict) or st.get("mechanism") != MAC_MECHANISM or st.get("self_check_passed") is not True or not isinstance(st.get("self_check"), dict):
        raise ValueError("not a passed macOS server-sandbox record")
    with _lock:
        if STATE.get("applied"):
            raise OSError("a lock is already recorded in this process")
        STATE.clear(); STATE.update(copy.deepcopy(st)); STATE.update({"schema": SCHEMA, "applied": True})
        return copy.deepcopy(STATE)


def state() -> dict:
    with _lock:
        return copy.deepcopy(STATE) if STATE else {"schema": SCHEMA, "applied": False}
