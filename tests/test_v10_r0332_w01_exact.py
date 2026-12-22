"""R03-32 W01: the exact calculation contract (yuclaw.fplan-semantics/4, thesis spec/2, yuclaw.calc-precision/exact-1).

The expected amounts below were stated BEFORE the exact engine existed (evidence_r0332.../w01/W01_EXPECTED_BEFORE_RUN.json and
W01_EXPECTED_SUPPLEMENT_BEFORE_RUN.json): hand-stated USD-millions amounts, the thousands and whole-dollar twins scaled by 1,000 and
1,000,000 with Fraction arithmetic. Nothing here is rounded to match an engine. The LEGACY_* values were produced by the sealed
R03-31C installed build (the older reader) and must stay byte-identical: recorded legacy semantics are never relabelled exact."""
import copy
import json
import re
import pathlib
import tempfile
import unittest
from decimal import Decimal as D
from fractions import Fraction as Q

from v9.delta import finverse as FI, fplan as F, ppackage as PP, research as R, rproject as P, thesis as T, thesis_fixtures as TF, workspace as w
from v9.delta.contracts import DeltaRefusal

SCALES = {"USD millions": 1, "USD thousands": 1000, "USD": 1000000}
# hand-stated in USD millions (stated before the run)
CASES = {
    "C1_reported_end_cash": {"opening": "30.12345678", "events": [["pay", "P", 2, "5"]], "expect": {"P": ("PAID", "5", "0")}, "end_cash": "25.12345678"},
    "C2_one_cent_short": {"opening": "1", "events": [["pay", "P", 2, "1.00000001"]], "expect": {"P": ("SHORT_WHEN_DUE", "1", "0.00000001")}, "end_cash": "0"},
    "C3_one_cent_left": {"opening": "1.00000001", "events": [["pay", "P", 2, "1"]], "expect": {"P": ("PAID", "1", "0")}, "end_cash": "0.00000001"},
    "C4_49_cents_short": {"opening": "1", "events": [["pay", "P", 2, "1.00000049"]], "expect": {"P": ("SHORT_WHEN_DUE", "1", "0.00000049")}, "end_cash": "0"},
    "C5_51_cents_short": {"opening": "1", "events": [["pay", "P", 2, "1.00000051"]], "expect": {"P": ("SHORT_WHEN_DUE", "1", "0.00000051")}, "end_cash": "0"},
    "C6_exactly_sufficient": {"opening": "7.25", "events": [["pay", "P", 2, "7.25"]], "expect": {"P": ("PAID", "7.25", "0")}, "end_cash": "0"},
    "C7_residual_cent_later": {"opening": "10.00000001", "events": [["pay", "A", 2, "4"], ["rec", "R", 3, "0.5"], ["pay", "B", 4, "6.50000002"]],
                               "expect": {"A": ("PAID", "4", "0"), "B": ("SHORT_WHEN_DUE", "6.50000001", "0.00000001")}, "end_cash": "0"},
    "C8a_same_day_receipts_first": {"opening": "1", "order": "RECEIPTS_FIRST", "events": [["rec", "R", 2, "0.00000001"], ["pay", "P", 2, "1.00000001"]], "expect": {"P": ("PAID", "1.00000001", "0")}, "end_cash": "0"},
    "C8b_same_day_payments_first": {"opening": "1", "order": "PAYMENTS_FIRST", "events": [["rec", "R", 2, "0.00000001"], ["pay", "P", 2, "1.00000001"]], "expect": {"P": ("SHORT_WHEN_DUE", "1", "0.00000001")}, "end_cash": "0.00000001"},
    "C9_restricted_pool": {"opening": "1", "restricted": "5", "events": [["pay", "P", 2, "1.00000001"]], "expect": {"P": ("SHORT_WHEN_DUE", "1", "0.00000001")}, "end_cash": "5"},
}
# produced by the sealed R03-31C installed build (older reader): the recorded legacy (semantics/2) bytes
LEGACY_V2 = {"reported|USD millions": ("420a03615f921ab2d5b9424752be38201c0ae8b62f74403d211747cf1d9961f5", "0", "25.123457"),
             "one_cent_short|USD millions": ("5d34c1c15eff0b4829c61f76f28b8b87493543cbcb67e4fe2eeb739d9303a2ba", "0", "0"),
             "51|USD millions": ("63a96c2dbb5f44982e643616a4bc2c7ce57155826c5fb0d1869cb34e96979ea7", "0.000001", "0"),
             "one_cent_short|USD": ("f035ed61b20adcee8220271bb179a7add473b347a17177a5747ccea939cbccbe", "0.01", "0")}
