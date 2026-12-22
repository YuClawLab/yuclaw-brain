"""R03-51 xp: tools/candidate_handoff/mac_check_r0351.py, the SUCCESSOR Mac check (mac_check_r0350.py stays byte-identical beside it).
PREPARED; NEVER run on a Mac by Claude. Linux-side tests of arguments, the off-Mac JSON (everything NOT_RUN, exit 2 recorded, manual steps
separate and empty), the wheel identity gate, the pure evaluators (hand-written synthetic inputs) and the embedded code (3.10 floor).
Fails on ae3b93ab: the script does not exist."""
import hashlib
import importlib.util
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

TOOLS = pathlib.Path(__file__).resolve().parents[1] / "tools" / "candidate_handoff"
SCRIPT = TOOLS / "mac_check_r0351.py"
R0350_SHA = "807e2ba18da9608062d81b4b9d03ebd4cc79c3c5e2a7253be150a774e0c3704a"      # mac_check_r0350.py at ae3b93ab (git show | sha256sum)


def _mod():
    spec = importlib.util.spec_from_file_location("mac_check_r0351", SCRIPT); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


class Basics(unittest.TestCase):
    def test_predecessor_unchanged_and_imported_not_copied(self):
        self.assertEqual(hashlib.sha256((TOOLS / "mac_check_r0350.py").read_bytes()).hexdigest(), R0350_SHA)
        m = _mod(); b = m.base_module(TOOLS)
        self.assertEqual(b.SCHEMA, "yuclaw.mac-check-r0350/1")
        child = m.session_child(b)
        self.assertIn('rep["writes"] = wr', child); self.assertLess(child.index('rep["writes"] = wr'), child.index('open(os.environ["MACCHECK_REPORT"]'))
        for code in (child, b.PDF_BYTES + m.PDF_VISIBILITY, m.DEPS_CHECK):
            compile(code, "embedded", "exec")
        py310 = shutil.which("python3.10")
        if py310 is None:                                                                  # recorded as a skip (NOT_RUN here), never as a pass
            self.skipTest("python3.10 is not on PATH: the 3.10 floor compile of the script was NOT_RUN in this environment")
        r = subprocess.run([py310, "-c", "import sys; compile(open(sys.argv[1]).read(), sys.argv[1], 'exec')", str(SCRIPT)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_arguments(self):
        with tempfile.TemporaryDirectory() as d:
            w = pathlib.Path(d) / "work"
            for sha in ("abc", "g" * 64, "a" * 63, ""):
                r = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), "--candidate", d, "--expect-wheel-sha256", sha, "--work", str(w)], capture_output=True, text=True, timeout=60)
                self.assertEqual(r.returncode, 2); self.assertIn("64 hexadecimal", r.stderr)
            r = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), "--candidate", d, "--expect-wheel-sha256", "a" * 64, "--work", str(w), "--only", "write_scope,x"],
                               capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 2); self.assertIn("unknown step(s) x", r.stderr); self.assertFalse(w.exists())

    @unittest.skipIf(sys.platform == "darwin", "off-Mac behaviour")
    def test_off_a_mac_everything_not_run_and_recorded(self):
        with tempfile.TemporaryDirectory() as d:
            out = pathlib.Path(d) / "o.json"
            r = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), "--candidate", d, "--expect-wheel-sha256", "b" * 64, "--work", str(pathlib.Path(d) / "w"), "--out", str(out)],
                               capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 2)
            j = json.loads(out.read_text())
        self.assertEqual(j["schema"], "yuclaw.mac-check-r0351/1"); self.assertEqual(j["exit_code"], 2); self.assertEqual(j["automated_result"], "FAIL")
        self.assertEqual(set(j["raw_statuses"].values()), {"NOT_RUN"}); self.assertEqual(len(j["raw_statuses"]), 10)
        self.assertIn("write_scope", j["steps"]); self.assertIn("pdf_visibility", j["steps"])
        self.assertTrue(all(v["status"] == "NOT_RUN" and v["observation"] is None for v in j["manual_steps"].values()))
        self.assertFalse(set(j["manual_steps"]) & set(j["steps"]))                              # manual never mixed with automated
        for k in ("platform", "machine", "python", "sandbox_exec_present"):
            self.assertIn(k, j["host"])
        self.assertIsNone(j["who_ran_it"]); self.assertFalse(j["claude_ran_this_on_a_mac"]); self.assertTrue(j["command"])

    def test_wheel_identity(self):
        m = _mod()
        with tempfile.TemporaryDirectory() as d:
            c = pathlib.Path(d); (c / "wheel").mkdir(); (c / "wheel" / "yuclaw-0-py3-none-any.whl").write_bytes(b"fictional wheel bytes")
            good = hashlib.sha256(b"fictional wheel bytes").hexdigest()
            self.assertEqual(m.wheel_identity(c, good)["status"], "PASS")
            bad = m.wheel_identity(c, "0" * 64); self.assertEqual(bad["status"], "FAIL"); self.assertIn("WHEEL_DIGEST_MISMATCH", bad["reason"])
            (c / "wheel" / "second.whl").write_bytes(b"x"); self.assertEqual(m.wheel_identity(c, good)["status"], "FAIL")


