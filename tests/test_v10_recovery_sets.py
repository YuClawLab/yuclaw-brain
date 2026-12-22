"""R03-10 T4: timing-aware recovery combinations. The dated fixtures are FICTIONAL (the order's timing fixture); the CNQ and
CIFR rows use the desk's saved stress requests on recorded draft readings (read-only; no owner choice is made)."""
import copy
import json
import unittest

import pytest

from v9.delta import stress as S, thesis as T, thesis_fixtures as F

try:
    import xn_synthetic_fixtures as X
except ImportError:
    from tests import xn_synthetic_fixtures as X


def _row(r, ids):
    return next(x for x in r["results"] if sorted(x["levers"]) == sorted(ids))


def test_t4b_fixture_timely_late_prohibited_and_conditional():
    lg = F.r0310_timing_ledger(); L = F.r0310_timing_levers(); base = S.ledger(lg)
    # independent arithmetic: 60 + 30 − 100 = −10 at the 1 July payment; 60 + 30 + 60 − 100 = +50 at 31 December
    assert base["first_deficit"] == {"date": "2027-07-01", "resources": "-10", "shortfall": "10"} and base["terminal"]["margin"] == "50"
    r = S.ledger_recovery_sets(lg, L)
    t = {x["lever"]: x["too_late_for_first_failure"] for x in r["timing"]}
    assert t == {"oc+10-jun": False, "oc+20-jul2": True, "move20": False}
    assert [(x["id"], x["status"]) for x in r["separate_policy"]] == [("loan10", "SEPARATE_POLICY_SCENARIO")]
    a = _row(r, ["oc+10-jun"]); assert a["status"] == "HOLDS" and a["min_at_payment"]["margin"] == "0"                            # 60 + 30 + 10 − 100 = 0
    b = _row(r, ["oc+20-jul2"]); assert b["status"] == "FAILS" and b["first_deficit"]["shortfall"] == "10" and b["terminal"]["margin"] == "70"   # later cash: better year end, same July gap
    m = _row(r, ["move20"]); assert m["status"] == "HOLDS" and m["min_at_payment"]["margin"] == "10" and m["terminal"]["margin"] == "50" and m["conditional_on"] == ["move20"]
    assert sorted(tuple(x["levers"]) for x in r["minimal_successful_sets"]) == [("move20",), ("oc+10-jun",)] and "not ranked" in r["ranking"]["basis"]["en"]
    assert S.replay_ledger_combination(lg, L, m["witness"])["status"] == "REPRODUCED"


def test_t4c_rights_pools_prerequisites_and_cost_dominance():
    lg = F.r0310_timing_ledger(); b = {"origin": "ASSUMPTION", "note": "FICTIONAL"}
    noright = {"id": "move-no-right", "kind": "RESCHEDULE_OBLIGATION", "label": "move without a right", "event": "ob-jul", "amount": "20", "to_date": "2027-12-31", "binding": b}
    rel = lambda i, amt: {"id": i, "kind": "ELIGIBLE_RELEASE", "label": i, "amount": amt, "date": "2027-06-30", "pool": "reserve-A", "pool_amount": "50", "binding": b, "prerequisites": [{"id": "P1", "observed": "MET"}]}
    unk = {"id": "rel-unknown", "kind": "ELIGIBLE_RELEASE", "label": "release, prerequisite unknown", "amount": "40", "date": "2027-06-30", "binding": b, "prerequisites": [{"id": "P-alloc", "observed": "UNKNOWN"}]}
    r = S.ledger_recovery_sets(lg, [noright, rel("relA", "40"), rel("relB", "40"), unk])
    refused = {x["id"]: x["status"] for x in r["refused"]}
    assert refused == {"move-no-right": "REFUSED", "rel-unknown": "BLOCKED_UNKNOWN"}
    both = _row(r, ["relA", "relB"]); assert both["status"] == "REFUSED" and "spent twice" in both["reason"]                         # restricted money cannot be spent twice
    assert _row(r, ["relA"])["status"] == "HOLDS"
    c = lambda i, amt, cost: {"id": i, "kind": "ADDITIONAL_OPERATING_CASH", "label": i, "amount": amt, "date": "2027-06-30", "binding": b, "cost": {"unit": "FICT cost", "amount": cost}}
    r2 = S.ledger_recovery_sets(lg, [c("cheap", "10", "1"), c("dear", "15", "3")])
    assert sorted(tuple(x["levers"]) for x in r2["minimal_successful_sets"]) == [("cheap",), ("dear",)] and r2["ranking"]["non_dominated"] == [["cheap"]] and "declared cost" in r2["ranking"]["basis"]["en"]


