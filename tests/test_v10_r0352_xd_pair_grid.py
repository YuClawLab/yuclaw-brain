"""R03-52 xd (LIM-28, MASTER §7 lines 187-188): the two-receipt grid (finverse.paired_receipts, /project/funding/inverse/pair) is a
bounded multi-variable inverse. It returns ties, connected covering regions in the tested grid, non-monotone witnesses and a bounded
refinement over untested whole-amount pairs inside the tested ranges (closest lower totals first, at most REFINE_MAX runs):
PROVEN (all checked), COUNTEREXAMPLE_FOUND (a coarse grid missed a lower total) or NOT_EXHAUSTED (the limit stated). It never claims a
global optimum. Independent expectation for the fictional plan: every payment is paid iff R1 >= 20 and R1 + R2 >= 35 (opening 10,
P1 30 on 01-04 after R1 on 01-03, P2 15 on 01-08 after R2 on 01-06). Disjoint regions and non-monotone cases are not reachable with
this engine's receipt amounts (more unrestricted cash never hurts, so the covering set is an up-set, hence connected): they use an
injected evaluator. Worker check (Claude), not independent."""
import copy
import html as _html
import re
import unittest

from v9.delta import finverse as FI
from v9.delta.contracts import DeltaRefusal
from test_v10_r0345_ze_inverse import plan

pays = lambda x, y: x >= 20 and x + y >= 35  # noqa: E731


def grid(xs, ys, **kw):
    return FI.paired_receipts(plan("2027-01-03"), "R1", "R2", xs, ys, context_states=[], **kw)


