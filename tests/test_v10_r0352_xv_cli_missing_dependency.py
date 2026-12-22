"""R03-52 xv (worker, Claude; developer evidence, not independent): the supported installation (candidate install.sh: the wheel with
--no-deps + pins/runtime.lock = openpyxl, et_xmlfile) does not include the legacy command line's third-party packages (click, psycopg2,
pandas, ...). On R03-51 `yuclaw demo` (advertised "zero config") and `yuclaw cascade AMD` ended in a Python traceback
`ModuleNotFoundError: No module named 'click'` in such an installation (measured with the installed build: XV-CLI-DEPS-01).

Rule: a command whose optional third-party package is absent exits 3 (the documented "environment unsupported" code) with one plain
EN + FR message naming the package and the supported entry point, and no traceback; a missing module that is NOT such a package (a
genuine internal error) still raises; commands that need nothing missing keep working.

The absence is produced here, in a child interpreter, by a meta-path finder that refuses the named top-level packages - the same
ModuleNotFoundError the installed build raises - so the test runs in the developer suite (where those packages exist in the user site)
and in the installed suite alike."""
import json
import os
import pathlib
import subprocess
import sys

import v3

PRODUCT_ROOT = str(pathlib.Path(v3.__file__).resolve().parents[1])               # the same product this test process imports (checkout or site)

CHILD = r"""
import importlib.abc, json, sys, io, contextlib
BLOCK = set(json.loads(sys.argv[1])); argv = json.loads(sys.argv[2])
class Refuse(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in BLOCK:
            raise ModuleNotFoundError(f"No module named {name!r}", name=name)
        return None
sys.meta_path.insert(0, Refuse())
from v3.cli.__main__ import main
err, out = io.StringIO(), io.StringIO()
try:
    with contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
        rc = main(argv)
    print(json.dumps({"rc": rc, "stderr": err.getvalue(), "stdout": out.getvalue()}))
except BaseException as exc:
    print(json.dumps({"raised": type(exc).__name__, "name": getattr(exc, "name", None), "stderr": err.getvalue()}))
"""


def _run(block, argv):
    r = subprocess.run([sys.executable, "-B", "-c", CHILD, json.dumps(block), json.dumps(argv)], capture_output=True, text=True, timeout=300, cwd="/",
                       env=dict(os.environ, PYTHONPATH=PRODUCT_ROOT))
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_demo_without_click_exits_3_with_a_plain_message_and_no_traceback():
    got = _run(["click"], ["demo"])
    assert got.get("rc") == 3, got
    e = got["stderr"]
    assert "Traceback" not in e and "click" in e and "python -m v9.delta" in e
    assert "yuclaw demo" in e and "ne contient pas" in e                          # the same message in French
    fr = e.split("\n")[1]
    assert "demo\u00a0:" in fr and "\u00ab\u00a0click\u00a0\u00bb" in fr and "\u2019" in fr and "'" not in fr   # French typography (no-break spaces, ’)


def test_cascade_without_click_exits_3():
    got = _run(["click", "psycopg2"], ["cascade", "AMD"])
    assert got.get("rc") == 3 and "Traceback" not in got["stderr"], got


def test_a_missing_internal_module_is_not_swallowed():
    got = _run(["v4"], ["demo"])                                                  # not an optional third-party package: must still raise
    assert got.get("raised") == "ModuleNotFoundError" and got.get("name", "").startswith("v4"), got


def test_commands_that_need_nothing_missing_keep_working():
    got = _run(["click", "psycopg2", "pandas"], ["--version"])
    assert got.get("rc") == 0 and got["stdout"].startswith("yuclaw "), got
    got = _run(["click", "psycopg2", "pandas"], ["--help"])
    assert got.get("rc") == 0 and "workbench" in got["stdout"], got
