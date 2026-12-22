"""R03-24 rollback-helper repair (CODEX-R0323-ROLLBACK-01, plus R0324-ROLLBACK-02/03 found in the separate-implementer review).
Fictional, disposable artifacts only.

02  a reused environment is refused BEFORE anything from it is started when its interpreter start-up is not this checker's own:
    a path-configuration file next to the interpreter (honoured even under -I -S), a pyvenv.cfg home redirected to a directory
    carrying a standard-library landmark, a replaced/wrapped interpreter, a repeated pyvenv.cfg key, system site-packages, a second
    pyvenv.cfg; a harmless marker proves nothing ran
03  mac_check.sh never executes the older candidate's install.sh, and accepts only an older runtime listed exactly (wheel + pins)
    in mac_handoff/ROLLBACK_REFERENCES.json; the result records the candidate and older-runtime identities
(the end-to-end helper cases run against sealed candidates: evidence_r0324_rollback_*/review)
"""
import importlib.util, json, os, pathlib, re, shutil, subprocess, sys, unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
HELPERS = pathlib.Path(os.environ.get("YUCLAW_HANDOFF_SOURCE", str(ROOT / "tools/candidate_handoff")))
_spec = importlib.util.spec_from_file_location("_r0322h", ROOT / "tests" / "test_v10_r0322h_repairs.py")
_m = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(_m)
STDLIB = pathlib.Path(os.__file__).resolve().parent


class InterpreterStart(_m.Synthetic):
    def poisoned_stdlib(self):
        """a directory that makes any interpreter loading it write the marker (encodings runs at every start)"""
        d = self.root / "poisoned lib é"; enc = d / "encodings"
        shutil.copytree(STDLIB / "encodings", enc, ignore=shutil.ignore_patterns("__pycache__"))
        (enc / "__init__.py").write_text((enc / "__init__.py").read_text() + f"\nimport pathlib as _p; _p.Path({str(self.marker)!r}).write_text('ran')\n")
        return d

    def assertRefusedBeforeStart(self, needle):
        r = self.assertBlocked(needle)
        self.assertEqual(r["venv"]["state"], "INTERPRETER_START_NOT_TRUSTED")
        self.assertFalse(self.marker.exists(), "something from the environment ran before it was refused")
        return r

    def test_clean_environment_start_is_verified(self):
        rc, r = self.run_check(); self.assertEqual(rc, 0)
        self.assertEqual(r["venv"]["interpreter_start"]["state"], "INTERPRETER_START_VERIFIED")

    def test_path_configuration_file_next_to_interpreter(self):
        d = self.poisoned_stdlib()
        (self.env / "bin" / "python._pth").write_text(f"{d}\n{STDLIB}\n{STDLIB / 'lib-dynload'}\n")
        self.assertRefusedBeforeStart("python._pth:PATH_CONFIGURATION_FILE")

    def test_path_configuration_file_in_environment_root(self):
        (self.env / "python312._pth").write_text("/nonexistent\n")
        self.assertRefusedBeforeStart("python312._pth:PATH_CONFIGURATION_FILE")

    def test_home_redirected_to_a_library_landmark(self):
        home = self.root / "home é"; lib = home / "lib" / ("python%d.%d" % sys.version_info[:2]); lib.mkdir(parents=True)
        d = self.poisoned_stdlib()
        for e in STDLIB.iterdir():
            if e.name not in ("encodings", "site-packages", "dist-packages"):
                (lib / e.name).symlink_to(e)
        (lib / "encodings").symlink_to(d / "encodings"); (home / "bin").mkdir(); (home / "bin" / "python3").symlink_to(os.path.realpath(sys.executable))
        cfg = self.env / "pyvenv.cfg"
        cfg.write_text("".join(("home = " + str(home / "bin") + "\n") if l.startswith("home") else l + "\n" for l in cfg.read_text().splitlines()))
        self.assertRefusedBeforeStart("PYVENV_HOME_IS_NOT_THE_CHECKING_PYTHON")

    def test_replaced_interpreter(self):
        py = self.env / "bin" / "python"; real = os.path.realpath(py); py.unlink()
        py.write_text(f"#!/bin/sh\necho ran > '{self.marker}'\nexec '{real}' \"$@\"\n"); py.chmod(0o755)
        self.assertRefusedBeforeStart("INTERPRETER_IS_NOT_THE_CHECKING_PYTHON")

    def test_repeated_key_system_site_and_second_cfg(self):
        cfg = self.env / "pyvenv.cfg"; base = cfg.read_text()
        cfg.write_text(base + "home = /usr/bin\n"); self.assertRefusedBeforeStart("PYVENV_CFG_REPEATED_KEY:home")
        cfg.write_text(base.replace("include-system-site-packages = false", "include-system-site-packages = true")); self.assertRefusedBeforeStart("SYSTEM_SITE_PACKAGES_ENABLED")
        cfg.write_text(base); (self.env / "bin" / "pyvenv.cfg").write_text(base); self.assertRefusedBeforeStart("SECOND_PYVENV_CFG")


class HelperText(unittest.TestCase):
    def setUp(self):
        self.sh = (HELPERS / "mac_check.sh").read_text()

    def test_old_install_script_is_never_executed(self):
        code = "\n".join(l for l in self.sh.splitlines() if not l.lstrip().startswith("#"))
        self.assertNotRegex(code, r'"\$old/install\.sh"')
        self.assertIn('-I -m venv "$target/old_venv"', code)
        self.assertIn("--require-hashes", code)

    def test_reused_old_environment_checked_before_recovery(self):
        i = self.sh.index('--venv "$target/old_venv"'); j = self.sh.index('--old-py "$target/old_venv/bin/python"')
        self.assertLess(i, j); self.assertIn("|| fail OLD_INSTALLED_PREFLIGHT_BLOCKED", self.sh[i:j])

    def test_old_identity_is_a_reference_runtime(self):
        refs = json.loads((HELPERS / "ROLLBACK_REFERENCES.json").read_text())["references"]
        self.assertTrue(refs and all(re.fullmatch(r"[0-9a-f]{64}", r["wheel_sha256"]) and r["pins"] for r in refs))
        self.assertIn("OLD_RUNTIME_NOT_A_KNOWN_REFERENCE", self.sh)
        self.assertLess(self.sh.index("OLD_RUNTIME_NOT_A_KNOWN_REFERENCE"), self.sh.index('-I -m venv "$target/old_venv"'))

    def test_every_python_call_is_isolated(self):
        """every command whose program is a Python interpreter starts with -I (a path test or an argument value is not a command)"""
        seen = 0
        for l in self.sh.splitlines():
            if l.strip().startswith("#"):
                continue
            for seg in re.split(r"(?:;|&&|\|\||\(|\bthen\b|\bif\b|\|)", l):
                words = seg.split()
                if len(words) >= 2 and re.search(r'python3?"?$', words[0]) and words[0] != "[":
                    seen += 1
                    self.assertEqual(words[1], "-I", l)
        self.assertGreater(seen, 4)  # an invariant (also true of the R03-22H helper), not the regression itself

if __name__ == "__main__":
    unittest.main()
