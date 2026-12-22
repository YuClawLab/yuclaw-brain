"""R03-49 wx (order s3A, gap 4): financing actions and transfers stated in another currency on a /4.1 plan with dated rates. Which date's
rate applies is a fact the plan does not state; the engine never picks one. The item stays out of the plan's own answer with a typed code
naming that fact (FX_ACTION_DATE_RULE_NOT_STATED / FX_TRANSFER_NOT_CONVERTED), the coverage statement is withheld, and the plan is read once
per candidate date, side by side (yuclaw.fx-date-candidates/1). FICTIONAL figures; worker check (Claude), not independent.

Before (05967578): a foreign draw, equity issue or repayment was kept out with no code and no candidate reading; a foreign transfer was
refused outright (FPLAN_TRANSFER_CURRENCY) even when the plan stated rates.

Independent expectations (Fraction arithmetic written here). Rates: 1.6 CAD per USD dated 2027-01-01; 1.4 CAD per USD dated 2027-01-08.
  E  opening 1 USD; equity E1 7 CAD on 2027-01-10 (stated other date: pricing 2027-01-05); payment PAY 5.5 USD on 2027-01-20.
     candidate 1 (action date 2027-01-10, latest rate on or before = 1.4): 7 / 1.4 = 5 -> 1 + 5 = 6 >= 5.5 -> PAID
     candidate 2 (2027-01-05, rate 1.6): 7 / 1.6 = 35/8 = 4.375 -> 1 + 4.375 = 5.375 < 5.5 -> short 1/8 = 0.125
  T  opening 10 USD restricted to capex ("proj") + 0 USD ops; transfer X1 of 8 CAD from proj to ops on 2027-01-10 (release HYPOTHETICAL);
     payment PAY 5.5 USD (debt) on 2027-01-20.
     candidate 1 (opening date 2027-01-01, rate 1.6): 8 / 1.6 = 5 < 5.5 -> short 0.5
     candidate 2 (transfer date 2027-01-10, rate 1.4): 8 / 1.4 = 40/7 (not a terminating decimal) -> the conversion is refused (FX_PRECISION,
       never rounded) -> that candidate is not read (RATE_NOT_USABLE)
     with the second rate at 1.25 instead: 8 / 1.25 = 6.4 >= 5.5 -> PAID at the transfer date, short 0.5 at the opening date -> differs"""
import copy
import html as _html
import re
import unittest
from fractions import Fraction as Fr

from v9.delta import fplan as FP, fxdates as XD
from v9.delta.contracts import DeltaRefusal

V41 = "yuclaw.fplan-semantics/4.1"
R16 = {"unit_ccy": "CAD", "per_ccy": "USD", "rate": "1.6", "date": "2027-01-01", "source": "FICTIONAL sheet A"}
R14 = {"unit_ccy": "CAD", "per_ccy": "USD", "rate": "1.4", "date": "2027-01-08", "source": "FICTIONAL sheet B"}


def base(pools, due="5.5", use=None):
    p = FP._base("R03-49 wx E (FICTIONAL)", opening={"as_of": "2027-01-01", "pools": pools})
    p.update(money_unit="USD", currency="USD", semantics=V41, horizon_end="2027-12-31")
    ob = dict(FP._ob("PAY", 1, due), date="2027-01-20")
    if use:
        ob["use"] = use
    p["obligations"] = [ob]
    p["fx"] = {"schema": "yuclaw.fplan-fx/1", "rates": [dict(R16), dict(R14)]}
    return p


def plan_e(alt=True):
    p = base([FP._pool("1")])
    a = dict(FP._eq("E1", 1, "7", price="2"), date="2027-01-10", currency="CAD")
    if alt:
        a.update(fx_alt_date="2027-01-05", fx_alt_label="pricing date")
    p["actions"] = [a]
    return p


def plan_t(rate2=None):
    p = base([dict(FP._pool("10"), key="proj", label="Project account", permitted_uses=["project_capex"]), dict(FP._pool("0"), key="ops2", label="Operating 2")], use="debt")
    p["actions"] = [{"id": "X1", "kind": "TRANSFER", "amount": "8", "currency": "CAD", "date": "2027-01-10", "from_pool": "proj", "to_pool": "ops2", "from_uses": ["project_capex"], "entity": FP.E0, "label": "release",
                     "origin": "ASSUMPTION", "restriction_rule": {"kind": "RELEASE", "basis": "HYPOTHETICAL", "new_uses": "ANY"}}]
    if rate2:
        p["fx"]["rates"][1]["rate"] = rate2
    return p


def F_(s):
    return Fr(str(s))


