"""R03-33: the full exact contract (thesis spec/3, yuclaw.calc-precision/exact-2) through the connected thesis workflow.

Every expected value below was stated BEFORE the R03-33 engine existed, in evidence_r0333_20261203T010754Z/w03/W03_EXPECTED_BEFORE_RUN.json
(sha256 f455c14c..., written by make_expected_r0333.py with Python Fraction arithmetic on the stated economics, no yuclaw import). Nothing
here is rounded to match an engine. LEGACY_* digests were produced by the sealed R03-32C installed build (w01/GOLDEN_THESIS_LEGACY_R03_32C_INSTALLED.json):
recorded spec/1 and spec/2 results must stay byte-identical. All data is FICTIONAL."""
import copy
import html as _html
import io
import json
import pathlib
import tempfile
import unittest
import zipfile
from decimal import Decimal as D
from fractions import Fraction as Q

from v9.delta import (authoring as A, board as BO, bridge as BR, cashtrace as CT, desk as K, package as PK, practice as PR, question_view as QV, research_brief as RB,
                      stress as S, thesis as T, thesis_export as XP, thesis_fixtures as TF, thesis_view as TV, workspace as w)
from v9.delta.contracts import DeltaRefusal

U = lambda b: _html.unescape(b.decode() if isinstance(b, bytes) else b)  # noqa: E731
FULL, DATED, LEG = T.SPEC_SCHEMA_FULL, T.SPEC_SCHEMA_EXACT, T.SPEC_SCHEMA
# R03-32C installed (older build) digests of recorded legacy results — must not move
LEGACY_EVAL = {("2", "109.99999999"): ("HOLDS", "0", "98c14b72fb85f97cdd312221cab7de6ce67cd7be00bff3617e41ef7aafce5bf8")}


def respec(s, **kw):
    s = copy.deepcopy(s); s.update(kw); s.pop("spec_digest", None); s["spec_digest"] = T.spec_digest(s); return s


def codex_spec(R, schema):
    case = TF.fixture_case(two_periods=False); s = TF.fixture_spec(case, release=R)
    s = respec(s, schema=schema, domain={"axes": []}, alternatives=[], unknowns=[])
    T.validate(s, case); return s, case


def acct(key, kind, opening="0", **kw):
    return {"key": key, "kind": kind, "label": {"en": key, "fr": key}, "uses": {"en": "x", "fr": "x"}, "opening": {"value": opening, "date": "2026-12-31"}, **kw}


def mkcase(years=("2027",), unit="USD millions; million shares", accounts=None, obligations=(), interest=None, shares="100", **extra):
    ys = list(years)
    c = {"schema": w.CASE_SCHEMA, "entity": "FICT", "label": "FICTIONAL R03-33", "as_of": "2026-12-31", "unit": unit, "version": 1, "periods": [{"key": y, "from": y} for y in ys],
         "window_years": ys, "window_choices": ys, "shares": {"observations": [], "baseline": {"value": shares, "what": "fictional"}}, "obligations": list(obligations),
         "interest": interest or {"by_period": {y: {"reference": "0"} for y in ys}, "basis": "fixture"}, "cash": {"reported": []}, "long_obligations": [], "limitations": []}
    if accounts is not None:
        c["accounts"] = accounts
    c.update(extra); return c


def mkspec(c, base, schema=FULL, template="funds_cover", thr="0", **extra):
    ys = c["window_years"]
    s = {"schema": schema, "template": template, "entity": "FICT", "currency": "USD", "unit": c["unit"].split(";")[0].strip(), "case": {"entity": "FICT", "version": 1, "digest": w.digest(c)},
         "from": ys[0], "through": ys[-1], "operator": ">=", "threshold": thr, "financing_policy": "NO_NEW_FINANCING_INFLOWS", "base": base,
         "origins": [{"path": k, "origin": "ASSUMPTION", "note": "fictional"} for k in base], "domain": {"axes": [], "max_evaluations": 500}, "alternatives": [], "unknowns": [], "version": 1, "status": "DRAFT"}
    if template == "cash_per_share":
        s["share_basis"] = "scenario_period_end"
    s.update(extra); s["spec_digest"] = T.spec_digest(s); T.validate(s, c); return s


def ev_of(s, c):
    return T.evaluate(s, c, T.engine_assumptions(s))


def sched(key, amounts, **kw):
    return {"key": key, "kind": "scheduled", "label": {"en": key, "fr": key}, "opening_principal": "1000", "schedule": amounts, "basis": "fictional", "evidence": [], **kw}


