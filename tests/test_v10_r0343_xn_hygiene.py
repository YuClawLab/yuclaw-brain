"""R03-43 §03 test hygiene (worker xn; worker check (Claude)). unittest-compatible.

1. The guard (tests/private_data_guard.py) classifies reads, copies and writes of private material, and an end-to-end run in a fresh
   interpreter against a SYNTHETIC private project (never the real one) shows a copy of the private desk refused before any byte
   is copied, a read refused, a write refused, a write-through symlink refused, and public archive reads allowed.
2. The two tests the order names (test_v10_bindings.py, test_v10_r0322_clauses.py) no longer name the real run directory as a desk
   source, and no NEW test file may start relying on it: the inventory of files that still do is fixed (a ratchet; the list can
   only shrink). Static reading of the test files only — the product is imported from wherever it is installed."""
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)) if str(HERE) not in sys.path else None
import private_data_guard as G  # noqa: E402

P = G.PROJECT
# Files that still read or copy real desk/research material at 4cfc2a72+xn (each such test is SKIPPED by the guard with
# PRIVATE_DATA_BLOCKED / PRIVATE_DATA_COPY_BLOCKED until it gets a synthetic fixture). The set may only shrink.
# R03-44 (worker ym, order §24): every file of that list now runs on fictional fixtures; the set is EMPTY. A test that asserts a
# property of a real record is allowed only as an opt-in REAL_RECORD_PROPERTY test (skipped unless YUCLAW_TESTS_PRIVATE_DATA=1, with a
# synthetic twin): the general allow-list rule of tests/real_record_inventory.py, ratcheted in tests/test_v10_r0344_ym_hygiene.py.
STILL_REAL = set()
DESK_USE = re.compile(r"""(RUN|RT\.RUN|run)\s*/\s*["'](desk|research)|run/desk|run/research|industry_watch_inbox|CATALOG_v7""")


def _real_desk_users():
    """Files with an ORDINARY real-record use (outside opt-in REAL_RECORD_PROPERTY tests and their own helpers)."""
    import real_record_inventory as RI
    return {f for f, sc in RI.inventory(HERE, exclude=(pathlib.Path(__file__).name,)).items() if sc["other_lines"]}


class Classification(unittest.TestCase):
    def test_reads_copies_and_writes_of_private_material_are_typed(self):
        c = G.classify
        self.assertEqual(c("open", (f"{P}/run/desk/DESK.json", "r", 0))[0], G.READ_CODE)
        self.assertEqual(c("open", (f"{P}/run/research/ledger/x.jsonl", "rb", 0))[0], G.READ_CODE)
        self.assertEqual(c("os.scandir", (f"{P}/industry_watch_inbox",))[0], G.READ_CODE)
        self.assertEqual(c("shutil.copytree", (f"{P}/run/desk", "/tmp/x/desk"))[0], G.COPY_CODE)
        self.assertEqual(c("shutil.copyfile", (f"{P}/run/desk/canada/CATALOG_v7.json", "/tmp/x/c.json"))[0], G.COPY_CODE)
        self.assertEqual(c("open", (f"{P}/run/v10/evidence_r0342_x/a.json", "w", 0))[0], G.WRITE_CODE)          # earlier evidence: never written
        self.assertEqual(c("open", (f"{P}/run/v10/candidates/X/w.whl", None, os.O_WRONLY | os.O_CREAT))[0], G.WRITE_CODE)
        self.assertEqual(c("os.symlink", (f"{P}/run/v10/sources", "/tmp/x/v10/sources", None))[0], G.WRITE_CODE)   # a write-through link
        self.assertEqual(c("os.mkdir", (f"{P}/run/v10/sources/new", 0o777, None))[0], G.WRITE_CODE)
        self.assertEqual(c("shutil.copytree", ("/tmp/a", f"{P}/run/desk/b"))[0], G.WRITE_CODE)
        self.assertIsNone(c("open", (f"{P}/run/v10/sources/cifr/doc.htm", "rb", 0)))                       # public archive: read allowed
        self.assertIsNone(c("open", (f"{P}/run/v10/candidates/X/w.whl", "rb", 0)))
        self.assertIsNone(c("open", ("/tmp/x/desk/DESK.json", "w", 0)))
        self.assertIsNone(c("open", (3, "r", 0)))                                                           # a file descriptor: not a path

    def test_opt_in_lifts_reads_only(self):
        seen = []
        g = G.Guard(lambda m: seen.append(("read", m)), lambda m: seen.append(("write", m)), allow_reads=True)
        g("open", (f"{P}/run/desk/DESK.json", "r", 0)); self.assertEqual(seen, [])
        g("shutil.copytree", (f"{P}/run/desk", "/tmp/x")); self.assertEqual(seen[-1][0], "read")              # the copy callback (skip): never lifted
        self.assertIn(G.COPY_CODE, seen[-1][1])
        g("open", (f"{P}/run/desk/DESK.json", "a", 0)); self.assertEqual(seen[-1][0], "write")


