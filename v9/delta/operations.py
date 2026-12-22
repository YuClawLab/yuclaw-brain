"""Visible state of bounded local operations (V10 R03-11 W11). Append-only records, one per operation, never a scheduler.

An operation records a stable request identity, the running process's identity (pid + kernel start time, so a reused pid is
never mistaken for the old operation), and real phase events. Status is DERIVED on reading: a record with no terminal event is
RUNNING only if its exact process is still alive, otherwise INTERRUPTED — never stuck as 'running'. Cancellation touches only the
operation's own verified process. A retry of a draft computation is idempotent by request identity; a real workbook write keeps its
own confirmation (the operation record never carries authority)."""
from __future__ import annotations

import fcntl
import json
import os
import pathlib
import signal
import time
import traceback
import uuid

from v9.delta import workspace as w
from v9.delta.contracts import DeltaRefusal
from v9.delta.store import now_ts

SCHEMA = "yuclaw.local-operation/1"
PHASES = ("QUEUED", "VALIDATING", "CALCULATING", "RECALCULATING", "WRITING", "VERIFYING", "COMPLETED", "FAILED", "CANCELED", "INTERRUPTED", "PUBLISHING")
TERMINAL = ("COMPLETED", "FAILED", "CANCELED", "INTERRUPTED")
KINDS = ("PRIORITY_EVALUATION", "COMPARISON_REPLAY", "WORKBOOK_RECALCULATION", "PACKAGE_CREATION", "CANDIDATE_VERIFICATION", "DRAFT_COMPUTATION", "BATCH_CHECKPOINT")
OUTPUT_STATES = ("NONE", "VERIFIED_OUTPUT_EXISTS", "INCOMPLETE_STAGING", "CONFLICTING_FILE", "ABSENT")


def _darwin_start_time(pid: int) -> str | None:
    """Return kernel time to the microsecond. Unavailable identity never permits cancellation."""
    if type(pid) is not int or not 0 < pid < 2**31:
        return None
    import ctypes
    import struct
    # Darwin sys/proc_info.h, PROC_PIDTBSDINFO (3). proc_bsdinfo has 12 uint32
    # fields, command and name, six 32-bit fields and two uint64 timestamps.
    layout = struct.Struct("=12I16s32s6I2Q")
    try:
        get_info = ctypes.CDLL("/usr/lib/libproc.dylib").proc_pidinfo
        get_info.argtypes = (ctypes.c_int, ctypes.c_int, ctypes.c_uint64, ctypes.c_void_p, ctypes.c_int)
        get_info.restype = ctypes.c_int
        buf = ctypes.create_string_buffer(layout.size)
        if get_info(pid, 3, 0, buf, layout.size) != layout.size:
            return None
        fields = layout.unpack(buf.raw)
    except (AttributeError, OSError, ValueError, struct.error):
        return None
    seconds, micros = fields[-2:]
    if fields[3] != pid or fields[1] == 5 or not seconds or micros >= 1_000_000:
        return None
    return f"darwin:{seconds}.{micros:06d}"


def _start_time(pid: int) -> str | None:
    """Kernel process start identifier. Return None when it cannot be verified."""
    if os.uname().sysname == "Darwin":
        return _darwin_start_time(pid)
    try:
        return pathlib.Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19]
    except (OSError, IndexError):
        return None


def process_identity(pid: int | None = None) -> dict:
    pid = pid or os.getpid()
    return {"pid": pid, "start_time": _start_time(pid), "host": os.uname().nodename}


def is_same_process(ident: dict) -> bool:
    """True only if the recorded process is alive and is the same process (a reused pid has another start time)."""
    return bool(ident) and ident.get("host") == os.uname().nodename and _start_time(int(ident["pid"])) == ident.get("start_time") and ident.get("start_time") is not None


