#!/usr/bin/env python3
"""R03-52 xp - macOS check of the EXACT candidate: SUCCESSOR of mac_check_r0351.py (r0349/r0350/r0351 stay unchanged beside it and are
imported, never copied).

PREPARED PROCEDURE. Written and Linux-tested (argument handling, package validation, evaluators, JSON structure) by Claude WITHOUT a Mac: it
has never run on a Mac. A result counts as native Mac evidence only when a PERSON runs it on a Mac against the exact wheel and fills
who_ran_it. Automated and manual steps are recorded separately; a manual step is never filled by this script.

    python3 -I mac_check_r0352.py --candidate "/path/to/MAC folder" --expect-wheel-sha256 <64 hex> --work "/path/to/a NEW check folder"

What changes against mac_check_r0351.py:
  package validation  BEFORE anything is installed: the wheel's SHA-256 equals --expect-wheel-sha256 (full 64 hex, never a prefix) AND the
                      folder's SHA256SUMS line; the wheel is a readable zip whose every member passes its CRC, with safe relative names,
                      a dist-info RECORD and METADATA naming yuclaw; every SHA256SUMS line of the folder matches. Any failure: nothing installed.
  private_session     (ENG-R0352-21) judged on the NON-PDF classes only (CSV, HTML text, HTML tables / inline XBRL, workbook inspect +
                      snapshot, archive, returned workbook), so the private launcher can get its own observation when pdftotext is absent.
  private_session_pdf the PDF class inside the same private session, recorded SEPARATELY: PASS only when a PDF was really derived there;
                      NOT_RUN_TOOL_ABSENT (never a pass) when pdftotext is absent (owner item G5.MAC-PDF-DEPENDENCY).
  work folder         must be absent or empty; created with owner-only permissions; every output stays inside it.
Exit 0 only when every automated step PASSED; 1 when a step failed or did not run; 2 when refused early.

It NEVER: uses sudo; asks for an account, signing key, administrator right or new privacy permission; changes System Integrity Protection,
Gatekeeper, quarantine flags, the firewall, network or privacy settings; installs pdftotext or anything else outside --work; deletes or
overwrites an existing folder; downloads anything; reads personal files. Fictional data only; every network endpoint is a listener this
script or the product opens on 127.0.0.1 or a unix socket in its own temporary folder."""
import argparse
import datetime
import hashlib
import importlib.util
import json
import os
import pathlib
import re
import sys
import zipfile

SCHEMA = "yuclaw.mac-check-r0352/1"
HERE = pathlib.Path(__file__).resolve().parent
NON_PDF = ("csv", "html_text", "html_tables", "xlsx_inspect", "xlsx_snapshot", "zip", "returned_workbook")
STEPS = ("package_validation", "base_r0349", "reader_suite", "pdf_visibility", "interrupted_jobs", "stale_ids", "busy_port", "corrupt_package", "private_cli",
         "private_session", "private_session_pdf", "write_scope")
MANUAL = (
    ("MAN-HOME-EN-FR", "From the private session's home page reach AI Protection and the research controls, in English and in French, at desktop width and at 375 px."),
    ("MAN-THIS-START", "On AI Protection read the section 'This start' / 'Ce démarrage': requested profile and by what, what is in effect, protected reader, model provider, last observed check, what is not verified, how to leave or retry. Copy the lines."),
    ("MAN-REFUSED-START", "If a private start was refused: the exact refusal text in English and French, no folder path shown, nothing left running; then start ordinarily and check that AI Protection says the earlier private start was refused and that this session is not private."),
    ("MAN-SAVE-CONFIRM", "In the private session import the fictional CSV of the practice workspace, preview, confirm once; reload and check the saved record; a second confirmation of the same preview is refused."),
    ("MAN-CANARY", "Before the session create a folder outside the workspace with one text file; after the session check that the file is byte-for-byte unchanged (the automated write_scope step does the same with its own folder)."),
    ("MAN-RESTART-OFFLINE", "Stop the private server (Ctrl+C), start it again with --profile private, turn the computer's network off, reopen the saved record and replay the practice package offline."),
    ("MAN-LAUNCHER", "Record what the private launcher process is (Activity Monitor: name, user) and that it is NOT sandboxed while the server and reader are; record nothing else about the system."),
    ("MAN-EXCEL", "Excel actions are in EXCEL_HANDOFF (separate form). Not part of this script."),
)
PDF_OPTION = "PDF_DEPENDENCY_OPTION_R03_52.md (owner review; nothing is installed by this script)"


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def prev_module(folder: pathlib.Path = HERE):
    """mac_check_r0351.py from the same folder, imported unchanged (it imports mac_check_r0350.py the same way)."""
    p = folder / "mac_check_r0351.py"
    spec = importlib.util.spec_from_file_location("mac_check_r0351", p); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def not_run(reason):
    return {"status": "NOT_RUN", "reason": reason}


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description="R03-52 macOS check (package validation, reader, private server, write limit, PDF separately). Run by a person on a Mac.")
    ap.add_argument("--candidate", required=True); ap.add_argument("--expect-wheel-sha256", required=True); ap.add_argument("--work", required=True)
    ap.add_argument("--out", help="result JSON (default <work>/MAC_CHECK_R0352.json)")
    a = ap.parse_args(argv)
    if not re.fullmatch(r"[0-9a-fA-F]{64}", a.expect_wheel_sha256 or ""):
        ap.error("--expect-wheel-sha256 must be 64 hexadecimal characters (the full digest, never a prefix)")
    return a


