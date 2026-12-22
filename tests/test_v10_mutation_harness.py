"""The mutation harness must tell a real detection apart from everything that merely exits nonzero.

Each case builds a tiny git repository and runs the real harness on it: real exports, real pytest processes, real structured results."""
import importlib.util
import json
import pathlib
import subprocess
import sys

import pytest

_p = pathlib.Path(__file__).resolve().parents[1] / "tools" / "mutation_check.py"
_s = importlib.util.spec_from_file_location("mutation_check", _p)
MC = importlib.util.module_from_spec(_s)
sys.modules["mutation_check"] = MC
_s.loader.exec_module(MC)

MOD = "def add(a, b):\n    return a + b\n"
TEST = "from pkg.mod import add\n\n\ndef test_add():\n    assert add(2, 3) == 5\n\n\ndef test_other():\n    assert add(0, 0) == 0\n"
INTENDED = ["tests/test_mod.py::test_add"]


def _repo(tmp_path, *, mod=MOD, test=TEST, extra=None):
    r = tmp_path / "repo"
    (r / "pkg").mkdir(parents=True)
    (r / "tests").mkdir()
    (r / "pkg/__init__.py").write_text("")
    (r / "pkg/mod.py").write_text(mod)
    (r / "tests/test_mod.py").write_text(test)
    for k, v in (extra or {}).items():
        (r / k).write_text(v)
    git = ["git", "-C", str(r), "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-qm", "x"], check=True)
    return r


def _spec(old="return a + b", new="return a - b", pattern=r"add\(2, 3\) == 5", intended=None):
    return {"id": "m", "file": "pkg/mod.py", "old": old, "new": new, "test": "tests/test_mod.py", "mutation": "m", "intended_tests": intended or INTENDED, "assertion_pattern": pattern}


def _run(tmp_path, spec=None, timeout=60, **repo):
    r = _repo(tmp_path, **repo)
    archive = MC._git(r, "archive", "--format=tar", "HEAD")
    plugin = tmp_path / "plugin"
    plugin.mkdir()
    (plugin / f"{MC.PLUGIN_NAME}.py").write_text(MC.PLUGIN_SOURCE)
    return MC.check_one(spec or _spec(), archive=archive, work=tmp_path / "w", plugin_dir=plugin, python=sys.executable, timeout=timeout)


def test_assertion_about_the_intended_behaviour_is_detected_after_all_five_steps(tmp_path):
    r = _run(tmp_path)
    assert (r["status"], r["reason"]) == (MC.DETECTED, "ASSERTION_ON_INTENDED_BEHAVIOUR")
    assert r["baseline"]["collected"] == ["tests/test_mod.py::test_add", "tests/test_mod.py::test_other"] and r["baseline"]["passed"] == 2 and r["baseline"]["failed"] == []
    assert r["applied"]["changed_tracked_files"] == ["pkg/mod.py"] and r["applied"]["occurrences_of_pattern"] == 1 and "+    return a - b" in r["applied"]["diff"]
    assert [(f["nodeid"], f["phase"], f["exception"], f["assertion"]) for f in r["mutant"]["failed"]] == [("tests/test_mod.py::test_add", "call", "AssertionError", True)]
    assert r["reverted"]["tree_identical_to_baseline"] and r["reverted"]["target_file"] == r["digests"]["target_file"] and r["revert_run"]["passed"] == 2 and r["revert_run"]["failed"] == []
    assert r["digests"]["tracked_files"] == 3 and len(r["digests"]["tree_manifest"]) == 64 and r["baseline"]["target_module_file"].endswith("w/tree/pkg/mod.py")


def test_a_surviving_mutation_is_not_detected(tmp_path):
    r = _run(tmp_path, _spec(new="return b + a"))
    assert (r["status"], r["reason"]) == (MC.NOT_DETECTED, "ALL_TESTS_PASSED") and r["revert_run"]["passed"] == 2


