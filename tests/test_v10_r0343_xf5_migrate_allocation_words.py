"""R03-43 xf5 (IR43-S5-05): when the migrated draft's ORDER_DEPENDENT comes from its two tested allocations (two eligible accounts: narrowest
or widest eligible account first) and not from a same-day order, the preview words it as an allocation difference (EN/FR), never as "the
same-day order". A real same-day order dependence keeps its words. Machine codes (ORDER_DEPENDENT, DEPENDS_ON_SAME_DAY_ORDER) are unchanged.
Expected outcomes were written first (evidence_r0343_*/xf5/EXPECTED_XF5.json). FICTIONAL calendars. Worker check (Claude).
Fails on 96ba9ae7: "C1 calendar NOT PAID (unpaid 30), draft depends on the same-day order (unpaid 0 or 30)" with nothing on the same day."""
import copy
import re
import unittest

from v9.delta import fplan as FP, funding_view as FUV, paycal as PC

NB = " "
BASE = {"schema": PC.SCHEMA_EXACT, "currency": "USD", "unit": "USD millions", "fictional": True, "label": "FICTIONAL xf5", "entity": "ZZ Example Co"}


def acc(k, o, uses=("debt",)):
    return {"key": k, "opening": o, "allowed_uses": list(uses), "restriction_basis": "IMPLEMENTATION_LIMIT"}


def pay(i, a, d, use="debt"):
    return {"id": i, "kind": "payment", "status": "ASSUMED", "amount": a, "use": use, "date": d, "label": i}


def answer(c):
    plan = FP.migrate_legacy(copy.deepcopy(c), [])
    return FUV.migration_answer(copy.deepcopy(c), plan), {lg: re.sub(r"<[^>]+>", " ", FUV._migration_answer_html(lg, copy.deepcopy(c), plan)) for lg in ("en", "fr")}


class AllocationWords(unittest.TestCase):
    def test_reviewer_case_b_two_pools(self):
        c = dict(BASE, accounts=[acc("ops", "30", ("debt", "capex")), acc("res", "30", ("debt",))], items=[pay("P1", "30", "2027-01-10"), pay("C1", "30", "2027-02-10", "capex")])
        a, h = answer(c)
        en, fr = h["en"], h["fr"]
        self.assertEqual((a["draft"], a["items"]), ("DEPENDS_ON_SAME_DAY_ORDER", ["C1 ORDER_DEPENDENT"]))          # machine codes unchanged
        self.assertIn("C1 calendar NOT PAID (unpaid 30), draft depends on the allocation tested (unpaid 0 or 30)", en)
        self.assertIn("would answer a payment depends on the allocation tested (C1 ORDER_DEPENDENT)", en)
        self.assertNotIn("same-day order", en)
        self.assertIn(f"C1 calendrier NON RÉGLÉ (non réglé{NB}: 30), brouillon dépend de l’affectation testée (non réglé{NB}: 0 ou 30)", fr)
        self.assertNotIn("même jour", fr); self.assertNotIn(" :", fr); self.assertNotIn(" ;", fr)
        self.assertEqual(a.get("draft_depends_on"), ["ALLOCATION"])

    def test_same_day_order_keeps_its_words(self):
        c = dict(BASE, accounts=[acc("ops", "10")], items=[pay("PAY", "30", "2027-01-20"), {"id": "RCV", "kind": "receipt", "status": "ASSUMED", "amount": "25", "account": "ops", "date": "2027-01-20", "label": "rcv"}],
                 same_day={"declared_order": "RECEIPTS_FIRST", "source": "fictional indenture s.4.2"})
        a, h = answer(c)
        self.assertEqual((a["calendar"], a["draft"], a.get("draft_depends_on", ["SAME_DAY_ORDER"])), ("HOLDS", "DEPENDS_ON_SAME_DAY_ORDER", ["SAME_DAY_ORDER"]))
        self.assertIn("would answer a payment depends on the same-day order (PAY ORDER_DEPENDENT)", h["en"])
        self.assertIn("PAY calendar PAID, draft depends on the same-day order (unpaid 0 or 20)", h["en"])     # payments first: 30 due, 10 held -> 20
        self.assertIn("brouillon dépend de l’ordre du même jour", h["fr"])

    def test_depends_by_rule(self):
        mk = lambda o, al, st, u: {"order": o, "allocation": al, "placement": None, "outcomes": {"obligations": [{"id": "X", "state": st, "unpaid": u}]}}   # noqa: E731
        self.assertEqual(FUV._depends_by([mk("P", "N", "PAID", "0"), mk("P", "W", "SHORT_WHEN_DUE", "3"), mk("R", "N", "PAID", "0"), mk("R", "W", "SHORT_WHEN_DUE", "3")], "X"), "ALLOCATION")
        self.assertEqual(FUV._depends_by([mk("P", "N", "PAID", "0"), mk("R", "N", "SHORT_WHEN_DUE", "3")], "X"), "SAME_DAY_ORDER")
        self.assertEqual(FUV._depends_by([mk("P", "N", "PAID", "0"), mk("P", "W", "SHORT_WHEN_DUE", "3"), mk("R", "N", "SHORT_WHEN_DUE", "3"), mk("R", "W", "SHORT_WHEN_DUE", "3")], "X"), "ORDER_OR_ALLOCATION")
        self.assertEqual(FUV._depends_by([mk("P", "N", "PAID", "0")], "X"), "ORDER_OR_ALLOCATION")       # identical results (an interleaving): neither is claimed


if __name__ == "__main__":
    unittest.main()
