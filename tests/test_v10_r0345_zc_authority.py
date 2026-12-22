"""R03-45 zc (order §07 A15.05): one confirmation = one effect, through the served routes of a FICTIONAL practice workspace. Covered here
(the rest is in tests/test_v10_r0344_ya_behaviour.py B05/B06: expired, altered, other-instance, revised-after-preview, sequential repeat):
parallel duplicate confirmations, a failed save and its retry, a stale tab (a form from another server instance), cancel, evidence that
changed after the preview of a funding save, parallel duplicate saves, an amount that is not the cited value, and a private-marker scan of
the server log, error responses, redirect URLs and exports. Expected values: evidence_r0345_*/zc/expected/EXPECTED_ZC.json (A15.05),
written before the implementation. Worker check (Claude), not independent."""
import contextlib
import io
import json
import pathlib
import re
import tempfile
import threading
import unittest
import zipfile
from unittest import mock

try:
    import r0344_ya_helpers as H
except ImportError:
    from tests import r0344_ya_helpers as H

from v9.delta import citectx as CX, content_review as CR, desk as K, fplan as F, funding_view as FV, practice as PR, research as R, rproject as P, srcindex as SI

MARK = "zcPRIVMARK7f3q"
CANARY = "7319421"
pair = lambda en, fr: {"en": en, "fr": fr}  # noqa: E731


def item(key):
    return {"key": key, "content_kind": "BRIEF", "entity": "ZZNR", "title": pair(f"Fictional text {key}", f"Texte fictif {key}"), "fictional": True,
            "texts": {"en": {"current": "Cash was 80 at 2026-09-30.", "proposed": "Cash was 80 at 2026-09-30."}, "fr": {"current": "La trésorerie était de 80 au 2026-09-30.", "proposed": "La trésorerie était de 80 au 2026-09-30."}},
            "sources": [], "scope": pair("One sentence (fictional).", "Une phrase (fictive)."), "assumptions": [], "unresolved": []}


class Base(unittest.TestCase):
    F15 = False

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = pathlib.Path(self.tmp.name); self.ws = self.root / f"w-{MARK}"
        self.o = PR.init(self.ws, f15_whole_units=self.F15); self.d = K.Desk(self.o["desk"])
        self.stack = contextlib.ExitStack(); self.calls = self.stack.enter_context(H.provider_calls()); self.outbound = self.stack.enter_context(H.no_outbound())
        self.prepare(); self.s = H.Served(self.o["workspace"], self.o["out"], self.o["desk"])

    def prepare(self):
        self.pid = P.create(self.d, name="Authority checks (FICTIONAL)", question="Which fictional texts are ready?")["id"]

    def tearDown(self):
        try:
            self.s.close(); self.assertEqual(self.calls, []); self.assertEqual(self.outbound, [])
        finally:
            self.stack.close(); self.tmp.cleanup()

    def post(self, path, data, lang="en", srv=None):
        return (srv or self.s).req(path, data, lang=lang)

    def decisions(self):
        return len(CR.decisions(self.d))

    def preview(self, rid, srv=None, lang="en"):
        st, h, _ = self.post("/project/content/decide", {"item": rid, "rev": "1", "decision": "REJECT", "note": "fictional"}, lang, srv); self.assertEqual(st, 200)
        return re.search(r'name="op" value="([^"]+)"', h).group(1), h


