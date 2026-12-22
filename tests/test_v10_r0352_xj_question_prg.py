"""R03-52 xj (worker-authored; developer evidence by Claude, not independent). R0352-XJ-QPRG-01 (MASTER s4 "Correct what customers see"
item 5 "Fix Back after question preview"; NF-R0351-02; FN-04, FN-24, FN-120).

On bc0b96a6 the question builder posts its fields and the preview IS the POST answer (R03-51 xp XP-QBUILD-POST-01): typed values stay out of
the address, but browser Back / Forward / reload show the browser's resubmission page (net::ERR_CACHE_MISS; NF-R0351-02) and the R03-51
journey driver had to restore the form bytes to continue (journey_r0351_hist.py).

Expected now (written by hand): POST /question answers 303 to /question?pv=<opaque id>&lang=<page language> (no typed value in the address);
the GET page shows the builder and the preview; reload and the language switch reopen it (the floor written the page language's way, same
value); confirming saves once and every repeat opens the same draft; Cancel forgets the typed values (410 afterwards, nothing saved); an
expired or unknown id answers 410 with a plain EN/FR page; a preview is bound to its workspace; a stale revision is refused with nothing
written. FICTIONAL practice workspace on a random loopback port."""
import html as _html
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

from v9.delta import authoring as A, desk as K, practice as PR, thesis_view as TV
from v9.delta.web import DeltaServer

BASE = {"company": "ZZNR", "cutoff": "2026-12-31T23:59:59Z", "base": "ZZNR-T1.v1", "tpl": "FLOOR", "from": "2027", "through": "2027", "op": ">="}
SECRET = "1234.5678"
PV_RX = re.compile(r"^/question\?pv=([A-Za-z0-9_-]{20,64})&lang=(en|fr)$")


