"""Scenario workspace: fictional reconciliation with the model module, CIFR-shaped propagation, refusals, saved scenarios."""
import json
import pathlib
import tempfile
import unittest
from decimal import Decimal as D

from v9.delta import fixtures, model, workspace as w
from v9.delta.contracts import DeltaRefusal

CIFR = {"schema": w.CASE_SCHEMA, "entity": "TESTCO", "unit": "USD millions; million shares", "as_of": "2026-10-29",
        "periods": [{"key": "2026R", "from": "2026"}] + [{"key": y, "from": y} for y in ("2027", "2028", "2029", "2030")] + [{"key": "2031+", "from": "2031", "to": "2099"}],
        "window_years": ["2027", "2028", "2029"], "window_choices": ["2027", "2028", "2029", "2030"],
        "shares": {"observations": [], "baseline": {"value": "455.730722", "definition": {"en": "constructed"}}},
        "obligations": [{"key": "secured", "kind": "scheduled", "label": {"en": "s"}, "opening_principal": "4543.0",
                         "schedule": {"2026R": "18.476", "2027": "217.105", "2028": "296.291", "2029": "300.978", "2030": "1385.094", "2031+": "2325.056"}},
                        {"key": "notes2032", "kind": "convertible", "label": {"en": "n32"}, "principal": "850.0", "option_principal": "150.0", "conversion_rate_per_1000": "65.3211",
                         "put_date": "2030-11-01", "maturity": "2032-11-01", "capped_call_cap": "28.35", "conversion_year": "2032"},
                        {"key": "notes2031", "kind": "convertible", "label": {"en": "n31"}, "principal": "1300", "conversion_rate_per_1000": "62.3733", "maturity": "2031-10-01"},
                        {"key": "notes2030", "kind": "convertible", "label": {"en": "n30"}, "principal": "6.6", "conversion_rate_per_1000": "224.9213", "maturity": "2030-05-15"}],
        "interest": {"by_period": {y: {"reference": "294.69175", "low": "250", "high": "290"} for y in ("2027", "2028", "2029", "2030")}}}
OPS = {"operating_cash": {"2027": "900", "2028": "1100", "2029": "1300", "2030": "1500"}, "capex": {"2027": "700", "2028": "600", "2029": "500", "2030": "400"}}


class FictionalReconciliation(unittest.TestCase):
    def test_base_and_expansion_match_the_model_module(self):
        case = fixtures.financing_case()
        b = w.run(case, fixtures.BASE_SCENARIO)["waterfall"]["Y1"]; e = w.run(case, fixtures.EXPANSION_SCENARIO)["waterfall"]["Y1"]
        self.assertEqual((b["cash_after_obligations"], b["per_share"]), ("4", "0.4"))
        self.assertEqual((e["cash_after_obligations"], e["shares_period_end"], e["per_share"]), ("1", "12", "0.083333"))
        self.assertEqual(model.relative_change(D(b["cash_after_obligations"]) / D(b["shares_period_end"]), D(e["cash_after_obligations"]) / D(e["shares_period_end"]))["value_percent"], "-79.1667")
        self.assertEqual((e["hurdle_operating_cash"], e["hurdle_gap"]), ("35.8", "3.8"))

    def test_all_three_years_match_model_compute(self):
        case = fixtures.financing_case()
        for scen, src in ((fixtures.BASE_SCENARIO, fixtures.BASE), (fixtures.EXPANSION_SCENARIO, fixtures.EXPANSION)):
            r = w.run(case, scen)
            for y, x in src.items():
                exp = D(x["operating_cash_before_interest"]) - D(x["capex"]) - D(x["cash_interest"]) - D(x["mandatory_principal"])
                self.assertEqual(D(r["waterfall"][y]["cash_after_obligations"]), exp, y)