def test_a_required_package_missing_from_the_copy_is_invalid_not_detected(tmp_path):
    """The R03-11 defect: every test module failed to import, and any nonzero exit was counted."""
    r = _run(tmp_path, test="import missing_required_package\n" + TEST)
    assert (r["status"], r["reason"]) == (MC.INVALID, "BASELINE_COLLECTION_ERROR") and "mutant" not in r and "applied" not in r


def test_a_mutation_that_breaks_import_is_invalid(tmp_path):
    r = _run(tmp_path, _spec(new="return a +"))
    assert (r["status"], r["reason"]) == (MC.INVALID, "MUTANT_COLLECTION_ERROR") and r["mutant"]["collect_errors"]


def test_a_baseline_that_fails_is_invalid_and_never_mutated(tmp_path):
    r = _run(tmp_path, mod="def add(a, b):\n    return a + b + 1\n", spec=_spec(old="return a + b + 1", new="return 0"))
    assert (r["status"], r["reason"]) == (MC.INVALID, "BASELINE_NOT_PASSING") and "applied" not in r


def test_missing_and_ambiguous_patterns_are_invalid(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    r = _run(tmp_path / "a", _spec(old="return a * b"))
    assert (r["status"], r["reason"]) == (MC.INVALID, "PATTERN_NOT_FOUND")
    r = _run(tmp_path / "b", _spec(old="a"), mod="def add(a, b):\n    return a + b  # a\n")
    assert (r["status"], r["reason"]) == (MC.INVALID, "PATTERN_NOT_UNIQUE") and r["occurrences"] > 1


def test_a_no_op_mutation_is_invalid(tmp_path):
    r = _run(tmp_path, _spec(new="return a + b"))
    assert (r["status"], r["reason"]) == (MC.INVALID, "MUTATION_IS_A_NO_OP")


def test_a_setup_error_is_invalid(tmp_path):
    test = "import pytest\nfrom pkg.mod import add, flag\n\n\n@pytest.fixture\ndef fx():\n    assert flag()\n\n\ndef test_add(fx):\n    assert add(2, 3) == 5\n"
    mod = "def add(a, b):\n    return a + b\n\n\ndef flag():\n    return True\n"
    r = _run(tmp_path, _spec(old="return True", new="return False"), mod=mod, test=test)
    assert (r["status"], r["reason"]) == (MC.INVALID, "MUTANT_SETUP_ERROR") and r["mutant"]["failed"][0]["phase"] == "setup"


def test_a_crash_is_not_an_assertion(tmp_path):
    r = _run(tmp_path, _spec(new="return undefined_name"))
    assert (r["status"], r["reason"]) == (MC.INVALID, "NON_ASSERTION_FAILURE") and r["mutant"]["failed"][0]["exception"] == "NameError"


def test_an_assertion_about_something_else_is_invalid(tmp_path):
    r = _run(tmp_path, _spec(pattern="conserves_total_cash"))
    assert (r["status"], r["reason"]) == (MC.INVALID, "ASSERTION_NOT_ABOUT_INTENDED_BEHAVIOUR")


def test_failure_only_in_another_test_is_off_target(tmp_path):
    r = _run(tmp_path, _spec(new="return a + b if a else -1"))
    assert (r["status"], r["reason"]) == (MC.INVALID, "OFF_TARGET_FAILURE") and [f["nodeid"] for f in r["mutant"]["failed"]] == ["tests/test_mod.py::test_other"]


def test_expected_refusal_that_no_longer_raises_counts_as_an_assertion(tmp_path):
    mod = "def add(a, b):\n    if a < 0:\n        raise ValueError('negative')\n    return a + b\n"
    test = "import pytest\nfrom pkg.mod import add\n\n\ndef test_add():\n    with pytest.raises(ValueError):\n        add(-1, 3)\n"
    r = _run(tmp_path, _spec(old="if a < 0:", new="if False:", pattern="DID NOT RAISE"), mod=mod, test=test)
    assert r["status"] == MC.DETECTED and r["mutant"]["failed"][0]["exception"] == "Failed" and r["mutant"]["failed"][0]["assertion"] is True


def test_a_timeout_is_invalid(tmp_path):
    mod = "import time\n\n\ndef add(a, b):\n    return a + b\n"
    r = _run(tmp_path, _spec(old="return a + b", new="time.sleep(30)"), mod=mod, timeout=8)
    assert (r["status"], r["reason"]) == (MC.INVALID, "MUTANT_TIMEOUT") and r["mutant"]["infrastructure"] == "TIMEOUT"


def test_a_mutation_that_cannot_be_reverted_is_invalid_even_if_it_was_caught(tmp_path):
    r = _repo(tmp_path)
    archive = MC._git(r, "archive", "--format=tar", "HEAD")
    plugin = tmp_path / "plugin"
    plugin.mkdir()
    (plugin / f"{MC.PLUGIN_NAME}.py").write_text(MC.PLUGIN_SOURCE)
    out = MC.check_one(_spec(), archive=archive, work=tmp_path / "w", plugin_dir=plugin, python=sys.executable, timeout=60, revert_hook=lambda t: (t / "pkg/mod.py").write_text("def add(a, b):\n    return 0\n"))
    assert (out["status"], out["reason"]) == (MC.INVALID, "REVERT_NOT_EXACT") and out["mutant_was"] == MC.DETECTED and out["reverted"]["tree_identical_to_baseline"] is False


def test_a_revert_run_that_no_longer_passes_is_invalid():
    tree = pathlib.Path(".")
    run = {"collected": ["t::a"], "reports": [{"nodeid": "t::a", "phase": "call", "outcome": "failed"}], "exit_status": 1, "target_module_file": str(tree.resolve() / "x.py")}
    assert MC.judge_baseline(run, ["t::a"], tree, label="REVERT")[0] == "REVERT_NOT_PASSING"


def test_a_target_imported_from_outside_the_export_is_invalid(tmp_path):
    run = {"collected": ["t::a"], "reports": [{"nodeid": "t::a", "phase": "call", "outcome": "passed"}], "exit_status": 0, "target_module_file": "/elsewhere/mod.py"}
    assert MC.judge_baseline(run, ["t::a"], tmp_path)[0] == "BASELINE_TARGET_NOT_FROM_EXPORT"


@pytest.mark.parametrize("exit_status,code", [(2, "PYTEST_EXIT_2"), (3, "PYTEST_EXIT_3"), (4, "PYTEST_EXIT_4")])
def test_interrupted_and_internal_pytest_exits_are_not_behaviour(exit_status, code):
    assert MC.run_problem({"collected": ["t::a"], "reports": [], "exit_status": exit_status}) == code


def test_no_structured_result_is_infrastructure():
    assert MC.run_problem({"infrastructure": "NO_STRUCTURED_RESULT", "returncode": 1}) == "NO_STRUCTURED_RESULT"


def test_every_run_writes_a_new_evidence_directory_and_failures_exit_nonzero(tmp_path):
    r = _repo(tmp_path)
    spec_file = tmp_path / "spec.json"
    spec_file.write_text(json.dumps({"mutations": [_spec(new="return b + a")]}))
    args = ["--repo", str(r), "--commit", "HEAD", "--spec", str(spec_file), "--evidence", str(tmp_path / "ev"), "--scratch", str(tmp_path)]
    assert MC.main(args) == 1 and MC.main(args) == 1
    results = sorted((tmp_path / "ev").glob("*/RESULT.json"))
    assert len(results) == 2
    doc = json.loads(results[0].read_text())
    assert doc["counts"] == {MC.DETECTED: 0, MC.NOT_DETECTED: 1, MC.INVALID: 0} and doc["commit"] == MC._git(r, "rev-parse", "HEAD").decode().strip() and doc["environment"]["pytest"] and doc["rows"][0]["baseline"]["collected"]
