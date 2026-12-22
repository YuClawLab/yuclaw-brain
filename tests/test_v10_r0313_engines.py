"""R03-13 W4/W5/W6/W7: arithmetic and refusal paths. Expected values come from the frozen demonstration manifest, written by hand before these engines existed."""
import pytest

from v9.delta import bridges as B, frontier as F, observation as O, paycal as PC, workplan as WP
from v9.delta.contracts import DeltaRefusal


def flow(raw, start, end, **kw):
    return O.make(raw, value=raw, scale=kw.pop("scale", 1000000), currency=kw.pop("currency", "CAD"), unit="money", measure="FLOW", entity=kw.pop("entity", "ZZNR"), metric=kw.pop("metric", "cash from operations"), period={"type": "DURATION", "start": start, "end": end}, **kw)


def bal(raw, end, **kw):
    return O.make(raw, value=raw, scale=1000000, currency="CAD", unit="money", measure="BALANCE", entity="ZZNR", metric="cash", period={"type": "INSTANT", "end": end}, **kw)


NINE, SIX = flow("115", "2026-01-01", "2026-09-30"), flow("70", "2026-01-01", "2026-06-30")


def test_residual_quarter():
    r = B.compute("SUBTRACT_NESTED", NINE, SIX)
    assert r["state"] == "DERIVED" and r["result"]["value"] == "45" and r["result"]["period"] == {"type": "DURATION", "start": "2026-07-01", "end": "2026-09-30"}
    assert r["result"]["epistemic"] == "DERIVED" and r["result"]["source"]["operands"] == [NINE["digest"], SIX["digest"]]


def test_contiguous_flows_recombine_without_duplicating_a_month():
    q = B.compute("SUBTRACT_NESTED", NINE, SIX)["result"]
    r = B.compute("ADD_CONTIGUOUS", SIX, q)
    assert r["result"]["value"] == "115" and r["result"]["period"] == {"type": "DURATION", "start": "2026-01-01", "end": "2026-09-30"}


@pytest.mark.parametrize("a,b,reason", [(("1", "2026-01-01", "2026-03-31"), ("2", "2026-05-01", "2026-06-30"), "INTERVALS_LEAVE_A_GAP"), (("1", "2026-01-01", "2026-06-30"), ("2", "2026-04-01", "2026-09-30"), "INTERVALS_OVERLAP")])
def test_gap_and_overlap_are_refused_with_dates(a, b, reason):
    r = B.compute("ADD_CONTIGUOUS", flow(*a), flow(*b))
    assert r["state"] == "REFUSED" and r["reason"] == reason and r["first_end"] == a[2] and r["second_start"] == b[1]


@pytest.mark.parametrize("kw,reason", [({"currency": "USD"}, "CURRENCY_DIFFERS"), ({"entity": "OTHR"}, "ENTITY_DIFFERS"), ({"metric": "capex"}, "METRIC_DIFFERS"), ({"basis": "RESTATED"}, "BASIS_DIFFERS_NEEDS_SOURCE_BACKED_RECONCILIATION")])
def test_incompatible_scope_blocks_derivation(kw, reason):
    r = B.compute("SUBTRACT_NESTED", NINE, flow("70", "2026-01-01", "2026-06-30", **kw))
    assert r["state"] == "REFUSED" and r["reason"] == reason


def test_restated_basis_needs_a_named_reconciliation():
    six = flow("72", "2026-01-01", "2026-06-30", basis="RESTATED")
    r = B.compute("SUBTRACT_NESTED", NINE, six, recon={"action": "EXPLAIN_CONVENTION", "spec": {"kind": "RESTATEMENT"}})
    assert r["state"] == "DERIVED" and r["result"]["value"] == "43"


def test_fiscal_year_and_leap_day_keep_their_interval():
    nine = flow("200", "2025-04-01", "2025-12-31"); six = flow("120", "2025-04-01", "2025-09-30")
    r = B.compute("SUBTRACT_NESTED", nine, six)
    assert r["result"]["value"] == "80" and r["result"]["period"]["start"] == "2025-10-01" and r["result"]["period"]["end"] == "2025-12-31"
    a = flow("10", "2023-12-01", "2024-02-29"); b = flow("20", "2024-03-01", "2024-05-31")
    assert B.compute("ADD_CONTIGUOUS", b, a)["result"]["value"] == "30"


