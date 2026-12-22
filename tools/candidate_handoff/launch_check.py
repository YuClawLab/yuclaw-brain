#!/usr/bin/env python3
"""R03-23 launch/recovery guard (standard library only; run with python3 -I). Before a workspace is opened with a chosen runtime,
compare what the workspace REQUIRES with what that runtime IMPLEMENTS, and refuse an incompatible (usually older) runtime with a
readable reason and a usable recovery route. Reads the workspace; never writes to it; never migrates or strips anything.

  python3 -I launch_check.py --workspace DIR --python RUNTIME_PYTHON [--lang en|fr] [--json OUT.json] [--start [--port N]]

Workspace requirements: every funding plan's semantics (desk/review/research.jsonl, read-only) and a research-preparation status
(desk/ISOLATED_WORKSPACE.json). Runtime capabilities: the package reader's implemented semantics, asked of RUNTIME_PYTHON in a
separate isolated process (-I) run from an empty temporary directory, so the runtime never sees the workspace during the check.
--start: only when COMPATIBLE, replace this process with `RUNTIME_PYTHON -I -m v9.delta start DIR` (loopback, as documented).
Exit: 0 compatible, 3 refused as incompatible, 2 unusable input."""
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import tempfile

MSG = {
    "en": {"ok": "This runtime implements everything this workspace uses.",
           "refused": "This runtime cannot open this workspace: it does not implement {missing}. Nothing was opened or written.",
           "route": "Open the workspace with a runtime that implements it (this candidate or a later one): {cmd}. An older runtime can only open an older-compatible COPY of a workspace; nothing is migrated backwards."},
    "fr": {"ok": "Cet environnement d'exécution prend en charge tout ce que cet espace de travail utilise.",
           "refused": "Cet environnement d'exécution ne peut pas ouvrir cet espace de travail : il ne prend pas en charge {missing}. Rien n'a été ouvert ni écrit.",
           "route": "Ouvrez l'espace de travail avec un environnement qui le prend en charge (ce candidat ou un plus récent) : {cmd}. Un environnement plus ancien n'ouvre qu'une COPIE compatible d'un espace plus ancien ; rien n'est migré à rebours."},
}
WHAT = {"yuclaw.fplan-semantics/3": ("financing-action amounts that are cited values (R03-22 and later)", "montants d'opérations de financement égaux à une valeur citée (R03-22 et suivants)"),
        "yuclaw.fplan-semantics/2": ("funding plans semantics/2 (R03-16 and later)", "plans de financement, sémantique 2 (R03-16 et suivants)"),
        "yuclaw.research-preparation/1": ("the research-preparation status (R03-23 and later)", "le statut de préparation de recherche (R03-23 et suivants)")}
PROBE = ("import json\n"
         "out = {}\n"
         "try:\n"
         "    from v9.delta import ppackage as PP\n"
         "    out['package_semantics'] = sorted(PP.SEMANTICS_IMPLEMENTED)\n"
         "except Exception as exc:\n"
         "    out['error'] = type(exc).__name__ + ': ' + str(exc)[:200]\n"
         "try:\n"
         "    import importlib.metadata as m\n"
         "    out['version'] = m.version('yuclaw')\n"
         "except Exception:\n"
         "    out['version'] = None\n"
         "print(json.dumps(out))\n")


def _sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def requirements(ws: pathlib.Path) -> dict:
    desk = ws / "desk"; store = desk / "review" / "research.jsonl"; marker = desk / "ISOLATED_WORKSPACE.json"
    if not (desk / "DESK.json").is_file():
        raise ValueError(f"{ws} has no desk/DESK.json")
    sems, n = set(), 0
    if store.is_file():
        for line in store.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except ValueError:
                continue                                                   # an interrupted last line is the store's own business
            if r.get("kind") == "FUNDING_PLAN":
                n += 1; sems.add((r.get("body") or {}).get("semantics") or "yuclaw.fplan-semantics/1")
    prep = None
    if marker.is_file():
        try:
            prep = (json.loads(marker.read_text(encoding="utf-8")).get("preparation") or {}).get("schema")
        except ValueError:
            raise ValueError(f"{marker.name} cannot be read")
    req = sorted(sems | ({prep} if prep else set()))
    return {"funding_plans": n, "plan_semantics": sorted(sems), "research_preparation": prep, "required": req,
            "store_sha256": _sha(store), "marker_sha256": _sha(marker)}


def capabilities(py: str) -> dict:
    with tempfile.TemporaryDirectory(prefix="yuclaw-launch-check-") as t:
        r = subprocess.run([py, "-I", "-c", PROBE], capture_output=True, text=True, timeout=120, cwd=t, env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"})
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"error": (r.stderr or "no output")[-300:]}


def main(argv):
    def arg(k, d=None):
        return argv[argv.index(k) + 1] if k in argv else d
    lang = "fr" if arg("--lang") == "fr" else "en"; out_json = arg("--json")
    ws, py = arg("--workspace"), arg("--python")
    if not ws or not py or not sys.flags.isolated:
        print("usage: python3 -I launch_check.py --workspace DIR --python RUNTIME_PYTHON [--lang en|fr] [--json OUT] [--start [--port N]]", file=sys.stderr); return 2
    ws = pathlib.Path(ws).expanduser().resolve()
    try:
        req = requirements(ws)
    except ValueError as exc:
        print(str(exc), file=sys.stderr); return 2
    cap = capabilities(py)
    res = {"schema": "yuclaw.launch-check/1", "workspace": str(ws), "runtime_python": py, "runtime_version": cap.get("version"), "requirements": req}
    if "package_semantics" not in cap:
        res.update(state="REFUSED_RUNTIME_UNREADABLE", reason=cap.get("error"))
        rc = 3
    else:
        missing = [s for s in req["required"] if s not in cap["package_semantics"]]
        cmd = f'"<newer runtime python>" -I -m v9.delta start "{ws}"'
        if missing:
            words = ", ".join(f'{WHAT[m][lang == "fr"]} [{m}]' if m in WHAT else m for m in missing)
            res.update(state="REFUSED_INCOMPATIBLE_SEMANTICS", missing=missing, message=MSG[lang]["refused"].format(missing=words), recovery=MSG[lang]["route"].format(cmd=cmd))
            rc = 3
        else:
            res.update(state="COMPATIBLE", message=MSG[lang]["ok"]); rc = 0
    after = requirements(ws)
    res["workspace_unchanged_by_check"] = (after["store_sha256"], after["marker_sha256"]) == (req["store_sha256"], req["marker_sha256"])
    txt = json.dumps(res, indent=1, ensure_ascii=False)
    if out_json:
        pathlib.Path(out_json).write_text(txt + "\n", encoding="utf-8")
    print(txt)
    if rc == 0 and "--start" in argv:
        sys.stdout.flush()
        os.execv(py, [py, "-I", "-m", "v9.delta", "start", str(ws), "--port", arg("--port", "0")])
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