class CodexAnnual01(unittest.TestCase):
    """E1: 120 + 100 − (180 − R) − 150 = R − 110 (USD millions)."""
    ROWS = (("109.99999999", "FAILS", "-0.00000001"), ("110", "HOLDS", "0"), ("110.00000001", "HOLDS", "0.00000001"))

    def test_direct_evaluation_full_exact(self):
        for R, st, m in self.ROWS:
            s, c = codex_spec(R, FULL); ev = ev_of(s, c)
            self.assertEqual((ev["status"], ev["binding_margin"], ev["binding_period"], ev["periods"][0]["value"], ev["precision"]), (st, m, "P1", m, w.PRECISION_FULL), R)

    def test_saved_question_reopen_and_run_thesis(self):
        for R, st, m in self.ROWS:
            with tempfile.TemporaryDirectory() as t:
                s, c = codex_spec(R, FULL); store = T.ThesisStore(pathlib.Path(t) / "q"); store.save_case(c); store.save(s, thesis_id="Q-ANNUAL-FICTIONAL")
                again = T.run_thesis(store.get("Q-ANNUAL-FICTIONAL", 1)["spec"], store.case(w.digest(c)))
                self.assertEqual((again["base"]["status"], again["base"]["binding_margin"], again["precision"], again["contract"]), (st, m, w.PRECISION_FULL, "FULL_EXACT"))
                ex = again["explanation"]; self.assertEqual(ex["cross_check"], "PASS"); self.assertEqual(ex["binding"]["margin"], m)
                if st == "FAILS":
                    self.assertIn("unmet funding requirement of 0.00000001", ex["binding"]["consequence"])

    def test_recorded_spec1_and_spec2_replay_their_historical_answer(self):
        for schema in (LEG, DATED):
            for R, _st, _m in self.ROWS:
                s, c = codex_spec(R, schema); ev = ev_of(s, c)
                self.assertEqual((ev["status"], ev["binding_margin"]), ("HOLDS", "0"))          # recorded behaviour (a disclosed limitation), never relabelled
                self.assertNotIn("precision", ev)
        s = respec(TF.fixture_spec(TF.fixture_case(), release="109.99999999"), schema=DATED); ev = ev_of(s, TF.fixture_case())
        self.assertEqual((ev["status"], ev["binding_margin"], ev["result_digest"]), LEGACY_EVAL[("2", "109.99999999")])

    def test_full_shadow_discloses_the_exact_conclusion_without_changing_the_record(self):
        s, c = codex_spec("109.99999999", DATED); ev = ev_of(s, c); before = json.dumps(T._public(ev), sort_keys=True)
        sh = T.full_shadow(s, c, ev)
        self.assertEqual((sh["differs"], sh["status"], sh["binding_margin"], sh["contract"]), (True, "FAILS", "-0.00000001", "DATED_ONLY_EXACT"))
        self.assertEqual(json.dumps(T._public(ev), sort_keys=True), before)
        s3, c3 = codex_spec("110", LEG); self.assertFalse(T.full_shadow(s3, c3, ev_of(s3, c3))["differs"])


class Scales(unittest.TestCase):
    """E2: the same economics in USD millions / thousands / units, threshold 5 (millions) scaled."""

    def scaled(self, k, unit, R, thr):
        c = TF.fixture_case(); c["unit"] = f"{unit}; million shares"
        c["obligations"][0]["opening_principal"] = str(D(150) * k); c["obligations"][0]["schedule"] = {"P1": str(D(150) * k)}; c["accounts"][1]["opening"]["value"] = str(D(200) * k)
        s = TF.fixture_spec(c, release=str(D(R) * k)); b = s["base"]
        b.update(opening_usable_cash=str(D(120) * k), operating_cash={"P1": str(D(100) * k)}, capex={"P1": str(D(180) * k)}, eligible_project_capex={"P1": str(D(180) * k)})
        s = respec(s, unit=unit, schema=FULL, threshold=str(D(thr) * k), domain={"axes": []}, alternatives=[], unknowns=[]); T.validate(s, c); return s, c

    def test_state_and_exact_amounts_in_three_scales(self):
        exp = {("USD millions", "-"): ("FAILS", "-0.00000001", "4.99999999"), ("USD millions", "0"): ("HOLDS", "0", "5"), ("USD millions", "+"): ("HOLDS", "0.00000001", "5.00000001"),
               ("USD thousands", "-"): ("FAILS", "-0.00001", "4999.99999"), ("USD thousands", "0"): ("HOLDS", "0", "5000"), ("USD thousands", "+"): ("HOLDS", "0.00001", "5000.00001"),
               ("USD units", "-"): ("FAILS", "-0.01", "4999999.99"), ("USD units", "0"): ("HOLDS", "0", "5000000"), ("USD units", "+"): ("HOLDS", "0.01", "5000000.01")}
        for unit, k in (("USD millions", 1), ("USD thousands", 1000), ("USD units", 1000000)):
            for tag, R in (("-", "114.99999999"), ("0", "115"), ("+", "115.00000001")):
                s, c = self.scaled(k, unit, R, "5"); ev = ev_of(s, c)
                self.assertEqual((ev["status"], ev["binding_margin"], ev["periods"][0]["value"]), exp[(unit, tag)], (unit, tag))

    def test_per_share_keeps_money_and_share_scales_typed_and_exact(self):
        for cu, cash, sh in (("USD millions; million shares", "1", "3"), ("USD thousands; million shares", "1000", "3"), ("USD units; shares", "1000000", "3000000")):
            c = mkcase(unit=cu, accounts=[acct("operations", "unrestricted")], shares=sh)
            base = {"opening_usable_cash": cash, "operating_cash": {"2027": "0"}, "capex": {"2027": "0"}, "interest_override": {"2027": "0"}}
            for thr, st, m in (("0.33333333", "HOLDS", "1/300000000"), ("0.333333334", "FAILS", "-1/1500000000")):
                ev = ev_of(mkspec(c, base, template="cash_per_share", thr=thr), c); r = ev["periods"][0]
                self.assertEqual((ev["status"], r["value"], r["margin"]), (st, "1/3", m), (cu, thr))

    def test_unstated_share_scale_abstains_under_full_exact(self):
        c = mkcase(unit="USD millions", accounts=[acct("operations", "unrestricted")], shares="3")
        ev = ev_of(mkspec(c, {"opening_usable_cash": "1", "operating_cash": {"2027": "0"}, "capex": {"2027": "0"}, "interest_override": {"2027": "0"}}, template="cash_per_share", thr="0"), c)
        self.assertEqual(ev["status"], "UNRESOLVED"); self.assertTrue(any("SHARE_SCALE_UNKNOWN" in m for m in ev["missing"]))


