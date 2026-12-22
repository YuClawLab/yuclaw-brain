"""v9.delta — watch intake (offline) and SEC adapter parsing (fixtures, no network)."""
import json
import pathlib
import tempfile
import unittest

from v9.delta import sec, watch_intake
from v9.delta.contracts import check_fact


class WatchIntake(unittest.TestCase):
    def test_not_received_and_invalid(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d)
            good = {"schema": "yuclaw.private-watch-report/1", "observed_at": "2026-10-29T02:25:27Z", "findings": [{"id": "x", "source": "https://example.org/a", "fact": "f", "decision": "WATCH", "event_date": "2026-10", "publication_date": None}]}
            (p / "2026-10-29_initial.json").write_text(json.dumps(good))
            bad = dict(good); bad["findings"] = [dict(good["findings"][0], decision="ADOPT")]
            (p / "2026-10-30_x.json").write_text(json.dumps(bad))
            (p / "2026-10-31_y.json").write_text("{not json")
            r = watch_intake.intake(p, since="2026-10-28", until="2026-11-01")
            st = {x["date"]: x["status"] for x in r["days"]}
            self.assertEqual(st, {"2026-10-28": "NOT_RECEIVED", "2026-10-29": "RECEIVED", "2026-10-30": "INVALID", "2026-10-31": "INVALID", "2026-11-01": "NOT_RECEIVED"})
            self.assertEqual((r["received"], r["not_received"], r["invalid"]), (1, 2, 2))
            self.assertIn("NO_AUTOMATIC_BRIDGE", r["bridge_status"])
        with self.assertRaises(ValueError):
            watch_intake.evaluation_record({"id": "x"}, affected=None, experiment=None, baseline=None, acceptance_metric=None, cost_licence_privacy=None, result=None, decision="ADOPT", rollback=None)


class BridgeIntake(unittest.TestCase):
    def test_once_and_states(self):
        import hashlib
        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d); (d / "in").mkdir(); (d / "ev").mkdir()
            rep = {"schema": "yuclaw.private-watch-report/1", "observed_at": "2026-10-29T02:25:27Z", "findings": [
                {"id": "a", "source": "https://example.org/a", "fact": "f", "decision": "WATCH"}, {"id": "b", "source": "https://example.org/b", "fact": "f", "decision": "TEST"}]}
            raw = json.dumps(rep).encode(); h = hashlib.sha256(raw).hexdigest()
            (d / "in" / f"report-{h}.json").write_bytes(raw)
            (d / "in" / f"report-{'0' * 64}.json").write_bytes(raw)          # name does not match bytes
            (d / "ev" / "a.json").write_text(json.dumps({"decision": "REJECT", "result": "NOT_APPLICABLE"}))
            r1 = {pathlib.Path(x["file"]).name: x for x in watch_intake.intake_bridge(d / "in", d / "rc", evaluations_dir=d / "ev", bridge_receipts=[{"sha256": h, "status": "DELIVERED_AND_HASH_VERIFIED"}])}
            good = r1[f"report-{h}.json"]
            self.assertEqual((good["delivered"], good["ingested"], good["this_run"]), ("DELIVERED_HASH_VERIFIED", "INGESTED", "PROCESSED"))
            self.assertEqual({f["id"]: f["evaluated"] for f in good["findings"]}, {"a": "EVALUATED", "b": "NOT_EVALUATED"})
            self.assertEqual(r1[f"report-{'0' * 64}.json"]["delivered"], "HASH_MISMATCH")
            r2 = watch_intake.intake_bridge(d / "in", d / "rc", evaluations_dir=d / "ev")
            self.assertTrue(all(x["this_run"] == "ALREADY_PROCESSED" for x in r2))


