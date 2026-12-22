"""R03-45 worker ze (order §15): debt and financing. FICTIONAL data only. Worker check (Claude), not independent.

Expected values come from ze/EXPECTED/make_expected_s15.py (fractions.Fraction, 30/360 by hand; written before the product ran):
A  debt 1,000,000 at 6 %, payments 30 Jun / 31 Dec 2027, 400,000 repaid on 1 Apr: coupons 23,900 and 18,000 (interest 41,900, not the
   179,500/3 a coupon on the original principal would give).
B  the same with the whole 1,000,000 repaid on 1 Apr: coupons 15,000 and 0; nothing is paid at maturity.
C  the comparison page shows, for every alternative, the nine fields of §15 (cash received, financing cost, debt added, interest obligation,
   cash runway effect, first payment risk, dilution, remaining assumptions, conditions affecting feasibility) and says financing access is not
   guaranteed. Before R03-45 (c8e90a52) the page had no cash-received, debt-added, interest or runway row and no such statement."""
import html as _html
import tempfile
import pathlib
import unittest

from v9.delta import desk as K, financing as F, financing_view as FV, practice as PR, research as R

T = lambda v: {"value": v, "origin": "ASSUMPTION"}  # noqa: E731


def debt(repaid):
    return {"schema": F.SCHEMA, "fictional": True, "money_unit": "USD", "share_unit": "shares", "price_unit": "USD per share", "id": "DB-R", "kind": "DEBT", "label": "debt (fictional)",
            "terms": {"amount": T("1000000"), "fees": T("0"), "availability_date": T("2027-01-01"), "borrower": T("ZZ"), "receiving_account": T("ops"), "maturity": T("2027-12-31"),
                      "coupon_basis": T("FIXED_RATE"), "rate_percent": T("6"), "accrual_start": T("2027-01-01"), "first_payment": T("2027-06-30"), "payment_days": T([[6, 30], [12, 31]]),
                      "repayments": T([{"date": "2027-04-01", "amount": repaid}]), "paying_use": T("debt")}}


class InterestAfterPrincipalChanges(unittest.TestCase):
    def test_partial_repayment_lowers_the_next_coupon_from_its_date(self):
        o = F.preview(debt("400000"))["outputs"]
        self.assertEqual([(c["date"], c["amount"]) for c in o["coupons"]], [("2027-06-30", "23900"), ("2027-12-31", "18000")])
        self.assertEqual([(p["date"], p["amount"]) for p in o["principal"]], [("2027-04-01", "400000"), ("2027-12-31", "600000")])
        self.assertEqual((o["obligations"]["interest"], o["obligations"]["principal"]), ("41900", "1000000"))

    def test_no_interest_on_principal_already_repaid(self):
        o = F.preview(debt("1000000"))["outputs"]
        self.assertEqual([(c["date"], c["amount"]) for c in o["coupons"]], [("2027-06-30", "15000"), ("2027-12-31", "0")])
        self.assertEqual([(p["date"], p["amount"]) for p in o["principal"]], [("2027-04-01", "1000000"), ("2027-12-31", "0")])


