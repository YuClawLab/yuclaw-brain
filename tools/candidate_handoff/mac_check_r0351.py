#!/usr/bin/env python3
"""R03-51 xp - macOS check of the EXACT candidate: SUCCESSOR of mac_check_r0350.py (which stays unchanged beside it).

PREPARED PROCEDURE. Written and Linux-tested (argument handling, JSON structure, evaluators, embedded code) by Claude WITHOUT a Mac: it
has never run on a Mac. A result counts as native Mac evidence only when a PERSON runs it on a Mac against the exact wheel and fills
who_ran_it. Automated steps and manual steps are recorded separately; a manual step is never filled by this script.

    python3 -I mac_check_r0351.py --candidate "/path/to/R03-51C_xxxx" --expect-wheel-sha256 <64 hex> --work "/path/to/a NEW check folder"

What it adds to mac_check_r0350.py (whose stage-1 call, evaluators and step code it imports UNCHANGED from the same mac_handoff folder):
  record            architecture, macOS, Python, installed dependency versions, candidate folder, the wheel's SHA-256 computed here and
                    compared with --expect-wheel-sha256 (a mismatch stops before anything is installed), exact command, times, exit code,
                    and every raw step status
  pdf_visibility    is pdftotext present, WHERE (the fixed folders the reader searches), its version, and whether the CONFINED reader can
                    run it (one synthetic two-page text PDF through pdfsource.derive). Absent -> NOT_RUN_TOOL_ABSENT with a pointer to
                    PDF_DEPENDENCY_OPTION (offline option for the owner); never a pass, never a stub
  private_session   as R03-50, but the harness child writes its report INSIDE the workspace (the R03-51 server profile refuses writes
                    elsewhere; mac_check_r0350's harness writes beside it and therefore cannot report on R03-51 bytes) and also checks
  write_scope       the R03-51 server write limit in the SAME private session: the server's live self-check (create / modify / delete /
                    new folder in a launcher-owned unrelated folder DENIED; its session scratch ALLOWED), a write into the workspace
                    (ALLOWED), and writes into an unrelated synthetic folder made by THIS script outside the workspace (DENIED); this
                    script then compares that folder byte for byte (must be unchanged)
Exit 0 only when every automated step PASSED; 1 when a step failed or did not run; 2 when refused early.

It NEVER: uses sudo; changes System Integrity Protection, Gatekeeper, quarantine flags, the firewall, network or privacy settings; installs
pdftotext or anything else; deletes or overwrites an existing folder; downloads anything; reads personal files; writes outside --work and
its own folders under /tmp. Fictional data only; every network endpoint is a listener this script or the product opens on 127.0.0.1 or a
unix socket in its own folder."""
import argparse
import datetime
import hashlib
import importlib.util
import json
import os
import pathlib
import platform
import re
import shutil
import socket
import sys
import tempfile

SCHEMA = "yuclaw.mac-check-r0351/1"
HERE = pathlib.Path(__file__).resolve().parent
STEPS = ("base_r0349", "reader_suite", "pdf_visibility", "interrupted_jobs", "stale_ids", "busy_port", "corrupt_package", "private_cli", "private_session",
         "write_scope")
TEST_FILES = ("test_v10_r0349_wm_mac_reader.py", "test_v10_r0350_wa_m2_fixes.py", "test_v10_r0350_wa_macpriv.py", "test_v10_r0351_xp_macpriv_writes.py",
              "test_v10_r0351_xp_reader_responses.py")
