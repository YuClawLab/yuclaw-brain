"""R03-34: exact contracts for the scenario workspace (scenario/2), the dated timing ledger (dated-ledger/2) and the payment calendar
(payment-calendar/2) with their financing consumers.

Every expected amount below was stated BEFORE any R03-34 code ran, in evidence_r0334_20261203T024108Z/w05/W05_EXPECTED_BEFORE_RUN.json
(sha256 dec5659b..., written by make_expected_r0334.py with Python Fraction arithmetic, no yuclaw import). Recorded (legacy) records must replay
byte-identically (w05/GOLDEN_LEGACY_R03_33C_INSTALLED.json, produced by the installed R03-33C build). All data is FICTIONAL."""
import copy
import html as _html
import json
import pathlib
import re
import tempfile
import unittest
from decimal import Decimal as D
from fractions import Fraction as Q

from v9.delta import (desk as K, financing as FN, fplan as FP, paycal as PC, ppackage as PP, practice as PR, project_view2 as PV2, research as R, stress as S,
                      stress_view as SV, thesis as T, thesis_fixtures as TF, workspace as w)
from v9.delta.contracts import DeltaRefusal

U = lambda b: _html.unescape(b.decode() if isinstance(b, bytes) else b)  # noqa: E731
SCALES = {"USD millions": 1, "USD thousands": 1000, "USD units": 1000000}


def wcase(years=("2027",), shares="100", obligations=(), unit="USD millions; million shares", **extra):
    ys = list(years)
    c = {"schema": w.CASE_SCHEMA, "entity": "FICT", "label": "FICTIONAL R03-34", "as_of": "2026-12-31", "unit": unit, "version": 1, "periods": [{"key": y, "from": y} for y in ys], "window_years": ys, "window_choices": ys,
         "shares": {"observations": [], "baseline": {"value": shares, "what": "fictional"}}, "obligations": list(obligations), "interest": {"by_period": {y: {"reference": "0"} for y in ys}, "basis": "fixture"},
         "cash": {"reported": []}, "long_obligations": [], "limitations": []}
    c.update(extra); return c


def sched(amounts):
    return {"key": "D", "kind": "scheduled", "label": {"en": "debt", "fr": "dette"}, "opening_principal": "1000", "schedule": amounts, "basis": "fictional", "evidence": []}


