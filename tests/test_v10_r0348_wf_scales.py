"""R03-48 wf (order s13; R35-UNITS-01; owner decision D-R35-1 stays open). PIN: both treatments already exist by contract version on 30f57341
(evidence wf/before_30f57341_scales.txt shows these tests passing there). Worker check (Claude), not independent.

The unamended R35-UNITS-01 pass condition is "3 matched combinations give 1/3; 6 mismatched and all unreadable units are refused before a
result". Observed: the recorded scenario/1 contract (6 decimals) meets it; the exact scenario/2 contract (the default for a new scenario)
CONVERTS the 6 mismatched combinations and gives 1/3, so it does NOT meet the unamended refusal condition. Which one the condition should
require is D-R35-1 (owner). Reference: money 1 000 000 000 dollars over 3 000 000 000 shares = 1/3 dollar per share, written in each scale."""
import itertools
import unittest
from fractions import Fraction as Fr

from v9.delta import workspace as W
from v9.delta.contracts import DeltaRefusal

MS = {"units": 1, "thousands": 10 ** 3, "millions": 10 ** 6, "billions": 10 ** 9}
SS = {"shares": 1, "thousand shares": 10 ** 3, "million shares": 10 ** 6, "billion shares": 10 ** 9}
MALFORMED = ["", None, "USD; shares", "USD m; million shares", "USD millions", "USD millions; shares; extra", "USD millions; MILLION SHARES", 123]


def case(unit, sf):
    return {"schema": W.CASE_SCHEMA, "entity": "F", "label": "Fictional scale check", "as_of": "2026-12-31", "unit": unit, "version": 1, "periods": [{"key": "2027", "from": "2027"}],
            "window_years": ["2027"], "window_choices": ["2027"], "shares": {"observations": [], "baseline": {"value": str(Fr(3 * 10 ** 9, sf)), "what": "fictional"}}, "obligations": [],
            "interest": {"by_period": {"2027": {"reference": "0"}}, "basis": "fictional"}, "cash": {}, "long_obligations": [], "limitations": []}


def ass(mf):
    return {"opening_usable_cash": "0", "operating_cash": {"2027": str(Fr(10 ** 9, mf))}, "capex": {"2027": "0"}, "interest_override": {"2027": "0"}, "target_per_share": "0.5"}


def per_share(unit, mf, sf, exact):
    try:
        return W.contract_run(case(unit, sf), ass(mf), exact)["waterfall"]["2027"]["per_share"]
    except DeltaRefusal as e:
        return e.code


class Sixteen(unittest.TestCase):
    def test_reference(self):
        for (mn, mf), (sn, sf) in itertools.product(MS.items(), SS.items()):
            self.assertEqual((Fr(10 ** 9, mf) * mf) / (Fr(3 * 10 ** 9, sf) * sf), Fr(1, 3))

    def test_exact_contract_normalizes_all_sixteen(self):
        for (mn, mf), (sn, sf) in itertools.product(MS.items(), SS.items()):
            with self.subTest(unit=f"USD {mn}; {sn}"):
                self.assertEqual(Fr(per_share(f"USD {mn}; {sn}", mf, sf, True)), Fr(1, 3))

    def test_recorded_contract_refuses_mismatched(self):
        for (mn, mf), (sn, sf) in itertools.product(MS.items(), SS.items()):
            got = per_share(f"USD {mn}; {sn}", mf, sf, False)
            with self.subTest(unit=f"USD {mn}; {sn}"):
                self.assertEqual(got, "0.333333" if mf == sf else "SCENARIO_UNITS")       # 1/3 at 6 decimals, half-even

    def test_historical_three_matched_six_mismatched(self):
        hist = list(itertools.product(("thousands", "millions", "billions"), ("thousand shares", "million shares", "billion shares")))
        matched = [(m, s) for m, s in hist if MS[m] == SS[s]]; mism = [(m, s) for m, s in hist if MS[m] != SS[s]]
        self.assertEqual((len(matched), len(mism)), (3, 6))
        self.assertTrue(all(per_share(f"USD {m}; {s}", MS[m], SS[s], False) == "0.333333" for m, s in matched))
        self.assertTrue(all(per_share(f"USD {m}; {s}", MS[m], SS[s], False) == "SCENARIO_UNITS" for m, s in mism))   # unamended condition: met
        self.assertFalse(any(per_share(f"USD {m}; {s}", MS[m], SS[s], True) == "SCENARIO_UNITS" for m, s in mism))   # exact default: converts

    def test_eight_malformed_refused_under_both(self):
        for u, ex in itertools.product(MALFORMED, (True, False)):
            with self.subTest(unit=u, exact=ex):
                self.assertEqual(per_share(u, 10 ** 6, 10 ** 6, ex), "SCENARIO_UNITS")


if __name__ == "__main__":
    unittest.main()
