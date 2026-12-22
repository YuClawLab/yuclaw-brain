"""R03-45 worker ze (order §18): every displayed stress witness reproduces, and the selected combination states its base, changed inputs,
result before and after, amount of change, constraint, tested domain and search limits. FICTIONAL data only. Worker check (Claude).

Before (c8e90a52 / d0a28e7c): the stress page showed the selected cell's first failure, lowest and end margins and a replay of that one cell,
but not the starting (base) assumptions, which inputs changed and by how much, the result before, the change in margin or the constraint, and
the displayed minimal failing combinations were never re-run. After: stress.before_after / stress.verify_displayed (derived; nothing saved) and
the section "From the base to this combination" (EN/FR) on the stress page.
Expected values: ze/EXPECTED/EXPECTED_S18.json (by hand: margin = 120 + OC − (capex − R) − 150 − put; base margin 30)."""
import copy
import html as _html
import itertools
import unittest

from v9.delta import stress as S, stress_view as SV, thesis_fixtures as F

X, Y = "operating_cash_loss", "ineligible_capex_overrun"
HAND = lambda oc, cx, r, put=0: 120 + oc - (cx - min(r, 180, cx)) - 150 - put  # noqa: E731  (the expected-values script's model)


class Witnesses(unittest.TestCase):
    def setUp(self):
        self.c = F.fixture_case(); self.s = F.fixture_spec(self.c)

    def test_every_cell_of_every_axis_pair_and_held_value_matches_the_hand_model_and_reproduces(self):
        axes = {a["name"]: a for a in self.s["domain"]["axes"]}; n = 0
        for x_, y_ in itertools.permutations(axes, 2):
            others = [k for k in axes if k not in (x_, y_)]
            for held in itertools.product(*[axes[k]["values"] for k in others]):
                fixed = dict(zip(others, held)); g = S.grid(self.s, self.c, S.request(self.s, self.c, x=x_, y=y_, fixed=fixed))
                vd = S.verify_displayed(self.s, self.c, g, [c["cell"] for c in g["cells"]])
                self.assertEqual(vd["reproduced"], vd["checked"]); self.assertEqual(vd["checked"], g["evaluated"])
                for c in g["cells"]:
                    p = c["point"]
                    m = HAND(int(p[X]), int(p[Y]), int(p["release"]), int(p["optional_put"]))
                    self.assertEqual(c["min_any"]["margin"], str(m)); self.assertEqual(c["status"], "HOLDS" if m >= 0 else "FAILS"); n += 1
        self.assertGreater(n, 300)

    def test_minimal_failures_and_before_after_at_release_0_and_140(self):
        for R, mins, after, change, changed in (("0", ["0.0"], "-150", "-180", {"release": "-140", X: "-20", Y: "20"}), ("140", ["0.2", "1.1", "2.0"], "-10", "-40", {X: "-20", Y: "20"})):
            g = S.grid(self.s, self.c, S.request(self.s, self.c, x=X, y=Y, fixed={"release": R}))
            self.assertEqual(sorted(m["cell"] for m in g["minimal_failures"]), mins)
            ba = S.before_after(self.s, self.c, next(c for c in g["cells"] if c["cell"] == "1.1")["point"])
            self.assertEqual((ba["before"]["status"], ba["before"]["lowest_margin"], ba["after"]["status"], ba["after"]["lowest_margin"], ba["margin_change"]), ("HOLDS", "30", "FAILS", after, change))
            self.assertEqual({x_["axis"]: x_["change"] for x_ in ba["changes"]}, changed)
            self.assertEqual(ba["after"]["first_failure"]["id"], "P1")

    def test_a_shown_value_that_the_engine_does_not_give_is_flagged(self):
        g = S.grid(self.s, self.c, S.request(self.s, self.c, x=X, y=Y, fixed={"release": "140"}))
        bad = copy.deepcopy(g); cell = next(c for c in bad["cells"] if c["cell"] == "1.1"); cell["min_any"] = dict(cell["min_any"], margin="5"); cell["status"] = "HOLDS"
        vd = S.verify_displayed(self.s, self.c, bad, ["1.1"])
        self.assertEqual([r_["status"] for r_ in vd["rows"] if r_["cell"] == "1.1"], ["NOT_REPRODUCED"])

    def test_page_shows_the_before_after_block_en_fr(self):
        r = S.request(self.s, self.c, x=X, y=Y, fixed={"release": "140"})
        for lang, words in (("en", ("From the base to this combination", "base 100 → tested 80 (change -20)", "holds; lowest margin 30 at P1", "fails; lowest margin -10 at P1; first failure at P1",
                                    "-40 USD millions", "Financial constraint tested", "Operating cash loss: 100, 80, 60", "A bounded search over the listed values only", "3 of 3 reproduce")),
                            ("fr", ("Du scénario de base à cette combinaison", "base 100 → testé 80 (écart -20)", "tient ; marge minimale 30 à P1", "Recherche bornée", "3 sur 3 reproduits"))):
            h = _html.unescape(SV.render(self.s, self.c, r, None, {"gx": [X], "gy": [Y], "gc": ["1.1"]}, lang))
            self.assertIn('data-witnesses-reproduced="3/3"', h)
            for w_ in words:
                self.assertIn(w_, h)


if __name__ == "__main__":
    unittest.main()