class ScenarioExact(unittest.TestCase):
    """S1-S5 (scenario/2 = exact-2) and the recorded scenario/1 behaviour."""

    def test_S1_cent_in_three_scales_and_status_agrees_with_the_number(self):
        exp = {"60.00000001": ("-0.00000001", "0.00000001", "UNRESOLVED"), "60": ("0", "0", "NONE"), "59.99999999": ("0.00000001", "0", "NONE")}
        for unit, k in SCALES.items():
            for pr, (close, gap, res) in exp.items():
                c = wcase(obligations=[sched({"2027": str(D(pr) * k)})], unit=unit + {"USD millions": "; million shares", "USD thousands": "; thousand shares", "USD units": "; shares"}[unit])      # R03-36: a cash-only check; mismatched scales are now refused
                a = {"opening_usable_cash": str(10 * k), "operating_cash": {"2027": str(50 * k)}, "capex": {"2027": "0"}, "interest_override": {"2027": "0"}, "min_liquidity": "0"}
                r = w.contract_run(c, a, True)["waterfall"]["2027"]
                self.assertEqual((Q(r["closing_usable_cash"]), Q(r["funding_gap_vs_minimum"]), r["funding_gap_resolution"]), (Q(close) * k, Q(gap) * k, res), (unit, pr))     # harness fix: compare exact values, not str(Decimal)
                self.assertNotIn("E", r["closing_usable_cash"])
        c = wcase(obligations=[sched({"2027": "60.00000001"})]); a = {"opening_usable_cash": "10", "operating_cash": {"2027": "50"}, "capex": {"2027": "0"}, "interest_override": {"2027": "0"}, "min_liquidity": "0"}
        r1 = w.contract_run(c, a, False)["waterfall"]["2027"]
        self.assertEqual((r1["closing_usable_cash"], r1["funding_gap_vs_minimum"], r1["funding_gap_resolution"]), ("0", "0", "UNRESOLVED"))      # recorded scenario/1: number and status disagree (why scenario/2 exists)

    def test_S2_cent_carried(self):
        for a_, b_, c27, c28 in (("59.99999999", "40.00000001", "0.00000001", "0"), ("59.99999999", "40.00000002", "0.00000001", "-0.00000001"), ("60.00000001", "39.99999999", "-0.00000001", "0")):
            c = wcase(("2027", "2028"), obligations=[sched({"2027": a_, "2028": b_})])
            a = {"opening_usable_cash": "10", "operating_cash": {"2027": "50", "2028": "40"}, "capex": {"2027": "0", "2028": "0"}, "interest_override": {"2027": "0", "2028": "0"}}
            r = w.contract_run(c, a, True)
            self.assertEqual((r["waterfall"]["2027"]["closing_usable_cash"], r["waterfall"]["2028"]["closing_usable_cash"]), (c27, c28))

    def test_S3_per_share_fraction_and_hurdle_either_side(self):
        c = wcase(shares="3"); a = {"opening_usable_cash": "0", "operating_cash": {"2027": "1"}, "capex": {"2027": "0"}, "interest_override": {"2027": "0"}}
        for tg, hoc, gap in (("0.33333333", "0.99999999", "-0.00000001"), ("0.33333334", "1.00000002", "0.00000002")):
            r = w.contract_run(c, dict(a, target_per_share=tg), True)["waterfall"]["2027"]
            self.assertEqual((r["per_share"], r["hurdle_operating_cash"], r["hurdle_gap"]), ("1/3", hoc, gap))
        self.assertEqual(w.contract_run(c, a, False)["waterfall"]["2027"]["per_share"], "0.333333")

    def attribution_case(self):
        conv = {"key": "NOTE", "kind": "convertible", "label": {"en": "note", "fr": "note"}, "principal": "100.00000001", "conversion_rate_per_1000": "10", "put_date": "2027-06-30", "maturity": "2029-12-31", "basis": "f", "evidence": []}
        return wcase(("2027", "2028", "2029"), obligations=[conv], attribution={"put_issue": "NOTE", "capex_period": "2027", "capex_add": "0.00000001", "put_period": "2027", "later_period": "2028"})

    def test_S4_four_case_attribution_reconciles_exactly(self):
        c = self.attribution_case(); z = {y: "0" for y in ("2027", "2028", "2029")}
        a = {"opening_usable_cash": "0", "operating_cash": dict(z, **{"2027": "200"}), "capex": dict(z, **{"2027": "10.00000001"}), "interest_override": z}
        with w.exact_full():
            f = w.four_cases(c, a)
        row = next(r for r in f["rows"] if r["metric"] == "waterfall.2027.cash_after_obligations")
        self.assertEqual({k: row[k] for k in ("A", "B", "C", "D", "effect_put", "effect_capex", "combined", "interaction")},
                         {"A": "189.99999999", "B": "89.99999998", "C": "189.99999998", "D": "89.99999997", "effect_put": "-100.00000001", "effect_capex": "-0.00000001", "combined": "-100.00000002", "interaction": "0"})
        for n in "ABCD":                                                            # each column equals a direct exact run of its own inputs
            self.assertEqual(row[n], w.contract_run(c, f["assumptions"][n], True)["waterfall"]["2027"]["cash_after_obligations"])
        legacy = next(r for r in w.four_cases(c, a)["rows"] if r["metric"] == "waterfall.2027.cash_after_obligations")
        self.assertEqual((legacy["effect_capex"], legacy["effect_put"]), ("0", "-100"))

    def test_S5_sensitivity_cells_equal_direct_runs(self):
        c = self.attribution_case(); z = {y: "0" for y in ("2027", "2028", "2029")}
        a = {"opening_usable_cash": "0", "operating_cash": dict(z, **{"2027": "200"}), "capex": dict(z, **{"2027": "10"}), "interest_override": z}
        with w.exact_full():
            g = w.sensitivity(c, a, ("operating_cash.2027", ["200", "199.99999999"]), ("capex.2027", ["10", "10.00000001"]), "waterfall.2027.cash_after_obligations")
        self.assertEqual(g["grid"], [["190", "189.99999999"], ["189.99999999", "189.99999998"]])