LEGACY_FIXTURES = {"K01": "96ba5a154425c719d55d5a5c0697b8fc408b2d2fef7d93a820a33f3958f2278c", "K01@v2": "c7c1a566f623e1c51125ae7a3682254a3111413583d27c5580fe7666366fee85",
                   "K02": "62f1ee04795eaead7f81ec99de51d5b3a2910ad4fcccedb505ecd5d87f2b44db", "K02_staged@v2": "6b1b99d03d1ec1e1165eea3362cb74dd48d7b3bf3061b4f9ec9ee4ccef5ad599"}
LEGACY_THESIS_MILLIONS = {"state": "PAID_WHEN_DUE", "holds": True, "unpaid_at_due": "0", "result_digest": "f8aab32aae009bc413ec83dcc2ded6c81b29f65d3290de44e2eddc60a2a1d7cb"}


def sc(v, m) -> str:
    x = Q(v) * m
    return w.exact_str(x)


def plan(case, unit, semantics=F.SEMANTICS_V4):
    m = SCALES[unit]; obs, rcs = [], []
    for kind, i, day, amt in case["events"]:
        if kind == "pay":
            obs.append(F._ob(i, day, sc(amt, m)))
        else:
            rcs.append({"id": i, "date": F._d(day), "amount": sc(amt, m), "pool": "ops", "entity": F.E0, "permitted_uses": F.ANY, "label": f"Receipt {i}", "origin": "ASSUMPTION", "timing": "CONFIRMED"})
    pools = [F._pool(sc(case["opening"], m))]
    if case.get("restricted"):
        pools.append(F._pool(sc(case["restricted"], m), uses=["capex"], key="capex", label="Capex account"))
    order = {"same_day": case["order"], "basis": "ASSUMPTION"} if case.get("order") else {"same_day": "UNKNOWN"}
    return F._base("R03-32 exact control", semantics=semantics, money_unit=unit, opening={"as_of": F._d(1), "pools": pools}, obligations=obs, receipts=rcs, ordering=order)


class Desk:
    def __init__(self, root):
        self.root = pathlib.Path(root); self.meta = {}


class ReproducedExamples(unittest.TestCase):
    def outcome(self, res, oid):
        sc0 = res["scenarios"]
        return [next(x for x in s_["outcomes"]["obligations"] if x["id"] == oid) for s_ in sc0]

    def test_every_case_every_scale_matches_the_stated_oracle(self):
        for name, case in CASES.items():
            for unit, m in SCALES.items():
                with self.subTest(case=name, unit=unit):
                    res = F.run(plan(case, unit)); self.assertEqual(res["precision"], w.PRECISION_EXACT); self.assertEqual(res["semantics"], F.SEMANTICS_V4)
                    for oid, (st, paid, unpaid) in case["expect"].items():
                        for x in self.outcome(res, oid):
                            self.assertEqual((x["state"], x["paid"], x["unpaid"]), (st, sc(paid, m), sc(unpaid, m)))
                        self.assertEqual(res["obligation_states"][oid], st)
                    for s_ in res["scenarios"]:
                        self.assertEqual(s_["outcomes"]["end_cash"], sc(case["end_cash"], m))

    def test_a_zero_serialized_shortfall_never_hides_a_true_one(self):
        for name, case in CASES.items():
            res = F.run(plan(case, "USD millions"))
            for s_ in res["scenarios"]:
                for x in s_["outcomes"]["obligations"]:
                    with self.subTest(case=name, scenario=s_["name"], ob=x["id"]):
                        self.assertEqual(x["state"] == "PAID", D(x["unpaid"]) == 0)       # state and amount agree, exactly
                        self.assertEqual(D(x["paid"]) + D(x["unpaid"]), D(x["due"]))

    def test_same_day_unknown_order_is_order_dependent_in_every_scale(self):
        c = dict(CASES["C8a_same_day_receipts_first"]); c.pop("order")
        for unit in SCALES:
            with self.subTest(unit=unit):
                self.assertEqual(F.run(plan(c, unit))["obligation_states"]["P"], "ORDER_DEPENDENT")

    def test_restricted_pool_is_never_eligible_and_keeps_its_cents(self):
        for unit, m in SCALES.items():
            res = F.run(plan(CASES["C9_restricted_pool"], unit)); lots = res["scenarios"][0]["outcomes"]["end_by_lot"]
            self.assertEqual(lots[F._lot_key(F.E0, ["capex"])], sc("5", m)); self.assertEqual(lots[F._lot_key(F.E0, F.ANY)], "0")

    def test_the_three_scales_agree_in_state_and_exact_economics(self):
        for name, case in CASES.items():
            got = {}
            for unit, m in SCALES.items():
                res = F.run(plan(case, unit))
                got[unit] = ({k: v for k, v in sorted(res["obligation_states"].items())}, [(x["id"], x["state"], Q(x["unpaid"]) / m) for s_ in res["scenarios"] for x in s_["outcomes"]["obligations"]],
                             [Q(s_["outcomes"]["end_cash"]) / m for s_ in res["scenarios"]])
            with self.subTest(case=name):
                self.assertEqual(got["USD millions"], got["USD thousands"]); self.assertEqual(got["USD millions"], got["USD"])


