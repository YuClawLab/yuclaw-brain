"""R03-52 xp (XP-PROVIDER-LOCKED-01; lead order item 1): the model-provider path driven end to end against LOCAL stand-ins only (an owned,
disposable listener on 127.0.0.1 that this test starts and stops; nothing leaves the machine; no real model, no cost).

Through assist() + ProviderGate + Meter + OllamaProvider, with source text:
  * destination: only a literal loopback address is accepted; anything else is refused when the adapter is built (nothing sent);
  * disclosure: what the stand-in received is byte-for-byte the text whose digest and disclosure the result records;
  * identity: a digest other than the configured one -> refused before /api/chat (the stand-in sees only /api/tags);
  * limits: a request over the adapter's limit is refused before any connection;
  * response type: content that is not the expected JSON -> an abstention, never a value; a well-formed answer whose quotation is not in
    the text sent -> an abstention (QUOTE_NOT_LOCATED);
  * offline mode: a non-local provider is refused before any connection;
  * locked mode (the server's outbound lock applied in a fresh process): FIXED here. Before, the gate let the call through and the kernel
    refused the connection (a PROVIDER_UNREACHABLE abstention that said "not reachable"); now the gate refuses first, with the existing code
    EGRESS_REFUSED, and no connection is attempted;
  * in every refused case nothing that was to be sent is kept for later: no file under the workspace or the process's working folder
    holds the text, and no CostEvent carries it (no queued transmission).
Expected values written by hand."""
import hashlib
import http.server
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import unittest

from v9.delta import assist, passages, providers
from v9.delta.contracts import DeltaRefusal
from v9.delta.measure import Meter
from v9.delta.store import DeltaStore

ROOT = pathlib.Path(__file__).resolve().parents[1]
DG = "sha256:" + "ab" * 32
CANARY = "ZZPROVCANARY5521"
DOC = (b"<p>Liquidity</p><p>Cash interest paid was $1,534 million, capitalized. " + CANARY.encode() + b"</p>")
REQ = {"metric": "capint", "patterns": [], "anchors": ["capitalized"], "question": "How much interest was capitalized?"}


class StandIn:
    """The owned disposable listener: records every request (path and body) and answers as told."""
    def __init__(self, chat_content='{"facts":[{"value":"1534","quote":"Cash interest paid was $1,534 million"}]}', digest=DG):
        outer = self; self.seen = []

        class H(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            def log_message(self, *a): pass
            def _go(self):
                n = int(self.headers.get("Content-Length") or 0); body = self.rfile.read(n) if n else b""
                outer.seen.append((self.path, body))
                out = json.dumps({"models": [{"name": "pinned:1", "digest": digest}]} if self.path == "/api/tags" else
                                 {"model": "pinned:1", "message": {"content": chat_content}}).encode()
                self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)
            do_GET = do_POST = _go
        self.h = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); self.h.daemon_threads = True; self.port = self.h.server_address[1]
        self.t = threading.Thread(target=self.h.serve_forever, daemon=True); self.t.start()

    def close(self):
        self.h.shutdown(); self.h.server_close(); self.t.join(10)


def _task(store, root, *, egress="NONE", local=True):
    store.put("TaskSetup", {"task_id": "task:p", "customer_label": "fictional", "issuers": ["ZZNR"], "as_of": "2026-12-21T00:00:00Z", "model_mapping": "canonical",
                            "source_rights_policy": ["SEC_PUBLIC_FILING"], "local_storage_policy": {"root": str(root), "egress": egress},
                            "permitted_providers": [{"name": "ollama", "model_version": "pinned:1", "local": local, "source_text_permitted": True}],
                            "budget": {"max_cost_usd": "0", "max_operations": 5, "max_egress_bytes": 100000}, "language": "en", "created_at": "2026-12-21T00:00:00Z"}, op_id="provider-task:p")
    return providers.ProviderGate(store, store.get("TaskSetup", "task:p")), Meter(store, "task:p", provider="ollama", model_version="pinned:1", prompt_version=assist.PROMPT_VERSION)


def _files_holding(root, needle: bytes) -> list:
    out = []
    for dp, _dn, fn in os.walk(root):
        for f in fn:
            p = pathlib.Path(dp) / f
            try:
                if needle in p.read_bytes():
                    out.append(str(p))
            except OSError:
                pass
    return out


