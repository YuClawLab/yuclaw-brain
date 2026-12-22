"""R03-51 xv (worker, Claude; developer evidence, not independent): no test or check may leave a server running.

XV-LEFTOVER-PG-01  disposable PostgreSQL 16 nodes of tests/test_form4_integration_pg16.py were left running after every installed-layout run:
                   setUpClass started the node, THEN read REPO/v3/schema.sql (absent in a test root without the package) and raised;
                   tearDownClass is skipped when setUpClass raises, so the node lived on (11 orphans found on Spark, 18-62 h old).
XV-LEFTOVER-SRV-01 post-seal journeys left practice servers (new session, `timeout` wrapper) when a step raised before the main server was
                   put back; tools/r0351_reap_children.py stops every leftover of a check by exact PID (Linux child subreaper)."""
import glob, json, os, pathlib, shutil, subprocess, sys, tempfile, textwrap, time, unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
REAP = ROOT / "tools" / "r0351_reap_children.py"
PGBIN = pathlib.Path("/usr/lib/postgresql/16/bin")


def _alive(pid):
    try:
        st = open(f"/proc/{pid}/stat").read()
    except OSError:
        return False
    return st[st.rindex(")") + 2] != "Z"


def _pg_ready():
    if not (PGBIN / "initdb").exists():
        return False
    try:
        import psycopg2  # noqa: F401
    except ImportError:
        return False
    return True


def _stop_nodes_under(tmp):
    """Owned cleanup for the test's own scratch: every postmaster.pid under `tmp` (a folder this test created)."""
    left = []
    for pidf in glob.glob(os.path.join(tmp, "**", "postmaster.pid"), recursive=True):
        data = os.path.dirname(pidf)
        try:
            pid = int(open(pidf).read().split()[0])
        except (OSError, ValueError, IndexError):
            continue
        if _alive(pid):
            left.append({"pid": pid, "data": data})
            subprocess.run([str(PGBIN / "pg_ctl"), "-D", data, "stop", "-m", "fast", "-w"], capture_output=True)
    return left


def _pkg_parent(mod):
    return str(pathlib.Path(__import__(mod).__file__).resolve().parents[1])


@unittest.skipUnless(sys.platform.startswith("linux"), "child subreaper is Linux-only")
class ReapChildren(unittest.TestCase):
    def run_reap(self, code, *extra):
        rec = pathlib.Path(tempfile.mkdtemp(prefix="xvreap-")) / "rec.json"
        self.addCleanup(shutil.rmtree, rec.parent, True)
        r = subprocess.run([sys.executable, "-B", str(REAP), "--record", str(rec), "--grace", "5", *extra, "--", sys.executable, "-c", code],
                           capture_output=True, text=True, timeout=120)
        return r, json.loads(rec.read_text())

    def test_detached_server_pattern_is_stopped_by_exact_pid(self):
        # the J12 pattern: `timeout` wrapper + new session, the parent exits without stopping it
        code = textwrap.dedent("""
            import subprocess, sys
            p = subprocess.Popen(["timeout", "--signal=TERM", "600", sys.executable, "-c", "import time; time.sleep(600)"], start_new_session=True)
            print(p.pid, flush=True); sys.exit(5)
        """)
        r, rec = self.run_reap(code)
        self.assertEqual(r.returncode, 5)                               # the command's own exit code is kept
        self.assertEqual(rec["state"], "LEFTOVERS_STOPPED"); self.assertTrue(rec["subreaper"])
        wrapper = int(r.stdout.split()[0])
        pids = [x["pid"] for x in rec["leftovers"]]
        self.assertIn(wrapper, pids)                                    # known by exact PID (it became the reaper's child)
        self.assertTrue(any("time.sleep(600)" in x["args"] or "timeout" in x["args"] for x in rec["leftovers"]))
        self.assertEqual(rec["remaining_children_after"], [])
        for p in pids:
            self.assertFalse(_alive(p), p)

    def test_grandchild_left_by_a_killed_wrapper_is_also_stopped(self):
        # a wrapper that ignores nothing but whose child is in yet another session: both levels are reaped
        code = textwrap.dedent("""
            import subprocess, sys
            inner = "import subprocess,sys,time; q=subprocess.Popen([sys.executable,'-c','import time; time.sleep(600)'], start_new_session=True); print(q.pid, flush=True); time.sleep(600)"
            p = subprocess.Popen([sys.executable, "-c", inner], start_new_session=True, stdout=subprocess.PIPE, text=True)
            print(p.pid, p.stdout.readline().strip(), flush=True)
        """)
        r, rec = self.run_reap(code)
        self.assertEqual(r.returncode, 0)
        mid, leaf = (int(x) for x in r.stdout.split())
        got = {x["pid"] for x in rec["leftovers"]}
        self.assertTrue({mid, leaf} <= got, (mid, leaf, got))
        self.assertFalse(_alive(mid)); self.assertFalse(_alive(leaf))

    def test_clean_command_and_fail_on_leftover(self):
        r, rec = self.run_reap("print('ok')")
        self.assertEqual((r.returncode, rec["state"], rec["leftovers"]), (0, "CLEAN", []))
        code = "import subprocess,sys; subprocess.Popen([sys.executable,'-c','import time; time.sleep(600)'], start_new_session=True)"
        r, rec = self.run_reap(code, "--fail-on-leftover")
        self.assertEqual(r.returncode, 97); self.assertEqual(len(rec["leftovers"]), 1)
        self.assertFalse(_alive(rec["leftovers"][0]["pid"]))

    def test_usage_errors(self):
        r = subprocess.run([sys.executable, "-B", str(REAP), "echo"], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 2)


