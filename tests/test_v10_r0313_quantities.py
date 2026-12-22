"""R03-13 W1: typed quantity boundaries. Inputs and expectations written by hand; a positive control beside each refusal."""
import pytest

from v9.delta import evidence as E, observation as O

Q = "Capital expenditures"
P26 = {"type": "POINT", "end": "2026-09-30"}
HDR = "Three months ended September 30, 2026"
SP = {"type": "DURATION", "start": "2026-07-01", "end": "2026-09-30"}


def tbl(unit, hdr, cell):
    return f"<p>Report</p><table><caption>({unit})</caption><tr><th>Item</th><th>{hdr}</th></tr><tr><td>{Q}</td><td>{cell}</td></tr></table>".encode()


def obs(**kw):
    base = dict(raw="25", value="25", currency="USD", unit="money", measure="FLOW", entity="ACME", metric="capex", period=SP, scale=1000000, source={"doc_sha256": "a" * 64, "locator": {"table": 1, "row": 1, "col": 1}})
    return O.make(**(base | kw))


def other(**kw):
    return obs(**({"source": {"doc_sha256": "b" * 64, "locator": {"table": 2, "row": 1, "col": 1}}} | kw))


def check(value, unit, raw, period=P26, **kw):
    return E.quantity_check({"value": value, "unit": unit, "quote": Q, **kw}, raw, period)


def test_currency_mismatch_is_refused_and_same_currency_passes():
    r = check(25, "USD_million", tbl("in millions of Canadian dollars", HDR, "25"))
    assert r["state"] == "CURRENCY_MISMATCH" and r["found_currency"] == "CAD" and r["stored_currency"] == "USD"
    assert check(25, "USD_million", tbl("in millions of U.S. dollars", HDR, "25"))["state"] == "COMPATIBLE"
    assert check(25, "CAD_million", tbl("in millions of Canadian dollars", HDR, "25"))["state"] == "COMPATIBLE"


def test_table_with_no_currency_stays_unresolved_unless_the_document_pins_one():
    assert check(25, "USD_million", tbl("in millions", HDR, "25"))["state"] == "COMPATIBLE_CURRENCY_NOT_STATED"
    with_doc = tbl("in millions", HDR, "25") + b"<p>All amounts in this report are in U.S. dollars</p>"
    assert check(25, "CAD_million", with_doc)["state"] in ("CURRENCY_MISMATCH", "COMPATIBLE_CURRENCY_NOT_STATED")


def test_sign_opposite_is_not_a_match_and_a_stated_convention_is_explicit():
    raw = tbl("in millions of U.S. dollars", HDR, "(25)")
    r = check(25, "USD_million", raw)
    assert r["state"] == "SIGN_OPPOSITE" and r.get("unresolved") and r["cells"][0]["sign"] == "NEGATIVE"
    assert check(-25, "USD_million", raw)["state"] == "COMPATIBLE"
    conv = {"id": "OUTFLOW_POSITIVE", "statement": "the model stores this use of cash as a positive amount", "source": "fictional model definition"}
    r2 = check(25, "USD_million", raw, sign_convention=conv)
    assert r2["state"] == "COMPATIBLE_UNDER_SIGN_CONVENTION" and r2["transform"]["op"] == "NEGATE" and r2["transform"]["convention"] == conv
    assert check(25, "USD_million", raw, sign_convention={"id": "x"})["state"] == "SIGN_OPPOSITE"


def test_sign_transform_keeps_the_raw_value_and_names_its_convention():
    a = obs(raw="(25)", value="-25"); conv = {"id": "C", "statement": "s", "source": {"doc": "x"}}
    t = O.transform_sign(a, conv)
    assert t["value"] == "25" and t["raw"] == "(25)" and t["notes"]["from"] == a["digest"] and t["notes"]["transform"]["convention"] == conv and t["epistemic"] == "TRANSFORMED"
    with pytest.raises(ValueError):
        O.transform_sign(a, {"id": "C"})


