"""R03-43 xf2: rollback-check --snapshot (operation A) on damaged, partly lost and linked snapshots (IR43-S2-05, -06, -07).

Expected outcomes were written first (evidence_r0343_*/xf2/EXPECTED/EXPECTED_XF2.json). FICTIONAL practice workspaces. Worker check (Claude).
- S2-05: a snapshot history line of an unexpected shape never crashes the command: the line is skipped and the verdict is printed (exit 0/4).
- S2-06: this workspace's own snapshot, after the workspace lost or shortened a history file, is reported as such (BOUND_WITH_LOSS), never as
  'not a snapshot of this workspace'.
- S2-07: a snapshot whose history files (or folders) are symbolic links is refused (ROLLBACK_SNAPSHOT_LINK): it holds no bytes of its own."""
import contextlib
import io
import json
import pathlib
import shutil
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
        cls.tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0343xf2_rb_"))
        o = PR.init(cls.tmp / "A"); P.create(K.Desk(o["desk"]), name="project A (fictional)", question="q A", cutoff="2026-12-31")
        shutil.copytree(cls.tmp / "A", cls.tmp / "A_snap")
        P.create(K.Desk(cls.tmp / "A" / "desk"), name="after upgrade (fictional)", question="q2", cutoff="2026-12-31")
        cls.dA = RB.folder_digest(cls.tmp / "A_snap")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def copy(self, src, name):
        dst = pathlib.Path(tempfile.mkdtemp(prefix="c_", dir=self.tmp)) / name; shutil.copytree(self.tmp / src, dst); return dst


class MalformedLines(_Base):
    """IR43-S2-05."""
    LINES = (b'{"record": "x"}', b'{"record": [1]}', b'{"record": {"kind": ["a"]}}', b'{"kind": {"x": 1}}', b"[1, 2]", b'"s"', b"5", b"null",
             b"[" * 100000, b"\xff\xfe{", b'{"record": null, "kind": 7}')

    def test_reviewer_case_prints_a_verdict(self):
        dam = self.copy("A_snap", "dam"); j = dam / "desk/review/research.jsonl"; j.write_bytes(j.read_bytes() + b'{"record": "x"}\n')
        for lang in ("en", "fr"):
            rc, out, err = run("--workspace", self.tmp / "A", "--snapshot", dam, "--json", "--lang", lang)
            self.assertEqual(rc, 4); r = json.loads(out); self.assertEqual((r["verdict"], r["reason"]["code"]), ("NOT_BOUND", "DIVERGES")); self.assertNotIn("Traceback", out + err)

    def test_every_malformed_shape(self):
        for ln in self.LINES:
            for where in ("append", "only"):
                dam = self.copy("A_snap", "dam"); j = dam / "desk/review/research.jsonl"
                j.write_bytes((j.read_bytes() + ln + b"\n") if where == "append" else (ln + b"\n"))
                rc, out, err = run("--workspace", self.tmp / "A", "--snapshot", dam, "--json")
                self.assertIn(rc, (0, 4), (ln[:30], where, err[-300:])); r = json.loads(out); self.assertIn(r["verdict"], ("NOT_BOUND", "CANNOT_PROVE", "BOUND", "BOUND_WITH_LOSS"))
                c = RB.bind_snapshot(dam, self.tmp / "A")["snapshot_counts"]; self.assertTrue(all(isinstance(k, str) for k in c), c)

    def test_a_typed_refusal_keeps_its_own_code(self):
        import os
        ws = self.copy("A", "A_unreadable"); j = ws / "desk/review/research.jsonl"; os.chmod(j, 0)
        try:
            if os.access(j, os.R_OK):
                self.skipTest("running with privileges that read any file")
            rc, out, err = run("--workspace", ws, "--snapshot", self.tmp / "A_snap")
            self.assertEqual(rc, 1); self.assertEqual(json.loads(err)["refusal"], "ROLLBACK_UNREADABLE")
        finally:
            os.chmod(j, 0o600)


