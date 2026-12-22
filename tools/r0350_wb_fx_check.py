"""R03-50 wb (worker, Claude; developer evidence, not independent): checker for the FX-export native handoff (NEXT.md step 3).

Reads returned workbooks (saved by a person in Microsoft Excel, or made by software and labelled SOFTWARE_STAND_IN), runs each one
through the build's own funding-workbook return route (wbfund.inspect, then wbfund.save for a proposed draft) on a fresh COPY of the
bundle's fictional workspace, and compares with EXPECTED.json written before any return existed. The bundle is never changed.

Outcome per action (one of OUTCOMES):
  NOT_RETURNED      no file with the action's return name in RETURNED_DIR
  NOT_RECALCULATED  the action needs a recalculation and the file carries no cached formula result (a file never opened and saved, or
                    saved by software that does not calculate); also a file byte-identical to the shipped specimen
  AS_EXPECTED       YUCLAW's answer and, where required, the workbook's own cached result match EXPECTED.json
  DIFFERENT         anything else (the differences are listed)
The checker cannot tell which application saved a file: docProps/app.xml is self-declared and is reported as such. A person's Excel
observation is recorded separately in RESULT_TEMPLATE.json (excel_observation), never by this checker.

usage: <python that imports the build> -I r0350_wb_fx_check.py BUNDLE_DIR RETURNED_DIR OUT.json [--label SOFTWARE_STAND_IN|NATIVE_EXCEL_AS_STATED]"""
import hashlib
import json
import pathlib
import re
import shutil
import sys
import tempfile
import zipfile
from fractions import Fraction as F

OUTCOMES = ("AS_EXPECTED", "DIFFERENT", "NOT_RECALCULATED", "NOT_RETURNED")
sha = lambda b: hashlib.sha256(b).hexdigest()  # noqa: E731


class Desk:
    def __init__(self, root):
        self.root = pathlib.Path(root); self.meta = {}


def snap(root):
    root = pathlib.Path(root); return {str(p.relative_to(root)): sha(p.read_bytes()) for p in sorted(root.rglob("*")) if p.is_file()}


def declared_application(data: bytes):
    try:
        x = zipfile.ZipFile(__import__("io").BytesIO(data)).read("docProps/app.xml").decode("utf-8", "replace")
        m = re.search(r"<Application>([^<]*)</Application>", x); v = re.search(r"<AppVersion>([^<]*)</AppVersion>", x)
        return {"application": m and m.group(1), "app_version": v and v.group(1), "note": "self-declared by the file; not proof of the application"}
    except Exception as exc:                                                    # noqa: BLE001
        return {"application": None, "note": f"unreadable ({type(exc).__name__})"}


def run_one(bundle: pathlib.Path, exp: dict, act: dict, data: bytes, name: str, tmp: pathlib.Path) -> dict:
    from v9.delta import research as R, wbfund as WB
    from v9.delta.contracts import DeltaRefusal
    ws = pathlib.Path(tempfile.mkdtemp(dir=tmp)) / "workspace"; shutil.copytree(bundle / "workspace", ws); d = Desk(ws)
    pid = exp["workspace"]["project"]; drafts = lambda: len(R.ResearchStore(d.root).records("FUNDING_PLAN"))   # noqa: E731
    before, n0 = snap(ws), drafts()
    got = {"drafts_before": n0}
    try:
        ins = WB.inspect(d, data, name, project=pid)
    except DeltaRefusal as exc:
        return {"state": "REFUSED_BEFORE_INSPECTION", "codes": [exc.code], "detail": str(exc)[:300], "drafts_created": drafts() - n0, "workspace_files_changed": sum(1 for k in set(before) | set(snap(ws)) if before.get(k) != snap(ws).get(k))}
    probs = ins.get("problems", []) + ins.get("refusals", [])
    got.update({"state": ins["state"], "codes": [p["code"] for p in probs], "named_cells": sorted(set(re.findall(r"\b(?:Inputs|FX|Result)![A-Z]+\d+", " ".join(p.get("detail", "") for p in probs if p["code"] == "WB_FX_OR_CURRENCY_CHANGED")))),
                "edits": [[e["cell"], e["new"]] for e in ins.get("edits", [])], "cached_result": (ins.get("application_caches") or {}).get("Result!B1"), "cache_check": ins.get("cache_check")})
    if ins["state"] == "PREVIEW":
        new = ins["result"]["new"]; old = ins["result"]["old"]
        got.update({"new_states": new["states"], "new_claim": new["claim"], "new_arithmetic": new["arithmetic"], "old_states": old["states"], "old_unpaid_total": old["unpaid_total"],
                    "child_pool": {k: ins["child_body"]["opening"]["pools"][0].get(k) for k in ("key", "amount", "currency", "unit")}})
        WB.save(d, ins, ins["preview_id"], project=pid, data=data)
        got["drafts_created"] = drafts() - n0
        try:                                                                    # the same file again: no second draft
            again = WB.inspect(d, data, name, project=pid); got["repeat_state"] = again["state"]
            if again["state"] == "PREVIEW":
                WB.save(d, again, again["preview_id"], project=pid, data=data)
        except DeltaRefusal as exc:
            got["repeat_state"] = f"REFUSED:{exc.code}"
        got["drafts_after_repeat"] = drafts() - n0
    else:
        after = snap(ws); got["drafts_created"] = drafts() - n0; got["workspace_files_changed"] = sum(1 for k in set(before) | set(after) if before.get(k) != after.get(k))
    return got


