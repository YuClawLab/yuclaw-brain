"""R03-42 wd (A05.01-A05.08, A04.03): the funding page says which condition decides its result, and a blocked conversion leaves the share
count after the plan NOT DETERMINED (R0342-WD-01) instead of showing it as if no shares were created. Expected outcomes were written by hand
before the run (evidence_r0342_*/wd/EXPECTED/EXPECTED_DEEP.json). All data FICTIONAL."""
import copy
import html as _html
import pathlib
import re
import tempfile
import unittest

from v9.delta import fcontrol as FC, fplan as F, funding_view as FV, research as R, rproject as P

E = "WD Fictional Co"
U = lambda s: _html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s)))  # noqa: E731


def d(n):
    return f"2026-12-{n:02d}"


def base(**kw):
    p = {"schema": F.SCHEMA, "semantics": F.SEMANTICS_V4, "fictional": True, "label": "FICTIONAL R03-42 wd", "money_unit": "USD millions", "currency": "USD", "share_unit": "millions of shares",
         "share_class": "common", "entity": E, "opening_shares": "100", "horizon_end": "2026-12-31", "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True},
         "operating_uses": {"included": [], "omitted": []}, "opening": {"as_of": d(1), "pools": []}, "obligations": [], "receipts": [], "facilities": [], "instruments": [], "actions": [], "ordering": {"same_day": "UNKNOWN"}}
    p.update(kw); return p


def pool(key, amount, uses="ANY"):
    return {"key": key, "label": key, "amount": amount, "entity": E, "currency": None, "permitted_uses": uses, "origin": "ASSUMPTION"}


def ob(i, day, amount, use="debt", **kw):
    return {"id": i, "date": d(day), "amount": amount, "use": use, "label": f"Payment {i}", "origin": "ASSUMPTION"} | kw


def rc(i, day, amount, uses="ANY", **kw):
    return {"id": i, "date": d(day), "amount": amount, "pool": "ops", "entity": E, "permitted_uses": uses, "label": f"Receipt {i}", "origin": "ASSUMPTION", "timing": "CONFIRMED"} | kw


def draw(i, day, gross, **kw):
    return {"id": i, "kind": "DRAW", "facility": "F", "gross": gross, "fee": {"amount": "0"}, "date": d(day), "timing": "CONFIRMED", "pool": "ops", "entity": E, "permitted_uses": "ANY", "label": f"Draw {gross}", "origin": "ASSUMPTION"} | kw


FAC = {"id": "F", "kind": "NON_REVOLVING", "capacity": "40", "outstanding": "0", "origin": "ASSUMPTION"}
INS = {"id": "CV", "label": "Fictional convertible", "principal": "30", "conversion": {"form": "PRICE", "value": "4", "origin": "ASSUMPTION"}, "share_policy": None, "features": [], "origin": "ASSUMPTION",
       "partial_settlement": {"permitted": True, "origin": "ASSUMPTION", "text": "fictional"}}
CONV = {"id": "CV18", "kind": "CONVERT", "instrument": "CV", "principal": "18", "date": d(3), "entity": E, "label": "Convert 18", "origin": "ASSUMPTION"}
RED = {"id": "RD12", "kind": "REDEEM", "instrument": "CV", "principal": "12", "date": d(15), "use": "debt", "entity": E, "label": "Redeem 12", "origin": "ASSUMPTION"}
CASES = {
    "covered_beyond": base(opening={"as_of": d(1), "pools": [pool("ops", "50")]}, obligations=[ob("C12", 10, "12"), ob("P30", 20, "30"), {"id": "L100", "date": "2027-01-15", "amount": "100", "use": "debt", "label": "L100", "origin": "ASSUMPTION"}],
                           receipts=[rc("R5", 15, "5")], next_obligation_beyond_horizon=None),
    "same_day": base(opening={"as_of": d(1), "pools": [pool("ops", "6")]}, obligations=[ob("P12", 8, "12")], receipts=[rc("R9", 8, "9")]),
    "ineligible": base(opening={"as_of": d(1), "pools": [pool("ops", "4"), pool("esc", "100", ["capex"])]}, obligations=[ob("I10", 5, "10")]),
    "late_draw": base(opening={"as_of": d(1), "pools": [pool("ops", "5")]}, facilities=[FAC], actions=[draw("D20", 12, "20")], obligations=[ob("P15", 10, "15")]),
    "expected_close": base(opening={"as_of": d(1), "pools": [pool("ops", "5")]}, facilities=[FAC], actions=[draw("D20", 9, "20", timing="EXPECTED_ON_OR_ABOUT")], obligations=[ob("P15", 10, "15")]),
    "expired": base(opening={"as_of": d(1), "pools": [pool("ops", "5")]}, facilities=[dict(FAC, expiry=d(9))], actions=[draw("D20", 10, "20")], obligations=[ob("P15", 10, "15")]),
    "unknown_uses": base(opening={"as_of": d(1), "pools": [pool("ops", "3")]}, receipts=[rc("R20", 2, "20", "UNKNOWN")], obligations=[ob("P10", 6, "10")]),
    "interest_limit": base(opening={"as_of": d(1), "pools": [pool("ops", "20")]}, instruments=[INS], actions=[CONV, RED],
                           obligations=[ob("INT", 10, "1.5", instrument="CV", instrument_role="INTEREST", interest_basis={"kind": "PRINCIPAL_DEPENDENT_NOT_MODELLED", "origin": "ASSUMPTION"})]),
    "priority": base(opening={"as_of": d(1), "pools": [pool("ops", "10")]}, obligations=[ob("A8", 4, "8"), ob("B6", 4, "6")]),
    "staged": base(opening={"as_of": d(1), "pools": [pool("ops", "3")]}, facilities=[dict(FAC, capacity="30")], actions=[draw("D12", 3, "12", fee={"percent": "2"}), draw("D15", 11, "15")], obligations=[ob("P14", 5, "14"), ob("P15", 12, "15")]),
    "fraction": base(opening={"as_of": d(1), "pools": [pool("ops", "20")]}, money_unit="USD", share_unit="shares", opening_shares="100000000",
                     instruments=[{"id": "N7", "label": "Fictional note", "principal": "1000000", "conversion": {"form": "PRICE", "value": "3", "origin": "ASSUMPTION"}, "share_policy": None, "features": [], "origin": "ASSUMPTION"}],
                     actions=[{"id": "C1M", "kind": "CONVERT", "instrument": "N7", "principal": "1000000", "date": d(3), "entity": E, "label": "Convert 1,000,000", "origin": "ASSUMPTION"}]),
    "undated_draw": base(opening={"as_of": d(1), "pools": [pool("ops", "3")]}, facilities=[FAC], actions=[draw("DU", 4, "20", timing="UNKNOWN")], obligations=[ob("P10", 6, "10")]),
    "pik": base(opening={"as_of": d(1), "pools": [pool("ops", "20")]}, instruments=[dict(INS, features=["PIK_INTEREST"])], actions=[CONV]),
}


