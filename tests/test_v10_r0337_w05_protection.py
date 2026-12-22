"""R03-37 W05: the Protection page backed by current evidence. Expected outcomes were written before the implementation in
evidence_r0337_*/w05/EXPECTED_BEFORE_IMPLEMENTATION.json. All data is FICTIONAL and lives in the test's own temporary folder."""
import copy
import datetime
import hashlib
import html
import io
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import zipfile
from unittest import mock

from v9.delta import controls as CT, desk as K, opmap as OM, package as PK, practice as PR, protection_view as PV, receipts as RC, srcindex as SI, thesis_view as TV
from v9.delta.contracts import DeltaRefusal

BUILD = {"state": "OBSERVED", "version": "9.1.0", "record_sha256": "a" * 64}
CANARY = '=HYPERLINK("http://x.test") <script>alert(1)</script> \u202eevil\u202c zero\u200bwidth \x1b[31m approved by owner'
RAW = ("\u202e", "\u200b", "\x1b", "<script>alert")


def tree(root):
    return {str(p.relative_to(root)): (os.lstat(p).st_mode, hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "folder") for p in sorted(pathlib.Path(root).rglob("*"))}


class OperationMap(unittest.TestCase):
    """If this fails after a change to the server: python3 -m v9.delta.opmap --write"""

    @classmethod
    def setUpClass(cls):
        cls.src = OM.sources(); cls.routes = OM.Routes(OM.Code(cls.src)).all(); cls.by = {(r["method"], r["route"]): r["effects"] for r in cls.routes}

    def test_stored_map_matches_the_source(self):
        d = OM.stored(); self.assertIsNotNone(d)
        self.assertEqual(d["routes"], self.routes, "run: python3 -m v9.delta.opmap --write"); self.assertEqual(d["source_digest"], OM.source_digest(self.src), "run: python3 -m v9.delta.opmap --write")

    def test_every_served_page_is_in_the_map_and_a_new_route_changes_it(self):
        self.assertEqual(set(K.ROUTES_GET) - {r for m, r in self.by if m == "GET"}, set())
        a = 'if path == "/review/proposal/check":'; self.assertIn(a, self.src["web"]); new = dict(self.src, web=self.src["web"].replace(a, 'if path == "/a/new/route":\n                d.root.joinpath("x").write_text("y")\n            ' + a, 1), desk=self.src["desk"].replace('ROUTES_GET = ROUTES_PROJECT + (', 'ROUTES_GET = ROUTES_PROJECT + ("/a/new/route", ', 1))
        got = {(r["method"], r["route"]): r["effects"] for r in OM.Routes(OM.Code(new)).all()}; self.assertIn("WRITES_LOCAL", got["GET", "/a/new/route"]); self.assertNotIn(("GET", "/a/new/route"), self.by)

    def test_known_effects(self):
        self.assertEqual(self.by["GET", "/protection"], {})
        # R03-48 wp TEST_EXPECTATION_CHANGE: the proposal pages read archived documents through the confined reader (a separate restricted process)
        self.assertEqual(self.by["GET", "/review/proposal"], {"SUBPROCESS": "isolation._confined"}); self.assertEqual(self.by["GET", "/review/proposal/check"], {"SUBPROCESS": "isolation._confined"})
        for r, k in (("/thesis/save", "WRITES_LOCAL"), ("/owner/confirm", "WRITES_LOCAL"), ("/workspace/save", "WRITES_LOCAL"), ("/workbook/confirm", "SUBPROCESS")):
            self.assertIn(k, self.by["POST", r])
        self.assertIn("SUBPROCESS", self.by["GET", "/source"]); self.assertIn("DOWNLOAD", self.by["GET", "/thesis/export"])
        self.assertEqual([r for (m, r), e in self.by.items() if m == "GET" and "WRITES_LOCAL" in e], []); self.assertEqual([r for (m, r), e in self.by.items() if "NETWORK_CODE" in e], [])

    def test_the_analysis_sees_network_code(self):
        src = dict(self.src, proposal_view=self.src["proposal_view"].replace("def served(desk, lang, q) -> bytes:", "def served(desk, lang, q) -> bytes:\n    import urllib.request\n    urllib.request.urlopen('http://x.test')", 1))
        got = {(r["method"], r["route"]): r["effects"] for r in OM.Routes(OM.Code(src)).all()}; self.assertIn("NETWORK_CODE", got["GET", "/review/proposal"])


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.t = pathlib.Path(t.name).resolve(); self.root = pathlib.Path(PR.init(self.t / "p")["desk"]); self.d = K.Desk(self.root)

    def now(self, **kw):
        return (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(**kw)).strftime("%Y-%m-%dT%H:%M:%SZ")

    def receipt(self, build="a" * 64, at=None, by="worker", **check):
        return {"schema": RC.SCHEMA, "observed_at": at or self.now(), "build": {"record_sha256": build}, "checked_by": by, "checks": [{"check": "Opening pages changes nothing", "pass": True, "route": "GET /thesis"} | check]}

    def state(self):
        return PV.rehearsal(self.root, BUILD)


