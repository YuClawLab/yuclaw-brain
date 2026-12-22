"""R03-52 xp (XP-SRV-WRITE-01; lead order): the Linux locked start (--profile private / --egress-lock) limits the SERVER's file writes.

  * Started from the command line, a locked start runs a launcher and a server child. The launcher makes a private scratch folder
    (the server's TMPDIR) and a canary folder with one file; the server applies one Landlock rule set that refuses outbound TCP (as
    before) AND file writes outside its workspace folders, its scratch folder and /dev/null; then it TRIES forbidden writes against the
    canaries and the home folder. It starts only if every forbidden write was refused and its own scratch was writable; otherwise it
    refuses to start with WRITE_LIMIT_UNAVAILABLE (EN/FR). When the server ends, the launcher checks the canary and removes both folders.
  * A legitimate save in the workspace still works under the limit; the default start is unchanged (one process, no limit).
Expected values written by hand. Linux with Landlock only (skipped elsewhere)."""
import json
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
LINUX = sys.platform.startswith("linux")
CODE = "import sys;sys.path.insert(0,sys.argv[1]);from v9.delta.cli import main;sys.exit(main(sys.argv[2:]))"


def _env(**kw):
    e = {"HOME": os.environ.get("HOME", "/tmp"), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}
    if os.environ.get("PYTHONPATH"):
        e["PYTHONPATH"] = os.environ["PYTHONPATH"]
    if os.environ.get("TMPDIR"):        # R03-52 lead: keep the suite's own temporary folder (the launcher used /tmp when it was dropped)
        e["TMPDIR"] = os.environ["TMPDIR"]
    e.update(kw); return e


def _ours(prefix, pid=None):
    """R03-52 lead: the launcher's folders, as full paths, from BOTH places it may use (the temporary folder, or /tmp when that path is
    too long for a socket); with pid, only that launcher's own folders (ylw-<pid>- / ylwc-<pid>-), so a concurrent run cannot interfere.
    Before this fix the test listed only the test process's temporary folder while _env() dropped TMPDIR for the launcher: under a suite
    runner that sets TMPDIR the folders were made in /tmp and never seen (lead/suite_0b8ef275, lead/installed_0b8ef275: '0 != 2 : []')."""
    out = set()
    for d in {tempfile.gettempdir(), "/tmp"}:
        try:
            names = os.listdir(d)
        except OSError:
            continue
        out |= {os.path.join(d, n) for n in names if n.startswith(prefix) and (pid is None or n.startswith((f"ylw-{pid}-", f"ylwc-{pid}-")))}
    return sorted(out)


