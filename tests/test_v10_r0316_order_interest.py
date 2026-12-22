"""R03-16 Stage A (R16-R01, R16-R02, part of R16-E01): resolved same-day precedence, the interest-scope guard and typed transfers,
driven by the FROZEN literal contract tests/fixtures/r0316/FIXTURE_CONTRACT_R03_16_v1.json (F01-F03). Expectations are read from
the contract, never restated here; a failing expectation is a product defect, not a reason to edit the contract."""
import copy
import hashlib
import json
import pathlib
import tempfile
import unittest

from v9.delta import fplan as F
from v9.delta.contracts import DeltaRefusal

HERE = pathlib.Path(__file__).parent
CONTRACT = HERE / "fixtures/r0316/FIXTURE_CONTRACT_R03_16_v1.json"
FROZEN_SHA = "0a62242d6eeb6512e762cfb6bf38ef58594a64fb3d338b4f093d96a8d3222eb9"
C = json.loads(CONTRACT.read_text())["fixtures"]


def case(fx, name):
    return copy.deepcopy(C[fx]["cases"][name])


def ob(res, oid, scen=0):
    return next(x for x in res["scenarios"][scen]["outcomes"]["obligations"] if x["id"] == oid)


class Desk:
    """A minimal desk handle (an isolated temporary directory), as in the R03-15 tests."""
    def __init__(self, root):
        self.root = pathlib.Path(root)


def refused(plan):
    try:
        F.run(plan)
    except DeltaRefusal as e:
        return e.code
    return None


class Contract(unittest.TestCase):
    def test_contract_is_the_frozen_bytes(self):
        self.assertEqual(hashlib.sha256(CONTRACT.read_bytes()).hexdigest(), FROZEN_SHA)


