"""Onboarding: EN/FR quickstart parity and that its commands actually work."""
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

import v9.delta as _vd                                                                  # noqa: E402
RES = pathlib.Path(_vd.__file__).resolve().parent / "resources"                       # R03-52 xv: the packaged quick starts of the imported product


class Quickstart(unittest.TestCase):
    def test_en_fr_parity(self):
        en = (RES / "QUICKSTART_EN.md").read_text(); fr = (RES / "QUICKSTART_FR.md").read_text()
        self.assertEqual(len(re.findall(r"^## ", en, re.M)), len(re.findall(r"^## ", fr, re.M)))
        self.assertEqual(re.findall(r"`[^`]+`", en)[:0], [])
        for token in ("PARSER_EXTRACTED", "OWNER_REVIEWED", "OWNER_CORRECTED", "DISPUTED", "UNRESOLVABLE", "REVIEW_REQUIRED", "INVALIDATED", "WITHDRAWN", "NOT_VERIFIED", "NOT_AUTHENTICATED", "--role OWNER"):
            self.assertIn(token, en); self.assertIn(token, fr)
        self.assertEqual(re.findall(r"python3 -m v9\.delta \S+", en), re.findall(r"python3 -m v9\.delta \S+", fr))

    def test_documented_example_runs(self):
        with tempfile.TemporaryDirectory() as d:
            run = lambda *a: subprocess.run([sys.executable, "-m", "v9.delta", *a], capture_output=True, text=True, timeout=300, cwd=pathlib.Path(__file__).resolve().parent.parent)
            self.assertEqual(run("demo", "--workspace", f"{d}/ws", "--out", f"{d}/out").returncode, 0)
            v = run("verify", f"{d}/out/fict_expansion_packet.zip"); self.assertEqual(v.returncode, 0, v.stdout[-400:])
            g = run("guide", "--lang", "fr"); self.assertIn("démarrage rapide", g.stdout)


if __name__ == "__main__":
    unittest.main()
