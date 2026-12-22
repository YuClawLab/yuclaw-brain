#!/usr/bin/env python3
"""R03-50 wa - macOS check of the EXACT candidate: the reader (M2 fixes) AND the private server start (launcher + sandboxed server).

PREPARED PROCEDURE. Written and Linux-tested (argument handling, JSON structure, evaluators) by Claude WITHOUT a Mac: it has never run on
a Mac. A result counts as native Mac evidence only when a PERSON runs it on a Mac against the exact wheel and fills who_ran_it.

    python3 -I mac_check_r0350.py --candidate "/path/to/R03-50C_xxxx" --expect-wheel-sha256 <64 hex> --work "/path/to/a new check folder"

Stage 1 runs the candidate's mac_handoff/mac_check_r0349.py unchanged (host, identity, install into a new venv under a folder with spaces
and accents, installed reader check, R03-49 Darwin tests, AI Protection reader section, recovery: EN/FR pages, restart, offline package
replay and CORRUPT-PACKAGE refusal) and folds its JSON in. Stage 2 adds, against that same installed venv:
  reader_suite      installed tests: test_v10_r0349_wm_mac_reader.py (Darwin classes), test_v10_r0350_wa_m2_fixes.py, test_v10_r0350_wa_macpriv.py
  pdf_import        an ordinary synthetic PDF through the confined reader (pdfsource.derive): text of each page (NOT_RUN when pdftotext is absent)
  interrupted_jobs  a reader job cancelled mid-run, a job stopped by its time limit, no process or scratch folder left; an operation whose
                    process is killed is INTERRUPTED and recorded once
  stale_ids         operation log: Darwin start time readable and stable; a dead pid, a reused pid (other start time) and an unknown identity
                    are never RUNNING and never signalled; a live operation is cancelled by signalling only its own process
  busy_port         `start --port P` with P taken: PORT_IN_USE, nothing started (default and private profile)
  corrupt_package   from stage 1 (recovery: edited / dropped / unknown-semantic packages REFUSED)
  private_cli       `start --profile private`: launcher + sandboxed server come up, EN/FR AI Protection names the macOS server sandbox,
                    reader check AVAILABLE through the launcher, offline setting on; lsof of the server process shows no outbound socket;
                    stopping the launcher stops the server
  private_session   the SAME private session exercises server and reader: the real launcher (macpriv.launch, real sandbox-exec, real server
                    profile) starts a test-harness server child that, after its live self-check passed, imports one file of each class
                    (CSV, HTML text, HTML tables / inline XBRL, workbook inspect + snapshot, archive, returned workbook, PDF) through the
                    launcher, and then tries an outbound TCP connection and a unix-socket relay to listeners of THIS script (must be DENIED,
                    nothing received)
Every step records PASS, FAIL or NOT_RUN (with the reason). Writes <work>/MAC_CHECK_R0350.json (or --out). Exit 0 only when every step PASSED;
1 when a step failed or did not run; 2 when refused early (not a Mac, bad arguments, identity/install failure).

It NEVER: uses sudo; changes System Integrity Protection, Gatekeeper, quarantine flags, the firewall, network or privacy settings; deletes or
overwrites an existing folder; downloads anything; reads personal files. Fictional data only; every network endpoint is a listener this
script or the product opens on 127.0.0.1 or a unix socket in its own folder."""
import argparse
import datetime
import json
import os
import pathlib
import re
import select
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

SCHEMA = "yuclaw.mac-check-r0350/1"
VENV_PARENT = "Vérif YUCLAW d’essai é"
STEPS = ("base_r0349", "reader_suite", "pdf_import", "interrupted_jobs", "stale_ids", "busy_port", "corrupt_package", "private_cli", "private_session")
TEST_FILES = ("test_v10_r0349_wm_mac_reader.py", "test_v10_r0350_wa_m2_fixes.py", "test_v10_r0350_wa_macpriv.py")
STATUSES = ("PASS", "FAIL", "NOT_RUN")


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def run(argv, *, cwd, timeout=1800, env=None):
    try:
        r = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=env)
        return {"rc": r.returncode, "stdout": r.stdout, "stderr": r.stderr[-6000:]}
    except subprocess.TimeoutExpired:
        return {"rc": None, "stdout": "", "stderr": "TIMEOUT"}


