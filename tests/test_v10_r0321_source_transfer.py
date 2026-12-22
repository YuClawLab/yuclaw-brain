"""R03-21 W02: a transfer's amount can be declared to BE a cited value through the plan editor, is checked (issuer, currency,
scale, amount, exact association version), is revised with its source, and never releases restrictions by itself.

Fixture: the R03-19 same-issuer journey (practice-init --question-journey; ZZFX, ZZ Fixture Co, FICTIONAL). The expected
consequences below were written to run/v10/evidence_r0321_completion_*/w02/EXPECTED_BEFORE_RUN.json before any transfer run:
pools ops 10 (ANY) and escrow 40 (capex); T1 on 2027-01-02 moves the cited 'Payment due' amount from escrow to ops under a
HYPOTHETICAL release to 'debt'; DUE (cited) and FEE 4 (cited) are due 2027-01-03.
  S0: T1 30 -> escrow 10, debt lot 30, ANY 10; DUE 30 + FEE 4 paid from 40 eligible; end cash 16 (6 eligible + 10 escrow).
  S1: T1 28 -> escrow 12, debt lot 28, ANY 10; DUE 28 + FEE 4 paid from 38 eligible; end cash 18 (6 eligible + 12 escrow).
  RETAIN instead of RELEASE: escrow stays 'capex' (a label change), only ops 10 can pay debt -> DUE short when due."""
import json
import pathlib
import tempfile
import unittest

from v9.delta import citectx as CX, desk as K, finverse as FI, fplan as F, funding_view as FV, ppackage as PP, practice as PR, research as R, rproject as P, srcindex as SI, srcrev as SR
from v9.delta.contracts import DeltaRefusal


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(self.tmp.name) / "w", f15_whole_units=True); self.d = K.Desk(o["desk"]); self.root = pathlib.Path(o["root"])
        self.f = PR.seed_f15(self.d, o["root"], with_question=True, whole_units=True); Q = self.f["Q"]; self.cc = {}
        for k in ("due", "fee"):
            p = CX.propose(self.d, Q["question"]["tid"], 1, Q["facts"][k]); self.cc[k] = CX.save(self.d, CX.draft(p, {"currency": "USD"}, use_source_mapping=False), project=self.f["project"])

    def tearDown(self):
        self.tmp.cleanup()

    def q(self, *, rule="RELEASE", basis="HYPOTHETICAL", tamt="30", src=True, unit="USD", entity="ZZ Fixture Co", lang="en", label="TR", receipt=False, order=False):
        q = {"pid": [self.f["project"]], "fp_label": [label], "fp_unit": [unit], "fp_entity": [entity], "fp_share_unit": ["shares"], "fp_opening_shares": ["1000"], "fp_asof": ["2027-01-01"], "fp_horizon": ["2027-02-28"], "fp_next_none": ["1"],
             "fp_pl_1_key": ["ops"], "fp_pl_1_amount": ["10"], "fp_pl_1_uses": ["ANY"], "fp_pl_2_key": ["escrow"], "fp_pl_2_amount": ["40"], "fp_pl_2_uses": ["capex"]}
        for n, (oid, amt, k) in enumerate((("DUE", "30", "due"), ("FEE", "4", "fee")), 1):
            q |= {f"fp_ob_{n}_id": [oid], f"fp_ob_{n}_date": ["2027-01-03"], f"fp_ob_{n}_amount": [amt], f"fp_ob_{n}_use": ["debt"], f"fp_ob_{n}_ctx": [f'{self.cc[k]["id"]}@1'], f"fp_ob_{n}_ctxsrc": ["1"]}
        q |= {"fp_tr_1_id": ["T1"], "fp_tr_1_date": ["2027-01-02"], "fp_tr_1_amount": [tamt], "fp_tr_1_from": ["escrow"], "fp_tr_1_fuses": ["capex"], "fp_tr_1_to": ["ops"], "fp_tr_1_rrule": [rule],
              "fp_tr_1_rbasis": [basis if rule == "RELEASE" else ""], "fp_tr_1_nuses": ["debt" if rule == "RELEASE" else ""], "fp_tr_1_ctx": [f'{self.cc["due"]["id"]}@1']} | ({"fp_tr_1_ctxsrc": ["1"]} if src else {})
        if order:
            q["fp_precedence"] = ["FEE after DUE"]
        if receipt:
            q |= {"fp_rc_1_id": ["R1"], "fp_rc_1_date": ["2027-01-02"], "fp_rc_1_amount": ["0"], "fp_rc_1_uses": ["ANY"]}
        return q

    def child(self, out, parent_id):
        st = R.ResearchStore(self.d.root)
        for c in out["children"]:
            r_ = st.get(c["id"], c["revision"])
            if r_["kind"] == "FUNDING_PLAN" and (r_["body"].get("derived_from") or {}).get("plan", {}).get("id") == parent_id:
                return r_
        raise AssertionError("no revised plan child")

    def plan(self, **kw):
        return FV.bind_contexts(self.d, FV.plan_from_form(self.q(**kw), kw.get("lang", "en")))

    def save(self, **kw):
        p = self.plan(**kw); return F.save(self.d, p, F.preview(p)["token"], project=self.f["project"])

    @staticmethod
    def s0(res):
        return res["scenarios"][0]["outcomes"]