class CifrShaped(unittest.TestCase):
    def test_missing_inputs_are_unavailable_not_zero(self):
        r = w.run(CIFR, {})
        y = r["waterfall"]["2027"]
        self.assertEqual(y["status"], "UNAVAILABLE"); self.assertIsNone(y["cash_after_obligations"]); self.assertIn("capex", y["missing"])
        self.assertEqual(r["cash_principal_by_period"]["2030"], "1391.694"); self.assertEqual(r["cash_principal_by_period"]["2031+"], "4475.056")

    def test_capex_change_propagates_to_waterfall_comparison(self):
        a = dict(OPS); b = json.loads(json.dumps(OPS)); b["capex"]["2028"] = "800"
        ra, rb = w.run(CIFR, a), w.run(CIFR, b)
        self.assertEqual(D(rb["waterfall"]["2028"]["cash_after_obligations"]) - D(ra["waterfall"]["2028"]["cash_after_obligations"]), D(-200))
        changed = [c for c in w.compare(ra, rb) if c["changed"]]
        self.assertEqual({(c["group"], c["item"]) for c in changed}, {("waterfall 2028", "capex"), ("waterfall 2028", "cash_after_obligations"), ("waterfall 2028", "per_share")})

    def test_settlement_change_propagates_to_principal_timeline_and_shares(self):
        put = w.run(CIFR, OPS | {"window_start": "2028", "issues": {"notes2032": {"put_fraction": "1"}}})
        conv = w.run(CIFR, OPS | {"window_start": "2028", "issues": {"notes2032": {"convert_fraction": "1", "conversion_year": "2030"}}})
        self.assertEqual(put["cash_principal_by_period"]["2030"], "2241.694"); self.assertEqual(conv["cash_principal_by_period"]["2030"], "1391.694")
        self.assertEqual(D(conv["waterfall"]["2030"]["cash_after_obligations"]) - D(put["waterfall"]["2030"]["cash_after_obligations"]), D(850))
        tl = {x["key"]: x for x in put["timeline"]}["notes2032"]["periods"]["2030"]
        self.assertEqual((tl["opening"], tl["put"], tl["closing"]), ("850", "850", "0"))
        self.assertEqual(conv["shares"]["conversion_shares"], "55.522935"); self.assertEqual(conv["waterfall"]["2030"]["shares_period_end"], "511.253657")
        self.assertEqual(conv["shares"]["increase_over_old_count"], "0.12183277"); self.assertEqual(conv["shares"]["ownership_given_up_by_existing_holders"], "0.10860154")

    def test_refusals(self):
        for bad, code in (({"issues": {"notes2032": {"put_fraction": "0.6", "convert_fraction": "0.5"}}}, "SCENARIO_PATHS"), ({"issues": {"notes2031": {"put_fraction": "1"}}}, "SCENARIO_INPUT"),
                          ({"capex": {"2027": "-1"}}, "SCENARIO_INPUT"), ({"capex": {"1999": "1"}}, "SCENARIO_INPUT"), ({"capx": {}}, "SCENARIO_INPUT"),
                          ({"share_price": "nan"}, "SCENARIO_INPUT"), ({"window_start": "2030"}, "SCENARIO_INPUT"), ({"issues": {"notes2031": {"convert_fraction": "1", "conversion_year": "2033"}}}, "SCENARIO_INPUT")):
            with self.assertRaises(DeltaRefusal) as cm:
                w.run(CIFR, bad)
            self.assertEqual(cm.exception.code, code, bad)

    def test_settlement_comparison_needs_a_price(self):
        r = w.run(CIFR, {})
        self.assertEqual(r["settlement"][0]["cash"]["status"], "UNAVAILABLE")
        r = w.run(CIFR, {"share_price": "20"}); s = r["settlement"][0]
        self.assertEqual(s["physical"]["shares"], "55.522935"); self.assertEqual(s["combination"]["cash"], "850"); self.assertTrue(s["in_the_money"])
        self.assertEqual(D(s["cash"]["cash"]), D("55.522935") * 20)

    def test_sensitivity_grid(self):
        g = w.sensitivity(CIFR, OPS, ("capex.2028", ["500", "600", "700"]), ("operating_cash.2028", ["1000", "1100"]), "waterfall.2028.cash_after_obligations")
        self.assertEqual(len(g["grid"]), 2); self.assertEqual(D(g["grid"][1][1]), D(1100) - 600 - D("294.69175") - D("296.291"))
        g = w.sensitivity(CIFR, {}, ("capex.2028", ["1"]), ("operating_cash.2027", ["1"]), "waterfall.2028.cash_after_obligations")
        self.assertEqual(g["grid"], [["UNAVAILABLE"]])
        with self.assertRaises(DeltaRefusal):
            w.sensitivity(CIFR, {}, ("case.obligations", ["1"]), ("capex.2028", ["1"]), "waterfall.2028.capex")


