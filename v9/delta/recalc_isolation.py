"""Network-denied recalculation (V10 R03-10 T8). Run as `python3 -I recalc_isolation.py -- <argv…>`: installs a process-scoped
seccomp filter, then execs argv. The filter is inherited by every child (fork/exec) and cannot be removed (NO_NEW_PRIVS):
  * socket() and socketpair() are allowed ONLY for AF_UNIX — local inter-process pipes LibreOffice needs between its
    launcher and its main process; every other family (AF_INET, AF_INET6, AF_PACKET, AF_NETLINK, …) returns EPERM, so no
    IP connection — outbound or inbound — can be opened by the recalculation or anything it starts;
  * io_uring_setup returns EPERM (it could otherwise create sockets outside socket()).
Nothing global is changed: no sudo, no firewall rule, no environment-variable "isolation". What this does NOT cover is
stated, not hidden: a LOCAL AF_UNIX service that itself relays traffic would be reachable; none is configured for this
user's recalculation, and the check below proves IP sockets are refused inside the filter.
The probe (`--probe`) reports what the filter permits: AF_INET/AF_INET6 refused, AF_UNIX allowed."""
from __future__ import annotations

import ctypes
import errno
import os
import platform
import socket
import struct
import sys

NR = {"aarch64": {"socket": 198, "socketpair": 199, "io_uring_setup": 425}, "x86_64": {"socket": 41, "socketpair": 53, "io_uring_setup": 425}}
AUDIT = {"aarch64": 0xC00000B7, "x86_64": 0xC000003E}
ALLOW, EPERM, KILL = 0x7FFF0000, 0x00050000 | errno.EPERM, 0x80000000
AF_UNIX = 1


def supported() -> bool:
    return sys.platform.startswith("linux") and platform.machine() in NR


def program() -> bytes:
    a = platform.machine(); nr = NR[a]
    LD_W, JEQ, RET = 0x20, 0x15, 0x06
    ins = [(LD_W, 0, 0, 4), (JEQ, 1, 0, AUDIT[a]), (RET, 0, 0, KILL), (LD_W, 0, 0, 0)]     # wrong ABI → kill; load nr
    # nr == io_uring_setup → EPERM
    ins += [(JEQ, 0, 1, nr["io_uring_setup"]), (RET, 0, 0, EPERM)]
    # nr == socket or socketpair → check family (args[0], low 32 bits at offset 16)
    ins += [(JEQ, 1, 0, nr["socket"]), (JEQ, 0, 3, nr["socketpair"]), (LD_W, 0, 0, 16), (JEQ, 1, 0, AF_UNIX), (RET, 0, 0, EPERM), (RET, 0, 0, ALLOW)]
    return b"".join(struct.pack("HBBI", *i) for i in ins)


