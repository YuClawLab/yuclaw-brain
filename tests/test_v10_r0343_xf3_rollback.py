"""R03-43 xf3: rollback-check --snapshot (operation A) fixes for internal review set 3 (IR43-S3-01, -07, -09).

Expected outcomes were written first (evidence_r0343_*/xf3/EXPECTED_XF3.json). FICTIONAL practice workspaces. Worker check (Claude).
- S3-01: BOUND_WITH_LOSS needs every snapshot history file to exist here and at least one byte-identical beginning; a history file the snapshot
  holds and this workspace does not is NOT_BOUND (another workspace's snapshot is never reported as this workspace's own); the text restates the rule
  and never asserts where the snapshot came from.
- S3-07: a snapshot member that is the same file as (or shares its inode with) a live-workspace file is refused like a symbolic link.
- S3-09: a snapshot or workspace member that is not a regular file (FIFO) is refused (typed) without blocking."""
import contextlib
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

from v9.delta import desk as K, practice as PR, rollback as RB, rproject as P
from v9.delta.cli import main
from v9.delta.contracts import DeltaRefusal

NB = " "


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = main(["rollback-check", *[str(a) for a in args]])
    return rc, out.getvalue(), err.getvalue()


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0343xf3_rb_"))
        PR.init(cls.tmp / "Z")                                                   # a common ancestor: A, A0 and B share its seeded theses.jsonl
        for w in ("A", "A0", "B"):
            shutil.copytree(cls.tmp / "Z", cls.tmp / w)
        P.create(K.Desk(cls.tmp / "B" / "desk"), name="B only (fictional)", question="qB", cutoff="2026-12-31")
        P.create(K.Desk(cls.tmp / "A" / "desk"), name="project A (fictional)", question="q A", cutoff="2026-12-31")
        shutil.copytree(cls.tmp / "A", cls.tmp / "A_snap")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def copy(self, src, name):
        dst = pathlib.Path(tempfile.mkdtemp(prefix="c_", dir=self.tmp)) / name; shutil.copytree(self.tmp / src, dst); return dst