def test_balance_difference_is_labelled_and_cannot_fill_operating_cash():
    r = B.compute("BALANCE_CHANGE", bal("50", "2026-06-30"), bal("80", "2026-09-30"))
    assert r["state"] == "BALANCE_COMPARISON" and r["result"]["value"] == "30" and r["result"]["measure"] == "BALANCE_CHANGE" and "operating_cash" in r["cannot_fill"]
    assert O.admit(r["result"], measure="FLOW")["state"] != "ADMITTED"
    assert B.compute("SUBTRACT_NESTED", bal("50", "2026-06-30"), bal("80", "2026-09-30"))["reason"] == "BALANCE_NOT_FLOW"


@pytest.mark.parametrize("op", ["ANNUALIZE", "INTERPOLATE"])
def test_annualization_and_interpolation_are_not_offered(op):
    assert B.compute(op, NINE, SIX)["reason"] == "UNSUPPORTED_OPERATION"


def test_forecast_cannot_be_mixed_with_realized():
    assert B.compute("SUBTRACT_NESTED", flow("115", "2026-01-01", "2026-09-30", epistemic="FORECAST"), SIX)["reason"] == "REALIZED_AND_FORECAST_MIXED"


# ---------------------------------------------------------------- calendar
def cal(**kw):
    c = {"schema": PC.SCHEMA, "label": "fictional", "fictional": True, "currency": "USD", "unit": "USD millions", "accounts": [{"key": "unrestricted", "opening": "50", "allowed_uses": ["debt"], "restriction_basis": "IMPLEMENTATION_LIMIT"}],
         "items": [{"id": "pay", "kind": "payment", "date": "2027-02-10", "amount": "100", "use": "debt", "label": "Note payment", "status": "DISCLOSED"}, {"id": "rec", "kind": "receipt", "date": "2027-02-20", "amount": "80", "account": "unrestricted", "label": "Customer receipt", "status": "ASSUMED"}]}
    return c | kw


def test_february_shortfall_with_a_positive_window_end():
    r = PC.run(cal()); w = r["worst"]
    assert r["status"] == "FAILS" and w["first_failure"]["date"] == "2027-02-10" and w["first_failure"]["shortfall"] == "50" and w["aggregate_end"] == "30"


def test_moving_only_the_assumed_receipt_changes_the_answer_and_keeps_the_original():
    orig = cal(); moved = PC.set_field(orig, "rec", "date", "2027-02-05"); r = PC.run(moved)
    assert r["status"] == "HOLDS" and r["worst"]["first_failure"] is None and orig["items"][1]["date"] == "2027-02-20" and PC.digest(moved) != PC.digest(orig)


def _with_restricted(release=None, assumed=None):
    c = cal(); c["accounts"].append({"key": "project", "opening": "60", "allowed_uses": ["project"], "restriction_basis": "CONTRACT", "release_to": ["unrestricted"]})
    c["items"].append({"id": "rel", "kind": "transfer", "from": "project", "to": "unrestricted", "amount": "60", "label": "Release", "status": "ASSUMED", "date": release, "unknown_prerequisite": "release condition not stated", "assumed_date": assumed})
    return c


def test_restricted_cash_with_unknown_release_does_not_cure_the_payment():
    r = PC.run(_with_restricted())
    assert r["status"] == "FAILS" and r["worst"]["first_failure"]["shortfall"] == "50" and r["unknown_not_simulated"][0]["id"] == "rel"


def test_an_assumed_release_date_is_tested_separately_and_reported_as_conditional():
    r = PC.run(_with_restricted(assumed="2027-02-01"))
    assert r["result"]["status"] == "UNKNOWN_DEPENDS_ON_PREREQUISITE" and r["status"] == "FAILS"