class CarriedCent(unittest.TestCase):
    """E3: opening 10; operating cash 50 / 40; principal a / b."""

    def test_a_cent_carries_and_a_deficit_cent_never_disappears(self):
        rows = (("59.99999999", "40.00000001", "HOLDS", None, "0", ("0.00000001", "0")), ("59.99999999", "40.00000002", "FAILS", "2028", "-0.00000001", ("0.00000001", "-0.00000001")),
                ("60.00000001", "39.99999999", "FAILS", "2027", "-0.00000001", ("-0.00000001", "0")))
        for a, b, st, ff, bm, closing in rows:
            for with_accounts in (True, False):
                c = mkcase(("2027", "2028"), accounts=[acct("operations", "unrestricted")] if with_accounts else None, obligations=[sched("debt", {"2027": a, "2028": b})])
                base = {"opening_usable_cash": "10", "operating_cash": {"2027": "50", "2028": "40"}, "capex": {"2027": "0", "2028": "0"}, "interest_override": {"2027": "0", "2028": "0"}}
                ev = ev_of(mkspec(c, base), c)
                self.assertEqual((ev["status"], ev["first_failure"], ev["binding_margin"], tuple(r["value"] for r in ev["periods"])), (st, ff, bm, closing), (a, b, with_accounts))
                legacy = ev_of(mkspec(c, base, schema=LEG), c); self.assertEqual(legacy["status"], "HOLDS")        # the recorded 6-decimal behaviour (a disclosed limitation)


class RestrictedPools(unittest.TestCase):
    Z = {"2027": "0"}

    def test_partial_project_release(self):
        c = mkcase(accounts=[acct("operations", "unrestricted"), acct("project", "project", "50")])
        ev = ev_of(mkspec(c, {"opening_usable_cash": "10", "operating_cash": self.Z, "capex": {"2027": "60.00000001"}, "eligible_project_capex": {"2027": "60.00000001"},
                              "project_release": {"2027": "49.99999999"}, "interest_override": self.Z}), c)
        acc = ev["_res"]["accounts"]["by_year"]["2027"]
        self.assertEqual((ev["status"], ev["binding_margin"], acc["applied"]["project"], acc["capex_from_operations"], acc["close"], acc["consolidated_close"]),
                         ("FAILS", "-0.00000002", "49.99999999", "10.00000002", {"operations": "-0.00000002", "project": "0.00000001"}, "-0.00000001"))

    def test_project_funds_pay_only_the_actual_capex(self):
        c = mkcase(accounts=[acct("operations", "unrestricted"), acct("project", "project", "100")])
        ev = ev_of(mkspec(c, {"opening_usable_cash": "1", "operating_cash": self.Z, "capex": {"2027": "59.9999996"}, "eligible_project_capex": {"2027": "60"}, "project_release": {"2027": "60"}, "interest_override": self.Z}), c)
        acc = ev["_res"]["accounts"]["by_year"]["2027"]
        self.assertEqual((acc["applied"]["project"], acc["close"]["project"], acc["capex_from_operations"], acc["close"]["operations"], ev["status"]), ("59.9999996", "40.0000004", "0", "1", "HOLDS"))

    def test_debt_service_pool_pays_only_its_balance(self):
        c = mkcase(accounts=[acct("operations", "unrestricted"), acct("dsra", "debt_service", "30", instrument="LOAN", principal_by_period={"2027": "30.00000001"})],
                   obligations=[sched("LOAN", {"2027": "30.00000001"})], interest={"by_period": {"2027": {"reference": "0"}}, "by_instrument": {"LOAN": {"2027": {"reference": "0"}}}, "basis": "f"})
        ev = ev_of(mkspec(c, {"opening_usable_cash": "0", "operating_cash": self.Z, "capex": self.Z, "debt_service_release": {"2027": "30.00000001"}, "interest_override": self.Z}), c)
        acc = ev["_res"]["accounts"]["by_year"]["2027"]
        self.assertEqual((ev["status"], acc["applied"]["dsra"], acc["close"]), ("FAILS", "30", {"operations": "-0.00000001", "dsra": "0"}))

    def test_transfers_move_exact_cents_and_never_overdraw(self):
        c = mkcase(accounts=[acct("operations", "unrestricted"), acct("reserve", "other_reserved", "0.00000001", may_transfer_to=["operations"])], obligations=[sched("D", {"2027": "0.00000001"})])
        b = {"opening_usable_cash": "0", "operating_cash": self.Z, "capex": self.Z, "interest_override": self.Z}
        self.assertEqual(ev_of(mkspec(c, dict(b, transfers=[{"year": "2027", "from": "reserve", "to": "operations", "amount": "0.00000001"}])), c)["status"], "HOLDS")
        ev = ev_of(mkspec(c, b), c); self.assertEqual((ev["status"], ev["binding_margin"]), ("FAILS", "-0.00000001"))
        with self.assertRaises(DeltaRefusal) as cm:
            ev_of(mkspec(c, dict(b, transfers=[{"year": "2027", "from": "reserve", "to": "operations", "amount": "0.00000002"}])), c)
        self.assertEqual(cm.exception.code, "SCENARIO_INPUT")

    def test_dated_release_timing_is_an_exact_rational(self):
        c = mkcase(accounts=[acct("operations", "unrestricted"), acct("project", "project", "60", may_transfer_to=["operations"])],
                   obligations=[{"key": "NOTE", "kind": "convertible", "label": {"en": "note", "fr": "note"}, "principal": "124.65753425", "conversion_rate_per_1000": "10", "maturity": "2027-03-31", "basis": "f", "evidence": []}],
                   release_conditions=[{"id": "C1", "account": "project", "kind": "REMAINDER_RELEASE", "clause": "fictional remainder release", "prerequisites": [], "effective": {"from": "2027-07-01"}}])
        base = {"opening_usable_cash": "100", "operating_cash": {"2027": "100"}, "capex": self.Z, "interest_override": self.Z, "transfers": [{"year": "2027", "from": "project", "to": "operations", "amount": "50"}]}
        ev = ev_of(mkspec(c, base), c); rt = ev["release_timing"][0]
        self.assertEqual((ev["status"], ev["first_failure"], rt["cash_at"], rt["fraction"], ev["periods"][0]["value"]), ("FAILS", "2027@2027-03-31", "-1/292000000", "18/73", "125.34246575"))
        self.assertEqual(Q(90, 365), Q(18, 73))
        legacy = ev_of(mkspec(c, base, schema=LEG), c); self.assertEqual((legacy["status"], legacy["release_timing"][0]["cash_at"]), ("HOLDS", "0"))
        ex = T.explain(mkspec(c, base), c, T.engine_assumptions(mkspec(c, base)))
        self.assertEqual((ex["binding"]["period"], ex["binding"]["kind"], ex["binding"]["margin"]), ("2027@2027-03-31", "release_timing", "-1/292000000"))


