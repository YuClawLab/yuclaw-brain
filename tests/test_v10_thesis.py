"""V10 R03 C1–C4: executable thesis over the existing financing engine. Fixture figures are FICTIONAL (not any company)."""
import copy
import json

import pytest

from decimal import Decimal as D

from v9.delta import thesis as T
from v9.delta import thesis_fixtures as F
from v9.delta import workspace as w
from v9.delta.contracts import DeltaRefusal


@pytest.fixture
def fx():
    c = F.fixture_case()
    return c, F.fixture_spec(c)


def margin(spec, case, *changes):
    a = T.engine_assumptions(spec)
    for ch in changes:
        a = T.apply_change(a, ch)
    return T.evaluate(spec, case, a)


LOSS = {"op": "add", "paths": ["operating_cash.P1"], "value": "-20"}
OVERRUN = {"op": "add", "paths": ["capex.P1"], "value": "20"}


# ---------------------------------------------------------------- mandatory fictional regression (C3)

def test_fixture_baseline_and_single_and_joint_changes(fx):
    c, s = fx
    assert margin(s, c)["binding_margin"] == "30"
    assert margin(s, c, LOSS)["binding_margin"] == "10"
    assert margin(s, c, OVERRUN)["binding_margin"] == "10"
    joint = margin(s, c, LOSS, OVERRUN)
    assert joint["binding_margin"] == "-10" and joint["status"] == T.FAILS


def test_fixture_minimal_joint_failure(fx):
    c, s = fx
    m = T.minimal_failure_sets(s, c)
    assert m["minimal_sets"] == [["operating_cash_loss_20", "ineligible_capex_overrun_20"]]
    assert "not establish the globally nearest" in m["note"]


def test_fixture_minimal_sets_with_put_dominates_supersets(fx):
    c, s = fx
    s = copy.deepcopy(s)
    s["alternatives"].append({"name": "put_80", "label": "Put 80", "changes": [{"op": "set", "paths": ["additional_principal.P1"], "value": "80"}]})
    sets = {frozenset(x) for x in T.minimal_failure_sets(s, c)["minimal_sets"]}
    assert sets == {frozenset(["put_80"]), frozenset(["operating_cash_loss_20", "ineligible_capex_overrun_20"])}


def test_fixture_reverse_condition_exact_and_verified(fx):
    c, s = fx
    r = T.solve_required(s, c, path="project_release.P1", lo="0", hi="180")
    assert r["status"] == "SOLVED_EXACT_AND_VERIFIED" and r["required"] == "110" and r["verified_by_substitution"]
    assert r["margin_at_required"] == "0" and r["margin_just_below"].startswith("-")


def test_fixture_put_case_infeasible_recovery(fx):
    c, s = fx
    sp = F.with_put(s, c)
    r = T.solve_required(sp, c, path="project_release.P1", lo="0", hi="180")
    assert r["status"] == "NOT_FEASIBLE_WITHIN_DOMAIN"
    assert r["required_if_unbounded"] == "190" and r["shortfall_at_upper_bound"] == "10"


def test_fixture_finite_domain_counts_are_not_probability(fx):
    c, s = fx
    r = T.search(s, c)
    assert (r["tested"], r["passing"], r["failing"]) == (72, 12, 60)
    assert (r["lowest_margin"], r["highest_margin"]) == ("-270", "70")
    assert r["probability_claim"] is False and r["status"] == T.RUN_CX


def test_fixture_witness_replays_exactly(fx):
    c, s = fx
    wit = T.search(s, c)["witness"]
    for k in ("first", "worst"):
        assert T.replay(s, c, wit[k])["status"] == "REPRODUCED"
    bad = copy.deepcopy(wit["first"]); bad["result_digest"] = "0" * 64
    assert T.replay(s, c, bad)["status"] == "NOT_REPRODUCED"


def test_fixture_research_queue_release_first(fx):
    c, s = fx
    q = T.research_queue(s, c)["queue"]
    top, second = q[0], q[1]
    assert top["id"] == "U-release" and top["can_switch_condition"] and top["modeled_swing"] == "180"
    assert [x["binding_margin"] for x in top["candidates"]] == ["-110", "70"]
    assert second["id"] == "U-fee" and not second["can_switch_condition"] and second["modeled_swing"] == "5"
    assert top["retrieval_effort"] == "NOT_MEASURED"


def test_restricted_money_does_not_cover_general_shortfall(fx):
    c, s = fx
    ev = margin(s, c, {"op": "set", "paths": ["project_release.P1"], "value": "0"})
    acc = ev["_res"]["accounts"]["by_year"]["P1"]
    assert ev["binding_margin"] == "-110" and acc["close"]["project"] == "200" and acc["hidden_shortfall"] is True