def test_transfer_out_of_restricted_cash_without_a_path_is_refused():
    c = _with_restricted(); c["accounts"][1]["release_to"] = []
    with pytest.raises(DeltaRefusal) as e:
        PC.run(c)
    assert e.value.code == "TRANSFER_NOT_PERMITTED"


def test_cross_currency_item_needs_a_dated_rate():
    c = cal(); c["items"][0]["currency"] = "CAD"
    with pytest.raises(DeltaRefusal) as e:
        PC.run(c)
    assert e.value.code == "FX_UNAVAILABLE"
    c["items"][0]["fx"] = {"rate": "0.75", "rate_date": "2027-01-15", "rate_source": "fictional rate sheet"}
    assert PC.run(c)["worst"]["first_failure"]["amount"] == "75"


def test_month_end_and_leap_expansion_is_shown():
    c = cal(); c["items"].append({"id": "m", "kind": "payment", "date": "2028-01-31", "amount": "1", "use": "debt", "label": "Lease", "status": "ASSUMED", "recurrence": {"freq": "monthly", "count": 4}})
    ev = [e for e in PC.expand(c)["events"] if e["instance_of"] == "m"]
    assert [e["date"] for e in ev] == ["2028-01-31", "2028-02-29", "2028-03-31", "2028-04-30"] and all(e["assumed_recurrence"] for e in ev)


def test_mid_month_anchor_clamps_and_returns_to_its_day():
    c = cal(); c["items"].append({"id": "m", "kind": "payment", "date": "2027-01-30", "amount": "1", "use": "debt", "label": "Lease", "status": "ASSUMED", "recurrence": {"freq": "monthly", "count": 3}})
    assert [e["date"] for e in PC.expand(c)["events"] if e["instance_of"] == "m"] == ["2027-01-30", "2027-02-28", "2027-03-30"]


def test_recurrence_limits():
    c = cal(); c["items"].append({"id": "m", "kind": "payment", "date": "2027-01-31", "amount": "1", "use": "debt", "label": "L", "status": "ASSUMED", "recurrence": {"freq": "monthly", "count": 38}})
    with pytest.raises(DeltaRefusal) as e:
        PC.expand(c)
    assert e.value.code == "CALENDAR_LIMIT"


def test_a_recurring_caption_does_not_duplicate_a_one_off_maturity():
    c = cal(); c["items"] += [{"id": "m1", "kind": "payment", "date": "2027-03-31", "amount": "5", "use": "debt", "label": "Maturity", "status": "DISCLOSED"}, {"id": "m2", "kind": "payment", "date": "2027-01-31", "amount": "5", "use": "debt", "label": "Maturity", "status": "ASSUMED", "recurrence": {"freq": "monthly", "count": 3}}]
    x = PC.expand(c)
    assert [e["id"] for e in x["events"] if e["date"] == "2027-03-31"] == ["m1"] and x["skipped"][0]["id"] == "m2#3"


def test_same_day_order_stays_visible_unless_a_source_fixes_it():
    c = cal(items=[{"id": "r", "kind": "receipt", "date": "2027-07-01", "amount": "30", "account": "unrestricted", "label": "R", "status": "ASSUMED"}, {"id": "p", "kind": "payment", "date": "2027-07-01", "amount": "80", "use": "debt", "label": "P", "status": "DISCLOSED"}])
    c["accounts"][0]["opening"] = "60"
    r = PC.run(c)
    assert r["status"] == "DEPENDS_ON_SAME_DAY_ORDER" and {o: v["holds"] for o, v in r["by_order"].items()} == {"PAYMENTS_FIRST": False, "RECEIPTS_FIRST": True}
    c["same_day"] = {"declared_order": "RECEIPTS_FIRST", "source": "fictional indenture clause"}
    assert PC.run(c)["status"] == "HOLDS" and PC.run(c)["same_day_declared_by_source"]


