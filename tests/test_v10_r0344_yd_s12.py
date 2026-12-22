"""R03-44 worker yd (order §12 counterexample discovery, §09 debt/financing): regression tests on FICTIONAL data only.

YD-STRESS-DIR-01   the stress grid said "The unstressed base point (first listed values) already fails" for the mandatory example although
                   the thesis base (release 140) holds and the release axis is listed in DEcreasing-stress order; the page now states the
                   listed-order contradiction seen in the tested cells and that the first listed point is not the base.
YD-STRESS-HELD-01  the customer could not choose the value an unstressed input is held at (always its first listed value): held values are
                   now selectable (listed values only), kept through save / export / language switch, and a held value that is not the
                   thesis base value is stated.
YD-SENS-RESUME-01  a saved, incomplete sensitivity run could be continued only from the redirect URL: reopening the sensitivity page now
                   lists the plan's saved runs with "continue" (same plan version and domain only).
YD-FINV-CAUSE-01   the bounded receipt inverse on a plan whose debt payment depends on which eligible cash pays first said only
                   "undecidable: DEBT=ORDER_DEPENDENT" (wrong cause, English in French); the cause is now named in the customer's terms.
YD-RECOVERY-SCOPE-01 the smallest-tested-set page did not say that larger sets were not evaluated (a larger set without the shown option
                   may also meet the target).
YD-FPLAN-HZ-01     a cash redemption dated after the horizon was silently not run; with 'none listed after the horizon' the plan read
                   "listed obligations covered" with no limit. The first screen and the plan list now say it is not complete funding
                   (read-time only: result, projection and digests unchanged).
Unittest-compatible (Python 3.10 floor without pytest)."""
from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest
import urllib.parse

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from v9.delta import desk as K, finverse as FI, fplan as F, funding_view as FV, practice as PR, revision_view as RV, rproject as P  # noqa: E402
from v9.delta import stress as S, stress_view as SV, thesis as T, thesis_fixtures as TF  # noqa: E402
from v9.delta.contracts import DeltaRefusal  # noqa: E402

E0 = F.E0


def _spec(R="140"):
    case = TF.fixture_case(); s = TF.fixture_spec(case, release=R); s["schema"] = T.SPEC_SCHEMA_FULL
    s.pop("spec_digest", None); s["spec_digest"] = T.spec_digest(s)
    return s, case


def _txt(h):
    if isinstance(h, tuple):
        h = h[-1] if isinstance(h[-1], (str, bytes)) else h[0]
    return h.decode() if isinstance(h, bytes) else h


def _q(**kw):
    return {k: [v] for k, v in kw.items()}


def mandatory_plan(label="FICT dated mandatory example (R 140)", options=()):
    """USD millions, FICTIONAL: usable 120, project-restricted 200, operating cash 100 (31 Mar), release 140 for project capex (30 Apr),
    capex 180 (30 Jun, payable from released or usable cash), debt 150 (31 Dec)."""
    p = F._base(label, opening={"as_of": "2027-01-01", "pools": [F._pool("120"), F._pool("200", uses=["project_reserve"], key="proj", label="Project-restricted")]})
    p["semantics"] = F.NEW_DRAFT_SEMANTICS; p["horizon_end"] = "2027-12-31"
    p["receipts"] = [{"id": "OPC", "date": "2027-03-31", "amount": "100", "pool": "ops", "entity": E0, "permitted_uses": "ANY", "label": "Operating cash", "origin": "ASSUMPTION", "timing": "CONFIRMED"}]
    p["obligations"] = [{"id": "CAPEX", "date": "2027-06-30", "amount": "180", "use": "project_capex", "label": "Capex", "origin": "ASSUMPTION"},
                        {"id": "DEBT", "date": "2027-12-31", "amount": "150", "use": "debt", "label": "Debt", "origin": "ASSUMPTION"}]
    p["actions"] = [{"id": "REL", "kind": "TRANSFER", "date": "2027-04-30", "amount": "140", "from_pool": "proj", "from_uses": ["project_reserve"], "to_pool": "rel",
                     "restriction_rule": {"kind": "RELEASE", "basis": "HYPOTHETICAL", "new_uses": ["project_capex"]}, "entity": E0, "label": "Release 140", "origin": "ASSUMPTION"}]
    if options:
        p["options"] = list(options)
    return p


