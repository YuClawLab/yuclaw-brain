"""R03-16 S2 (R16-U01..U05): typed source revisions, availability, impact inventory, atomic proposals and bounded joint
sensitivity, driven by the FROZEN literal contract (F04-F08, F15)."""
import copy
import json
import pathlib
import tempfile
import unittest
from unittest import mock

from v9.delta import citectx as CX, ctxbind as CB, fplan as F, research as R, rproject as P, srcrev as SR
from v9.delta.contracts import DeltaRefusal

C = json.loads((pathlib.Path(__file__).parent / "fixtures/r0316/FIXTURE_CONTRACT_R03_16_v1.json").read_text())["fixtures"]
F6 = CB.FIXTURE_HTML.encode()


class Desk:
    def __init__(self, root):
        self.root = pathlib.Path(root); self.meta = {}


class F04EqualNumberDifferentContext(unittest.TestCase):
    def test_equal_value_with_different_currency_entity_or_measure_is_never_no_change(self):
        s = C["F04"]["spec"]; old = SR.snapshot(logical_source="S0", doc_sha256="a" * 64, currency="USD", entity={"name": "ZZ Fixture Co"}, measure="CASH", value=s["existing"]["cited_value"], period={"type": "POINT", "end": "2026-12-31"})
        for k, rep in s["replacements"].items():
            new = copy.deepcopy(old); new["doc_sha256"] = "b" * 64; new["value"] = rep["value"]
            if "currency" in rep:
                new["currency"] = rep["currency"]
            if "entity" in rep:
                new["entity"] = {"name": "Another Co"}
            if "measure" in rep:
                new["measure"] = "RESTRICTED_CASH"
            d = SR.diff(old, new, plan_currency="USD")
            self.assertNotIn(d["class"], s["expect"]["status_never"], k); self.assertEqual(d["support"], "BLOCKED", k); self.assertTrue(d["conflicts"], k)
            self.assertEqual(d["arithmetic"], "UNCHANGED", k)

    def test_rehashed_document_keeps_arithmetic_but_changes_provenance(self):
        old = SR.snapshot(logical_source="S0", doc_sha256="a" * 64, currency="USD", value="30", locator={"table": 1, "row": 2, "col": 1}, period={"type": "POINT", "end": "2026-12-31"})
        new = copy.deepcopy(old); new["doc_sha256"] = "c" * 64
        d = SR.diff(old, new, plan_currency="USD"); e = C["F04"]["spec"]["rehash_case"]["expect"]
        self.assertEqual((d["arithmetic"], d["provenance"]), (e["arithmetic"], e["provenance"])); self.assertEqual(d["class"], "PROVENANCE_ONLY"); self.assertEqual(d["support"], "NEEDS_NEW_CHECK")