def validate_package(cand: pathlib.Path, expect: str) -> dict:
    """Everything that must hold BEFORE an install. Pure file reads; nothing is written or started."""
    expect = expect.lower(); out = {"status": "FAIL", "expected": expect}
    wheels = sorted((cand / "wheel").glob("*.whl")) if (cand / "wheel").is_dir() else []
    if len(wheels) != 1 or wheels[0].is_symlink():
        return out | {"reason": f"expected exactly one regular wheel file in wheel/, found {len(wheels)}"}
    w = wheels[0]; data = w.read_bytes(); sha = hashlib.sha256(data).hexdigest(); out.update({"wheel": w.name, "sha256": sha})
    if sha != expect:
        return out | {"reason": "WHEEL_DIGEST_MISMATCH (nothing was installed)"}
    sums = {}
    try:
        for line in (cand / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) == 2:
                sums[parts[1].lstrip("*")] = parts[0].lower()
    except OSError:
        return out | {"reason": "SHA256SUMS missing (nothing was installed)"}
    if sums.get(f"wheel/{w.name}") != sha:
        return out | {"reason": "the folder's SHA256SUMS does not list this wheel with this digest (nothing was installed)"}
    bad = []
    for rel, h in sorted(sums.items()):
        p = cand / rel
        if rel.startswith("/") or ".." in pathlib.PurePosixPath(rel).parts or p.is_symlink() or not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != h:
            bad.append(rel)
    if bad:
        return out | {"reason": "files of the folder differ from SHA256SUMS (nothing was installed)", "mismatched": bad[:40]}
    try:
        import io
        z = zipfile.ZipFile(io.BytesIO(data))
        names = z.namelist(); first_bad = z.testzip()
    except (zipfile.BadZipFile, OSError, RuntimeError) as exc:
        return out | {"reason": f"the wheel is not a readable zip ({type(exc).__name__}); nothing was installed"}
    unsafe = [n for n in names if n.startswith("/") or "\\" in n or ".." in pathlib.PurePosixPath(n).parts]
    rec = [n for n in names if re.fullmatch(r"yuclaw-[^/]+\.dist-info/RECORD", n)]
    meta = [n for n in names if re.fullmatch(r"yuclaw-[^/]+\.dist-info/METADATA", n)]
    if first_bad or unsafe or len(rec) != 1 or len(meta) != 1 or b"Name: yuclaw" not in z.read(meta[0]):
        return out | {"reason": "the wheel failed validation (CRC, member names, RECORD or METADATA); nothing was installed", "crc_failed": first_bad, "unsafe_names": unsafe[:10]}
    return out | {"status": "PASS", "reason": None, "members": len(names), "listed_files_checked": len(sums)}


def eval_session_nonpdf(r: dict | None) -> dict:
    """ENG-R0352-21: the private session judged on the non-PDF classes (the PDF class is recorded by eval_session_pdf)."""
    classes = (r or {}).get("imports") or {}
    failed = [k for k in NON_PDF if (classes.get(k) or {}).get("status") != "OK"]
    out_ok = bool((r or {}).get("after_go_outbound")) and all(str(v).startswith("DENIED") for v in ((r or {}).get("after_go_outbound") or {}).values())
    seen = (r or {}).get("check_script_listeners_received") or {}
    ok = (bool(r) and (r.get("reader_check") or {}).get("available") is True and (r.get("reader_check") or {}).get("via_launcher") is True and not failed
          and out_ok and not any(seen.values()) and r.get("lock_mechanism") == "macos-seatbelt-server/1")
    return {"status": "PASS" if ok else "FAIL", "classes": {k: (classes.get(k) or {}).get("status") for k in NON_PDF}, "failed_classes": failed,
            "after_go_outbound": (r or {}).get("after_go_outbound"), "listeners_received": seen, "lock_mechanism": (r or {}).get("lock_mechanism")}


def eval_session_pdf(r: dict | None) -> dict:
    st_ = (((r or {}).get("imports") or {}).get("pdf") or {}).get("status")
    if not r:
        return {"status": "FAIL", "reason": "no session report"}
    if st_ == "NOT_RUN_TOOL_ABSENT":
        return not_run(f"pdftotext is not installed on this Mac; the PDF class was not exercised in the private session. See {PDF_OPTION}") | {"pdf": st_}
    return {"status": "PASS" if st_ == "OK" else "FAIL", "pdf": st_}


