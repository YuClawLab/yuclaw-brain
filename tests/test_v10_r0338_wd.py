"""R03-38 W08/W10 worker regressions (FICTIONAL data only; nothing here accepts real content).
W08-D1: an ACCEPT could be recorded while a pinned source of the text was changed, missing or unreadable, and the item then showed
"Accepted" although its support did not verify."""
import hashlib
import os
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v10_r0337_w03_review import Base, item  # noqa: E402
from v9.delta import content_review as CR, owner_auth as OA, practice as PR  # noqa: E402


class AcceptNeedsVerifiedSources(Base):
    def pinned(self):
        src = pathlib.Path(self.o["root"]) / PR.SRC / "zznr_q3.htm"; b = item(); b["sources"][0]["sha256"] = hashlib.sha256(src.read_bytes()).hexdigest()
        return src, CR.save(self.d, b, project=self.pj)

    def test_accept_is_refused_while_a_pinned_source_does_not_verify_and_other_decisions_remain(self):
        src, r = self.pinned(); raw = src.read_bytes()
        for broken in ("changed", "deleted", "unreadable"):
            if broken == "changed":
                src.write_bytes(raw + b" ")
            elif broken == "deleted":
                src.unlink()
            else:
                src.write_bytes(raw); os.chmod(src, 0)
            try:
                self.assertEqual(self.code(CR.payload, self.d, r["id"], 1, "ACCEPT", ""), "CONTENT_SOURCE_UNVERIFIED", broken)
                self.assertEqual(CR.payload(self.d, r["id"], 1, "REQUEST_CORRECTION", "re-cite the source")["decision"], "REQUEST_CORRECTION")
            finally:
                if broken == "unreadable":
                    os.chmod(src, 0o644)
        src.write_bytes(raw); self.assertEqual(self.decide(r, "ACCEPT", "")["decision"], "ACCEPT"); self.assertEqual(CR.state(self.d, r)["state"], "ACCEPT")

    def test_an_acceptance_recorded_on_an_unverified_source_never_counts(self):
        src, r = self.pinned(); raw = src.read_bytes(); src.write_bytes(raw + b" ")
        p = dict(CR.payload(self.d, r["id"], 1, "REQUEST_CORRECTION", "x"), decision="ACCEPT", note="")            # as an older build could write it
        CR.record(self.d, p, OA.ACTIONS.confirm(self.d.root, OA.ACTIONS.preview(self.d.root, CR.OPERATION, p)["op_id"], p))
        s = CR.state(self.d, r); self.assertEqual((s["state"], s["why"]), ("NEEDS_REVIEW", "SOURCE_CHANGED")); self.assertEqual(len(s["history"]), 1)

    def test_unpinned_sources_do_not_block_an_acceptance(self):
        r = CR.save(self.d, item(), project=self.pj); self.assertEqual(CR.source_states(self.d, r)[0]["state"], "NOT_ARCHIVED")
        self.decide(r, "ACCEPT", ""); self.assertEqual(CR.state(self.d, r)["state"], "ACCEPT")


if __name__ == "__main__":
    unittest.main()


class FailuresAnswerWithoutDetail(Base):
    """W10-D1: an unreadable or malformed workspace file made pages drop the connection (and print a traceback naming the file to the
    server's log). Now: a typed refusal where the reader exists (catalog), otherwise a plain 500 page; neither names a folder."""
    def setUp(self):
        super().setUp(); import io, threading
        from v9.delta.store import DeltaStore
        from v9.delta.web import DeltaServer
        DeltaStore(self.root / "led", create=True); (self.root / "out").mkdir(); self.srv = DeltaServer(self.root / "led", self.root / "out", port=0, desk_dir=self.d.root)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start(); self.err = io.StringIO()
        self._real = sys.stderr; sys.stderr = self.err

    def tearDown(self):
        sys.stderr = self._real; self.srv.shutdown(); self.srv.server_close(); super().tearDown()

    def get(self, path):
        import urllib.error, urllib.request
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.srv.server_address[1]}{path}", timeout=60) as r:
                return r.status, r.read().decode(), dict(r.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode(), dict(e.headers)

    def test_malformed_catalog_is_a_typed_refusal(self):
        (self.d.root / "canada" / "CATALOG_v1.json").write_text("{not json")
        for route in ("/canada?lang=en", "/canada/etf?lang=fr", "/notebook?lang=en"):
            s, h, _ = self.get(route); self.assertIn(s, (400, 404), route); self.assertNotIn(str(self.root), h)
        self.assertNotIn("Traceback", self.err.getvalue())

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "file permissions do not apply to root")
    def test_unreadable_files_answer_a_plain_page_and_log_no_detail(self):
        for f in (self.d.root / "review" / "research.jsonl", self.d.root / "ISOLATED_WORKSPACE.json"):
            os.chmod(f, 0)
            try:
                for lang in ("en", "fr"):
                    s, h, hd = self.get(f"/projects?lang={lang}")
                    # R03-39 W02: an unreadable file is an expected failure: a typed page (503 RECORD_ACCESS_DENIED), still without any folder name
                    code = "RECORD_ACCESS_DENIED" if f.name == "research.jsonl" else "PREPARATION_MARKER_UNREADABLE"           # the marker keeps its own typed code
                    self.assertEqual(s, 503, f); self.assertIn(f'data-refusal="{code}"', h); self.assertNotIn(str(self.root), h); self.assertIn("default-src 'none'", hd["Content-Security-Policy"])
                    if code == "RECORD_ACCESS_DENIED":
                        self.assertIn("droits de votre compte" if lang == "fr" else "permissions", h)
            finally:
                os.chmod(f, 0o644)
        log = self.err.getvalue(); self.assertIn("refused GET /projects: RECORD_ACCESS_DENIED (PermissionError)", log); self.assertNotIn(str(self.root), log); self.assertNotIn("Traceback", log)
        self.assertEqual(self.get("/projects?lang=en")[0], 200)

    def test_downloads_carry_the_content_policy(self):
        s, _, hd = self.get(f"/project/content.json?pid={self.pj}&lang=en"); self.assertEqual(s, 200)
        self.assertIn("attachment", hd["Content-Disposition"]); self.assertIn("default-src 'none'", hd["Content-Security-Policy"])
