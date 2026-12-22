"""R03-52 xw (worker, Claude; developer evidence, not independent): checker for the R03-52 FX native handoff (r0352_wb_fx_handoff.py).

Run with the python of the BUILD the bundle is bound to (-I). It first proves that build: the installed v9 tree digest must equal the
bundle's BUILD_IDENTITY.json; otherwise every action is WRONG_BUILD and nothing is checked (exit 3). Then each returned workbook goes through
the build's own funding-workbook return route (wbfund.inspect; wbfund.save for a proposed draft; the same file again) on a fresh COPY of the
bundle's fictional workspace, and is compared with EXPECTED.json (written before any return existed). The bundle is never changed.

Per action it records separately: the returned file's sha256 and self-declared application (not proof), whether it is byte-identical to the
specimen, the workbook's own cached Result!B1 and FX!L11 (from the file; never trusted by YUCLAW), YUCLAW's state and answer, the draft
count, the draft count after the same file is returned again, and the workspace files changed.
Outcome: NOT_RETURNED | NOT_RECALCULATED (a recalculation is required and the file has no cached result, or is the unchanged specimen) |
AS_EXPECTED | DIFFERENT (the differences are listed) | DUPLICATE (two returned files for one action, e.g. "X.xlsx" and "X (1).xlsx", or
the same bytes returned for two actions: the intended copy cannot be told, nothing is checked) | WRONG_BUILD.
R03-52: Result!B1 is expected as the nearest double of an exact value ("nearest_double"); the automated-only French threshold parity
actions are checked too; every run proves the bundle (workspace and specimens) is byte-identical before and after (no-write assertions).

usage: <build python> -I r0352_wb_fx_check.py BUNDLE_DIR RETURNED_DIR OUT.json [--label SOFTWARE_STAND_IN|LIBREOFFICE_STAND_IN|NATIVE_EXCEL_AS_STATED]"""
import hashlib
import io
import json
import pathlib
import re
import shutil
import sys
import tempfile
import zipfile
from fractions import Fraction as F

OUTCOMES = ("AS_EXPECTED", "DIFFERENT", "NOT_RECALCULATED", "NOT_RETURNED", "DUPLICATE", "WRONG_BUILD")
sha = lambda b: hashlib.sha256(b).hexdigest()  # noqa: E731


class Desk:
    def __init__(self, root):
        self.root = pathlib.Path(root); self.meta = {}


def tree_digest(root: pathlib.Path) -> str:
    h = hashlib.sha256()
    for p in sorted(x for x in root.rglob("*") if x.is_file() and "__pycache__" not in x.parts):
        h.update(p.relative_to(root).as_posix().encode() + b"\0" + sha(p.read_bytes()).encode() + b"\n")
    return h.hexdigest()


def snap(root):
    root = pathlib.Path(root); return {str(p.relative_to(root)): sha(p.read_bytes()) for p in sorted(root.rglob("*")) if p.is_file()}


def declared_application(data: bytes):
    try:
        x = zipfile.ZipFile(io.BytesIO(data)).read("docProps/app.xml").decode("utf-8", "replace")
        m = re.search(r"<Application>([^<]*)</Application>", x); v = re.search(r"<AppVersion>([^<]*)</AppVersion>", x)
        return {"application": m and m.group(1), "app_version": v and v.group(1), "note": "self-declared by the file; not proof of the application"}
    except Exception as exc:                                                    # noqa: BLE001
        return {"application": None, "note": f"unreadable ({type(exc).__name__})"}


def cached(data: bytes, refs=("Result!B1", "FX!L11")) -> dict:
    """The cached values stored in the file for formula cells (read by the build's protected reader); None when absent."""
    from v9.delta import wbfund as WB
    try:
        cs = WB._part(WB._isolated(data, ("cells",)), "cells")
    except Exception:                                                           # noqa: BLE001
        return {r: None for r in refs}
    return {r: ((cs.get(r) or {}).get("v") if (cs.get(r) or {}).get("f") else None) for r in refs}