class LegacyIsUnchanged(unittest.TestCase):
    def test_semantics2_results_are_byte_identical_to_the_older_build(self):
        for key, (dg, unpaid, end) in LEGACY_V2.items():
            label, unit = key.split("|"); opening, due = {"reported": ("30.12345678", "5"), "one_cent_short": ("1", "1.00000001"), "51": ("1", "1.00000051")}[label]
            m = D(SCALES[unit])                                                     # the older build's probe wrote str(Decimal product) (trailing zeros kept)
            p = F._base("golden", semantics=F.SEMANTICS, money_unit=unit, opening={"as_of": F._d(1), "pools": [F._pool(str(D(opening) * m))]}, obligations=[F._ob("P", 2, str(D(due) * m))])
            r = F.run(p); o = r["scenarios"][0]["outcomes"]
            with self.subTest(key=key):
                self.assertEqual((r["result_digest"], o["obligations"][0]["unpaid"], o["end_cash"]), (dg, unpaid, end)); self.assertNotIn("precision", r)

    def test_fixture_digests_are_byte_identical(self):
        for key, dg in LEGACY_FIXTURES.items():
            n, _, v = key.partition("@"); p = F.fixture(n)
            if v:
                p = dict(p, semantics=F.SEMANTICS)
            with self.subTest(key=key):
                self.assertEqual(F.run(p)["result_digest"], dg)

    def test_formatter_outside_the_exact_context_is_unchanged(self):
        self.assertEqual(w.s(D("25.12345678")), "25.123457")
        with w.exact_calc():
            self.assertEqual(w.s(D("25.12345678")), "25.12345678")
        self.assertEqual(w.s(D("25.12345678")), "25.123457")

    def test_an_unknown_future_semantics_is_refused_before_any_answer(self):
        p = plan(CASES["C2_one_cent_short"], "USD millions", semantics="yuclaw.fplan-semantics/5")
        with self.assertRaises(DeltaRefusal) as cm:
            F.run(p)
        self.assertEqual(cm.exception.code, "FPLAN_SEMANTICS")


class InexactRefuses(unittest.TestCase):
    def test_a_non_terminating_cash_amount_refuses_under_exact_and_never_rounds(self):
        with w.exact_calc():
            with self.assertRaises(ArithmeticError):
                D(1) / D(3)
        with self.assertRaises(DeltaRefusal) as cm:
            w.exact_str(Q(1, 3))
        self.assertEqual(cm.exception.code, "CALC_PRECISION")
        self.assertEqual(w.exact_str(Q(1, 8)), "0.125")


class Transition(unittest.TestCase):
    def test_explicit_preview_lists_differences_and_writes_nothing(self):
        legacy = plan(CASES["C2_one_cent_short"], "USD millions", semantics=F.SEMANTICS); before = copy.deepcopy(legacy)
        tr = F.exact_transition(legacy)
        self.assertEqual(legacy, before)
        self.assertEqual((tr["from"], tr["to"], tr["draft"]["semantics"]), (F.SEMANTICS, F.SEMANTICS_V4, F.SEMANTICS_V4))
        self.assertEqual(tr["draft"]["migration"]["precision_to"], w.PRECISION_EXACT)
        d = {(x["item"], x["field"]): (x["recorded"], x["exact"]) for x in tr["differences"] if x["scenario"].startswith("PAYMENTS_FIRST")}
        self.assertEqual(d[("P", "unpaid")], ("0", "0.00000001")); self.assertEqual(d[("P", "due")], ("1", "1.00000001"))
        self.assertFalse(tr["states_changed"])                                       # the fplan state was decided before rounding
        with self.assertRaises(DeltaRefusal):
            F.exact_transition(tr["draft"])

    def test_a_semantics1_plan_takes_the_semantics2_rules_too(self):
        p1 = plan(CASES["C1_reported_end_cash"], "USD millions", semantics=F.SEMANTICS_V1)
        tr = F.exact_transition(p1)
        self.assertEqual(tr["from"], F.SEMANTICS_V1); self.assertEqual(tr["draft"]["migration"]["semantics_from"], F.SEMANTICS_V1)
        self.assertIn({"scenario": "PAYMENTS_FIRST/NARROWEST_FIRST", "item": "__end_cash__", "field": "end_cash", "recorded": "25.123457", "exact": "25.12345678"}, tr["differences"])


