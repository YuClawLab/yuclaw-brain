"""Restricted-worker bootstrap for V10 document parsing (R03-48 wp, A15.06/A15.07). Never imported by the server.

    <python> -I -S -B iso_boot.py <policy.json>

Started by the trusted broker (isolation.py) with an EMPTY environment, no inherited descriptors (close_fds) and its own session.
It reads the broker-written policy, then confines ITSELF before any untrusted byte is read and execs either the Python parser
worker (iso_worker.py) or one allow-listed program (pdftotext). Standard library only.

Reused from V8 (v8/workbench/modules/sandbox_bootstrap.py, loaded by file path so no package code runs): the Landlock access
constants, the seccomp syscall tables (_DENY / _AUDIT_ARCH) and close_inherited(). What is new here: a per-job filesystem
allow-list (read files / read dirs / execute files / one writable scratch directory), a seccomp program that also refuses
process creation (clone without CLONE_THREAD, fork, vfork; clone3 returns ENOSYS so threads fall back to clone) and job-sized
resource limits.

Layers (each one is reported by the live probe; none is assumed):
  Landlock filesystem  read only the listed runtime/package files and the one staged input; write only the scratch directory;
                       execute only the listed interpreter / program and the dynamic loader.
  Landlock network     ABI >= 4: TCP bind and TCP connect are refused for every port (no rule grants one).
  Landlock scope       ABI >= 6: abstract unix sockets and signals to processes outside this domain are refused.
  seccomp              socket/socketpair/connect/bind/listen/accept/send*/recv* (every family: INET, INET6, UNIX, NETLINK,
                       PACKET...), ptrace, process_vm_*, kill/tkill/tgkill, io_uring, bpf, mount/namespace/keyring calls
                       return EPERM; clone without CLONE_THREAD, fork and vfork return EPERM.
  rlimits              address space, CPU seconds, file size, open descriptors, no core dumps.
  NO_NEW_PRIVS         set before the filters; the confinement is inherited by everything this process execs and cannot be lifted.
What it does NOT provide: separate PID/mount/user namespaces (unprivileged user namespaces are restricted on this host, so
bubblewrap is not used), protection from a kernel vulnerability, or any limit on the same OS user acting outside this process."""
import ctypes
import errno
import importlib.util
import json
import os
import platform
import resource
import struct
import sys

SCHEMA = "yuclaw.iso-policy/1"
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
_V8 = os.path.join(_ROOT, "v8", "workbench", "modules", "sandbox_bootstrap.py")


def _fail(msg: str, code: int = 97):
    sys.stderr.write("[iso-boot] " + msg + "\n"); sys.stderr.flush(); os._exit(code)


def _v8():
    """The V8 bootstrap module, loaded from its file without importing the v8 package (A15.07 reuse)."""
    spec = importlib.util.spec_from_file_location("_yuclaw_v8_sandbox_bootstrap", _V8)
    if spec is None or not os.path.isfile(_V8):
        _fail("the V8 sandbox bootstrap is not installed beside this package")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


V8 = _v8()
FS, NET_BIND_TCP, NET_CONNECT_TCP = V8._FS, V8._NET_BIND_TCP, V8._NET_CONNECT_TCP
SCOPE_ABSTRACT_UNIX, SCOPE_SIGNAL = V8._SCOPE_ABSTRACT_UNIX, V8._SCOPE_SIGNAL
SYS_CREATE, SYS_ADD, SYS_RESTRICT = V8._SYS_CREATE, V8._SYS_ADD, V8._SYS_RESTRICT
READ = FS["READ_FILE"] | FS["READ_DIR"]
WRITE_TREE = (FS["WRITE_FILE"] | FS["READ_FILE"] | FS["READ_DIR"] | FS["REMOVE_DIR"] | FS["REMOVE_FILE"] | FS["MAKE_DIR"] | FS["MAKE_REG"] | FS["TRUNCATE"])
CLONE_THREAD = 0x00010000
PROC = {"aarch64": {"clone": 220, "clone3": 435}, "x86_64": {"clone": 56, "clone3": 435, "fork": 57, "vfork": 58}}
RET_ALLOW, RET_KILL = 0x7FFF0000, 0x80000000
RET_EPERM, RET_ENOSYS = 0x00050000 | errno.EPERM, 0x00050000 | errno.ENOSYS
NETWORK_SYSCALLS = ("socket", "socketpair", "bind", "listen", "accept", "accept4", "connect", "sendto", "recvfrom", "sendmsg", "recvmsg", "recvmmsg", "sendmmsg")