class F05IncompleteGraph(unittest.TestCase):
    def records(self, drop_p1_x1=False):
        s = C["F05"]["spec"]; deps = {}
        for a, b in s["graph_edges"]:
            if drop_p1_x1 and (a, b) == ("P1", "X1"):
                continue
            deps.setdefault(b, []).append(a)
        out = []
        for rid in ("C1", "P1", "B1", "X1", "H1", "H2", "H3", "P2"):
            refs = s["serialized_refs"].get(rid, [])
            out.append({"kind": "FIXTURE", "id": rid, "rev": 1, "body": {"depends_on": deps.get(rid, []), "note": " ".join(refs)}})
        return out

    def test_graph_dependents_and_unknown_impacts_are_separate_lists(self):
        s = C["F05"]["spec"]; inv = SR.inventory(self.records(), ["S0"], unreadable=[{"id": "H4", "why": "unreadable"}])
        self.assertEqual(sorted(inv["graph_dependents"]), s["expect"]["graph_dependents"])
        self.assertEqual(sorted(inv["impact_unknown"]), s["expect"]["impact_unknown"])
        self.assertEqual([x["id"] for x in inv["not_scannable"]], s["expect"]["not_scannable"])
        self.assertEqual([x for x in inv["unaffected"] if x not in ("X1",)], s["expect"]["unaffected"]); self.assertFalse(inv["all_updated_claim"])
        self.assertEqual(inv["impact_unknown"]["H3"]["references"], ["H2"])                    # H3 → H2 → C1: fixed point, not the source

    def test_removing_an_edge_moves_the_record_to_unknown_never_drops_it(self):
        inv = SR.inventory(self.records(drop_p1_x1=True), ["S0"])
        self.assertEqual(sorted(inv["graph_dependents"]), C["F05"]["spec"]["variant_remove_P1_X1"]["expect"]["graph_dependents"]); self.assertIn("X1", inv["impact_unknown"])

    def test_cycles_terminate_and_dangling_references_are_gaps(self):
        recs = self.records(); recs.append({"kind": "FIXTURE", "id": "Y1", "rev": 1, "body": {"depends_on": ["Y2"], "note": "H3"}}); recs.append({"kind": "FIXTURE", "id": "Y2", "rev": 1, "body": {"depends_on": ["Y1"]}})
        recs.append({"kind": "FIXTURE", "id": "Z1", "rev": 1, "body": {"depends_on": ["GONE-1"]}})
        inv = SR.inventory(recs, ["S0"])
        self.assertTrue(inv["cycles"]); self.assertIn(["Z1", "GONE-1"], inv["dangling"]); self.assertIn("DANGLING_REFERENCES", inv["completeness_gaps"])
        self.assertIn("Y1", inv["impact_unknown"])


class F06RevisionDoesNotCure(unittest.TestCase):
    def test_original_shortfall_persists_after_a_revised_receipt(self):
        s = C["F06"]["spec"]; p = s["plan"]; r = F.run(p); o = r["scenarios"][0]["outcomes"]; d20 = next(x for x in o["obligations"] if x["id"] == "D20")
        self.assertEqual((d20["paid"], d20["unpaid"], o["end_cash"], o["arithmetic_balance"]), (s["expect"]["D20"]["paid"], s["expect"]["D20"]["unpaid"], s["expect"]["end_cash"], s["expect"]["arithmetic_balance"]))
        p2 = copy.deepcopy(p); p2["receipts"][0]["amount"] = "8"; r2 = F.run(p2); o2 = r2["scenarios"][0]["outcomes"]
        e = s["revision_R5_to_8"]["expect"]; d20b = next(x for x in o2["obligations"] if x["id"] == "D20")
        self.assertEqual((o2["end_cash"], o2["arithmetic_balance"], d20b["unpaid"]), (e["end_cash"], e["arithmetic_balance"], e["D20"]["unpaid"])); self.assertEqual(d20b["state"], "SHORT_WHEN_DUE")


