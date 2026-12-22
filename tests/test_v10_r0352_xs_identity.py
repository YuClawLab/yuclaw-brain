"""R03-52 xs (order §1 version paragraph): many private candidates and the tagged 9.1.0 release all report version 9.1.0.

Observed on bc0b96a6 (worker xs, Claude; not independent; evidence_r0352_*/workers/xs/fails_before):
- pip 24.0 in an R03-50C environment, asked to install the R03-51C wheel, printed "yuclaw is already installed with the same version as
  the provided wheel" and exited 0; R03-50C stayed installed and `installed` printed exactly what it printed before;
- `installed` described its RECORD digest as "equal for the same wheel", but three installs of wheel 6e4d5347 gave three digests (the
  installer writes the folder into direct_url.json and the interpreter into the script), so nothing in its output identified the build;
- `rollback-check` took the older build from a typed name only; nothing tied it to the environment actually being rolled back to;
- install.sh printed no build identity.
Fixtures are FICTIONAL wheels and environment folders in temp dirs (no real workspace, no product wheel is installed by these tests, except
the installer case, which installs a fictional wheel into a new temp folder offline)."""
import base64
import contextlib
import csv
import hashlib
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from importlib import metadata as M
from unittest import mock

from v9.delta import cli, practice as PR

ROOT = pathlib.Path(__file__).resolve().parents[1]
HELPERS = pathlib.Path(os.environ.get("YUCLAW_HANDOFF_SOURCE", str(ROOT / "tools/candidate_handoff")))
R0350C_WHEEL = "b34b8d64ad550b317d28d5f43a2dc0f4e610e19bc815000088d077a9bf62a05a"     # from evidence_r0350_*/candidate/R03-50C_ae3b93abc745/CANDIDATE.json
R0348C_SUPERSEDED_WHEEL = "5d68a82cd61a5ec1a0de505aeb3c5f16f3c725d625989a53de2d012be6fcd703"   # evidence_r0348_*/candidate/R03-48C_195221cb2bca (superseded)
R0344C_WHEEL = "2ab4169767c7a564d8c993e98c3251460547e596f4e88f0bfa6a26c064ad5747"     # rollback.TARGETS R03-44C (sealed wheel)
FILES = {"fict_r0352/__init__.py": b"X = 1\n", "fict_r0352/data.txt": b"fictional\n"}


def b64(data):
    return base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()


def wheel_bytes(files=FILES, version="9.1.0", name="yuclaw"):
    di = f"{name}-{version}.dist-info"
    meta = f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n".encode(); wh = b"Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    ent = dict(files); ent[f"{di}/METADATA"] = meta; ent[f"{di}/WHEEL"] = wh
    rec = "".join(f"{p},sha256={b64(b)},{len(b)}\n" for p, b in ent.items()) + f"{di}/RECORD,,\n"
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for p, b in ent.items():
            z.writestr(p, b)
        z.writestr(f"{di}/RECORD", rec)
    return out.getvalue()


def expected_content_digest(whl: bytes):
    """Independent of the product: the wheel's own RECORD rows with a hash, minus the RECORD row, sorted, one 'path<TAB>hash' line each."""
    with zipfile.ZipFile(io.BytesIO(whl)) as z:
        rec = next(n for n in z.namelist() if n.endswith(".dist-info/RECORD"))
        rows = [r for r in csv.reader(io.StringIO(z.read(rec).decode())) if r and r[1]]
    return hashlib.sha256("".join(f"{p}\t{h}\n" for p, h in sorted((r[0], r[1]) for r in rows)).encode()).hexdigest()


def install_fake(site: pathlib.Path, whl: bytes, wheel_sha: str, url_folder: str, shebang: str):
    """What pip leaves behind for an install of `whl`: the files, the dist-info, a script under ../../../bin and direct_url.json."""
    site.mkdir(parents=True)
    with zipfile.ZipFile(io.BytesIO(whl)) as z:
        z.extractall(site)
        rec = next(n for n in z.namelist() if n.endswith(".dist-info/RECORD"))
    di = site / rec.split("/")[0]
    script = f"#!{shebang}\nimport sys\n".encode()
    du = json.dumps({"archive_info": {"hash": "sha256=" + wheel_sha, "hashes": {"sha256": wheel_sha}}, "url": f"file://{url_folder}/yuclaw-9.1.0-py3-none-any.whl"}).encode()
    (di / "direct_url.json").write_bytes(du); (di / "INSTALLER").write_bytes(b"pip\n"); (di / "REQUESTED").write_bytes(b"")
    rows = [r for r in (di / "RECORD").read_text().splitlines() if not r.startswith(di.name + "/RECORD")]
    rows += [f"../../../bin/yuclaw,sha256={b64(script)},{len(script)}", f"{di.name}/direct_url.json,sha256={b64(du)},{len(du)}", f"{di.name}/INSTALLER,sha256={b64(b'pip' + chr(10).encode())},4",
             f"{di.name}/REQUESTED,sha256={b64(b'')},0", "fict_r0352/__pycache__/__init__.cpython-312.pyc,,", f"{di.name}/RECORD,,"]
    (di / "RECORD").write_text("\n".join(rows) + "\n")
    return M.PathDistribution(di)


