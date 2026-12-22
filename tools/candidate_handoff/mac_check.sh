#!/bin/sh
# R03-21 Mac check helper (fictional data only). Idempotent: re-running reuses the venv and the practice workspace it created and
# never re-initialises or seeds over them. Every path is quoted; nothing outside TARGET is written; nothing is downloaded.
#   ./mac_check.sh "/path/to/check folder" [--old "/path/to/previous candidate"]
# R03-24: relative folders are resolved against the caller's working directory. The older runtime is installed with this candidate's
# isolated calls (its install.sh is never executed), must be one of the exact runtimes in mac_handoff/ROLLBACK_REFERENCES.json, and a
# reused environment (new or old) is verified, interpreter start-up included, before anything in it runs.
# R03-24S (CODEX-R0324-STARTUP-01): an environment folder is classified from the file system alone before anything runs against it.
# Only an absent folder or an empty directory is installed into; a folder with an executable bin/python is reused only after preflight
# verifies it. Anything else (a non-empty folder whose interpreter is missing, not executable or a dangling link; a link; a file; an
# unreadable folder) is refused with a typed reason and recovery steps, and nothing in it is started, changed or removed.
# R03-24S2 (R0324S2-EMPTY-01, Codex finding): has_entries() decides emptiness as install.sh does (never `[ -z "$(ls -A ...)" ]`, which strips a
# newline-only file name); a folder that cannot be listed or searched is UNREADABLE.
# Writes TARGET/preflight.json, TARGET/recovery.json and TARGET/MAC_CHECK_RESULT.json. Exit 0 when every automated check passed.
# Mac-only checks that this script cannot perform (genuine Excel saves, Safari/Chrome journeys by hand) are listed as NOT_RUN.
set -eu
# R03-22H: every python3 call is isolated (-I): an inherited PYTHONPATH/PYTHONHOME/PYTHONSTARTUP or user-site file cannot run
# code in the checker or change its result. preflight.py itself refuses a non-isolated invocation (INVOCATION_NOT_ISOLATED).
here="$(cd "$(dirname "$0")/.." && pwd)"
target="${1:?give a check folder (created when absent, reused when present)}"
old=""
if [ "${2:-}" = "--old" ]; then old="${3:?give the previous candidate folder}"; fi
mkdir -p "$target"
target="$(cd "$target" && pwd)"
# R03-22: a result from an earlier run never survives this one: until every check below has passed, the result file says FAIL
# (an early exit at preflight, install or recovery leaves this record, never an earlier PASS)
printf '{"schema": "yuclaw.mac-check/1", "automated_result": "FAIL", "reason": "RUN_NOT_COMPLETED", "note": "written at the start of a run; replaced only when every automated check has run"}\n' > "$target/MAC_CHECK_RESULT.json"
rm -f "$target/preflight.json" "$target/preflight_installed.json" "$target/recovery.json" "$target/preflight_old_candidate.json" "$target/preflight_old_installed.json" "$target/old_identity.json"
fail() {  # a typed refusal; recovery never runs after one. $2 (optional): what the user can do
  python3 -I - "$target" "$1" "${2:-}" <<'PYBLOCK'
import json, pathlib, sys
t = pathlib.Path(sys.argv[1]); d = {"schema": "yuclaw.mac-check/1", "automated_result": "FAIL", "reason": sys.argv[2], "recovery": "NOT_RUN"}
if sys.argv[3]: d["what_to_do"] = sys.argv[3]
(t / "MAC_CHECK_RESULT.json").write_text(json.dumps(d, indent=1) + "\n")
PYBLOCK
  echo "$1: see $target" >&2; [ -z "${2:-}" ] || echo "$2" >&2; exit 2
}
has_entries() {  # R03-24S2: either detector counts an entry: `ls -Aq` (glob-state independent) or an existence test over every name
  [ -z "$(ls -Aq "$1" 2>/dev/null)" ] || return 0
  set +f
  for entry in "$1"/* "$1"/.[!.]* "$1"/..?*; do
    if [ -e "$entry" ] || [ -L "$entry" ]; then return 0; fi
  done
  return 1
}
env_state() {  # R03-24S: classify an environment folder from the file system alone; nothing in it is started
  if [ -L "$1" ]; then echo PATH_IS_A_LINK
  elif [ ! -e "$1" ]; then echo ABSENT
  elif [ ! -d "$1" ]; then echo PATH_NOT_A_DIRECTORY
  elif ! ls -A "$1" > /dev/null 2>&1 || [ ! -x "$1" ]; then echo UNREADABLE
  elif ! has_entries "$1"; then echo EMPTY
  elif [ -f "$1/bin/python" ] && [ -x "$1/bin/python" ]; then echo PRESENT
  else echo EXISTS_WITHOUT_RUNNABLE_INTERPRETER; fi
}
remove_hint() {  # $1 = environment folder
  echo "This check does not remove or change $1. Check that it holds nothing you need, remove it yourself (for a link, remove only the link), then run this check again: a new environment is installed from this candidate."
}
if [ -n "$old" ]; then old="$(cd "$old" && pwd)" || fail OLD_CANDIDATE_FOLDER_MISSING; fi
python3 -I "$here/mac_handoff/preflight.py" --candidate "$here" --json "$target/preflight.json" > /dev/null || { echo "preflight BLOCKED: see $target/preflight.json" >&2; exit 2; }
state="$(env_state "$target/venv")"
case "$state" in
  ABSENT|EMPTY) "$here/install.sh" "$target/venv" > "$target/install.log" 2>&1 || fail INSTALL_FAILED "The installation into $target/venv (created by this run) did not complete; see $target/install.log. $(remove_hint "$target/venv")" ;;
  PRESENT) ;;
  *) fail "VENV_$state" "Nothing in $target/venv was started. $(remove_hint "$target/venv")" ;;
esac
python3 -I "$here/mac_handoff/preflight.py" --candidate "$here" --venv "$target/venv" --json "$target/preflight_installed.json" > /dev/null || fail INSTALLED_PREFLIGHT_BLOCKED "The environment $target/venv did not verify; see $target/preflight_installed.json. $(remove_hint "$target/venv")"
if [ -n "$old" ]; then
  # Use this checker and isolated interpreter calls, never a historical install.sh.
  # Check a reused old environment too, before recovery is allowed to execute it.
  python3 -I "$here/mac_handoff/preflight.py" --candidate "$old" --json "$target/preflight_old_candidate.json" > /dev/null || fail OLD_CANDIDATE_PREFLIGHT_BLOCKED
  # R03-24: the old folder's own records are not an identity anchor; its wheel and pinned runtime must be an exact reference runtime
  python3 -I - "$here/mac_handoff/ROLLBACK_REFERENCES.json" "$target/preflight_old_candidate.json" "$target/old_identity.json" <<'PYBLOCK' || fail OLD_RUNTIME_NOT_A_KNOWN_REFERENCE
import json, pathlib, sys
refs = json.loads(pathlib.Path(sys.argv[1]).read_text())["references"]; pf = json.loads(pathlib.Path(sys.argv[2]).read_text())
seen = {"wheel_sha256": pf["wheel"]["sha256"], "pins": {p["package"]: p["sha256_pinned"] for p in pf["minimal_workflow_runtime"]["pins"]}}
match = [r["candidate"] for r in refs if r["wheel_sha256"] == seen["wheel_sha256"] and r["pins"] == seen["pins"]]
out = {"schema": "yuclaw.mac-check.old-identity/1", "observed": seen, "state": "MATCHES_REFERENCE" if match else "NOT_A_KNOWN_REFERENCE", "reference": match[0] if match else None,
       "references": [r["candidate"] for r in refs]}
pathlib.Path(sys.argv[3]).write_text(json.dumps(out, indent=1) + "\n"); sys.exit(0 if match else 1)
PYBLOCK
  state="$(env_state "$target/old_venv")"
  case "$state" in ABSENT|EMPTY|PRESENT) ;; *) fail "OLD_VENV_$state" "Nothing in $target/old_venv was started. $(remove_hint "$target/old_venv")" ;; esac
  if [ "$state" != PRESENT ]; then
    python3 -I -m venv "$target/old_venv"
    if "$target/old_venv/bin/python" -I -c "import importlib.metadata as m, sys; sys.exit(0 if any(str(d.metadata['Name'] or '').lower() == 'setuptools' for d in m.distributions()) else 1)"; then
      "$target/old_venv/bin/python" -I -m pip uninstall --yes --quiet setuptools
    fi
    # Resolve the target before changing directory: lockfile paths are relative to OLD.
    old_python="$(cd "$target/old_venv/bin" && pwd)/python"
    (cd "$old" && "$old_python" -I -m pip install --no-deps --no-index --require-hashes --quiet -r pins/runtime.lock &&
      "$old_python" -I -m pip install --no-deps --no-index --quiet wheel/yuclaw-9.1.0-py3-none-any.whl) > "$target/install_old.log" 2>&1
  fi
  python3 -I "$here/mac_handoff/preflight.py" --candidate "$old" --venv "$target/old_venv" --json "$target/preflight_old_installed.json" > /dev/null || fail OLD_INSTALLED_PREFLIGHT_BLOCKED "The environment $target/old_venv did not verify; see $target/preflight_old_installed.json. $(remove_hint "$target/old_venv")"
  old_target="$(python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1]))["reference"].split("_")[0])' "$target/old_identity.json")"
  python3 -I "$here/mac_handoff/recovery_check.py" --py "$target/venv/bin/python" --work "$target/work" --old-py "$target/old_venv/bin/python" --old-target "$old_target" --out "$target/recovery.json" > /dev/null
else
  python3 -I "$here/mac_handoff/recovery_check.py" --py "$target/venv/bin/python" --work "$target/work" --out "$target/recovery.json" > /dev/null
fi
grep -q "^def rollback_b" "$here/mac_handoff/recovery_check.py" && helper_b=1 || helper_b=0     # R03-41 (dev suite on f95ed4c9): operation B is gated only when this candidate's own recovery helper implements it
python3 -I - "$target" "$helper_b" <<'PY'
import json, pathlib, platform, sys
t = pathlib.Path(sys.argv[1]); r = json.loads((t / "recovery.json").read_text()); s = r["steps"]; pf = json.loads((t / "preflight_installed.json").read_text())
oid = json.loads((t / "old_identity.json").read_text()) if (t / "old_identity.json").exists() else None
opf = json.loads((t / "preflight_old_installed.json").read_text()) if (t / "preflight_old_installed.json").exists() else None
def served(x):
    return isinstance(x, dict) and set(x) == {"en", "fr"} and all(
        v.get("project") == 200 and v.get("plan_page") == 200 and all(v.get(k) is True for k in
        ("ids_shown", "pending_request_shown", "plan_label_shown", "draft_label_shown")) for v in x.values())
ok = {
  "installed_from_wheel": bool((s.get("installed") or {}).get("imports_from_installed_wheel")),
  "installed_bytes_match": pf.get("venv", {}).get("state") == "MATCHES_WHEEL_BYTES",
  "installed_interpreter_start_verified": (pf.get("venv", {}).get("interpreter_start") or {}).get("state") == "INTERPRETER_START_VERIFIED",
  "preflight_minimal_runtime": pf.get("result") == "MINIMAL_RUNTIME_INSTALLABLE_OFFLINE",
  "served_en_fr_before_restart": served(s.get("served_1")),
  "served_en_fr_after_restart": served(s.get("served_2")),
  "port_conflict_typed": "PORT_IN_USE" in (s.get("port_conflict") or {}).get("stderr", ""),
  "first_server_untouched": s.get("port_conflict", {}).get("first_still_serving") is True,
  "workspace_bytes_preserved": s.get("reopen", {}).get("workspace_bytes_identical_across_start_get_stop_restart") is True,
  "reopen_records_identical": (s.get("reopen") or {}).get("records_identical") is True,
  "reinit_refused": (s.get("reinit_refused") or {}).get("rc") == 1,
  "replay_reproduced": ((s.get("replay_new_runtime") or {}).get("summary") or {}).get("plans") == "REPRODUCED",
  "corrupt_package_refused": all(((s.get(k) or {}).get("summary") or {}).get("integrity") == "REFUSED" for k in ("replay_edit_plans", "replay_drop_plans", "replay_unknown_semantic")),
  "older_runtime_refuses_semantics_3": all(((o.get("replay_new_package") or {}).get("integrity_code") == "PACKAGE_SCHEMA_UNSUPPORTED") and o.get("copy_unchanged_by_old_runtime") is True for o in s.get("old_runtimes") or []) if ((r.get("steps") or {}).get("workspace") or {}).get("seeded", {}).get("action_plan", {}).get("state") == "SEEDED" and s.get("old_runtimes") else True,
}
if s.get("old_runtimes") or oid is not None:
    ok["old_runtime_is_a_reference_runtime"] = (oid or {}).get("state") == "MATCHES_REFERENCE"
    # R03-41 wa: opening the newer workspace with the old runtime (operation B) is predicted by the new runtime's rollback-check, and the old
    # runtime's own reading of every calendar on a copy matches that prediction. A PASS here does NOT make operation B safe: see rollback_operation_b.
    if sys.argv[2] == "1":                                       # an older candidate's helper (before R03-41) records no operation B: stated below, not passed
        ok["rollback_b_prediction_matches_old_runtime"] = bool(s.get("old_runtimes")) and all(((o.get("rollback_b") or {}).get("prediction_equals_observation") is True and (o.get("rollback_b") or {}).get("copy_unchanged") is True) for o in s.get("old_runtimes") or [])
    ok["old_installed_bytes_match"] = ((opf or {}).get("venv") or {}).get("state") == "MATCHES_WHEEL_BYTES" and (((opf or {}).get("venv") or {}).get("interpreter_start") or {}).get("state") == "INTERPRETER_START_VERIFIED"
res = {"schema": "yuclaw.mac-check/1", "platform": platform.platform(), "candidate_wheel_sha256": (pf.get("wheel") or {}).get("sha256"),
       "old_runtime": {"reference": oid.get("reference"), **oid["observed"]} if oid else None, "network_during_replay": (s.get("network") or {}).get("state"), "automated": ok,
       "rollback_operation_b": [{k: (o.get("rollback_b") or {}).get(k) for k in ("target", "verdict", "predicted_calendars", "other_predicted")} for o in s.get("old_runtimes") or []],
       "rollback_operation_b_assessed": (sys.argv[2] == "1" and bool(s.get("old_runtimes")) and all("prediction_equals_observation" in (o.get("rollback_b") or {}) for o in s.get("old_runtimes") or []))   # IR41-S3-01, -S4-05
                                        or ("NOT ASSESSED: no older runtime ran operation B (run with --old <R03-21F folder>); this result says nothing about operation B" if sys.argv[2] == "1" else
                                            "NOT ASSESSED: this candidate's recovery_check.py predates R03-41 (no operation B check); its result says nothing about operation B"),
       "rollback_supported": "A only: restore the older runtime together with the workspace snapshot taken before the upgrade; never open the newer workspace with it when rollback_operation_b is UNSAFE",
       "automated_result": "PASS" if all(ok.values()) else "FAIL",
       "not_run_by_this_script": ["genuine Excel native save of an exported funding workbook (see MAC_HANDOFF_R03_21.md)", "EN/FR browser journey on the Mac by hand or with an approved automation path",
                                  "Gatekeeper/quarantine behaviour of a copied candidate folder",
                                  "rollback operation A on the Mac (older runtime restored with a pre-upgrade workspace snapshot): by hand, ROLLBACK_PROCEDURE section A"],
       "data": "fictional practice workspace only; no personal file is read"}
(t / "MAC_CHECK_RESULT.json").write_text(json.dumps(res, indent=1) + "\n"); print(json.dumps(res, indent=1))
sys.exit(0 if all(ok.values()) else 1)
PY
