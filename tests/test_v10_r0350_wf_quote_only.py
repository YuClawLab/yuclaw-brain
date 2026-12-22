"""R03-50 wf (C): a source stored as a quotation and a document digest but no address.

Codex's Mac sweep (M2 archive walk.json; REVIEW.md "two source links containing a quote and digest but no URL") followed
/source?q=Capital+commitments+25&sha=7ff38683… from /review/proposal/check?example=right in English and French and got HTTP 400:
/source opens a document only by its address. Such a record must be labelled as a stored quotation without a link (EN/FR), never
rendered as an empty or broken link. FICTIONAL practice desk; no network."""
import html
import pathlib
import re
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v9.delta import desk as K, practice as PR  # noqa: E402

SOURCE_LINK = re.compile(r'href="(/source\?[^"]*)"')
WORDS = {"en": "Stored quotation, no link", "fr": "Citation enregistrée, sans lien :"}


def broken_source_links(page: str) -> list:
    """Every /source link a page offers must carry an address /source can open (http, https, fixture) or a ledger fact id."""
    bad = []
    for h in SOURCE_LINK.findall(page):
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(html.unescape(h)).query)
        url = (q.get("url") or [""])[0]
        if not (url.startswith(("https://", "http://", "fixture://")) or q.get("fid")):
            bad.append(h)
    return bad


class ServedQuoteOnly(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from v9.delta.store import DeltaStore
        from v9.delta.web import DeltaServer
        cls.tmp = tempfile.TemporaryDirectory(); cls.t = pathlib.Path(cls.tmp.name).resolve(); cls.root = pathlib.Path(PR.init(cls.t / "p")["desk"])
        DeltaStore(cls.t / "ws", create=True); (cls.t / "out").mkdir()
        cls.srv = DeltaServer(cls.t / "ws", cls.t / "out", port=0, desk_dir=cls.root); threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def get(self, path, **q):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.srv.server_address[1]}{path}?" + urllib.parse.urlencode(q), timeout=60) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()

    def test_the_two_links_codex_found_are_now_labelled_in_both_languages(self):
        for lang in ("en", "fr"):
            st, h = self.get("/review/proposal/check", example="right", lang=lang)
            self.assertEqual(st, 200)
            self.assertIn('data-quote-outcome="READY_FOR_YOUR_REVIEW"', h)
            self.assertEqual(broken_source_links(h), [], lang)
            self.assertIn('data-quote-only="1"', h, lang)
            self.assertIn(WORDS[lang], html.unescape(h), lang)
            self.assertNotIn("url=&", h)

    def test_every_source_link_on_the_page_opens(self):
        """Each remaining /source link on these pages answers 200 (no 400 SOURCE refusal)."""
        for lang in ("en", "fr"):
            for path, q in (("/review/proposal/check", {"example": "right"}), ("/review/proposal/check", {"example": "missing_context"})):
                st, h = self.get(path, lang=lang, **q); self.assertEqual(st, 200)
                for link in SOURCE_LINK.findall(h):
                    u = urllib.parse.urlsplit(html.unescape(link)); st2, _ = self.get(u.path, **{k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()})
                    self.assertEqual(st2, 200, link)

    def test_the_quote_only_source_page_itself_still_refuses_rather_than_guessing(self):
        st, h = self.get("/source", q="Capital commitments 25", sha="7ff3868372a1adedadffa265204532a93accc4f51e6bfc843add200302daf7bc", lang="en")
        self.assertEqual(st, 400)                     # unchanged contract: no address, nothing opened


class Renderers(unittest.TestCase):
    """Other renderers that built a /source link from a record that may hold no address."""
    SHA = "c" * 64

    def test_helper(self):
        from v9.delta import source_view as SV
        for lang in ("en", "fr"):
            h = SV.open_html(lang, "open", "", "Revenue 10", sha=self.SHA)
            self.assertEqual(broken_source_links(h), []); self.assertIn('data-quote-only="1"', h); self.assertIn(WORDS[lang], html.unescape(h)); self.assertIn("cccccccccccc…", h)
            self.assertNotIn("<a", h)
            h2 = SV.open_html(lang, "open", "https://fictional.invalid/a.htm", "Revenue 10", sha=self.SHA)
            self.assertTrue(h2.startswith('<a href="/source?url=https%3A%2F%2Ffictional.invalid%2Fa.htm'))
            self.assertIn(SV.href(lang, "https://fictional.invalid/a.htm", "Revenue 10", sha=self.SHA).replace("&", "&amp;"), h2)
        self.assertEqual(SV.open_html("en", "open", None, None), SV.quote_only_html("en"))
        self.assertNotIn("(", SV.quote_only_html("en", "not-a-digest"))         # only a real digest is printed

    def test_derived_operand_without_address(self):
        from v9.delta import thesis_view as TV
        r_ = {"id": "R1", "ref": "x", "date": "2027-01-01", "occurrence": "ONCE", "note": "", "derived": {"equation": "a - b", "result": {"value": "5", "period": {"start": "2026-01-01", "end": "2026-03-31"}},
              "operands": [{"role": "A", "oid": "o1", "value": "10", "raw": "10", "label": "Revenue 10", "doc_sha256": self.SHA, "period": {}, "locator": {}},
                           {"role": "B", "oid": "o2", "value": "5", "raw": "5", "label": "Cost 5", "url": "https://fictional.invalid/b.htm", "doc_sha256": self.SHA, "period": {}, "locator": {}}]}}
        for lang in ("en", "fr"):
            h = TV.derived_html(r_, lang, "USD")
            self.assertEqual(broken_source_links(h), [], lang); self.assertEqual(h.count('data-quote-only="1"'), 1); self.assertEqual(len(SOURCE_LINK.findall(h)), 1)

    def test_company_condition_statement_without_address(self):
        from v9.delta import etf_view as EV
        for lang in ("en", "fr"):
            b = {"condition": {"kind": "DOCUMENT_STATEMENT", "statement": {"quote": "Units outstanding 5", "doc_sha256": self.SHA, "title": "Fictional"}}}
            h = EV.condition_link_html(lang, "PJ-1", b)
            self.assertEqual(broken_source_links(h), [], lang); self.assertIn('data-quote-only="1"', h); self.assertIn('data-condition="STATEMENT"', h)
            b["condition"]["statement"]["url"] = "fixture://fictional/a.htm"
            self.assertEqual(len(SOURCE_LINK.findall(EV.condition_link_html(lang, "PJ-1", b))), 1)


if __name__ == "__main__":
    unittest.main()