class FictionalThesisCombinations(unittest.TestCase):
    """R03-43 follow-up (worker xn): these read CNQ-T2 / CIFR-T1-put and their saved stress levers from the real desk. They now
    use fictional stand-ins (tests/xn_synthetic_fixtures.py): recovery_thesis() for CNQ-T2 (annual 2027/2028, CAD; a 2028
    dividend already declared) and stress_thesis('ZZCP', gated=True) with a dated put for CIFR-T1-put. Hand arithmetic is in
    the fixture docstrings. Real-record values replaced: the first failure is the 2027 period end at −20 (real: the dated
    checkpoint Y2@2027-12 at −346.429166, a real allocation of 3 of 12 months); the lever ids and the declared-dividend date are
    fictional."""

    def test_t4a_draft_branch_combinations_and_declared_dividend(self):
        case, spec = X.recovery_thesis(); lv = X.recovery_levers()
        a = T.apply_change(T.engine_assumptions(spec), {"op": "add", "paths": ["operating_cash.2027"], "value": "-80"})    # a fictional draft reading, not an owner choice
        r = S.recovery_sets(spec, case, a, lv)
        self.assertTrue(r["base"]["first_failure"]["id"] == "2027" and r["base"]["first_failure"]["margin"] == "-20")
        one = _row(r, ["oc+10-2027"])
        self.assertTrue(one["status"] == "FAILS" and one["first_failure"]["margin"] == "-10" and one["terminal"]["margin"] == "50")
        self.assertEqual(sorted(tuple(sorted(x["levers"])) for x in r["minimal_successful_sets"]), [("defer-div-2027", "oc+10-2027"), ("oc+20-2027",)])
        self.assertEqual([x["id"] for x in r["separate_policy"]], ["zz-refi-term-facility"])
        self.assertEqual({t_["lever"]: t_["too_late_for_first_failure"] for t_ in r["timing"]}["oc+100-2028"], True)               # help after the failed date does not cure it
        late = _row(r, ["oc+100-2028"]); self.assertTrue(late["status"] == "FAILS" and late["first_failure"]["margin"] == "-20" and late["terminal"]["margin"] == "140")
        y1 = copy.deepcopy(next(l_ for l_ in lv if l_["id"] == "defer-div-2027")); y1["id"] = "defer-div-2028"; y1["changes"] = [{"op": "add", "paths": ["distributions.2028"], "value": "-10"}]
        r2 = S.recovery_sets(spec, case, a, [y1])
        self.assertTrue(r2["refused"] and "already declared" in r2["refused"][0]["reason"] and "2028-01-15" in r2["refused"][0]["reason"])      # payable 15 Jan 2028, in 2028
        w0 = _row(r, ["oc+20-2027"])["witness"]; aa = copy.deepcopy(a)
        for ch in next(l_ for l_ in lv if l_["id"] == "oc+20-2027")["changes"]:
            aa = T.apply_change(aa, ch)
        from v9.delta import workspace as w
        self.assertTrue(w.digest(aa) == w0["assumptions_digest"] and T.evaluate(spec, case, aa)["status"] == T.HOLDS)            # forward replay of the witness

    def test_t4c_release_stays_conditional_and_the_put_stays_visible(self):
        case, spec = X.stress_thesis("ZZCP", gated=True)
        case["obligations"].append({"key": "conv", "kind": "convertible", "principal": "100", "put_date": X.PUT_DATE, "maturity": "2028-12-31", "conversion_rate_per_1000": "10", "label": {"en": "fictional convertible", "fr": "convertible fictive"}})
        spec["base"]["issues"] = {"conv": {"put_fraction": "1", "convert_fraction": "0"}}; spec["origins"].append({"path": "issues", "origin": "ASSUMPTION", "note": "fictional"})
        spec["base"]["operating_cash"] = {"2027": "300", "2028": "250"}          # 2027 = 120 + 300 − 180 − 150 = 90; 2028 = 90 + 250 − 180 − 150 − 100 (put) = −90
        spec["case"]["digest"] = X.w.digest(case); spec.pop("spec_digest"); spec["spec_digest"] = T.spec_digest(spec)
        levers = X.stress_levers(True) + [{"id": "zz-refi-put", "kind": "NEW_FINANCING", "label": "fictional refinancing of the put", "binding": X.LEVER_NOTE}]
        r = S.recovery_sets(spec, case, T.engine_assumptions(spec), levers)
        self.assertEqual(r["base"]["first_failure"]["date"], "2028-12-31")                                                     # the put year stays in view (real: 2030-12-31)
        a0 = T.engine_assumptions(spec); sm = S.summary(spec, case, T.evaluate(spec, case, a0), a0)
        self.assertEqual([d["date"] for d in sm["dated_payments_in_failing_period"]], [X.PUT_DATE])
        assumed = [x for x in r["results"] if "zz-release-assumed" in x["levers"]]
        self.assertTrue(assumed and all(x["status"] != T.HOLDS or x["conditional_on"] for x in assumed))                     # a release that holds only because a prerequisite is ASSUMED says so
        self.assertEqual({tuple(x["levers"]): (x["status"], x["conditional_on"]) for x in assumed}[("zz-release-assumed",)], (T.HOLDS, ["P-notice"]))    # 2027 = 270, 2028 = 90
        self.assertEqual([x["id"] for x in r["separate_policy"]], ["zz-refi-put"])
