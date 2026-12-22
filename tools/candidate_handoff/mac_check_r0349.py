#!/usr/bin/env python3
"""R03-49 wm - macOS check of the protected document reader (system sandbox backend) on the EXACT candidate wheel.

Run by a PERSON on an authorized Mac (Claude cannot run it and never has): standard library only, fictional data only.

    python3 -I mac_check_r0349.py --candidate "/path/to/R03-49C_xxxx" --expect-wheel-sha256 <64 hex> --work "/path/to/a new check folder"

What it does, in order (each step is recorded; a failed identity or install stops the run, everything else continues):
  1. host        macOS version, architecture, Python, presence of /usr/bin/sandbox-exec, quarantine flag on the candidate (read only)
  2. identity    sha256 of wheel/*.whl equals --expect-wheel-sha256 AND the candidate's SHA256SUMS line; otherwise nothing is installed
  3. install     candidate install.sh into "<work>/Vérif YUCLAW d’essai é/venv" (spaces + accents); the folder must be new or empty
  4. installed   `python -I -B -m v9.delta installed --reader-check` from outside any source tree: import location inside the new venv,
                 RECORD lists the macOS reader files, and the live reader check (probe) result on this Mac
  5. tests       the darwin-only tests of test_v10_r0349_wm_mac_reader.py against the installed package (unittest, no pytest):
                 valid import per class, denied read outside the job, denied network, denied process creation, limits, interruption,
                 cleanup, stale output, fail-closed refusal
  6. page        AI Protection reader section rendered by the installed code after the live check, EN and FR
  7. recovery    candidate mac_handoff/recovery_check.py on fictional data: EN/FR pages served, restart, reopen, offline package
                 replay (which opens packages through the confined reader), refused corrupt packages
Writes <work>/MAC_CHECK_R0349.json (or --out). Exit 0 only when every automated step passed; 1 when a step failed; 2 when refused early.

It NEVER: uses sudo, changes System Integrity Protection, Gatekeeper, quarantine flags, the firewall, network settings, privacy
permissions or entitlements; deletes or overwrites an existing folder; downloads anything; reads personal files."""
import argparse
import datetime
import hashlib
import json
import os
import pathlib
import platform
import shutil
import subprocess
import sys

SCHEMA = "yuclaw.mac-check-r0349/1"
VENV_PARENT = "Vérif YUCLAW d’essai é"
READER_FILES = ("v9/delta/iso_mac.py", "v9/delta/iso_mac_boot.py", "v9/delta/resources/iso_mac_profile.sb", "v9/delta/iso_worker.py")


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def run(argv, *, cwd, timeout=1800, env=None):
    try:
        r = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=env)
        return {"rc": r.returncode, "stdout": r.stdout, "stderr": r.stderr[-6000:]}
    except subprocess.TimeoutExpired:
        return {"rc": None, "stdout": "", "stderr": "TIMEOUT"}


def has_entries(p):
    try:
        return any(True for _ in os.scandir(p))
    except OSError:
        return True                                    # unreadable: treated as not empty (never installed into)


TEST_RUNNER = r'''
import importlib.util, json, sys, unittest
spec = importlib.util.spec_from_file_location("r0349_wm_mac_reader", sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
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

PAGE = r'''
import json, sys
from v9.delta import isolation as I, protection_view as PV
cap = I.capability(refresh=True)
out = {"backend": I.backend(), "available": bool(cap.get("available")), "reason": cap.get("reason")}
for lang in ("en", "fr"):
    h = PV.parsers_html(lang)
    out[lang] = {"backend_attr": 'data-reader-backend="macos-seatbelt"' in h, "check_attr": ('data-reader-check="AVAILABLE"' in h) if cap.get("available") else ('data-reader-check="UNAVAILABLE"' in h),
                 "mac_text": ("macOS sandbox" in h) if lang == "en" else ("bac à sable macOS" in h or "bac à sable du système" in h), "no_path": "/Users/" not in h and "/private/" not in h,
                 "excerpt": h[h.find("data-observed"):][:400]}
