"""R03-44 yf — order §14 customer journey, end to end through the real web server, in English and French. Worker check (Claude), not
independent. FICTIONAL practice seed (practice.seed_f15: S0 supports plan FP-1 through associations; S1 is the authorized revision at the
same address). Expected outcomes: evidence yf/EXPECTED/EXPECTED_JOURNEY14.md (written before this test ran).
Steps: original plan -> supporting document (and back to who cites it) -> revision on file -> detection on the revisions page -> every
affected saved record listed (nested) -> impact preview (writes nothing) -> field-by-field review -> revised drafts saved -> compare with
the original -> reopen the original. A change rejected at an earlier cutoff writes nothing. (Failed batch: test_v10_r0344_yf_batch.py.)"""
import html as _html
import http.client
import os
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.parse

from v9.delta import desk as K, fplan as F, practice as PR, research as R, srcrev as SR
from v9.delta.web import DeltaServer


def tree(root):
    out = {}
    for dp, dns, fns in os.walk(root):
        for n in dns + fns:
            p = pathlib.Path(dp) / n; s = p.stat(); out[str(p)] = (s.st_size, s.st_mtime_ns)
    return out


class Journey(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(self.tmp.name) / "p"); self.root = pathlib.Path(o["root"]); self.d = K.Desk(o["desk"])
        self.f = PR.seed_f15(self.d, self.root); self.s0, self.s1 = self.f["documents"]["s0"], self.f["documents"]["s1"]; self.pid = self.f["project"]; self.st = R.ResearchStore(self.d.root)
        self.srv = DeltaServer(str(self.root / "research/ledger"), str(self.root / "out"), port=0, desk_dir=str(self.root / "desk"))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start(); self.port = self.srv.server_address[1]

    def tearDown(self):
        self.srv.shutdown(); self.srv.server_close(); self.tmp.cleanup()

    def req(self, method, path, q=None, form=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=120); qs = urllib.parse.urlencode(q or {}, doseq=True)
        h = {"Host": "127.0.0.1"}; body = None
        if form is not None:
            body = urllib.parse.urlencode(dict(form, csrf=self.srv.csrf)); h.update({"Content-Type": "application/x-www-form-urlencoded", "Origin": f"http://127.0.0.1:{self.port}"})
        c.request(method, path + ("?" + qs if qs else ""), body=body, headers=h); r = c.getresponse(); raw = r.read().decode("utf-8", "replace")
        self.assertNotIn("Traceback", raw); self.assertNotIn(self.tmp.name, raw)
        return r.status, r.getheader("Location"), raw

    def test_journey_en_fr(self):
        p1 = self.f["P1"]; orig = F.run(F.plan_body(self.st.get(p1, 1)))["result_digest"]
        for lang in ("en", "fr"):
            s, _l, raw = self.req("GET", "/project/funding", {"pid": self.pid, "plan": p1, "lang": lang}); self.assertEqual(s, 200)               # 1 original plan
            self.assertIn(f'lang="{lang}"', raw[:300])
            s, _l, raw = self.req("GET", "/source", {"url": "https://fictional.invalid/zzfx/obligations.htm", "sha": self.s0, "lang": lang}); self.assertEqual(s, 200)   # 2 document
            self.assertTrue(re.findall(r'data-cited-by-context="([^"]+)"', raw), "the document page leads back to the associations citing it")
            s, _l, raw = self.req("GET", "/project/revisions", {"pid": self.pid, "lang": lang}); self.assertEqual(s, 200)                         # 4 detection
            self.assertIn(f"doc_new={self.s1}", _html.unescape(raw))
        before = tree(self.root)
        for lang in ("en", "fr"):                                                                                                                 # 5-7 preview
            s, _l, raw = self.req("GET", "/project/revisions", {"pid": self.pid, "mode": "doc", "doc_old": self.s0, "doc_new": self.s1, "go": "1", "lang": lang})
            self.assertEqual(s, 200); self.assertIn('data-preview="1"', raw); self.assertIn('action="/project/revisions/save', raw)
        self.assertEqual(tree(self.root), before)                                                                                                 # the preview wrote nothing
        pv = SR.preview_document(self.d, self.s0, self.s1, project=self.pid)
        disp = {x["key"].split("@")[0]: x["disposition"] for x in pv["partition"]}
        for k in ("C1", "C2", "P1", "P2", "B1"):                                                                                                   # nested: association -> plan -> note
            self.assertEqual(disp[self.f[k]], "CHILD_CREATED")
        self.assertEqual(disp[self.f["P9"]], "OUT_OF_PROJECT"); self.assertEqual(disp[self.f["H1"]], "UNKNOWN_IMPACT")                            # never silently dropped
        self.assertTrue(pv["diff"])                                                                                                               # field-by-field review exists
        early = {"pid": self.pid, "mode": "doc", "doc_old": self.s0, "doc_new": self.s1, "cutoff": "2026-11-25",
                 "token": SR.preview_document(self.d, self.s0, self.s1, project=self.pid, cutoff={"date": "2026-11-25", "calendar": "UTC_END_OF_DAY"})["logical_request"]}
        s, _l, raw = self.req("POST", "/project/revisions/save?lang=fr", form=early); self.assertEqual(s, 409); self.assertEqual(tree(self.root), before)   # rejected change
        s, loc, _r = self.req("POST", "/project/revisions/save?lang=en", form={"pid": self.pid, "mode": "doc", "doc_old": self.s0, "doc_new": self.s1, "token": pv["logical_request"]})
        self.assertEqual(s, 303)                                                                                                                  # 8 revised drafts
        prop = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(loc).query))["proposal"]
        children = [c for c in self.st.get(prop)["body"].get("children") or []]; self.assertTrue(children)
        child_plan = next(c for c in children if c["id"].startswith("FP-"))                                                                     # a new plan draft
        self.assertEqual(F.run(F.plan_body(self.st.get(p1, 1)))["result_digest"], orig)                                                           # originals intact
        for lang in ("en", "fr"):
            s, _l, raw = self.req("GET", "/project/funding/compare", {"pid": self.pid, "pl": [f"{p1}@1", f'{child_plan["id"]}@{child_plan["revision"]}'], "lang": lang})
            self.assertEqual(s, 200); self.assertIn(p1, raw); self.assertIn(child_plan["id"], raw)                                                # 9 compare
            s, _l, raw = self.req("GET", "/project/funding", {"pid": self.pid, "plan": p1, "rev": "1", "lang": lang}); self.assertEqual(s, 200)    # 10 reopen original
            s, _l, raw = self.req("GET", "/project/revisions", {"pid": self.pid, "proposal": prop, "lang": lang}); self.assertEqual(s, 200)


if __name__ == "__main__":
    unittest.main()
