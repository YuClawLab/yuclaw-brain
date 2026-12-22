"""R03-43 worker xd (order §08, A05.02/A05.05): the original mandatory fictional example (USD millions) as a dated funding plan.

R0343-XD-ALLOC-01: when a payment may be paid from two cash accounts (released project cash and usable cash), the plan engine tests
both allocations (most restricted first, least restricted first) and both same-day orders. In the mandatory example at release 140
the December debt is paid in full when the released cash pays the capex first and is short 110 when usable cash pays it first; the
same-day order changes nothing. The page said "Kind of answer: depends on the same-day order … The same-day order decides it:
payments first: paid 150, unpaid 0; receipts first: paid 150, unpaid 0", which names the wrong cause (stating an order would not help).
It now names which cash pays first, in EN and FR. The engine result, its states and its digest are unchanged (display only).
All figures FICTIONAL; no amount is attributed to any issuer."""
import html as _html
import pathlib
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request

from v9.delta import fcontrol as FC, fplan as FP, funding_view as FV

E0 = FP.E0


def plan(R="140", loss=0, over=0):
    p = FP._base("R03-43 xd mandatory example (FICTIONAL)", opening={"as_of": "2027-01-01", "pools": [FP._pool("120"), FP._pool("200", uses=["project_reserve"], key="proj", label="Project-restricted")]})
    p["horizon_end"] = "2027-12-31"; p["semantics"] = FP.NEW_DRAFT_SEMANTICS
    p["receipts"] = [{"id": "OPC", "date": "2027-03-31", "amount": str(100 - loss), "pool": "ops", "entity": E0, "permitted_uses": "ANY", "label": "Operating cash", "origin": "ASSUMPTION", "timing": "CONFIRMED"}]
    p["actions"] = [{"id": "REL", "kind": "TRANSFER", "date": "2027-04-30", "amount": R, "from_pool": "proj", "from_uses": ["project_reserve"], "to_pool": "rel",
                     "restriction_rule": {"kind": "RELEASE", "basis": "HYPOTHETICAL", "new_uses": ["project_capex"]}, "entity": E0, "label": "Project release", "origin": "ASSUMPTION"}]
    p["obligations"] = [dict(FP._ob("CAPEX", 1, "180", use="project_capex"), date="2027-06-30"), dict(FP._ob("DEBT", 1, "150", use="debt"), date="2027-12-31")]
    if over:
        p["obligations"].append(dict(FP._ob("OVR", 1, str(over), use="capex_other"), date="2027-06-30"))
    return p


