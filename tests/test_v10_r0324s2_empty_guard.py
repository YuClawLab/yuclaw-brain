"""R03-24S2 empty-directory guard (R0324S2-EMPTY-01, a Codex finding; worker-authored tests, worker evidence).

A folder is empty only when it has no entry at all. The R03-24S helpers decided emptiness with `[ -z "$(ls -A DIR)" ]`; command
substitution strips trailing newlines, so a folder holding only newline-named entries was "empty" and was installed into.
  install.sh   refuses TARGET_NOT_EMPTY when either detector sees an entry: `ls -Aq` (non-printable characters shown as "?";
               independent of the shell's glob state) or an existence test over every name except . and .. (dangling links included);
               a folder that cannot be listed or searched is TARGET_UNREADABLE
  mac_check.sh env_state() uses the same rule through has_entries(); nothing in a refused folder is started or changed
Codex's prototype (glob + existence test only) is covered by the noglob and non-searchable cases below, which it does not refuse.
Fictional, disposable folders only. Cases that run mac_check need a sealed candidate folder to copy (YUCLAW_R0324S_CANDIDATE).
"""
import hashlib, json, os, pathlib, shutil, subprocess, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
HELPERS = pathlib.Path(os.environ.get("YUCLAW_HANDOFF_SOURCE", str(ROOT / "tools/candidate_handoff")))
V10 = pathlib.Path("/nonexistent/yuclaw-test-home/yuclaw_test_archive/20261029/run/v10/candidates")
CAND = pathlib.Path(os.environ.get("YUCLAW_R0324S_CANDIDATE", str(V10 / "R03-24Q_4675c7e9d9f0")))
OLD = pathlib.Path(os.environ.get("YUCLAW_R0324S_OLD", str(V10 / "R03-21F_526046b65045")))
PY = os.path.realpath(sys.executable)
SHELLS = [["/bin/sh"]] + ([["/bin/bash", "--posix"]] if os.path.exists("/bin/bash") else [])
NL = "\n"


def digest(p):
    p = pathlib.Path(p)
    if p.is_symlink(): return ("L", os.readlink(p))
    if not p.is_dir(): return ("F", p.read_bytes(), p.stat().st_mode)
    mode = p.stat().st_mode & 0o777; h = hashlib.sha256(oct(mode).encode())
    if mode & 0o500 != 0o500: p.chmod(mode | 0o700)
    try:
        for q in sorted(p.rglob("*")):
            r = os.fsencode(str(q.relative_to(p)))
            if q.is_symlink(): h.update(b"L" + r + os.fsencode(os.readlink(q)))
            elif q.is_file(): h.update(b"F" + r + oct(q.stat().st_mode).encode() + q.read_bytes())
            else: h.update(b"D" + r + oct(q.lstat().st_mode).encode())
    finally:
        p.chmod(mode)
    return h.hexdigest()


def fill(d, kind):
    """a fictional folder whose only entries are of the given kind"""
    d.mkdir()
    if kind == "newline": (d / NL).write_text("mine\n")
    elif kind == "two_newlines": (d / NL).write_text("mine\n"); (d / (NL + NL)).write_text("mine\n")
    elif kind == "newline_dir": (d / NL).mkdir(); (d / NL / "inner").write_text("mine\n")
    elif kind == "newline_dangling_link": (d / NL).symlink_to("/nonexistent/r0324s2")
    elif kind == "hidden_newline": (d / ("." + NL)).write_text("mine\n")
    elif kind == "dotdot_name": (d / "..x").write_text("mine\n")
    elif kind == "hidden": (d / ".hidden note").write_text("mine\n")
    elif kind == "dangling_link": (d / "x").symlink_to("/nonexistent/r0324s2")
    elif kind == "glob_characters": (d / "*").write_text("mine\n"); (d / "[a]").write_text("mine\n")
    elif kind == "dash_name": (d / "-n").write_text("mine\n")
    elif kind == "fifo": os.mkfifo(d / "pipe")
    elif kind == "ordinary": (d / "my notes.txt").write_text("mine\n")
    return d


NONEMPTY = ["newline", "two_newlines", "newline_dir", "newline_dangling_link", "hidden_newline", "dotdot_name", "hidden",
            "dangling_link", "glob_characters", "dash_name", "fifo", "ordinary"]