class _NR(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


class QuestionPreviewPRG(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(cls.tmp.name) / "p")
        cls.desk_dir = pathlib.Path(o["desk"])
        cls.srv = DeltaServer(pathlib.Path(o["workspace"]), pathlib.Path(o["out"]), port=0, desk_dir=cls.desk_dir)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start(); cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        cls.op = urllib.request.build_opener(_NR, urllib.request.ProxyHandler({}))

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def req(self, path, data=None):
        try:
            with self.op.open(urllib.request.Request(self.base + path, data=urllib.parse.urlencode(data).encode() if data is not None else None), timeout=60) as r:
                return r.status, r.read().decode(), dict(r.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode(), dict(e.headers)

    def journal(self):
        st = TV.store_for(K.Desk(self.desk_dir)); return {i: st.get(i)["version"] for i in st.ids() if i.startswith("Q-")}

    def preview(self, lang, **kw):
        st, h, hd = self.req(f"/question?lang={lang}", dict(BASE, csrf=self.srv.csrf, **kw))
        self.assertEqual(st, 303, h[:300]); loc = hd.get("Location", "")
        self.assertRegex(loc, PV_RX); return loc

    def save_form(self, h):
        m = re.search(r'(?s)<form method="post" action="(/question/save\?lang=(?:en|fr))">(.*?)</form>', h)
        self.assertIsNotNone(m, "the preview has a save form")
        return m.group(1), {n: _html.unescape(v) for n, v in re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)"', m.group(2))}

    def test_post_redirects_to_an_opaque_get_preview(self):
        for lang in ("en", "fr"):
            with self.subTest(lang=lang):
                sec = SECRET.replace(".", ",") if lang == "fr" else SECRET                              # FR: decimal comma (R0352-XJ-FRPOINT-01)
                before = self.journal(); loc = self.preview(lang, thr=sec)
                self.assertNotIn(sec, urllib.parse.unquote(loc)); self.assertNotIn("1234", loc)
                st, h, hd = self.req(loc); self.assertEqual(st, 200)
                self.assertIn("data-preview-result=", h); self.assertIn(f'value="{sec}"', h)             # the typed value is on the page (form) ...
                for href in re.findall(r'href="([^"]+)"', h):
                    self.assertNotIn(sec, urllib.parse.unquote(_html.unescape(href)))                                     # ... never in a link or in the language switch
                self.assertNotIn('data-lang-switch="POST"', h)                                         # an ordinary GET language link
                other = "fr" if lang == "en" else "en"
                sw = [_html.unescape(x) for x in re.findall(r'<a href="([^"]+)" lang="' + other + '"', h)]
                self.assertEqual(len(sw), 1); self.assertIn("pv=" + PV_RX.match(loc).group(1), sw[0])
                st2, h2, _ = self.req(loc); self.assertEqual(st2, 200)                                 # reload: the same preview, nothing written
                self.assertEqual(re.findall(r'data-preview-result="[^"]*"', h), re.findall(r'data-preview-result="[^"]*"', h2))
                self.assertEqual(self.journal(), before)
                self.assertIn("no-store", hd.get("Cache-Control", ""))

    def test_language_switch_keeps_the_value(self):
        loc = self.preview("fr", thr="0,5"); pv = PV_RX.match(loc).group(1)
        _, hf, _ = self.req(loc); _, he, _ = self.req(f"/question?pv={pv}&lang=en")
        self.assertIn('name="thr" value="0,5"', hf); self.assertIn('name="thr" value="0.5"', he)
        rf = re.findall(r'data-preview-result="([^"]*)"', hf); re_ = re.findall(r'data-preview-result="([^"]*)"', he)
        self.assertTrue(rf); self.assertEqual(rf, re_)                                                  # the same answer and margin: one half, not 5

    def test_confirm_once_and_repeat_opens_the_same_draft(self):
        loc = self.preview("en", thr="10"); _, h, _ = self.req(loc); action, hid = self.save_form(h)
        before = self.journal(); data = dict(hid, name="PRG once (FICTIONAL)")
        st, _, hd = self.req(action, data); self.assertEqual(st, 303); first = hd["Location"]
        self.assertIn("saved=1", first); after = self.journal(); new = set(after) - set(before)
        self.assertEqual(len(new), 1, (before, after))
        st, _, hd = self.req(action, data); self.assertEqual(st, 303)                                     # browser resend / second tab / Back + confirm
        again = hd["Location"]; self.assertIn("saved=same", again)
        self.assertEqual(re.search(r"tid=([^&]+)&v=(\d+)", first).groups(), re.search(r"tid=([^&]+)&v=(\d+)", again).groups())
        self.assertEqual(self.journal(), after)
        st, h3, _ = self.req(loc); self.assertEqual(st, 200)                                              # Back to the preview after saving
        self.assertIn('data-preview-state="SAVED"', h3); self.assertNotIn('value="10"', h3)

    def test_cancel_forgets_and_nothing_is_saved(self):
        loc = self.preview("fr", thr=SECRET.replace(".", ",")); pv = PV_RX.match(loc).group(1); _, h, _ = self.req(loc); action, hid = self.save_form(h)   # FR: decimal comma (FRPOINT-01)
        st, _, hd = self.req("/question/cancel?lang=fr", {"csrf": self.srv.csrf, "pv": pv}); self.assertEqual(st, 303)
        self.assertEqual(urllib.parse.urlsplit(hd["Location"]).path, "/question"); self.assertNotIn(SECRET.replace(".", ","), urllib.parse.unquote(hd["Location"]))
        before = self.journal()
        st, h2, _ = self.req(loc); self.assertEqual(st, 410); self.assertNotIn(SECRET.replace(".", ","), h2)
        self.assertIn("Cet aperçu n’est plus disponible", _html.unescape(h2)); self.assertIn("Rien n’a été enregistré", _html.unescape(h2))
        st, h3, _ = self.req(action, dict(hid, name="x")); self.assertEqual(st, 410); self.assertEqual(self.journal(), before)

    def test_expired_and_unknown_and_other_workspace(self):
        from v9.delta import qpreview as QP
        store = QP.store_for(self.srv); loc = self.preview("en", thr="7"); pv = PV_RX.match(loc).group(1)
        _, h, _ = self.req(loc); action, hid = self.save_form(h)
        self.assertEqual(store.get(pv, root="/some/other/workspace")["state"], QP.MISSING)              # bound to this server's workspace
        real = store.clock; t0 = real()
        try:
            store.clock = lambda: t0 + QP.TTL + 5
            before = self.journal()
            st, h2, _ = self.req(loc); self.assertEqual(st, 410); self.assertIn('data-preview-state="EXPIRED"', h2); self.assertNotIn('value="7"', h2)
            st, _, _ = self.req(action, dict(hid, name="late")); self.assertEqual(st, 410); self.assertEqual(self.journal(), before)
        finally:
            store.clock = real
        for bad in ("nope", "A" * 30, "../../etc"):
            st, h4, _ = self.req("/question?" + urllib.parse.urlencode({"pv": bad, "lang": "en"}))
            self.assertEqual(st, 410); self.assertIn('data-preview-state="MISSING"', h4); self.assertNotIn("Traceback", h4)

    def test_stale_revision_is_refused_and_nothing_written(self):
        _, h0, _ = self.req(self.preview("en", thr="3")); case = self.save_form(h0)[1]["case"]                # the case the builder chose
        r = A.save(K.Desk(self.desk_dir), "ZZNR", dict(BASE, case=case, thr="3", name="PRG stale base (FICTIONAL)")); tid = r["tid"]
        loc = self.preview("en", thr="4", tid=tid, v=str(r["version"])); _, h, _ = self.req(loc); action, hid = self.save_form(h)
        A.save(K.Desk(self.desk_dir), "ZZNR", dict(BASE, case=case, thr="5", tid=tid, v=str(r["version"])))            # the same draft revised elsewhere (second tab)
        before = self.journal()
        st, h2, _ = self.req(action, dict(hid, name="stale")); self.assertEqual(st, 409, h2[:300])
        self.assertIn("QUESTION_STALE", h2); self.assertEqual(self.journal(), before)

    def test_deep_get_link_still_previews(self):
        st, h, _ = self.req("/question?" + urllib.parse.urlencode(dict(BASE, thr="10", lang="en"))); self.assertEqual(st, 200)
        self.assertIn("data-preview-result=", h)


if __name__ == "__main__":
    unittest.main()
