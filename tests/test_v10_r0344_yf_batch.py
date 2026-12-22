"""R03-44 yf (order §14 'a failed batch must not leave an unexplained partial update, orphaned checkpoint or permanent lock'; XA-INT-B4,
XA-INT-B8b). Worker check (Claude), not independent. FICTIONAL practice data only; the real web server on a random loopback port.
1. B8b: a batch save killed after its checkpoint CK-1 was written but before the project listed it, then retried from the page with a
   DIFFERENT note, wrote a second checkpoint CK-2 and left CK-1 in the store unattached and unmentioned. The retry now completes the
   stopped attempt with CK-1 (same identity, as the save contract states; the new note is a new revision of CK-1), and while the attempt
   is unfinished the batch page names the unattached checkpoint.
2. B4: a crafted inconsistent selection was refused (409) without the typed code on the page (no data-refusal) and left
   review/.batch.<project>.lock behind. The code is on the refusal line of every refused project write, and an inconsistent or stale
   request is refused before anything (lock file included) is created.
The whole-project atomicity of the issued contract is unchanged: one project revision publishes a batch; nothing new is promised."""
import hashlib
import html as _html
import http.client
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.parse

from v9.delta import batch as BA, desk as K, paycal as PC, practice as PR, research as R, rproject as P
from v9.delta.web import DeltaServer


class _Srv:
    def __init__(self, root):
        self.s = DeltaServer(str(root / "research/ledger"), str(root / "out"), port=0, desk_dir=str(root / "desk"))
        threading.Thread(target=self.s.serve_forever, daemon=True).start(); self.port = self.s.server_address[1]; self.base = f"http://127.0.0.1:{self.port}"

    def close(self):
        self.s.shutdown(); self.s.server_close()

    def _do(self, method, path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        h = {"Host": "127.0.0.1"}
        if body is not None:
            h.update({"Content-Type": "application/x-www-form-urlencoded", "Origin": self.base})
        c.request(method, path, body=body, headers=h); r = c.getresponse(); raw = r.read().decode("utf-8", "replace")
        return r.status, r.getheader("Location"), raw

    def get(self, path, **q):
        return self._do("GET", path + "?" + urllib.parse.urlencode(q))

    def post(self, path, form, lang="en"):
        return self._do("POST", f"{path}?lang={lang}", urllib.parse.urlencode(dict(form, csrf=self.s.csrf)))


def _tree(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(pathlib.Path(root).rglob("*")) if p.is_file()}


class _Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(self.tmp.name) / "w"); self.o = o; self.root = pathlib.Path(o["root"]); self.d = K.Desk(o["desk"])
        self.srv = _Srv(self.root)
        st, loc, _ = self.srv.post("/projects/create", {"name": "Batch crash (fictional)", "question": "q"}); self.pid = re.search(r"pid=([^&]+)", loc).group(1)
        sc = PC.save(self.d, PR.calendar_period_payment()); self.sc = sc
        self.srv.post("/project/member/add", {"pid": self.pid, "kind": "SCHEDULE", "id": sc["id"], "rev": str(sc["revision"]), "label": "cal"})

    def tearDown(self):
        self.srv.close(); self.tmp.cleanup()

    def add(self, item, new, source=True):
        self.srv.post("/project/batch/add", {"pid": self.pid, "target": self.sc["id"], "item": item, "field": "amount", "new": new, "source": self.o["documents"]["zznr_q3.htm"] if source else ""})

    def preview_id(self, **sel):
        _s, _l, raw = self.srv.get("/project/batch", pid=self.pid, lang="en", **sel); return re.search(r'name="preview_id" value="([^"]+)"', raw).group(1)


