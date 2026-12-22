"""R03-42 wc (A01.04, R0342-WC-EVENTS-01): a change to a dated-evidence record is saved only on the version it started from. Before the fix an
edit opened from version 1 and saved after version 2 replaced version 2 without a word (version 3 = version 1 + the edit; version 2's
completion statement left the current view). Expected values: evidence_r0342_*/wc/EXPECTED/LIFECYCLE_EXPECTED.json (EV-STALE, EV-OLDVIEW). FICTIONAL."""
import html as _html
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

from v9.delta import desk as K, prep as PRP, research as R, rproject as P
from v9.delta.store import DeltaStore

ANN = "FICTIONAL. Zed Co announces the sale of its mine."
DONE = "The sale of the mine was completed on October 20, 2026."


class StaleEdit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); t = pathlib.Path(self.tmp.name); self.ws = t / "ws"; PRP.init(self.ws, label="wc (fictional)"); sha = {}
        for k, txt, pub in (("ann", ANN, "2026-10-01"), ("done", "FICTIONAL. " + DONE, "2026-10-25")):
            f = t / f"{k}.html"; f.write_text(f"<html><body><p>{txt}</p></body></html>", encoding="utf-8")
            sha[k] = PRP.add_document(self.ws, f, ticker="ZED", name="Zed Co (FICTIONAL)", url=f"fictional:wc/{k}", published=pub, retrieved="2026-12-01T00:00:00Z", title=f"FICTIONAL {k}", form="FICTIONAL")["sha256"]
        self.sha = sha; self.d = K.Desk(self.ws / "desk"); self.pid = P.create(self.d, name="wc (fictional)", question="Did the sale close?", cutoff="2026-10-29")["id"]
        from v9.delta.web import DeltaServer
        DeltaStore(t / "srv", create=True); (t / "out").mkdir(); self.srv = DeltaServer(t / "srv", t / "out", port=0, desk_dir=self.ws / "desk"); threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.st = R.ResearchStore(self.d.root)

    def tearDown(self):
        self.srv.shutdown(); self.srv.server_close(); self.tmp.cleanup()

    def req(self, path, data=None, **q):
        class NR(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        u = f"http://127.0.0.1:{self.srv.server_address[1]}{path}?{urllib.parse.urlencode(q)}"
        try:
            with urllib.request.build_opener(NR).open(urllib.request.Request(u, data=urllib.parse.urlencode(data).encode() if data else None), timeout=30) as r:
                return r.status, _html.unescape(r.read().decode()), dict(r.headers)
        except urllib.error.HTTPError as e:
            return e.code, _html.unescape(e.read().decode()), dict(e.headers)

    def form(self, done=False, **extra):
        q = {"pid": self.pid, "kind": "EVENT", "subject": "Zed Co (FICTIONAL)", "title": "Mine sale", "role_1": "ANNOUNCED", "doc_1": self.sha["ann"], "quote_1": ANN, **extra}
        if done:
            q.update({"role_2": "COMPLETED", "doc_2": self.sha["done"], "quote_2": DONE, "date_2": "2026-10-20"})
        return q

    def save(self, q, lang="en"):
        h = self.req("/project/events", lang=lang, go="1", **q)[1]; tok = re.search(r'name="token" value="([0-9a-f]{64})"', h).group(1)
        return self.req("/project/events/save", dict(q, csrf=self.srv.csrf, token=tok), lang=lang)

    def edit_link(self, rid, rev=None):
        h = self.req("/project/events", lang="en", pid=self.pid, id=rid, **({"rev": str(rev)} if rev else {}))[1]
        q = urllib.parse.parse_qs(urllib.parse.urlparse(re.search(r'<a href="([^"]*rid=[^"]*)"', h).group(1)).query)
        return {k: v[0] for k, v in q.items() if k != "lang"}

    def test_edit_from_an_older_version_is_refused_and_writes_nothing(self):
        _s, _b, hd = self.save(self.form()); rid = urllib.parse.parse_qs(urllib.parse.urlparse(hd["Location"]).query)["id"][0]
        e1 = self.edit_link(rid); self.assertEqual(e1["rrev"], "1")
        self.assertEqual(self.save(self.form(done=True, rid=rid, rrev="1"))[0], 303)                       # version 2, saved from version 1
        before = [(r["revision"], len(r["body"]["statements"])) for r in self.st.history(rid)]; self.assertEqual(before, [(1, 1), (2, 2)])
        for lang, words in (("en", "A newer version of this record was saved"), ("fr", "Une version plus récente de cet enregistrement")):
            st, h, _h = self.save(dict(e1, title="Mine sale (retitled)"), lang=lang)
            self.assertEqual(st, 409); self.assertIn(words, h); self.assertIn(f'data-saved="{rid}"', h)              # the latest version is one click away
            self.assertNotIn("Traceback", h); self.assertNotIn(str(self.ws), h)
        self.assertEqual([(r["revision"], len(r["body"]["statements"])) for r in self.st.history(rid)], before)  # nothing written
        e2 = self.edit_link(rid); self.assertEqual(e2["rrev"], "2")
        self.assertEqual(self.save(dict(e2, title="Mine sale (retitled)"))[0], 303)                          # from the latest: saved
        last = self.st.history(rid)[-1]; self.assertEqual((last["revision"], len(last["body"]["statements"]), last["body"]["title"]), (3, 2, "Mine sale (retitled)"))
        e_old = self.edit_link(rid, rev=1); self.assertEqual(e_old["rrev"], "1")                              # an old version's edit link names its own version
        self.assertEqual(self.save(dict(e_old, title="from v1"))[0], 409); self.assertEqual(len(self.st.history(rid)), 3)
        h = self.req("/project/events", lang="en", pid=self.pid, id=rid, rev="2")[1]; self.assertIn("v2)", h); self.assertIn('data-outcome="OBSERVED"', h)   # earlier views stay readable

    def test_a_form_that_started_from_version_1_cannot_replace_version_2(self):
        """Behavioural form of the defect (no dependence on the page's link): the posted form names version 1 as its start."""
        _s, _b, hd = self.save(self.form()); rid = urllib.parse.parse_qs(urllib.parse.urlparse(hd["Location"]).query)["id"][0]
        self.save(self.form(done=True, rid=rid))
        st, _h, _x = self.save(self.form(rid=rid, rrev="1", title="from v1"))
        self.assertEqual(st, 409); self.assertEqual([len(r["body"]["statements"]) for r in self.st.history(rid)], [1, 2])
        self.assertEqual(self.st.history(rid)[-1]["body"]["title"], "Mine sale")


if __name__ == "__main__":
    unittest.main()
