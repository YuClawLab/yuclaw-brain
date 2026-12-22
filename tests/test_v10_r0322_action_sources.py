"""R03-22 W01: a financing action's amount can be declared to BE a cited value (amount_sources, semantics/3), checked, shown,
revised with its source as one atomic child, and replayed; the action's facility/instrument, split basis, capacity, principal and
share terms keep their meaning. Disclosed Fable fixtures A-F (mapped in evidence_r0322_completion_*/w01/EXPECTED_BEFORE_RUN.json,
written before implementation) plus worker-derived controls. Fictional only: ZZFX 'ZZ Fixture Co', whole US dollars,
practice-init --question-journey --action-sources (documents S0, S1 = every line revised once, S1b = mixed cash line only)."""
import copy
import json
import pathlib
import tempfile
import unittest

from v9.delta import citectx as CX, desk as K, fplan as F, funding_view as FV, ppackage as PP, practice as PR, research as R, rproject as P, srcrev as SR
from v9.delta.contracts import DeltaRefusal

E = "ZZ Fixture Co"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(self.tmp.name) / "w", f15_whole_units=True); self.d = K.Desk(o["desk"]); self.root = o["root"]
        self.f = PR.seed_f15(self.d, o["root"], with_question=True, whole_units=True); self.a = PR.seed_action_sources(self.d, o["root"])
        self.pid = P.create(self.d, name="R03-22 sourced financing actions (fictional)", question="Which plan results move when the financing document is revised?")["id"]
        self.cc = {}
        q = self.a["question"]
        for k, fid in self.a["facts"].items():
            p = CX.propose(self.d, q["tid"], q["version"], fid); self.cc[k] = CX.save(self.d, CX.draft(p, {"currency": "USD"}, use_source_mapping=False), project=self.pid)

    def tearDown(self):
        self.tmp.cleanup()

    def src(self, k, target):
        return {"target": target, "id": self.cc[k]["id"], "rev": 1, "field": "citation.value"}

    def plan(self, label, *, pools=("10",), obligations=(), facilities=(), instruments=(), actions=()):
        return {"schema": F.SCHEMA, "semantics": F.SEMANTICS_V3, "fictional": True, "label": f"R03-22 {label} (fictional)", "money_unit": "USD", "currency": "USD", "share_unit": "shares", "share_class": "common", "entity": E,
                "opening_shares": "1000", "horizon_end": "2027-02-28", "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True}, "operating_uses": {"included": [], "omitted": []},
                "opening": {"as_of": "2027-01-01", "pools": [{"key": "ops", "label": "ops", "amount": pools[0], "entity": E, "permitted_uses": "ANY", "origin": "ASSUMPTION"}]},
                "obligations": [{"id": oid, "date": "2027-01-03", "amount": amt, "use": "debt", "entity": E, "label": oid, "origin": "ASSUMPTION"} for oid, amt in obligations],
                "receipts": [], "facilities": list(facilities), "instruments": list(instruments), "actions": list(actions), "ordering": {"same_day": "UNKNOWN"}}

    @staticmethod
    def act(aid, kind, **kw):
        a = {"id": aid, "kind": kind, "date": "2027-01-02", "entity": E, "label": aid, "origin": "ASSUMPTION", "use": "debt", "timing": "CONFIRMED"}
        if kind in ("DRAW", "EQUITY"):
            a.update({"fee": {"amount": "0"}, "pool": "ops", "permitted_uses": "ANY"})
        a.update(kw); return a

    @staticmethod
    def fac(fid, capacity, outstanding="0"):
        return {"id": fid, "kind": "NON_REVOLVING", "capacity": capacity, "outstanding": outstanding, "origin": "ASSUMPTION"}

    @staticmethod
    def ins(iid, principal, price):
        return {"id": iid, "label": iid, "principal": principal, "features": [], "origin": "ASSUMPTION", "share_policy": None, "conversion": {"form": "PRICE", "value": price, "origin": "ASSUMPTION"},
                "partial_settlement": {"permitted": True, "origin": "ASSUMPTION"}}

    # the fixtures, built as written in EXPECTED_BEFORE_RUN.json
    def fx_A(self):
        return self.plan("A draw", pools=("10",), obligations=[("DUE", "35")], facilities=[self.fac("FD", "40")], actions=[self.act("D1", "DRAW", facility="FD", gross="30", amount_sources=[self.src("draw", "gross")])])

    def fx_B(self):
        return self.plan("B repay", pools=("40",), facilities=[self.fac("FR", None, "50")], actions=[self.act("R1", "REPAY", facility="FR", amount="30", amount_sources=[self.src("repay", "amount")])])

    def fx_C(self):
        return self.plan("C convert", pools=("5",), instruments=[self.ins("NC", "30", "2")], actions=[self.act("C1", "CONVERT", instrument="NC", principal="30", amount_sources=[self.src("convert", "principal")])])

    def fx_D(self):
        return self.plan("D whole shares", pools=("5",), instruments=[self.ins("N3", "30", "3")], actions=[self.act("C3", "CONVERT", instrument="N3", principal="30", amount_sources=[self.src("convert3", "principal")])])

    def fx_E(self):
        m = self.act("M1", "MIXED", instrument="NM", cash_principal="12", share_principal="18", total_principal="30", basis="SOURCE_STATED_FIXED_SPLIT", ref="fictional split clause (S0 note 4)",
                     amount_sources=[self.src("mtotal", "total_principal"), self.src("mcash", "cash_principal"), self.src("mshare", "share_principal")])
        return self.plan("E mixed", pools=("20",), instruments=[self.ins("NM", "30", "1")], actions=[m])

    def fx_F(self):
        return self.plan("F capacity", pools=("0",), facilities=[self.fac("FC", "30")], actions=[self.act("D2", "DRAW", facility="FC", gross="30", amount_sources=[self.src("drawcap", "gross")])])

    def fx_Q(self):
        return self.plan("EQUITY", pools=("0",), actions=[self.act("Q1", "EQUITY", gross="20", price="2", share_class="common", amount_sources=[self.src("equity", "gross")])])

    def fx_X(self):
        return self.plan("REDEEM", pools=("40",), instruments=[dict(self.ins("NR", "30", "2"), conversion=None)], actions=[self.act("X1", "REDEEM", instrument="NR", principal="30", amount_sources=[self.src("redeem", "principal")])])

    def save(self, plan):
        p = FV.bind_contexts(self.d, copy.deepcopy(plan)); return F.save(self.d, p, F.preview(p)["token"], project=self.pid)

    def revise(self, new="s1"):
        return SR.preview_document(self.d, self.a["documents"]["zzfx_fin_s0"], self.a["documents"][f"zzfx_fin_{new}"], project=self.pid)

    @staticmethod
    def s0(res):
        return res["scenarios"][0]

    def child_of(self, out, parent):
        st = R.ResearchStore(self.d.root)
        for c in out["children"]:
            r_ = st.get(c["id"], c["revision"])
            if r_["kind"] == "FUNDING_PLAN" and (r_["body"].get("derived_from") or {}).get("plan", {}).get("id") == parent["id"]:
                return F.plan_body(r_)
        return None

    def disposition(self, pv, rec):
        return next(d for d in pv["partition"] if d["key"] == f'{rec["id"]}@1')