def run_one(bundle: pathlib.Path, exp: dict, data: bytes, name: str, tmp: pathlib.Path) -> dict:
    from v9.delta import research as R, wbfund as WB
    from v9.delta.contracts import DeltaRefusal
    ws = pathlib.Path(tempfile.mkdtemp(dir=tmp)) / "workspace"; shutil.copytree(bundle / "workspace", ws); d = Desk(ws)
    pid = exp["workspace"]["project"]; drafts = lambda: len(R.ResearchStore(d.root).records("FUNDING_PLAN"))   # noqa: E731
    before, n0 = snap(ws), drafts(); got = {}
    changed = lambda: sum(1 for k in set(before) | set(snap(ws)) if before.get(k) != snap(ws).get(k))   # noqa: E731
    try:
        ins = WB.inspect(d, data, name, project=pid)
    except DeltaRefusal as exc:
        return {"state": "REFUSED_BEFORE_INSPECTION", "codes": [exc.code], "detail": str(exc)[:300], "drafts_created": drafts() - n0, "workspace_files_changed": changed()}
    probs = ins.get("problems", []) + ins.get("refusals", [])
    got.update({"state": ins["state"], "codes": [p["code"] for p in probs],
                "named_cells": sorted(set(re.findall(r"\b(?:Inputs|FX|Result)![A-Z]+\d+", " ".join(p.get("detail", "") for p in probs if p["code"] == "WB_FX_OR_CURRENCY_CHANGED")))),
                "edits": [[e["cell"], e["new"]] for e in ins.get("edits", [])], "cache_check": ins.get("cache_check")})
    if ins["state"] == "PREVIEW":
        new = ins["result"]["new"]; old = ins["result"]["old"]
        got.update({"new_states": new["states"], "new_arithmetic": new["arithmetic"], "new_unpaid_total": new["unpaid_total"], "old_states": old["states"], "old_unpaid_total": old["unpaid_total"],
                    "child_pool": {k: ins["child_body"]["opening"]["pools"][0].get(k) for k in ("key", "amount", "currency", "unit")}})
        WB.save(d, ins, ins["preview_id"], project=pid, data=data)
        got["drafts_created"] = drafts() - n0
        try:
            again = WB.inspect(d, data, name, project=pid); got["repeat_state"] = again["state"]
            if again["state"] == "PREVIEW":
                got["repeat_save"] = WB.save(d, again, again["preview_id"], project=pid, data=data)["state"]
        except DeltaRefusal as exc:
            got["repeat_state"] = f"REFUSED:{exc.code}"
        got["drafts_after_repeat"] = drafts() - n0
    else:
        got["drafts_created"] = drafts() - n0
    got["workspace_files_changed"] = changed()
    return got


def _num_ok(want: dict, v) -> bool:
    if v is None:
        return False
    try:
        g = F(str(v))
    except (ValueError, ZeroDivisionError):
        return False
    if want.get("nearest_double"):
        return float(g) == float(F(want["exact"])) and (g > 0) - (g < 0) == want["sign"]
    if "exact" in want:
        return g == F(want["exact"])
    return abs(g - F(want["approx"])) <= F(want["tolerance"]) and (g > 0) - (g < 0) == want["sign"]


def compare(want: dict, got: dict) -> list:
    diff = []
    for k, v in want.items():
        g = got.get(k)
        if k in ("new_arithmetic", "old_unpaid_total", "new_unpaid_total"):
            ok = g is not None and F(str(g)) == F(str(v))
        elif k == "first_code":
            ok = bool(got.get("codes")) and got["codes"][0] == v
        else:
            ok = g == v
        if not ok:
            diff.append({"field": k, "expected": v, "got": got.get("codes") if k == "first_code" else g})
    return diff


