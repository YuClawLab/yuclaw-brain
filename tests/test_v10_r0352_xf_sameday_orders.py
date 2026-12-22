"""R03-52 xf (MASTER §6.2 SAMEDAY-PER-SCENARIO: "Check all relevant orderings for small examples including a receipt, fee, partial
transfer and obligation. Distinguish every ordering succeeds, every ordering fails and the ordering changes the answer.")

XF52-SAMEDAY-RT-01 (wrong answer on bc0b96a6, found by this order's exhaustive check). One day, 2027-03-01, no stated same-day order:
  * operating account OPS (any use) 0; project reserve RES (project_reserve only) 3;
  * receipt R 4 into RES; transfer T of 5 from RES to REL (debt only) — a transfer moves min(stated, balance), so it is partial when RES
    holds less than 5; payment P 5 (debt).
Every order of the three events, by hand:
  R T P: RES 7, T moves 5, REL 5, P paid 5 (PAID)       T R P: T moves 3, P paid 3 (short 2)
  T P R: P paid 3 (short 2)                              P R T / P T R / R P T: P paid 0 (short 5)
So the ORDER CHANGES THE ANSWER (one order pays P in full). The engine tests the transfer before or after the day's payments and the
receipt before or after the payments, but never the receipt before the transfer: every tested order leaves P short, and the plan page said
"Confirmed: a listed payment is not paid when due in every tested case" with "Proven, not only tested: ... no allocation pays P; at least
2 stays unpaid". Stress, search, inverse and debt terms counted P as a confirmed missed payment.

Nearby case that must stay a confirmed failure: the same with T stated as 3 (moves 3 in every order) -> P paid at most 3 in every order.

Independent reference (written here from the stated events, no engine code): every permutation of every day's events; pools with stated
uses; a receipt adds to its pool; a transfer moves min(stated, balance) and the moved cash takes the destination's uses; a payment takes
from its eligible pools under both greedy rules (narrowest eligible pool first / widest first). A payment is PAID in an order when some
rule pays it in full there. FICTIONAL amounts (USD millions)."""
import html as _html
import itertools
import random
import re
import sys
import pathlib
import unittest
from fractions import Fraction as Fr

from v9.delta import allocexact as AX, debtterms as DT, fcontrol as FC, fplan as FP, funding_view as FV

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_v10_r0351_xf_allocation import _plan  # noqa: E402

DAY = "2027-03-01"


def text(h):
    return re.sub(r"[ \t\r\n]+", " ", re.sub("<[^>]+>", " ", _html.unescape(h)))


def case(t_amount=5, res_open=3, r_amount=4, p_amount=5, fee=None, ops_open=0):
    obs = ([("F", fee, "fee", DAY)] if fee else []) + [("P", p_amount, "debt", DAY)]
    return _plan([("ops", ops_open, "ANY"), ("res", res_open, ["project_reserve"])], obs,
                 receipts=[("R", r_amount, "res", ["project_reserve"], DAY)], transfers=[("T", t_amount, "res", ["project_reserve"], "rel", ["debt"], DAY)])


# ---------------------------------------------------------------- independent reference
def enumerate_day(pools, events):
    """pools {key: (opening, uses)}; events [(kind, id, data)] all on one day. Returns {payment: set of paid-in-full booleans} over every
    permutation and both greedy rules."""
    out = {e[1]: set() for e in events if e[0] == "P"}
    for perm in itertools.permutations(events):
        for rule in ("NARROW", "WIDE"):
            bal = {k: Fr(v[0]) for k, v in pools.items()}; uses = {k: v[1] for k, v in pools.items()}
            for kind, i, x in perm:
                if kind == "R":
                    bal[x[0]] += Fr(x[1])
                elif kind == "T":
                    src, dst, amt, new = x; m = min(Fr(amt), bal[src]); bal[src] -= m; bal[dst] = bal.get(dst, Fr(0)) + m; uses[dst] = new
                else:
                    amt, use = x; need = Fr(amt)
                    el = [k for k in bal if uses[k] == "ANY" or use in uses[k]]
                    el.sort(key=lambda k: (99 if uses[k] == "ANY" else len(uses[k])), reverse=(rule == "WIDE"))
                    for k in el:
                        t = min(need, bal[k]); bal[k] -= t; need -= t
                    out[i].add(need == 0)
    return out


def ref_case(t_amount=5, res_open=3, r_amount=4, p_amount=5, fee=None, ops_open=0):
    pools = {"ops": (ops_open, "ANY"), "res": (res_open, ["project_reserve"]), "rel": (0, ["debt"])}
    ev = [("R", "R", ("res", r_amount)), ("T", "T", ("res", "rel", t_amount, ["debt"])), ("P", "P", (p_amount, "debt"))] + ([("P", "F", (fee, "fee"))] if fee else [])
    return enumerate_day(pools, ev)


