#!/usr/bin/env python3
"""R03-52 xp - generate the private Mac check folder from ONE exact wheel. Standard library only; no network; Linux or macOS.

    python3 -I tools/r0352/mac_folder_r0352.py --wheel <yuclaw-9.1.0-py3-none-any.whl> --expect-wheel-sha256 <64 hex> \
        --base-candidate <an earlier sealed candidate folder (pins/ + wheelhouse/ + examples/ only)> --source-commit <git sha> --out <NEW folder>

Checks before writing anything: the wheel's SHA-256 equals --expect-wheel-sha256 (full digest, never a prefix); the wheel is a readable zip
with good CRCs, safe names and a yuclaw METADATA; the base candidate's pins/, wheelhouse/ and examples/ match ITS SHA256SUMS; --out is absent
(an existing path, even an empty folder or a link, is refused). The Mac tools (install.sh, preflight, mac_check_r0349..r0352, the Mac test
files) are taken from --source-commit by `git show` (never from the working tree) in the repository this script belongs to.

Writes (folder mode 0700, files 0600 / 0700 for scripts): wheel/, wheelhouse/, pins/, examples/, install.sh, mac_handoff/ (tools, tests,
synthetic fixture, MANUAL_CHECKLIST_R03_52.md, PDF_DEPENDENCY_OPTION_R03_52.md, mac_import_r0352.py, MAC_HANDOFF.json), MAC_FOLDER.json,
SHA256SUMS, PAYLOAD.json. The folder is a PRIVATE engineering hand-off: not a release, not signed, not uploaded anywhere by this script.
Nothing in it asks for an account, signing, elevation or a privacy change; pdftotext is described as an owner option and never installed."""
import argparse
import datetime
import hashlib
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import zipfile

SCHEMA = "yuclaw.mac-folder-r0352/1"
REPO = pathlib.Path(__file__).resolve().parents[2]
WHEEL_NAME = "yuclaw-9.1.0-py3-none-any.whl"
FROM_COMMIT = {  # path in repository -> path in the folder
    "tools/candidate_handoff/install.sh": "install.sh",
    "tools/candidate_handoff/preflight.py": "mac_handoff/preflight.py",
    "tools/candidate_handoff/recovery_check.py": "mac_handoff/recovery_check.py",
    "tools/candidate_handoff/launch_check.py": "mac_handoff/launch_check.py",
    "tools/candidate_handoff/mac_check.sh": "mac_handoff/mac_check.sh",
    "tools/candidate_handoff/mac_check_r0349.py": "mac_handoff/mac_check_r0349.py",
    "tools/candidate_handoff/mac_check_r0350.py": "mac_handoff/mac_check_r0350.py",
    "tools/candidate_handoff/mac_check_r0351.py": "mac_handoff/mac_check_r0351.py",
    "tools/candidate_handoff/mac_check_r0352.py": "mac_handoff/mac_check_r0352.py",
    "tools/r0352/mac_import_r0352.py": "mac_handoff/mac_import_r0352.py",
    "tests/test_v10_r0349_wm_mac_reader.py": "mac_handoff/test_v10_r0349_wm_mac_reader.py",
    "tests/test_v10_r0350_wa_m2_fixes.py": "mac_handoff/test_v10_r0350_wa_m2_fixes.py",
    "tests/test_v10_r0350_wa_macpriv.py": "mac_handoff/test_v10_r0350_wa_macpriv.py",
    "tests/test_v10_r0351_xp_macpriv_writes.py": "mac_handoff/test_v10_r0351_xp_macpriv_writes.py",
    "tests/test_v10_r0351_xp_reader_responses.py": "mac_handoff/test_v10_r0351_xp_reader_responses.py",
    "tests/data/r0343_xp01_calendar_export_x0.xlsx": "mac_handoff/data/r0343_xp01_calendar_export_x0.xlsx",
}
FROM_BASE = ("pins", "wheelhouse", "examples")
EXEC = {"install.sh", "mac_handoff/mac_check.sh"}

