"""R03-51 xf (MASTER §05 CAL-OPENING-FX and FX-D4-D5): independent expectations (Fraction, written by hand) for the conversion carried on a
funding plan, and the new-write refusal of conflicting same-date quotes.

CAL-OPENING-FX by hand: 1.6 CAD per USD; CAD 7 = 7 / (16/10) = 35/8 = USD 4.375. Due 4.38: short by 438/100 - 35/8 = 1/200 = 0.005 (exact).
Due 4.375: paid exactly (equality). Adjacent: due 4.374 paid (+0.001), due 4.376 short (-0.001). Inverse quotation 0.625 USD per CAD:
7 * 5/8 = 35/8 (same). Unit change: 7000 CAD thousands = 7,000,000 CAD = 4,375,000 USD = 4.375 USD millions. Missing date: no rate on or
before the item's date -> refused, never zero. A stated settlement (0.01 HALF_UP) settles 4.375 to 4.38 -> paid against 4.38, a stated
choice, never the default; DOWN settles to 4.37 -> short 0.01. Display rounding (4.38) never decides.

FX-D4-D5 by hand: a later rate (dated after the item) is never used; a rate older than max_age_days is refused (stale); duplicate identical
quotes and a quote with its exact inverse on the same date agree; 1.6 CAD per USD and 0.6 USD per CAD on one date disagree (1/0.6 = 5/3 is
not 8/5) -> FX_RATE_CONFLICT for any conversion that needs that date; a conflicting pair on a date no item uses decides nothing.

XF-FX-CONFLICT-01 (on ae3b93ab): a new plan version carrying conflicting same-date quotes was SAVED (the conflict surfaced only later, when
a conversion used that date). MASTER §05 FX-D4-D5: "Reject conflicting or invalid quotes before new writes." Now refused before any write
(FX_RATE_CONFLICT, EN/FR recovery); a SAVED plan with such quotes reads exactly as before."""
import copy
import pathlib
import re
import tempfile
import unittest
from fractions import Fraction as Fr

from v9.delta import fplan as FP, fstated as S, fxcarry as X, research as R, rproject as P
from v9.delta.contracts import DeltaRefusal

V41 = "yuclaw.fplan-semantics/4.1"
CAD_PER_USD = {"unit_ccy": "CAD", "per_ccy": "USD", "rate": "1.6", "date": "2027-01-01", "source": "FICTIONAL rate sheet"}
USD_PER_CAD = {"unit_ccy": "USD", "per_ccy": "CAD", "rate": "0.625", "date": "2027-01-01", "source": "FICTIONAL rate sheet"}
BAD_INVERSE = {"unit_ccy": "USD", "per_ccy": "CAD", "rate": "0.6", "date": "2027-01-01", "source": "FICTIONAL other sheet"}


def fxplan(due="4.38", rates=(CAD_PER_USD,), settlement=None, max_age=None, opening="7", unit=None, money_unit="USD", pay_date="2027-01-20"):
    pool = dict(FP._pool(opening), currency="CAD")
    if unit:
        pool["unit"] = unit
    p = FP._base("R03-51 xf FX (FICTIONAL)", opening={"as_of": "2027-01-01", "pools": [pool]})
    p.update(money_unit=money_unit, currency="USD", semantics=V41, horizon_end="2027-12-31")
    p["obligations"] = [dict(FP._ob("PAY", 1, due), date=pay_date)]
    p["fx"] = {"schema": "yuclaw.fplan-fx/1", "rates": [dict(r) for r in rates]}
    if settlement:
        p["fx"]["settlement"] = {"increment": "0.01", "mode": settlement}
    if max_age is not None:
        p["fx"]["max_age_days"] = max_age
    return p


def outcome(res):
    o = res["scenarios"][0]["outcomes"]["obligations"][0]
    return res["obligation_states"]["PAY"], Fr(o["unpaid"]) if o["unpaid"] is not None else None


USD = Fr(7) / Fr(16, 10)