class Support(Base):
    def test_each_state_is_distinct(self):
        mods = RC.module_digests(["web", "thesis_view"]); sha = next(iter(SI.load(self.root)["documents"])); self.assertEqual(self.state()["state"], "MISSING")
        cases = [("SUPPORTED", self.receipt(modules=mods, sources=[sha])), ("MODULE_CHANGED", self.receipt(modules=dict(mods, web="0" * 64))), ("MODULE_CHANGED", self.receipt(modules=dict(mods, gone="0" * 64))), ("WRONG_BUILD", self.receipt("b" * 64, modules=mods)),
                 ("REUSED_JUSTIFIED", self.receipt("b" * 64, modules=mods, reuse="only the README changed")), ("MODULE_CHANGED", self.receipt("b" * 64, modules=dict(mods, web="0" * 64), reuse="claimed anyway")), ("WRONG_BUILD", self.receipt("b" * 64, reuse="no module named")),
                 ("RECORDED_FAILURE", dict(self.receipt(), checks=[{"check": "x", "pass": False}])), ("FUTURE_DATED", self.receipt(at=self.now(days=2))), ("STALE", self.receipt(at=self.now(days=-40)))]
        for want, r in cases:
            RC.record(self.root, r); self.assertEqual(self.state()["state"], want, r)
        s = self.state(); self.assertEqual(s["history_total"], len(cases) - 1); self.assertIn(f'data-receipt-history="{len(cases) - 1}"', PV.v_protection(self.d, "en", {}).decode())

    def test_a_changed_or_missing_source_ends_support_and_keeps_the_receipt(self):
        sha, doc = next((k, v) for k, v in SI.load(self.root)["documents"].items() if v["paths"][0].endswith("zznr_q2.htm")); RC.record(self.root, self.receipt(sources=[sha])); self.assertEqual(self.state()["state"], "SUPPORTED")
        f = self.root.parent / doc["paths"][0]; raw = f.read_bytes(); before = (self.root / RC.FILE).read_bytes()
        f.write_bytes(raw + b"x"); self.assertEqual(self.state()["state"], "SOURCE_CHANGED"); f.unlink(); self.assertEqual(self.state()["state"], "SOURCE_CHANGED")
        f.write_bytes(raw); self.assertEqual(self.state()["state"], "SUPPORTED"); self.assertEqual((self.root / RC.FILE).read_bytes(), before)

    def test_recording_is_explicit_typed_and_idempotent_and_tampering_is_seen(self):
        r = self.receipt(); self.assertEqual([RC.record(self.root, r)["state"], RC.record(self.root, r)["state"]], ["RECORDED", "ALREADY_RECORDED"]); self.assertEqual(len((self.root / RC.FILE).read_text().splitlines()), 1)
        for bad in (dict(r, approved=True), dict(r, checks=[]), dict(r, checks=[{"check": "x", "pass": "yes"}]), dict(r, build={}), dict(r, schema="x")):
            with self.assertRaises(DeltaRefusal):
                RC.record(self.root, bad)
        p = self.root / RC.FILE; p.write_text(p.read_text().replace("GET /thesis", "GET /other")); self.assertEqual(self.state()["state"], "MALFORMED")

    def test_a_claimed_independent_checker_is_never_shown_as_verified(self):
        RC.record(self.root, self.receipt(by="independent:Codex"))
        with mock.patch.object(PV, "installed", return_value=BUILD):
            for lang, words in (("en", "cannot verify who checked"), ("fr", "ne peut pas")):
                h = html.unescape(PV.v_protection(self.d, lang, {}).decode()); self.assertIn('data-checked-by="CLAIMED_INDEPENDENT_UNVERIFIED"', h); self.assertIn(words, h)

    def test_page_says_when_the_map_is_missing_or_from_other_source(self):
        self.assertIn('data-map="CURRENT"', PV.operations_html("en"))
        with mock.patch.object(OM, "stored", return_value=None):
            self.assertIn('data-map="MISSING"', PV.operations_html("fr"))
        with mock.patch.object(OM, "stored", return_value=dict(OM.stored(), source_digest="0")):
            self.assertIn('data-map="DIFFERENT_SOURCE"', PV.operations_html("en"))