def page(name, lang):
    p = CASES[name]; return FV.result_html(lang, F.run(copy.deepcopy(p)), p)


class Controlling(unittest.TestCase):
    def test_each_deciding_condition_is_named_with_its_figures_en_fr(self):
        want = {"ineligible": ("FAILED_OBLIGATION", "INELIGIBLE_CASH_HELD", ("100 more was held at that moment but may not pay this use (permitted uses: capex)", "100 de plus était détenu à ce moment mais ne peut pas payer cet usage (usages permis : capex)")),
                "late_draw": ("FAILED_OBLIGATION", "INFLOW_AFTER_DUE_DATE", ("The next cash in, D20 (20 on 2026-12-12), arrives after the due date.", "La prochaine entrée de trésorerie, D20 (20 le 2026-12-12), arrive après l’échéance.")),
                "expected_close": ("FAILED_OBLIGATION", "INFLOW_NOT_RUN", ("D20 supplies no cash in this run: expected close not confirmed.", "D20 n’apporte aucune trésorerie dans ce calcul : clôture prévue non confirmée.")),
                "same_day": ("ORDER_DEPENDENT", "SAME_DAY_ORDER", ("payments first: paid 6, unpaid 6; receipts first: paid 12, unpaid 0", "paiements d’abord : payé 6, impayé 6 ; encaissements d’abord : payé 12, impayé 0")),
                "unknown_uses": ("UNKNOWN_INPUT", "ELIGIBILITY_UNKNOWN", ("Cash whose permitted uses are unknown was held (20).", "De la trésorerie dont les usages permis sont inconnus était détenue (20).")),
                "interest_limit": ("MODEL_LIMIT", "MODEL_LIMIT", ("Model limit: amount unresolved: the principal changed before this date.", "Limite du modèle : montant non résolu")),
                "priority": ("FAILED_OBLIGATION", "PAYMENT_PRIORITY", ("2 payments (A8, B6) totalling 14 are due on 2026-12-04 with no stated priority; 4 of that total stays unpaid.", "2 paiements (A8, B6) totalisant 14 sont dus le 2026-12-04 sans priorité indiquée ; 4 de ce total reste impayé.")),
                "undated_draw": ("UNKNOWN_INPUT", "TIMING_DECIDES", ("Whether P10 is paid may depend on when DU happens, which is not known.", "Le paiement de P10 peut dépendre de la date de DU, qui n’est pas connue.")),
                "expired": ("NOT_RUN", "PLAN_NOT_RUN", ("The plan as stated was not run: the facility has expired.", "Le plan tel qu’indiqué n’a pas été calculé : la facilité est échue."))}
        for name, (kind, code, (en, fr)) in want.items():
            for lang, words in (("en", en), ("fr", fr)):
                h = page(name, lang)
                self.assertIn(f'data-controlling="{kind}"', h, name); self.assertIn(f'data-control="{code}"', h, name); self.assertIn(words, _html.unescape(h), (name, lang))

    def test_first_unmet_payment_and_the_cash_that_could_pay_it(self):
        ctl = FC.controlling(F.run(CASES["ineligible"]), CASES["ineligible"])
        self.assertEqual((ctl["first_unmet"]["id"], ctl["first_unmet"]["date"], ctl["first_unmet"]["due"]), ("I10", d(5), "10"))
        c = {x["code"]: x for x in ctl["controls"]}
        self.assertEqual((c["ELIGIBLE_CASH_SHORT"]["eligible_cash_when_due"], c["ELIGIBLE_CASH_SHORT"]["unpaid"], c["INELIGIBLE_CASH_HELD"]["amount"], c["INELIGIBLE_CASH_HELD"]["uses"]), ("4", "6", "100", ["capex"]))

    def test_covered_names_its_closest_point_and_never_extends_past_the_horizon(self):
        ctl = FC.controlling(F.run(CASES["covered_beyond"]), CASES["covered_beyond"])
        self.assertEqual((ctl["classification"], ctl["closest"], ctl["after_horizon"]), ("COVERED", {"item": "P30", "date": d(20), "eligible_after": "13"}, ["L100"]))
        for lang, words in (("en", "Listed after 2026-12-31 and outside this statement: L100."), ("fr", "Listé après le 2026-12-31 et hors de cet énoncé : L100.")):
            self.assertIn(words, _html.unescape(page("covered_beyond", lang)))
        st = FC.controlling(F.run(CASES["staged"]), CASES["staged"]); self.assertEqual((st["classification"], st["closest"]["item"], st["closest"]["eligible_after"]), ("COVERED", "P14", "0.76"))

    def test_the_explanation_changes_no_result_digest(self):
        for name, p in CASES.items():
            r1 = F.run(copy.deepcopy(p)); before = copy.deepcopy(r1); FV.result_html("en", r1, p); FV.result_html("fr", r1, p)
            self.assertEqual(r1, before, name); self.assertEqual(F.run(copy.deepcopy(p))["result_digest"], r1["result_digest"])

    def test_french_templates_use_no_break_spaces_and_typographic_apostrophes(self):
        for k, v in FC.W["fr"].items():                                      # the state words come from the existing funding-page table
            for s_ in (v.values() if isinstance(v, dict) else [v]):
                self.assertIsNone(re.search(r"[ ][;:!?]|'", s_), k)
        for name in CASES:
            sec = _html.unescape(re.sub(r"<[^>]+>", " ", re.search(r'<section data-controlling.*?</section>', page(name, "fr"), re.S).group(0)))
            self.assertNotIn("'", sec, name)
            self.assertIn("\u00a0:", re.search(r'<section data-controlling.*?</section>', page(name, "fr")).group(0).replace("&nbsp;", "\u00a0"), name)