def dated_cp(frac, pay="100"):
    return {"id": "2028@2028-01-01", "period": "2028", "date": "2028-01-01", "label": {"en": "p", "fr": "p"}, "dated_payments": [{"amount": pay, "label": "PAY"}], "undated_principal": {"amount": "0"},
            "profiles": [{"name": "linear", "fractions": {"oc": frac, "cx": frac, "it": frac, "dist": frac}}], "receipts": [], "period_bounds": ["2028-01-01", "2028-12-31"]}


class DatedQuestionAnnualFeeder(unittest.TestCase):
    def feeder(self, oc27, pay="100", oc28="0"):
        c = mkcase(("2027", "2028"), accounts=[acct("operations", "unrestricted")], obligations=[sched("PAY", {"2028": pay})])
        return c, {"opening_usable_cash": "50", "operating_cash": {"2027": oc27, "2028": oc28}, "capex": {"2027": "0", "2028": "0"}, "interest_override": {"2027": "0", "2028": "0"}}

    def test_feeder_just_short_exact_and_above(self):
        for oc, st, dst, unpaid, cash in (("49.99999999", "FAILS", "SHORT_WHEN_DUE", "0.00000001", "-0.00000001"), ("50", "HOLDS", "PAID_WHEN_DUE", "0", "0"), ("50.00000001", "HOLDS", "PAID_WHEN_DUE", "0", "0.00000001")):
            c, b = self.feeder(oc)
            ev = ev_of(mkspec(c, b, checkpoints=[dated_cp("1/366")]), c); dc = ev["checkpoints"][0]["dated"]
            self.assertEqual((ev["status"], dc["state"], dc["unpaid_at_due"], dc["cash_at"], dc["precision"]), (st, dst, unpaid, cash, w.PRECISION_FULL), oc)
            d2 = ev_of(mkspec(c, b, schema=DATED, checkpoints=[dated_cp("0.002732")]), c)                         # dated-only exact: the feeder was read at 6 decimals
            self.assertEqual((d2["status"], d2["checkpoints"][0]["dated"]["state"]), ("HOLDS", "PAID_WHEN_DUE"))

    def test_rational_opening_runs_on_a_common_scale_and_divides_back_exactly(self):
        for pay, dst, cash, unpaid in (("100.27322404", "PAID_WHEN_DUE", "17/4575000000", "0"), ("100.27322405", "SHORT_WHEN_DUE", "-23/3660000000", "23/3660000000")):
            c, b = self.feeder("50", pay=pay, oc28="100")
            ev = ev_of(mkspec(c, b, checkpoints=[dated_cp("1/366", pay)]), c); dc = ev["checkpoints"][0]["dated"]
            self.assertEqual((dc["state"], dc["cash_at"], dc["unpaid_at_due"], dc["opening"], dc["due"], dc["scale"]["factor"]), (dst, cash, unpaid, "18350/183", pay, "183"), pay)
            self.assertEqual(Q(dc["opening"]), 100 + Q(100, 366))

    def test_scaled_plan_engine_is_linear_in_money(self):
        from v9.delta import fplan as F
        sp = mkspec(*self.feeder("50"), checkpoints=[dated_cp("1/366")])
        for k in (1, 7, 183):
            with w.exact_calc():
                r = F.run(T.dated_plan(sp, dated_cp("1/366"), D("100.5") * k, D("100.50000001") * k))
            o = r["scenarios"][0]["outcomes"]["obligations"][0]
            self.assertEqual((Q(o["paid"]) / k, Q(o["unpaid"]) / k), (Q("100.5"), Q("0.00000001")), k)