class OneConfirmationOneEffect(Base):
    def test_parallel_duplicate_confirmations_record_one_decision(self):
        r = CR.save(self.d, item("PAR"), project=self.pid); op, _ = self.preview(r["id"]); res = []
        ts = [threading.Thread(target=lambda: res.append(self.post("/project/content/confirm", {"op": op})[0])) for _ in range(8)]
        [t.start() for t in ts]; [t.join(60) for t in ts]
        self.assertEqual(sorted(res), [200] * 8); self.assertEqual(self.decisions(), 1)                                   # A15.05 duplicate_parallel_confirm
        self.assertEqual(len(CR._journal(self.d).read_text().splitlines()), 1)

    def test_failed_save_writes_nothing_and_the_retry_records_once(self):
        r = CR.save(self.d, item("FAIL"), project=self.pid); op, _ = self.preview(r["id"]); before = H.tree(self.ws)
        from v9.delta import jsonl_tail as JT
        err = io.StringIO()
        with mock.patch.object(JT, "seal", side_effect=OSError(28, f"No space left on device: {self.ws}")), contextlib.redirect_stderr(err):
            st, h, _ = self.post("/project/content/confirm", {"op": op})
        self.assertGreaterEqual(st, 400); self.assertEqual(self.decisions(), 0)                                           # A15.05 failed_save: 0
        self.assertNotIn(MARK, h); self.assertNotIn("Traceback", h); self.assertNotIn(MARK, err.getvalue())
        self.assertEqual([p for p in H.changed(before, H.tree(self.ws)) if not p.endswith(".content_decisions.lock")], [])
        st, h, _ = self.post("/project/content/confirm", {"op": op}); self.assertEqual(st, 200); self.assertEqual(self.decisions(), 1)    # retry: 1
        st, h, _ = self.post("/project/content/confirm", {"op": op}); self.assertEqual(self.decisions(), 1)

    def test_stale_tab_from_another_server_instance(self):
        r = CR.save(self.d, item("TAB"), project=self.pid); op, _ = self.preview(r["id"])
        other = H.Served(self.o["workspace"], self.o["out"], self.o["desk"])
        try:
            st, h, _ = self.post("/project/content/confirm", {"op": op, "csrf": other.csrf})                         # the old tab's form token
            self.assertEqual(st, 403); self.assertEqual(self.decisions(), 0)                                          # A15.05 stale_tab: 403, 0
        finally:
            other.close()

    def test_cancel_writes_nothing(self):
        r = CR.save(self.d, item("CAN"), project=self.pid); before = H.tree(self.ws)
        for lang in ("en", "fr"):
            op, h = self.preview(r["id"], lang=lang)
            m = re.search(r'<a href="(/project/content\?[^"]+)">', h); self.assertTrue(m, lang)
            import html as _h
            st, _b, _ = self.s.req(_h.unescape(m.group(1))); self.assertEqual(st, 200)
        self.assertEqual(H.changed(before, H.tree(self.ws)), []); self.assertEqual(self.decisions(), 0)                  # A15.05 cancel: 0 writes


class F15(Base):
    F15 = True

    def prepare(self):
        f = PR.seed_f15(self.d, self.o["root"], with_question=True, whole_units=True); self.f = f; self.Q = f["Q"]; self.pid = f["project"]; cc = {}
        for k in ("due", "fee"):
            p = CX.propose(self.d, self.Q["question"]["tid"], 1, self.Q["facts"][k]); cc[k] = CX.save(self.d, CX.draft(p, {"currency": "USD"}, use_source_mapping=False), project=self.pid)
        self.cc = cc
        plan = FV.bind_contexts(self.d, FV.plan_from_form(self.form(fee=False), "en")); self.pq = F.save(self.d, plan, F.preview(plan)["token"], project=self.pid)
        idx = SI.load(self.d.root); self.src = pathlib.Path(self.o["root"]) / idx["documents"][f["documents"]["s0"]]["paths"][0]; self.orig = self.src.read_bytes()

    def form(self, fee=True, fee_amount="4", opening="30", label="PQ"):
        q = {"pid": [self.pid], "fp_label": [label], "fp_unit": ["USD"], "fp_entity": ["ZZ Fixture Co"], "fp_share_unit": ["shares"], "fp_opening_shares": ["1000"], "fp_asof": ["2027-01-01"],
             "fp_horizon": ["2027-02-28"], "fp_next_none": ["1"], "fp_pl_1_key": ["ops"], "fp_pl_1_amount": [opening], "fp_pl_1_uses": ["ANY"]}
        rows = (("DUE", "30", "due"),) + ((("FEE", fee_amount, "fee"),) if fee else ())
        for n, (oid, amt, k) in enumerate(rows, 1):
            q |= {f"fp_ob_{n}_id": [oid], f"fp_ob_{n}_date": ["2027-01-03"], f"fp_ob_{n}_amount": [amt], f"fp_ob_{n}_use": ["debt"], f"fp_ob_{n}_ctx": [f'{self.cc[k]["id"]}@1'], f"fp_ob_{n}_ctxsrc": ["1"]}
        return q

    def save_form(self, fee_amount="4"):
        """The edit form of PQ v1 with the cited FEE added, previewed through the route; returns the save form's fields."""
        flat = {k: v[0] for k, v in self.form(fee_amount=fee_amount).items()}
        st, h, _ = self.s.req("/project/funding/preview", dict(flat, plan=self.pq["id"], rev="1"), lang="en")
        m = re.search(r'(?s)<form method="post" action="/project/funding/save[^"]*">(.*?)</form>', h)
        return st, h, (dict(re.findall(r'name="([^"]+)" value="([^"]*)"', m.group(1))) if m else None)

    def revisions(self):
        return [r["revision"] for r in R.ResearchStore(self.d.root).history(self.pq["id"])]


