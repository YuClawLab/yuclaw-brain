"""R03-43 xf5 (IR43-S5-01): rollback-check never blocks on a named pipe reached through a desk folder that is a symbolic link.

Every history location (every family: review/, theses/, scenarios/ and the others history_restart.REL lists) is checked with stat through
the path (xf3's check, restored), and a history folder the walk does not enter (it, or a folder above it, is a link) is listed one level deep,
so a journal, an interrupted-save copy or a restart acknowledgement there is refused (typed), and anything else there is listed in not_opened.
Expected outcomes were written first (evidence_r0343_*/xf5/EXPECTED_XF5.json). FICTIONAL practice workspaces. Worker check (Claude).
Every CLI run is a child process killed after a timeout, so a regression shows as a failure, never as a hung test run.
Fails on 96ba9ae7: desk/review or desk/theses linked to an outside folder whose journal is a named pipe blocks (child killed after the
timeout); desk/scenarios likewise passes silently (exit 0, NO_KNOWN_DIFFERENCE, not_opened [])."""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

from v9.delta import desk as K, practice as PR, rollback as RB, rproject as P

TIMEOUT = 20
CHILD = "import sys; from v9.delta.cli import main; sys.exit(main(sys.argv[1:]))"


def cli(*args):
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p), PYTHONDONTWRITEBYTECODE="1")
    try:
        p = subprocess.run([sys.executable, "-B", "-c", CHILD, "rollback-check", *[str(a) for a in args]], capture_output=True, text=True, timeout=TIMEOUT, env=env)
    except subprocess.TimeoutExpired:
        return None, "", "HUNG"
    return p.returncode, p.stdout, p.stderr


class LinkedFolder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0343xf5_lnk_"))
        PR.init(cls.tmp / "A"); P.create(K.Desk(cls.tmp / "A" / "desk"), name="p (fictional)", question="q", cutoff="2026-12-31")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def linked(self, folder, fifo_name=None):
        """A copy of the practice workspace whose desk/<folder> is a symbolic link to a copy outside it; `fifo_name` (relative to the
        linked folder) is made a named pipe there."""
        base = pathlib.Path(tempfile.mkdtemp(prefix="c_", dir=self.tmp)); w = base / "W"; shutil.copytree(self.tmp / "A", w, symlinks=True)
        src = w / "desk" / folder; out = base / "outside"
        if src.exists():
            shutil.copytree(src, out, symlinks=True); shutil.rmtree(src)
        else:
            out.mkdir(parents=True)
        src.parent.mkdir(parents=True, exist_ok=True); os.symlink(out, src)
        if fifo_name:
            q = out / fifo_name; q.parent.mkdir(parents=True, exist_ok=True)
            if q.exists() or q.is_symlink():
                q.unlink()
            os.mkfifo(q)
        return w

    def test_every_history_location_under_a_linked_folder(self):
        cases = []
        for loc in RB.locations():
            parts = pathlib.PurePosixPath(loc).parts
            if len(parts) < 2:
                continue                                                         # protection_receipts.jsonl sits in the desk folder itself
            cases.append((parts[0], "/".join(parts[1:])))                        # the top folder is the link
            if len(parts) > 2:
                cases.append(("/".join(parts[:-1]), parts[-1]))                  # the journal's own folder is the link
        self.assertGreaterEqual(len(cases), 17)

        def one(c):
            folder, name = c; w = self.linked(folder, name)
            return c, cli("--workspace", w, "--target", "R03-21F", "--json")
        with ThreadPoolExecutor(max_workers=8) as ex:
            res = list(ex.map(one, cases))
        self.assertEqual([c for c, (rc, _o, _e) in res if rc is None], [], "blocked on a named pipe")
        for (folder, name), (rc, out, err) in res:
            with self.subTest(folder=folder, name=name):
                self.assertEqual(rc, 1, (out, err)); e = json.loads(err)
                self.assertEqual(e["refusal"], "ROLLBACK_UNREADABLE"); self.assertNotIn(str(self.tmp), out + err); self.assertNotIn("Traceback", err)

    def test_reviewer_three_families_en_fr(self):
        for folder, name in (("scenarios", "scenarios.jsonl"), ("review", "research.jsonl"), ("theses", "theses.jsonl")):
            w = self.linked(folder, name)
            for lang in ("en", "fr"):
                with self.subTest(folder=folder, lang=lang):
                    rc, out, err = cli("--workspace", w, "--target", "R03-21F", "--lang", lang)
                    self.assertIsNotNone(rc, f"{folder}: blocked"); self.assertEqual(rc, 1, (out, err))
                    e = json.loads(err); self.assertEqual((e["refusal"], e["lang"]), ("ROLLBACK_UNREADABLE", lang))

    def test_copies_and_acknowledgements_under_a_linked_folder(self):
        for name in ("research.jsonl.interrupted-20261201T000000Z-5", "research.jsonl.history-restart-1.json"):
            with self.subTest(name=name):
                rc, out, err = cli("--workspace", self.linked("review", name), "--target", "R03-21F")
                self.assertIsNotNone(rc); self.assertEqual((rc, json.loads(err)["refusal"]), (1, "ROLLBACK_UNREADABLE"))

    def test_other_pipe_under_a_linked_folder_is_listed(self):
        rc, out, err = cli("--workspace", self.linked("review", "notes.fifo"), "--target", "R03-21F", "--json")
        self.assertIsNotNone(rc); self.assertIn(rc, (0, 4), err)
        self.assertIn({"file": "review/notes.fifo", "why": "NOT_A_REGULAR_FILE"}, json.loads(out)["not_opened"])

    def test_controls_linked_folders_regular_files(self):
        for folder in ("scenarios", "review", "theses", "review/ops"):
            with self.subTest(folder=folder):
                rc, out, err = cli("--workspace", self.linked(folder), "--target", "R03-21F", "--json")
                # R03-52 lead (L-ROLLBACK-R0352-FORMATS-01): this build saves research-record/2, which every established target refuses (whole history);
                # the linked folder's regular files decide nothing else: that row is the only one (exit 4).
                self.assertEqual(rc, 4, err); r = json.loads(out)
                self.assertEqual((r["verdict"], r["not_opened"], [x["why"] for x in r["records"]]), ("UNSAFE", [], ["RESEARCH_FORMAT_NOT_READ"]))


if __name__ == "__main__":
    unittest.main()
