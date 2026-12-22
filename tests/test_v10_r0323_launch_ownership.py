"""R03-23 section 7: (1) destination ownership is checked across the wheels BEFORE install (synthetic collision negative controls:
exact, case-folded and Unicode-normalised overlaps; a console-script clash; a namespace root shared without file overlap is fine);
(2) the launch guard refuses a runtime that does not implement what a workspace uses, in EN/FR, without writing, and starts a
compatible one. Fictional, disposable artifacts; fake runtimes are tiny scripts that report fixed capabilities."""
import hashlib, json, os, pathlib, shutil, stat, subprocess, sys, tempfile, unittest, zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
HELPERS = pathlib.Path(os.environ.get("YUCLAW_HANDOFF_SOURCE", str(ROOT / "tools/candidate_handoff")))
CLEAN = {"HOME": os.environ.get("HOME", "/tmp"), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}


def wheel(path, name, files, entry_points=None):
    di = f"{name}-1.0.dist-info"
    with zipfile.ZipFile(path, "w") as z:
        for p, d in files.items():
            z.writestr(p, d)
        z.writestr(f"{di}/METADATA", f"Metadata-Version: 2.1\nName: {name}\nVersion: 1.0\n")
        if entry_points:
            z.writestr(f"{di}/entry_points.txt", "[console_scripts]\n" + "".join(f"{k} = {v}\n" for k, v in entry_points.items()))
    return path


class Ownership(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup); self.c = pathlib.Path(self.t.name) / "cand"
        for sub in ("wheel", "wheelhouse", "pins"):
            (self.c / sub).mkdir(parents=True)

    def run_(self, main_files, dep_files, main_ep=None, dep_ep=None):
        wheel(self.c / "wheel/yuclaw-9.1.0-py3-none-any.whl", "yuclaw", main_files, main_ep)
        d = wheel(self.c / "wheelhouse/depx-1.0-py3-none-any.whl", "depx", dep_files, dep_ep)
        (self.c / "pins/runtime.lock").write_text(f"wheelhouse/{d.name} --hash=sha256:{hashlib.sha256(d.read_bytes()).hexdigest()}\n")
        p = subprocess.run([sys.executable, "-I", str(HELPERS / "preflight.py"), "--candidate", str(self.c), "--ownership-only"], capture_output=True, text=True, env=CLEAN, timeout=60)
        return p.returncode, json.loads(p.stdout)

    def test_disjoint_wheels_and_shared_namespace_root_pass(self):
        rc, r = self.run_({"v9/__init__.py": "", "nsroot/a.py": ""}, {"depx/__init__.py": "", "nsroot/b.py": ""})
        self.assertEqual((rc, r["ownership"]["state"]), (0, "NO_OVERLAP_AMONG_THESE_WHEELS"))

    def test_exact_case_folded_and_unicode_overlaps_are_refused(self):
        for mine, theirs in (("tools/x.py", "tools/x.py"), ("Tools/X.py", "tools/x.py"), ("café/m.py", "café/m.py")):
            rc, r = self.run_({mine: "a"}, {theirs: "b"})
            self.assertEqual((rc, r["ownership"]["state"]), (1, "OVERLAP_REFUSED"), (mine, theirs))

    def test_console_script_and_data_script_clash_is_refused(self):
        rc, r = self.run_({"v9/__init__.py": ""}, {"depx/__init__.py": "", "depx-1.0.data/scripts/yuclaw": "#!/bin/sh\n"}, main_ep={"yuclaw": "v9:main"})
        self.assertEqual(rc, 1); self.assertIn("bin/yuclaw", r["ownership"]["overlaps"])

    def test_unreadable_wheel_is_incomplete_not_clean(self):
        (self.c / "wheel/yuclaw-9.1.0-py3-none-any.whl").write_bytes(b"not a zip"); (self.c / "pins/runtime.lock").write_text("")
        p = subprocess.run([sys.executable, "-I", str(HELPERS / "preflight.py"), "--candidate", str(self.c), "--ownership-only"], capture_output=True, text=True, env=CLEAN, timeout=60)
        self.assertEqual(p.returncode, 1); self.assertEqual(json.loads(p.stdout)["ownership"]["state"], "COLLISION_ASSESSMENT_INCOMPLETE")

    def test_install_sh_refuses_before_writing(self):
        self.run_({"tools/x.py": "a"}, {"tools/x.py": "b"}); shutil.copy(HELPERS / "install.sh", self.c / "install.sh"); (self.c / "mac_handoff").mkdir(); shutil.copy(HELPERS / "preflight.py", self.c / "mac_handoff/preflight.py")
        target = pathlib.Path(self.t.name) / "venv"
        p = subprocess.run(["sh", str(self.c / "install.sh"), str(target)], capture_output=True, text=True, env=CLEAN, timeout=120)
        self.assertEqual(p.returncode, 2); self.assertIn("overlapping install destinations", p.stderr); self.assertFalse(target.exists())