def landlock_abi(libc) -> int:
    v = libc.syscall(SYS_CREATE, None, 0, 1)
    return v if v > 0 else 0


def apply_limits(lim: dict):
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    for key, res in (("cpu_seconds", resource.RLIMIT_CPU), ("address_space", resource.RLIMIT_AS), ("file_size", resource.RLIMIT_FSIZE), ("open_files", resource.RLIMIT_NOFILE)):
        v = int(lim[key]); resource.setrlimit(res, (v, v))


def apply_landlock(libc, pol: dict) -> dict:
    abi = landlock_abi(libc)
    if abi < 1:
        _fail("Landlock is not available in this kernel")
    handled = 0
    for name, bit in FS.items():
        if name == "REFER" and abi < 2 or name == "TRUNCATE" and abi < 3 or name == "IOCTL_DEV" and abi < 5:
            continue
        handled |= bit
    net = (NET_BIND_TCP | NET_CONNECT_TCP) if abi >= 4 else 0
    scoped = (SCOPE_ABSTRACT_UNIX | SCOPE_SIGNAL) if abi >= 6 else 0
    if pol.get("require_landlock_network") and not net:
        _fail(f"Landlock ABI {abi} cannot restrict TCP; the policy requires it")
    attr = struct.pack("QQQ", handled, net, scoped)[: 8 if abi < 4 else 16 if abi < 6 else 24]
    fd = libc.syscall(SYS_CREATE, ctypes.c_char_p(attr), ctypes.c_size_t(len(attr)), 0)
    if fd < 0:
        _fail(f"landlock_create_ruleset failed (errno {ctypes.get_errno()})")
    n = 0

    def allow(path, access):
        nonlocal n
        try:
            pfd = os.open(path, os.O_PATH | os.O_CLOEXEC)
        except OSError as exc:
            _fail(f"cannot open an allow-listed path ({exc.strerror})")
        if not os.path.isdir(path):
            access &= FS["EXECUTE"] | FS["READ_FILE"] | FS["WRITE_FILE"] | FS["TRUNCATE"]
        rule = struct.pack("=Qi", access & handled, pfd)
        if libc.syscall(SYS_ADD, fd, 1, ctypes.c_char_p(rule), 0) != 0:
            _fail(f"landlock_add_rule failed (errno {ctypes.get_errno()})")
        os.close(pfd); n += 1
    for p in pol["read_dirs"]:
        allow(p, READ)
    for p in pol["read_files"]:
        allow(p, FS["READ_FILE"])
    for p in pol["exec_files"]:
        allow(p, FS["READ_FILE"] | FS["EXECUTE"])
    for p in pol["write_dirs"]:
        allow(p, WRITE_TREE)
    if libc.prctl(38, 1, 0, 0, 0) != 0:                               # PR_SET_NO_NEW_PRIVS
        _fail("PR_SET_NO_NEW_PRIVS failed")
    if libc.syscall(SYS_RESTRICT, fd, 0) != 0:
        _fail(f"landlock_restrict_self failed (errno {ctypes.get_errno()})")
    os.close(fd)
    return {"abi": abi, "tcp": bool(net), "scope": bool(scoped), "rules": n}


