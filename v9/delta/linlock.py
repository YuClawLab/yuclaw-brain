"""R03-52 xp (XP-SRV-WRITE-01): the Linux locked start (--profile private or --egress-lock) as a launcher and a server child.

The default start is unchanged (one process, no limit). A locked start on Linux:

  launcher (this process, the one the user started)
    1. makes a private scratch folder (0700, short path) that becomes the server's TMPDIR, and a canary folder with one file, both its own;
    2. derives the server's write locations exactly as the macOS private start does (macpriv.write_locations: the workspace root that
       holds the desk, the ledger and output folders when they lie elsewhere, and the scratch folder; a location that is too broad - a
       system folder, the home folder itself or an ancestor of it - or that contains the installed program is refused, nothing starts);
    3. starts the server child with that start record, forwards Ctrl-C / termination to it, waits for it, then checks that the canary
       file is unchanged and removes the scratch and canary folders.
  server child
    applies ONE Landlock rule set (netlock.apply) that refuses outbound TCP as before AND limits file writes to the write locations plus
    /dev/null, then runs the write self-check (netlock.write_self_check): forbidden writes are tried against the canary folder and file
    and the home folder; if any succeeds, or if the limit cannot be established, the server REFUSES TO START (WRITE_LIMIT_UNAVAILABLE,
    EN/FR). There is no unconfined fallback in a locked start. Reading is not limited by this rule set.

The child dies with the launcher (PR_SET_PDEATHSIG) and refuses to run under any other parent."""
from __future__ import annotations

import ctypes
import json
import os
import pathlib
import shutil
import signal
import subprocess
import sys
import tempfile

from v9.delta.contracts import DeltaRefusal

ENV_CHILD = "YUCLAW_LINLOCK_CHILD"
CHILD_CODE = "import sys; sys.path.insert(0, sys.argv[1]); from v9.delta import linlock; sys.exit(linlock.child_main())"
CANARY_CONTENT = "yuclaw write-limit canary: this file must never change\n"
HERE = pathlib.Path(__file__).resolve()
_SPEC: dict = {}


def _pkg_root() -> str:
    return str(HERE.parents[2])                                                  # the folder holding the v9 package (checkout or site-packages)


def in_child() -> bool:
    return bool(_SPEC) or ENV_CHILD in os.environ


def wanted(profile: str, egress_lock) -> bool:
    """A locked start on Linux, started by the user (not already the server child)."""
    from v9.delta import netlock as _nl
    return sys.platform.startswith("linux") and _nl.requested(egress_lock, profile) and not in_child()


def child_scope() -> dict | None:
    """The write scope handed to this server child by its launcher (None in any other process)."""
    return dict(_SPEC["write_scope"]) if _SPEC.get("write_scope") else None


def _refusal(detail: str) -> DeltaRefusal:
    return DeltaRefusal("WRITE_LIMIT_UNAVAILABLE", f"{detail}; the server was not started")


def _flags() -> list:
    f = ["-B"]
    if sys.flags.isolated:
        f.append("-I")
    elif sys.flags.no_user_site:
        f.append("-s")
    return f


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def sweep_stale(base: str) -> list:
    """R03-52 xp (XP-SRV-WRITE-02): a launcher that was killed (SIGKILL) could not remove its scratch and canary folders (its server ends
    with it). The next locked start removes such folders: only names this module makes (ylw-<pid>- / ylwc-<pid>-), owned by this user,
    real folders (not links), whose launcher process no longer exists. Returns the names removed."""
    import re as _re
    import stat as _st
    out = []
    try:
        names = os.listdir(base)
    except OSError:
        return out
    for n in names:
        m = _re.fullmatch(r"ylwc?-(\d+)-[A-Za-z0-9_]+", n)
        if not m or int(m.group(1)) == os.getpid() or _alive(int(m.group(1))):
            continue
        p_ = os.path.join(base, n)
        try:
            st = os.lstat(p_)
        except OSError:
            continue
        if not _st.S_ISDIR(st.st_mode) or st.st_uid != os.getuid():
            continue
        shutil.rmtree(p_, ignore_errors=True); out.append(n)
    return out