HARNESS = textwrap.dedent('''
    import json, os, pathlib, shutil, sys
    sys.path.insert(0, sys.argv[1]); import private_data_guard as G
    class Stop(BaseException): pass
    res = []
    def on(kind):
        def f(m): raise Stop(kind + "|" + m)
        return f
    G.install(on("SKIP"), on("FAIL"))
    P = pathlib.Path(G.PROJECT); T = pathlib.Path(sys.argv[2])
    def attempt(name, fn):
        try:
            fn(); res.append([name, "DONE"])
        except Stop as e:
            res.append([name, str(e).split("|")[0], str(e).split("|")[1].split(":")[0]])
    attempt("copy_desk", lambda: shutil.copytree(P / "run/desk", T / "desk"))
    attempt("read_desk", lambda: (P / "run/desk/DESK.json").read_text())
    attempt("list_research", lambda: os.listdir(P / "run/research"))
    attempt("write_evidence", lambda: (P / "run/v10/evidence_old/new.json").write_text("x"))
    attempt("link_sources", lambda: (T / "sources").symlink_to(P / "run/v10/sources"))
    attempt("read_public_source", lambda: (P / "run/v10/sources/doc.htm").read_text())
    attempt("write_scratch", lambda: (T / "ok.txt").write_text("ok"))
    res.append(["desk_copied", (T / "desk").exists()])
    print(json.dumps(res))
''')


class EndToEnd(unittest.TestCase):
    def test_guard_in_a_fresh_interpreter_on_a_synthetic_private_project(self):
        with tempfile.TemporaryDirectory(prefix="r0343-xn-guard-") as td:
            proj = pathlib.Path(td) / "project"; scratch = pathlib.Path(td) / "scratch"; scratch.mkdir()
            for rel, body in (("run/desk/DESK.json", "{}"), ("run/research/ledger/x.jsonl", ""), ("run/v10/sources/doc.htm", "<p>public</p>"), ("run/v10/evidence_old/a.json", "{}")):
                f = proj / rel; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(body)
            env = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "YUCLAW_TESTS_PRIVATE_PROJECT": str(proj), "PYTHONDONTWRITEBYTECODE": "1"}
            r = subprocess.run([sys.executable, "-I", "-c", HARNESS, str(HERE), str(scratch)], env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr)
            import json
            got = {x[0]: x[1:] for x in json.loads(r.stdout)}
            self.assertEqual(got["copy_desk"], ["SKIP", G.COPY_CODE]); self.assertEqual(got["desk_copied"], [False])
            self.assertEqual(got["read_desk"], ["SKIP", G.READ_CODE]); self.assertEqual(got["list_research"], ["SKIP", G.READ_CODE])
            self.assertEqual(got["write_evidence"], ["FAIL", G.WRITE_CODE]); self.assertFalse((proj / "run/v10/evidence_old/new.json").exists())
            self.assertEqual(got["link_sources"], ["FAIL", G.WRITE_CODE]); self.assertFalse((scratch / "sources").exists())
            self.assertEqual(got["read_public_source"], ["DONE"]); self.assertEqual(got["write_scratch"], ["DONE"])


class Inventory(unittest.TestCase):
    def test_the_named_tests_no_longer_use_the_real_desk(self):
        users = _real_desk_users()
        self.assertNotIn("test_v10_bindings.py", users)
        self.assertNotIn("test_v10_r0322_clauses.py", users)

    def test_no_new_test_file_relies_on_real_records(self):
        users = _real_desk_users()
        self.assertEqual(sorted(users - STILL_REAL), [], "a test file started reading the real desk/research: use tests/xn_synthetic_fixtures.py or practice.init")


if __name__ == "__main__":
    unittest.main()


class Network(unittest.TestCase):
    def test_outbound_attempts_are_typed_and_loopback_is_not(self):
        c = G.classify_net; s = object()
        self.assertEqual(c("socket.connect", (s, ("93.184.216.34", 443)))[0], G.NET_CODE)
        self.assertEqual(c("socket.getaddrinfo", ("www.sec.gov", 443, 0, 0, 0))[0], G.NET_CODE)
        self.assertEqual(c("socket.gethostbyname", ("example.invalid",))[0], G.NET_CODE)
        self.assertEqual(c("socket.sendto", (s, ("8.8.8.8", 53)))[0], G.NET_CODE)
        for ok in (("socket.connect", (s, ("127.0.0.1", 8766))), ("socket.connect", (s, ("::1", 1, 0, 0))), ("socket.getaddrinfo", ("localhost", 80, 0, 0, 0)),
                   ("socket.getaddrinfo", ("127.0.0.1", 80, 0, 0, 0)), ("socket.connect", (s, "/var/run/x.sock")), ("socket.gethostbyaddr", ("127.0.0.1",)), ("socket.getaddrinfo", (None, 0, 0, 0, 0))):
            self.assertIsNone(c(*ok), ok)

    def test_a_blocked_attempt_never_leaves_the_process(self):
        """A fresh interpreter with the network hook: resolving and connecting outward are stopped before the call is made."""
        code = textwrap.dedent('''
            import json, socket, sys
            sys.path.insert(0, sys.argv[1]); import private_data_guard as G
            class Stop(BaseException): pass
            def stop(m): raise Stop(m)
            G.install_net(stop); out = []
            for name, fn in (("resolve", lambda: socket.getaddrinfo("www.sec.gov", 443)), ("connect", lambda: socket.create_connection(("192.0.2.1", 9), timeout=0.2))):
                try:
                    fn(); out.append([name, "DONE"])
                except Stop as e:
                    out.append([name, str(e).split(":")[0]])
                except OSError as e:
                    out.append([name, "OSERROR"])
            print(json.dumps(out))''')
        r = subprocess.run([sys.executable, "-I", "-c", code, str(HERE)], env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}, capture_output=True, text=True, timeout=60)
        import json
        self.assertEqual(json.loads(r.stdout), [["resolve", G.NET_CODE], ["connect", G.NET_CODE]], r.stderr)