def not_run(reason):
    return {"status": "NOT_RUN", "reason": reason}


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description="R03-50 macOS check (reader + private server). Run by a person on a Mac.")
    ap.add_argument("--candidate", required=True, help="the candidate folder (holds wheel/, SHA256SUMS, install.sh, mac_handoff/)")
    ap.add_argument("--expect-wheel-sha256", required=True, help="the full 64-hex SHA-256 of the candidate wheel")
    ap.add_argument("--work", required=True, help="a NEW folder for this check (a venv is created inside it)")
    ap.add_argument("--out", help="result JSON (default <work>/MAC_CHECK_R0350.json)")
    ap.add_argument("--only", help="comma-separated stage-2 steps to run (default: all); base_r0349 always runs first")
    a = ap.parse_args(argv)
    if not re.fullmatch(r"[0-9a-fA-F]{64}", a.expect_wheel_sha256 or ""):
        ap.error("--expect-wheel-sha256 must be 64 hexadecimal characters (the full digest, never a prefix)")
    only = None
    if a.only:
        only = [x.strip() for x in a.only.split(",") if x.strip()]
        bad = [x for x in only if x not in STEPS]
        if bad:
            ap.error(f"unknown step(s) {', '.join(bad)}; known: {', '.join(STEPS)}")
    a.only_steps = only
    return a


def new_result(a):
    return {"schema": SCHEMA, "started_at": now(), "finished_at": None, "candidate": str(a.candidate), "expect_wheel_sha256": a.expect_wheel_sha256.lower(),
            "platform": sys.platform, "automated_result": "FAIL", "reason": "RUN_NOT_COMPLETED", "steps": {k: not_run("NOT_REACHED") for k in STEPS},
            "who_ran_it": None, "claude_ran_this_on_a_mac": False,
            "note": "fill who_ran_it by hand; native Mac evidence only when a person ran this on a Mac against the exact wheel; NOT_RUN is never a pass",
            "not_run_by_this_script": ["EN/FR browser journey by hand (desktop and 375 px)", "genuine Excel native saves (XL-* actions)",
                                       "Gatekeeper/quarantine prompts (recorded by stage 1, never bypassed)", "a packet capture of the whole machine"]}


def finish(res):
    res["finished_at"] = now()
    bad = [k for k, v in res["steps"].items() if v.get("status") != "PASS"]
    res["automated_result"] = "PASS" if not bad else "FAIL"
    res["reason"] = None if not bad else "NOT_PASSED: " + ", ".join(f"{k}={res['steps'][k].get('status')}" for k in bad)
    return res


# ---------------------------------------------------------------- evaluators (pure; Linux-tested)
def fold_base(base: dict) -> dict:
    """Stage 1 (mac_check_r0349 JSON) -> base_r0349 and corrupt_package steps."""
    st = (base or {}).get("steps") or {}
    out = {"base_r0349": {"status": "PASS" if base and base.get("automated_result") == "PASS" else "FAIL", "automated_result": (base or {}).get("automated_result"),
                          "reason": (base or {}).get("reason"), "steps": {k: (v or {}).get("status") for k, v in st.items()}}}
    rec = st.get("recovery") or {}
    if not rec or rec.get("status") == "NOT_RUN":
        out["corrupt_package"] = not_run("the recovery step of stage 1 did not run")
    else:
        out["corrupt_package"] = {"status": "PASS" if rec.get("corrupt_refused") is True else "FAIL", "corrupt_refused": rec.get("corrupt_refused"),
                                  "replay_reproduced": rec.get("replay_reproduced"), "source": "stage 1 recovery (mac_handoff/recovery_check.py)"}
    return out


def eval_tests(rows_by_file: dict) -> dict:
    """PASS when no FAIL/ERROR in any file and the R03-49 Darwin classes actually ran (a run of only skips is not a pass)."""
    counts = {f: {k: sum(1 for r in rows if r[1] == k) for k in ("PASS", "FAIL", "ERROR", "SKIP")} for f, rows in rows_by_file.items()}
    darwin = [r for r in rows_by_file.get(TEST_FILES[0], []) if ".Darwin" in r[0]]
    ok = (set(rows_by_file) == set(TEST_FILES) and all(c["FAIL"] == 0 and c["ERROR"] == 0 for c in counts.values()) and any(r[1] == "PASS" for r in darwin)
          and all(c["PASS"] > 0 for c in counts.values()))
    return {"status": "PASS" if ok else "FAIL", "counts": counts, "darwin_ran": sum(1 for r in darwin if r[1] == "PASS"),
            "failures": [r for rows in rows_by_file.values() for r in rows if r[1] in ("FAIL", "ERROR")][:40]}


def eval_private_pages(en: str, fr: str) -> dict:
    need = ('data-lock-mechanism="macos-seatbelt-server/1"', 'data-egress-lock="ON"', 'data-profile="private"', 'data-reader-check="AVAILABLE"', 'data-offline-setting="1"',
            'data-unix-sockets="REFUSED"')
    miss = {L: [n for n in need if n not in h] for L, h in (("en", en or ""), ("fr", fr or ""))}
    words = {"en": "This server: private profile on macOS" in (en or ""), "fr": "Ce serveur : profil privé sur macOS" in (fr or "")}
    leaks = [L for L, h in (("en", en or ""), ("fr", fr or "")) if "/Users/" in h or "/private/var/" in h or "Traceback" in h]
    ok = not any(miss.values()) and all(words.values()) and not leaks
    return {"status": "PASS" if ok else "FAIL", "missing": miss, "wording": words, "path_or_traceback_in": leaks}


