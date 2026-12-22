"""R03-6 N1: timing-aware stress grid, witnesses, dated ledger and recovery levers (fictional references + saved cases)."""
import copy
import json
import tempfile
import unittest
import urllib.parse

import pytest

from v9.delta import stress as S, thesis as T, thesis_fixtures as F
from v9.delta.contracts import DeltaRefusal

try:
    import xn_synthetic_fixtures as X
except ImportError:
    from tests import xn_synthetic_fixtures as X


def _grid(**kw):
    c = F.fixture_case(); s = F.grid_spec(c)
    r = S.request(s, c, x="x_operating_cash_change", y="y_ineligible_overrun", **kw)
    return s, c, r, S.grid(s, c, r)


def xy(p):
    return (-int(p["x_operating_cash_change"]), int(p["y_ineligible_overrun"]))


def test_reference_grid_counts_and_minimal_failures():
    s, c, r, g = _grid()
    assert g["counts"]["HOLDS"] == 3 and g["counts"]["FAILS"] == 6 and g["evaluated"] == 9 and g["complete"]
    assert g["count_statement"] == {"holds": 3, "of": 9, "kind": "TESTED_CASES"} and g["probability_claim"] is False and g["interpolation"] is False
    for cell in g["cells"]:                                            # margin = 30 − x − y at every tested point
        x_, y_ = xy(cell["point"]); assert cell["min_any"]["margin"] == str(30 - x_ - y_)
    assert sorted(xy(m["point"]) for m in g["minimal_failures"]) == [(0, 40), (20, 20), (40, 0)] and all(m["certain"] for m in g["minimal_failures"])


def test_partial_run_never_becomes_a_robustness_claim():
    s, c, r, g = _grid(max_evaluations=4)
    assert (g["evaluated"], g["counts"]["NOT_EVALUATED"], g["complete"], g["stopped"]) == (4, 5, False, "MAX_EVALUATIONS")
    s, c, r, g = _grid(max_evaluations=2)                              # two holding cells only: still not HOLDS_IN_TESTED_CASES
    assert g["status"] == T.RUN_UNRES and g["counts"]["HOLDS"] == 2
    ticks = iter(range(100)); s, c, r = _grid()[:3]
    g = S.grid(s, c, dict(r, max_seconds="2.5"), clock=lambda: next(ticks))
    assert g["stopped"] == "MAX_SECONDS" and 0 < g["evaluated"] < 9


def test_grid_is_deterministic_and_bound_to_its_request():
    s, c, r, g = _grid()
    assert S.grid(s, c, r)["grid_digest"] == g["grid_digest"]
    r2 = dict(r, max_evaluations=8)
    assert S.grid(s, c, r2)["request_digest"] != g["request_digest"]


def test_witness_replays_and_tampering_or_stale_binding_is_detected():
    s, c, r, g = _grid()
    w_ = S.witness(s, c, g, "1.1")
    assert S.replay(s, c, w_)["status"] == "REPRODUCED"
    bad = copy.deepcopy(w_); bad["assumptions"]["operating_cash"]["P1"] = "99"
    assert S.replay(s, c, bad)["status"] == "NOT_REPRODUCED"
    s2 = copy.deepcopy(s); s2["threshold"] = "5"; s2["spec_digest"] = T.spec_digest({k: v for k, v in s2.items() if k != "spec_digest"})
    with pytest.raises(DeltaRefusal, match="STRESS_STALE"):
        S.grid(s2, c, r)
    s4 = F.fixture_spec(c)                                              # four-axis original: a held axis must take a listed value
    with pytest.raises(DeltaRefusal, match="listed values"):
        S.request(s4, c, x="operating_cash_loss", y="ineligible_capex_overrun", fixed={"optional_put": "7"})
    assert S.request(s4, c, x="operating_cash_loss", y="ineligible_capex_overrun")["fixed"] == {"optional_put": "0", "release": "0"}