class OpeningFx(unittest.TestCase):
    def test_reference(self):
        self.assertEqual(USD, Fr(35, 8)); self.assertEqual(Fr(7) * Fr(625, 1000), USD); self.assertEqual(Fr(438, 100) - USD, Fr(1, 200))

    def test_equality_and_adjacent(self):
        for due, want in (("4.38", ("SHORT_WHEN_DUE", Fr(438, 100) - USD)), ("4.375", ("PAID", Fr(0))), ("4.374", ("PAID", Fr(0))), ("4.376", ("SHORT_WHEN_DUE", Fr(4376, 1000) - USD))):
            for rates in ((CAD_PER_USD,), (USD_PER_CAD,), (CAD_PER_USD, USD_PER_CAD)):
                with self.subTest(due=due, rates=[r["unit_ccy"] for r in rates]):
                    self.assertEqual(outcome(FP.run(fxplan(due, rates))), want)

    def test_unit_change(self):
        r = FP.run(fxplan("4.38", opening="7000", unit="CAD thousands", money_unit="USD millions"))
        self.assertEqual(outcome(r), ("SHORT_WHEN_DUE", Fr(438, 100) - Fr(7000 * 1000, 1) / Fr(16, 10) / 10 ** 6))

    def test_missing_date_is_never_zero(self):
        late = dict(CAD_PER_USD, date="2027-02-01")                                    # only a rate dated after the opening: never used
        r = FP.run(fxplan("4.38", (late,)))
        self.assertTrue(r["fx_blocked"]); self.assertNotEqual(r["claim"]["state"], "LISTED_OBLIGATIONS_COVERED")
        with self.assertRaises(DeltaRefusal) as cm:
            X.convert("7", "CAD", "USD", [late], "2027-01-01")
        self.assertEqual(cm.exception.code, "FX_RATE_MISSING")

    def test_stated_settlement_is_separate(self):
        for mode, settled, want in (("HALF_UP", Fr(438, 100), ("PAID", Fr(0))), ("HALF_EVEN", Fr(438, 100), ("PAID", Fr(0))), ("DOWN", Fr(437, 100), ("SHORT_WHEN_DUE", Fr(1, 100)))):
            r = FP.run(fxplan("4.38", settlement=mode))
            self.assertEqual(Fr(r["fx_conversions"][0]["settled"]), settled, mode); self.assertEqual(Fr(r["fx_conversions"][0]["exact"]), USD)
            self.assertEqual(outcome(r), want, mode)
        c = X.compare("4.375", "4.38"); self.assertTrue(c["policy_sensitive"]); self.assertEqual(c["exact_verdict"], "SHORT")


class QuoteDating(unittest.TestCase):
    def test_lookup_uses_only_rates_available_at_the_date(self):
        later = dict(CAD_PER_USD, rate="1.25", date="2027-01-21")                       # after the item's date: never used
        c = X.convert("7", "CAD", "USD", [CAD_PER_USD, later], "2027-01-20")
        self.assertEqual((Fr(c["value"]), c["rate_date"]), (USD, "2027-01-01"))
        c = X.convert("7", "CAD", "USD", [CAD_PER_USD, later], "2027-01-21")
        self.assertEqual(Fr(c["value"]), Fr(7) / Fr(125, 100))                       # 5.6 on the day it is available

    def test_stale(self):
        with self.assertRaises(DeltaRefusal) as cm:
            X.convert("7", "CAD", "USD", [CAD_PER_USD], "2027-01-20", max_age_days=18)   # 19 days old
        self.assertEqual(cm.exception.code, "FX_RATE_STALE")
        self.assertEqual(X.convert("7", "CAD", "USD", [CAD_PER_USD], "2027-01-20", max_age_days=19)["age_days"], 19)

    def test_duplicate_inverse_and_conflict(self):
        self.assertEqual(Fr(X.convert("7", "CAD", "USD", [CAD_PER_USD, dict(CAD_PER_USD)], "2027-01-20")["value"]), USD)
        self.assertEqual(Fr(X.convert("7", "CAD", "USD", [CAD_PER_USD, USD_PER_CAD], "2027-01-20")["value"]), USD)
        self.assertNotEqual(Fr(1) / Fr(6, 10), Fr(16, 10))
        with self.assertRaises(DeltaRefusal) as cm:
            X.convert("7", "CAD", "USD", [CAD_PER_USD, BAD_INVERSE], "2027-01-20")
        self.assertEqual(cm.exception.code, "FX_RATE_CONFLICT")
        newer = dict(CAD_PER_USD, date="2027-01-10")                                   # a later agreeing date decides; the old conflict is not used
        self.assertEqual(X.convert("7", "CAD", "USD", [CAD_PER_USD, BAD_INVERSE, newer], "2027-01-20")["rate_date"], "2027-01-10")

    def test_rate_conflicts_listing(self):
        self.assertEqual(X.rate_conflicts([CAD_PER_USD, USD_PER_CAD, dict(CAD_PER_USD)]), [])
        cf = X.rate_conflicts([CAD_PER_USD, BAD_INVERSE, dict(CAD_PER_USD, date="2027-02-01")])
        self.assertEqual([(c["pair"], c["date"]) for c in cf], [("CAD/USD", "2027-01-01")])