class TransferControl(Base):
    def test_editor_offers_the_cited_value_box_on_transfer_rows_in_both_languages(self):
        opts = FV.ctx_options(self.d)
        for lang, word in (("en", "Amount is the cited value (source)"), ("fr", "Le montant est la valeur citée (source)")):
            page = FV.editor(lang, self.f["project"], FV.plan_to_form(self.plan(), lang), ctx_opts=opts)
            self.assertIn('name="fp_tr_1_ctxsrc"', page); self.assertIn("checked", page.split('name="fp_tr_1_ctxsrc"')[1][:40]); self.assertIn(word, page)
            self.assertNotIn('name="fp_ac_1_ctxsrc"', page)                                   # actions: no such control (representation gap)

    def test_sourced_transfer_matches_the_recorded_expectation(self):
        p = self.plan(); t1 = [a for a in p["actions"] if a["id"] == "T1"][0]
        self.assertEqual((t1["origin"], t1["ref"], t1["restriction_rule"]["kind"]), ("SOURCE", {"id": self.cc["due"]["id"], "rev": 1, "field": "citation.value"}, "RELEASE"))
        res = F.run(p); o = self.s0(res)
        self.assertEqual(res["obligation_states"], {"DUE": "PAID", "FEE": "PAID"}); self.assertEqual(o["end_cash"], "16")
        self.assertEqual(o["end_by_lot"]["ZZ Fixture Co|capex"], "10"); self.assertEqual(res["transfers"][0]["amount"], "30")
        self.assertTrue(any("hypothetical release" in x for x in res["claim"]["limits"]))      # the cited amount did not make the release a source fact

    def test_source_revision_changes_the_transfer_in_a_new_draft_and_keeps_the_old_plan(self):
        pq = self.save(); digest = F.run(F.plan_body(pq))["result_digest"]
        pv = SR.preview_document(self.d, self.f["documents"]["s0"], self.f["documents"]["s1"], project=self.f["project"])
        row = {c["key"]: c for c in pv["children"]}[f'{pq["id"]}@1']
        self.assertEqual((row["old"]["paid"], row["old"]["end_cash"], row["new"]["paid"], row["new"]["end_cash"]), ({"DUE": "30", "FEE": "4"}, "16", {"DUE": "28", "FEE": "4"}, "18"))
        out = SR.save(self.d, pv, project=self.f["project"]); b = F.plan_body(self.child(out, pq["id"])); t1 = [a for a in b["actions"] if a["id"] == "T1"][0]
        self.assertEqual((t1["amount"], t1["restriction_rule"]["kind"], t1["restriction_rule"]["basis"]), ("28", "RELEASE", "HYPOTHETICAL"))   # only the amount moved
        self.assertIn({"item": "T1", "field": "amount", "origin": "SOURCE", "old": "30", "new": "28"}, [{k: c[k] for k in ("item", "field", "origin", "old", "new")} for c in b["derived_from"]["changes"]])
        res = F.run(b); o = self.s0(res); self.assertEqual((o["end_cash"], o["end_by_lot"]["ZZ Fixture Co|capex"]), ("18", "12"))
        self.assertEqual(F.replay(self.d, pq, digest)["status"], "REPRODUCED"); self.assertEqual(F.plan_body(R.ResearchStore(self.d.root).get(pq["id"], 1))["actions"][0]["amount"], "30")

    def test_unticked_transfer_stays_an_assumption_through_revision(self):
        pq = self.save(src=False)
        pv = SR.preview_document(self.d, self.f["documents"]["s0"], self.f["documents"]["s1"], project=self.f["project"])
        out = SR.save(self.d, pv, project=self.f["project"]); child = F.plan_body(self.child(out, pq["id"]))
        t1 = [a for a in child["actions"] if a["id"] == "T1"][0]
        self.assertEqual((t1["amount"], t1["origin"], t1["context_warning"]["code"]), ("30", "ASSUMPTION", "SUPPORTING_CONTEXT_CHANGED"))