def test_timing_case_first_payment_vs_terminal_and_recovery():
    lg = F.timing_ledger(); res = S.ledger(lg)
    assert [r_["resources_after"] for r_ in res["rows"]] == ["140", "-20", "40"]
    assert res["first_deficit"] == {"date": "2027-06-30", "resources": "-20", "shortfall": "20"} and res["terminal"]["resources"] == "40" and res["status"] == "FAILS"
    rv = {r_["id"]: r_ for r_ in S.ledger_recovery(lg, F.timing_levers())["rows"]}
    assert rv["advance-20-june"]["status"] == "RESTORES_IN_THIS_CASE" and (rv["advance-20-june"]["min_margin"], rv["advance-20-june"]["terminal_margin"]) == ("0", "40")
    assert rv["advance-20-july"]["status"] == "NOT_SUFFICIENT" and rv["advance-20-july"]["earliest_deficit"]["date"] == "2027-06-30" and rv["advance-20-july"]["terminal_margin"] == "40"
    assert rv["defer-june-payment"]["status"] == "REFUSED" and "CONTRACTUAL_NOT_DEFERRABLE" in rv["defer-june-payment"]["infeasibility"][0]
    assert rv["new-loan"]["status"] == "SEPARATE_POLICY_SCENARIO" and rv["new-loan"]["evaluated"] is False


def test_same_day_convention_is_explicit_and_matters():
    lg = F.timing_ledger(); lg2 = dict(lg, same_day_order="PAYMENTS_BEFORE_RECEIPTS")
    dec = S.ledger(lg2)["rows"][-1]
    assert dec["at_payment"] == "-100" and dec["resources_after"] == "40" and S.ledger(lg2)["same_day_order"] == "PAYMENTS_BEFORE_RECEIPTS"
    with pytest.raises(DeltaRefusal, match="same-day"):
        S.ledger({k: v for k, v in lg.items() if k != "same_day_order"})


def test_interval_dates_give_bounds_only_by_the_stated_argument():
    lg = F.timing_ledger(); ev = lg["events"][2]; ev.pop("date"); ev["window"] = ["2027-06-30", "2027-12-31"]
    res = S.ledger(lg)
    assert res["timing"] == "BOUNDS_ANALYTIC" and res["bounds"]["worst"]["min_at_payment"]["resources"] == "-20" and res["bounds"]["best"]["status"] == "HOLDS"


def test_missing_inputs_and_unsupported_levers_are_visible_not_zero():
    lg = F.timing_ledger(); lg["events"][0].pop("amount")
    with pytest.raises(DeltaRefusal, match="never zero"):
        S.ledger(lg)
    base = {"origin": "ASSUMPTION", "note": "t"}
    for bad, code in (({"id": "a", "label": "a", "kind": "DEFER_DISCRETIONARY", "discretionary_basis": "x", "changes": [{"op": "add", "paths": ["additional_principal.P1"], "value": "-1"}], "binding": base}, "CONTRACTUAL_NOT_DEFERRABLE"),
                      ({"id": "a", "label": "a", "kind": "DEFER_DISCRETIONARY", "changes": [{"op": "add", "paths": ["capex.P1"], "value": "-1"}], "binding": base}, "STRESS_LEVER"),
                      ({"id": "a", "label": "a", "kind": "ADDITIONAL_OPERATING_CASH", "changes": [{"op": "add", "paths": ["operating_cash.P1"], "value": "-5"}], "binding": base}, "STRESS_LEVER"),
                      ({"id": "a", "label": "a", "kind": "ADDITIONAL_OPERATING_CASH", "changes": [{"op": "add", "paths": ["operating_cash.P1"], "value": "5"}], "binding": dict(base, approved=True)}, "STRESS_LEVER")):
        with pytest.raises(DeltaRefusal, match=code):
            S.validate_lever(bad)
    lg = F.timing_ledger()
    rv = S.ledger_recovery(lg, [{"id": "rel", "kind": "ELIGIBLE_RELEASE", "label": "r", "date": "2027-06-01", "amount": "30", "prerequisites": [{"id": "P1", "observed": "UNKNOWN"}], "binding": base}])
    assert rv["rows"][0]["status"] == "BLOCKED_UNKNOWN"
    rv = S.ledger_recovery(lg, [{"id": "rel", "kind": "ELIGIBLE_RELEASE", "label": "r", "date": "2027-06-01", "amount": "30", "prerequisites": [{"id": "P1", "observed": "UNKNOWN", "assumed_met": True}], "binding": base}])
    assert rv["rows"][0]["status"] == "RESTORES_ONLY_IF_ASSUMPTION_HOLDS" and rv["rows"][0]["assumed_prerequisites"][0]["observed"] == "UNKNOWN"