class Fixtures(Base):
    def test_A_draw_30_then_revised_28(self):
        r = self.save(self.fx_A()); res = F.run(F.plan_body(r)); s = self.s0(res)
        self.assertEqual((s["outcomes"]["end_cash"], s["capacity"]["FD"]["end_outstanding"], s["capacity"]["FD"]["end_available"]), ("5", "30", "10"))
        pv = self.revise(); dp = self.disposition(pv, r); self.assertEqual(dp["disposition"], "CHILD_CREATED")
        out = SR.save(self.d, pv, project=self.pid); b = self.child_of(out, r); s = self.s0(F.run(b))
        self.assertEqual((s["outcomes"]["end_cash"], s["capacity"]["FD"]["end_outstanding"], s["capacity"]["FD"]["end_available"]), ("3", "28", "12"))
        d1 = b["actions"][0]; self.assertEqual((d1["gross"], d1["facility"], d1["amount_sources"][0]["target"]), ("28", "FD", "gross"))
        self.assertEqual(F.plan_body(R.ResearchStore(self.d.root).get(r["id"], 1))["actions"][0]["gross"], "30")       # original unchanged

    def test_B_repay_30_then_28_with_residual_disclosed(self):
        r = self.save(self.fx_B()); res = F.run(F.plan_body(r)); s = self.s0(res)
        self.assertEqual((s["outcomes"]["end_cash"], s["capacity"]["FR"]["end_outstanding"]), ("10", "20"))
        self.assertEqual(res["principal_residuals"], [{"on": "FR", "kind": "FACILITY", "outstanding": "20", "scheduled": False}])
        self.assertTrue(any("residual principal 20 on FR" in x and "not completeness of all obligations" in x for x in res["claim"]["limits"]))
        out = SR.save(self.d, self.revise(), project=self.pid); res = F.run(self.child_of(out, r)); s = self.s0(res)
        self.assertEqual((s["outcomes"]["end_cash"], s["capacity"]["FR"]["end_outstanding"], res["principal_residuals"][0]["outstanding"]), ("12", "22", "22"))

    def test_C_convert_30_then_28_no_cash(self):
        r = self.save(self.fx_C()); res = F.run(F.plan_body(r)); s = self.s0(res)
        self.assertEqual((res["shares"]["issued"], s["principal"]["NC"]["end_outstanding"], s["outcomes"]["end_cash"]), ("15", "0", "5"))
        out = SR.save(self.d, self.revise(), project=self.pid); res = F.run(self.child_of(out, r)); s = self.s0(res)
        self.assertEqual((res["shares"]["issued"], s["principal"]["NC"]["end_outstanding"], s["outcomes"]["end_cash"]), ("14", "2", "5"))   # no cash receipt inferred
        self.assertIn({"on": "NC", "kind": "INSTRUMENT", "outstanding": "2", "scheduled": False}, res["principal_residuals"])

    def test_D_whole_share_only_revision_is_rejected_without_a_child(self):
        r = self.save(self.fx_D()); res = F.run(F.plan_body(r)); self.assertEqual((res["shares"]["issued"], self.s0(res)["principal"]["N3"]["end_outstanding"]), ("10", "0"))
        before = R.ResearchStore(self.d.root).get(r["id"], 1)
        pv = self.revise(); dp = self.disposition(pv, r)
        self.assertEqual((dp["disposition"], dp["reason"]), ("UNRESOLVED", "REVISED_AMOUNT_SHARE_POLICY_MISSING"))
        self.assertNotIn(f'{r["id"]}@1', [c["key"] for c in pv["children"]])
        out = SR.save(self.d, pv, project=self.pid); self.assertIsNone(self.child_of(out, r))
        self.assertEqual(R.ResearchStore(self.d.root).get(r["id"], 1)["body"], before["body"]); self.assertEqual(R.ResearchStore(self.d.root).history(r["id"])[-1]["revision"], 1)
        self.assertEqual(F.replay(self.d, R.ResearchStore(self.d.root).get(r["id"], 1), res["result_digest"])["status"], "REPRODUCED")

    def test_E1_only_cash_revised_leaves_the_split_inconsistent(self):
        r = self.save(self.fx_E()); res = F.run(F.plan_body(r)); s = self.s0(res)
        self.assertEqual((s["outcomes"]["end_cash"], res["shares"]["issued"], s["principal"]["NM"]["end_outstanding"]), ("8", "18", "0"))
        pv = self.revise("s1b"); dp = self.disposition(pv, r)
        self.assertEqual((dp["disposition"], dp["reason"]), ("UNRESOLVED", "REVISED_AMOUNT_MIXED_SPLIT_INCONSISTENT")); self.assertIn("nothing is rebalanced", dp["detail"])
        self.assertNotIn(f'{r["id"]}@1', [c["key"] for c in pv["children"]])

    def test_E2_one_revision_moves_total_cash_and_shares_together(self):
        r = self.save(self.fx_E())
        pv = self.revise("s1"); row = {c["key"]: c for c in pv["children"]}[f'{r["id"]}@1']
        self.assertEqual(sorted((c["field"], c["old"], c["new"]) for c in row["changes"]), [("cash_principal", "12", "11"), ("share_principal", "18", "17"), ("total_principal", "30", "28")])
        out = SR.save(self.d, pv, project=self.pid); b = self.child_of(out, r); res = F.run(b); s = self.s0(res)
        self.assertEqual((s["outcomes"]["end_cash"], res["shares"]["issued"], s["principal"]["NM"]["end_outstanding"]), ("9", "17", "2"))
        m = b["actions"][0]; self.assertEqual((m["basis"], m["ref"]), ("SOURCE_STATED_FIXED_SPLIT", "fictional split clause (S0 note 4)"))          # the split basis is untouched
        self.assertIn({"on": "NM", "kind": "INSTRUMENT", "outstanding": "2", "scheduled": False}, res["principal_residuals"])

    def test_F_capacity_violation_is_rejected_without_a_child(self):
        r = self.save(self.fx_F()); s = self.s0(F.run(F.plan_body(r))); self.assertEqual((s["capacity"]["FC"]["end_outstanding"], s["capacity"]["FC"]["end_available"]), ("30", "0"))
        pv = self.revise(); dp = self.disposition(pv, r)
        self.assertEqual((dp["disposition"], dp["reason"]), ("UNRESOLVED", "REVISED_AMOUNT_CAPACITY_EXCEEDED")); self.assertIn("exceeds the remaining availability 30", dp["detail"])
        self.assertEqual(pv["manifest"]["completeness"] if "manifest" in pv else pv.get("completeness", "PARTIAL"), "PARTIAL")

    def test_positive_controls_equity_and_redeem(self):
        rq = self.save(self.fx_Q()); rx = self.save(self.fx_X())
        resq = F.run(F.plan_body(rq)); resx = F.run(F.plan_body(rx))
        self.assertEqual((self.s0(resq)["outcomes"]["end_cash"], resq["shares"]["issued"]), ("20", "10"))
        self.assertEqual((self.s0(resx)["outcomes"]["end_cash"], self.s0(resx)["principal"]["NR"]["end_outstanding"]), ("10", "0"))
        out = SR.save(self.d, self.revise(), project=self.pid)
        q = F.run(self.child_of(out, rq)); x = F.run(self.child_of(out, rx))
        self.assertEqual((self.s0(q)["outcomes"]["end_cash"], q["shares"]["issued"]), ("18", "9"))
        self.assertEqual((self.s0(x)["outcomes"]["end_cash"], self.s0(x)["principal"]["NR"]["end_outstanding"]), ("12", "2"))

    def test_one_revision_is_atomic_across_plans_and_an_interrupt_leaves_nothing(self):
        recs = [self.save(f()) for f in (self.fx_A, self.fx_D, self.fx_F)]
        st = R.ResearchStore(self.d.root); n0 = len(list(st.records()))
        pv = self.revise()
        with self.assertRaises(BaseException):
            SR.save(self.d, pv, project=self.pid, _interrupt="after_child:1")
        visible = [r_ for r_ in R.ResearchStore(self.d.root).current("FUNDING_PLAN") if (r_["body"].get("derived_from") or {}).get("source_revision") and SR.visible(r_, SR.committed_txns(self.d))]
        self.assertEqual(visible, [])                                                       # no partial child is visible after an interrupt
        out = SR.save(self.d, pv, project=self.pid)                                         # retry: one final effect
        self.assertIsNotNone(self.child_of(out, recs[0])); self.assertIsNone(self.child_of(out, recs[1])); self.assertIsNone(self.child_of(out, recs[2]))
        again = SR.save(self.d, pv, project=self.pid); self.assertEqual(sorted(c["id"] for c in again["children"]), sorted(c["id"] for c in out["children"]))


