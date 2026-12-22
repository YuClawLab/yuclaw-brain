"""R03-51 xf (MASTER §05 SAMEDAY-PER-SCENARIO): same-day order classified against a complete enumeration of every order of every day's
events (receipts and payments permuted within their day; one unrestricted account; a payment takes min(due, balance)). Classes:
always covered (PAID), always short (SHORT_WHEN_DUE), genuinely order-dependent, unknown. The page reading (fcontrol.read_states) may be
conservative (say 'depends' where the enumeration says 'always short') but must never state PAID or SHORT_WHEN_DUE against it.

XF-SAMEDAY-01 (misleading on ae3b93ab): opening 1, receipt R0 1 and payments P0 6 and P1 8 all on the same day. Every order leaves both short
(at most 1 + 1 = 2 < 6 < 8), but the plan page said "depends on the same-day order" and 'which payment is short depends on that priority'.
Stating an order would not cure either payment. Now: short in every order; the order changes only the amount unpaid.

'Which payment fails changes' never proves all can be paid: opening 5, P0 5 and P1 5 the same day: either one is paid, never both."""
import html as _html
import itertools
import random
import re
import unittest
from fractions import Fraction as Fr

from v9.delta import fcontrol as FC, fplan as FP, funding_view as FV

E0 = FP.E0


def rcpt(i, day, amount):
    return {"id": i, "date": FP._d(day), "amount": str(amount), "pool": "ops", "entity": E0, "permitted_uses": FP.ANY, "label": i, "origin": "ASSUMPTION", "timing": "CONFIRMED"}


def plan(opening, rcs, pays):
    p = FP._base("R03-51 xf same day (FICTIONAL)", opening={"as_of": FP._d(1), "pools": [FP._pool(str(opening))]}, receipts=[rcpt(i, d, a) for i, d, a in rcs],
                 obligations=[FP._ob(i, d, str(a)) for i, d, a in pays])
    p["semantics"] = FP.NEW_DRAFT_SEMANTICS
    return p


def enumerate_orders(opening, rcs, pays):
    """{payment: set of (paid in full?)} over every order of every day's events."""
    ev = [("R", i, a, d) for i, d, a in rcs] + [("P", i, a, d) for i, d, a in pays]
    groups = [[e for e in ev if e[3] == d] for d in sorted({e[3] for e in ev})]
    out = {i: set() for i, _d, _a in pays}; both = set()
    for combo in itertools.product(*[list(itertools.permutations(g)) for g in groups]):
        bal = Fr(opening); paid = set()
        for g in combo:
            for k, i, a, _d in g:
                if k == "R":
                    bal += a
                else:
                    t = min(bal, Fr(a)); bal -= t; out[i].add(t == a)
                    if t == a:
                        paid.add(i)
        both.add(len(paid) == len(pays))
    return out, both


def text(h):
    return re.sub(r"[ \t\r\n]+", " ", re.sub("<[^>]+>", " ", _html.unescape(h)))


class ShortInEveryOrder(unittest.TestCase):
    def test_reference(self):
        out, both = enumerate_orders(1, [("R0", 6, 1)], [("P0", 6, 6), ("P1", 6, 8)])
        self.assertEqual(out, {"P0": {False}, "P1": {False}}); self.assertEqual(both, {False})

    def test_reading(self):
        p = plan(1, [("R0", 6, 1)], [("P0", 6, 6), ("P1", 6, 8)]); res = FP.run(p)
        self.assertEqual(res["obligation_states"], {"P0": "ORDER_DEPENDENT", "P1": "ORDER_DEPENDENT"})        # the record is unchanged
        self.assertEqual(FC.read_states(res, p), {"P0": "SHORT_WHEN_DUE", "P1": "SHORT_WHEN_DUE"})
        ctl = FC.controlling(res, p)
        self.assertEqual(ctl["classification"], "FAILED_OBLIGATION")
        codes = [c["code"] for c in ctl["controls"]]
        self.assertEqual(codes.count("SHORT_IN_EVERY_ORDER"), 2); self.assertNotIn("SAME_DAY_ORDER", codes); self.assertNotIn("PAYMENT_PRIORITY", codes)
        self.assertEqual({c["payment"]: c["most_available"] for c in ctl["controls"] if c["code"] == "SHORT_IN_EVERY_ORDER"}, {"P0": "2", "P1": "2"})   # 1 + 1

    def test_page_en_fr(self):
        p = plan(1, [("R0", 6, 1)], [("P0", 6, 6), ("P1", 6, 8)]); res = FP.run(p)
        t = text(FV.result_html("en", res, p))
        self.assertIn("Short in every order: even if every receipt dated on or before its due date came first and no other payment drew anything, at most 2 could pay P0, less than the 6 due.", t)
        self.assertNotIn("Which payment is short depends on that priority", t)
        t = text(FV.result_html("fr", res, p))
        self.assertIn("Insuffisant dans tout ordre : même si chaque encaissement daté au plus tard à l’échéance passait en premier", t)
        self.assertIn("indiquer un ordre ne le régulariserait pas", t)


class WhichFailsIsNotAllPaid(unittest.TestCase):
    def test_either_one_never_both(self):
        out, both = enumerate_orders(5, [], [("P0", 6, 5), ("P1", 6, 5)])
        self.assertEqual(out, {"P0": {True, False}, "P1": {True, False}}); self.assertEqual(both, {False})
        p = plan(5, [], [("P0", 6, 5), ("P1", 6, 5)]); res = FP.run(p)
        self.assertNotIn("PAID", set(FC.read_states(res, p).values()))
        self.assertEqual(res["claim"]["state"], "NOT_SHOWN")
        ctl = FC.controlling(res, p); self.assertNotEqual(ctl["classification"], "COVERED")
        self.assertNotIn(ctl["answer_kind"]["kind"], ("CONFIRMED_PAY",))


class AgainstEnumeration(unittest.TestCase):
    def test_generated_sound(self):
        rnd = random.Random(51007); n = 0; conservative = 0; exact = 0
        while n < 120:
            opening = rnd.randint(0, 10)
            rcs = [(f"R{j}", rnd.choice([5, 6]), rnd.randint(1, 8)) for j in range(rnd.randint(0, 2))]
            pays = [(f"P{j}", rnd.choice([5, 6, 7]), rnd.randint(1, 9)) for j in range(rnd.randint(1, 3))]
            p = plan(opening, rcs, pays); res = FP.run(p); n += 1
            st = FC.read_states(res, p); out, _both = enumerate_orders(opening, rcs, pays)
            for i, s_ in out.items():
                with self.subTest(opening=opening, rcs=rcs, pays=pays, payment=i):
                    if st[i] == "PAID":
                        self.assertEqual(s_, {True})
                    elif st[i] == "SHORT_WHEN_DUE":
                        self.assertEqual(s_, {False})
                    else:
                        self.assertIn(st[i], ("ORDER_DEPENDENT", "DAY_SHORTFALL_PRIORITY_UNKNOWN"))
                        self.assertNotEqual(s_, {True})                                   # an always-paid payment is never shown as undecided
                        conservative += s_ == {False}
                    exact += (st[i] == "PAID" and s_ == {True}) or (st[i] == "SHORT_WHEN_DUE" and s_ == {False}) or (st[i] not in ("PAID", "SHORT_WHEN_DUE") and s_ == {True, False})
        self.assertGreater(exact, 150)


if __name__ == "__main__":
    unittest.main()
