"""R03-38 W04: from a failed question to a next action. Expected values were written before the checks ran
(evidence wb/W04_EXPECTED_BEFORE_RUN.json). All data is FICTIONAL."""
import copy
import html as _html
import pathlib
import re
import sys
import tempfile
import unittest
from fractions import Fraction as Fr

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v10_r0333_full_exact import mkspec  # noqa: E402
from test_v10_r0336_units import case  # noqa: E402
from v9.delta import desk as K, fplan as F, funding_view as FV, practice as PR, priority_view as PV, qinverse as Q, qinverse_view as QV, rproject as RP, stress as S, stress_view as SV, thesis as T, thesis_fixtures as TF, thesis_view as TV, workspace as w  # noqa: E402

U = lambda b: _html.unescape(b.decode())  # noqa: E731
BASE = {"opening_usable_cash": "10", "operating_cash": {"2027": "50"}, "capex": {"2027": "0"}, "interest_override": {"2027": "0"}}


def due(**s):
    return {"key": "D", "kind": "scheduled", "label": {"en": "Term loan", "fr": "Prêt"}, "opening_principal": "1000", "schedule": s, "basis": "fictional", "evidence": []}


def holds_at(spec, c, path, x):
    return T.evaluate(spec, c, T.apply_change(T.engine_assumptions(spec), {"op": "set", "paths": [path], "value": w.xs(x)}))["status"] == "HOLDS"


class Domains(unittest.TestCase):
    def test_off_grid_cent_answer_rounds_up_and_one_cent_lower_fails(self):
        c = case("USD thousands; million shares", 1, 1, [due(**{"2027": "70.123456"})]); s = mkspec(c, BASE)
        r = Q.solve(s, c, "operating_cash.2027", "0", "100", increment="0.00001"); b = r["nearest_permitted_short_of_it"]
        self.assertEqual((r["required"], b["value"], b["holds"]), ("60.12346", "60.12345", False))
        r = Q.solve(s, c, "operating_cash.2027", "0", "100"); self.assertEqual((r["required"], r["nearest_permitted_short_of_it"]), ("60.123456", None))     # no increment is invented

    def test_rational_answer_stays_a_fraction(self):
        c = case("USD thousands; million shares", 1, 1, [due(**{"2027": "211/3"})]); r = Q.solve(mkspec(c, BASE), c, "operating_cash.2027", "0", "100")
        self.assertEqual((r["outcome"], r["required"], r["nearest_permitted_short_of_it"]), ("SOLVED", "181/3", None))

    def test_restricted_pool_answer_matches_every_cent_near_it(self):
        acc = [{"key": "ops", "kind": "unrestricted", "label": {"en": "ops"}, "opening": {"value": "0"}}, {"key": "prj", "kind": "project", "label": {"en": "prj"}, "opening": {"value": "7"}}]
        c = case("USD millions; million shares", 1, 1, accounts=acc); b = {"opening_usable_cash": "0", "operating_cash": {"2027": "0"}, "capex": {"2027": "20"}, "interest_override": {"2027": "0"}, "eligible_project_capex": {"2027": "20"}, "project_release": {"2027": "1"}}
        s = mkspec(c, b, thr="-13.5"); r = Q.solve(s, c, "project_release.2027", "0", "30", increment="0.01"); self.assertEqual(r["required"], "6.5")
        near = [Fr("6.5") + i * Fr("0.01") for i in range(-15, 16)]
        self.assertEqual([x for x in near if holds_at(s, c, "project_release.2027", x)], [x for x in near if x >= Fr("6.5")])


def _ledger_levers(n_small):
    bnd = {"origin": "ASSUMPTION", "note": "FICTIONAL"}
    return [{"id": f"one{i}", "kind": "ADDITIONAL_OPERATING_CASH", "label": f"+1 #{i}", "amount": "1", "date": "2027-06-30", "binding": bnd} for i in range(1, n_small + 1)] + \
           [{"id": "ten", "kind": "ADDITIONAL_OPERATING_CASH", "label": {"en": "+10 by 30 June", "fr": "+10 au 30 juin"}, "amount": "10", "date": "2027-06-30", "binding": bnd}]


class CombinationLimit(unittest.TestCase):
    """R0338-COMBO-01: a lever past the combination limit vanished silently; a lever that alone removes the gap was not shown."""

    def test_a_lever_past_the_limit_is_listed_not_dropped(self):
        r = S.ledger_recovery_sets(TF.r0310_timing_ledger(), _ledger_levers(6))
        self.assertEqual([x["id"] for x in r["not_evaluated"]], ["ten"]); self.assertFalse(r["complete"]); self.assertEqual(r["not_evaluated"][0]["status"], "NOT_EVALUATED_LIMIT")
        self.assertEqual(r["minimal_successful_sets"], [])                                   # nothing among the six is claimed to work; the page says it is incomplete
        for lang, words in (("en", "Incomplete"), ("fr", "Incomplet")):
            h = _html.unescape(SV.combinations_table(r, lang, "FICT units")); self.assertIn('data-combinations="INCOMPLETE"', h); self.assertIn('data-not-evaluated="ten"', h); self.assertIn(words, h)
        self.assertIn("au plus 6 leviers", _html.unescape(SV.combinations_table(r, "fr", "FICT units")))

    def test_within_the_limit_nothing_changes(self):
        r = S.ledger_recovery_sets(TF.r0310_timing_ledger(), _ledger_levers(5))
        self.assertEqual((r["not_evaluated"], r["complete"]), ([], True)); self.assertEqual([m["levers"] for m in r["minimal_successful_sets"]], [["ten"]])
        self.assertNotIn("data-combinations", SV.combinations_table(r, "en", "FICT units"))


