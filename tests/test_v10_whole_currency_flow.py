"""R03-18 follow-up: the F15 issuer's own question reaches its cited cell through citectx (no placeholder question, no chosen citation).

Before the repair the practice F15 builder made no question for 'ZZ Fixture Co' and bound its contexts to the placeholder
'ZZ-PRACTICE (fictional, no question)'; the only fictional question (ZZNR) cites with fact_id null, so citectx.propose abstained."""
import copy
import json
import pathlib
import tempfile
import unittest

from v9.delta import authoring as A, citectx as CX, desk as K, evidence as EV, fplan as F, practice as PR, research as R, srcrev as SR, wbfund as WB
from v9.delta.contracts import DeltaRefusal


class F15WholeCurrency(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = pathlib.Path(self.tmp.name) / "ws"
        o = PR.init(self.root, f15_whole_units=True); self.d = K.Desk(o["desk"]); self.f = PR.seed_f15(self.d, o["root"], with_question=True, whole_units=True)
        self.q = self.f["Q"]; self.tid, self.v = self.q["question"]["tid"], self.q["question"]["version"]

    def tearDown(self):
        self.tmp.cleanup()

    def _bind(self, key, request=None):
        p = CX.propose(self.d, self.tid, self.v, self.q["facts"][key]); self.assertEqual(p["state"], "PROPOSED", p.get("why"))
        return CX.save(self.d, CX.draft(p, request or {"currency": "USD"}, use_source_mapping=False), project=self.f["project"])

    def test_the_issuer_question_is_eligible_and_each_citation_resolves_to_its_one_cell(self):
        from v9.delta import thesis as T, thesis_view as TV
        store = TV.store_for(self.d); spec = store.get(self.tid)["spec"]
        T.validate(spec, store.case(spec["case"]["digest"]))
        self.assertEqual(spec["unit"], "USD units")
        self.assertEqual(self.q["ticker"], "ZZFX"); self.assertEqual(self.d.company("ZZFX")["name"], "ZZ Fixture Co")
        self.assertEqual(len(A.eligibility(self.d, "ZZFX", None)["eligible"]), 1)
        for key, row in (("due", 1), ("fee", 2)):
            p = CX.propose(self.d, self.tid, self.v, self.q["facts"][key])
            self.assertEqual(p["state"], "PROPOSED"); loc = p["proposal"]["locator"]
            self.assertEqual((loc["doc_sha256"], loc["table"], loc["row"], loc["col"]), (self.f["documents"]["s0"], 0, row, 1))
        cc = self._bind("due")
        self.assertEqual(cc["body"]["question"], {"tid": "ZZFX-T1", "version": 1}); self.assertNotIn("ZZ-PRACTICE", json.dumps(cc["body"]["question"]))
        self.assertEqual(CX.check(self.d, cc)["state"], "SUPPORTED")
        named = self._bind("fee", {"entity": "ZZ Fixture Co", "currency": "USD"}); self.assertEqual(CX.check(self.d, named)["state"], "PARTLY_CHECKED")   # S0 states no entity
        c = EV.completeness(self.d, self.tid, self.v)
        attached = [x["state"] for r_ in c["inputs"] for d_ in r_["citations"] for x in d_.get("context_check") or []]
        self.assertEqual(sorted(attached), ["PARTLY_CHECKED", "SUPPORTED"])

    def test_a_plan_citing_the_question_contexts_is_revised_30_to_28_and_the_original_replays(self):
        due, fee = self._bind("due"), self._bind("fee"); E = "ZZ Fixture Co"; ref = lambda c: {"id": c["id"], "rev": c["revision"], "recorded_state": "SUPPORTED"}
        obl = lambda oid, amt, c: {"id": oid, "date": "2027-01-03", "amount": amt, "use": "debt", "entity": E, "label": oid, "origin": "SOURCE", "ref": {"id": c["id"], "rev": c["revision"], "field": "citation.value"}, "context_ref": ref(c)}
        plan = {"schema": F.SCHEMA, "semantics": F.SEMANTICS, "fictional": True, "money_unit": "USD", "currency": "USD", "share_unit": "shares", "share_class": "common", "entity": E, "opening_shares": "1000", "horizon_end": "2027-02-28",
                "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True}, "operating_uses": {"included": [], "omitted": []}, "receipts": [], "facilities": [], "instruments": [], "actions": [], "ordering": {"same_day": "UNKNOWN"},
                "label": "question plan", "opening": {"as_of": "2027-01-01", "pools": [{"key": "ops", "label": "ops", "amount": "40", "entity": E, "permitted_uses": "ANY", "origin": "ASSUMPTION"}]}, "obligations": [obl("DUE", "30", due), obl("FEE", "4", fee)]}
        pq = F.save(self.d, plan, F.preview(plan)["token"], project=self.f["project"]); r0 = F.run(F.plan_body(pq), context_states=CX.plan_context_states(self.d, F.plan_body(pq)))
        self.assertEqual(r0["scenarios"][0]["outcomes"]["end_cash"], "6")
        pv = SR.preview_document(self.d, self.f["documents"]["s0"], self.f["documents"]["s1"], project=self.f["project"]); ch = {c["key"]: c for c in pv["children"]}
        row = ch[f'{pq["id"]}@1']; self.assertEqual((row["old"]["paid"], row["old"]["end_cash"]), ({"DUE": "30", "FEE": "4"}, "6")); self.assertEqual((row["new"]["paid"], row["new"]["end_cash"]), ({"DUE": "28", "FEE": "4"}, "8"))
        made = {m["key"]: m for m in SR.save(self.d, pv)["made"]}; st = R.ResearchStore(self.d.root)
        cn = st.get(made[f'{due["id"]}@1']["id"]); self.assertEqual(cn["body"]["question"], {"tid": "ZZFX-T1", "version": 1}); self.assertEqual(cn["body"]["citation"]["value"], "28")
        self.assertEqual(F.replay(self.d, st.get(pq["id"], 1), r0["result_digest"])["status"], "REPRODUCED"); self.assertEqual(st.history(pq["id"])[-1]["revision"], 1)
        revised = st.get(made[f'{pq["id"]}@1']["id"])
        self.assertFalse(WB.supported(F.plan_body(revised)))
        import io
        from openpyxl import load_workbook
        folder = pathlib.Path(self.tmp.name) / 'export'
        ex = WB.export(self.d, revised, project=self.f['project'], editable=['ops'], folder=folder)
        data = (folder / ex['body']['file']).read_bytes()
        wb = load_workbook(io.BytesIO(data)); sheet, cell = ex['body']['allowlist'][0]['cell'].split('!')
        self.assertEqual(wb[sheet][cell].number_format, '@')
        for token in ('17%', '3/8', '=1+1'):
            wb[sheet][cell] = token; bad = io.BytesIO(); wb.save(bad)
            rejected = WB.inspect(self.d, bad.getvalue(), 'literal-input.xlsx', project=self.f['project'])
            self.assertEqual(rejected['state'], 'REFUSED', token)
        wb[sheet][cell] = '42'; buf = io.BytesIO(); wb.save(buf)
        ins = WB.inspect(self.d, buf.getvalue(), 'fictional.xlsx', project=self.f['project'])
        self.assertEqual(ins['state'], 'PREVIEW', str(ins.get('problems')))
        self.assertEqual(str(ins['independent_arithmetic']), '10')
        saved = WB.save(self.d, ins, ins['preview_id'], project=self.f['project'])
        child = st.get(saved['child']['id'], saved['child']['revision'])
        self.assertEqual(F.plan_body(child)['obligations'], F.plan_body(revised)['obligations'])
        self.assertEqual(F.plan_body(child)['money_unit'], 'USD')

    def test_after_a_revision_the_question_shows_the_new_document_context_as_stale_not_supported(self):
        due = self._bind("due"); pv = SR.preview_document(self.d, self.f["documents"]["s0"], self.f["documents"]["s1"], project=self.f["project"])
        made = {m["key"]: m for m in SR.save(self.d, pv)["made"]}; new_id = made[f'{due["id"]}@1']["id"]
        c = EV.completeness(self.d, self.tid, self.v); fid = self.q["facts"]["due"]
        res = {x["association"]["id"]: x for r_ in c["inputs"] for d_ in r_["citations"] if d_["citation"]["fact_id"] == fid for x in d_.get("context_check") or []}
        self.assertEqual(res[due["id"]]["state"], "SUPPORTED")                                      # pinned to S0, the document v1 cites
        self.assertEqual(res[new_id]["state"], "STALE"); self.assertEqual(res[new_id]["state_if_current"], "SUPPORTED")
        self.assertEqual(res[new_id]["stale"][-1], {"what": "document", "pinned": self.f["documents"]["s1"], "cited_by_question": self.f["documents"]["s0"]})
        self.assertEqual(CX.check(self.d, R.ResearchStore(self.d.root).get(new_id))["state"], "SUPPORTED")   # on its own (no question pin) unchanged

    def test_refusals_hold(self):
        self.assertEqual(CX.propose(self.d, "ZZNR-T1", 1, None)["state"], "AMBIGUOUS_CITATION")                      # null fact ids: no fallback
        self.assertEqual(CX.propose(self.d, self.tid, self.v, "fact:ZZFX:not-cited (fictional)")["state"], "AMBIGUOUS_CITATION")
        self.assertEqual(len(A.eligibility(self.d, "ZZ Fixture Co", None)["eligible"]), 0)                         # the question is the ticker's
        wrong = self._bind("due", {"entity": "Other Fixture Co", "currency": "EUR"}); self.assertNotEqual(CX.check(self.d, wrong)["state"], "SUPPORTED")
        ok = self._bind("due"); self.assertEqual(CX.check(self.d, ok, question_version=2)["state"], "STALE")
        o2 = PR.init(pathlib.Path(self.tmp.name) / "m", f15_whole_units=True); d2 = K.Desk(o2["desk"]); f2 = PR.seed_f15(d2, o2["root"], with_question=True, whole_units=True)
        p = CX.propose(d2, f2["Q"]["question"]["tid"], 1, f2["Q"]["facts"]["due"]); c = CX.save(d2, CX.draft(p, {"currency": "USD"}, use_source_mapping=False), project=f2["project"])
        pv = SR.preview_document(d2, f2["documents"]["s0"], f2["documents"]["s1_missing"], project=f2["project"]); disp = {x["key"]: x for x in pv["partition"]}
        self.assertEqual(disp[f'{c["id"]}@1']["disposition"], "UNRESOLVED"); self.assertEqual(pv["manifest"]["completeness"], "PARTIAL")

    def test_default_builder_is_unchanged(self):
        o = PR.init(pathlib.Path(self.tmp.name) / "plain"); d = K.Desk(o["desk"]); f = PR.seed_f15(d, o["root"])
        self.assertNotIn("Q", f); self.assertNotIn("ZZFX", d.meta["companies"])
        with self.assertRaises(DeltaRefusal):
            d.company("ZZFX")


if __name__ == "__main__":
    unittest.main()