class BoundaryDecisions(unittest.TestCase):
    def test_search_witness_replay_and_minimal_sets(self):
        c = TF.fixture_case(); g = TF.fixture_spec(c, release="110")
        g["domain"]["axes"] = [dict(g["domain"]["axes"][0], values=["109.99999999", "110", "110.00000001"])]
        g["alternatives"] = [{"name": "fee_one_cent", "label": "fee", "changes": [{"op": "add", "paths": ["interest_override.P1"], "value": "0.00000001"}]},
                             {"name": "loss_zero", "label": "zero", "changes": [{"op": "add", "paths": ["operating_cash.P1"], "value": "0"}]}]
        g3 = respec(g, schema=FULL); sr = T.search(g3, c)
        self.assertEqual((sr["status"], sr["failing"], sr["passing"], sr["witness"]["worst"]["binding_margin"], sr["witness"]["worst"]["point"]), ("COUNTEREXAMPLE_FOUND", 1, 2, "-0.00000001", {"release": "109.99999999"}))
        self.assertEqual(T.replay(g3, c, sr["witness"]["worst"])["status"], "REPRODUCED")
        self.assertEqual(T.minimal_failure_sets(g3, c)["minimal_sets"], [["fee_one_cent"]])
        g1 = respec(g, schema=LEG); self.assertEqual((T.search(g1, c)["status"], T.minimal_failure_sets(g1, c)["minimal_sets"]), ("HOLDS_IN_TESTED_CASES", []))

    def test_reverse_solve_is_verified_by_the_exact_forward_path(self):
        c = TF.fixture_case(); s = TF.fixture_spec(c, release="110"); s["base"]["operating_cash"] = {"P1": "100.00000001"}; s = respec(s, schema=FULL)
        sv = T.solve_required(s, c, path="project_release.P1", lo="0", hi="180")
        self.assertEqual((sv["status"], sv["required"], sv["margin_at_required"], sv["fails_just_below"]), ("SOLVED_EXACT_AND_VERIFIED", "109.99999999", "0", True))
        a = T.apply_change(T.engine_assumptions(s), {"op": "set", "paths": ["project_release.P1"], "value": sv["required"]}); ev = T.evaluate(s, c, a)
        self.assertEqual((ev["status"], ev["binding_margin"], ev["result_digest"]), ("HOLDS", "0", sv["result_digest"]))
        below = T.apply_change(T.engine_assumptions(s), {"op": "set", "paths": ["project_release.P1"], "value": "109.99999998"}); self.assertEqual(T.evaluate(s, c, below)["binding_margin"], "-0.00000001")

    def test_add_change_of_a_cent_is_exact_under_spec3_and_recorded_6dp_under_spec1(self):
        s3, c = codex_spec("110", FULL); s1, _ = codex_spec("110", LEG)
        ch = {"op": "add", "paths": ["interest_override.P1"], "value": "0.00000001"}
        self.assertEqual(T.apply_change(T.engine_assumptions(s3), ch)["interest_override"]["P1"], "0.00000001")
        self.assertEqual(T.apply_change(T.engine_assumptions(s1), ch)["interest_override"]["P1"], "0")

    def test_grid_stress_summary_and_recovery_accept_exact_rationals(self):
        c = mkcase(accounts=[acct("operations", "unrestricted")], shares="3")
        s = mkspec(c, {"opening_usable_cash": "1", "operating_cash": {"2027": "0"}, "capex": {"2027": "0"}, "interest_override": {"2027": "0"}}, template="cash_per_share", thr="0.333333334")
        ev = ev_of(s, c); sm = S.summary(s, c, ev, T.engine_assumptions(s))
        self.assertEqual((sm["min_any"]["margin"], sm["first_failure"]["margin"]), ("-1/1500000000", "-1/1500000000"))


class ContractsAndReaders(unittest.TestCase):
    def test_three_contracts_are_distinguished(self):
        self.assertEqual([T.contract_of({"schema": x}) for x in (LEG, DATED, FULL, "yuclaw.thesis.spec/9")], ["LEGACY", "DATED_ONLY_EXACT", "FULL_EXACT", "UNSUPPORTED"])
        self.assertEqual(PK.ENGINES_FULL["thesis_spec"], FULL)

    def test_a_reader_without_spec3_refuses_before_any_answer(self):
        s, c = codex_spec("109.99999999", FULL); old = T.SPEC_SCHEMAS
        try:
            T.SPEC_SCHEMAS = (LEG, DATED)
            with self.assertRaises(DeltaRefusal) as cm:
                T.run_thesis(s, c)
            self.assertEqual(cm.exception.code, "THESIS_SPEC")
        finally:
            T.SPEC_SCHEMAS = old

    def test_contract_marker_is_never_an_assumption_outside_its_contract(self):
        c = TF.fixture_case(); a = dict(T.engine_assumptions(codex_spec("110", FULL)[0]))
        self.assertEqual(w.run(c, a)["precision"], w.PRECISION_FULL)
        with self.assertRaises(DeltaRefusal):
            w.validate_scenario(c, dict(a, _contract="yuclaw.calc-precision/exact-9"))

    def test_a_legacy_spec_inside_a_full_block_keeps_its_recorded_rules(self):
        s1, c = codex_spec("109.99999999", LEG)
        with w.exact_full():
            ev = ev_of(s1, c)
        self.assertEqual((ev["status"], ev["binding_margin"]), ("HOLDS", "0"))

    def test_cross_contract_versions_are_not_bridged_arithmetically(self):
        s1, c = codex_spec("110", LEG); s3, _ = codex_spec("109.99999999", FULL)
        comp = BR.compatibility(s1, c, s3, c); self.assertFalse(comp["comparable"]); self.assertTrue(any("calculation contract" in b for b in comp["blocking"]))
        s3b, _ = codex_spec("110.00000001", FULL)
        out = BR.compare_versions({"thesis_id": "A", "version": 1}, s3, c, {"thesis_id": "A", "version": 2}, s3b, c)
        self.assertTrue(out["compatibility"]["comparable"]); self.assertEqual((out["bridge"]["total"], out["bridge"].get("end_matches_version_b")), ("0.00000002", True))

    def test_cash_trace_reconciles_exactly(self):
        s, c = codex_spec("109.99999999", FULL); tr = CT.trace_engine(s, c)
        self.assertEqual((tr["cross_check"], tr["first_unmet"]["margin"], tr["periods"][0]["unrestricted_close"]), ("PASS", "-0.00000001", "-0.00000001"))

    def test_thesis_bundle_and_witness_workbook_carry_exact_values(self):
        s, c = codex_spec("109.99999999", FULL); res = T.run_thesis(s, c)
        v = XP.verify_bundle(XP.build_bundle(s, c, res)); self.assertEqual((v["integrity"], v["arithmetic"]), ("PASS", "PASS"))
        data, r = XP.witness_workbook(s, c, T.engine_assumptions(s), "witness", "en")
        self.assertEqual(r["waterfall"]["P1"]["closing_usable_cash"], "-0.00000001")
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(data)); vals = [cell.value for ws in wb.worksheets for row in ws.iter_rows() for cell in row if cell.value is not None]
        self.assertTrue(any("full exact result (thesis spec/3)" in str(x) for x in vals))