def test_release_only_moves_cash_between_accounts(fx):
    c, s = fx
    for r in ("0", "110", "140", "180"):
        ev = margin(s, c, {"op": "set", "paths": ["project_release.P1"], "value": r})
        assert ev["_res"]["accounts"]["by_year"]["P1"]["consolidated_close"] == "90"


# ---------------------------------------------------------------- C1: typed, serializable condition

def test_spec_serializes_and_reopens_unchanged(fx, tmp_path):
    c, s = fx
    text = T.dumps(s); back = T.loads(text)
    assert back == s and T.spec_digest(back) == s["spec_digest"]
    r1 = T.run_thesis(s, c); r2 = T.run_thesis(back, c)
    assert r1["result_digest"] == r2["result_digest"]
    st = T.ThesisStore(tmp_path / "th")
    rec = st.save(s, thesis_id="thz-fixture"); again = st.save(s, thesis_id="thz-fixture")
    assert rec["version"] == again["version"] == 1                       # idempotent
    assert st.get("thz-fixture")["spec"]["spec_digest"] == s["spec_digest"]


def test_edited_spec_text_detected(fx):
    c, s = fx
    d = json.loads(T.dumps(s)); d["threshold"] = "-1000"
    with pytest.raises(DeltaRefusal):
        T.loads(json.dumps(d))


def test_materially_different_condition_explains_difference(fx):
    c, s = fx
    s2 = copy.deepcopy(s); s2["threshold"] = "50"; s2["spec_digest"] = T.spec_digest(s2)
    e1 = T.run_thesis(s, c); e2 = T.run_thesis(s2, c)
    assert e1["base"]["status"] == T.HOLDS and e2["base"]["status"] == T.FAILS
    assert e2["base"]["binding_margin"] == "-20"                        # same cash (30), floor 50 → 20 short
    assert e1["base"]["result_digest"] == e2["base"]["result_digest"]   # the engine result is identical; only the condition differs


@pytest.mark.parametrize("field,value,code", [
    ("entity", "CIFR", "ENTITY_MISMATCH"), ("currency", "CAD", "CURRENCY_MISMATCH"), ("unit", "USD thousands", "UNIT_MISMATCH"),
    ("through", "2031", "PERIOD_MISMATCH"), ("financing_policy", "AUTO_REFINANCE", "UNSUPPORTED_FINANCING_POLICY"), ("threshold", "NaN", "THRESHOLD")])
def test_unresolved_mismatches_refused(fx, field, value, code):
    c, s = fx
    s = copy.deepcopy(s); s[field] = value
    with pytest.raises(DeltaRefusal) as e:
        T.validate(s, c)
    assert code in str(e.value)


def test_unsupported_operator_and_template_refused(fx):
    c, s = fx
    for k, v in (("operator", "<"), ("operator", "~="), ("template", "price_target")):
        x = copy.deepcopy(s); x[k] = v
        with pytest.raises(DeltaRefusal):
            T.validate(x, c)


def test_stale_case_refused(fx):
    c, s = fx
    c2 = copy.deepcopy(c); c2["accounts"][1]["opening"]["value"] = "201"
    with pytest.raises(DeltaRefusal) as e:
        T.validate(s, c2)
    assert "STALE_CASE" in str(e.value)


def test_missing_origin_and_approval_in_spec_refused(fx):
    c, s = fx
    x = copy.deepcopy(s); x["base"]["share_price"] = "10"
    with pytest.raises(DeltaRefusal) as e:
        T.validate(x, c)
    assert "MISSING_ORIGIN: share_price" in str(e.value)
    y = copy.deepcopy(s); y["origins"][0]["approved"] = True
    with pytest.raises(DeltaRefusal) as e:
        T.validate(y, c)
    assert "APPROVAL_NOT_IN_SPEC" in str(e.value)


def test_out_of_domain_value_refused(fx):
    c, s = fx
    x = copy.deepcopy(s); x["domain"]["axes"][0]["values"].append("181")
    with pytest.raises(DeltaRefusal) as e:
        T.validate(x, c)
    assert "OUT_OF_DOMAIN" in str(e.value)


def test_float_and_nonfinite_inputs_refused(fx):
    c, s = fx
    for bad in (140.0, "NaN", "Infinity"):
        with pytest.raises(DeltaRefusal):
            T.apply_change(T.engine_assumptions(s), {"op": "add", "paths": ["project_release.P1"], "value": bad})