class F01Precedence(unittest.TestCase):
    def test_selected_order_contradicted_by_an_edge_refuses_before_calculation_and_save(self):
        c = case("F01", "receipts_first_contradicted")
        self.assertEqual(refused(c["plan"]), c["expect"]["refused"])
        with tempfile.TemporaryDirectory() as d:
            desk = Desk(d)
            with self.assertRaises(DeltaRefusal) as cm:
                F.save(desk, c["plan"], "any-token")
            self.assertEqual(cm.exception.code, "FPLAN_ORDER_CONTRADICTION")

    def test_unknown_order_keeps_only_the_compatible_named_scenario_and_shows_the_excluded_one(self):
        c = case("F01", "unknown_keeps_payments_first"); r = F.run(c["plan"]); x = c["expect"]
        self.assertEqual(r["orders_tested"], x["orders_tested"])
        self.assertEqual(sorted(r["orders_excluded"]), sorted(x["orders_excluded"]))
        self.assertIn("R after P", r["orders_excluded"]["RECEIPTS_FIRST"])
        p = ob(r, "P"); self.assertEqual((p["paid"], p["unpaid"]), (x["P"]["paid"], x["P"]["unpaid"]))
        self.assertEqual(r["scenarios"][0]["outcomes"]["end_cash"], x["end_cash"])

    def test_p_after_r_under_receipts_first(self):
        c = case("F01", "p_after_r_receipts_first"); r = F.run(c["plan"]); x = c["expect"]
        self.assertEqual(r["orders_tested"], x["orders_tested"]); p = ob(r, "P")
        self.assertEqual((p["paid"], p["unpaid"], r["scenarios"][0]["outcomes"]["end_cash"]), (x["P"]["paid"], x["P"]["unpaid"], x["end_cash"]))

    def test_unknown_self_cross_date_and_cycle_references_refuse(self):
        for k in ("unknown_reference", "self_edge", "cross_date_edge", "cycle"):
            c = case("F01", k)
            self.assertEqual(refused(c["plan"]), c["expect"]["refused"], k)

    def test_an_action_reference_resolves_to_its_principal_component_not_by_prefix(self):
        c = case("F01", "interest_prefix_not_boundary"); r = F.run(c["plan"]); x = c["expect"]
        row = r["ordering"]["resolution"][0]
        self.assertEqual(row["earlier"], x["edge_resolution"]["D1"]); self.assertEqual(row["status"], "APPLIED")
        for nb in x["not_in_boundary"]:
            self.assertNotIn(nb, row["earlier"])
        self.assertEqual(r["orders_tested"], x["orders_tested"]); self.assertEqual(ob(r, "P")["paid"], x["P"]["paid"])
        p2 = copy.deepcopy(c["plan"]); p2["ordering"]["precedence"] = c["and"]["precedence"]
        self.assertEqual(refused(p2), c["and"]["expect_refused"])

    def test_three_event_interleaving_is_order_dependent_never_a_universal_shortfall(self):
        c = case("F01", "three_event_interleaving"); r = F.run(c["plan"]); x = c["expect"]
        self.assertEqual(r["orders_tested"], x["orders_tested"]); self.assertIn("RECEIPTS_FIRST", r["orders_excluded"])
        self.assertEqual(ob(r, "P1")["unpaid"], x["named"]["P1"]["unpaid"]); self.assertEqual(ob(r, "P2")["unpaid"], x["named"]["P2"]["unpaid"])
        self.assertEqual(r["scenarios"][0]["outcomes"]["end_cash"], x["named"]["end_cash"])
        ce = x["edge_consistent_counterexample"]
        tested = {tuple(o["order"]): o for row in r["interleavings"] for o in row["orders"]}
        o = tested[tuple(ce["order"])]
        self.assertEqual(o["per_payment"]["P1"]["unpaid"], ce["P1"]["unpaid"]); self.assertEqual(o["per_payment"]["P2"]["paid"], ce["P2"]["paid"])
        self.assertEqual(o["end_cash"], ce["end_cash"])
        self.assertEqual(r["obligation_states"]["P2"], "ORDER_DEPENDENT")
        self.assertEqual(r["obligation_states"]["P1"], "SHORT_WHEN_DUE")       # short in every edge-consistent order of the day
        self.assertIn("other edge-consistent orders exist", " ".join(r["claim"]["limits"]))
        self.assertEqual(r["claim"]["state"], "NOT_SHOWN")

    def test_compound_fee_components(self):
        r = F.run(case("F01", "fee_post_disbursement")["plan"])
        for s in r["scenarios"]:
            self.assertEqual(s["outcomes"]["end_cash"], "8"); self.assertEqual(ob(r, "D:fee")["paid"], "2")
            self.assertLess(s["outcomes"]["effective_sequence"].index("D:receipt"), s["outcomes"]["effective_sequence"].index("D:fee"))
        self.assertIn("PAYMENTS_FIRST", r["orders_tested"])                    # the post-disbursement fee follows its receipt even then
        r = F.run(case("F01", "fee_withheld")["plan"])
        self.assertEqual(r["scenarios"][0]["outcomes"]["end_cash"], "8"); self.assertEqual(r["scenarios"][0]["outcomes"]["obligations"], [])
        r = F.run(case("F01", "fee_pre_disbursement")["plan"])
        for n in range(len(r["scenarios"])):
            self.assertEqual(ob(r, "D:fee", n)["unpaid"], "2"); self.assertEqual(r["scenarios"][n]["outcomes"]["end_cash"], "10")
        r = F.run(case("F01", "fee_timing_unknown")["plan"])
        self.assertEqual(r["obligation_states"]["D:fee"], "ORDER_DEPENDENT"); self.assertEqual(r["claim"]["state"], "NOT_SHOWN")

    def test_effective_order_is_verified_against_every_edge(self):
        r = F.run(case("F01", "p_after_r_receipts_first")["plan"])
        seq = r["scenarios"][0]["outcomes"]["effective_sequence"]; self.assertLess(seq.index("R"), seq.index("P"))