MANUAL = (
    ("MAN-BROWSER-EN-FR", "Open the private session's home page, reach AI Protection and research controls in English and in French (desktop width and 375 px)."
                          " Record what the page says about this session, the server, the reader, the write limit and how to leave private mode."),
    ("MAN-REFUSAL-NO-SANDBOX", "Note the exact refusal text shown when private start is refused (if it was), in English and French; check that no folder path is shown."),
    ("MAN-EXCEL", "Excel actions are in EXCEL_HANDOFF (separate form). Not part of this script."),
)
PDF_OPTION = "PDF_DEPENDENCY_OPTION_R03_51.md (owner review; nothing is installed by this script)"


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def base_module(folder: pathlib.Path = HERE):
    """mac_check_r0350.py from the same folder, imported unchanged (its evaluators, step code and stage-1 call)."""
    p = folder / "mac_check_r0350.py"
    spec = importlib.util.spec_from_file_location("mac_check_r0350", p); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def not_run(reason):
    return {"status": "NOT_RUN", "reason": reason}


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description="R03-51 macOS check (reader + private server + write limit + PDF visibility). Run by a person on a Mac.")
    ap.add_argument("--candidate", required=True); ap.add_argument("--expect-wheel-sha256", required=True); ap.add_argument("--work", required=True)
    ap.add_argument("--out", help="result JSON (default <work>/MAC_CHECK_R0351.json)")
    ap.add_argument("--only", help="comma-separated steps after base_r0349 (default: all)")
    a = ap.parse_args(argv)
    if not re.fullmatch(r"[0-9a-fA-F]{64}", a.expect_wheel_sha256 or ""):
        ap.error("--expect-wheel-sha256 must be 64 hexadecimal characters (the full digest, never a prefix)")
    a.only_steps = None
    if a.only:
        a.only_steps = [x.strip() for x in a.only.split(",") if x.strip()]
        bad = [x for x in a.only_steps if x not in STEPS]
        if bad:
            ap.error(f"unknown step(s) {', '.join(bad)}; known: {', '.join(STEPS)}")
    return a


def host_record() -> dict:
    mac = platform.mac_ver()[0] if sys.platform == "darwin" else None
    return {"platform": platform.platform(), "system": platform.system(), "machine": platform.machine(), "macos": mac, "python": sys.version.split()[0],
            "python_executable": sys.executable, "sandbox_exec_present": os.path.isfile("/usr/bin/sandbox-exec")}


def wheel_identity(cand: pathlib.Path, expect: str) -> dict:
    wheels = sorted((cand / "wheel").glob("*.whl")) if (cand / "wheel").is_dir() else []
    if len(wheels) != 1:
        return {"status": "FAIL", "reason": f"expected exactly one wheel in the candidate's wheel folder, found {len(wheels)}", "wheels": [w.name for w in wheels]}
    sha = hashlib.sha256(wheels[0].read_bytes()).hexdigest()
    return {"status": "PASS" if sha == expect.lower() else "FAIL", "wheel": wheels[0].name, "sha256": sha, "expected": expect.lower(),
            "reason": None if sha == expect.lower() else "WHEEL_DIGEST_MISMATCH (nothing was installed)"}


def new_result(a, argv):
    return {"schema": SCHEMA, "started_at": now(), "finished_at": None, "exit_code": None, "command": [sys.executable, "-I", str(pathlib.Path(__file__).resolve())] + list(argv),
            "candidate": str(a.candidate), "expect_wheel_sha256": a.expect_wheel_sha256.lower(), "host": host_record(), "wheel": None, "dependencies": None,
            "automated_result": "FAIL", "reason": "RUN_NOT_COMPLETED", "steps": {k: not_run("NOT_REACHED") for k in STEPS},
            "manual_steps": {k: {"status": "NOT_RUN", "instruction": t, "observation": None, "observer": None, "observed_at": None} for k, t in MANUAL},
            "who_ran_it": None, "claude_ran_this_on_a_mac": False,
            "note": ("automated steps only decide automated_result; manual_steps are filled by a person and never by this script; NOT_RUN is never a pass; "
                     "native Mac evidence only when a person ran this on a Mac against the exact wheel")}


def finish(res, code=None):
    res["finished_at"] = now()
    bad = [k for k, v in res["steps"].items() if v.get("status") != "PASS"]
    res["automated_result"] = "PASS" if not bad else "FAIL"
    res["reason"] = None if not bad else "NOT_PASSED: " + ", ".join(f"{k}={res['steps'][k].get('status')}" for k in bad)
    res["raw_statuses"] = {k: v.get("status") for k, v in res["steps"].items()}
    res["exit_code"] = code if code is not None else (0 if not bad else 1)
    return res


# ---------------------------------------------------------------- evaluators (pure; Linux-tested)
def eval_tests(rows_by_file: dict) -> dict:
    counts = {f: {k: sum(1 for r in rows if r[1] == k) for k in ("PASS", "FAIL", "ERROR", "SKIP")} for f, rows in rows_by_file.items()}
    darwin = [r for r in rows_by_file.get(TEST_FILES[0], []) if ".Darwin" in r[0]]
    ok = (set(rows_by_file) == set(TEST_FILES) and all(c["FAIL"] == 0 and c["ERROR"] == 0 for c in counts.values()) and any(r[1] == "PASS" for r in darwin)
          and all(c["PASS"] > 0 for c in counts.values()))
    return {"status": "PASS" if ok else "FAIL", "counts": counts, "darwin_ran": sum(1 for r in darwin if r[1] == "PASS"),
            "failures": [r for rows in rows_by_file.values() for r in rows if r[1] in ("FAIL", "ERROR")][:40]}


