"""R03-13 follow-up: the matched cell's own inline-XBRL tag, a year label with a footnote marker, and a dash settled by the row's own total.
Expectations were written by hand on fictional tables before the change (v10/orders/r03_13_followup/EXPECTATIONS.md); a control beside each refusal."""
from v9.delta import evidence as E, tables as TB

HDR_IX = ('<ix:header><ix:resources>'
          '<xbrli:context id="i0630"><xbrli:entity><xbrli:identifier scheme="s">1</xbrli:identifier></xbrli:entity><xbrli:period><xbrli:instant>2026-06-30</xbrli:instant></xbrli:period></xbrli:context>'
          '<xbrli:context id="i0930"><xbrli:entity><xbrli:identifier scheme="s">1</xbrli:identifier></xbrli:entity><xbrli:period><xbrli:instant>2026-09-30</xbrli:instant></xbrli:period></xbrli:context>'
          '<xbrli:context id="d9m"><xbrli:entity><xbrli:identifier scheme="s">1</xbrli:identifier></xbrli:entity><xbrli:period><xbrli:startDate>2026-01-01</xbrli:startDate><xbrli:endDate>2026-09-30</xbrli:endDate></xbrli:period></xbrli:context>'
          '<xbrli:context id="dq3"><xbrli:entity><xbrli:identifier scheme="s">1</xbrli:identifier></xbrli:entity><xbrli:period><xbrli:startDate>2026-07-01</xbrli:startDate><xbrli:endDate>2026-09-30</xbrli:endDate></xbrli:period></xbrli:context>'
          '<xbrli:unit id="usd"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit><xbrli:unit id="eur"><xbrli:measure>iso4217:EUR</xbrli:measure></xbrli:unit></ix:resources></ix:header>'
          '<p>A facility of EUR <ix:nonFraction name="zz:Facility" contextRef="i0630" unitRef="eur" decimals="-6" scale="6">7</ix:nonFraction> million and a USD <ix:nonFraction name="zz:Facility" contextRef="i0930" unitRef="usd" decimals="-6" scale="6">3</ix:nonFraction> million facility.</p>')
FY27 = {"type": "FY", "label": "CY2027", "start": "2027-01-01", "end": "2027-12-31"}
NINE = {"type": "CUSTOM", "label": "9M:2026-01-01..2026-09-30", "start": "2026-01-01", "end": "2026-09-30"}
P0930 = {"type": "POINT", "end": "2026-09-30"}


def tag(text, ctx, *, scale="6", sign=None, fmt="ixt:num-dot-decimal", name="zz:Amount"):
    s = f' sign="{sign}"' if sign else ""
    return f'<ix:nonFraction name="{name}" contextRef="{ctx}" unitRef="usd" decimals="-3" scale="{scale}" format="{fmt}"{s}>{text}</ix:nonFraction>'


def q(value, unit, quote, raw, period):
    return E.quantity_check({"value": value, "unit": unit, "quote": quote}, raw.encode(), period)


# E1 currency from the cell's own tag
def sched(cell):
    return HDR_IX + f"<p>As of June 30, 2026, principal payments were as follows (in millions):</p><table><tr><th>Year</th><th>Amount</th></tr><tr><td>2027</td><td>{cell}</td></tr></table>"


def test_e1_currency_comes_from_the_matched_cells_own_tag():
    r = q(40, "USD_million", "2027 40", sched(tag("40", "i0630")), FY27)
    assert r["state"] == "COMPATIBLE" and r["cells"][0]["currency_basis"] == "CELL_TAG" and r["cells"][0]["tag"]["concept"] == "zz:Amount"
    m = q(40, "CAD_million", "2027 40", sched(tag("40", "i0630")), FY27)
    assert m["state"] == "CURRENCY_MISMATCH" and m["found_currency"] == "USD"


def test_e1_controls_no_tag_or_a_tag_that_disagrees_with_the_visible_cell():
    assert q(40, "USD_million", "2027 40", sched("40"), FY27)["state"] == "COMPATIBLE_CURRENCY_NOT_STATED"
    r = q(40, "USD_million", "2027 40", sched(tag("40", "i0630", scale="3")), FY27)
    assert r["state"] == "COMPATIBLE_CURRENCY_NOT_STATED" and r["cells"][0].get("tag") is None


# E2 sign from the cell's own tag
def cf(cell):
    return HDR_IX + f"<table><caption>(In millions of U.S. dollars)</caption><tr><th>Item</th><th>Nine Months Ended September 30, 2026</th></tr><tr><td>Payments for withholding</td><td>{cell}</td></tr></table>"


def test_e2_a_positive_tag_on_a_parenthesized_cell_is_the_filers_sign():
    r = q(18, "USD_million", "Payments for withholding", cf("(" + tag("18", "d9m", name="zz:PaymentsForWithholding") + ")"), NINE)
    assert r["state"] == "COMPATIBLE_UNDER_TAGGED_SIGN" and not r.get("unresolved")
    c = r["cells"][0]
    assert c["sign"] == "NEGATIVE" and c["tag"]["concept"] == "zz:PaymentsForWithholding" and c["tag"]["value"] == "18000000"