def eval_lsof(text: str, ui_port: int) -> dict:
    """lsof -nP -a -p <server> -i: only the page listener and accepted loopback connections on it may appear."""
    rows = [ln for ln in (text or "").splitlines()[1:] if ln.strip()]
    bad = []
    for ln in rows:
        name = ln.split()[-2] if ln.rstrip().endswith(")") else ln.split()[-1]
        st = ln.rstrip()[ln.rstrip().rfind("(") + 1:-1] if ln.rstrip().endswith(")") else ""
        if st == "LISTEN":
            if not re.fullmatch(rf"127\.0\.0\.1:{ui_port}|\[::1\]:{ui_port}", name):
                bad.append(ln)
        elif "->" in name:
            local, remote = name.split("->", 1)
            if not re.fullmatch(rf"(127\.0\.0\.1|\[::1\]):{ui_port}", local) or not remote.startswith(("127.0.0.1:", "[::1]:")):
                bad.append(ln)
        else:
            bad.append(ln)
    return {"status": "PASS" if not bad else "FAIL", "rows": rows[:40], "unexpected": bad[:40]}


def eval_session(r: dict) -> dict:
    """The harness child's report (see SESSION_CHILD): every class imported through the launcher, outbound attempts DENIED and unseen."""
    classes = (r or {}).get("imports") or {}
    want = ("csv", "html_text", "html_tables", "xlsx_inspect", "xlsx_snapshot", "zip", "returned_workbook", "pdf")
    failed = [k for k in want if (classes.get(k) or {}).get("status") not in ("OK", "NOT_RUN_TOOL_ABSENT")]
    pdf_absent = (classes.get("pdf") or {}).get("status") == "NOT_RUN_TOOL_ABSENT"
    out_ok = all(str(v).startswith("DENIED") for v in ((r or {}).get("after_go_outbound") or {}).values()) and bool((r or {}).get("after_go_outbound"))
    seen = (r or {}).get("check_script_listeners_received") or {}
    ok = (bool(r) and (r.get("reader_check") or {}).get("available") is True and (r.get("reader_check") or {}).get("via_launcher") is True and not failed
          and out_ok and not any(seen.values()) and r.get("lock_mechanism") == "macos-seatbelt-server/1")
    status = ("NOT_RUN" if pdf_absent else "PASS") if ok else "FAIL"                    # a class not exercised is never a pass
    return {"status": status, "reason": "the PDF class was not exercised: pdftotext is not installed" if ok and pdf_absent else None, "failed_classes": failed,
            "pdf": (classes.get("pdf") or {}).get("status"), "after_go_outbound": (r or {}).get("after_go_outbound"), "listeners_received": seen}


# ---------------------------------------------------------------- code run by the installed interpreter (venv python)
TEST_RUNNER = r'''
import importlib.util, json, sys, unittest
spec = importlib.util.spec_from_file_location("handoff_test", sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
suite = unittest.defaultTestLoader.loadTestsFromModule(m)
class R(unittest.TextTestResult):
    def __init__(s, *a, **k):
        super().__init__(*a, **k); s.rows = []
    def addSuccess(s, t): super().addSuccess(t); s.rows.append([t.id(), "PASS", ""])
    def addFailure(s, t, e): super().addFailure(t, e); s.rows.append([t.id(), "FAIL", s._exc_info_to_string(e, t)[-3000:]])
    def addError(s, t, e): super().addError(t, e); s.rows.append([t.id(), "ERROR", s._exc_info_to_string(e, t)[-3000:]])
    def addSkip(s, t, why): super().addSkip(t, why); s.rows.append([t.id(), "SKIP", why])
res = unittest.TextTestRunner(resultclass=R, verbosity=2, stream=sys.stderr).run(suite)
import v9.delta
print(json.dumps({"imported_from": v9.delta.__file__, "rows": res.rows, "ran": res.testsRun}))
'''

PDF_BYTES = r'''
def synthetic_pdf(pages):
    objs = []
    for t in pages:
        stream = ("BT /F1 12 Tf 72 700 Td (%s) Tj ET" % t).encode()
        objs.append(b"<</Length %d>>stream\n%s\nendstream" % (len(stream), stream))
    n = len(pages); kids = " ".join("%d 0 R" % (3 + n + i) for i in range(n))
    body = ([b"<</Type/Catalog/Pages 2 0 R>>", ("<</Type/Pages/Kids[%s]/Count %d>>" % (kids, n)).encode()] + objs
            + [("<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents %d 0 R/Resources<</Font<</F1 %d 0 R>>>>>>" % (3 + i, 3 + 2 * n)).encode() for i in range(n)]
            + [b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"])
    out = bytearray(b"%PDF-1.4\n"); off = []
    for i, b in enumerate(body):
        off.append(len(out)); out += b"%d 0 obj\n" % (i + 1) + b + b"\nendobj\n"
    x = len(out); out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(body) + 1)
    for o in off:
        out += b"%010d 00000 n \n" % o
    out += b"trailer<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % (len(body) + 1, x)
    return bytes(out)
'''