class ThesisPaymentDateCheck(unittest.TestCase):
    def check(self, schema, unit, opening, due):
        case = TF.fixture_case(two_periods=False); spec = TF.fixture_spec(case); spec.update(entity="FICTIONAL", unit=unit, currency="USD", schema=schema)
        cp = {"id": "2027@2027-01-02", "date": "2027-01-02", "period_bounds": ["2027-01-01", "2027-12-31"], "receipts": [], "ordering": {"semantics": T.ORDER_SEMANTICS, "same_day": "UNKNOWN"}}
        return T.dated_check(spec, cp, D(opening), D(due), D(0), ">=")

    def test_spec2_reports_the_cent_in_every_scale(self):
        for unit, m in SCALES.items():
            with self.subTest(unit=unit):
                d = self.check(T.SPEC_SCHEMA_EXACT, unit, sc("1", m), sc("1.00000001", m))
                self.assertEqual((d["state"], d["holds"], d["unpaid_at_due"], d["paid_at_due"], d["precision"]), ("SHORT_WHEN_DUE", False, sc("0.00000001", m), sc("1", m), w.PRECISION_EXACT))
                self.assertEqual(d["plan"]["semantics"], F.SEMANTICS_V4)
                d2 = self.check(T.SPEC_SCHEMA_EXACT, unit, sc("1.00000001", m), sc("1.00000001", m))
                self.assertEqual((d2["state"], d2["holds"], d2["unpaid_at_due"], d2["cash_at"]), ("PAID_WHEN_DUE", True, "0", "0"))

    def test_spec1_keeps_its_recorded_answer_and_is_disclosed_by_the_shadow(self):
        d = self.check(T.SPEC_SCHEMA, "USD millions", "1", "1.00000001")
        self.assertEqual({k: d[k] for k in LEGACY_THESIS_MILLIONS}, LEGACY_THESIS_MILLIONS); self.assertNotIn("precision", d)

    def test_older_reader_contract_spec2_is_not_spec1(self):
        self.assertNotEqual(T.SPEC_SCHEMA_EXACT, T.SPEC_SCHEMA); self.assertIn(T.SPEC_SCHEMA_EXACT, T.SPEC_SCHEMAS)


class RecoveryAndInverse(unittest.TestCase):
    def test_recovery_picks_the_51_cent_option_checked_forward(self):
        for unit, m in SCALES.items():
            base = plan({"opening": "1", "events": [["pay", "P", 2, "1.00000051"]]}, unit)
            opts = [F._eq("EQ50", 1, sc("0.0000005", m), price="1"), F._eq("EQ51", 1, sc("0.00000051", m), price="1")]
            rc = F.recover(base, opts, target="P")
            with self.subTest(unit=unit):
                self.assertEqual(rc["minimal"], [["EQ51"]])
                st = {tuple(r_["set"]): r_["status"] for r_ in rc["rows"]}
                self.assertEqual(st[("EQ50",)], "DOES_NOT_MEET")
                fwd = F.run(dict(base, actions=[opts[0]])); x = fwd["scenarios"][0]["outcomes"]["obligations"][0]
                self.assertEqual((x["state"], x["unpaid"]), ("SHORT_WHEN_DUE", sc("0.00000001", m)))
                fwd = F.run(dict(base, actions=[opts[1]])); self.assertEqual(fwd["obligation_states"]["P"], "PAID"); self.assertEqual(fwd["scenarios"][0]["outcomes"]["end_cash"], "0")

    def test_whole_number_inverse_near_a_cent_boundary(self):
        for unit, m in SCALES.items():
            p = plan({"opening": "0.99999999", "events": [["rec", "R", 1, "0"], ["pay", "P", 2, "2"]]}, unit)
            p["receipts"][0]["amount"] = "0"
            vals = [sc("1", m), sc("2", m)]
            res = FI.inverse(p, "R", None, None, "10", target="P", values=";".join(vals))
            with self.subTest(unit=unit):
                self.assertEqual(res["outcome"], "THRESHOLD_FOUND", res.get("reason")); self.assertEqual(res["threshold"], vals[1])
                q = copy.deepcopy(p); q["receipts"][0]["amount"] = vals[0]; x = F.run(q)["scenarios"][0]["outcomes"]["obligations"][0]
                self.assertEqual((x["state"], x["unpaid"], x["paid"]), ("SHORT_WHEN_DUE", sc("0.00000001", m), sc("1.99999999", m)))
                q["receipts"][0]["amount"] = vals[1]; r2 = F.run(q)
                self.assertEqual((r2["obligation_states"]["P"], r2["scenarios"][0]["outcomes"]["end_cash"]), ("PAID", sc("0.99999999", m)))


