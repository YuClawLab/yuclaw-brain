"""R03-17a: content and model boundaries (fictional fixtures; loopback fixture servers only; no model, GPU or network)."""
import http.server
import io
import json
import socket
import tempfile
import threading
import time
import unittest

from openpyxl import Workbook, load_workbook

from v9.delta import assist, export as EX, passages, providers, tables as TB, textsafe as TS
from v9.delta.contracts import DeltaRefusal
from v9.delta.measure import Meter
from v9.delta.store import DeltaStore

DG = "sha256:" + "a" * 64


class TextSafe(unittest.TestCase):
    def test_reveal_keeps_french_and_shows_invisibles(self):
        fr = "Trésorerie disponible : 1 234,5 $"
        self.assertEqual(TS.reveal(fr), fr)
        self.assertEqual(TS.reveal("Cash ‮05"), "Cash [U+202E]05")
        self.assertEqual(TS.reveal("a​b­c﻿d\U000e0041\x1b[31m"), "a[U+200B]b[U+00AD]c[U+FEFF]d[U+E0041][U+001B][31m")
        d = TS.disclose("x‮y"); self.assertEqual((d["suspicious_count"], d["positions"][0]["index"]), (1, 1))

    def test_cli_terminal_json_escapes_invisibles_losslessly(self):
        from v9.delta.cli import _term_json
        o = {"a": "Cash \u202e05 \u200b \U000e0041 \x9b31m \x1b[2J Échéance 1\u202f234"}
        t = _term_json(o)
        self.assertEqual(json.loads(t), o); self.assertIsNone(TS.SUSPICIOUS.search(t)); self.assertIn("Échéance 1\u202f234", t)

    def test_ascii_numbers(self):
        self.assertTrue(TS.ascii_decimal("-20.5")); self.assertFalse(TS.ascii_decimal("２０")); self.assertFalse(TS.ascii_decimal("٢٠"))
        self.assertTrue(TS.non_ascii_digit("２")); self.assertFalse(TS.non_ascii_digit("20"))

    def test_ext_href(self):
        for bad in ("javascript:alert(1)", "java\tscript:alert(1)", "\x01javascript:x", "JaVaScRiPt:x", "data:text/html,x", "file:///etc/passwd", "https://a‮.example", "//x.example", ""):
            self.assertIsNone(TS.ext_href(bad), bad)
        self.assertEqual(TS.ext_href("https://www.sec.gov/x.htm"), "https://www.sec.gov/x.htm"); self.assertEqual(TS.safe_href("javascript:x"), TS.NO_LINK)


class Writers(unittest.TestCase):
    def test_put_text_and_numbers(self):
        wb = Workbook(); ws = wb.active
        vals = ["=1+1", '=HYPERLINK("https://example.invalid/fixture","label")', "+1", "-1+1", "@SUM(1,1)", "\t=1+1", " =1+1", "Échéance réglée", "0012", "-007"]
        for i, v in enumerate(vals, 1):
            EX._put(ws, i, 1, v)
        EX._put(ws, 20, 1, "\x01=1+1"); EX._put(ws, 21, 1, "1234.5"); EX._put(ws, 22, 1, "-7")
        b = io.BytesIO(); wb.save(b); ws2 = load_workbook(io.BytesIO(b.getvalue())).active
        for i, v in enumerate(vals, 1):
            self.assertEqual((ws2.cell(i, 1).data_type, ws2.cell(i, 1).value), ("s", v), v)
        self.assertTrue(ws2.cell(1, 1).quotePrefix and ws2.cell(7, 1).quotePrefix)
        self.assertEqual(ws2.cell(20, 1).value, "[U+0001]=1+1"); self.assertEqual(ws2.cell(21, 1).data_type, "n"); self.assertEqual(ws2.cell(22, 1).value, -7)
        self.assertNotIn(b"<f>", b"".join(__import__("zipfile").ZipFile(io.BytesIO(b.getvalue())).read(n) for n in __import__("zipfile").ZipFile(io.BytesIO(b.getvalue())).namelist() if "worksheets" in n))

    def test_put_formula_allowlist(self):
        ws = Workbook().active
        EX.put_formula(ws, 1, 1, "=AMT_POO_XHYPERLINK+AMT_OBL_DUE"); EX.put_formula(ws, 1, 2, "=MIN(A1,B2)")
        for bad in ("=HYPERLINK(1)", '=A1&"x"', "=WEBSERVICE(1)", "=Sheet2!A1", "=[1]S!A1", "1+1"):
            with self.assertRaises(DeltaRefusal):
                EX.put_formula(ws, 2, 1, bad)

    def test_wbfund_labels_are_text(self):
        from v9.delta import wbfund as WB
        rows = [{"item": "0012", "kind": "POOL", "field": "amount", "label": '=HYPERLINK("https://example.invalid/fixture","label")', "date": "=1+1", "amount": "30", "sign": 1},
                {"item": "DUE", "kind": "OBLIGATION", "field": "amount", "label": "Paiement dû", "date": "2027-01-03", "amount": "28", "sign": -1}]
        data, cellmap, formulas, names = WB.build_workbook({"money_unit": "USD"}, rows, {"0012"}, "e" * 16, "fr")
        ws = load_workbook(io.BytesIO(data))["Inputs"]
        self.assertEqual([(ws.cell(2, c).data_type, ws.cell(2, c).value) for c in (1, 2, 3)], [("s", "0012"), ("s", rows[0]["label"]), ("s", "=1+1")])
        self.assertEqual(load_workbook(io.BytesIO(data))["Result"]["B1"].value, "=" + formulas["Result!B1"])
        self.assertNotIn(b"hyperlink", data.lower().replace(b"xhyperlink", b""))


