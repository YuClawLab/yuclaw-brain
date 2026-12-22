"""R03-43 §15 (worker xn; worker check (Claude)): one operator action versus retries on the public-source fetch path, observed
against a LOCAL stub (no outside host is contacted or resolved), and the /controls wording reconciled with that behaviour.

The operator fetch path is v9.delta.sec.fetch -> v8.workbench.ingest.fetch. The stub replaces only the transport (ingest._opener):
the allow-list, the https rule, the operator-identity rule, the redirect/host checks, the cache, the pacing and the retry loop all
run unchanged. Pauses are recorded instead of slept. Expected counts were written first (xn/EXPECTED_XN_R03_43.json).
unittest-compatible."""
import http.server
import os
import socket
import sys
import tempfile
import threading
import unittest
import urllib.request
from unittest import mock

from v8.workbench import ingest
from v9.delta import controls as CT, controls_view as CV, sec
from v9.delta.contracts import DeltaRefusal


class _Stub(http.server.BaseHTTPRequestHandler):
    script = {}; hits = []

    def do_GET(self):  # noqa: N802
        _Stub.hits.append(self.path); seq = _Stub.script.get(self.path, [200]); code = seq.pop(0) if len(seq) > 1 else seq[0]
        body = b"<p>FICTIONAL stub document</p>"
        self.send_response(code); self.send_header("Content-Type", "text/html"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    def log_message(self, *a):
        pass


class _Resp:
    def __init__(self, r, url):
        self._r, self._url, self.status, self.headers = r, url, r.status, r.headers

    def read(self, n=-1):
        return self._r.read(n)

    def geturl(self):
        return self._url                                         # the stub answers for the original https address

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self._r.close()


class _StubOpener:
    """Sends the request to the loopback stub with the same path and headers; never resolves or contacts the original host."""
    def __init__(self, port):
        self.port = port; self.agents = []

    def open(self, req, timeout=None):
        u = urllib.request.urlparse(req.full_url); self.agents.append(req.get_header("User-agent"))
        local = urllib.request.Request(f"http://127.0.0.1:{self.port}{u.path}", headers=dict(req.header_items()))
        return _Resp(urllib.request.build_opener(urllib.request.ProxyHandler({})).open(local, timeout=timeout), req.full_url)


class OneActionVersusRetries(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Stub); threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close()

    def setUp(self):
        _Stub.hits.clear(); _Stub.script.clear(); self.pauses = []; self.opener = _StubOpener(self.srv.server_address[1])
        self.net = []; hook_on = [True]
        def hook(ev, a):
            if hook_on[0] and ev in ("socket.getaddrinfo", "socket.connect") and len(a) > 1:
                host = a[0] if ev == "socket.getaddrinfo" else (a[1][0] if isinstance(a[1], tuple) else None)
                if host not in (None, "127.0.0.1", "localhost", "::1"):
                    self.net.append((ev, host))
        sys.addaudithook(hook); self.addCleanup(lambda: hook_on.__setitem__(0, False))
        for p in (mock.patch.object(ingest, "_opener", lambda: self.opener), mock.patch.object(sec.time, "sleep", self.pauses.append), mock.patch.object(sec, "_pace", lambda: None),
                  mock.patch.dict(os.environ, {"SEC_USER_AGENT": "Fictional Operator ops@fictional-desk.zz"})):
            p.start(); self.addCleanup(p.stop)

    def _act(self, path, script=None, cache=None, url=None):
        if script:
            _Stub.script[path] = list(script)
        before = len(_Stub.hits); log = []
        try:
            r = sec.fetch(url or f"https://www.sec.gov{path}", cache, log=log); out = "OK_CACHE_HIT" if r.get("cache_hit") else "OK"
        except DeltaRefusal as e:
            out = "REFUSED_" + e.code
        return {"stub_requests": len(_Stub.hits) - before, "outcome": out, "pauses": list(self.pauses), "log": log}

    def test_each_case_matches_the_expected_request_count(self):
        exp = {"F1_200": ("/f1", [200], 1, "OK", []), "F2_404": ("/f2", [404], 1, "REFUSED_SEC_FETCH", []), "F3_403": ("/f3", [403], 1, "REFUSED_SEC_FETCH", []),
               "F4_503x3": ("/f4", [503, 503, 503], 3, "REFUSED_SEC_FETCH", [2.0, 4.0]), "F5_503_then_200": ("/f5", [503, 200], 2, "OK", [2.0]),
               "F6_429_429_200": ("/f6", [429, 429, 200], 3, "OK", [2.0, 4.0])}
        for name, (path, script, n, outcome, pauses) in exp.items():
            with self.subTest(name):
                self.pauses.clear(); got = self._act(path, script)
                self.assertEqual((got["stub_requests"], got["outcome"], got["pauses"]), (n, outcome, pauses))
                self.assertEqual(len(got["log"]), n)                                         # every attempt is recorded in the operator's access log
        self.assertEqual(self.net, [])

    def test_cache_identity_scheme_and_host_refusals_send_nothing(self):
        with tempfile.TemporaryDirectory() as td:
            c = sec.Cache(td); first = self._act("/f7", [200], cache=c); second = self._act("/f7", cache=c)
            self.assertEqual((first["stub_requests"], second["stub_requests"], second["outcome"]), (1, 0, "OK_CACHE_HIT"))
        self.assertEqual(self._act("/f8", url="https://evil.example/f8")["stub_requests"], 0)
        self.assertEqual(self._act("/f10", url="http://www.sec.gov/f10")["stub_requests"], 0)
        with mock.patch.dict(os.environ, {"SEC_USER_AGENT": ""}):
            r = self._act("/f9")
        self.assertEqual((r["stub_requests"], r["outcome"]), (0, "REFUSED_SEC_FETCH"))
        self.assertTrue(all(a and "fictional-desk.zz" in a for a in self.opener.agents))         # the operator's identity, never a default
        self.assertEqual(self.net, [])


class ControlsWording(unittest.TestCase):
    """Before (4cfc2a72): 'one request, no retry of refused endpoints' — true for refused (4xx) addresses but silent about the two
    transient retries the same action can make (F4/F5/F6 above). After: the statement names both, in EN and FR."""

    def _where(self):
        return next(o for o in CT.OPERATIONS if o["operation"] == "fetch a new public filing or sponsor page")["where"]

    def test_english_statement_matches_the_fetch_path(self):
        w = self._where()
        self.assertIn("one request per document per action", w)
        self.assertIn(f"retried at most {('once', 'twice')[sec.MAX_RETRIES - 1] if sec.MAX_RETRIES in (1, 2) else sec.MAX_RETRIES}", w)
        self.assertIn("is not retried", w); self.assertIn("cached copy is reused without a request", w)
        self.assertNotIn("one request, no retry of refused endpoints", w)

    def test_french_statement_is_the_same_rule_in_french(self):
        fr = CV.FR_OPS[self._where()]
        for t in ("une requête par document et par action", "au plus deux fois", "n’est pas réessayée", "sans nouvelle requête"):
            self.assertIn(t, fr)
        for ch in (";", ":"):
            for i, c in enumerate(fr):
                if c == ch:
                    self.assertEqual(fr[i - 1], " ", (ch, fr[max(0, i - 12):i + 2]))
        self.assertNotIn("'", fr)

    def test_served_page_carries_the_statement_in_both_languages(self):
        from v9.delta import desk as K, practice as PR
        with tempfile.TemporaryDirectory() as td:
            o = PR.init(os.path.join(td, "w")); d = K.Desk(o["desk"])
            en = CV.v_controls(d, "en", {}).decode(); fr = CV.v_controls(d, "fr", {}).decode()
        import html
        self.assertIn("retried at most twice", html.unescape(en)); self.assertIn("au plus deux fois", html.unescape(fr))


class ServerStartAndPagesStayLocal(unittest.TestCase):
    """The product server in this process: start, a few plain pages, stop. No outside connection or name resolution; no program started."""

    def test_no_outside_connection_resolution_or_program(self):
        from v9.delta import desk as K, practice as PR, web
        import http.client
        seen = []; on = [True]
        def hook(ev, a):
            if not on[0]:
                return
            if ev in ("subprocess.Popen", "os.posix_spawn", "os.exec", "os.system"):
                seen.append((ev, repr(a)[:80]))
            elif ev in ("socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr") and a and a[0] not in (None, "127.0.0.1", "localhost", "::1"):
                seen.append((ev, a[0]))
            elif ev == "socket.connect" and len(a) > 1 and isinstance(a[1], tuple) and a[1][0] not in ("127.0.0.1", "::1"):
                seen.append((ev, a[1][0]))
        sys.addaudithook(hook); self.addCleanup(lambda: on.__setitem__(0, False))
        with tempfile.TemporaryDirectory() as td:
            o = PR.init(os.path.join(td, "w")); d = K.Desk(o["desk"])
            srv = web.DeltaServer(o["workspace"], o["out"], port=0, desk_dir=o["desk"]); t = threading.Thread(target=srv.serve_forever, daemon=True); t.start()
            try:
                for path in ("/desk?lang=en", "/controls?lang=fr", "/protection?lang=en", "/projects?lang=fr", "/thesis?company=ZZNR&tid=ZZNR-T1&v=1&lang=en"):
                    c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=60); c.request("GET", path); r = c.getresponse(); r.read(); c.close()
                    self.assertIn(r.status, (200,), path)
            finally:
                srv.shutdown(); srv.server_close()
        self.assertEqual(seen, [])
        self.assertIsInstance(socket.AF_INET, int)


if __name__ == "__main__":
    unittest.main()