class Desk:
    def __init__(self, root):
        self.root = pathlib.Path(root); self.meta = {}


class ConflictRefusedBeforeWrite(unittest.TestCase):
    """XF-FX-CONFLICT-01 (fails on ae3b93ab)."""

    def test_draft_refuses(self):
        p = fxplan(); p.pop("fx"); p["semantics"] = FP.SEMANTICS_V4
        with self.assertRaises(DeltaRefusal) as cm:
            S.draft(p, None, None, {"schema": "yuclaw.fplan-fx/1", "rates": [CAD_PER_USD, BAD_INVERSE]}, keep_fx=False)
        self.assertEqual(cm.exception.code, "FX_RATE_CONFLICT")
        ok = S.draft(p, None, None, {"schema": "yuclaw.fplan-fx/1", "rates": [CAD_PER_USD, USD_PER_CAD]}, keep_fx=False)      # inverse of the same rate
        self.assertEqual(len(ok["fx"]["rates"]), 2)

    def test_form_save_refused_nothing_written_and_old_reads_unchanged(self):
        from v9.delta import fstated_view as SV, project_view as V
        with tempfile.TemporaryDirectory() as t:
            d = Desk(t); R.mark_isolated(d.root, "test"); pj = P.create(d, name="FX (fictional)", question="q")
            p = fxplan(); p.pop("fx"); p["semantics"] = FP.SEMANTICS_V4
            v1 = FP.save(d, p, FP.preview(p)["token"], project=pj["id"])
            st = R.ResearchStore(d.root); before = sorted((x["id"], x["revision"]) for x in st.records())
            form = {"pid": pj["id"], "plan": v1["id"], "rev": "1", "fx_1_unit": "CAD", "fx_1_per": "USD", "fx_1_rate": "1.6", "fx_1_date": "2027-01-01", "fx_1_src": "FICTIONAL A",
                    "fx_2_unit": "USD", "fx_2_per": "CAD", "fx_2_rate": "0.6", "fx_2_date": "2027-01-01", "fx_2_src": "FICTIONAL B"}
            for fn in (lambda: SV.preview_page(d, "en", dict(form), "c"), lambda: SV.save(d, dict(form, token="x"), "en")):
                with self.assertRaises(DeltaRefusal) as cm:
                    fn()
                self.assertEqual(cm.exception.code, "FX_RATE_CONFLICT")
            self.assertEqual(sorted((x["id"], x["revision"]) for x in R.ResearchStore(d.root).records()), before)
            self.assertEqual(len(R.ResearchStore(d.root).history(v1["id"])), 1)
            fr = V.refusal(DeltaRefusal("FX_RATE_CONFLICT", "x"), "fr")
            self.assertIn("Deux taux de la même paire de devises à la même date sont en désaccord ; rien n’a été enregistré.", fr)
        saved = fxplan("4.38", (CAD_PER_USD, BAD_INVERSE))                             # a record saved earlier reads exactly as before
        r = FP.run(saved); self.assertTrue(r["fx_blocked"]); self.assertIn("FX_RATE_CONFLICT", str(r["fx_blocked"]))


if __name__ == "__main__":
    unittest.main()