class F02InterestScope(unittest.TestCase):
    def test_principal_dependent_interest_after_a_decrease_is_not_kept_or_invented(self):
        c = case("F02", "principal_dependent_after_decrease"); r = F.run(c["plan"]); x = c["expect"]
        i1 = ob(r, "I1"); self.assertEqual((i1["due"], i1["state"]), (x["I1"]["amount"], x["I1"]["state"]))
        i2 = ob(r, "I2"); self.assertIsNone(i2["due"]); self.assertEqual(i2["amount_state"], x["I2"]["amount_state"])
        for v in x["I2"]["not"]:
            self.assertNotEqual(i2["due"], v)
        self.assertEqual(r["claim"]["state"], x["claim"])

    def test_unknown_and_missing_bases_are_unknown_never_fixed(self):
        for k in ("unknown_basis_after_decrease", "missing_basis_is_unknown"):
            r = F.run(case("F02", k)["plan"]); self.assertIsNone(ob(r, "I2")["due"], k)
        sc = next(x for x in F.run(case("F02", "missing_basis_is_unknown")["plan"])["interest_scope"] if x["item"] == "I2")
        self.assertEqual((sc["basis"], sc["basis_origin"]), ("UNKNOWN", "NOT_STATED"))

    def test_fixed_stated_cash_keeps_its_value_and_origin(self):
        c = case("F02", "fixed_stated_cash"); r = F.run(c["plan"]); x = c["expect"]["I2"]
        self.assertEqual((ob(r, "I2")["due"], ob(r, "I2")["state"]), (x["amount"], x["state"]))
        sc = next(s for s in r["interest_scope"] if s["item"] == "I2"); self.assertEqual((sc["basis"], sc["basis_origin"]), (x["basis"], x["origin"]))

    def test_same_day_change_increase_and_full_retirement(self):
        r = F.run(case("F02", "same_day_change")["plan"]); self.assertEqual(ob(r, "I2")["amount_state"], "UNRESOLVED_SAME_DAY_PRINCIPAL_CHANGE")
        r = F.run(case("F02", "principal_increase")["plan"]); self.assertEqual(ob(r, "IF")["amount_state"], "UNRESOLVED_PRINCIPAL_CHANGED")
        c = case("F02", "full_retirement"); r = F.run(c["plan"])
        self.assertEqual(ob(r, "I2")["state"], c["expect"]["I2"]["state"]); self.assertIsNone(ob(r, "I2")["paid"])
        self.assertNotIn("I2", [k["item"] for k in r["kept_out"]])               # never silently dropped
        self.assertIn("MODEL_INPUT_CONFLICT:I2", r["claim"]["reasons"])
        r = F.run(case("F02", "full_retirement_fixed")["plan"])
        self.assertEqual((ob(r, "I2")["due"], ob(r, "I2")["state"]), ("5", "PAID"))
        self.assertEqual(next(s for s in r["interest_scope"] if s["item"] == "I2")["state"], "FIXED_STATED_CASH_AFTER_FULL_RETIREMENT")

    def test_shared_cash_consequence_and_conditional_examples(self):
        c = case("F02", "shared_cash"); r = F.run(c["plan"]); x = c["expect"]
        self.assertIsNone(ob(r, "A")["due"]); b = ob(r, "B")
        self.assertEqual((b["due"], b["state"], b["paid"]), (x["B"]["due"], x["B"]["state"], x["B"]["paid"]))
        self.assertIsNone(r["scenarios"][0]["outcomes"]["end_cash"])
        self.assertEqual(r["scenarios"][0]["outcomes"]["first_unresolved"]["id"], "A")
        for k, exp in x["conditional"].items():
            v = k.split("=")[1]; rc = F.conditional(c["plan"], {"A": v}); bb = ob(rc, "B")
            self.assertEqual((bb["paid"], bb["unpaid"]), (exp["B"]["paid"], exp["B"]["unpaid"]), k)
            if "end_cash" in exp:
                self.assertEqual(rc["scenarios"][0]["outcomes"]["end_cash"], exp["end_cash"])
            self.assertEqual(rc["claim"]["state"], "NOT_SHOWN"); self.assertIn("CONDITIONAL_EXAMPLE_NOT_A_COMPLETE_STATEMENT", rc["claim"]["reasons"])

    def test_unresolved_cash_propagates_through_a_transfer_but_not_to_a_disjoint_lot(self):
        c = case("F02", "shared_cash_through_transfer"); r = F.run(c["plan"]); x = c["expect"]
        self.assertEqual(ob(r, "B")["state"], x["B"]["state"])
        t = next(t for t in r["scenarios"][0]["outcomes"]["transfers"] if t["id"] == "T"); self.assertIsNone(t["moved"])
        cc = ob(r, "C"); self.assertEqual((cc["state"], cc["paid"]), (x["C"]["state"], x["C"]["paid"]))
        self.assertIn("not eligible for the unresolved outflow", cc["disjoint_proof"]["statement"])
        for k, exp in x["conditional"].items():
            bb = ob(F.conditional(c["plan"], {"A": k.split("=")[1]}), "B"); self.assertEqual((bb["paid"], bb["unpaid"]), (exp["B"]["paid"], exp["B"]["unpaid"]))

    def test_conditional_example_is_never_saved_as_a_plan(self):
        p = case("F02", "shared_cash")["plan"]; p["conditional_values"] = {"A": "0"}
        with tempfile.TemporaryDirectory() as d:
            tok = F.preview(p)["token"]
            with self.assertRaises(DeltaRefusal):
                F.save(Desk(d), p, tok)