def seccomp_program(arch: str, profile: str) -> bytes:
    """profile 'worker': the V8 deny table (network, ptrace, signals, io_uring, mount...) + no process creation.
    profile 'probe-landlock-network': the same WITHOUT the network syscalls, used only by the probe to show what the Landlock
    network layer refuses on its own (the bootstrap refuses this profile for every product job)."""
    if arch not in V8._DENY or arch not in PROC:
        _fail(f"no seccomp table for architecture {arch!r}")
    table = dict(V8._DENY[arch])
    if profile == "probe-landlock-network":
        for k in NETWORK_SYSCALLS:
            table.pop(k, None)
    elif profile != "worker":
        _fail(f"unknown seccomp profile {profile!r}")
    deny = sorted(set(table.values()) | {PROC[arch][k] for k in ("fork", "vfork") if k in PROC[arch]})
    LD, JEQ, JSET, RET = 0x20, 0x15, 0x45, 0x06
    prog = [(LD, 0, 0, 4), (JEQ, 1, 0, V8._AUDIT_ARCH[arch]), (RET, 0, 0, RET_KILL), (LD, 0, 0, 0)]
    if arch == "x86_64":
        prog += [(0x35, 0, 1, 0x40000000), (RET, 0, 0, RET_KILL)]
    # clone3 -> ENOSYS (glibc then uses clone for threads); clone -> allowed only with CLONE_THREAD
    prog += [(JEQ, 0, 1, PROC[arch]["clone3"]), (RET, 0, 0, RET_ENOSYS)]
    prog += [(JEQ, 0, 4, PROC[arch]["clone"]), (LD, 0, 0, 16), (JSET, 1, 0, CLONE_THREAD), (RET, 0, 0, RET_EPERM), (RET, 0, 0, RET_ALLOW)]
    n = len(deny)
    for i, nr in enumerate(deny):
        prog.append((JEQ, n - i, 0, nr))
    prog += [(RET, 0, 0, RET_ALLOW), (RET, 0, 0, RET_EPERM)]
    return b"".join(struct.pack("HBBI", *ins) for ins in prog)


def install_seccomp(libc, raw: bytes):
    buf = ctypes.create_string_buffer(raw, len(raw))

    class Fprog(ctypes.Structure):
        _fields_ = [("len", ctypes.c_ushort), ("filter", ctypes.c_void_p)]
    fp = Fprog(len(raw) // 8, ctypes.cast(buf, ctypes.c_void_p))
    if libc.prctl(38, 1, 0, 0, 0) != 0:
        _fail("PR_SET_NO_NEW_PRIVS failed")
    if libc.prctl(22, 2, ctypes.byref(fp), 0, 0) != 0:                   # PR_SET_SECCOMP, SECCOMP_MODE_FILTER
        _fail(f"seccomp filter refused (errno {ctypes.get_errno()})")


def load_policy(path: str) -> dict:
    with open(path, "rb") as f:
        raw = f.read(1024 * 1024)
    pol = json.loads(raw)
    if not isinstance(pol, dict) or pol.get("schema") != SCHEMA or pol.get("mode") not in ("python", "exec"):
        _fail("policy rejected", 96)
    for k in ("read_dirs", "read_files", "exec_files", "write_dirs", "argv"):
        if not isinstance(pol.get(k), list) or not all(isinstance(x, str) and os.path.isabs(x) or k == "argv" and isinstance(x, str) for x in pol[k]):
            _fail(f"policy field {k} rejected", 96)
    if pol.get("seccomp_profile") != "worker" and not (pol.get("seccomp_profile") == "probe-landlock-network" and pol.get("probe_only") is True):
        _fail("policy seccomp profile rejected", 96)
    if not pol["argv"] or pol["argv"][0] not in pol["exec_files"]:
        _fail("the program to start is not in the policy's execute list", 96)
    return pol


def main(argv) -> int:
    if len(argv) != 2:
        _fail("usage: iso_boot.py <policy.json>", 96)
    os.chdir("/"); os.umask(0o077)
    V8.close_inherited()
    pol = load_policy(argv[1])
    apply_limits(pol["rlimits"])
    libc = ctypes.CDLL(None, use_errno=True)
    apply_landlock(libc, pol)
    install_seccomp(libc, seccomp_program(platform.machine(), pol["seccomp_profile"]))
    os.execve(pol["argv"][0], pol["argv"], {})
    return 98


if __name__ == "__main__":
    sys.exit(main(sys.argv))
