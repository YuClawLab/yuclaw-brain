"""R03-48 wf (IR42-01; TIMING-UNDATED stays an owner choice): the opt-in stated-bound reading (yuclaw.undated-bound-reading/1) next to the
unchanged default (UNKNOWN_INPUT / TIMING_DECIDES), on the same input. NEW (module absent on 30f57341: wf/before_30f57341_undated.txt).
Worker check (Claude), not independent. Reference: an exhaustive enumeration of every date in the horizon and every whole amount up to the
bound, run through the engine as a forward check (the expected verdict itself is the hand arithmetic 5 + 3 < 20 and 5 + 15 >= 20)."""
import html as _html
import re
import unittest

from v9.delta import fcontrol as FC, fplan as FP, undated as U


def N(s):
    return re.sub(r"\s+", " ", s)


def plan(amount="3", actions=()):
    return FP._base("R03-48 wf undated", opening={"as_of": FP._d(1), "pools": [FP._pool("5")]}, obligations=[FP._ob("P", 5, "20")], actions=list(actions),
                    receipts=[{"id": "U", "date": None, "amount": amount, "pool": "ops", "entity": FP.E0, "permitted_uses": FP.ANY, "label": "undated", "origin": "ASSUMPTION", "timing": "UNKNOWN"}])


def any_date_cures(bound):
    for day in range(1, 32):
        for amt in range(0, bound + 1):
            p = plan(str(amt)); p["receipts"][0].update(date=FP._d(day), timing="CONFIRMED")
            if amt and FP.run(p)["obligation_states"]["P"] == "PAID":
                return day, amt
    return None


class StatedBound(unittest.TestCase):
    def test_default_unchanged(self):
        p = plan(); r = FP.run(p)
        self.assertEqual(FC.controlling(r, p)["classification"], "UNKNOWN_INPUT")

    def test_bound_three_cannot_cure(self):
        self.assertLess(5 + 3, 20)
        rd = U.reading(plan(), {"U": {"max_amount": "3", "basis": "ASSUMPTION"}})
        self.assertEqual(rd["obligations"], {"P": "CANNOT_CURE_WITHIN_STATED_BOUNDS"})
        self.assertIsNone(any_date_cures(3))                                           # every date, every amount 1..3

    def test_bound_fifteen_may_cure(self):
        self.assertGreaterEqual(5 + 15, 20)
        rd = U.reading(plan("15"), {"U": {"max_amount": "15", "basis": "ASSUMPTION"}})
        self.assertEqual(rd["obligations"], {"P": "MAY_BE_CURED"})
        self.assertEqual(any_date_cures(15), (1, 15))

    def test_not_available(self):
        self.assertEqual(U.reading(plan(), {})["reason"], "BOUND_NOT_STATED")
        p = plan(); p["actions"] = [{"id": "X", "kind": "TRANSFER"}]
        self.assertEqual(U.reading(p, {"U": {"max_amount": "3", "basis": "ASSUMPTION"}})["reason"], "OUT_OF_SCOPE_ACTION")

    def test_en_fr(self):
        rd = U.reading(plan(), {"U": {"max_amount": "3", "basis": "ASSUMPTION"}})
        self.assertIn(f"P: still short even if every undated item arrived at its stated maximum on {FP._d(1)}", N(_html.unescape(U.html(rd, "en", esc=_html.escape))))
        self.assertIn(f"P : toujours en manque même si chaque élément sans date arrivait à son maximum indiqué le {FP._d(1)}", N(_html.unescape(U.html(rd, "fr", esc=_html.escape))))
        na = N(_html.unescape(U.html(U.reading(plan(), {}), "fr", esc=_html.escape)))
        self.assertIn("La réponse reste : un élément de date inconnue peut changer le résultat.", na)


if __name__ == "__main__":
    unittest.main()