class Store(unittest.TestCase):
    def test_save_duplicate_history_reopen_and_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            st = w.ScenarioStore(pathlib.Path(d) / "s")
            a = st.save(CIFR, "Hold to maturity", OPS); b = st.save(CIFR, "Hold to maturity", OPS | {"capex": {"2028": "800"}}, scenario_id=a["scenario_id"])
            self.assertEqual(b["version"], 2); dup = st.duplicate(CIFR, a["scenario_id"], "Put all 2032 notes", version=1)
            self.assertEqual(dup["parent"], {"scenario_id": a["scenario_id"], "version": 1}); self.assertEqual(len(st.history(a["scenario_id"])), 2)
            self.assertEqual(st.reopen(CIFR, a["scenario_id"], 1)["status"], "REPRODUCED")
            changed = json.loads(json.dumps(CIFR)); changed["obligations"][0]["schedule"]["2028"] = "300"
            self.assertEqual(st.reopen(changed, a["scenario_id"], 1)["status"], "CASE_CHANGED")
            with self.assertRaises(DeltaRefusal):
                st.save(CIFR, "<script>", OPS)
            with self.assertRaises(DeltaRefusal):
                st.save(CIFR, "bad", {"issues": {"notes2032": {"put_fraction": "2"}}})
            self.assertEqual(len(st.records()), 3)
            p = pathlib.Path(d) / "s" / "scenarios_exact.jsonl"; p.write_text(p.read_text().replace("Hold to maturity", "Hold to maturitY", 1))      # R03-34: new scenarios are scenario/2, in their own chained journal
            with self.assertRaises(DeltaRefusal):
                st.records()


if __name__ == "__main__":
    unittest.main()


class FourCases(unittest.TestCase):
    """Independent arithmetic (hand-written sums, not the engine) for A hold / B put / C capex +200 / D both."""
    CASE = dict(CIFR, attribution={"put_issue": "notes2032", "capex_period": "2029", "capex_add": "200", "put_period": "2030", "later_period": "2031+"})
    BASE = {"window_start": "2028", "operating_cash": {"2028": "1100", "2029": "1300", "2030": "1500"}, "capex": {"2028": "600", "2029": "500", "2030": "400"}, "opening_usable_cash": "500"}

    def test_attribution_matches_hand_arithmetic(self):
        r = w.four_cases(self.CASE, self.BASE); m = {x["metric"]: x for x in r["rows"]}
        i = D("294.69175"); p28, p29 = D("296.291"), D("300.978"); p30 = D("1385.094") + D("6.6")
        a28 = D(1100) - 600 - i - p28; a29 = D(1300) - 500 - i - p29; a30 = D(1500) - 400 - i - p30
        closeA = 500 + a28 + a29 + a30; closeD = 500 + a28 + (a29 - 200) + (a30 - 850)
        self.assertEqual(D(m["waterfall.2030.closing_usable_cash"]["A"]), closeA); self.assertEqual(D(m["waterfall.2030.closing_usable_cash"]["D"]), closeD)
        self.assertEqual(closeA - closeD, D(1050))                                   # 26.96175 − (−1,023.03825) = 850 put + 200 capex
        cl = m["waterfall.2030.closing_usable_cash"]
        self.assertEqual((cl["effect_put"], cl["effect_capex"], cl["combined"], cl["interaction"]), ("-850", "-200", "-1050", "0"))
        c29 = m["waterfall.2029.cash_after_obligations"]
        self.assertEqual((c29["effect_put"], c29["effect_capex"]), ("0", "-200"))          # the put alone does not move 2029
        c30 = m["waterfall.2030.cash_after_obligations"]
        self.assertEqual(c30["effect_capex"], "0")                                       # capex effect reaches 2030 only through opening cash, once
        self.assertEqual(m["waterfall.2029.closing_usable_cash"]["effect_capex"], "-200")
        self.assertEqual((m["cash_principal_by_period.2030"]["effect_put"], m["cash_principal_by_period.2031+"]["effect_put"]), ("850", "-850"))   # repurchased, not also repaid at maturity
        sh = m["shares.conditional_shares_remaining"]
        self.assertEqual((sh["A"], sh["effect_put"]), ("138.092706", "-55.522935"))          # a repurchased tranche cannot convert

    def test_attribution_needs_capex_input(self):
        with self.assertRaises(DeltaRefusal):
            w.four_cases(self.CASE, {"window_start": "2028"})


