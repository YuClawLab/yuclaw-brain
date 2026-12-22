"""R03-52 xp (XP-TWO-WS-01; lead order item 2): two workspaces served at the same time from ONE process, with identical labels (the same
fictional company tickers, document addresses and file names) and different facts, share no cached result and no state.

R03-51 (XP-ISO-CACHE-SCOPE-01) scoped the confined reader's own cache to each server + workspace. Two content-keyed caches ABOVE it were
still process-wide, so the R03-51 fix was bypassed for them:
  * evidence._doc_cache (sha256 of the document -> parsed tables): workspace B's evidence check of the same bytes reused workspace A's
    confined job (no new run; the timing shows that A read that document);
  * pdfsource._mem (sha256 -> PDF text view): B was answered from A's view, including a derivative read from A's own stored-derivative
    folder, which B never had.
Both now key by the cache scope too. A live part runs two servers side by side: each shows its own facts under the same address, and a
kept form answer (formstate) of one is refused by the other. Expected values written by hand."""
import http.client
import pathlib
import tempfile
import threading
import unittest
import urllib.parse
from unittest import mock

from v9.delta import evidence as EV, isolation as I, pdfsource as PS


class EvidenceDocCache(unittest.TestCase):
    def setUp(self):
        self.saved = dict(EV._doc_cache); EV._doc_cache.clear()

    def tearDown(self):
        EV._doc_cache.clear(); EV._doc_cache.update(self.saved)

    def test_same_bytes_in_two_workspaces_parse_twice(self):
        calls = []

        def extract(raw):
            calls.append(I.current_scope()); return {"tables": [], "by": I.current_scope()}
        raw = b"<table><tr><td>Cash</td><td>50</td></tr></table>"
        with mock.patch.object(EV.TB, "extract", extract):
            with I.cache_scope("server:1:workspace-A"):
                self.assertEqual(EV._doc(raw)["by"], "server:1:workspace-A"); EV._doc(raw)
            self.assertEqual(len(calls), 1)
            with I.cache_scope("server:2:workspace-B"):
                self.assertEqual(EV._doc(raw)["by"], "server:2:workspace-B", "workspace B was answered from workspace A's parse")
            self.assertEqual(calls, ["server:1:workspace-A", "server:2:workspace-B"])
            with I.cache_scope("server:1:workspace-A"):
                EV._doc(raw)
            self.assertEqual(len(calls), 2)


class PdfViewCache(unittest.TestCase):
    def setUp(self):
        self.saved = dict(PS._mem); PS._mem.clear()

    def tearDown(self):
        PS._mem.clear(); PS._mem.update(self.saved)

    def test_a_stored_derivative_of_one_workspace_is_not_served_to_another(self):
        raw = b"%PDF-1.4 same bytes in both workspaces"
        page = lambda t: {"state": "DERIVED", "pages": [{"physical_index": 1, "text": t}], "n_pages": 1}
        derived = []

        def derive(r):
            derived.append(I.current_scope()); return page("derived here")
        with tempfile.TemporaryDirectory() as a, mock.patch.object(PS, "derive", derive), \
                mock.patch.object(PS, "stored", lambda d, sha: page("from A's stored folder") if d == a else None):
            with I.cache_scope("server:1:workspace-A"):
                self.assertEqual(PS.view(raw, a)["text"], "from A's stored folder")
            with I.cache_scope("server:2:workspace-B"):
                self.assertEqual(PS.view(raw, None)["text"], "derived here", "workspace B got workspace A's stored derivative")
            self.assertEqual(derived, ["server:2:workspace-B"])
            with I.cache_scope("server:1:workspace-A"):
                self.assertEqual(PS.view(raw, a)["text"], "from A's stored folder")
            self.assertEqual(derived, ["server:2:workspace-B"])


class TwoServersSideBySide(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from v9.delta import practice as PR
        from v9.delta.web import DeltaServer
        cls.tmp = tempfile.TemporaryDirectory(); cls.srv = {}; cls.docs = {}
        for n, whole in (("A", False), ("B", True)):                    # same labels; B states its amounts in whole dollars, A in millions
            o = PR.init(pathlib.Path(cls.tmp.name) / n / "practice", f15_whole_units=whole); cls.docs[n] = o["documents"]
            s = DeltaServer(pathlib.Path(o["workspace"]), pathlib.Path(o["out"]), port=0, desk_dir=pathlib.Path(o["desk"]))
            threading.Thread(target=s.serve_forever, daemon=True).start(); cls.srv[n] = s

    @classmethod
    def tearDownClass(cls):
        for s in cls.srv.values():
            s.shutdown(); s.server_close()
        cls.tmp.cleanup()

    def req(self, n, method, path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", self.srv[n].server_address[1], timeout=120)
        c.request(method, path, body=body, headers={"Content-Type": "application/x-www-form-urlencoded"} if body else {})
        r = c.getresponse(); return r.status, dict(r.getheaders()), r.read().decode("utf-8", "replace")

    def test_each_server_has_its_own_scope_store_and_token(self):
        a, b = self.srv["A"], self.srv["B"]
        self.assertNotEqual(a.cache_scope, b.cache_scope); self.assertNotEqual(a.csrf, b.csrf)

    def test_same_address_shows_each_workspaces_own_facts(self):
        url = "https://fictional.invalid/zzfx/obligations.htm"
        a, b = self.docs["A"]["zzfx_s0.htm"], self.docs["B"]["zzfx_s0.htm"]; self.assertNotEqual(a, b)       # same name and address, other bytes
        self.assertEqual(self.docs["A"]["zznr_q3.htm"], self.docs["B"]["zznr_q3.htm"])                       # and one document identical in both
        seen = {}
        for _ in range(2):                                                # twice, interleaved: a shared cache would show up on the second pass
            for n in ("A", "B", "A", "B"):
                st, _, h = self.req(n, "GET", "/source?" + urllib.parse.urlencode({"url": url, "lang": "en"})); self.assertEqual(st, 200)
                seen.setdefault(n, set()).add((a in h, b in h))
        self.assertEqual(seen, {"A": {(True, False)}, "B": {(False, True)}})

    def test_a_kept_form_answer_of_one_workspace_is_refused_by_the_other(self):
        st, _, h = self.req("A", "GET", "/desk?lang=en")
        import re
        tok = re.search(r'name="csrf" value="([^"]+)"', h).group(1)
        st, hd, _ = self.req("A", "POST", "/form/view?lang=en", urllib.parse.urlencode({"csrf": tok, "to": "/desk", "q": "ZZNR"}))
        self.assertEqual(st, 303); loc = hd["Location"]
        self.assertEqual(self.req("A", "GET", loc)[0], 200)
        self.assertEqual(self.req("B", "GET", loc)[0], 410)
        st, _, _ = self.req("B", "POST", "/form/view?lang=en", urllib.parse.urlencode({"csrf": tok, "to": "/desk", "q": "ZZNR"}))
        self.assertEqual(st, 403)                                         # A's form token is not B's


if __name__ == "__main__":
    unittest.main()