def test_e2_controls_negative_tag_no_tag_other_period_and_signed_storage():
    assert q(18, "USD_million", "Payments for withholding", cf("(" + tag("18", "d9m", sign="-") + ")"), NINE)["state"] == "SIGN_OPPOSITE"
    assert q(18, "USD_million", "Payments for withholding", cf("(18)"), NINE)["state"] == "SIGN_OPPOSITE"
    assert q(18, "USD_million", "Payments for withholding", cf("(" + tag("18", "dq3") + ")"), NINE)["state"] == "SIGN_OPPOSITE"
    assert q(-18, "USD_million", "Payments for withholding", cf("(" + tag("18", "d9m") + ")"), NINE)["state"] == "COMPATIBLE"


# E3 date from the cell's own tag; a year label with a footnote marker
def mat(cell):
    return HDR_IX + f"<p>As of September 30, 2026 (in thousands of U.S. dollars):</p><table><tr><td>2029</td><td>900</td></tr><tr><td>2030 (1)</td><td>{cell}</td></tr></table><p>(1) Includes convertible notes.</p>"


def test_e3_a_year_label_with_a_footnote_marker_is_a_label_not_a_value():
    rows = TB.match_quote(TB.extract(mat("1,500").encode()), "2030 (1) 1,500")
    assert len(rows) == 1
    _t, row = rows[0]
    assert row["label"].startswith("2030") and [c["parsed"]["value"] for c in row["values"] if c["parsed"]["state"] == "VALUE"] == ["1500"]


def test_e3_the_cells_tag_dates_the_amount_when_the_table_does_not():
    r = q("1.5", "USD_million", "2030 (1) 1,500", mat(tag("1,500", "i0930", scale="3")), P0930)
    assert r["state"] == "COMPATIBLE" and r["cells"][0]["period_basis"] == "CELL_TAG"
    w = q("1.5", "USD_million", "2030 (1) 1,500", mat(tag("1,500", "i0630", scale="3")), P0930)
    assert w["state"] == "PERIOD_NOT_FOUND" and w["found_ends"] == ["2026-06-30"] and w["basis"] == "CELL_TAG"
    assert q("1.5", "USD_million", "2030 (1) 1,500", mat("1,500"), P0930)["state"] == "COMPATIBLE_PERIOD_NOT_STATED"


# E4 a dash settled by the row's own total
def foot(cells, heads=("2026", "2027", "2028", "Total")):
    h = "".join(f"<th>{x}</th>" for x in heads); c = "".join(f"<td>{x}</td>" for x in cells)
    return f"<table><caption>(In millions of U.S. dollars)</caption><tr><th>Item</th>{h}</tr><tr><td>Term debt</td>{c}</tr></table>"


def test_e4_a_row_total_bounds_the_dashes_but_does_not_make_one_zero():
    """Amended in R03-13F2 (orders/r03_13f2/EXPECTATIONS.md): R03-13F asserted DASH_ZERO_BY_ROW_TOTAL, accepted. A total constrains the sum of the unknowns only."""
    r = q(0, "USD_million", "Term debt", foot(["300", "—", "200", "500"]), {"type": "FY", "label": "FY2027", "end": None})
    assert r["state"] == "DASH_SUM_BOUNDED_BY_ROW_TOTAL" and r["unresolved"] is True and "PERIOD_NOT_CHECKED" in r["also"]
    s = r["support"]
    assert s["kind"] == "ROW_TOTAL_OBSERVATION" and s["total"] == "500000000" and s["sum_of_other_cells"] == "500000000" and r["period_checked"] is False
    assert s["unknown_dashes"] == 1 and s["max_rounding_error"] == "1500000"


def test_e4_controls_total_does_not_foot_no_total_two_totals():
    nd = {"type": "FY", "label": "FY2027", "end": None}
    assert q(0, "USD_million", "Term debt", foot(["300", "—", "200", "600"]), nd)["state"] == "DASH_CELL_STORED_AS_ZERO"
    assert q(0, "USD_million", "Term debt", foot(["300", "—", "200", "500"], ("2026", "2027", "2028", "2029")), nd)["state"] == "DASH_CELL_STORED_AS_ZERO"
    assert q(0, "USD_million", "Term debt", foot(["300", "—", "500", "500"], ("2026", "2027", "Total", "Total")), nd)["state"] == "DASH_CELL_STORED_AS_ZERO"