class RestrictionsUnchanged(Base):
    def test_a_cited_amount_under_retain_moves_no_usable_cash(self):
        res = F.run(self.plan(rule="RETAIN"))                     # 10 eligible against 34 due the same day, no stated order: which one is short is unknown
        self.assertEqual(res["obligation_states"], {"DUE": "DAY_SHORTFALL_PRIORITY_UNKNOWN", "FEE": "DAY_SHORTFALL_PRIORITY_UNKNOWN"})
        self.assertIn("RESTRICTIONS_RETAINED_LABEL_ONLY", [k["reason"] for k in res["kept_out"]]); self.assertNotEqual(res["claim"]["state"], "LISTED_OBLIGATIONS_COVERED")
        res = F.run(self.plan(rule="RETAIN", order=True))         # with 'FEE after DUE' stated: DUE is short when due
        self.assertEqual(res["obligation_states"]["DUE"], "SHORT_WHEN_DUE")

    def test_unknown_release_basis_is_not_computed(self):
        res = F.run(self.plan(basis="UNKNOWN"))
        self.assertIn("TRANSFER_NOT_COMPUTED_RELEASE_AUTHORITY_UNKNOWN:T1", res["claim"].get("reasons", [])); self.assertNotEqual(res["claim"]["state"], "LISTED_OBLIGATIONS_COVERED")

    def test_a_source_release_still_needs_its_own_reference(self):
        try:                                                             # the cited amount never stands in for the release's own reference
            res = F.run(self.plan(basis="SOURCE"))
        except DeltaRefusal as exc:
            self.assertIn("source release needs its reference", str(exc)); return
        self.assertEqual(res["state"], "INVALID"); self.assertTrue(any("source release needs its reference" in p_["detail"] for p_ in res["problems"]), res["problems"])


