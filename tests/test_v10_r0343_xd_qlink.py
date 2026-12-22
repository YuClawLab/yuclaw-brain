"""R03-43 worker xd (order §08 item 1, A04/A05): R0343-XD-QLINK-01, a disconnected step between working functions.

Before: the project page's step "2. Question" said "nothing saved yet" and offered no link; /question/save dropped the project,
so a question asked for a project could only be attached by copying its id into "Add a reference". Now the step links to the
question form, the form keeps the project through the company picker, preview and save, and the saved draft is added to the
project as an ordinary QUESTION member (the existing format). An unknown project is refused before anything is saved.
Practice workspace only (fictional company ZZNR)."""
import html as _html
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

from v9.delta import desk as K, practice as PR, rproject as P, thesis_view as TV
from v9.delta.web import DeltaServer

BASE = {"company": "ZZNR", "cutoff": "2026-12-31T23:59:59Z", "base": "ZZNR-T1.v1", "tpl": "FLOOR", "from": "2027", "through": "2027", "op": ">=", "thr": "10", "name": "ZZNR floor 10"}


class _NR(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


class QuestionFromProject(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(cls.tmp.name) / "p"); cls.desk = K.Desk(o["desk"])
        cls.srv = DeltaServer(pathlib.Path(o["workspace"]), pathlib.Path(o["out"]), port=0, desk_dir=pathlib.Path(o["desk"]))
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start(); cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        cls.op = urllib.request.build_opener(_NR)
        cls.pid = P.create(cls.desk, name="ZZNR practice", question="floor?")["id"]
        cls.case = TV.store_for(cls.desk).get("ZZNR-T1", 1)["spec"]["case"]["digest"]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def _req(self, path, data=None):
        try:
            with self.op.open(urllib.request.Request(self.base + path, data=urllib.parse.urlencode(data).encode() if data is not None else None), timeout=60) as r:
                return r.status, r.read().decode(), dict(r.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode(), dict(e.headers)

    def _preview(self, **extra):
        st, h, _ = self._req("/question?" + urllib.parse.urlencode(dict(BASE, case=self.case, lang="en", **extra)))
        self.assertEqual(st, 200)
        m = re.search(r'(?s)<form method="post" action="/question/save[^"]*">(.*?)</form>', h); self.assertIsNotNone(m)
        return {k: _html.unescape(v) for k, v in re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)"', m.group(1))}

    def test_step_links_and_save_attaches(self):
        st, h, _ = self._req(f"/project?pid={self.pid}&lang=fr")
        self.assertIn(f'href="/question?pid={self.pid}&amp;back=%2Fproject%3Fpid%3D{self.pid}&amp;lang=fr">Poser une question</a>', h)
        st, h, _ = self._req(f"/question?pid={self.pid}&lang=en")
        self.assertIn(f'/question?company=ZZNR&amp;pid={self.pid}', h)
        hv = self._preview(pid=self.pid); self.assertEqual(hv.get("pid"), self.pid)
        st, _, hd = self._req("/question/save?lang=en", hv); self.assertEqual(st, 303)
        tid = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(hd["Location"]).query))["tid"]
        mem = [m for m in P.get(self.desk, self.pid)["body"]["members"] if m["kind"] == "QUESTION"]
        self.assertEqual([(m["id"], m["rev"]) for m in mem], [(tid, 1)])
        st, h, _ = self._req(f"/project?pid={self.pid}&lang=en"); self.assertIn(f"{tid} v1: holds", h)

    def test_unknown_project_refused_before_saving(self):
        hv = self._preview(pid="PJ-404"); n = len(TV.store_for(self.desk).ids())
        st, h, _ = self._req("/question/save?lang=en", hv); self.assertEqual(st, 409)
        self.assertEqual(len(TV.store_for(self.desk).ids()), n)

    def test_without_project_unchanged(self):
        hv = self._preview(); self.assertNotIn("pid", hv)
        before = P.get(self.desk, self.pid)["revision"]
        st, _, _ = self._req("/question/save?lang=en", hv); self.assertEqual(st, 303)
        self.assertEqual(P.get(self.desk, self.pid)["revision"], before)


if __name__ == "__main__":
    unittest.main()
