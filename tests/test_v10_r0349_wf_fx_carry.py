"""R03-49 wf (order s3A: CAL-OPENING-FX, FX-D4-D5, F-A..F-F): exchange rates carried exactly, with direction, date, source and settlement
policy, through a funding plan (fplan-semantics/4.1, yuclaw.fplan-fx/1), its page, its JSON export and the payment calendar; money and
share units tested separately. Before (52b950d9): a funding plan kept every foreign item out (no conversion possible), and the plan editor
DROPPED a pool's or receipt's currency on edit, so a CAD opening silently became USD after an unchanged Preview + Save
(R0349-WF-FX-EDIT-01).

Independent expectations (Fraction arithmetic written here, FICTIONAL):
  7 CAD at 1.6 CAD per USD = 7 / (16/10) = 35/8 = 4.375 USD; at 0.625 USD per CAD = 7 * 5/8 = 4.375 USD.
  vs 4.38 due: 4.375 - 4.38 = -0.005 (short); vs 4.375: 0 (paid, equality); vs 4.374999: +0.000001; vs 4.375001: -0.000001.
  settled to the cent: HALF_UP 4.38 (paid vs 4.38), HALF_EVEN 4.38 (7 is odd), DOWN 4.37 (short 0.01): the verdict depends on the rule.
  7000 CAD thousands = 7,000,000 CAD = 4,375,000 USD = 4.375 USD millions.
  10 USD millions / 4 millions of shares = 2.5 USD per share; after a 2-for-1 split (ratio 2) 1.25."""
import copy
import html as _html
import pathlib
import re
import tempfile
import unittest
from fractions import Fraction as Fr

from v9.delta import fplan as FP, funding_view as FV, paycal as PC, research as R, rproject as P
from v9.delta.contracts import DeltaRefusal

V41 = "yuclaw.fplan-semantics/4.1"
CAD_PER_USD = {"unit_ccy": "CAD", "per_ccy": "USD", "rate": "1.6", "date": "2027-01-01", "source": "FICTIONAL rate sheet"}
USD_PER_CAD = {"unit_ccy": "USD", "per_ccy": "CAD", "rate": "0.625", "date": "2027-01-01", "source": "FICTIONAL rate sheet"}


def fxplan(due="4.38", rates=(CAD_PER_USD,), settlement=None, max_age=None, opening="7", unit=None, money_unit="USD", fx=True):
    pool = dict(FP._pool(opening), currency="CAD")
    if unit:
        pool["unit"] = unit
    p = FP._base("R03-49 wf FX (FICTIONAL)", opening={"as_of": "2027-01-01", "pools": [pool]})
    p.update(money_unit=money_unit, currency="USD", semantics=V41 if fx else FP.SEMANTICS_V4, horizon_end="2027-12-31")
    p["obligations"] = [dict(FP._ob("PAY", 1, due), date="2027-01-20")]
    if fx:
        p["fx"] = {"schema": "yuclaw.fplan-fx/1", "rates": [dict(r) for r in rates]}
        if settlement:
            p["fx"]["settlement"] = {"increment": "0.01", "mode": settlement}
        if max_age is not None:
            p["fx"]["max_age_days"] = max_age
    return p


def pay(res):
    o = res["scenarios"][0]["outcomes"]["obligations"][0]
    return res["obligation_states"]["PAY"], Fr(o["unpaid"])


