"""R03-52 xd (MASTER s7 "Stress, search and hidden risks": "Prove any reported smallest recovery set against smaller sets within the declared
bounds. Return equally good alternatives and identify the one binding constraint that makes the next smaller change fail."; FN-41).

XD-SRCH-02  The bounded search reported the smallest tested recovery sets (with ties, each re-run) but neither the proof against smaller sets nor
what binds: which listed payment is left unpaid when one change of the set is undone. Now each recovery set lists, per change, the outcome
with that change undone (a tested combination) and its first unpaid payment, and the result counts every tested combination with fewer
changes and shows that none works. Nearby (must stay): a disjoint / non-monotone band and a coarse grid that misses the failing interior value
(the search claims nothing outside its listed options).
Every expectation is computed HERE by enumerating the same finite grid with a one-account cash run written from the stated inputs (a single
account usable for any payment: no allocation choice exists, so the oracle is exact). FICTIONAL figures. Worker check (Claude), not independent."""
import html as _html
import itertools
import re
import unittest

from v9.delta import fplan as FP, msearch as MS

U = lambda h: re.sub(r"[ \t\r\n]+", " ", re.sub("<[^>]+>", " ", _html.unescape(h)))  # noqa: E731


def plan(opening="0", receipts=(), obligations=(("P1", "10", "2027-03-01"), ("P2", "10", "2027-06-01"))):
    p = FP._base("R03-52 xd search (FICTIONAL)", opening={"as_of": "2027-01-01", "pools": [FP._pool(opening)]}, horizon_end="2027-12-31")
    p["semantics"] = FP.NEW_DRAFT_SEMANTICS
    p["obligations"] = [dict(FP._ob(i, 1, a), date=d) for i, a, d in obligations]
    p["receipts"] = [{"id": i, "date": d, "amount": a, "pool": "ops", "entity": FP.E0, "permitted_uses": "ANY", "label": i, "origin": "ASSUMPTION", "timing": "CONFIRMED"} for i, a, d in receipts]
    return p


def oracle(opening, receipts, obligations):
    """(outcome, first unpaid id) of one account, events in date order (receipts before payments on the same day are not used here)."""
    ev = sorted([(d, 0, i, int(a)) for i, a, d in receipts] + [(d, 1, i, int(a)) for i, a, d in obligations])
    bal = int(opening)
    for d, kind, i, a in ev:
        if kind == 0:
            bal += a
        elif bal >= a:
            bal -= a
        else:
            return "FAILS", (i, d)
    return "WORKS", None


RCPT = (("R1", "2027-02-01"), ("R3", "2027-02-15"), ("R2", "2027-04-01"), ("R4", "2027-05-01"))


def spec():
    return {"schema": MS.SCHEMA, "variables": [{"name": r, "current": 0, "options": [{"label": "0", "set": [{"where": "receipt", "id": r, "field": "amount", "value": "0"}]},
                                                                                       {"label": "10", "set": [{"where": "receipt", "id": r, "field": "amount", "value": "10"}]}]} for r, _d in RCPT]}