def test_add_on_missing_input_is_not_zero(fx):
    c, s = fx
    with pytest.raises(DeltaRefusal):
        T.apply_change(T.engine_assumptions(s), {"op": "add", "paths": ["share_issuance.P1"], "value": "5"})


def test_text_grammar_proposes_and_refuses(fx):
    c, s = fx
    yc = year_case()
    sp = T.propose_from_text("YRS: cash available for operations stays at or above 25 USD m through 2028", yc, base=year_base(), origins=year_origins())
    assert sp["template"] == "funds_cover" and sp["operator"] == ">=" and sp["threshold"] == "25" and sp["through"] == "2028"
    assert sp["proposed_by"].startswith("deterministic")
    with pytest.raises(DeltaRefusal) as e:
        T.propose_from_text("YRS: cash available for operations stays at or above 25 CAD m through 2028", yc, base=year_base(), origins=year_origins())
    assert "CURRENCY_MISMATCH" in str(e.value)
    with pytest.raises(DeltaRefusal) as e:
        T.propose_from_text("import os; os.system('rm -rf /')", yc, base=year_base(), origins=year_origins())
    assert e.value.code == "THESIS_UNSUPPORTED_TEXT"
    with pytest.raises(DeltaRefusal):
        T.propose_from_text("YRS: the share price will reach 50 USD by 2028", yc, base=year_base(), origins=year_origins())


# ---------------------------------------------------------------- C2: which cash can pay which obligation

def test_explanation_traces_pools_and_cross_checks(fx):
    c, s = fx
    e = T.explain(s, c, T.engine_assumptions(s))
    assert e["cross_check"] == "PASS"
    proj = next(p for p in e["pools"] if p["account"] == "project")
    y = proj["years"][0]
    assert y["applied"] == "140" and y["binding_term"] == "authorized_release" and "eligible project capex" in y["pays"]
    assert e["binding"]["period"] == "P1" and e["binding"]["margin"] == "30" and e["binding"]["payments"][0]["amount"] == "150"


def test_later_release_cannot_repair_earlier_gap():
    c = F.fixture_case(two_periods=True); s = F.fixture_spec(c, release="0")
    s["base"]["operating_cash"]["P2"] = "400"; s["base"]["project_release"]["P2"] = "180"; s["spec_digest"] = T.spec_digest(s)
    ev = T.evaluate(s, c, T.engine_assumptions(s))
    rows = {r["period"]: r for r in ev["periods"]}
    assert rows["P1"]["margin"] == "-110" and rows["P2"]["holds"] is True
    assert ev["status"] == T.FAILS and ev["first_failure"] == "P1" and ev["binding_period"] == "P1"
    # the P2 release does not change P1 at all
    s2 = copy.deepcopy(s); s2["base"]["project_release"]["P2"] = "0"; s2["spec_digest"] = T.spec_digest(s2)
    assert {r["period"]: r for r in T.evaluate(s2, c, T.engine_assumptions(s2))["periods"]}["P1"]["margin"] == "-110"


def test_reserve_cannot_be_spent_twice():
    c = F.fixture_case(two_periods=True); s = F.fixture_spec(c, release="180")
    ev = T.evaluate(s, c, T.engine_assumptions(s))
    acc = ev["_res"]["accounts"]["by_year"]
    assert acc["P1"]["applied"]["project"] == "180" and acc["P2"]["applied"]["project"] == "20"   # 200 opening, not 360
    e = T.explain(s, c, T.engine_assumptions(s), ev)
    p2 = next(p for p in e["pools"] if p["account"] == "project")["years"][1]
    assert p2["binding_term"] == "balance_after_transfers" and e["cross_check"] == "PASS"


def test_release_for_one_project_cannot_pay_another_or_the_put(fx):
    c, s = fx
    c = copy.deepcopy(c)
    c["accounts"].append({"key": "project_b", "kind": "project", "label": {"en": "Other project"}, "uses": {"en": "other project's eligible capex only"},
                          "opening": {"value": "500", "date": "fixture"}, "may_transfer_to": []})
    s = copy.deepcopy(s); s["case"] = {"entity": "FICT", "version": 1, "digest": w.digest(c)}
    s["base"]["eligible_project_capex"] = {"project": {"P1": "180"}, "project_b": {"P1": "0"}}
    s["base"]["project_release"] = {"project": {"P1": "140"}, "project_b": {"P1": "500"}}
    s["base"]["additional_principal"] = {"P1": "80"}
    s["origins"].append({"path": "additional_principal", "origin": "ASSUMPTION", "note": "put"}); s["spec_digest"] = T.spec_digest(s)
    ev = T.evaluate(s, c, T.engine_assumptions(s))
    acc = ev["_res"]["accounts"]["by_year"]["P1"]
    assert acc["applied"]["project_b"] == "0"                           # no eligible use of its own in P1
    assert ev["binding_margin"] == "-50"                                # 30 − 80: the put is paid from usable cash only


