"""Inspection must refuse untrusted startup code without executing it.

Synthetic wheel bytes and a disposable stdlib-only venv; no network or user files.
"""
import hashlib
import importlib.util
import json
import marshal
import os
from pathlib import Path
import py_compile
import subprocess
import sys
import tempfile
import unittest
import venv
import zipfile

CHECKER = Path(os.environ.get("YUCLAW_PREFLIGHT_TEST_PATH", str(Path(__file__).resolve().parents[1] / "tools/candidate_handoff/preflight.py")))


class StartupBoundary(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="yuclaw-startup-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.env = self.root / "env é"
        # Match install.sh's `python3 -m venv` on macOS/Linux. Copying the
        # relocatable standalone 3.10 binary loses its stdlib prefix under -S.
        venv.EnvBuilder(with_pip=False, symlinks=True).create(self.env)
        self.site = self.env / "lib" / ("python%d.%d" % sys.version_info[:2]) / "site-packages"
        self.candidate = self.root / "candidate"
        for sub in ("wheel", "wheelhouse", "pins"):
            (self.candidate / sub).mkdir(parents=True)
        main = self.wheel("yuclaw", "9.1.0", "v9", "wheel")
        pin = self.wheel("openpyxl", "3.1.5", "openpyxl", "wheelhouse")
        rel = main.relative_to(self.candidate).as_posix()
        sha = hashlib.sha256(main.read_bytes()).hexdigest()
        (self.candidate / "CANDIDATE.json").write_text(json.dumps({"wheel": {"file": rel, "sha256": sha}}))
        (self.candidate / "PAYLOAD.json").write_text(json.dumps({"files": [{"path": rel, "sha256": sha}]}))
        (self.candidate / "pins/runtime.lock").write_text("wheelhouse/" + pin.name + " --hash=sha256:" + hashlib.sha256(pin.read_bytes()).hexdigest() + "\n")
        self.marker = self.root / "FICTIONAL_CANARY"
        self.code = "import pathlib; pathlib.Path(%r).write_text('executed')" % str(self.marker)

    def wheel(self, name, version, package, folder):
        out = self.candidate / folder / (name + "-" + version + "-py3-none-any.whl")
        entries = {package + "/__init__.py": "VALUE = 1\n", name + "-" + version + ".dist-info/METADATA": "Metadata-Version: 2.1\nName: " + name + "\nVersion: " + version + "\nRequires-Python: >=3.10\n"}
        with zipfile.ZipFile(out, "w") as z:
            for path, data in entries.items():
                z.writestr(path, data)
                p = self.site / path
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(data)
        return out

    def check(self, clean=False):
        out = self.root / "result.json"
        run = subprocess.run([sys.executable, "-I", str(CHECKER), "--candidate", str(self.candidate), "--venv", str(self.env), "--json", str(out)], capture_output=True, text=True, timeout=60)
        self.assertFalse(self.marker.exists(), "checker executed unverified startup code")
        self.assertEqual(run.returncode, 0 if clean else 1, run.stderr)
        self.assertEqual(json.loads(out.read_text())["result"], "MINIMAL_RUNTIME_INSTALLABLE_OFFLINE" if clean else "BLOCKED")

    def test_clean_environment(self):
        self.check(clean=True)

    def test_persistent_pth_not_executed(self):
        (self.site / "probe.pth").write_text(self.code + "\n")
        self.check()

    def test_self_removing_pth_not_executed(self):
        hook = self.site / "probe.pth"
        hook.write_text(self.code + "; pathlib.Path(%r).unlink()\n" % str(hook))
        self.check()
        self.assertTrue(hook.exists())

    def test_sitecustomize_package_not_executed(self):
        (self.site / "sitecustomize").mkdir()
        (self.site / "sitecustomize/__init__.py").write_text(self.code)
        self.check()

    def test_sitecustomize_module_not_executed(self):
        (self.site / "sitecustomize.py").write_text(self.code)
        self.check()

    def test_usercustomize_package_refused(self):
        (self.site / "usercustomize").mkdir()
        (self.site / "usercustomize/__init__.py").write_text(self.code)
        self.check()

    def test_bytecode_still_verified_without_site(self):
        src = self.site / "v9/__init__.py"
        py_compile.compile(str(src), doraise=True)
        self.check(clean=True)
        cache = Path(importlib.util.cache_from_source(str(src)))
        cache.write_bytes(cache.read_bytes()[:16] + marshal.dumps(compile(self.code, str(src), "exec")))
        self.check()

    def test_system_site_access_refused(self):
        cfg = self.env / "pyvenv.cfg"
        cfg.write_text(cfg.read_text().replace("include-system-site-packages = false", "include-system-site-packages = true"))
        self.check()

    def test_duplicate_distribution_metadata_refused(self):
        extra = self.site / "yuclaw-0.0.0.dist-info"
        extra.mkdir()
        (extra / "METADATA").write_text("Name: yuclaw\nVersion: 0.0.0\n")
        self.check()


if __name__ == "__main__":
    unittest.main()
