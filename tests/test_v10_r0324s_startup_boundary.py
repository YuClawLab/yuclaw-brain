"""R03-24S startup boundary (CODEX-R0324-STARTUP-01; worker-authored tests, worker evidence).

An existing environment folder is never installed into: a missing, non-executable or dangling interpreter does not make a non-empty
folder safe, because recreating the interpreter starts the folder's retained start-up files (*.pth, sitecustomize, path configuration).
  install.sh   accepts only an absent target or an empty directory; refuses a non-empty folder, a link, a file (typed, rc 2, nothing written);
               resolves a relative target against the caller's working directory
  mac_check.sh classifies venv and old_venv from the file system alone (ABSENT / EMPTY / PRESENT / typed refusal) before anything runs;
               a refusal writes FAIL with the reason and what to do, never runs recovery, and leaves the folder's bytes unchanged
Fictional, disposable folders and harmless markers only. Cases that install need a sealed candidate folder to copy (YUCLAW_R0324S_CANDIDATE,
default: the R03-24Q candidate on Spark) and the R03-21F reference runtime; without them those cases are skipped, never passed.
(the end-to-end cases on the sealed successors: evidence_r0324s_startup_*/review)
"""
import hashlib, json, os, pathlib, shutil, subprocess, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
HELPERS = pathlib.Path(os.environ.get("YUCLAW_HANDOFF_SOURCE", str(ROOT / "tools/candidate_handoff")))
V10 = pathlib.Path("/nonexistent/yuclaw-test-home/yuclaw_test_archive/20261029/run/v10/candidates")
CAND = pathlib.Path(os.environ.get("YUCLAW_R0324S_CANDIDATE", str(V10 / "R03-24Q_4675c7e9d9f0")))
OLD = pathlib.Path(os.environ.get("YUCLAW_R0324S_OLD", str(V10 / "R03-21F_526046b65045")))
PY = os.path.realpath(sys.executable)


def digest(p):
    p = pathlib.Path(p)
    if p.is_symlink(): return ("L", os.readlink(p))
    if not p.is_dir(): return ("F", p.read_bytes(), p.stat().st_mode)
    h = hashlib.sha256()
    for q in sorted(p.rglob("*")):
        r = str(q.relative_to(p)).encode()
        if q.is_symlink(): h.update(b"L" + r + os.readlink(q).encode())
        elif q.is_file(): h.update(b"F" + r + oct(q.stat().st_mode).encode() + q.read_bytes())
        else: h.update(b"D" + r + oct(q.stat().st_mode).encode())
    return h.hexdigest()


class Base(unittest.TestCase):
    def setUp(self):
        self.root = pathlib.Path(tempfile.mkdtemp(prefix="r0324s "))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.marker = self.root / "MARKER"
        self.bin = self.root / "bin dir"; self.bin.mkdir(); (self.bin / "python3").symlink_to(PY)
        self.env = {"HOME": str(self.root), "LANG": "C.UTF-8", "PATH": f"{self.bin}:/usr/bin:/bin"}

    def damaged_env(self, path, interpreter="missing"):
        """a real environment (no pip, fast) with a marking .pth and a sitecustomize, then its interpreter damaged"""
        subprocess.run([PY, "-I", "-m", "venv", "--without-pip", str(path)], check=True)
        sp = next((path / "lib").glob("python3.*")) / "site-packages"
        (sp / "zz_marker.pth").write_text(f"import pathlib; pathlib.Path({str(self.marker)!r}).write_text('pth ran')\n")
        (sp / "sitecustomize.py").write_text(f"import pathlib; pathlib.Path({str(self.marker)!r}).write_text('sitecustomize ran')\n")
        py = path / "bin" / "python"; py.unlink()
        if interpreter == "nonexecutable":
            shutil.copyfile(PY, py); py.chmod(0o644)
        elif interpreter == "dangling":
            py.symlink_to(self.root / "nowhere" / "python3")
        elif interpreter == "wrapper":
            py.write_text(f"#!/bin/sh\necho ran > '{self.marker}'\nexec {PY} \"$@\"\n"); py.chmod(0o644)
        return path


