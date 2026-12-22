"""R03-48 lead (WV-P01, found by worker wv on the installed build): inside a virtual environment the confined reader granted the worker
<venv>/lib/pythonX.Y (sysconfig platstdlib), which contains site-packages and therefore the product itself; the probe saw the protected
marker readable and EVERY confined read of an installed product was refused (ISOLATION_UNAVAILABLE). The product is placed in a real
venv's site-packages here, because a checkout run (platstdlib = the system library) cannot show it."""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
LINUX_LANDLOCK = sys.platform == "linux" and os.path.exists("/sys/kernel/security/lsm") and "landlock" in open("/sys/kernel/security/lsm").read()


@unittest.skipUnless(LINUX_LANDLOCK, "the confined reader is implemented for Linux with Landlock")
class ReaderInsideAVenv(unittest.TestCase):
    def test_probe_and_reads_from_a_venv_install(self):
        base = getattr(sys, "_base_executable", None) or sys.executable
        with tempfile.TemporaryDirectory(dir="/tmp") as td:
            v = pathlib.Path(td) / "venv"
            subprocess.run([base, "-m", "venv", "--without-pip", str(v)], check=True, capture_output=True)
            site = next(v.glob("lib/python*/site-packages"))
            import v9 as _v9
            src = pathlib.Path(_v9.__file__).resolve().parents[1]                 # the package root this test imports (checkout or installed)
            for top in ("v9", "v8", "v3"):
                if (src / top).is_dir():
                    shutil.copytree(src / top, site / top, ignore=shutil.ignore_patterns("__pycache__"))
            for name in ("openpyxl", "et_xmlfile"):
                spec = __import__("importlib.util").util.find_spec(name)
                if spec and spec.submodule_search_locations:
                    shutil.copytree(list(spec.submodule_search_locations)[0], site / name, ignore=shutil.ignore_patterns("__pycache__"))
            code = ("import json, io, zipfile; from v9.delta import isolation as I; p = I.probe(); out = {'available': p['available'], 'reason': p.get('reason')}\n"
                    "if p['available']:\n"
                    "    I.capability(refresh=True); out['csv'] = I.csv_dicts('a,b\\n1,2\\n'); b = io.BytesIO(); z = zipfile.ZipFile(b, 'w'); z.writestr('m.json', '{}'); z.close()\n"
                    "    out['zip'] = type(I.open_zip(b.getvalue())).__name__\n"
                    "print(json.dumps(out))")
            env = {"HOME": os.environ.get("HOME", td), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "TMPDIR": td}
            r = subprocess.run([str(v / "bin" / "python"), "-I", "-B", "-c", code], capture_output=True, text=True, env=env, cwd=td, timeout=180)
            self.assertEqual(r.returncode, 0, r.stderr[-1500:])
            out = json.loads(r.stdout.strip().splitlines()[-1])
            self.assertTrue(out["available"], out)
            self.assertEqual(out["csv"], [{"a": "1", "b": "2"}]); self.assertEqual(out["zip"], "ZipArchive")


if __name__ == "__main__":
    unittest.main()
