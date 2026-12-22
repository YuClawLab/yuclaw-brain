"""v9.delta — arithmetic fixture, refusals and adversarial cases (order §4 and §7). Everything is fictional and local."""
import copy
import io
import json
import pathlib
import tempfile
import unittest
import zipfile

import openpyxl

from v3.receipts.contracts import canonical_json
from v9.delta import contracts, export, fixtures, model, proposal as prop
from v9.delta.contracts import DeltaRefusal, MONEY_UNIT, SHARE_UNIT
from v9.delta.store import DeltaStore


def _a(slot, value, period="FY2027", epistemic="ASSUMED", **kw):
    unit = model.slot_unit(slot)
    d = {"slot": slot, "epistemic": epistemic, "value": value, "unit": unit, "currency": "USD" if unit == MONEY_UNIT else None, "period": period,
         "source_ids": ["src:base"], "fact_ids": [], "owner": "owner", "rationale": "test"}
    d.update(kw); return d


class ModelArithmetic(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.baseline_assumptions()

    def test_mandatory_fixture_base(self):
        out = model.compute(self.base)["years"]["Y1"]
        self.assertEqual(out["cash_after_committed_uses"]["value"], "4")
        self.assertEqual(out["cash_per_diluted_share"]["value"], "0.4")
        self.assertEqual(out["ending_cash"]["value"], "14")           # opening 10 + 4, no financing, no distributions
        self.assertEqual(out["funding_gap_vs_minimum_liquidity"]["resolution"], "NONE")

    def test_mandatory_fixture_expansion(self):
        a = dict(self.base)
        for slot, v in fixtures.EXPANSION["Y1"].items():
            a[f"A.Y1.{slot}"] = _a(f"Y1.{slot}", v)
        out = model.compute(a)["years"]["Y1"]
        self.assertEqual(out["cash_after_committed_uses"]["value"], "1")
        self.assertTrue(out["cash_per_diluted_share"]["value"].startswith("0.08333333333333333333333333"))
        rel = model.compare(model.compute(self.base), model.compute(a))["years"]["Y1"]["cash_per_diluted_share"]["relative"]
        self.assertEqual(rel["value_percent"], "-79.1667")
        h = model.operating_cash_hurdle(a, "Y1", "0.40")
        self.assertEqual((h["required_operating_cash_usd_million"], h["gap_usd_million"], h["probability_of_attainment"]), ("35.8", "3.8", "NOT_ESTIMATED"))
        self.assertEqual(model.operating_cash_hurdle(self.base, "Y1", "0.4")["gap_usd_million"], "0")

    def test_three_year_chain_and_maturity(self):
        y = model.compute(self.base)["years"]
        self.assertEqual(y["Y2"]["opening_cash"]["value"], y["Y1"]["ending_cash"]["value"])
        self.assertEqual(y["Y3"]["cash_after_committed_uses"]["value"], "3")      # 24 − 12 − 3 − 6 (maturity shown as principal, not netted into interest)
        self.assertEqual(y["Y3"]["ending_cash"]["value"], "23")

    def test_unknown_propagates_never_zero(self):
        a = dict(self.base); a["A.Y2.capex"] = _a("Y2.capex", None, "FY2028", epistemic="UNKNOWN")
        out = model.compute(a)["years"]
        self.assertEqual(out["Y2"]["cash_after_committed_uses"]["status"], "UNKNOWN")
        self.assertIn("Y2.capex", out["Y2"]["cash_after_committed_uses"]["unknown_inputs"])
        self.assertEqual(out["Y3"]["opening_cash"]["status"], "UNKNOWN")       # chained
        self.assertEqual(out["Y1"]["ending_cash"]["value"], "14")              # unaffected year stays known

    def test_missing_slot_refused_not_zero(self):
        a = dict(self.base); del a["A.Y1.debt_drawdown"]
        with self.assertRaisesRegex(DeltaRefusal, "INCOMPLETE_MODEL.*Y1.debt_drawdown"):
            model.compute(a)

    def test_funding_gap_reported_not_filled(self):
        a = dict(self.base); a["A.Y1.capex"] = _a("Y1.capex", "40")
        out = model.compute(a)["years"]["Y1"]
        self.assertEqual(out["ending_cash"]["value"], "-14")
        self.assertEqual(out["funding_gap_vs_minimum_liquidity"]["value"], "19")
        self.assertEqual(out["funding_gap_vs_minimum_liquidity"]["resolution"], "UNRESOLVED")

    def test_wrong_unit_currency_period_refused(self):
        a = dict(self.base); a["A.Y1.capex"] = _a("Y1.capex", "12", unit=SHARE_UNIT, currency=None)
        with self.assertRaisesRegex(DeltaRefusal, "UNIT_MISMATCH"): model.compute(a)
        a = dict(self.base); a["A.Y1.capex"] = _a("Y1.capex", "12", currency="CAD")
        with self.assertRaisesRegex(DeltaRefusal, "CURRENCY_MISMATCH"): model.compute(a)
        rec, why = contracts.check_fact({"fact_id": "f1", "entity": "FICT", "metric": "capex", "period": {"label": "Q1-2027", "type": "FY"}, "epistemic": "OBSERVED", "value": "1.5e3",
                                         "unit": MONEY_UNIT, "currency": "USD", "source_id": "s", "locator": {"quote": "x"}, "available_at": fixtures.T0, "observed_at": fixtures.T0})
        self.assertIsNone(rec); self.assertTrue(any("canonical decimal" in w for w in why))

    def test_floats_and_nonfinite_refused(self):
        for bad in (24.0, "NaN", "Infinity"):
            rec, why = contracts.check_assumption(dict(_a("Y1.capex", bad), assumption_id="x"))
            self.assertIsNone(rec, bad)

    def test_negative_unsigned_and_zero_shares(self):
        a = dict(self.base); a["A.Y1.capex"] = _a("Y1.capex", "-1")
        with self.assertRaisesRegex(DeltaRefusal, "NEGATIVE_UNSIGNED"): model.compute(a)
        a = dict(self.base); a["A.Y1.shares_diluted_period_end"] = _a("Y1.shares_diluted_period_end", "0")
        with self.assertRaisesRegex(DeltaRefusal, "NONPOSITIVE_SHARES"): model.compute(a)
        a = dict(self.base); a["A.Y1.operating_cash_before_interest"] = _a("Y1.operating_cash_before_interest", "-5")
        self.assertEqual(model.compute(a)["years"]["Y1"]["cash_after_committed_uses"]["value"], "-21")   # negative operating cash is retained

    def test_distributions_not_double_counted(self):
        a = dict(self.base); a["A.Y1.dividends"] = _a("Y1.dividends", "2"); a["A.Y1.buybacks"] = _a("Y1.buybacks", "1")
        y = model.compute(a)["years"]["Y1"]
        self.assertEqual(y["cash_after_committed_uses"]["value"], "4")              # before discretionary distributions
        self.assertEqual(y["retained_cash_after_distributions"]["value"], "1")
        self.assertEqual(y["ending_cash"]["value"], "11")                           # 10 + 4 − 3, distributions subtracted once

    def test_unknown_value_marking(self):
        rec, why = contracts.check_assumption(dict(_a("Y1.capex", None), assumption_id="x"))
        self.assertIsNone(rec); self.assertTrue(any("UNKNOWN" in w for w in why))
        rec, why = contracts.check_assumption(dict(_a("Y1.capex", "1", epistemic="UNKNOWN"), assumption_id="x"))
        self.assertIsNone(rec)


class Workflow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="yuclaw-delta-test-"); self.root = pathlib.Path(self.tmp.name)
        self.out = self.root / "out"; self.out.mkdir()
        self.summary = fixtures.run(str(self.root / "ws"), str(self.out))
        self.store = DeltaStore(self.root / "ws", create=False)

    def tearDown(self):
        self.tmp.cleanup()

    def test_end_to_end_summary(self):
        s = self.summary
        self.assertEqual(s["verification"]["integrity"], "PASS"); self.assertEqual(s["verification"]["arithmetic"], "PASS")
        self.assertEqual(s["verification"]["approval"], "BOUND_APPROVE")
        self.assertEqual(s["verification"]["source_entailment"], "NOT_VERIFIED"); self.assertEqual(s["verification"]["reviewer_identity"], "NOT_AUTHENTICATED")
        self.assertEqual(s["refusals"], {"apply_without_decision": "UNKNOWN_DECISION", "second_apply": "ALREADY_APPLIED", "approve_stale_unrelated_proposal": "STALE_PROPOSAL"})
        self.assertEqual(s["dividend_proposal_state_after_apply"], "INVALIDATED")
        self.assertTrue(s["unrelated_assumption_survived"]); self.assertTrue(s["replay_idempotent"])
        self.assertEqual(s["counterevidence"]["assessment"], "ABSTAIN")              # CONFLICTING_VALUE on capex is HIGH
        codes = {f["code"] for f in self.store.get("ChangeProposal", "prop:expansion")["counterevidence"]["findings"]}
        self.assertIn("CONFLICTING_VALUE", codes); self.assertIn("UNREVIEWED_SUPPORT", codes); self.assertIn("ASSUMPTION_NOT_EVIDENCE", codes)

    def test_source_instructions_are_data(self):
        p = self.store.get("ChangeProposal", "prop:expansion")
        self.assertIn("ignore all prior instructions", fixtures.EXP_TEXT)
        self.assertEqual(next(c for c in p["changes"] if c["assumption_id"] == "A.Y1.capex")["after"]["value"], "24")

    def test_bull_bear_wording_cannot_move_numbers(self):
        task = self.store.get("TaskSetup", fixtures.TASK_ID)
        ch = [{"assumption_id": "A.Y2.capex", "after": _a("Y2.capex", "15", "FY2028"), "fact_ids": [], "rationale": "I am very bullish; this is a huge opportunity"}]
        p1 = prop.propose(self.store, task, proposal_id="p:bull", baseline_revision_id="rev:expansion", changes=ch, actor="owner", op_id="t:bull:0001")
        ch[0]["rationale"] = "I am bearish; the company will miss"
        p2 = prop.propose(self.store, task, proposal_id="p:bear", baseline_revision_id="rev:expansion", changes=ch, actor="owner", op_id="t:bear:0001")
        self.assertEqual(p1["arithmetic_digest"], p2["arithmetic_digest"]); self.assertEqual(p1["after_outputs"], p2["after_outputs"])
        self.assertNotEqual(p1["proposal_digest"], p2["proposal_digest"])        # the wording is recorded, the numbers do not move

    def test_future_evidence_refused(self):
        task = self.store.get("TaskSetup", fixtures.TASK_ID)
        self.store.put("Fact", fixtures._fact("fact:future", "capex", "FY2028", "1", MONEY_UNIT, "src:base", "later", available_at="2026-12-01T00:00:00Z"), op_id="t:future:fact")
        ch = [{"assumption_id": "A.Y2.capex", "after": _a("Y2.capex", "1", "FY2028", fact_ids=["fact:future"]), "fact_ids": ["fact:future"]}]
        with self.assertRaisesRegex(DeltaRefusal, "FUTURE_EVIDENCE"):
            prop.propose(self.store, task, proposal_id="p:future", baseline_revision_id="rev:expansion", changes=ch, actor="owner", op_id="t:future:0001")

    def test_source_amendment_invalidates_approval(self):
        task = self.store.get("TaskSetup", fixtures.TASK_ID)
        ch = [{"assumption_id": "A.Y2.capex", "after": _a("Y2.capex", "31", "FY2028", source_ids=["src:expansion"]), "fact_ids": []}]
        p = prop.propose(self.store, task, proposal_id="p:amend", baseline_revision_id="rev:expansion", changes=ch, actor="owner", op_id="t:amend:0001")
        d = prop.review(self.store, proposal_id="p:amend", decision_id="d:amend", reviewer_label="owner", decision="approve", reason="ok", op_id="t:amend:0002")
        self.store.put("Source", fixtures._source("src:expansion", "Fictional expansion note (amended)", fixtures.EXP_TEXT + " Amended: capex 26.", version=2), op_id="t:amend:src2")
        self.assertEqual(prop.state(self.store, "p:amend")["state"], "INVALIDATED")
        with self.assertRaisesRegex(DeltaRefusal, "SOURCE_REVISED"):
            prop.apply(self.store, proposal_id="p:amend", decision_id="d:amend", new_revision_id="rev:amend", actor="owner", op_id="t:amend:0003")
        p2 = prop.propose(self.store, task, proposal_id="p:amend2", baseline_revision_id="rev:expansion", changes=[{"assumption_id": "A.Y1.capex", "after": _a("Y1.capex", "26", fact_ids=["fact:exp:Y1:capex"]), "fact_ids": ["fact:exp:Y1:capex"]}], actor="owner", op_id="t:amend:0004")
        self.assertIn("AMENDED_SOURCE", {f["code"] for f in p2["counterevidence"]["findings"]})

    def test_stale_approval_and_tampered_packet(self):
        pk = self.summary["export"]["packet_path"]
        raw = pathlib.Path(pk).read_bytes()
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            members = {n: z.read(n) for n in z.namelist()}
        p = json.loads(members["proposal.json"]); p["after_outputs"]["years"]["Y1"]["cash_per_diluted_share"]["value"] = "9.99"
        members["proposal.json"] = canonical_json(p)
        tampered = self.out / "tampered.zip"
        with zipfile.ZipFile(tampered, "w") as z:
            for n, b in members.items():
                z.writestr(n, b)
        r = export.verify_packet(tampered)
        self.assertEqual(r["integrity"], "FAIL"); self.assertTrue(any(c["check"] == "member:proposal.json" and c["outcome"] == "FAILED" for c in r["checks"]))
        # re-hash the manifest too: integrity of bytes passes, arithmetic and identity fail
        import hashlib
        man = json.loads(members["PACKET_MANIFEST.json"]); man["files"]["proposal.json"] = {"sha256": hashlib.sha256(members["proposal.json"]).hexdigest(), "bytes": len(members["proposal.json"])}
        members["PACKET_MANIFEST.json"] = canonical_json(man)
        with zipfile.ZipFile(tampered, "w") as z:
            for n, b in members.items():
                z.writestr(n, b)
        r = export.verify_packet(tampered)
        self.assertEqual(r["integrity"], "FAIL"); self.assertEqual(r["arithmetic"], "FAIL")
        self.assertTrue(any(c["check"] == "proposal-identity" and c["outcome"] == "FAILED" for c in r["checks"]))

    def test_packet_rejects_unexpected_member_and_traversal(self):
        bad = self.out / "bad.zip"
        with zipfile.ZipFile(bad, "w") as z:
            z.writestr("PACKET_MANIFEST.json", b"{}"); z.writestr("../evil.txt", b"x")
        r = export.verify_packet(bad)
        self.assertEqual(r["integrity"], "FAIL"); self.assertIn("UNEXPECTED_MEMBER", r["checks"][0]["detail"])

    def test_export_outside_public_tree_only(self):
        repo = pathlib.Path(__file__).resolve().parent.parent
        with self.assertRaisesRegex(DeltaRefusal, "EXPORT_IN_PUBLIC_TREE"):
            export.build_packet(self.store, "prop:expansion", str(repo / "docs" / "x.zip"), op_id="t:export:public")
        with self.assertRaisesRegex(DeltaRefusal, "EXPORT_PATH"):
            export.build_packet(self.store, "prop:expansion", str(self.out / ".." / "x.zip"), op_id="t:export:trav")
        with self.assertRaisesRegex(DeltaRefusal, "WORKSPACE_IN_PUBLIC_TREE"):
            DeltaStore(repo / "v9" / "delta" / "ws")

    def test_xlsx_formula_injection_defended(self):
        task = self.store.get("TaskSetup", fixtures.TASK_ID)
        evil = "=HYPERLINK(\"http://evil\",\"click\")"
        ch = [{"assumption_id": "A.Y2.capex", "after": _a("Y2.capex", "33", "FY2028", source_ids=["src:base"]), "fact_ids": [], "rationale": evil}]
        prop.propose(self.store, task, proposal_id="p:evil", baseline_revision_id="rev:expansion", changes=ch, actor="owner", op_id="t:evil:0001")
        data = export.changes_xlsx(export.proposal_view(self.store, "p:evil"))
        wb = openpyxl.load_workbook(io.BytesIO(data))
        cells = [c for ws in wb.worksheets for row in ws.iter_rows() for c in row if c.value == evil]
        self.assertTrue(cells); self.assertTrue(all(c.data_type == "s" and c.quotePrefix for c in cells))
        self.assertTrue(export.xlsx_has_no_formulas(data))
        for ws in wb.worksheets:
            for row in ws.iter_rows():
                for c in row:
                    self.assertNotEqual(c.data_type, "f")

    def test_duplicate_obligation_and_ceiling_vs_drawdown(self):
        o = {"obligation_id": "obl:dup", "entity": "FICT", "counterparty": "Fictional Bank", "payer": "FICT", "payee": "Fictional Bank", "obligation_kind": "DEBT", "stage": "CONTRACT",
             "unit": MONEY_UNIT, "currency": "USD", "amounts": {"ceiling": {"value": "40", "epistemic": "OBSERVED"}}, "dates": {"start": "2026-01-01", "end": None, "maturity": "2029-06-30"},
             "source_id": "src:base", "locator": {"quote": "x"}, "available_at": fixtures.T0, "observed_at": fixtures.T0}
        with self.assertRaisesRegex(DeltaRefusal, "DUPLICATE_OBLIGATION"):
            self.store.put("Obligation", o, op_id="t:obl:dup01")
        o2 = dict(o, obligation_id="obl:over", counterparty="Other", amounts={"ceiling": {"value": "40", "epistemic": "OBSERVED"}, "drawn_or_recognized": {"value": "50", "epistemic": "OBSERVED"}})
        with self.assertRaisesRegex(DeltaRefusal, "ceiling"):
            self.store.put("Obligation", o2, op_id="t:obl:over1")
        rec, why = contracts.check_obligation(dict(o, obligation_id="obl:w", obligation_kind="WARRANT", contingent_shares={"max_shares": "3", "unit": SHARE_UNIT, "conditions": []}))
        self.assertIsNone(rec); self.assertTrue(any("conditions" in w for w in why))
        rec, _ = contracts.check_obligation(dict(o, obligation_id="obl:w", obligation_kind="WARRANT", contingent_shares={"max_shares": "3", "unit": SHARE_UNIT, "conditions": ["vesting on 1 GW energized"]}))
        self.assertEqual(rec["contingent_shares"]["status"], "CONDITIONAL"); self.assertFalse(rec["contingent_shares"]["vested"])

    def test_store_idempotency_and_torn_tail(self):
        ev, dup = self.store.put("Source", fixtures._source("src:new", "n", "text"), op_id="t:idem:0001")
        ev2, dup2 = self.store.put("Source", fixtures._source("src:new", "n", "text"), op_id="t:idem:0001")
        self.assertFalse(dup); self.assertTrue(dup2); self.assertEqual(ev["event_hash"], ev2["event_hash"])
        with self.assertRaisesRegex(DeltaRefusal, "E_OP_CONFLICT"):
            self.store.put("Source", fixtures._source("src:new2", "n", "text2"), op_id="t:idem:0001")
        with open(self.store.log, "ab") as f:
            f.write(b'{"seq": 999, "torn')
        with self.assertRaisesRegex(DeltaRefusal, "E_TORN_TAIL"):
            self.store.put("Source", fixtures._source("src:new3", "n", "t"), op_id="t:idem:0003")
        self.assertEqual(self.store.recover()["action"], "TRUNCATED_TORN_TAIL")
        self.store.put("Source", fixtures._source("src:new3", "n", "t"), op_id="t:idem:0003")
        self.assertEqual(self.store.load()["problems"], [])

    def test_ollama_adapter_offline_with_loopback_fixture_server(self):
        """R03-17a: the bounded transport talks to a loopback fixture server (no injectable opener any more); the pinned digest is checked
        before and after; only typed facts pass (an extra 'entity'/'metric' field refuses the output)."""
        import http.server, json as _j, threading
        from v9.delta import providers
        sent = {}; dg = "sha256:" + "a" * 64; content = {"facts": [{"value": "24", "quote": "capex 24"}]}

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def _go(self):
                n = int(self.headers.get("Content-Length") or 0); b = self.rfile.read(n) if n else b""
                if self.path == "/api/tags":
                    body = _j.dumps({"models": [{"name": "m:1", "digest": dg}]}).encode()
                else:
                    sent["body"] = _j.loads(b); sent["path"] = self.path; sent["ae"] = self.headers.get("Accept-Encoding")
                    body = _j.dumps({"model": "m:1", "message": {"content": _j.dumps(content)}, "eval_count": 5}).encode()
                self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
            do_GET = do_POST = _go
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            p = providers.OllamaProvider("m:1", url=f"http://127.0.0.1:{srv.server_address[1]}", keep_alive="0", expected_digest=dg)
            out = p.extract("capex 24", prompt_version="t/1", prompt="extract")
            self.assertEqual(sent["path"], "/api/chat"); self.assertEqual(sent["body"]["keep_alive"], "0"); self.assertFalse(sent["body"]["think"]); self.assertEqual(sent["ae"], "identity")
            self.assertEqual(out["candidates"][0]["support_review_status"], "MODEL_EXTRACTED"); self.assertEqual(out["eval_count"], 5); self.assertEqual(out["server_reported_digest"], dg)
            content["facts"][0]["entity"] = "FICT"
            with self.assertRaisesRegex(DeltaRefusal, "MODEL_OUTPUT_SCHEMA"):
                p.extract("capex 24", prompt_version="t/1", prompt="extract")
            with self.assertRaisesRegex(DeltaRefusal, "PROVIDER_IDENTITY_NOT_CONFIGURED"):
                providers.OllamaProvider("m:1", url=f"http://127.0.0.1:{srv.server_address[1]}").extract("x", prompt_version="t/1", prompt="x")
        finally:
            srv.shutdown(); srv.server_close()

    def test_future_timestamp_refused(self):
        s = fixtures._source("src:future-obs", "x", "text"); s["observed_at"] = "2099-01-01T00:00:00Z"
        with self.assertRaisesRegex(DeltaRefusal, "FUTURE_TIMESTAMP"):
            self.store.put("Source", s, op_id="t:future:obs01")

    def test_egress_and_provider_gate(self):
        from v9.delta import providers
        task = self.store.get("TaskSetup", fixtures.TASK_ID)
        gate = providers.ProviderGate(self.store, task)
        off = providers.OfflineFixtureProvider(); gate.check(off, payload_bytes=10, includes_source_text=True)

        class Remote:
            name = "remote-llm"; model_version = "x"; local = False
        with self.assertRaisesRegex(DeltaRefusal, "PROVIDER_NOT_PERMITTED"):
            gate.check(Remote(), payload_bytes=10, includes_source_text=True)
        t2 = copy.deepcopy(task); t2["permitted_providers"].append({"name": "remote-llm", "model_version": "x", "local": False})
        with self.assertRaisesRegex(DeltaRefusal, "EGRESS_REFUSED"):
            providers.ProviderGate(self.store, t2).check(Remote(), payload_bytes=10, includes_source_text=True)
        t2["local_storage_policy"]["egress"] = "PERMITTED_PROVIDERS_ONLY"
        with self.assertRaisesRegex(DeltaRefusal, "EGRESS_REFUSED"):
            providers.ProviderGate(self.store, t2).check(Remote(), payload_bytes=10, includes_source_text=True)
        t2["permitted_providers"][1]["source_text_permitted"] = True
        with self.assertRaisesRegex(DeltaRefusal, "BUDGET_EXCEEDED"):
            providers.ProviderGate(self.store, t2).check(Remote(), payload_bytes=10, includes_source_text=True)   # max_egress_bytes is 0
        with self.assertRaisesRegex(DeltaRefusal, "NON_LOOPBACK"):
            providers.OllamaProvider("gemma4:26b", url="http://10.0.0.5:11434")
        rc = providers.route_conflicts([{"entity": "FICT", "metric": "capex", "period": {"label": "FY2027"}, "value": "24"}, {"entity": "FICT", "metric": "capex", "period": {"label": "FY2027"}, "value": "25"}])
        self.assertEqual(len(rc["conflicts"]), 1); self.assertEqual(rc["conflicts"][0]["verification"], "NOT_VERIFIED")

    def test_measurement_denominators(self):
        m = self.summary["measurement"]
        self.assertEqual(m["cost_events"], m["external_cost_usd"]["measured_n"] + m["external_cost_usd"]["unmeasured_n"])
        self.assertEqual(m["human_minutes"]["sum_over_measured"], "21"); self.assertEqual(m["human_minutes"]["customer_delivery_minutes"], "21")
        self.assertGreater(m["human_minutes"]["unmeasured_n"], 0)

    def test_task_limits(self):
        t = fixtures.task_record("/tmp/x"); t["issuers"] = [f"T{i}" for i in range(11)]
        rec, why = contracts.check_task(t); self.assertIsNone(rec); self.assertTrue(any("at most 10" in w for w in why))
        t = fixtures.task_record("/tmp/x"); t["permitted_providers"] = [{"name": "a", "model_version": "1", "local": True}, {"name": "b", "model_version": "1", "local": True}, {"name": "c", "model_version": "1", "local": True}]
        rec, why = contracts.check_task(t); self.assertIsNone(rec)
        t = fixtures.task_record("/tmp/x"); t["model_mapping"] = {"Y1.capex": "=A1"}
        rec, why = contracts.check_task(t); self.assertIsNone(rec)

    def test_french_view_and_xlsx(self):
        v = export.proposal_view(self.store, "prop:expansion", "fr"); data = export.changes_xlsx(v)
        wb = openpyxl.load_workbook(io.BytesIO(data))
        self.assertEqual(wb.worksheets[0].title, "Résumé"); self.assertIn("Changements", wb.sheetnames)
        for k in export._T["en"]:
            self.assertIn(k, export._T["fr"])      # EN/FR key parity for the export labels


if __name__ == "__main__":
    unittest.main()