def compare(want: dict, got: dict) -> list:
    diff = []
    for k, v in want.items():
        g = got.get(k)
        if k in ("new_arithmetic", "old_unpaid_total", "cached_result"):
            ok = g is not None and F(str(g)) == F(str(v))
        elif k == "codes_include":
            ok = all(c in (got.get("codes") or []) for c in v); k = "codes"
        elif k == "first_code":
            ok = bool(got.get("codes")) and got["codes"][0] == v; k = "codes"
        else:
            ok = g == v
        if not ok:
            diff.append({"field": k, "expected": v, "got": got.get(k)})
    return diff


def check(bundle, returned, out, label="AS_SUPPLIED (the checker cannot tell which application saved a file)") -> dict:
    bundle, returned = pathlib.Path(bundle), pathlib.Path(returned)
    exp = json.loads((bundle / "EXPECTED.json").read_text())
    import v9.delta as V
    res = {"schema": "r0350-wb-fx-return-check/1", "label": label, "checker": "Claude worker wb (R03-50), developer evidence; not independent, not native",
           "build_under_check": {"python": sys.executable, "v9_delta": str(pathlib.Path(V.__file__).parent)}, "bundle_build": exp.get("build"), "results": []}
    with tempfile.TemporaryDirectory() as t:
        for act in exp["actions"]:
            f = returned / act["return_file"]; r = {"id": act["id"], "return_file": act["return_file"]}
            if not f.is_file():
                res["results"].append(r | {"outcome": "NOT_RETURNED"}); continue
            data = f.read_bytes(); spec = (bundle / "specimens" / act["specimen"]).read_bytes()
            r.update({"sha256": sha(data), "unchanged_from_specimen": data == spec, "declared_application": declared_application(data)})
            try:
                got = run_one(bundle, exp, act, data, act["return_file"], pathlib.Path(t))
            except Exception as exc:                                             # noqa: BLE001 — an unreadable return is DIFFERENT, never a crash
                res["results"].append(r | {"outcome": "DIFFERENT", "error": f"{type(exc).__name__}: {str(exc)[:300]}"}); continue
            want = dict(act["expected_yuclaw"]); recalc_needed = act.get("require_recalculation", False)
            if recalc_needed:
                want["cached_result"] = act["expected_workbook_cache"]["Result!B1"]
            diff = compare(want, got); core = [x for x in diff if x["field"] != "cached_result"]
            if recalc_needed and r["unchanged_from_specimen"]:
                outcome = "NOT_RECALCULATED"                                     # never opened and saved: whatever it contains
            elif core:
                outcome = "DIFFERENT"                                            # a DIFFERENT answer stays DIFFERENT
            elif recalc_needed and got.get("cached_result") is None:
                outcome = "NOT_RECALCULATED"
            else:
                outcome = "DIFFERENT" if diff else "AS_EXPECTED"
            res["results"].append(r | {"outcome": outcome, "original_criterion": "DIFFERENT" if core else "AS_EXPECTED", "differences": diff, "got": got})
    res["counts"] = {o: sum(1 for x in res["results"] if x["outcome"] == o) for o in OUTCOMES}
    pathlib.Path(out).write_text(json.dumps(res, indent=1, ensure_ascii=False, sort_keys=True) + "\n")
    return res


def main(argv):
    label = None
    if "--label" in argv:
        i = argv.index("--label"); label = argv[i + 1]; del argv[i:i + 2]
    if len(argv) != 3:
        print(__doc__); return 2
    r = check(*argv, **({"label": label} if label else {}))
    print(json.dumps(r["counts"])); return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
