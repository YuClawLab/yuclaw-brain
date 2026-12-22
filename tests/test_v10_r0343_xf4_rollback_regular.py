"""R03-43 xf4 (IR43-S4-01): rollback-check (operation B, and operation A with --snapshot) and every helper it calls open ONLY regular files.

Expected outcomes were written first (evidence_r0343_*/xf4/EXPECTED_S4_01.json). FICTIONAL practice workspaces. Worker check (Claude).
Every CLI run is a child process killed after a timeout, so a regression shows as a failure, never as a hung test run.
Fails on 0ca8233b: a named pipe at a restart acknowledgement (<journal>.history-restart-1.json) or an interrupted-save copy blocks operation B
(the child is killed after the timeout); read_ack blocks on a named pipe."""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor

from v9.delta import desk as K, history_presence as HP, practice as PR, rproject as P

TIMEOUT = 20
CHILD = "import sys; from v9.delta.cli import main; sys.exit(main(sys.argv[1:]))"


def cli(*args):
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p), PYTHONDONTWRITEBYTECODE="1")
    try:
        p = subprocess.run([sys.executable, "-B", "-c", CHILD, "rollback-check", *[str(a) for a in args]], capture_output=True, text=True, timeout=TIMEOUT, env=env)
    except subprocess.TimeoutExpired:
        return None, "", "HUNG"
    return p.returncode, p.stdout, p.stderr


def regular_files(root):
    out = []
    for dp, _dn, fn in os.walk(root):
        for n in fn:
            q = pathlib.Path(dp) / n
            if q.is_file() and not q.is_symlink():
                out.append(q.relative_to(root).as_posix())
    return sorted(out)


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0343xf4_rb_"))
        PR.init(cls.tmp / "A"); d = K.Desk(cls.tmp / "A" / "desk")
        P.create(d, name="p (fictional)", question="q", cutoff="2026-12-31")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def copy(self, name="W"):
        dst = pathlib.Path(tempfile.mkdtemp(prefix="c_", dir=self.tmp)) / name; shutil.copytree(self.tmp / "A", dst); return dst

    def fifo(self, w, rel):
        q = w / rel; q.parent.mkdir(parents=True, exist_ok=True)
        if q.exists() or q.is_symlink():
            q.unlink()
        os.mkfifo(q); return q


class ReviewerCases(_Base):
    def refused(self, rel):
        w = self.copy(); self.fifo(w, rel)
        for lang in ("en", "fr"):
            rc, out, err = cli("--workspace", w, "--target", "R03-21F", "--lang", lang)
            self.assertIsNotNone(rc, f"{rel}: rollback-check blocked (killed after {TIMEOUT} s)")
            self.assertEqual(rc, 1, (rel, out, err)); e = json.loads(err)
            self.assertEqual(e["refusal"], "ROLLBACK_UNREADABLE"); self.assertEqual(e["lang"], lang)
            self.assertNotIn(str(self.tmp), out + err); self.assertNotIn("Traceback", err)

    def test_acknowledgement_fifo_research(self):
        self.refused("desk/review/research.jsonl.history-restart-1.json")

    def test_acknowledgement_fifo_theses(self):
        self.refused("desk/theses/theses.jsonl.history-restart-1.json")

    def test_acknowledgement_fifo_scenarios_family(self):
        self.refused("desk/scenarios/scenarios_all.jsonl.history-restart-1.json")

    def test_acknowledgement_fifo_single_journal(self):
        self.refused("desk/review/drafts.jsonl.history-restart-1.json")

    def test_interrupted_copy_fifo(self):
        self.refused("desk/review/research.jsonl.interrupted-20261201T000000Z-10")
        self.refused("desk/theses/theses.jsonl.interrupted-20261201T000000Z-10-0123456789ab")

    def test_journal_fifo(self):
        self.refused("desk/review/research.jsonl")

    def listed(self, w, rel_in_desk):
        rc, out, err = cli("--workspace", w, "--target", "R03-21F", "--json")
        self.assertIsNotNone(rc, f"{rel_in_desk}: rollback-check blocked")
        self.assertIn(rc, (0, 4), err); res = json.loads(out)
        self.assertIn({"file": rel_in_desk, "why": "NOT_A_REGULAR_FILE"}, res["not_opened"])
        for lang, head in (("en", "Not opened and not assessed"), ("fr", "Non ouverts et non évalués")):
            rc, out, err = cli("--workspace", w, "--target", "R03-21F", "--lang", lang)
            line = next(ln for ln in out.splitlines() if ln.startswith(head)); self.assertIn(rel_in_desk, line)
            if lang == "fr":
                self.assertIn(" : ", line); self.assertNotIn("'", line)
        return res

    def test_fifo_elsewhere_is_listed_not_opened(self):
        for rel in ("notes_pipe", "packages/inbox/fictional.zip", "workbooks/exports/fictional.xlsx"):
            with self.subTest(rel=rel):
                w = self.copy(); self.fifo(w / "desk", rel)
                # R03-52 lead (L-ROLLBACK-R0352-FORMATS-01): this build saves research-record/2, which every established target refuses (whole history);
                # the fifo is listed and decides nothing: that row is the only one.
                r_ = self.listed(w, rel); self.assertEqual((r_["verdict"], [x["why"] for x in r_["records"]]), ("UNSAFE", ["RESEARCH_FORMAT_NOT_READ"]))

    def test_symlink_to_a_fifo_outside(self):
        w = self.copy(); outside = self.tmp / f"outside_{os.getpid()}"; os.mkfifo(outside)
        (w / "desk/review/link.json").symlink_to(outside)
        self.listed(w, "review/link.json")
        w2 = self.copy(); (w2 / "desk/review/research.jsonl.history-restart-1.json").symlink_to(outside)
        rc, _out, err = cli("--workspace", w2, "--target", "R03-21F")
        self.assertEqual((rc, json.loads(err)["refusal"]), (1, "ROLLBACK_UNREADABLE"))