def test_r4_same_day_payment_order_changes_feasibility_and_both_results_stay():
    c = cal(items=[{"id": "a", "kind": "payment", "date": "2027-07-01", "amount": "40", "use": "debt", "label": "A", "status": "DISCLOSED"}, {"id": "b", "kind": "payment", "date": "2027-07-01", "amount": "30", "use": "debt", "label": "B", "status": "DISCLOSED"}, {"id": "c", "kind": "payment", "date": "2027-07-02", "amount": "5", "use": "debt", "label": "C", "status": "DISCLOSED"}])
    r = PC.same_day_permutations(c)
    assert r["evaluated"] == 2 and r["complete"] and len({(x["first_unmet"] or {}).get("id") for x in r["rows"]}) == 2 and not r["same_outcome"]
    assert PC.same_day_permutations(c, limit=1)["unevaluated"] == 1


# ---------------------------------------------------------------- frontier
def grid_cal():
    return cal(items=[{"id": "in", "kind": "receipt", "date": "2027-02-01", "amount": "30", "account": "unrestricted", "label": "Inflow", "status": "ASSUMED"}, {"id": "pay", "kind": "payment", "date": "2027-02-10", "amount": "100", "use": "debt", "label": "Pay", "status": "DISCLOSED"}])


@pytest.mark.parametrize("op,holds", [(">=", 2), (">", 1)])
def test_grid_minus_twenty_zero_twenty(op, holds):
    req = F.request(grid_cal(), [{"item": "in", "field": "amount", "values": ["30", "50", "70"], "unit": "USD millions"}], op=op, threshold="0")
    r = F.explore(grid_cal(), req)
    assert [p["slack"] for p in r["points"]] == ["-20", "0", "20"] and r["holds"] == holds and r["interior"] == "UNTESTED" and r["counts_not_probability"]


def test_truncated_search_is_labelled():
    r = F.explore(grid_cal(), F.request(grid_cal(), [{"item": "in", "field": "amount", "values": ["30", "50", "70"]}], max_evaluations=2))
    assert r["stop"] == "SEARCH_LIMIT_REACHED" and r["unevaluated"] == 1


@pytest.mark.parametrize("axis,reason", [({"item": "in", "field": "amount", "values": ["1"], "unit": "EUR thousands"}, "WRONG_UNIT"), ({"item": "in", "field": "amount", "values": []}, "NO_RECORDED_INTERVAL")])
def test_unsupported_parameters_are_named(axis, reason):
    assert F.request(grid_cal(), [axis])["unsupported"][0]["reason"] == reason


def test_nonmonotonic_two_sided_constraint_has_no_single_boundary():
    c = cal(accounts=[{"key": "unrestricted", "opening": "100", "allowed_uses": ["debt"], "restriction_basis": "IMPLEMENTATION_LIMIT"}, {"key": "project", "opening": "0", "allowed_uses": ["project"], "restriction_basis": "IMPLEMENTATION_LIMIT"}], items=[{"id": "t", "kind": "transfer", "from": "unrestricted", "to": "project", "date": "2027-02-01", "amount": "10", "label": "Move to project", "status": "ASSUMED"}, {"id": "p1", "kind": "payment", "date": "2027-02-05", "amount": "70", "use": "debt", "label": "Debt", "status": "DISCLOSED"}, {"id": "p2", "kind": "payment", "date": "2027-02-06", "amount": "20", "use": "project", "label": "Project", "status": "DISCLOSED"}])
    r = F.explore(c, F.request(c, [{"item": "t", "field": "amount", "values": ["10", "25", "40"]}]))
    assert [p["status"] for p in r["points"]] == ["FAILS", "HOLDS", "FAILS"] and len(r["boundaries"]["changes"]) == 2 and r["boundaries"]["monotonic_within_tested_points"] is False and r["boundaries"]["single_interval_claim"] is False


def test_near_zero_negative_margin_is_not_rounded_away():
    c = grid_cal(); c["items"][0]["amount"] = "49.999999"
    r = F.explore(c, F.request(c, [{"item": "in", "field": "amount", "values": ["49.999999", "50"]}]))
    assert r["points"][0]["status"] == "FAILS" and r["points"][0]["slack"] == "-0.000001" and r["points"][1]["status"] == "HOLDS"