class ReceiptBeforeTransfer(unittest.TestCase):
    def test_reference_by_hand_and_enumeration(self):
        self.assertEqual(ref_case(), {"P": {True, False}})                       # the order changes the answer
        self.assertEqual(ref_case(t_amount=3), {"P": {False}})                   # nearby: short in every order

    def test_reading_is_not_a_confirmed_failure(self):
        p = case(); res = FP.run(p)
        self.assertEqual(res["obligation_states"], {"P": "SHORT_WHEN_DUE"})      # the engine record (and its digest) is unchanged
        self.assertEqual(FC.read_states(res, p), {"P": "ORDER_DEPENDENT"})
        ctl = FC.controlling(res, p)
        self.assertEqual(ctl["classification"], "ORDER_DEPENDENT")
        self.assertNotEqual(ctl["answer_kind"]["kind"], "CONFIRMED_FAILURE")
        codes = [c["code"] for c in ctl["controls"]]
        self.assertNotIn("NO_ALLOCATION_PAYS", codes)                            # no 'proven' claim over orders that were never tested
        w = next(c for c in ctl["controls"] if c["code"] == "SAME_DAY_ORDER_UNTESTED_PAYS")
        self.assertEqual(w["payment"], "P"); self.assertEqual(w["date"], DAY)
        self.assertLess(w["order"].index("R"), w["order"].index("T")); self.assertLess(w["order"].index("T"), w["order"].index("P"))

    def test_consumers_do_not_count_it_as_missed(self):
        p = case(); res = FP.run(p)
        self.assertEqual(AX.confirmed_short(p, res), [])
        self.assertEqual(DT.observed_missed(p, res), [])

    def test_nearby_short_in_every_order_stays_confirmed(self):
        p = case(t_amount=3); res = FP.run(p)
        self.assertEqual(FC.read_states(res, p), {"P": "SHORT_WHEN_DUE"})
        ctl = FC.controlling(res, p)
        self.assertEqual(ctl["classification"], "FAILED_OBLIGATION")
        self.assertNotIn("SAME_DAY_ORDER_UNTESTED_PAYS", [c["code"] for c in ctl["controls"]])
        self.assertEqual(AX.confirmed_short(p, res), ["P"])

    def test_page_en_fr(self):
        p = case(); res = FP.run(p)
        for lang, must, mustnot in (("en", ["Not a confirmed shortfall", "R, T, P"], "Proven, not only tested"),
                                    ("fr", ["Manque non confirmé", "R, T, P"], "Démontré, pas seulement testé")):
            h = FV.result_html(lang, res, p); t = text(h)
            for m in must:
                self.assertIn(m, t, lang)
            self.assertNotIn(mustnot, t, lang)
            self.assertNotIn("SAME_DAY_ORDER_UNTESTED_PAYS", t, lang)            # the code is an attribute, never the sentence
            self.assertIn('data-control="SAME_DAY_ORDER_UNTESTED_PAYS"', h)


class AgainstEnumeration(unittest.TestCase):
    """Receipt, fee, partial transfer and payment on one day, random small amounts: the page reading never says PAID when some order and
    rule leaves the payment short, and never SHORT_WHEN_DUE when some order pays it in full."""

    def test_generated_sound(self):
        rnd = random.Random(52061); n = 0; seen = {"always": 0, "never": 0, "depends": 0}
        while n < 60:
            kw = dict(t_amount=rnd.randint(1, 6), res_open=rnd.randint(0, 5), r_amount=rnd.randint(1, 5), p_amount=rnd.randint(1, 7), fee=rnd.choice([None, 1, 2]), ops_open=rnd.randint(0, 3))
            p = case(**kw); res = FP.run(p); n += 1
            st = FC.read_states(res, p); ref = ref_case(**kw)
            for pid, s_ in ref.items():
                seen["always" if s_ == {True} else "never" if s_ == {False} else "depends"] += 1
                with self.subTest(**kw, payment=pid):
                    if st[pid] == "PAID":
                        self.assertEqual(s_, {True})
                    elif st[pid] == "SHORT_WHEN_DUE":
                        self.assertEqual(s_, {False})
                    else:
                        self.assertIn(st[pid], ("ORDER_DEPENDENT", "DAY_SHORTFALL_PRIORITY_UNKNOWN"))
        self.assertTrue(all(v > 0 for v in seen.values()), seen)


if __name__ == "__main__":
    unittest.main()
