"""R03-13: fresh fictional examples, written after the basic examples passed. Fiscal-year start, sign, units, event order, names and amounts differ while the stated relation holds. Engineering generalization, not a holdout and not evidence of real-world accuracy."""
import pytest

from v9.delta import bridges as B, frontier as F, observation as O, paycal as PC, workplan as WP


def flow(raw, s, e, **kw):
    return O.make(raw, value=raw.replace(",", ""), scale=kw.pop("scale", 1000), currency=kw.pop("currency", "USD"), unit="money", measure="FLOW", entity=kw.pop("entity", "OTHRCO"), metric=kw.pop("metric", "free cash flow"), period={"type": "DURATION", "start": s, "end": e}, **kw)


def test_fiscal_year_ending_june_with_thousands():
    r = B.compute("SUBTRACT_NESTED", flow("4,200", "2025-07-01", "2026-03-31"), flow("1,750", "2025-07-01", "2025-12-31"))
    assert r["result"]["value"] == "2450" and r["result"]["period"]["start"] == "2026-01-01" and r["result"]["period"]["end"] == "2026-03-31" and r["result"]["normalized"] == "2450000"


def test_a_negative_flow_keeps_its_sign_through_subtraction():
    r = B.compute("SUBTRACT_NESTED", flow("-300", "2026-02-01", "2026-10-31"), flow("-120", "2026-02-01", "2026-07-31"))
    assert r["result"]["value"] == "-180" and r["result"]["period"]["start"] == "2026-08-01"


def test_inputs_at_different_scales_use_the_finer_scale_exactly():
    r = B.compute("ADD_CONTIGUOUS", flow("1.5", "2026-01-01", "2026-03-31", scale=1000000), flow("250", "2026-04-01", "2026-06-30", scale=1000))
    from decimal import Decimal
    assert Decimal(r["result"]["normalized"]) == Decimal("1750000") and r["result"]["scale"] == "1000"


def test_entity_mismatch_is_found_for_a_new_issuer_pair():
    assert B.compute("SUBTRACT_NESTED", flow("10", "2026-01-01", "2026-03-31", entity="A"), flow("5", "2026-01-01", "2026-02-28", entity="B"))["reason"] == "ENTITY_DIFFERS"


def cal():
    return {"schema": PC.SCHEMA, "label": "other", "fictional": True, "currency": "EUR", "unit": "EUR thousands", "accounts": [{"key": "main", "opening": "12", "allowed_uses": ["x"], "restriction_basis": "IMPLEMENTATION_LIMIT"}],
            "items": [{"id": "in", "kind": "receipt", "date": "2029-11-30", "amount": "33", "account": "main", "label": "in", "status": "ASSUMED"}, {"id": "out", "kind": "payment", "date": "2029-11-02", "amount": "40", "use": "x", "label": "out", "status": "DISCLOSED"}]}


def test_another_date_failure_with_positive_arithmetic_end():
    r = PC.run(cal()); w = r["worst"]
    assert r["status"] == "FAILS" and w["first_failure"]["date"] == "2029-11-02" and w["first_failure"]["shortfall"] == "28" and w["aggregate_end"] == "5"


def test_listing_order_does_not_change_the_answer():
    c = cal(); c2 = dict(c, items=list(reversed(c["items"])))
    assert PC.run(c)["result"]["result_digest"] == PC.run(c2)["result"]["result_digest"] or PC.run(c)["worst"]["first_failure"] == PC.run(c2)["worst"]["first_failure"]


def test_grid_on_a_payment_amount_with_a_different_threshold():
    c = cal(); c["items"][0]["date"] = "2029-10-01"; r = F.explore(c, F.request(c, [{"item": "out", "field": "amount", "values": ["30", "40", "45"]}], op=">", threshold="5"))
    assert [p["slack"] for p in r["points"]] == ["10", "0", "-5"] and [p["status"] for p in r["points"]] == ["HOLDS", "FAILS", "FAILS"]


def test_three_way_interaction_is_reported_pairwise_only_as_tested():
    c = cal(); c["accounts"][0]["opening"] = "20"; c["items"] = [{"id": "a", "kind": "receipt", "date": "2029-01-01", "amount": "0", "account": "main", "label": "a", "status": "ASSUMED"}, {"id": "b", "kind": "receipt", "date": "2029-01-02", "amount": "0", "account": "main", "label": "b", "status": "ASSUMED"}, {"id": "p", "kind": "payment", "date": "2029-02-01", "amount": "45", "use": "x", "label": "p", "status": "DISCLOSED"}]
    p = WP.blank("PJ", None); p = WP.add_task(p, field="A", document="d", affects="p", alternatives=[{"id": "x", "label": "+20", "changes": [{"item": "a", "field": "amount", "value": "20"}]}]); p = WP.add_task(p, field="B", document="d", affects="p", alternatives=[{"id": "x", "label": "+10", "changes": [{"item": "b", "field": "amount", "value": "10"}]}])
    r = WP.evaluate(c, p["tasks"]); assert r["interactions"] and r["interactions"][0]["base_margin"] == "-25" and r["interactions"][0]["both"] == "5" and r["interactions"][0]["a_alone"] == "-5"


def test_no_generalization_uses_a_ticker_name_or_fixed_number():
    import inspect
    from v9.delta import bridges, frontier, paycal, workplan
    for m in (bridges, frontier, paycal, workplan):
        src = inspect.getsource(m)
        for bad in ("ZZNR", "ZZCP", "CNQ", "AEM", "CIFR", "115", "2027-02"):
            assert bad not in src, (m.__name__, bad)