class Journey(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); d = pathlib.Path(cls.tmp.name); o = PR.init(d / "p"); cls.desk = K.Desk(o["desk"]); st = TV.store_for(cls.desk)
        s = copy.deepcopy(st.get("ZZNR-T1")["spec"]); s["schema"] = T.SPEC_SCHEMA_FULL; s["threshold"] = "100000"; s.pop("spec_digest"); cls.q = st.save(s, thesis_id="Q-ZZNR-1")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def links(self, h):
        return dict(re.findall(r'data-journey-link="([\w-]+)" href="([^"]+)"', h))

    def test_failed_question_links_to_counterexample_binding_recovery_and_next_evidence(self):
        for lang, head in (("en", "From this result to a next step"), ("fr", "De ce résultat à une prochaine étape")):
            h = U(TV.v_thesis(self.desk, lang, "ZZNR", {"tid": ["Q-ZZNR-1"]})); L = self.links(h)
            self.assertIn('data-journey="FAILS"', h); self.assertIn(head, h)
            self.assertEqual({k: L.get(k) for k in ("counterexample", "recovery", "next-evidence")}, {"counterexample": "#h-b", "recovery": None, "next-evidence": "#h-n"})     # no tested axes: no stress section to link to
            for k, path in (("binding", "/question/inverse?"), ("inverse", "/question/inverse?"), ("trace", "/thesis/trace?"), ("priority", "/thesis/priority?")):
                self.assertTrue(L[k].startswith(path) and f"lang={lang}" in L[k], (k, L[k]))
            for anchor in [v[1:] for v in L.values() if v.startswith("#")]:            # every anchor the block points at exists on the page
                self.assertIn(f'id="{anchor}"', h)

    def test_with_two_tested_axes_the_recovery_combinations_are_linked(self):
        st = TV.store_for(self.desk); c = st.case(self.q["spec"]["case"]["digest"]); s = copy.deepcopy(self.q["spec"]); s.pop("spec_digest")
        s["domain"] = {"axes": [{"name": "oc", "label": "operating cash", "op": "set", "paths": ["operating_cash.2027"], "values": ["80", "90"], "unit": "CAD millions", "origin": "ASSUMPTION", "bounds": ["80", "90"], "rule": "FICTIONAL"},
                                {"name": "cx", "label": "capex", "op": "set", "paths": ["capex.2027"], "values": ["0", "5"], "unit": "CAD millions", "origin": "ASSUMPTION", "bounds": ["0", "5"], "rule": "FICTIONAL"}], "max_evaluations": 50}
        r = st.save(s, thesis_id="Q-ZZNR-2")
        for lang in ("en", "fr"):
            h = U(TV.v_thesis(self.desk, lang, "ZZNR", {"tid": [r["thesis_id"]]})); L = self.links(h)
            self.assertEqual(L["recovery"], "#h-ts"); self.assertIn('id="h-ts"', h)
            for anchor in [v[1:] for v in L.values() if v.startswith("#")]:
                self.assertIn(f'id="{anchor}"', h)

    def test_a_question_that_holds_gets_no_block_and_an_unsaved_edit_none(self):
        self.assertNotIn("data-journey=", U(TV.v_thesis(self.desk, "en", "ZZNR", {"tid": ["ZZNR-T1"]})))
        self.assertNotIn("data-journey=", U(TV.v_thesis(self.desk, "en", "ZZNR", {"tid": ["Q-ZZNR-1"], "thr": ["1"]})))

    def test_inverse_page_links_back_whatever_the_outcome(self):
        for lang in ("en", "fr"):
            h = U(QV.v_inverse(self.desk, lang, {"tid": ["Q-ZZNR-1"], "v": ["1"], "p": ["opening_usable_cash"], "lo": ["0"], "hi": ["10"], "go": ["1"]})); L = self.links(h)
            self.assertIn('data-qinverse="NO_SOLUTION_IN_DOMAIN"', h); self.assertNotIn("inverse", L); self.assertNotIn("binding", L)          # no link to itself
            self.assertTrue(L["counterexample"].endswith("#h-b") and L["counterexample"].startswith("/thesis?")); self.assertTrue(L["priority"].startswith("/thesis/priority?")); self.assertIn("question", L)

    def test_priority_without_open_questions_is_bilingual_and_not_a_dead_end(self):
        h = U(PV.v_priority(self.desk, "fr", "ZZNR", {"tid": ["Q-ZZNR-1"]}))
        self.assertIn('data-priority="PRIORITY_EMPTY"', h); self.assertIn("aucune question ouverte", h); self.assertNotIn("PRIORITY_EMPTY:", h)
        L = self.links(h); self.assertIn("inverse", L); self.assertNotIn("priority", L); self.assertIn("/thesis?company=ZZNR&tid=Q-ZZNR-1", h)

    def test_funding_pages_reach_the_sensitivity_paths(self):
        pj = RP.create(self.desk, name="journey (fictional)", question="q")
        for lang in ("en", "fr"):
            nav = FV._nav(lang, pj["id"], "PLAN-1"); self.assertIn("/project/sensitivity?", nav); self.assertIn("plan=PLAN-1", nav)


if __name__ == "__main__":
    unittest.main()