class WorkspaceLostHistory(_Base):
    """IR43-S2-06."""
    def test_reviewer_case_own_snapshot_after_a_lost_file(self):
        # R03-43 xf3 (IR43-S3-01) supersedes this case: a history file missing here cannot be told apart from one this workspace never had,
        # so it is NOT_BOUND (05af206c rule), never BOUND_WITH_LOSS; the text keeps 'Do not restore' and does not assert the snapshot's origin.
        lost = self.copy("A", "A_lost"); (lost / "desk/review/research.jsonl").unlink()
        r = RB.bind_snapshot(self.tmp / "A_snap", lost, self.dA)
        self.assertEqual((r["verdict"], r["reason"]["code"], r["digest"]["matches"]), ("NOT_BOUND", "MISSING_IN_WORKSPACE", True))
        self.assertEqual(r["workspace_loss"], [])
        en, fr = RB.snapshot_text(r, "en"), RB.snapshot_text(r, "fr")
        self.assertIn("Do not restore", en); self.assertIn("cannot be told apart from one this workspace never had", en)
        self.assertIn("Ne restaurez pas", fr); self.assertNotIn("'", fr.split("\n")[0])
        for lang in ("en", "fr"):
            rc, out, err = run("--workspace", lost, "--snapshot", self.tmp / "A_snap", "--snapshot-sha256", self.dA, "--json", "--lang", lang)
            self.assertEqual(rc, 4); self.assertEqual(json.loads(out)["verdict"], "NOT_BOUND"); self.assertNotIn(str(self.tmp), out + err)

    def test_a_shortened_file_is_a_loss_and_a_changed_one_diverges(self):
        short = self.copy("A", "A_short"); j = short / "desk/review/research.jsonl"; j.write_bytes(j.read_bytes()[:10])
        r = RB.bind_snapshot(self.tmp / "A_snap", short)
        self.assertEqual((r["verdict"], r["reason"]["code"]), ("BOUND_WITH_LOSS", "LONGER_THAN_WORKSPACE")); self.assertIn("(10 of its", RB.snapshot_text(r, "en"))
        self.assertIn(f"(10{NB}octets sur", RB.snapshot_text(r, "fr"))
        bent = self.copy("A", "A_bent"); j = bent / "desk/review/research.jsonl"; b = bytearray(j.read_bytes()[:10]); b[3] ^= 1; j.write_bytes(bytes(b))
        r = RB.bind_snapshot(self.tmp / "A_snap", bent)
        self.assertEqual((r["verdict"], r["reason"]["code"], r["reason"]["at"]), ("NOT_BOUND", "DIVERGES", 3)); self.assertIn("Do not restore", RB.snapshot_text(r, "en"))

    def test_nothing_left_to_compare_cannot_be_tied(self):
        gone = self.copy("A", "A_gone")
        for rel in RB.locations():
            if (gone / "desk" / rel).is_file():
                (gone / "desk" / rel).unlink()
        r = RB.bind_snapshot(self.tmp / "A_snap", gone)                           # R03-43 xf3 (IR43-S3-01): missing here -> NOT_BOUND
        self.assertEqual((r["verdict"], r["reason"]["code"]), ("NOT_BOUND", "MISSING_IN_WORKSPACE")); self.assertIn("cannot be shown to be this workspace's history", RB.snapshot_text(r, "en"))

    def test_a_digest_mismatch_still_wins(self):
        lost = self.copy("A", "A_lost"); (lost / "desk/review/research.jsonl").unlink()
        self.assertEqual(RB.bind_snapshot(self.tmp / "A_snap", lost, "0" * 64)["reason"]["code"], "DIGEST_MISMATCH")


class LinkedSnapshot(_Base):
    """IR43-S2-07."""
    def links(self, target_root, name, dir_link=False):
        s = pathlib.Path(tempfile.mkdtemp(prefix="l_", dir=self.tmp)) / name / "desk"; s.mkdir(parents=True); shutil.copy(self.tmp / "A/desk/DESK.json", s / "DESK.json")
        if dir_link:
            (s / "review").symlink_to(target_root / "desk/review", target_is_directory=True); return s.parent
        for rel in RB.locations():
            src = target_root / "desk" / rel
            if src.is_file():
                (s / rel).parent.mkdir(parents=True, exist_ok=True); (s / rel).symlink_to(src)
        return s.parent

    def refused(self, snap):
        with self.assertRaises(DeltaRefusal) as cm:
            RB.bind_snapshot(snap, self.tmp / "A", RB.folder_digest(snap))
        self.assertEqual(cm.exception.code, "ROLLBACK_SNAPSHOT_LINK")

    def test_reviewer_case_links_into_the_live_workspace(self):
        snap = self.links(self.tmp / "A", "links"); self.refused(snap)
        for lang, words in (("en", "symbolic link"), ("fr", "lien symbolique")):
            rc, out, err = run("--workspace", self.tmp / "A", "--snapshot", snap, "--lang", lang)
            self.assertEqual(rc, 1); r = json.loads(err); self.assertEqual(r["refusal"], "ROLLBACK_SNAPSHOT_LINK"); self.assertIn(words, r["text"])
            self.assertNotIn("Traceback", out + err); self.assertNotIn(str(self.tmp), r["text"])

    def test_a_linked_folder_or_a_link_elsewhere_is_refused(self):
        self.refused(self.links(self.tmp / "A", "dirlink", dir_link=True))
        self.refused(self.links(self.tmp / "A_snap", "elsewhere"))                      # links to a real snapshot copy: still not this snapshot's own bytes

    def test_a_real_copy_is_still_bound(self):
        self.assertEqual(RB.bind_snapshot(self.tmp / "A_snap", self.tmp / "A", self.dA)["verdict"], "BOUND")


if __name__ == "__main__":
    unittest.main()
