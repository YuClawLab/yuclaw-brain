"""R03-15 S3: complete forks of a checkpoint (K10 and R15-F01..F05) on a fictional isolated store."""
import copy
import json
import pathlib
import tempfile
import unittest

from v9.delta import fplan as F, financing as FN, paycal as PC, pcheck as CK, pfork as PF, research as R, rproject as P, rtypes as RT
from v9.delta.contracts import DeltaRefusal

C = json.loads((pathlib.Path(__file__).parent / "fixtures/r0315/FIXTURE_CONTRACT_R03_15_v1.json").read_text())["fixtures"]


class Desk:
    def __init__(self, root):
        self.root = pathlib.Path(root); self.meta = {}


def fee_plan(fee):
    p = F.fixture("K03"); p["actions"][0]["fee"] = {"amount": fee}; return p


def fee_of(rec):
    return rec["body"]["actions"][0]["fee"]["amount"]


class ForkK10(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.d = Desk(self.tmp.name); R.mark_isolated(self.d.root, "test")
        self.st = R.ResearchStore(self.d.root)
        self.proj = P.create(self.d, name="Parent", question="Can the listed payments be met?")
        cal = FN.fixture_calendar("F2"); self.cal = PC.save(self.d, cal, project=self.proj["id"])
        self.proj = P.add_member(self.d, self.proj, {"kind": "SCHEDULE", "id": self.cal["id"], "rev": self.cal["revision"], "label": "F2"})
        self.alt = FN.save(self.d, {k: v for k, v in FN.fixture_alternative("F2-EQ").items() if k != "id"}, project=self.proj["id"])
        self.cmp = FN.save_comparison(self.d, self.cal, [self.alt], question="q", project=self.proj["id"], name="cmp")
        p = fee_plan("2"); self.plan = F.save(self.d, p, F.preview(p)["token"], project=self.proj["id"])
        self.ck, self.proj = CK.checkpoint_and_attach(self.d, self.proj, note="before fee change")
        p4 = fee_plan("4"); self.plan4 = F.save(self.d, p4, F.preview(p4, target=self.plan)["token"], parent=self.plan, project=self.proj["id"])

    def tearDown(self):
        self.tmp.cleanup()

    def test_k10_versions_isolation_and_projection(self):
        e = C["K10"]["expected"]
        pv = PF.preview(self.d, self.ck, name="Fork A"); cl = pv["closure"]
        self.assertEqual(cl["state"], "READY"); self.assertEqual(cl["selection_rule"], "PINNED_AT_CHECKPOINT")
        kinds = {(r["kind"], r["rule"]) for r in cl["records"]}
        for k in ("SCHEDULE", "FINANCING", "FIN_COMPARISON", "FUNDING_PLAN"):
            self.assertIn((k, "COPY"), kinds)
        self.assertEqual(next(r for r in cl["records"] if r["kind"] == "FUNDING_PLAN")["rev"], 1)   # the pinned revision, not the latest
        res = PF.fork(self.d, self.ck, name="Fork A", token=pv["token"])
        self.assertEqual(res["state"], "COMPLETE"); self.assertEqual(set(res["id_map"]), set(pv["predicted_id_map"])); self.assertEqual(sorted(res["id_map"].values()), sorted(pv["predicted_id_map"].values()))
        v = PF.verify(self.d, res); self.assertEqual(v["state"], "PASS", v)
        fplan_new = res["id_map"][f'{self.plan["id"]}@1']; fid, frev = fplan_new.split("@")
        frec = self.st.get(fid, int(frev)); self.assertEqual(fee_of(frec), e["pinned_old_parent_fee"])
        p3 = copy.deepcopy(F.plan_body(frec)); p3["actions"][0]["fee"] = {"amount": "3"}
        f3 = F.save(self.d, p3, F.preview(p3, target=frec)["token"], parent=frec, project=res["project"])
        self.assertEqual(fee_of(f3), e["fork_fee"])
        self.assertEqual(fee_of(self.st.history(self.plan["id"])[-1]), e["new_parent_draft_fee_after_save"])
        self.assertEqual(fee_of(self.st.get(self.plan["id"], 1)), e["pinned_old_parent_fee"])
        self.assertFalse(any(r["is_owner_decision"] for r in self.st.records()))
        # forked comparison replays in the fork
        new_cmp = res["id_map"][f'{self.cmp["id"]}@1'].split("@")
        self.assertEqual(FN.replay_comparison(self.d, self.st.get(new_cmp[0], int(new_cmp[1])))["status"], "REPRODUCED")
        # a retry after completion is the same fork
        self.assertEqual(PF.fork(self.d, self.ck, name="Fork A", token="anything")["state"], "ALREADY_COMPLETE")
        self.assertEqual(len([r for r in P.current(self.d) if (r["body"].get("forked_from") or {}).get("txn") == res["txn"]]), 1)

    def test_stale_preview_after_store_change(self):
        pv = PF.preview(self.d, self.ck, name="Fork B")
        p5 = fee_plan("5"); F.save(self.d, p5, F.preview(p5, target=self.plan4)["token"], parent=self.plan4, project=self.proj["id"])
        with self.assertRaises(DeltaRefusal) as cm:
            PF.fork(self.d, self.ck, name="Fork B", token=pv["token"])
        self.assertEqual(cm.exception.code, "FORK_STALE_PREVIEW")

    def test_interrupted_fork_recovers_once(self):
        pv = PF.preview(self.d, self.ck, name="Fork C")
        with self.assertRaises(DeltaRefusal):
            PF.fork(self.d, self.ck, name="Fork C", token=pv["token"], _interrupt_after=2)
        txn = next(r for r in self.st.records("FORK_TXN"))["body"]["txn"]
        s = PF.status(self.d, txn); self.assertEqual(s["state"], "INCOMPLETE_TRANSACTION"); self.assertEqual(s["copies_written"], 2)
        self.assertEqual(len(PF.incomplete_projects(self.d)), 1)
        before = len(self.st.records())
        res = PF.fork(self.d, self.ck, name="Fork C", token="stale-after-interruption-is-fine")
        self.assertEqual(res["state"], "COMPLETE"); self.assertEqual(PF.status(self.d, txn)["state"], "COMPLETE"); self.assertEqual(PF.incomplete_projects(self.d), set())
        copies = [r for r in self.st.records() if (r["body"] or {}).get("fork", {}).get("txn") == txn]
        self.assertEqual(len(copies), len(res["id_map"]))                                    # no duplicate copies, no orphans
        self.assertEqual(PF.verify(self.d, res)["state"], "PASS"); self.assertGreater(len(self.st.records()), before)

    def test_refused_and_missing_dependencies(self):
        rs = self.st.save("REVIEW_SESSION", {"schema": "x", "note": "owner review session (fictional)"}, name="rs")
        b = copy.deepcopy(self.cmp["body"]); b["review_ref"] = {"id": rs["id"], "rev": rs["revision"]}
        self.st.save("FIN_COMPARISON", b, parent=self.cmp, name="cmp")
        ck2, self.proj = CK.checkpoint_and_attach(self.d, self.proj, note="with a review session reference")
        cl = PF.preview(self.d, ck2, name="Fork D")["closure"]; self.assertEqual(cl["state"], "REFUSED"); self.assertEqual(cl["refused"][0]["kind"], "REVIEW_SESSION")
        with self.assertRaises(DeltaRefusal):
            PF.fork(self.d, ck2, name="Fork D", token="x")
        b2 = copy.deepcopy(self.cmp["body"]); b2["review_ref"] = {"id": "FA-999", "rev": 1}
        c3 = self.st.save("FIN_COMPARISON", b2, parent=self.st.history(self.cmp["id"])[-1], name="cmp")
        ck3, self.proj = CK.checkpoint_and_attach(self.d, self.proj, note="missing dependency")
        cl3 = PF.preview(self.d, ck3, name="Fork E")["closure"]; self.assertEqual(cl3["unresolved"][0]["id"], "FA-999")

    def test_legacy_checkpoint_without_pins(self):
        b = copy.deepcopy(self.ck["body"]); b.pop("closure_pins")
        # an R03-14-style checkpoint written now: its records resolve to the latest revision BEFORE it in the store
        legacy = self.st.save("CHECKPOINT", b, name="legacy checkpoint")
        cl = PF.closure(self.d, legacy); self.assertTrue(cl["selection_rule"].startswith("LATEST_BEFORE_CHECKPOINT"))
        self.assertEqual(next(r for r in cl["records"] if r["kind"] == "FUNDING_PLAN")["rev"], 2)   # plan4 was written before this checkpoint

    def test_registry_discovery_is_independent(self):
        d = RT.discover([self.st.path]); c = RT.check(d)
        self.assertEqual(c["state"], "ALL_DECLARED")
        self.st.save("TEMPLATE", {"schema": "t"}, name="t")
        bogus = {"from_stores": {"MYSTERY_KIND": 1}, "from_code": {"research_kinds": [], "member_kinds": []}}
        self.assertEqual(RT.check(bogus)["undeclared"], ["MYSTERY_KIND"])


if __name__ == "__main__":
    unittest.main()