def test_cache_key_changes_with_a_source_pin_even_if_values_match():
    c = grid_cal(); d = {"items": c["items"]}
    req = F.request(c, [{"item": "in", "field": "amount", "values": ["30"]}])
    k1 = F.cache_key(PC.digest(c), req); c2 = grid_cal(); c2["items"][0]["source"] = {"sha": "b" * 64}
    assert k1 != F.cache_key(PC.digest(c2), req) and d


# ---------------------------------------------------------------- work plan
def inter_cal():
    return cal(accounts=[{"key": "unrestricted", "opening": "85", "allowed_uses": ["debt"], "restriction_basis": "IMPLEMENTATION_LIMIT"}], items=[{"id": "a", "kind": "receipt", "date": "2027-01-01", "amount": "0", "account": "unrestricted", "label": "A", "status": "ASSUMED"}, {"id": "b", "kind": "receipt", "date": "2027-01-02", "amount": "0", "account": "unrestricted", "label": "B", "status": "ASSUMED"}, {"id": "p", "kind": "payment", "date": "2027-02-01", "amount": "100", "use": "debt", "label": "P", "status": "DISCLOSED"}])


def tasks():
    p = WP.blank("PJ-1", None)
    p = WP.add_task(p, field="Receipt A", document="Contract A", affects="first payment", alternatives=[{"id": "ten", "label": "+10", "changes": [{"item": "a", "field": "amount", "value": "10"}]}])
    p = WP.add_task(p, field="Receipt B", document="Contract B", affects="first payment", alternatives=[{"id": "ten", "label": "+10", "changes": [{"item": "b", "field": "amount", "value": "10"}]}])
    return p


def test_two_question_interaction_is_shown_as_a_conjunction():
    r = WP.evaluate(inter_cal(), tasks()["tasks"])
    assert r["interactions"] == [{"tasks": ["t1", "t2"], "alternatives": ["ten", "ten"], "base_margin": "-15", "a_alone": "-5", "b_alone": "-5", "both": "5",
                                 "direction": "RESCUES_ONLY_TOGETHER"}]   # R03-44 lead (IR44-S1-07): declared additive field; lead/TEST_EXPECTATION_CHANGES_R03_44.json
    assert {c["kind"] for c in r["consequences"].values()} == {"CHANGES_ONLY_TOGETHER"}


def test_tasks_with_no_alternatives_are_untested_not_irrelevant():
    p = WP.add_task(tasks(), field="Unit of the table", document="Note 3", affects="unit only", purpose="UNIT_OR_SCALE_ONLY")
    r = WP.evaluate(inter_cal(), p["tasks"])
    assert r["consequences"]["t3"]["kind"] == "UNTESTED"


def test_a_cap_that_cuts_off_combinations_says_interactions_are_untested():
    r = WP.evaluate(inter_cal(), tasks()["tasks"], max_evals=2)
    assert r["untested_interactions"] is True


def test_csv_neutralizes_formulas_and_keeps_the_stored_note():
    p = WP.edit_task(tasks(), "t1", note="=HYPERLINK(1)")
    assert b"'=HYPERLINK(1)" in WP.to_csv(p) and p["tasks"][0]["note"] == "=HYPERLINK(1)"


def test_parking_and_notes_do_not_touch_results():
    p = WP.edit_task(tasks(), "t2", status="PARKED", note="waiting")
    assert WP.evaluate(inter_cal(), p["tasks"])["questions"][0]["id"] == "t1" and p["tasks"][1]["status"] == "PARKED"


def test_r2_two_equally_small_recovery_sets_and_incomplete_search():
    c = inter_cal(); c["accounts"][0]["opening"] = "95"
    opts = [{"id": "a", "changes": [{"item": "a", "field": "amount", "value": "10"}]}, {"id": "b", "changes": [{"item": "b", "field": "amount", "value": "10"}]}]
    r = WP.minimal_sets(c, opts)
    assert r["smallest_size"] == 1 and sorted(r["smallest_sets"]) == [["a"], ["b"]] and r["ties"] and r["claim"] == "MINIMAL_AMONG_TESTED"
    assert WP.minimal_sets(c, opts, max_evals=1)["claim"] == "SMALLEST_FOUND_SEARCH_INCOMPLETE"