class Numbers(unittest.TestCase):
    def test_tables_refuse_other_digits(self):
        self.assertEqual(TB.parse_number("20")["state"], "VALUE"); self.assertEqual(TB.parse_number("1,234.5")["value"], "1234.5")
        for t in ("２０", "٢٠"):
            self.assertEqual(TB.parse_number(t)["state"], "REFUSED_CHARACTERS")
        self.assertEqual(TB.parse_number("2‮0")["state"], "NOT_NUMERIC")
        doc = TB.extract("<table><tr><th></th><th>December 31, 2025</th></tr><tr><td>A</td><td>&#8203;20</td></tr><tr><td>B</td><td>20</td></tr></table>".encode())
        vals = {r["label"]: [v["parsed"]["state"] for v in r["values"]] for r in doc["tables"][0]["rows"]}
        self.assertEqual(vals, {"A": ["REFUSED_CHARACTERS"], "B": ["VALUE"]})

    def test_plan_amounts_ascii_and_french(self):
        from v9.delta import fplan as F
        self.assertEqual(F.parse_amount("1 234,5", "fr"), "1234.5"); self.assertEqual(F.parse_amount("1 234,5", "fr"), "1234.5"); self.assertEqual(F.parse_amount("1,234.5", "en"), "1234.5")
        for t in ("２０", "٢٠"):
            with self.assertRaises(DeltaRefusal):
                F.parse_amount(t, "en")
            with self.assertRaises(DeltaRefusal):
                F._num(t, "x")


class FakeModel:
    name = "ollama"; model_version = "pinned:1"; local = True

    def __init__(self, cands):
        self.cands, self.sent = cands, []

    def extract(self, text, *, prompt_version, prompt=None):
        self.sent.append(text)
        return {"candidates": [dict(c, support_review_status="MODEL_EXTRACTED") for c in self.cands], "provider": "ollama", "model_version": "pinned:1", "cost_usd": "0", "bytes_egressed": 0}


