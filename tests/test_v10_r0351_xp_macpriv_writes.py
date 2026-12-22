"""R03-51 xp (MASTER s06 macOS; C2; WA-O4 follow-up ordered by MASTER s06): the macOS private SERVER may write only its workspace
(the desk's parent folder, which holds the desk, ledger, archive and output) and a private session scratch folder (its TMPDIR, removed at
the end); an unrelated synthetic folder owned by the launcher must stay untouched, and the live self-check must show both sides.

NOTHING HERE IS A macOS RESULT. Spark is Linux; the sandbox is never applied in these tests. FAKE platform objects (no sandbox) and FAKE
server children show that every path that cannot prove the write scope REFUSES startup (MAC_PRIVATE_UNAVAILABLE) and leaves no process.
Expected rule texts, reasons and folder lists are written by hand.

Fails on ae3b93ab: render_server_profile had no write rules (the profile was `(allow default)` for files: "write destinations remain
unrestricted"), write_locations did not exist, the self-check had no write probes and launch() never checked an unrelated location."""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import v9.delta as _v9d
from v9.delta import macpriv as M

PKG = pathlib.Path(_v9d.__file__).resolve().parents[2]


class ProfileWriteRules(unittest.TestCase):
    def test_writes_only_in_the_listed_folders(self):
        t = M.render_server_profile(8123, ["/opt/py/bin/python3.12"], write_dirs=["/Users/a/Fictional", "/private/var/folders/zz/T/ymps-1"])
        rules = [ln.strip() for ln in t.splitlines() if ln.strip().startswith("(")]
        self.assertIn("(deny file-write*)", rules)
        writes = [r for r in rules if r.startswith("(allow file")]
        self.assertEqual(writes, ['(allow file-write* (subpath "/Users/a/Fictional"))', '(allow file-write* (subpath "/private/var/folders/zz/T/ymps-1"))',
                                  '(allow file-write-data (literal "/dev/null"))'])
        self.assertLess(rules.index("(allow default)"), rules.index("(deny file-write*)"))
        self.assertLess(rules.index("(deny file-write*)"), rules.index('(allow file-write* (subpath "/Users/a/Fictional"))'))
        # no folder at all: every write refused except the null device
        t0 = M.render_server_profile(8123, ["/x"])
        self.assertEqual([r.strip() for r in t0.splitlines() if r.strip().startswith("(allow file")], ['(allow file-write-data (literal "/dev/null"))'])

    def test_template_guards(self):
        tpl = M.SERVER_PROFILE.read_text(encoding="utf-8")
        for bad in (tpl.replace(";; @WRITE@", ""), tpl.replace("(deny file-write*)", ""), tpl + '\n(allow file-write* (subpath "/Users"))\n', tpl + "\n(allow default)\n",
                    tpl + '\n(allow file* (subpath "/"))\n'):
            with self.assertRaises(ValueError):
                M.render_server_profile(80, ["/x"], bad, write_dirs=["/Users/a/w"])
        with self.assertRaises(ValueError):
            M.render_server_profile(80, ["/x"], write_dirs=["/Users/a/w\n(allow default)"])
        with self.assertRaises(ValueError):
            M.render_server_profile(80, ["/x"], write_dirs=["relative/path"])


class WriteLocations(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="r51xp-", dir="/tmp"); self.root = pathlib.Path(self.tmp) / "w"
        for d in ("desk", "research/ledger", "out", "scratch"):
            (self.root / d).mkdir(parents=True)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def kw(self, **over):
        k = {"workspace": str(self.root / "research" / "ledger"), "out_dir": str(self.root / "out"), "desk_dir": str(self.root / "desk")}
        k.update(over); return k

    def test_workspace_root_and_scratch_only(self):
        sc = str(self.root.parent / "ymps-x"); os.mkdir(sc)
        got = M.write_locations(self.kw(), sc, home="/home/nobody-r51", runtime=("/usr/lib/python3",))
        self.assertEqual(got, sorted([os.path.realpath(self.root), os.path.realpath(sc)]))      # ledger and out lie inside the workspace root
        far = pathlib.Path(self.tmp) / "elsewhere-out"; far.mkdir()
        got2 = M.write_locations(self.kw(out_dir=str(far)), sc, home="/home/nobody-r51")
        self.assertEqual(got2, sorted([os.path.realpath(self.root), os.path.realpath(far), os.path.realpath(sc)]))

    def test_too_broad_or_covering_the_runtime_is_refused(self):
        sc = str(self.root / "scratch")
        cases = {"desk directly in /tmp": self.kw(desk_dir="/tmp/desk-r51-none"), "workspace is the home folder": self.kw(workspace=str(self.root)),
                 "out is /": self.kw(out_dir="/")}
        for name, kw in cases.items():
            with self.subTest(name):
                with self.assertRaises(ValueError):
                    M.write_locations(kw, sc, home=str(self.root) if "home" in name else "/home/nobody-r51")
        with self.assertRaises(ValueError):                                                     # an ancestor of the home folder
            M.write_locations(self.kw(), sc, home=str(self.root / "desk" / "me"))
        with self.assertRaises(ValueError):                                                     # the installed runtime inside the workspace
            M.write_locations(self.kw(), sc, home="/home/nobody-r51", runtime=(str(self.root / "venv" / "lib"),))