# ---------------------------------------------------------------- the product routes (handlers the server calls), EN and FR
def codex_desk(tmp, releases=("109.99999999",)):
    """Fictional ZZRX in USD millions, 2027: opening usable 120, project-restricted 200, operating cash 100, capex 180 (eligible), principal 150, release R."""
    o = PR.init(pathlib.Path(tmp) / "w"); d = K.Desk(o["desk"]); st = TV.store_for(d); TK = "ZZRX"
    case = dict(PR._case(TK, opening="0", obligation="150", ccy="USD", ev={"ob": [], "cash": None}))
    case["entity"] = TK; case["accounts"] = case["accounts"] + [{"key": "project", "kind": "project", "label": {"en": "Project cash (fictional)", "fr": "Trésorerie de projet (fictive)"},
                                                                  "uses": {"en": "eligible capex", "fr": "investissements admissibles"}, "opening": {"value": "200", "date": "2026-12-31"}}]
    st.save_case(case)
    for i, R in enumerate(releases, 1):
        spec = PR._spec(TK, case, ccy="USD", opening="120", inflow="100")
        spec["base"].update(capex={"2027": "180"}, eligible_project_capex={"2027": "180"}, project_release={"2027": R})
        spec["origins"] += [{"path": p, "origin": "ASSUMPTION", "note": PR.LABEL} for p in ("eligible_project_capex", "project_release")]
        spec["spec_digest"] = T.spec_digest(spec); T.validate(spec, case); st.save(spec, thesis_id=f"{TK}-T{i}", note=PR.LABEL)
    return d, TK, case


def floor_form(case, base="ZZRX-T1.v1", **kw):
    f = {k: "" for k in QV.FIELDS}
    f.update({"company": "ZZRX", "case": w.digest(case), "base": base, "tpl": "FLOOR", "from": "2027", "through": "2027", "op": ">=", "thr": "0", "name": "Usable cash stays at or above 0 (fictional)"})
    f.update(kw); return f