class Reference(unittest.TestCase):
    def test_pinned_conversion_and_comparison(self):
        from v9.delta import fxcarry as X
        usd = Fr(7) / Fr(16, 10); self.assertEqual(usd, Fr(35, 8)); self.assertEqual(Fr(7) * Fr(625, 1000), usd)
        for rates in ([CAD_PER_USD], [USD_PER_CAD]):
            c = X.convert("7", "CAD", "USD", rates, "2027-01-20")
            self.assertEqual((Fr(c["value"]), c["rate_date"], c["age_days"]), (usd, "2027-01-01", 19))
        self.assertEqual(X.convert("7", "CAD", "USD", [CAD_PER_USD], "2027-01-20")["operation"], "DIVIDE")
        self.assertEqual(X.convert("7", "CAD", "USD", [USD_PER_CAD], "2027-01-20")["operation"], "MULTIPLY")
        self.assertEqual(Fr(X.convert("4.375", "USD", "CAD", [CAD_PER_USD], "2027-01-20")["value"]), Fr(7))       # and back
        cmp_ = X.compare("4.375", "4.38")
        self.assertEqual((cmp_["exact_verdict"], Fr(cmp_["exact_difference"])), ("SHORT", usd - Fr(438, 100)))
        self.assertEqual({r["policy"]: (Fr(r["settled"]), r["verdict"]) for r in cmp_["rows"]},
                         {"EXACT": (usd, "SHORT"), "HALF_UP 0.01": (Fr(438, 100), "PAID"), "HALF_EVEN 0.01": (Fr(438, 100), "PAID"), "DOWN 0.01": (Fr(437, 100), "SHORT")})
        self.assertTrue(cmp_["policy_sensitive"]); self.assertEqual((cmp_["display_available"], cmp_["display_due"]), ("4.38", "4.38"))   # display alone cannot tell them apart
        self.assertEqual(X.settle("4.365", {"increment": "0.01", "mode": "HALF_EVEN"}), Fr(436, 100))

    def test_plan_equality_and_both_sides_of_the_boundary(self):
        usd = Fr(35, 8)
        for rates in ((CAD_PER_USD,), (USD_PER_CAD,)):
            for due, want in (("4.38", ("SHORT_WHEN_DUE", Fr(438, 100) - usd)), ("4.375", ("PAID", Fr(0))), ("4.374999", ("PAID", Fr(0))), ("4.375001", ("SHORT_WHEN_DUE", Fr(4375001, 10 ** 6) - usd))):
                r = FP.run(fxplan(due, rates)); self.assertEqual(pay(r), want, (rates[0]["unit_ccy"], due))
                self.assertEqual(Fr(r["fx_conversions"][0]["exact"]), usd)

    def test_missing_conflicting_later_and_stale_rates_never_pay(self):
        for kw, code in ((dict(rates=({"unit_ccy": "EUR", "per_ccy": "USD", "rate": "0.9", "date": "2027-01-01", "source": "x"},)), "FX_RATE_MISSING"),
                         (dict(rates=(CAD_PER_USD, dict(USD_PER_CAD, rate="0.6"))), "FX_RATE_CONFLICT"),
                         (dict(rates=(dict(CAD_PER_USD, date="2027-02-01"),)), "FX_RATE_MISSING"),          # only a later rate: never used for a January opening
                         (dict(max_age=0, due="4.38"), None)):
            r = FP.run(fxplan(**kw))
            if code is None:                                                        # the opening is converted on its own date (age 0)
                self.assertEqual(r["fx_conversions"][0]["age_days"], 0); continue
            self.assertEqual([b["code"] for b in r["fx_blocked"]], [code], kw)
            self.assertEqual(pay(r), ("SHORT_WHEN_DUE", Fr(438, 100)), kw)         # not zero cash counted as paid, not 7 USD
            self.assertIn("FOREIGN_CURRENCY_ITEM_NOT_CONVERTED", r["claim"]["reasons"])
        p = fxplan(); p["obligations"][0]["currency"] = "CAD"; p["obligations"][0]["amount"] = "7"; p["opening"]["pools"][0]["currency"] = "USD"
        p["opening"]["pools"][0]["amount"] = "4.375"; p["fx"]["max_age_days"] = 10; p["obligations"][0]["date"] = "2027-01-20"
        r = FP.run(p); self.assertEqual([b["code"] for b in r["fx_blocked"]], ["FX_RATE_STALE"])                 # 19 days > 10
        self.assertNotEqual(r["obligation_states"].get("PAY"), "PAID")

    def test_settlement_rule_is_shown_and_decides_nothing_silently(self):
        r = FP.run(fxplan("4.38", settlement="HALF_UP"))
        self.assertEqual(pay(r), ("PAID", Fr(0))); self.assertEqual(r["fx_conversions"][0]["settled"], "4.38")
        self.assertTrue(r["fx_settlement"]["policy_sensitive"]); self.assertEqual(r["claim"]["state"], "NOT_SHOWN")
        self.assertIn("FX_SETTLEMENT_POLICY_DECIDES", r["claim"]["reasons"])
        self.assertEqual({x["policy"]: x["obligation_states"]["PAY"] for x in r["fx_settlement"]["rows"]},
                         {"EXACT": "SHORT_WHEN_DUE", "HALF_UP 0.01": "PAID", "HALF_EVEN 0.01": "PAID", "DOWN 0.01": "SHORT_WHEN_DUE"})
        r2 = FP.run(fxplan("4.37")); self.assertFalse(r2["fx_settlement"]["policy_sensitive"]); self.assertEqual(r2["claim"]["state"], "LISTED_OBLIGATIONS_COVERED")