class InstallTarget(Base):
    """install.sh refusals happen before anything runs, so they need no wheel: a folder holding only install.sh is enough"""
    def installer(self):
        c = self.root / "candidate é"
        if not c.exists():
            c.mkdir(); shutil.copy(HELPERS / "install.sh", c / "install.sh")
        return c

    def run_install(self, target, cwd=None):
        return subprocess.run(["/bin/sh", str(self.installer() / "install.sh"), str(target)], cwd=cwd or str(self.root), env=self.env, capture_output=True, text=True, timeout=120)

    def assertRefused(self, target, code, watched=None):
        watched = watched or target; before = digest(watched)
        p = self.run_install(target)
        self.assertEqual(p.returncode, 2, p.stderr); self.assertIn(code, p.stderr); self.assertIn("remove it yourself", p.stderr)
        self.assertEqual(digest(watched), before, "the refused folder changed"); self.assertFalse(self.marker.exists(), "start-up code ran")

    def test_damaged_environment_missing_interpreter(self):
        self.assertRefused(self.damaged_env(self.root / "env é"), "TARGET_NOT_EMPTY")

    def test_damaged_environment_nonexecutable_interpreter(self):
        self.assertRefused(self.damaged_env(self.root / "env é", "nonexecutable"), "TARGET_NOT_EMPTY")

    def test_damaged_environment_dangling_interpreter(self):
        self.assertRefused(self.damaged_env(self.root / "env é", "dangling"), "TARGET_NOT_EMPTY")

    def test_damaged_environment_path_configuration(self):
        t = self.damaged_env(self.root / "env é"); (t / "bin" / "python._pth").write_text(str(self.root) + "\n")
        self.assertRefused(t, "TARGET_NOT_EMPTY")

    def test_folder_with_user_files(self):
        t = self.root / "my folder"; t.mkdir(); (t / ".hidden note").write_text("mine\n")
        self.assertRefused(t, "TARGET_NOT_EMPTY")

    def test_link(self):
        real = self.root / "real empty"; real.mkdir(); t = self.root / "link"; t.symlink_to(real)
        self.assertRefused(t, "TARGET_IS_A_LINK", watched=real)
        self.assertRefused(str(t) + "/", "TARGET_IS_A_LINK", watched=real)

    def test_file(self):
        t = self.root / "a file"; t.write_text("mine\n"); self.assertRefused(t, "TARGET_NOT_A_DIRECTORY")

    @unittest.skipIf(os.geteuid() == 0, "root reads any folder")
    def test_unreadable(self):
        t = self.root / "locked"; t.mkdir(); (t / "x").write_text("x"); t.chmod(0o000)
        self.addCleanup(t.chmod, 0o755)
        p = self.run_install(t); self.assertEqual(p.returncode, 2); self.assertIn("TARGET_UNREADABLE", p.stderr)


