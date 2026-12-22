"""R03-45 worker ze (order §19): recovery search answers name their kind. FICTIONAL data only. Worker check (Claude), not independent.

Before (c8e90a52 / d0a28e7c): the recovery pages listed inclusion-minimal sets and, when costs were declared, the cheapest of them, but did not
say which answer was the smallest number of changes, which was the best tested improvement, or whether the search was exhaustive within a
stated domain; the funding recovery search could be interrupted but not resumed.
After: stress.answer_kinds / fplan.recovery_answer_kinds (derived at reading; nothing saved, no export or digest changed) and both pages show
the six kinds EN/FR: smallest number of tested changes, inclusion-minimal, lowest tested cost, best tested improvement, exhaustive within the
stated domain or search incomplete. fplan.recover(resume=...) continues a stopped search; the finished result equals an uninterrupted one.
Expected values: ze/EXPECTED/EXPECTED_S19.json (brute force over all 64 subsets with a hand ledger) and EXPECTED_S19_FUNDING.json."""
import html as _html
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import test_v10_r0342_we_recovery as WE  # noqa: E402
from v9.delta import desk as K, fplan as F, funding_view as FV, practice as PR, rproject as RP, stress as S, stress_view as SV  # noqa: E402
from v9.delta.contracts import DeltaRefusal  # noqa: E402

U = lambda h: _html.unescape(h if isinstance(h, str) else h.decode())  # noqa: E731


class ElevenLeverKinds(unittest.TestCase):
    def test_six_kinds_match_the_brute_force_reference(self):
        ak = S.answer_kinds(S.ledger_recovery_sets(WE.ledger(), WE.levers()))
        self.assertEqual(ak["fewest_changes"], {"size": 1, "sets": [["L1"]]})
        self.assertEqual(ak["inclusion_minimal"], [["L1"], ["L2", "L3"], ["L4", "L6"]])
        self.assertEqual((ak["lowest_tested_cost"]["amount"], ak["lowest_tested_cost"]["sets"]), ("20", [["L1"], ["L2", "L3"]]))
        b = ak["best_tested_improvement"]
        self.assertEqual((b["lowest_margin"], b["base_lowest_margin"], b["change"], b["holds"]), ("40", "-20", "60", True))
        self.assertEqual(b["sets"], [["L1", "L2", "L3", "L4", "L6"], ["L1", "L2", "L3", "L4", "L6", "L7"]])
        self.assertEqual((ak["exhaustive"], ak["evaluated"], ak["not_evaluated"]), (False, 64, ["L9", "L10", "L11"]))

    def test_six_listed_levers_are_exhaustive_within_the_domain(self):
        by = {x["id"]: x for x in WE.levers()}
        ak = S.answer_kinds(S.ledger_recovery_sets(WE.ledger(), [by[i] for i in ("L1", "L2", "L3", "L4", "L6", "L7", "L5", "L8")]))
        self.assertEqual((ak["exhaustive"], ak["evaluated"], ak["not_evaluated"]), (True, 64, []))

    def test_page_names_every_kind_en_fr(self):
        cs = S.ledger_recovery_sets(WE.ledger(), WE.levers())
        for lang, words in (("en", ("Fewest changes among the tested sets", "Inclusion-minimal", "Lowest tested declared cost", "Best tested improvement", "Search incomplete", "+20 on 2027-06-30", "15 on")),
                            ("fr", ("Moins de changements parmi les ensembles testés", "minimaux par inclusion", "Plus faible coût déclaré testé", "Meilleure amélioration testée", "Recherche incomplète"))):
            h = U(SV.combinations_table(cs, lang, "USD millions"))
            self.assertIn('data-answer-kinds="SEARCH_INCOMPLETE"', h)
            for w_ in words:
                self.assertIn(w_, h)
            self.assertEqual(h.count('data-answer-kind="'), 5)

    def test_infeasible_recovery_says_none(self):
        lg = WE.ledger(); lv = [x for x in WE.levers() if x["id"] in ("L3", "L7")]               # 10 + 8 < 30: nothing restores
        ak = S.answer_kinds(S.ledger_recovery_sets(lg, lv))
        self.assertEqual((ak["fewest_changes"], ak["inclusion_minimal"], ak["lowest_tested_cost"], ak["exhaustive"]), (None, [], None, True))
        self.assertFalse(ak["best_tested_improvement"]["holds"])
        h = U(SV.combinations_table(S.ledger_recovery_sets(lg, lv), "en", "USD millions"))
        self.assertIn("none of the tested sets", h); self.assertIn("this set does not restore the condition", h)