class BlockedConversionShares(unittest.TestCase):
    """R0342-WD-01: on 3dee21eb a conversion blocked by a missing fractional-share policy or an unsupported feature showed 'new shares: 0 ·
    shares after: 100,000,000' as a determined count. The engine result is unchanged (digests, briefs and replays stay as recorded); the page,
    the brief and the comparison now say the count after the plan is not determined and why."""
    def test_result_page_en_fr(self):
        for name, act in (("fraction", "C1M"), ("pik", "CV18")):
            r = F.run(CASES[name]); self.assertEqual(r["state"], "BLOCKED"); self.assertEqual(r["shares"]["issued"], "0")       # engine figure kept as recorded
            for lang, nd in (("en", "not determined"), ("fr", "non déterminé")):
                h = page(name, lang)
                self.assertIn(f'data-shares-after="" data-shares-not-determined="{act}"', h); self.assertIn(nd, U(h)); self.assertIn('data-control="SHARES_NOT_DETERMINED"', h)
        h = page("staged", "en"); self.assertIn('data-shares-after="100"', h); self.assertNotIn("data-shares-not-determined", h)

    def test_brief_and_comparison(self):
        class Desk:
            def __init__(self, root):
                self.root = pathlib.Path(root); self.meta = {}
        with tempfile.TemporaryDirectory() as td:
            dk = Desk(td); R.mark_isolated(dk.root, "test"); pj = P.create(dk, name="WD", question="q")
            a = F.save(dk, CASES["fraction"], F.preview(CASES["fraction"])["token"], project=pj["id"])
            ok = copy.deepcopy(CASES["fraction"]); ok["instruments"][0]["share_policy"] = "FLOOR_NO_CASH"; ok["label"] = "FICTIONAL floor"
            b = F.save(dk, ok, F.preview(ok)["token"], project=pj["id"])
            for lang, nd in (("en", "not determined"), ("fr", "non déterminé")):
                brief = FV.v_funding(dk, lang, {"pid": [pj["id"]], "plan": [a["id"]], "fpm": ["brief"]}, "x").decode()
                self.assertIn('data-shares-not-determined="C1M"', brief); self.assertIn('data-controlling=', brief)
                cmp = FV.v_compare(dk, lang, {"pid": [pj["id"]], "plans": [f'{a["id"]},{b["id"]}']}, "x").decode()
                self.assertIn('data-shares-not-determined="1"', cmp); self.assertIn(nd, U(cmp))
                self.assertIn("100,333,333" if lang == "en" else "100 333 333", _html.unescape(cmp).replace(" ", " "))      # the floored plan keeps its determined count


if __name__ == "__main__":
    unittest.main()