class _FakeOps:
    """FAKE platform object: NO sandbox is applied."""
    name = "FAKE-no-sandbox"

    def __init__(self, child_code=None):
        self.child_code = child_code; self.wrapped = []; self.required = M.REQUIRED_SELF_CHECK

    def check(self):
        return None

    def wrap(self, profile, argv):
        self.wrapped.append(profile)
        return argv if self.child_code is None else [sys.executable, "-B", "-c", self.child_code]

    def positive_mach(self):
        return "ALLOWED"


def _child(chk, *, touch=False, record=None, stay=False):
    """A FAKE server child: sends READY with the given self-check; optionally changes the launcher's unrelated folder (as an unconfined
    server would), records the start environment and the GO state, then ends (or waits)."""
    return ("import json,os,sys,time; sys.path.insert(0, %r); from v9.delta import macpriv as M; s=json.loads(os.environ[M.ENV_CHILD]);"
            "c=s['canary'];\n"
            "if %r: open(os.path.join(c['write_dir'],'dropped.txt'),'w').write('x')\n"
            "M.send(s['fds'][1], {'v': M.SCHEMA, 'id': '0', 'op': 'ready', 'self_check': %r})\n"
            "g=M.recv(s['fds'][0], 0)\n"
            "if %r: open(%r,'w').write(json.dumps({'tmpdir': os.environ.get('TMPDIR'), 'go': g and g[0], 'canary': c}))\n"
            "time.sleep(30 if %r else 0)\n") % (str(PKG), touch, chk, bool(record), record or "", stay)


class LaunchWriteScope(unittest.TestCase):
    def setUp(self):
        from v9.delta import practice as PR
        self.tmp = tempfile.mkdtemp(prefix="r51xw-", dir="/tmp"); self.root = pathlib.Path(self.tmp) / "w"; PR.init(self.root)
        self.kw = {"workspace": str(self.root / "research" / "ledger"), "out_dir": str(self.root / "out"), "port": 0, "host": "127.0.0.1", "batch_file": None,
                   "brief_dir": None, "desk_dir": str(self.root / "desk"), "egress_lock": None}
        self.procs = []; real = subprocess.Popen

        def track(*a, **k):
            p = real(*a, **k); self.procs.append(p); return p
        self.patch = mock.patch.object(M.subprocess, "Popen", side_effect=track); self.patch.start()
        # R03-52 xv: observe only the scratch/canary folders THIS launch makes (a diff of the shared /tmp also saw other suites' folders)
        self.made = []; real_mkdtemp = tempfile.mkdtemp

        def made(*a, **k):
            d = real_mkdtemp(*a, **k)
            if os.path.basename(d).startswith(("ymps-", "ymp-")):
                self.made.append(d)
            return d
        self.patch_tmp = mock.patch.object(M.tempfile, "mkdtemp", side_effect=made); self.patch_tmp.start()

    def tearDown(self):
        self.patch.stop(); self.patch_tmp.stop()
        for p in self.procs:
            if p.poll() is None:
                p.kill(); p.wait(10)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _launch(self, ops):
        out = open(os.devnull, "w")
        try:
            return M.launch(self.kw, profile="private", ops=ops, out=out, ready_timeout=60)
        finally:
            out.close()

    def _refused(self, ops):
        from v9.delta.contracts import DeltaRefusal
        with self.assertRaises(DeltaRefusal) as cm:
            self._launch(ops)
        self.assertEqual(cm.exception.code, "MAC_PRIVATE_UNAVAILABLE")
        for p in self.procs:
            self.assertIsNotNone(p.poll(), "a started server was left running")
        self.assertTrue(self.made, "the launch made no scratch folder, so the leftover check below would prove nothing")
        self.assertEqual([d for d in self.made if os.path.lexists(d)], [], "scratch or canary folder left behind")
        return str(cm.exception)

    def _good(self):
        chk = {k: "DENIED errno 1 EPERM" for k in M.REQUIRED_SELF_CHECK}; chk["write_session_scratch"] = "ALLOWED"; return chk

    def test_no_sandbox_writes_are_observed_and_refused(self):
        ops = _FakeOps(); msg = self._refused(ops)
        self.assertIn("SELF_CHECK_NOT_DENIED", msg)
        for k in ("write_unrelated_create", "write_unrelated_modify", "write_unrelated_delete", "write_unrelated_new_folder"):
            self.assertIn(k, msg)
        prof = ops.wrapped[0]
        self.assertIn("(deny file-write*)", prof)
        self.assertIn("(allow file-write* (subpath %s))" % json.dumps(os.path.realpath(self.root)), prof)
        self.assertNotIn(json.dumps(os.path.realpath(self.tmp)) + "))", prof)                    # the folder above the workspace is not writable

    def test_report_says_denied_but_the_unrelated_folder_changed(self):
        self.assertIn("WRITE_CANARY_CHANGED", self._refused(_FakeOps(_child(self._good(), touch=True, stay=True))))

    def test_scratch_write_refused_is_not_a_proof(self):
        chk = self._good(); chk["write_session_scratch"] = "DENIED errno 1 EPERM"
        self.assertIn("SELF_CHECK_WRITE_POSITIVE", self._refused(_FakeOps(_child(chk, stay=True))))

    def test_each_write_entry_alone_refuses(self):
        for k in M.WRITE_DENIED:
            with self.subTest(k):
                chk = self._good(); chk[k] = "ALLOWED"
                msg = self._refused(_FakeOps(_child(chk, stay=True))); self.assertIn("SELF_CHECK_NOT_DENIED", msg); self.assertIn(k, msg)

    def test_proven_scope_starts_with_a_private_scratch_that_is_removed(self):
        rec = pathlib.Path(self.tmp) / "child.json"
        rc = self._launch(_FakeOps(_child(self._good(), record=str(rec))))
        self.assertEqual(rc, 0)
        got = json.loads(rec.read_text()); st = got["go"]["state"]
        self.assertTrue(os.path.basename(got["tmpdir"]).startswith("ymps-")); self.assertFalse(os.path.exists(got["tmpdir"]), "session scratch not removed")
        self.assertFalse(os.path.exists(got["canary"]["write_dir"]))
        self.assertEqual(st["write_scope"], {"rule": "WORKSPACE_AND_SESSION_SCRATCH_ONLY", "locations": 2, "session_scratch": "REMOVED_AT_END"})
        self.assertIs(st["launcher_observed"]["unrelated_write_location_untouched"], True)
        self.assertNotIn(str(self.root), json.dumps(st["write_scope"]))                                  # no path in the record the pages read

    def test_workspace_too_broad_refuses_before_anything_starts(self):
        self.kw["desk_dir"] = "/tmp/desk-r51-none"
        with mock.patch.object(M, "_canaries", side_effect=AssertionError("nothing may start")):
            msg = self._refused(_FakeOps())
        self.assertIn("WRITE_SCOPE_INVALID", msg); self.assertEqual(self.procs, [])


