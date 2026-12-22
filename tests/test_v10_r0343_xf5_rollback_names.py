"""R03-43 xf5 (IR43-S5-04): a named pipe whose name only BEGINS like an interrupted-save copy or a restart acknowledgement, but that no
build opens (interrupted_copies needs the full HP._Q pattern; ack_files needs '<base>.history-restart-<number>.json'), is listed under
not_opened and never refuses the whole check. A pipe with a name a reader does open is still refused (typed).
Expected outcomes were written first (evidence_r0343_*/xf5/EXPECTED_XF5.json). FICTIONAL practice workspace. Worker check (Claude).
Every CLI run is a child process killed after a timeout.
Fails on 96ba9ae7: the three names below refuse the whole check (exit 1 ROLLBACK_UNREADABLE)."""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

from v9.delta import desk as K, practice as PR, rproject as P

TIMEOUT = 20
CHILD = "import sys; from v9.delta.cli import main; sys.exit(main(sys.argv[1:]))"


def cli(*args):
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p), PYTHONDONTWRITEBYTECODE="1")
    try:
        p = subprocess.run([sys.executable, "-B", "-c", CHILD, "rollback-check", *[str(a) for a in args]], capture_output=True, text=True, timeout=TIMEOUT, env=env)
    except subprocess.TimeoutExpired:
        return None, "", "HUNG"
    return p.returncode, p.stdout, p.stderr


class Names(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0343xf5_nm_"))
        PR.init(cls.tmp / "A"); P.create(K.Desk(cls.tmp / "A" / "desk"), name="p (fictional)", question="q", cutoff="2026-12-31")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def with_fifo(self, rel):
        w = pathlib.Path(tempfile.mkdtemp(prefix="c_", dir=self.tmp)) / "W"; shutil.copytree(self.tmp / "A", w); q = w / "desk" / rel
        q.parent.mkdir(parents=True, exist_ok=True); os.mkfifo(q); return w

    def test_names_no_build_opens_are_listed(self):
        for rel in ("review/research.jsonl.interrupted-notes", "review/research.jsonl.history-restart-old.json", "review/research.jsonl.history-restart-1.json.bak",
                    "theses/theses.jsonl.interrupted-2026-12-01", "scenarios/scenarios_all.jsonl.history-restart-.json"):
            with self.subTest(rel=rel):
                w = self.with_fifo(rel)
                rc, out, err = cli("--workspace", w, "--target", "R03-21F", "--json")
                self.assertIsNotNone(rc, "blocked"); self.assertIn(rc, (0, 4), err)
                self.assertIn({"file": rel, "why": "NOT_A_REGULAR_FILE"}, json.loads(out)["not_opened"])
                for lang, head in (("en", "Not opened and not assessed"), ("fr", "Non ouverts et non évalués")):
                    rc, out, err = cli("--workspace", w, "--target", "R03-21F", "--lang", lang)
                    self.assertIn(rc, (0, 4), err); self.assertIn(rel, next(ln for ln in out.splitlines() if ln.startswith(head)))

    def test_names_a_build_opens_still_refuse(self):
        for rel in ("review/research.jsonl.interrupted-20261201T000000Z-5", "review/research.jsonl.interrupted-20261201T000000Z-5-0123456789ab-2",
                    "review/research.jsonl.history-restart-1.json", "scenarios/scenarios_all.jsonl.history-restart-12.json"):
            with self.subTest(rel=rel):
                rc, out, err = cli("--workspace", self.with_fifo(rel), "--target", "R03-21F")
                self.assertIsNotNone(rc, "blocked"); self.assertEqual((rc, json.loads(err)["refusal"]), (1, "ROLLBACK_UNREADABLE"))


if __name__ == "__main__":
    unittest.main()