class ScenarioStoreContract(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.st = w.ScenarioStore(pathlib.Path(self.t.name) / "s")
        self.c = wcase(obligations=[sched({"2027": "60.00000001"})]); self.a = {"opening_usable_cash": "10", "operating_cash": {"2027": "50"}, "capex": {"2027": "0"}, "interest_override": {"2027": "0"}}

    def tearDown(self):
        self.t.cleanup()

    def test_new_is_exact_legacy_replays_migration_is_a_new_version_and_a_repeat_writes_nothing(self):
        new = self.st.save(self.c, "new one", self.a); self.assertEqual((new["schema"], new["precision"], new["units"]["money_unit"]), (w.SCENARIO_SCHEMA_EXACT, w.PRECISION_FULL, "USD millions"))
        self.assertEqual(self.st.reopen(self.c, new["scenario_id"])["result"]["waterfall"]["2027"]["closing_usable_cash"], "-0.00000001")
        leg = self.st.save(self.c, "legacy one", self.a, contract="legacy"); self.assertEqual(leg["schema"], w.SCENARIO_SCHEMA)
        ro = self.st.reopen(self.c, leg["scenario_id"]); self.assertEqual((ro["status"], ro["result"]["waterfall"]["2027"]["closing_usable_cash"]), ("REPRODUCED", "0"))
        v_same = self.st.save(self.c, "legacy one", self.a, scenario_id=leg["scenario_id"]); self.assertEqual(v_same["version"], 1)           # unchanged legacy re-save: no new version
        mig = self.st.save(self.c, "legacy one", self.a, scenario_id=leg["scenario_id"], contract="exact")
        self.assertEqual((mig["version"], mig["schema"], mig["migration"]["from_version"]), (2, w.SCENARIO_SCHEMA_EXACT, 1))
        again = self.st.save(self.c, "legacy one", self.a, scenario_id=leg["scenario_id"], contract="exact"); self.assertEqual((again["version"], again["digest"]), (2, mig["digest"]))
        self.assertEqual(self.st.get(leg["scenario_id"], 1)["digest"], leg["digest"]); self.assertEqual(self.st.reopen(self.c, leg["scenario_id"], 1)["status"], "REPRODUCED")
        self.assertEqual(self.st.reopen(self.c, leg["scenario_id"], 2)["result"]["waterfall"]["2027"]["closing_usable_cash"], "-0.00000001")

    def test_an_older_reader_never_finds_a_scenario2_record(self):
        new = self.st.save(self.c, "new one", self.a); leg = self.st.save(self.c, "legacy one", self.a, contract="legacy")
        old_view = self.st._records(self.st.path)                                    # what a build without scenario/2 reads (scenarios.jsonl only)
        self.assertEqual([r["scenario_id"] for r in old_view], [leg["scenario_id"]]); self.assertNotIn(new["scenario_id"], {r["scenario_id"] for r in old_view})


class LedgerExact(unittest.TestCase):
    def lg(self, schema, opening, events, order="RECEIPTS_BEFORE_PAYMENTS"):
        return {"schema": schema, "label": "FICTIONAL", "unit": "USD millions", "same_day_order": order, "financing_policy": "NO_NEW_FINANCING_INFLOWS", "floor": "0",
                "opening": {"value": opening, "date": "2027-01-01"}, "events": [dict(e, origin="ASSUMPTION") for e in events]}

    P = staticmethod(lambda i, d, a: {"id": i, "kind": "payment", "date": d, "amount": a})
    R_ = staticmethod(lambda i, d, a: {"id": i, "kind": "receipt", "date": d, "amount": a})

    def test_L1_cent_three_scales(self):
        for unit, k in SCALES.items():
            for op, pay, st, at in (("1", "1.00000001", "FAILS", "-0.00000001"), ("1", "1", "HOLDS", "0"), ("1.00000001", "1", "HOLDS", "0.00000001")):
                r = S.ledger(self.lg(S.LEDGER_SCHEMA_EXACT, str(D(op) * k), [self.P("P", "2027-01-02", str(D(pay) * k))]))
                self.assertEqual((r["status"], Q(r["rows"][0]["at_payment"]), r["precision"]), (st, Q(at) * k, w.PRECISION_EXACT), (unit, op, pay))
        r1 = S.ledger(self.lg(S.LEDGER_SCHEMA, "1", [self.P("P", "2027-01-02", "1.00000001")])); self.assertEqual((r1["status"], r1["first_deficit"]["shortfall"]), ("FAILS", "0"))

    def test_L2_L3_L4_carried_cent_late_receipt_and_stated_same_day_order(self):
        r = S.ledger(self.lg(S.LEDGER_SCHEMA_EXACT, "10", [self.P("A", "2027-01-02", "9.99999999"), self.P("B", "2027-02-01", "0.00000002")]))
        self.assertEqual((r["rows"][0]["resources_after"], r["first_deficit"]), ("0.00000001", {"date": "2027-02-01", "resources": "-0.00000001", "shortfall": "0.00000001"}))
        r = S.ledger(self.lg(S.LEDGER_SCHEMA_EXACT, "1", [self.P("A", "2027-01-02", "1.00000001"), self.R_("R", "2027-01-03", "0.00000001")]))
        self.assertEqual((r["status"], r["first_deficit"]["date"], r["first_deficit"]["shortfall"], r["terminal"]["resources"]), ("FAILS", "2027-01-02", "0.00000001", "0"))
        for o, st, at in (("RECEIPTS_BEFORE_PAYMENTS", "HOLDS", "0"), ("PAYMENTS_BEFORE_RECEIPTS", "FAILS", "-0.00000001")):
            r = S.ledger(self.lg(S.LEDGER_SCHEMA_EXACT, "1", [self.R_("R", "2027-01-02", "0.00000001"), self.P("A", "2027-01-02", "1.00000001")], o))
            self.assertEqual((r["status"], r["rows"][0]["at_payment"], r["same_day_order"]), (st, at, o))

    def test_L5_L6_levers_and_reconciliation_beyond_six_decimals(self):
        b = {"origin": "ASSUMPTION", "note": "fictional"}
        L3 = self.lg(S.LEDGER_SCHEMA_EXACT, "1", [self.P("A", "2027-01-02", "1.00000001"), self.R_("R", "2027-01-03", "0.00000001")])
        rv = S.ledger_recovery(L3, [{"id": "adv", "kind": "ADVANCE_RECEIPT", "label": "adv", "event": "R", "amount": "0.00000001", "to_date": "2027-01-01", "binding": b}])
        self.assertEqual([(x["status"], x["min_margin"], x["terminal_margin"]) for x in rv["rows"]], [("RESTORES_IN_THIS_CASE", "0", "0")])
        L2 = self.lg(S.LEDGER_SCHEMA_EXACT, "10", [self.P("A", "2027-01-02", "9.99999999"), self.P("B", "2027-02-01", "0.00000002")])
        lev = [{"id": "oc", "kind": "ADDITIONAL_OPERATING_CASH", "label": "oc", "amount": "0.000000015", "date": "2027-01-15", "binding": b}]
        rs = S.ledger_recovery_sets(L2, lev); by = {tuple(x["levers"]): x for x in rs["results"]}
        self.assertEqual((by[()]["status"], by[("oc",)]["status"]), ("FAILS", "HOLDS"))
        self.assertEqual(S.replay_ledger_combination(L2, lev, by[("oc",)]["witness"])["status"], "REPRODUCED")
        legacy = S.ledger_recovery_sets(dict(L2, schema=S.LEDGER_SCHEMA), lev); self.assertTrue(all(x["status"] == "REFUSED" for x in legacy["results"]))       # recorded: false reconciliation refusal

    def test_migration_preview_and_whole_number_fixtures_unchanged(self):
        m = S.migrate_ledger(SV.exact_cent_ledger(S.LEDGER_SCHEMA))
        self.assertEqual((m["before"]["first_deficit"]["shortfall"], m["after"]["first_deficit"]["shortfall"], m["ledger"]["schema"]), ("0", "0.00000001", S.LEDGER_SCHEMA_EXACT))
        for lg in (TF.timing_ledger(), TF.r0310_timing_ledger()):                     # whole-number fixtures give the same answers under both contracts
            a, b = S.ledger(lg), S.ledger(dict(lg, schema=S.LEDGER_SCHEMA_EXACT))
            self.assertEqual({k: a[k] for k in ("first_deficit", "min_at_payment", "terminal", "status")}, {k: b[k] for k in ("first_deficit", "min_at_payment", "terminal", "status")})
        with self.assertRaises(DeltaRefusal):
            S.migrate_ledger(SV.exact_cent_ledger())

    def test_stress_page_shows_the_exact_ledger_en_fr(self):
        for lang in ("en", "fr"):
            h = U(SV.v_fixture(None, lang, {}))
            self.assertIn('data-ledger-contract="yuclaw.dated-ledger/2#result"', h); self.assertIn('data-ledger-first="2027-02-01:0.00000001"', h); self.assertIn('data-ledger-recorded="FAILS:0"', h)


def cal(schema, unit, accounts, items):
    return {"schema": schema, "label": "FICTIONAL", "fictional": True, "currency": "USD", "unit": unit, "accounts": accounts, "items": items}


ACC = lambda o: [{"key": "ops", "label": "ops", "opening": o, "allowed_uses": ["debt"], "restriction_basis": "IMPLEMENTATION_LIMIT"}]  # noqa: E731
PAY = lambda i, d, a: {"id": i, "kind": "payment", "date": d, "amount": a, "use": "debt", "account": "ops", "label": i, "status": "ASSUMED"}  # noqa: E731


class CalendarExact(unittest.TestCase):
    def test_P1_cent_three_scales_and_the_recorded_defect(self):
        for unit, k in SCALES.items():
            for op, pay, st, sh in (("1", "1.00000001", "FAILS", "0.00000001"), ("1", "1", "HOLDS", None), ("1.00000001", "1", "HOLDS", None)):
                r = PC.run(cal(PC.SCHEMA_EXACT, unit, ACC(str(D(op) * k)), [PAY("P", "2027-01-02", str(D(pay) * k))]))
                got = (r["worst"]["first_failure"] or {}).get("shortfall")
                self.assertEqual((r["status"], None if got is None else Q(got), r["precision"]), (st, None if sh is None else Q(sh) * k, w.PRECISION_EXACT), (unit, op, pay))
        r1 = PC.run(cal(PC.SCHEMA, "USD millions", ACC("1"), [PAY("P", "2027-01-02", "1.00000001")]))
        self.assertEqual((r1["status"], r1["result"]["status"]), ("HOLDS", "FAILS"))        # recorded payment-calendar/1: status read from rounded strings (the defect /2 removes)

    def test_P2_P3_P4_partial_restricted_and_unknown_order(self):
        r = PC.run(cal(PC.SCHEMA_EXACT, "USD millions", ACC("1"), [PAY("A", "2027-01-02", "0.5"), PAY("B", "2027-01-03", "0.50000001")]))
        self.assertEqual((r["status"], r["worst"]["first_failure"]["id"], r["worst"]["first_failure"]["shortfall"]), ("FAILS", "B", "0.00000001"))
        acc2 = ACC("1") + [{"key": "res", "label": "restricted", "opening": "5", "allowed_uses": ["project"], "restriction_basis": "CONTRACT", "ref": "fictional"}]
        r = PC.run(cal(PC.SCHEMA_EXACT, "USD millions", acc2, [PAY("P", "2027-01-02", "1.00000001")]))
        self.assertEqual((r["worst"]["first_failure"]["shortfall"], r["worst"]["end_total"]), ("0.00000001", "5"))
        rec = {"id": "R", "kind": "receipt", "date": "2027-01-02", "amount": "0.00000001", "account": "ops", "label": "R", "status": "ASSUMED"}
        r = PC.run(cal(PC.SCHEMA_EXACT, "USD millions", ACC("1"), [rec, PAY("P", "2027-01-02", "1.00000001")]))
        self.assertEqual((r["status"], r["by_order"]["RECEIPTS_FIRST"]["holds"], r["by_order"]["PAYMENTS_FIRST"]["first_failure"]["shortfall"]), ("DEPENDS_ON_SAME_DAY_ORDER", True, "0.00000001"))

    def test_P5_non_terminating_coupon_abstains_under_the_exact_calendar(self):
        debt = {"schema": FN.SCHEMA, "id": "D", "kind": "DEBT", "label": "coupon 5% 30/360", "money_unit": "USD millions",
                "terms": {"amount": "1000", "fees": "0", "availability_date": "2027-01-01", "borrower": "X", "receiving_account": "ops", "maturity": "2028-01-01", "coupon_basis": "FIXED_RATE",
                          "rate_percent": "5", "accrual_start": "2027-01-01", "first_payment": "2027-02-01", "payment_days": [[2, 1]], "paying_use": "debt"}}      # harness fix: [month, day] -> 1 Feb (30 days 30/360)
        self.assertEqual(Q(1000) * Q(5, 100) * Q(30, 360), Q(25, 6))
        base = cal(PC.SCHEMA, "USD millions", ACC("10"), [PAY("P", "2027-03-01", "1")])
        FN.run(base, [debt])                                                         # recorded calendar: runs (legacy behaviour)
        with self.assertRaises(DeltaRefusal) as cm:
            FN.run(dict(base, schema=PC.SCHEMA_EXACT), [debt])
        self.assertEqual(cm.exception.code, "CALC_PRECISION")

    def test_financing_compare_on_an_exact_calendar_is_exact(self):
        c2 = dict(FN.fixture_calendar("F2"), schema=PC.SCHEMA_EXACT)
        out = FN.compare(c2, [FN.fixture_alternative("F2-EQ"), FN.fixture_alternative("F2-DB")], question="exact")
        self.assertEqual([col.get("status") for col in out["columns"]], ["FAILS", "HOLDS", "FAILS"])

    def test_calendar_routes_migration_idempotent_new_calendar_and_package_declaration(self):
        with tempfile.TemporaryDirectory() as t:
            o = PR.init(pathlib.Path(t) / "w"); seeds = PR.seed_financing(o["root"]); d = K.Desk(o["desk"]); st = R.ResearchStore(d.root)
            pid = seeds["A"]["project"]; sc = seeds["A"]["calendars"][0]
            for lang in ("en", "fr"):
                h = U(PV2.v_calendar(d, lang, {"pid": [pid], "sc": [sc]}, "c"))
                self.assertIn('data-calendar-contract="yuclaw.payment-calendar/1"', h); self.assertIn("data-calendar-migration=", h)
                sec = h[h.index("data-calendar-migration"):]; self.assertLess(sec.index('class="tw"'), sec.index("<table"))      # 375 px: the table scrolls in its region
            PV2.post(d, "/project/calendar/save", {"csrf": "c", "pid": pid, "sc": sc, "rev": "1", "latest": "1", "mode": "exact"}, {}, "en", "c")   # R03-39 IR-04: the page form carries 'latest'
            PV2.post(d, "/project/calendar/save", {"csrf": "c", "pid": pid, "sc": sc, "rev": "1", "latest": "1", "mode": "exact"}, {}, "en", "c")        # a repeat writes nothing
            self.assertEqual([(x["revision"], x["body"]["schema"]) for x in st.history(sc)], [(1, PC.SCHEMA), (2, PC.SCHEMA_EXACT)])
            h = U(PV2.v_calendar(d, "en", {"pid": [pid], "sc": [sc], "rev": ["2"]}, "c")); self.assertIn('data-calendar-contract="yuclaw.payment-calendar/2"', h)
            PV2.post(d, "/project/calendar/new", {"csrf": "c", "pid": pid, "label": "New calendar", "currency": "USD", "unit": "USD millions", "opening": "1"}, {}, "en", "c")
            self.assertEqual([x["body"]["schema"] for x in st.current("SCHEDULE") if x["name"] == "New calendar"], [PC.SCHEMA_EXACT])
            from v9.delta import rproject as P_
            data = PP.export3(d, P_.get(d, pid)); man = PP.open_package3(data)[0] if hasattr(PP, "open_package3") else None
            import io, zipfile
            m = json.loads(zipfile.ZipFile(io.BytesIO(data)).read("MANIFEST.json"))
            self.assertIn(PC.SCHEMA_EXACT, m["required_semantics"]); _ = man
            old = PP.SEMANTICS_IMPLEMENTED
            try:
                PP.SEMANTICS_IMPLEMENTED = tuple(x for x in old if x != PC.SCHEMA_EXACT)
                v = PP.verify3(data)
            finally:
                PP.SEMANTICS_IMPLEMENTED = old
            self.assertEqual((v["integrity"]["state"], v["integrity"]["code"]), ("REFUSED", "PACKAGE_SCHEMA_UNSUPPORTED"))

    def test_existing_exact_path_calendar_to_funding_plan(self):
        """W03: the existing exact consumer (fplan.migrate_legacy -> semantics/4) is reused, not duplicated."""
        c1 = cal(PC.SCHEMA, "USD millions", ACC("1"), [PAY("P", "2027-01-02", "1.00000001")]); c1.update(entity="ZZ Exact Co", opening_shares="1000", horizon_end="2027-02-28", opening_as_of="2027-01-01")
        plan = FP.migrate_legacy(c1, [])["plan"] if isinstance(FP.migrate_legacy(c1, []), dict) and "plan" in FP.migrate_legacy(c1, []) else FP.migrate_legacy(c1, [])
        self.assertEqual(plan["semantics"], FP.SEMANTICS_V4)
        r = FP.run(plan); ob = r["scenarios"][0]["outcomes"]["obligations"][0]
        self.assertEqual((ob["state"], ob["unpaid"], r["precision"]), ("SHORT_WHEN_DUE", "0.00000001", w.PRECISION_EXACT))


class ConnectedAndRegression(unittest.TestCase):
    def test_X_scenario_and_thesis_agree_and_dated_timing_differs_for_a_stated_reason(self):
        c = wcase(obligations=[sched({"2027": "60.00000001"})], accounts=[{"key": "operations", "kind": "unrestricted", "label": {"en": "ops", "fr": "ops"}, "uses": {"en": "x", "fr": "x"}, "opening": {"value": "0", "date": "2026-12-31"}}])
        a = {"opening_usable_cash": "10", "operating_cash": {"2027": "50"}, "capex": {"2027": "0"}, "interest_override": {"2027": "0"}}
        sc = w.contract_run(c, a, True)["waterfall"]["2027"]["closing_usable_cash"]
        spec = {"schema": T.SPEC_SCHEMA_FULL, "template": "funds_cover", "entity": "FICT", "currency": "USD", "unit": "USD millions", "case": {"entity": "FICT", "version": 1, "digest": w.digest(c)}, "from": "2027", "through": "2027",
                "operator": ">=", "threshold": "0", "financing_policy": "NO_NEW_FINANCING_INFLOWS", "base": a, "origins": [{"path": k, "origin": "ASSUMPTION", "note": "f"} for k in a], "domain": {"axes": []}, "alternatives": [], "unknowns": [], "version": 1}
        spec["spec_digest"] = T.spec_digest(spec); ev = T.evaluate(spec, c, T.engine_assumptions(spec))
        self.assertEqual((sc, ev["status"], ev["binding_margin"]), ("-0.00000001", "FAILS", "-0.00000001"))
        lg = lambda rd: {"schema": S.LEDGER_SCHEMA_EXACT, "label": "X", "unit": "USD millions", "same_day_order": "RECEIPTS_BEFORE_PAYMENTS", "financing_policy": "NO_NEW_FINANCING_INFLOWS", "floor": "0", "opening": {"value": "10", "date": "2027-01-01"},
                         "events": [{"id": "R", "kind": "receipt", "date": rd, "amount": "50", "origin": "ASSUMPTION"}, {"id": "P", "kind": "payment", "date": "2027-06-30", "amount": "60.00000001", "origin": "ASSUMPTION"}]}
        self.assertEqual(S.ledger(lg("2027-03-31"))["first_deficit"]["shortfall"], "0.00000001")
        self.assertEqual(S.ledger(lg("2027-12-31"))["first_deficit"]["shortfall"], "50.00000001")

    def test_R0332_annual_defect_and_R0333_spec3_controls_unchanged(self):
        for sch, st, m in ((T.SPEC_SCHEMA, "HOLDS", "0"), (T.SPEC_SCHEMA_EXACT, "HOLDS", "0"), (T.SPEC_SCHEMA_FULL, "FAILS", "-0.00000001")):
            c = TF.fixture_case(); s = TF.fixture_spec(c, release="109.99999999"); s.update(schema=sch, domain={"axes": []}, alternatives=[], unknowns=[]); s.pop("spec_digest"); s["spec_digest"] = T.spec_digest(s)
            ev = T.evaluate(s, c, T.engine_assumptions(s)); self.assertEqual((ev["status"], ev["binding_margin"]), (st, m), sch)


if __name__ == "__main__":
    unittest.main()


# ---------------------------------------------------------------- /workspace through the real server (EN/FR), scenario/2 and a recorded scenario/1
import threading  # noqa: E402
import urllib.error  # noqa: E402
import urllib.parse  # noqa: E402
import urllib.request  # noqa: E402


class WorkspaceRoutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from test_v9_delta_desk import BRIEF, CIFR
        from v9.delta.store import DeltaStore
        from v9.delta.web import DeltaServer
        cls.tmp = tempfile.TemporaryDirectory(); d = pathlib.Path(cls.tmp.name); root = d / "desk"; (root / "c/files/TSTCO").mkdir(parents=True)
        (root / "c/case.json").write_text(json.dumps(CIFR)); (root / "c/brief.json").write_text(json.dumps(BRIEF))
        meta = {"schema": "yuclaw.delta.desk/1", "pools": {"neocloud": ["TSTCO"]}, "freshness_note": {"en": "f", "fr": "f"},
                "companies": {"TSTCO": {"name": "TestCo Inc.", "pool": "neocloud", "case": "c/case.json", "brief": "c/brief.json", "files_dir": "c/files/TSTCO", "files": [],
                                         "coverage": {"state": "BRIEF", "detail": {"en": "d", "fr": "d"}}, "freshness": {"label": {"en": "checked", "fr": "vérifié"}}, "latest_filing": None}}}
        (root / "DESK.json").write_text(json.dumps(meta)); DeltaStore(d / "ws", create=True); (d / "out").mkdir()
        cls.srv = DeltaServer(d / "ws", d / "out", port=0, desk_dir=root); cls.P = cls.srv.server_address[1]; cls.CASE = CIFR
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def get(self, p):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.P}{p}", timeout=30) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def post(self, p, data):
        req = urllib.request.Request(f"http://127.0.0.1:{self.P}{p}", data=urllib.parse.urlencode(data).encode(), method="POST")
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        try:
            r = urllib.request.build_opener(NoRedirect).open(req, timeout=30); return r.status, dict(r.headers)
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers)

    def test_new_scenario_page_is_exact_and_a_recorded_one_migrates_once_en_fr(self):
        for lang in ("en", "fr"):
            st, b = self.get(f"/workspace?company=TSTCO&lang={lang}"); h = U(b); self.assertEqual(st, 200); self.assertIn('data-contract="SCENARIO_EXACT"', h)
        a = {"operating_cash": {"2027": "900.00000001"}, "capex": {"2027": "700"}}
        rec = self.srv.desk.store.save(self.CASE, "Recorded one", a, contract="legacy")           # a scenario saved under the recorded rules
        for lang in ("en", "fr"):
            st, b = self.get(f"/workspace?company=TSTCO&sid={rec['scenario_id']}&lang={lang}"); h = U(b)
            self.assertIn('data-contract="SCENARIO_RECORDED"', h); self.assertIn("data-scenario-migration=", h)
            sec = h[h.index("data-scenario-migration"):]
            if "<table" in sec[:3000]:
                self.assertLess(sec.index('class="tw"'), sec.index("<table"))
        form = {"csrf": self.srv.csrf, "company": "TSTCO", "a": json.dumps(a, sort_keys=True), "sid": rec["scenario_id"], "name": "Recorded one", "contract": "exact", "mode": "version",
                "base": self.srv.desk.store.history(rec["scenario_id"])[-1]["digest"]}          # R03-39 (R0339-IR-08): the page's form carries the version it saw; a version save without it is refused
        self.assertEqual(self.post("/workspace/save?lang=en", form)[0], 303); self.assertEqual(self.post("/workspace/save?lang=en", form)[0], 303)       # repeat: no second version
        hist = self.srv.desk.store.history(rec["scenario_id"]); self.assertEqual([(r["version"], r["schema"]) for r in hist], [(1, w.SCENARIO_SCHEMA), (2, w.SCENARIO_SCHEMA_EXACT)])
        st, b = self.get(f"/workspace?company=TSTCO&sid={rec['scenario_id']}&lang=en"); self.assertIn('data-contract="SCENARIO_EXACT"', U(b))
        st, b = self.get(f"/workspace?company=TSTCO&sid={rec['scenario_id']}&v=1&lang=en"); self.assertIn('data-contract="SCENARIO_RECORDED"', U(b))
        st, x = self.get(f"/workspace/export?company=TSTCO&sid={rec['scenario_id']}&lang=en"); self.assertEqual(st, 200)
        from openpyxl import load_workbook
        import io
        vals = [str(c.value) for ws in load_workbook(io.BytesIO(x)).worksheets for row in ws.iter_rows() for c in row if c.value is not None]
        self.assertTrue(any("exact scenario (scenario/2)" in v for v in vals))
        st, p = self.get(f"/print?company=TSTCO&sid={rec['scenario_id']}&lang=fr"); self.assertEqual(st, 200)
