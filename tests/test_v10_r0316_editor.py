"""R03-16 Stage A editor completion (R16-E01 transfers, R16-E02 item-level source contexts) through the SAME form parsing,
preview token, save, reopen and fork paths the browser uses (funding_view.plan_from_form / plan_to_form / bind_contexts,
fplan.preview/save, pfork). Browser interaction itself is covered by the installed-candidate journey A."""
import copy
import json
import pathlib
import tempfile
import unittest
from unittest import mock

from v9.delta import citectx as CX, ctxbind as CB, fplan as F, funding_view as FV, pcheck as CK, pfork as PF, research as R, rproject as P
from v9.delta.contracts import DeltaRefusal

C = json.loads((pathlib.Path(__file__).parent / "fixtures/r0316/FIXTURE_CONTRACT_R03_16_v1.json").read_text())["fixtures"]
F6 = CB.FIXTURE_HTML.encode()


class Desk:
    def __init__(self, root):
        self.root = pathlib.Path(root); self.meta = {}


def form_of(plan, lang="en", **extra):
    f = FV.plan_to_form(plan, lang); f.update(extra)
    return {k: [v] for k, v in f.items()}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.d = Desk(self.tmp.name); R.mark_isolated(self.d.root, "test"); self.st = R.ResearchStore(self.d.root)
        self.proj = P.create(self.d, name="Editor", question="Which payments are covered?")
        self.patch = mock.patch.object(CX, "_raw", lambda desk, sha, budget=None: F6); self.patch.start(); self.patch_open = mock.patch.object(CX, "_open", lambda desk, sha, budget=None: (F6, "VERIFIED")); self.patch_open.start(); self.addCleanup(self.patch_open.stop)   # R03-17a: check() reads through _open

    def tearDown(self):
        self.patch.stop(); self.tmp.cleanup()

    def save_form(self, q, lang="en", parent=None):
        plan = FV.bind_contexts(self.d, FV.plan_from_form(q, lang)); tok = F.preview(plan, target=parent, context_states=FV._ctx(self.d, plan))["token"]
        plan2 = FV.bind_contexts(self.d, FV.plan_from_form(q, lang))                     # the save handler re-reads the form
        return F.save(self.d, plan2, tok, parent=parent, project=self.proj["id"], name=plan2["label"])