class F07JointSensitivity(unittest.TestCase):
    def plan(self):
        p = copy.deepcopy(C["F01"]["cases"]["fee_withheld"]["plan"]); p["label"] = "F07 fictional"
        p["actions"] = [{"id": "D35", "kind": "DRAW", "facility": "F", "gross": "35", "fee": {"amount": "0"}, "date": "2027-01-04", "timing": "CONFIRMED", "pool": "ops", "entity": "ZZ Fixture Co", "permitted_uses": "ANY", "label": "Receipt 35", "origin": "ASSUMPTION"}]
        p["obligations"] = [{"id": "DUE30", "date": "2027-01-05", "amount": "30", "use": "debt", "entity": "ZZ Fixture Co", "label": "Due 30", "origin": "ASSUMPTION"}]
        return p
    AXES = [("A", [False, True]), ("B", [False, True]), ("fee", ["0", "6"])]
    SPEC = {"include": {"D35": ["A", "B"]}, "set": [{"action": "D35", "field": "fee.amount", "axis": "fee"}]}

    def test_eight_combinations_and_the_fee_matters_only_when_both_are_true(self):
        e = C["F07"]["spec"]["expect"]; r = SR.sensitivity(self.plan(), self.AXES, SR.apply_spec(self.SPEC))
        self.assertEqual(r["total"], e["combinations"]); self.assertTrue(r["complete"])
        by = {(x["combo"]["A"], x["combo"]["B"], x["combo"]["fee"]): x["outcome"] for x in r["tested"]}
        self.assertEqual((by[(True, True, "0")]["paid"]["DUE30"], by[(True, True, "0")]["end_cash"]), (e["both_true_fee0"]["paid"], e["both_true_fee0"]["cash"]))
        self.assertEqual((by[(True, True, "6")]["paid"]["DUE30"], by[(True, True, "6")]["unpaid"]["DUE30"]), (e["both_true_fee6"]["paid"], e["both_true_fee6"]["unpaid"]))
        for k, v in by.items():
            if k[:2] != (True, True):
                self.assertEqual((v["paid"]["DUE30"], v["unpaid"]["DUE30"]), (e["other_six"]["paid"], e["other_six"]["unpaid"]))
        self.assertEqual(r["matters"]["fee"]["differs_in_tested_context"], [{"A": True, "B": True}])

    def test_cap_six_leaves_exactly_the_both_true_pair_untested_and_restart_replays_the_prefix(self):
        r = SR.sensitivity(self.plan(), self.AXES, SR.apply_spec(self.SPEC), cap=6)
        self.assertEqual(r["untested"], [{"A": True, "B": True, "fee": "0"}, {"A": True, "B": True, "fee": "6"}]); self.assertEqual(r["matters"]["fee"]["general"], "UNKNOWN")
        self.assertEqual(r["matters"]["fee"]["differs_in_tested_context"], [])                 # never generalised from the first six
        again = SR.sensitivity(self.plan(), self.AXES, SR.apply_spec(self.SPEC), cap=6)
        self.assertEqual([x["combo"] for x in again["tested"]], [x["combo"] for x in r["tested"]]); self.assertEqual(again["cursor"], 6)
        rest = SR.sensitivity(self.plan(), self.AXES, SR.apply_spec(self.SPEC), cap=8, start=r["cursor"], prior=r["tested"])
        self.assertTrue(rest["complete"]); self.assertEqual(rest["matters"]["fee"]["differs_in_tested_context"], [{"A": True, "B": True}])


class F08InformationTime(unittest.TestCase):
    def test_cutoffs_new_period_and_restatement(self):
        s = C["F08"]["spec"]; cut = {k: {"utc": v} for k, v in s["cutoffs"].items()}
        pub = lambda d: {"date": d, "calendar": "UTC_END_OF_DAY"}
        self.assertEqual(SR.availability(pub(s["S0"]["published"]), cut["Jan15"])["state"], "AVAILABLE")
        self.assertEqual(SR.availability(pub(s["S1"]["published"]), cut["Jan15"])["state"], "UNAVAILABLE")
        self.assertEqual(SR.availability(pub(s["S1"]["published"]), cut["Feb6"])["state"], "AVAILABLE")
        for c in ("Jan15", "Feb6"):
            self.assertEqual(SR.availability(pub(s["S2_restatement_of_Dec31"]["published"]), cut[c])["state"], "UNAVAILABLE")
        old = SR.snapshot(value="10", period={"type": "POINT", "end": s["S0"]["measures"]}, currency="USD"); new = SR.snapshot(value="12", period={"type": "POINT", "end": s["S1"]["measures"]}, currency="USD")
        self.assertEqual(SR.diff(old, new)["class"], "NEW_PERIOD")
        rst = SR.snapshot(value="11", period={"type": "POINT", "end": s["S0"]["measures"]}, currency="USD"); self.assertEqual(SR.diff(old, rst)["class"], "RESTATEMENT")

    def test_unknown_zone_same_or_adjacent_day_stays_unknown_and_instants_replay(self):
        self.assertEqual(SR.availability({"date": "2027-01-15"}, {"utc": "2027-01-15T23:59:59Z"})["state"], "UNKNOWN")
        self.assertEqual(SR.availability({"date": "2027-01-16"}, {"utc": "2027-01-15T23:59:59Z"})["state"], "UNKNOWN")
        self.assertEqual(SR.availability({"retrieval": "2027-01-01T00:00:00Z"}, {"utc": "2027-01-15T23:59:59Z"})["state"], "UNKNOWN")
        i = SR.instant("2027-01-05T21:15:00-05:00"); self.assertEqual(i["utc"], "2027-01-06T02:15:00Z"); self.assertEqual(i["original"], "2027-01-05T21:15:00-05:00")
        import os, time
        old_tz = os.environ.get("TZ")
        try:
            os.environ["TZ"] = "Pacific/Kiritimati"; time.tzset(); self.assertEqual(SR.availability({"utc": i["utc"], "precision": "SECOND"}, {"utc": "2027-01-06T02:15:00Z"})["state"], "AVAILABLE")
        finally:
            if old_tz is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = old_tz
            time.tzset()
        with self.assertRaises(DeltaRefusal):
            SR.snapshot(period={"type": "POINT", "end": "2026-12-31T00:00:00Z"})