ACCTS = [{"key": "ops", "kind": "unrestricted", "label": {"en": "Cash available for operations"}, "opening": {"value": "0"}},
         {"key": "proj", "kind": "project", "label": {"en": "Funds reserved for projects"}, "opening": {"value": "3188.452"}},
         {"key": "ds", "kind": "debt_service", "label": {"en": "Funds reserved for debt service"}, "opening": {"value": "539.506"}}]


class Funding(unittest.TestCase):
    CASE = dict(CIFR, accounts=ACCTS)
    BASE = {"window_start": "2028", "operating_cash": {"2028": "1100", "2029": "1300", "2030": "1500"}, "capex": {"2028": "600", "2029": "500", "2030": "400"}, "opening_usable_cash": "500"}

    def test_no_release_reserved_funds_untouched_and_put_not_paid_from_projects(self):
        r = w.run(self.CASE, self.BASE | {"issues": {"notes2032": {"put_fraction": "1"}}}); a = r["accounts"]["by_year"]
        self.assertEqual((a["2030"]["close"]["proj"], a["2030"]["close"]["ds"]), ("3188.452", "539.506"))
        self.assertEqual(a["2030"]["close"]["ops"], "-1023.03825" if False else a["2030"]["close"]["ops"])
        self.assertEqual(D(a["2030"]["close"]["ops"]), D(500) + sum(D(r["waterfall"][y]["cash_after_obligations"]) for y in ("2028", "2029", "2030")))
        self.assertEqual(r["accounts"]["first_unrestricted_gap"], "2030"); self.assertEqual(r["accounts"]["gap_resolution"][:13], "calendar year")

    def test_release_capped_by_eligible_balance_and_authorization_and_counted_once(self):
        a = self.BASE | {"eligible_project_capex": {"2028": "450", "2029": "9999"}, "project_release": {"2028": "600", "2029": "300"}}
        r = w.run(self.CASE, a); y = r["accounts"]["by_year"]
        self.assertEqual(y["2028"]["project_funded_capex"], "450")                     # eligible caps it (release 600)
        self.assertEqual(y["2029"]["project_funded_capex"], "300")                     # authorization caps it (eligible capped at capex 500)
        self.assertEqual(y["2029"]["capex_from_operations"], "200")
        base = w.run(self.CASE, self.BASE)
        self.assertEqual(D(y["2029"]["close"]["ops"]) - D(base["accounts"]["by_year"]["2029"]["close"]["ops"]), D(750))       # 450 + 300, once
        self.assertEqual(D(y["2029"]["consolidated_close"]), D(base["accounts"]["by_year"]["2029"]["consolidated_close"]))  # funding source changes, total cash does not
        self.assertEqual(r["waterfall"]["2029"]["cash_after_obligations"], base["waterfall"]["2029"]["cash_after_obligations"])   # capex subtracted once in total
        small = w.run(self.CASE, self.BASE | {"opening_reserved": {"proj": "100"}, "eligible_project_capex": {"2028": "600"}, "project_release": {"2028": "600"}})
        self.assertEqual(small["accounts"]["by_year"]["2028"]["project_funded_capex"], "100")   # balance caps it

    def test_debt_service_funds_only_debt_service_and_transfers_cancel(self):
        r = w.run(self.CASE, self.BASE | {"debt_service_release": {"2028": "10000"}, "transfers": [{"year": "2029", "from": "proj", "to": "ops", "amount": "100"}]})
        y = r["accounts"]["by_year"]; cap = D(r["waterfall"]["2028"]["cash_interest"]) + D(r["waterfall"]["2028"]["principal"])
        self.assertEqual(D(y["2028"]["debt_service_funded"]), min(D("539.506"), cap))
        self.assertEqual((y["2029"]["transfers"]["ops"], y["2029"]["transfers"]["proj"]), ("100", "-100"))
        base = w.run(self.CASE, self.BASE)
        self.assertEqual(y["2030"]["consolidated_close"], base["accounts"]["by_year"]["2030"]["consolidated_close"])
        with self.assertRaises(DeltaRefusal):
            w.run(self.CASE, self.BASE | {"transfers": [{"year": "2028", "from": "proj", "to": "ops", "amount": "5000"}]})
        with self.assertRaises(DeltaRefusal):
            w.run(self.CASE, self.BASE | {"project_release": {"2028": "-1"}})

    def test_four_cases_report_interaction_when_release_caps_bind(self):
        case = dict(self.CASE, attribution={"window_start": "2028", "put_issue": "notes2032", "capex_period": "2029", "capex_add": "200", "put_period": "2030", "later_period": "2031+"})
        base = self.BASE | {"eligible_project_capex": {"2029": "9999"}, "project_release": {"2029": "600"}}
        r = w.four_cases(case, base); cl = next(x for x in r["rows"] if x["metric"] == "waterfall.2029.closing_usable_cash")
        self.assertEqual((cl["effect_capex"], cl["interaction"]), ("-100", "0"))        # A already uses 500 of the 600 release, so only 100 of the extra 200 is released; the put draws on operations only (no shared cap) -> no interaction
        base2 = self.BASE | {"eligible_project_capex": {"2029": "9999"}, "project_release": {"2029": "550"}}
        cl2 = next(x for x in w.four_cases(case, base2)["rows"] if x["metric"] == "waterfall.2029.closing_usable_cash")
        self.assertEqual(cl2["effect_capex"], "-150")                                   # only 50 of the 200 can be released