class E01Transfers(Base):
    def test_transfer_rows_round_trip_save_reopen_and_keep_restrictions(self):
        for k in ("explicit_release", "retain_label_change", "unknown_release_authority"):
            p = C["F03"]["cases"][k]["plan"]
            for lang in ("en", "fr"):
                q = form_of(p, lang); plan = FV.plan_from_form(q, lang)
                t0 = next(a for a in p["actions"] if a["kind"] == "TRANSFER"); t1 = next(a for a in plan["actions"] if a["kind"] == "TRANSFER")
                for fld in ("date", "amount", "from_pool", "to_pool", "from_uses", "currency", "restriction_rule"):
                    self.assertEqual(t1[fld], t0[fld], (k, lang, fld))
                self.assertEqual(F.run(plan)["obligation_states"], F.run(p)["obligation_states"], (k, lang))
        rec = self.save_form(form_of(C["F03"]["cases"]["explicit_release"]["plan"]))
        again = FV.plan_to_form(F.plan_body(self.st.get(rec["id"], rec["revision"])), "en")
        self.assertEqual((again["fp_tr_1_rrule"], again["fp_tr_1_rbasis"], again["fp_tr_1_nuses"]), ("RELEASE", "HYPOTHETICAL", "coupon"))
        self.assertEqual(again["fp_tr_1_fuses"], "equipment")

    def test_label_change_never_releases_and_unknown_entity_stays_uncomputed(self):
        q = form_of(C["F03"]["cases"]["retain_label_change"]["plan"]); r = F.run(FV.plan_from_form(q, "en"))
        self.assertEqual(next(x for x in r["scenarios"][0]["outcomes"]["obligations"] if x["id"] == "C")["unpaid"], "10")
        q = form_of(C["F03"]["cases"]["explicit_release"]["plan"], fp_tr_1_tentity="?"); r = F.run(FV.plan_from_form(q, "en"))
        self.assertIsNone(next(x for x in r["scenarios"][0]["outcomes"]["obligations"] if x["id"] == "C")["paid"])
        q = form_of(C["F03"]["cases"]["explicit_release"]["plan"], fp_tr_1_currency="CAD")
        with self.assertRaises(DeltaRefusal) as cm:
            F.run(FV.plan_from_form(q, "en"))
        self.assertEqual(cm.exception.code, "FPLAN_TRANSFER_CURRENCY")

    def test_source_and_hypothetical_releases_are_visibly_different(self):
        p = copy.deepcopy(C["F03"]["cases"]["explicit_release"]["plan"])
        hyp = FV.result_html("en", F.run(p)); self.assertIn('data-release="HYPOTHETICAL"', hyp); self.assertIn("hypothetical", hyp)
        p["actions"][0]["restriction_rule"] = {"kind": "RELEASE", "basis": "SOURCE", "ref": "FICTIONAL agreement s.4", "new_uses": ["coupon"]}
        src = FV.result_html("en", F.run(p)); self.assertIn('data-release="SOURCE"', src); self.assertNotIn("hypothetical release", src)
        with self.assertRaises(DeltaRefusal):
            p["actions"][0]["restriction_rule"].pop("ref"); F.run(p)

    def test_transfer_survives_a_fork(self):
        rec = self.save_form(form_of(C["F03"]["cases"]["explicit_release"]["plan"]))
        self.proj = P.add_member(self.d, P.get(self.d, self.proj["id"]), {"kind": "SCHEDULE", "id": rec["id"], "rev": rec["revision"], "label": "x"}) if False else P.get(self.d, self.proj["id"])
        ck, self.proj = CK.checkpoint_and_attach(self.d, self.proj, note="with transfer")
        pv = PF.preview(self.d, ck, name="Fork T"); res = PF.fork(self.d, ck, name="Fork T", token=pv["token"])
        self.assertEqual(PF.verify(self.d, res)["state"], "PASS")
        nid, nrev = res["id_map"][f'{rec["id"]}@{rec["revision"]}'].split("@"); fb = F.plan_body(self.st.get(nid, int(nrev)))
        t0 = next(a for a in F.plan_body(rec)["actions"] if a["kind"] == "TRANSFER"); t1 = next(a for a in fb["actions"] if a["kind"] == "TRANSFER")
        self.assertEqual(t0["restriction_rule"], t1["restriction_rule"]); self.assertEqual(t0["from_uses"], t1["from_uses"])
        self.assertEqual(F.projection(fb)["projection_digest"], F.projection(F.plan_body(rec))["projection_digest"])

    def test_cancel_and_refused_preview_write_nothing(self):
        before = len(self.st.records("FUNDING_PLAN")) if hasattr(self.st, "records") else 0
        q = form_of(C["F03"]["cases"]["explicit_release"]["plan"], fp_tr_1_amount="5.0.0")
        with self.assertRaises(DeltaRefusal):
            FV.plan_from_form(q, "en")
        FV.plan_from_form(form_of(C["F03"]["cases"]["explicit_release"]["plan"]), "en")              # a preview build writes nothing
        self.assertEqual(len(self.st.records("FUNDING_PLAN")) if hasattr(self.st, "records") else 0, before)