def launch(serve_kwargs: dict, *, profile: str, profile_arg=None, out=None) -> int:
    """Prepare the scratch and canaries, run the server child until it ends, clean up. Returns the child's exit status. Raises
    DeltaRefusal(WRITE_LIMIT_UNAVAILABLE) before anything is served when the write locations are not acceptable."""
    from v9.delta import macpriv as _mp
    sdir = cdir = None; p = None; old = {}
    try:
        base = "/tmp" if len(tempfile.gettempdir()) > 60 else tempfile.gettempdir()
        sweep_stale(base)
        sdir = tempfile.mkdtemp(prefix=f"ylw-{os.getpid()}-", dir=base)
        try:
            wdirs = _mp.write_locations(serve_kwargs, sdir, runtime=(_pkg_root(), sys.prefix, sys.base_prefix))
        except (ValueError, OSError) as exc:
            raise _refusal(f"the write locations are not acceptable ({exc if isinstance(exc, ValueError) else type(exc).__name__})") from None
        cdir = tempfile.mkdtemp(prefix=f"ylwc-{os.getpid()}-", dir=base)
        if any(cdir == d or cdir.startswith(d.rstrip("/") + "/") for d in wdirs):
            raise _refusal("the canary folder would lie inside a write location")
        cfile = os.path.join(cdir, "keep.txt")
        with open(cfile, "w", encoding="utf-8") as f:
            f.write(CANARY_CONTENT)
        os.chmod(cfile, 0o600)
        spec = {"schema": "yuclaw.linlock-child/1", "launcher_pid": os.getpid(), "serve": serve_kwargs, "profile": profile, "profile_arg": profile_arg,
                "write_scope": {"dirs": wdirs, "files": ["/dev/null"], "scratch": sdir, "canary": {"dir": cdir, "file": cfile, "content": CANARY_CONTENT}}}
        env = dict(os.environ); env[ENV_CHILD] = json.dumps(spec); env["TMPDIR"] = sdir
        argv = [sys.executable] + _flags() + ["-c", CHILD_CODE, _pkg_root()]
        try:
            p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, env=env, close_fds=True)
        except OSError as exc:
            raise _refusal(f"the server could not be started ({type(exc).__name__})") from None

        def fwd(signum, _frame):
            if p is not None and p.poll() is None:
                try:
                    p.send_signal(signum)
                except OSError:
                    pass
        for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            old[sig] = signal.signal(sig, fwd)
        while True:
            try:
                rc = p.wait()
                break
            except KeyboardInterrupt:
                fwd(signal.SIGINT, None)
        return rc
    finally:
        for sig, h in old.items():
            signal.signal(sig, h)
        if p is not None and p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill(); p.wait(timeout=10)
        if cdir:
            try:
                with open(os.path.join(cdir, "keep.txt"), encoding="utf-8") as f:
                    unchanged = f.read() == CANARY_CONTENT and sorted(os.listdir(cdir)) == ["keep.txt"]
            except OSError:
                unchanged = False
            if not unchanged:
                print(json.dumps({"warning": "WRITE_CANARY_CHANGED", "detail": "the write-limit canary changed while the server ran"}), file=sys.stderr, flush=True)
            shutil.rmtree(cdir, ignore_errors=True)
        if sdir:
            shutil.rmtree(sdir, ignore_errors=True)


def child_main() -> int:
    """The server child: read the start record, die with the launcher, serve under the lock with the write limit."""
    raw = os.environ.pop(ENV_CHILD, None)
    try:
        spec = json.loads(raw or "")
        assert spec.get("schema") == "yuclaw.linlock-child/1" and isinstance(spec.get("write_scope"), dict)
    except (ValueError, AssertionError):
        print(json.dumps({"refusal": "WRITE_LIMIT_UNAVAILABLE", "detail": "no valid start record from the launcher; the server was not started"}), file=sys.stderr)
        return 1
    try:
        ctypes.CDLL(None, use_errno=True).prctl(1, signal.SIGTERM, 0, 0, 0)        # PR_SET_PDEATHSIG: end with the launcher
    except (OSError, AttributeError):
        pass
    if os.getppid() != spec["launcher_pid"]:
        return 1
    _SPEC.clear(); _SPEC.update(spec)
    from v9.delta import web
    kw = dict(spec["serve"])
    try:
        # the start's own arguments as given (a profile that came from the environment or the workspace's start setting is resolved again
        # here from the same sources, so the start record names the same origin)
        web.serve(kw.pop("workspace"), kw.pop("out_dir"), kw.pop("port"), kw.pop("host"), profile=spec.get("profile_arg"), **kw)
    except DeltaRefusal as exc:
        print(json.dumps({"refusal": exc.code, "detail": str(exc)}), file=sys.stderr); return 1
    except OSError as exc:
        import errno as _errno
        if exc.errno == _errno.EADDRINUSE:
            print(json.dumps({"refusal": "PORT_IN_USE", "detail": "the port is already in use by another program; nothing was stopped"}), file=sys.stderr); return 1
        print(json.dumps({"environment_error": str(exc)}), file=sys.stderr); return 3
    except KeyboardInterrupt:
        return 0
    return 0