class SecParsing(unittest.TestCase):
    SUB = {"cik": 1769628, "name": "CoreWeave, Inc.", "exchanges": ["Nasdaq"], "tickers": ["CRWV"], "sic": "7374", "sicDescription": "x", "stateOfIncorporation": "DE", "fiscalYearEnd": "1231", "entityType": "operating", "formerNames": [],
           "filings": {"recent": {"accessionNumber": ["0001-25-000003", "0001-25-000002", "0001-25-000001", "0001-25-000000"], "form": ["10-Q", "8-K", "10-K", "10-Q"], "filingDate": ["2026-11-05", "2026-10-01", "2026-02-20", "2025-11-10"],
                                  "reportDate": ["2026-09-30", "2026-10-01", "2025-12-31", "2025-09-30"], "acceptanceDateTime": ["2026-11-05T21:00:00.000Z", "2026-10-01T20:00:00.000Z", "2026-02-20T21:00:00.000Z", "2025-11-10T21:00:00.000Z"],
                                  "primaryDocument": ["q3.htm", "k.htm", "10k.htm", "q3o.htm"], "primaryDocDescription": ["10-Q", "8-K", "10-K", "10-Q"], "isXBRL": [1, 0, 1, 1], "isInlineXBRL": [1, 0, 1, 1], "size": [100, 50, 900, 100]}}}

    def test_latest_respects_cutoff(self):
        cov = sec.coverage_record("CRWV", self.SUB, "2026-10-29", retrieved_at="2026-10-29T00:00:00Z", sha256="0" * 64)
        self.assertEqual(cov["latest_annual"]["accession"], "0001-25-000001")
        self.assertEqual(cov["latest_interim"]["accession"], "0001-25-000000")     # the 2026-11-05 10-Q is after the cutoff: not available
        self.assertEqual(cov["filer_regime"], "DOMESTIC_10K_10Q")
        self.assertIn("missing is not zero", sec.coverage_record("CRWV", self.SUB, "2024-01-01", retrieved_at="x", sha256="0" * 64)["annual_status"])

    def test_original_annual_preferred_over_partial_amendment(self):
        import copy
        sub = copy.deepcopy(self.SUB); r = sub["filings"]["recent"]
        for k, v in (("accessionNumber", "0001-26-000009"), ("form", "10-K/A"), ("filingDate", "2026-04-30"), ("reportDate", "2025-12-31"), ("acceptanceDateTime", "2026-04-30T21:00:00.000Z"),
                     ("primaryDocument", "k-a.htm"), ("primaryDocDescription", "10-K/A"), ("isXBRL", 1), ("isInlineXBRL", 1), ("size", 70)):
            r[k].insert(0, v)
        cov = sec.coverage_record("CRWV", sub, "2026-10-29", retrieved_at="x", sha256="0" * 64)
        self.assertEqual(cov["latest_annual"]["form"], "10-K"); self.assertEqual([a["form"] for a in cov["annual_amendments"]], ["10-K/A"])

    def test_amendment_matching_by_period_and_prior_restatement(self):
        import copy
        sub = copy.deepcopy(self.SUB); r = sub["filings"]["recent"]
        rows = [("0001-26-000011", "10-K/A", "2026-02-20", "2024-12-31"), ("0001-26-000012", "10-K/A", "2026-03-10", "2025-12-31")]
        for acc, form, fd, rd in rows:
            for k, v in (("accessionNumber", acc), ("form", form), ("filingDate", fd), ("reportDate", rd), ("acceptanceDateTime", fd + "T21:00:00.000Z"), ("primaryDocument", "a.htm"),
                         ("primaryDocDescription", form), ("isXBRL", 1), ("isInlineXBRL", 1), ("size", 1)):
                r[k].insert(0, v)
        cov = sec.coverage_record("CRWV", sub, "2026-10-29", retrieved_at="x", sha256="0" * 64)
        self.assertEqual([a["accession"] for a in cov["annual_amendments"]], ["0001-26-000012"])          # same period only
        self.assertEqual([a["accession"] for a in cov["prior_period_amendments"]], ["0001-26-000011"])    # earlier period listed separately
        self.assertEqual(cov["latest_annual"]["accession"], "0001-25-000001")                             # the original financial report is retained

    def test_amendment_classification(self):
        gov = b"<p>EXPLANATORY NOTE This Amendment No. 1 is filed to include the Part III information, Items 10, 11, 12, 13 and 14, omitted from the Original Form 10-K.</p>"
        fin = (b"<p>EXPLANATORY NOTE The Company is amending its Annual Report to correct identified errors in its previously issued consolidated financial statements; see Note 3 Restatement.</p>"
               b"<p>Report of Independent Registered Public Accounting Firm</p>")
        exh = b"<p>EXPLANATORY NOTE The sole purpose of this Amendment No. 1 is to attach Exhibit 97.1.</p>"
        mda = b"<p>EXPLANATORY NOTE filed solely for the purpose of correcting an inadvertent error in the Management\xe2\x80\x99s Discussion and Analysis.</p>"
        got = {k: sec.classify_amendment(v)["class"] for k, v in (("gov", gov), ("fin", fin), ("exh", exh), ("mda", mda.decode("unicode_escape").encode("latin-1")))}
        self.assertEqual(got, {"gov": "GOVERNANCE_PART_III", "fin": "FINANCIAL_RESTATEMENT", "exh": "EXHIBIT_ONLY", "mda": "NARRATIVE_CORRECTION"})
        c = sec.classify_amendment(fin); self.assertTrue(c["financial_statements_present"]); self.assertIn("superseded", c["model_use"])
        self.assertIsNotNone(c["explanatory_note_locator"]["byte_start"])

    def test_companyfacts_to_facts_exact_and_cutoff(self):
        cf = {"facts": {"us-gaap": {"NetCashProvidedByUsedInOperatingActivities": {"units": {"USD": [
            {"start": "2025-01-01", "end": "2025-12-31", "val": 1234567891, "accn": "0001-25-000001", "fy": 2025, "fp": "FY", "form": "10-K", "filed": "2026-02-20", "frame": "CY2025"},
            {"start": "2026-01-01", "end": "2026-09-30", "val": 5, "accn": "0001-25-000003", "fy": 2026, "fp": "Q3", "form": "10-Q", "filed": "2026-11-05"},
            {"start": "2025-07-01", "end": "2025-09-30", "val": -300000000, "accn": "0001-25-000000", "fy": 2025, "fp": "Q3", "form": "10-Q", "filed": "2025-11-10"}]}}},
            "dei": {"EntityCommonStockSharesOutstanding": {"units": {"shares": [{"end": "2026-02-10", "val": 500123456, "accn": "0001-25-000001", "fy": 2025, "fp": "FY", "form": "10-K", "filed": "2026-02-20"}]}}}}}
        facts, skipped = sec.facts_from_companyfacts("CRWV", cf, cutoff_date="2026-10-29", source_id_prefix="sec:CRWV", observed_at="2026-10-29T00:00:00Z")
        by = {(f["metric"], f["period"]["type"]): f for f in facts}
        self.assertEqual(by[("operating_cash_flow_reported", "FY")]["value"], "1234.567891")
        self.assertEqual(by[("operating_cash_flow_reported", "Q")]["value"], "-300")
        self.assertEqual(by[("shares_outstanding_cover_page", "POINT")]["value"], "500.123456")
        self.assertEqual(len([f for f in facts if f["metric"] == "operating_cash_flow_reported"]), 2)   # the 2026-11-05 filing is excluded by the cutoff
        for f in facts:
            rec, why = check_fact(f); self.assertIsNotNone(rec, why)
            self.assertEqual(rec["support_review_status"], "PARSER_EXTRACTED"); self.assertEqual(rec["epistemic"], "OBSERVED")
        self.assertTrue(any(s["reason"] == "CONCEPT_ABSENT_FOR_ISSUER" for s in skipped))


