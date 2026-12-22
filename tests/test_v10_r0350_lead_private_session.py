"""R03-50 lead (NEXT.md step 2, "Exercise both the reader and server in the same private session"; Linux): one workbench started from the
CLI with --profile private (outbound lock required, offline, loopback) serves a page, accepts a financing import POSTed through that page,
and the import is parsed by the CONFINED reader inside the same locked session (the parse result, "unknown column", exists only after a
parse); after the import the AI Protection page of that same server still reports the lock ON, unix sockets REFUSED, recalculation not
started and the reader AVAILABLE, in EN and FR. Fictional practice data in a throwaway folder. Linux only (the lock is Linux-only;
macOS is NOT_RUN here: tools/candidate_handoff/mac_check_r0350.py private_session)."""
import html, os, pathlib, re, shutil, subprocess, sys, tempfile, unittest, urllib.parse, urllib.request

PKG = pathlib.Path(__file__).resolve().parents[1]
LINUX = sys.platform == "linux" and os.uname().machine in ("aarch64", "x86_64")


def _wait_line(p, pat, timeout=120):
    """readline until the pattern (bounded: the server prints its address within seconds; p is killed in finally)"""
    import time
    t0 = time.monotonic(); lines = []
    while time.monotonic() - t0 < timeout:
        line = p.stdout.readline()
        if not line:
            break
        lines.append(line); m = re.search(pat, line)
        if m:
            return m, lines
    return None, lines


@unittest.skipUnless(LINUX, "the outbound lock is implemented for Linux (aarch64, x86_64); macOS private session: mac_check_r0350.py")
class PrivateSessionReaderAndServer(unittest.TestCase):
    def setUp(self):
        from v9.delta import practice as PR
        self.tmp = tempfile.mkdtemp(prefix="r50ps-"); o = PR.init(pathlib.Path(self.tmp) / "w"); self.root = pathlib.Path(o["root"])
        self.pid = PR.seed_financing(o["root"])["A"]["project"]
        self.scratch = tempfile.mkdtemp(prefix="r50t", dir="/tmp")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True); shutil.rmtree(self.scratch, ignore_errors=True)

    def test_one_private_session_serves_pages_and_parses_an_import_in_the_confined_reader(self):
        code = "import sys;sys.path.insert(0,sys.argv[1]);from v9.delta.cli import main;sys.exit(main(sys.argv[2:]))"
        env = {"HOME": os.environ.get("HOME", "/tmp"), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "TMPDIR": self.scratch}
        if os.environ.get("PYTHONPATH"):                                  # an installed-package run finds v9 through PYTHONPATH: keep it for the child
            env["PYTHONPATH"] = os.environ["PYTHONPATH"]
        p = subprocess.Popen([sys.executable, "-B", "-c", code, str(PKG), "start", str(self.root), "--port", "0", "--profile", "private"],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
        op = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor())
        try:
            m, lines = _wait_line(p, r"http://127\.0\.0\.1:(\d+)/")
            if m is None:
                p.kill(); err = p.stderr.read()
                self.fail("no address line; stdout: " + "".join(lines)[-1500:] + " stderr: " + err[-1500:])
            text = "".join(lines); self.assertIn("egress lock applied", text); self.assertIn("protected reader available", text)
            base = f"http://127.0.0.1:{m.group(1)}"
            pg = op.open(base + "/project/financing/import?" + urllib.parse.urlencode({"pid": self.pid, "lang": "en"}), timeout=60).read().decode()
            csrf = html.unescape(re.search(r'name="csrf" value="([^"]+)"', pg).group(1))
            body = urllib.parse.urlencode({"csrf": csrf, "pid": self.pid, "fmt": "csv", "text": "name,amount\nA,1\n"}).encode()
            req = urllib.request.Request(base + "/project/financing/import/preview?lang=en", data=body, method="POST",
                                         headers={"Content-Type": "application/x-www-form-urlencoded", "Origin": base, "Referer": base + "/"})
            try:
                res = op.open(req, timeout=120); status, out = res.status, res.read().decode()
            except urllib.error.HTTPError as ex:
                status, out = ex.code, ex.read().decode()
            prot = {lang: op.open(base + f"/protection?lang={lang}", timeout=60).read().decode() for lang in ("en", "fr")}
        finally:
            p.kill(); p.wait(15)
        self.assertEqual(status, 409, out[-1500:])                       # a parsed CSV whose columns are not the template's: typed problems, not a crash
        self.assertIn("unknown column", out)                              # only a completed parse can name the column
        self.assertNotIn("ISOLATION_UNAVAILABLE", out); self.assertNotIn("Traceback", out)
        for lang, h in prot.items():
            self.assertIn('data-profile="private"', h, lang); self.assertIn('data-egress-lock="ON"', h, lang)
            self.assertIn('data-unix-sockets="REFUSED"', h, lang); self.assertIn('data-reader-check="AVAILABLE"', h, lang)
            self.assertIn('data-recalculation="NOT_STARTED_WHILE_LOCKED"', h, lang)


if __name__ == "__main__":
    unittest.main()