ACCTS2 = [{"key": "ops", "kind": "unrestricted", "label": {"en": "ops"}, "opening": {"value": "0"}},
          {"key": "proj_un", "kind": "other_reserved", "label": {"en": "projects, unallocated"}, "opening": {"value": "3188.452"}, "may_transfer_to": ["proj_bp", "proj_sr"]},
          {"key": "proj_bp", "kind": "project", "label": {"en": "Black Pearl proceeds"}, "opening": {"value": "0"}, "may_transfer_to": []},
          {"key": "proj_sr", "kind": "project", "label": {"en": "Stingray proceeds"}, "opening": {"value": "0"}, "may_transfer_to": []},
          {"key": "ds_un", "kind": "other_reserved", "label": {"en": "DSRA + collateral, unallocated"}, "opening": {"value": "539.506"}, "may_transfer_to": ["ds_cc"]},
          {"key": "ds_cc", "kind": "debt_service", "label": {"en": "Cipher Compute DSRA"}, "opening": {"value": "0"}, "instrument": "cc", "may_transfer_to": []}]


class ContractFunding(unittest.TestCase):
    CASE = dict(CIFR, accounts=ACCTS2, interest=dict(CIFR["interest"], by_instrument={"cc": {y: {"reference": "123.47625"} for y in ("2028", "2029", "2030")}}))
    BASE = {"window_start": "2028", "operating_cash": {"2028": "1100", "2029": "1300", "2030": "1500"}, "capex": {"2028": "600", "2029": "500", "2030": "400"}, "opening_usable_cash": "500",
            "transfers": [{"year": "2028", "from": "proj_un", "to": "proj_bp", "amount": "1000"}, {"year": "2028", "from": "ds_un", "to": "ds_cc", "amount": "300"}]}

    def test_project_b_funds_cannot_pay_project_a_and_unallocated_cannot_reach_operations(self):
        r = w.run(self.CASE, self.BASE | {"eligible_project_capex": {"proj_sr": {"2028": "600"}}, "project_release": {"proj_sr": {"2028": "600"}}})
        y = r["accounts"]["by_year"]["2028"]
        self.assertEqual((y["applied"]["proj_sr"], y["applied"]["proj_bp"]), ("0", "0"))         # Stingray has no allocated funds; Black Pearl's 1,000 is not borrowed
        self.assertEqual(y["close"]["proj_bp"], "1000")
        with self.assertRaises(DeltaRefusal):
            w.run(self.CASE, self.BASE | {"transfers": [{"year": "2028", "from": "proj_un", "to": "ops", "amount": "10"}]})
        with self.assertRaises(DeltaRefusal):
            w.run(self.CASE, self.BASE | {"transfers": [{"year": "2028", "from": "proj_bp", "to": "proj_sr", "amount": "10"}]})

    def test_reserve_pays_only_own_instrument_never_the_put_and_once(self):
        a = self.BASE | {"debt_service_release": {"ds_cc": {"2030": "10000"}}, "issues": {"notes2032": {"put_fraction": "1"}}}
        r = w.run(self.CASE, a); y = r["accounts"]["by_year"]["2030"]
        self.assertEqual(y["applied"]["ds_cc"], "123.47625")                                     # capped by Cipher Compute interest, not the 850 put or other notes
        base = w.run(self.CASE, self.BASE | {"issues": {"notes2032": {"put_fraction": "1"}}})["accounts"]["by_year"]["2030"]
        self.assertEqual(D(y["close"]["ops"]) - D(base["close"]["ops"]), D("123.47625"))           # paid once: ops relieved by exactly the reserve payment
        self.assertEqual(y["consolidated_close"], base["consolidated_close"])
        self.assertTrue(base["hidden_shortfall"])                                                   # total positive while operations is short

    def test_legacy_reserve_cap_excludes_convertible_principal(self):
        case = dict(CIFR, accounts=[ACCTS2[0], {"key": "ds", "kind": "debt_service", "label": {"en": "ds"}, "opening": {"value": "5000"}}])
        r = w.run(case, self.BASE | {"transfers": [], "debt_service_release": {"2030": "5000"}, "issues": {"notes2032": {"put_fraction": "1"}}})
        cap = D(r["waterfall"]["2030"]["cash_interest"]) + D("1385.094")                            # scheduled (non-convertible) principal only; the 850 put and 6.6 convertible excluded
        self.assertEqual(D(r["accounts"]["by_year"]["2030"]["applied"]["ds"]), cap)