class RecoveryProofAndBinding(unittest.TestCase):
    """P1 10 on 03-01 and P2 10 on 06-01; nothing at the opening; four receipts of 0 or 10: R1 (02-01) and R3 (02-15) come before P1, R2 (04-01)
    and R4 (05-01) between P1 and P2. By hand: a combination works iff one of R1/R3 and one of R2/R4 is 10, or at least two of R1/R3 are
    (20 before P1, 10 left for P2). Fewest changes: 2; the working pairs are every pair except {R2, R4} (no cash before P1): 5 ties."""

    def test_reference_grid(self):
        works = []
        for amts in itertools.product(("0", "10"), repeat=4):
            out, _ = oracle("0", [(r, a, d) for (r, d), a in zip(RCPT, amts)], [("P1", "10", "2027-03-01"), ("P2", "10", "2027-06-01")])
            works += [tuple(r for (r, _d), a in zip(RCPT, amts) if a == "10")] if out == "WORKS" else []
        self.assertEqual(min(len(w) for w in works), 2)
        self.assertEqual(sorted(w for w in works if len(w) == 2), [("R1", "R2"), ("R1", "R3"), ("R1", "R4"), ("R3", "R2"), ("R3", "R4")])

    def test_ties_proof_and_binding(self):
        p = plan(receipts=[(r, "0", d) for r, d in RCPT])
        res = MS.run(p, spec())
        got = sorted(tuple(r_["changed"]) for r_ in res["recovery"])
        self.assertEqual(got, sorted([("R1", "R2"), ("R1", "R3"), ("R1", "R4"), ("R3", "R2"), ("R3", "R4")]))
        self.assertTrue(all(r_["verified"] for r_ in res["recovery"]))
        self.assertEqual(res["recovery_proof"], {"fewer_changes_tested": 5, "none_works": True, "by_outcome": {"FAILS": 5, "UNDECIDED": 0, "OMITTED": 0}})   # 1 + C(4,1)
        r12 = next(r_ for r_ in res["recovery"] if r_["changed"] == ["R1", "R2"])
        self.assertEqual([(b["undo"], b["outcome"], (b["first_shortfall"] or {}).get("obligation"), (b["first_shortfall"] or {}).get("date")) for b in r12["binding"]],
                         [("R1", "FAILS", "P1", "2027-03-01"), ("R2", "FAILS", "P2", "2027-06-01")])
        r13 = next(r_ for r_ in res["recovery"] if r_["changed"] == ["R1", "R3"])
        self.assertEqual([(b["undo"], (b["first_shortfall"] or {}).get("obligation")) for b in r13["binding"]], [("R1", "P2"), ("R3", "P2")])   # 10 before P1: P1 paid, P2 not

    def test_page_en_fr(self):
        res = MS.run(plan(receipts=[(r, "0", d) for r, d in RCPT]), spec())
        for lang, ws in (("en", ("All 5 tested combinations with fewer changes leave a listed payment unpaid or not decided (5 fail, 0 not decided, 0 not valid).",
                                 "Each change is needed in R1 = 10, R2 = 10: undoing R1 leaves P1 unpaid on 2027-03-01; undoing R2 leaves P2 unpaid on 2027-06-01.")),
                         ("fr", ("Les 5 combinaisons testées avec moins de changements laissent toutes un paiement listé impayé ou non tranché (5 échouent, 0 non tranchées, 0 non valides).",
                                 "Chaque changement est nécessaire dans R1 = 10, R2 = 10 : sans R1, P1 reste impayé le 2027-03-01 ; sans R2, P2 reste impayé le 2027-06-01."))):
            h = U(MS.html(res, lang, esc=_html.escape))
            for w in ws:
                self.assertIn(w, h)

    def test_nearby_stated_plan_works_no_recovery(self):
        res = MS.run(plan(opening="20", receipts=[(r, "0", d) for r, d in RCPT]), spec())
        self.assertEqual((res["stated_plan"]["outcome"], res["recovery"], res["recovery_proof"]), ("WORKS", [], None))


class BandAndCoarseGrid(unittest.TestCase):
    """One variable bundles a receipt R (02-01) with a payment X it finances (04-01): option a = R 0 / X 0; b = R 30 / X 25; c = R 40 / X 45.
    Opening 5; P1 10 on 03-01. By hand: a: 5 < 10 at P1 -> FAILS; b: 35 -> P1 paid, 25 left = X -> WORKS; c: 45 -> P1 paid, 35 < 45 -> FAILS.
    Listed order a, b, c: fails, works, fails (non-monotone, a bundle has no value order). A coarse grid (a, c) has only failures and says
    nothing about b."""

    def spec(self, opts):
        allo = {"a": ("0", "0"), "b": ("30", "25"), "c": ("40", "45")}
        return {"schema": MS.SCHEMA, "variables": [{"name": "deal", "current": 0, "options": [{"label": k, "set": [{"where": "receipt", "id": "R", "field": "amount", "value": allo[k][0]},
                                                                                                              {"where": "obligation", "id": "X", "field": "amount", "value": allo[k][1]}]} for k in opts]}]}

    def p(self):
        return plan(opening="5", receipts=[("R", "0", "2027-02-01")], obligations=[("P1", "10", "2027-03-01"), ("X", "0", "2027-04-01")])

    def test_reference(self):
        allo = {"a": ("0", "0"), "b": ("30", "25"), "c": ("40", "45")}
        self.assertEqual([oracle("5", [("R", allo[k][0], "2027-02-01")], [("P1", "10", "2027-03-01"), ("X", allo[k][1], "2027-04-01")])[0] for k in "abc"], ["FAILS", "WORKS", "FAILS"])

    def test_band_is_non_monotone_and_recovery_has_its_binding(self):
        res = MS.run(self.p(), self.spec("abc"))
        self.assertEqual([x["outcomes_in_listed_order"] for x in res["non_monotone"]], [["FAILS", "WORKS", "FAILS"]])
        self.assertEqual([(r_["changed"], [(b["undo"], b["first_shortfall"]["obligation"]) for b in r_["binding"]]) for r_ in res["recovery"]], [(["deal"], [("deal", "P1")])])

    def test_coarse_grid_claims_nothing_outside(self):
        res = MS.run(self.p(), self.spec("ac"))
        self.assertEqual((res["counts"]["WORKS"], res["recovery"], res["global_result"]), (0, [], "NOT_ESTABLISHED"))
        self.assertIn("Only the listed options were tested; no answer is given outside them.", U(MS.html(res, "en", esc=_html.escape)))


if __name__ == "__main__":
    unittest.main()