class Base(unittest.TestCase):
    def setUp(self):
        self.root = pathlib.Path(tempfile.mkdtemp(prefix="r0324s2 "))
        self.addCleanup(self._cleanup)
        self.bin = self.root / "bin dir"; self.bin.mkdir(); (self.bin / "python3").symlink_to(PY)
        self.env = {"HOME": str(self.root), "LANG": "C.UTF-8", "PATH": f"{self.bin}:/usr/bin:/bin"}

    def _cleanup(self):
        for dp, dn, _ in os.walk(self.root):
            for n in dn:
                p = os.path.join(dp, n)
                if not os.path.islink(p): os.chmod(p, 0o755)
        shutil.rmtree(self.root, True)

    def locked(self, mode, with_entry=True):
        d = self.root / f"locked {oct(mode)} {with_entry}"; d.mkdir()
        if with_entry: (d / "my notes.txt").write_text("mine\n")
        d.chmod(mode); return d


class InstallGuard(Base):
    """install.sh refusals happen before anything runs: a folder holding only install.sh is enough"""
    def run_install(self, target, shell=("/bin/sh",), extra=None):
        c = self.root / "candidate é"
        if not c.exists(): c.mkdir(); shutil.copy(HELPERS / "install.sh", c / "install.sh")
        return subprocess.run([*shell, str(c / "install.sh"), str(target)], cwd=str(self.root), env={**self.env, **(extra or {})},
                              capture_output=True, text=True, timeout=120)

    def assertRefused(self, target, code, **kw):
        before = digest(target); p = self.run_install(target, **kw)
        self.assertEqual(p.returncode, 2, p.stderr); self.assertIn(code, p.stderr); self.assertIn("remove it yourself", p.stderr)
        self.assertEqual(digest(target), before, "the refused folder changed")

    def test_every_nonempty_kind_is_refused_in_both_shells(self):
        for shell in SHELLS:
            for kind in NONEMPTY:
                with self.subTest(shell=shell[0], kind=kind):
                    self.assertRefused(fill(self.root / f"t {kind} {len(shell)}", kind), "TARGET_NOT_EMPTY", shell=shell)

    @unittest.skipUnless(os.path.exists("/bin/bash"), "bash is /bin/sh on macOS; needs bash here")
    def test_inherited_noglob_does_not_make_a_folder_empty(self):
        for kind in ("newline", "hidden", "ordinary"):
            with self.subTest(kind=kind):
                self.assertRefused(fill(self.root / f"t {kind}", kind), "TARGET_NOT_EMPTY", shell=("/bin/bash", "--posix"),
                                   extra={"SHELLOPTS": "noglob"})

    @unittest.skipIf(os.geteuid() == 0, "root reads and searches any folder")
    def test_folder_that_cannot_be_listed_or_searched(self):
        for mode, entry in ((0o600, True), (0o600, False), (0o300, True), (0o000, False)):
            with self.subTest(mode=oct(mode), entry=entry):
                self.assertRefused(self.locked(mode, entry), "TARGET_UNREADABLE")


class EnvState(Base):
    """mac_check.sh's env_state()/has_entries(), run on their own (nothing else from mac_check.sh is executed)"""
    def state(self, d, shell=("/bin/sh",), extra=None):
        s = (HELPERS / "mac_check.sh").read_text(); a = s.find("has_entries() {"); a = a if a >= 0 else s.index("env_state() {"); b = s.index("\n}\n", s.index("env_state() {")) + 3
        p = subprocess.run([*shell, "-c", "set -eu\n" + s[a:b] + 'env_state "$1"\n', "x", str(d)], env={**self.env, **(extra or {})},
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr); return p.stdout.strip()

    def test_states(self):
        for shell in SHELLS:
            with self.subTest(shell=shell[0]):
                self.assertEqual(self.state(self.root / "absent", shell), "ABSENT")
                e = self.root / f"empty {len(shell)}"; e.mkdir(); self.assertEqual(self.state(e, shell), "EMPTY")
                for kind in NONEMPTY:
                    self.assertEqual(self.state(fill(self.root / f"t {kind} {len(shell)}", kind), shell), "EXISTS_WITHOUT_RUNNABLE_INTERPRETER", kind)
                v = self.root / f"venv {len(shell)}"; (v / "bin").mkdir(parents=True); (v / "bin" / "python").write_text("#!/bin/sh\n"); (v / "bin" / "python").chmod(0o755)
                self.assertEqual(self.state(v, shell), "PRESENT")

    @unittest.skipUnless(os.path.exists("/bin/bash"), "needs bash")
    def test_inherited_noglob(self):
        self.assertEqual(self.state(fill(self.root / "t", "newline"), ("/bin/bash", "--posix"), {"SHELLOPTS": "noglob"}), "EXISTS_WITHOUT_RUNNABLE_INTERPRETER")

    @unittest.skipIf(os.geteuid() == 0, "root reads and searches any folder")
    def test_unlistable_or_unsearchable(self):
        for mode, entry in ((0o600, True), (0o600, False), (0o300, True)):
            with self.subTest(mode=oct(mode), entry=entry):
                self.assertEqual(self.state(self.locked(mode, entry)), "UNREADABLE")


