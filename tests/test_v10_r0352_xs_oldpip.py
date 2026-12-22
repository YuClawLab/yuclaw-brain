"""R03-52 xs (R0352-XS-OLDPIP-01), found by the full suite on 49f14d1d: the R03-52 installer identity check relied on the wheel digest pip
writes into direct_url.json. pip 23.0.1 (the pip of a Python 3.10 venv on Spark; older pips on other computers alike) records no digest for a
local wheel ("archive_info": {}), so a correct install was refused INSTALLED_WHEEL_NOT_LISTED (exit 4) and the printed re-check command could
never pass. The fix compares the installed package's content with the listed wheel's content when no digest is recorded, and prints a re-check
command that names the wheel file. A changed installed file is still refused. Independent expected values: the wheel bytes built here.
Also: the installer's own Python lines stay isolated (-I) and the product reads an operator-given wheel only through the confined reader."""
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
HELPERS = pathlib.Path(os.environ.get("YUCLAW_HANDOFF_SOURCE", str(ROOT / "tools/candidate_handoff")))
PY310 = shutil.which("python3.10")


def wheel(files, name="yuclaw", version="9.1.0"):
    import base64, io
    di = f"{name}-{version}.dist-info"; rows = []; b = io.BytesIO()
    allf = dict(files); allf[f"{di}/METADATA"] = f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n".encode(); allf[f"{di}/WHEEL"] = b"Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    with zipfile.ZipFile(b, "w") as z:
        for n, data in allf.items():
            z.writestr(n, data); rows.append(f"{n},sha256={base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b'=').decode()},{len(data)}")
        rows.append(f"{di}/RECORD,,"); z.writestr(f"{di}/RECORD", "\n".join(rows) + "\n")
    return b.getvalue()


@unittest.skipUnless(PY310, "python3.10 not on PATH (its pip records no wheel digest)")
class InstallerWithPipThatRecordsNoDigest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.t = pathlib.Path(self.tmp.name)
        self.whl = wheel({"zz_r0352_oldpip/__init__.py": b"X = 1\n"}); self.sha = hashlib.sha256(self.whl).hexdigest()
        c = self.c = self.t / "R03-99C_fictional é"
        for d in ("wheel", "mac_handoff", "pins", "wheelhouse"):
            (c / d).mkdir(parents=True)
        shutil.copy(HELPERS / "install.sh", c / "install.sh"); shutil.copy(HELPERS / "preflight.py", c / "mac_handoff/preflight.py")
        (c / "wheel/yuclaw-9.1.0-py3-none-any.whl").write_bytes(self.whl)
        dep = wheel({"fictdep_r0352o/__init__.py": b""}, "fictdep", "1.0"); (c / "wheelhouse/fictdep-1.0-py3-none-any.whl").write_bytes(dep)
        (c / "pins/runtime.lock").write_text(f"wheelhouse/fictdep-1.0-py3-none-any.whl --hash=sha256:{hashlib.sha256(dep).hexdigest()}\n")
        (c / "CANDIDATE.json").write_text(json.dumps({"commit": "e" * 40, "wheel": {"sha256": self.sha}}))
        (c / "SHA256SUMS").write_text(self.sha + "  wheel/yuclaw-9.1.0-py3-none-any.whl\n")
        shim = self.t / "shim"; shim.mkdir(); (shim / "python3").symlink_to(PY310)           # `python3` is a Python 3.10 (pip 23.0.x)
        self.env = {"PATH": f"{shim}:/usr/bin:/bin", "HOME": os.environ.get("HOME", "/tmp"), "LANG": "C.UTF-8"}

    def tearDown(self):
        self.tmp.cleanup()

    def install(self, target):
        return subprocess.run(["/bin/sh", str(self.c / "install.sh"), str(target)], cwd=str(self.t), env=self.env, capture_output=True, text=True, timeout=600)

    def test_correct_install_is_accepted_and_names_the_wheel_file_for_the_recheck(self):
        p = self.install(self.t / "env ü")
        self.assertEqual(p.returncode, 0, p.stderr[-1500:])
        du = next((self.t / "env ü").glob("lib/*/site-packages/yuclaw-9.1.0.dist-info/direct_url.json"))
        self.assertFalse((json.loads(du.read_text()).get("archive_info") or {}).get("hashes"), "this pip records a digest: the case is not exercised")
        self.assertIn(f"installed build: candidate R03-99C_fictional é (commit eeeeeeeeeeee); wheel sha256 {self.sha}", p.stdout)
        self.assertIn("installed --expect-wheel " + str(self.c / "wheel/yuclaw-9.1.0-py3-none-any.whl"), p.stdout)

    def test_installed_content_that_is_not_the_listed_wheel_is_refused(self):
        # the listed wheel's digest is right, but pip installs a different one: the folder's wheel is swapped after the pre-install digest check
        other = wheel({"zz_r0352_oldpip/__init__.py": b"X = 2\n"})
        sh = (self.c / "install.sh").read_text()
        marker = '"$target/bin/python" -I -m pip install --no-deps --no-index --quiet "$here/wheel/yuclaw-9.1.0-py3-none-any.whl"'
        self.assertEqual(sh.count(marker), 1)
        sw = self.t / "swap" / "yuclaw-9.1.0-py3-none-any.whl"; sw.parent.mkdir(); sw.write_bytes(other)       # outside the folder, a valid wheel name
        sh = sh.replace(marker, f'"$target/bin/python" -I -m pip install --no-deps --no-index --quiet "{sw}"')
        (self.c / "install.sh").write_text(sh)
        p = self.install(self.t / "env swapped")
        self.assertEqual(p.returncode, 4, p.stdout + p.stderr)
        self.assertIn("INSTALLED_WHEEL_NOT_LISTED", p.stderr)


class InstallerLinesStayIsolated(unittest.TestCase):
    def test_every_python_line_of_the_installer_is_isolated(self):
        for line in (HELPERS / "install.sh").read_text().splitlines():
            if "python" in line and not line.lstrip().startswith("#"):
                import re
                if re.search(r"\bpython3?\b|bin/python", line):
                    self.assertIn(" -I ", line + " ", line)


class WheelReadThroughTheConfinedReader(unittest.TestCase):
    def test_build_identity_has_no_direct_zip_read(self):
        from v9.delta import build_identity as _bi                                   # R03-52 xv: the imported product's source, not <tests>/..
        src = pathlib.Path(_bi.__file__).read_text()
        self.assertNotIn("zipfile.ZipFile(", src, "an operator-given wheel must be opened through the confined reader (isolation.open_zip)")


if __name__ == "__main__":
    unittest.main()
