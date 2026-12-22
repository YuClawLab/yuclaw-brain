#!/usr/bin/env python3
"""R03-52 xp - read a returned MAC_CHECK_R0352.json against the Mac folder it was run from. Standard library only; read-only.

    python3 -I mac_import_r0352.py --folder <Mac folder> --result <MAC_CHECK_R0352.json> --out <NEW json>

Classifies, never upgrades: NATIVE_MAC_RESULT only when the schema matches, the run was on macOS (host.system == Darwin), the result's wheel
digest equals the folder's MAC_FOLDER.json digest, and who_ran_it is filled by a person. Otherwise NOT_NATIVE / WRONG_WHEEL / MALFORMED.
Each automated step and manual step is copied with its status; NOT_RUN stays NOT_RUN. Owner decisions are never filled here."""
import argparse
import json
import os
import pathlib
import sys

STATUSES = {"PASS", "FAIL", "NOT_RUN"}


def classify(folder_meta: dict, res: dict) -> dict:
    if not isinstance(res, dict) or res.get("schema") != "yuclaw.mac-check-r0352/1" or not isinstance(res.get("steps"), dict):
        return {"classification": "MALFORMED", "reason": "not a mac_check_r0352 result"}
    want = ((folder_meta.get("wheel") or {}).get("sha256") or "").lower()
    if (res.get("expect_wheel_sha256") or "").lower() != want or not want:
        return {"classification": "WRONG_WHEEL", "reason": f"result is for {str(res.get('expect_wheel_sha256'))[:12]}…, folder is {want[:12]}…"}
    bad = {k: v.get("status") for k, v in res["steps"].items() if not isinstance(v, dict) or v.get("status") not in STATUSES}
    if bad:
        return {"classification": "MALFORMED", "reason": f"unknown step statuses {bad}"}
    native = (res.get("host") or {}).get("system") == "Darwin" and bool(res.get("who_ran_it")) and res.get("claude_ran_this_on_a_mac") is False
    steps = {k: v.get("status") for k, v in res["steps"].items()}
    manual = {k: (v or {}).get("status", "NOT_RUN") for k, v in (res.get("manual_steps") or {}).items()}
    return {"classification": "NATIVE_MAC_RESULT" if native else "NOT_NATIVE", "automated_result": res.get("automated_result"), "steps": steps,
            "manual_steps": manual, "who_ran_it": res.get("who_ran_it"), "host": res.get("host"),
            "owner_items_touched": {"G2.MAC-LAUNCHER": steps.get("private_session"), "G5.MAC-PDF-DEPENDENCY": steps.get("private_session_pdf"),
                                    "G2.MAC-IMPORT": steps.get("reader_suite")}, "decision": None}


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--folder", required=True); ap.add_argument("--result", required=True); ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    out = pathlib.Path(a.out)
    if os.path.lexists(out):
        print("refused: --out exists", file=sys.stderr); return 2
    try:
        meta = json.loads((pathlib.Path(a.folder) / "MAC_FOLDER.json").read_text(encoding="utf-8"))
        res = json.loads(pathlib.Path(a.result).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        r = {"classification": "MALFORMED", "reason": type(exc).__name__}
    else:
        r = classify(meta, res)
    out.write_text(json.dumps(r, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"classification": r["classification"], "out": str(out)}))
    return 0 if r["classification"] in ("NATIVE_MAC_RESULT", "NOT_NATIVE") else 1


if __name__ == "__main__":
    sys.exit(main())