class FundingKinds(unittest.TestCase):
    def setUp(self):
        self.base = {k: v for k, v in WE.fp(WE.OPTS).items() if k != "options"}

    def test_kinds_and_scope(self):
        ak = F.recovery_answer_kinds(F.recover(self.base, WE.OPTS))
        self.assertEqual((ak["fewest_changes"], ak["inclusion_minimal"], ak["scope"], ak["sets_with_fewer_options_tested"], ak["tested"], ak["sets_total"]),
                         ({"size": 1, "sets": [["O1"], ["O7"]]}, [["O1"], ["O7"]], "MINIMUM_COUNT_ESTABLISHED", 1, 7, 64))
        few = [o for o in WE.OPTS if o["id"] not in ("O1", "O7")]
        ak2 = F.recovery_answer_kinds(F.recover(self.base, few))
        self.assertEqual((ak2["fewest_changes"], ak2["sets_with_fewer_options_tested"], ak2["tested"], ak2["sets_total"]), ({"size": 2, "sets": [["O2", "O3"]]}, 5, 11, 16))

    def test_interrupted_search_resumes_to_the_uninterrupted_result(self):
        n = {"k": 0}

        def stop():
            n["k"] += 1; return n["k"] > 3
        st = F.recover(self.base, WE.OPTS, should_stop=stop)
        self.assertEqual(F.recovery_answer_kinds(st)["scope"], "SEARCH_INCOMPLETE")
        again = F.recover(self.base, WE.OPTS, resume=st); full = F.recover(self.base, WE.OPTS)
        self.assertEqual((again["minimal"], again["complete"], again["tested"], again["reused_from_interrupted_search"]), (full["minimal"], True, full["tested"], 3))
        self.assertEqual([r_["result_digest"] for r_ in again["rows"]], [r_["result_digest"] for r_ in full["rows"]])
        changed = dict(self.base, opening=dict(self.base["opening"], pools=[dict(self.base["opening"]["pools"][0], amount="11")]))
        with self.assertRaises(DeltaRefusal):                                       # a stopped search of another plan is never reused
            F.recover(changed, WE.OPTS, resume=st)
        with self.assertRaises(DeltaRefusal):                                       # a finished search is not a resume point
            F.recover(self.base, WE.OPTS, resume=full)

    def test_funding_recovery_page_en_fr(self):
        with tempfile.TemporaryDirectory() as td:
            o = PR.init(pathlib.Path(td) / "ws"); desk = K.Desk(o["desk"])
            pid = RP.create(desk, name="recovery (fictional)", question="q", cutoff="2027-12-31")["id"]
            plan = WE.fp(WE.OPTS); pv = F.preview(plan); rec = F.save(desk, plan, pv["token"], project=pid, name="R03-45 ze recovery (fictional)")
            for lang, words in (("en", ("Smallest number of tested changes", "1 option(s): O1 | O7", "Established within the listed options: all 1 set(s) with fewer options", "not compared")),
                                ("fr", ("Plus petit nombre de changements testés", "Établi parmi les options listées", "non comparé"))):
                h = U(FV.v_recovery(desk, lang, {"pid": [pid], "plan": [rec["id"]], "go": ["1"]}, "x"))
                self.assertIn('data-answer-kinds="MINIMUM_COUNT_ESTABLISHED"', h)
                for w_ in words:
                    self.assertIn(w_, h)


if __name__ == "__main__":
    unittest.main()
