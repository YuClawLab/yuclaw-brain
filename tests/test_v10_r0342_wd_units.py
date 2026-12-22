"""R03-42 wd, R35-UNITS-01: both dated interpretations side by side on the nine money/share pairs (fictional USD 2,700,000 / 8,100,000 shares).
B (R03-37 W01, exact contract): every pair gives exactly 1/3, mismatched pairs under scenario/3. A (R03-36, kept for records outside the new
contract): the recorded scenario/1 contract calculates the 3 matched pairs and refuses the 6 mismatched ones. Expected values are written here
from C*M/(N*S), not read from the product."""
import pathlib
import tempfile
import unittest
from decimal import Decimal
from fractions import Fraction

from test_v10_r0336_units import case as mkcase
from v9.delta import workspace as w
from v9.delta.contracts import DeltaRefusal

M = {"units": 1, "thousands": 10**3, "millions": 10**6}
S = {"shares": 1, "thousand shares": 10**3, "million shares": 10**6}
CASH, SHARES = 2_700_000, 8_100_000


def setup(m, s):
    c = mkcase(f"USD {m}; {s}"); c["shares"]["baseline"]["value"] = format(Decimal(SHARES) / S[s], "f")
    a = {"opening_usable_cash": "0", "operating_cash": {"2027": format(Decimal(CASH) / M[m], "f")}, "capex": {"2027": "0"}, "interest_override": {"2027": "0"}}
    return c, a


class NinePairsBothInterpretations(unittest.TestCase):
    def test_exact_contract_gives_one_third_everywhere(self):
        for m in M:
            for s in S:
                c, a = setup(m, s); r = w.contract_run(c, a, True)
                self.assertEqual(Fraction(r["waterfall"]["2027"]["per_share"]), Fraction(CASH, SHARES), (m, s))
                self.assertEqual(bool(r.get("dimensions")), M[m] != S[s], (m, s))

    def test_recorded_contract_keeps_the_r0336_refusal_for_mismatched_pairs(self):
        for m in M:
            for s in S:
                c, a = setup(m, s)
                if M[m] == S[s]:
                    self.assertEqual(w.contract_run(c, a, False)["waterfall"]["2027"]["per_share"], "0.333333", (m, s))
                else:
                    with self.assertRaises(DeltaRefusal) as e:
                        w.contract_run(c, a, False)
                    self.assertEqual(e.exception.code, "SCENARIO_UNITS", (m, s))

    def test_reopen_never_scales_twice_and_unitless_records_need_a_stated_unit(self):
        with tempfile.TemporaryDirectory() as t:
            st = w.ScenarioStore(pathlib.Path(t) / "s")
            for m, s in (("units", "million shares"), ("millions", "shares")):
                c, a = setup(m, s); rec = st.save(c, f"{m}/{s}", a)
                for _ in range(3):
                    self.assertEqual(Fraction(st.reopen(c, rec["scenario_id"])["result"]["waterfall"]["2027"]["per_share"]), Fraction(1, 3))
            c, a = setup("thousands", "thousand shares"); old = [st.save(c, f"old {i}", a, contract="legacy") for i in range(3)]
            c2, _ = setup("millions", "million shares"); c2["version"] = 2; before = st.path.read_bytes()
            for r in old:
                with self.assertRaises(DeltaRefusal) as e:
                    st.migration(c2, r["scenario_id"])
                self.assertEqual(e.exception.code, "SCENARIO_UNIT_NEEDED")
            self.assertEqual(st.path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
