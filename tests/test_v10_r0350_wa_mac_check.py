"""R03-50 wa: tools/candidate_handoff/mac_check_r0350.py (the Mac handoff of NEXT.md step 6, prepared; NEVER run on a Mac by Claude).

Linux-side tests of its argument handling, its JSON structure (everything NOT_RUN off a Mac), its pure evaluators (with hand-written
synthetic inputs) and its embedded code (compiles under the 3.10 floor). One test runs the private-session HARNESS child on Linux with the
Linux outbound lock STANDING IN for the macOS server sandbox (labelled; not a macOS result) to show the harness itself works.
Fails on 26be7672: the script does not exist."""
import contextlib
import importlib.util
import json
import os
import pathlib
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest

import v9.delta as _v9d

PKG = pathlib.Path(_v9d.__file__).resolve().parents[2]
# the Mac check is a commit tool, not a wheel member: locate it beside the tests (checkout or copied test root), never beside the installed package
SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "tools" / "candidate_handoff" / "mac_check_r0350.py"
LINUX = sys.platform == "linux"
STEPS = ("base_r0349", "reader_suite", "pdf_import", "interrupted_jobs", "stale_ids", "busy_port", "corrupt_package", "private_cli", "private_session")


def _mod():
    spec = importlib.util.spec_from_file_location("mac_check_r0350", SCRIPT); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


class Arguments(unittest.TestCase):
    def _run(self, *args):
        return subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), *args], capture_output=True, text=True, timeout=60)

    def test_bad_arguments_are_refused_before_anything(self):
        with tempfile.TemporaryDirectory() as d:
            w = pathlib.Path(d) / "work"
            for sha in ("abc", "g" * 64, "a" * 63, "a" * 65, ""):
                r = self._run("--candidate", d, "--expect-wheel-sha256", sha, "--work", str(w))
                self.assertEqual(r.returncode, 2, sha); self.assertIn("64 hexadecimal", r.stderr)
            r = self._run("--candidate", d, "--expect-wheel-sha256", "a" * 64, "--work", str(w), "--only", "pdf_import,nonsense")
            self.assertEqual(r.returncode, 2); self.assertIn("unknown step(s) nonsense", r.stderr)
            r = self._run("--candidate", d, "--work", str(w))
            self.assertEqual(r.returncode, 2)
            self.assertFalse(w.exists())                                                   # nothing written on refused arguments

    def test_only_parsing(self):
        m = _mod()
        a = m.parse_args(["--candidate", "c", "--expect-wheel-sha256", "A" * 64, "--work", "w", "--only", " pdf_import , busy_port "])
        self.assertEqual(a.only_steps, ["pdf_import", "busy_port"])
        self.assertIsNone(m.parse_args(["--candidate", "c", "--expect-wheel-sha256", "a" * 64, "--work", "w"]).only_steps)
        self.assertEqual(m.STEPS, STEPS)

    @unittest.skipIf(sys.platform == "darwin", "off-Mac behaviour")
    def test_off_a_mac_everything_is_not_run_and_the_json_says_so(self):
        with tempfile.TemporaryDirectory() as d:
            w = pathlib.Path(d) / "work"; out = pathlib.Path(d) / "o" / "r.json"
            r = self._run("--candidate", d, "--expect-wheel-sha256", "a" * 64, "--work", str(w), "--out", str(out))
            self.assertEqual(r.returncode, 2)
            j = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(j["schema"], "yuclaw.mac-check-r0350/1"); self.assertEqual(tuple(j["steps"]), STEPS)
            self.assertTrue(all(v == {"status": "NOT_RUN", "reason": "NOT_A_MAC (this check proves nothing on another system)"} for v in j["steps"].values()))
            self.assertEqual(j["automated_result"], "FAIL"); self.assertEqual(j["reason"], "NOT_A_MAC")
            self.assertIsNone(j["who_ran_it"]); self.assertIs(j["claude_ran_this_on_a_mac"], False); self.assertEqual(j["platform"], sys.platform)
            self.assertFalse((w / "Vérif YUCLAW d’essai é").exists())                     # no venv, no install
            self.assertEqual(sorted(p.name for p in pathlib.Path(d).iterdir()), ["o"])     # nothing else written

    def test_embedded_code_compiles(self):
        m = _mod()
        for name in ("TEST_RUNNER", "PDF_CHECK", "JOBS_CHECK", "STALE_CHECK", "SESSION_DRIVER", "SESSION_CHILD"):
            compile(getattr(m, name), name, "exec")
        if shutil.which("python3.10"):
            for name in ("TEST_RUNNER", "PDF_CHECK", "JOBS_CHECK", "STALE_CHECK", "SESSION_DRIVER", "SESSION_CHILD"):
                r = subprocess.run(["python3.10", "-c", "import sys; compile(sys.stdin.read(), 'x', 'exec')"], input=getattr(m, name), capture_output=True, text=True, timeout=60)
                self.assertEqual(r.returncode, 0, name + r.stderr)


