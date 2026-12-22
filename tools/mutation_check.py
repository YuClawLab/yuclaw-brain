#!/usr/bin/env python3
"""Seed one defect at a time into a complete, isolated export of a commit and prove that a named test catches it.

Each mutation runs in its own fresh `git archive` export and goes through five recorded steps:

  1. digests: commit, tree, archive, interpreter, packages, harness, target and test files;
  2. baseline: the unmodified focused test collects and passes;
  3. mutation: the pattern occurs exactly once and exactly one tracked file changed, in exactly the intended way;
  4. mutant: the named test fails in its call phase with an assertion about the named behaviour;
  5. revert: the file is restored byte for byte and the same tests pass again.

Outcomes:

  DETECTED      all five steps held.
  NOT_DETECTED  the mutation applied, the tests still ran, and every test passed: the mutation survived.
  INVALID       anything else. A collection, import, syntax, setup or teardown failure, a timeout, a missing or ambiguous
                pattern, a baseline that does not pass, a failure that is not an assertion, an assertion about something else,
                or a revert that does not pass proves nothing about the behaviour and is never counted as a detection.

A nonzero exit status is not evidence. Only the structured per-test results written by the plugin below are read.

Usage: mutation_check.py --repo DIR --commit SHA --spec SPEC.json --evidence DIR [--python EXE] [--timeout SECONDS]
"""
from __future__ import annotations

import argparse
import datetime
import difflib
import functools
import hashlib
import io
import json
import os
import pathlib
import platform
import re
import secrets
import shutil
import subprocess
import sys
import tarfile
import tempfile

SCHEMA = "yuclaw.mutation-check/2"
DETECTED, NOT_DETECTED, INVALID = "DETECTED", "NOT_DETECTED", "INVALID"
PLUGIN_NAME = "yuclaw_mutation_check_plugin"
OUT_ENV, MODULE_ENV = "YUCLAW_MUTATION_CHECK_OUT", "YUCLAW_MUTATION_CHECK_MODULE"

PLUGIN_SOURCE = '''"""Writes structured per-test results: collected ids, collection errors, and each phase with its exception type."""
import json, os, sys

import _pytest.outcomes
import pytest

STATE = {"collected": [], "collect_errors": [], "reports": []}


def _excerpt(report):
    """The failing source line and the error lines of the innermost traceback entry."""
    lr = report.longrepr
    entries = getattr(getattr(lr, "reprtraceback", None), "reprentries", None)
    if not entries:
        return str(lr)[-4000:] if lr is not None else ""
    lines = getattr(entries[-1], "lines", [])
    return "\\n".join(x for x in lines if x.startswith((">", "E")))[-4000:]


def pytest_collection_modifyitems(items):
    STATE["collected"] = [i.nodeid for i in items]


def pytest_collectreport(report):
    if report.failed:
        STATE["collect_errors"].append({"nodeid": report.nodeid, "detail": str(report.longrepr)[-4000:]})


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    e = call.excinfo
    report.mc_exception = None
    if e is not None and not e.errisinstance(pytest.skip.Exception):
        did_not_raise = e.errisinstance(_pytest.outcomes.Failed) and "DID NOT RAISE" in str(e.value)
        report.mc_exception = {"type": e.typename, "assertion": bool(e.errisinstance(AssertionError) or did_not_raise)}


def pytest_runtest_logreport(report):
    STATE["reports"].append({"nodeid": report.nodeid, "phase": report.when, "outcome": report.outcome, "exception": getattr(report, "mc_exception", None), "excerpt": _excerpt(report) if report.failed else ""})


def pytest_sessionfinish(session, exitstatus):
    name = os.environ.get("YUCLAW_MUTATION_CHECK_MODULE")
    module = sys.modules.get(name) if name else None
    STATE.update(exit_status=int(exitstatus), target_module=name, target_module_file=getattr(module, "__file__", None), pytest_version=pytest.__version__, python_version=sys.version)
    tmp = os.environ["YUCLAW_MUTATION_CHECK_OUT"] + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(STATE, f, indent=1, sort_keys=True)
    os.replace(tmp, os.environ["YUCLAW_MUTATION_CHECK_OUT"])
'''


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p) -> str:
    return sha256_bytes(pathlib.Path(p).read_bytes())


def _git(repo, *args) -> bytes:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True).stdout


def export_tree(archive: bytes, dest: pathlib.Path) -> list[str]:
    """Unpack a `git archive` tar into dest and return the tracked regular files."""
    dest.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(archive)) as tf:
        tf.extractall(dest, filter="tar")
        return sorted(m.name for m in tf.getmembers() if m.isfile())


def manifest(root: pathlib.Path, names: list[str]) -> dict:
    """Digest of each tracked file. A missing tracked file is recorded as None rather than dropped."""
    return {n: (sha256_file(root / n) if (root / n).is_file() else None) for n in names}


