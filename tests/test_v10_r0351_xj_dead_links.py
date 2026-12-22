"""R03-51 xj (worker-authored; developer evidence, not independent). Defects found by the installed-app customer journey (journey_r0351.py):

R0351-XJ-DEADLINK-01  A saved source association whose question is not a saved question (the practice associations record the placeholder
                      question "ZZ-PRACTICE (fictional, no question)") was rendered as a link to /thesis/context on the source page ("cited by")
                      and on the cell page ("associations already saved for this cell"). Every such link answered HTTP 409 "no thesis ...":
                      a dead path a customer reaches by clicking. Expected: the association is listed as text with a plain EN/FR statement that
                      it is not attached to a saved question; an association whose question exists keeps its working link.
R0351-XJ-CTRLCODE-01  /controls printed the stored status code of a public-source fetch (DEFERRED_OFFLINE / NOT_PERFORMED_BY_RUNTIME) as the
                      customer-facing answer, in both languages. Expected: a sentence in the page's language; the code stays in a data attribute.
FICTIONAL practice data in a throwaway folder; loopback server in this process."""
import copy
import html as _html
import http.client
import os
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.parse

from v9.delta import desk as K, practice as PR, research as R
from v9.delta.web import DeltaServer

PLACEHOLDER = "ZZ-PRACTICE (fictional, no question)"


class DeadLinks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(self.tmp.name) / "p"); self.root = pathlib.Path(o["root"]); self.d = K.Desk(o["desk"])
        self.f = PR.seed_f15(self.d, self.root); self.s0 = self.f["documents"]["s0"]; self.pid = self.f["project"]; self.st = R.ResearchStore(self.d.root)
        self.srv = DeltaServer(str(self.root / "research/ledger"), str(self.root / "out"), port=0, desk_dir=str(self.root / "desk"))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start(); self.port = self.srv.server_address[1]

    def tearDown(self):
        self.srv.shutdown(); self.srv.server_close(); self.tmp.cleanup()

    def get(self, path, q):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=120)
        c.request("GET", path + "?" + urllib.parse.urlencode(q), headers={"Host": "127.0.0.1"}); r = c.getresponse(); raw = r.read().decode("utf-8", "replace")
        self.assertNotIn("Traceback", raw); self.assertNotIn(self.tmp.name, raw)
        return r.status, raw

    def context_links(self, raw):
        return [_html.unescape(h) for h in re.findall(r'href="(/thesis/context\?[^"]*)"', raw)]

    def assert_links_open(self, raw):
        for href in self.context_links(raw):
            p, _, qs = href.partition("?")
            s, _ = self.get(p, dict(urllib.parse.parse_qsl(qs)))
            self.assertEqual(s, 200, f"a link on the page answers {s}: {href}")

    def placeholder_assocs(self):
        return [r_ for r_ in self.st.current("CITATION_CONTEXT") if (r_["body"].get("question") or {}).get("tid") == PLACEHOLDER and r_["body"]["citation"]["sha256"] == self.s0]

    def test_source_page_cited_by(self):
        self.assertTrue(self.placeholder_assocs(), "fixture: practice associations without a question pin S0")
        for lang, said in (("en", "not attached to a saved question"), ("fr", "rattachée à aucune question enregistrée")):
            s, raw = self.get("/source", {"url": "https://fictional.invalid/zzfx/obligations.htm", "sha": self.s0, "lang": lang}); self.assertEqual(s, 200)
            self.assertTrue(re.findall(r'data-cited-by-context="([^"]+)"', raw), "the associations are still listed")
            self.assertNotIn(urllib.parse.quote_plus(PLACEHOLDER), raw, "no link to a question that does not exist")
            self.assertIn(said, _html.unescape(raw))
            self.assert_links_open(raw)

    def test_cell_page_saved_associations(self):
        a = self.placeholder_assocs()[0]; loc = a["body"]["locator"]
        for lang, said in (("en", "not attached to a saved question"), ("fr", "rattachée à aucune question enregistrée")):
            s, raw = self.get("/project/cite", {"pid": self.pid, "sha": self.s0, "t": loc["table"], "r": loc["row"], "c": loc["col"], "lang": lang}); self.assertEqual(s, 200)
            self.assertIn(f'data-saved-assoc="{a["id"]}"', raw)
            self.assertNotIn(urllib.parse.quote_plus(PLACEHOLDER), raw)
            self.assertIn(said, _html.unescape(raw))
            self.assert_links_open(raw)

    def test_existing_question_keeps_its_link(self):
        """Positive control: an association whose question is saved is still a working link (EN/FR)."""
        from v9.delta import thesis_view as TV
        recs = [r_ for r_ in TV.store_for(self.d).records()]
        self.assertTrue(recs, "fixture: the F15 seed saves a question")
        q = recs[-1]; a = self.placeholder_assocs()[0]; body = copy.deepcopy(a["body"]); body["question"] = {"tid": q["thesis_id"], "version": q["version"]}
        real = self.st.save("CITATION_CONTEXT", body, name="R03-51 positive control (fictional)")
        for lang in ("en", "fr"):
            s, raw = self.get("/source", {"url": "https://fictional.invalid/zzfx/obligations.htm", "sha": self.s0, "lang": lang})
            links = [h for h in self.context_links(raw) if f"cc={real['id']}" in h]
            self.assertTrue(links, "the association with a saved question is linked")
            self.assert_links_open(raw)


class ControlsFetchWords(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(self.tmp.name) / "p"); self.d = K.Desk(o["desk"])

    def tearDown(self):
        self.tmp.cleanup()

    def test_fetch_status_in_words(self):
        from v9.delta import controls_view as CV
        old = os.environ.get("YUCLAW_OFFLINE")
        try:
            for off, code, en, fr in (("1", "DEFERRED_OFFLINE", "not made: offline mode", "aucune requête : le mode hors ligne"),
                                      ("", "NOT_PERFORMED_BY_RUNTIME", "not made by this program", "aucune requête par ce programme")):
                if off:
                    os.environ["YUCLAW_OFFLINE"] = off
                else:
                    os.environ.pop("YUCLAW_OFFLINE", None)
                for lang, words in (("en", en), ("fr", fr)):
                    h = CV.v_controls(self.d, lang, {}).decode() if isinstance(CV.v_controls(self.d, lang, {}), bytes) else CV.v_controls(self.d, lang, {})
                    t = re.sub(r"(?is)<(details|code)\b.*?</\1>", " ", h); vis = _html.unescape(re.sub(r"<[^>]+>", " ", t))
                    self.assertNotIn(code, vis, f"{lang}: the stored code is not the visible answer")
                    self.assertIn(words, vis.replace(" ", " "))
                    self.assertIn(f'data-fetch-status="{code}"', h, "the code is kept for tools")
        finally:
            if old is None:
                os.environ.pop("YUCLAW_OFFLINE", None)
            else:
                os.environ["YUCLAW_OFFLINE"] = old


if __name__ == "__main__":
    unittest.main()