def test_cash_and_shares_exclusive_for_retired_notes():
    yc = year_case(convertible=True); s = year_spec(yc)
    s["domain"] = {"axes": [{"name": "put", "label": "put", "op": "set", "paths": ["issues.cv.put_fraction"], "values": ["0", "1"], "origin": "ASSUMPTION", "bounds": ["0", "1"]},
                            {"name": "conv", "label": "convert", "op": "set", "paths": ["issues.cv.convert_fraction"], "values": ["0", "1"], "origin": "ASSUMPTION", "bounds": ["0", "1"]}],
                   "max_evaluations": 50}
    s["base"]["issues"] = {"cv": {"put_fraction": "0", "convert_fraction": "0"}}
    s["origins"].append({"path": "issues", "origin": "ASSUMPTION", "note": "holder choices"}); s["spec_digest"] = T.spec_digest(s)
    r = T.search(s, yc)
    refused = [x for x in r["rows"] if x["status"] == "REFUSED"]
    assert len(refused) == 1 and refused[0]["point"] == {"put": "1", "conv": "1"} and "SCENARIO_PATHS" in refused[0]["reason"]
    assert r["status"] != T.RUN_HOLDS


# ---------------------------------------------------------------- C3 edges

def test_empty_domain_is_unresolved_not_passed(fx):
    c, s = fx
    x = copy.deepcopy(s); x["domain"]["axes"] = []
    assert T.search(x, c)["status"] == T.RUN_UNRES and T.search(x, c)["tested"] == 0
    y = copy.deepcopy(s); y["domain"]["axes"][0]["values"] = []
    assert T.search(y, c)["status"] == T.RUN_UNRES


def test_incomplete_search_never_claims_holds(fx):
    c, s = fx
    x = copy.deepcopy(s); x["domain"]["axes"][0]["values"] = ["140", "180"]; x["domain"]["axes"] = x["domain"]["axes"][:1]
    x["domain"]["max_evaluations"] = 1
    r = T.search(x, c)
    assert r["complete"] is False and r["status"] == T.RUN_UNRES and "INCOMPLETE" in r["note"]


def test_exclusion_rule_is_explicit(fx):
    c, s = fx
    x = copy.deepcopy(s); x["domain"]["exclusions"] = [{"rule": "no put without release (illustrative rule)", "when": {"optional_put": "80", "release": "0"}}]
    r = T.search(x, c)
    assert r["excluded_by_rule"] == 9 and r["tested"] == 63


def test_failed_baseline_cannot_be_new_stress(fx):
    c, s = fx
    x = copy.deepcopy(s); x["base"]["project_release"]["P1"] = "0"; x["spec_digest"] = T.spec_digest(x)
    with pytest.raises(DeltaRefusal) as e:
        T.minimal_failure_sets(x, c)
    assert e.value.code == "THESIS_BASELINE"


def test_nonmonotonic_reverse_refused(fx):
    c, s = fx
    # capex: more capex lowers the margin → the margin is decreasing in this input → refused
    r = T.solve_required(s, c, path="capex.P1", lo="180", hi="280")
    assert r["status"] == "UNSUPPORTED_NONMONOTONIC"


# ---------------------------------------------------------------- C4: source resolution

def test_source_resolution_changes_draft_and_queue_without_mutating_old(fx):
    c, s = fx
    s = copy.deepcopy(s); s["base"]["project_release"]["P1"] = "0"; s["spec_digest"] = T.spec_digest(s)
    before = T.dumps(s)
    q0 = T.research_queue(s, c)
    assert q0["base_status"] == T.FAILS and q0["queue"][0]["id"] == "U-release"
    src = {"url": "fixture://agreement#release", "as_of": "fixture", "quote": "release of up to 180 is permitted at the payment date (fictional)"}
    s2 = T.resolve_unknown(s, c, "U-release", "release 180", src)
    assert T.dumps(s) == before                                          # old spec untouched
    assert s2["version"] == 2 and s2["parent_digest"] == s["spec_digest"]
    q1 = T.research_queue(s2, c)
    assert q1["base_status"] == T.HOLDS and q1["base_margin"] == "70"
    assert q1["queue"][0]["id"] == "U-fee"                               # the resolved question leaves the open queue
    res = next(r for r in q1["queue"] if r["id"] == "U-release")
    assert res["queue"] == "RESOLVED" and res["resolution"]["quote"].startswith("release of up to 180")
    with pytest.raises(DeltaRefusal):
        T.resolve_unknown(s, c, "U-release", "release 180", {"url": "x"})   # no passage → refused


