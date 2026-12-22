"""R03-48 wf round 2 (order s15): risk-scan coverage added in the ORIGINAL families (no new code is counted as a new family):
* PUT_OR_ACCELERATION_DATE from stated acceleration / cross-default terms (riskscan.scan_debt_terms, HYPOTHETICAL, never saved);
* FLOOR_BREACH from a stated positive minimum balance (a covenant event, not a missed payment);
* UNDRAWN_FACILITY_CONDITIONAL from a draw lost after a covenant event;
* DILUTION_OVERHANG (state POTENTIAL) for a convertible still outstanding at the horizon end with no settlement step: potential shares, never
  counted as issued.
Per family: a known positive, a near-boundary negative, an incomplete input, and (where two inputs can disagree) a conflict.
Expected figures are hand arithmetic written here. NEW: fails on integration 1b16cc9e (evidence wf/before_1b16cc9e_risk.txt). Worker check
(Claude), not independent."""
import html as _html
import pathlib
import re
import sys
import unittest
from fractions import Fraction as Fr

from v9.delta import fplan as FP, riskscan as RS, riskscan_view as RV
from v9.delta.contracts import DeltaRefusal

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_v10_r0348_wf_debt_terms import terms, two_loans  # noqa: E402

V = lambda s: re.sub(r"\s+", " ", _html.unescape(s))  # noqa: E731


def by(fs, code):
    return [f for f in fs if f["code"] == code]


class Acceleration(unittest.TestCase):
    def test_positive_cross_default(self):
        fs = RS.scan_debt_terms(two_loans(), terms(cross_default=[{"from": "A", "to": "B"}]))
        acc = {f["basis"]["instrument"]: f for f in by(fs, "PUT_OR_ACCELERATION_DATE")}
        self.assertEqual(sorted(acc), ["A", "B"]); self.assertEqual(acc["B"]["basis"]["path"], ["EV", "A", "B"])
        self.assertEqual((acc["A"]["basis"]["cash_amount"], acc["B"]["basis"]["cash_amount"]), ("50", "60"))       # A2 50 and B1 60 moved, once each
        self.assertEqual(acc["A"]["severity"], "HIGH"); self.assertEqual(acc["A"]["class"], "HYPOTHETICAL")          # 50 + 60 > 80 on the 10th
        self.assertEqual(acc["A"]["facts"]["scenario"]["value"], "STATED_TERMS")
        fr = V(RV.describe(acc["B"], "fr")["basis"])
        self.assertIn("B devient exigible le 2026-12-10 (chemin : T1", fr.replace("EV", "T1")); self.assertIn("chaque montant une seule fois", fr)

    def test_near_boundary_negative(self):
        # without the cross-default only A2 moves: 80 - 50 = 30 >= 0 on the 10th; every payment still paid -> INFO, never HIGH
        fs = by(RS.scan_debt_terms(two_loans(), terms()), "PUT_OR_ACCELERATION_DATE")
        self.assertEqual([(f["basis"]["instrument"], f["severity"], f["basis"]["newly_unpaid"]) for f in fs], [("A", "INFO", [])])
        self.assertEqual(by(RS.scan_plan(two_loans()), "PUT_OR_ACCELERATION_DATE"), [])                      # no terms: the plan scan states none

    def test_incomplete_terms_refused(self):
        with self.assertRaises(DeltaRefusal) as ex:
            RS.scan_debt_terms(two_loans(), terms(instruments={"A": {"obligations": ["A9"]}}))
        self.assertEqual(ex.exception.code, "DEBT_TERMS_INPUT")

    def test_unknown_event_is_both_ways(self):
        t = terms(cross_default=[{"from": "A", "to": "B"}]); t["triggers"][0]["on"]["state"] = "UNKNOWN"
        f = by(RS.scan_debt_terms(two_loans(), t), "PUT_OR_ACCELERATION_DATE")[0]
        self.assertEqual(f["basis"]["choices"], {"event:EV": "TRUE"}); self.assertIn("(if EV occurs)", RV.describe(f, "en")["basis"])


