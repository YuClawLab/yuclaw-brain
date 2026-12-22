"""R03-15 S1/S2: dated funding plans and fixed mixed settlement against the frozen fixture contract (K01-K09).
Expected values are read from tests/fixtures/r0315/FIXTURE_CONTRACT_R03_15_v1.json (literal, frozen before implementation)."""
import json
import pathlib
import tempfile
import unittest

from v9.delta import fplan as F, research as R
from v9.delta.contracts import DeltaRefusal

C = json.loads((pathlib.Path(__file__).parent / "fixtures/r0315/FIXTURE_CONTRACT_R03_15_v1.json").read_text())["fixtures"]


def ob(res, oid, scen=0):
    xs = [x for x in res["scenarios"][scen]["outcomes"]["obligations"] if x["id"] == oid]
    assert xs, f"no outcome for {oid}"
    return xs[0]


def scen(res, name):
    xs = [s for s in res["scenarios"] if s["name"].startswith(name)]
    assert xs, f"no scenario {name}"
    return xs[0]


class Desk:
    def __init__(self, root):
        self.root = pathlib.Path(root)


class K01Partial(unittest.TestCase):
    def test_partial_application_and_history(self):
        e = C["K01"]["expected"]; r = F.run(F.fixture("K01"))
        p20, p4 = ob(r, "P20"), ob(r, "P4")
        self.assertEqual((p20["paid"], p20["unpaid"]), (e["first_payment"]["paid"], e["first_payment"]["unpaid"]))
        rows = r["scenarios"][0]["outcomes"]["rows"]
        self.assertEqual(next(x for x in rows if x["id"] == "P20")["total_cash_after"], e["first_payment"]["cash_after"])
        self.assertEqual(next(x for x in rows if x["id"] == "R5")["total_cash_after"], e["cash_after_receipt"])
        self.assertEqual((p4["paid"], p4["unpaid"]), (e["second_payment"]["paid"], e["second_payment"]["unpaid"]))
        for s in r["scenarios"]:
            self.assertEqual(s["outcomes"]["end_cash"], e["end_cash"]); self.assertEqual(s["outcomes"]["unpaid_total"], e["unpaid_total_end"])
            self.assertEqual(s["outcomes"]["arithmetic_balance"], e["arithmetic_balance"])
        self.assertEqual(r["obligation_states"]["P20"], "SHORT_WHEN_DUE")            # the later receipt does not cure it
        self.assertNotIn("default", json.dumps(r["obligation_states"]).lower())
        self.assertEqual(r["claim"]["state"], "NOT_SHOWN")