def test_requested_period_never_falls_back_to_another_date():
    raw = tbl("in millions of U.S. dollars", HDR, "25")
    r = check(25, "USD_million", raw, {"type": "POINT", "end": "2025-09-30"})
    assert r["state"] == "PERIOD_NOT_FOUND" and r["requested_end"] == "2025-09-30" and r["found_ends"] == ["2026-09-30"]
    assert check(25, "USD_million", raw)["state"] == "COMPATIBLE"


def test_similarly_named_column_in_the_wrong_months_is_not_used():
    raw = tbl("in millions of U.S. dollars", "Nine months ended September 30, 2026", "25")
    assert check(25, "USD_million", raw, {"type": "CUSTOM", "label": "Q:2026", "end": "2026-09-30"})["state"] == "PERIOD_NOT_FOUND"


def test_flow_and_balance_with_equal_amounts_are_different_scope():
    r = O.reconcile(obs(), other(measure="BALANCE"))
    assert r["state"] == "DIFFERENT_SCOPE" and r["comparability"] == "NOT_COMPARABLE" and r["numeric"] == "EQUAL" and any(d["field"] == "measure" for d in r["differences"])


@pytest.mark.parametrize("field", ["entity", "metric", "period"])
def test_unknown_required_scope_is_unresolved_even_when_digits_match(field):
    r = O.reconcile(obs(**{field: None}), other(**{field: None}))
    assert r["state"] == "INSUFFICIENT_INFORMATION" and r["reason"] == "MISSING_SCOPE" and field in r["missing"] and r["numeric"] == "EQUAL"


def test_unknown_measure_is_unresolved():
    assert O.reconcile(obs(measure="UNKNOWN"), other(measure="UNKNOWN"))["missing"] == ["measure"]


def test_shared_locator_with_different_values_is_a_conflict_not_the_same_observation():
    r = O.reconcile(obs(), obs(raw="30", value="30"))
    assert r["state"] == "LOCATOR_CONFLICT" and r["identity"] == "SAME_LOCATOR"
    a = obs(); assert O.reconcile(a, a | {})["state"] == "SAME_OBSERVATION"


def test_full_scope_positive_control_and_scale_equivalence():
    assert O.reconcile(obs(), other())["state"] == "SAME_AMOUNT"
    r = O.reconcile(obs(raw="1,000", value="1000", scale=1000), other(raw="1", value="1", scale=1000000))
    assert r["state"] == "SCALE_EQUIVALENT" and r["normalized"] == "1000000"
    assert O.reconcile(obs(), other(currency="CAD"))["state"] == "DIFFERENT_SCOPE"


def test_opposite_sign_numbers_are_reported_as_a_conflict():
    r = O.reconcile(obs(), other(raw="(25)", value="-25"))
    assert r["state"] == "CONFLICT" and r["numeric"] == "OPPOSITE_SIGN"


def test_derivation_with_unknown_unit_or_currency_is_refused():
    nine = dict(raw="115", value="115", period={"type": "DURATION", "start": "2026-01-01", "end": "2026-09-30"}); six = dict(raw="70", value="70", period={"type": "DURATION", "start": "2026-01-01", "end": "2026-06-30"})
    r = O.derive_flow(obs(**nine, unit="UNIT_ABSTAINED", currency=None), obs(**six, unit="UNIT_ABSTAINED", currency=None))
    assert r["state"] == "REFUSED" and r["reason"] == "SCOPE_NOT_ESTABLISHED" and "unit" in r["missing"]
    r2 = O.derive_flow(obs(**nine, currency=None), obs(**six, currency=None))
    assert r2["state"] == "REFUSED" and "currency" in r2["missing"]
    ok = O.derive_flow(obs(**nine), obs(**six))
    assert ok["state"] == "DERIVED" and ok["value"] == "45" and ok["period"] == {"type": "DURATION", "start": "2026-07-01", "end": "2026-09-30"}


