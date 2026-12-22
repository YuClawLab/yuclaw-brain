"""R03-43 xb (order line 81, R35-UNITS-01): non-symmetric cases so a reversed or ignored scale factor cannot pass. Physical USD 7,000,000 and
4,000,000 shares (7/4 per share, target 2 -> gap 1,000,000) in all nine money/share scale pairs. Under the exact contract (R03-37 W01) all nine
give 7/4; under the recorded scenario/1 contract (R03-36 refusal, kept for records outside the new contract) the six mixed pairs are refused.
Expected values are hand arithmetic (evidence xb/EXPECTED/EXPECTED_UNITS_R03_43.json, written before the run). FICTIONAL data."""
import pathlib
import tempfile
import unittest
from fractions import Fraction

from v9.delta import workspace as w
from v9.delta.contracts import DeltaRefusal

M = {"USD units": 1, "USD thousands": 10 ** 3, "USD millions": 10 ** 6}
S = {"shares": 1, "thousand shares": 10 ** 3, "million shares": 10 ** 6}
C, N, T = Fraction(7000000), Fraction(4000000), Fraction(2)


def txt(x):
    x = Fraction(x)
    return str(x.numerator) if x.denominator == 1 else w.xs(x)


def case(unit, shares):
    return {"schema": w.CASE_SCHEMA, "entity": "FICT", "label": "FICTIONAL R03-43 xb", "as_of": "2026-12-31", "unit": unit, "version": 1, "periods": [{"key": "2027", "from": "2027"}],
            "window_years": ["2027"], "window_choices": ["2027"], "shares": {"observations": [], "baseline": {"value": shares, "what": "fictional", "definition": {"en": "fictional count", "fr": "nombre fictif"}}},
            "obligations": [], "interest": {"by_period": {"2027": {"reference": "0"}}, "basis": "fictional"}, "cash": {}, "long_obligations": [], "limitations": []}


def inputs(oc):
    return {"opening_usable_cash": "0", "operating_cash": {"2027": oc}, "capex": {"2027": "0"}, "interest_override": {"2027": "0"}, "target_per_share": "2"}


class NonSymmetricScales(unittest.TestCase):
    def test_nine_pairs_exact_and_recorded(self):
        for mu, mf in M.items():
            for su, sf in S.items():
                u = f"{mu}; {su}"; c = case(u, txt(N / sf)); a = inputs(txt(C / mf))
                y = w.contract_run(c, a, True)["waterfall"]["2027"]
                self.assertEqual([Fraction(y["per_share"]), Fraction(y["hurdle_operating_cash"]), Fraction(y["hurdle_gap"])], [C / N, T * N / mf, (T * N - C) / mf], u)
                if mf != sf:                                                  # neither the unconverted nor the reversed-scale reading
                    self.assertNotIn(Fraction(y["per_share"]), ((C / mf) / (N / sf), (C / mf * sf) / (N / sf * mf)), u)
                    with self.assertRaises(DeltaRefusal) as cm:
                        w.contract_run(c, a, False)
                    self.assertEqual(cm.exception.code, "SCENARIO_UNITS", u)
                else:
                    self.assertEqual(Fraction(w.contract_run(c, a, False)["waterfall"]["2027"]["per_share"]), Fraction("1.75"), u)

    def test_mixed_pair_saves_scenario3_with_its_dimensions_and_reopens_without_double_scaling(self):
        with tempfile.TemporaryDirectory() as t:
            s = w.ScenarioStore(pathlib.Path(t) / "s"); c = case("USD thousands; million shares", "4"); rec = s.save(c, "n", inputs("7000"))
            self.assertEqual([rec["schema"], rec["dimensions"]["money_scale"], rec["dimensions"]["share_scale"]], ["yuclaw.delta.scenario/3", 1000, 1000000])
            for _ in range(2):
                r = s.reopen(c, rec["scenario_id"]); self.assertEqual([r["status"], Fraction(r["result"]["waterfall"]["2027"]["per_share"])], ["REPRODUCED", Fraction(7, 4)])


if __name__ == "__main__":
    unittest.main()