def run_installed(dist, *args):
    out = io.StringIO()
    with mock.patch.object(M, "distribution", lambda name: dist), contextlib.redirect_stdout(out):
        try:
            rc = cli.main(["installed", *args])
        except SystemExit as exc:                                                # an option this build does not have
            rc = exc.code
    try:
        return rc, json.loads(out.getvalue())
    except ValueError:
        return rc, {}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.t = pathlib.Path(self.tmp.name)
        self.whl = wheel_bytes(); self.sha = hashlib.sha256(self.whl).hexdigest()
        self.wfile = self.t / "kept wheel" / "yuclaw-9.1.0-py3-none-any.whl"; self.wfile.parent.mkdir(); self.wfile.write_bytes(self.whl)

    def tearDown(self):
        self.tmp.cleanup()


class InstalledIdentity(Base):
    def test_two_installs_of_one_wheel_share_an_identity_that_the_record_digest_does_not_give(self):
        a = install_fake(self.t / "install A é/site", self.whl, self.sha, "/folder A", "/install A é/bin/python")
        b = install_fake(self.t / "install B ü/site", self.whl, self.sha, "/folder B", "/install B ü/bin/python")
        ra, oa = run_installed(a); rb, ob = run_installed(b)
        self.assertEqual((ra, rb), (0, 0))
        self.assertNotEqual(oa["record_sha256"], ob["record_sha256"], "the RECORD digest differs per install folder (documented, not an identity)")
        self.assertIn("identity", oa, "installed reports only the shared version 9.1.0 and a per-folder RECORD digest: no build identity")
        self.assertEqual(oa["identity"]["wheel_sha256"], self.sha)
        self.assertEqual(oa["identity"]["content_sha256"], expected_content_digest(self.whl))
        self.assertEqual(oa["identity"]["content_sha256"], ob["identity"]["content_sha256"])
        self.assertEqual(oa["identity"]["files"]["match"], "MATCHES_RECORD")
        self.assertIn("9.1.0", oa["identity"]["version_note"])
        self.assertIsNone(oa["identity"]["known_build"], "a fictional wheel is never named as a candidate")

    def test_a_listed_private_candidate_is_named(self):
        a = install_fake(self.t / "env/site", self.whl, R0350C_WHEEL, "/x", "/env/bin/python")
        rc, o = run_installed(a)
        self.assertIn("identity", o, "no build identity")
        self.assertEqual(o["identity"]["known_build"], {"candidate": "R03-50C_ae3b93abc745", "commit": "ae3b93abc74551a8bd0f790ff149c1db8888ee72"})

    def test_expect_wheel_catches_pip_keeping_another_9_1_0(self):
        other = wheel_bytes({"fict_r0352/__init__.py": b"X = 2  # another build, same version\n", "fict_r0352/data.txt": b"fictional\n"})
        ofile = self.t / "other.whl"; ofile.write_bytes(other)
        a = install_fake(self.t / "env/site", self.whl, self.sha, "/x", "/env/bin/python")
        rc, o = run_installed(a, "--expect-wheel", str(ofile))
        self.assertEqual(rc, 5, "installed cannot tell that the build in this environment is not the wheel the user meant (pip said 'already installed')")
        self.assertEqual(o["expect_wheel"]["result"], "NOT_THAT_WHEEL"); self.assertTrue(o["expect_wheel"]["problems"][0].startswith("OTHER_WHEEL_INSTALLED"))
        rc, o = run_installed(a, "--expect-wheel", hashlib.sha256(other).hexdigest())
        self.assertEqual(rc, 5)
        # nearby valid cases: the installed wheel itself, by file and by digest
        rc, o = run_installed(a, "--expect-wheel", str(self.wfile)); self.assertEqual((rc, o["expect_wheel"]["result"]), (0, "SAME_WHEEL"), o)
        rc, o = run_installed(a, "--expect-wheel", self.sha.upper()); self.assertEqual((rc, o["expect_wheel"]["problems"]), (0, []))

    def test_expect_wheel_catches_changed_files_and_unreadable_expectation(self):
        a = install_fake(self.t / "env/site", self.whl, self.sha, "/x", "/env/bin/python")
        (self.t / "env/site/fict_r0352/data.txt").write_bytes(b"changed after install\n")
        rc, o = run_installed(a, "--expect-wheel", self.sha)
        self.assertEqual(rc, 5); self.assertEqual(o["identity"]["files"]["match"], "MODIFIED"); self.assertTrue(any(p.startswith("FILES_CHANGED") for p in o["expect_wheel"]["problems"]))
        rc, o = run_installed(a, "--expect-wheel", str(self.t / "missing.whl"))
        self.assertEqual(rc, 5); self.assertTrue(o["expect_wheel"]["problems"][0].startswith("EXPECTED_WHEEL_UNREADABLE"))

    def test_source_commit_is_stated_only_when_git_archive_wrote_it(self):
        from v9.delta import build_identity as BI
        p = pathlib.Path(BI.__file__).resolve().parent / "resources" / "BUILD_SOURCE.txt"
        self.assertTrue(p.is_file(), "the build-source file is packaged with the product")
        t = p.read_text().strip()
        if "Format:" in t:
            self.assertEqual(BI.source()["state"], "NOT_RECORDED")
        else:                                                                    # installed from a wheel built from `git archive`
            st = BI.source(); self.assertEqual(st["state"], "RECORDED"); self.assertEqual((len(st["commit"]), len(st["tree"])), (40, 40))


