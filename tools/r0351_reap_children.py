"""R03-51 xv (worker, Claude; not independent): run ONE check command and stop every process it leaves behind (XV-LEFTOVER-SRV-01).

Why: post-seal journeys (tools/r0334/connected_journey_r0334.py and its copy evidence_r0342/wk/scripts/specimen_journey_r0342.py) start
practice servers as `timeout 3000 python -m v9.delta start ...` with start_new_session=True. In step J12 the main server is put back into
S["srv"] only in the SECOND try/finally; when the first block raises (it did in R03-50, EN and FR, both scripts) the main server is never
stopped and lives on (4 servers + their `timeout` wrappers after R03-50 D1, stopped by hand). Process-group or command-name cleanup cannot
see them (new session; `pkill -f` loops are forbidden). This wrapper makes itself a Linux child subreaper (prctl PR_SET_CHILD_SUBREAPER):
every descendant orphaned by the check is re-parented to it, so after the command exits the wrapper knows each leftover by EXACT PID
(it is their parent), stops it (SIGTERM, then SIGKILL after a grace period), reaps it and records it. Nothing outside the command's own
process tree can be touched: a process is only ever signalled when its parent is this wrapper.

usage: python3 -B tools/r0351_reap_children.py [--record OUT.json] [--grace SECONDS] [--fail-on-leftover] -- COMMAND [ARGS...]
exit: the command's exit code; 97 with --fail-on-leftover when anything was left behind; 3 when the subreaper is unavailable (non-Linux):
the command is then NOT run (no silent fallback to an unsupervised run)."""
from __future__ import annotations

import ctypes
import json
import os
import signal
import subprocess
import sys
import time

PR_SET_CHILD_SUBREAPER = 36


def become_subreaper() -> bool:
    if not sys.platform.startswith("linux"):
        return False
    try:
        libc = ctypes.CDLL(None, use_errno=True)
        return libc.prctl(PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0) == 0
    except (OSError, AttributeError):
        return False


def _stat(pid: int):
    """(ppid, state) from /proc/<pid>/stat; None when the process is gone."""
    try:
        raw = open(f"/proc/{pid}/stat", "rb").read().decode("utf-8", "replace")
    except OSError:
        return None
    rest = raw[raw.rindex(")") + 2:].split()
    return int(rest[1]), rest[0]


def _args(pid: int) -> str:
    try:
        return open(f"/proc/{pid}/cmdline", "rb").read().replace(b"\0", b" ").decode("utf-8", "replace").strip()[:400]
    except OSError:
        return ""


def children(me: int | None = None) -> list[int]:
    """PIDs whose parent is `me` (default: this process), excluding zombies (those are reaped, not signalled)."""
    me = os.getpid() if me is None else me
    out = []
    for d in os.listdir("/proc"):
        if d.isdigit():
            st = _stat(int(d))
            if st and st[0] == me and st[1] != "Z":
                out.append(int(d))
    return sorted(out)


def _reap_zombies() -> None:
    while True:
        try:
            pid, _ = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            return
        if pid == 0:
            return


def stop_leftovers(grace: float = 10.0, rounds: int = 8) -> list[dict]:
    """Stop every child of this process; repeat because stopping a wrapper re-parents its own children to us."""
    stopped = []
    for _ in range(rounds):
        _reap_zombies(); kids = children()
        if not kids:
            break
        for pid in kids:
            rec = {"pid": pid, "args": _args(pid), "signal": "SIGTERM"}
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                rec["signal"] = "ALREADY_GONE"
            stopped.append(rec)
        t_end = time.monotonic() + grace
        while time.monotonic() < t_end:
            _reap_zombies()
            if not any(_stat(p) and _stat(p)[1] != "Z" for p in kids):
                break
            time.sleep(0.05)
        for rec in stopped:
            st = _stat(rec["pid"])
            if rec["pid"] in kids and st and st[1] != "Z":
                try:
                    os.kill(rec["pid"], signal.SIGKILL); rec["signal"] = "SIGTERM+SIGKILL"
                except ProcessLookupError:
                    pass
        time.sleep(0.05); _reap_zombies()
    return stopped


def main(argv: list[str]) -> int:
    rec_path, grace, fail = None, 10.0, False
    while argv and argv[0] != "--":
        a = argv.pop(0)
        if a == "--record":
            rec_path = argv.pop(0)
        elif a == "--grace":
            grace = float(argv.pop(0))
        elif a == "--fail-on-leftover":
            fail = True
        else:
            print(__doc__, file=sys.stderr); return 2
    if not argv or argv[0] != "--" or len(argv) < 2:
        print(__doc__, file=sys.stderr); return 2
    cmd = argv[1:]
    rec = {"schema": "yuclaw.r0351-reap/1", "command": cmd, "subreaper": become_subreaper(), "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    if not rec["subreaper"]:
        rec.update(state="SUBREAPER_UNAVAILABLE", returncode=None, leftovers=[])
        if rec_path:
            open(rec_path, "w").write(json.dumps(rec, indent=1) + "\n")
        print("reap: subreaper unavailable on this platform; command NOT run", file=sys.stderr); return 3
    t0 = time.monotonic()
    p = subprocess.Popen(cmd)
    try:
        rc = p.wait()
    except KeyboardInterrupt:
        p.send_signal(signal.SIGINT); rc = p.wait()
    left = stop_leftovers(grace)
    rec.update(state="LEFTOVERS_STOPPED" if left else "CLEAN", returncode=rc, wall_seconds=round(time.monotonic() - t0, 2), leftovers=left,
               remaining_children_after=children())
    if rec_path:
        open(rec_path, "w").write(json.dumps(rec, indent=1, ensure_ascii=False) + "\n")
    if left:
        print(f"reap: {len(left)} leftover process(es) of the command stopped by exact PID: " + ", ".join(str(x['pid']) for x in left), file=sys.stderr)
    return 97 if (fail and left) else rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