class Evaluators(unittest.TestCase):
    def test_fold_base(self):
        m = _mod()
        base = {"automated_result": "PASS", "reason": None, "steps": {"host": {"status": "PASS"}, "recovery": {"status": "PASS", "corrupt_refused": True, "replay_reproduced": True}}}
        f = m.fold_base(base)
        self.assertEqual(f["base_r0349"]["status"], "PASS"); self.assertEqual(f["corrupt_package"]["status"], "PASS")
        f = m.fold_base({"automated_result": "FAIL", "steps": {"recovery": {"status": "FAIL", "corrupt_refused": False}}})
        self.assertEqual((f["base_r0349"]["status"], f["corrupt_package"]["status"]), ("FAIL", "FAIL"))
        f = m.fold_base({"automated_result": "FAIL", "steps": {"recovery": {"status": "NOT_RUN"}}})
        self.assertEqual(f["corrupt_package"]["status"], "NOT_RUN")
        f = m.fold_base(None)
        self.assertEqual((f["base_r0349"]["status"], f["corrupt_package"]["status"]), ("FAIL", "NOT_RUN"))

    def test_eval_tests(self):
        m = _mod(); a, b, c = m.TEST_FILES
        good = {a: [["x.DarwinProbe.test_1", "PASS", ""], ["x.LinuxSide.test_2", "SKIP", "Linux"]], b: [["y.T.t", "PASS", ""]], c: [["z.T.t", "PASS", ""]]}
        self.assertEqual(m.eval_tests(good)["status"], "PASS")
        self.assertEqual(m.eval_tests(dict(good, **{a: [["x.DarwinProbe.test_1", "SKIP", "not darwin"]]}))["status"], "FAIL")   # skips are not a pass
        self.assertEqual(m.eval_tests(dict(good, **{b: [["y.T.t", "PASS", ""], ["y.T.u", "ERROR", "tb"]]}))["status"], "FAIL")
        self.assertEqual(m.eval_tests({a: good[a], b: good[b]})["status"], "FAIL")                                             # a file missing
        self.assertEqual(m.eval_tests(dict(good, **{c: []}))["status"], "FAIL")                                                 # nothing ran

    def test_eval_private_pages(self):
        m = _mod()
        attrs = ('data-lock-mechanism="macos-seatbelt-server/1" data-egress-lock="ON" data-profile="private" data-reader-check="AVAILABLE" '
                 'data-offline-setting="1" data-unix-sockets="REFUSED"')
        en = f"<section {attrs}>This server: private profile on macOS — …</section>"; fr = f"<section {attrs}>Ce serveur : profil privé sur macOS — …</section>"
        self.assertEqual(m.eval_private_pages(en, fr)["status"], "PASS")
        self.assertEqual(m.eval_private_pages(en.replace("AVAILABLE", "UNAVAILABLE"), fr)["status"], "FAIL")
        self.assertEqual(m.eval_private_pages(en, fr.replace(" :", " :"))["status"], "FAIL")
        self.assertEqual(m.eval_private_pages(en + "/Users/someone", fr)["status"], "FAIL")
        self.assertEqual(m.eval_private_pages("", "")["status"], "FAIL")

    def test_eval_lsof(self):
        m = _mod()
        head = "COMMAND PID USER FD TYPE DEVICE SIZE/OFF NODE NAME\n"
        ok = head + ("Python 41 u 3u IPv4 0xa 0t0 TCP 127.0.0.1:8123 (LISTEN)\n"
                     "Python 41 u 7u IPv4 0xb 0t0 TCP 127.0.0.1:8123->127.0.0.1:50211 (ESTABLISHED)\n")
        self.assertEqual(m.eval_lsof(ok, 8123)["status"], "PASS")
        self.assertEqual(m.eval_lsof(head, 8123)["status"], "PASS")
        for bad in ("Python 41 u 8u IPv4 0xc 0t0 TCP 192.168.1.5:50000->93.184.216.34:443 (ESTABLISHED)\n",
                    "Python 41 u 8u IPv4 0xc 0t0 TCP 127.0.0.1:50000->127.0.0.1:1082 (ESTABLISHED)\n",
                    "Python 41 u 8u IPv4 0xc 0t0 TCP 127.0.0.1:9999 (LISTEN)\n",
                    "Python 41 u 9u IPv4 0xd 0t0 UDP *:5353\n"):
            self.assertEqual(m.eval_lsof(head + bad, 8123)["status"], "FAIL", bad)

    def test_eval_session(self):
        m = _mod()
        rep = {"reader_check": {"available": True, "via_launcher": True}, "lock_mechanism": "macos-seatbelt-server/1",
               "imports": {k: {"status": "OK"} for k in ("csv", "html_text", "html_tables", "xlsx_inspect", "xlsx_snapshot", "zip", "returned_workbook", "pdf")},
               "after_go_outbound": {"tcp_to_check_script_listener": "DENIED errno 1", "unix_relay_to_check_script_listener": "DENIED errno 1"},
               "check_script_listeners_received": {"tcp": 0, "unix": 0}}
        self.assertEqual(m.eval_session(rep)["status"], "PASS")
        r2 = json.loads(json.dumps(rep)); r2["imports"]["pdf"] = {"status": "NOT_RUN_TOOL_ABSENT"}
        self.assertEqual(m.eval_session(r2)["status"], "NOT_RUN")                         # a class not exercised is not a pass
        for mut in (lambda r: r["imports"]["zip"].update(status="REFUSED"), lambda r: r["after_go_outbound"].update(tcp_to_check_script_listener="ALLOWED"),
                    lambda r: r["check_script_listeners_received"].update(unix=1), lambda r: r["reader_check"].update(via_launcher=None),
                    lambda r: r.update(lock_mechanism=None), lambda r: r.update(after_go_outbound={}), lambda r: r["imports"].pop("csv")):
            r3 = json.loads(json.dumps(rep)); mut(r3)
            self.assertEqual(m.eval_session(r3)["status"], "FAIL")
        self.assertEqual(m.eval_session({})["status"], "FAIL")

    def test_finish_never_counts_not_run(self):
        m = _mod()
        a = m.parse_args(["--candidate", "c", "--expect-wheel-sha256", "a" * 64, "--work", "w"])
        res = m.new_result(a)
        for k in STEPS:
            res["steps"][k] = {"status": "PASS"}
        self.assertEqual(m.finish(res)["automated_result"], "PASS")
        res["steps"]["pdf_import"] = m.not_run("pdftotext absent")
        self.assertEqual(m.finish(res)["automated_result"], "FAIL"); self.assertIn("pdf_import=NOT_RUN", res["reason"])