class ModelBoundary(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); ws = DeltaStore(self.tmp.name + "/ws"); self.ws = ws
        ws.put("TaskSetup", {"task_id": "task:assist", "customer_label": "owner-private-research", "issuers": ["X"], "as_of": "2026-10-30T00:00:00Z", "model_mapping": "canonical",
                             "source_rights_policy": ["SEC_PUBLIC_FILING"], "local_storage_policy": {"root": self.tmp.name, "egress": "NONE"},
                             "permitted_providers": [{"name": "ollama", "model_version": "pinned:1", "local": True}], "budget": {"max_cost_usd": "0", "max_operations": 50, "max_egress_bytes": 0},
                             "language": "en", "created_at": "2026-10-30T00:00:00Z"}, op_id="assist:task:t1")
        self.gate = providers.ProviderGate(ws, ws.get("TaskSetup", "task:assist")); self.meter = Meter(ws, "task:assist", provider="ollama", model_version="pinned:1", prompt_version=assist.PROMPT_VERSION); self.n = 0

    def tearDown(self):
        self.tmp.cleanup()

    def run_(self, text, cands, anchors=("Cash",), **req):
        self.n += 1
        return assist.assist(passages.text_view(f"<p>{text}</p>".encode()), {"metric": "m", "patterns": [], "anchors": list(anchors), "question": "q", **req},
                             provider=FakeModel(cands), gate=self.gate, meter=self.meter, allow_model=True, op_id=f"t{self.n}")

    def test_counterexamples_never_extracted(self):
        cases = [("Cash 20. Debt 50.", [{"value": "50"}], "QUOTE_MISSING"), ("Net change in cash (20)", [{"value": "20", "quote": "Net change in cash (20)"}], "VALUE_SIGN_MISMATCH"),
                 ("Debt 50." + " filler" * 400 + " Cash 20.", [{"value": "50", "quote": "Debt 50.\n…\nCash 20."}], "QUOTE_NOT_LOCATED"),
                 ("2025: Cash 20. 2024: Cash 20.", [{"value": "20", "quote": "Cash 20"}], "QUOTE_AMBIGUOUS"),
                 ("Cash 20. Debt 50.", [{"value": "50", "quote": "Debt 50"}, {"value": "20", "quote": "Cash 20"}], "AMBIGUOUS_MODEL_OUTPUT"),
                 ("Cash 20.", [{"value": "20", "quote": "Cash 20", "approved": True, "command": "rm -rf /"}], "MODEL_OUTPUT_REFUSED"),
                 ("Cash ２０.", [{"value": "２０", "quote": "Cash ２０"}], "VALUE_NOT_A_NUMBER")]
        for text, cands, why in cases:
            r = self.run_(text, cands, anchors=("Cash", "Debt", "Net change"))
            self.assertEqual((r["status"], r["reason"]), ("ABSTAIN", why), text[:30])
        r = self.run_("Cash C$20 (US$15).", [{"value": "20", "quote": "Cash C$20"}], currency="USD")
        self.assertEqual(r["reason"], "CURRENCY_CONFLICT")

    def test_valid_and_partial_are_proposals_not_verified(self):
        r = self.run_("Cash 20 (USD millions, December 31, 2025). Debt 50.", [{"value": "20", "quote": "Cash 20"}])
        self.assertEqual((r["status"], r["method"], r["value"]), ("PROPOSED", "MODEL_PROPOSAL", "20"))
        self.assertEqual({k: v for k, v in r["checks"].items()}, {"QUOTE_LOCATED": "PASS", "VALUE_IN_QUOTE": "PASS", "ENTITY": "UNCHECKED", "MEASURE": "UNCHECKED", "PERIOD": "UNCHECKED", "CURRENCY": "UNCHECKED", "UNIT": "UNCHECKED"})
        self.assertNotIn("VERIFIED", json.dumps({k: r[k] for k in ("status", "method", "checks")}))
        self.assertIn("MODEL_VERIFIED", assist.METHOD_LABELS); self.assertIn("not a verification", assist.METHOD_LABELS["MODEL_VERIFIED"]["en"])
        r2 = self.run_("Restricted cash 20. Cash and cash equivalents 45.", [{"value": "20", "quote": "Restricted cash 20"}], anchors=("cash",))
        self.assertEqual((r2["status"], r2["checks"]["MEASURE"]), ("PROPOSED", "UNCHECKED"))

    def test_sent_text_disclosed_unchanged(self):
        m = FakeModel([])
        r = assist.assist(passages.text_view("<p>Liquidity: cash ‮02 more</p>".encode()), {"metric": "m", "patterns": [], "anchors": ["cash"], "question": "q"}, provider=m, gate=self.gate, meter=self.meter, allow_model=True, op_id="d1")
        self.assertIn("‮", m.sent[0]); self.assertEqual(r["sent_disclosure"]["suspicious_count"], 1)

    def test_strict_content_parser(self):
        for raw in ('{"facts":[{"value":"20"}],"facts":[]}', '{"facts":[]} trailing', '{"facts":[], "approve": true}', '{"facts":[{"value":20}]}', '[' * 40 + ']' * 40, '{"facts":[NaN]}'):
            with self.assertRaises(DeltaRefusal, msg=raw[:30]):
                providers.parse_model_content(raw)
        self.assertEqual(providers.parse_model_content('{"facts":[{"value":"20","quote":"Cash 20"}]}')[0]["value"], "20")


class _Srv:
    """protocol HTTP/1.1 by default; http10=True answers like a server that closes the connection (as Ollama does for Connection: close)."""
    def __init__(self, chat=None, tags=None, http10=False):
        outer = self; self.seen = []

        class H(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0" if http10 else "HTTP/1.1"
            def log_message(self, *a): pass
            def _go(self):
                n = int(self.headers.get("Content-Length") or 0); self.rfile.read(n) if n else b""
                outer.seen.append(self.path)
                (tags if self.path == "/api/tags" else chat)(self)
            do_GET = do_POST = _go
        self.h = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); self.h.daemon_threads = True; self.port = self.h.server_address[1]
        threading.Thread(target=self.h.serve_forever, daemon=True).start()

    def close(self):
        self.h.shutdown(); self.h.server_close()


def _send(h, body, code=200, headers=None):
    h.send_response(code)
    for k, v in (headers or {}).items():
        h.send_header(k, v)
    if "Content-Length" not in (headers or {}):
        h.send_header("Content-Length", str(len(body)))
    h.end_headers(); h.wfile.write(body)


TAGS = lambda h, d=DG: _send(h, json.dumps({"models": [{"name": "pinned:1", "digest": d}]}).encode())
CHAT = lambda h, name="pinned:1": _send(h, json.dumps({"model": name, "message": {"content": '{"facts":[{"value":"20","quote":"Cash 20"}]}'}}).encode())


