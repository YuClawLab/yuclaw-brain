"""R03-52 xd (ENG-R0352-04 HIST:COVENANT-AVAILABILITY; MASTER s7: "availability, conditional draws and covenant tests as distinct events").
Regression guard (no product change; passes on bc0b96a6, see W/fails_before/ENG-04_on_bc0b96a6.txt): a draw available only while a stated
minimum-cash covenant test holds. The covenant test fails, the draw becomes unavailable, and the payment it would have funded is short:
three distinct events in date order, COVENANT_NOTICE (the test), DRAW_UNAVAILABLE (availability) and MISSED_PAYMENT (the consequence),
never merged into one "default".
Plan (by hand): opening 10; X 6 on day 5 -> cash 4 < minimum 5: the test fails on day 5. Draw D1 30 on day 8 is conditional on the test
(unless_trigger M). O1 25 on day 10: with D1, 34 - 25 = 9 (paid); without D1, 4 < 25 (short).
Nearby: the minimum is 3: the test holds (4 >= 3), the draw stays available, O1 is paid; no event. FICTIONAL figures. Worker check (Claude)."""
import unittest

from v9.delta import fplan as FP, fterms as FTM

D = FP._d


def plan():
    return FP._base("cov-avail", opening={"as_of": D(1), "pools": [FP._pool("10")]}, facilities=[FP._fac(capacity="50")], actions=[FP._draw("D1", 8, "30")],
                    obligations=[FP._ob("X", 5, "6"), FP._ob("O1", 10, "25")])


def terms(minimum):
    return {"schema": FTM.SCHEMA2, "basis": "ASSUMPTION", "instruments": {"L": {"obligations": ["X", "O1"]}},
            "triggers": [{"id": "M", "instrument": "L", "on": {"kind": "MIN_CASH", "amount": minimum}, "accelerates": False}],
            "conditional_draws": [{"action": "D1", "unless_trigger": "M"}]}


class CovenantAvailabilityDistinct(unittest.TestCase):
    def test_three_distinct_events(self):
        res = FTM.run(plan(), terms("5"))
        c = res["counterfactuals"][0]
        ev = [(x["class"], x["date"]) for x in c["events"] if x["class"] in ("COVENANT_NOTICE", "DRAW_UNAVAILABLE", "MISSED_PAYMENT")]
        self.assertEqual([k for k, _d in ev], ["COVENANT_NOTICE", "DRAW_UNAVAILABLE", "MISSED_PAYMENT"])
        self.assertEqual(ev[0][1], D(5))
        self.assertEqual(c["obligation_states"]["O1"], "SHORT_WHEN_DUE")
        self.assertEqual(res["plan"]["obligation_states"]["O1"], "PAID")          # the plan as entered is unchanged

    def test_nearby_test_holds_no_event(self):
        c = FTM.run(plan(), terms("3"))["counterfactuals"][0]
        self.assertEqual([x["class"] for x in c["events"] if x["class"] in ("COVENANT_NOTICE", "DRAW_UNAVAILABLE", "MISSED_PAYMENT")], [])
        self.assertEqual(c["obligation_states"]["O1"], "PAID")


if __name__ == "__main__":
    unittest.main()
