"""V8-003 §2 — implementation boundary review with regression evidence: null Origin, refused requests close the connection,
concurrent and retried writes, torn-tail recovery over HTTP, the bounded ingestion allow-list, no network client in the server,
archive limits, forged comparison blocks, discrepancy notes, non-filing sources and their rights, the retrospective banner."""
import http.client, io, json, pathlib, re, socket, tempfile, threading, unittest, urllib.parse, zipfile

from v3.receipts.contracts import canonical_json
from v8.workbench import export, ingest, schema, store
from v8.workbench import server as S
from tests.test_v8_workbench_server import Client, CLAIM, PERIOD, _src

D = pathlib.Path(__file__).resolve().parent / "fixtures" / "v8" / "commitments"


class TestHttpBoundaries(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = pathlib.Path(tempfile.mkdtemp(prefix="wb-bnd-")); cls.A = S.WorkbenchServer(cls.tmp / "A", 0, candidate_commit="cand")
        threading.Thread(target=cls.A.serve_forever, daemon=True).start(); S.Handler.log_message = lambda *a, **k: None

    @classmethod
    def tearDownClass(cls):
        cls.A.shutdown()

    def test_null_origin_is_rejected_and_writes_nothing(self):
        a = Client(self.A.server_address[1]); a.req("GET", "/"); n0 = len(self.A.ws.load()["events"])
        body = urllib.parse.urlencode({"csrf": a.csrf, "op_id": "ui:nullorigin1", "kind": "filing"})
        st, _, data = a.req("POST", "/source/register", body, {"Content-Type": "application/x-www-form-urlencoded", "Origin": "null"})
        self.assertEqual(st, 403); self.assertIn(b"Origin", data); self.assertEqual(len(self.A.ws.load()["events"]), n0)

    def test_refused_requests_close_the_connection(self):
        """A refused POST whose body the server never read must not leave that body (or anything pipelined after it) to
        be parsed as the next request on the same connection: the response says Connection: close and the socket is
        closed right after it. Checked on a raw socket (http.client would silently reopen a connection)."""
        port = self.A.server_address[1]; c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        c.request("POST", "/source/register", body="x" * (S.FORM_LIMIT + 1), headers={"Host": f"127.0.0.1:{port}", "Origin": f"http://127.0.0.1:{port}", "Content-Type": "application/x-www-form-urlencoded", "Cookie": "wb_session=" + "a" * 32})
        r = c.getresponse(); r.read(); self.assertEqual(r.status, 413); self.assertEqual(r.getheader("Connection"), "close"); c.close()
        with socket.create_connection(("127.0.0.1", port), timeout=10) as sk:
            head = (f"POST /source/register HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nOrigin: http://127.0.0.1:{port}\r\nContent-Type: application/x-www-form-urlencoded\r\n"
                    f"Cookie: wb_session={'a' * 32}\r\nContent-Length: {S.FORM_LIMIT + 1}\r\n\r\n").encode()
            smuggled = b"csrf=x&op_id=ui:smuggle0001&kind=filing\r\n" + f"GET / HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n\r\n".encode()   # a short body + a pipelined request
            sk.sendall(head + smuggled)
            buf = b""
            while True:
                try:
                    chunk = sk.recv(65536)
                except (ConnectionResetError, socket.timeout):
                    break
                if not chunk:
                    break
                buf += chunk
        self.assertTrue(buf.startswith(b"HTTP/1.1 413 "), buf[:80]); self.assertIn(b"\r\nConnection: close\r\n", buf)
        self.assertEqual(buf.count(b"HTTP/1.1 "), 1, "the pipelined GET after the refused body was answered")             # exactly one response, then EOF
        self.assertEqual(buf.count(b"<!doctype html>"), 0)
        st, hdr, _ = Client(port).req("POST", "/source/register", "x=1", {"Content-Type": "application/x-www-form-urlencoded"}, origin=False)
        self.assertEqual(st, 403); self.assertEqual(hdr.get("Connection"), "close")

    def test_torn_tail_over_http_then_recover_then_resubmit_once(self):
        a = Client(self.A.server_address[1]); a.req("GET", "/")
        a.post("/source/register", _src("0000000000-26-000001", "2026-02-10", "2026-02-10T21:05:00Z", "expects full-year 2026 revenue of $110 million to $120 million")); sid = a.sid("0000000000-26-000001")
        with open(self.A.ws.log, "ab") as f:
            f.write(b'{"seq": 99, "kind": "CLAIM_FROZEN"')
        st, _, page = a.req("GET", "/"); self.assertEqual(st, 200); self.assertIn(b"E_TORN_TAIL", page); self.assertIn(b"Run recovery", page)
        st, _, page = a.post("/claim/freeze", dict(CLAIM, claim_id="TORN-1", source_id=sid)); self.assertIn(b"E_TORN_TAIL", page); self.assertIsNone(self.A.ws.claim_state("TORN-1"))
        st, h, _ = a.post("/recover", {}); self.assertEqual(st, 303); self.assertEqual(self.A.ws.status()["integrity"], "OK")
        _, _, pg = a.req("GET", "/"); op = re.search(rb'name="op_id" value="([^"]+)"', pg).group(1).decode()
        self.assertEqual(a.post("/claim/freeze", dict(CLAIM, claim_id="TORN-1", source_id=sid, op_id=op))[0], 303)
        self.assertEqual(a.post("/claim/freeze", dict(CLAIM, claim_id="TORN-1", source_id=sid, op_id=op))[0], 303)     # browser resubmit: same op_id → duplicate, no second event
        self.assertEqual(len([e for e in self.A.ws.events("TORN-1") if e["kind"] == "CLAIM_FROZEN"]), 1)

    def test_retrospective_banner_only_when_sources_were_observed_after_the_outcome(self):
        a = Client(self.A.server_address[1]); a.req("GET", "/")
        for acc, filed, avail, ex in (("0000000000-26-000031", "2025-02-10", "2025-02-10T21:05:00Z", "expects x"), ("0000000000-26-000033", "2026-02-09", "2026-02-09T21:10:00Z", "x was 112")):
            a.post("/source/register", _src(acc, filed, avail, ex))
        s1, s3 = a.sid("0000000000-26-000031"), a.sid("0000000000-26-000033")
        a.post("/claim/freeze", dict(CLAIM, claim_id="RETRO-1", fp_label="FY2025", fp_start="2025-01-01", fp_end="2025-12-31", source_id=s1))
        page = a.req("GET", "/claim/RETRO-1")[2]; self.assertNotIn(b"RETROSPECTIVE REPLAY", page)              # no outcome yet
        a.post("/claim/RETRO-1/outcome", dict(PERIOD, fp_label="FY2025", fp_start="2025-01-01", fp_end="2025-12-31", actual="112000000", currency="USD", unit="USD", basis="GAAP", metric="revenue", source_id=s3, comparable="1"))
        page = a.req("GET", "/claim/RETRO-1")[2]; self.assertIn(b"RETROSPECTIVE REPLAY", page)
        self.assertEqual(a.post("/fixtures/load", {"fixture": "001_base"})[0], 303)
        page = a.req("GET", "/claim/ZZFX-FY2026-REV-GUIDE--FIX-COMMIT-001-base")[2]; self.assertNotIn(b"RETROSPECTIVE REPLAY", page)   # fixture observed_at == availability


class TestStoreConcurrency(unittest.TestCase):
    def setUp(self):
        self.ws = store.Workspace(pathlib.Path(tempfile.mkdtemp(prefix="wb-conc-")) / "ws")
        self.rec = schema.from_fixture(json.loads((D / "001_base.json").read_text()))

    def test_concurrent_distinct_operations_all_land_once_and_chain_verifies(self):
        errs = []
        def worker(i):
            try:
                self.ws.register_source(dict(self.rec["claim"]["source"], accession=f"0000000000-26-{i:06d}"), op_id=f"op:conc-{i:04d}")
            except Exception as exc:
                errs.append(repr(exc))
        ts = [threading.Thread(target=worker, args=(i,)) for i in range(24)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(errs, []); st = self.ws.load(); self.assertEqual(len(st["events"]), 24); self.assertIsNone(st["torn_tail"]); self.assertEqual(len({e["op_id"] for e in st["events"]}), 24)

    def test_concurrent_same_operation_lands_exactly_once(self):
        """Retries of ONE operation from many threads at once (a browser resubmit storm): exactly one durable event,
        every other call answered as the duplicate — never 'already frozen', never a conflict, never an exception.
        Before the fix the unlocked read of the prior event could race the append of another thread."""
        n = 16; results, errs = [], []; gate = threading.Barrier(n)
        def worker():
            try:
                gate.wait(5); results.append(self.ws.freeze_claim(self.rec["claim"], op_id="op:same-000001")[1])
            except Exception as exc:
                errs.append(repr(exc))
        for it in range(3):                                                                             # repeated to shake out interleavings; later rounds are all retries
            results.clear(); errs.clear(); gate.reset()
            ts = [threading.Thread(target=worker) for _ in range(n)]
            [t.start() for t in ts]; [t.join() for t in ts]
            first = 1 if it == 0 else 0
            self.assertEqual(errs, []); self.assertEqual(len(self.ws.load()["events"]), 1); self.assertEqual(results.count(False), first); self.assertEqual(results.count(True), n - first)


class TestIngestBoundaries(unittest.TestCase):
    class FakeResp:
        def __init__(self, body, url, ctype="text/html"):
            self.body, self.url, self.status = body, url, 200; self.headers = {"Content-Type": ctype}
        def read(self, n=-1): return self.body if n < 0 else self.body[:n]
        def geturl(self): return self.url
        def __enter__(self): return self
        def __exit__(self, *a): return False

    class FakeOpener:
        def __init__(self, body=b"<html>x</html>", final=None): self.body, self.final, self.requests = body, final, []
        def open(self, req, timeout=None):
            self.requests.append(req)
            return TestIngestBoundaries.FakeResp(self.body, self.final or req.full_url)

    OPERATOR = "Test Operator ops@workbench-unit-test.org"          # an explicit operator setting; used with the mock transport only, never sent anywhere

    def setUp(self):
        import os
        from unittest import mock
        p = mock.patch.dict(os.environ, {"SEC_USER_AGENT": self.OPERATOR}); p.start(); self.addCleanup(p.stop)

    def test_sec_request_identity_is_the_operators_own_setting_never_a_default(self):
        """V8-011 §4: a live SEC request needs the operator's explicit SEC_USER_AGENT. Absent or unusable, the tool stops with
        a setup message BEFORE any request is issued; it supplies no one's contact on the operator's behalf, never echoes
        the value, and keeps it out of the records it writes. Offline work never needs the setting."""
        import os
        from unittest import mock
        src = pathlib.Path(ingest.__file__).read_text()
        self.assertFalse(hasattr(ingest, "USER_AGENT")); self.assertNotRegex(src.replace(ingest.IDENTITY_EXAMPLE, ""), r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}")   # no address in the module but the placeholder
        op = self.FakeOpener(b"<p>ok</p>"); ingest.fetch("https://www.sec.gov/x", opener=op)
        self.assertEqual([r.get_header("User-agent") for r in op.requests], [self.OPERATOR])                                  # the explicit setting is what the SEC receives
        op = self.FakeOpener(b"<p>ok</p>"); ingest.fetch("https://ir.microchip.com/x", opener=op)
        self.assertEqual([r.get_header("User-agent") for r in op.requests], [ingest.PRODUCT_AGENT]); self.assertNotIn("@", ingest.PRODUCT_AGENT)   # the contact goes to the SEC only
        unusable = {"": "is not set", "   ": "is not set", "Your Name your.address@example.org": "documentation placeholder", "Some Lab contact@lab.invalid": "documentation placeholder",
                    "just a name without contact": "no contact address", "someone@workbench-unit-test.org": "no name beside", "Name a@workbench-unit-test.org\r\nX-Injected: 1": "printable ASCII", "N " + "x" * 200 + " a@workbench-unit-test.org": "at most 200"}
        for value, why in unusable.items():
            for host in ("www.sec.gov", "data.sec.gov"):
                op = self.FakeOpener()
                with mock.patch.dict(os.environ, {"SEC_USER_AGENT": value}), self.assertRaises(ingest.IngestError) as cm:
                    ingest.fetch(f"https://{host}/x", opener=op)
                msg = str(cm.exception); self.assertIn(why, msg, value); self.assertIn("No request was sent", msg); self.assertIn(ingest.IDENTITY_EXAMPLE, msg)
                self.assertEqual(op.requests, [], value)                                                                      # refused before the request
                if value.strip():
                    self.assertNotIn(value.strip()[:20], msg.replace(ingest.IDENTITY_EXAMPLE, ""))                             # the message never repeats the value
        env = {k: v for k, v in os.environ.items() if k != "SEC_USER_AGENT"}
        with mock.patch.dict(os.environ, env, clear=True):
            op = self.FakeOpener()
            with self.assertRaisesRegex(ingest.IngestError, "SEC_USER_AGENT is not set"):
                ingest.edgar_availability("827054", "0000827054-25-000078", opener=op)
            self.assertEqual(op.requests, [])
            out = pathlib.Path(tempfile.mkdtemp(prefix="wb-ingest-id-"))
            rc = ingest.main(["--url", "https://www.sec.gov/Archives/x.htm", "--kind", "filing", "--form", "8-K", "--accession", "0000827054-25-000078", "--cik", "827054", "--pattern", "x", "--rights", "SEC_PUBLIC_FILING", "--out", str(out), "--label", "original"])
            self.assertEqual(rc, 2); self.assertEqual(list(out.glob("*")), [])                                                # exit 2, no source record, nothing written
            self.assertEqual(ingest.strip_text(b"<p>offline &amp; usable</p>"), "offline & usable"); self.assertEqual(ingest.extract_passage("net sales were 1", r"net sales")["excerpt"], "net sales")   # offline work needs no setting
        # the identity never reaches a record the tool writes
        out = pathlib.Path(tempfile.mkdtemp(prefix="wb-ingest-id-")); doc = b"<html><p>Net sales were $1.0 billion.</p></html>"
        ingest.ingest(opener=self.FakeOpener(doc), url="https://www.sec.gov/Archives/x.htm", kind="press_release", form="press release", accession="IR:unit.test:1", cik=None, pattern=r"Net sales were \$1\.0 billion\.",
                      available_as_of="2026-01-05T13:00:00Z", availability_basis="stated", rights="COMPANY_PRESS_RELEASE", out=out, label="original", filed_at="2026-01-05")
        for f in out.glob("*.json"):
            self.assertNotIn("workbench-unit-test.org", f.read_text()); self.assertNotIn("Test Operator", f.read_text())

    def test_allow_list_scheme_and_bounds(self):
        with self.assertRaises(ingest.IngestError):
            ingest.fetch("http://www.sec.gov/x", opener=self.FakeOpener())                              # https only
        with self.assertRaises(ingest.IngestError):
            ingest.fetch("https://evil.example/x", opener=self.FakeOpener())                             # host not allow-listed
        with self.assertRaises(ingest.IngestError):
            ingest.fetch("https://www.sec.gov/x", opener=self.FakeOpener(b"x" * (ingest.MAX_BYTES + 1)))  # body bound
        with self.assertRaises(ingest.IngestError):
            ingest.fetch("https://www.sec.gov/x", opener=self.FakeOpener(final="https://evil.example/y"))  # final host outside the list
        got = ingest.fetch("https://www.sec.gov/x", opener=self.FakeOpener(b"<p>ok</p>")); self.assertEqual(got["bytes"], 9); self.assertTrue(got["retrieved_at"].endswith("Z"))

    def test_replay_keeps_the_original_artifact_and_its_first_retrieval_time(self):
        """DAT-10 (V8-010): running the same ingestion again is idempotent on identical bytes and never replaces a kept original."""
        import tempfile
        out = pathlib.Path(tempfile.mkdtemp(prefix="wb-ingest-")); doc = b"<html><p>Net sales were $1.0 billion.</p></html>"
        kw = dict(url="https://ir.microchip.com/x", kind="press_release", form="press release", accession="TEST:publisher:1", cik=None, pattern=r"Net sales were \$1\.0 billion\.", available_as_of="2026-01-01T12:00:00Z",
                  availability_basis="stated", rights="COMPANY_PRESS_RELEASE", out=out, label="original", filed_at="2026-01-01")
        first = ingest.ingest(opener=self.FakeOpener(doc), **kw); kept = (out / "original.original.htm").read_bytes()
        again = ingest.ingest(opener=self.FakeOpener(doc), **kw)
        self.assertEqual(again["source"], first["source"]); self.assertEqual(again["provenance"]["first_retrieved_at"], first["provenance"]["retrieved_at"]); self.assertEqual((out / "original.original.htm").read_bytes(), kept)
        with self.assertRaises(ingest.IngestError) as cm:
            ingest.ingest(opener=self.FakeOpener(doc.replace(b"1.0", b"1.1")), **dict(kw, pattern=r"Net sales were \$1\.1 billion\."))
        self.assertIn("already holds different original bytes", str(cm.exception)); self.assertEqual((out / "original.original.htm").read_bytes(), kept)
        self.assertEqual(json.loads((out / "original.source.json").read_text()), first["source"])                 # the refused replay wrote nothing

    def test_cross_host_redirect_refused(self):
        h = ingest._NoCrossHostRedirect(); req = ingest.urllib.request.Request("https://www.sec.gov/a")
        with self.assertRaises(ingest.IngestError):
            h.redirect_request(req, None, 302, "Found", {}, "https://evil.example/b")

    def test_server_module_has_no_network_client(self):
        from v8.workbench import server as _srv
        src = pathlib.Path(_srv.__file__).read_text()                                      # R03-52 xv: the imported (shipped) server module
        for needle in ("urllib.request", "http.client", "socket.create_connection", "import requests", "urlopen("):
            self.assertNotIn(needle, src)
        # the ingestion tool is never imported by the server (the page text may describe it; V8-010 registers the record it
        # writes as pasted data): no import statement names it, and no dynamic import exists to reach it
        import ast
        names = set()
        for node in ast.walk(ast.parse(src)):
            if isinstance(node, ast.Import):
                names.update(a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom):
                names.update([node.module or ""] + [f"{node.module}.{a.name}" for a in node.names])
        self.assertFalse([n for n in names if "ingest" in n], names)
        for needle in ("importlib", "__import__", "v8.workbench.ingest import", "import ingest"):
            self.assertNotIn(needle, src)


class TestExportBoundaries(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="wb-exb-")); self.ws = store.Workspace(self.tmp / "ws")
        self.rec = schema.from_fixture(json.loads((D / "001_base.json").read_text())); self.cid = self.rec["claim"]["claim_id"]

    def test_compression_ratio_bomb_refused(self):
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w", compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr("EXPORT_MANIFEST.json", bytes(4 << 20))
        p = self.tmp / "bomb.zip"; p.write_bytes(b.getvalue()); self.assertIn("compression ratio", export.verify_export(p)["first_discrepancy"])

    def test_forged_comparison_block_fails_recompute(self):
        r = self.rec["revisions"][0]; self.ws.freeze_claim(self.rec["claim"], op_id="op:freeze-0001")
        self.ws.amend_claim(self.cid, "REVISED", changes={"range": r["claim"]["range"]}, reason="revised", source=r["source"], op_id="op:amend-0001"); e = export.build_export(self.ws, self.cid)
        with zipfile.ZipFile(e["zip_path"]) as z:
            m = {i.filename: z.read(i) for i in z.infolist()}
        can = json.loads(m["canonical.json"]); can["comparison"]["direction"] = "RAISED"; cb = canonical_json(can)
        man = json.loads(m["EXPORT_MANIFEST.json"]); man["canonical_digest"] = export._sha(cb); man["files"][0].update(sha256=man["canonical_digest"], size_bytes=len(cb))
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            for k, v in dict(m, **{"canonical.json": cb, "EXPORT_MANIFEST.json": json.dumps(man).encode()}).items():
                z.writestr(k, v)
        p = self.tmp / "forged.zip"; p.write_bytes(b.getvalue()); v = export.verify_export(p); self.assertEqual(v["result"], "MISMATCH"); self.assertIn("comparison", v["first_discrepancy"])

    def test_discrepancy_note_preserved_and_press_release_rights(self):
        pr = dict(self.rec["revisions"][0]["source"], kind="press_release", form="press release", accession="IR:ir.example.com:1315", fictional=False, rights="COMPANY_PRESS_RELEASE")
        bad = dict(pr, rights="SEC_PUBLIC_FILING"); self.assertTrue(any("SEC_PUBLIC_FILING applies" in x for x in schema.check_source(bad)[1]))
        self.assertTrue(any("publisher identifier" in x for x in schema.check_source(dict(pr, accession="1315"))[1]))
        claim = dict(self.rec["claim"], fictional=False, source=dict(self.rec["claim"]["source"], fictional=False, rights="SEC_PUBLIC_FILING"))
        self.ws.freeze_claim(claim, op_id="op:freeze-0001")
        self.ws.amend_claim(self.cid, "REVISED", changes={"range": {"low": 105000000, "high": 115000000}}, reason="raised low end", source=pr,
                            notes={"explanation_unresolved": "n/a", "next_evidence": "10-K", "source_discrepancy": "the revision restates the prior low end as 111 while the original states 110; both preserved"}, op_id="op:amend-0001")
        st = self.ws.claim_state(self.cid); self.assertIn("both preserved", st["versions"][1]["notes"]["source_discrepancy"])
        e = export.build_export(self.ws, self.cid)
        with zipfile.ZipFile(e["zip_path"]) as z:
            can = json.loads(z.read("canonical.json"))
        self.assertIn("both preserved", can["versions"][1]["notes"]["source_discrepancy"])
        srcs = {s["accession"]: s for s in can["sources"]}
        self.assertTrue(srcs["0000000000-26-000001"]["excerpt_included"]); self.assertFalse(srcs["IR:ir.example.com:1315"]["excerpt_included"]); self.assertIn("COMPANY_PRESS_RELEASE", srcs["IR:ir.example.com:1315"]["excerpt_withheld_reason"])
        self.assertNotIn(pr["excerpt"], json.dumps(can)); self.assertEqual(export.verify_export(e["zip_path"])["result"], "SUCCESS")
        pe = export.publication_eligibility(can); self.assertFalse(pe["eligible"])


if __name__ == "__main__":
    unittest.main()