class AllocationNotOrder(unittest.TestCase):
    def test_engine_unchanged_and_dimension_named(self):
        res = FP.run(plan("140"))
        self.assertEqual(res["obligation_states"], {"CAPEX": "PAID", "DEBT": "ORDER_DEPENDENT"})                  # machine state unchanged
        by = {(s_["order"], s_["allocation"]): next(o for o in s_["outcomes"]["obligations"] if o["id"] == "DEBT")["unpaid"] for s_ in res["scenarios"]}
        self.assertEqual(by, {("PAYMENTS_FIRST", "NARROWEST_FIRST"): "0", ("PAYMENTS_FIRST", "WIDEST_FIRST"): "110", ("RECEIPTS_FIRST", "NARROWEST_FIRST"): "0", ("RECEIPTS_FIRST", "WIDEST_FIRST"): "110"})
        self.assertEqual(FC.depends_on(res, "DEBT"), {"ALLOCATION"})
        ctl = FC.controlling(res, plan("140"))
        self.assertEqual(ctl["classification"], "ALLOCATION_DEPENDENT")
        self.assertEqual([c["code"] for c in ctl["controls"]][:1], ["WHICH_CASH_FIRST"])
        self.assertNotIn("SAME_DAY_ORDER", [c["code"] for c in ctl["controls"]])
        self.assertEqual(ctl["controls"][0]["by_allocation"], {"NARROWEST_FIRST": {"paid": "150", "unpaid": "0"}, "WIDEST_FIRST": {"paid": "40", "unpaid": "110"}})

    def test_page_names_which_cash_first_en_fr(self):
        res = FP.run(plan("140"))
        for lang, words, kind, col in (("en", "Which eligible cash pays first decides it, not the same-day order: most restricted cash first: paid 150, unpaid 0; least restricted cash first: paid 40, unpaid 110.",
                                        "depends on which eligible cash pays first", 'data-depends="ALLOCATION">depends on which eligible cash pays first'),
                                       ("fr", "C’est la trésorerie admissible utilisée en premier qui décide, pas l’ordre le même jour : trésorerie la plus restreinte d’abord : payé 150, impayé 0 ; trésorerie la moins restreinte d’abord : payé 40, impayé 110.",
                                        "dépend de la trésorerie admissible utilisée en premier", 'data-depends="ALLOCATION">dépend de la trésorerie admissible utilisée en premier')):
            h = _html.unescape(FV.result_html(lang, res, plan("140")))
            self.assertIn(words, h); self.assertIn(kind, h); self.assertIn(col, h)
            self.assertNotIn("The same-day order decides it" if lang == "en" else "L’ordre le même jour décide", h)
            self.assertIn('data-controlling="ALLOCATION_DEPENDENT"', h)

    def test_order_dependency_still_named_as_order(self):
        """Control: a receipt and a payment on the same day (one account) still say the same-day order decides it."""
        p = FP.fixture("K06")
        res = FP.run(p); self.assertEqual(FC.depends_on(res, "P20"), {"ORDER"})
        ctl = FC.controlling(res, p); self.assertEqual(ctl["classification"], "ORDER_DEPENDENT"); self.assertIn("SAME_DAY_ORDER", [c["code"] for c in ctl["controls"]])
        self.assertNotIn("WHICH_CASH_FIRST", [c["code"] for c in ctl["controls"]])

    def test_restricted_first_reproduces_the_period_answer(self):
        """The most-restricted-first scenarios equal the period form R - 110 (end usable cash, or December unpaid when negative)."""
        for R, loss, over, end_any, dec_unpaid in (("140", 0, 0, "30", "0"), ("110", 0, 0, "0", "0"), ("180", 0, 0, "70", "0"), ("140", 20, 0, "10", "0"), ("140", 0, 20, "10", "0"), ("140", 20, 20, "0", "10")):
            res = FP.run(plan(R, loss, over))
            s_ = next(s_ for s_ in res["scenarios"] if s_["allocation"] == "NARROWEST_FIRST" and s_["order"] == "RECEIPTS_FIRST")
            self.assertEqual(s_["outcomes"]["end_by_lot"][f"{E0}|ANY"], end_any, R)
            self.assertEqual(next(o for o in s_["outcomes"]["obligations"] if o["id"] == "DEBT")["unpaid"], dec_unpaid, R)


if __name__ == "__main__":
    unittest.main()


class NextResearchAction(unittest.TestCase):
    """R0343-XD-NEXT-01 (order §08: the first screen must show the next research action): a saved funding plan named what decides it
    but not what to look for next, and offered no way from the plan to the project's source requests. The first screen now lists the
    next research actions read from the same explanation (deciding condition first, then each assumed release), and the saved view
    offers the project's existing request form (POST /project/request/save) prefilled with each. Nothing changes the plan or its result."""

    def test_actions_en_fr(self):
        p = plan("140"); res = FP.run(p); ctl = FC.controlling(res, p)
        en = FC.next_actions(ctl, p, "en"); fr = FC.next_actions(ctl, p, "fr")
        self.assertEqual([a["code"] for a in en], ["WHICH_CASH_FIRST", "RELEASE"])
        self.assertEqual(en[0]["text"], "Which cash the contract applies first to the debt payment due 2027-12-31 (for example the release clause or the account agreement)")
        self.assertEqual(en[1]["text"], "The clause and date that release 140 of proj for project_capex (the plan assumes it)")
        self.assertEqual(fr[1]["text"], "La clause et la date qui libèrent 140 de proj pour project_capex (le plan la suppose)")
        h = _html.unescape(FV.result_html("en", res, p)); self.assertIn('data-next-research-summary="2"', h)
        self.assertLess(h.index("Next research action"), h.index("Listed obligations by scenario"))                     # before the detail tables
        f = _html.unescape(FV.next_research_html("fr", "PJ-1", res, p, "tok"))
        self.assertIn('action="/project/request/save?lang=fr"', f); self.assertIn('name="metric" value="La trésorerie que le contrat', f); self.assertIn("Enregistrer une demande de recherche", f)
        self.assertEqual(res["result_digest"], FP.run(plan("140"))["result_digest"])

    def test_no_action_when_nothing_is_missing(self):
        p = FP.fixture("K01"); p["obligations"] = p["obligations"][:1]; p["obligations"][0]["amount"] = "1"
        res = FP.run(p); self.assertEqual(FC.next_actions(FC.controlling(res, p), p, "en"), []); self.assertEqual(FV.next_research_html("en", "PJ-1", res, p, "tok"), "")

    def test_same_day_order_action(self):
        p = FP.fixture("K06"); res = FP.run(p)
        self.assertEqual([a["code"] for a in FC.next_actions(FC.controlling(res, p), p, "en")], ["SAME_DAY_ORDER"])