def test_unknown_range_and_unavailable_source_stay_visible(fx):
    c, s = fx
    s = copy.deepcopy(s)
    s["unknowns"].append({"id": "U-range", "question": "What is the cure period?", "affects": "timing", "source_to_seek": "agreement §9", "candidates": []})
    s["unknowns"][1]["status"] = "SOURCE_UNAVAILABLE"
    q = T.research_queue(s, c)["queue"]
    ids = {r["id"]: r for r in q}
    assert ids["U-range"]["queue"] == "UNRESOLVED_RANGE_UNKNOWN" and "not guessed" in ids["U-range"]["note"]
    assert ids["U-fee"]["queue"] == "SOURCE_UNAVAILABLE"


def test_compound_unknowns_and_ties(fx):
    c, s = fx
    s = copy.deepcopy(s); s["unknowns"][0]["joint_with"] = ["U-fee"]
    s["unknowns"].append({"id": "U-fee2", "question": "Is the second fee zero or five?", "affects": "usable", "source_to_seek": "letter 2",
                          "candidates": copy.deepcopy(s["unknowns"][1]["candidates"])})
    q = T.research_queue(s, c)["queue"]
    comp = next(r for r in q if r["id"] == "U-release+U-fee")
    assert comp["queue"] == "OPEN_COMPOUND" and len(comp["candidates"]) == 4
    fee = next(r for r in q if r["id"] == "U-fee")
    assert fee["tied_with"] == ["U-fee2"]


# ---------------------------------------------------------------- year-keyed mini case (grammar, convertibles)

def year_case(convertible=False):
    c = {"schema": w.CASE_SCHEMA, "entity": "YRS", "as_of": "fixture", "unit": "USD millions; million shares", "version": 1,
         "periods": [{"key": "2027", "from": "2027"}, {"key": "2028", "from": "2028"}], "window_years": ["2027", "2028"], "window_choices": ["2027", "2028"],
         "shares": {"observations": [], "baseline": {"value": "100"}},
         "obligations": [{"key": "td", "kind": "scheduled", "label": {"en": "Term debt"}, "opening_principal": "100", "schedule": {"2027": "50", "2028": "50"}, "evidence": []}],
         "interest": {"by_period": {"2027": {"reference": "5"}, "2028": {"reference": "3"}}, "basis": "fixture"}, "cash": {"reported": []},
         "accounts": [{"key": "operations", "kind": "unrestricted", "label": {"en": "Ops"}, "uses": {"en": "any"}, "opening": {"value": "0", "date": "fixture"}}]}
    if convertible:
        c["obligations"].append({"key": "cv", "kind": "convertible", "label": {"en": "Convertible"}, "principal": "40", "conversion_rate_per_1000": "50",
                                 "put_date": "2028-06-01", "maturity": "2028-12-01", "evidence": []})
    return c


def year_base():
    return {"opening_usable_cash": "100", "operating_cash": {"2027": "80", "2028": "80"}, "capex": {"2027": "20", "2028": "20"}}


def year_origins():
    return [{"path": p, "origin": "ASSUMPTION", "note": "fixture"} for p in ("opening_usable_cash", "operating_cash", "capex")]


def year_spec(c):
    s = {"schema": T.SPEC_SCHEMA, "template": "funds_cover", "entity": "YRS", "currency": "USD", "unit": "USD millions", "case": {"entity": "YRS", "version": 1, "digest": w.digest(c)},
         "from": "2027", "through": "2028", "operator": ">=", "threshold": "0", "financing_policy": "NO_NEW_FINANCING_INFLOWS", "base": year_base(), "origins": year_origins(),
         "domain": {"axes": []}, "alternatives": [], "unknowns": [], "version": 1}
    s["spec_digest"] = T.spec_digest(s)
    return s


