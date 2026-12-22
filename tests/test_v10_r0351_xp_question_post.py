"""R03-51 xp (W-J-03 from R03-48 wj, routed by the lead; MASTER s06: keep sensitive values out of history): the question builder sent its
non-name fields by GET, so a typed threshold amount, the dated receipts' amounts, labels, notes, dates and source references, and the
same-day order notes landed in the address bar and the browser history. The builder now submits by POST (CSRF-checked, read only: it
renders the same page and saves nothing); links INTO the builder that carry only opaque ids (company, question id/version, project id,
record id@revision) keep working by GET.

Fields that travelled in the URL on ae3b93ab (the builder's GET form): company, cutoff, case, base, tpl, obl, from, through, op, thr,
tid, v, back, calc_*, pid, rc_on, rc_<i>_{label, amount, when, date, occ, origin, ref, note}, sd_{order, basis, ref, note},
ed_<i>_{later, earlier, basis, ref, note}, dv_tok. Value-bearing among them: thr, rc_<i>_amount/label/note/date/ref, sd_/ed_ basis/ref/note.

Fails on ae3b93ab: the builder form is method="get" (XP-QBUILD-POST-01), and POST /question is refused (no such form route).
FICTIONAL practice workspace on a random loopback port. Expected values written by hand."""
import html as _html
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

from v9.delta import practice as PR
from v9.delta.web import DeltaServer

BASE = {"company": "ZZNR", "cutoff": "2026-12-31T23:59:59Z", "base": "ZZNR-T1.v1", "tpl": "FLOOR", "from": "2027", "through": "2027", "op": ">="}
SECRET_THR = "1234.5678"


class _NR(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


class QuestionBuilderPost(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(cls.tmp.name) / "p")
        cls.srv = DeltaServer(pathlib.Path(o["workspace"]), pathlib.Path(o["out"]), port=0, desk_dir=pathlib.Path(o["desk"]))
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

    def builder_form(self, h):
        m = re.search(r'(?s)<form method="(get|post)" action="(/question[^"]*)">(.*?)</form>', h)
        self.assertIsNotNone(m, "the builder form is missing")
        return m.group(1), _html.unescape(m.group(2)), m.group(3)

    def test_builder_form_posts_and_carries_no_value_in_its_address(self):
        for lang in ("en", "fr"):
            with self.subTest(lang=lang):
                st, h, _ = self.req("/question?" + urllib.parse.urlencode({"company": "ZZNR", "lang": lang})); self.assertEqual(st, 200)
                method, action, body = self.builder_form(h)
                self.assertEqual(method, "post"); self.assertEqual(urllib.parse.urlsplit(action).query, f"lang={lang}")
                self.assertIn('name="csrf"', body)
                for name in ("thr", "cutoff", "tpl", "op"):
                    self.assertIn(f'name="{name}"', body)
                self.assertFalse(re.search(r'<form method="get" action="/question"', h))

    def test_post_renders_the_preview_and_the_values_stay_out_of_the_url(self):
        csrf = self.srv.csrf
        for lang, want in (("en", "Preview"), ("fr", "Aperçu")):
            with self.subTest(lang=lang):
                data = dict(BASE, thr=SECRET_THR, csrf=csrf)
                st, h, hd = self.req(f"/question?lang={lang}", data)
                # R03-52 xj (R0352-XJ-QPRG-01, MASTER R03-52 s4 item 5): the POST now answers 303 to an opaque preview address (POST-redirect-GET,
                # so Back/reload never resubmit); the original assertions below apply to the preview page that address serves.
                self.assertEqual(st, 303, h[:500]); loc = hd.get("Location", "")
                self.assertRegex(loc, r"^/question\?pv=[A-Za-z0-9_-]{20,64}&lang=" + lang + "$"); self.assertNotIn(SECRET_THR, loc)
                self.assertIn("no-store", hd.get("Cache-Control", ""))
                st, h, hd = self.req(loc)
                self.assertEqual(st, 200, h[:500])
                self.assertIn(want, _html.unescape(h))
                self.assertIn(f'value="{SECRET_THR}"', h)                                         # the typed value is kept on the page (form), ...
                method, action, _ = self.builder_form(h)
                self.assertEqual(method, "post"); self.assertNotIn(SECRET_THR, action)           # ... never in an address
                for href in re.findall(r'href="([^"]+)"', h):
                    self.assertNotIn(SECRET_THR, _html.unescape(href))
                self.assertIn("no-store", hd.get("Cache-Control", ""))

    def test_post_without_the_form_token_is_refused_and_saves_nothing(self):
        st, h, _ = self.req("/question?lang=en", dict(BASE, thr="10", csrf="forged")); self.assertEqual(st, 403)
        st, h, _ = self.req("/question?lang=fr", dict(BASE, thr="10")); self.assertEqual(st, 403)

    def test_links_with_ids_still_open_by_get(self):
        st, h, _ = self.req("/question?" + urllib.parse.urlencode(dict(BASE, thr="10", lang="en"))); self.assertEqual(st, 200)
        self.assertIn('data-preview-result=', h)                                                # an existing GET deep link still previews (read only)


if __name__ == "__main__":
    unittest.main()
