"""R03-48 lead (R0348-LEAD-ISO-SUNPATH-01): with a temp folder whose path is long (unix-socket paths are limited to 107 bytes on Linux,
103 on macOS) the confined reader's probe failed (OSError on bind), so the reader was reported unavailable and every document import was
refused. The probe must still pass, still observe the unix-socket denial, and leave no folder behind."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
LINUX_LANDLOCK = sys.platform == "linux" and os.path.exists("/sys/kernel/security/lsm") and "landlock" in open("/sys/kernel/security/lsm").read()


@unittest.skipUnless(LINUX_LANDLOCK, "the confined reader is implemented for Linux with Landlock")
class LongTempFolder(unittest.TestCase):
    def test_reader_available_with_a_long_tmpdir(self):
        with tempfile.TemporaryDirectory() as td:
            long_ = pathlib.Path(td) / ("deep-folder-name-" * 5); long_.mkdir()
            self.assertGreater(len(str(long_)), 100)
            # R03-49 lead: record only the folders THIS probe creates (other processes' probes also create yi-* folders in /tmp)
            code = ("import json, os, tempfile; made = []; _mk = tempfile.mkdtemp\n"
                    "def mk(*a, **k):\n    d = _mk(*a, **k); made.append(d); return d\n"
                    "tempfile.mkdtemp = mk\n"
                    "from v9.delta import isolation as I; c = I.capability(refresh=True); "
                    "o = json.dumps(c); print(json.dumps({'available': c.get('available'), 'reason': c.get('reason'), 'unix_denied': 'unix_connect_listener\": \"DENIED' in o, "
                    "'made': made, 'left': [d for d in made if os.path.exists(d)]}))")
            env = dict(os.environ, TMPDIR=str(long_), PYTHONPATH=os.pathsep.join(filter(None, (str(ROOT), os.environ.get("PYTHONPATH")))))
            r = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, env=env, cwd=td, timeout=120)
            self.assertEqual(r.returncode, 0, r.stderr[-800:])
            out = json.loads(r.stdout.strip().splitlines()[-1])
            self.assertTrue(out["available"], out); self.assertTrue(out["unix_denied"], out)
            self.assertEqual(os.listdir(long_), [])
            self.assertTrue(any(os.path.basename(d).startswith("yi-") for d in out["made"]), out)       # the short unix-socket folder was used
            self.assertEqual(out["left"], [], out)                                                      # and removed


if __name__ == "__main__":
    unittest.main()
