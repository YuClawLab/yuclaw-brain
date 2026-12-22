"""B03 fact review + queue, XOM-style successor identity (fictional fixtures, no network)."""
import io
import pathlib
import tempfile
import unittest

import openpyxl

from v9.delta import fixtures, identity, proposal as prop, review
from v9.delta.contracts import DeltaRefusal, MONEY_UNIT
from v9.delta.store import DeltaStore


class FactReviewFlow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); root = pathlib.Path(self.tmp.name); (root / "out").mkdir()
        fixtures.run(str(root / "ws"), str(root / "out")); self.st = DeltaStore(root / "ws", create=False)

    def tearDown(self):
        self.tmp.cleanup()

    def test_queue_lists_passages_and_never_approves(self):
        q = review.queue(self.st, entity="FICT")
        self.assertEqual(q["count"], 18); self.assertEqual(q["owner_labels_recorded"], 0)
        it = next(i for i in q["items"] if i["fact_id"] == "fact:exp:Y1:capex")
        self.assertEqual((it["proposed_value"], it["unit"], it["period"]["label"]), ("24", MONEY_UNIT, "FY2027"))
        self.assertEqual(it["passage"], "capex 24"); self.assertTrue(any("not yet confirmed" in u or "UNREVIEWED" in u or "confirm" in u for u in it["uncertainty"]) or it["current_status"] == "UNREVIEWED")
        self.assertEqual(self.st.records("FactReview"), [])
        wb = openpyxl.load_workbook(io.BytesIO(review.queue_xlsx(q))); self.assertEqual(wb.active.cell(1, 16).value, "DECISION (owner)")

    def test_review_binds_bytes_and_changes_counterevidence(self):
        v = review.record(self.st, fact_id="fact:alt:Y1:capex", decision="REJECTED", reviewer_label="fixture", reviewer_role="TEST_FIXTURE", reason="fixture", error_codes=["NOT_SUPPORTED_BY_SOURCE"], op_id="t:frv:0001")
        self.assertFalse(v["counts_as_evaluation_label"]); self.assertEqual(review.effective(self.st, self.st.get("Fact", "fact:alt:Y1:capex"))["status"], "DISPUTED")
        with self.assertRaisesRegex(DeltaRefusal, "error class"):
            review.record(self.st, fact_id="fact:exp:Y1:capex", decision="CORRECTED", corrected_value="25", reviewer_label="f", reviewer_role="TEST_FIXTURE", reason="x", op_id="t:frv:0002")
        review.record(self.st, fact_id="fact:exp:Y2:capex", decision="CORRECTED", corrected_value="31", error_codes=["WRONG_VALUE"], reviewer_label="f", reviewer_role="TEST_FIXTURE", reason="x", op_id="t:frv:0003")
        task = self.st.get("TaskSetup", fixtures.TASK_ID)
        p = prop.propose(self.st, task, proposal_id="p:corr", baseline_revision_id="rev:expansion", actor="owner", op_id="t:frv:prop",
                         changes=[{"assumption_id": "A.Y2.capex", "after": fixtures._assumption("Y2.capex", "29", period="FY2028", source_ids=["src:expansion"], fact_ids=["fact:exp:Y2:capex"]), "fact_ids": ["fact:exp:Y2:capex"]}])
        self.assertIn("CORRECTED_FACT_DIFFERS", {f["code"] for f in p["counterevidence"]["findings"]})
        self.assertEqual(review.queue(self.st, entity="FICT")["already_reviewed_skipped"], 2)

    def test_stale_review_refused(self):
        f = self.st.get("Fact", "fact:alt:Y1:capex")
        with self.assertRaisesRegex(DeltaRefusal, "STALE_FACT_REVIEW"):
            self.st.put("FactReview", {"review_id": "frv:x", "fact_id": f["fact_id"], "fact_record_id": "0" * 64, "decision": "CONFIRMED", "reviewer_label": "a", "reviewer_role": "TEST_FIXTURE", "reason": "r", "decided_at": fixtures.T0}, op_id="t:frv:stale")