@unittest.skipUnless((ROOT / ".git").exists() and shutil.which("git"), "developer suite: needs the git checkout this test file sits in")
class GitArchiveWritesTheSource(unittest.TestCase):
    def test_git_archive_substitutes_commit_and_tree(self):
        head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD", "HEAD^{tree}"], capture_output=True, text=True, check=True).stdout.split()
        attrs = subprocess.run(["git", "-C", str(ROOT), "check-attr", "export-subst", "v9/delta/resources/BUILD_SOURCE.txt"], capture_output=True, text=True, check=True).stdout
        self.assertIn("export-subst: set", attrs)
        committed = subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", "HEAD:v9/delta/resources/BUILD_SOURCE.txt"], capture_output=True)
        if committed.returncode != 0:
            self.skipTest("BUILD_SOURCE.txt not yet committed in this checkout")
        tar = subprocess.run(["git", "-C", str(ROOT), "archive", "--format=tar", "HEAD", "v9/delta/resources/BUILD_SOURCE.txt"], capture_output=True, check=True).stdout
        import tarfile
        with tarfile.open(fileobj=io.BytesIO(tar)) as tf:
            text = tf.extractfile("v9/delta/resources/BUILD_SOURCE.txt").read().decode().split()
        self.assertEqual(text, head)