def _rep(**over):
    chk = {k: "DENIED errno 1 EPERM" for k in ("write_unrelated_create", "write_unrelated_modify", "write_unrelated_delete", "write_unrelated_new_folder")}
    chk["write_session_scratch"] = "ALLOWED"
    rep = {"self_check": chk, "writes": {"workspace_file": "ALLOWED", "unrelated_create": "DENIED errno 1", "unrelated_modify": "DENIED errno 1", "unrelated_delete": "DENIED errno 1"},
           "launcher_state": {"write_scope": {"rule": "WORKSPACE_AND_SESSION_SCRATCH_ONLY", "locations": 2, "session_scratch": "REMOVED_AT_END"}}}
    for k, v in over.items():
        sect, key = k.split("__")
        rep[sect][key] = v
    return rep


class Evaluators(unittest.TestCase):
    def test_write_scope(self):
        m = _mod()
        self.assertEqual(m.eval_write_scope(_rep(), True)["status"], "PASS")
        cases = {"self_check__write_unrelated_delete": "ALLOWED", "self_check__write_session_scratch": "DENIED errno 1 EPERM", "writes__workspace_file": "DENIED errno 1",
                 "writes__unrelated_create": "ALLOWED", "writes__unrelated_modify": "ALLOWED"}
        for k, v in cases.items():
            with self.subTest(k):
                r = m.eval_write_scope(_rep(**{k: v}), True); self.assertEqual(r["status"], "FAIL"); self.assertTrue(r["problems"])
        self.assertEqual(m.eval_write_scope(_rep(), False)["problems"], ["unrelated_folder_changed"])
        self.assertEqual(m.eval_write_scope(_rep(), None)["status"], "FAIL")
        self.assertEqual(m.eval_write_scope(None, True)["status"], "FAIL")
        r = _rep(); r["launcher_state"]["write_scope"]["rule"] = "NOT_REQUIRED_BY_THIS_PLATFORM_OBJECT"
        self.assertEqual(m.eval_write_scope(r, True)["problems"], ["launcher_record"])

    def test_pdf_visibility(self):
        m = _mod()
        absent = m.eval_pdf_visibility({"searched": ["/opt/homebrew/bin", "/usr/bin"], "found": None})
        self.assertEqual(absent["status"], "NOT_RUN"); self.assertIn("PDF_DEPENDENCY_OPTION", absent["reason"]); self.assertEqual(absent["pdf"], "NOT_RUN_TOOL_ABSENT")
        good = {"found": "/opt/homebrew/bin/pdftotext", "in_reader_policy": True, "reader": True, "state": "DERIVED", "n_pages": 2, "page_words": [True, True]}
        self.assertEqual(m.eval_pdf_visibility(good)["status"], "PASS")
        for k, v in (("in_reader_policy", False), ("reader", False), ("state", "TOOL_UNAVAILABLE"), ("n_pages", 1), ("page_words", [True, False]), ("page_words", [])):
            with self.subTest(k=k, v=v):
                self.assertEqual(m.eval_pdf_visibility(dict(good, **{k: v}))["status"], "FAIL")
        self.assertEqual(m.eval_pdf_visibility(None)["status"], "FAIL")

    def test_tree_digest_sees_every_change(self):
        m = _mod()
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d); (p / "keep.txt").write_text("k"); a = m.tree_digest(p)
            (p / "keep.txt").write_text("k2"); b = m.tree_digest(p); (p / "keep.txt").write_text("k"); self.assertEqual(m.tree_digest(p), a)
            (p / "new").mkdir(); c = m.tree_digest(p)
        self.assertEqual(len({a, b, c}), 3)


if __name__ == "__main__":
    unittest.main()