def test_cash_per_share_template():
    yc = year_case(); s = year_spec(yc); s["template"] = "cash_per_share"; s["share_basis"] = "scenario_period_end"; s["threshold"] = "1.5"; s["spec_digest"] = T.spec_digest(s)
    ev = T.evaluate(s, yc, T.engine_assumptions(s))
    # 2027: 100+80−20−5−50 = 105; 2028: 105+80−20−3−50 = 112 → 1.12 per share < 1.5
    assert ev["periods"][0]["value"] == "1.12" and ev["status"] == T.FAILS
    r = T.solve_required(s, yc, path="operating_cash.2028", lo="0", hi="500")
    assert r["status"] == "SOLVED_EXACT_AND_VERIFIED" and r["required"] == "118"   # 150 − 112 + 80


def test_window_end_keeps_old_digests():
    yc = year_case(); a = year_base()
    r1 = w.run(yc, a); r2 = w.run(yc, {**a, "window_end": "2028"})
    assert r1["window"] == r2["window"] == ["2027", "2028"]
    assert "window_end" not in r1["assumptions"]


# ---------------------------------------------------------------- exports and offline replay (C3-3 / F5)

def test_bundle_verifies_offline_and_detects_tamper(fx):
    import io, zipfile
    from v9.delta import thesis_export as X
    c, s = fx
    data = X.build_bundle(s, c)
    v = X.verify_bundle(data)
    assert (v["integrity"], v["arithmetic"], v["semantic"]) == ("PASS", "PASS", "NOT_VERIFIED")
    z = zipfile.ZipFile(io.BytesIO(data)); parts = {n: z.read(n) for n in z.namelist()}
    parts["case.json"] = parts["case.json"].replace(b'"200"', b'"201"', 1)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z2:
        for n, b in parts.items():
            z2.writestr(n, b)
    assert X.verify_bundle(buf.getvalue())["integrity"] == "FAIL"


def test_stale_chronology_detected(fx):
    from v9.delta import thesis_export as X
    c, s = fx
    c = copy.deepcopy(c); c["information_cutoff"] = "2026-10-30T23:59:59Z"
    s = copy.deepcopy(s); s["case"]["digest"] = w.digest(c); s["base"]["project_release"]["P1"] = "0"; s["spec_digest"] = T.spec_digest(s)
    later = T.resolve_unknown(s, c, "U-release", "release 180", {"url": "fixture://x", "as_of": "2026-11-01", "available_at": "2026-11-02T14:14:01Z", "quote": "fictional passage"})
    v = X.verify_bundle(X.build_bundle(later, c))
    assert v["integrity"] == "PASS" and v["chronology"] == "FAIL" and v["details"]["chronology"]["after_cutoff"] == ["2026-11-02T14:14:01Z"]


def test_thesis_workbook_has_no_formulas_and_escapes_text(fx):
    from v9.delta import thesis_export as X
    from v9.delta.export import xlsx_has_no_formulas
    c, s = fx
    s = copy.deepcopy(s); s["question"] = {"en": "=HYPERLINK(\"http://x\")"}; s["spec_digest"] = T.spec_digest(s)
    data = X.thesis_workbook(s, T.run_thesis(s, c))
    assert xlsx_has_no_formulas(data)


def test_reverse_solve_uses_minimum_period_margin():
    """Two periods: raising P1 operating cash moves the first failure from P1 to P2; the minimum margin stays monotone."""
    c = F.fixture_case(two_periods=True); s = F.fixture_spec(c, release="0")
    s["base"]["operating_cash"] = {"P1": "100", "P2": "50"}; s["spec_digest"] = T.spec_digest(s)
    r = T.solve_required(s, c, path="operating_cash.P1", lo="0", hi="2000")
    assert r["status"] == "SOLVED_EXACT_AND_VERIFIED"
    a = T.apply_change(T.engine_assumptions(s), {"op": "set", "paths": ["operating_cash.P1"], "value": r["required"]})
    ev = T.evaluate(s, c, a)                                    # independent check: every period holds at the solution
    assert ev["status"] == T.HOLDS and min(__import__("decimal").Decimal(p["margin"]) for p in ev["periods"]) == 0


# ---------------------------------------------------------------- payment-time liquidity (R03-3)

def _cp(spec, month, amount):
    s = copy.deepcopy(spec); f = w.s(D(month) / 12) if False else str((__import__("decimal").Decimal(month) / 12).quantize(__import__("decimal").Decimal("0.0001")))
    s["checkpoints"] = [{"id": "P2@m", "label": "dated payment", "period": "P2", "dated_payments": [{"label": "term loan", "amount": amount}],
                         "profiles": [{"name": "linear", "fractions": {"oc": f, "cx": f, "it": f, "dist": f}},
                                      {"name": "back-loaded operating cash", "fractions": {"oc": str(max(0, float(f) - 0.25)), "cx": f, "it": f, "dist": f}}]}]
    s["spec_digest"] = T.spec_digest(s); return s