def install():
    if not supported():
        raise OSError("network-denied recalculation is not supported on this platform")
    libc = ctypes.CDLL(None, use_errno=True); raw = program(); buf = ctypes.create_string_buffer(raw, len(raw))

    class Fprog(ctypes.Structure):
        _fields_ = [("len", ctypes.c_ushort), ("filter", ctypes.c_void_p)]
    fp = Fprog(len(raw) // 8, ctypes.cast(buf, ctypes.c_void_p))
    if libc.prctl(38, 1, 0, 0, 0) != 0:                                    # PR_SET_NO_NEW_PRIVS
        raise OSError("PR_SET_NO_NEW_PRIVS failed")
    if libc.prctl(22, 2, ctypes.byref(fp), 0, 0) != 0:                     # PR_SET_SECCOMP, SECCOMP_MODE_FILTER
        raise OSError(f"seccomp filter refused (errno {ctypes.get_errno()})")


def probe() -> dict:
    out = {}
    for name, fam in (("AF_INET", socket.AF_INET), ("AF_INET6", socket.AF_INET6), ("AF_UNIX", socket.AF_UNIX)):
        try:
            s_ = socket.socket(fam, socket.SOCK_STREAM); s_.close(); out[name] = "ALLOWED"
        except OSError as exc:
            out[name] = f"DENIED errno {exc.errno}"
    try:
        a, b = socket.socketpair(socket.AF_UNIX); a.close(); b.close(); out["socketpair(AF_UNIX)"] = "ALLOWED"
    except OSError as exc:
        out["socketpair(AF_UNIX)"] = f"DENIED errno {exc.errno}"
    try:
        s_ = socket.create_connection(("140.82.112.3", 443), timeout=3); s_.close(); out["outbound_tcp"] = "CONNECTED"
    except OSError as exc:
        out["outbound_tcp"] = f"DENIED errno {exc.errno}"
    return out


# ---------------------------------------------------------------- R03-52 xp (XP-RECALC-CONFINED-01): confined recalculation
# The filter above refuses IP sockets only: LibreOffice still read and wrote every file the user can and could connect to any pathname
# unix socket (a local relay, the session bus). CONFINED adds, for the default profile (a locked or private server still does not start
# LibreOffice at all: its own filters, inherited by every child, refuse the local socket LibreOffice needs):
#   Landlock filesystem  read only the runtime folders below (LibreOffice, libraries, fonts, its system configuration); execute only
#                        LibreOffice's own binary and the dynamic loader; write only ONE dedicated scratch folder (input copy, profile,
#                        single-instance pipe, output). Nothing else on the computer is readable or writable from inside.
#   Landlock network     TCP connect and bind refused for every port; abstract unix sockets and signals outside the domain refused.
#   seccomp              connect() refused for EVERY family (Landlock does not govern connecting to a pathname unix socket on this
#                        kernel: observed); socket() allowed only for a local stream socket (LibreOffice's own pipe: bind/listen in the
#                        scratch, nobody it can call); socketpair() local only; no datagram, IP, netlink, packet or raw socket; no new
#                        process (clone without CLONE_THREAD, fork, vfork; clone3 -> ENOSYS); ptrace, process_vm_*, bpf, perf, mount,
#                        namespaces, keyrings, module and io_uring calls refused; a write-access query answers "not writable", so
#                        LibreOffice puts its pipe in the scratch (OSL_SOCKET_PATH) instead of /tmp.
#   environment          only HOME/TMPDIR (the scratch), LANG, the headless display plug-in and OSL_SOCKET_PATH; no inherited descriptor.
#   limits               CPU seconds, file size, open files, no core dump; wall time and process-group kill by the caller.
# What it does NOT cover, stated: a kernel flaw; another process of the same user connecting INTO LibreOffice's pipe in the scratch.
CONF_FS = {n: 1 << i for i, n in enumerate(("EXECUTE", "WRITE_FILE", "READ_FILE", "READ_DIR", "REMOVE_DIR", "REMOVE_FILE", "MAKE_CHAR", "MAKE_DIR", "MAKE_REG",
                                             "MAKE_SOCK", "MAKE_FIFO", "MAKE_BLOCK", "MAKE_SYM", "REFER", "TRUNCATE", "IOCTL_DEV"))}
_LL_CREATE, _LL_ADD, _LL_RESTRICT = 444, 445, 446
CONF_NR = {
    "aarch64": {"socket": 198, "socketpair": 199, "connect": 203, "faccessat": 48, "faccessat2": 439, "clone": 220, "clone3": 435,
                "deny": (117, 270, 271, 280, 241, 282, 40, 39, 41, 51, 268, 97, 219, 217, 218, 104, 105, 106, 273, 142, 224, 225, 265, 264, 428, 429, 430, 431, 432,
                         425, 426, 427, 434, 438)},
    "x86_64": {"socket": 41, "socketpair": 53, "connect": 42, "faccessat": 269, "faccessat2": 439, "access": 21, "clone": 56, "clone3": 435, "fork": 57, "vfork": 58,
               "deny": (101, 310, 311, 321, 298, 323, 165, 166, 155, 161, 308, 272, 250, 248, 249, 246, 175, 176, 313, 169, 167, 168, 304, 303, 428, 429, 430, 431, 432,
                        425, 426, 427, 434, 438)},
}
CONF_READ_DIRS = ("/usr/lib", "/usr/lib64", "/usr/share", "/etc/fonts", "/etc/libreoffice", "/var/lib/libreoffice", "/var/cache/fontconfig", "/sys/devices/system/cpu")
CONF_READ_FILES = ("/etc/ld.so.cache", "/etc/locale.alias")
CONF_DEV_RW = ("/dev/null",)
CONF_DEV_R = ("/dev/urandom", "/dev/random")
CONF_LIMITS = {"cpu_seconds": 300, "file_size": 256 * 1024 * 1024, "open_files": 512}
CONF_SCRATCH_MAX = 48                    # the pipe path (scratch + "/OSL_PIPE_SingleOfficeIPC_" + 32 hex) must fit a unix socket address
CONF_MIN_ABI = 6
SOFFICE_BIN = "/usr/lib/libreoffice/program/soffice.bin"


def soffice_bin() -> str | None:
    """LibreOffice's own binary (not the shell launcher: its splash helper insists on a pipe in /tmp)."""
    import shutil
    w = shutil.which("soffice")
    for c in ((os.path.join(os.path.dirname(os.path.realpath(w)), "soffice.bin"),) if w else ()) + (SOFFICE_BIN,):
        if os.path.isfile(c) and os.access(c, os.X_OK):
            return os.path.realpath(c)
    return None


def _ll_abi(libc) -> int:
    v = libc.syscall(_LL_CREATE, None, 0, 1)
    return v if v > 0 else 0


def confined_supported() -> tuple:
    """(True, "") when this computer can run the confined recalculation: Linux aarch64/x86_64, Landlock ABI >= 6, LibreOffice's binary."""
    if not supported() or platform.machine() not in CONF_NR:
        return False, "the confined recalculation is implemented for Linux (aarch64, x86_64) only"
    try:
        abi = _ll_abi(ctypes.CDLL(None, use_errno=True))
    except OSError:
        abi = 0
    if abi < CONF_MIN_ABI:
        return False, f"Landlock ABI {abi} on this kernel; {CONF_MIN_ABI} or later is required (filesystem, TCP and scope rules)"
    if not soffice_bin():
        return False, "LibreOffice's program file was not found"
    return True, ""


def _elf_interp(path: str) -> str | None:
    try:
        with open(path, "rb") as f:
            h = f.read(64)
            if h[:4] != b"\x7fELF" or h[4] != 2:
                return None
            phoff, phentsize, phnum = struct.unpack_from("<Q", h, 32)[0], struct.unpack_from("<H", h, 54)[0], struct.unpack_from("<H", h, 56)[0]
            for i in range(phnum):
                f.seek(phoff + i * phentsize); ph = f.read(phentsize)
                if struct.unpack_from("<I", ph, 0)[0] == 3:                   # PT_INTERP
                    off, size = struct.unpack_from("<Q", ph, 8)[0], struct.unpack_from("<Q", ph, 32)[0]
                    f.seek(off); return f.read(size).rstrip(b"\0").decode()
    except (OSError, struct.error, UnicodeDecodeError):
        return None
    return None


def _confine_landlock(libc, scratch: str, exe: str) -> dict:
    abi = _ll_abi(libc)
    if abi < CONF_MIN_ABI:
        raise OSError(f"Landlock ABI {abi} < {CONF_MIN_ABI}")
    handled = 0
    for n, b in CONF_FS.items():
        if n == "REFER" and abi < 2 or n == "TRUNCATE" and abi < 3 or n == "IOCTL_DEV" and abi < 5:
            continue
        handled |= b
    attr = struct.pack("QQQ", handled, 3, 3)                                     # TCP bind + connect handled (no rule grants one); abstract unix + signal scope
    rs = libc.syscall(_LL_CREATE, ctypes.c_char_p(attr), ctypes.c_size_t(24), 0)
    if rs < 0:
        raise OSError(f"landlock_create_ruleset failed (errno {ctypes.get_errno()})")
    R = CONF_FS["READ_FILE"] | CONF_FS["READ_DIR"]
    WR = R | CONF_FS["WRITE_FILE"] | CONF_FS["REMOVE_DIR"] | CONF_FS["REMOVE_FILE"] | CONF_FS["MAKE_DIR"] | CONF_FS["MAKE_REG"] | CONF_FS["MAKE_SOCK"] | CONF_FS["TRUNCATE"]
    rules = []

    def allow(path, acc, required):
        try:
            pfd = os.open(path, os.O_PATH | os.O_CLOEXEC)
        except OSError:
            if required:
                raise
            return
        try:
            if not os.path.isdir(path):
                acc &= CONF_FS["EXECUTE"] | CONF_FS["READ_FILE"] | CONF_FS["WRITE_FILE"] | CONF_FS["TRUNCATE"]
            rule = struct.pack("=Qi", acc & handled, pfd)
            if libc.syscall(_LL_ADD, rs, 1, ctypes.c_char_p(rule), 0) != 0:
                raise OSError(f"landlock_add_rule failed (errno {ctypes.get_errno()})")
            rules.append(path)
        finally:
            os.close(pfd)
    try:
        for p_ in CONF_READ_DIRS:
            allow(p_, R, False)
        for p_ in CONF_READ_FILES + CONF_DEV_R:
            allow(p_, CONF_FS["READ_FILE"], False)
        for p_ in CONF_DEV_RW:
            allow(p_, CONF_FS["READ_FILE"] | CONF_FS["WRITE_FILE"], True)
        allow("/proc/self", R, True)
        allow(exe, CONF_FS["READ_FILE"] | CONF_FS["EXECUTE"], True)
        interp = _elf_interp(exe)
        if interp:
            allow(interp, CONF_FS["READ_FILE"] | CONF_FS["EXECUTE"], True)
        allow(scratch, WR, True)
        if libc.prctl(38, 1, 0, 0, 0) != 0:
            raise OSError("PR_SET_NO_NEW_PRIVS failed")
        if libc.syscall(_LL_RESTRICT, rs, 0) != 0:
            raise OSError(f"landlock_restrict_self failed (errno {ctypes.get_errno()})")
    finally:
        os.close(rs)
    return {"abi": abi, "rules": len(rules)}


def confined_program(arch: str) -> bytes:
    """The CONFINED seccomp program: one block per system call, each ending in a return (no fall-through between blocks)."""
    nr = CONF_NR[arch]; LD, JEQ, JSET, RET, AND = 0x20, 0x15, 0x45, 0x06, 0x54
    EACCES = 0x00050000 | errno.EACCES; ENOSYS = 0x00050000 | errno.ENOSYS
    arg = lambda i: 16 + 8 * i                                                   # noqa: E731 -- low 32 bits of argument i (little endian)

    def blk(n, body):
        return [(JEQ, 0, len(body), n)] + body
    wq = lambda i: [(LD, 0, 0, arg(i)), (JSET, 0, 1, 2), (RET, 0, 0, EACCES), (RET, 0, 0, ALLOW)]     # noqa: E731 -- W_OK queried -> "not writable"
    prog = [(LD, 0, 0, 4), (JEQ, 1, 0, AUDIT[arch]), (RET, 0, 0, KILL), (LD, 0, 0, 0)]
    if arch == "x86_64":
        prog += [(0x35, 0, 1, 0x40000000), (RET, 0, 0, KILL)]
        prog += blk(nr["access"], wq(1)) + blk(nr["fork"], [(RET, 0, 0, EPERM)]) + blk(nr["vfork"], [(RET, 0, 0, EPERM)])
    prog += blk(nr["faccessat"], wq(2)) + blk(nr["faccessat2"], wq(2))
    prog += blk(nr["clone3"], [(RET, 0, 0, ENOSYS)])
    prog += blk(nr["clone"], [(LD, 0, 0, arg(0)), (JSET, 1, 0, 0x00010000), (RET, 0, 0, EPERM), (RET, 0, 0, ALLOW)])
    prog += blk(nr["connect"], [(RET, 0, 0, EPERM)])
    prog += blk(nr["socketpair"], [(LD, 0, 0, arg(0)), (JEQ, 1, 0, AF_UNIX), (RET, 0, 0, EPERM), (RET, 0, 0, ALLOW)])
    prog += blk(nr["socket"], [(LD, 0, 0, arg(0)), (JEQ, 1, 0, AF_UNIX), (RET, 0, 0, EPERM), (LD, 0, 0, arg(1)), (AND, 0, 0, 0xF),
                               (JEQ, 1, 0, socket.SOCK_STREAM), (RET, 0, 0, EPERM), (RET, 0, 0, ALLOW)])
    for x in sorted(set(nr["deny"])):
        prog += blk(x, [(RET, 0, 0, EPERM)])
    prog += [(RET, 0, 0, ALLOW)]
    return b"".join(struct.pack("HBBI", *i) for i in prog)


def _confine(scratch: str, exe: str) -> dict:
    """Apply the whole CONFINED policy to THIS process (inherited by everything it execs; cannot be lifted)."""
    import resource
    if len(scratch) > CONF_SCRATCH_MAX or not os.path.isabs(scratch) or os.path.realpath(scratch) != scratch or not os.path.isdir(scratch):
        raise OSError("the recalculation scratch folder must be an existing absolute real path of at most "
                      f"{CONF_SCRATCH_MAX} characters")
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_CPU, (CONF_LIMITS["cpu_seconds"],) * 2)
    resource.setrlimit(resource.RLIMIT_FSIZE, (CONF_LIMITS["file_size"],) * 2)
    resource.setrlimit(resource.RLIMIT_NOFILE, (CONF_LIMITS["open_files"],) * 2)
    os.closerange(3, 65536)
    libc = ctypes.CDLL(None, use_errno=True)
    ll = _confine_landlock(libc, scratch, exe)
    raw = confined_program(platform.machine()); buf = ctypes.create_string_buffer(raw, len(raw))

    class Fprog(ctypes.Structure):
        _fields_ = [("len", ctypes.c_ushort), ("filter", ctypes.c_void_p)]
    fp = Fprog(len(raw) // 8, ctypes.cast(buf, ctypes.c_void_p))
    if libc.prctl(22, 2, ctypes.byref(fp), 0, 0) != 0:
        raise OSError(f"seccomp filter refused (errno {ctypes.get_errno()})")
    return ll


def confined_env(scratch: str) -> dict:
    return {"HOME": scratch, "TMPDIR": scratch + "/tmp", "LANG": "C.UTF-8", "SAL_USE_VCLPLUGIN": "svp", "OSL_SOCKET_PATH": scratch, "PATH": "/usr/bin:/bin"}


def _try(fn) -> str:
    try:
        r = fn()
        return "ALLOWED" if r is None else r
    except OSError as exc:
        return f"DENIED errno {exc.errno} {errno.errorcode.get(exc.errno, '?')}"


def confined_probe(scratch: str, secret: str, wdir: str, upath: str, port: int) -> dict:
    """Run INSIDE the confined policy (same function, same limits) against canaries the caller owns; LibreOffice is not started."""
    import threading
    home = os.path.realpath(os.path.expanduser("~"))
    out = {"landlock": _confine(scratch, soffice_bin() or SOFFICE_BIN)}

    def rd(p):
        with open(p, "rb") as f:
            f.read(1)

    def wr(p):
        with open(p, "wb") as f:
            f.write(b"x")

    def con(fam, addr):
        s_ = socket.socket(fam, socket.SOCK_STREAM)
        try:
            s_.settimeout(2); s_.connect(addr)
        finally:
            s_.close()

    def sock(fam, typ, proto=0):
        socket.socket(fam, typ, proto).close()

    def fork():
        pid = os.fork()
        if pid == 0:
            os._exit(0)
        os.waitpid(pid, 0)

    def ptrace():
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.ptrace(16, os.getppid(), 0, 0) != 0:                            # PTRACE_ATTACH to the parent
            e = ctypes.get_errno(); raise OSError(e, os.strerror(e))

    def unshare():
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.unshare(0x10000000) != 0:                                        # CLONE_NEWUSER
            e = ctypes.get_errno(); raise OSError(e, os.strerror(e))

    def uring():
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.syscall(425, 1, None) < 0:
            e = ctypes.get_errno(); raise OSError(e, os.strerror(e))

    def thread():
        t = threading.Thread(target=lambda: None); t.start(); t.join()

    def pair():
        a, b = socket.socketpair(socket.AF_UNIX); a.close(); b.close()
    out.update({"read_outside_file": _try(lambda: rd(secret)), "list_home": _try(lambda: os.listdir(home)),
                "write_outside_dir": _try(lambda: wr(os.path.join(wdir, "x"))), "write_scratch": _try(lambda: wr(os.path.join(scratch, "probe-ok"))),
                "unix_connect_pathname": _try(lambda: con(socket.AF_UNIX, upath)), "tcp_connect_loopback": _try(lambda: con(socket.AF_INET, ("127.0.0.1", port))),
                "inet_socket": _try(lambda: sock(socket.AF_INET, socket.SOCK_STREAM)), "inet6_socket": _try(lambda: sock(socket.AF_INET6, socket.SOCK_STREAM)),
                "udp_socket": _try(lambda: sock(socket.AF_INET, socket.SOCK_DGRAM)), "unix_datagram_socket": _try(lambda: sock(socket.AF_UNIX, socket.SOCK_DGRAM)),
                "netlink_socket": _try(lambda: sock(socket.AF_NETLINK, socket.SOCK_RAW)), "unix_stream_socket": _try(lambda: sock(socket.AF_UNIX, socket.SOCK_STREAM)),
                "unix_socketpair": _try(pair), "process_creation": _try(fork), "ptrace_self": _try(ptrace), "unshare_user": _try(unshare), "io_uring_setup": _try(uring),
                "thread": _try(thread)})
    with open(os.path.join(scratch, "probe-ok"), "w") as f:
        f.write("ok")
    out["read_scratch"] = _try(lambda: rd(os.path.join(scratch, "probe-ok")))
    out["write_access_query_tmp"] = "WRITABLE" if os.access("/tmp", os.W_OK) else "NOT_WRITABLE"
    # IP family names kept for the earlier field (isolation_probe AF_INET/AF_INET6/outbound_tcp)
    out["AF_INET"], out["AF_INET6"], out["outbound_tcp"] = out["inet_socket"], out["inet6_socket"], out["tcp_connect_loopback"]
    return out


CONF_DENIED = ("read_outside_file", "list_home", "write_outside_dir", "unix_connect_pathname", "tcp_connect_loopback", "inet_socket", "inet6_socket", "udp_socket",
               "unix_datagram_socket", "netlink_socket", "process_creation", "ptrace_self", "unshare_user", "io_uring_setup")
CONF_ALLOWED = ("write_scratch", "read_scratch", "unix_stream_socket", "unix_socketpair", "thread")


def confined_verify(p: dict) -> tuple:
    """(True, "") only when every refusal and every positive control was observed by the probe."""
    if not isinstance(p, dict):
        return False, "no probe result"
    bad = [k for k in CONF_DENIED if not str(p.get(k, "")).startswith("DENIED")] + [k for k in CONF_ALLOWED if p.get(k) != "ALLOWED"]
    if p.get("write_access_query_tmp") != "NOT_WRITABLE":
        bad.append("write_access_query_tmp")
    return (not bad), ("" if not bad else "not observed as required: " + ", ".join(bad))


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["--probe"]:
        install(); import json; print(json.dumps(probe())); sys.exit(0)
    if args[:1] == ["--confined-probe"] and len(args) == 6:
        import json
        try:
            print(json.dumps(confined_probe(args[1], args[2], args[3], args[4], int(args[5])))); sys.exit(0)
        except OSError as exc:
            print(json.dumps({"error": str(exc)})); sys.exit(3)
    if args[:1] == ["--confined"] and len(args) >= 4 and args[2] == "--":
        exe = soffice_bin()
        if exe is None or os.path.realpath(args[3]) != exe:                      # the only program this wrapper starts: LibreOffice's own binary
            sys.stderr.write("refused: the confined recalculation starts LibreOffice only\n"); sys.exit(2)
        try:
            _confine(args[1], exe)
        except OSError as exc:
            sys.stderr.write(f"refused: confinement could not be applied ({exc})\n"); sys.exit(3)
        os.makedirs(args[1] + "/tmp", exist_ok=True)
        os.execve(exe, [exe] + args[4:], confined_env(args[1]))
    if args[:1] != ["--"] or len(args) < 2:
        sys.stderr.write("usage: recalc_isolation.py -- <program> [args…] | --probe | --confined <scratch> -- <soffice.bin> [args…] | --confined-probe …\n"); sys.exit(2)
    install()
    os.execvp(args[1], args[1:])