print(json.dumps(out))
'''


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidate", required=True); ap.add_argument("--expect-wheel-sha256", required=True); ap.add_argument("--work", required=True)
    ap.add_argument("--tests", help="test_v10_r0349_wm_mac_reader.py (default: <candidate>/mac_handoff/test_v10_r0349_wm_mac_reader.py)")
    ap.add_argument("--out"); a = ap.parse_args(argv)
    cand = pathlib.Path(a.candidate).resolve(); work = pathlib.Path(a.work).resolve(); work.mkdir(parents=True, exist_ok=True)
    out = pathlib.Path(a.out).resolve() if a.out else work / "MAC_CHECK_R0349.json"
    tests = pathlib.Path(a.tests).resolve() if a.tests else cand / "mac_handoff" / "test_v10_r0349_wm_mac_reader.py"
    res = {"schema": SCHEMA, "started_at": now(), "automated_result": "FAIL", "reason": "RUN_NOT_COMPLETED", "steps": {},
           "who_ran_it": None, "note": "fill who_ran_it by hand; a result counts as native Mac evidence only when a person ran this on a Mac against the exact wheel"}

    def save():
        out.write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    save()
    s = res["steps"]
    # 1 host
    q = run(["xattr", "-p", "com.apple.quarantine", str(cand / "install.sh")], cwd=str(work), timeout=30) if shutil.which("xattr") else {"rc": None, "stdout": ""}
    s["host"] = {"platform": platform.platform(), "macos": platform.mac_ver()[0], "machine": platform.machine(), "python": sys.version.split()[0],
                 "sandbox_exec_present": os.path.isfile("/usr/bin/sandbox-exec"), "pdftotext": next((d for d in ("/opt/homebrew/bin", "/usr/local/bin", "/opt/local/bin", "/usr/bin")
                                                                                                    if os.path.isfile(os.path.join(d, "pdftotext"))), None),
                 "candidate_quarantined": q.get("rc") == 0, "status": "PASS" if sys.platform == "darwin" else "FAIL"}
    if sys.platform != "darwin":
        res["reason"] = "NOT_A_MAC (this check proves nothing on another system)"; save(); return 2
    # 2 identity
    wheels = sorted((cand / "wheel").glob("*.whl"))
    sums = (cand / "SHA256SUMS").read_text(encoding="utf-8") if (cand / "SHA256SUMS").is_file() else ""
    got = sha256(wheels[0]) if len(wheels) == 1 else None
    s["identity"] = {"wheel": wheels[0].name if len(wheels) == 1 else [w.name for w in wheels], "sha256": got, "expected": a.expect_wheel_sha256.lower(),
                     "in_SHA256SUMS": bool(got) and any(ln.split()[:1] == [got] and ln.rstrip().endswith(wheels[0].name) for ln in sums.splitlines())}
    s["identity"]["status"] = "PASS" if got == a.expect_wheel_sha256.lower() and s["identity"]["in_SHA256SUMS"] else "FAIL"
    if s["identity"]["status"] != "PASS":
        res["reason"] = "IDENTITY_MISMATCH (nothing was installed)"; save(); return 2
    # 3 install (new or empty folder only; never removes anything)
    venv = work / VENV_PARENT / "venv"; venv.parent.mkdir(parents=True, exist_ok=True)
    py = venv / "bin" / "python"
    if venv.exists() and has_entries(venv) and not (py.is_file() and (work / VENV_PARENT / "INSTALLED_BY_R0349_CHECK").is_file()):
        s["install"] = {"status": "FAIL", "reason": f"{venv} exists and was not created by this check; nothing in it was started or removed. Use a new --work folder."}
        res["reason"] = "VENV_NOT_EMPTY"; save(); return 2
    if not py.is_file():
        r = run(["/bin/sh", str(cand / "install.sh"), str(venv)], cwd=str(work))
        (work / "install.log").write_text(r["stdout"] + "\n" + r["stderr"], encoding="utf-8")
        s["install"] = {"rc": r["rc"], "venv": str(venv), "log": str(work / "install.log"), "status": "PASS" if r["rc"] == 0 and py.is_file() else "FAIL"}
        if s["install"]["status"] == "PASS":
            (work / VENV_PARENT / "INSTALLED_BY_R0349_CHECK").write_text(now() + "\n")
    else:
        s["install"] = {"rc": 0, "venv": str(venv), "reused": True, "status": "PASS"}
    if s["install"]["status"] != "PASS":
        res["reason"] = "INSTALL_FAILED"; save(); return 2
    env = {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "HOME": str(work), "LANG": "en_US.UTF-8", "TMPDIR": str(work / VENV_PARENT)}
    # 4 installed + reader check
    r = run([str(py), "-I", "-B", "-m", "v9.delta", "installed", "--reader-check"], cwd=str(work), env=env, timeout=600)
    try:
        j = json.loads(r["stdout"])
    except ValueError:
        j = {}
    rec = ""
    try:
        rr = run([str(py), "-I", "-c", "import importlib.metadata as m; print(m.distribution('yuclaw').read_text('RECORD'))"], cwd=str(work), env=env, timeout=120)
        rec = rr["stdout"]
    except Exception:                                                              # noqa: BLE001
        pass
    reader = j.get("reader") or {}
    s["installed"] = {"rc": r["rc"], "yuclaw": j.get("yuclaw"), "imports_from_installed_wheel": j.get("imports_from_installed_wheel"),
                      "v9_delta_imported_from": j.get("v9_delta_imported_from"), "inside_new_venv": str(j.get("v9_delta_imported_from", "")).startswith(str(venv)),
                      "record_sha256": j.get("record_sha256"), "record_lists_reader_files": all((f + ",") in rec for f in READER_FILES),
                      "reader": reader, "stderr": r["stderr"][-1500:]}
    s["installed"]["status"] = "PASS" if (j.get("imports_from_installed_wheel") and s["installed"]["inside_new_venv"] and s["installed"]["record_lists_reader_files"]
                                          and reader.get("backend") == "macos-seatbelt" and reader.get("available") is True and r["rc"] == 0) else "FAIL"
    # 5 darwin tests against the installed package
    if tests.is_file():
        r = run([str(py), "-I", "-B", "-c", TEST_RUNNER, str(tests)], cwd=str(work), env=env, timeout=3600)
        try:
            t = json.loads(r["stdout"].strip().splitlines()[-1])
        except (ValueError, IndexError):
            t = {"rows": [], "ran": 0}
        darwin = [x for x in t["rows"] if ".Darwin" in x[0]]
        s["tests"] = {"file": str(tests), "sha256": sha256(tests), "imported_from": t.get("imported_from"), "ran": t.get("ran"), "darwin": darwin,
                      "darwin_counts": {k: sum(1 for x in darwin if x[1] == k) for k in ("PASS", "FAIL", "ERROR", "SKIP")}, "stderr_tail": r["stderr"][-4000:]}
        s["tests"]["status"] = "PASS" if darwin and not any(x[1] in ("FAIL", "ERROR") for x in darwin) and str(t.get("imported_from", "")).startswith(str(venv)) else "FAIL"
    else:
        s["tests"] = {"status": "NOT_RUN", "reason": f"{tests} is missing"}
    # 6 AI Protection reader section, EN and FR, after the live check
    r = run([str(py), "-I", "-B", "-c", PAGE], cwd=str(work), env=env, timeout=600)
    try:
        pg = json.loads(r["stdout"])
    except ValueError:
        pg = {"error": r["stderr"][-1500:]}
    s["page"] = pg | {"status": "PASS" if pg.get("available") and all(all(pg.get(L, {}).get(k) for k in ("backend_attr", "check_attr", "mac_text", "no_path")) for L in ("en", "fr")) else "FAIL"}
    # 7 EN/FR served pages, restart, reopen, offline replay, refused corrupt packages (the candidate's own recovery helper)
    rc_py = cand / "mac_handoff" / "recovery_check.py"
    if rc_py.is_file():
        r = run([sys.executable, "-I", str(rc_py), "--py", str(py), "--work", str(work / "recovery"), "--out", str(work / "recovery.json")], cwd=str(work), timeout=3600)
        try:
            rj = json.loads((work / "recovery.json").read_text(encoding="utf-8")); st = rj.get("steps") or {}
        except (OSError, ValueError):
            rj, st = {}, {}
        served = lambda x: isinstance(x, dict) and set(x) == {"en", "fr"} and all(v.get("project") == 200 and v.get("plan_page") == 200 for v in x.values())  # noqa: E731
        s["recovery"] = {"rc": r["rc"], "served_en_fr": served(st.get("served_1")), "served_after_restart": served(st.get("served_2")),
                         "replay_reproduced": ((st.get("replay_new_runtime") or {}).get("summary") or {}).get("plans") == "REPRODUCED",
                         "corrupt_refused": all(((st.get(k) or {}).get("summary") or {}).get("integrity") == "REFUSED" for k in ("replay_edit_plans", "replay_drop_plans", "replay_unknown_semantic")),
                         "network_during_replay": (st.get("network") or {}).get("state"), "file": str(work / "recovery.json")}
        s["recovery"]["status"] = "PASS" if all(s["recovery"][k] for k in ("served_en_fr", "served_after_restart", "replay_reproduced", "corrupt_refused")) else "FAIL"
    else:
        s["recovery"] = {"status": "NOT_RUN", "reason": "mac_handoff/recovery_check.py missing from the candidate"}
    res["not_run_by_this_script"] = ["EN/FR browser journey by hand (desktop and 375 px) on this Mac: MAC-JOURNEY-EN / MAC-JOURNEY-FR",
                                     "genuine Excel native saves (XL-* actions)", "Gatekeeper/quarantine prompts: recorded only (candidate_quarantined), never bypassed",
                                     "observation of outbound connections while the workbench runs (MAC-EGRESS)"]
    res["finished_at"] = now()
    ok = all(v.get("status") == "PASS" for v in s.values())
    res["automated_result"] = "PASS" if ok else "FAIL"; res["reason"] = None if ok else "STEP_FAILED: " + ", ".join(k for k, v in s.items() if v.get("status") != "PASS")
    save(); print(json.dumps({"automated_result": res["automated_result"], "reason": res["reason"], "out": str(out)}, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