class OperationLog:
    def __init__(self, root):
        self.root = pathlib.Path(root); self.path = self.root / "operations.jsonl"

    def records(self) -> list[dict]:
        if not self.path.exists():
            from v9.delta import history_presence as HP                         # R03-40 lead (RS2-01 class): not empty if an interrupted-save copy shows it existed
            HP.check(self.path)
            return []
        from v9.delta import jsonl_tail as JT                               # R0338-IR-02: one record per "\n" line; a torn final line from a crash is ignored.
        return JT.records(self.path)                                       # R0339-WB-JOURNAL: any other unreadable line was skipped silently; now JOURNAL_DAMAGED

    def _append(self, rec: dict):
        self.root.mkdir(parents=True, exist_ok=True)                        # R03-37: the folder is created by the first write, never by reading
        with open(self.root / ".operations.lock", "a+") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            try:
                from v9.delta import jsonl_tail as JT
                JT.seal(self.path)                                         # R0338-OPLOG-01: a torn last line (killed mid-append) no longer swallows this record
                with open(self.path, "a") as f:
                    f.write(json.dumps(rec, sort_keys=True, ensure_ascii=False, default=str) + "\n"); f.flush(); os.fsync(f.fileno())
            finally:
                fcntl.flock(fh, fcntl.LOCK_UN)

    def start(self, kind: str, request: dict, *, label: str = "", output: dict | None = None, staging: str | None = None) -> str:
        if kind not in KINDS:
            raise DeltaRefusal("OPERATION", f"unknown operation kind {kind!r}")
        op_id = f"op-{uuid.uuid4().hex[:16]}"
        self._append({"schema": SCHEMA, "op_id": op_id, "event": "STARTED", "kind": kind, "label": label[:120], "request_digest": w.digest(request), "process": process_identity(), "output": output, "staging": staging, "at": now_ts()})
        return op_id

    def phase(self, op_id: str, phase: str, *, units_done: int | None = None, units_total: int | None = None):
        if phase not in PHASES:
            raise DeltaRefusal("OPERATION", f"unknown phase {phase!r}")
        self._append({"schema": SCHEMA, "op_id": op_id, "event": "PHASE", "phase": phase, "units_done": units_done, "units_total": units_total, "at": now_ts()})

    def finish(self, op_id: str, outcome: str, *, output: dict | None = None, error_class: str | None = None, detail: str | None = None):
        if outcome not in TERMINAL:
            raise DeltaRefusal("OPERATION", f"not a terminal state {outcome!r}")
        self._append({"schema": SCHEMA, "op_id": op_id, "event": "FINISHED", "phase": outcome, "output": output, "error_class": error_class, "detail": (detail or "")[:400], "at": now_ts()})

    def state(self, op_id: str) -> dict:
        recs = [r for r in self.records() if r["op_id"] == op_id]
        if not any(r.get("event") == "STARTED" for r in recs):                 # R0338-OPLOG-01: its start was lost to a torn write
            raise DeltaRefusal("OPERATION_UNKNOWN", f"no operation {op_id}" if not recs else f"{op_id}: its start record was lost to an interrupted write")
        return _derive(recs)

    def all_states(self, limit=50) -> list[dict]:
        by = {}
        for r in self.records():
            by.setdefault(r["op_id"], []).append(r)
        # R0338-OPLOG-01: an operation whose STARTED line was lost to a torn write is not derivable; it is skipped, never a crash of every reader
        return [_derive(v) for v in [v for v in by.values() if any(r.get("event") == "STARTED" for r in v)][-limit:]]

    def reconcile(self) -> int:
        """Record INTERRUPTED once for operations whose exact process is gone. Reading alone never writes; this is the explicit step."""
        n = 0
        for st in self.all_states(10_000):
            if st["state"] == "INTERRUPTED" and not st["terminal_recorded"]:
                self.finish(st["op_id"], "INTERRUPTED", detail="the process stopped before recording a result"); n += 1
        return n

    def cancel(self, op_id: str) -> dict:
        """Signal only this operation's own process, and only if its identity still matches. Never a pid taken from the page."""
        st = self.state(op_id)
        if st["state"] != "RUNNING":
            raise DeltaRefusal("OPERATION_NOT_RUNNING", f"{op_id} is {st['state']}; only a running operation of this desk can be canceled")
        ident = st["process"]
        if not is_same_process(ident):
            raise DeltaRefusal("OPERATION_IDENTITY", f"{op_id}: the process no longer matches the recorded identity; nothing was signalled")
        os.kill(int(ident["pid"]), signal.SIGTERM); self.finish(op_id, "CANCELED", detail="cancel requested by the owner; the operation's own process was signalled")
        return self.state(op_id)