class MinimumCash(unittest.TestCase):
    def mc(self, amount):
        return terms(triggers=[{"id": "MC", "instrument": "A", "on": {"kind": "MIN_CASH", "amount": amount}, "accelerates": False}])

    def test_positive_and_boundary(self):
        f = by(RS.scan_debt_terms(two_loans(), self.mc("40")), "FLOOR_BREACH")
        self.assertEqual([(x["basis"]["date"], x["basis"]["value"], x["basis"]["threshold"]) for x in f], [("2026-12-20", str(80 - 50), "40")])
        self.assertIn("a covenant event, not a missed payment", RV.describe(f[0], "en")["basis"])
        self.assertEqual(by(RS.scan_debt_terms(two_loans(), self.mc("30")), "FLOOR_BREACH"), [])               # lowest cash is exactly 30: not below
        self.assertEqual(len(by(RS.scan_debt_terms(two_loans(), self.mc("30.01")), "FLOOR_BREACH")), 1)

    def test_conflict_two_minimums(self):
        t = terms(triggers=[{"id": "M1", "instrument": "A", "on": {"kind": "MIN_CASH", "amount": "25"}, "accelerates": False},
                            {"id": "M2", "instrument": "B", "on": {"kind": "MIN_CASH", "amount": "40"}, "accelerates": False}])
        self.assertEqual([f["basis"]["trigger"] for f in by(RS.scan_debt_terms(two_loans(), t), "FLOOR_BREACH")], ["M2"])   # each stated minimum read on its own


class LostDraw(unittest.TestCase):
    def plan(self):
        return FP._base("R03-48 wf cond", opening={"as_of": FP._d(1), "pools": [FP._pool("10")]}, obligations=[FP._ob("P", 10, "40")], facilities=[FP._fac("F", capacity="50")], actions=[FP._draw("D", 9, "50")])

    def t(self, state):
        return {"schema": "yuclaw.debt-terms/1", "basis": "ASSUMPTION", "instruments": {"L": {"obligations": ["P"]}},
                "triggers": [{"id": "COV", "instrument": "L", "on": {"kind": "STATED_EVENT", "date": FP._d(8), "state": state}, "accelerates": False}], "conditional_draws": [{"action": "D", "unless_trigger": "COV"}]}

    def test_positive_negative_unknown(self):
        f = by(RS.scan_debt_terms(self.plan(), self.t("TRUE")), "UNDRAWN_FACILITY_CONDITIONAL")
        self.assertEqual((f[0]["basis"]["gross"], f[0]["basis"]["newly_unpaid"]), ("50", ["P"]))                  # 10 - 40 < 0 without the draw
        self.assertEqual(by(RS.scan_debt_terms(self.plan(), self.t("FALSE")), "UNDRAWN_FACILITY_CONDITIONAL"), [])
        u = by(RS.scan_debt_terms(self.plan(), self.t("UNKNOWN")), "UNDRAWN_FACILITY_CONDITIONAL")
        self.assertEqual(u[0]["basis"]["choices"], {"event:COV": "TRUE"})


class PotentialDilution(unittest.TestCase):
    def test_positive_boundary_and_blocked(self):
        p = FP.fixture("K07"); p["actions"] = []                                     # CV 30 (USD millions) at 3 per share, nothing settles it
        f = [x for x in by(RS.scan_plan(p), "DILUTION_OVERHANG") if x["basis"]["state"] == "POTENTIAL"]
        self.assertEqual((f[0]["basis"]["potential_shares"], f[0]["basis"]["potential_vs_opening"]), (str(Fr(30, 3)), str(Fr(10, 100))))
        self.assertEqual(f[0]["class"], "POTENTIAL"); self.assertEqual(f[0]["severity"], "INFO")
        self.assertEqual(RS.scan_plan(p) and FP.run(p)["shares"]["issued"], "0")                      # never counted as issued
        self.assertIn("potential shares, not issued shares", RV.describe(f[0], "en")["basis"])
        self.assertIn("pas des actions émises", RV.describe(f[0], "fr")["basis"])
        self.assertEqual([x for x in by(RS.scan_plan(FP.fixture("K07")), "DILUTION_OVERHANG") if x["basis"]["state"] == "POTENTIAL"], [])   # settled in the plan
        k08 = FP.fixture("K08")                                                    # blocked conversion: UNDETERMINED only, no potential figure as well
        self.assertEqual({x["basis"]["state"] for x in by(RS.scan_plan(k08), "DILUTION_OVERHANG")}, {"UNDETERMINED"})


if __name__ == "__main__":
    unittest.main()