class Units(unittest.TestCase):
    def test_money_scale_and_item_unit(self):
        from v9.delta import fxcarry as X
        self.assertEqual(X.rescale("1500", "USD thousands", "USD millions"), "1.5"); self.assertEqual(X.rescale("1.5", "USD millions", "USD thousands"), "1500")
        with self.assertRaises(DeltaRefusal):
            X.rescale("1", "CAD millions", "USD millions")                          # another currency is converted, never rescaled
        r = FP.run(fxplan("4.38", opening="7000", unit="CAD thousands", money_unit="USD millions"))
        self.assertEqual((Fr(r["fx_conversions"][0]["exact"]), Fr(r["fx_conversions"][0]["plan_amount"])), (Fr(4375000), Fr(35, 8)))
        self.assertEqual(pay(r), ("SHORT_WHEN_DUE", Fr(438, 100) - Fr(35, 8)))

    def test_per_share_basis_split_and_denominators(self):
        from v9.delta import fxcarry as X
        v = X.per_share("10", "USD millions", "4", "millions of shares", basis="ISSUED"); self.assertEqual((Fr(v["value"]), v["basis"]), (Fr(5, 2), "ISSUED"))
        self.assertEqual(Fr(X.per_share("10", "USD millions", "4", "millions of shares", basis="ISSUED", split="2")["value"]), Fr(5, 4))
        self.assertEqual(Fr(X.per_share("10", "USD thousands", "4000", "shares", basis="HELD")["value"]), Fr(10 * 1000, 4000))
        for shares, unit, code in (("0", "shares", "FX_UNIT_DENOMINATOR"), ("-1", "shares", "FX_UNIT_DENOMINATOR"), ("4", "lots", "FX_UNIT")):
            with self.assertRaises(DeltaRefusal) as cm:
                X.per_share("10", "USD", shares, unit, basis="ISSUED")
            self.assertEqual(cm.exception.code, code)
        with self.assertRaises(DeltaRefusal):
            X.per_share("10", "USD", "4", "shares", basis="FLOAT")                   # held vs issued must be stated


