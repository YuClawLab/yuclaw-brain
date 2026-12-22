"""R03-52 xj (worker-authored; developer evidence by Claude, not independent). R0352-XJ-FRPOINT-01 (ENG-R0352-20; MASTER s4 item 4; FN-24, FN-120).

On bc0b96a6 the French question editor accepted a point as the decimal mark: '0.5' and '1.234' typed on the French page were read as 0.5 and
1.234, while the funding editor (fplan.parse_amount, the declared French rule) refuses a point. '1.234' typed by someone who groups thousands
with a point became a question about 1.234 instead of 1234 (a factor of 1000; the preview was the only guard).

Expected (by hand): on the French page the floor follows the funding editor's French rule exactly: '0,5' -> 0.5 (one half), '1 234,5' /
'1<U+00A0>234,5' / '1<U+202F>234,5' -> 1234.5; '0.5', '1.234', '1,234.5', '1.234,5' and '1,2,3' are refused by name with a French message
that says to write the decimal with a comma, and nothing is saved. A reopened saved draft (stored canonical '0.5') shows '0,5' in the French
field and previews as one half. English is unchanged ('0.5' -> 0.5, '1,234.5' -> 1234.5, '0,5' refused). The exact rational 'p/q' stays
accepted in both languages (question editor feature)."""
import html
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from decimal import Decimal

from v9.delta import desk as K, practice as PR, question_view as QV, thesis_view as TV
from v9.delta.web import DeltaServer

FR_OK = {"0,5": "0.5", "-0,5": "-0.5", "1 234,5": "1234.5", "1 234,5": "1234.5", "1 234,5": "1234.5", "1234,5": "1234.5", "7": "7"}
FR_REFUSED = ("0.5", "1.234", "12.5", "1,234.5", "1.234,5", "1,2,3", "-0.5")
EN_OK = {"0.5": "0.5", "1,234.5": "1234.5", "1234.5": "1234.5", "7": "7"}


class Rule(unittest.TestCase):
    def test_french_follows_the_funding_rule(self):
        for raw, want in FR_OK.items():
            with self.subTest(raw=raw):
                self.assertEqual(Decimal(QV.thr_by_language(raw, "fr")), Decimal(want))
        for raw in FR_REFUSED:
            with self.subTest(raw=raw):
                self.assertTrue(QV.thr_by_language(raw, "fr").startswith("not a number"), QV.thr_by_language(raw, "fr"))

    def test_english_unchanged_and_rational_kept(self):
        for raw, want in EN_OK.items():
            self.assertEqual(Decimal(QV.thr_by_language(raw, "en")), Decimal(want))
        self.assertTrue(QV.thr_by_language("0,5", "en").startswith("not a number"))
        self.assertEqual(QV.thr_by_language("1/2", "fr"), "1/2"); self.assertEqual(QV.thr_by_language("1/2", "en"), "1/2")


class _NR(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


class Http(unittest.TestCase):
    BASE = {"company": "ZZNR", "cutoff": "2026-12-31T23:59:59Z", "base": "ZZNR-T1.v1", "tpl": "FLOOR", "from": "2027", "through": "2027", "op": ">="}

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(cls.tmp.name) / "p"); cls.desk_dir = pathlib.Path(o["desk"])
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

    def ids(self):
        st = TV.store_for(K.Desk(self.desk_dir)); return {i: st.get(i)["version"] for i in st.ids() if i.startswith("Q-")}

    def preview(self, lang, thr):
        st, _, hd = self.req(f"/question?lang={lang}", dict(self.BASE, thr=thr, csrf=self.srv.csrf)); self.assertEqual(st, 303)
        return html.unescape(self.req(hd["Location"])[1])

    def test_french_point_refused_with_french_message_nothing_saved(self):
        before = self.ids()
        for thr in ("1.234", "0.5", "1,234.5"):
            with self.subTest(thr=thr):
                h = self.preview("fr", thr)
                self.assertIn('role="alert"', h); self.assertNotIn("data-preview-result=", h); self.assertNotIn('action="/question/save', h)
                self.assertIn("virgule", h)                                   # says how to write it: decimal comma
                self.assertIn(f'value="{thr}"', h)                            # the typed field keeps what was typed
        self.assertEqual(self.ids(), before)

    def test_french_grouped_and_half_accepted(self):
        h = self.preview("fr", "1 234,5"); self.assertIn("data-preview-result=", h); self.assertIn("1 234,5", h)
        h = self.preview("fr", "0,5"); self.assertIn("au moins à 0,5", h)

    def test_english_unchanged(self):
        h = self.preview("en", "0.5"); self.assertIn("at or above 0.5", h)
        h = self.preview("en", "0,5"); self.assertNotIn("data-preview-result=", h)

    def test_reopened_draft_shows_french_form_and_previews(self):
        h = self.preview("fr", "0,5"); m = re.search(r'(?s)<form method="post" action="(/question/save\?lang=fr)">(.*?)</form>', h)
        hid = dict(re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)"', m[2]))        # page already unescaped above
        st, _, hd = self.req(m[1], dict(hid, name="Demi FR (FICTIF)")); self.assertEqual(st, 303)
        tid, v = re.search(r"tid=([^&]+)&v=(\d+)", hd["Location"]).groups()
        _, hf, _ = self.req(f"/question?company=ZZNR&tid={tid}&v={v}&lang=fr"); hf = html.unescape(hf)
        self.assertIn('name="thr" value="0,5"', hf); self.assertIn("data-preview-result=", hf); self.assertIn("au moins à 0,5", hf)
        _, he, _ = self.req(f"/question?company=ZZNR&tid={tid}&v={v}&lang=en"); he = html.unescape(he)
        self.assertIn('name="thr" value="0.5"', he); self.assertIn("data-preview-result=", he)


if __name__ == "__main__":
    unittest.main()