class F03Restrictions(unittest.TestCase):
    def test_label_change_retains_restrictions(self):
        c = case("F03", "retain_label_change"); r = F.run(c["plan"]); o = r["scenarios"][0]["outcomes"]
        self.assertEqual((ob(r, "C")["paid"], ob(r, "C")["unpaid"]), (c["expect"]["C"]["paid"], c["expect"]["C"]["unpaid"]))
        self.assertEqual(o["end_by_lot"]["ZZ Fixture Co|equipment"], c["expect"]["equipment_cash"])

    def test_explicit_hypothetical_release_is_computed_and_visibly_hypothetical(self):
        c = case("F03", "explicit_release"); r = F.run(c["plan"]); o = r["scenarios"][0]["outcomes"]
        self.assertEqual((ob(r, "C")["paid"], ob(r, "C")["unpaid"]), (c["expect"]["C"]["paid"], c["expect"]["C"]["unpaid"]))
        self.assertEqual(o["end_by_lot"]["ZZ Fixture Co|equipment"], c["expect"]["equipment_cash"])
        self.assertNotIn("ZZ Fixture Co|ANY", o["end_by_lot"])
        self.assertEqual(r["transfers"][0]["release_basis"], "HYPOTHETICAL")
        self.assertTrue(any("hypothetical release" in lim for lim in r["claim"]["limits"]))

    def test_unknown_release_authority_or_entity_is_not_computed(self):
        for k in ("unknown_release_authority", "unknown_entity"):
            r = F.run(case("F03", k)["plan"]); cc = ob(r, "C")
            self.assertIsNone(cc["paid"], k); self.assertNotEqual((cc["paid"], cc["unpaid"]), ("5", "5"))
            self.assertEqual(r["claim"]["state"], "NOT_SHOWN")

    def test_cross_currency_transfer_is_refused(self):
        self.assertEqual(refused(case("F03", "cross_currency")["plan"]), "FPLAN_TRANSFER_CURRENCY")

    def test_same_day_release_and_coupon(self):
        r = F.run(case("F03", "same_day_release_before")["plan"]); self.assertEqual(ob(r, "C")["paid"], "5")
        self.assertEqual(r["scenarios"][0]["outcomes"]["end_by_lot"]["ZZ Fixture Co|coupon"], "0")
        r = F.run(case("F03", "same_day_release_after")["plan"]); self.assertEqual(ob(r, "C")["unpaid"], "5")
        self.assertEqual(r["scenarios"][0]["outcomes"]["end_by_lot"]["ZZ Fixture Co|coupon"], "5")
        r = F.run(case("F03", "same_day_release_unordered")["plan"])
        self.assertEqual(r["obligation_states"]["C"], "ORDER_DEPENDENT"); self.assertEqual(r["claim"]["state"], "NOT_SHOWN")
        self.assertEqual(r["ordering"]["transfer_placements"], ["BEFORE_PAYMENTS", "AFTER_PAYMENTS"])


