"""R03-52 xv XV-PKG-DECLARE-01: what the installed product imports unconditionally must be declared or fail with a typed message.

* openpyxl: imported by the v9.delta workbook features (brief, export, finbook ...), installed by install.sh through pins/runtime.lock,
  but absent from Requires-Dist, so `pip install yuclaw` gave a workbench that crashed on its first workbook. It must be declared.
* jsonschema: imported at module top by v3/web/render_why_json.py, declared nowhere. That module is SITE BUILD tooling (cron
  refresh_v3_pages.sh writes <repo>/docs/why from <repo>/schemas); the installed product does not promise it, so the package is not
  declared: the module must import without it (its ledger-day helpers are pure) and its schema build must refuse with a typed message
  before writing anything."""
import importlib.metadata as md
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

import v9
from xv_paths import checkout_root

PRODUCT_ROOT = pathlib.Path(v9.__file__).resolve().parents[1]


def declared_requirements():
    """Requires-Dist of the IMPORTED product: the checkout's pyproject.toml in the developer suite, else the installed distribution
    whose RECORD owns the imported v9/__init__.py."""
    root = checkout_root()
    if root is not None and (root / "v9" / "__init__.py").resolve() == pathlib.Path(v9.__file__).resolve():
        import tomllib
        return list(tomllib.loads((root / "pyproject.toml").read_text())["project"]["dependencies"])
    for d in md.distributions():
        for f in d.files or ():
            if str(f).replace("\\", "/") == "v9/__init__.py" and pathlib.Path(d.locate_file(f)).resolve() == pathlib.Path(v9.__file__).resolve():
                return [r for r in (d.requires or []) if "extra ==" not in r]
    raise AssertionError("no declaration found for the imported product")


def names(reqs):
    return {re.match(r"[A-Za-z0-9_.\-]+", r).group(0).lower().replace("_", "-") for r in reqs}


BLOCK = ("import sys, importlib.abc\n"
         "class B(importlib.abc.MetaPathFinder):\n"
         "    def find_spec(self, n, p, t=None):\n"
         "        if n.split('.')[0] in %r: raise ModuleNotFoundError(f\"No module named '{n}'\", name=n)\n"
         "sys.meta_path.insert(0, B())\n")


def child(code, blocked):
    env = dict(os.environ, PYTHONPATH=str(PRODUCT_ROOT) + os.pathsep + str(pathlib.Path(__file__).resolve().parent))
    return subprocess.run([sys.executable, "-B", "-c", BLOCK % (tuple(blocked),) + code], capture_output=True, text=True, timeout=120, env=env, cwd=tempfile.gettempdir())


class Declared(unittest.TestCase):
    def test_openpyxl_is_declared_because_the_workbench_imports_it(self):
        src = (PRODUCT_ROOT / "v9" / "delta" / "finbook.py").read_text()
        self.assertRegex(src, r"(?m)^\s*(import openpyxl|from openpyxl)")          # the premise: an unconditional runtime import
        self.assertIn("openpyxl", names(declared_requirements()))

    def test_jsonschema_is_not_declared_because_the_why_json_build_is_site_tooling(self):
        self.assertNotIn("jsonschema", names(declared_requirements()))


class WhyJsonWithoutJsonschema(unittest.TestCase):
    def test_module_imports_and_ledger_day_helpers_work_without_jsonschema(self):
        r = child("from v3.web import render_why_json as W\n"
                  "print('IMPORTED', callable(W.write_ledger_days), bool(W.LEDGER_DAY_VERIFY))\n", ["jsonschema"])
        self.assertEqual(r.returncode, 0, r.stderr[-800:]); self.assertIn("IMPORTED True", r.stdout)

    def test_schema_build_refuses_with_a_typed_message_before_writing(self):
        r = child("from v3.web import render_why_json as W\n"
                  "import os\n"
                  "before = sorted(os.listdir(W.OUT_DIR)) if W.OUT_DIR.exists() else None\n"
                  "try:\n    W.build_all()\nexcept W.WhyJsonBuildUnavailable as e:\n    print('REFUSED', e)\n"
                  "print('UNCHANGED', (sorted(os.listdir(W.OUT_DIR)) if W.OUT_DIR.exists() else None) == before)\n", ["jsonschema"])
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        self.assertIn("REFUSED", r.stdout); self.assertIn("'jsonschema'", r.stdout); self.assertIn("nothing was written", r.stdout)
        self.assertIn("UNCHANGED True", r.stdout)
