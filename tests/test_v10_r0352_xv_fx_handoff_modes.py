"""R03-52 xv (worker, Claude; developer evidence, not independent): the R03-50 FX handoff tool (tools/r0350_wb_fx_handoff.py) must say
which build it ran and refuse clearly when the target interpreter cannot provide it (MASTER §3, FX handoff repair; XV-FXH-MODE-01).

Reproduced on bc0b96a6 (R03-51 installed run, 4 setup errors): `--source-checkout <test root without the package>` with an interpreter that
cannot import v9 ended in a Python traceback inside "build failed in the target python". With an interpreter that DOES have an installed v9
(a venv), the same arguments would label an installed build SOURCE_CHECKOUT, because PYTHONPATH=<folder without v9> lets the child fall back
to the interpreter's own site-packages. Rules checked here:
  * SOURCE_CHECKOUT mode is used only when v9 is imported from inside the named source tree; otherwise the tool refuses (exit 2) with
    SOURCE_CHECKOUT_WITHOUT_PRODUCT before writing anything;
  * an interpreter missing a required module (v9, openpyxl) is refused with TARGET_PYTHON_MISSING_MODULE naming the module, no traceback,
    nothing written;
  * nearby valid cases: the same complete interpreter WITHOUT --source-checkout builds in INSTALLED mode (checked here); and a source tree that holds the product still builds in SOURCE_CHECKOUT mode (the developer-suite tests in
    test_v10_r0350_wb_fx_handoff.py), and the installed mode is exercised by test_v10_r0351_xv_fx_installed.py.
Synthetic interpreters only: a `python3 -m venv --without-pip` folder (no packages), and the same with a .pth that exposes ONLY the product
packages (symlinks), not openpyxl."""
import os
import pathlib
import subprocess
import sys

import pytest

import v9

TESTS = pathlib.Path(__file__).resolve().parent
PRODUCT_ROOT = pathlib.Path(v9.__file__).resolve().parents[1]


def _tool():
    """the tool travels with the tests that use it: the checkout's tools/ (developer suite) or the copy the installed runner places beside
    tests/ (tools/r0352/installed_r0352.py copies tools/r0350_wb_fx_*.py)."""
    for t in (TESTS.parent / "tools" / "r0350_wb_fx_handoff.py",):
        if t.is_file():
            return t
    pytest.fail("tools/r0350_wb_fx_handoff.py is not beside tests/ (installed runner must copy it)")


def _venv(where, expose_product=False, with_openpyxl=False):
    subprocess.run([sys.executable if pathlib.Path(sys.base_prefix, "bin", "python3").exists() is False else str(pathlib.Path(sys.base_prefix, "bin", "python3")),
                    "-m", "venv", "--without-pip", str(where)], check=True, capture_output=True, timeout=300)
    py = where / "bin" / "python"
    if expose_product:
        lib = where / "product_only"; lib.mkdir()
        for n in ("v3", "v4", "v8", "v9", "yuclaw_py", "tools"):
            if (PRODUCT_ROOT / n).exists():
                (lib / n).symlink_to(PRODUCT_ROOT / n)
        if with_openpyxl:
            import et_xmlfile
            import openpyxl
            for m in (openpyxl, et_xmlfile):
                (lib / m.__name__).symlink_to(pathlib.Path(m.__file__).resolve().parent)
        site = next((where / "lib").glob("python*/site-packages")); (site / "product_only.pth").write_text(str(lib) + "\n")
    return py


def _run(*args):
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    return subprocess.run([sys.executable, "-B", str(_tool()), *args], capture_output=True, text=True, timeout=900, cwd="/", env=env)


def test_interpreter_without_the_product_is_refused_clearly(tmp_path):
    py = _venv(tmp_path / "empty venv")
    r = _run("build", str(tmp_path / "out"), "--python", str(py))
    assert r.returncode == 2, (r.returncode, r.stderr[-800:])
    assert "TARGET_PYTHON_MISSING_MODULE" in r.stderr and "v9" in r.stderr and "Traceback" not in r.stderr
    assert not (tmp_path / "out").exists()


def test_interpreter_without_openpyxl_is_refused_clearly(tmp_path):
    py = _venv(tmp_path / "venv", expose_product=True)
    chk = subprocess.run([str(py), "-I", "-c", "import v9.delta; print('ok')"], capture_output=True, text=True, timeout=300, cwd="/")
    assert chk.stdout.strip() == "ok", chk.stderr[-400:]                          # the product itself is importable in this interpreter
    r = _run("build", str(tmp_path / "out"), "--python", str(py))
    assert r.returncode == 2 and "TARGET_PYTHON_MISSING_MODULE" in r.stderr and "openpyxl" in r.stderr and "Traceback" not in r.stderr, r.stderr[-800:]
    assert not (tmp_path / "out").exists()


def test_source_checkout_mode_needs_the_product_inside_that_tree(tmp_path):
    not_a_tree = tmp_path / "tests only"; (not_a_tree / "tests").mkdir(parents=True)
    py = _venv(tmp_path / "venv", expose_product=True, with_openpyxl=True)         # a complete build is importable, but NOT from not_a_tree
    r = _run("build", str(tmp_path / "out"), "--python", str(py), "--source-checkout", str(not_a_tree))   # bc0b96a6: exit 0, bundle labelled SOURCE_CHECKOUT
    assert r.returncode == 2 and "SOURCE_CHECKOUT_WITHOUT_PRODUCT" in r.stderr and "Traceback" not in r.stderr, r.stderr[-800:]
    assert not (tmp_path / "out").exists()


def test_nearby_valid_the_same_complete_interpreter_builds_in_installed_mode(tmp_path):
    py = _venv(tmp_path / "venv", expose_product=True, with_openpyxl=True)
    r = _run("build", str(tmp_path / "out"), "--python", str(py))
    assert r.returncode == 0, r.stderr[-1500:]
    import json
    assert json.loads((tmp_path / "out" / "EXPECTED.json").read_text())["build"]["mode"] == "INSTALLED"