def check(bundle, returned, out, label="AS_SUPPLIED (the checker cannot tell which application saved a file)") -> dict:
    bundle, returned = pathlib.Path(bundle), pathlib.Path(returned)
    exp = json.loads((bundle / "EXPECTED.json").read_text()); ident = json.loads((bundle / "BUILD_IDENTITY.json").read_text())
    import v9
    here = pathlib.Path(v9.__file__).resolve().parent; digest = tree_digest(here)
    res = {"schema": "r0352-wb-fx-return-check/1", "label": label, "checker": "Claude worker xw (R03-52), developer evidence; not independent, not native",
           "build_under_check": {"python": sys.executable, "v9_package": str(here), "v9_tree_sha256": digest}, "bundle_binding": {k: ident.get(k) for k in ("wheel", "wheel_sha256")},
           "bundle_v9_tree_sha256": ident["probe"]["v9_tree_sha256"], "results": []}
    acts = exp["actions"] + exp.get("automated_parity", [])
    present = sorted(p.name for p in returned.iterdir() if p.is_file()) if returned.is_dir() else []
    wanted = {a["return_file"] for a in acts}; extra = [n for n in present if n not in wanted]; dup = {}
    for a in acts:
        stem = a["return_file"][:-5]
        dup[a["id"]] = [n for n in extra if n.startswith(stem) and not any(n.startswith(b["return_file"][:-5]) and len(b["return_file"]) > len(a["return_file"]) for b in acts)]
    by_hash = {}
    for a in acts:
        f = returned / a["return_file"]
        if f.is_file():
            by_hash.setdefault(sha(f.read_bytes()), []).append(a["id"])
    for ids in by_hash.values():
        if len(ids) > 1:
            for i in ids:
                dup[i] = dup.get(i, []) + [f"same bytes as {j}" for j in ids if j != i]
    res["returned_files_present"] = present; res["unexpected_files"] = extra
    bundle_before = snap(bundle)
    if digest != ident["probe"]["v9_tree_sha256"]:
        res["results"] = [{"id": a["id"], "outcome": "WRONG_BUILD"} for a in acts]
    else:
        with tempfile.TemporaryDirectory() as t:
            for act in acts:
                f = returned / act["return_file"]; r = {"id": act["id"], "return_file": act["return_file"]}
                if act.get("automated_only"):
                    r["automated_only"] = True
                if dup.get(act["id"]):
                    res["results"].append(r | {"outcome": "DUPLICATE", "duplicates": dup[act["id"]]}); continue
                if not f.is_file():
                    res["results"].append(r | {"outcome": "NOT_RETURNED"}); continue
                data = f.read_bytes(); spec = (bundle / "specimens" / act["specimen"]).read_bytes()
                r.update({"sha256": sha(data), "unchanged_from_specimen": data == spec, "declared_application": declared_application(data), "workbook_cached": cached(data)})
                try:
                    got = run_one(bundle, exp, data, act["return_file"], pathlib.Path(t))
                except Exception as exc:                                         # noqa: BLE001 - an unreadable return is DIFFERENT, never a crash
                    res["results"].append(r | {"outcome": "DIFFERENT", "error": f"{type(exc).__name__}: {str(exc)[:300]}"}); continue
                diff = compare(act["expected_yuclaw"], got); wdiff = []
                if act.get("require_recalculation"):
                    for ref, want in act["expected_workbook_after_calculation"].items():
                        if not _num_ok(want, r["workbook_cached"].get(ref)):
                            wdiff.append({"field": f"workbook {ref}", "expected": want, "got": r["workbook_cached"].get(ref)})
                no_cache = act.get("require_recalculation") and all(v is None for v in r["workbook_cached"].values())
                if act.get("require_recalculation") and r["unchanged_from_specimen"]:
                    outcome = "NOT_RECALCULATED"
                elif diff:
                    outcome = "DIFFERENT"
                elif no_cache:
                    outcome = "NOT_RECALCULATED"
                else:
                    outcome = "DIFFERENT" if wdiff else "AS_EXPECTED"
                res["results"].append(r | {"outcome": outcome, "differences": diff + wdiff, "got": got})
    res["no_write"] = {"bundle_unchanged": snap(bundle) == bundle_before, "returned_dir_read_only_here": True}
    if not res["no_write"]["bundle_unchanged"]:
        for x in res["results"]:
            x["outcome"] = "DIFFERENT"; x.setdefault("differences", []).append({"field": "no_write", "expected": "bundle unchanged", "got": "bundle changed"})
    res["counts"] = {o: sum(1 for x in res["results"] if x["outcome"] == o) for o in OUTCOMES}
    pathlib.Path(out).write_text(json.dumps(res, indent=1, ensure_ascii=False, sort_keys=True, default=str) + "\n")
    return res


def main(argv):
    label = None
    if "--label" in argv:
        i = argv.index("--label"); label = argv[i + 1]; del argv[i:i + 2]
    if len(argv) != 3:
        print(__doc__); return 2
    r = check(*argv, **({"label": label} if label else {}))
    print(json.dumps(r["counts"]))
    return 3 if r["counts"]["WRONG_BUILD"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