class E02Contexts(Base):
    def association(self, req):
        pr = CB.propose(F6, 0, 2, 1)
        prop = {"state": "PROPOSED", "question": {"tid": "ZZ-T1", "version": 1}, "citation": {"fact_id": "fact:ZZ:cash", "sha256": pr["locator"]["doc_sha256"], "value": "10", "unit": "USD_million", "quote": "Parent A cash"}, "proposal": pr, "dei_mapping": {}}
        return prop, CX.save(self.d, CX.draft(prop, req, use_source_mapping=False), project=self.proj["id"])

    def plan_with(self, value, **kw):
        p = copy.deepcopy(C["F01"]["cases"]["p_after_r_receipts_first"]["plan"]); q = form_of(p); q.update({k: [v] for k, v in kw.items()}); q["fp_rc_1_ctx"] = [value]
        return q

    def test_exact_version_selection_is_recorded_shown_reopened_and_enforced(self):
        prop, cc = self.association({"currency": "USD", "period": {"type": "POINT", "end": "2026-09-30"}})
        opts = FV.ctx_options(self.d); self.assertIn((f'{cc["id"]}@1', opts[0][1]), opts)
        rec = self.save_form(self.plan_with(f'{cc["id"]}@1'))
        item = F.plan_body(rec)["receipts"][0]; self.assertEqual(item["context_ref"]["id"], cc["id"]); self.assertEqual(item["context_ref"]["rev"], 1)
        self.assertIn(item["context_ref"]["recorded_state"], ("SUPPORTED", "PARTLY_CHECKED"))
        self.assertEqual(FV.plan_to_form(F.plan_body(rec), "en")["fp_rc_1_ctx"], f'{cc["id"]}@1')       # reopen: the same exact selection
        states = FV._ctx(self.d, F.plan_body(rec)); html = FV.result_html("fr", F.run(F.plan_body(rec), context_states=states))
        self.assertIn('data-contexts="1"', html)
        # the association is revised: the saved binding is stale and blocks the claim on every surface reading it
        CX.save(self.d, CX.draft(prop, {"currency": "CAD"}, use_source_mapping=False), parent=self.st.get(cc["id"]), project=self.proj["id"])
        st2 = FV._ctx(self.d, F.plan_body(rec)); self.assertEqual(st2[0]["state"], "STALE")
        r_ = F.run(F.plan_body(rec), context_states=st2)
        self.assertEqual(r_["claim"]["state"], "NOT_SHOWN"); self.assertTrue(any(x.startswith("SOURCE_CONTEXT_STALE") for x in r_["claim"]["reasons"]))
        self.assertEqual(F.projection(F.plan_body(rec), r_)["outcome"]["claim"]["state"], "NOT_SHOWN")
        brief = FV.result_html("en", r_); self.assertIn('data-ctx-state="STALE"', brief)

    def test_changed_context_between_preview_and_save_makes_the_preview_stale(self):
        prop, cc = self.association({"currency": "USD", "period": {"type": "POINT", "end": "2026-09-30"}})
        q = self.plan_with(f'{cc["id"]}@1'); plan = FV.bind_contexts(self.d, FV.plan_from_form(q, "en")); tok = F.preview(plan)["token"]
        b = self.st.get(cc["body"]["binding"]["id"]); nb = copy.deepcopy(b["body"]); nb["assumptions"] = {"note": "revised"}
        self.st.save("CONTEXT_BINDING", nb, parent=b, name=b["name"])
        with self.assertRaises(DeltaRefusal) as cm:
            F.save(self.d, FV.bind_contexts(self.d, FV.plan_from_form(q, "en")), tok, project=self.proj["id"])
        self.assertEqual(cm.exception.code, "FPLAN_STALE_PREVIEW")

    def test_detaching_a_conflicting_context_never_launders_support(self):
        prop, cc = self.association({"currency": "CAD"})                                              # CONFLICT
        rec = self.save_form(self.plan_with(f'{cc["id"]}@1'))
        r1 = F.run(F.plan_body(rec), context_states=FV._ctx(self.d, F.plan_body(rec))); self.assertEqual(r1["claim"]["state"], "NOT_SHOWN")
        rec2 = self.save_form(self.plan_with(f'{cc["id"]}@1', fp_rc_1_ctxdetach="1"), parent=rec)
        item = F.plan_body(rec2)["receipts"][0]
        self.assertNotIn("context_ref", item); self.assertEqual(item["context_detached"]["state_at_detach"], "CONFLICT"); self.assertEqual(item["origin"], "ASSUMPTION")
        r2 = F.run(F.plan_body(rec2), context_states=FV._ctx(self.d, F.plan_body(rec2)))
        self.assertEqual(r2["claim"]["state"], "LISTED_OBLIGATIONS_COVERED_UNDER_UNSUPPORTED_ASSUMPTIONS")
        self.assertNotEqual(r2["claim"]["state"], "LISTED_OBLIGATIONS_COVERED"); self.assertIn("CONFLICT", r2["claim"]["text"])
        self.assertEqual(FV.plan_to_form(F.plan_body(rec2), "en")["fp_rc_1_ctxdetach"], "1")
        bad = copy.deepcopy(F.plan_body(rec2)); bad["receipts"][0]["origin"] = "SOURCE"; bad["receipts"][0]["ref"] = "x"
        with self.assertRaises(DeltaRefusal):
            F.validate(bad)

    def test_contexts_bind_on_actions_and_fork_rewrites_them(self):
        prop, cc = self.association({"currency": "USD", "period": {"type": "POINT", "end": "2026-09-30"}})
        p = C["F03"]["cases"]["explicit_release"]["plan"]; q = form_of(p); q["fp_tr_1_ctx"] = [f'{cc["id"]}@1']
        rec = self.save_form(q); self.assertEqual(FV._ctx(self.d, F.plan_body(rec))[0]["item"], "T5")
        ck, proj = CK.checkpoint_and_attach(self.d, P.get(self.d, self.proj["id"]), note="ctx")
        pv = PF.preview(self.d, ck, name="Fork C"); res = PF.fork(self.d, ck, name="Fork C", token=pv["token"]); self.assertEqual(PF.verify(self.d, res)["state"], "PASS")
        nid, nrev = res["id_map"][f'{rec["id"]}@{rec["revision"]}'].split("@"); fb = F.plan_body(self.st.get(nid, int(nrev)))
        new_cc = res["id_map"][f'{cc["id"]}@1'].split("@")[0]
        self.assertEqual(next(a for a in fb["actions"] if a["kind"] == "TRANSFER")["context_ref"]["id"], new_cc)