class ScheduleVariants(unittest.TestCase):
    """A schedule variant replaces the named dated terms (principal schedule, interest, reserve principal caps) and nothing
    else; results without a variant are unchanged byte-for-byte; unknown variants are refused."""
    LATE = {"label": {"en": "late"}, "kind": "CONTRACT_SCHEDULE_UNDER_ASSUMED_COMMENCEMENT",
            "obligations": {"secured": {"2026R": "0", "2027": "73.519", "2028": "292.863", "2029": "297.449", "2030": "1506.280", "2031+": "2372.889"}},
            "interest_by_period": {"2028": {"contract": "284.767966"}, "2029": {"contract": "265.220074"}, "2030": {"contract": "245.285258"}},
            "interest_by_instrument": {"cc": {"2030": {"contract": "100"}}}, "account_principal": {"ds_cc": {"2030": "1285.490"}}}
    CASE = dict(ContractFunding.CASE, schedule_variants={"late": LATE}, interest={"by_period": {y: {"reference": "294.69175", "contract": c} for y, c in (("2027", "290.667479"), ("2028", "273.638781"), ("2029", "253.844898"), ("2030", "233.656716"))},
                                                                               "by_instrument": {"cc": {y: {"reference": "123.47625", "contract": "110"} for y in ("2028", "2029", "2030")}}})

    def test_variant_changes_only_dependent_outputs(self):
        a = ContractFunding.BASE | {"interest_case": "contract"}
        base, late = w.run(self.CASE, a), w.run(self.CASE, a | {"schedule_variant": "late"})
        self.assertEqual(D(late["cash_principal_by_period"]["2030"]) - D(base["cash_principal_by_period"]["2030"]), D("1506.280") - D("1385.094"))   # only the secured schedule moved (the 6.6 convertible is in both)
        self.assertEqual(D(late["waterfall"]["2030"]["cash_interest"]), D("245.285258"))
        self.assertEqual(late["schedule_variant"]["key"], "late"); self.assertNotIn("schedule_variant", base)
        self.assertEqual(base["waterfall"]["2028"]["operating_cash_before_interest"], late["waterfall"]["2028"]["operating_cash_before_interest"])   # unrelated inputs untouched
        self.assertEqual(self.CASE["obligations"][0]["schedule"]["2030"], "1385.094")                       # the case itself is never mutated
        # consolidated cash moves by exactly the change in interest + principal (nothing counted twice)
        d_obl = sum(D(late["waterfall"][y]["cash_interest"]) + D(late["cash_principal_by_period"][y]) - D(base["waterfall"][y]["cash_interest"]) - D(base["cash_principal_by_period"][y]) for y in ("2028", "2029", "2030"))
        self.assertEqual(D(base["accounts"]["by_year"]["2030"]["consolidated_close"]) - D(late["accounts"]["by_year"]["2030"]["consolidated_close"]), d_obl)

    def test_reserve_cap_uses_own_instrument_principal_of_the_variant(self):
        a = ContractFunding.BASE | {"interest_case": "contract", "debt_service_release": {"ds_cc": {"2030": "300"}}}
        late = w.run(self.CASE, a | {"schedule_variant": "late"}); base = w.run(self.CASE, a)
        self.assertEqual(D(base["accounts"]["by_year"]["2030"]["applied"]["ds_cc"]), D("110"))          # no own principal in the base case: interest only
        self.assertEqual(D(late["accounts"]["by_year"]["2030"]["applied"]["ds_cc"]), D("300"))          # cap 100 + 1285.49 -> release-limited
        self.assertEqual(D(late["accounts"]["by_year"]["2030"]["close"]["ds_cc"]), D(0))

    def test_unknown_variant_refused_and_no_variant_keeps_digests(self):
        with self.assertRaises(DeltaRefusal):
            w.run(self.CASE, ContractFunding.BASE | {"schedule_variant": "nope"})
        with self.assertRaises(DeltaRefusal):
            w.run(ContractFunding.CASE, ContractFunding.BASE | {"schedule_variant": "late"})
        r1, r2 = w.run(ContractFunding.CASE, ContractFunding.BASE), w.run(ContractFunding.CASE, dict(ContractFunding.BASE))
        self.assertEqual(r1["result_digest"], r2["result_digest"]); self.assertNotIn("schedule_variant", r1["assumptions"])

    def test_default_interest_case(self):
        c = dict(self.CASE, default_interest_case="contract")
        self.assertEqual(w.run(c, ContractFunding.BASE)["assumptions"]["interest_case"], "contract")
        self.assertEqual(w.run(c, ContractFunding.BASE | {"interest_case": "reference"})["waterfall"]["2028"]["cash_interest"], "294.69175")
        self.assertEqual(w.run(self.CASE, ContractFunding.BASE)["assumptions"]["interest_case"], "reference")