@unittest.skipUnless(LINUX, "Linux outbound lock as a STAND-IN for the macOS server sandbox")
class SessionHarnessOnALinuxStandIn(unittest.TestCase):
    """The private-session harness (SESSION_CHILD) driven by the real launcher; the Linux outbound lock stands in for sandbox-exec. Shows
    the harness code works end to end (reader through the launcher for every class, outbound attempts after start); NOT a macOS result."""

    def test_harness_report_evaluates(self):
        m = _mod()
        from v9.delta import practice as PR
        tmp = tempfile.mkdtemp(prefix="r50wm-", dir="/tmp")
        try:
            root = pathlib.Path(tmp) / "w"; PR.init(root)
            d = pathlib.Path(tmp); tcp = socket.socket(); tcp.bind(("127.0.0.1", 0)); tcp.listen(4); tcp.setblocking(False)
            ux = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); up = str(d / "l.sock"); ux.bind(up); ux.listen(4); ux.setblocking(False)
            report = d / "rep.json"
            driver = (
                "import json, sys\nsys.path.insert(0, sys.argv[1])\nfrom v9.delta import macpriv as MP\n"
                "class S(MP.MacOps):\n"
                "    name = 'linux-standin-FAKE'\n"
                "    required = ('tcp_connect_launcher_canary', 'udp_send_launcher_canary', 'unix_connect_launcher_canary', 'unix_socketpair', 'tcp_bind_new_port')\n"
                "    def check(self):\n        return None\n"
                "    def wrap(self, profile, argv):\n"
                "        pre = 'import sys; sys.path.insert(0, %r); from v9.delta import netlock as NL; NL.apply(0, profile=\"private\"); NL.STATE.clear(); exec(compile(sys.argv[1], \"session_child\", \"exec\"))' % sys.argv[1]\n"
                "        return [sys.executable, '-B', '-c', pre, sys.argv[3]]\n"
                "MP.launch(json.loads(sys.argv[2]), profile='private', ops=S())\n")
            kw = {"workspace": str(root / "research" / "ledger"), "out_dir": str(root / "out"), "port": 0, "host": "127.0.0.1", "batch_file": None, "brief_dir": None,
                  "desk_dir": str(root / "desk"), "egress_lock": None}
            env = {"HOME": os.environ.get("HOME", "/tmp"), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "TMPDIR": "/tmp",
                   "MACCHECK_LISTENERS": json.dumps({"tcp_port": tcp.getsockname()[1], "unix_path": up}), "MACCHECK_REPORT": str(report)}
            r = subprocess.run([sys.executable, "-B", "-c", driver, str(PKG), json.dumps(kw), m.SESSION_CHILD], capture_output=True, text=True, timeout=600, env=env)
            got = {"tcp": 0, "unix": 0}
            for k, s_ in (("tcp", tcp), ("unix", ux)):
                with contextlib.suppress(BlockingIOError, OSError):
                    c, _ = s_.accept(); c.close(); got[k] += 1
            tcp.close(); ux.close()
            self.assertTrue(report.exists(), r.stdout[-2000:] + r.stderr[-3000:])
            rep = json.loads(report.read_text()); rep["check_script_listeners_received"] = got
            ev = m.eval_session(rep)
            want = "PASS" if shutil.which("pdftotext") else "NOT_RUN"
            self.assertEqual(ev["status"], want, json.dumps(rep, indent=1)[:4000])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