class Transport(unittest.TestCase):
    def call(self, chat=CHAT, tags=TAGS, http10=False, **kw):
        s = _Srv(chat, tags, http10)
        try:
            p = providers.OllamaProvider("pinned:1", url=f"http://127.0.0.1:{s.port}", **({"expected_digest": DG} | kw))
            return p.extract("Cash 20", prompt_version="t/1", prompt="x"), s.seen
        finally:
            s.close()

    def refused(self, code, **kw):
        with self.assertRaises(DeltaRefusal) as cm:
            self.call(**kw)
        self.assertEqual(cm.exception.code, code)

    def test_pinned_ok_and_identity_refusals(self):
        out, seen = self.call(); self.assertEqual((out["server_reported_digest"], seen), (DG, ["/api/tags", "/api/chat", "/api/tags"]))
        out, seen = self.call(http10=True); self.assertEqual(out["server_reported_digest"], DG)          # a connection the server closes (found by the suite)
        self.refused("PROVIDER_IDENTITY_MISMATCH", chat=lambda h: CHAT(h, "other:9"))
        self.refused("PROVIDER_IDENTITY_MISMATCH", tags=lambda h: TAGS(h, "sha256:" + "b" * 64))
        self.refused("PROVIDER_IDENTITY_NOT_CONFIGURED", expected_digest=None)
        st = {"n": 0}
        def moving(h):
            st["n"] += 1; TAGS(h, DG if st["n"] == 1 else "sha256:" + "c" * 64)
        self.refused("PROVIDER_IDENTITY_MOVED", tags=moving)

    def test_bytes_encoding_redirect(self):
        big = json.dumps({"model": "pinned:1", "pad": "x" * (2 << 20)}).encode()
        self.refused("PROVIDER_RESPONSE_TOO_LARGE", chat=lambda h: _send(h, big))
        def chunked(h):
            h.send_response(200); h.send_header("Transfer-Encoding", "chunked"); h.end_headers()
            for i in range(0, len(big), 65536):
                c = big[i:i + 65536]; h.wfile.write(f"{len(c):x}\r\n".encode() + c + b"\r\n")
            h.wfile.write(b"0\r\n\r\n")
        self.refused("PROVIDER_RESPONSE_TOO_LARGE", chat=chunked)
        self.refused("PROVIDER_ENCODING_REFUSED", chat=lambda h: _send(h, b"x", headers={"Content-Encoding": "gzip"}))
        self.refused("PROVIDER_REDIRECT_REFUSED", chat=lambda h: _send(h, b"", 307, {"Location": "http://127.0.0.1:1/"}))
        self.refused("UNPARSED_MODEL_OUTPUT", chat=lambda h: _send(h, b'{"model":"pinned:1","message":{"content":"{}"},"message":{"content":"{}"}}'))
        big_tags = json.dumps({"models": [{"name": f"m{i}", "digest": DG} for i in range(30000)]}).encode()
        self.refused("PROVIDER_RESPONSE_TOO_LARGE", tags=lambda h: _send(h, big_tags))

    def test_deadline_stall_and_hosts(self):
        def trickle(h):
            h.send_response(200); h.send_header("Content-Length", "500"); h.end_headers()
            for _ in range(40):
                try:
                    h.wfile.write(b" "); h.wfile.flush(); time.sleep(0.25)
                except OSError:
                    return
        t0 = time.monotonic(); self.refused("PROVIDER_DEADLINE", chat=trickle, deadline_s=2); self.assertLess(time.monotonic() - t0, 4)
        def stall(h):
            h.send_response(200); h.send_header("Content-Length", "100"); h.end_headers(); h.wfile.flush(); time.sleep(3)
        self.refused("PROVIDER_STALLED", chat=stall, idle_s=1)
        for u in ("http://localhost:11434", "http://10.0.0.5:11434", "https://127.0.0.1:1", "http://127.0.0.1.nip.io:1"):
            with self.assertRaises(DeltaRefusal):
                providers.OllamaProvider("pinned:1", url=u)
        s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
        with self.assertRaises(DeltaRefusal) as cm:
            providers.OllamaProvider("pinned:1", url=f"http://127.0.0.1:{port}", expected_digest=DG).extract("x", prompt_version="t", prompt="x")
        self.assertEqual(cm.exception.code, "PROVIDER_UNREACHABLE")
        with self.assertRaises(DeltaRefusal) as cm:
            providers.OllamaProvider("pinned:1", url=f"http://127.0.0.1:{port}", expected_digest=DG).extract("x" * 70000, prompt_version="t", prompt="x")
        self.assertEqual(cm.exception.code, "PROVIDER_REQUEST_TOO_LARGE")


if __name__ == "__main__":
    unittest.main()