def dotted(rel: str) -> str:
    p = rel[:-3] if rel.endswith(".py") else rel
    return p[:-9].replace("/", ".") if p.endswith("/__init__") else p.replace("/", ".")


@functools.lru_cache(maxsize=None)
def user_base(python: str) -> str:
    return subprocess.run([python, "-c", "import site; print(site.getuserbase())"], check=True, capture_output=True, text=True).stdout.strip()


def run_tests(tree: pathlib.Path, test: str, *, python: str, plugin_dir: pathlib.Path, out: pathlib.Path, module: str, timeout: float, home: pathlib.Path) -> dict:
    """One pytest process. Returns the plugin's structured results, or an `infrastructure` code when there are none."""
    # HOME is isolated, so the interpreter's own user site (where pytest may live) is named explicitly. judge_baseline still refuses a target not imported from the export.
    env = {"PATH": "/usr/bin:/bin", "HOME": str(home), "LANG": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(plugin_dir), "PYTHONUSERBASE": user_base(python), OUT_ENV: str(out), MODULE_ENV: module}
    cmd = [python, "-m", "pytest", "-q", "--color=no", "--tb=long", "-o", "addopts=", "-p", "no:cacheprovider", "-p", PLUGIN_NAME, test]
    base = {"command": cmd[1:], "env_digest": sha256_bytes(json.dumps({k: v for k, v in env.items() if k not in (OUT_ENV, "HOME", "PYTHONPATH")}, sort_keys=True).encode())}
    try:
        r = subprocess.run(cmd, cwd=str(tree), env=env, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return dict(base, infrastructure="TIMEOUT", timeout_seconds=timeout)
    tail = (r.stdout + r.stderr)[-2000:]
    if not out.is_file():
        return dict(base, infrastructure="NO_STRUCTURED_RESULT", returncode=r.returncode, tail=tail)
    return dict(base, returncode=r.returncode, tail=tail, **json.loads(out.read_text(encoding="utf-8")))


def run_problem(run: dict) -> str | None:
    """A reason this run cannot speak about behaviour at all, or None."""
    if run.get("infrastructure"):
        return run["infrastructure"]
    if run.get("collect_errors"):
        return "COLLECTION_ERROR"
    if run.get("exit_status") in (2, 3, 4):
        return f"PYTEST_EXIT_{run['exit_status']}"
    if not run.get("collected"):
        return "NO_TESTS_COLLECTED"
    for r in run.get("reports", []):
        if r["phase"] in ("setup", "teardown") and r["outcome"] == "failed":
            return f"{r['phase'].upper()}_ERROR"
    return None


def _calls(run: dict) -> dict:
    return {r["nodeid"]: r for r in run.get("reports", []) if r["phase"] == "call"}


def _skipped(run: dict) -> list[str]:
    return sorted({r["nodeid"] for r in run.get("reports", []) if r["outcome"] == "skipped"})


def judge_baseline(run: dict, intended: list[str], tree: pathlib.Path, label: str = "BASELINE") -> tuple | None:
    """None when this unmodified run is a sound reference, otherwise (code, detail)."""
    p = run_problem(run)
    if p:
        return (f"{label}_{p}", run.get("tail", ""))
    missing = [t for t in intended if t not in run["collected"]]
    if missing:
        return (f"{label}_INTENDED_TEST_NOT_COLLECTED", missing)
    calls = _calls(run)
    failed = sorted(n for n, r in calls.items() if r["outcome"] == "failed")
    if failed:
        return (f"{label}_NOT_PASSING", failed)
    not_passed = [t for t in intended if calls.get(t, {}).get("outcome") != "passed"]
    if not_passed:
        return (f"{label}_INTENDED_TEST_DID_NOT_PASS", not_passed)
    f = run.get("target_module_file")
    if not f or not pathlib.Path(f).resolve().is_relative_to(tree.resolve()):
        return (f"{label}_TARGET_NOT_FROM_EXPORT", f)
    return None


def judge_mutant(run: dict, baseline: dict, spec: dict) -> tuple:
    """(status, code, detail) for the mutated run."""
    p = run_problem(run)
    if p:
        return (INVALID, f"MUTANT_{p}", run.get("tail", ""))
    if sorted(run["collected"]) != sorted(baseline["collected"]):
        return (INVALID, "MUTANT_COLLECTED_SET_CHANGED", sorted(set(run["collected"]) ^ set(baseline["collected"])))
    calls = _calls(run)
    failed = sorted(n for n, r in calls.items() if r["outcome"] == "failed")
    if not failed:
        return (NOT_DETECTED, "ALL_TESTS_PASSED", None)
    intended_failed = [t for t in spec["intended_tests"] if t in failed]
    if not intended_failed:
        return (INVALID, "OFF_TARGET_FAILURE", failed)
    pattern = re.compile(spec["assertion_pattern"])
    non_assertion = []
    for t in intended_failed:
        r = calls[t]
        if not (r.get("exception") or {}).get("assertion"):
            non_assertion.append((t, (r.get("exception") or {}).get("type")))
            continue
        if pattern.search(r.get("excerpt") or ""):
            return (DETECTED, "ASSERTION_ON_INTENDED_BEHAVIOUR", {"test": t, "exception": r["exception"]["type"], "excerpt": r["excerpt"]})
    if non_assertion:
        return (INVALID, "NON_ASSERTION_FAILURE", non_assertion)
    return (INVALID, "ASSERTION_NOT_ABOUT_INTENDED_BEHAVIOUR", [calls[t].get("excerpt") for t in intended_failed])


def _failed_rows(run: dict) -> list[dict]:
    return [{"nodeid": r["nodeid"], "phase": r["phase"], "exception": (r.get("exception") or {}).get("type"), "assertion": (r.get("exception") or {}).get("assertion")} for r in run.get("reports", []) if r["outcome"] == "failed"]


def _summary(run: dict) -> dict:
    if run.get("infrastructure"):
        return {k: run.get(k) for k in ("infrastructure", "returncode", "timeout_seconds", "tail")}
    calls = _calls(run)
    return {"exit_status": run.get("exit_status"), "collected": run.get("collected"), "collected_count": len(run.get("collected") or []), "collect_errors": run.get("collect_errors"),
            "passed": sum(r["outcome"] == "passed" for r in calls.values()), "failed": _failed_rows(run), "skipped": _skipped(run), "target_module_file": run.get("target_module_file")}


def check_one(spec: dict, *, archive: bytes, work: pathlib.Path, plugin_dir: pathlib.Path, python: str, timeout: float, revert_hook=None) -> dict:
    """All five steps for one mutation in a fresh export. Every exit path returns a row, never an exception."""
    work.mkdir(parents=True)
    tree, home = work / "tree", work / "home"
    home.mkdir()
    rel, test = spec["file"], spec["test"]
    row = {k: spec.get(k) for k in ("id", "file", "mutation", "test", "intended_tests", "assertion_pattern")}
    names = export_tree(archive, tree)
    target = tree / rel
    if not target.is_file():
        return dict(row, status=INVALID, reason="TARGET_FILE_NOT_IN_EXPORT")
    original = target.read_bytes()
    before = manifest(tree, names)
    row["digests"] = {"tree_manifest": sha256_bytes(json.dumps(before, sort_keys=True).encode()), "tracked_files": len(names), "target_file": sha256_bytes(original), "test_file": before.get(test)}
    run = lambda name: run_tests(tree, test, python=python, plugin_dir=plugin_dir, out=work / f"{name}.json", module=dotted(rel), timeout=timeout, home=home)

    baseline = run("baseline")
    row["baseline"] = _summary(baseline)
    bad = judge_baseline(baseline, spec["intended_tests"], tree)
    if bad:
        return dict(row, status=INVALID, reason=bad[0], detail=bad[1])

    source = original.decode("utf-8")
    old, new = spec["old"], spec["new"]
    count = source.count(old)
    if count == 0:
        return dict(row, status=INVALID, reason="PATTERN_NOT_FOUND")
    if count > 1:
        return dict(row, status=INVALID, reason="PATTERN_NOT_UNIQUE", occurrences=count)
    if old == new:
        return dict(row, status=INVALID, reason="MUTATION_IS_A_NO_OP")
    mutated = source.replace(old, new, 1).encode("utf-8")
    target.write_bytes(mutated)
    after = manifest(tree, names)
    changed = sorted(n for n in names if before[n] != after[n])
    diff = "\n".join(difflib.unified_diff(source.splitlines(), mutated.decode("utf-8").splitlines(), "unmodified/" + rel, "mutated/" + rel, lineterm="", n=0))
    row["applied"] = {"occurrences_of_pattern": count, "target_file_after": after[rel], "changed_tracked_files": changed, "old": old, "new": new, "diff": diff[:6000]}
    if changed != [rel] or target.read_bytes() != mutated:
        return dict(row, status=INVALID, reason="MUTATION_NOT_EXACT", changed=changed)

    mutant = run("mutant")
    row["mutant"] = _summary(mutant)
    status, code, detail = judge_mutant(mutant, baseline, spec)
    row["mutant_verdict"] = {"status": status, "reason": code, "detail": detail}

    target.write_bytes(original)
    if revert_hook:
        revert_hook(tree)                                                        # a test seam: lets the regression tests simulate a failed restoration
    restored = manifest(tree, names)
    row["reverted"] = {"target_file": restored[rel], "tree_identical_to_baseline": restored == before}
    if restored != before:
        return dict(row, status=INVALID, reason="REVERT_NOT_EXACT", mutant_was=status)
    rerun = run("reverted")
    row["revert_run"] = _summary(rerun)
    bad = judge_baseline(rerun, spec["intended_tests"], tree, label="REVERT")
    if bad:
        return dict(row, status=INVALID, reason=bad[0], detail=bad[1], mutant_was=status)
    if sorted(rerun["collected"]) != sorted(baseline["collected"]):
        return dict(row, status=INVALID, reason="REVERT_COLLECTED_SET_CHANGED", mutant_was=status)
    return dict(row, status=status, reason=code, detail=detail)


def environment(python: str) -> dict:
    code = "import importlib.metadata as m, json, platform, sys; print(json.dumps({'version': sys.version, 'executable': sys.executable, 'dists': sorted(f\"{d.metadata['Name']}=={d.version}\" for d in m.distributions())}))"
    # not -I: that would hide the user site, which is part of what the tests import. Run from / so the current directory adds nothing.
    info = json.loads(subprocess.run([python, "-c", code], check=True, capture_output=True, text=True, cwd="/", env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "PYTHONUSERBASE": user_base(python)}).stdout)
    pt = [d for d in info["dists"] if d.lower().startswith("pytest==")]
    return {"python": info["version"], "python_executable": info["executable"], "pytest": pt, "installed_distributions": len(info["dists"]), "installed_distributions_sha256": sha256_bytes("\n".join(info["dists"]).encode()), "machine": platform.machine(), "system": platform.system(), "release": platform.release()}