class SavedRouteAndPackage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.d = Desk(self.tmp.name); R.mark_isolated(self.d.root, "test"); self.st = R.ResearchStore(self.d.root)
        self.proj = P.create(self.d, name="EXACT", question="q")

    def test_saved_exact_plan_replays_and_its_package_declares_semantics4(self):
        p = plan(CASES["C2_one_cent_short"], "USD millions"); rec = F.save(self.d, p, F.preview(p)["token"], project=self.proj["id"])
        res = F.run(F.plan_body(rec)); self.assertEqual(F.replay(self.d, rec, res["result_digest"])["status"], "REPRODUCED")
        self.assertEqual(rec["body"]["semantics"], F.SEMANTICS_V4)
        pkg = PP.export3(self.d, P.get(self.d, self.proj["id"]))
        import io, zipfile
        man = json.loads(zipfile.ZipFile(io.BytesIO(pkg)).read("MANIFEST.json"))
        self.assertIn(F.SEMANTICS_V4, man["required_semantics"])
        v = PP.verify3(pkg); self.assertEqual(v["plans"]["state"], "REPRODUCED")
        self.assertEqual([(x["semantics"], x["state"]) for x in v["plans"]["rows"]], [(F.SEMANTICS_V4, "REPRODUCED")])

    def test_a_reader_without_semantics4_refuses_the_package_before_any_replay(self):
        p = plan(CASES["C2_one_cent_short"], "USD millions"); F.save(self.d, p, F.preview(p)["token"], project=self.proj["id"])
        pkg = PP.export3(self.d, P.get(self.d, self.proj["id"]))
        old = PP.SEMANTICS_IMPLEMENTED
        try:
            PP.SEMANTICS_IMPLEMENTED = tuple(x for x in old if x != F.SEMANTICS_V4)
            out = PP.verify3(pkg)
        except DeltaRefusal as exc:
            out = {"refused": exc.code}
        finally:
            PP.SEMANTICS_IMPLEMENTED = old
        self.assertEqual((out["integrity"]["state"], out["integrity"]["code"]), ("REFUSED", "PACKAGE_SCHEMA_UNSUPPORTED"))
        self.assertIn(F.SEMANTICS_V4, out["integrity"]["reason"]); self.assertEqual(out["plans"], {"state": "NOT_RUN"})       # refused before any financial answer


if __name__ == "__main__":
    unittest.main()


# ---------------------------------------------------------------- the product routes (handlers the server calls), EN and FR
import html as _html  # noqa: E402
from v9.delta import authoring as A, desk as K, funding_view as FV, package as PK, practice as PR, question_view as QV, thesis_view as TV  # noqa: E402

U = lambda b: _html.unescape(b.decode() if isinstance(b, bytes) else b)  # noqa: E731


def millions_question_desk(tmp):
    """Fictional ZZEX case in USD millions: opening usable cash 1 at 2026-12-31, a payment of 1.00000001 due 2027-01-02, no other flows."""
    o = PR.init(pathlib.Path(tmp) / "w"); d = K.Desk(o["desk"]); st = TV.store_for(d); TK = "ZZEX"
    case = dict(PR._case(TK, opening="1", obligation="0", ccy="USD", ev={"ob": [], "cash": None}),
                obligations=[{"key": "due", "kind": "scheduled", "label": {"en": "Payment due", "fr": "Paiement exigible"}, "opening_principal": "1.00000001", "schedule": {"2027": "1.00000001"},
                              "maturity": {"dates": {"2027": "2027-01-02"}, "status": "STATED"}, "basis": "fictional"}])
    case["entity"] = TK; case["accounts"][0]["opening"] = {"value": "1", "date": "2026-12-31"}
    spec = PR._spec(TK, case, ccy="USD", opening="1", inflow="0"); spec["spec_digest"] = T.spec_digest(spec)
    T.validate(spec, case); st.save_case(case); st.save(spec, thesis_id=f"{TK}-T1", note=PR.LABEL)
    return d, TK, case


def qform(case, **kw):
    f = {k: "" for k in QV.FIELDS}
    f.update({"company": "ZZEX", "case": w.digest(case), "base": "ZZEX-T1.v1", "tpl": "OBLIGATION", "obl": "due|2027", "op": ">=", "thr": "0", "name": "Pay 1.00000001 due 2027-01-02 (fictional)", "rc_on": "1"})
    f.update(kw); return f