@unittest.skipUnless(_pg_ready(), "PostgreSQL 16 + psycopg2 not present")
class DisposableNodesNeverLeak(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="xvpg-", dir="/tmp")          # short: the node's socket path must fit sun_path
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_form4_module_in_an_installed_layout_leaves_no_node(self):
        # the installed runner's layout: tests copied into a root that holds no package (no v3/schema.sql beside them)
        troot = pathlib.Path(self.tmp) / "root"; (troot / "tests").mkdir(parents=True)
        for n in ("test_form4_integration_pg16.py", "pg16_harness.py"):
            shutil.copy2(ROOT / "tests" / n, troot / "tests" / n)
        ttmp = pathlib.Path(self.tmp) / "t"; ttmp.mkdir()
        self.addCleanup(_stop_nodes_under, str(ttmp))                    # owned: runs before the folder is removed, even if an assertion fails
        pp = os.pathsep.join(x for x in [_pkg_parent("v3"), os.environ.get("PYTHONPATH", "")] if x)
        env = dict(os.environ, TMPDIR=str(ttmp), PYTHONPATH=pp, PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_form4_integration_pg16.py"],
                           cwd=troot, env=env, capture_output=True, text=True, timeout=600)
        left = _stop_nodes_under(str(ttmp))
        self.assertEqual(left, [], "a disposable PostgreSQL node outlived the test run:\n" + r.stdout[-1500:])
        self.assertEqual(r.returncode, 0, r.stdout[-2000:])            # and the module now runs (DDL from the imported v3 package)

    def test_harness_stops_the_node_when_setupclass_raises_after_start(self):
        troot = pathlib.Path(self.tmp) / "root2"; (troot / "tests").mkdir(parents=True)
        shutil.copy2(ROOT / "tests" / "pg16_harness.py", troot / "tests" / "pg16_harness.py")
        (troot / "tests" / "test_raise_after_start.py").write_text(textwrap.dedent('''
            import os, pathlib, subprocess, tempfile, unittest
            import pg16_harness as PGH
            PGBIN = pathlib.Path("/usr/lib/postgresql/16/bin")
            class T(unittest.TestCase):
                @classmethod
                def setUpClass(cls):
                    cls.tmp = tempfile.mkdtemp(prefix="yuclaw-xvraise-"); cls.data = os.path.join(cls.tmp, "data"); port = 58000 + os.getpid() % 900
                    sock, _ = PGH.socket_dir(cls.tmp, port)
                    assert subprocess.run([str(PGBIN / "initdb"), "-D", cls.data, "-A", "trust", "-U", "t", "--no-instructions"], capture_output=True).returncode == 0
                    assert subprocess.run([str(PGBIN / "pg_ctl"), "-D", cls.data, "-o", f"-p {port} -k {sock} -c listen_addresses=''", "-l", os.path.join(cls.tmp, "log"), "start", "-w"], capture_output=True).returncode == 0
                    PGH.stop_at_class_cleanup(cls, PGBIN, cls.data)
                    raise FileNotFoundError("simulated failure after the node started")
                def test_x(self):
                    pass
        '''))
        ttmp = pathlib.Path(self.tmp) / "t2"; ttmp.mkdir()
        self.addCleanup(_stop_nodes_under, str(ttmp))
        r = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_raise_after_start.py"],
                           cwd=troot, env=dict(os.environ, TMPDIR=str(ttmp), PYTHONDONTWRITEBYTECODE="1"), capture_output=True, text=True, timeout=300)
        self.assertIn("simulated failure after the node started", r.stdout)
        self.assertEqual(_stop_nodes_under(str(ttmp)), [], r.stdout[-1500:])


if __name__ == "__main__":
    unittest.main(verbosity=2)