class SavedRequestsOnAFictionalDesk(unittest.TestCase):
    """R03-43 follow-up (worker xn): these two tests read the real desk's saved stress requests (CNQ-T2, CIFR-T1-put). They now
    read a fictional practice desk (tests/xn_synthetic_fixtures.stress_desk): ZZNR-T3 v2 plays CNQ-T2 v3 and v1 plays the earlier
    version; ZZCP-T3 plays CIFR-T1-put. Real-record values replaced by hand-computed fictional ones: the first failure is the
    2027 period end (real: the dated checkpoint Y2@2027-12), −10 before a terminal of 60; the earlier version's own answer is
    (−20, 50) (real: −823.025, 489.3); the lever ids are the fictional ones."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(); self.addCleanup(self._tmp.cleanup); self.d = X.stress_desk(self._tmp.name)

    def test_saved_requests_replay_and_keep_unknowns(self):
        root = self.d.root; th = T.ThesisStore(root / "theses"); st = S.StressStore(root / "theses/stress")
        for tid in ("ZZNR-T3", "ZZCP-T3"):
            rec = th.get(tid); s = rec["spec"]; c = th.case(s["case"]["digest"]); sr = st.for_spec(tid, s["spec_digest"])[-1]
            cell = "1.0" if tid == "ZZNR-T3" else "0.0"                     # ZZNR-T3 v2: base holds; one step of stress fails at the end of 2027
            g = S.grid(s, c, sr["request"]); ex = json.loads(json.dumps(S.export(s, c, sr["request"], g, cell, sr), default=str))
            self.assertEqual(S.replay_export(ex)["status"], "REPRODUCED")
            rows = {r_["id"]: r_ for r_ in ex["recovery"]["rows"]}
            if tid == "ZZNR-T3":
                w_ = ex["witness"]["summary"]
                self.assertTrue(w_["first_failure"]["id"] == "2027" and float(w_["first_failure"]["margin"]) < 0 < float(w_["terminal"]["margin"]))
                self.assertEqual((w_["first_failure"]["margin"], w_["terminal"]["margin"]), ("-10", "60"))
                v1 = th.get(tid, 1); s1 = v1["spec"]; c1 = th.case(s1["case"]["digest"]); r1 = S.StressStore(root / "theses/stress").for_spec(tid, s1["spec_digest"])[-1]
                w1 = S.witness(s1, c1, S.grid(s1, c1, r1["request"]), "1.0")["summary"]      # the earlier version keeps its own answer
                self.assertEqual((w1["first_failure"]["margin"], w1["terminal"]["margin"]), ("-20", "50"))
                self.assertEqual(rows["zz-refi-term-facility"]["status"], "SEPARATE_POLICY_SCENARIO")
            else:
                self.assertTrue(rows["zz-release-requested"]["status"] == "NOT_SUFFICIENT" and any("BLOCKED_UNKNOWN" in x_ for x_ in rows["zz-release-requested"]["infeasibility"]))
                a = rows["zz-release-assumed"]
                self.assertTrue(a["status"] == "RESTORES_ONLY_IF_ASSUMPTION_HOLDS" and {p["observed"] for p in a["assumed_prerequisites"]} == {"UNKNOWN"})
                case_pre = {p["id"]: p["observed"] for rc in c["release_conditions"] for p in rc["prerequisites"]}
                self.assertEqual(case_pre["P-notice"], "UNKNOWN")             # the case record is not reclassified by a recovery row

    def test_page_export_and_language_switch_keep_the_same_selection(self):
        from v9.delta import thesis_view as TV
        d = self.d; blobs = []
        for lang in ("en", "fr"):
            q = urllib.parse.parse_qs("company=ZZNR&tid=ZZNR-T3&gc=1.0")
            h = TV.v_thesis(d, lang, "ZZNR", q, csrf="t").decode()
            self.assertTrue('id="ts"' in h and 'aria-current="true"' in h and "gc=1.0" in h)
            data, ctype, fn = TV.export(d, lang, "ZZNR", dict(q, kind=["stress"]))
            b = json.loads(data); b.pop("exported_at"); blobs.append(b)
        self.assertTrue(blobs[0] == blobs[1] and blobs[0]["selected_cell"] == "1.0")


def test_fixture_page_renders_both_languages():
    from v9.delta import stress_view as SV
    en = SV.v_fixture(None, "en", {}).decode(); fr = SV.v_fixture(None, "fr", {}).decode()
    assert "3 of 9 tested combinations hold" in en and "3 des 9 combinaisons testées tiennent" in fr
    assert "FICTIONAL" in en and "FICTIFS" in fr and "<script" not in en