@unittest.skipUnless((CAND / "wheel").is_dir() and (OLD / "wheel").is_dir(), "needs a sealed candidate folder and the R03-21F reference to copy")
class MacCheck(Base):
    def setUp(self):
        super().setUp()
        self.cand = self.root / "candidate copy é"; shutil.copytree(CAND, self.cand, symlinks=True)
        for f, d in (("install.sh", "install.sh"), ("mac_check.sh", "mac_handoff/mac_check.sh")):
            shutil.copy(HELPERS / f, self.cand / d); (self.cand / d).chmod(0o755)

    def mac_check(self, target, old):
        a = ["/bin/sh", str(self.cand / "mac_handoff" / "mac_check.sh"), str(target)] + (["--old", str(OLD)] if old else [])
        p = subprocess.run(a, cwd=str(self.root), env=self.env, capture_output=True, text=True, timeout=900)
        return p, json.loads((pathlib.Path(target) / "MAC_CHECK_RESULT.json").read_text())

    def refused(self, which, kind):
        t = self.root / "check folder é"; t.mkdir()
        (t / "MAC_CHECK_RESULT.json").write_text('{"automated_result": "PASS"}\n')       # a stale PASS must not survive
        if which == "old_venv":
            subprocess.run(["/bin/sh", str(self.cand / "install.sh"), str(t / "venv")], env=self.env, check=True, capture_output=True, timeout=300)
        fill(t / which, kind); before = digest(t / which)
        p, r = self.mac_check(t, old=which == "old_venv")
        code = ("OLD_" if which == "old_venv" else "") + "VENV_EXISTS_WITHOUT_RUNNABLE_INTERPRETER"
        self.assertEqual(p.returncode, 2, p.stderr); self.assertEqual((r["automated_result"], r["reason"]), ("FAIL", code))
        self.assertIn("remove it yourself", r["what_to_do"]); self.assertFalse((t / "recovery.json").exists())
        self.assertEqual(digest(t / which), before, "the refused folder changed")

    def test_new_environment_newline_only_name(self): self.refused("venv", "newline")
    def test_new_environment_newline_dangling_link(self): self.refused("venv", "newline_dangling_link")
    def test_old_environment_newline_only_name(self): self.refused("old_venv", "newline")
    def test_old_environment_two_newline_names(self): self.refused("old_venv", "two_newlines")


class HelperText(unittest.TestCase):
    def test_emptiness_is_never_read_from_stripped_ls_output(self):
        for f in ("install.sh", "mac_check.sh"):
            s = (HELPERS / f).read_text()
            self.assertNotIn('entries="$(ls -A', s, f); self.assertNotIn('[ -z "$entries" ]', s, f)
            self.assertIn("ls -Aq", s, f); self.assertIn('.[!.]*', s, f); self.assertIn("set +f", s, f)
        i = (HELPERS / "install.sh").read_text()
        self.assertLess(i.index('[ -x "$target" ]'), i.index('python3 -I -m venv "$target"'))
        self.assertLess(i.rindex("refuse TARGET_NOT_EMPTY"), i.index('python3 -I -m venv "$target"'))


if __name__ == "__main__":
    unittest.main()