class FundingSave(F15):
    def test_amount_that_is_not_the_cited_value_is_refused(self):
        before = H.tree(self.ws)
        for amt in ("0.000004", "4000000", "5"):
            st, h, f = self.save_form(fee_amount=amt); self.assertIsNone(f, amt)                                         # no save form is offered
            self.assertIn(f"FEE: the amount {amt} is not the cited value 4", H.text(h))                                  # nothing converted or rescaled
        self.assertEqual(H.changed(before, H.tree(self.ws)), [])

    def test_changed_evidence_after_preview_refuses_the_save(self):
        st, h, f = self.save_form(); self.assertEqual(st, 200); self.assertTrue(f)
        before = H.tree(self.ws); self.src.write_bytes(self.orig.replace(b"Service fee</td><td>4", b"Service fee</td><td>5")); self.assertNotEqual(self.src.read_bytes(), self.orig)
        import html as _h
        st, h, hd = self.post("/project/funding/save", {k: _h.unescape(v) for k, v in f.items() if k != "csrf"})
        self.assertNotIn(st, (302, 303), "a save previewed against other document bytes was recorded"); self.assertEqual(self.revisions(), [1])
        self.assertEqual([p for p in H.changed(before, H.tree(self.ws)) if not p.endswith(".lock")], [str(self.src.relative_to(self.ws))])

    def test_parallel_duplicate_saves_make_one_revision_and_a_failed_save_can_be_retried(self):
        st, h, f = self.save_form(); import html as _h
        data = {k: _h.unescape(v) for k, v in f.items() if k != "csrf"}
        real = R.ResearchStore.save; n = {"c": 0}

        def once(self_, *a, **k):
            n["c"] += 1
            if n["c"] == 1:
                raise OSError(5, f"I/O error under {self_.root}")
            return real(self_, *a, **k)
        err = io.StringIO()
        with mock.patch.object(R.ResearchStore, "save", once), contextlib.redirect_stderr(err):
            st, h, hd = self.post("/project/funding/save", data)
        self.assertGreaterEqual(st, 400); self.assertEqual(self.revisions(), [1]); self.assertNotIn(MARK, h + err.getvalue())   # failed: nothing saved
        res = []
        ts = [threading.Thread(target=lambda: res.append(self.post("/project/funding/save", data)[:3:2])) for _ in range(6)]
        [t.start() for t in ts]; [t.join(60) for t in ts]
        self.assertTrue(all(s_ in (302, 303) for s_, _ in res), res); self.assertEqual(self.revisions(), [1, 2])               # retry + 5 duplicates: one new revision
        self.assertEqual(len({hd_.get("Location") for _, hd_ in res}), 1)