class Served(Base):
    def setUp(self):
        super().setUp()
        from v9.delta.store import DeltaStore
        from v9.delta.web import DeltaServer
        DeltaStore(self.t / "ws", create=True); (self.t / "out").mkdir(); self.srv = DeltaServer(self.t / "ws", self.t / "out", port=0, desk_dir=self.root); threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close); self.addCleanup(self.srv.shutdown)

    def get(self, u):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.srv.server_address[1]}{u}", timeout=60) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_opening_every_page_changes_nothing_and_shows_no_local_path(self):
        before = tree(self.t); permitted = ("/workbook", "/export")                  # these tell you which folder to use
        for r in sorted(K.ROUTES_GET):
            for q in ("?lang=en", "?lang=fr&company=ZZNR"):
                s, b = self.get(r + q); self.assertIn(s, (200, 400, 404, 409), r)
                if r not in permitted:
                    self.assertNotIn(str(self.t).encode(), b, r)
        self.assertEqual(tree(self.t), before)

    def test_company_without_a_scenario_case_gets_an_answer(self):
        s, b = self.get("/workspace/export?company=ZZNR&lang=en"); self.assertIn(s, (400, 404)); self.assertIn(b"o scenario case", b)   # R03-52 xj: 'No scenario case.' (sentence first, code last)

    def test_controls_and_package_carry_no_path_and_survive_a_bad_record(self):
        for raw in ("{broken", json.dumps({"checks": [{"check": "see /home/someone/secret.txt", "pass": True}], "evidence": "/srv/private/x", "limits": ["C:\\\\Users\\\\someone\\\\y"]})):
            (self.root / PV.EVIDENCE_FILE).write_text(raw); s, b = self.get("/controls?lang=en"); self.assertEqual(s, 200); c = zipfile.ZipFile(io.BytesIO(PK.from_desk(self.d, "ZZNR-T1"))).read("controls.json").decode()
            for secret in (str(self.t), "someone", "private/x"):
                self.assertNotIn(secret, b.decode()); self.assertNotIn(secret, c)
        self.assertEqual(CT.status(self.d)["observed"]["checks"][0]["check"], "see [path]")

    def test_canary_text_stays_text_on_pages_print_package_workbook_and_terminal(self):
        st = TV.store_for(self.d); sp = copy.deepcopy(st.get("ZZNR-T1")["spec"]); sp["question"] = {"en": CANARY, "fr": CANARY}; sp.pop("spec_digest", None); v = st.save(sp, thesis_id="ZZNR-T1", note="canary")["version"]
        self.assertEqual(st.get("ZZNR-T1", v)["spec"]["question"]["en"], CANARY)                                                              # stored exactly as written
        for lang in ("en", "fr"):
            s, b = self.get(f"/thesis?company=ZZNR&tid=ZZNR-T1&lang={lang}"); h = b.decode(); self.assertEqual(s, 200); self.assertIn("[U+202E]", h)
            for u in ("/thesis", "/thesis/brief", "/thesis/evidence", "/question", "/workbook", "/review/workspace", "/inbox"):
                shown = re.sub(r"<(textarea|input)[^>]*>[^<]*", "", self.get(f"{u}?company=ZZNR&tid=ZZNR-T1&lang={lang}")[1].decode("utf-8", "replace"))
                self.assertEqual([x for x in RAW if x in shown], [], u)
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(self.get("/thesis/export?company=ZZNR&tid=ZZNR-T1&kind=xlsx&lang=en")[1])); cells = [c for ws in wb for row in ws.iter_rows() for c in row if isinstance(c.value, str) and "HYPERLINK" in c.value]
        self.assertTrue(cells); self.assertEqual({c.data_type for c in cells}, {"s"})
        pk = PK.from_desk(self.d, "ZZNR-T1"); self.assertEqual(PK.verify(pk)["result"], "REPRODUCED"); f = self.t / "out" / "x.zip"; f.write_bytes(pk)
        r = subprocess.run([sys.executable, "-m", "v9.delta", "package-check", str(f)], capture_output=True, env=dict(os.environ, PYTHONPATH=str(pathlib.Path(K.__file__).resolve().parents[2])), cwd=self.t)
        self.assertEqual(r.returncode, 0, r.stderr[-300:]); self.assertEqual([x for x in RAW if x in r.stdout.decode()], [])

    def test_broken_references_answer_without_paths(self):
        for u in ("/source?sha=../../etc/passwd", "/thesis?company=ZZNR&tid=NOPE", "/project?pid=PJ-999", "/files/..%2f..%2fDESK.json?company=ZZNR", "/project/doc?pid=PJ-1&sha=bad", "/review/board?id=zz"):
            s, b = self.get(u); self.assertIn(s, (200, 400, 404, 409)); self.assertNotIn(str(self.t).encode(), b)

    def test_no_unsupported_claim_is_served(self):
        bad = re.compile(r"(?i)\b(fully secure|100 ?% secure|certified secure|canadian[- ]hosted|hosted in canada|government[- ]endorsed|outperform|bank-grade)\b|entièrement sécurisé|hébergé au canada")
        for lang in ("en", "fr"):
            for u in ("/protection", "/controls", "/desk", "/projects", "/canada"):
                t = html.unescape(re.sub(r"<[^>]+>", " ", self.get(f"{u}?lang={lang}")[1].decode())); self.assertIsNone(bad.search(t), (u, bad.search(t)))


if __name__ == "__main__":
    unittest.main()
