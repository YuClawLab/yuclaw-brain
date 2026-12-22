"""R03-45 worker ze (order §17, R35-UNITS-01): asymmetric unit restatement, changed denominator and stale preview. FICTIONAL. Worker check (Claude).

A scenario saved under 'USD thousands; thousand shares' is previewed into a case stated in 'USD millions; shares' (money ÷ 1,000 while shares
× 1,000: a reversed multiply/divide on either axis gives a different number). Then the case's share count (the per-share denominator) changes
after the preview: the per-share result changes and the earlier preview cannot be saved. Expected values: ze/EXPECTED/EXPECTED_S17.json."""
import copy
import pathlib
import sys
import tempfile
import unittest
from fractions import Fraction as Fr

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v10_r0343_xb_units import case  # noqa: E402
from v9.delta import workspace as w  # noqa: E402
from v9.delta.contracts import DeltaRefusal  # noqa: E402


def inputs(oc, iss=None):
    a = {"opening_usable_cash": "0", "operating_cash": {"2027": oc}, "capex": {"2027": "0"}, "interest_override": {"2027": "0"}, "target_per_share": "2"}
    if iss is not None:
        a["share_issuance"] = {"2027": iss}
    return a


class AsymmetricRestatement(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.st = w.ScenarioStore(pathlib.Path(self.t.name) / "s")
        self.old = case("USD thousands; thousand shares", "4000"); self.new = case("USD millions; shares", "4000000"); self.new["version"] = 2

    def tearDown(self):
        self.t.cleanup()

    def _wf(self, res):
        return res["waterfall"]["2027"]

    def test_money_divides_and_shares_multiply_on_restatement(self):
        rec = self.st.save(self.old, "asym", inputs("7000"))
        self.assertEqual(Fr(self._wf(rec["result"] if "result" in rec else self.st.reopen(self.old, rec["scenario_id"])["result"])["per_share"]), Fr(7, 4))
        p = self.st.migration(self.new, rec["scenario_id"])
        self.assertEqual(p["assumptions"]["operating_cash"]["2027"], "7")                    # ÷ 1,000 (a reversed factor gives 7000000)
        wf = self._wf(p["after"])
        self.assertEqual((Fr(wf["per_share"]), Fr(wf["hurdle_gap"])), (Fr(7, 4), Fr(1)))
        rec2 = self.st.save(self.old, "asym+issue", inputs("7000", "500"))
        p2 = self.st.migration(self.new, rec2["scenario_id"]); wf2 = self._wf(p2["after"])
        self.assertEqual(p2["assumptions"]["share_issuance"]["2027"], "500000")              # × 1,000 (a reversed factor gives 0.5)
        self.assertEqual((Fr(wf2["per_share"]), Fr(wf2["hurdle_gap"])), (Fr(14, 9), Fr(2)))

    def test_changed_denominator_makes_the_earlier_preview_stale_and_nothing_is_written(self):
        rec = self.st.save(self.old, "asym", inputs("7000")); p = self.st.migration(self.new, rec["scenario_id"])
        changed = copy.deepcopy(self.new); changed["shares"]["baseline"]["value"] = "5000000"; changed["version"] = 3
        p3 = self.st.migration(changed, rec["scenario_id"]); wf = self._wf(p3["after"])
        self.assertEqual((Fr(wf["per_share"]), Fr(wf["hurdle_gap"])), (Fr(7, 5), Fr(3)))
        self.assertNotEqual(p3["token"], p["token"])
        snap = lambda: sorted((str(f), f.read_bytes()) for f in pathlib.Path(self.t.name).rglob("*") if f.is_file())  # noqa: E731
        before = snap()
        with self.assertRaises(DeltaRefusal) as e:
            self.st.migrate(changed, rec["scenario_id"], None, p["token"])
        self.assertEqual(e.exception.code, "SCENARIO_UNITS")
        self.assertEqual(snap(), before)
        done = self.st.migrate(changed, rec["scenario_id"], None, p3["token"])                # the fresh preview saves; the old version stays
        self.assertEqual(Fr(self._wf(self.st.reopen(changed, done["scenario_id"])["result"])["per_share"]), Fr(7, 5))
        self.assertEqual(self.st.get(rec["scenario_id"], rec["version"])["assumptions"]["operating_cash"]["2027"], "7000")


if __name__ == "__main__":
    unittest.main()