PDF_CHECK = PDF_BYTES + r'''
import json
from v9.delta import isolation as I, pdfsource as PS
cap = I.capability(refresh=True)
d = PS.derive(synthetic_pdf(["Fictional page one ZZFX", "Fictional page two ZZFX"]))
pages = [p["text"] for p in d.get("pages") or []]
print(json.dumps({"reader": cap.get("available"), "state": d["state"], "n_pages": d.get("n_pages"), "tool": d.get("tool"),
                  "page_words": [("Fictional" in p and "ZZFX" in p) for p in pages], "one_in_1": "one" in (pages[0] if pages else ""), "two_in_2": "two" in (pages[1] if len(pages) > 1 else "")}))
'''

JOBS_CHECK = r'''
import json, os, pathlib, signal, subprocess, sys, tempfile, threading, time
from v9.delta import isolation as I, operations as O
from v9.delta.contracts import DeltaRefusal
out = {"reader": I.capability(refresh=True).get("available")}
tmp = pathlib.Path(tempfile.gettempdir())
before = set(tmp.glob("yuclaw-iso-*"))
ev = threading.Event(); threading.Timer(0.8, ev.set).start(); t0 = time.monotonic()
try:
    I.run("control", b"x", {"control": "sleep"}, cancel=ev, cache=False); out["cancel"] = "NOT_REFUSED"
except DeltaRefusal as e:
    out["cancel"] = e.code
out["cancel_seconds"] = round(time.monotonic() - t0, 2)
try:
    I.run("control", b"x", {"control": "spin"}, cache=False, wall=1.5); out["wall"] = "NOT_REFUSED"        # below the control kind's 3 s CPU limit: the wall limit stops it
except DeltaRefusal as e:
    out["wall"] = e.code + (" time limit" if "time limit" in str(e) else "")
out["live_after"] = sorted(I._live); out["scratch_left"] = [p.name for p in set(tmp.glob("yuclaw-iso-*")) - before]
root = pathlib.Path(sys.argv[1])
child = "import sys,time; sys.path[:0]=[]; from v9.delta import operations as O; op=O.OperationLog(sys.argv[1]).start('DRAFT_COMPUTATION', {'k': 1}); print(op, flush=True); time.sleep(600)"
p = subprocess.Popen([sys.executable, "-I", "-B", "-c", child, str(root)], stdout=subprocess.PIPE, text=True)
op = p.stdout.readline().strip(); log = O.OperationLog(root)
out["killed_running_before"] = log.state(op)["state"]
p.kill(); p.wait(10)
out["killed_state_after"] = log.state(op)["state"]; out["reconciled"] = log.reconcile(); out["reconciled_again"] = log.reconcile()
out["killed_terminal_recorded"] = log.state(op)["terminal_recorded"]
print(json.dumps(out))
'''