class Surfaces(unittest.TestCase):
    def test_same_case_on_plan_calendar_and_module(self):
        from v9.delta import fxcarry as X
        usd = Fr(35, 8)
        cal = {"schema": PC.SCHEMA_OPENING_FX, "currency": "USD", "unit": "USD", "fictional": True, "label": "FICTIONAL", "accounts": [
            {"key": "cad", "opening": "7", "currency": "CAD", "allowed_uses": ["debt"], "restriction_basis": "SCENARIO_POLICY", "opening_fx": {"rate": "1.6", "rate_date": "2027-01-01", "rate_source": "FICTIONAL", "convention": "from_per_to"}}],
            "items": [{"id": "PAY", "kind": "payment", "status": "ASSUMED", "amount": "4.38", "use": "debt", "date": "2027-01-20", "label": "pay"}]}
        c = PC.run(cal); p = FP.run(fxplan()); m = X.convert("7", "CAD", "USD", [CAD_PER_USD], "2027-01-20")
        self.assertEqual({Fr(c["ledger"]["accounts"][0]["opening"]), Fr(p["fx_conversions"][0]["exact"]), Fr(m["value"])}, {usd})
        self.assertEqual(Fr(c["worst"]["slack"]), -pay(p)[1])

    def test_old_calculations_unchanged_and_labelled(self):
        r = FP.run(fxplan(fx=False))                                                    # semantics/4: the CAD opening is still kept out, as before
        self.assertEqual([(b["item"], b["currency"]) for b in r["fx_blocked"]], [("ops", "CAD")]); self.assertNotIn("fx_conversions", r)
        self.assertIn("FOREIGN_CURRENCY_ITEM_NOT_CONVERTED", r["claim"]["reasons"])
        bad = fxplan(fx=False); bad["fx"] = fxplan()["fx"]
        with self.assertRaises(DeltaRefusal) as cm:
            FP.run(bad)
        self.assertEqual(cm.exception.code, "FPLAN_SEMANTICS")

    def test_editor_keeps_the_currency(self):
        """R0349-WF-FX-EDIT-01: an unchanged edit of a plan with a CAD pool and a CAD receipt keeps both currencies."""
        p = fxplan(fx=False); p["receipts"] = [{"id": "RC", "date": "2027-01-10", "amount": "2", "currency": "CAD", "pool": "ops", "entity": FP.E0, "permitted_uses": FP.ANY, "label": "RC", "origin": "ASSUMPTION", "timing": "CONFIRMED"}]
        q = {k: [v] for k, v in FV.plan_to_form(p, "en").items()}
        back = FV.plan_from_form(q, "en")
        self.assertEqual(back["opening"]["pools"][0].get("currency"), "CAD"); self.assertEqual(back["receipts"][0].get("currency"), "CAD")


class Desk:
    def __init__(self, root):
        self.root = pathlib.Path(root); self.meta = {}


class SavedAndShown(unittest.TestCase):
    def test_rates_saved_by_the_form_and_shown_en_fr(self):
        from v9.delta import fstated_view as SV
        with tempfile.TemporaryDirectory() as t:
            d = Desk(t); R.mark_isolated(d.root, "test"); pj = P.create(d, name="FX (fictional)", question="q")
            p = fxplan(fx=False); v1 = FP.save(d, p, FP.preview(p)["token"], project=pj["id"])
            form = {"pid": pj["id"], "plan": v1["id"], "rev": "1", "fx_1_unit": "cad", "fx_1_per": "usd", "fx_1_rate": "1,6", "fx_1_date": "2027-01-01", "fx_1_src": "FICTIONAL rate sheet"}
            pv = SV.preview_page(d, "fr", dict(form), "c"); pv = pv.decode() if isinstance(pv, bytes) else pv
            tok = re.search(r'name="token" value="([^"]+)"', pv).group(1)
            v2 = SV.save(d, dict(form, token=tok), "fr")
            b2 = FP.plan_body(v2); self.assertEqual((b2["semantics"], b2["fx"]["rates"][0]["rate"], b2["fx"]["rates"][0]["unit_ccy"]), (V41, "1.6", "CAD"))
            self.assertEqual(FP.plan_body(R.ResearchStore(d.root).get(v1["id"], 1)), FP.plan_body(v1))                    # the original version is unchanged
            for lang, words in (("en", ["Exchange rates carried through this plan", "1.6 CAD per USD (divided)", "2027-01-01 (0 days before 2027-01-01)", "Settlement rounding (separate from display rounding)"]),
                                ("fr", ["Taux de change portés dans ce plan", "1,6 CAD pour 1 USD (divisé)", "Arrondi de règlement (distinct de l’arrondi d’affichage)"])):
                h = FV.v_funding(d, lang, {"pid": [pj["id"]], "plan": [v1["id"]]}, "tok"); h = _html.unescape(h.decode() if isinstance(h, bytes) else h).replace(" ", " ").replace(" ", " ")
                for w in words:
                    self.assertIn(w, h, lang)
                self.assertIn('data-fx-exact="4.375"', h)
            doc = FV.funding_json(d, {"pid": [pj["id"]], "plan": [v1["id"]]})[0].decode()                                  # the export carries the conversion
            self.assertIn('"quoted": "CAD per USD"', doc); self.assertIn('"exact": "4.375"', doc)


if __name__ == "__main__":
    unittest.main()
