"""Bounded model assistance: deterministic first, abstain on ambiguity or missing support, gated and metered model
fallback whose answer must appear verbatim and once in the passage sent."""
import hashlib
import tempfile
import unittest

from v9.delta import assist, passages, providers
from v9.delta.contracts import DeltaRefusal
from v9.delta.measure import Meter
from v9.delta.store import DeltaStore

DOC = (b"<p>Liquidity</p><p>The facility provides an aggregate principal amount of $3.5 billion.</p>"
       b"<p>Cash interest paid was $1,534 million, capitalized.</p><p>Total cash interest paid 1,752 1,900.</p>"
       b"<p>Revenue was 529.8 and revenue was 530.1 in another table.</p>")


class FakeProvider:
    name = "ollama"; model_version = "pinned:1"; local = True

    def __init__(self, answer, quote=None):
        self.answer, self.quote, self.calls = answer, quote, []

    def extract(self, text, *, prompt_version, prompt):
        self.calls.append(text)
        c = {"value": self.answer} | ({"quote": self.quote} if self.quote is not None else {})
        return {"candidates": [c] if self.answer is not None else [], "provider": self.name, "model_version": self.model_version, "cost_usd": "0", "bytes_egressed": 0}


class Assist(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.ws = DeltaStore(self.tmp.name + "/ws")
        self.ws.put("TaskSetup", {"task_id": "task:assist", "customer_label": "owner-private-research", "issuers": ["X"], "as_of": "2026-10-30T00:00:00Z", "model_mapping": "canonical",
                                  "source_rights_policy": ["SEC_PUBLIC_FILING"], "local_storage_policy": {"root": self.tmp.name, "egress": "NONE"},
                                  "permitted_providers": [{"name": "ollama", "model_version": "pinned:1", "local": True}], "budget": {"max_cost_usd": "0", "max_operations": 2, "max_egress_bytes": 0},
                                  "language": "en", "created_at": "2026-10-30T00:00:00Z"}, op_id="assist:task:t1")
        self.gate = providers.ProviderGate(self.ws, self.ws.get("TaskSetup", "task:assist")); self.meter = Meter(self.ws, "task:assist", provider="ollama", model_version="pinned:1", prompt_version=assist.PROMPT_VERSION)
        self.view = passages.text_view(DOC)

    def tearDown(self):
        self.tmp.cleanup()

    def test_deterministic_single_value_with_exact_locator(self):
        r = assist.assist(self.view, {"metric": "facility", "patterns": [r"aggregate principal amount of \$([\d.]+) billion"]})
        self.assertEqual((r["status"], r["method"], r["value"]), ("EXTRACTED", "DETERMINISTIC", "3.5")); self.assertTrue(passages.verify_locator(DOC, r["locator"]))

    def test_ambiguous_abstains_and_never_asks_a_model(self):
        p = FakeProvider("529.8")
        r = assist.assist(self.view, {"metric": "revenue", "patterns": [r"[Rr]evenue was ([\d.]+)"]}, provider=p, gate=self.gate, meter=self.meter, allow_model=True, op_id="a1")
        self.assertEqual((r["status"], r["reason"]), ("ABSTAIN", "AMBIGUOUS")); self.assertEqual(p.calls, [])

    def test_model_disabled_by_default_sends_nothing(self):
        p = FakeProvider("1534")
        r = assist.assist(self.view, {"metric": "capint", "patterns": [], "anchors": ["capitalized"], "question": "q"}, provider=p, gate=self.gate, meter=self.meter, op_id="d1")
        self.assertEqual(r["status"], "ABSTAIN"); self.assertIn("MODEL_DISABLED", r["note"]); self.assertEqual(p.calls, []); self.assertEqual(self.ws.records("CostEvent"), [])

    def test_no_anchor_sends_nothing(self):
        p = FakeProvider("1")
        r = assist.assist(self.view, {"metric": "x", "patterns": [r"never (\d+)"], "anchors": ["dividend"], "question": "dividends?"}, provider=p, gate=self.gate, meter=self.meter, allow_model=True, op_id="a2")
        self.assertEqual(r["reason"], "NO_SUPPORTING_PASSAGE"); self.assertEqual(p.calls, [])

    def test_model_answer_must_be_in_the_passage(self):
        """R03-17a: the proposal needs its own exact quotation, located once in the text sent, with the number printed in it; a pass is
        a PROPOSED candidate (MODEL_PROPOSAL), never EXTRACTED and never labelled verified."""
        q = "Cash interest paid was $1,534 million"
        req = {"metric": "capint", "patterns": [], "anchors": ["capitalized"], "question": "capitalized interest paid?"}
        bad = assist.assist(self.view, req, provider=FakeProvider("1600", q), gate=self.gate, meter=self.meter, allow_model=True, op_id="a3")
        self.assertEqual(bad["reason"], "VALUE_NOT_IN_QUOTE")
        ok = assist.assist(self.view, req, provider=FakeProvider("1534", q), gate=self.gate, meter=self.meter, allow_model=True, op_id="a4")
        self.assertEqual((ok["status"], ok["method"], ok["value"], ok["support_review_status"]), ("PROPOSED", "MODEL_PROPOSAL", "1534", "MODEL_EXTRACTED"))
        self.assertEqual((ok["checks"]["QUOTE_LOCATED"], ok["checks"]["VALUE_IN_QUOTE"], ok["checks"]["MEASURE"]), ("PASS", "PASS", "UNCHECKED"))
        self.assertTrue(passages.verify_locator(DOC, ok["locator"])); self.assertEqual(len([c for c in self.ws.records("CostEvent")]), 2)

    def test_unparsed_model_output_abstains_and_is_metered(self):
        class Bad(FakeProvider):
            def extract(self, text, *, prompt_version, prompt):
                raise DeltaRefusal("UNPARSED_MODEL_OUTPUT", "no facts list")
        r = assist.assist(self.view, {"metric": "x", "patterns": [], "anchors": ["capitalized"], "question": "q"}, provider=Bad(None), gate=self.gate, meter=self.meter, allow_model=True, op_id="u1")
        self.assertEqual((r["status"], r["reason"]), ("ABSTAIN", "MODEL_OUTPUT_UNPARSED")); self.assertEqual(self.ws.records("CostEvent")[-1]["outcome"], "REFUSED")

    def test_budget_and_pinning_enforced(self):
        req = {"metric": "capint", "patterns": [], "anchors": ["capitalized"], "question": "q"}
        for i in range(2):
            assist.assist(self.view, req, provider=FakeProvider("1534"), gate=self.gate, meter=self.meter, allow_model=True, op_id=f"b{i}")
        with self.assertRaises(DeltaRefusal) as cm:
            assist.assist(self.view, req, provider=FakeProvider("1534"), gate=self.gate, meter=self.meter, allow_model=True, op_id="b3")
        self.assertEqual(cm.exception.code, "BUDGET_EXCEEDED")
        other = FakeProvider("1534"); other.model_version = "unpinned"
        with self.assertRaises(DeltaRefusal) as cm:
            assist.assist(self.view, req, provider=other, gate=self.gate, meter=self.meter, allow_model=True, op_id="b4")
        self.assertEqual(cm.exception.code, "MODEL_VERSION_NOT_PINNED")


if __name__ == "__main__":
    unittest.main()