class K02K03K04Capacity(unittest.TestCase):
    def test_k02_staged_non_revolving(self):
        e = C["K02"]["expected"]
        r = F.run(F.fixture("K02")); self.assertEqual(r["scenarios"][0]["outcomes"]["end_cash"], e["after_draw_20_and_payment_25"]["cash"])
        self.assertEqual(r["scenarios"][0]["capacity"]["F"]["end_available"], e["after_draw_20_and_payment_25"]["capacity_remaining"])
        bad = F.run(F.fixture("K02:second15")); self.assertEqual(bad["state"], "INVALID"); self.assertEqual([p["code"] for p in bad["problems"]], ["CAPACITY_EXCEEDED"])
        self.assertEqual(bad["scenarios"], []); self.assertEqual(bad["claim"]["state"], "NOT_SHOWN")
        st = F.run(F.fixture("K02:staged"))
        self.assertEqual(st["scenarios"][0]["outcomes"]["end_cash"], e["draw_10_plus_equity_net_5_before_payment_20"]["end_cash"]); self.assertEqual(st["obligation_states"]["P20"], "PAID")
        late = F.run(F.fixture("K02:equity_late")); p = ob(late, "P20")
        self.assertEqual((p["paid"], p["unpaid"]), (e["equity_after_payment_20"]["paid"], e["equity_after_payment_20"]["unpaid"]))
        self.assertEqual(late["scenarios"][0]["outcomes"]["end_cash"], e["equity_after_payment_20"]["later_cash"]); self.assertEqual(late["obligation_states"]["P20"], "SHORT_WHEN_DUE")
        rp = F.run(F.fixture("K02:repay5")); f = rp["scenarios"][0]["capacity"]["F"]
        self.assertEqual(f["end_available"], e["repayment_5_branch"]["capacity_remaining"]); self.assertFalse(f["rows"][-1]["availability_restored"])

    def test_k03_gross_net_fee(self):
        e = C["K03"]["expected"]; r = F.run(F.fixture("K03")); row = r["scenarios"][0]["capacity"]["F"]["rows"][0]
        self.assertEqual((row["fee"], row["net_receipt"], row["available_after"], row["outstanding_after"]), (e["fee_withheld"], e["cash_receipt"], e["capacity_remaining"], e["outstanding_principal"]))
        self.assertNotEqual(row["available_after"], e["capacity_remaining_not"])
        self.assertEqual(r["scenarios"][0]["outcomes"]["end_cash"], e["end_cash"])

    def test_k04_revolver_expiry_expected_close(self):
        e = C["K04"]["expected"]; r = F.run(F.fixture("K04")); f = r["scenarios"][0]["capacity"]["R"]
        self.assertEqual((f["end_outstanding"], f["end_available"]), (e["outstanding"], e["available"])); self.assertTrue(f["rows"][-1]["availability_restored"])
        self.assertEqual(F.run(F.fixture("K04:draw16"))["problems"][0]["code"], "CAPACITY_EXCEEDED")
        ex = F.run(F.fixture("K04:expired")); self.assertEqual(ex["state"], "INVALID"); self.assertEqual(ex["problems"][0]["code"], "FACILITY_EXPIRED")
        unc = F.run(F.fixture("K04:expected")); self.assertIn({"item": "D20", "reason": "EXPECTED_CLOSE_NOT_CONFIRMED"}, unc["kept_out"]); self.assertEqual(unc["obligation_states"]["P25"], "SHORT_WHEN_DUE")
        sel = F.run(F.fixture("K04:expected_selected")); self.assertEqual(sel["obligation_states"]["P25"], "PAID")

    def test_unknown_rule_and_unconfirmed_supply_nothing(self):
        p = F.fixture("K03"); p["facilities"][0]["kind"] = "UNKNOWN"
        self.assertEqual(F.run(p)["problems"][0]["code"], "AVAILABILITY_RULE_UNKNOWN")
        p = F.fixture("K03"); p["facilities"][0]["confirmed"] = False
        self.assertEqual(F.run(p)["problems"][0]["code"], "AVAILABILITY_UNCONFIRMED")
        p = F.fixture("K03"); p["facilities"][0]["capacity"] = None
        self.assertEqual(F.run(p)["problems"][0]["code"], "CAPACITY_NOT_STATED")


class K05Restricted(unittest.TestCase):
    def test_restricted_receipt(self):
        e = C["K05"]["expected"]
        for v in ("K05", "K05:samelabel"):
            r = F.run(F.fixture(v)); c = ob(r, "C25"); lots = r["scenarios"][0]["outcomes"]["end_by_lot"]
            self.assertEqual((c["paid"], c["unpaid"]), (e["coupon_paid"], e["coupon_unpaid"]))
            self.assertEqual((lots["ZZ Example Co|equipment"], lots["ZZ Example Co|ANY"]), (e["equipment_cash"], e["unrestricted_cash"]))
            self.assertEqual(r["scenarios"][0]["outcomes"]["arithmetic_balance"], e["arithmetic_aggregate"]); self.assertEqual(r["claim"]["state"], "NOT_SHOWN")
        u = F.run(F.fixture("K05:unknown"))
        self.assertEqual(u["obligation_states"]["C25"], "NOT_DETERMINED_ELIGIBILITY_UNKNOWN"); self.assertIn("RECEIPT_ELIGIBILITY_UNKNOWN", u["claim"]["reasons"])
        self.assertEqual(ob(u, "C25")["paid"], "10")                                   # unknown uses never paid the coupon

    def test_entity_mismatch_is_not_eligible(self):
        p = F.fixture("K05"); p["receipts"][0]["permitted_uses"] = ["coupon"]; p["receipts"][0]["entity"] = "Subsidiary B"
        self.assertEqual(ob(F.run(p), "C25")["unpaid"], "15")