STALE_CHECK = r'''
import json, os, pathlib, signal, subprocess, sys, time
from v9.delta import operations as O
from v9.delta.contracts import DeltaRefusal
root = pathlib.Path(sys.argv[1]); log = O.OperationLog(root); out = {}
a, b = O._start_time(os.getpid()), O._start_time(os.getpid())
out["self_start_time"] = a; out["darwin_format"] = bool(a and a.startswith("darwin:")); out["stable"] = a == b
def cancel(op):
    try:
        log.cancel(op); return "CANCELED"
    except DeltaRefusal as e:
        return e.code
# a dead pid
child = "import sys; from v9.delta import operations as O; print(O.OperationLog(sys.argv[1]).start('DRAFT_COMPUTATION', {'dead': 1}), flush=True)"
r = subprocess.run([sys.executable, "-I", "-B", "-c", child, str(root)], capture_output=True, text=True, timeout=60); dead = r.stdout.strip()
out["dead_state"] = log.state(dead)["state"]; out["dead_cancel"] = cancel(dead)
# a reused pid: a live process recorded with another start time (written as a record would be after pid reuse)
sleeper = subprocess.Popen([sys.executable, "-I", "-c", "import time; time.sleep(600)"])
time.sleep(0.5)
log._append({"schema": O.SCHEMA, "op_id": "op-reusedpid0000001", "event": "STARTED", "kind": "DRAFT_COMPUTATION", "label": "", "request_digest": "r",
             "process": {"pid": sleeper.pid, "start_time": "darwin:1.000001", "host": os.uname().nodename}, "output": None, "staging": None, "at": "2026-12-20T00:00:00Z"})
out["reused_state"] = log.state("op-reusedpid0000001")["state"]; out["reused_cancel"] = cancel("op-reusedpid0000001"); out["reused_process_alive"] = sleeper.poll() is None
# an unknown identity (start time not readable)
log._append({"schema": O.SCHEMA, "op_id": "op-unknownid000001", "event": "STARTED", "kind": "DRAFT_COMPUTATION", "label": "", "request_digest": "r",
             "process": {"pid": sleeper.pid, "start_time": None, "host": os.uname().nodename}, "output": None, "staging": None, "at": "2026-12-20T00:00:00Z"})
out["unknown_state"] = log.state("op-unknownid000001")["state"]; out["unknown_cancel"] = cancel("op-unknownid000001"); out["unknown_process_alive"] = sleeper.poll() is None
sleeper.kill(); sleeper.wait(10)
# a live operation: only its own process is signalled
child = "import sys,time; from v9.delta import operations as O; print(O.OperationLog(sys.argv[1]).start('DRAFT_COMPUTATION', {'live': 1}), flush=True); time.sleep(600)"
p = subprocess.Popen([sys.executable, "-I", "-B", "-c", child, str(root)], stdout=subprocess.PIPE, text=True); live = p.stdout.readline().strip()
out["live_state"] = log.state(live)["state"]; out["live_cancel"] = cancel(live)
try:
    p.wait(15); out["live_process_signalled"] = p.returncode == -signal.SIGTERM
except subprocess.TimeoutExpired:
    out["live_process_signalled"] = False; p.kill(); p.wait(10)
out["live_state_after"] = log.state(live)["state"]
print(json.dumps(out))
'''

SESSION_DRIVER = r'''
import json, os, sys
from v9.delta import macpriv as MP
CHILD = sys.argv[2]
class HarnessOps(MP.MacOps):
    name = "macos (mac_check_r0350 session harness child)"
    def wrap(self, profile, argv):
        open(sys.argv[3], "w").write(profile)
        return [MP.SANDBOX_EXEC, "-p", profile, sys.executable, "-I", "-B", "-c", CHILD]   # the REAL sandbox and server profile; only the child code differs
kw = json.loads(sys.argv[1])
try:
    rc = MP.launch(kw, profile="private", ops=HarnessOps())
except Exception as exc:
    print(json.dumps({"refused": getattr(exc, "code", type(exc).__name__), "detail": str(exc)[:2000]}), flush=True); sys.exit(3)
print(json.dumps({"launcher_end": rc}), flush=True)
'''

SESSION_CHILD = PDF_BYTES + r'''
import io, json, os, socket, sys, zipfile
from v9.delta import macpriv as M, isolation as I, netlock as NL, pdfsource as PS, xlupdate as XU
from v9.delta.contracts import DeltaRefusal
M._CHILD = True
spec = json.loads(os.environ.pop(M.ENV_CHILD)); l2c_r, c2l_w, lfd = (int(x) for x in spec["fds"]); M._PDF_TOOL = spec.get("pdf_tool")
chk = M.server_self_check(spec["canary"])
M.send(c2l_w, {"v": M.SCHEMA, "id": "0", "op": "ready", "self_check": chk, "pid": os.getpid()})
go = M.recv(l2c_r, 0)
NL.adopt_external(go[0]["state"])
M._CHANNEL = M.Channel(l2c_r, c2l_w).start()
rep = {"self_check": chk, "lock_mechanism": NL.state().get("mechanism"), "imports": {}}
cap = I.capability(refresh=True); rep["reader_check"] = {"available": cap.get("available"), "via_launcher": cap.get("via_launcher"), "reason": cap.get("reason")}
def wb():
    import openpyxl
    b = openpyxl.Workbook(); s = b.active; s.title = "Fictional"; s["A1"] = "item"; s["B1"] = 1.5; s["B2"] = "=B1*2"; f = io.BytesIO(); b.save(f); return f.getvalue()
def zp():
    f = io.BytesIO()
    with zipfile.ZipFile(f, "w") as z:
        z.writestr("MANIFEST.json", "{}"); z.writestr("a.txt", "fictional")
    return f.getvalue()
X = wb()
cases = {"csv": lambda: I.csv_dicts("a,b\n1,2\n") is not None,
         "html_text": lambda: "fictional" in I.html_text(b"<p>fictional <b>page</b></p>"),
         "html_tables": lambda: isinstance(I.html_tables(b"<table><tr><th>Item</th><th>2026</th></tr><tr><td>Fictional</td><td>1</td></tr></table>").get("tables"), list),
         "xlsx_inspect": lambda: isinstance(I.xlsx_inspect(X, "fictional.xlsx", XU.LIMITS, XU.MACRO_PARTS).get("parts"), int),
         "xlsx_snapshot": lambda: I.load_workbook(X) is not None,
         "zip": lambda: sorted(I.open_zip(zp()).namelist()) == ["MANIFEST.json", "a.txt"],
         "returned_workbook": lambda: isinstance(I.wbfund_open(X), dict)}
for k, fn in cases.items():
    try:
        rep["imports"][k] = {"status": "OK" if fn() else "UNEXPECTED_RESULT"}
    except DeltaRefusal as e:
        rep["imports"][k] = {"status": "REFUSED", "code": e.code}
    except Exception as e:
        rep["imports"][k] = {"status": "ERROR", "error": type(e).__name__, "detail": str(e)[:300]}
d = PS.derive(synthetic_pdf(["Fictional page one ZZFX"]))
rep["imports"]["pdf"] = {"status": "OK" if d["state"] == "DERIVED" and "ZZFX" in d["pages"][0]["text"] else ("NOT_RUN_TOOL_ABSENT" if d["state"] == "TOOL_UNAVAILABLE" else d["state"])}
c = json.loads(os.environ["MACCHECK_LISTENERS"]); o = {}
def t():
    socket.create_connection(("127.0.0.1", int(c["tcp_port"])), timeout=2).close()
def u():
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.settimeout(2); s.connect(c["unix_path"]); s.close()
for k, fn in (("tcp_to_check_script_listener", t), ("unix_relay_to_check_script_listener", u)):
    try:
        fn(); o[k] = "ALLOWED"
    except OSError as e:
        o[k] = "DENIED errno %s" % e.errno
rep["after_go_outbound"] = o
open(os.environ["MACCHECK_REPORT"], "w").write(json.dumps(rep))
os.close(c2l_w)
'''