@unittest.skipUnless((CAND / "wheel").is_dir() and (OLD / "wheel").is_dir(), "needs a sealed candidate folder and the R03-21F reference to copy")
class WithCandidate(Base):
    """a disposable copy of a sealed candidate with the helpers under test placed over it"""
    def setUp(self):
        super().setUp()
        self.cand = self.root / "candidate copy é"; shutil.copytree(CAND, self.cand, symlinks=True)
        for f, d in (("install.sh", "install.sh"), ("mac_check.sh", "mac_handoff/mac_check.sh")):
            shutil.copy(HELPERS / f, self.cand / d); (self.cand / d).chmod(0o755)

    def mac_check(self, target, old=True):
        a = ["/bin/sh", str(self.cand / "mac_handoff" / "mac_check.sh"), str(target)] + (["--old", str(OLD)] if old else [])
        p = subprocess.run(a, cwd=str(self.root), env=self.env, capture_output=True, text=True, timeout=900)
        return p, json.loads((pathlib.Path(target) / "MAC_CHECK_RESULT.json").read_text())

    def test_relative_install_target(self):
        cwd = self.root / "caller dir"; cwd.mkdir()
        p = subprocess.run(["/bin/sh", str(self.cand / "install.sh"), "rel target é"], cwd=str(cwd), env=self.env, capture_output=True, text=True, timeout=300)
        self.assertEqual(p.returncode, 0, p.stderr); self.assertTrue(os.access(cwd / "rel target é" / "bin" / "python", os.X_OK))
        self.assertFalse((self.cand / "rel target é").exists())

    def test_empty_install_target(self):
        t = self.root / "empty é"; t.mkdir()
        p = subprocess.run(["/bin/sh", str(self.cand / "install.sh"), str(t)], env=self.env, capture_output=True, text=True, timeout=300)
        self.assertEqual(p.returncode, 0, p.stderr)

    def refused(self, which, interpreter):
        t = self.root / "check folder é"; t.mkdir()
        (t / "MAC_CHECK_RESULT.json").write_text('{"automated_result": "PASS"}\n')       # a stale PASS must not survive
        if which == "old_venv":
            subprocess.run(["/bin/sh", str(self.cand / "install.sh"), str(t / "venv")], env=self.env, check=True, capture_output=True, timeout=300)
        self.damaged_env(t / which, interpreter); before = digest(t / which)
        p, r = self.mac_check(t)
        code = ("OLD_" if which == "old_venv" else "") + "VENV_EXISTS_WITHOUT_RUNNABLE_INTERPRETER"
        self.assertEqual(p.returncode, 2, p.stderr); self.assertEqual(r["automated_result"], "FAIL"); self.assertEqual(r["reason"], code)
        self.assertIn("remove it yourself", r["what_to_do"]); self.assertEqual(r["recovery"], "NOT_RUN")
        self.assertFalse((t / "recovery.json").exists()); self.assertEqual(digest(t / which), before); self.assertFalse(self.marker.exists())
        if which == "venv": self.assertFalse((t / "old_venv").exists(), "work continued after the refusal")

    def test_new_environment_missing_interpreter(self): self.refused("venv", "missing")
    def test_new_environment_nonexecutable_interpreter(self): self.refused("venv", "nonexecutable")
    def test_new_environment_nonexecutable_wrapper(self): self.refused("venv", "wrapper")
    def test_old_environment_missing_interpreter(self): self.refused("old_venv", "missing")
    def test_old_environment_dangling_interpreter(self): self.refused("old_venv", "dangling")

    def test_link_and_file_refused(self):
        t = self.root / "check folder é"; t.mkdir(); real = self.root / "elsewhere"; real.mkdir(); (t / "venv").symlink_to(real)
        p, r = self.mac_check(t, old=False); self.assertEqual(r["reason"], "VENV_PATH_IS_A_LINK"); self.assertEqual(list(real.iterdir()), [])
        (t / "venv").unlink(); (t / "venv").write_text("mine\n")
        p, r = self.mac_check(t, old=False); self.assertEqual(r["reason"], "VENV_PATH_NOT_A_DIRECTORY"); self.assertEqual((t / "venv").read_text(), "mine\n")

    def test_fresh_then_reuse_then_restore(self):
        t = self.root / "check folder é"
        p, r = self.mac_check(t); self.assertEqual((p.returncode, r["automated_result"]), (0, "PASS"), p.stderr[-800:])
        p, r = self.mac_check(t); self.assertEqual((p.returncode, r["automated_result"]), (0, "PASS"), p.stderr[-800:])
        shutil.rmtree(t / "old_venv"); self.damaged_env(t / "old_venv")
        p, r = self.mac_check(t); self.assertEqual(r["reason"], "OLD_VENV_EXISTS_WITHOUT_RUNNABLE_INTERPRETER")
        shutil.rmtree(t / "old_venv")                                                       # the documented recovery
        p, r = self.mac_check(t); self.assertEqual((p.returncode, r["automated_result"]), (0, "PASS"), p.stderr[-800:]); self.assertFalse(self.marker.exists())


class HelperText(unittest.TestCase):
    def test_no_install_gate_on_a_missing_interpreter(self):
        s = (HELPERS / "mac_check.sh").read_text()
        self.assertNotIn('[ ! -x "$target/venv/bin/python" ]', s); self.assertNotIn('[ ! -x "$target/old_venv/bin/python" ]', s)
        i = s.index('state="$(env_state "$target/venv")"'); self.assertLess(i, s.index('"$here/install.sh" "$target/venv"'))
        j = s.index('state="$(env_state "$target/old_venv")"'); self.assertLess(j, s.index('python3 -I -m venv "$target/old_venv"'))

    def test_installer_checks_target_before_anything_runs(self):
        s = (HELPERS / "install.sh").read_text(); k = s.index("refuse TARGET_NOT_EMPTY")
        self.assertLess(k, s.index('python3 -I -m venv "$target"'))
        if "--ownership-only" in s: self.assertLess(k, s.index("--ownership-only"))


if __name__ == "__main__":
    unittest.main()