def eq_option(i, gross):
    return {"id": i, "kind": "EQUITY", "gross": str(gross), "fee": {"amount": "0"}, "price": "1", "date": "2027-11-30", "timing": "CONFIRMED", "pool": "ops", "entity": E0,
            "permitted_uses": "ANY", "share_class": "common", "label": f"Equity {gross} (option)", "origin": "ASSUMPTION"}


def post_horizon_plan(next_none=True):
    p = F._base("FICT redemption after the horizon", opening={"as_of": "2027-01-01", "pools": [F._pool("50")]}); p["semantics"] = F.NEW_DRAFT_SEMANTICS; p["horizon_end"] = "2027-12-31"
    p["instruments"] = [{"id": "N", "label": "Fictional note N", "principal": "100", "maturity": {"date": "2028-06-30", "origin": "ASSUMPTION"}, "conversion": None, "share_policy": None, "features": [], "origin": "ASSUMPTION"}]
    p["actions"] = [{"id": "RD", "kind": "REDEEM", "instrument": "N", "principal": "100", "date": "2028-06-30", "use": "debt", "entity": E0, "label": "Redeem N at maturity", "origin": "ASSUMPTION"}]
    if not next_none:
        p.pop("next_obligation_beyond_horizon")
    return p


class StressGridReadsTheTestedCells(unittest.TestCase):
    """YD-STRESS-DIR-01 + YD-STRESS-HELD-01 (stress_view; the engine request/grid contract is unchanged)."""

    def test_release_axis_contradiction_and_first_point_not_base_en_fr(self):
        s, c = _spec("140")
        req = S.request(s, c, x="release", y="operating_cash_loss")
        self.assertEqual(req["fixed"], {"ineligible_capex_overrun": "180", "optional_put": "0"})      # engine default unchanged
        for lang, words in (("en", ("not the thesis base", "the base case holds")), ("fr", ("pas la base de la thèse", "le cas de base tient"))):
            h = SV.render(s, c, req, None, {}, lang)
            self.assertNotIn("unstressed base point" if lang == "en" else "point de base non stressé", h)      # cb0937ea: said the base already fails
            self.assertIn('data-axis-order="CONTRADICTED" data-axis="release"', h)
            self.assertIn('data-first-point="NOT_BASE" data-base-status="HOLDS"', h)
            self.assertNotIn('data-first-point="BASE"', h)
            for w_ in words:
                self.assertIn(w_, h)
        bad = SV.order_check(S.grid(s, c, req), req)
        self.assertEqual([(b["axis"], b["v1"], b["v2"]) for b in bad], [("release", "0", "110")])

    def test_consistent_axes_keep_the_minimal_cells_without_a_warning(self):
        c = TF.fixture_case(); s = TF.grid_spec(c)
        req = S.request(s, c, x="x_operating_cash_change", y="y_ineligible_overrun")
        g = S.grid(s, c, req)
        self.assertEqual(SV.order_check(g, req), [])
        h = SV.render(s, c, req, None, {}, "en")
        self.assertNotIn("data-axis-order", h)
        self.assertIn("3 of 9 tested combinations hold", h)

    def test_held_values_are_chosen_from_listed_values_only(self):
        s, c = _spec("140")
        req, _ = SV.current(None, "FICT-R140", s, c, _q(gx="operating_cash_loss", gy="ineligible_capex_overrun", gf_release="140", gf_optional_put="0"))
        self.assertEqual(req["fixed"], {"optional_put": "0", "release": "140"})
        g = S.grid(s, c, req)
        self.assertEqual((g["counts"]["HOLDS"], g["counts"]["FAILS"]), (3, 6))                    # 110 + oc - capex >= 0 for 3 of 9 (hand)
        self.assertEqual(sorted((m["point"]["operating_cash_loss"], m["point"]["ineligible_capex_overrun"]) for m in g["minimal_failures"]), [("100", "220"), ("60", "180"), ("80", "200")])
        h = SV.render(s, c, req, None, {}, "en", keep={"company": "FICT", "tid": "FICT-R140", "v": "1"})
        self.assertIn('data-held-selectors="2"', h); self.assertNotIn("data-held-not-base", h); self.assertNotIn("data-axis-order", h)
        self.assertIn("gf_release=140", h)                                                        # links keep the held value
        with self.assertRaises(DeltaRefusal):
            SV.current(None, "FICT-R140", s, c, _q(gx="operating_cash_loss", gy="ineligible_capex_overrun", gf_release="125"))      # unlisted: no untested point
        req0, _ = SV.current(None, "FICT-R140", s, c, _q(gx="operating_cash_loss", gy="ineligible_capex_overrun"))
        h0 = SV.render(s, c, req0, None, {}, "fr")
        self.assertIn('data-held-not-base="release"', h0)
        self.assertIn("n’est pas sa valeur de base dans la thèse", h0)


