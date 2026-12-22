"""R03-19 W03: two controls the connected journey needed but the served UI lacked.

1. The plan editor could bind an item to a saved association but always recorded it as an ASSUMPTION, so a source revision kept
   the old amount (with a warning) and 30 -> 28 could not be reached from the browser. 'Amount is the cited value' now records
   origin SOURCE with a reference to that exact association version, refused unless the amount and unit equal the citation.
2. No served control created a next-source request (only the function existed). The reopened association now offers one,
   prefilled from the cited line, saved into the chosen project."""
import pathlib
import tempfile
import unittest

from v9.delta import citectx as CX, desk as K, fplan as F, funding_view as FV, practice as PR, project_view2 as PV, research as R, rproject as P, srcrev as SR
from v9.delta.contracts import DeltaRefusal


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(self.tmp.name) / "w", f15_whole_units=True); self.d = K.Desk(o["desk"])
        self.f = PR.seed_f15(self.d, o["root"], with_question=True, whole_units=True); self.Q = self.f["Q"]; self.cc = {}
        for k in ("due", "fee"):
            p = CX.propose(self.d, self.Q["question"]["tid"], 1, self.Q["facts"][k])
            self.cc[k] = CX.save(self.d, CX.draft(p, {"currency": "USD"}, use_source_mapping=False), project=self.f["project"])

    def tearDown(self):
        self.tmp.cleanup()

    def form(self, src=True, due="30", unit="USD", lang="en"):
        q = {"pid": [self.f["project"]], "fp_label": ["PQ form"], "fp_unit": [unit], "fp_entity": ["ZZ Fixture Co"], "fp_share_unit": ["shares"], "fp_opening_shares": ["1000"], "fp_asof": ["2027-01-01"],
             "fp_horizon": ["2027-02-28"], "fp_next_none": ["1"], "fp_pl_1_key": ["ops"], "fp_pl_1_amount": ["40"], "fp_pl_1_uses": ["ANY"]}
        for n, (oid, amt, k) in enumerate((("DUE", due, "due"), ("FEE", "4", "fee")), 1):
            q |= {f"fp_ob_{n}_id": [oid], f"fp_ob_{n}_date": ["2027-01-03"], f"fp_ob_{n}_amount": [amt], f"fp_ob_{n}_use": ["debt"], f"fp_ob_{n}_ctx": [f'{self.cc[k]["id"]}@1']}
            if src:
                q[f"fp_ob_{n}_ctxsrc"] = ["1"]
        return FV.bind_contexts(self.d, FV.plan_from_form(q, lang))


class CitedValue(Base):
    def test_editor_sourced_plan_is_revised_30_to_28_and_end_cash_6_to_8(self):
        plan = self.form(); pq = F.save(self.d, plan, F.preview(plan)["token"], project=self.f["project"])
        self.assertEqual([(o["origin"], o["ref"]["field"]) for o in plan["obligations"]], [("SOURCE", "citation.value")] * 2)
        pv = SR.preview_document(self.d, self.f["documents"]["s0"], self.f["documents"]["s1"], project=self.f["project"]); row = {c["key"]: c for c in pv["children"]}[f'{pq["id"]}@1']
        self.assertEqual((row["old"]["paid"], row["old"]["end_cash"], row["new"]["paid"], row["new"]["end_cash"]), ({"DUE": "30", "FEE": "4"}, "6", {"DUE": "28", "FEE": "4"}, "8"))
        self.assertEqual(FV.plan_to_form(F.plan_body(pq), "en")["fp_ob_1_ctxsrc"], "1")              # the choice survives reopening the editor

    def test_unticked_item_stays_an_assumption_with_a_warning(self):
        plan = self.form(src=False); pq = F.save(self.d, plan, F.preview(plan)["token"], project=self.f["project"])
        pv = SR.preview_document(self.d, self.f["documents"]["s0"], self.f["documents"]["s1"], project=self.f["project"]); row = {c["key"]: c for c in pv["children"]}[f'{pq["id"]}@1']
        self.assertEqual(row["new"]["paid"], {"DUE": "30", "FEE": "4"})                             # an assumption keeps its value

    def test_a_different_amount_or_unit_is_refused(self):
        with self.assertRaisesRegex(DeltaRefusal, "not the cited value"):
            self.form(due="31")
        with self.assertRaisesRegex(DeltaRefusal, "nothing is converted"):
            self.form(unit="USD millions")
        with self.assertRaisesRegex(DeltaRefusal, "not the cited value"):
            self.form(due="30,5", lang="fr")


class NextSourceRequest(Base):
    def test_reopened_association_offers_a_prefilled_request_in_both_languages(self):
        from v9.delta import context_view as CV
        for lang, word in (("en", "Request the next source"), ("fr", "Demander la prochaine source")):
            page = CV.v_context(self.d, lang, self.Q["ticker"], {"tid": [self.Q["question"]["tid"]], "v": ["1"], "cc": [self.cc["due"]["id"]]}, "tok")
            page = page.decode() if isinstance(page, bytes) else page
            self.assertIn(word, page); self.assertIn('action="/project/request/save', page); self.assertIn('value="Payment due"', page); self.assertIn('value="ZZFX-T1.v1"', page)

    def test_saved_request_joins_the_project_and_a_bad_kind_is_refused(self):
        form = {"pid": self.f["project"], "entity": "ZZ Fixture Co", "metric": "Payment due", "period": "2027-01-03", "source_class": "ISSUER_FILING", "question_id": "ZZFX-T1.v1", "thesis_id": "ZZFX-T1"}
        self.assertEqual(PV.post(self.d, "/project/request/save", form, {}, "en", "x")[0], "redirect")
        m = [x for x in P.get(self.d, self.f["project"])["body"]["members"] if x["kind"] == "SOURCE_REQUEST"]
        self.assertEqual(len(m), 1); b = R.ResearchStore(self.d.root).get(m[0]["id"])["body"]
        self.assertEqual((b["entity"], b["metric"], b["question_id"], b["source_class"]), ("ZZ Fixture Co", "Payment due", "ZZFX-T1.v1", "ISSUER_FILING"))
        n0 = len(R.ResearchStore(self.d.root).records("SOURCE_REQUEST"))
        self.assertEqual(PV.post(self.d, "/project/request/save", dict(form, source_class="RUN_COMMAND"), {}, "en", "x")[1], 409)
        self.assertEqual(PV.post(self.d, "/project/request/save", dict(form, metric=""), {}, "en", "x")[1], 409)
        self.assertEqual(len(R.ResearchStore(self.d.root).records("SOURCE_REQUEST")), n0)


class PracticeCommand(unittest.TestCase):
    def test_practice_init_question_journey_creates_the_starting_workspace(self):
        import contextlib, io, json
        from v9.delta import cli
        with tempfile.TemporaryDirectory() as td:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(cli.main(["practice-init", str(pathlib.Path(td) / "w"), "--question-journey"]), 0)
            out = json.loads(buf.getvalue()); qj = out["question_journey"]
            self.assertEqual((qj["ticker"], qj["question"]), ("ZZFX", "ZZFX-T1 v1")); self.assertTrue(qj["start"].startswith("/thesis/context?company=ZZFX"))
            d = K.Desk(out["desk"]); self.assertEqual(d.company("ZZFX")["name"], "ZZ Fixture Co"); self.assertTrue(R.is_isolated(d.root))


if __name__ == "__main__":
    unittest.main()
