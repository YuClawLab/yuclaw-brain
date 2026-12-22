#!/bin/sh
# Offline hash-locked install from this candidate directory (no network, no Spark path). Usage: ./install.sh TARGET_DIR
# R03-22H (versioned in tools/candidate_handoff; earlier candidates copied an unversioned R03-15 script):
#  - every interpreter call is isolated (-I): an inherited PYTHONPATH/PYTHONHOME/PYTHONSTARTUP or user-site file cannot run code
#    during the install;
#  - on Python 3.10/3.11 `python3 -m venv` also installs setuptools, whose distutils-precedence.pth runs at every interpreter start.
#    The workbench does not use setuptools, so it is uninstalled from the NEW environment (offline) before anything else is
#    installed; preflight.py's startup-hook check then applies unchanged on every supported Python.
# R03-24S (CODEX-R0324-STARTUP-01): the target must be absent or an empty directory. A folder that already holds anything (an earlier or
#   damaged environment, or user files) is refused BEFORE any interpreter, venv, ensurepip or pip runs against it, and nothing in it is
#   changed or removed: recreating an existing environment's interpreter would start its retained start-up files (*.pth, sitecustomize,
#   path configuration) during installation. A missing or non-executable interpreter does not make such a folder safe. A relative target
#   is resolved against the caller's working directory (the installer changes directory below).
# R03-24S2 (R0324S2-EMPTY-01, Codex finding): emptiness is never read from `[ -z "$(ls -A ...)" ]`, which strips a newline-only file name.
#   Either of two detectors refuses: `ls -Aq` (each name printed, non-printable characters as "?"; independent of the shell's glob
#   state) and an entry-existence test over every name except . and .. (hidden names and dangling links included; noglob is switched
#   off first). A folder that cannot be listed or searched is refused as unreadable.
set -eu
here="$(cd "$(dirname "$0")" && pwd)"; target="${1:?target dir}"
refuse() {
  echo "install refused: $1: $target" >&2
  echo "Nothing was written, and nothing in that folder was started or changed. Install into a new or empty folder. To replace an existing environment, first check it holds nothing you need, remove it yourself, then run this installer again." >&2
  exit 2
}
case "$target" in /*) ;; *) target="$(pwd)/$target" ;; esac
while [ "${#target}" -gt 1 ] && [ "${target%/}" != "$target" ]; do target="${target%/}"; done
if [ -L "$target" ]; then refuse TARGET_IS_A_LINK
elif [ -e "$target" ]; then
  [ -d "$target" ] || refuse TARGET_NOT_A_DIRECTORY
  { ls -A "$target" > /dev/null && [ -x "$target" ]; } || refuse TARGET_UNREADABLE
  [ -z "$(ls -Aq "$target")" ] || refuse TARGET_NOT_EMPTY
  set +f
  for entry in "$target"/* "$target"/.[!.]* "$target"/..?*; do
    if [ -e "$entry" ] || [ -L "$entry" ]; then refuse TARGET_NOT_EMPTY; fi
  done
fi
# R03-23: refuse before writing anything when two of the wheels to be installed claim the same destination (exactly or by case/Unicode folding)
python3 -I "$here/mac_handoff/preflight.py" --candidate "$here" --ownership-only > /dev/null || { echo "install refused: overlapping install destinations (run: python3 -I mac_handoff/preflight.py --candidate . --ownership-only)" >&2; exit 2; }
# R03-49 lead (R0349-LEAD-INSTALL-DIGEST-01): the product wheel is installed only when its bytes match every digest this folder lists for it
#   (SHA256SUMS line and/or PAYLOAD.json entry; earlier candidate folders have PAYLOAD.json only)
#   (the dependency wheels are already hash-locked by pins/runtime.lock). Checked BEFORE the environment is created: a changed, damaged or
#   unlisted wheel is refused with nothing written, instead of a pip traceback (damaged) or a silent install (changed but well formed).
python3 -I -c '
import hashlib, json, sys
here, name = sys.argv[1], "wheel/yuclaw-9.1.0-py3-none-any.whl"
want = []
try:
    for l in open(here + "/SHA256SUMS", encoding="utf-8").read().splitlines():
        if len(l.split()) == 2 and l.split()[1].lstrip("*") == name: want.append(l.split()[0].lower())
except OSError:
    pass
try:
    want += [str(f.get("sha256")).lower() for f in json.load(open(here + "/PAYLOAD.json", encoding="utf-8")).get("files", []) if f.get("path") == name]
except (OSError, ValueError, AttributeError):
    pass
if not want:
    print("install refused: WHEEL_DIGEST_UNKNOWN: neither SHA256SUMS nor PAYLOAD.json in this folder lists " + name, file=sys.stderr); sys.exit(3)
h = hashlib.sha256()
try:
    with open(here + "/" + name, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
except OSError:
    print("install refused: WHEEL_MISSING: " + name, file=sys.stderr); sys.exit(3)
if any(w != h.hexdigest() for w in want):
    print("install refused: WHEEL_DIGEST_MISMATCH: " + name + " is not the listed file (listed " + ", ".join(sorted(set(w[:12] for w in want))) + "; found " + h.hexdigest()[:12] + ")", file=sys.stderr); sys.exit(3)
' "$here" || { echo "Nothing was written. Obtain the candidate folder again and check it with: sha256sum -c SHA256SUMS" >&2; exit 2; }
python3 -I -m venv "$target"
cd "$here"
if "$target/bin/python" -I -c "import importlib.metadata as m, sys; sys.exit(0 if any(str(d.metadata['Name'] or '').lower() == 'setuptools' for d in m.distributions()) else 1)"; then
  "$target/bin/python" -I -m pip uninstall --yes --quiet setuptools
fi
"$target/bin/python" -I -m pip install --no-deps --no-index --require-hashes --quiet -r pins/runtime.lock
"$target/bin/python" -I -m pip install --no-deps --no-index --quiet "$here/wheel/yuclaw-9.1.0-py3-none-any.whl"
echo "installed from $here into $target"
# R03-52 xs: the version 9.1.0 is shared by many private candidates (and the tagged 9.1.0 release), so the version pip reports does not say
#   which build is installed. After the install, the new environment must hold the listed wheel: the wheel digest pip recorded
#   (direct_url.json) must be the digest this folder lists; a pip that records no digest for a local wheel (pip 23.0 of a Python 3.10 venv:
#   R0352-XS-OLDPIP-01) is checked by content instead (every packaged file and hash of the installed RECORD equals the listed wheel's RECORD).
#   The identity is printed with the command that re-checks it later (the digest, or the wheel file when no digest is recorded).
#   Read-only; runs no product code; the environment's lib/<interpreter>/site-packages is found without naming the interpreter.
python3 -I -c '
import csv, glob, hashlib, io, json, os, sys, zipfile
here, target, name = sys.argv[1], sys.argv[2], "wheel/yuclaw-9.1.0-py3-none-any.whl"
wheel = os.path.join(here, name); want = hashlib.sha256(open(wheel, "rb").read()).hexdigest()
def payload(text):
    keep = []
    for row in csv.reader(io.StringIO(text)):
        if len(row) < 2 or not row[0] or not row[1]:
            continue
        p = row[0].replace(chr(92), "/"); parts = p.split("/")
        if p.startswith("../") or ".." in parts or p.endswith(".pyc") or "__pycache__" in parts:
            continue
        if parts[0].endswith(".dist-info") and parts[-1] in ("RECORD", "INSTALLER", "REQUESTED", "direct_url.json"):
            continue
        keep.append((p, row[1]))
    return sorted(keep)
di = glob.glob(os.path.join(glob.escape(target), "lib", "*", "site-packages", "yuclaw-*.dist-info"))
got = None; basis = None
if len(di) == 1:
    try:
        ai = json.load(open(os.path.join(di[0], "direct_url.json"), encoding="utf-8")).get("archive_info") or {}
        got = str((ai.get("hashes") or {}).get("sha256") or ai.get("hash", "").partition("=")[2]).lower() or None
    except (OSError, ValueError, AttributeError):
        got = None
    if got is None:
        try:
            with zipfile.ZipFile(wheel) as z:
                rec = [n for n in z.namelist() if n.endswith(".dist-info/RECORD") and n.count("/") == 1]
                listed = payload(z.read(rec[0]).decode("utf-8")) if len(rec) == 1 else None
            mine = payload(open(os.path.join(di[0], "RECORD"), encoding="utf-8").read())
            if listed and mine == listed:
                got, basis = want, "content"
        except (OSError, ValueError, KeyError, zipfile.BadZipFile, UnicodeError):
            got = None
cid = None
try:                                                                       # the folder name is the candidate id when its CANDIDATE.json names this wheel
    c = json.load(open(os.path.join(here, "CANDIDATE.json"), encoding="utf-8")); w = c.get("wheel") if isinstance(c.get("wheel"), dict) else {}
    if str(w.get("sha256", "")).lower() == want:
        cid = "candidate " + os.path.basename(os.path.abspath(here)) + (" (commit " + str(c.get("commit"))[:12] + ")" if c.get("commit") else "")
except (OSError, ValueError, AttributeError):
    cid = None
if got != want:
    print("install check failed: INSTALLED_WHEEL_NOT_LISTED: the new environment does not hold the listed wheel " + want[:12] + " (recorded: " + str(got)[:12] + "; content: not the listed wheel). Do not use this environment; remove it and run the installer again.", file=sys.stderr); sys.exit(4)
print("installed build: " + (str(cid) if cid else "candidate id not stated in this folder") + "; wheel sha256 " + want)
print("The version number 9.1.0 is shared by several builds and does not identify this one. To check later which build an environment holds:")
if basis == "content":
    print("(this pip records no wheel digest; the installed content was compared with the wheel file, and the check below does the same)")
    print("  " + os.path.join(target, "bin", "python") + " -I -m v9.delta installed --expect-wheel " + os.path.abspath(wheel))
else:
    print("  " + os.path.join(target, "bin", "python") + " -I -m v9.delta installed --expect-wheel " + want)
' "$here" "$target" || exit 4