# E5 a dash settled by its own zero-format tag, only when the period selects that cell
def two(c26, c25):
    return HDR_IX.replace("</ix:resources>", '<xbrli:context id="i1231"><xbrli:entity><xbrli:identifier scheme="s">1</xbrli:identifier></xbrli:entity><xbrli:period><xbrli:instant>2025-12-31</xbrli:instant></xbrli:period></xbrli:context></ix:resources>') + \
        f"<table><caption>(In millions of U.S. dollars)</caption><tr><th>Item</th><th>September 30, 2026</th><th>December 31, 2025</th></tr><tr><td>Leases</td><td>4</td><td>3</td></tr><tr><td>Notes</td><td>{c26}</td><td>{c25}</td></tr></table>"


def test_e5_a_fixed_zero_tag_settles_only_its_own_dash():
    raw = two(tag("—", "i0930", fmt="ixt:fixed-zero"), "—")
    r = q(0, "USD_million", "Notes", raw, P0930)
    assert r["state"] == "DASH_ZERO_BY_PINNED_CONVENTION" and r["support"]["kind"] == "CELL_TAG_FIXED_ZERO"
    assert q(0, "USD_million", "Notes", raw, {"type": "POINT", "end": "2025-12-31"})["state"] == "DASH_CELL_STORED_AS_ZERO"
    assert q(0, "USD_million", "Notes", raw, {"type": "FY", "label": "FY", "end": None})["state"] == "DASH_CELL_STORED_AS_ZERO"


# E5b: the period selects two dash cells; one zero tag does not settle the other
def same_date(c1, c2):
    return HDR_IX + f"<table><caption>(In millions of U.S. dollars)</caption><tr><th>Item</th><th>Group September 30, 2026</th><th>Parent September 30, 2026</th></tr><tr><td>Leases</td><td>4</td><td>3</td></tr><tr><td>Notes</td><td>{c1}</td><td>{c2}</td></tr></table>"


def test_e5b_every_selected_dash_needs_its_own_zero_tag():
    z = tag("—", "i0930", fmt="ixt:fixed-zero")
    assert q(0, "USD_million", "Notes", same_date(z, "—"), P0930)["state"] == "DASH_CELL_STORED_AS_ZERO"
    assert q(0, "USD_million", "Notes", same_date(z, z.replace("zz:Amount", "zz:Other")), P0930)["state"] == "DASH_ZERO_BY_PINNED_CONVENTION"


# E3b: a schedule's as-of tag neither confirms nor contradicts a payment-year bucket
def test_e3b_an_as_of_tag_does_not_contradict_a_payment_year():
    raw = HDR_IX + "<p>As of June 30, 2026 (in millions of U.S. dollars):</p><table><tr><td>Remaining portion of 2026</td><td>" + tag("4,413", "i0630") + "</td></tr><tr><td>Thereafter</td><td>900</td></tr></table>"
    r = q(4413, "USD_million", "Remaining portion of 2026 4,413", raw, {"type": "FY", "label": "rem2026", "start": "2026-07-01", "end": "2026-12-31"})
    assert r["state"] == "COMPATIBLE_PERIOD_NOT_STATED"


def test_the_next_document_question_carries_no_internal_codes():
    """The page lists each gap in plain words beside the question; the question text itself names no state code (R03-12 had appended them)."""
    import re
    q_ = E._next_question({"label": {"en": "Leases", "fr": "Contrats de location"}}, {"entity": "ZZNR"}, ["SIGN_OPPOSITE", "DASH_CELL_STORED_AS_ZERO"], [])
    assert q_["gaps"] == ["SIGN_OPPOSITE", "DASH_CELL_STORED_AS_ZERO"]
    assert not any(re.search(r"[A-Z]{3,}_[A-Z_]{3,}", t) for t in q_["text"].values())


def test_every_quantity_state_has_a_plain_label_in_both_languages():
    from v9.delta import evidence_view as V
    states = ("PERIOD_NOT_FOUND", "SIGN_OPPOSITE", "CURRENCY_MISMATCH", "COMPATIBLE_CURRENCY_NOT_STATED", "COMPATIBLE_PERIOD_NOT_STATED", "COMPATIBLE_UNDER_SIGN_CONVENTION",
              "COMPATIBLE_UNDER_TAGGED_SIGN", "DASH_ZERO_BY_PINNED_CONVENTION", "DASH_SUM_BOUNDED_BY_ROW_TOTAL", "PERIOD_CONFLICT", "CURRENCY_CONFLICT", "DASH_CELL_STORED_AS_ZERO", "COMPATIBLE", "COMPATIBLE_PERIOD_NOT_SELECTED", "UNIT_NOT_ESTABLISHED", "INCONSISTENT")
    for lang in ("en", "fr"):
        for s_ in states:
            assert V._state(s_, lang) != s_, (lang, s_)
        for g in ("COMPATIBLE_PERIOD_NOT_STATED", "COMPATIBLE_CURRENCY_NOT_STATED", "SIGN_OPPOSITE", "PERIOD_NOT_FOUND", "DASH_CELL_STORED_AS_ZERO"):
            assert V._gap(g, lang) != g, (lang, g)