def _derive(recs: list[dict]) -> dict:
    s = next(r for r in recs if r["event"] == "STARTED"); fin = next((r for r in reversed(recs) if r["event"] == "FINISHED"), None); phases = [r for r in recs if r["event"] == "PHASE"]
    last = phases[-1] if phases else None
    out = {"op_id": s["op_id"], "kind": s["kind"], "label": s.get("label"), "request_digest": s["request_digest"], "process": s["process"], "started_at": s["at"], "last_progress_at": recs[-1]["at"], "phase": (last or {}).get("phase") or "QUEUED", "units_done": (last or {}).get("units_done"), "units_total": (last or {}).get("units_total"), "output": (fin or {}).get("output") or s.get("output"), "staging": s.get("staging"), "error_class": (fin or {}).get("error_class"), "detail": (fin or {}).get("detail"), "terminal_recorded": fin is not None}
    if fin is not None:
        out["state"] = fin["phase"]
    elif is_same_process(s["process"]):
        out["state"] = "RUNNING"
    else:
        out["state"] = "INTERRUPTED"
    return out


def output_state(op: dict) -> dict:
    """What exists at the operation's output after it stopped. Reads files; changes nothing."""
    out = op.get("output") or {}; path = out.get("path"); staging = op.get("staging")
    if not path:
        return {"state": "NONE"}
    p = pathlib.Path(path)
    if p.exists():
        if out.get("sha256") and _sha(p) != out["sha256"]:
            return {"state": "CONFLICTING_FILE", "path": p.name}
        return {"state": "VERIFIED_OUTPUT_EXISTS", "path": p.name}
    if staging and pathlib.Path(staging).exists():
        return {"state": "INCOMPLETE_STAGING", "path": pathlib.Path(staging).name}
    return {"state": "ABSENT"}


def _sha(p) -> str:
    import hashlib
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def next_action(op: dict, os_: dict) -> str:
    """A plain next step, without secrets or a traceback."""
    st, kind = op["state"], op["kind"]
    if st == "COMPLETED":
        return "completed; nothing to do"
    if st == "RUNNING":
        return "still running; check back or cancel it"
    if kind == "WORKBOOK_RECALCULATION":
        if os_["state"] == "VERIFIED_OUTPUT_EXISTS":
            return "a verified copy exists; open it on the workbook page. To recalculate it, run the workbook retry; no new approval is created"
        if os_["state"] == "INCOMPLETE_STAGING":
            return "a partial file from this operation exists and will be replaced safely by a new preview and confirmation of the same copy"
        if os_["state"] == "CONFLICTING_FILE":
            return "another file is at the destination; nothing was overwritten. Remove or rename it, then preview the copy again"
        return "no output was written; preview the copy again to confirm it (a restart is not fresh authority)"
    return "no output was written; retry this draft computation (retrying is idempotent)"


class track:
    """Context manager for one operation. Failures become FAILED with an error class; output identity is recorded on success."""

    def __init__(self, desk_root, kind, request, *, label="", output=None, staging=None):
        self.log = OperationLog(pathlib.Path(desk_root) / "review" / "ops"); self.kind, self.request, self.label, self.output, self.staging = kind, request, label, output, staging

    def __enter__(self):
        self.op_id = self.log.start(self.kind, self.request, label=self.label, output=self.output, staging=self.staging); self.phase("VALIDATING")
        return self

    def phase(self, p, **k):
        self.log.phase(self.op_id, p, **k)

    def done(self, output=None):
        self._out = output

    def __exit__(self, et, ev, tb):
        if et is None:
            self.log.finish(self.op_id, "COMPLETED", output=getattr(self, "_out", self.output))
        else:
            self.log.finish(self.op_id, "FAILED", error_class=getattr(ev, "code", et.__name__), detail=str(ev)[:400])
        return False


def idempotent_draft(desk_root, kind: str, request: dict, fn, *, label="") -> tuple:
    """Run a draft computation once for a request identity; a retry after an interruption returns the completed result."""
    log = OperationLog(pathlib.Path(desk_root) / "review" / "ops"); rd = w.digest(request)
    for st in reversed(log.all_states(10_000)):
        if st["request_digest"] == rd and st["kind"] == kind and st["state"] == "COMPLETED" and st.get("output") is not None:
            return st["output"], True
    with track(desk_root, kind, request, label=label) as t:
        t.phase("CALCULATING"); res = fn(); t.done(res)
    return res, False