class _NR(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


@unittest.skipUnless(LINUX, "Linux Landlock")
class LockedStart(unittest.TestCase):
    def setUp(self):
        from v9.delta import practice as PR
        self.tmp = tempfile.mkdtemp(prefix="r52wl-"); self.root = pathlib.Path(PR.init(pathlib.Path(self.tmp) / "w")["root"])
        self.p = None

    def tearDown(self):
        if self.p is not None and self.p.poll() is None:
            self.p.kill(); self.p.wait(30)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def start(self, *extra, env=None):
        self.p = subprocess.Popen([sys.executable, "-B", "-c", CODE, str(ROOT), "start", str(self.root), "--port", "0", *extra],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env or _env())
        lines = []
        for _ in range(12):
            ln = self.p.stdout.readline(); lines.append(ln)
            m = re.search(r"http://127\.0\.0\.1:(\d+)/ pid=(\d+)", ln)
            if m:
                return int(m.group(1)), int(m.group(2)), lines
            if not ln:
                break
        self.p.wait(30); return None, None, lines + [self.p.stderr.read()]

    def req(self, port, path, data=None):
        op = urllib.request.build_opener(_NR, urllib.request.ProxyHandler({}))
        try:
            with op.open(urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=urllib.parse.urlencode(data).encode() if data is not None else None), timeout=120) as r:
                return r.status, r.read().decode(), dict(r.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode(), dict(e.headers)

    def test_private_start_limits_writes_saves_still_work_and_cleans_up(self):
        before = _ours("ylw")
        port, server_pid, lines = self.start("--profile", "private")
        self.assertIsNotNone(port, "".join(lines)[-2000:])
        text = "".join(lines)
        self.assertIn("file-write limit applied", text)                                  # printed only after every forbidden write was refused
        self.assertNotEqual(server_pid, self.p.pid)                                      # a launcher and a server child
        made = sorted(set(_ours("ylw", self.p.pid)) - set(before)); self.assertEqual(len(made), 2, made)   # its scratch (ylw-) and canary (ylwc-) folders
        launcher = self.p.pid
        st, h, _ = self.req(port, "/desk?lang=en"); tok = re.search(r'name="csrf" value="([^"]+)"', h).group(1)
        desk_before = {str(p) for p in (self.root / "desk").rglob("*")}
        st, _, hd = self.req(port, "/form/view?lang=fr", {"csrf": tok, "to": "/review/board", "c1": "ZZNR-T1.v1", "c1n": "Colonne A (fictive)", "c2": "ZZCP-T1.v1"})
        self.assertEqual(st, 303)
        st, h, _ = self.req(port, hd["Location"]); self.assertEqual(st, 200)
        m = re.search(r'<form method="post" action="(/review/board/save[^"]*)">(.*?)</form>', h, re.S)
        self.assertIsNotNone(m, "no save form on the board answer: " + str(re.findall(r'data-refusal="[^"]*"', h)))
        fields = dict(re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)"', m.group(2))); fields["bname"] = "Tableau fictif — limite d’écriture"
        st, body, hd = self.req(port, m.group(1).replace("&amp;", "&"), fields)                # a legitimate save inside the workspace still works
        self.assertIn(st, (200, 303), body[-800:]); self.assertNotIn("data-refusal", body)
        self.assertTrue({str(p) for p in (self.root / "desk").rglob("*")} - desk_before, "the save wrote nothing in the workspace")
        st, h, _ = self.req(port, "/protection?lang=fr"); self.assertEqual(st, 200); self.assertIn('data-egress-lock="ON"', h)
        self.p.send_signal(signal.SIGTERM); self.p.wait(60)
        err = self.p.stderr.read(); self.assertNotIn("WRITE_CANARY_CHANGED", err)
        self.assertEqual(sorted(set(_ours("ylw", launcher)) - set(before)), [], "the launcher left its folders behind")
        with self.assertRaises(ProcessLookupError):
            os.kill(server_pid, 0)

    def test_folders_of_a_killed_launcher_are_removed_by_the_next_locked_start(self):
        before = _ours("ylw")
        port, server_pid, lines = self.start("--profile", "private"); self.assertIsNotNone(port, "".join(lines)[-2000:])
        made = sorted(set(_ours("ylw", self.p.pid)) - set(before)); self.assertEqual(len(made), 2, made)
        self.p.kill(); self.p.wait(30)                                                   # SIGKILL: the launcher cannot clean up; its server ends with it
        for _ in range(100):
            try:
                os.kill(server_pid, 0); time.sleep(0.1)
            except ProcessLookupError:
                break
        self.assertEqual(sorted(set(_ours("ylw")) & set(made)), made)                    # still there
        port, _pid, lines = self.start("--profile", "private"); self.assertIsNotNone(port, "".join(lines)[-2000:])
        self.assertEqual(sorted(set(_ours("ylw")) & set(made)), [], "a stale scratch or canary folder of a dead launcher was left")
        self.p.send_signal(signal.SIGTERM); self.p.wait(60)

    def test_default_start_is_unchanged(self):
        before = _ours("ylw")
        port, server_pid, lines = self.start()
        self.assertIsNotNone(port, "".join(lines)[-2000:])
        self.assertEqual(server_pid, self.p.pid); self.assertNotIn("file-write limit", "".join(lines)); self.assertEqual(_ours("ylw", self.p.pid), [])

    def test_a_too_broad_write_location_refuses_to_start(self):
        r = subprocess.run([sys.executable, "-B", "-c", CODE, str(ROOT), "serve", "--workspace", "/", "--out", str(self.root / "out"), "--desk", str(self.root / "desk"),
                            "--port", "0", "--profile", "private"], capture_output=True, text=True, timeout=120, env=_env())
        self.assertEqual(r.returncode, 1, r.stderr[-800:]); self.assertEqual(json.loads(r.stderr.strip().splitlines()[-1])["refusal"], "WRITE_LIMIT_UNAVAILABLE")

    def test_an_in_process_locked_start_without_the_launcher_is_refused(self):
        r = subprocess.run([sys.executable, "-B", "-c", "import sys;sys.path.insert(0,sys.argv[1])\nfrom v9.delta import web\nfrom v9.delta.contracts import DeltaRefusal\n"
                            "try:\n    web.serve(sys.argv[2]+'/research/ledger', sys.argv[2]+'/out', 0, '127.0.0.1', desk_dir=sys.argv[2]+'/desk', profile='private')\n"
                            "except DeltaRefusal as e:\n    print('REFUSED', e.code)", str(ROOT), str(self.root)], capture_output=True, text=True, timeout=120, env=_env())
        self.assertIn("REFUSED WRITE_LIMIT_UNAVAILABLE", r.stdout, r.stderr[-800:])


class PackageRoot(unittest.TestCase):
    def test_the_server_child_imports_the_same_package(self):
        """R03-52 xp: the launcher's child is started with -c and the package's import root; it was the v9 folder itself (found only when the
        working folder happened to be the checkout), so an installed start from any other folder could not import v9."""
        from v9.delta import linlock as L
        import v9
        self.assertEqual(pathlib.Path(L._pkg_root()), pathlib.Path(v9.__file__).resolve().parents[1])
        self.assertTrue((pathlib.Path(L._pkg_root()) / "v9" / "delta" / "linlock.py").is_file())


CHILD = r'''
import json, os, sys
sys.path.insert(0, sys.argv[1])
from v9.delta import netlock
scope = json.loads(sys.argv[2]); out = {}
try:
    netlock.apply(0, write_scope=scope)
    out["started"] = True
except netlock.WriteLimitError as e:
    out["started"] = False; out["error"] = "WriteLimitError"
st = netlock.state().get("write_limit") or {}
out["self_check"] = st.get("self_check")
def tryw(p):
    try:
        with open(p, "w") as f: f.write("x")
        return "WRITTEN"
    except PermissionError: return "DENIED"
out["unrelated"] = tryw(sys.argv[3]); out["inside"] = tryw(sys.argv[4])
print(json.dumps(out))
'''


@unittest.skipUnless(LINUX, "Linux Landlock")
class WriteRulesInAChild(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp(prefix="r52wr-")
        self.scratch, self.ws, self.cdir, self.unrel = (os.path.join(self.t, n) for n in ("scratch", "ws", "canary", "unrelated"))
        for d in (self.scratch, self.ws, self.cdir, self.unrel):
            os.mkdir(d)
        self.cfile = os.path.join(self.cdir, "keep.txt")
        with open(self.cfile, "w") as f:
            f.write("canary\n")

    def tearDown(self):
        shutil.rmtree(self.t, ignore_errors=True)

    def run_child(self, dirs):
        scope = {"dirs": dirs, "files": ["/dev/null"], "scratch": self.scratch, "canary": {"dir": self.cdir, "file": self.cfile, "content": "canary\n"}}
        r = subprocess.run([sys.executable, "-B", "-c", CHILD, str(ROOT), json.dumps(scope), os.path.join(self.unrel, "x.txt"), os.path.join(self.ws, "saved.txt")],
                           capture_output=True, text=True, timeout=120, env=_env())
        if "implemented for Linux" in r.stderr or "cannot restrict TCP" in r.stderr:
            self.skipTest("no Landlock ABI 4 here")
        self.assertEqual(r.returncode, 0, r.stderr[-1500:]); return json.loads(r.stdout.strip().splitlines()[-1])

    def test_writes_outside_are_refused_inside_allowed_and_every_probe_denied(self):
        o = self.run_child([self.scratch, self.ws])
        self.assertTrue(o["started"]); self.assertEqual((o["unrelated"], o["inside"]), ("DENIED", "WRITTEN"))
        sc = o["self_check"]; self.assertTrue(sc["passed"]); self.assertEqual(sc["positive_control_scratch"], "WRITTEN")
        for k in ("create_file_in_canary_folder", "open_canary_file_for_writing", "truncate_canary_file", "remove_canary_file", "rename_canary_file", "make_folder_in_canary_folder"):
            self.assertTrue(sc[k].startswith("DENIED"), (k, sc[k]))
        self.assertEqual(os.listdir(self.unrel), []); self.assertEqual(open(self.cfile).read(), "canary\n")

    def test_a_forbidden_write_that_succeeds_refuses(self):
        o = self.run_child([self.scratch, self.ws, self.cdir])                          # a wrong scope: the canary folder is writable
        self.assertFalse(o["started"]); self.assertEqual(o["error"], "WriteLimitError"); self.assertFalse(o["self_check"]["passed"])
        self.assertEqual(sorted(os.listdir(self.cdir)), ["keep.txt"]); self.assertEqual(open(self.cfile).read(), "canary\n")   # probes undone


if __name__ == "__main__":
    unittest.main()