class K06SameDay(unittest.TestCase):
    def test_two_orders_and_unknown(self):
        e = C["K06"]["expected"]; r = F.run(F.fixture("K06"))
        rf, pf = scen(r, "RECEIPTS_FIRST"), scen(r, "PAYMENTS_FIRST")
        self.assertEqual((ob(r, "P20", r["scenarios"].index(rf))["paid"], rf["outcomes"]["end_cash"]), (e["receipts_first"]["paid"], e["receipts_first"]["end_cash"]))
        p = ob(r, "P20", r["scenarios"].index(pf))
        self.assertEqual((p["paid"], p["unpaid"], pf["outcomes"]["end_cash"]), (e["payments_first"]["paid"], e["payments_first"]["unpaid"], e["payments_first"]["end_cash"]))
        self.assertEqual(r["obligation_states"]["P20"], "ORDER_DEPENDENT"); self.assertEqual(r["claim"]["state"], "NOT_SHOWN")

    def test_same_day_priority_unknown(self):
        e = C["K06"]["expected"]; r = F.run(F.fixture("K06:two")); g = r["same_day"][0]
        self.assertEqual(g["day_shortfall"], e["two_payments_daily_shortfall"]); self.assertEqual(g["which_payment_is_short"], "UNRESOLVED_PRIORITY_UNKNOWN")
        self.assertEqual({r["obligation_states"]["A"], r["obligation_states"]["B"]}, {"DAY_SHORTFALL_PRIORITY_UNKNOWN"})
        h = F.run(F.fixture("K06:hetero")); self.assertEqual(h["same_day"][0]["which_payment_is_short"], "ALLOCATION_UNCERTAIN"); self.assertFalse(h["same_day"][0]["homogeneous_pool"])

    def test_cycle_and_bounded_permutations(self):
        e = C["K06"]["expected"]
        with self.assertRaises(DeltaRefusal) as cm:
            F.run(F.fixture("K06:cycle"))
        self.assertEqual(cm.exception.code, "FPLAN_ORDER_CYCLE")
        import itertools
        seen = []
        real = itertools.permutations

        def counting(xs, *a):
            for p in real(xs, *a):
                seen.append(1); yield p
        try:
            itertools.permutations = counting
            g = F.run(F.fixture("K06:eight"))["same_day"][0]
        finally:
            itertools.permutations = real
        self.assertEqual(g["permutations_total"], e["eight_payment_permutations_total"]); self.assertEqual(g["tested"] + g["untested"], 40320)
        self.assertLessEqual(len(seen), F.MAX_SAMEDAY_ORDERS)