class Refusals(Base):
    def test_wrong_amount_unit_issuer_or_locale_value_is_refused(self):
        for kw, msg in (({"tamt": "31"}, "not the cited value"), ({"unit": "USD millions", "tamt": "30"}, "nothing is converted"), ({"entity": "Other Fixture Co"}, "nothing is carried across issuers"),
                        ({"tamt": "30,5", "lang": "fr"}, "not the cited value")):
            with self.assertRaisesRegex(DeltaRefusal, msg, msg=kw):
                self.plan(**kw)

    def test_each_cited_value_refusal_is_explained_in_french(self):
        cases = (({"tamt": "31"}, "n’est pas la valeur citée 30"), ({"unit": "USD millions", "tamt": "30"}, "rien n’est converti"), ({"entity": "Other Fixture Co"}, "rien n’est reporté d’un émetteur à l’autre"))
        for kw, fr in cases:
            with self.assertRaises(DeltaRefusal) as cm:
                self.plan(**kw)
            self.assertIn(fr, FV.refusal(cm.exception, "fr"), kw); self.assertNotIn("Saisie du plan non valide", FV.refusal(cm.exception, "fr"))
        q = self.q() | {"fp_ac_1_id": ["D1"], "fp_ac_1_kind": ["DRAW"], "fp_ac_1_date": ["2027-01-05"], "fp_ac_1_ref": ["RCF"], "fp_ac_1_amount": ["30"], "fp_ac_1_ctx": [f'{self.cc["due"]["id"]}@1'], "fp_ac_1_ctxsrc": ["1"]}
        with self.assertRaises(DeltaRefusal) as cm:
            FV.plan_from_form(q, "fr")
        self.assertIn("opération de financement", FV.refusal(cm.exception, "fr"))

    def test_action_amount_cannot_be_marked_as_cited(self):
        q = self.q() | {"fp_ac_1_id": ["D1"], "fp_ac_1_kind": ["DRAW"], "fp_ac_1_date": ["2027-01-05"], "fp_ac_1_ref": ["RCF"], "fp_ac_1_amount": ["30"], "fp_ac_1_ctx": [f'{self.cc["due"]["id"]}@1'], "fp_ac_1_ctxsrc": ["1"],
                        "fp_fa_1_id": ["RCF"], "fp_fa_1_kind": ["REVOLVER"], "fp_fa_1_capacity": ["100"], "fp_fa_1_confirmed": ["yes"]}
        with self.assertRaisesRegex(DeltaRefusal, "financing action's amount is not marked as the cited value through its source context"):   # R03-22: the action's own control exists now
            FV.plan_from_form(q, "en")
        q.pop("fp_ac_1_ctxsrc"); p = FV.bind_contexts(self.d, FV.plan_from_form(q, "en")); d1 = [a for a in p["actions"] if a["id"] == "D1"][0]
        self.assertEqual((d1.get("facility"), d1.get("origin"), "ref" in d1), ("RCF", "ASSUMPTION", False))   # supporting context only; the facility reference is untouched

    def test_context_change_between_preview_and_save_makes_the_preview_stale(self):
        p = self.plan(); tok = F.preview(p)["token"]
        src = self.root / SI.load(self.d.root)["documents"][self.f["documents"]["s0"]]["paths"][0]; orig = src.read_bytes()
        src.write_bytes(orig.replace(b"30", b"31"))
        with self.assertRaises(DeltaRefusal) as cm:
            F.save(self.d, self.plan(), tok, project=self.f["project"])
        self.assertEqual(cm.exception.code, "FPLAN_STALE_PREVIEW")
        src.write_bytes(orig); self.assertEqual(F.save(self.d, self.plan(), tok, project=self.f["project"])["revision"], 1)


class Carried(Base):
    def test_package_carries_the_transfer_source_state_and_the_recipient_reproduces_it(self):
        pq = self.save(); pk = PP.export3(self.d, P.get(self.d, self.f["project"])); v = PP.verify3(pk)
        self.assertEqual(v["arithmetic"]["state"], "REPRODUCED")
        import io, zipfile
        plans = json.loads(zipfile.ZipFile(io.BytesIO(pk)).read("plans.json")); row = [r for r in plans["source_status_at_export"]["rows"] if r["plan"] == f'{pq["id"]}@1'][0]
        self.assertIn(("T1", "SUPPORTED"), [(c["item"], c["state"]) for c in row["contexts"]]); self.assertEqual(row["claim"], "LISTED_OBLIGATIONS_COVERED")

    def test_cited_amounts_table_shows_issuer_value_line_and_restriction_in_both_languages(self):
        pq = self.save()
        for lang, words in (("en", ["Amounts that are the cited value", "ZZ Fixture Co", "January 3, 2027", "transfer", "released — basis", "never releases restrictions"]),
                            ("fr", ["Montants égaux à la valeur citée", "ZZ Fixture Co", "virement", "levées — fondement", "ne lève jamais de restriction"])):
            page = FV.v_funding(self.d, lang, {"pid": [self.f["project"]], "plan": [pq["id"]]}, "x").decode()
            for w in words:
                self.assertIn(w, page, (lang, w))
            self.assertIn('data-cited-value="T1"', page)

    def test_inverse_unchanged_with_a_sourced_transfer_in_the_plan(self):
        p = self.plan(receipt=True, rule="RETAIN", order=True)         # DUE short (10 eligible); the receipt R1 is the one unrestricted variable
        r = FI.inverse(p, "R1", 0, 40, 41, target="DUE"); self.assertEqual((r["outcome"], r.get("threshold")), ("THRESHOLD_FOUND", "20"))
        self.assertEqual(FI.inverse(p, "T1", 0, 40, 41, target="DUE")["outcome"], "INVALID_CANDIDATE")    # a transfer is not the inverse's variable


if __name__ == "__main__":
    unittest.main()
