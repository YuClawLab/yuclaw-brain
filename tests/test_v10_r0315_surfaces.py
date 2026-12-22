"""R03-15 T05 / P08a: one result across preview, comparison, brief, JSON and package; an interrupted plan save recovers to one record."""
import json
import pathlib
import tempfile
import unittest

from v9.delta import fplan as F, funding_view as FV, ppackage as PP, research as R, rproject as P


class Desk:
    def __init__(self, root):
        self.root = pathlib.Path(root); self.meta = {}


class Surfaces(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.d = Desk(self.tmp.name); R.mark_isolated(self.d.root, "test")
        self.pj = P.create(self.d, name="T05", question="q"); self.plan = F.fixture("K07")
        self.rec = F.save(self.d, self.plan, F.preview(self.plan)["token"], project=self.pj["id"])

    def tearDown(self):
        self.tmp.cleanup()

    def test_same_terms_states_cash_shares_and_origins_everywhere(self):
        pv = F.preview(self.plan)["result"]
        cmp = F.compare([self.plan]); col = cmp["columns"][0]
        body, _ct, _fn = FV.funding_json(self.d, {"plan": [self.rec["id"]]}); js = json.loads(body)
        brief = FV.v_funding(self.d, "en", {"pid": [self.pj["id"]], "plan": [self.rec["id"]], "fpm": ["brief"]}, "x").decode()
        pkg = PP.verify3(PP.export3(self.d, P.get(self.d, self.pj["id"])))
        prow = pv["scenarios"][0]["principal"]["CV"]["rows"][0]
        self.assertEqual((pv["scenarios"][0]["outcomes"]["end_cash"], pv["shares"]["issued"], pv["shares"]["after"]), ("11", "6", "106"))
        self.assertEqual((col["end_cash"], col["shares_issued"], col["shares_after"]), ("11", "6", "106"))
        self.assertEqual((js["result"]["scenarios"][0]["outcomes"]["end_cash"], js["result"]["shares"]["after"], js["result"]["scenarios"][0]["principal"]["CV"]["rows"][0]), ("11", "106", prow))
        self.assertEqual(js["result"]["result_digest"], pv["result_digest"]); self.assertEqual(js["owner_acceptance"], "PENDING")
        self.assertIn('data-shares-after="106"', brief); self.assertIn('data-pstate="EXECUTED"', brief); self.assertIn("hypothetical fixed split", brief)
        self.assertEqual(pkg["plans"]["rows"][0]["state"], "REPRODUCED"); self.assertEqual(pkg["plans"]["rows"][0]["claim"], pv["claim"]["state"])
        self.assertEqual({a["origin"] for a in js["plan"]["actions"]}, {a["origin"] for a in self.plan["actions"]})


class InterruptedSave(unittest.TestCase):
    def test_partial_tail_is_quarantined_and_one_record_results(self):
        with tempfile.TemporaryDirectory() as td:
            d = Desk(td); R.mark_isolated(d.root, "test"); st = R.ResearchStore(d.root); p = F.fixture("K03")
            r1 = F.save(d, p, F.preview(p)["token"])
            with open(st.path, "ab") as fh:
                fh.write(b'{"schema": "yuclaw.research-record/1", "kind": "FUNDING_PLAN", "id": "FP-2", "body": {"half')     # a save cut off mid-line
            self.assertEqual(st.interrupted_tail()["state"], "INTERRUPTED_SAVE_DETECTED"); self.assertEqual(len(st.records("FUNDING_PLAN")), 1)
            p2 = F.fixture("K03"); p2["actions"][0]["gross"] = "21"
            r2 = F.save(d, p2, F.preview(p2, target=r1)["token"], parent=r1)
            again = F.save(d, p2, F.preview(p2, target=r1)["token"], parent=r1)
            self.assertEqual((r2["revision"], again["revision"]), (2, 2)); self.assertEqual(len(st.records("FUNDING_PLAN")), 2); self.assertIsNone(st.interrupted_tail())
            self.assertTrue(list(st.root.glob("research.jsonl.interrupted-*")))



class TransfersAndUnits(unittest.TestCase):
    def test_transfer_keeps_or_changes_restrictions_only_under_a_recorded_rule(self):
        p = F.fixture("K05"); p["actions"] = [{"id": "T1", "kind": "TRANSFER", "date": "2026-12-02", "amount": "20", "from_pool": "equipment", "from_uses": ["equipment"], "to_pool": "ops", "restriction_rule": {"kind": "RETAIN"}, "label": "move to the operating account label"}]
        r = F.run(p); self.assertEqual(F.run(p)["obligation_states"]["C25"], "SHORT_WHEN_DUE"); self.assertIn({"item": "T1", "reason": "RESTRICTIONS_RETAINED_LABEL_ONLY", "detail": "moving cash between account labels keeps its permitted uses; eligibility is unchanged"}, r["kept_out"])
        p2 = F.fixture("K05"); p2["actions"] = [{"id": "T2", "kind": "TRANSFER", "date": "2026-12-02", "amount": "20", "from_uses": ["equipment"], "restriction_rule": {"kind": "CHANGE", "basis": "SOURCE", "ref": "FICTIONAL agreement s.4: released for debt service", "new_uses": ["coupon"]}}]
        r2 = F.run(p2); self.assertEqual(r2["obligation_states"]["C25"], "PAID")
        p3 = F.fixture("K05"); p3["actions"] = [{"id": "T3", "kind": "TRANSFER", "date": "2026-12-02", "amount": "20", "from_uses": ["equipment"], "restriction_rule": {"kind": "CHANGE", "basis": "ASSUMPTION", "new_uses": ["coupon"]}}]
        from v9.delta.contracts import DeltaRefusal
        with self.assertRaises(DeltaRefusal):
            F.run(p3)                                                                            # a change of restriction needs a source rule

    def test_money_scale_normalized_exactly_and_currency_kept(self):
        p = F.fixture("K03"); p["obligations"][0].update({"amount": "25000000", "unit": "USD"})
        self.assertEqual(F.run(p)["scenarios"][0]["outcomes"]["end_cash"], "4.6")
        p["obligations"][0].update({"amount": "25000000", "unit": "CAD"})
        r = F.run(p); self.assertEqual(r["fx_blocked"][0]["currency"], "CAD"); self.assertEqual(r["claim"]["state"], "NOT_SHOWN")



class PracticeCanadaPages(unittest.TestCase):
    def test_canada_list_and_identity_only_company_render_in_both_languages(self):
        """R03-15 crawl finding: the practice catalog's pool had no label and its identity-only companies have no card fields."""
        from v9.delta import canada_view as CV, desk as K, practice as PR
        with tempfile.TemporaryDirectory() as td:
            o = PR.init(pathlib.Path(td) / "w"); PR.seed_financing(o["root"]); d = K.Desk(o["desk"])
            for lang in ("en", "fr"):
                html = CV.v_list(d, lang, {}).decode(); self.assertIn("ZZNR", html); self.assertIn("Exercice (fictif)" if lang == "fr" else "Practice (fictional)", html)
                page = CV.v_company(d, lang, {"t": ["ZZNR"]}).decode(); self.assertIn("Northern Resources (fictional)", page)



class CheckpointPageFork(unittest.TestCase):
    def test_the_r0313_fork_button_now_makes_a_complete_fork(self):
        from v9.delta import pcheck as CK, project_view2 as P2
        with tempfile.TemporaryDirectory() as td:
            d = Desk(td); R.mark_isolated(d.root, "test"); pj = P.create(d, name="Parent", question="q")
            p = F.fixture("K03"); F.save(d, p, F.preview(p)["token"], project=pj["id"]); ck, pj = CK.checkpoint_and_attach(d, pj, note="n")
            r = P2.post(d, "/project/fork", {"pid": pj["id"], "ck": ck["id"], "ckr": str(ck["revision"]), "name": "Child"}, {}, "en", "x")
            self.assertEqual(r[0], "redirect"); new = [x for x in P.current(d) if x["name"] == "Child"]; self.assertEqual(len(new), 1)
            self.assertEqual(new[0]["body"]["forked_from"]["fork_state"], "COMPLETE")
            self.assertEqual(len([x for x in R.ResearchStore(d.root).current("FUNDING_PLAN") if x["body"].get("project") == new[0]["id"]]), 1)


if __name__ == "__main__":
    unittest.main()