class IngestAnchor(unittest.TestCase):
    def _facts(self, **vals):
        from v9.delta import sec as _sec
        rows = {"NetCashProvidedByUsedInOperatingActivities": "USD", "InterestPaidNet": "USD", "InterestPaid": "USD", "PaymentsToAcquirePropertyPlantAndEquipment": "USD"}
        cf = {"facts": {"us-gaap": {}}}
        for name, v in vals.items():
            cf["facts"]["us-gaap"][name] = {"units": {"USD": [{"start": "2025-01-01", "end": "2025-12-31", "val": v, "accn": "0000000001-26-000001", "fy": 2025, "fp": "FY", "form": "10-K", "filed": "2026-02-20"}]}}
        return _sec.facts_from_companyfacts("ZZZ", cf, cutoff_date="2026-10-29", source_id_prefix="sec:ZZZ", observed_at="2026-10-29T00:00:00Z")[0]

    def test_anchor_derives_once_and_flags_definitions(self):
        from v9.delta import ingest
        a = ingest.reported_anchor(self._facts(NetCashProvidedByUsedInOperatingActivities=3058000000, InterestPaidNet=869000000, InterestPaid=900000000, PaymentsToAcquirePropertyPlantAndEquipment=10309000000), "2025-12-31")
        self.assertEqual(a["operating_cash_before_interest"]["value"], "3927"); self.assertEqual(a["operating_cash_before_interest"]["status"], "DERIVED")
        self.assertEqual(a["cash_after_capex_and_interest_before_principal"]["value"], "-7251")       # = CFO − capex: interest subtracted exactly once
        self.assertEqual(a["definition_notes"][0]["code"], "INTEREST_DEFINITION_DIFFERS")
        self.assertEqual(a["mandatory_principal"]["status"], "UNKNOWN")

    def test_anchor_missing_interest_is_unknown_not_zero(self):
        from v9.delta import ingest
        a = ingest.reported_anchor(self._facts(NetCashProvidedByUsedInOperatingActivities=5), "2025-12-31")
        self.assertIsNone(a["operating_cash_before_interest"]["value"]); self.assertIn("missing is not zero", a["operating_cash_before_interest"]["reason"])
        b = ingest.reported_anchor(self._facts(NetCashProvidedByUsedInOperatingActivities=5, InterestPaidNet=1), "2025-12-31", taxonomy="ifrs-full")
        self.assertIsNone(b["operating_cash_before_interest"]["value"])                                # IFRS classification unknown: no derivation

    def test_ingest_replay_is_noop(self):
        import tempfile, json as _j
        from v9.delta import ingest
        from v9.delta.store import DeltaStore
        with tempfile.TemporaryDirectory() as d:
            pf = pathlib.Path(d) / "p.json"; pf.write_text(_j.dumps({"ticker": "ZZZ", "facts": self._facts(NetCashProvidedByUsedInOperatingActivities=5, InterestPaidNet=1)}))
            st = DeltaStore(pathlib.Path(d) / "ws")
            a = ingest.ingest_parsed(st, pf); b = ingest.ingest_parsed(st, pf)
            self.assertEqual((a["sources"], a["facts"]), (1, 2)); self.assertEqual((b["sources"], b["facts"], b["duplicates"]), (0, 0, 3))


if __name__ == "__main__":
    unittest.main()