class K07K08Settlement(unittest.TestCase):
    def test_k07_fixed_split(self):
        e = C["K07"]["expected"]; r = F.run(F.fixture("K07")); s0 = r["scenarios"][0]
        self.assertEqual(s0["outcomes"]["end_cash"], e["end_cash"]); self.assertEqual((r["shares"]["issued"], r["shares"]["after"]), (e["shares_issued"], e["shares_after"]))
        row = s0["principal"]["CV"]["rows"][0]
        self.assertEqual(row["retired"], e["retired_principal"]); self.assertEqual(row["conversion_cash_receipt"], e["conversion_cash_receipt"])
        self.assertFalse(any(x["kind"] == "receipt" for x in s0["outcomes"]["rows"]))  # no invented conversion receipt
        self.assertEqual(row["basis"], "HYPOTHETICAL_FIXED_SPLIT")

    def test_k07_dated_sequence_over_and_unfunded(self):
        e = C["K07"]["expected"]; r = F.run(F.fixture("K07:sequence")); rows = r["scenarios"][0]["principal"]["CV"]["rows"]
        self.assertEqual([x["date"] for x in rows], [e["dated_sequence"]["convert_18_day"], e["dated_sequence"]["redeem_12_day"]])
        self.assertEqual(r["scenarios"][0]["principal"]["CV"]["end_outstanding"], "0"); self.assertEqual(r["state"], "COMPUTED")
        o = F.run(F.fixture("K07:over")); self.assertEqual(o["state"], "INVALID"); self.assertEqual(o["problems"][0]["code"], "OVER_RETIREMENT")
        u = F.run(F.fixture("K07:unfunded")); s0 = u["scenarios"][0]
        self.assertEqual(s0["unexecuted"], ["MX"]); self.assertEqual(s0["principal"]["CV"]["end_outstanding"], "30"); self.assertEqual(u["shares"]["issued"], "0")
        self.assertIn("CV:maturity", u["obligation_states"])                         # later obligation not erased
        self.assertEqual(ob(u, "CV:maturity")["due"], "30")

    def test_partial_needs_permission_and_pik_refused(self):
        r = F.run(F.fixture("K07:nopartial")); self.assertEqual(r["blocked"][0]["code"], "PARTIAL_SETTLEMENT_POLICY_MISSING"); self.assertEqual(r["claim"]["state"], "NOT_SHOWN")
        k = F.run(F.fixture("K07:pik")); self.assertEqual(k["blocked"][0]["code"], "UNSUPPORTED_CONTRACT_FEATURE"); self.assertIn("in kind", k["blocked"][0]["detail"])

    def test_pro_rata_only_with_explicit_rule(self):
        p = F.fixture("K07:unfunded"); p["instruments"][0]["partial_funding_rule"] = {"kind": "PRO_RATA", "basis": "ASSUMPTION"}
        p["instruments"][0]["conversion"] = None; p["actions"][0] = {"id": "RD", "kind": "REDEEM", "instrument": "CV", "principal": "30", "date": "2026-12-03", "use": "debt", "entity": F.E0, "origin": "ASSUMPTION"}
        r = F.run(p); row = r["scenarios"][0]["principal"]["CV"]["rows"][0]
        self.assertEqual(row["state"], "PARTLY_EXECUTED_PRO_RATA"); self.assertEqual(row["retired"], "5")

    def test_k08_source_form(self):
        e = C["K08"]["expected"]
        r = F.run(F.fixture("K08")); self.assertEqual(r["blocked"][0]["exact_single_shares"], e["exact_shares"]); self.assertEqual(r["claim"]["state"], "NOT_SHOWN")
        fl = F.run(F.fixture("K08:price_floor")); d = fl["shares"]["events"][0]["derivation"]
        self.assertEqual((fl["shares"]["issued"], d["fraction"]), (e["floor_shares_if_stated"], e["fraction_remainder"]))
        rate = F.run(F.fixture("K08:rate")); self.assertEqual(rate["blocked"][0]["exact_single_shares"], e["rate_shares"]); self.assertNotEqual(e["rate_shares"], e["rate_shares_not"])
        sh = F.shares_for(F.D("18000000"), 1, {"form": "PRICE", "value": "3"}, 1, None, None); self.assertEqual(F.fs(sh["value"]), e["price_3_shares"])
        cil = F.run(F.fixture("K08:price_cil")); self.assertEqual(cil["blocked"][0]["code"], "CASH_IN_LIEU_TERMS_MISSING")


class K09Scope(unittest.TestCase):
    def test_currency_and_scope(self):
        e = C["K09"]["expected"]; r = F.run(F.fixture("K09"))
        self.assertEqual(r["fx_blocked"][0]["currency"], "USD"); self.assertEqual(ob(r, "C25")["unpaid"], "15")
        self.assertIn("FOREIGN_CURRENCY_ITEM_NOT_CONVERTED", r["claim"]["reasons"]); self.assertIsNone(r["claim"]["text"])
        lim = " | ".join(r["claim"]["limits"])
        for frag in ("not modelled", "omitted operating uses", "not complete funding"):
            self.assertIn(frag, lim)
        self.assertNotIn("funded", (r["claim"].get("text") or "")); self.assertEqual(len(e["visible_limits"]), 3)

    def test_covered_claim_wording(self):
        r = F.run(F.fixture("K03")); self.assertEqual(r["claim"]["state"], "LISTED_OBLIGATIONS_COVERED")
        self.assertTrue(r["claim"]["text"].startswith("listed obligations covered through 2026-12-31 under the tested assumptions"))
        p = F.fixture("K03"); p["opening"]["as_of"] = None
        self.assertIn("OPENING_DATE_UNKNOWN", F.run(p)["claim"]["reasons"])