class QuestionRoute(unittest.TestCase):
    def test_new_question_is_exact_and_reports_the_cent_en_fr(self):
        with tempfile.TemporaryDirectory() as t:
            d, tk, case = millions_question_desk(t)
            r = A.save(d, tk, qform(case)); sp = TV.store_for(d).get(r["tid"], r["version"])["spec"]
            self.assertEqual(sp["schema"], T.SPEC_SCHEMA_FULL)                                       # R03-33: a new question is spec/3 (full exact; was spec/2 in R03-32)
            ev = T.evaluate(sp, case, T.engine_assumptions(sp)); dc = ev["checkpoints"][0]["dated"]
            self.assertEqual((dc["state"], dc["unpaid_at_due"], dc["paid_at_due"], dc["holds"], dc["plan"]["semantics"]), ("SHORT_WHEN_DUE", "0.00000001", "1", False, F.SEMANTICS_V4))
            for lang in ("en", "fr"):
                h = U(TV.v_thesis(d, lang, tk, {"tid": [r["tid"]], "v": [str(r["version"])]}, csrf="c"))
                self.assertIn(f'data-precision="{w.PRECISION_FULL}"', h)                                # R03-33: the dated check of a spec/3 question is exact-2; self.assertIn('data-dated-state="SHORT_WHEN_DUE"', h); self.assertIn('data-dated-unpaid="0.00000001"', h)
                self.assertNotIn("data-exact-differs", h)

    def test_a_legacy_question_keeps_its_answer_and_says_the_exact_one_differs(self):
        with tempfile.TemporaryDirectory() as t:
            d, tk, case = millions_question_desk(t)
            r = A.save(d, tk, qform(case, calc_legacy="1")); sp = TV.store_for(d).get(r["tid"], r["version"])["spec"]
            self.assertEqual(sp["schema"], T.SPEC_SCHEMA)
            for lang in ("en", "fr"):
                h = U(TV.v_thesis(d, lang, tk, {"tid": [r["tid"]], "v": [str(r["version"])]}, csrf="c"))
                self.assertIn(f'data-precision="{w.PRECISION_LEGACY}"', h); self.assertIn('data-dated-state="PAID_WHEN_DUE"', h)      # recorded legacy answer, not relabelled
                self.assertIn('data-exact-differs="SHORT_WHEN_DUE:0.00000001"', h)
                q = QV._prefill(d, {"company": [tk], "tid": [r["tid"]], "v": [str(r["version"])]}); self.assertEqual(q["calc_legacy"], ["1"])
                h = U(QV.v_question(d, lang, {"company": [tk], "tid": [r["tid"]], "v": [str(r["version"])]}, csrf="c")); self.assertIn('name="calc_exact"', h)
            r2 = A.save(d, tk, qform(case, calc_legacy="1", calc_exact="1", tid=r["tid"], v=str(r["version"])))      # explicit opt-in: a new version
            st = TV.store_for(d)
            self.assertEqual((st.get(r["tid"], 1)["spec"]["schema"], st.get(r["tid"], r2["version"])["spec"]["schema"]), (T.SPEC_SCHEMA, T.SPEC_SCHEMA_FULL))      # R03-33: the opt-in is spec/3
            q = {k: [v] for k, v in qform(case, calc_legacy="1", calc_exact="1", tid=r["tid"], v="1").items() if v}
            h = U(QV.v_question(d, "en", q, csrf="c")); self.assertIn('data-rev-old="PAID_WHEN_DUE:0"', h); self.assertIn('data-rev-new="SHORT_WHEN_DUE:0.00000001"', h)

    def test_thesis_package_declares_the_exact_engine_and_an_older_reader_refuses_it(self):
        with tempfile.TemporaryDirectory() as t:
            d, tk, case = millions_question_desk(t)
            r = A.save(d, tk, qform(case)); data = PK.from_desk(d, r["tid"], version=r["version"])
            man, _ = PK.open_package(data); self.assertEqual(man["engines"]["thesis_spec"], T.SPEC_SCHEMA_FULL)          # R03-33: a new question is spec/3
            old = PK.ENGINES_KNOWN
            try:
                PK.ENGINES_KNOWN = (PK.ENGINES,)
                with self.assertRaises(DeltaRefusal) as cm:
                    PK.verify(data)
                self.assertEqual(cm.exception.code, "UNSUPPORTED_ENGINE_VERSION")
            finally:
                PK.ENGINES_KNOWN = old
            self.assertIn("components", PK.verify(data))


def fp_form(pid, **kw):
    q = {"pid": [pid], "fp_label": ["EXACT FORM"], "fp_unit": ["USD millions"], "fp_entity": ["ZZ Form Co"], "fp_share_unit": ["shares"], "fp_opening_shares": ["1000"], "fp_asof": ["2027-01-01"], "fp_horizon": ["2027-02-28"],
         "fp_next_none": ["1"], "fp_pl_1_key": ["ops"], "fp_pl_1_amount": ["1"], "fp_pl_1_uses": ["ANY"], "fp_ob_1_id": ["DUE"], "fp_ob_1_date": ["2027-01-03"], "fp_ob_1_amount": ["1.00000001"], "fp_ob_1_use": ["debt"]}
    for k, v in kw.items():
        q[k] = [v]
    return q


