"""R03-43 xf2 (IR43-S2-03): the question-save form posted twice from a project (double click, browser resend) has one effect.

Expected outcomes were written first (evidence_r0343_*/xf2/EXPECTED/EXPECTED_XF2.json). FICTIONAL practice workspace (ZZNR); served over
HTTP on a random port. Worker check (Claude)."""
import html as H
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

from v9.delta import desk as K, practice as PR, rproject as P, thesis_view as TV

BASE = {"company": "ZZNR", "cutoff": "2026-12-31T23:59:59Z", "base": "ZZNR-T1.v1", "tpl": "FLOOR", "from": "2027", "through": "2027", "op": ">=", "thr": "10", "name": "ZZNR floor 10"}


def _target(loc):
    """R03-48 wj (R0348-WJ-QSAVE-01): the redirect now also says whether this post saved (saved=1) or found the draft saved earlier
    (saved=same); the page it opens (question, version, project) must be the same."""
    q = urllib.parse.parse_qsl(urllib.parse.urlsplit(loc).query)
    return urllib.parse.urlsplit(loc).path, sorted((k, v) for k, v in q if k != "saved"), dict(q).get("saved")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


class QuestionResend(unittest.TestCase):
    def setUp(self):
        from v9.delta.web import DeltaServer
        self.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(self.tmp.name) / "p"); self.d = K.Desk(o["desk"])
        self.srv = DeltaServer(pathlib.Path(o["workspace"]), pathlib.Path(o["out"]), port=0, desk_dir=pathlib.Path(o["desk"]))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"; self.op = urllib.request.build_opener(_NoRedirect, urllib.request.ProxyHandler({}))
        self.pid = P.create(self.d, name="ZZNR practice (fictional)", question="floor?")["id"]
        self.case = TV.store_for(self.d).get("ZZNR-T1", 1)["spec"]["case"]["digest"]

    def tearDown(self):
        self.srv.shutdown(); self.srv.server_close(); self.tmp.cleanup()

    def req(self, path, data=None):
        try:
            with self.op.open(urllib.request.Request(self.base + path, data=urllib.parse.urlencode(data).encode() if data is not None else None), timeout=120) as r:
                return r.status, r.read().decode(), dict(r.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode(), dict(e.headers)

    def form(self, **q):
        st, h, _ = self.req("/question?" + urllib.parse.urlencode(dict(BASE, case=self.case, lang="en", pid=self.pid, **q))); self.assertEqual(st, 200)
        m = re.search(r'(?s)<form method="post" action="/question/save[^"]*">(.*?)</form>', h)
        return {k: H.unescape(v) for k, v in re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)"', m.group(1))}

    def members(self):
        return [(x["id"], x["rev"]) for x in P.get(self.d, self.pid)["body"]["members"] if x["kind"] == "QUESTION"]

    def test_the_same_form_posted_twice_saves_and_links_once(self):
        ids0 = set(TV.store_for(self.d).ids()); hv = self.form()
        for lang in ("en", "fr"):
            r1 = self.req(f"/question/save?lang={lang}", hv); r2 = self.req(f"/question/save?lang={lang}", hv)
            self.assertEqual((r1[0], r2[0]), (303, 303)); self.assertEqual(_target(r1[2]["Location"])[:2], _target(r2[2]["Location"])[:2]); self.assertIn("tid=Q-ZZNR-1&v=1", r2[2]["Location"])
            self.assertEqual((_target(r1[2]["Location"])[2], _target(r2[2]["Location"])[2]), ("1" if lang == "en" else "same", "same"))
        self.assertEqual(sorted(set(TV.store_for(self.d).ids()) - ids0), ["Q-ZZNR-1"])
        self.assertEqual(self.members(), [("Q-ZZNR-1", 1)]); self.assertEqual(P.get(self.d, self.pid)["revision"], 2)
        st, h, _ = self.req("/thesis?company=ZZNR&tid=Q-ZZNR-1&v=1&lang=fr"); self.assertEqual(st, 200)

    def test_a_different_question_is_still_saved_and_linked(self):
        self.req("/question/save?lang=en", self.form()); hv = self.form(thr="20", name="ZZNR floor 20")
        r = self.req("/question/save?lang=en", hv); self.assertEqual(r[0], 303); self.assertIn("tid=Q-ZZNR-2", r[2]["Location"])
        self.assertEqual(self.members(), [("Q-ZZNR-1", 1), ("Q-ZZNR-2", 1)])

    def test_a_revision_posted_twice_makes_one_version(self):
        self.req("/question/save?lang=en", self.form())
        hv = self.form(tid="Q-ZZNR-1", v="1", thr="12", name="ZZNR floor 12")
        r1 = self.req("/question/save?lang=en", hv); r2 = self.req("/question/save?lang=en", hv)
        self.assertEqual((r1[0], r2[0]), (303, 303)); self.assertIn("tid=Q-ZZNR-1&v=2", r1[2]["Location"]); self.assertEqual(_target(r1[2]["Location"])[:2], _target(r2[2]["Location"])[:2])
        self.assertEqual((_target(r1[2]["Location"])[2], _target(r2[2]["Location"])[2]), ("1", "same"))
        self.assertEqual(TV.store_for(self.d).get("Q-ZZNR-1")["version"], 2); self.assertEqual(self.members(), [("Q-ZZNR-1", 1), ("Q-ZZNR-1", 2)])


if __name__ == "__main__":
    unittest.main()