class SaveVersionsCompareRecover(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.desk = Desk(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_preview_save_stale_and_retry(self):
        p = F.fixture("K03"); pv = F.preview(p)
        rec = F.save(self.desk, p, pv["token"], project="PJ-1"); self.assertEqual(rec["kind"], "FUNDING_PLAN")
        self.assertEqual(F.save(self.desk, p, pv["token"], project="PJ-1")["id"], rec["id"])          # duplicate retry: one record
        p2 = F.fixture("K03"); p2["actions"][0]["gross"] = "21"
        with self.assertRaises(DeltaRefusal) as cm:
            F.save(self.desk, p2, pv["token"], parent=rec)                                              # stale preview
        self.assertEqual(cm.exception.code, "FPLAN_STALE_PREVIEW")
        tok = F.preview(p2, target=rec)["token"]; r2 = F.save(self.desk, p2, tok, parent=rec, project="PJ-1")
        self.assertEqual(F.save(self.desk, p2, tok, parent=rec, project="PJ-1")["revision"], r2["revision"])   # retried edit
        p3 = F.fixture("K03"); p3["actions"][0]["gross"] = "22"; old_tok = F.preview(p3, target=rec)["token"]
        with self.assertRaises(DeltaRefusal) as cm:
            F.save(self.desk, p3, old_tok, parent=rec)                                                  # target changed since preview
        self.assertEqual(cm.exception.code, "FPLAN_STALE_TARGET")
        self.assertEqual(len(R.ResearchStore(self.desk.root).history(rec["id"])), 2)
        self.assertEqual(F.replay(self.desk, r2, F.run(p2)["result_digest"])["status"], "REPRODUCED")

    def test_compare_requires_same_basis_and_never_ranks(self):
        a, b = F.fixture("K02:staged"), F.fixture("K02:equity_late")
        cmp = F.compare([a, b]); self.assertTrue(cmp["comparable"]); self.assertIsNone(cmp["ranking"])
        self.assertEqual(cmp["differences_vs_first"][0]["per_obligation_unpaid"]["P20"], "5")
        self.assertEqual(cmp["columns"][0]["shares_issued"], "5")
        c = F.fixture("K02:staged"); c["share_class"] = "class B"
        x = F.compare([a, c]); self.assertFalse(x["comparable"]); self.assertIsNone(x["differences_vs_first"]); self.assertIn("share_class", x["mismatch"][0]["differs"])
        with self.assertRaises(DeltaRefusal):
            F.compare([a] * 5)

    def test_recovery_witness_reopens_as_plan(self):
        p = F.fixture("K02"); p["actions"] = []
        opts = [F._draw("D20", 2, "20"), F._eq("E9", 2, "9", price="1"), F._draw("D30", 2, "30")]
        rc = F.recover(p, opts, target="P25"); self.assertEqual(rc["minimal"], [["D20"], ["D30"]]); self.assertTrue(rc["complete"]); self.assertEqual(rc["tested"], 4)
        self.assertEqual(sorted(map(sorted, rc["untested_sets"])), sorted(map(sorted, [["D20", "E9"], ["D20", "D30"], ["E9", "D30"], ["D20", "E9", "D30"]])))   # exact untested sets
        self.assertEqual(len(rc["tested_sets"]) + len(rc["untested_sets"]), rc["sets_total"])
        wp = F.witness_plan(p, opts, ["D20"], rc)
        rec = F.save(self.desk, wp, F.preview(wp)["token"], project="PJ-1")
        again = F.plan_body(R.ResearchStore(self.desk.root).get(rec["id"]))
        self.assertEqual(F.run(again)["result_digest"], next(r for r in rc["rows"] if r["set"] == ["D20"])["result_digest"])
        self.assertEqual(again["derived_from"]["selected"], ["D20"])
        st = F.recover(p, opts, target="P25", should_stop=lambda: True); self.assertFalse(st["complete"]); self.assertEqual(st["tested"], 0)
        with self.assertRaises(DeltaRefusal):
            F.recover(p, [F._draw(f"D{n}", 2, "1") for n in range(9)])

    def test_projection_excludes_only_labels(self):
        p = F.fixture("K03"); q = F.fixture("K03"); q["label"] = "renamed"; q["actions"][0]["label"] = "another caption"
        self.assertEqual(F.projection(p)["projection_digest"], F.projection(q)["projection_digest"])
        q["actions"][0]["ref"] = "doc sha changed"; q["actions"][0]["origin"] = "SOURCE"
        self.assertNotEqual(F.projection(p)["projection_digest"], F.projection(q)["projection_digest"])
        q2 = F.fixture("K03"); q2["semantics"] = "yuclaw.fplan-semantics/0"
        self.assertNotEqual(F.projection(p)["projection_digest"], F.projection(q2)["projection_digest"])


if __name__ == "__main__":
    unittest.main()