class SuccessorIdentity(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.L = DeltaStore(pathlib.Path(self.tmp.name) / "L")
        self.L.put("Source", {"source_id": "s:8k12b", "title": "t", "issuer": "ZZ", "rights": "SEC_PUBLIC_FILING", "fictional": False, "observed_at": fixtures.T0, "available_as_of": fixtures.T0, "sha256": "a" * 64}, op_id="t:id:src01")
        for cik, role in (("0000000001", "PREDECESSOR_REGISTRANT"), ("0000000002", "SUCCESSOR_REGISTRANT")):
            self.L.put("Registrant", {"registrant_id": f"cik:{cik}", "cik": cik, "legal_name": cik, "tickers": ["ZZ"], "roles": [{"role": role}], "source_ids": ["s:8k12b"]}, op_id=f"t:id:reg{cik}")
        self.L.put("SuccessionEvent", {"event_id": "succ:ZZ", "event_type": "REDOMICILIATION_MERGER", "ticker": "ZZ", "predecessor_cik": "0000000001", "successor_cik": "0000000002", "effective_date": "2026-07-01",
                                       "common_exchange_ratio": "1", "securities_scope": "1:1", "debt_treatment": {"primary_obligor_cik": "0000000001", "guarantor_cik": "0000000002", "instrument": "i", "note": "n"},
                                       "reporting_scope": [{"rule": "JOINT_LISTING_COUNT_ONCE", "accession": "0000000001-26-000093", "form": "10-Q", "period_end": "2026-06-30"}],
                                       "source": {"accession": "0000000002-26-000001", "url": "https://x", "sha256": "a" * 64, "retrieved_at": fixtures.T0}, "verification": "PRIMARY_SOURCE_VERIFIED"}, op_id="t:id:succ01")

    def tearDown(self):
        self.tmp.cleanup()

    def _f(self, cik, start, end, acc, value="10"):
        return {"fact_id": f"f:{cik}:{end}:{acc}", "entity": "ZZ", "metric": "cfo", "period": {"label": f"{start}..{end}", "type": "H", "start": start, "end": end}, "value": value,
                "source_id": f"sec:ZZ:{acc}", "available_at": f"{acc[11:13]}", "reporting_cik": cik}

    def test_entity_checks(self):
        regs, evs = identity.registrants_for(self.L, "ZZ"), identity.succession_for(self.L, "ZZ")
        e = self.L.get("SuccessionEvent", "succ:ZZ"); self.assertFalse(e["owner_reviewed"]); self.assertIsNone(e["evaluation_label"])
        ok = identity.check_fact_entity(self._f("0000000002", "2026-01-01", "2026-06-30", "0000000001-26-000093"), regs, evs)
        self.assertEqual(ok["model_use"], "ALLOWED"); self.assertIn("JOINT_FILING", ok["reasons"][0])
        comp = identity.check_fact_entity(self._f("0000000002", "2025-01-01", "2025-06-30", "0000000001-26-000093"), regs, evs)
        self.assertEqual(comp["model_use"], "REVIEW_REQUIRED"); self.assertIn("COMPARATIVE_PERIOD", comp["reasons"][0])
        self.assertEqual(identity.check_fact_entity(self._f("0000000009", "2025-01-01", "2025-06-30", "0000000009-25-000001"), regs, evs)["model_use"], "REFUSED")
        nocik = dict(self._f("0000000001", "2025-01-01", "2025-06-30", "0000000001-25-000001")); del nocik["reporting_cik"]
        self.assertEqual(identity.check_fact_entity(nocik, regs, evs)["model_use"], "REVIEW_REQUIRED")
        self.assertEqual(identity.obligor_role(e, "0000000001"), "PRIMARY_OBLIGOR"); self.assertEqual(identity.obligor_role(e, "0000000002"), "PARENT_GUARANTOR")

    def test_one_value_per_period(self):
        a = self._f("0000000001", "2025-01-01", "2025-06-30", "0000000001-25-000050", "10"); a["available_at"] = "2025-08-01T00:00:00Z"
        b = self._f("0000000002", "2025-01-01", "2025-06-30", "0000000001-26-000093", "11"); b["available_at"] = "2026-08-03T00:00:00Z"
        s = identity.select_for_model([a, b])
        self.assertEqual(len(s["facts"]), 1); self.assertEqual(s["facts"][0]["value"], "11"); self.assertEqual(s["conflicts"][0]["code"], "RESTATED_OR_CONFLICTING")
        with self.assertRaisesRegex(DeltaRefusal, "CROSS_REGISTRANT"):
            identity.merge_registrant_facts([[a], [dict(a, value="12", reporting_cik="0000000002")]])

    def test_same_cik_succession_refused(self):
        from v9.delta.contracts import check_succession
        rec, why = check_succession({"event_id": "e", "event_type": "MERGER", "ticker": "ZZ", "predecessor_cik": "0000000001", "successor_cik": "0000000001", "effective_date": "2026-07-01", "common_exchange_ratio": "1",
                                     "securities_scope": "x", "debt_treatment": {}, "reporting_scope": [], "source": {}, "verification": "PRIMARY_SOURCE_VERIFIED"})
        self.assertIsNone(rec); self.assertTrue(any("differ" in w for w in why)); self.assertTrue(any("not interchangeable" in w for w in why))


if __name__ == "__main__":
    unittest.main()


class Supersession(unittest.TestCase):
    def test_superseded_fact_leaves_queue_and_ladder_month(self):
        from v9.delta import passages, schedules
        from v9.delta.store import current
        with tempfile.TemporaryDirectory() as d:
            st = DeltaStore(pathlib.Path(d) / "ws")
            base = {"entity": "ZZ", "metric": "rcf", "period": {"label": "POINT:2026-10-16", "type": "POINT", "end": "2026-10-16"}, "epistemic": "OBSERVED", "value": "200.0", "unit": MONEY_UNIT, "currency": "USD",
                    "source_id": "s", "locator": {"quote": "facility"}, "available_at": fixtures.T0, "observed_at": fixtures.T0, "support_review_status": "PARSER_EXTRACTED"}
            st.put("Fact", dict(base, fact_id="f1"), op_id="t:sup:00001")
            with self.assertRaisesRegex(DeltaRefusal, "UNKNOWN_SUPERSEDED"):
                st.put("Fact", dict(base, fact_id="f3", supersedes="nope", supersede_reason="x"), op_id="t:sup:00003")
            st.put("Fact", dict(base, fact_id="f2", locator={"quote": "$200.0 million facility"}, supersedes="f1", supersede_reason="locator lacked the number"), op_id="t:sup:00002")
            self.assertEqual([f["fact_id"] for f in current(st.records("Fact"), "fact_id")], ["f2"])
            self.assertEqual([i["fact_id"] for i in review.queue(st)["items"]], ["f2"])
        v = passages.text_view(b"<p>Table A 2027 5 Table B 2027 7</p>")
        self.assertEqual(passages.locate(v, "2027 7")["byte_start"], passages.locate(v, "2027 7", after="Table B")["byte_start"])
        self.assertGreater(passages.locate(v, "2027", after="Table B")["byte_start"], passages.locate(v, "2027")["byte_start"])
        self.assertTrue(passages.verify_locator(b"<p>Table A 2027 5 Table B 2027 7</p>", passages.locate(v, "2027", after="Table B")))
        YR = {"Y1": ("2027-01-01", "2027-12-31"), "Y2": ("2028-01-01", "2028-12-31"), "Y3": ("2029-01-01", "2029-12-31"), "Y4": ("2030-01-01", "2030-12-31")}
        o = {"obligation_id": "ssn", "obligation_kind": "DEBT", "counterparty": "x", "dates": {"maturity": None, "maturity_month": "2030-11"},
             "amounts": {"ceiling": {"value": None, "epistemic": "UNKNOWN"}, "drawn_or_recognized": {"value": "1733", "epistemic": "OBSERVED"}}}
        r = schedules.maturity_ladder([o], YR)
        self.assertEqual((r["Y1"]["value"], r["Y4"]["value"]), ("0", "1733"))


class Prioritize(unittest.TestCase):
    def test_orders_without_deciding(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d); (root / "out").mkdir(); fixtures.run(str(root / "ws"), str(root / "out")); st = DeltaStore(root / "ws", create=False)
            q = review.queue(st, entity="FICT")
            ranked = review.prioritize(q, interpretations={"fact:exp:Y1:capex": {"effect_usd_million": "1", "competing": "x"}})
            self.assertEqual(len(ranked), q["count"]); self.assertEqual(ranked[0]["fact_id"], "fact:exp:Y1:capex")
            self.assertEqual(st.records("FactReview"), [])                     # prioritizing records nothing