class SelfCheckProbesWrite(unittest.TestCase):
    """Positive control of the probes themselves (unconfined process, launcher-owned synthetic folder): each probe really performs its
    write, so a DENIED answer under the sandbox is a refusal, not a probe that did nothing."""

    def test_unconfined_probes_succeed_and_change_only_the_synthetic_folder(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as td:
            wdir = os.path.join(td, "untouched"); os.mkdir(wdir); wfile = os.path.join(wdir, "keep.txt"); open(wfile, "w").write("k")
            sc = os.path.join(td, "scratch"); os.mkdir(sc)
            with mock.patch.dict(os.environ, {"TMPDIR": sc}):
                out = M._write_self_check({"write_dir": wdir, "write_file": wfile})
            self.assertEqual(set(out), set(M.WRITE_DENIED) | {"write_session_scratch"})
            self.assertTrue(all(v == "ALLOWED" for v in out.values()), out)
            self.assertEqual(sorted(os.listdir(wdir)), ["created-by-server.txt", "folder-by-server"]); self.assertEqual(os.listdir(sc), [])
            self.assertFalse(M._write_canary_untouched(wdir, wfile))
        self.assertEqual(M._write_self_check({}), {**{k: "NOT_GIVEN" for k in M.WRITE_DENIED}, "write_session_scratch": "NOT_GIVEN"})


class PageSaysTheWriteScope(unittest.TestCase):
    """AI Protection (EN/FR) states the write limit of the macOS server sandbox with a FAKE passed record; still UNVERIFIED ON MAC."""

    def test_en_fr(self):
        import copy
        from v9.delta import netlock as NL, protection_view as PV
        saved = copy.deepcopy(NL.STATE); NL.STATE.clear()
        try:
            NL.adopt_external({"mechanism": M.MECHANISM, "applied_at": "2026-12-21T00:00:00Z", "profile": "private", "ui_port": 8123,
                               "self_check": {"x": "DENIED errno 1 EPERM"}, "self_check_passed": True, "verified_on_mac": False})
            en, fr = PV.runtime_html("en"), PV.runtime_html("fr")
        finally:
            NL.STATE.clear(); NL.STATE.update(saved)
        self.assertIn("no file written outside this workspace and a private scratch folder for this session", en); self.assertIn("UNVERIFIED ON MAC", en)
        self.assertIn("aucun fichier écrit hors de ce dossier de travail et d’un dossier temporaire privé propre à cette session", fr)
        self.assertIn("NON VÉRIFIÉ SUR MAC", fr); self.assertNotIn("d'aucune", fr); self.assertNotIn("/tmp", en + fr)


if __name__ == "__main__":
    unittest.main()
