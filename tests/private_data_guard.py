"""R03-43 §03 test hygiene (worker xn): keep the real desk and research out of test trees.

Earlier suites copied the real desk/research into temporary test folders (shutil.copytree(RUN / "desk", tmp_path / ...)) and linked
test trees to the real source archive. This module is the pytest-free core of a guard that tests/conftest.py installs for every
pytest run, through a Python audit hook (sys.addaudithook) in the test process:

  * READ of private material (the real desk, research stores, review session, watch inboxes/receipts, owner inbox): opening
    or listing any path under those roots is stopped. Under pytest the test is SKIPPED with the reason PRIVATE_DATA_BLOCKED,
    so a skip report names every test that still relies on real records. Opt in only under explicit authority:
    YUCLAW_TESTS_PRIVATE_DATA=1 allows read-only opening/listing in place.
  * COPY of private material into a test tree (shutil.copytree / copyfile / copy / copy2 from those roots) is always stopped
    (PRIVATE_DATA_COPY_BLOCKED, skip): the R03-43 order forbids copying private workspaces into temporary test folders, so
    the opt-in does not lift it.
  * WRITE anywhere under the private project root (desk, research, sources archive, sealed candidates, earlier evidence):
    opening for write, creating, renaming, removing, linking into it, or creating a symlink in a test tree that points
    into it (a write-through path) FAILS the test with PRIVATE_ROOT_WRITE. There is no opt-out.

Reading archived PUBLIC primary documents (run/v10/sources, run/evidence) and sealed candidates read-only stays allowed; those are
public filings or build artefacts, not private workspaces. The hook observes the test process only (not subprocesses).

It is a test-harness control, not an operating-system guarantee: it sees the calls Python audits ("open", "os.listdir",
"os.scandir", "shutil.copytree", "shutil.copyfile", "os.symlink", "os.link", "os.rename", "os.remove", "os.rmdir", "os.mkdir",
"os.truncate", "os.chmod", "os.utime", "shutil.rmtree"); C extensions that bypass these events are not seen.

A second hook (install_net) fails a test that tries to reach anything but loopback: socket.connect / sendto to a non-loopback
address and name resolution of a non-loopback name (TEST_NETWORK_BLOCKED). No test is authorised to use the network; this keeps a
harness from making an unnecessary external call. It cannot see a separate browser process or the operating system's resolver."""
from __future__ import annotations

import os
import threading

PROJECT = os.environ.get("YUCLAW_TESTS_PRIVATE_PROJECT", "/nonexistent/yuclaw-test-home/yuclaw_test_archive/20261029")
_RUN = os.path.join(PROJECT, "run")
PRIVATE_READ = tuple(os.path.join(PROJECT, p) for p in ("run/desk", "run/research", "run/review_session", "run/industry_watch", "industry_watch_inbox", "inbox"))
OPT_IN_ENV = "YUCLAW_TESTS_PRIVATE_DATA"
READ_CODE = "PRIVATE_DATA_BLOCKED"
COPY_CODE = "PRIVATE_DATA_COPY_BLOCKED"
WRITE_CODE = "PRIVATE_ROOT_WRITE"

_WRITE_EVENTS = {"os.rename": (0, 1), "os.link": (0, 1), "os.remove": (0,), "os.rmdir": (0,), "os.mkdir": (0,), "os.truncate": (0,), "os.chmod": (0,), "os.utime": (0,), "shutil.rmtree": (0,)}
_READ_EVENTS = {"os.listdir": (0,), "os.scandir": (0,)}
_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND


def _norm(p) -> str | None:
    if isinstance(p, int) or p is None:
        return None
    try:
        p = os.fsdecode(os.fspath(p))
    except TypeError:
        return None
    return os.path.realpath(os.path.abspath(p))


def _under(path: str | None, roots) -> bool:
    if not path:
        return False
    return any(path == r or path.startswith(r.rstrip("/") + "/") for r in roots)