def new_result(a, argv):
    return {"schema": SCHEMA, "started_at": now(), "finished_at": None, "exit_code": None, "command": [sys.executable, "-I", str(pathlib.Path(__file__).resolve())] + list(argv),
            "candidate": str(a.candidate), "expect_wheel_sha256": a.expect_wheel_sha256.lower(), "host": None, "package": None, "dependencies": None,
            "automated_result": "FAIL", "reason": "RUN_NOT_COMPLETED", "steps": {k: not_run("NOT_REACHED") for k in STEPS},
            "manual_steps": {k: {"status": "NOT_RUN", "instruction": t, "observation": None, "observer": None, "observed_at": None} for k, t in MANUAL},
            "who_ran_it": None, "claude_ran_this_on_a_mac": False,
            "note": ("automated steps only decide automated_result; manual_steps are filled by a person and never by this script; NOT_RUN is never a pass; "
                     "native Mac evidence only when a person ran this on a Mac against the exact wheel")}


def finish(res, code):
    res["finished_at"] = now()
    bad = [k for k, v in res["steps"].items() if v.get("status") != "PASS"]
    res["automated_result"] = "PASS" if not bad else "FAIL"
    res["reason"] = None if not bad else "NOT_PASSED: " + ", ".join(f"{k}={res['steps'][k].get('status')}" for k in bad)
    res["raw_statuses"] = {k: v.get("status") for k, v in res["steps"].items()}
    res["exit_code"] = code
    return res


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    a = parse_args(argv)
    cand = pathlib.Path(a.candidate).resolve(); work = pathlib.Path(a.work).resolve()
    out = pathlib.Path(a.out).resolve() if a.out else work / "MAC_CHECK_R0352.json"
    res = new_result(a, argv)
    try:
        m51 = prev_module(cand / "mac_handoff" if (cand / "mac_handoff" / "mac_check_r0351.py").is_file() else HERE)
        res["host"] = m51.host_record()
    except (OSError, SyntaxError, ImportError) as exc:
        m51 = None; res["host"] = {"error": f"mac_check_r0351.py could not be loaded ({type(exc).__name__})"}

    refused_work = work.exists() and (work.is_symlink() or not work.is_dir() or any(work.iterdir()))

    def save():
        if refused_work and out.parent == work:
            return                                                              # never write into a folder that was not new
        out.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        out.write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    def done(code):
        finish(res, code); save()
        print(json.dumps({"automated_result": res["automated_result"], "reason": res["reason"], "exit_code": code, "out": str(out)}, ensure_ascii=False))
        return code
    if sys.platform != "darwin":
        res["steps"] = {k: not_run("NOT_A_MAC (this check proves nothing on another system)") for k in STEPS}
        return done(2)
    if refused_work:
        res["steps"]["package_validation"] = not_run("--work must be a NEW (absent or empty) folder; nothing was changed"); return done(2)
    res["package"] = validate_package(cand, a.expect_wheel_sha256); res["steps"]["package_validation"] = {"status": res["package"]["status"], "reason": res["package"].get("reason")}
    if res["package"]["status"] != "PASS":
        return done(2)
    if m51 is None:
        res["steps"]["base_r0349"] = not_run("mac_check_r0351.py could not be loaded"); return done(2)
    work.mkdir(mode=0o700, parents=True, exist_ok=True); os.chmod(work, 0o700); save()
    # mac_check_r0351 runs the whole earlier sequence (r0349 stage 1 + r0350 steps + write scope); its result is read back, nothing re-implemented
    r51out = work / "MAC_CHECK_R0351.json"
    rc51 = m51.main(["--candidate", str(cand), "--expect-wheel-sha256", a.expect_wheel_sha256, "--work", str(work / "seq"), "--out", str(r51out)])
    try:
        r51 = json.loads(r51out.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        r51 = None
    res["r0351_sequence"] = {"exit_code": rc51, "result_file": str(r51out), "automated_result": (r51 or {}).get("automated_result")}
    if not r51:
        for k in STEPS[1:]:
            res["steps"][k] = not_run("the mac_check_r0351 sequence wrote no result")
        return done(1)
    res["dependencies"] = r51.get("dependencies")
    for k in ("base_r0349", "reader_suite", "pdf_visibility", "interrupted_jobs", "stale_ids", "busy_port", "corrupt_package", "private_cli", "write_scope"):
        if k in (r51.get("steps") or {}):
            res["steps"][k] = r51["steps"][k]
    ps = (r51.get("steps") or {}).get("private_session") or {}
    rep = ps.get("report")
    if rep is None:
        res["steps"]["private_session"] = ps or not_run("no private session result")
        res["steps"]["private_session_pdf"] = not_run("the private session produced no report")
    else:
        res["steps"]["private_session"] = eval_session_nonpdf(rep) | {"r0351_status": ps.get("status"), "r0351_reason": ps.get("reason")}
        res["steps"]["private_session_pdf"] = eval_session_pdf(rep)
    bad = [k for k, v in res["steps"].items() if v.get("status") != "PASS"]
    return done(0 if not bad else 1)


if __name__ == "__main__":
    sys.exit(main())