class PairGrid(unittest.TestCase):
    def test_ties_repeated_values_and_proof_on_a_whole_box(self):
        p = plan("2027-01-03"); old = copy.deepcopy(p)
        r = FI.paired_receipts(p, "R1", "R2", "21;18;20;20;19", "16;14;15;15", context_states=[])
        self.assertEqual(p, old)
        a = r["analysis"]
        self.assertEqual(r["minimum"], 35)
        self.assertEqual(a["ties"], [{"left": 20, "right": 15, "total": 35}, {"left": 21, "right": 14, "total": 35}])
        self.assertEqual(a["tested"], {"left": {"count": 4, "low": 18, "high": 21, "duplicates_removed": [20]},
                                       "right": {"count": 3, "low": 14, "high": 16, "duplicates_removed": [15]}, "pairs": 12})
        self.assertEqual((a["refine"]["status"], a["refine"]["candidates"], a["refine"]["evaluated"]), ("PROVEN", 0, 0))
        self.assertEqual(a["claim"], "LOWEST_FOR_WHOLE_AMOUNTS_WITHIN_TESTED_RANGES")
        self.assertEqual(len(a["regions"]), 1); self.assertEqual(a["non_monotone"], [])
        for row in r["rows"]:
            self.assertEqual(row["state"] == "PAID", pays(row["left"], row["right"]))

    def test_counterexample_outside_a_coarse_grid(self):
        r = grid("0;40", "0;40"); a = r["analysis"]
        self.assertEqual(r["minimum"], 40)                                                       # among tested pairs only
        ce = a["refine"]["counterexample"]
        self.assertEqual(a["refine"]["status"], "COUNTEREXAMPLE_FOUND")
        self.assertLess(ce["total"], 40); self.assertTrue(pays(ce["left"], ce["right"]))          # independently a covering pair
        self.assertLessEqual(a["refine"]["evaluated"], FI.REFINE_MAX)
        self.assertEqual(a["claim"], "LOWEST_AMONG_TESTED_PAIRS_ONLY")
        n = sum(1 for x in range(41) for y in range(41) if x + y < 40 and (x, y) not in {(0, 0), (0, 40), (40, 0), (40, 40)})
        self.assertEqual(a["refine"]["candidates"], n)

    def test_nearby_fine_grid_proves_the_same_threshold(self):
        r = grid(";".join(str(i) for i in range(18, 23)), ";".join(str(i) for i in range(12, 18))); a = r["analysis"]
        self.assertEqual(r["minimum"], 35); self.assertEqual(a["refine"]["status"], "PROVEN")
        self.assertEqual([(t["left"], t["right"]) for t in a["ties"]], [(20, 15), (21, 14), (22, 13)])

    def test_impossible_cases(self):
        r = grid("0;1", "0;1"); a = r["analysis"]                                               # nothing pays (R1 < 20); the box is fully tested
        self.assertIsNone(r["minimum"]); self.assertEqual(a["ties"], []); self.assertEqual(a["regions"], [])
        self.assertEqual((a["refine"]["status"], a["claim"]), ("PROVEN", "NONE_FOR_WHOLE_AMOUNTS_WITHIN_TESTED_RANGES"))
        r = grid("0;19", "0;60"); a = r["analysis"]                                             # R1 <= 19 never pays: every untested pair is checked? no, too many
        self.assertIsNone(r["minimum"])
        self.assertEqual(a["refine"]["candidates"], 20 * 61 - 4)
        self.assertEqual((a["refine"]["status"], a["refine"]["evaluated"], a["refine"]["counterexample"]), ("NOT_EXHAUSTED", FI.REFINE_MAX, None))
        self.assertEqual(a["claim"], "NONE_AMONG_TESTED_PAIRS_ONLY")

    def test_disjoint_regions_and_a_non_monotone_case(self):
        good = {(1, 0), (3, 1)}                                                                  # injected evaluator: more is not always better
        r = grid("0;1;2;3", "0;1", evaluate=lambda trial, x, y: ("PAID" if (x, y) in good else "SHORT", "synthetic"))
        a = r["analysis"]
        self.assertEqual(r["minimum"], 1); self.assertEqual(a["ties"], [{"left": 1, "right": 0, "total": 1}])
        self.assertEqual([g["cells"] for g in a["regions"]], [[[1, 0]], [[3, 1]]])
        self.assertIn({"covers": [1, 0], "fails": [2, 0]}, a["non_monotone"])                    # (2,0) >= (1,0) componentwise, yet short
        self.assertTrue(all(w["fails"][0] >= w["covers"][0] and w["fails"][1] >= w["covers"][1] for w in a["non_monotone"]))
        self.assertEqual(a["refine"]["status"], "PROVEN")                                         # 0..3 x 0..1 fully tested

    def test_undecided_blocks_every_claim(self):
        r = grid("0;20", "0;15", evaluate=lambda trial, x, y: ("UNDECIDED" if (x, y) == (0, 0) else ("PAID" if pays(x, y) else "SHORT"), "s"))
        self.assertIsNone(r["minimum"]); self.assertEqual(r["analysis"]["refine"]["status"], "NOT_APPLICABLE")
        self.assertEqual(r["analysis"]["claim"], "NONE_UNDECIDED_RESULTS")

    def test_huge_ranges_are_counted_not_enumerated(self):
        r = grid("0;100000000000", "0;100000000000"); a = r["analysis"]                          # 1e11 x 1e11 box: counted in closed form
        self.assertEqual(r["minimum"], 100000000000)
        self.assertEqual(a["refine"]["status"], "COUNTEREXAMPLE_FOUND")
        self.assertEqual(a["refine"]["candidates"], (10**11) * (10**11 + 1) // 2 - 1)            # x+y < 1e11 in the box, minus tested (0,0)


    def test_closed_form_count_matches_enumeration(self):
        import random
        rnd = random.Random(52)
        for _ in range(2000):
            a = rnd.randint(0, 6); b = a + rnd.randint(0, 6); c = rnd.randint(0, 6); d = c + rnd.randint(0, 6); bound = rnd.choice([None] + list(range(30)))
            n = sum(1 for x in range(a, b + 1) for y in range(c, d + 1) if bound is None or x + y < bound)
            self.assertEqual(FI._count_below(a, b, c, d, bound), n, (a, b, c, d, bound))


class PairPage(unittest.TestCase):
    def page(self, tmp, lang, xs, ys):
        from test_v10_r0347_scope import make
        from v9.delta import funding_view as fv
        import pathlib
        d, pid, rec = make(pathlib.Path(tmp) / "demo")
        form = dict(pid=pid, plan=rec["id"], rev=str(rec["revision"]), left="R1", right="R2", xs=xs, ys=ys)
        h = fv.post(d, "/project/funding/inverse/pair", form, {}, lang, "fake")[2].decode()
        return h, re.sub(r"[ \t\r\n]+", " ", re.sub("<[^>]+>", " ", _html.unescape(h)))

    def test_page_states_what_was_tested(self):
        import tempfile
        for lang, words in (("en", ("Tested: 2 amounts of R1 from 0 to 40 and 2 amounts of R2 from 0 to 40 (4 pairs, whole amounts).",
                                    "Between the listed amounts", "The listed amounts are too coarse", "no lowest total over all amounts is claimed")),
                            ("fr", ("Testé : 2 montants de R1 de 0 à 40 et 2 montants de R2 de 0 à 40 (4 paires, montants entiers).",
                                    "Entre les montants listés", "Les montants listés sont trop espacés", "aucun total minimal sur tous les montants n’est revendiqué"))):
            with tempfile.TemporaryDirectory() as tmp:
                h, t = self.page(tmp, lang, "0;40", "0;40")
            self.assertIn('data-pair-refine="COUNTEREXAMPLE_FOUND"', h)
            for w in words:
                self.assertIn(w, t)
        with tempfile.TemporaryDirectory() as tmp:
            h, t = self.page(tmp, "en", "21;18;20;19", "16;14;15")
        self.assertIn('data-pair-refine="PROVEN"', h)
        self.assertIn("Equally low: R1 20 with R2 15; R1 21 with R2 14.", t)
        self.assertIn("established for whole amounts within the tested ranges only", t)
        self.assertNotRegex(t.lower(), r"global|optimum")


if __name__ == "__main__":
    unittest.main()