class ForeignAction(unittest.TestCase):
    def test_named_missing_fact_and_withheld_headline(self):
        r = FP.run(plan_e())
        b = [x for x in r["fx_blocked"] if x["item"] == "E1"][0]
        self.assertEqual(b["code"], "FX_ACTION_DATE_RULE_NOT_STATED")
        self.assertEqual([c["date"] for c in b["candidates"]], ["2027-01-10", "2027-01-05"])
        self.assertNotEqual(r["claim"]["state"], "LISTED_OBLIGATIONS_COVERED")
        self.assertIn("FOREIGN_CURRENCY_ITEM_NOT_CONVERTED", r["claim"]["reasons"])
        self.assertEqual(r["fx_dates"]["missing_fact"], "WHICH_DATE_RATE_APPLIES"); self.assertEqual(r["fx_dates"]["headline"], "WITHHELD")

    def test_both_candidate_dates_side_by_side(self):
        sb = FP.run(plan_e())["fx_dates"]; v1, v2 = sb["variants"]
        self.assertEqual(F_(v1["conversions"][0]["plan_amount"]), Fr(7) / Fr("1.4")); self.assertEqual(v1["conversions"][0]["rate_date"], "2027-01-08")
        self.assertEqual(v1["obligation_states"], {"PAY": "PAID"}); self.assertIsNone(v1["first_unpaid"])
        self.assertEqual(F_(v2["conversions"][0]["plan_amount"]), Fr(35, 8)); self.assertEqual(v2["conversions"][0]["rate_date"], "2027-01-01")
        self.assertEqual(v2["first_unpaid"]["id"], "PAY"); self.assertEqual(F_(v2["first_unpaid"]["unpaid"]), Fr(55, 10) - 1 - Fr(35, 8))
        self.assertTrue(sb["differs"]); self.assertEqual(sb["computed"], 2)

    def test_only_one_candidate_when_no_other_date_is_stated(self):
        sb = FP.run(plan_e(alt=False))["fx_dates"]
        self.assertEqual(len(sb["variants"]), 1); self.assertFalse(sb["differs"])
        self.assertNotEqual(FP.run(plan_e(alt=False))["claim"]["state"], "LISTED_OBLIGATIONS_COVERED")   # one candidate is still not a stated rule

    def test_en_fr_page_text(self):
        sb = FP.run(plan_e())["fx_dates"]
        en = re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", XD.html(sb, "en")))); fr = re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", XD.html(sb, "fr"))))
        self.assertIn("Missing fact: which date's exchange rate applies to E1", en); self.assertIn("the action's own date 2027-01-10", en); self.assertIn("(pricing date)", en)
        self.assertIn("The answer changes with the date", en)
        self.assertIn("Fait manquant : la date dont le taux de change s’applique à E1", fr.replace("\u00a0", " ").replace("\u202f", " ")); self.assertIn("La réponse change selon la date", fr)
        self.assertRegex(XD.html(sb, "fr"), "Fait manquant[\u00a0\u202f]:")                            # French typography: no-break space before the colon
        self.assertNotIn("FX_", en + fr); self.assertNotIn("fx_alt", en + fr)

    def test_plan_page_shows_the_candidates(self):
        import pathlib, tempfile  # noqa: E401
        from v9.delta import funding_view as FV, research as R, rproject as P
        with tempfile.TemporaryDirectory() as tmp:
            class D:
                root = pathlib.Path(tmp); meta = {}
            R.mark_isolated(D.root, "test"); pj = P.create(D, name="wx fx dates (fictional)", question="q")["id"]
            p = plan_e(); rec = FP.save(D, p, FP.preview(p)["token"], project=pj)
            h = FV.v_funding(D, "en", {"pid": [pj], "plan": [rec["id"]]}, "c"); h = h.decode() if isinstance(h, bytes) else h
            self.assertIn('data-fx-date-candidates="2"', h); self.assertIn('data-fx-candidate-state="COMPUTED"', h)


class ForeignTransfer(unittest.TestCase):
    def test_transfer_accepted_on_rate_plan_and_read_per_candidate(self):
        r = FP.run(plan_t())
        b = [x for x in r["fx_blocked"] if x["item"] == "X1"][0]
        self.assertEqual(b["code"], "FX_TRANSFER_NOT_CONVERTED"); self.assertEqual([c["label"] for c in b["candidates"]], ["SOURCE_CONVERSION_DATE", "TRANSFER_DATE"])
        v1, v2 = r["fx_dates"]["variants"]
        self.assertEqual(F_(v1["first_unpaid"]["unpaid"]), Fr(55, 10) - Fr(8) / Fr("1.6"))
        self.assertEqual((v2["state"], v2["why"]["code"]), ("RATE_NOT_USABLE", "FX_PRECISION"))       # 8 / 1.4 = 40/7 is never rounded silently
        self.assertNotEqual(r["claim"]["state"], "LISTED_OBLIGATIONS_COVERED")

    def test_both_dates_read_when_both_rates_are_exact(self):
        sb = FP.run(plan_t("1.25"))["fx_dates"]; v1, v2 = sb["variants"]
        self.assertEqual(F_(v2["conversions"][0]["plan_amount"]), Fr(8) / Fr("1.25")); self.assertEqual(v2["obligation_states"], {"PAY": "PAID"})
        self.assertNotEqual(v1["obligation_states"]["PAY"], "PAID"); self.assertTrue(sb["differs"])

    def test_still_refused_without_rates(self):
        p = plan_t(); del p["fx"]
        with self.assertRaises(DeltaRefusal) as cm:
            FP.run(p)
        self.assertEqual(cm.exception.code, "FPLAN_TRANSFER_CURRENCY")


class OldPlansUnchanged(unittest.TestCase):
    def test_v4_plan_without_rates_keeps_the_old_record(self):
        p = plan_e(alt=False); del p["fx"]; p["semantics"] = FP.SEMANTICS_V4
        r = FP.run(p)
        self.assertEqual(r["fx_blocked"], [{"item": "E1", "kind": "EQUITY", "currency": "CAD", "amount": "7"}]); self.assertNotIn("fx_dates", r)

    def test_alt_date_needs_rates_and_a_date(self):
        p = plan_e(); p["actions"][0]["fx_alt_date"] = "soon"
        with self.assertRaises(DeltaRefusal):
            FP.run(p)
        q = plan_e(); del q["fx"]; q["semantics"] = FP.SEMANTICS_V4
        with self.assertRaises(DeltaRefusal):
            FP.run(q)


if __name__ == "__main__":
    unittest.main()