class PrivateMarkers(F15):
    """Private marker (part of the workspace's absolute path) and a stored private amount: never in the server log, an error response or a
    redirect URL; never the local path in an export. The user's own amounts and labels in their own exports are expected."""

    def test_logs_errors_urls_and_exports(self):
        plan = FV.bind_contexts(self.d, FV.plan_from_form(self.form(fee=False, opening=CANARY, label="Canary plan (fictional)"), "en")); pc = F.save(self.d, plan, F.preview(plan)["token"], project=self.pid)
        r = CR.save(self.d, item("MARK"), project=self.pid); err = io.StringIO(); bad = []
        canary = re.compile(r"7\D{0,2}319\D{0,2}421")
        with contextlib.redirect_stderr(err):
            for lang in ("en", "fr"):
                reqs = [("GET", "/project/funding", {"pid": self.pid, "plan": "NOPE"}), ("GET", "/project/funding", {"pid": self.pid, "plan": pc["id"], "rev": "999"}),
                        ("GET", "/project", {"pid": "missing"}), ("GET", "/source", {"sha256": "0" * 64}), ("GET", "/files/../../etc/passwd", {}),
                        ("POST", "/project/content/confirm", {"op": "act-forged"}), ("POST", "/project/funding/save", {"pid": self.pid, "plan": pc["id"], "token": "stale"}),
                        ("POST", "/project/content/decide", {"item": r["id"], "rev": "7", "decision": "ACCEPT", "note": ""}), ("POST", "/project/funding/save", {"pid": self.pid, "csrf": "forged"})]
                for m, path, q in reqs:
                    st, h, hd = (self.post(path, q, lang) if m == "POST" else self.s.req(path, lang=lang, **q))
                    vis = H.text(re.sub(r'(?s)<textarea\b[^>]*>.*?</textarea>|<input\b[^>]*>', " ", h))
                    for what, hit in (("marker", MARK in h), ("path", str(self.root) in h), ("location", MARK in str(hd.get("Location", "")) or canary.search(str(hd.get("Location", "")))),
                                      ("canary-in-error", st >= 400 and canary.search(vis))):
                        if hit:
                            bad.append((lang, path, st, what))
                    self.assertLess(st, 500, (path, h[:200]))
                # a successful save redirects with ids only
                st, h, f = self.save_form(); import html as _h
                st, h, hd = self.post("/project/funding/save", {k: _h.unescape(v) for k, v in f.items() if k != "csrf"}, lang)
                loc = hd.get("Location", ""); self.assertIn(st, (302, 303))
                if MARK in loc or canary.search(loc) or "csrf" in loc or "token" in loc:
                    bad.append((lang, "save-redirect", loc))
            exports = [("/project/export", {"pid": self.pid}), ("/project/package", {"pid": self.pid}), ("/project/funding.json", {"pid": self.pid, "plan": pc["id"]}),
                       ("/project/plan.csv", {"pid": self.pid, "plan": pc["id"]}), ("/project/plan.json", {"pid": self.pid, "plan": pc["id"]}), ("/project/content.json", {"pid": self.pid}),
                       ("/project/context.json", {"pid": self.pid}), ("/workspace/export", {}), ("/workspace/package", {}), ("/review/versions.json", {}), ("/inbox/impact.json", {}),
                       ("/review/owner-packet.json", {"pid": self.pid})]
            served = 0
            for path, q in exports:
                st, h, hd = self.s.req(path, **q)
                if st != 200:
                    continue
                served += 1; raw = h.encode("utf-8", "replace")
                blobs = [raw]
                if raw[:2] == b"PK":
                    st2, b2 = self._bytes(path, q)
                    with zipfile.ZipFile(io.BytesIO(b2)) as z:
                        blobs = [z.read(n) for n in z.namelist()] + [" ".join(z.namelist()).encode()]
                for b in blobs:
                    if MARK.encode() in b or str(self.root).encode() in b:
                        bad.append(("export", path))
            self.assertGreaterEqual(served, 4)
            op = re.search(r'name="op" value="([^"]+)"', self.post("/project/content/decide", {"item": r["id"], "rev": "1", "decision": "REJECT", "note": "fictional"})[1]).group(1)
            from v9.delta import jsonl_tail as JT
            with mock.patch.object(JT, "seal", side_effect=OSError(28, f"No space left on device: {self.ws}/{CANARY}")):     # an unexpected failure is logged
                st, h, _ = self.post("/project/content/confirm", {"op": op}); self.assertGreaterEqual(st, 400)
                for what, hit in (("failure-page-marker", MARK in h), ("failure-page-canary", canary.search(H.text(h)))):
                    if hit:
                        bad.append(what)
        log = err.getvalue()
        self.assertTrue(log.strip(), "the refusals above write their one-line log entries")
        for what, hit in (("log-marker", MARK in log), ("log-path", str(self.root) in log), ("log-canary", canary.search(log))):
            if hit:
                bad.append(what)
        self.assertEqual(bad, [])                                                                                       # A15.05 marker: 0

    def _bytes(self, path, q):
        import urllib.parse
        import urllib.request
        u = f"http://127.0.0.1:{self.s.port}{path}?" + urllib.parse.urlencode(q)
        with H.OPENER.open(u, timeout=60) as r:
            return r.status, r.read()


if __name__ == "__main__":
    unittest.main()
