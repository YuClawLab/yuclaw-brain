"""R03-52 xk (worker-authored; developer evidence, not independent). XK-FN50-ORIGIN-01 (FN-50 "Archived official sources with provenance and
point-in-time dates"; A01.01 intake and provenance), found by the R03-52 browser journey: a delivered watch report names three documents —
one archived earlier, one NEW document archived by the delivery itself, and one with no local copy. The report inspection page (Inbox ->
"Source bindings and watch findings" -> inspect) lists the findings, but (a) no finding links to the archived copy of its document, so the
customer cannot reopen the evidence the delivery archived, (b) a document with no local copy is not said to be missing (only a summary
"Some not on file"), and (c) dates the report does not state print as nothing ("event , retrieved"). Expected: each source of a finding
links to its verified archived copy on the source page (address + sha256 of the bytes on file); a source with no local copy says so in
words, with no link; a date the report does not state reads "not stated" / "non indiqué". Read only: opening the page writes nothing.
Expected values are the ones this test writes. FICTIONAL data only."""
import hashlib
import html as _html
import http.client
import json
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.parse

from v9.delta import practice as PR, watch_adapter as WA
from v9.delta.web import DeltaServer

NEW_URL = "https://fictional.invalid/zz/r0352-supplement.htm"
NEW_DOC = b"<html><body><p>FICTIONAL supplementary note (R03-52; no real company). Restricted cash 12.</p></body></html>"
ABSENT_URL = "https://fictional.invalid/zz/r0352-not-archived.htm"


class ReportInspectionOrigin(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(self.tmp.name) / "p"); self.root = r = pathlib.Path(o["root"])
        self.sha = hashlib.sha256(NEW_DOC).hexdigest(); d = r / "v10" / "sources" / "delivered_r0352"; d.mkdir(parents=True); (d / "s.htm").write_bytes(NEW_DOC)
        (d / "FETCH.json").write_text(json.dumps({"documents": [{"name": "s.htm", "url": NEW_URL, "status": "RETRIEVED", "sha256": self.sha, "retrieved_at": "2026-11-12T15:30:00Z"}]}))
        rep = {"schema": "yuclaw.private-industry-watch/1", "run_id": "fictional-r0352", "observed_at": "2026-11-12T16:00:00Z",
               "findings": [{"id": "zz-new", "title": "Fictional supplementary note", "recommendation": "WATCH", "sources": [{"url": NEW_URL, "publication_date": "2026-11-12", "event_date": None, "sha256": self.sha}]},
                            {"id": "zz-absent", "title": "Fictional Q4 report", "recommendation": "WATCH", "sources": [{"url": ABSENT_URL, "publication_date": "2027-02-10", "event_date": None, "sha256": None}]}]}
        b = json.dumps(rep, sort_keys=True).encode(); inbox = pathlib.Path(WA.config(r / "desk")["inbox"]); inbox.mkdir(parents=True)
        self.name = f"report-{hashlib.sha256(b).hexdigest()}.json"; (inbox / self.name).write_bytes(b)
        self.srv = DeltaServer(str(r / "research/ledger"), str(r / "out"), port=0, desk_dir=str(r / "desk"))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start(); self.port = self.srv.server_address[1]

    def tearDown(self):
        self.srv.shutdown(); self.srv.server_close(); self.tmp.cleanup()

    def get(self, path):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60); c.request("GET", path, headers={"Host": "127.0.0.1"}); r = c.getresponse()
        return r.status, r.read().decode("utf-8", "replace")

    def files(self):
        return {str(p.relative_to(self.root)): p.stat().st_mtime_ns for p in self.root.rglob("*") if p.is_file()}

    def findings_table(self, lang):
        s, h = self.get("/review/binding?" + urllib.parse.urlencode({"report": self.name, "lang": lang})); self.assertEqual(s, 200)
        t = [x for x in re.findall(r"(?s)<table>.*?</table>", h) if "zz-" in x or "Fictional supplementary note" in x]
        self.assertTrue(t, "the findings table is on the page"); return t[-1]

    def test_archived_copy_is_linked_and_opens_the_exact_bytes(self):
        for lang in ("en", "fr"):
            before = self.files(); t = self.findings_table(lang)
            hrefs = [_html.unescape(x) for x in re.findall(r'href="(/source\?[^"]*)"', t)]
            new = [x for x in hrefs if urllib.parse.parse_qs(urllib.parse.urlsplit(x).query).get("url") == [NEW_URL]]
            self.assertEqual(len(new), 1, f"{lang}: the new archived document is linked once")
            qs = urllib.parse.parse_qs(urllib.parse.urlsplit(new[0]).query); self.assertEqual(qs["sha"], [self.sha]); self.assertEqual(qs["lang"], [lang])
            s, h = self.get(new[0]); self.assertEqual(s, 200); self.assertIn(f'data-pub-evidence="{self.sha}"', h)
            self.assertEqual(self.files(), before, "inspecting and opening write nothing")

    def test_missing_origin_said_in_words_with_no_link(self):
        for lang, words in (("en", "no local copy"), ("fr", "aucune copie locale")):
            t = self.findings_table(lang)
            self.assertNotIn(urllib.parse.quote(ABSENT_URL, safe=""), t); self.assertNotIn(ABSENT_URL.replace("/", "%2F"), t)
            row = [r_ for r_ in re.findall(r"(?s)<tr>.*?</tr>", t) if "Fictional Q4 report" in r_][0]
            self.assertIn(words, _html.unescape(row)); self.assertNotIn("/source?", row)

    def test_unstated_dates_are_said_not_blank(self):
        for lang, ns in (("en", "not stated"), ("fr", "non indiqué")):
            t = _html.unescape(self.findings_table(lang))
            self.assertNotRegex(t, r",\s*(event|événement)\s*,"); self.assertNotRegex(t, r"(retrieved|récupéré)\s*</td>")
            self.assertIn(ns, t)
            self.assertIn("2026-11-12", t)                                                  # a stated date is unchanged


if __name__ == "__main__":
    unittest.main()