class EveryFile(_Base):
    """Every regular file of a practice workspace replaced by a named pipe, one at a time (the general rule, not a list of places)."""
    def test_every_file_operation_b_and_a(self):
        files = regular_files(self.tmp / "A"); self.assertGreater(len(files), 15)

        def one(rel):
            res = []
            w = self.copy(); self.fifo(w, rel)
            rc, out, err = cli("--workspace", w, "--target", "R03-21F", "--json")
            res.append(("B", rel, rc, out, err))
            rc, out, err = cli("--workspace", self.tmp / "A", "--snapshot", w)
            res.append(("A-snapshot", rel, rc, out, err))
            rc, out, err = cli("--workspace", w, "--snapshot", self.tmp / "A")
            res.append(("A-workspace", rel, rc, out, err))
            return res
        with ThreadPoolExecutor(max_workers=8) as ex:
            results = [r for rs in ex.map(one, files) for r in rs]
        hung = [(op, rel) for op, rel, rc, _o, _e in results if rc is None]
        self.assertEqual(hung, [], "blocked on a named pipe")
        for op, rel, rc, out, err in results:
            with self.subTest(op=op, rel=rel):
                self.assertIn(rc, (0, 1, 4), err); self.assertNotIn("Traceback", err)
                if rc == 1:
                    self.assertIn("refusal", json.loads(err))
                elif op == "B" and rel.startswith("desk/"):
                    self.assertIn({"file": rel[5:], "why": "NOT_A_REGULAR_FILE"}, json.loads(out)["not_opened"])


class Helpers(unittest.TestCase):
    def test_read_regular_and_read_ack_never_open_a_pipe(self):
        tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0343xf4_hp_"))
        try:
            f = tmp / "j.jsonl.history-restart-1.json"; os.mkfifo(f); got = {}
            t = threading.Thread(target=lambda: got.update(a=HP.read_ack(f)), daemon=True); t.start(); t.join(10)
            if t.is_alive():                                                     # unblock the thread so the test run ends, then fail
                fd = os.open(f, os.O_WRONLY | os.O_NONBLOCK); os.close(fd); t.join(5)
                self.fail("read_ack blocked on a named pipe")
            self.assertEqual(got["a"]["state"], "UNREADABLE")
            with self.assertRaises(HP.NotRegularFile):
                HP.read_regular(f)
            with self.assertRaises(OSError):
                HP.read_regular(os.devnull)
            r = tmp / "r.json"; r.write_bytes(b"{}\n"); self.assertEqual(HP.read_regular(r), b"{}\n"); self.assertEqual(HP.read_regular(r, 1), b"{")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