class FundingRoute(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        o = PR.init(pathlib.Path(self.tmp.name) / "w"); self.d = K.Desk(o["desk"]); self.pid = P.create(self.d, name="R03-32 exact (fictional)", question="q")["id"]

    def save(self, q, lang="en"):
        plan = FV.bind_contexts(self.d, FV.carry_base(self.d, FV.plan_from_form(q, lang), q))
        tgt = R.ResearchStore(self.d.root).get(q["plan"][0], int(q["rev"][0])) if q.get("plan") else None; tok = F.preview(plan, target=tgt)["token"]     # the same token the preview page issues
        form = {k: v[0] for k, v in q.items()}; form["token"] = tok; form["csrf"] = "c"
        out = FV.post(self.d, "/project/funding/save", form, None, lang, "c"); self.assertEqual(out[0], "redirect", re.findall(r'role="alert">([^<]*)', U(out[2])) if out[0] == "html" else out)
        return R.ResearchStore(self.d.root).current("FUNDING_PLAN")

    def test_new_form_draft_is_exact_and_the_page_shows_the_cent_en_fr(self):
        recs = self.save(fp_form(self.pid)); rec = next(r for r in recs if r["body"]["label"] == "EXACT FORM")
        self.assertEqual(rec["body"]["semantics"], F.SEMANTICS_V4)
        for lang in ("en", "fr"):
            h = U(FV.v_funding(self.d, lang, {"pid": [self.pid], "plan": [rec["id"]]}, "c"))
            self.assertIn(f'data-precision="{w.PRECISION_EXACT}"', h); self.assertIn("0.00000001" if lang == "en" else "0,00000001", h)
            self.assertNotIn("data-exact-differs", h)

    def test_a_legacy_plan_stays_legacy_unless_the_box_is_ticked_and_the_preview_shows_before_after(self):
        legacy = self.save(fp_form(self.pid, fp_semantics=F.SEMANTICS, fp_label="LEGACY"))
        rec = next(r for r in legacy if r["body"]["label"] == "LEGACY"); self.assertEqual(rec["body"]["semantics"], F.SEMANTICS)
        for lang in ("en", "fr"):
            h = U(FV.v_funding(self.d, lang, {"pid": [self.pid], "plan": [rec["id"]]}, "c"))
            self.assertIn(f'data-precision="{w.PRECISION_LEGACY}"', h); self.assertIn('data-exact-differs="', h); self.assertNotIn('data-exact-differs="0"', h)
            ed = U(FV.v_funding(self.d, lang, {"pid": [self.pid], "plan": [rec["id"]], "rev": [str(rec["revision"])], "fpm": ["edit"]}, "c")); self.assertIn('name="fp_exact"', ed)
        q = fp_form(self.pid, fp_semantics=F.SEMANTICS, fp_label="LEGACY", fp_exact="1", plan=rec["id"], rev=str(rec["revision"]), fpm="preview")
        for lang in ("en", "fr"):
            ql = dict(q, fp_ob_1_amount=["1,00000001"]) if lang == "fr" else q                 # the French form takes the French number rule
            h = U(FV.v_funding(self.d, lang, ql, "c"))
            self.assertIn('data-transition="exact"', h); self.assertIn(f'data-precision="{w.PRECISION_EXACT}"', h)
            self.assertIn("0.00000001" if lang == "en" else "0,00000001", h)
        before = R.ResearchStore(self.d.root).get(rec["id"], rec["revision"])
        q.pop("fpm"); recs = self.save(q)
        new = next(r for r in recs if r["id"] == rec["id"])
        self.assertEqual((new["revision"], new["body"]["semantics"], new["body"]["migration"]["semantics_from"]), (rec["revision"] + 1, F.SEMANTICS_V4, F.SEMANTICS))
        self.assertEqual(R.ResearchStore(self.d.root).get(rec["id"], rec["revision"]), before)                 # the recorded version is untouched


# ---------------------------------------------------------------- scaled workbook (template 2) under the exact contract
import io as _io  # noqa: E402
import zipfile as _zf  # noqa: E402
from v9.delta import wbfund as WB  # noqa: E402


def _rezip(data, part, fn):
    z = _zf.ZipFile(_io.BytesIO(data)); bio = _io.BytesIO()
    with _zf.ZipFile(bio, "w", _zf.ZIP_DEFLATED) as o:
        for i in z.infolist():
            b = z.read(i.filename); o.writestr(i.filename, fn(b.decode()).encode() if i.filename == part else b)
    return bio.getvalue()


def _text(data, ref, value):
    def fn(x):
        m = re.search(rf'<c r="{ref}"([^>]*?)(/>|>)', x); keep = re.search(r'\ss="\d+"', m.group(1)) if m else None
        new, n = re.subn(rf'<c r="{ref}"[^>]*?(/>|>.*?</c>)', f'<c r="{ref}"{keep.group(0) if keep else ""} t="inlineStr"><is><t xml:space="preserve">{value}</t></is></c>', x, count=1, flags=re.S)
        assert n == 1; return new
    return _rezip(data, "xl/worksheets/sheet1.xml", fn)


class ScaledWorkbookExact(unittest.TestCase):
    """Fictional: opening 15, equity 4.99999999 on day 2, payment 20 on day 3 (USD millions): one cent short, stated before the run."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.d = Desk(self.tmp.name); R.mark_isolated(self.d.root, "test"); self.st = R.ResearchStore(self.d.root); self.proj = P.create(self.d, name="WB exact", question="q")
        p = F._base("R03-32 workbook exact", semantics=F.SEMANTICS_V4, money_unit="USD millions", share_unit="shares", opening={"as_of": F._d(1), "pools": [F._pool("15")]},
                    obligations=[F._ob("DUE20", 3, "20")], actions=[F._eq("EQ10", 2, "4.99999999", price="1")])
        self.plan = F.save(self.d, p, F.preview(p)["token"], project=self.proj["id"])
        folder = pathlib.Path(self.tmp.name) / "exports"; self.ex = WB.export(self.d, self.plan, project=self.proj["id"], editable=["EQ10"], lang="en", folder=folder)
        self.data = (folder / self.ex["body"]["file"]).read_bytes(); self.cell = self.ex["body"]["allowlist"][0]["cell"].split("!")[1]

    def test_export_record_carries_the_contract_and_the_base_is_one_cent_short(self):
        b = self.ex["body"]; self.assertEqual((b["semantics"], b["template"], b["scale_contract"]["conversion"]), (F.SEMANTICS_V4, "yuclaw.funding-plan-workbook/2", "NONE"))
        r0 = F.run(F.plan_body(self.plan)); x = r0["scenarios"][0]["outcomes"]["obligations"][0]
        self.assertEqual((x["state"], x["paid"], x["unpaid"]), ("SHORT_WHEN_DUE", "19.99999999", "0.00000001"))

    def test_edit_preview_save_reopen_and_recipient_replay(self):
        for value, state, unpaid, end in (("5", "PAID", "0", "0"), ("4.99999998", "SHORT_WHEN_DUE", "0.00000002", "0"), ("5.00000001", "PAID", "0", "0.00000001")):
            with self.subTest(value=value):
                data = _text(self.data, self.cell, value); ins = WB.inspect(self.d, data, "returned.xlsx", project=self.proj["id"])
                self.assertEqual(ins["state"], "PREVIEW", ins.get("problems")); self.assertEqual(ins["result"]["new"]["precision"], w.PRECISION_EXACT)
                self.assertEqual((ins["result"]["new"]["end_cash"], ins["result"]["new"]["states"]["DUE20"]), (end, state))
                if value != "5":
                    continue
                res = WB.save(self.d, ins, ins["preview_id"], project=self.proj["id"], data=data); ch = F.plan_body(self.st.get(res["child"]["id"]))
                self.assertEqual((ch["semantics"], ch["actions"][0]["gross"], ch["derived_from"]["scale_contract"]["money_unit"]), (F.SEMANTICS_V4, "5", "USD millions"))
                rr = F.run(ch); self.assertEqual((rr["precision"], rr["obligation_states"]["DUE20"], rr["scenarios"][0]["outcomes"]["end_cash"]), (w.PRECISION_EXACT, "PAID", "0"))
                pkg = PP.export3(self.d, P.get(self.d, self.proj["id"])); v = PP.verify3(pkg)
                self.assertEqual(v["plans"]["state"], "REPRODUCED"); rows = {r_["plan"]: r_ for r_ in v["plans"]["rows"]}
                row = rows[f'{res["child"]["id"]}@{res["child"]["revision"]}']
                self.assertEqual((row["state"], row["semantics"], row["money_unit"], row["workbook_scale_contract"]["state"]), ("REPRODUCED", F.SEMANTICS_V4, "USD millions", "CONSISTENT"))

    def test_nine_decimals_still_refused_before_any_answer(self):
        before = (self.d.root / "review/research.jsonl").read_bytes()
        ins = WB.inspect(self.d, _text(self.data, self.cell, "4.999999999"), "returned.xlsx", project=self.proj["id"])
        self.assertEqual(ins["state"], "REFUSED"); self.assertIn("WB_PRECISION", [x["code"] for x in ins["problems"] + ins["refusals"]])
        self.assertEqual(before, (self.d.root / "review/research.jsonl").read_bytes())