class CrashedBatchRetry(_Base):
    def _crash(self):
        self.add("receipt", "60"); pv = self.preview_id(); rec = P.get(self.d, self.pid)
        with self.assertRaises(RuntimeError):
            BA.save(self.d, rec, rec["body"]["batch_draft"], ["r1"], pv, note="", fail_after="before_publish")
        return pv

    def test_retry_with_another_note_completes_the_same_checkpoint(self):
        pv = self._crash(); st = R.ResearchStore(self.d.root)
        self.assertEqual(sorted({c["id"] for c in st.records("CHECKPOINT")}), ["CK-1"])
        for lang in ("en", "fr"):                                                                    # the stopped attempt is named while unfinished
            _s, _l, raw = self.srv.get("/project/batch", pid=self.pid, lang=lang)
            self.assertEqual(re.findall(r'data-unattached-checkpoints="([^"]*)"', raw), ["CK-1"])     # cb0937ea: not mentioned
        s1, loc1, _ = self.srv.post("/project/batch/save", {"pid": self.pid, "sel_ids": "r1", "preview_id": pv, "note": "retry note"})
        self.assertEqual(s1, 303)
        attached = [c["id"] for c in P.get(self.d, self.pid)["body"].get("checkpoints") or []]
        self.assertEqual(attached, ["CK-1"])                                                         # cb0937ea: ["CK-2"] and CK-1 orphaned
        self.assertEqual(sorted({c["id"] for c in st.records("CHECKPOINT")}), ["CK-1"])
        self.assertEqual(st.history("CK-1")[-1]["body"]["note"], "retry note")
        bts = st.records("BATCH"); self.assertEqual(len({b["id"] for b in bts}), 1)
        self.assertTrue(bts[-1]["body"]["published"] and bts[-1]["body"].get("completed_on_retry"))
        _s, _l, cps = self.srv.get("/project/checkpoints", pid=self.pid, lang="en"); self.assertEqual(sorted(set(re.findall(r"ck=(CK-\d+)", _html.unescape(cps)))), ["CK-1"])
        n = len(st.records()); s2, loc2, _ = self.srv.post("/project/batch/save", {"pid": self.pid, "sel_ids": "r1", "preview_id": pv, "note": "retry note"})
        self.assertEqual((s2, loc2, len(st.records())), (303, loc1, n))                             # a second retry adds nothing
        _s, _l, raw = self.srv.get("/project/batch", pid=self.pid, lang="en"); self.assertNotIn("data-unattached-checkpoints", raw); self.assertNotIn('class="una" role="alert"', raw)

    def test_retry_with_the_same_note_still_one_checkpoint(self):
        pv = self._crash(); self.srv.post("/project/batch/save", {"pid": self.pid, "sel_ids": "r1", "preview_id": pv, "note": ""})
        st = R.ResearchStore(self.d.root)
        self.assertEqual(([c["id"] for c in P.get(self.d, self.pid)["body"]["checkpoints"]], sorted({c["id"] for c in st.records("CHECKPOINT")})), (["CK-1"], ["CK-1"]))

    def test_project_changed_after_the_crash_is_refused_and_stays_explained(self):
        pv = self._crash(); P.revise(self.d, P.get(self.d, self.pid), dict(P.get(self.d, self.pid)["body"], notes="changed after the crash"))
        before = _tree(self.root)
        st_, _l, raw = self.srv.post("/project/batch/save", {"pid": self.pid, "sel_ids": "r1", "preview_id": pv, "note": "x"})
        self.assertEqual((st_, re.findall(r'data-refusal="([^"]*)"', raw)), (409, ["PREVIEW_STALE"])); self.assertEqual(_tree(self.root), before)
        _s, _l, raw = self.srv.get("/project/batch", pid=self.pid, lang="fr")
        self.assertEqual(re.findall(r'data-unattached-checkpoints="([^"]*)"', raw), ["CK-1"])


class InconsistentSelection(_Base):
    def test_refused_with_its_code_and_nothing_created(self):
        self.add("receipt", "60"); self.add("receipt", "60"); self.add("receipt", "-5"); self.add("receipt", "61", source=False)
        pv = self.preview_id(mr="r1"); before = _tree(self.root)                                        # a crafted request: a valid preview, a wider selection
        for lang, says in (("en", "Nothing was saved"), ("fr", "Rien n’a été enregistré")):
            st_, _l, raw = self.srv.post("/project/batch/save", {"pid": self.pid, "sel_ids": "r1,r2,r3,r4", "preview_id": pv, "note": ""}, lang=lang)
            self.assertEqual(st_, 409)
            self.assertEqual(re.findall(r'data-refusal="([^"]*)"', raw), ["BATCH_INCONSISTENT"])     # cb0937ea: []
            self.assertIn(says, _html.unescape(raw)); self.assertNotIn("Traceback", raw)
            self.assertEqual(_tree(self.root), before)                                             # cb0937ea: review/.batch.PJ-1.lock added

    def test_other_project_refusals_carry_their_code(self):
        st_, _l, raw = self.srv.post("/project/member/add", {"pid": self.pid, "kind": "SCHEDULE", "id": self.sc["id"], "rev": str(self.sc["revision"]), "label": "cal"})
        self.assertEqual((st_, re.findall(r'data-refusal="([^"]*)"', raw)), (409, ["PROJECT_MEMBER_DUPLICATE"]))


if __name__ == "__main__":
    unittest.main()