class QuestionRoute(unittest.TestCase):
    def test_new_question_is_full_exact_and_reports_the_cent_en_fr(self):
        with tempfile.TemporaryDirectory() as t:
            d, tk, case = codex_desk(t, ("109.99999999", "110", "110.00000001"))
            for i, (st_, m) in enumerate((("FAILS", "-0.00000001"), ("HOLDS", "0"), ("HOLDS", "0.00000001")), 1):
                r = A.save(d, tk, floor_form(case, base=f"ZZRX-T{i}.v1")); sp = TV.store_for(d).get(r["tid"], r["version"])["spec"]
                self.assertEqual(sp["schema"], FULL)
                ev = ev_of(sp, case); self.assertEqual((ev["status"], ev["binding_margin"]), (st_, m))
                for lang in ("en", "fr"):
                    h = U(TV.v_thesis(d, lang, tk, {"tid": [r["tid"]], "v": [str(r["version"])]}, csrf="c"))
                    self.assertIn('data-contract="FULL_EXACT"', h); self.assertNotIn("data-full-exact-differs", h)
                    if st_ == "FAILS":
                        self.assertIn("0.00000001", h)
                    qh = U(QV.v_question(d, lang, {k: [v] for k, v in floor_form(case, base=f"ZZRX-T{i}.v1").items() if v}, csrf="c"))
                    self.assertIn(f'data-preview-result="{st_}:{m}"', qh); self.assertIn(f'data-precision="{w.PRECISION_FULL}"', qh)

    def test_legacy_question_migrates_only_by_explicit_preview_and_new_version(self):
        with tempfile.TemporaryDirectory() as t:
            d, tk, case = codex_desk(t)
            r = A.save(d, tk, floor_form(case, calc_legacy="1")); st = TV.store_for(d); sp1 = st.get(r["tid"], 1)["spec"]
            self.assertEqual(sp1["schema"], LEG)
            for lang in ("en", "fr"):
                h = U(TV.v_thesis(d, lang, tk, {"tid": [r["tid"]], "v": ["1"]}, csrf="c"))
                self.assertIn('data-contract="LEGACY"', h); self.assertIn('data-full-exact-differs="FAILS:-0.00000001"', h)
                q = QV._prefill(d, {"company": [tk], "tid": [r["tid"]], "v": ["1"]}); self.assertEqual(q["calc_legacy"], ["1"])
                ph = U(QV.v_question(d, lang, {k: [v] for k, v in floor_form(case, calc_legacy="1", calc_exact="1", tid=r["tid"], v="1").items() if v}, csrf="c"))
                self.assertIn('data-contract-old="LEGACY"', ph); self.assertIn('data-contract-new="FULL_EXACT"', ph)
                self.assertIn('data-annual-old="HOLDS:0"', ph); self.assertIn('data-annual-new="FAILS:-0.00000001"', ph); self.assertIn('data-annual-delta="-0.00000001"', ph)
            same = A.save(d, tk, floor_form(case, calc_legacy="1", tid=r["tid"], v="1"))                         # without the box: stays legacy
            self.assertEqual(st.get(r["tid"], same["version"])["spec"]["schema"], LEG)
            r3 = A.save(d, tk, floor_form(case, calc_legacy="1", calc_exact="1", tid=r["tid"], v=str(same["version"])))
            self.assertEqual(st.get(r["tid"], r3["version"])["spec"]["schema"], FULL)
            self.assertEqual(st.get(r["tid"], 1)["spec"], sp1)                                                    # the recorded version is untouched

    def test_dated_only_question_is_labelled_and_keeps_its_contract(self):
        with tempfile.TemporaryDirectory() as t:
            d, tk, case = codex_desk(t)
            r = A.save(d, tk, floor_form(case, calc_dated="1")); st = TV.store_for(d)
            self.assertEqual(st.get(r["tid"], 1)["spec"]["schema"], DATED)
            self.assertEqual(QV._prefill(d, {"company": [tk], "tid": [r["tid"]], "v": ["1"]})["calc_dated"], ["1"])
            for lang in ("en", "fr"):
                h = U(TV.v_thesis(d, lang, tk, {"tid": [r["tid"]], "v": ["1"]}, csrf="c")); self.assertIn('data-contract="DATED_ONLY_EXACT"', h); self.assertIn('data-full-exact-differs="FAILS:-0.00000001"', h)

    def test_package_brief_and_fresh_recipient_replay(self):
        with tempfile.TemporaryDirectory() as t:
            d, tk, case = codex_desk(t)
            r = A.save(d, tk, floor_form(case)); data = PK.from_desk(d, r["tid"], version=r["version"])
            man, _ = PK.open_package(data); self.assertEqual(man["engines"]["thesis_spec"], FULL)
            with tempfile.TemporaryDirectory() as t2:                                                              # a fresh recipient: only the bytes
                p = pathlib.Path(t2) / "pkg.zip"; p.write_bytes(data); v = PK.verify(p.read_bytes())
                self.assertEqual(v["components"]["thesis"]["arithmetic"], "PASS")
            old = PK.ENGINES_KNOWN
            try:
                PK.ENGINES_KNOWN = (PK.ENGINES, PK.ENGINES_EXACT)
                with self.assertRaises(DeltaRefusal) as cm:
                    PK.verify(data)
                self.assertEqual(cm.exception.code, "UNSUPPORTED_ENGINE_VERSION")
            finally:
                PK.ENGINES_KNOWN = old
            b = RB.build(d, r["tid"], r["version"]); res = next(c_ for c_ in b["claims"] if c_["id"] == "result")
            self.assertEqual(res["value"]["margin"], "-0.00000001"); self.assertIn("margin -0.00000001", res["en"])
            self.assertEqual(RB.replay(d, b)["status"], "REPRODUCED")

    def test_one_source_input_change_rebase_preview_new_version_brief_workbook_and_replay(self):
        with tempfile.TemporaryDirectory() as t:
            d, tk, case = codex_desk(t); st = TV.store_for(d)
            r = A.save(d, tk, floor_form(case)); v1 = st.get(r["tid"], 1)["spec"]
            c2 = copy.deepcopy(case); c2.update(version=2, as_of="2027-01-31"); c2["obligations"][0]["schedule"] = {"2027": "150.00000001"}; c2["obligations"][0]["opening_principal"] = "150.00000001"
            st.save_case(c2)
            p = A.rebase_preview(d, r["tid"], 1, w.digest(c2))
            self.assertEqual((p["result_old"]["status"], p["result_old"]["binding_margin"], p["result_new"]["status"], p["result_new"]["binding_margin"]), ("FAILS", "-0.00000001", "FAILS", "-0.00000002"))
            self.assertTrue(any(x["new"] == "150.00000001" for x in p["financial_differences"]))
            r2 = A.rebase_save(d, r["tid"], 1, w.digest(c2)); v2 = st.get(r["tid"], r2["version"])["spec"]
            self.assertEqual((v2["schema"], v2["case"]["digest"]), (FULL, w.digest(c2))); self.assertEqual(st.get(r["tid"], 1)["spec"], v1)      # the earlier version is unchanged
            res2 = T.run_thesis(v2, c2); res1 = T.run_thesis(v1, case); cmp_ = T.compare_runs(res1, res2)
            self.assertEqual((cmp_["margin_delta"], cmp_["precision"]), ("-0.00000001", w.PRECISION_FULL))
            b = RB.build(d, r["tid"], r2["version"]); self.assertEqual(next(c_ for c_ in b["claims"] if c_["id"] == "result")["value"]["margin"], "-0.00000002")
            from openpyxl import load_workbook
            wb = load_workbook(io.BytesIO(XP.thesis_workbook(v2, res2, "en"))); vals = [str(cell.value) for ws in wb.worksheets for row in ws.iter_rows() for cell in row if cell.value is not None]
            self.assertIn("2027 / -0.00000002", vals)                                                        # the exact margin, written as exact text
            data = PK.from_desk(d, r["tid"], version=r2["version"]); self.assertEqual(PK.verify(data)["components"]["thesis"]["arithmetic"], "PASS")
            for lang in ("en", "fr"):
                h = U(QV.v_rebase(d, lang, {"tid": [r["tid"]], "v": ["1"], "to": [w.digest(c2)], "company": [tk]}, csrf="c")); self.assertIn("-0.00000002" if lang == "en" else "-0,00000002", h)
                self.assertIn('data-contract="FULL_EXACT"', h)

    def test_migrating_a_payment_question_keeps_the_recorded_allocation_fraction(self):
        with tempfile.TemporaryDirectory() as t:
            o = PR.init(pathlib.Path(t) / "w"); d = K.Desk(o["desk"]); st = TV.store_for(d); TK = "ZZEX"
            case = dict(PR._case(TK, opening="1", obligation="0", ccy="USD", ev={"ob": [], "cash": None}),
                        obligations=[{"key": "due", "kind": "scheduled", "label": {"en": "Payment due", "fr": "Paiement exigible"}, "opening_principal": "1.00000001", "schedule": {"2027": "1.00000001"},
                                      "maturity": {"dates": {"2027": "2027-01-02"}, "status": "STATED"}, "basis": "fictional"}])
            case["entity"] = TK; case["accounts"][0]["opening"] = {"value": "1", "date": "2026-12-31"}
            spec = PR._spec(TK, case, ccy="USD", opening="1", inflow="0"); spec["spec_digest"] = T.spec_digest(spec); st.save_case(case); st.save(spec, thesis_id=f"{TK}-T1", note=PR.LABEL)
            f = {k: "" for k in QV.FIELDS}; f.update({"company": TK, "case": w.digest(case), "base": f"{TK}-T1.v1", "tpl": "OBLIGATION", "obl": "due|2027", "op": ">=", "thr": "0", "name": "Pay (fictional)", "rc_on": "1"})
            new = A.save(d, TK, f); s_new = st.get(new["tid"], new["version"])["spec"]
            self.assertEqual((s_new["schema"], s_new["checkpoints"][0]["profiles"][0]["fractions"]["oc"], s_new["authoring"]["allocation"]["fractions"]), (FULL, "2/365", "COMPUTED"))
            leg = A.save(d, TK, dict(f, calc_legacy="1", name="legacy pay")); s_leg = st.get(leg["tid"], 1)["spec"]
            frac = s_leg["checkpoints"][0]["profiles"][0]["fractions"]["oc"]; self.assertEqual(frac, "0.005479")
            mig = A.save(d, TK, dict(f, calc_legacy="1", calc_exact="1", tid=leg["tid"], v="1", name="legacy pay")); s_mig = st.get(leg["tid"], mig["version"])["spec"]
            self.assertEqual((s_mig["schema"], s_mig["checkpoints"][0]["profiles"], s_mig["authoring"]["allocation"]["fractions"]), (FULL, s_leg["checkpoints"][0]["profiles"], "RECORDED"))
            dc = ev_of(s_mig, case)["checkpoints"][0]["dated"]
            self.assertEqual((dc["state"], dc["unpaid_at_due"], dc["precision"]), ("SHORT_WHEN_DUE", "0.00000001", w.PRECISION_FULL))
            self.assertEqual(st.get(leg["tid"], 1)["spec"], s_leg)

    def test_an_identical_revision_of_a_spec3_payment_question_writes_no_new_version(self):
        """R03-33 post-seal finding (R03-30 regression journey M3): an unchanged revision must stay content-identical (idempotent save)."""
        with tempfile.TemporaryDirectory() as t:
            o = PR.init(pathlib.Path(t) / "w"); d = K.Desk(o["desk"]); st = TV.store_for(d); TK = "ZZEX"
            case = dict(PR._case(TK, opening="1", obligation="0", ccy="USD", ev={"ob": [], "cash": None}),
                        obligations=[{"key": "due", "kind": "scheduled", "label": {"en": "Payment due", "fr": "Paiement exigible"}, "opening_principal": "1.00000001", "schedule": {"2027": "1.00000001"},
                                      "maturity": {"dates": {"2027": "2027-01-02"}, "status": "STATED"}, "basis": "fictional"}])
            case["entity"] = TK; case["accounts"][0]["opening"] = {"value": "1", "date": "2026-12-31"}
            spec = PR._spec(TK, case, ccy="USD", opening="1", inflow="0"); spec["spec_digest"] = T.spec_digest(spec); st.save_case(case); st.save(spec, thesis_id=f"{TK}-T1", note=PR.LABEL)
            f = {k: "" for k in QV.FIELDS}; f.update({"company": TK, "case": w.digest(case), "base": f"{TK}-T1.v1", "tpl": "OBLIGATION", "obl": "due|2027", "op": ">=", "thr": "0", "name": "Pay (fictional)", "rc_on": "1"})
            r1 = A.save(d, TK, f); r2 = A.save(d, TK, dict(f, tid=r1["tid"], v=str(r1["version"])))
            self.assertEqual((r1["version"], r2["version"]), (1, 1))

    def test_contract_compare_table_scrolls_inside_its_region(self):
        with tempfile.TemporaryDirectory() as t:
            d, tk, case = codex_desk(t); r = A.save(d, tk, floor_form(case, calc_legacy="1"))
            h = U(QV.v_question(d, "en", {k: [v] for k, v in floor_form(case, calc_legacy="1", calc_exact="1", tid=r["tid"], v="1").items() if v}, csrf="c"))
            sec = h[h.index("data-contract-compare"):]; self.assertLess(sec.index('class="tw"'), sec.index("<table"))

    def test_board_margin_delta_between_two_exact_versions(self):
        s3a, c = codex_spec("109.99999999", FULL); s3b, _ = codex_spec("110.00000001", FULL)
        cmp_ = BR.compare_versions({"thesis_id": "A", "version": 1}, s3a, c, {"thesis_id": "A", "version": 2}, s3b, c)
        self.assertEqual(cmp_["bridge"]["status"], "ORDER_INDEPENDENT")
        self.assertTrue(hasattr(BO, "_pair"))


if __name__ == "__main__":
    unittest.main()