class NineFields(unittest.TestCase):
    def setUp(self):
        cal = F.fixture_calendar("F2"); self.alts = [F.fixture_alternative("F2-EQ"), F.fixture_alternative("F2-DB")]
        self.res = F.compare(cal, self.alts, question="q"); self.pv = FV.previews_for(self.alts)

    def test_fields_match_the_hand_values(self):
        g = FV.glance(self.res, self.pv, "en")
        self.assertEqual(set(g), {"BASELINE", "EQ-1", "DB-1"})
        for cid in g:
            self.assertEqual(set(g[cid]), set(FV.GLANCE_FIELDS))
        eq, db = g["EQ-1"], g["DB-1"]
        self.assertEqual(eq["cash_received"], "38 net (40 gross − 2 fees) on 2027-03-01")
        self.assertEqual((eq["cost"], eq["debt_added"]), ("fees 2", "0"))
        self.assertIn("lowest headroom 8 (baseline −30; change 38)", eq["runway"])
        self.assertEqual(eq["first_risk"], "no listed payment unmet in the horizon")
        self.assertEqual(eq["dilution"], "20 new shares = 16.67 % of the count after")
        self.assertEqual((db["cost"], db["debt_added"], db["interest"]), ("fees 2 + interest 4 = 6", "+40 principal", "4"))
        self.assertEqual(db["first_risk"], "2028-03-01: 44 due, 36 short")
        self.assertIn("change −6", db["runway"])
        self.assertIn("cash only from 2027-03-01", db["feasibility"])
        self.assertEqual(g["BASELINE"]["first_risk"], "2027-03-31: 50 due, 30 short")

    def test_redemption_and_conversion_and_unknown_terms(self):
        cal = F.fixture_calendar("F3"); a = [F.fixture_alternative("F3-RD"), F.fixture_alternative("F3-CV")]
        g = FV.glance(F.compare(cal, a, question="q"), FV.previews_for(a), "en")
        self.assertEqual((g["RD-1"]["cash_received"], g["RD-1"]["debt_added"], g["RD-1"]["interest"]), ("none: pays 32 in cash", "−30 principal retired", "2"))
        self.assertEqual(g["CV-1-CONV"]["cost"], "principal paid in shares (see dilution); cash interest 2")
        self.assertEqual(g["CV-1-CONV"]["dilution"], "10 new shares = 9.09 % of the count after")
        # an unknown floating reference: interest unknown, never 0
        fl = F.fixture_alternative("F2-DB"); fl["terms"] = dict(fl["terms"], coupon_basis=T("FLOATING"), spread_percent=T("2"), accrual_start=T("2027-03-01"), first_payment=T("2027-09-01"), payment_days=T([[3, 1], [9, 1]]))
        fl["terms"].pop("cash_interest_events")
        g2 = FV.glance(F.compare(F.fixture_calendar("F2"), [fl], question="q"), FV.previews_for([fl]), "en")
        self.assertEqual(g2["DB-1"]["interest"], "unknown (coupon amounts unknown)")
        self.assertEqual(g2["DB-1"]["cost"], "fees 2 + interest unknown")

    def test_dc06e_conversion_without_a_fractional_rule_shows_no_dilution_figure(self):
        cv = F.fixture_alternative("F3-CV"); cv["money_unit"] = "USD"; cv["share_unit"] = "shares"
        cv["terms"] = dict(cv["terms"], original_principal=T("1000000"), conversion_price=T("3"), existing_shares=T("100000000"), fractional_share_policy=T("UNKNOWN"), cash_interest_due=T("0"))
        cal = F.fixture_calendar("F3"); cal = dict(cal, unit="USD", opening_shares="100000000", accounts=[dict(cal["accounts"][0], opening="25000000")])
        res = F.compare(cal, [cv], question="q")
        for lang in ("en", "fr"):
            g = FV.glance(res, FV.previews_for([cv]), lang)["CV-1-CONV"]
            self.assertTrue(g["dilution"].startswith("not determined" if lang == "en" else "non déterminé"), g["dilution"])
            h = _html.unescape(FV.glance_html(lang, res, FV.previews_for([cv])))
            for bad in ("333,333", "333 333", "333 333", "0.33 %", "99.67", "0,33"):
                self.assertNotIn(bad, h)

    def test_french_text_uses_typographic_spacing(self):
        g = FV.glance(self.res, self.pv, "fr")
        self.assertIn("frais 2 + intérêts 4 = 6", g["DB-1"]["cost"])
        self.assertIn(" ; ", g["EQ-1"]["feasibility"])
        self.assertIn("16,67 %", g["EQ-1"]["dilution"])


class ComparisonPage(unittest.TestCase):
    def test_live_and_saved_comparison_pages_show_the_nine_fields_en_fr(self):
        with tempfile.TemporaryDirectory() as td:
            o = PR.init(pathlib.Path(td) / "ws"); s = PR.seed_financing(o["root"]); d = K.Desk(o["desk"]); st = R.ResearchStore(d.root)
            pid = s["A"]["project"]; c_rec = st.get(s["A"]["calendars"][0])
            eq = F.save(d, {k: v for k, v in F.fixture_alternative("F2-EQ").items() if k != "id"}, project=pid)
            db = F.save(d, {k: v for k, v in F.fixture_alternative("F2-DB").items() if k != "id"}, project=pid)
            cmp_ = F.save_comparison(d, c_rec, [eq, db], question="q", project=pid, name="EQ vs DB")
            for q in ({"pid": [pid], "sc": [c_rec["id"]], "alts": [f'{eq["id"]},{db["id"]}']}, {"pid": [pid], "cmp": [cmp_["id"]]}):
                for lang, words in (("en", ("What each alternative changes", "Financing access is not guaranteed", "Debt added", "+40 principal")),
                                    ("fr", ("Ce que change chaque option", "L’accès au financement n’est pas garanti", "Dette ajoutée", "+40 de principal"))):
                    page = FV.v_compare(d, lang, q, "x")
                    h = _html.unescape((page[1] if isinstance(page, tuple) else page).decode("utf-8") if not isinstance(page, str) else page)
                    self.assertIn('data-glance-section="1"', h)
                    for w_ in words:
                        self.assertIn(w_, h)
                    self.assertEqual(h.count('data-glance="'), 9 * 3)
            self.assertEqual(F.replay_comparison(d, st.get(cmp_["id"]))["status"], "REPRODUCED")       # the saved comparison is unchanged


