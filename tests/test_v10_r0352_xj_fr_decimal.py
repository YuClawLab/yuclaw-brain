"""R03-52 xj (worker-authored; developer evidence by Claude, not independent). R0352-XJ-FRDEC-COV (MASTER s4 "Correct what customers see"
item 4: the French decimal regression across input forms; FN-24, FN-120). Coverage of the locale number rules the question and funding editors
use (fplan.parse_amount, question_view.thr_by_language) plus the question editor round trip through the stored preview (R0352-XJ-QPRG-01).

Expected values written by hand (Decimal strings): '0,5' in French is one half; negatives, grouping by space / U+00A0 / U+202F, zero and
long precision are read exactly; an ambiguous or mixed separator, a point in French, a unit typed into the field and an empty field are
refused (never truncated, never multiplied or divided by 10^n). A refusal writes nothing (HTTP check)."""
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from decimal import Decimal

from v9.delta import desk as K, fplan as F, practice as PR, question_view as QV, thesis_view as TV
from v9.delta.contracts import DeltaRefusal
from v9.delta.web import DeltaServer

FR_OK = {"0,5": "0.5", "-0,5": "-0.5", "0": "0", "0,0": "0.0", "1 234,5": "1234.5", "1 234,5": "1234.5", "1 234,5": "1234.5",
         "12 345 678,25": "12345678.25", "1234,5": "1234.5", "12,345678901234567890": "12.345678901234567890"}
FR_REFUSED = ("0.5", "1.234,5", "1,234.5", "1 23,5", "1,2,3", "12,34,5", "5 USD", "USD 5", "", "abc", "1 234.5", "--1", "+1")
EN_OK = {"0.5": "0.5", "-0.5": "-0.5", "0": "0", "1,234.5": "1234.5", "1234.5": "1234.5", "12.345678901234567890": "12.345678901234567890"}
EN_REFUSED = ("0,5", "1.234,5", "1 234.5", "1,23.5", "12,34", "5 USD", "", "abc")


class LocaleNumbers(unittest.TestCase):
    def test_french_accepted_exactly(self):
        for raw, want in FR_OK.items():
            with self.subTest(raw=raw):
                got = F.parse_amount(raw, "fr"); self.assertEqual(got, want); self.assertEqual(Decimal(got), Decimal(want))

    def test_french_refused(self):
        for raw in FR_REFUSED:
            with self.subTest(raw=raw):
                with self.assertRaises(DeltaRefusal):
                    F.parse_amount(raw, "fr")

    def test_english_accepted_and_refused(self):
        for raw, want in EN_OK.items():
            with self.subTest(raw=raw):
                self.assertEqual(F.parse_amount(raw, "en"), want)
        for raw in EN_REFUSED:
            with self.subTest(raw=raw):
                with self.assertRaises(DeltaRefusal):
                    F.parse_amount(raw, "en")

    def test_no_silent_power_of_ten(self):
        for raw in ("0,5", "1,25", "2 500,75"):                                  # a French comma is never read as a thousands separator
            self.assertLess(Decimal(F.parse_amount(raw, "fr")), Decimal(raw.replace(" ", "").replace(",", "")))

    def test_question_floor_by_page_language(self):
        self.assertEqual(QV.thr_by_language("0,5", "fr"), "0.5")
        self.assertEqual(QV.thr_by_language("-1 000,25", "fr"), "-1000.25")
        self.assertTrue(QV.thr_by_language("0,5", "en").startswith("not a number"))      # refused by name, never 5
        self.assertTrue(QV.thr_by_language("1,2,3", "fr").startswith("not a number"))
        self.assertEqual(QV.thr_by_language("0.5", "en"), "0.5")
        self.assertEqual(QV.thr_by_language("", "fr"), "")


class _NR(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


class QuestionRoundTrip(unittest.TestCase):
    """The French floor 0,5 through the builder: preview (stored), language switch, save, reopen in both languages; an ambiguous floor is
    refused with nothing saved."""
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

    def test_french_half_round_trip(self):
        st, _, hd = self.req("/question?lang=fr", dict(self.BASE, thr="0,5", csrf=self.srv.csrf)); self.assertEqual(st, 303); loc = hd["Location"]
        _, hf, _ = self.req(loc); pv = re.search(r"pv=([^&]+)", loc)[1]; _, he, _ = self.req(f"/question?pv={pv}&lang=en")
        import html as _h
        self.assertIn("au moins à 0,5", _h.unescape(hf)); self.assertIn("at or above 0.5", _h.unescape(he))     # the preview statement: one half
        self.assertEqual(re.findall(r'data-preview-result="([^"]*)"', hf), re.findall(r'data-preview-result="([^"]*)"', he))
        self.assertIn('name="thr" value="0.5"', he)
        m = re.search(r'(?s)<form method="post" action="(/question/save\?lang=fr)">(.*?)</form>', hf)
        import html as _hh
        hid = {k: _hh.unescape(v) for k, v in re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)"', m[2])}
        self.assertEqual(hid.get("thr"), "0.5")                                             # what is saved is the canonical one half
        st, _, hd = self.req(m[1], dict(hid, name="Demi (FICTIF)")); self.assertEqual(st, 303)
        tid, v = re.search(r"tid=([^&]+)&v=(\d+)", hd["Location"]).groups()
        spec = TV.store_for(K.Desk(self.desk_dir)).get(tid, int(v))["spec"]
        self.assertEqual(Decimal(str(spec["threshold"])), Decimal("0.5"))                     # saved as one half
        for lang, want in (("fr", "0,5"), ("en", "0.5")):                                   # reopen in both languages
            st, h, _ = self.req(f"/thesis?company=ZZNR&tid={tid}&v={v}&lang={lang}"); self.assertEqual(st, 200)
            self.assertIn(want, h)

    def test_ambiguous_french_floor_refused_nothing_saved(self):
        before = self.ids()
        st, _, hd = self.req("/question?lang=fr", dict(self.BASE, thr="1,2,3", csrf=self.srv.csrf)); self.assertEqual(st, 303)
        _, h, _ = self.req(hd["Location"])
        self.assertIn('role="alert"', h); self.assertNotIn("data-preview-result=", h); self.assertNotIn('action="/question/save', h)
        self.assertEqual(self.ids(), before)


if __name__ == "__main__":
    unittest.main()