class Ordering(Base):
    def test_stated_order_lines_and_contradiction_through_the_form(self):
        p = C["F01"]["cases"]["receipts_first_contradicted"]["plan"]
        for lang, word in (("en", "after"), ("fr", "après")):
            q = form_of(p, lang); q["fp_precedence"] = [f"R {word} P"]
            plan = FV.plan_from_form(q, lang); self.assertEqual(plan["ordering"]["precedence"], [["R", "P"]])
            with self.assertRaises(DeltaRefusal) as cm:
                F.ordering_check(plan)
            self.assertEqual(cm.exception.code, "FPLAN_ORDER_CONTRADICTION")
            self.assertNotIn("contradicts", FV.refusal(cm.exception, "fr")) if lang == "fr" else None
        q = form_of(p); q["fp_precedence"] = ["R before P"]
        with self.assertRaises(DeltaRefusal):
            FV.plan_from_form(q, "en")

    def test_v1_plan_keeps_its_semantics_unless_the_user_opts_in(self):
        rec = F.save(self.d, F.fixture("K02staged"), F.preview(F.fixture("K02staged"))["token"], project=self.proj["id"])
        f = FV.plan_to_form(F.plan_body(rec), "en"); self.assertEqual(f["fp_semantics"], F.SEMANTICS_V1)
        self.assertEqual(FV.plan_from_form({k: [v] for k, v in f.items()}, "en")["semantics"], F.SEMANTICS_V1)
        f["fp_migrate"] = "1"; self.assertEqual(FV.plan_from_form({k: [v] for k, v in f.items()}, "en")["semantics"], F.SEMANTICS)
        self.assertIn('data-semantics="v1"', FV.editor("en", self.proj["id"], FV.plan_to_form(F.plan_body(rec), "en")))
        self.assertIn('data-semantics="v1"', FV.result_html("en", F.run(F.plan_body(rec))))


if __name__ == "__main__":
    unittest.main()