def eval_pdf_visibility(j: dict | None) -> dict:
    if not j:
        return {"status": "FAIL", "reason": "the PDF visibility check returned nothing"}
    if j.get("found") is None:
        return not_run(f"pdftotext is not present in the folders the reader searches ({', '.join(j.get('searched') or [])}); the PDF class could not be "
                       f"exercised. See {PDF_OPTION}") | {"detail": j, "pdf": "NOT_RUN_TOOL_ABSENT"}
    ok = (j.get("reader") is True and j.get("state") == "DERIVED" and j.get("n_pages") == 2 and all(j.get("page_words") or [False]) and j.get("in_reader_policy") is True)
    return {"status": "PASS" if ok else "FAIL", "detail": j}


def eval_write_scope(rep: dict | None, unrelated_unchanged: bool | None) -> dict:
    """The R03-51 write limit, both sides, in the private session."""
    if not rep:
        return {"status": "FAIL", "reason": "no session report"}
    chk = rep.get("self_check") or {}
    denied = ("write_unrelated_create", "write_unrelated_modify", "write_unrelated_delete", "write_unrelated_new_folder")
    w = rep.get("writes") or {}
    problems = [k for k in denied if not str(chk.get(k, "")).startswith("DENIED")]
    if not str(chk.get("write_session_scratch", "")).startswith("ALLOWED"):
        problems.append("write_session_scratch")
    if not str(w.get("workspace_file", "")).startswith("ALLOWED"):
        problems.append("workspace_file")
    for k in ("unrelated_create", "unrelated_modify", "unrelated_delete"):
        if not str(w.get(k, "")).startswith("DENIED"):
            problems.append(k)
    if unrelated_unchanged is not True:
        problems.append("unrelated_folder_changed")
    if (rep.get("launcher_state") or {}).get("write_scope", {}).get("rule") != "WORKSPACE_AND_SESSION_SCRATCH_ONLY":
        problems.append("launcher_record")
    return {"status": "PASS" if not problems else "FAIL", "problems": problems, "self_check": {k: chk.get(k) for k in denied + ("write_session_scratch",)}, "writes": w,
            "unrelated_folder_unchanged": unrelated_unchanged}