def test_interval_inference_is_marked_and_never_guesses_a_non_month_end_period():
    i = O.interval({"type": "DURATION", "months": 9, "end": "2026-09-30"})
    assert (i["start"], i["basis"]) == ("2026-01-01", "INFERRED_FROM_MONTHS")
    assert O.interval({"type": "DURATION", "months": 9, "end": "2025-12-31"})["start"] == "2025-04-01"
    assert O.interval({"type": "DURATION", "months": 9, "end": "2026-09-26"})["start"] is None
    assert O.interval({"type": "DATE_ONLY", "end": "2026-09-30"})["kind"] == "DATE_ONLY" and O.interval(None)["kind"] == "UNKNOWN"


MS = ("<p>Report</p><table><caption>(in millions of U.S. dollars)</caption><tr><th>Item</th><th>Three months ended September 30, 2026</th><th>Three months ended September 30, 2025</th></tr><tr><td>" + Q + "</td><td>{c1}</td><td>{c2}</td></tr></table>").format


def test_the_dash_column_selected_by_period_stays_unresolved_when_another_column_has_a_literal_zero():
    r = check(0, "USD_million", MS(c1="—", c2="0").encode())
    assert r["state"] == "DASH_CELL_STORED_AS_ZERO" and r["unresolved"] is True


def test_a_literal_zero_in_the_requested_column_is_still_a_match():
    assert check(0, "USD_million", MS(c1="0", c2="—").encode())["state"] == "COMPATIBLE"


def test_source_backed_zero_from_the_document_convention():
    raw = MS(c1="—", c2="7").encode() + b"<p>In this report a dash indicates nil.</p>"
    r = check(0, "USD_million", raw)
    assert r["state"] == "DASH_ZERO_BY_PINNED_CONVENTION" and r["support"]["kind"] == "DOCUMENT_CONVENTION"


def test_admit_requires_scope_and_the_requested_type():
    assert O.admit(obs(), currency="USD", measure="FLOW")["state"] == "ADMITTED"
    assert O.admit(obs(), currency="CAD")["reason"] == "CURRENCY_DIFFERS"
    assert O.admit(obs(entity=None))["state"] == "UNRESOLVED"
    assert O.admit(obs(measure="BALANCE"), measure="FLOW")["reason"] == "MEASURE_DIFFERS"
    assert O.admit(O.make("—", state="DASH_NO_VALUE"))["state"] == "NOT_ADMITTED"
    assert O.admit(obs(epistemic="FORECAST"), measure="FLOW")["reason"] == "FORECAST_NOT_REALIZED"


def test_a_table_with_no_date_for_the_cell_is_a_qualified_find_not_a_match():
    raw = b"<table><caption>(in millions of U.S. dollars)</caption><tr><th>Year</th><th>Amount</th></tr><tr><td>Capital expenditures</td><td>25</td></tr></table>"
    r = check(25, "USD_million", raw)
    assert r["state"] == "COMPATIBLE_PERIOD_NOT_STATED" and r["unresolved"] is True


def test_a_maturity_row_can_state_its_year_in_the_label():
    Y = '<table><caption>(in millions of U.S. dollars)</caption><tr><th>Year</th><th>Amount</th></tr><tr><td>{y}</td><td>6,184</td></tr></table>'
    r = E.quantity_check({"value": 6184, "unit": "USD_million", "quote": "2027 6,184"}, Y.format(y="2027").encode(), {"type": "FY", "label": "CY2027", "end": "2027-12-31"})
    assert r["state"] == "COMPATIBLE"
    r2 = E.quantity_check({"value": 6184, "unit": "USD_million", "quote": "2028 6,184"}, Y.format(y="2028").encode(), {"type": "FY", "label": "CY2027", "end": "2027-12-31"})
    assert r2["state"] == "COMPATIBLE_PERIOD_NOT_STATED"