def test_same_annual_totals_different_payment_timing_different_liquidity():
    """Two cases with identical annual totals: a 100 payment early in P2 breaks payment-date liquidity, late it does not."""
    from decimal import Decimal as Dd
    c = F.fixture_case(two_periods=True); s = F.fixture_spec(c, release="140")
    s["base"]["operating_cash"]["P2"] = "400"; s["spec_digest"] = T.spec_digest(s)
    # independent expectations: P1 close = 30; P2 annual flows: oc 400, capex not funded 40 (=180−140), principal 150 (in engine)
    early, late = _cp(s, 1, "100"), _cp(s, 11, "100")
    ee, el = T.evaluate(early, c, T.engine_assumptions(early)), T.evaluate(late, c, T.engine_assumptions(late))
    assert ee["_res"]["waterfall"]["P2"]["cash_after_obligations"] == el["_res"]["waterfall"]["P2"]["cash_after_obligations"]   # same annual totals
    ce, cl = ee["checkpoints"][0], el["checkpoints"][0]
    fr = lambda sp: Dd(sp["checkpoints"][0]["profiles"][0]["fractions"]["oc"])
    exp = lambda sp: Dd(30) + fr(sp) * Dd(400) - fr(sp) * Dd(120) - Dd(100)                    # P2 capex paid by operations = 180 − 60 (only 60 of the 200 reserve left after P1)
    assert Dd(ce["cash_at"]) == exp(early).quantize(Dd("0.000001")) and not ce["holds"]
    assert Dd(cl["cash_at"]) == exp(late).quantize(Dd("0.000001"))
    assert cl["holds"] and ee["status"] == T.FAILS and el["status"] == T.HOLDS
    assert ce["note"].startswith("allocation") and len(ce["profiles"]) == 2


def test_back_loaded_profile_marks_timing_sensitive():
    c = F.fixture_case(two_periods=True); s = F.fixture_spec(c, release="140"); s["base"]["operating_cash"]["P2"] = "400"; s["spec_digest"] = T.spec_digest(s)
    cp = T.evaluate(_cp(s, 6, "100"), c, T.engine_assumptions(_cp(s, 6, "100")))["checkpoints"][0]
    assert cp["holds"] and cp["timing_sensitive"] is True                # linear holds, back-loaded operating cash fails


def _late_principal_case(maturity_status=None, basis="fixture"):
    c = F.fixture_case(two_periods=False)
    c["periods"] = c["periods"] + [{"key": "LATER", "from": "LATER"}]
    ob = {"key": "notes", "kind": "scheduled", "label": {"en": "notes", "fr": "billets"}, "opening_principal": "100", "schedule": {"LATER": "100"}, "basis": basis, "evidence": []}
    if maturity_status:
        ob["maturity"] = {"status": maturity_status, "source": ["contract §8.1"] if maturity_status == "SOURCED" else None}
    c["obligations"].append(ob)
    return c


@pytest.mark.parametrize("status,basis,refused", [("UNKNOWN", "maturity not located", True), ("ASSUMED", "placed later", True),
                                                  (None, "placed after the window as an ASSUMPTION", True), ("SOURCED", "contract maturity", False),
                                                  (None, "issuer maturity table", False)])
def test_unknown_maturity_cannot_silently_default_beyond_window(status, basis, refused):
    c = _late_principal_case(status, basis); s = F.fixture_spec(c)
    if refused:
        with pytest.raises(DeltaRefusal, match="UNKNOWN_MATURITY_OUTSIDE_WINDOW"):
            T.validate(s, c)
        s2 = copy.deepcopy(s); s2.setdefault("unknowns", []).append({"id": "U-mat", "covers_obligation": "notes", "question": {"en": "When do the notes mature?", "fr": "Échéance ?"},
                                                                       "candidates": [{"label": "inside", "changes": []}]})
        s2.pop("spec_digest", None); T.validate(s2, c)                       # an open research question covers it: allowed, and visible
    else:
        T.validate(s, c)


# ---------------------------------------------------------------- R03-4: typed release conditions (gates before the engine)