class RollbackTargetFromEnvironment(Base):
    @classmethod
    def setUpClass(cls):
        cls.wtmp = tempfile.TemporaryDirectory(); cls.ws = pathlib.Path(cls.wtmp.name) / "practice é"; PR.init(cls.ws)

    @classmethod
    def tearDownClass(cls):
        cls.wtmp.cleanup()

    def env(self, wheel_sha, name="older env é"):
        v = self.t / name; install_fake(v / "lib/python3.12/site-packages", self.whl, wheel_sha, "/older", f"/{name}/bin/python"); return v

    def rbk(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                rc = cli.main(["rollback-check", "--workspace", str(self.ws), "--json", *args])
            except SystemExit as exc:
                rc = exc.code
        return rc, out.getvalue(), err.getvalue()

    def test_the_environment_names_the_reader(self):
        v = self.env(R0344C_WHEEL)
        rc, out, err = self.rbk("--target-venv", str(v))
        self.assertIn(rc, (0, 4), err or "rollback-check cannot identify the older build from its environment")
        d = json.loads(out); self.assertEqual(d["target"]["build"], "R03-44C"); self.assertEqual(d["target"]["identity_checked"], "INSTALLED_ENVIRONMENT")
        rc2, out2, _ = self.rbk("--target", "R03-44C")                          # nearby valid case: the same answer as naming the build
        self.assertEqual(rc2, rc); self.assertEqual(json.loads(out2)["verdict"], d["verdict"])

    def test_a_named_build_that_is_not_the_installed_one_is_refused(self):
        v = self.env(R0344C_WHEEL)
        rc, out, err = self.rbk("--target", "R03-43C", "--target-venv", str(v))
        self.assertEqual(rc, 1, err); self.assertEqual(json.loads(err)["refusal"], "ROLLBACK_TARGET_IDENTITY"); self.assertIn("R03-44C_85da5e770cb4", err); self.assertEqual(out, "")

    def test_a_later_9_1_0_candidate_is_named_and_refused_not_misread(self):
        # R03-52 xs expectation change (R0352-XS-RBK-TARGETS-01): R03-50C_ae3b93abc745 is now an established target (tests/test_v10_r0352_xs_rollback_targets.py);
        # the refused-by-name case is kept with a 9.1.0 candidate superseded inside its round (R03-48C_195221cb2bca, wheel from its CANDIDATE.json)
        v = self.env(R0348C_SUPERSEDED_WHEEL)
        rc, out, err = self.rbk("--target-venv", str(v))
        self.assertEqual(rc, 1, err); e = json.loads(err); self.assertEqual(e["refusal"], "ROLLBACK_TARGET"); self.assertIn("R03-48C_195221cb2bca", e["detail"]); self.assertIn("superseded", e["detail"]); self.assertEqual(out, "")
        rc2, out2, err2 = self.rbk("--target-venv", str(self.env(R0350C_WHEEL, "env R03-50C")))   # nearby valid case: the round's final candidate answers
        self.assertIn(rc2, (0, 4), err2); self.assertEqual(json.loads(out2)["target"]["build"], "R03-50C")

    def test_changed_or_missing_environment_is_refused(self):
        v = self.env(R0344C_WHEEL)
        (v / "lib/python3.12/site-packages/fict_r0352/__init__.py").write_bytes(b"X = 3\n")
        rc, out, err = self.rbk("--target-venv", str(v))
        self.assertEqual(rc, 1, err); self.assertEqual(json.loads(err)["refusal"], "ROLLBACK_TARGET_IDENTITY")
        rc, out, err = self.rbk("--target-venv", str(self.t / "no such env"))
        self.assertEqual(rc, 1, err); self.assertEqual(json.loads(err)["refusal"], "ROLLBACK_TARGET_IDENTITY")


@unittest.skipUnless(sys.platform != "win32" and shutil.which("sh"), "POSIX installer")
class InstallerPrintsTheBuild(Base):
    def folder(self, with_candidate=True):
        c = self.t / "R03-99C_fictional é"; (c / "wheel").mkdir(parents=True); (c / "mac_handoff").mkdir(); (c / "pins").mkdir(); (c / "wheelhouse").mkdir()
        shutil.copy(HELPERS / "install.sh", c / "install.sh"); shutil.copy(HELPERS / "preflight.py", c / "mac_handoff/preflight.py")
        (c / "wheel/yuclaw-9.1.0-py3-none-any.whl").write_bytes(self.whl)
        dname = "fictdep-1.0-py3-none-any.whl"                                  # a fictional pinned runtime dependency
        (c / "wheelhouse" / dname).write_bytes(wheel_bytes({"fictdep_r0352/__init__.py": b""}, "1.0", "fictdep"))
        (c / "pins/runtime.lock").write_text(f"wheelhouse/{dname} --hash=sha256:{hashlib.sha256((c / 'wheelhouse' / dname).read_bytes()).hexdigest()}\n")
        if with_candidate:
            (c / "CANDIDATE.json").write_text(json.dumps({"commit": "f" * 40, "wheel": {"sha256": self.sha}}))
        (c / "SHA256SUMS").write_text(self.sha + "  wheel/yuclaw-9.1.0-py3-none-any.whl\n")
        return c

    def install(self, c):
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": os.environ.get("HOME", "/tmp"), "LANG": "C.UTF-8"}
        return subprocess.run(["/bin/sh", str(c / "install.sh"), str(self.t / "new env ü")], cwd=str(self.t), env=env, capture_output=True, text=True, timeout=600)

    def test_installer_states_the_installed_build_and_how_to_recheck_it(self):
        c = self.folder(); p = self.install(c)
        self.assertEqual(p.returncode, 0, p.stderr[-2000:])
        self.assertIn(f"installed build: candidate R03-99C_fictional é (commit ffffffffffff); wheel sha256 {self.sha}", p.stdout, "the installer does not say which 9.1.0 build it installed")
        self.assertIn(f"installed --expect-wheel {self.sha}", p.stdout)

    def test_installer_without_candidate_record_says_so(self):
        c = self.folder(with_candidate=False); p = self.install(c)
        self.assertEqual(p.returncode, 0, p.stderr[-2000:])
        self.assertIn(f"installed build: candidate id not stated in this folder; wheel sha256 {self.sha}", p.stdout)


if __name__ == "__main__":
    unittest.main()