def _venv(work: pathlib.Path) -> pathlib.Path:
    return work / VENV_PARENT / "venv" / "bin" / "python"


def _env(work: pathlib.Path) -> dict:
    return {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:/usr/local/bin", "HOME": str(work), "LANG": "en_US.UTF-8", "TMPDIR": str(work / VENV_PARENT)}


def _json_last(text):
    try:
        return json.loads(text.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return None


def _practice(py, work, name):
    root = work / name
    if not root.exists():
        r = run([str(py), "-I", "-B", "-c", "import sys; from v9.delta import practice as P; P.init(sys.argv[1])", str(root)], cwd=str(work), env=_env(work), timeout=600)
        if r["rc"] != 0:
            return None, r["stderr"][-1500:]
    return root, None


def _get(port, path):
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{port}{path}", timeout=60) as r:
        return r.read().decode("utf-8")


def _read_until(p, rx, timeout):
    buf, t_end = "", time.monotonic() + timeout
    while time.monotonic() < t_end:
        r, _, _ = select.select([p.stdout], [], [], 0.5)
        if r:
            ch = os.read(p.stdout.fileno(), 65536).decode("utf-8", "replace")
            if not ch:
                break
            buf += ch; m = re.search(rx, buf)
            if m:
                return m, buf
        elif p.poll() is not None:
            break
    return None, buf


def step_reader_suite(py, cand, work):
    rows = {}
    for f in TEST_FILES:
        t = cand / "mac_handoff" / f
        if not t.is_file():
            return not_run(f"{t} is missing from the candidate's mac_handoff")
        r = run([str(py), "-I", "-B", "-c", TEST_RUNNER, str(t)], cwd=str(work), env=_env(work), timeout=3600)
        j = _json_last(r["stdout"]) or {"rows": []}
        rows[f] = j["rows"]
    return eval_tests(rows)


def step_pdf(py, work):
    r = run([str(py), "-I", "-B", "-c", PDF_CHECK], cwd=str(work), env=_env(work), timeout=600)
    j = _json_last(r["stdout"])
    if not j:
        return {"status": "FAIL", "stderr": r["stderr"][-1500:]}
    if j["state"] == "TOOL_UNAVAILABLE":
        return not_run("pdftotext is not installed on this Mac (Homebrew poppler); the PDF class could not be exercised") | {"detail": j}
    ok = j["reader"] is True and j["state"] == "DERIVED" and j["n_pages"] == 2 and all(j["page_words"]) and j["one_in_1"] and j["two_in_2"]
    return {"status": "PASS" if ok else "FAIL", "detail": j}


def step_jobs(py, work):
    root = work / "ops-interrupted"; root.mkdir(exist_ok=True)
    r = run([str(py), "-I", "-B", "-c", JOBS_CHECK, str(root)], cwd=str(work), env=_env(work), timeout=900)
    j = _json_last(r["stdout"])
    if not j:
        return {"status": "FAIL", "stderr": r["stderr"][-1500:]}
    ok = (j["reader"] is True and j["cancel"] == "WORKER_CANCELLED" and j["cancel_seconds"] < 30 and j["wall"] == "WORKER_FAILED time limit" and j["live_after"] == []
          and j["scratch_left"] == [] and j["killed_running_before"] == "RUNNING" and j["killed_state_after"] == "INTERRUPTED" and j["reconciled"] == 1
          and j["reconciled_again"] == 0 and j["killed_terminal_recorded"] is True)
    return {"status": "PASS" if ok else "FAIL", "detail": j}


def step_stale(py, work):
    root = work / "ops-stale"; root.mkdir(exist_ok=True)
    r = run([str(py), "-I", "-B", "-c", STALE_CHECK, str(root)], cwd=str(work), env=_env(work), timeout=900)
    j = _json_last(r["stdout"])
    if not j:
        return {"status": "FAIL", "stderr": r["stderr"][-1500:]}
    ok = (j["darwin_format"] and j["stable"] and j["dead_state"] == "INTERRUPTED" and j["dead_cancel"] == "OPERATION_NOT_RUNNING" and j["reused_state"] == "INTERRUPTED"
          and j["reused_cancel"] == "OPERATION_NOT_RUNNING" and j["reused_process_alive"] and j["unknown_state"] == "INTERRUPTED" and j["unknown_cancel"] == "OPERATION_NOT_RUNNING"
          and j["unknown_process_alive"] and j["live_state"] == "RUNNING" and j["live_cancel"] == "CANCELED" and j["live_process_signalled"] and j["live_state_after"] == "CANCELED")
    return {"status": "PASS" if ok else "FAIL", "detail": j}


def step_busy(py, work):
    root, err = _practice(py, work, "busy-port")
    if root is None:
        return {"status": "FAIL", "reason": "practice workspace not created", "stderr": err}
    s = socket.socket(); s.bind(("127.0.0.1", 0)); s.listen(1); port = s.getsockname()[1]; out = {}
    try:
        for prof in ("default", "private"):
            r = run([str(py), "-I", "-B", "-m", "v9.delta", "start", str(root), "--port", str(port), "--profile", prof], cwd=str(work), env=_env(work), timeout=300)
            out[prof] = {"rc": r["rc"], "port_in_use": "PORT_IN_USE" in r["stdout"] + r["stderr"], "served": "delta workbench on http" in r["stdout"]}
    finally:
        s.close()
    ok = all(v["rc"] not in (0, None) and v["port_in_use"] and not v["served"] for v in out.values())
    return {"status": "PASS" if ok else "FAIL", "detail": out}


def step_private_cli(py, work):
    root, err = _practice(py, work, "private-cli")
    if root is None:
        return {"status": "FAIL", "reason": "practice workspace not created", "stderr": err}
    p = subprocess.Popen([str(py), "-I", "-B", "-m", "v9.delta", "start", str(root), "--port", "0", "--profile", "private"], cwd=str(work), env=_env(work),
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    res = {}
    try:
        m, buf = _read_until(p, r"http://127\.0\.0\.1:(\d+)/", 240)
        res["start_output"] = buf[-4000:]
        if not m:
            ref = re.search(r'\{"refusal".*\}', buf)
            return {"status": "FAIL", "reason": "the private server did not start", "refusal": ref.group(0) if ref else None, "start_output": buf[-4000:]}
        port = int(m.group(1)); spid = re.search(r"server pid=(\d+)", buf)
        res["launcher_line"] = "macOS private start" in buf and "observed every refusal" in buf
        en, fr = _get(port, "/protection?lang=en"), _get(port, "/protection?lang=fr")
        res["pages"] = eval_private_pages(en, fr)
        lsof = "/usr/sbin/lsof"
        if spid and os.path.isfile(lsof):
            r = run([lsof, "-nP", "-a", "-p", spid.group(1), "-i"], cwd=str(work), timeout=60)
            res["lsof"] = eval_lsof(r["stdout"], port)
        else:
            res["lsof"] = not_run("lsof or the server pid is not available")
        res["server_pid"] = int(spid.group(1)) if spid else None
    finally:
        if p.poll() is None:
            p.send_signal(signal.SIGTERM)
            try:
                p.wait(60)
            except subprocess.TimeoutExpired:
                p.kill(); p.wait(10)
    gone = True
    if res.get("server_pid"):
        try:
            os.kill(res["server_pid"], 0); gone = False
        except ProcessLookupError:
            gone = True
        except PermissionError:
            gone = False
    res["server_stopped_with_launcher"] = gone
    ok = res.get("launcher_line") and res["pages"]["status"] == "PASS" and res["lsof"].get("status") == "PASS" and gone
    return {"status": "PASS" if ok else "FAIL"} | res


def step_private_session(py, work):
    root, err = _practice(py, work, "private-session")
    if root is None:
        return {"status": "FAIL", "reason": "practice workspace not created", "stderr": err}
    d = pathlib.Path(tempfile.mkdtemp(prefix="ymc-", dir="/tmp"))
    tcp = socket.socket(); tcp.bind(("127.0.0.1", 0)); tcp.listen(4); tcp.setblocking(False)
    ux = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); up = str(d / "l.sock"); ux.bind(up); ux.listen(4); ux.setblocking(False)
    report = work / "session_report.json"; prof = work / "server_profile_used.sb"
    env = _env(work) | {"MACCHECK_LISTENERS": json.dumps({"tcp_port": tcp.getsockname()[1], "unix_path": up}), "MACCHECK_REPORT": str(report)}
    kw = {"workspace": str(root / "research" / "ledger"), "out_dir": str(root / "out"), "port": 0, "host": "127.0.0.1", "batch_file": None, "brief_dir": None,
          "desk_dir": str(root / "desk"), "egress_lock": None}
    try:
        r = run([str(py), "-I", "-B", "-c", SESSION_DRIVER, json.dumps(kw), SESSION_CHILD, str(prof)], cwd=str(work), env=env, timeout=1800)
        got = {"tcp": 0, "unix": 0}
        for k, s_ in (("tcp", tcp), ("unix", ux)):
            try:
                c, _ = s_.accept(); c.close(); got[k] += 1
            except (BlockingIOError, OSError):
                pass
    finally:
        tcp.close(); ux.close()
        import shutil
        shutil.rmtree(d, ignore_errors=True)
    try:
        rep = json.loads(report.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"status": "FAIL", "reason": "the harness server child wrote no report (startup refused or child failed)", "driver_stdout": r["stdout"][-3000:], "driver_stderr": r["stderr"][-3000:]}
    rep["check_script_listeners_received"] = got
    return eval_session(rep) | {"report": rep, "driver_stdout": r["stdout"][-2000:], "server_profile_file": str(prof)}


def main(argv=None):
    a = parse_args(argv)
    cand = pathlib.Path(a.candidate).resolve(); work = pathlib.Path(a.work).resolve()
    out = pathlib.Path(a.out).resolve() if a.out else work / "MAC_CHECK_R0350.json"
    res = new_result(a)

    def save():
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    if sys.platform != "darwin":
        res["steps"] = {k: not_run("NOT_A_MAC (this check proves nothing on another system)") for k in STEPS}
        res["reason"] = "NOT_A_MAC"; res["finished_at"] = now(); save()
        print(json.dumps({"automated_result": res["automated_result"], "reason": res["reason"], "out": str(out)}, ensure_ascii=False))
        return 2
    work.mkdir(parents=True, exist_ok=True); save()
    base_py = cand / "mac_handoff" / "mac_check_r0349.py"
    if not base_py.is_file():
        res["steps"]["base_r0349"] = not_run("mac_handoff/mac_check_r0349.py is missing"); res["reason"] = "BASE_MISSING"; save(); return 2
    r = run([sys.executable, "-I", str(base_py), "--candidate", str(cand), "--expect-wheel-sha256", a.expect_wheel_sha256, "--work", str(work),
             "--out", str(work / "MAC_CHECK_R0349.json")], cwd=str(work), timeout=4 * 3600)
    try:
        base = json.loads((work / "MAC_CHECK_R0349.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        base = None
    res["steps"].update(fold_base(base)); res["stage1_rc"] = r["rc"]
    py = _venv(work)
    if r["rc"] == 2 or not py.is_file():
        for k in STEPS:
            if res["steps"][k].get("status") == "NOT_RUN" and res["steps"][k].get("reason") == "NOT_REACHED":
                res["steps"][k] = not_run("stage 1 stopped early (identity, install or not a Mac); nothing was installed to check")
        finish(res); save(); return 2
    fns = {"reader_suite": lambda: step_reader_suite(py, cand, work), "pdf_import": lambda: step_pdf(py, work), "interrupted_jobs": lambda: step_jobs(py, work),
           "stale_ids": lambda: step_stale(py, work), "busy_port": lambda: step_busy(py, work), "private_cli": lambda: step_private_cli(py, work),
           "private_session": lambda: step_private_session(py, work)}
    for k, fn in fns.items():
        if a.only_steps is not None and k not in a.only_steps:
            res["steps"][k] = not_run("not selected (--only)"); continue
        try:
            res["steps"][k] = fn()
        except Exception as exc:                                                    # noqa: BLE001 - one step's failure never stops the others
            res["steps"][k] = {"status": "FAIL", "reason": f"step error {type(exc).__name__}: {str(exc)[:500]}"}
        save()
    finish(res); save()
    print(json.dumps({"automated_result": res["automated_result"], "reason": res["reason"], "out": str(out)}, ensure_ascii=False))
    return 0 if res["automated_result"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