class _Desk(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(); self.addCleanup(self._tmp.cleanup)
        self.o = PR.init(pathlib.Path(self._tmp.name) / "p"); self.d = K.Desk(self.o["desk"])
        self.pj = P.create(self.d, name="FICT counterexamples (fictional)", question="Does usable cash pay the December debt?")


class FundingSearchesStateTheirLimits(_Desk):
    def test_inverse_names_the_allocation_dependence_en_fr(self):
        plan = mandatory_plan()
        res = FI.inverse(plan, "OPC", "0", "300", "400", target="DEBT")
        self.assertEqual((res["outcome"], res["reason"]), ("INVALID_CANDIDATE", "PREDICATE_UNDECIDABLE"))      # A06.03 contract unchanged: it abstains
        h = FV.inverse_html("en", res, plan=plan)
        self.assertIn("which eligible cash pays first", h)                                       # cb0937ea: only "DEBT=ORDER_DEPENDENT"
        en = FI.cause_lines(plan, res, "en"); fr = FI.cause_lines(plan, res, "fr")
        self.assertTrue(en and "which eligible cash pays first" in en[0] and "not on the same-day order" in en[0], en)
        self.assertTrue(fr and "trésorerie admissible utilisée en premier" in fr[0] and "DEBT :" in fr[0], fr)
        h = FV.inverse_html("fr", res, plan=plan)
        self.assertIn('data-undecidable-cause="1"', h)

    def test_recovery_page_states_that_larger_sets_were_not_evaluated(self):
        plan = mandatory_plan(options=[eq_option("E60", 60), eq_option("E50", 50), eq_option("E110", 110)])
        rec = F.save(self.d, plan, F.preview(plan)["token"], project=self.pj["id"])
        rc = F.recover({k: v for k, v in plan.items() if k != "options"}, plan["options"], target="DEBT")
        self.assertEqual(rc["minimal"], [["E110"]])                                              # minimum count; {E60, E50} is inclusion-minimal too, untested
        for lang, w_ in (("en", "larger sets were not evaluated"), ("fr", "les ensembles plus grands n’ont pas été évalués")):
            h = _txt(FV.v_recovery(self.d, lang, _q(pid=self.pj["id"], plan=rec["id"], fpt="DEBT", go="1"), "t"))
            self.assertIn('data-recovery-scope="MINIMUM_COUNT_ONLY"', h)
            self.assertIn(w_, h)

    def test_redemption_after_the_horizon_is_not_read_as_complete_funding(self):
        plan = post_horizon_plan()
        res = F.run(plan)
        self.assertEqual(res["claim"]["state"], "LISTED_OBLIGATIONS_COVERED")                    # recorded engine result unchanged
        self.assertEqual(res["kept_out"], [])
        for lang, w_ in (("en", "not complete funding"), ("fr", "pas un financement complet")):
            self.assertIn(w_, FV.result_html(lang, res, plan))                                  # cb0937ea: "covered", no limit
        ah = F.after_horizon_settlements(plan, res)
        self.assertEqual([(a["item"], a["date"]) for a in ah], [("RD", "2028-06-30")])
        self.assertIn("not complete funding", ah[0]["text"]["en"]); self.assertIn("pas un financement complet", ah[0]["text"]["fr"])
        h = FV.result_html("en", res, plan)
        self.assertIn('data-after-horizon-settlement="RD"', h)
        only_maturity = post_horizon_plan(); only_maturity["actions"] = []                     # the maturity alone is already listed by the engine
        r2 = F.run(only_maturity)
        self.assertEqual(F.after_horizon_settlements(only_maturity, r2), [])
        self.assertTrue(any("horizon" in x for x in r2["claim"]["limits"]))
        rec = F.save(self.d, plan, F.preview(plan)["token"], project=self.pj["id"])
        page = _txt(FV.v_funding(self.d, "en", _q(pid=self.pj["id"]), "t"))
        self.assertIn('data-after-horizon-settlement="RD"', page)
        self.assertEqual(F.replay(self.d, rec, F.run(F.plan_body(rec))["result_digest"])["status"], "REPRODUCED")


class SavedSensitivityRunsCanBeResumed(_Desk):
    def test_reopened_page_lists_the_incomplete_run_with_continue(self):
        p7 = F._base("FICT joint conditions", opening={"as_of": "2027-01-01", "pools": [F._pool("0")]}); p7["semantics"] = F.SEMANTICS; p7["horizon_end"] = "2027-02-28"
        p7["facilities"] = [{"id": "F", "kind": "NON_REVOLVING", "capacity": "100", "outstanding": "0", "origin": "ASSUMPTION"}]
        p7["actions"] = [{"id": "D35", "kind": "DRAW", "facility": "F", "gross": "35", "fee": {"amount": "0"}, "date": "2027-01-04", "timing": "CONFIRMED", "pool": "ops", "entity": E0, "permitted_uses": "ANY", "label": "Receipt 35", "origin": "ASSUMPTION"}]
        p7["obligations"] = [{"id": "DUE30", "date": "2027-01-05", "amount": "30", "use": "debt", "entity": E0, "label": "Due 30", "origin": "ASSUMPTION"}]
        p7["sensitivity"] = {"axes": [{"name": "A", "values": [False, True]}, {"name": "B", "values": [False, True]}, {"name": "fee", "values": ["0", "6"]}], "include": {"D35": ["A", "B"]}, "set": [{"action": "D35", "field": "fee.amount", "axis": "fee"}]}
        rec = F.save(self.d, p7, F.preview(p7)["token"], project=self.pj["id"]); pid = self.pj["id"]
        r = RV.post(self.d, "/project/sensitivity/save", {"pid": pid, "plan": rec["id"], "rev": "1", "cap": "3", "run": ""}, None, "en", "t")
        self.assertEqual(r[0], "redirect")
        run_id = urllib.parse.parse_qs(urllib.parse.urlsplit(r[1]).query)["run"][0]
        for lang, w_ in (("en", "Continue: test the remaining combinations"), ("fr", "Continuer : tester les combinaisons restantes")):
            h = _txt(RV.v_sensitivity(self.d, lang, _q(pid=pid, plan=rec["id"]), "t"))
            self.assertIn(f'data-saved-run-row="{run_id}" data-complete="0" data-resume="1"', h)
            self.assertIn(w_, h)
            self.assertIn("3 of 8" if lang == "en" else "3 combinaisons évaluées sur 8", h)
        h = _txt(RV.v_sensitivity(self.d, "en", _q(pid=pid, plan=rec["id"], run=run_id, cap="3", go="1"), "t"))
        self.assertIn('data-counts="6:', h); self.assertIn('data-prefix-replayed="MATCH"', h)


if __name__ == "__main__":
    unittest.main()