class LegacySemantics(unittest.TestCase):
    """R03-15 records replay under their recorded semantics/1 with the known-limit wording; nothing is reclassified."""
    def test_v1_plan_runs_the_recorded_semantics_with_known_limits(self):
        p = F.fixture("K01"); self.assertEqual(p["semantics"], F.SEMANTICS_V1)
        r = F.run(p); self.assertEqual(r["semantics"], F.SEMANTICS_V1); self.assertTrue(r["known_limits"])
        self.assertNotIn("ordering", r)

    def test_v1_contradiction_is_reproduced_as_recorded_not_refused(self):
        p = case("F01", "receipts_first_contradicted")["plan"]; p["semantics"] = F.SEMANTICS_V1
        r = F.run(p); self.assertEqual(r["orders_tested"], ["RECEIPTS_FIRST"]); self.assertEqual(ob(r, "P")["unpaid"], "10")

    def test_v1_save_and_replay_reproduce_and_opt_in_migration_is_a_new_version(self):
        with tempfile.TemporaryDirectory() as d:
            desk = Desk(d); p = F.fixture("K02staged"); pv = F.preview(p)
            rec = F.save(desk, p, pv["token"]); self.assertEqual(rec["body"]["semantics"], F.SEMANTICS_V1)
            self.assertEqual(F.replay(desk, rec, pv["result"]["result_digest"])["status"], "REPRODUCED")
            m = F.migrate_v1(F.plan_body(rec)); self.assertEqual(m["semantics"], F.SEMANTICS)
            rec2 = F.save(desk, m, F.preview(m, target=rec)["token"], parent=rec)
            self.assertEqual(rec2["body"]["semantics"], F.SEMANTICS); self.assertEqual(rec2["revision"], rec["revision"] + 1)
            old = F.plan_body(__import__("v9.delta.research", fromlist=["x"]).ResearchStore(desk.root).get(rec["id"], rec["revision"]))
            self.assertEqual(F.run(old)["result_digest"], pv["result"]["result_digest"])   # the old version still replays as recorded

    def test_unsupported_semantics_refuses(self):
        p = F.fixture("K01"); p["semantics"] = "yuclaw.fplan-semantics/9"
        with self.assertRaises(DeltaRefusal):
            F.run(p)


class SurfacesShareTheProjection(unittest.TestCase):
    def test_projection_and_comparison_keep_unresolved_states(self):
        p = case("F02", "shared_cash")["plan"]; r = F.run(p); pj = F.projection(p, r)
        self.assertEqual(pj["outcome"]["obligation_states"]["B"], "UNRESOLVED_FUNDING_DEPENDS_ON_UNKNOWN_AMOUNT")
        self.assertIn("interest_scope", pj["outcome"]); self.assertEqual(pj["outcome"]["claim"]["state"], "NOT_SHOWN")
        cmp_ = F.compare([p, case("F02", "fixed_stated_cash")["plan"]])
        col = cmp_["columns"][0]; self.assertIsNone(col["per_obligation"]["B"]["paid"]); self.assertIsNone(col["end_cash"])


if __name__ == "__main__":
    unittest.main()
