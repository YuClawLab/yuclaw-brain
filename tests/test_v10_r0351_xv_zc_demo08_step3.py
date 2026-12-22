"""R03-51 xv (worker, Claude; developer evidence, not independent): the corrected expectation for the R03-45 zc demonstration step 3
("the archived passage 'Service fee 4' and a link to the source"), MASTER §07 C3 step 5.

R03-45's demo_08.py step 3 required '/source?' somewhere on /review/proposal/check?example=unsupported_value. Up to R03-49C that page printed
`/source?url=&q=Service+fee+4&sha=676a0230…`, a link that /source refuses (HTTP 400: no address). R03-50 (WF-QUOTE-ONLY-01) replaced it by the
label "Stored quotation, no link" with the document fingerprint, so the old expectation fails by design (POSTSEAL_CLASSIFICATION_R03_50.md).
The two cases are tested independently here, in EN and FR, on served pages of a FICTIONAL practice desk (no network):
- address ABSENT (this page): passage printed and highlighted; no /source link; quote-only label with the fingerprint; the old expectation is
  shown to be stale (it is False on the corrected page);
- address PRESENT (the same document S0, its archived address and the same digest): /source opens it (200), pinned, the passage located once;
- invalid navigation stays a regression: the old link shape (empty address) is still refused with HTTP 400, a typed, translated message, and no
  traceback or local path. Expected values are written by hand (the fixture's own digest is computed here from the fixture text)."""
import hashlib, html, pathlib, re, tempfile, threading, unittest, urllib.error, urllib.parse, urllib.request

from v9.delta import practice as PR

PASSAGE = "Service fee 4"
LABEL = {"en": "Stored quotation, no link", "fr": "Citation enregistrée, sans lien :"}
LOCATED = {"en": "Located: this exact text appears once in the document.", "fr": "Localisé : ce texte exact apparaît une seule fois dans le document."}
REFUSED = {"en": "a source URL is required", "fr": "une URL de source est requise"}


def text(h):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?s)<(style|script)[^>]*>.*?</\1>", " ", h))))


def old_step3(h):
    """R03-45 demo_08.py step 3 as written (kept verbatim to show it is stale)."""
    return 'data-printed="1"' in h and PASSAGE in text(re.search(r'(?s)<blockquote data-printed="1">(.*?)</blockquote>', h).group(1)) and "/source?" in h


def corrected_step3(h, lang, opens):
    """Passage printed; every /source link carries an address /source can open and opens (200); without an address, the quote-only label."""
    m = re.search(r'(?s)<blockquote data-printed="1">(.*?)</blockquote>', h)
    if not (m and PASSAGE in text(m.group(1)) and f"<mark>{PASSAGE}</mark>" in m.group(1)):
        return False
    links = [html.unescape(x) for x in re.findall(r'href="(/source\?[^"]*)"', h)]
    for ln in links:
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(ln).query)
        if not (q.get("url", [""])[0].startswith(("https://", "http://", "fixture://")) or q.get("fid")) or opens(ln) != 200:
            return False
    return bool(links) or (LABEL[lang] in html.unescape(h) and 'data-quote-only="1"' in h)


class DemoStep3(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from v9.delta.store import DeltaStore
        from v9.delta.web import DeltaServer
        cls.tmp = tempfile.TemporaryDirectory(); t = pathlib.Path(cls.tmp.name).resolve(); root = pathlib.Path(PR.init(t / "p")["desk"])
        DeltaStore(t / "ws", create=True); (t / "out").mkdir()
        cls.srv = DeltaServer(t / "ws", t / "out", port=0, desk_dir=root); cls.th = threading.Thread(target=cls.srv.serve_forever, daemon=True); cls.th.start()
        url, _pub, _ret, body = PR.DOCS["zzfx_s0.htm"]
        cls.address, cls.sha = url, hashlib.sha256(body.encode("utf-8")).hexdigest()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.th.join(5); cls.tmp.cleanup()

    def get(self, path, **q):
        u = f"http://127.0.0.1:{self.srv.server_address[1]}{path}" + (("&" if "?" in path else "?") + urllib.parse.urlencode(q) if q else "")
        try:
            with urllib.request.urlopen(u, timeout=60) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()

    def test_address_absent_page_is_labelled_and_the_old_expectation_is_stale(self):
        for lang in ("en", "fr"):
            st, h = self.get("/review/proposal/check", example="unsupported_value", lang=lang)
            self.assertEqual(st, 200)
            self.assertNotIn("/source?url=&", html.unescape(h), lang)               # the broken link of R03-49C is gone
            self.assertIn(f"({self.sha[:12]}…)", html.unescape(h), lang)           # the fingerprint of the same document S0
            self.assertFalse(old_step3(h), lang)                                    # stale: R03-45's check cannot pass on the corrected page
            self.assertTrue(corrected_step3(h, lang, lambda ln: self.get(ln)[0]), lang)

    def test_address_present_opens_the_same_passage(self):
        for lang in ("en", "fr"):
            st, h = self.get("/source", url=self.address, q=PASSAGE, sha=self.sha, lang=lang)
            self.assertEqual(st, 200, lang)
            self.assertIn(re.sub(r"\s+", " ", LOCATED[lang]), text(h), lang)       # text() folds the non-breaking space
            self.assertIn(f"<mark>{PASSAGE}</mark>", h, lang)
            # and the corrected step-3 rule accepts a page whose link carries that address
            href = "/source?url=" + urllib.parse.quote(self.address, safe="") + "&q=" + urllib.parse.quote(PASSAGE) + "&sha=" + self.sha + "&lang=" + lang
            page = '<blockquote data-printed="1">… <mark>' + PASSAGE + '</mark></blockquote><a href="' + html.escape(href) + '">open</a>'
            self.assertTrue(corrected_step3(page, lang, lambda ln: self.get(ln)[0]), lang)

    def test_invalid_navigation_still_refused_with_a_typed_translated_message(self):
        for lang in ("en", "fr"):
            st, h = self.get("/source", url="", q=PASSAGE, sha=self.sha, lang=lang)        # the R03-49C link shape
            self.assertEqual(st, 400, lang)
            self.assertIn(REFUSED[lang], text(h), lang)
            self.assertIn('role="alert"', h)
            self.assertNotIn("Traceback", h); self.assertNotIn("/home/", h); self.assertNotIn("/tmp/", h)
            # the corrected rule rejects a page that still offers such a link
            bad = f'<blockquote data-printed="1"><mark>{PASSAGE}</mark></blockquote><a href="/source?url=&amp;q=Service+fee+4&amp;sha={self.sha}">open</a>'
            self.assertFalse(corrected_step3(bad, lang, lambda ln: self.get(ln)[0]), lang)


if __name__ == "__main__":
    unittest.main()
