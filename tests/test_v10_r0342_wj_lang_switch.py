"""R03-42 wj (R0342-WJ-LANG-01): switching language mid-task reopens the SAME request in the other language. Before (3dee21eb) the switch
link dropped page state on ten routes found by a crawl of a fictional practice workspace (evidence wj/LANG_SWITCH_CRAWL_BASE_3dee21eb.json):
an unsaved thesis edit (/thesis thr: the French page then showed "Tient" for a condition the English page showed failing by 10), the
comparison board columns (c1..c4), the quoted-proposal check example and typed fields, the stress-grid cell, read-only previews (go/sd/sdp)
and the funding template. Issued A14.01 requirement: preserve selected company, version, numbers and inputs. FICTIONAL practice data in a
temp dir (worker check (Claude), not Codex).
Before: test_thesis_unsaved_edit_survives_switch and test_board_columns_survive_switch fail on 3dee21eb (the switched page shows the saved
answer / an empty board)."""
import html
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

from v9.delta import desk as K, practice as PR
from v9.delta.web import DeltaServer


class LangSwitch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(cls.tmp.name) / "p"); cls.o = o
        cls.srv = DeltaServer(o["workspace"], o["out"], port=0, desk_dir=o["desk"]); threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def go(self, path):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.srv.server_address[1]}{path}", timeout=60) as r:
                return r.status, r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace")

    def switch(self, h):
        m = re.search(r'<a href="([^"]*)" lang="(en|fr)" class="noprint">', h)
        self.assertIsNotNone(m, "no language switch link")
        return html.unescape(m.group(1))

    def kept(self, url, link):
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query); lq = urllib.parse.parse_qs(urllib.parse.urlsplit(link).query)
        self.assertEqual(urllib.parse.urlsplit(url).path, urllib.parse.urlsplit(link).path)
        for k, v in q.items():
            if k != "lang":
                self.assertEqual(lq.get(k), v, k)

    def test_thesis_unsaved_edit_survives_switch(self):
        for a, b, fails_b in (("en", "fr", "Ne tient pas dans le cas testé"), ("fr", "en", "Does not hold in the case tested")):
            url = f"/thesis?company=ZZNR&tid=ZZNR-T1&v=1&thr=40&lang={a}"
            s, h = self.go(url); self.assertEqual(s, 200)
            link = self.switch(h); self.kept(url, link)
            s2, h2 = self.go(link); t2 = html.unescape(h2)
            self.assertEqual(s2, 200); self.assertIn(fails_b, t2)                                   # 50 + 80 - 100 = 30 < 40: short by 10
            self.assertIn("10,000" if b == "fr" else "10.000", t2)
            self.assertIn(f'<html lang="{b}"', h2)

    def test_saved_thesis_switch_unchanged(self):
        s, h = self.go("/thesis?company=ZZNR&tid=ZZNR-T1&v=1&lang=en")
        self.assertEqual(self.switch(h), "/thesis?company=ZZNR&tid=ZZNR-T1&v=1&lang=fr")          # no extra keys when the request has none

    def test_board_columns_survive_switch(self):
        url = "/review/board?c1=ZZNR-T1.v1&c2=ZZCP-T1.v1&lang=en"
        s, h = self.go(url); self.assertEqual(s, 200)
        link = self.switch(h); self.kept(url, link)
        s2, h2 = self.go(link); self.assertEqual(s2, 200)
        self.assertIn("ZZNR-T1 v1", h2); self.assertIn("ZZCP-T1 v1", h2); self.assertIn('name="bname"', h2)     # the board and its save form, in French

    def test_proposal_example_survives_switch(self):
        url = "/review/proposal/check?example=right&lang=en"
        s, h = self.go(url); out = re.search(r'data-quote-outcome="([A-Z_]+)"', h)
        link = self.switch(h); self.kept(url, link)
        s2, h2 = self.go(link); out2 = re.search(r'data-quote-outcome="([A-Z_]+)"', h2)
        self.assertIsNotNone(out); self.assertEqual(out.group(1), out2.group(1) if out2 else None)

    def test_stress_cell_survives_switch(self):
        url = "/stress?gx=x_operating_cash_change&gy=y_ineligible_overrun&gc=0.0&lang=en"
        s, h = self.go(url); link = self.switch(h); self.kept(url, link)

    def test_section_links_and_other_paths_unchanged(self):
        s, h = self.go("/thesis?company=ZZNR&tid=ZZNR-T1&v=1&thr=40&csrf=x&token=y&lang=en")
        link = self.switch(h); self.assertNotIn("csrf", link); self.assertNotIn("token=", link)
        nav = re.search(r"<nav aria-label='sections'>(.*?)</nav>", h, re.S).group(1)
        comp = html.unescape(re.search(r'<a href="(/company\?[^"]*)"', nav).group(1))
        self.assertNotIn("csrf", comp)                                                               # section links: keep() only, as before
        K.LANG_PATH.req = ("/thesis", {"thr": ["40"]})
        try:
            self.assertEqual(K.switch_href("/desk", "fr", {}), "/desk?lang=fr")                     # another path never receives the request's values
        finally:
            K.LANG_PATH.req = None


if __name__ == "__main__":
    unittest.main()