def _gated(observed="UNKNOWN", kind="PROJECT_COST", effective=None):
    c = F.fixture_case(two_periods=True)
    c["periods"] = [{"key": "2027", "from": "2027"}, {"key": "2028", "from": "2028"}]; c["window_years"] = c["window_choices"] = ["2027", "2028"]
    c["obligations"][0]["schedule"] = {"2027": "150", "2028": "150"}; c["interest"]["by_period"] = {"2027": {"reference": "0"}, "2028": {"reference": "0"}}
    c["accounts"][1]["may_transfer_to"] = ["operations"]
    c["release_conditions"] = [{"id": "C1", "account": "project", "kind": kind, "clause": "fixture §1", "prerequisites": [
        {"id": "P1", "kind": "EVENT", "observed": observed, "text": {"en": "event", "fr": "événement"}, "resolves_with": {"en": "notice", "fr": "avis"}}],
        "effective": effective or {"from": "2026-01-01"}}]
    s = F.fixture_spec(c)
    s["base"] = {k: ({"2027": v["P1"], "2028": v["P2"]} if isinstance(v, dict) and "P1" in v else v) for k, v in s["base"].items()}
    s["from"], s["through"] = "2027", "2028"; s["domain"] = {"axes": [], "max_evaluations": 10}; s["alternatives"] = []
    return c, s


def test_release_blocked_unless_prerequisite_met_or_visibly_assumed():
    c, s = _gated("UNKNOWN"); a = T.engine_assumptions(s)
    blocked = T.evaluate(s, c, a)
    assert {g["status"] for g in blocked["release_gates"]} == {"BLOCKED_UNKNOWN"} and all(g["applied"] == "0" for g in blocked["release_gates"])
    a2 = T.apply_change(a, {"op": "set", "paths": ["release_assumptions"], "value": {"C1": {"P1": {"met": True}}}})
    ok = T.evaluate(s, c, a2)
    assert {g["status"] for g in ok["release_gates"]} == {"ELIGIBLE_UNDER_ASSUMPTION"}
    assert D(ok["periods"][0]["value"]) - D(blocked["periods"][0]["value"]) == D("140")          # the release, now paid by operations when blocked
    c2, s2 = _gated("MET"); assert {g["status"] for g in T.evaluate(s2, c2, T.engine_assumptions(s2))["release_gates"]} == {"ELIGIBLE"}
    c3, s3 = _gated("UNMET"); assert {g["status"] for g in T.evaluate(s3, c3, T.engine_assumptions(s3))["release_gates"]} == {"BLOCKED_UNMET"}
    with pytest.raises(DeltaRefusal, match="unknown condition or prerequisite"):
        T.evaluate(s, c, T.apply_change(a, {"op": "set", "paths": ["release_assumptions"], "value": {"C1": {"P9": {"met": True}}}}))


def test_remainder_release_effective_date_and_payment_date():
    c, s = _gated("UNKNOWN", kind="REMAINDER_RELEASE", effective={"after_prerequisite": "P1", "lag_days": 60})
    c["obligations"].append({"key": "put", "kind": "convertible", "principal": "100", "put_date": "2028-03-01", "maturity": "2028-12-31", "conversion_rate_per_1000": "10", "label": "put"})
    a = T.engine_assumptions(s); a.pop("project_release"); a.pop("eligible_project_capex"); a["operating_cash"] = {"2027": "300", "2028": "300"}   # 2027 end 90; 2028 end 160
    a["issues"] = {"put": {"put_fraction": "1", "convert_fraction": "0"}}
    rel = lambda d: T.apply_change(T.apply_change(a, {"op": "set", "paths": ["transfers"], "value": [{"amount": "200", "from": "project", "to": "operations", "year": "2028"}]}),
                                   {"op": "set", "paths": ["release_assumptions"], "value": {"C1": {"P1": {"met": True, "date": d}}}})
    late = T.evaluate(s, c, rel("2028-11-15"))                                  # effective 2029-01-14: after the 2028 period end
    assert [g["status"] for g in late["release_gates"]] == ["BLOCKED_NOT_YET_EFFECTIVE"]
    inside = T.evaluate(s, c, rel("2028-02-15"))                                # effective 2028-04-15, after the 1 Mar put date
    assert [g["status"] for g in inside["release_gates"]] == ["ELIGIBLE_UNDER_ASSUMPTION"]
    put_row = next(r for r in inside["periods"] if r["period"] == "2028@2028-03-01")
    assert put_row["holds"] is False and inside["status"] == "FAILS"            # the later release cannot pay the earlier put
    assert next(r for r in inside["periods"] if r["period"] == "2028")["holds"] is True   # although the period end looks covered


def test_no_release_clause_keeps_reserve_for_own_use():
    c, s = _gated("MET", kind="NO_RELEASE"); a = T.engine_assumptions(s)
    r = T.evaluate(s, c, a)
    assert {g["status"] for g in r["release_gates"]} == {"BLOCKED_NO_RELEASE"}