if __name__ == "__main__":
    unittest.main()


E0 = "ZE (FICTIONAL)"


def fplan_with_facilities():
    from v9.delta import fplan as FP
    dr = lambda i, f, d, g, fee, uses="ANY": {"id": i, "kind": "DRAW", "facility": f, "gross": g, "fee": {"amount": fee}, "date": f"2027-01-0{d}", "entity": E0, "permitted_uses": uses,  # noqa: E731
                                              "label": f"Draw {g}", "origin": "ASSUMPTION", "timing": "CONFIRMED"}
    return {"schema": FP.SCHEMA, "semantics": FP.SEMANTICS_V4, "fictional": True, "currency": "USD", "money_unit": "USD millions", "share_unit": "millions of shares", "share_class": "common", "entity": E0,
            "opening_shares": "100", "horizon_end": "2027-12-31", "label": "R03-45 ze facilities (fictional)", "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True},
            "operating_uses": {"included": [], "omitted": []}, "opening": {"as_of": "2027-01-01", "pools": [{"key": "ops", "label": "Ops", "amount": "10", "entity": E0, "permitted_uses": "ANY", "origin": "ASSUMPTION"}]},
            "obligations": [{"id": "P1", "date": "2027-01-08", "amount": "25", "use": "debt", "entity": E0, "label": "Payment", "origin": "ASSUMPTION"}], "receipts": [],
            "facilities": [{"id": "F", "kind": "NON_REVOLVING", "capacity": "30", "outstanding": "0", "label": "F (fictional)", "origin": "ASSUMPTION"},
                           {"id": "G", "kind": "REVOLVING", "capacity": "40", "limit": "50", "outstanding": "0", "reborrow_rule": {"basis": "ASSUMPTION", "text": "fictional"}, "label": "G (fictional)", "origin": "ASSUMPTION"}],
            "instruments": [], "actions": [dr("D1", "F", 2, "20", "1"), dr("D2", "F", 3, "5", "0", ["equipment"]), dr("G1", "G", 2, "10", "0"),
                                            {"id": "GR", "kind": "REPAY", "facility": "G", "amount": "10", "date": "2027-01-05", "entity": E0, "label": "Repay G", "origin": "ASSUMPTION", "use": "debt"}],
            "ordering": {"same_day": "RECEIPTS_FIRST", "basis": "ASSUMPTION"}}


class FacilityAmounts(unittest.TestCase):
    """Order §15: facility limit vs committed vs available vs drawn vs remaining vs proceeds vs usable net proceeds (ze/EXPECTED/EXPECTED_S15_FACILITY.json).
    Before (d0a28e7c) the plan page showed only remaining availability at start/end and the outstanding amount."""
    def test_seven_amounts_by_hand(self):
        from v9.delta import fplan as FP
        p = fplan_with_facilities(); res = FP.run(p); t = FP.facility_terms(p, res["scenarios"][0]["capacity"])
        f, g = t["F"], t["G"]
        self.assertEqual((f["limit"], f["committed"], f["available_start"], f["drawn"], f["remaining"], f["proceeds_gross"], f["fees"], f["usable_net"], f["usable_net_total"]),
                         (None, "CONFIRMED", "30", "25", "5", "25", "1", {"ANY": "19", "equipment": "5"}, "24"))
        self.assertEqual((g["limit"], g["available_start"], g["drawn"], g["remaining"], g["usable_net_total"]), ("50", "40", "10", "40", "10"))
        p2 = fplan_with_facilities(); p2["facilities"][0]["confirmed"] = False; p2["actions"] = [a for a in p2["actions"] if a["facility"] == "G"]
        self.assertEqual(FP.facility_terms(p2, FP.run(p2)["scenarios"][0]["capacity"])["F"]["committed"], "NOT_CONFIRMED")

    def test_plan_page_shows_the_amounts_en_fr(self):
        from v9.delta import fplan as FP, funding_view as FuV
        p = fplan_with_facilities(); res = FP.run(p)
        for lang, words in (("en", ("Facility amounts kept apart", "not stated (the plan records the remaining availability only)", "Usable net proceeds", "24 in total: ANY: 19; equipment: 5", "access is not guaranteed")),
                            ("fr", ("Montants de la facilité distingués", "Plafond de la facilité", "24 au total : ANY : 19 ; equipment : 5", "l’accès n’est pas garanti"))):
            h = _html.unescape(FuV.result_html(lang, res, p))
            self.assertIn('data-facility-terms="1"', h)
            for w_ in words:
                self.assertIn(w_, h)