def classify(event: str, args: tuple) -> tuple[str, str] | None:
    """(code, detail) when the audited call touches private material, else None. Pure: no I/O beyond realpath resolution."""
    project = os.path.realpath(PROJECT); priv = tuple(os.path.realpath(p) for p in PRIVATE_READ)
    if event == "open":
        path = _norm(args[0]) if args else None; mode = args[1] if len(args) > 1 else None; flags = args[2] if len(args) > 2 else 0
        writing = (isinstance(mode, str) and any(c in mode for c in "wax+")) or (mode is None and isinstance(flags, int) and flags & _WRITE_FLAGS)
        if writing and _under(path, (project,)):
            return WRITE_CODE, f"open for write: {path}"
        if _under(path, priv):
            return READ_CODE, f"open: {path}"
        return None
    if event in ("shutil.copytree", "shutil.copyfile"):
        src, dst = _norm(args[0]), _norm(args[1])
        if _under(dst, (project,)):
            return WRITE_CODE, f"{event} into {dst}"
        if _under(src, priv):
            return COPY_CODE, f"{event} from {src}"
        return None
    if event == "os.symlink":
        target = args[0]; link = _norm(args[1])
        t = os.fsdecode(os.fspath(target)) if not isinstance(target, int) else ""
        t = os.path.realpath(os.path.join(os.path.dirname(link or "/"), t)) if t else None
        if _under(link, (project,)):
            return WRITE_CODE, f"symlink created inside {link}"
        if _under(t, (project,)):
            return WRITE_CODE, f"a test tree link points into the private project ({t}); writes through it would reach the real archive"
        return None
    if event in _WRITE_EVENTS:
        for i in _WRITE_EVENTS[event]:
            if len(args) > i and _under(_norm(args[i]), (project,)):
                return WRITE_CODE, f"{event}: {_norm(args[i])}"
        return None
    if event in _READ_EVENTS:
        if args and _under(_norm(args[0]), priv):
            return READ_CODE, f"{event}: {_norm(args[0])}"
    return None


class Guard:
    """Install once per process. `on_read(detail)` / `on_write(detail)` raise the caller's exception (pytest skip / fail)."""

    def __init__(self, on_read, on_write, *, allow_reads: bool | None = None):
        self.on_read, self.on_write = on_read, on_write
        self.allow_reads = (os.environ.get(OPT_IN_ENV) == "1") if allow_reads is None else allow_reads
        self.active = True; self.observed = []; self._tl = threading.local()

    def __call__(self, event, args):
        if not self.active or getattr(self._tl, "busy", False):
            return
        if event not in ("open", "shutil.copytree", "shutil.copyfile", "os.symlink") and event not in _WRITE_EVENTS and event not in _READ_EVENTS:
            return
        self._tl.busy = True
        try:
            hit = classify(event, args)
        finally:
            self._tl.busy = False
        if hit is None:
            return
        code, detail = hit
        if code == READ_CODE and self.allow_reads:                              # COPY_CODE and WRITE_CODE are never lifted
            return
        self.observed.append((code, detail))
        (self.on_write if code == WRITE_CODE else self.on_read)(f"{code}: {detail}")


# ------------------------------------------------------------------ network: a test never contacts an outside host
NET_CODE = "TEST_NETWORK_BLOCKED"
_LOOPBACK_NAMES = {None, "", "localhost", "localhost.localdomain", "ip6-localhost", "ip6-loopback"}


def _loopback_host(h) -> bool:
    if isinstance(h, bytes):
        h = h.decode("ascii", "replace")
    if h in _LOOPBACK_NAMES:
        return True
    import ipaddress
    try:
        return ipaddress.ip_address(str(h).strip("[]").split("%")[0]).is_loopback
    except ValueError:
        return False


def classify_net(event: str, args: tuple) -> tuple[str, str] | None:
    """(NET_CODE, detail) for an outbound attempt to anything but loopback; None otherwise. AF_UNIX (local IPC) is not network."""
    if event in ("socket.connect", "socket.sendto") and len(args) > 1:
        addr = args[1]
        if isinstance(addr, tuple) and addr and not _loopback_host(addr[0]):
            return NET_CODE, f"{event} to {addr[0]!r}"
        return None
    if event == "socket.getaddrinfo" and args and not _loopback_host(args[0]):
        return NET_CODE, f"name resolution of {args[0]!r}"
    if event in ("socket.gethostbyname", "socket.gethostbyaddr") and args and not _loopback_host(args[0]):
        return NET_CODE, f"{event} {args[0]!r}"
    return None


class NetGuard:
    def __init__(self, on_block):
        self.on_block = on_block; self.observed = []

    def __call__(self, event, args):
        if not event.startswith("socket."):
            return
        hit = classify_net(event, args)
        if hit:
            self.observed.append(hit); self.on_block(f"{hit[0]}: {hit[1]}")


_INSTALLED: list = []
_NET: list = []


def install_net(on_block) -> NetGuard:
    import sys
    if _NET:
        return _NET[0]
    g = NetGuard(on_block); sys.addaudithook(g); _NET.append(g)
    return g


def install(on_read, on_write, *, allow_reads: bool | None = None) -> Guard:
    """Audit hooks cannot be removed; a second install in the same process returns the first guard."""
    import sys
    if _INSTALLED:
        return _INSTALLED[0]
    g = Guard(on_read, on_write, allow_reads=allow_reads); sys.addaudithook(g); _INSTALLED.append(g)
    return g