class LaunchGuard(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup); r = pathlib.Path(self.t.name)
        self.ws = r / "work space é"; (self.ws / "desk/review").mkdir(parents=True); (self.ws / "desk/DESK.json").write_text("{}")
        recs = [{"kind": "FUNDING_PLAN", "id": "FP-1", "revision": 1, "body": {"semantics": "yuclaw.fplan-semantics/2"}},
                {"kind": "FUNDING_PLAN", "id": "FP-2", "revision": 1, "body": {"semantics": "yuclaw.fplan-semantics/3"}}]
        (self.ws / "desk/review/research.jsonl").write_text("".join(json.dumps(x) + "\n" for x in recs))
        self.old = self.fake(r / "old_python", ["yuclaw.fplan-semantics/1", "yuclaw.fplan-semantics/2"]); self.new = self.fake(r / "new_python", ["yuclaw.fplan-semantics/1", "yuclaw.fplan-semantics/2", "yuclaw.fplan-semantics/3", "yuclaw.research-preparation/1"])

    @staticmethod
    def fake(p, sems):
        p.write_text("#!/bin/sh\necho '" + json.dumps({"package_semantics": sems, "version": "9.1.0"}) + "'\n"); p.chmod(p.stat().st_mode | stat.S_IEXEC); return p

    def check(self, py, lang="en"):
        before = (self.ws / "desk/review/research.jsonl").read_bytes()
        p = subprocess.run([sys.executable, "-I", str(HELPERS / "launch_check.py"), "--workspace", str(self.ws), "--python", str(py), "--lang", lang], capture_output=True, text=True, env=CLEAN, timeout=60)
        self.assertEqual((self.ws / "desk/review/research.jsonl").read_bytes(), before)
        return p.returncode, json.loads(p.stdout)

    def test_older_runtime_is_refused_with_a_route_in_both_languages(self):
        for lang, word in (("en", "cannot open this workspace"), ("fr", "ne peut pas ouvrir cet espace de travail")):
            rc, r = self.check(self.old, lang)
            self.assertEqual((rc, r["state"]), (3, "REFUSED_INCOMPATIBLE_SEMANTICS")); self.assertEqual(r["missing"], ["yuclaw.fplan-semantics/3"])
            self.assertIn(word, r["message"]); self.assertIn("-I -m v9.delta start", r["recovery"]); self.assertTrue(r["workspace_unchanged_by_check"])

    def test_preparation_status_is_a_requirement(self):
        (self.ws / "desk/review/research.jsonl").write_text(""); (self.ws / "desk/ISOLATED_WORKSPACE.json").write_text(json.dumps({"preparation": {"schema": "yuclaw.research-preparation/1"}}))
        self.assertEqual(self.check(self.old)[1]["missing"], ["yuclaw.research-preparation/1"]); self.assertEqual(self.check(self.new)[0], 0)

    def test_compatible_runtime_passes_and_older_compatible_copy_passes_old(self):
        self.assertEqual(self.check(self.new)[1]["state"], "COMPATIBLE")
        (self.ws / "desk/review/research.jsonl").write_text(json.dumps({"kind": "FUNDING_PLAN", "body": {"semantics": "yuclaw.fplan-semantics/2"}}) + "\n")
        self.assertEqual(self.check(self.old)[1]["state"], "COMPATIBLE")

    def test_non_isolated_invocation_and_bad_workspace_are_unusable_input(self):
        p = subprocess.run([sys.executable, str(HELPERS / "launch_check.py"), "--workspace", str(self.ws), "--python", str(self.new)], capture_output=True, text=True, env=CLEAN, timeout=60); self.assertEqual(p.returncode, 2)
        p = subprocess.run([sys.executable, "-I", str(HELPERS / "launch_check.py"), "--workspace", str(self.ws / "nope"), "--python", str(self.new)], capture_output=True, text=True, env=CLEAN, timeout=60); self.assertEqual(p.returncode, 2)


if __name__ == "__main__":
    unittest.main()
