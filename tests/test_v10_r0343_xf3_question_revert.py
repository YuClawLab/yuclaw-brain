"""R03-43 xf3 (IR43-S3-02): a question revised from its project and then reverted to an earlier content is saved as a new version and linked,
like the same revert without the project; a resend of the form that saved the latest version still saves nothing.

Expected outcomes were written first (evidence_r0343_*/xf3/EXPECTED_XF3.json). FICTIONAL practice workspace (ZZNR). Worker check (Claude).
Fails on 36ad8d6f: the revert opened v1 and saved nothing (latest stayed v2)."""
import pathlib
import tempfile
import unittest
import urllib.parse

from v9.delta import desk as K, practice as PR, question_view as QV, rproject as P, thesis_view as TV
from v9.delta.contracts import DeltaRefusal


def _v(loc):
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(loc).query); return q["tid"][0], int(q["v"][0])


class QuestionRevertFromProject(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.d = K.Desk(PR.init(pathlib.Path(self.tmp.name) / "p")["desk"])
        self.pid = P.create(self.d, name="ZZNR practice (fictional)", question="floor?")["id"]
        case = TV.store_for(self.d).get("ZZNR-T1", 1)["spec"]["case"]["digest"]
        self.base = {"company": "ZZNR", "cutoff": "2026-12-31T23:59:59Z", "base": "ZZNR-T1.v1", "tpl": "FLOOR", "from": "2027", "through": "2027", "op": ">=",
                     "thr": "10", "name": "ZZNR floor", "case": case, "pid": self.pid}
        self.st = TV.store_for(self.d)

    def tearDown(self):
        self.tmp.cleanup()

    def members(self):
        return [(m["id"], m.get("rev")) for m in P.get(self.d, self.pid)["body"]["members"] if m["kind"] == "QUESTION"]

    def ask_and_revise(self):
        tid, v1 = _v(QV.save_post(self.d, dict(self.base))); self.assertEqual(v1, 1)
        self.assertEqual(_v(QV.save_post(self.d, dict(self.base, thr="12", tid=tid, v="1"))), (tid, 2))
        self.assertEqual(self.members(), [(tid, 1), (tid, 2)])
        return tid

    def test_reviewer_case_revert_saves_a_new_version_and_links_it(self):
        tid = self.ask_and_revise()
        loc = QV.save_post(self.d, dict(self.base, thr="10", tid=tid, v="2"))
        self.assertEqual(_v(loc), (tid, 3)); cur = self.st.get(tid); self.assertEqual(cur["version"], 3)
        self.assertEqual(TV.store_for(self.d).get(tid, 3)["spec"], cur["spec"]); self.assertEqual(self.st.get(tid, 1)["spec"].get("threshold"), cur["spec"].get("threshold"))
        self.assertEqual(self.members(), [(tid, 1), (tid, 2), (tid, 3)])
        self.assertEqual(_v(QV.save_post(self.d, dict(self.base, thr="10", tid=tid, v="2"))), (tid, 3))      # resend of that form: nothing new
        self.assertEqual(self.st.get(tid)["version"], 3); self.assertEqual(self.members(), [(tid, 1), (tid, 2), (tid, 3)])

    def test_same_result_as_without_the_project(self):
        tid = self.ask_and_revise(); noproj = {k: v for k, v in self.base.items() if k != "pid"}
        a = self.st.get(tid, 1)["spec"]
        self.assertEqual(_v(QV.save_post(self.d, dict(self.base, thr="10", tid=tid, v="2"))), (tid, 3))
        self.assertEqual(self.st.get(tid, 3)["spec"].get("threshold"), a.get("threshold"))
        self.assertEqual(_v(QV.save_post(self.d, dict(noproj, thr="12", tid=tid, v="3"))), (tid, 4))         # the control path is unchanged

    def test_a_stale_form_with_older_content_is_refused_like_without_the_project(self):
        tid = self.ask_and_revise()
        QV.save_post(self.d, dict(self.base, thr="10", tid=tid, v="2"))                                     # latest is now v3 (10)
        for form in (dict(self.base, thr="12", tid=tid, v="1"), {k: v for k, v in dict(self.base, thr="12", tid=tid, v="1").items() if k != "pid"}):
            with self.assertRaises(DeltaRefusal) as cm:
                QV.save_post(self.d, form)
            self.assertEqual(cm.exception.code, "QUESTION_STALE")
        self.assertEqual(self.st.get(tid)["version"], 3); self.assertEqual(self.members(), [(tid, 1), (tid, 2), (tid, 3)])

    def test_a_new_question_form_equal_to_an_older_version_is_a_new_question(self):
        tid = self.ask_and_revise()                                                                         # latest v2 = 12; v1 = 10 listed
        t2, v = _v(QV.save_post(self.d, dict(self.base)))                                     # the very first form again
        self.assertNotEqual(t2, tid); self.assertEqual(v, 1); self.assertIn((t2, 1), self.members())


if __name__ == "__main__":
    unittest.main()