CHECKLIST = """# Mac check R03-52 — what a person does (private engineering hand-off)

Prepared on Linux by Claude. Never run on a Mac by Claude. Nothing here is a release, an approval or independent evidence.

1. Copy this folder to the Mac. In Terminal, inside the folder: `shasum -a 256 -c SHA256SUMS` — every line must say OK.
2. `python3 -I mac_handoff/preflight.py --candidate .` (read-only; no install).
3. `python3 -I mac_handoff/mac_check_r0352.py --candidate . --expect-wheel-sha256 {sha} --work "$HOME/YUCLAW mac check R03-52 é"`
   - the work folder must not exist yet; everything is written inside it; nothing asks for a password, an account, signing,
     administrator rights or a privacy permission. If macOS asks for any of these, choose Cancel / Don't Allow and write it down.
   - pdftotext absent: the PDF rows say NOT_RUN (never a pass); the private session is still judged on the other kinds.
4. Manual steps: the file MAC_CHECK_R0352.json lists them under manual_steps (instruction text). Do each one and write what you saw.
5. Fill `who_ran_it` (name or initials, date, Mac model, macOS version) in MAC_CHECK_R0352.json.
6. Return MAC_CHECK_R0352.json (and the work folder if asked). On Spark it is read with:
   `python3 -I mac_handoff/mac_import_r0352.py --folder <this folder> --result MAC_CHECK_R0352.json --out <new json>`

Do not: install pdftotext or anything else unless the owner decided G5.MAC-PDF-DEPENDENCY; turn off SIP/Gatekeeper; use sudo.
"""

PDF_OPTION = """# PDF reading on the Mac (owner item G5.MAC-PDF-DEPENDENCY) — description only

The protected reader reads PDF text with the `pdftotext` program (poppler). macOS does not ship it. Without it the PDF kind is
NOT_RUN in the Mac check and PDF imports are refused with a clear message; other kinds are unaffected.

Options for the owner (none is taken by this folder or by Claude):
- A. Keep PDF unavailable on the Mac (current behaviour), documented.
- B. The person installs poppler themselves (e.g. a package manager) — a new third-party program on that Mac, outside the pinned wheelhouse.
- C. A future build ships a pinned, hash-locked PDF reader — new dependency, needs its own review.
decision: null
"""


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


class Refused(Exception):
    pass


def check_wheel(data: bytes, expect: str) -> dict:
    got = sha256(data)
    if got != expect:
        raise Refused(f"WHEEL_DIGEST_MISMATCH: expected {expect}, found {got}")
    try:
        z = zipfile.ZipFile(io.BytesIO(data)); names = z.namelist(); bad = z.testzip()
    except (zipfile.BadZipFile, OSError, RuntimeError) as exc:
        raise Refused(f"WHEEL_UNREADABLE: {type(exc).__name__}")
    unsafe = [n for n in names if n.startswith("/") or "\\" in n or ".." in pathlib.PurePosixPath(n).parts]
    meta = [n for n in names if re.fullmatch(r"yuclaw-[^/]+\.dist-info/METADATA", n)]
    if bad or unsafe or len(meta) != 1 or b"Name: yuclaw" not in z.read(meta[0]):
        raise Refused(f"WHEEL_INVALID: crc={bad} unsafe={unsafe[:3]} metadata={len(meta)}")
    return {"sha256": got, "size": len(data), "members": len(names)}


