"""R03-52 xk (worker-authored; developer evidence, not independent). XK-FN50-RETRIEVAL-01 (FN-50 "Archived official sources with provenance and
point-in-time dates"), found by the R03-52 browser journey: a new synthetic document delivered into the workspace's source archive (its fetch
log FETCH.json records the address, the sha256 of the bytes and the retrieval time) opens on the source page, but the page says "No retrieval
is recorded." The derived source index has not been rebuilt for it, and the page only read retrievals from that index: the retrieval identity
the archive does record is shown as absent. Expected: for a document that is not in the source index, the source page lists the retrieval
recorded by a fetch log for exactly these bytes (verified by sha256), says that it comes from the fetch log and that the document is not in
the source index yet; a log entry whose bytes do not match its sha256 is never shown as a retrieval; an indexed document reads exactly as
before. Expected values are the ones this test writes. FICTIONAL data only."""
import hashlib
import http.client
import json
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.parse

from v9.delta import practice as PR
from v9.delta.web import DeltaServer

URL = "https://fictional.invalid/zz/r0352-delivered.htm"
DOC = b"<html><body><p>FICTIONAL delivered document for R03-52 (no real company). Restricted cash 12.</p></body></html>"
WHEN = "2026-11-12T15:30:00Z"
S0 = "be8b02a22a1efe9700b5ae1f20a474121b54e2797c656cd4143a2c1619589989"          # practice document, indexed by practice-init


class DeliveredSourceRetrieval(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(self.tmp.name) / "p", f15_whole_units=True); self.root = r = pathlib.Path(o["root"])
        from v9.delta import desk as K
        PR.seed_f15(K.Desk(o["desk"]), o["root"], with_question=True, whole_units=True)          # as practice-init --question-journey does
        self.sha = hashlib.sha256(DOC).hexdigest(); d = r / "v10" / "sources" / "delivered_r0352"; d.mkdir(parents=True)
        (d / "doc.htm").write_bytes(DOC)
        bad = b"<html><body><p>FICTIONAL tampered copy</p></body></html>"; (d / "bad.htm").write_bytes(bad)
        self.bad_logged = hashlib.sha256(b"what the log claims").hexdigest()
        (d / "FETCH.json").write_text(json.dumps({"documents": [
            {"name": "doc.htm", "url": URL, "status": "RETRIEVED", "sha256": self.sha, "retrieved_at": WHEN, "final_url": URL, "content_type": "text/html"},
            {"name": "bad.htm", "url": URL + "?bad", "status": "RETRIEVED", "sha256": self.bad_logged, "retrieved_at": "2026-11-13T00:00:00Z", "final_url": URL, "content_type": "text/html"}]}))
        self.srv = DeltaServer(str(r / "research/ledger"), str(r / "out"), port=0, desk_dir=str(r / "desk"))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start(); self.port = self.srv.server_address[1]

    def tearDown(self):
        self.srv.shutdown(); self.srv.server_close(); self.tmp.cleanup()

    def get(self, path):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60); c.request("GET", path, headers={"Host": "127.0.0.1"}); r = c.getresponse()
        return r.status, r.read().decode("utf-8", "replace")

    def src(self, url, sha, lang):
        return self.get("/source?" + urllib.parse.urlencode({"url": url, "sha": sha, "lang": lang}))

    def test_unindexed_delivery_shows_its_fetch_log_retrieval(self):
        for lang, words in (("en", "not in the source index yet"), ("fr", "pas encore dans l’index des sources")):
            s, h = self.src(URL, self.sha, lang); self.assertEqual(s, 200)
            sec = re.search(r'(?s)<section data-retrievals="(\d+)">.*?</section>', h)
            self.assertIsNotNone(sec, lang); self.assertEqual(sec.group(1), "1", f"{lang}: one retrieval, from the fetch log")
            self.assertIn(f'data-retrieval="{WHEN}"', sec.group(0))
            self.assertIn("FETCH.json", sec.group(0)); self.assertIn(words, sec.group(0))
            self.assertNotIn("No retrieval is recorded", h); self.assertNotIn("Aucune récupération", sec.group(0))
            self.assertIn(self.sha, h)                                                       # the digest is on the page

    def test_bytes_not_matching_the_log_are_never_a_retrieval(self):
        s, h = self.src(URL + "?bad", self.bad_logged, "en")
        sec = re.search(r'(?s)<section data-retrievals="(\d+)">.*?</section>', h)
        self.assertTrue(sec is None or sec.group(1) == "0", "an unverified log entry is not shown as a retrieval")
        self.assertNotIn('data-retrieval="2026-11-13T00:00:00Z"', h)

    def test_indexed_document_unchanged(self):
        s, h = self.src("https://fictional.invalid/zzfx/obligations.htm", S0, "en"); self.assertEqual(s, 200)
        sec = re.search(r'(?s)<section data-retrievals="(\d+)">.*?</section>', h)
        self.assertEqual(sec.group(1), "1"); self.assertIn('data-retrieval="2026-11-21T01:00:00Z"', sec.group(0))
        self.assertNotIn("not in the source index yet", h)


if __name__ == "__main__":
    unittest.main()
