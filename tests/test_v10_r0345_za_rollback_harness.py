"""R03-45 worker za: the operation-B observation harness, rerunnable by the lead at integration. Worker check (Claude).

Opt-in (it runs the installed sealed readers, R03-21F..R03-44C, on throwaway copies; it never opens a live workspace and never writes to a venv):
    YUCLAW_ROLLBACK_HARNESS=<evidence_r0345_*/za> python3 -m pytest tests/test_v10_r0345_za_rollback_harness.py
Without the variable (or without the sealed venvs on this machine) the test is skipped, never passed. See za/RERUN.md."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
EV = os.environ.get("YUCLAW_ROLLBACK_HARNESS")


@unittest.skipUnless(EV and (pathlib.Path(EV) / "scripts/rollback_b.py").is_file(), "opt-in: set YUCLAW_ROLLBACK_HARNESS to the za evidence folder (sealed readers needed)")
class Harness(unittest.TestCase):
    def test_every_prediction_matches_the_installed_older_readers(self):
        work = pathlib.Path(tempfile.mkdtemp(prefix="za_rb_")); out = work / "ROLLBACK_B.json"
        r = subprocess.run([sys.executable, "-B", str(pathlib.Path(EV) / "scripts/rollback_b.py"), str(ROOT), str(work / "w"), str(out)],
                           capture_output=True, text=True, cwd=work, timeout=3000)
        s = json.loads(out.read_text())["summary"]
        self.assertEqual((r.returncode, s["disagree"], s["copies_unchanged"]), (0, [], True), r.stderr[-2000:])
        self.assertTrue(all(v == 0 for v in s["fresh_exits"].values()), s["fresh_exits"])


if __name__ == "__main__":
    unittest.main()