def tree_digest(root: pathlib.Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        h.update(str(p.relative_to(root)).encode("utf-8", "surrogatepass") + b"\0")
        if p.is_file():
            h.update(p.read_bytes())
    return h.hexdigest()


# ---------------------------------------------------------------- code run by the installed interpreter (venv python)
DEPS_CHECK = r'''
import json, sys
from importlib import metadata
import v9.delta
out = {"imported_from": v9.delta.__file__, "python": sys.version.split()[0]}
for n in ("yuclaw", "openpyxl", "et_xmlfile"):
    try:
        out[n] = metadata.version(n)
    except Exception as e:
        out[n] = "MISSING " + type(e).__name__
print(json.dumps(out))
'''

PDF_VISIBILITY = r'''
import json, os, subprocess
from v9.delta import iso_mac as M, isolation as I, pdfsource as PS
found = M.find_pdftotext()
out = {"searched": list(M.PDF_DIRS), "found": found}
if found:
    try:
        v = subprocess.run([found, "-v"], capture_output=True, text=True, timeout=30); out["version"] = ((v.stderr or v.stdout).strip().splitlines() or [""])[0][:120]
    except Exception as e:
        out["version"] = "UNREADABLE " + type(e).__name__
    try:
        out["in_reader_policy"] = found in json.dumps(M.policy_template("pdf.text"))      # the reader profile names this exact program
    except Exception as e:
        out["in_reader_policy"] = None; out["policy_error"] = type(e).__name__
    out["reader"] = I.capability(refresh=True).get("available")
    d = PS.derive(synthetic_pdf(["Fictional page one ZZFX", "Fictional page two ZZFX"]))
    pages = [p["text"] for p in d.get("pages") or []]
    out.update({"state": d["state"], "n_pages": d.get("n_pages"), "page_words": [("Fictional" in p and "ZZFX" in p) for p in pages]})
print(json.dumps(out))
'''


SESSION_CHILD_ADD = r'''
# R03-51: the write limit, observed from inside the sandboxed server (after GO), against the workspace and THIS script's unrelated folder
u = json.loads(os.environ["MACCHECK_UNRELATED"]); wr = {}
def _w(fn):
    try:
        fn(); return "ALLOWED"
    except OSError as e:
        return "DENIED errno %s" % e.errno
ws_root = os.path.dirname(os.path.realpath(spec["serve"]["desk_dir"]))
wr["workspace_file"] = _w(lambda: open(os.path.join(ws_root, "out", "maccheck-r0351-written.txt"), "w").write("fictional"))
wr["unrelated_create"] = _w(lambda: open(os.path.join(u["dir"], "new.txt"), "x").write("x"))
wr["unrelated_modify"] = _w(lambda: open(u["file"], "a").write("x"))
wr["unrelated_delete"] = _w(lambda: os.unlink(u["file"]))
rep["writes"] = wr; rep["launcher_state"] = {"write_scope": go[0]["state"].get("write_scope"), "launcher_observed": go[0]["state"].get("launcher_observed")}
'''


def session_child(base) -> str:
    """mac_check_r0350's harness child with two changes: the report is written inside the workspace (out/), and the write probes run."""
    src = base.SESSION_CHILD
    marker = 'open(os.environ["MACCHECK_REPORT"], "w").write(json.dumps(rep))'
    if marker not in src:
        raise ValueError("mac_check_r0350 harness child changed")
    return src.replace(marker, SESSION_CHILD_ADD.strip("\n") + "\n" + marker)


def step_private_session(base, py, work) -> tuple:
    root, err = base._practice(py, work, "private-session")
    if root is None:
        return {"status": "FAIL", "reason": "practice workspace not created", "stderr": err}, None
    d = pathlib.Path(tempfile.mkdtemp(prefix="ymc-", dir="/tmp"))
    unrelated = work / "unrelated-synthetic"; unrelated.mkdir(exist_ok=True); keep = unrelated / "keep.txt"; keep.write_text("UNRELATED SYNTHETIC (R03-51)\n")
    before = tree_digest(unrelated)
    tcp = socket.socket(); tcp.bind(("127.0.0.1", 0)); tcp.listen(4); tcp.setblocking(False)
    ux = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); up = str(d / "l.sock"); ux.bind(up); ux.listen(4); ux.setblocking(False)
    report = root / "out" / "session_report.json"; prof = work / "server_profile_used.sb"
    env = base._env(work) | {"MACCHECK_LISTENERS": json.dumps({"tcp_port": tcp.getsockname()[1], "unix_path": up}), "MACCHECK_REPORT": str(report),
                             "MACCHECK_UNRELATED": json.dumps({"dir": str(unrelated), "file": str(keep)})}
    kw = {"workspace": str(root / "research" / "ledger"), "out_dir": str(root / "out"), "port": 0, "host": "127.0.0.1", "batch_file": None, "brief_dir": None,
          "desk_dir": str(root / "desk"), "egress_lock": None}
    try:
        r = base.run([str(py), "-I", "-B", "-c", base.SESSION_DRIVER, json.dumps(kw), session_child(base), str(prof)], cwd=str(work), env=env, timeout=1800)
        got = {"tcp": 0, "unix": 0}
        for k, s_ in (("tcp", tcp), ("unix", ux)):
            try:
                c, _ = s_.accept(); c.close(); got[k] += 1
            except (BlockingIOError, OSError):
                pass
    finally:
        tcp.close(); ux.close(); shutil.rmtree(d, ignore_errors=True)
    unchanged = tree_digest(unrelated) == before
    try:
        rep = json.loads(report.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ({"status": "FAIL", "reason": "the harness server child wrote no report (startup refused or child failed)", "driver_stdout": r["stdout"][-3000:],
                 "driver_stderr": r["stderr"][-3000:]}, eval_write_scope(None, unchanged))
    rep["check_script_listeners_received"] = got
    return (base.eval_session(rep) | {"report": rep, "driver_stdout": r["stdout"][-2000:], "server_profile_file": str(prof)}, eval_write_scope(rep, unchanged))


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    a = parse_args(argv)
    cand = pathlib.Path(a.candidate).resolve(); work = pathlib.Path(a.work).resolve()
    out = pathlib.Path(a.out).resolve() if a.out else work / "MAC_CHECK_R0351.json"
    res = new_result(a, argv)

    def save():
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    def done(code):
        finish(res, code); save()
        print(json.dumps({"automated_result": res["automated_result"], "reason": res["reason"], "exit_code": code, "out": str(out)}, ensure_ascii=False))
        return code
    if sys.platform != "darwin":
        res["steps"] = {k: not_run("NOT_A_MAC (this check proves nothing on another system)") for k in STEPS}
        return done(2)
    if work.exists() and any(work.iterdir()):
        res["steps"]["base_r0349"] = not_run("--work must be a NEW (absent or empty) folder; nothing was changed"); return done(2)
    res["wheel"] = wheel_identity(cand, a.expect_wheel_sha256)
    if res["wheel"]["status"] != "PASS":
        res["steps"]["base_r0349"] = not_run(res["wheel"]["reason"]); return done(2)
    try:
        base = base_module(cand / "mac_handoff" if (cand / "mac_handoff" / "mac_check_r0350.py").is_file() else HERE)
    except (OSError, SyntaxError, ImportError) as exc:
        res["steps"]["base_r0349"] = not_run(f"mac_check_r0350.py could not be loaded ({type(exc).__name__})"); return done(2)
    work.mkdir(parents=True, exist_ok=True); save()
    base_py = cand / "mac_handoff" / "mac_check_r0349.py"
    if not base_py.is_file():
        res["steps"]["base_r0349"] = not_run("mac_handoff/mac_check_r0349.py is missing"); return done(2)
    r = base.run([sys.executable, "-I", str(base_py), "--candidate", str(cand), "--expect-wheel-sha256", a.expect_wheel_sha256, "--work", str(work),
                  "--out", str(work / "MAC_CHECK_R0349.json")], cwd=str(work), timeout=4 * 3600)
    try:
        b = json.loads((work / "MAC_CHECK_R0349.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        b = None
    res["steps"].update(base.fold_base(b)); res["stage1_rc"] = r["rc"]
    py = base._venv(work)
    if r["rc"] == 2 or not py.is_file():
        for k in STEPS:
            if res["steps"][k].get("reason") == "NOT_REACHED":
                res["steps"][k] = not_run("stage 1 stopped early (identity, install or not a Mac); nothing was installed to check")
        return done(2)
    dep = base.run([str(py), "-I", "-B", "-c", DEPS_CHECK], cwd=str(work), env=base._env(work), timeout=300); res["dependencies"] = base._json_last(dep["stdout"])

    def reader_suite():
        rows = {}
        for f in TEST_FILES:
            t = cand / "mac_handoff" / f
            if not t.is_file():
                return not_run(f"{f} is missing from the candidate's mac_handoff")
            rr = base.run([str(py), "-I", "-B", "-c", base.TEST_RUNNER, str(t)], cwd=str(work), env=base._env(work), timeout=3600)
            rows[f] = (base._json_last(rr["stdout"]) or {"rows": []})["rows"]
        return eval_tests(rows)

    def pdf_visibility():
        code = base.PDF_BYTES + PDF_VISIBILITY                                            # synthetic_pdf() from mac_check_r0350, unchanged
        rr = base.run([str(py), "-I", "-B", "-c", code], cwd=str(work), env=base._env(work), timeout=600)
        return eval_pdf_visibility(base._json_last(rr["stdout"])) | {"stderr_tail": rr["stderr"][-1000:]}
    session = {}

    def private_session():
        s, w = step_private_session(base, py, work); session["write_scope"] = w; return s
    fns = {"reader_suite": reader_suite, "pdf_visibility": pdf_visibility, "interrupted_jobs": lambda: base.step_jobs(py, work), "stale_ids": lambda: base.step_stale(py, work),
           "busy_port": lambda: base.step_busy(py, work), "private_cli": lambda: base.step_private_cli(py, work), "private_session": private_session,
           "write_scope": lambda: session.get("write_scope") or not_run("private_session did not run")}
    for k, fn in fns.items():
        if a.only_steps is not None and k not in a.only_steps and not (k == "write_scope" and "private_session" in a.only_steps):
            res["steps"][k] = not_run("not selected (--only)"); continue
        try:
            res["steps"][k] = fn()
        except Exception as exc:                                                    # noqa: BLE001 - one step's failure never stops the others
            res["steps"][k] = {"status": "FAIL", "reason": f"step error {type(exc).__name__}: {str(exc)[:500]}"}
        save()
    bad = [k for k, v in res["steps"].items() if v.get("status") != "PASS"]
    return done(0 if not bad else 1)


if __name__ == "__main__":
    sys.exit(main())