class LocalPath(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.store = DeltaStore(self.tmp.name + "/ws"); self.gate, self.meter = _task(self.store, self.tmp.name)
        self.view = passages.text_view(DOC)

    def tearDown(self):
        self.tmp.cleanup()

    def run_with(self, s, op, **kw):
        p = providers.OllamaProvider("pinned:1", url=f"http://127.0.0.1:{s.port}", expected_digest=kw.pop("expected", DG), **kw)
        return assist.assist(self.view, REQ, provider=p, gate=self.gate, meter=self.meter, allow_model=True, op_id=op)

    def test_disclosed_text_is_exactly_what_the_stand_in_received(self):
        s = StandIn()
        try:
            r = self.run_with(s, "ok1")
        finally:
            s.close()
        self.assertEqual(r["status"], "PROPOSED"); self.assertEqual(r["value"], "1534")
        chat = [b for p, b in s.seen if p == "/api/chat"]; self.assertEqual(len(chat), 1)
        sent = json.loads(chat[0])["messages"][-1]["content"]
        self.assertEqual(hashlib.sha256(sent.encode("utf-8")).hexdigest(), r["sent_sha256"])
        self.assertIn(CANARY, sent)                                       # the source text was sent, as the task permits
        self.assertEqual(r["support_review_status"], "MODEL_EXTRACTED")   # a proposal, never an accepted fact

    def test_destination_must_be_a_literal_loopback_address(self):
        for u in ("http://localhost.example:11434", "http://10.0.0.5:11434", "https://127.0.0.1:11434", "http://127.0.0.1.nip.io:11434"):
            with self.assertRaises(DeltaRefusal, msg=u):
                providers.OllamaProvider("pinned:1", url=u, expected_digest=DG)

    def test_identity_mismatch_sends_no_text(self):
        s = StandIn(digest="sha256:" + "cd" * 32)
        try:
            r = self.run_with(s, "id1")
        finally:
            s.close()
        self.assertEqual((r["status"], r.get("code")), ("ABSTAIN", "PROVIDER_IDENTITY_MISMATCH"))
        self.assertEqual([p for p, _ in s.seen], ["/api/tags"]); self.assertFalse(any(CANARY.encode() in b for _, b in s.seen))

    def test_over_the_limit_is_refused_before_any_connection(self):
        s = StandIn()
        try:
            p = providers.OllamaProvider("pinned:1", url=f"http://127.0.0.1:{s.port}", expected_digest=DG)
            with self.assertRaises(DeltaRefusal) as cm:
                p.extract("x" * (p.LIMITS["request_body"] + 1), prompt_version="t", prompt="x")
        finally:
            s.close()
        self.assertEqual(cm.exception.code, "PROVIDER_REQUEST_TOO_LARGE"); self.assertEqual(s.seen, [])

    def test_wrong_response_type_and_unlocated_quote_abstain(self):
        for content, why in (("Sure! The answer is 1534.", "MODEL_OUTPUT_UNPARSED"), ('{"facts":[{"value":"1534","quote":"interest of 1,534 was paid"}]}', "QUOTE_NOT_LOCATED")):
            s = StandIn(chat_content=content)
            try:
                r = self.run_with(s, "rt-" + why)
            finally:
                s.close()
            self.assertEqual((r["status"], r["reason"]), ("ABSTAIN", why)); self.assertNotIn("value", r)

    def test_offline_mode_refuses_a_remote_provider_before_any_connection(self):
        class Remote:
            name = "ollama"; model_version = "pinned:1"; local = False
            def extract(self, *a, **k): raise AssertionError("called")
        gate, meter = _task(DeltaStore(self.tmp.name + "/ws-remote"), self.tmp.name, egress="PERMITTED_PROVIDERS_ONLY", local=False)
        os.environ["YUCLAW_OFFLINE"] = "1"
        try:
            with self.assertRaises(DeltaRefusal) as cm:
                assist.assist(self.view, REQ, provider=Remote(), gate=gate, meter=meter, allow_model=True, op_id="off1")
        finally:
            os.environ.pop("YUCLAW_OFFLINE", None)
        self.assertEqual(cm.exception.code, "EGRESS_REFUSED")
        self.assertEqual(_files_holding(self.tmp.name, CANARY.encode()), [])
        self.assertEqual([c for c in self.store.records("CostEvent") if CANARY in json.dumps(c)], [])


CHILD = r'''
import json, os, sys, pathlib
from v9.delta import netlock, assist, passages, providers
from v9.delta.contracts import DeltaRefusal
from v9.delta.measure import Meter
from v9.delta.store import DeltaStore
port, tmp, canary = int(sys.argv[1]), sys.argv[2], sys.argv[3]
st = netlock.apply(0)
sys.path.insert(0, sys.argv[4]); import test_v10_r0352_xp_provider_local as T
store = DeltaStore(tmp + "/ws"); gate, meter = T._task(store, tmp)
p = providers.OllamaProvider("pinned:1", url=f"http://127.0.0.1:{port}", expected_digest=T.DG)
try:
    r = assist.assist(passages.text_view(T.DOC), T.REQ, provider=p, gate=gate, meter=meter, allow_model=True, op_id="lock1")
    out = {"outcome": "RETURNED", "status": r.get("status"), "code": r.get("code")}
except DeltaRefusal as exc:
    out = {"outcome": "REFUSED", "code": exc.code}
out["locked"] = netlock.locked(); out["cost_events_with_text"] = sum(1 for c in store.records("CostEvent") if canary in json.dumps(c))
print(json.dumps(out))
'''


class LockedMode(unittest.TestCase):
    def test_locked_process_refuses_before_connecting_and_keeps_nothing(self):
        s = StandIn()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                r = subprocess.run([sys.executable, "-B", "-c", CHILD, str(s.port), tmp, CANARY, str(ROOT / "tests")], capture_output=True, text=True, timeout=120, cwd=tmp,
                                   env={k: v for k, v in os.environ.items() if k != "YUCLAW_OFFLINE"} | {"PYTHONPATH": os.pathsep.join([str(ROOT)] + [x for x in [os.environ.get("PYTHONPATH")] if x])})
                if "egress lock is implemented for Linux" in r.stderr:
                    self.skipTest("the outbound lock exists on Linux aarch64/x86_64 only")
                self.assertEqual(r.returncode, 0, r.stderr[-1500:])
                out = json.loads(r.stdout.strip().splitlines()[-1]); left = _files_holding(tmp, CANARY.encode())
        finally:
            s.close()
        self.assertTrue(out["locked"])
        self.assertEqual((out["outcome"], out["code"]), ("REFUSED", "EGRESS_REFUSED"), "the gate let a model call through in a locked process")
        self.assertEqual(s.seen, []); self.assertEqual(left, []); self.assertEqual(out["cost_events_with_text"], 0)


if __name__ == "__main__":
    unittest.main()