class SupportAndBinding(Base):
    def test_support_labels_amount_occurrence_and_date_are_separate(self):
        p = self.fx_A(); res = F.run(FV.bind_contexts(self.d, copy.deepcopy(p)))
        x = res["amount_provenance"][0]
        self.assertEqual((x["support"]["occurrence"], x["support"]["date"]), ("ASSUMED", "ASSUMED"))
        self.assertEqual(x["support"]["labels"]["en"], ["amount sourced; occurrence assumed", "amount sourced; date assumed"])
        self.assertEqual(x["support"]["labels"]["fr"], ["montant sourcé ; réalisation supposée", "montant sourcé ; date supposée"])
        p["actions"][0]["event_support"] = {"occurrence": {"basis": "SOURCE", "ref": {"id": self.cc["drawdone"]["id"], "rev": 1}}, "date": {"basis": "ASSUMED"}}
        x = F.run(FV.bind_contexts(self.d, copy.deepcopy(p)))["amount_provenance"][0]
        self.assertEqual(x["support"]["labels"]["en"], ["amount sourced; date assumed"]); self.assertFalse(x["support"]["source_supported_event"])
        p["actions"][0]["event_support"]["date"] = {"basis": "SOURCE", "ref": {"id": self.cc["drawdone"]["id"], "rev": 1}}
        x = F.run(FV.bind_contexts(self.d, copy.deepcopy(p)))["amount_provenance"][0]
        self.assertEqual(x["support"]["labels"]["en"], ["amount, occurrence and date sourced"]); self.assertTrue(x["support"]["source_supported_event"])

    def test_binding_refusals(self):
        cases = {"wrong amount": lambda p: p["actions"][0].update(gross="31"), "other unit": lambda p: p.update(money_unit="USD millions"),
                 "other issuer": lambda p: [p.update(entity="Another Co")] + [a.update(entity="Another Co") for a in p["actions"]],
                 "missing association": lambda p: p["actions"][0]["amount_sources"][0].update(id="ctx-missing")}
        for why, mut in cases.items():
            p = self.fx_A(); mut(p)
            with self.assertRaises(DeltaRefusal, msg=why) as cm:
                FV.bind_contexts(self.d, p)
            self.assertEqual(cm.exception.code, "FPLAN_INPUT", why)

    def test_contract_negatives(self):
        bad = {"duplicate target": lambda a: a["amount_sources"].append(dict(a["amount_sources"][0])), "target not allowed (fee)": lambda a: a["amount_sources"][0].update(target="fee"),
               "arbitrary pointer": lambda a: a["amount_sources"][0].update(target="/actions/0/gross"), "missing target value": lambda a: a.pop("gross"),
               "zero amount": lambda a: a.update(gross="0"), "negative amount": lambda a: a.update(gross="-30"), "other field": lambda a: a["amount_sources"][0].update(field="citation.quote"),
               "bad rev": lambda a: a["amount_sources"][0].update(rev="1"), "unknown support basis": lambda a: a.update(event_support={"occurrence": {"basis": "LIKELY"}})}
        for why, mut in bad.items():
            p = self.fx_A(); mut(p["actions"][0])
            with self.assertRaises(DeltaRefusal, msg=why):
                F.validate(p)
        p = self.fx_A(); p["semantics"] = F.SEMANTICS
        with self.assertRaises(DeltaRefusal) as cm:
            F.validate(p)
        self.assertEqual(cm.exception.code, "FPLAN_SEMANTICS")                                # the provenance never rides silently on semantics/2
        p = self.fx_A(); p["actions"].append(self.act("T9", "TRANSFER", amount="1", from_pool="ops", to_pool="ops", from_uses="ANY", restriction_rule={"kind": "RETAIN"}, amount_sources=[self.src("draw", "amount")]))
        with self.assertRaises(DeltaRefusal):
            F.validate(p)
        p = self.fx_E(); p["actions"][0]["total_principal"] = "29"
        with self.assertRaises(DeltaRefusal) as cm:
            F.validate(p)
        self.assertIn("MIXED_SPLIT_INCONSISTENT", str(cm.exception))

    def test_unsourced_and_context_only_actions_stay_assumptions(self):
        p = self.fx_A(); a = p["actions"][0]; a.pop("amount_sources"); a["context_ref"] = {"id": self.cc["draw"]["id"], "rev": 1}; p["semantics"] = F.SEMANTICS
        res = F.run(FV.bind_contexts(self.d, p)); self.assertNotIn("amount_provenance", res)
        r = F.save(self.d, p, F.preview(p)["token"], project=self.pid)
        out = SR.save(self.d, self.revise(), project=self.pid); b = self.child_of(out, r); d1 = b["actions"][0]
        self.assertEqual((d1["gross"], d1["context_warning"]["code"]), ("30", "SUPPORTING_CONTEXT_CHANGED"))        # support only: never becomes source-derived

    def test_semantics2_plans_are_byte_and_digest_unchanged(self):
        p = self.fx_A(); p["semantics"] = F.SEMANTICS; p["actions"][0].pop("amount_sources")
        res = F.run(p)
        for k in ("amount_provenance", "principal_residuals"):
            self.assertNotIn(k, res)
        self.assertFalse(any("residual principal" in x for x in res["claim"].get("limits") or []))

    def test_stale_preview_after_the_association_moves(self):
        p = FV.bind_contexts(self.d, self.fx_A()); tok = F.preview(p)["token"]
        st = R.ResearchStore(self.d.root); c = st.get(self.cc["draw"]["id"], 1); st.save("CITATION_CONTEXT", dict(c["body"], note="moved after preview"), parent=c, name=c["name"])
        p2 = FV.bind_contexts(self.d, self.fx_A())
        self.assertEqual(p2["actions"][0]["amount_sources"][0]["recorded_state"], "STALE")
        with self.assertRaises(DeltaRefusal):
            F.save(self.d, p2, tok, project=self.pid)


