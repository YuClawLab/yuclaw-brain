"""R03-44 (worker ym): a short Unix-socket directory for the disposable PostgreSQL 16 test nodes. Pytest-free.

Why: a Unix-domain socket path is limited by the kernel (sun_path, 108 bytes including the terminating NUL). The disposable
test nodes put the socket ``.s.PGSQL.<port>`` in their temporary cluster folder; when TMPDIR is a long scratch folder (as in the
R03-43/R03-44 suites: ``/tmp/example/-home-…/scratchpad/…/tmp/yuclaw-pg16-xxxxxxxx``) the socket path is longer than the
limit, the postmaster cannot create it and ``pg_ctl start`` fails ("could not start server"), so the tests were skipped.

What this changes: ONLY where the socket lives. The cluster's data folder and log stay in the temporary folder (TMPDIR); the node
still has no TCP listen address (listen_addresses=''), trust authentication for the throwaway user, synthetic rows only. When the
temporary folder is short enough the socket stays there as before. Otherwise a new private folder (mode 0700, created by
tempfile.mkdtemp, removed in the test teardown) is made in the per-user runtime folder ($XDG_RUNTIME_DIR, itself 0700 and owned
by the user) or, failing that, in /tmp. Nothing is installed and no control is relaxed."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile

SUN_PATH_MAX = 107                     # usable bytes of sockaddr_un.sun_path on Linux (108 including NUL)


def socket_path(directory: str, port: int) -> str:
    return os.path.join(directory, f".s.PGSQL.{int(port)}")


def fits(directory: str, port: int) -> bool:
    return len(os.fsencode(socket_path(directory, port))) <= SUN_PATH_MAX


def _short_parents():
    xdg = os.environ.get("XDG_RUNTIME_DIR")
    if xdg and os.path.isdir(xdg) and os.stat(xdg).st_uid == os.getuid():
        yield xdg
    yield "/tmp"


def socket_dir(preferred: str, port: int, *, prefix: str = "ypg-") -> tuple[str, bool]:
    """(directory for the node's Unix socket, created_here). `preferred` (the cluster's temp folder) is used when the socket path
    fits; otherwise a fresh private folder in a short parent. created_here=True means the caller removes it (cleanup())."""
    if fits(preferred, port):
        return preferred, False
    for parent in _short_parents():
        if fits(os.path.join(parent, prefix + "x" * 8), port):
            return tempfile.mkdtemp(prefix=prefix, dir=parent), True
    raise OSError(f"no socket folder short enough for port {port} (limit {SUN_PATH_MAX} bytes)")


def cleanup(directory: str | None, created_here: bool) -> None:
    if directory and created_here:
        shutil.rmtree(directory, ignore_errors=True)


def stop_at_class_cleanup(cls, pgbin, data: str) -> None:
    """R03-51 xv (XV-LEFTOVER-PG-01): register `pg_ctl stop` as a CLASS CLEANUP immediately after a successful `pg_ctl start`.
    unittest (and pytest's unittest plugin) skip tearDownClass when setUpClass raises, but always run class cleanups. Before this, any
    exception after the start (a missing schema file in an installed-layout run, a refused connection, a failed DDL) left the
    disposable postmaster running for ever (orphans of earlier installed runs: yuclaw-f4pg-* under /tmp/example/wvi*). A second
    stop after tearDownClass is harmless (pg_ctl reports "no server running")."""
    ctl = os.path.join(str(pgbin), "pg_ctl")
    cls.addClassCleanup(lambda: subprocess.run([ctl, "-D", str(data), "stop", "-m", "fast", "-w"], capture_output=True))