def check_base(base: pathlib.Path) -> dict:
    sums = {}
    for line in (base / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        p = line.split()
        if len(p) == 2:
            sums[p[1].lstrip("*")] = p[0].lower()
    used = {k: v for k, v in sums.items() if k.split("/")[0] in FROM_BASE}
    for d in FROM_BASE:
        on_disk = {p.relative_to(base).as_posix() for p in (base / d).rglob("*") if p.is_file() or p.is_symlink()}
        extra = on_disk - set(used)
        if extra:
            raise Refused(f"BASE_UNLISTED_FILES: {sorted(extra)[:3]}")
    for rel, h in used.items():
        p = base / rel
        if p.is_symlink() or not p.is_file() or sha256(p.read_bytes()) != h:
            raise Refused(f"BASE_FILE_MISMATCH: {rel}")
    if not any(k.startswith("pins/runtime.lock") for k in used):
        raise Refused("BASE_HAS_NO_RUNTIME_LOCK")
    return {"files": len(used)}


def git_show(commit: str, rel: str) -> bytes:
    r = subprocess.run(["git", "-C", str(REPO), "show", f"{commit}:{rel}"], capture_output=True, timeout=60)
    if r.returncode != 0:
        raise Refused(f"NOT_IN_COMMIT: {rel} ({r.stderr.decode(errors='replace').strip()[:120]})")
    return r.stdout


def generate(wheel: pathlib.Path, expect: str, base: pathlib.Path, commit: str, out: pathlib.Path) -> dict:
    expect = expect.lower()
    if not re.fullmatch(r"[0-9a-f]{64}", expect):
        raise Refused("--expect-wheel-sha256 must be the full 64-hex digest")
    if os.path.lexists(out):
        raise Refused("OUT_EXISTS: --out must be a path that does not exist yet (nothing was written)")
    full = subprocess.run(["git", "-C", str(REPO), "rev-parse", "--verify", f"{commit}^{{commit}}"], capture_output=True, text=True, timeout=60)
    if full.returncode != 0:
        raise Refused(f"UNKNOWN_COMMIT: {commit}")
    commit = full.stdout.strip()
    data = wheel.read_bytes(); w = check_wheel(data, expect); b = check_base(base)
    files = {rel_out: git_show(commit, rel) for rel, rel_out in FROM_COMMIT.items()}         # everything read BEFORE anything is written
    for d in FROM_BASE:
        for p in sorted((base / d).rglob("*")):
            if p.is_file():
                files[p.relative_to(base).as_posix()] = p.read_bytes()
    files[f"wheel/{WHEEL_NAME}"] = data
    files["mac_handoff/MANUAL_CHECKLIST_R03_52.md"] = CHECKLIST.format(sha=expect).encode()
    files["mac_handoff/PDF_DEPENDENCY_OPTION_R03_52.md"] = PDF_OPTION.encode()
    meta = {"schema": SCHEMA, "generated_at": now(), "wheel": {"name": WHEEL_NAME} | w, "source_commit": commit,
            "base_candidate": {"path_name": base.name} | b, "status": "PREPARED on Linux by Claude; NOT_RUN on a Mac; private engineering hand-off (not a release)",
            "run": f'python3 -I mac_handoff/mac_check_r0352.py --candidate . --expect-wheel-sha256 {expect} --work "<new folder>"',
            "owner_items": ["G2.MAC-IMPORT", "G2.MAC-LAUNCHER", "G5.MAC-PDF-DEPENDENCY"], "decision": None}
    files["mac_handoff/MAC_HANDOFF.json"] = (json.dumps(meta | {"contents": sorted(files)}, indent=1, ensure_ascii=False) + "\n").encode()
    files["MAC_FOLDER.json"] = (json.dumps(meta, indent=1, ensure_ascii=False) + "\n").encode()
    # the wheel binding preflight.py reads (CANDIDATE.json + PAYLOAD.json both name the exact wheel path and digest); NOT a sealed candidate
    files["CANDIDATE.json"] = (json.dumps({"schema": "yuclaw.mac-folder-record/1", "status": "PRIVATE MAC CHECK FOLDER (not a sealed candidate, not a release)",
                                           "commit": commit, "wheel": {"file": f"wheel/{WHEEL_NAME}", "sha256": w["sha256"]}}, indent=1) + "\n").encode()
    payload = {"schema": "yuclaw.candidate-payload/1", "commit": commit, "files": [{"path": k, "sha256": sha256(v)} for k, v in sorted(files.items())]}
    files["PAYLOAD.json"] = (json.dumps(payload, indent=1) + "\n").encode()
    tmp = out.parent / f".{out.name}.partial-{os.getpid()}"
    os.mkdir(tmp, 0o700)
    try:
        for rel, blob in sorted(files.items()):
            p = tmp / rel; p.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o700 if rel in EXEC else 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(blob)
        sums = "".join(f"{sha256(files[k])}  {k}\n" for k in sorted(files))
        fd = os.open(tmp / "SHA256SUMS", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(sums)
        os.rename(tmp, out)                                                                 # appears whole or not at all
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True); raise
    return meta | {"out": str(out), "files": len(files) + 1}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--wheel", required=True); ap.add_argument("--expect-wheel-sha256", required=True)
    ap.add_argument("--base-candidate", required=True); ap.add_argument("--source-commit", required=True); ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    try:
        r = generate(pathlib.Path(a.wheel).resolve(), a.expect_wheel_sha256, pathlib.Path(a.base_candidate).resolve(), a.source_commit, pathlib.Path(a.out).absolute())
    except (Refused, OSError) as exc:
        print(json.dumps({"result": "REFUSED", "reason": str(exc), "written": False}), file=sys.stderr); return 2
    print(json.dumps({"result": "GENERATED", "out": r["out"], "files": r["files"], "wheel_sha256": r["wheel"]["sha256"], "source_commit": r["source_commit"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
