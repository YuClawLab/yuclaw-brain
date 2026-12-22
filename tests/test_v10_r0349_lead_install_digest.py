"""R03-49 lead (R0349-LEAD-INSTALL-DIGEST-01; found by the corruption control on R03-49C_7c9c1a84219e): install.sh installed the product
wheel without comparing it with the folder's SHA256SUMS. A damaged wheel ended in a pip traceback after the environment was created; a changed
but well-formed wheel would have installed silently. Now the wheel's digest is checked before anything is written: a changed wheel is refused
WHEEL_DIGEST_MISMATCH, a folder without the listing WHEEL_DIGEST_UNKNOWN, and the target folder is not created. Fictional folders only.
Fails on 7c9c1a84."""
import hashlib, io, os, pathlib, shutil, subprocess, sys, tempfile, unittest, zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
HELPERS = pathlib.Path(os.environ.get("YUCLAW_HANDOFF_SOURCE", str(ROOT / "tools/candidate_handoff")))
NAME = "wheel/yuclaw-9.1.0-py3-none-any.whl"
CLEAN = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": os.environ.get("HOME", "/tmp"), "LANG": "C.UTF-8"}


def fake_wheel(text):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("fictional_r0349/__init__.py", text)
        z.writestr("yuclaw-9.1.0.dist-info/METADATA", "Metadata-Version: 2.1\nName: yuclaw\nVersion: 9.1.0\n")
        z.writestr("yuclaw-9.1.0.dist-info/WHEEL", "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n")
        z.writestr("yuclaw-9.1.0.dist-info/RECORD", "fictional_r0349/__init__.py,,\n")
    return b.getvalue()


class InstallerChecksTheWheel(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = pathlib.Path(self.tmp.name)
        self.c = self.root / "candidate copy é"; (self.c / "wheel").mkdir(parents=True); (self.c / "mac_handoff").mkdir()
        shutil.copy(HELPERS / "install.sh", self.c / "install.sh"); shutil.copy(HELPERS / "preflight.py", self.c / "mac_handoff/preflight.py")
        self.listed = fake_wheel("x = 1\n"); (self.c / NAME).write_bytes(self.listed)
        (self.c / "SHA256SUMS").write_text(hashlib.sha256(self.listed).hexdigest() + "  " + NAME + "\n")
        self.target = self.root / "new venv ü"

    def tearDown(self):
        self.tmp.cleanup()

    def run_(self):
        return subprocess.run(["/bin/sh", str(self.c / "install.sh"), str(self.target)], cwd=str(self.root), env=CLEAN, capture_output=True, text=True, timeout=300)

    def test_changed_well_formed_wheel_is_refused_before_writing(self):
        (self.c / NAME).write_bytes(fake_wheel("x = 2  # changed\n"))
        p = self.run_()
        self.assertEqual(p.returncode, 2, p.stderr); self.assertIn("WHEEL_DIGEST_MISMATCH", p.stderr); self.assertIn("Nothing was written", p.stderr)
        self.assertFalse(self.target.exists())
        self.assertNotIn("Traceback", p.stderr)

    def test_damaged_wheel_is_refused_before_writing(self):
        b = bytearray(self.listed); b[len(b) // 2] ^= 1; (self.c / NAME).write_bytes(bytes(b))
        p = self.run_()
        self.assertEqual(p.returncode, 2, p.stderr); self.assertIn("WHEEL_DIGEST_MISMATCH", p.stderr); self.assertFalse(self.target.exists())

    def test_folder_without_listing_is_refused(self):
        (self.c / "SHA256SUMS").unlink()
        p = self.run_()
        self.assertEqual(p.returncode, 2, p.stderr); self.assertIn("WHEEL_DIGEST_UNKNOWN", p.stderr); self.assertFalse(self.target.exists())

    def test_payload_listing_is_checked_too(self):
        import json
        (self.c / "SHA256SUMS").unlink()
        (self.c / "PAYLOAD.json").write_text(json.dumps({"files": [{"path": NAME, "sha256": "0" * 64}]}))
        p = self.run_()
        self.assertEqual(p.returncode, 2, p.stderr); self.assertIn("WHEEL_DIGEST_MISMATCH", p.stderr); self.assertFalse(self.target.exists())

    def test_disagreeing_listings_are_refused(self):
        import json
        (self.c / "PAYLOAD.json").write_text(json.dumps({"files": [{"path": NAME, "sha256": "0" * 64}]}))
        p = self.run_()
        self.assertEqual(p.returncode, 2, p.stderr); self.assertIn("WHEEL_DIGEST_MISMATCH", p.stderr)

    def test_listed_wheel_passes_the_check(self):
        p = self.run_()      # goes on to create the environment; the fictional folder has no pins, so pip stops later: not a digest refusal
        self.assertNotIn("WHEEL_", p.stderr)
        self.assertTrue(self.target.exists())


if __name__ == "__main__":
    unittest.main()