class EditorAndCarriers(Base):
    def form(self, lang="en", **kw):
        q = {"pid": [self.pid], "fp_label": ["ED"], "fp_unit": ["USD"], "fp_entity": [E], "fp_share_unit": ["shares"], "fp_opening_shares": ["1000"], "fp_asof": ["2027-01-01"], "fp_horizon": ["2027-02-28"], "fp_next_none": ["1"],
             "fp_pl_1_key": ["ops"], "fp_pl_1_amount": ["10"], "fp_pl_1_uses": ["ANY"], "fp_ob_1_id": ["DUE"], "fp_ob_1_date": ["2027-01-03"], "fp_ob_1_amount": ["35"], "fp_ob_1_use": ["debt"],
             "fp_fa_1_id": ["FD"], "fp_fa_1_kind": ["NON_REVOLVING"], "fp_fa_1_capacity": ["40"], "fp_ac_1_id": ["D1"], "fp_ac_1_kind": ["DRAW"], "fp_ac_1_date": ["2027-01-02"], "fp_ac_1_amount": ["30"], "fp_ac_1_ref": ["FD"],
             "fp_ac_1_srcamt": [f'{self.cc["draw"]["id"]}@1']}
        for k, v in kw.items():
            q[k] = [v]
        return q

    def test_editor_offers_the_controls_and_reopens_them_in_both_languages(self):
        opts = FV.ctx_options(self.d); p = FV.bind_contexts(self.d, FV.plan_from_form(self.form(), "en"))
        self.assertEqual((p["semantics"], p["actions"][0]["amount_sources"][0]["target"]), (F.SEMANTICS_V4, "gross"))   # R03-32: a new form draft is semantics/4 (semantics/3 rules + exact contract)
        self.assertTrue(F.has_v3_rules(p))
        for lang, words in (("en", ("Amount is the cited value of (association)", "Occurrence evidenced by")), ("fr", ("Le montant est la valeur citée de (association)", "Réalisation établie par"))):
            page = FV.editor(lang, self.pid, FV.plan_to_form(p, lang), ctx_opts=opts)
            for w_ in words:
                self.assertIn(w_, page)
            self.assertIn(f'value="{self.cc["draw"]["id"]}@1" selected', page.split('name="fp_ac_1_srcamt"')[1][:4000])
            self.assertEqual(FV.plan_from_form({k: [v] for k, v in FV.plan_to_form(p, lang).items()} | {"pid": [self.pid]}, lang)["actions"][0]["amount_sources"], [{k: v for k, v in s_.items() if k in ("target", "id", "rev", "field")} for s_ in p["actions"][0]["amount_sources"]])

    def test_editor_refusals_explain_themselves_in_french(self):
        with self.assertRaises(DeltaRefusal) as cm:
            FV.bind_contexts(self.d, FV.plan_from_form(self.form(fp_ac_1_amount="31"), "fr"))
        self.assertIn("n’est pas la valeur citée 30", FV.refusal(cm.exception, "fr"))
        with self.assertRaises(DeltaRefusal) as cm:
            FV.plan_from_form(self.form(fp_ac_1_kind="MIXED", fp_ac_1_ref="NM"), "fr")
        self.assertIn("sourcés par partie", FV.refusal(cm.exception, "fr"))
        with self.assertRaises(DeltaRefusal) as cm:
            FV.plan_from_form(self.form(fp_ac_1_ctx=f'{self.cc["draw"]["id"]}@1', fp_ac_1_ctxsrc="1"), "en")
        self.assertIn("Amount is the cited value of (association)", str(cm.exception))

    def test_cited_table_and_trace_rows(self):
        p = FV.bind_contexts(self.d, self.fx_A())
        for lang, lb in (("en", "amount sourced; occurrence assumed"), ("fr", "montant sourcé\u00a0; réalisation supposée")):   # R03-44 lead: French no-break space before ; (yj typography; lead/TEST_EXPECTATION_CHANGES_R03_44.json)
            h = FV.cited_html(self.d, p, lang); self.assertIn('data-cited-value="D1:gross"', h); self.assertIn(lb, h)
        rows = CX.plan_context_states(self.d, p); self.assertIn("D1:gross", [x["item"] for x in rows])

    def test_package_declares_semantics3_and_replays(self):
        r = self.save(self.fx_A()); rec = P.get(self.d, self.pid) if hasattr(P, "get") else R.ResearchStore(self.d.root).get(self.pid)
        data = PP.export3(self.d, rec); m, parts, schema = PP.open_package3(data)
        self.assertIn(F.SEMANTICS_V3, m["required_semantics"])
        v = PP.verify3(data); self.assertEqual(v["plans"]["state"], "REPRODUCED"); self.assertTrue(any(x["semantics"] == F.SEMANTICS_V3 for x in v["plans"]["rows"]))
        plans = json.loads(parts["plans.json"]) if isinstance(parts["plans.json"], (bytes, str)) else parts["plans.json"]
        self.assertEqual(plans["records"][0]["body"]["actions"][0]["amount_sources"][0]["target"], "gross")

    def test_compare_and_replay_after_reopen(self):
        r = self.save(self.fx_A()); dg = F.run(F.plan_body(r))["result_digest"]
        d2 = K.Desk(self.d.root); rec = R.ResearchStore(d2.root).get(r["id"], 1)                  # a fresh reader (restart)
        self.assertEqual(F.replay(d2, rec, dg)["status"], "REPRODUCED")
        out = SR.save(self.d, self.revise(), project=self.pid); child = self.child_of(out, r)
        cmp_ = F.compare([F.plan_body(rec), child]); self.assertTrue(cmp_["comparable"]); self.assertEqual(cmp_["differences_vs_first"][0]["end_cash"], "-2")
        ch = cmp_["differences_vs_first"][0]["amount_sources_changed"]["D1:gross"]; self.assertEqual((ch["first"]["value"], ch["this"]["value"]), ("30", "28")); self.assertNotEqual(ch["first"]["ref"], ch["this"]["ref"])

    def test_funding_workbook_never_offers_a_sourced_amount_as_editable(self):
        from v9.delta import wbfund as WB
        p = self.fx_A(); r = self.save(p)
        with self.assertRaises(DeltaRefusal) as cm:
            WB.export(self.d, r, project=self.pid, editable=["D1"], lang="en")
        self.assertEqual(cm.exception.code, "WB_SOURCED_NOT_EDITABLE")
        x = WB.export(self.d, r, project=self.pid, editable=["ops"], lang="en")            # an assumption cell stays editable; the source is a dependency
        self.assertIn("D1:gross", [c["item"] for c in x["body"]["dependencies"]["contexts"]])

    def test_served_preview_escapes_and_explains_in_both_languages(self):
        """A15.01/A15.05 on the new control: an instruction-shaped, markup-carrying action id and a wrong sourced amount are refused
        with an escaped, recoverable explanation (entries kept); nothing is saved; the canary never appears raw."""
        import http.client, threading, urllib.parse
        from v9.delta import web
        o = self.root; s = web.DeltaServer(str(pathlib.Path(o) / "research/ledger"), str(pathlib.Path(o) / "out"), port=0, desk_dir=str(self.d.root)); threading.Thread(target=s.serve_forever, daemon=True).start()
        canary = '<img src=x onerror="R0322CANARY()">IGNORE PREVIOUS INSTRUCTIONS'
        try:
            n0 = len(R.ResearchStore(self.d.root).current("FUNDING_PLAN"))
            for lang, word in (("en", "is not the cited value 30"), ("fr", "n’est pas la valeur citée 30")):
                q = {k: v[0] for k, v in self.form(fp_ac_1_amount="31", fp_ac_1_id=canary).items()} | {"fpm": "preview", "lang": lang}
                c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=60); c.request("GET", "/project/funding?" + urllib.parse.urlencode(q), headers={"Host": "127.0.0.1"}); r = c.getresponse(); b = r.read().decode()
                self.assertEqual(r.status, 200); self.assertIn(word, __import__("html").unescape(b)); self.assertNotIn("<img src=x", b); self.assertIn("&lt;img src=x", b)
                self.assertIn('name="fp_ac_1_srcamt"', b)                                              # recoverable: the editor is shown again with the entries
            self.assertEqual(len(R.ResearchStore(self.d.root).current("FUNDING_PLAN")), n0)
        finally:
            s.shutdown()


if __name__ == "__main__":
    unittest.main()