def check_all(repo, commit: str, specs: list[dict], evidence: pathlib.Path, *, python: str = sys.executable, timeout: float = 600, scratch=None, label: str = "") -> dict:
    """Runs every spec and writes a new, never-reused evidence directory."""
    full = _git(repo, "rev-parse", "--verify", f"{commit}^{{commit}}").decode().strip()
    archive = _git(repo, "archive", "--format=tar", full)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = pathlib.Path(evidence) / f"mutations_{stamp}_{full[:12]}_{secrets.token_hex(3)}"
    out.mkdir(parents=True, exist_ok=False)
    work = pathlib.Path(tempfile.mkdtemp(prefix="yuclaw_mutation_check_", dir=scratch))
    res = {"schema": SCHEMA, "label": label, "started_at": stamp, "commit": full, "tree": _git(repo, "rev-parse", f"{full}^{{tree}}").decode().strip(), "archive_sha256": sha256_bytes(archive),
           "harness_sha256": sha256_file(__file__), "plugin_sha256": sha256_bytes(PLUGIN_SOURCE.encode()), "specs_sha256": sha256_bytes(json.dumps(specs, sort_keys=True).encode()), "environment": environment(python), "rows": []}
    try:
        plugin_dir = work / "plugin"
        plugin_dir.mkdir()
        (plugin_dir / f"{PLUGIN_NAME}.py").write_text(PLUGIN_SOURCE, encoding="utf-8")
        for i, spec in enumerate(specs):
            one = work / f"m{i}"
            row = check_one(spec, archive=archive, work=one, plugin_dir=plugin_dir, python=python, timeout=timeout)
            res["rows"].append(row)
            for name in ("baseline", "mutant", "reverted"):
                if (one / f"{name}.json").is_file():
                    (out / spec["id"]).mkdir(exist_ok=True)
                    shutil.copy(one / f"{name}.json", out / spec["id"] / f"{name}.json")
            print(row["status"], row.get("reason"), spec["id"], flush=True)
            shutil.rmtree(one, ignore_errors=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    res["counts"] = {s: sum(r["status"] == s for r in res["rows"]) for s in (DETECTED, NOT_DETECTED, INVALID)}
    res["finished_at"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    (out / "RESULT.json").write_text(json.dumps(res, indent=1, sort_keys=True, default=str), encoding="utf-8")
    res["evidence_dir"] = str(out)
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--commit", required=True)
    ap.add_argument("--spec", required=True)
    ap.add_argument("--evidence", required=True)
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--timeout", type=float, default=600)
    ap.add_argument("--scratch")
    ap.add_argument("--label", default="")
    a = ap.parse_args(argv)
    res = check_all(a.repo, a.commit, json.loads(pathlib.Path(a.spec).read_text(encoding="utf-8"))["mutations"], pathlib.Path(a.evidence), python=a.python, timeout=a.timeout, scratch=a.scratch, label=a.label)
    print(json.dumps(res["counts"]), res["evidence_dir"])
    return 0 if res["counts"][DETECTED] == len(res["rows"]) and res["rows"] else 1


if __name__ == "__main__":
    sys.exit(main())