class F15Atomicity(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.d = Desk(self.tmp.name); R.mark_isolated(self.d.root, "test"); self.st = R.ResearchStore(self.d.root)
        self.patch = mock.patch.object(CX, "_raw", lambda desk, sha, budget=None: F6); self.patch.start(); self.patch_open = mock.patch.object(CX, "_open", lambda desk, sha, budget=None: (F6, "VERIFIED")); self.patch_open.start(); self.addCleanup(self.patch_open.stop)   # R03-17a: check() reads through _open
        self.proj = P.create(self.d, name="Rev", question="q")
        pr = CB.propose(F6, 0, 2, 1)
        self.prop = {"state": "PROPOSED", "question": {"tid": "ZZ-T1", "version": 1}, "citation": {"fact_id": "fact:ZZ:cash", "sha256": pr["locator"]["doc_sha256"], "value": "10", "unit": "USD_million", "quote": "Parent A cash"}, "proposal": pr, "dei_mapping": {}}
        self.cc = CX.save(self.d, CX.draft(self.prop, {"currency": "USD", "period": {"type": "POINT", "end": "2026-09-30"}}, use_source_mapping=False), project=self.proj["id"])
        p = copy.deepcopy(C["F01"]["cases"]["p_after_r_receipts_first"]["plan"]); p["receipts"][0]["context_ref"] = {"id": self.cc["id"], "rev": 1, "recorded_state": CX.check(self.d, self.cc)["state"]}
        self.plan = F.save(self.d, p, F.preview(p)["token"], project=self.proj["id"])
        self.note = self.st.save("NOTE", {"text": f"see {self.cc['id']} for the cash context", "project": self.proj["id"]}, name="unlinked note")       # H1-like: no graph path
        self.cc2 = CX.save(self.d, CX.draft(self.prop, {"currency": "CAD"}, use_source_mapping=False), parent=self.cc, project=self.proj["id"])

    def tearDown(self):
        self.patch.stop(); self.tmp.cleanup()

    def plans_visible(self):
        com = SR.committed_txns(self.d)
        return [r for r in self.st.current("FUNDING_PLAN") if SR.visible(r, com)]

    def test_preview_writes_nothing_and_lists_the_unlinked_reference(self):
        n0 = len(self.st.records()); pv = SR.preview(self.d, self.cc, self.cc2); self.assertEqual(len(self.st.records()), n0)
        self.assertIn(self.plan["id"], pv["impact"]["graph_dependents"]); self.assertIn(self.note["id"], pv["impact"]["impact_unknown"])
        self.assertEqual(pv["diff"]["support"], "BLOCKED"); self.assertEqual(pv["recalculated"][0]["new"]["claim"], "NOT_SHOWN")

    def test_interrupt_before_commit_is_invisible_then_resumes_once(self):
        pv = SR.preview(self.d, self.cc, self.cc2); before = [r["id"] for r in self.plans_visible()]
        with self.assertRaises(DeltaRefusal):
            SR.save(self.d, pv, project=self.proj["id"], _interrupt_after=-1)
        self.assertEqual(len([r for r in self.st.records("FUNDING_PLAN") if r["body"].get("revision_txn")]), 1)   # the child WAS staged
        self.assertEqual(len(self.st.records("SOURCE_REVISION")), 1); self.assertEqual(self.st.current("SOURCE_REVISION"), [])
        self.assertEqual([r["id"] for r in self.plans_visible()], before)                       # staged child invisible
        self.assertEqual(len(SR.incomplete(self.d)), 1)
        pv2 = SR.preview(self.d, self.cc, self.cc2); self.assertEqual(pv2["logical_request"], pv["logical_request"])  # a new session: same identity
        res = SR.save(self.d, pv2, project=self.proj["id"]); self.assertEqual(res["state"], "COMMITTED")
        self.assertEqual(len([r for r in self.st.current("FUNDING_PLAN") if r["body"].get("revision_txn") == res["txn"]]), 1)
        self.assertEqual(len(self.st.current("SOURCE_REVISION")), 1)
        self.assertEqual(SR.save(self.d, pv2, project=self.proj["id"])["state"], "ALREADY_COMMITTED")
        self.assertEqual(len(self.st.records("SOURCE_REVISION")), 1)                                   # resume reused the staged proposal (no duplicate)
        self.assertEqual(self.st.get(self.plan["id"], 1)["body"]["receipts"][0]["context_ref"]["id"], self.cc["id"])   # the old plan is untouched
        prop = self.st.current("SOURCE_REVISION")[0]["body"]; self.assertIn(self.note["id"], [u["id"] for u in prop["unresolved"]]); self.assertFalse(prop["impact"]["all_updated_claim"])

    def test_interrupt_between_children_resumes_without_duplicates(self):
        pv = SR.preview(self.d, self.cc, self.cc2)
        with self.assertRaises(DeltaRefusal):
            SR.save(self.d, pv, project=self.proj["id"], _interrupt_after=0)                       # before the first child
        self.assertEqual(len(self.st.records("SOURCE_REVISION")), 0); self.assertEqual(len(SR.incomplete(self.d)), 1)
        res = SR.save(self.d, SR.preview(self.d, self.cc, self.cc2), project=self.proj["id"]); self.assertEqual(res["state"], "COMMITTED")
        self.assertEqual(len([r for r in self.st.records("FUNDING_PLAN") if r["body"].get("revision_txn") == res["txn"]]), 1)

    def test_quarantine_keeps_staged_children_invisible(self):
        pv = SR.preview(self.d, self.cc, self.cc2)
        with self.assertRaises(DeltaRefusal):
            SR.save(self.d, pv, project=self.proj["id"], _interrupt_after=-1)
        SR.quarantine(self.d, pv["logical_request"][:20]); self.assertEqual(SR.incomplete(self.d), [])
        self.assertTrue(all(not r["body"].get("revision_txn") for r in self.plans_visible()))
        with self.assertRaises(DeltaRefusal):
            SR.save(self.d, pv, project=self.proj["id"])

    def test_a_changed_dependency_makes_the_preview_stale_and_different_content_is_a_different_request(self):
        pv = SR.preview(self.d, self.cc, self.cc2)
        b = self.st.get(self.plan["id"]); nb = copy.deepcopy(b["body"]); nb["label"] = "edited"; self.st.save("FUNDING_PLAN", nb, parent=b, name=b["name"])
        with self.assertRaises(DeltaRefusal) as cm:
            SR.save(self.d, pv, project=self.proj["id"])
        self.assertEqual(cm.exception.code, "SRCREV_STALE_PREVIEW")
        self.assertNotEqual(SR.preview(self.d, self.cc, self.cc2, cutoff={"utc": "2027-01-15T23:59:59Z"})["logical_request"], pv["logical_request"])


if __name__ == "__main__":
    unittest.main()
