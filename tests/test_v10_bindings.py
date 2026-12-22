"""R03-11 W5: proposed source bindings and report inspection, on copies. No real rule or case is touched.

R03-43 §03 (worker xn): this file used to copy the REAL desk into each test tree, link the test tree to the real source archive and
read a delivered watch report from the real inbox. It now builds a fictional practice workspace (tests/xn_synthetic_fixtures.py)
that reproduces what each assertion needed: a thesis whose case holds an opening balance dated at the archived quarter-end, a
rule already bound to that exact archived document, and a delivered report with one malformed and one technology finding.
The assertions keep their intent; the fictional ZZNR-T2 / ZZNR-Q3-2026-FS stand in for CNQ-T2 / CNQ-Q3-2026-FS. unittest-compatible."""
import json
import shutil
import tempfile
import unittest

from v9.delta import bindings as B, research as R
from v9.delta.contracts import DeltaRefusal

try:
    import xn_synthetic_fixtures as X
except ImportError:
    from tests import xn_synthetic_fixtures as X

_prop = X.proposal                                                     # kept: other tests import _prop from this module


class Proposals(unittest.TestCase):
    def test_ticker_only_and_executable_proposals_are_refused(self):
        self.assertTrue(any("exact https" in p for p in B.validate(_prop(source_url="ZZNR"))))
        p = _prop(); p["exec"] = "curl evil"; self.assertTrue(any("not accepted" in x for x in B.validate(p)))
        p = _prop(); p["provider"] = "gemini"; self.assertTrue(any("not accepted" in x for x in B.validate(p)))
        self.assertTrue(any("one capture group" in p for p in B.validate(_prop(pattern="no group"))))
        self.assertTrue(any("available_at" in x for x in B.validate(_prop(available_at="2026-11-05"))))
        q = _prop(); del q["metric"]; self.assertIn("metric: required", B.validate(q))


class _Desk(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="r0343-bindings-"); self.addCleanup(shutil.rmtree, self.tmp, True)
        self.d, self.inbox = X.binding_desk(self.tmp)


class OnFictionalDesk(_Desk):
    def test_identity_checks_name_each_failure(self):
        d = self.d
        r = B.dry_run(d, _prop(unit="USD millions")); self.assertTrue(r["status"] == "REFUSED" and any("unit_and_scale" in p for p in r["problems"]))
        r = B.dry_run(d, _prop(entity="ZZCP")); self.assertTrue(r["status"] == "REFUSED" and any("entity" in p for p in r["problems"]))
        r = B.dry_run(d, _prop(case_as_of="2026-01-01")); self.assertTrue(any("case_as_of" in p for p in r["problems"]))

    def test_missing_source_gives_a_concrete_request_and_writes_nothing(self):
        d = self.d; before = (d.root / "changes/source_rules.json").read_bytes()
        r = B.dry_run(d, _prop(source_url="https://example.invalid/not-archived.htm"))
        self.assertEqual(r["status"], "SOURCE_MISSING")
        self.assertTrue(r["source_request"]["document"].endswith("not-archived.htm") and "not in the local archive" in r["source_request"]["note"])
        self.assertEqual((d.root / "changes/source_rules.json").read_bytes(), before)

    def test_dry_run_predicts_real_importer_and_leaves_desk_alone(self):
        d = self.d; sentinel = (d.root / "theses/theses.jsonl").read_bytes(); rules = (d.root / "changes/source_rules.json").read_bytes()
        r = B.dry_run(d, _prop(source_url=X.URL + "?variant=fictional-new")); self.assertEqual(r["status"], "SOURCE_MISSING")     # an unarchived URL variant: not fetched
        r2 = B.dry_run(d, _prop()); self.assertTrue(r2["status"] == "REFUSED" and any("rule_exists" in x for x in r2["problems"]))  # the rule already binds this exact document
        self.assertEqual((d.root / "theses/theses.jsonl").read_bytes(), sentinel); self.assertEqual((d.root / "changes/source_rules.json").read_bytes(), rules)

    def test_inspection_is_inert_and_isolates_the_bad_finding(self):
        d = self.d; rp = next(self.inbox.glob("report-*.json"))
        r = B.inspect_report(d, rp)
        self.assertEqual(r["delivered"], "DELIVERED_HASH_VERIFIED"); self.assertEqual(r["strict_import"], "WOULD_REFUSE_WHOLE_REPORT")
        self.assertTrue(any("https URL required" in x for x in r["strict_import_reasons"]))
        by = {f["id"]: f for f in r["findings"]}; bad = by[X.REPORT_FINDINGS[0]]; tech = by[X.REPORT_FINDINGS[1]]
        self.assertTrue(bad["parsed"] is False and bad["invalid_reasons"])
        self.assertTrue(tech["parsed"] is True and tech["category"] == "TECHNOLOGY_NOTE" and tech["activates_provider"] is False and tech["financial_evidence"] is False)
        self.assertTrue(all(not f["states"]["used_in_draft"] and not f["states"]["simulated_as_input"] for f in r["findings"]))
        rep = json.loads(rp.read_bytes()); sub, omit = B.valid_subset(rep, r)
        self.assertTrue(any(o["id"] == X.REPORT_FINDINGS[0] for o in omit)); self.assertIn(b"fictional-embedding-model", sub)
        n = B.link_note(d, finding_id=bad["id"], report=rp.name, target={"kind": "correction", "id": "ZZNR-T2-fictional-correction"}, note="links the finding to the correction matter")
        self.assertTrue(n["kind"] == "NOTE" and n["body"]["activates_engine_input"] is False and n["is_owner_decision"] is False)

    def test_bound_rule_outcome_via_import_in_copy(self):
        """(was test_real_cnq_q3_rule_outcome_via_import_in_copy) Remove the bound rule, re-propose it, preview, apply in isolation."""
        d = self.d; f = d.root / "changes/source_rules.json"; doc = json.loads(f.read_text()); doc["rules"] = [r_ for r_ in doc["rules"] if r_["rule_id"] != X.RULE_ID]; f.write_text(json.dumps(doc))
        R.mark_isolated(d.root, "test"); p = _prop(spec_path="opening_usable_cash"); prev = B.dry_run(d, p)
        self.assertEqual(prev["status"], "PREDICTED", prev)
        self.assertEqual(prev["predicted"]["state"], "COMPUTED_DRAFT", prev)                       # fictional 70 -> archived 80: a computable change
        self.assertEqual(prev["predicted"]["drafts"][0]["thesis_id"], X.TID)
        self.assertEqual(prev["writes"], "NONE")
        r = B.apply_isolated(d, p, prev["preview_digest"]); self.assertTrue(r["matches_preview"], r); self.assertTrue(r["unrelated_unchanged"])
        self.assertEqual(r["changed_theses"], [X.TID])
        with self.assertRaises(DeltaRefusal):
            B.apply_isolated(d, p, "wrong")
        with self.assertRaises(DeltaRefusal):
            B.apply_isolated(d, _prop(spec_path="opening_usable_cash"), prev["preview_digest"])    # the rule now exists: refused, never doubled

    def test_apply_refused_outside_isolation(self):
        with self.assertRaises(DeltaRefusal) as ei:
            B.apply_isolated(self.d, _prop(), "tok")
        self.assertEqual(ei.exception.code, "NOT_AN_ISOLATED_WORKSPACE")


if __name__ == "__main__":
    unittest.main()