class ForeignSnapshot(_Base):
    """IR43-S3-01. Fails on 36ad8d6f: B's snapshot against a fresh A was BOUND_WITH_LOSS ('That loss is in this workspace')."""
    def test_reviewer_case_another_workspaces_snapshot_is_not_bound(self):
        a0 = self.tmp / "A0"                                                     # no project yet: no review/research.jsonl
        r = RB.bind_snapshot(self.tmp / "B", a0, RB.folder_digest(self.tmp / "B"))
        self.assertEqual((r["verdict"], r["reason"]["code"], r["reason"]["file"]), ("NOT_BOUND", "MISSING_IN_WORKSPACE", "review/research.jsonl"))
        self.assertEqual(r["workspace_loss"], [])
        en, fr = RB.snapshot_text(r, "en"), RB.snapshot_text(r, "fr")
        self.assertTrue(en.startswith("Do not restore this snapshot"), en)
        for bad in ("own history", "That loss is in this workspace", "not a sign that the snapshot came from elsewhere"):
            self.assertNotIn(bad, en)
        self.assertIn("cannot be told apart from one this workspace never had", en)
        self.assertTrue(fr.startswith(f"Ne restaurez pas cette copie{NB}:"), fr); self.assertIn("n’a jamais eu", fr); self.assertNotIn("'", fr)
        for lang in ("en", "fr"):
            rc, out, err = run("--workspace", a0, "--snapshot", self.tmp / "B", "--json", "--lang", lang)
            self.assertEqual(rc, 4); self.assertEqual(json.loads(out)["verdict"], "NOT_BOUND"); self.assertNotIn(str(self.tmp), out + err)

    def test_any_snapshot_only_file_is_not_bound_even_with_an_empty_shared_one(self):
        s = self.tmp / "C" / "desk"; (s / "theses").mkdir(parents=True); (s / "review").mkdir()
        shutil.copy(self.tmp / "A/desk/DESK.json", s / "DESK.json"); (s / "theses/theses.jsonl").write_bytes(b"")
        shutil.copy(self.tmp / "B/desk/review/research.jsonl", s / "review/research.jsonl")
        a0 = self.copy("A", "A_nores"); (a0 / "desk/review/research.jsonl").unlink()
        r = RB.bind_snapshot(self.tmp / "C", a0)
        self.assertEqual((r["verdict"], r["reason"]["code"]), ("NOT_BOUND", "MISSING_IN_WORKSPACE"))

    def test_bound_with_loss_needs_a_prefix_and_only_shortened_files(self):
        short = self.copy("A", "A_short"); j = short / "desk/review/research.jsonl"; j.write_bytes(j.read_bytes()[:10])
        r = RB.bind_snapshot(self.tmp / "A_snap", short)
        self.assertEqual((r["verdict"], r["reason"]["code"]), ("BOUND_WITH_LOSS", "LONGER_THAN_WORKSPACE"))
        self.assertEqual(r["workspace_loss"], [{"file": "review/research.jsonl", "state": "LONGER_THAN_WORKSPACE"}])
        en, fr = RB.snapshot_text(r, "en"), RB.snapshot_text(r, "fr")
        self.assertIn("Every saved history file of the snapshot also exists in this workspace and none differs", en)
        self.assertIn("byte-for-byte beginning of the same file here", en); self.assertIn("does not show which workspace the snapshot came from", en)
        for bad in ("own history where", "not a sign that the snapshot came from elsewhere"):
            self.assertNotIn(bad, en)
        self.assertIn(f"existe aussi dans cet espace de travail et aucun ne diffère{NB}:", fr); self.assertIn("ne montre pas de quel espace de travail vient la copie", fr)
        self.assertNotIn("'", fr); self.assertNotIn(" :", fr.replace(f"{NB}:", ""))
        both = self.copy("A", "A_both")                                          # every file shortened, none a beginning: nothing ties it
        for rel in ("review/research.jsonl", "theses/theses.jsonl"):
            j = both / "desk" / rel; j.write_bytes(j.read_bytes()[:5])
        self.assertEqual(RB.bind_snapshot(self.tmp / "A_snap", both)["verdict"], "CANNOT_PROVE")

    def test_own_copy_is_still_bound(self):
        r = RB.bind_snapshot(self.tmp / "A_snap", self.tmp / "A", RB.folder_digest(self.tmp / "A_snap"))
        self.assertEqual(r["verdict"], "BOUND")


class HardLinkedSnapshot(_Base):
    """IR43-S3-07. Fails on 36ad8d6f: a cp -al 'snapshot' was BOUND (exit 0) without a digest."""
    def hardlinked(self, name):
        dst = pathlib.Path(tempfile.mkdtemp(prefix="h_", dir=self.tmp)) / name; shutil.copytree(self.tmp / "A", dst, copy_function=os.link); return dst

    def test_reviewer_case_cp_al_snapshot_is_refused_with_or_without_digest(self):
        snap = self.hardlinked("snap"); rj = "desk/review/research.jsonl"
        self.assertTrue(os.path.samefile(self.tmp / "A" / rj, snap / rj))
        dig = RB.folder_digest(snap)
        for d in (None, dig):
            with self.assertRaises(DeltaRefusal) as cm:
                RB.bind_snapshot(snap, self.tmp / "A", d)
            self.assertEqual(cm.exception.code, "ROLLBACK_SNAPSHOT_LINK"); self.assertIn("hard link", str(cm.exception))
        for lang in ("en", "fr"):
            rc, out, err = run("--workspace", self.tmp / "A", "--snapshot", snap, "--lang", lang)
            self.assertEqual((rc, out), (1, "")); e = json.loads(err); self.assertEqual(e["refusal"], "ROLLBACK_SNAPSHOT_LINK"); self.assertNotIn(str(self.tmp), e["text"])
            if lang == "fr":
                self.assertIn("lien physique", e["text"])

    def test_one_hard_linked_history_file_is_enough(self):
        snap = self.copy("A", "snap1"); rj = snap / "desk/theses/theses.jsonl"; rj.unlink(); os.link(self.tmp / "A/desk/theses/theses.jsonl", rj)
        with self.assertRaises(DeltaRefusal) as cm:
            RB.bind_snapshot(snap, self.tmp / "A")
        self.assertEqual(cm.exception.code, "ROLLBACK_SNAPSHOT_LINK")

    def test_a_hard_link_outside_the_workspace_is_not_refused(self):
        snap = self.copy("A_snap", "snap2"); keep = self.tmp / "keep_research.jsonl"; rj = snap / "desk/review/research.jsonl"
        if keep.exists():
            keep.unlink()
        os.link(rj, keep)                                                       # rsync --link-dest against an OLDER snapshot: not the live file
        self.assertEqual(RB.bind_snapshot(snap, self.tmp / "A")["verdict"], "BOUND")


