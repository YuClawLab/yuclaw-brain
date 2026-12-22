"""R03-11 W11: derived state, stale-running detection by process identity, cancel limits, idempotent retry, output states."""
import json, os, pathlib, signal, subprocess, sys, time

import pytest

from v9.delta import operations as O
from v9.delta.contracts import DeltaRefusal


def _log(tmp):
    return O.OperationLog(tmp)


def test_phases_and_terminal_state(tmp_path):
    L = _log(tmp_path); i = L.start("DRAFT_COMPUTATION", {"a": 1}); L.phase(i, "CALCULATING", units_done=3, units_total=8); s = L.state(i)
    assert s["state"] == "RUNNING" and s["phase"] == "CALCULATING" and s["units_done"] == 3
    L.finish(i, "COMPLETED", output={"path": "x"}); assert L.state(i)["state"] == "COMPLETED"


def test_a_dead_process_is_interrupted_not_running(tmp_path):
    L = _log(tmp_path); i = L.start("DRAFT_COMPUTATION", {"a": 2})
    # forge a record whose process does not match any live one
    rec = {"schema": O.SCHEMA, "op_id": "op-forged", "event": "STARTED", "kind": "DRAFT_COMPUTATION", "label": "", "request_digest": "r", "process": {"pid": 999999, "start_time": "1", "host": os.uname().nodename}, "output": None, "staging": None, "at": "2026-11-08T00:00:00Z"}
    L._append(rec); assert L.state("op-forged")["state"] == "INTERRUPTED"
    L.reconcile(); assert L.state("op-forged")["terminal_recorded"] and L.state("op-forged")["state"] == "INTERRUPTED"
    L.reconcile(); assert len([r for r in L.records() if r["op_id"] == "op-forged" and r["event"] == "FINISHED"]) == 1


def test_reused_pid_is_not_adopted(tmp_path):
    L = _log(tmp_path); me = os.getpid(); rec = {"schema": O.SCHEMA, "op_id": "op-pid", "event": "STARTED", "kind": "DRAFT_COMPUTATION", "label": "", "request_digest": "r", "process": {"pid": me, "start_time": "12345", "host": os.uname().nodename}, "output": None, "staging": None, "at": "t"}
    L._append(rec); assert L.state("op-pid")["state"] == "INTERRUPTED"          # same pid, different start time: not the old operation
    with pytest.raises(DeltaRefusal) as ei:
        L.cancel("op-pid")
    assert ei.value.code == "OPERATION_NOT_RUNNING"


def test_cancel_only_signals_the_verified_own_process(tmp_path):
    L = _log(tmp_path); code = "import sys,time,pathlib; sys.path.insert(0,sys.argv[1]); from v9.delta import operations as O; L=O.OperationLog(sys.argv[2]); i=L.start('DRAFT_COMPUTATION',{'x':1}); print(i,flush=True); time.sleep(30)"
    p = subprocess.Popen([sys.executable, "-I", "-c", code, str(pathlib.Path(__file__).resolve().parents[1]), str(tmp_path)], stdout=subprocess.PIPE, text=True); i = p.stdout.readline().strip()
    assert L.state(i)["state"] == "RUNNING"; L.cancel(i); assert L.state(i)["state"] == "CANCELED"; p.wait(timeout=10); assert p.returncode != 0
    with pytest.raises(DeltaRefusal):
        L.cancel(i)
    assert os.getpid() != p.pid


def test_interrupted_child_is_seen_as_interrupted_and_retry_is_idempotent(tmp_path):
    code = "import sys,time,pathlib; sys.path.insert(0,sys.argv[1]); from v9.delta import operations as O; L=O.OperationLog(sys.argv[2]); i=L.start('DRAFT_COMPUTATION',{'q':1}); L.phase(i,'CALCULATING'); print(i,flush=True); time.sleep(30)"
    p = subprocess.Popen([sys.executable, "-I", "-c", code, str(pathlib.Path(__file__).resolve().parents[1]), str(tmp_path)], stdout=subprocess.PIPE, text=True); i = p.stdout.readline().strip(); os.kill(p.pid, signal.SIGKILL); p.wait(timeout=10)
    L = _log(tmp_path); assert L.state(i)["state"] == "INTERRUPTED" and L.state(i)["phase"] == "CALCULATING"
    desk = tmp_path.parent / (tmp_path.name + "_desk"); (desk / "review").mkdir(parents=True); calls = []
    r1, again = O.idempotent_draft(desk, "PRIORITY_EVALUATION", {"z": 1}, lambda: (calls.append(1), {"id": "EP-9"})[1]); assert r1 == {"id": "EP-9"} and again is False
    r2, again2 = O.idempotent_draft(desk, "PRIORITY_EVALUATION", {"z": 1}, lambda: (calls.append(1), {"id": "EP-10"})[1]); assert r2 == r1 and again2 is True and len(calls) == 1


def test_output_states_and_next_actions(tmp_path):
    target = tmp_path / "copy.xlsx"; st = tmp_path / ".staging"
    op = {"state": "INTERRUPTED", "kind": "WORKBOOK_RECALCULATION", "output": {"path": str(target), "sha256": "abc"}, "staging": str(st)}
    assert O.output_state(op)["state"] == "ABSENT" and "confirm" in O.next_action(op, O.output_state(op))
    st.write_bytes(b"x"); assert O.output_state(op)["state"] == "INCOMPLETE_STAGING"
    target.write_bytes(b"other"); op_ = dict(op, output={"path": str(target), "sha256": "abc"}); assert O.output_state(op_)["state"] == "CONFLICTING_FILE" and "nothing was overwritten" in O.next_action(op_, O.output_state(op_))
    import hashlib
    op_ok = dict(op, output={"path": str(target), "sha256": hashlib.sha256(b"other").hexdigest()}); assert O.output_state(op_ok)["state"] == "VERIFIED_OUTPUT_EXISTS" and "verified" in O.next_action(op_ok, O.output_state(op_ok))


def test_track_records_failure_class(tmp_path):
    desk = tmp_path / "d"
    with pytest.raises(DeltaRefusal):
        with O.track(desk, "PACKAGE_CREATION", {"p": 1}, label="x"):
            raise DeltaRefusal("PACKAGE_TOO_LARGE", "boom")
    st = O.OperationLog(desk / "review" / "ops").all_states()[-1]; assert st["state"] == "FAILED" and st["error_class"] == "PACKAGE_TOO_LARGE"
