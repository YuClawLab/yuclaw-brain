"""R03-52 xp (XP-CANARY-REVIEW-01; lead order item 3): a synthetic canary typed into the read-only forms of a FICTIONAL practice workspace,
then every place where it must not go is read back:
  addresses (request lines, Location headers, links, form actions, image sources, the language switch) = browser history and Referer;
  error pages (unknown kept answer, a form for a page that saves, an unknown page carrying the canary) never put it in a link;
  file names and file contents under the workspace, the server's own temporary folder (TMPDIR), its working folder and a synthetic HOME;
  the server's standard output and error (its log and diagnostics);
  the thesis exports (bundle, workbook, package) made after the canary was typed, member by member.
Nothing typed into a read-only form is saved, so the canary must appear in NONE of them. Expected values written by hand."""
import html.parser
import http.client
import io
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.parse
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
CANARY = "ZZCANREV8842"


class _Attrs(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(); self.links = []

    def handle_starttag(self, tag, a):
        for k, v in a:
            if k in ("href", "action", "src", "formaction") and v:
                self.links.append((tag, k, v))


def links(h):
    p = _Attrs(); p.feed(h); return p.links


def holding(root, needle: str) -> list:
    out = []; nb = needle.encode()
    for dp, dn, fn in os.walk(root):
        for n in dn + fn:
            if needle in n:
                out.append("NAME " + os.path.join(dp, n))
        for f in fn:
            p = os.path.join(dp, f)
            try:
                with open(p, "rb") as fh:
                    if nb in fh.read():
                        out.append("CONTENT " + p)
            except OSError:
                pass
    return out


class CanaryReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); b = pathlib.Path(cls.tmp.name)
        cls.ws, cls.t, cls.cwd, cls.home = b / "ws", b / "servertmp", b / "cwd", b / "home"
        for d in (cls.t, cls.cwd, cls.home):
            d.mkdir()
        r = subprocess.run([sys.executable, "-B", "-m", "v9.delta", "practice-init", str(cls.ws)], capture_output=True, text=True, timeout=300, cwd=str(ROOT))
        assert r.returncode == 0, r.stderr[-800:]
        import site                                                       # a synthetic HOME hides the user's site folder: keep its packages importable
        env = dict(os.environ, TMPDIR=str(cls.t), HOME=str(cls.home), PYTHONPATH=os.pathsep.join([str(ROOT), site.getusersitepackages()] + [x for x in [os.environ.get("PYTHONPATH")] if x]))
        cls.out, cls.err = cls.t.parent / "stdout.txt", cls.t.parent / "stderr.txt"
        cls.fo, cls.fe = open(cls.out, "w"), open(cls.err, "w")
        cls.p = subprocess.Popen([sys.executable, "-B", "-m", "v9.delta", "start", str(cls.ws), "--port", "0"], stdout=subprocess.PIPE, stderr=cls.fe, text=True, cwd=str(cls.cwd), env=env)
        line = cls.p.stdout.readline(); cls.fo.write(line); cls.port = int(line.split("127.0.0.1:")[1].split("/")[0])

        def pump():
            for l in cls.p.stdout:
                cls.fo.write(l)
        threading.Thread(target=pump, daemon=True).start()
        cls.pages = []; cls.run_journey()

    @classmethod
    def tearDownClass(cls):
        cls.p.terminate(); cls.p.wait(timeout=30); cls.fo.close(); cls.fe.close(); cls.tmp.cleanup()

    @classmethod
    def req(cls, method, path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", cls.port, timeout=120)
        c.request(method, path, body=body, headers={"Content-Type": "application/x-www-form-urlencoded"} if body else {})
        r = c.getresponse(); data = r.read(); hd = dict(r.getheaders())
        cls.pages.append((method, path, r.status, hd.get("Location") or "", hd.get("Content-Type") or "", data))
        return r.status, hd, data

    @classmethod
    def run_journey(cls):
        st, _, h = cls.req("GET", "/desk?lang=en"); tok = re.search(r'name="csrf" value="([^"]+)"', h.decode()).group(1)
        for to, fields in (("/desk", {"q": CANARY}), ("/notebook", {"f1": "", "w1": "", "total": "100", "cut": "", "qq": CANARY, "ql": "en"}),
                           ("/review/board", {"c1": CANARY, "c1n": CANARY})):
            for lang in ("en", "fr"):
                st, hd, _ = cls.req("POST", f"/form/view?lang={lang}", urllib.parse.urlencode({"csrf": tok, "to": to, **fields}))
                assert st == 303, (to, st)
                cls.req("GET", hd["Location"]); cls.req("GET", hd["Location"].replace(f"lang={lang}", "lang=" + ("fr" if lang == "en" else "en")))
        cls.req("POST", "/form/view?lang=en", urllib.parse.urlencode({"csrf": tok, "to": "/question/save", "q": CANARY}))      # refused: a page that saves
        cls.req("GET", "/desk?fs=" + "Q" * 24 + "&lang=fr")                                                                    # unknown kept answer
        cls.req("GET", "/" + CANARY + "?lang=en")                                                                              # unknown page
        cls.req("GET", "/source?" + urllib.parse.urlencode({"url": "https://fictional.invalid/zznr/q3.htm", "cutoff": CANARY, "lang": "en"}))  # refused cutoff
        for kind in ("bundle", "xlsx", "package"):
            cls.req("GET", f"/thesis/export?company=ZZNR&tid=ZZNR-T1&v=1&kind={kind}&lang=en")

    def test_no_canary_in_any_address_or_link(self):
        for method, path, st, loc, ctype, data in self.pages:
            if method == "GET" and (path.startswith("/" + CANARY) or "cutoff=" + CANARY in path):
                continue                                                  # the two requests that carry it on purpose (typed by the test into the address)
            self.assertNotIn(CANARY, path); self.assertNotIn(CANARY, loc)
            if "html" in ctype:
                bad = [x for x in links(data.decode("utf-8", "replace")) if CANARY in x[2]]
                self.assertEqual(bad, [], (method, path, st))

    def test_error_pages_do_not_turn_the_canary_into_a_link(self):
        errs = [(p, st) for m, p, st, _l, _c, _d in self.pages if st >= 400]
        self.assertTrue(any(st == 400 for _p, st in errs) and any(st == 410 for _p, st in errs) and any(st == 404 for _p, st in errs), errs)
        for method, path, st, loc, ctype, data in self.pages:
            if "html" in ctype and CANARY not in path:                    # a page reached by an address that already holds it (typed into the address
                                                                          # bar by the test) may repeat that address in its language switch
                self.assertEqual([x for x in links(data.decode("utf-8", "replace")) if CANARY in x[2]], [], path)

    def test_no_file_name_or_content_holds_it(self):
        for where in (self.ws, self.t, self.cwd, self.home):
            self.assertEqual(holding(where, CANARY), [], str(where.name))

    def test_unrelated_locations_untouched_and_no_temporary_copy_left(self):
        """(lead item 4, measured, not enforced): during this journey the server wrote nothing in its working folder or in HOME, and left no
        temporary copy behind in its own temporary folder (the confined reader's staging folders are removed after each job)."""
        self.assertEqual(sorted(os.listdir(self.cwd)), []); self.assertEqual(sorted(os.listdir(self.home)), [])
        self.assertEqual(sorted(os.listdir(self.t)), [])

    def test_no_log_or_diagnostic_line_holds_it(self):
        self.fo.flush(); self.fe.flush()
        self.assertNotIn(CANARY, self.out.read_text(encoding="utf-8", errors="replace")); self.assertNotIn(CANARY, self.err.read_text(encoding="utf-8", errors="replace"))

    def test_exports_made_after_typing_do_not_hold_it(self):
        ex = [(p, d) for m, p, st, _l, c, d in self.pages if p.startswith("/thesis/export") and st == 200]
        self.assertEqual(len(ex), 3, [(p, st) for m, p, st, *_ in self.pages if p.startswith("/thesis/export")])
        zips = 0
        for p, d in ex:
            self.assertNotIn(CANARY.encode(), d, p)
            if d[:2] == b"PK":
                zips += 1
                with zipfile.ZipFile(io.BytesIO(d)) as z:
                    for n in z.namelist():
                        self.assertNotIn(CANARY, n); self.assertNotIn(CANARY.encode(), z.read(n), (p, n))
        self.assertGreaterEqual(zips, 2)                                  # the bundle and the workbook are archives: read member by member


if __name__ == "__main__":
    unittest.main()