def _cli_in_child(args, timeout=20):
    """rollback-check in a child process (a blocked open cannot be interrupted in-process); the product is imported from where this test imported it."""
    import v9
    root = str(pathlib.Path(v9.__file__).resolve().parent.parent)
    code = "import sys; sys.path.insert(0, %r); from v9.delta.cli import main; sys.exit(main(sys.argv[1:]))" % root
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run([sys.executable, "-B", "-c", code, "rollback-check", *[str(a) for a in args]], capture_output=True, text=True, timeout=timeout, env=env)


@unittest.skipUnless(hasattr(os, "mkfifo"), "named pipes not available")
class NonRegularFiles(_Base):
    """IR43-S3-09. Fails on 36ad8d6f: the child never returns (TimeoutExpired) for a FIFO research.jsonl in the snapshot."""
    def fifo(self, folder, rel):
        f = folder / rel; f.unlink(); os.mkfifo(f); return f

    def test_reviewer_case_fifo_in_the_snapshot_is_refused_without_blocking(self):
        snap = self.copy("A_snap", "snapf"); self.fifo(snap, "desk/review/research.jsonl")
        for lang in ("en", "fr"):
            try:
                p = _cli_in_child(["--workspace", self.tmp / "A", "--snapshot", snap, "--lang", lang])
            except subprocess.TimeoutExpired:
                self.fail("rollback-check --snapshot blocked on a named pipe")
            self.assertEqual(p.returncode, 1, p.stderr[-400:]); e = json.loads(p.stderr); self.assertEqual(e["refusal"], "ROLLBACK_SNAPSHOT"); self.assertNotIn("Traceback", p.stderr)
            self.assertNotIn(str(self.tmp), e["text"])
            if lang == "en":
                self.assertIn("not a regular file", e["text"])
            else:
                self.assertIn("pas un fichier ordinaire", e["text"])
        with self.assertRaises(DeltaRefusal) as cm:                              # in-process too: refused before anything is opened
            RB.bind_snapshot(snap, self.tmp / "A")
        self.assertEqual(cm.exception.code, "ROLLBACK_SNAPSHOT")

    def test_fifo_in_the_workspace_is_refused_without_blocking(self):
        ws = self.copy("A", "wsf"); self.fifo(ws, "desk/theses/theses.jsonl")
        for args, code in ((["--workspace", ws, "--snapshot", self.tmp / "A_snap"], "ROLLBACK_SNAPSHOT"), (["--workspace", ws, "--target", "R03-42C"], "ROLLBACK_UNREADABLE")):
            try:
                p = _cli_in_child(args)
            except subprocess.TimeoutExpired:
                self.fail(f"rollback-check blocked on a named pipe in the workspace ({code})")
            self.assertEqual(p.returncode, 1, p.stderr[-400:]); self.assertEqual(json.loads(p.stderr)["refusal"], code)


if __name__ == "__main__":
    unittest.main()
