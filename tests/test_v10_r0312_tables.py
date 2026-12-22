"""R03-12 W3/W4/W5: tables, Inline XBRL, PDF derivatives, observations. Oracles F2-F5, F8, F10; fictional unless marked real."""
import hashlib
import json
import pathlib
import subprocess

import pytest

from v9.delta import ixbrl as IX, observation as OB, pdfsource as PS, tables as TB

ORACLES = json.loads((pathlib.Path(__file__).parent / "data/r0312_oracles.json").read_text())
RUN = pathlib.Path("/nonexistent/yuclaw-test-home/yuclaw_test_archive/20261029/run")
F2, F3, F4, F5, F10 = ORACLES["F2_repeated_text"], ORACLES["F3_display_scale"], ORACLES["F4_quarter_derivation"], ORACLES["F5_scoped_units"], ORACLES["F10_tool_limits"]


def _ex(h: str) -> dict:
    return TB.extract(h.encode())


DOC2 = ("<table><caption>" + F2["table_1"]["caption"] + "</caption><tr><th>Item</th><th>" + F2["table_1"]["header"] + "</th></tr><tr><td>Capital expenditures</td><td>25</td></tr></table>"
        "<table><caption>" + F2["table_2"]["caption"] + "</caption><tr><th>Item</th><th>" + F2["table_2"]["header"] + "</th></tr><tr><td>Capital expenditures</td><td>25</td></tr></table>")


def test_f2_the_two_identical_rows_keep_their_own_currency_scale_and_duration():
    d = _ex(DOC2); rows = TB.find_rows(d, "Capital expenditures")
    assert len(rows) == 2
    for (t, r), exp in zip(rows, (F2["table_1"], F2["table_2"])):
        v = r["values"][0]
        assert v["parsed"]["value"] == "25" and v["unit"]["currency"] == exp["currency"] and v["unit"]["scale"] == exp["scale"] and v["unit"]["scope"] == "TABLE" and v["period"]["months"] == exp["period_months"] and v["headers"] == [exp["header"]]


def test_each_cell_retains_headers_locator_and_document_hash():
    d = _ex(DOC2); t, r = TB.find_rows(d, "Capital expenditures")[1]; v = r["values"][0]
    assert TB.cell_locator(d, t, v) == {"kind": "TABLE_CELL", "parser": TB.METHOD, "doc_sha256": hashlib.sha256(DOC2.encode()).hexdigest(), "table": 1, "row": 1, "col": 1}


def test_colspan_rowspan_and_repeated_labels_map_to_the_right_columns():
    h = ("<table><tr><td></td><td colspan=2>Three Months Ended</td><td colspan=2>Nine Months Ended</td></tr>"
         "<tr><td>(millions of Canadian dollars)</td><td>Sep 30 2026</td><td>Sep 30 2025</td><td>Sep 30 2026</td><td>Sep 30 2025</td></tr>"
         "<tr><td rowspan=2>Cash</td><td>10</td><td>20</td><td>30</td><td>40</td></tr><tr><td>11</td><td>21</td><td>31</td><td>41</td></tr>"
         "<tr><td>Cash</td><td>1,123</td><td>2</td><td>2,430</td><td>4</td></tr></table>")
    d = _ex(h); t = d["tables"][0]
    assert t["status"] == "OK" and t["unit"]["currency"] == "CAD"
    last = t["rows"][-1]["values"]
    assert [(v["parsed"]["value"], v["period"]["months"], v["period"]["end"]) for v in last] == [("1123", 3, "2026-09-30"), ("2", 3, "2025-09-30"), ("2430", 9, "2026-09-30"), ("4", 9, "2025-09-30")]
    second = t["rows"][1]["values"]                                                       # the rowspan row: values stay under their own columns
    assert [v["col"] for v in second] == [1, 2, 3, 4] and [v["parsed"]["value"] for v in second] == ["11", "21", "31", "41"]


def test_sign_currency_and_footnote_marker_are_separate_from_the_number():
    h = "<table><tr><th>(thousands of U.S. dollars)</th><th>Three months ended June 30, 2026</th></tr><tr><td>Item</td><td>$</td><td>(</td><td>1,234<sup>(a)</sup></td><td>)</td></tr><tr><td>Other</td><td>(55)</td></tr></table>"
    d = _ex(h); rows = d["tables"][0]["rows"]; v = rows[0]["values"][0]
    assert v["parsed"]["value"] == "-1234" and v["footnote"] == "(a)" and v["parsed"]["currency_symbol"] == "$" and v["unit"]["scale"] == 1000
    assert rows[1]["values"][0]["parsed"]["value"] == "-55"


@pytest.mark.parametrize("cell,state", [("—", "DASH_NO_VALUE"), ("n/a", "NOT_APPLICABLE"), ("", "EMPTY"), ("0", "VALUE"), ("not a number", "NOT_NUMERIC")])
def test_missingness_is_not_zero(cell, state):
    p = TB.parse_number(cell)
    assert p["state"] == state and (p.get("value") == "0") == (cell == "0")


def test_f10_oversized_numeric_is_refused():
    assert TB.parse_number("1" * 60)["state"] == F10["oversized_numeric"]


def test_f5_document_table_and_row_units_stay_separate():
    h = (f'<p>{F5["intro"]}</p><p>Body text between the introduction and the first table.</p><table><tr><th>Item</th><th>June 30, 2026</th></tr><tr><td>Cash</td><td>10</td></tr></table>'
         f'<p>Next section of text that is deliberately long enough not to count as a heading for the table after it, so nothing near it is taken as a unit statement for that table at all, whatever it says about anything else in the report.</p>'
         f'<table><caption>{F5["table_caption"]}</caption><tr><th>Item</th><th>June 30, 2026</th></tr><tr><td>Cash</td><td>20</td></tr><tr><td>{F5["row_label"]}</td><td>300</td></tr></table>')
    d = _ex(h); first = d["tables"][0]["rows"][0]["values"][0]["unit"]; cap = d["tables"][1]["rows"][0]["values"][0]["unit"]; share = d["tables"][1]["rows"][1]["values"][0]["unit"]
    e = F5["expect"]
    assert (first["currency"], first["scale"], first["scope"]) == (e["body_table_without_caption"]["currency"], e["body_table_without_caption"]["scale"], e["body_table_without_caption"]["scope"])
    assert (cap["currency"], cap["scale"], cap["scope"]) == (e["captioned_table"]["currency"], e["captioned_table"]["scale"], e["captioned_table"]["scope"])
    assert (share["currency"], share["scale"], share["unit"], share["scope"]) == (e["share_row"]["currency"], e["share_row"]["scale"], e["share_row"]["unit"], e["share_row"]["scope"])


def test_f5_conflicting_table_units_and_no_association():
    d = _ex("<table><caption>(in millions of U.S. dollars)</caption><tr><th>(in thousands of Canadian dollars)</th><th>2026</th></tr><tr><td>Cash</td><td>1</td></tr></table>")
    assert d["tables"][0]["unit"]["state"] == F5["conflicting_captions_state"]
    d = _ex("<table><tr><th>Item</th><th>2026</th></tr><tr><td>Cash</td><td>1</td></tr></table>")
    assert d["tables"][0]["unit"]["state"] == F5["no_association_state"]
    two = _ex("<p>(in millions of U.S. dollars)</p><p>(in thousands of Canadian dollars)</p><p>" + "x" * 300 + "</p><table><tr><th>Item</th><th>2026</th></tr><tr><td>Cash</td><td>1</td></tr></table>")
    assert two["tables"][0]["unit"]["state"] == F5["no_association_state"]


@pytest.mark.parametrize("html_,reason", [("<table><tr><td>A<td>1<tr><td>B", "UNCLOSED_TABLE"), ("<table><tr><td><table><tr><td>x</td></tr></table></td></tr></table>", "NESTED_TABLE"), ("<table><td>x</td></table>", "CELL_OUTSIDE_ROW"), ('<table><tr><td colspan="9999">x</td></tr></table>', "SPAN_OVER_LIMIT"), ("<table><tr><td>words only</td></tr></table>", "NO_NUMERIC_DATA_ROW")])
def test_f10_malformed_or_unsupported_tables_abstain_with_a_reason(html_, reason):
    t = _ex(html_)["tables"][0]
    assert t["status"] == F10["malformed_html_table"] and t["reason"] == reason and t["rows"] == []


def test_parser_never_fetches_or_runs_archived_content(monkeypatch):
    import socket
    def deny(*a, **k):
        raise AssertionError("network attempted")
    monkeypatch.setattr(socket, "socket", deny); monkeypatch.setattr(subprocess, "Popen", deny)
    h = '<!DOCTYPE x [<!ENTITY e SYSTEM "http://evil.invalid/">]><script>fetch("http://evil.invalid")</script><img src="http://evil.invalid/x.png"><table><tr><th>Item</th><th>2026</th></tr><tr><td>&e;</td><td>1</td></tr></table>'
    # R03-48 wp: TB.extract now starts the confined reader (a Popen by design); the parser code itself is checked here under the
    # library-level stub, and tests/test_v10_r0348_wp_isolation.py shows the operating system refusing sockets in the worker.
    d = TB._extract_local(h.encode())
    assert d["status"] == "PARSED" and "fetch(" not in json.dumps([t["rows"] for t in d["tables"]])


def test_deep_and_huge_markup_is_bounded():
    assert _ex("<div>" * 200000 + "x")["status"] == "PARSED"
    assert TB.extract(b"x" * (TB.MAX_DOC_BYTES + 1))["status"] == "DOCUMENT_TOO_LARGE"
    big = "<table>" + "".join("<tr>" + "<td>1</td>" * 400 + "</tr>" for _ in range(1200)) + "</table>"
    assert _ex(big)["status"] in ("TOO_MANY_CELLS", "PARSED")


X = ('<ix:header><ix:resources><xbrli:context id="c1"><xbrli:entity><xbrli:identifier scheme="http://www.sec.gov/CIK">0000000001</xbrli:identifier></xbrli:entity><xbrli:period><xbrli:startDate>2026-01-01</xbrli:startDate><xbrli:endDate>2026-09-30</xbrli:endDate></xbrli:period></xbrli:context>'
     '<xbrli:context id="c2"><xbrli:entity><xbrli:identifier scheme="s">1</xbrli:identifier><xbrli:segment><xbrldi:explicitMember dimension="d:Axis">d:Member</xbrldi:explicitMember></xbrli:segment></xbrli:entity><xbrli:period><xbrli:instant>2026-09-30</xbrli:instant></xbrli:period></xbrli:context>'
     '<xbrli:unit id="usd"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit><xbrli:unit id="ps"><xbrli:divide><xbrli:unitNumerator><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unitNumerator><xbrli:unitDenominator><xbrli:measure>xbrli:shares</xbrli:measure></xbrli:unitDenominator></xbrli:divide></xbrli:unit></ix:resources></ix:header>')


def _ix(body) -> dict:
    d = _ex(X + body); return IX.resolve(d)


def test_scale_sign_and_decimals_mean_what_the_specification_says():
    r = _ix('<ix:nonFraction name="a:B" contextRef="c1" unitRef="usd" format="ixt:num-dot-decimal" scale="6" decimals="-6" sign="-">1,234</ix:nonFraction>')["facts"][0]
    assert r["state"] == "VALUE" and r["value"] == "-1234000000" and r["decimals"] == "-6" and r["period"] == {"type": "DURATION", "start": "2026-01-01", "end": "2026-09-30"}


def test_decimals_is_never_a_multiplier():
    r = _ix('<ix:nonFraction name="a:B" contextRef="c1" unitRef="usd" decimals="3">12.5</ix:nonFraction>')["facts"][0]
    assert r["value"] == "12.5"


def test_context_dimensions_and_divide_units_are_kept():
    r = _ix('<ix:nonFraction name="a:B" contextRef="c2" unitRef="ps">1</ix:nonFraction>')["facts"][0]
    assert r["period"] == {"type": "INSTANT", "end": "2026-09-30"} and r["dimensions"] == [{"dimension": "d:Axis", "member": "d:Member"}] and r["unit"]["kind"] == "DIVIDE" and r["unit"]["numerator"] == ["iso4217:USD"] and r["unit"]["denominator"] == ["xbrli:shares"]


@pytest.mark.parametrize("attrs,body,state", [('format="ixt:num-word-en"', "one", F10["unsupported_ixbrl_transform"]), ('contextRef="nope"', "1", "UNRESOLVED_CONTEXT"), ('unitRef="nope"', "1", "MISSING_UNIT"), ('format="ixt:num-dot-decimal"', "abc", "VALUE_NOT_PARSEABLE")])
def test_unsupported_or_unresolved_facts_are_never_defaulted(attrs, body, state):
    a = {"contextRef": "c1", "unitRef": "usd"}
    s_ = 'name="a:B" ' + (attrs if "contextRef" in attrs or "unitRef" in attrs else attrs + ' contextRef="c1" unitRef="usd"')
    s_ = s_ + ('' if "contextRef" in s_ else ' contextRef="c1"') + ('' if "unitRef" in s_ else ' unitRef="usd"')
    r = _ix(f"<ix:nonFraction {s_}>{body}</ix:nonFraction>")["facts"][0]
    assert r["state"] == state and "value" not in r


def test_duplicate_facts_distinguish_rounding_from_conflict():
    r = _ix('<ix:nonFraction name="a:B" contextRef="c1" unitRef="usd" decimals="-6" scale="6">1,179</ix:nonFraction>'.replace('1,179', '1179') + '<ix:nonFraction name="a:B" contextRef="c1" unitRef="usd" decimals="-8" scale="9">1.2</ix:nonFraction>')
    assert r["facts"][0]["duplicate"] == "DUPLICATE_ROUNDING_CONSISTENT" and not r["conflicts"]
    r = _ix('<ix:nonFraction name="a:B" contextRef="c1" unitRef="usd" decimals="0">5</ix:nonFraction><ix:nonFraction name="a:B" contextRef="c1" unitRef="usd" decimals="0">6</ix:nonFraction>')
    assert r["conflicts"] and r["facts"][0]["duplicate"] == "DUPLICATE_CONFLICT"


def test_visible_versus_tagged_comparison_selects_neither():
    d = _ex("<table><caption>(in millions of U.S. dollars)</caption><tr><th>Item</th><th>Nine months ended September 30, 2026</th></tr><tr><td>Cash</td><td>"
            '<ix:nonFraction name="a:B" contextRef="c1" unitRef="usd" scale="6" format="ixt:num-dot-decimal">10</ix:nonFraction></td></tr></table>' + X)
    x = IX.resolve(d)["facts"][0]; v = TB.find_rows(d, "Cash")[0][1]["values"][0]
    r = IX.compare(v, x)
    assert r["state"] == "AGREE" and r["independence"] == "SAME_FILING"
    assert IX.compare(v, x | {"value": "11000000"})["state"] == "DISCREPANCY"
    assert IX.compare(v, None)["state"] == "UNAVAILABLE"
    assert IX.compare(v, x | {"unit": {"measure": "iso4217:CAD"}})["reason"] == "CURRENCY_DIFFERS"


def _pdf(text_pages):
    """A minimal real PDF written by hand so the fixture needs no library."""
    objs = []; pages = []
    for i, t in enumerate(text_pages):
        stream = (f"BT /F1 12 Tf 72 700 Td ({t}) Tj ET" if t else "").encode()
        objs.append(b"<</Length %d>>stream\n%s\nendstream" % (len(stream), stream))
    n = len(text_pages); kids = " ".join(f"{3 + n + i} 0 R" for i in range(n))
    body = [b"<</Type/Catalog/Pages 2 0 R>>", f"<</Type/Pages/Kids[{kids}]/Count {n}>>".encode()] + objs + [f"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents {3 + i} 0 R/Resources<</Font<</F1 {3 + 2 * n} 0 R>>>>>>".encode() for i in range(n)] + [b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    out = bytearray(b"%PDF-1.4\n"); off = []
    for i, b in enumerate(body):
        off.append(len(out)); out += b"%d 0 obj\n" % (i + 1) + b + b"\nendobj\n"
    x = len(out); out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(body) + 1)
    for o in off:
        out += b"%010d 00000 n \n" % o
    out += b"trailer<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % (len(body) + 1, x)
    return bytes(out)


@pytest.mark.skipif(not PS.tool()["state"] == "AVAILABLE", reason="pdftotext not installed")
class TestPdf:
    def test_provenance_and_pages_are_recorded(self):
        raw = _pdf(["First page 7", "Second page"]); d = PS.derive(raw)
        assert d["state"] == "DERIVED" and d["input_sha256"] == hashlib.sha256(raw).hexdigest() and d["tool"]["name"] == "pdftotext" and d["tool"]["version"] and d["invocation"][1] == "-layout" and d["n_pages"] == 2 and len(d["output_sha256"]) == 64 and d["normalization_for_matching"].startswith("whitespace-collapse")

    def test_physical_index_and_printed_label_are_separate(self):
        raw = _pdf(["Body text only", "2"]); p = PS.derive(raw)["pages"]
        assert p[1]["physical_index"] == 2 and p[1]["printed_label"] is None and p[1]["printed_label_state"] == "NOT_REPORTED_BY_TOOL" and p[1]["printed_footer_candidate"] == "2"

    def test_exact_normalized_ambiguous_and_absent_are_different(self):
        v = PS.view(_pdf(["cash and  equivalents", "other words", "cash and  equivalents"]))
        assert PS.locate(v, "other words")["status"] == "EXACT"
        n = PS.locate(v, "other     words")
        assert n["status"] == "NORMALIZED_MATCH" and n["exact_raw_match"] is False and "whitespace" in n["normalization"]
        assert PS.locate(v, "cash and  equivalents")["status"] == "AMBIGUOUS_OCCURRENCES"
        assert PS.locate(v, "no such phrase")["status"] == "LOCATION_UNAVAILABLE"
        assert PS.locate(v, "cash and  equivalents", occ=2)["physical_index"] == 3

    def test_ocr_derived_text_is_never_called_an_exact_match(self):
        v = dict(PS.view(_pdf(["some scanned words"])))
        v["derivative"] = dict(v["derivative"], derivation="OCR")
        r = PS.locate(v, "some scanned words")
        assert r["status"] == "OCR_DERIVED_MATCH" and r["match_kind"] == "EXACT"

    def test_f10_image_only_page_has_no_text_layer(self):
        d = PS.derive(_pdf([""]))
        assert d["pages_without_text_layer"] == [1] and PS.locate(PS.view(_pdf([""])), "x")["status"] == F10["image_only_page"]

    def test_f10_layout_is_lines_only_columns_not_established(self):
        r = PS.layout_lines(_pdf(["Cash 10 20"]), 1)
        assert r["state"] == "LINES_ONLY" and r["column_association"] == F10["unsupported_pdf_layout"] and r["lines"]

    def test_f10_missing_tool_is_explicit(self, monkeypatch):
        monkeypatch.setattr(PS.shutil, "which", lambda *_: None)
        assert PS.derive(_pdf(["x"]))["state"] == F10["missing_pdf_tool"]

    def test_timeout_and_failure_leave_the_prior_derivative_usable(self, tmp_path, monkeypatch):
        raw = _pdf(["kept text"]); assert PS.store(tmp_path, PS.derive(raw))
        before = sorted(p.read_bytes() for p in tmp_path.iterdir())
        monkeypatch.setattr(PS, "_bounded", lambda *a, **k: ("TIMEOUT", b""))
        assert PS.derive(raw)["state"] == "TIMEOUT" and PS.store(tmp_path, PS.derive(raw)) is None and sorted(p.read_bytes() for p in tmp_path.iterdir()) == before
        assert PS.stored(tmp_path, hashlib.sha256(raw).hexdigest())["pages"][0]["text"].strip() == "kept text"

    def test_malformed_pdf_is_a_state_not_an_exception(self):
        assert PS.derive(b"%PDF-1.4 garbage")["state"] in ("DERIVATION_FAILED", "DERIVED")
        assert PS.derive(b"not a pdf")["state"] == "NOT_A_PDF"

    def test_no_temporary_directory_is_left_behind(self, tmp_path, monkeypatch):
        monkeypatch.setattr(PS.tempfile, "tempdir", str(tmp_path)); PS.derive(_pdf(["x"]))
        assert not [p for p in tmp_path.iterdir() if p.name.startswith("yuclaw_pdf_")]

    def test_real_ivn_keeps_the_source_typo_and_the_page(self):
        p = RUN / "v10/sources/issuers_r035_20261105T033543Z/IVN_Q2_MDA.pdf"
        if not p.exists():
            pytest.skip("real archive not present")
        v = PS.view(p.read_bytes()); typo = PS.locate(v, "All dollar figures stated")
        assert typo["status"] == "EXACT" and typo["physical_index"] == 2 and "U.S. ollars" in v["pages"][1]["text"]
        assert PS.locate(v, "herein are in U.S. dollars")["status"] == "LOCATION_UNAVAILABLE"                  # the intended word is not made up
        assert PS.derive(p.read_bytes())["output_sha256"] == hashlib.sha256(p.with_suffix(".txt").read_bytes()).hexdigest()   # the archived .txt is pdftotext -layout output


PER = {"type": "DURATION", "start": "2026-01-01", "end": "2026-09-30"}


def _o(raw, cur, scale, *, unit="money", entity="FICT", metric="cash", period=PER, value=None, measure="FLOW", **k):
    return OB.make(raw, value=value or raw.replace(",", ""), scale=scale, currency=cur, unit=unit, entity=entity, metric=metric, measure=measure, period=period, source=k.pop("source", {"doc_sha256": k.pop("doc", "a" * 64), "locator": {"table": 0, "row": k.pop("row", 0)}}), **k)


def test_f3_scale_equivalent_only_when_every_scope_matches():
    a, b, c = _o(F3["a"]["raw"], F3["a"]["currency"], 1000, row=1), _o(F3["b"]["raw"], F3["b"]["currency"], 1000000, row=2), _o(F3["c"]["raw"], F3["c"]["currency"], 1000000, row=3)
    r = OB.reconcile(a, b)
    assert r["state"] == F3["a_b"] and r["normalized"] == F3["normalized"] and r["corroboration"] == "NOT_INDEPENDENT_SAME_DOCUMENT" and a["normalized"] == F3["normalized"] and a["raw"] == "1,250"
    assert OB.reconcile(a, c)["state"] == F3["a_c"]
    count = OB.make(F3["count"]["raw"], value="1250", scale=1, unit="count", entity="FICT", metric="cash", measure="FLOW", period=PER)
    assert OB.reconcile(a, count)["state"] == F3["a_count"]


@pytest.mark.parametrize("field,val", [("entity", "OTHER"), ("metric", "debt"), ("period", {"type": "DURATION", "start": "2026-01-01", "end": "2026-06-30"})])
def test_identical_digits_with_a_different_scope_are_not_comparable(field, val):
    a = _o("1.25", "CAD", 1000000, row=1); b = _o("1.25", "CAD", 1000000, row=2, **{field: val})
    r = OB.reconcile(a, b)
    assert r["state"] == "DIFFERENT_SCOPE" and r["differences"][0]["field"] == field


def test_reconcile_states_rounding_conflict_same_observation_insufficient():
    a = _o("1,250", "CAD", 1000, row=1)
    assert OB.reconcile(a, a | {})["state"] == "SAME_OBSERVATION"
    assert OB.reconcile(_o("1.3", "CAD", 1000000, row=1), _o("1,250", "CAD", 1000, row=2))["state"] == "ROUNDING_COMPATIBLE"
    assert OB.reconcile(_o("1.25", "CAD", 1000000, row=1), _o("1.50", "CAD", 1000000, row=2))["state"] == "CONFLICT"
    m = OB.make("—", state="DASH_NO_VALUE", entity="FICT", metric="cash", period=PER, currency="CAD")
    assert OB.reconcile(a, m)["state"] == "INSUFFICIENT_INFORMATION"
    assert OB.reconcile(_o("1", None, 1, row=1), _o("1", None, 1, row=2))["reason"] == "CURRENCY_NOT_STATED"


def test_shared_source_agreement_is_labelled_and_separate_documents_are_not_called_independent():
    assert OB.reconcile(_o("10", "CAD", 1, row=1), _o("10", "CAD", 1, row=2))["origin"] == "SAME_DOCUMENT"
    r = OB.reconcile(_o("10", "CAD", 1, doc="a" * 64), _o("10", "CAD", 1, doc="b" * 64))
    assert r["origin"] == "SEPARATE_DOCUMENTS" and r["corroboration"] == "INDEPENDENCE_NOT_ESTABLISHED"


def test_missing_is_not_a_number_and_range_is_not_a_scalar():
    m = OB.make("n/a", state="NOT_APPLICABLE")
    assert m["value"] is None and m["normalized"] is None
    r = OB.make("10 to 12", state="RANGE", low="10", high="12")
    assert r["value"] is None and (r["low"], r["high"]) == ("10", "12")
    with pytest.raises(ValueError):
        OB.make("—", state="DASH_NO_VALUE", value="0")


def test_f4_quarter_derivation_keeps_operands_and_a_restatement_makes_a_new_one():
    H = {"type": "DURATION", "start": "2026-01-01", "end": "2026-06-30"}
    six, nine = OB.make(F4["six_months"], value=F4["six_months"], currency="CAD", entity="F", metric="capex", measure="FLOW", period=H), OB.make(F4["nine_months"], value=F4["nine_months"], currency="CAD", entity="F", metric="capex", measure="FLOW", period=PER)
    r = OB.derive_flow(nine, six)
    assert r["state"] == "DERIVED" and r["value"] == F4["derived_q3"] and r["operands"] == {"longer": nine["digest"], "shorter": six["digest"]} and r["period"] == {"type": "DURATION", "start": "2026-07-01", "end": "2026-09-30"} and r["observation"]["epistemic"] == "DERIVED"
    restated = OB.make(F4["restated_six_months"], value=F4["restated_six_months"], currency="CAD", entity="F", metric="capex", measure="FLOW", period=H)
    assert OB.derive_flow(nine, restated)["value"] == F4["later_derived_q3"] and r["value"] == F4["derived_q3"]


def test_f4_a_balance_difference_is_not_a_flow():
    a = OB.make(F4["balance_september"], value=F4["balance_september"], currency="CAD", entity="F", metric="cash", measure="BALANCE", period={"type": "INSTANT", "end": "2026-09-30"})
    b = OB.make(F4["balance_june"], value=F4["balance_june"], currency="CAD", entity="F", metric="cash", measure="BALANCE", period={"type": "INSTANT", "end": "2026-06-30"})
    r = OB.derive_flow(a, b)
    assert r["state"] == "REFUSED" and r["reason"] == F4["balance_refusal"]


@pytest.mark.parametrize("field,val,reason", [("entity", "G", "ENTITY_DIFFERS"), ("currency", "USD", "CURRENCY_DIFFERS"), ("basis", "IFRS", "BASIS_DIFFERS"), ("metric", "m2", "METRIC_DIFFERS")])
def test_incompatible_operands_are_refused(field, val, reason):
    H = {"type": "DURATION", "start": "2026-01-01", "end": "2026-06-30"}; kw = dict(value="70", currency="CAD", entity="F", metric="capex", measure="FLOW", period=H)
    six = OB.make("70", **(kw | {field: val})); nine = OB.make("110", **(kw | {"value": "110", "period": PER}))
    assert OB.derive_flow(nine, six) == OB.derive_flow(nine, six) and OB.derive_flow(nine, six)["reason"] == reason


def test_f8_altered_normalized_quantity_is_detected_at_the_observation_layer():
    o = OB.make("1,250", value="1250", scale=1000, currency="CAD")
    assert OB.verify(o)["state"] == "OK"
    assert OB.verify(o | {"normalized": "9999"})["state"] == ORACLES["F8_tampered_evidence"]["altered_normalized_quantity"]


@pytest.mark.skipif(not (RUN / "evidence/amd/0000002488-26-000191/amd-20260926.htm").exists(), reason="real archive not present")
class TestReal:
    def test_cnq_three_and_nine_month_columns_stay_separate(self):
        d = TB.extract((RUN / "v10/sources/cnq_q3_20261106T014116Z/0001017413-26-000049_EX-99.3_a09302026q3fs.htm").read_bytes())
        t, r = TB.find_rows(d, "Net expenditures on property")[0]
        assert [(v["parsed"]["value"], v["period"]["months"]) for v in r["values"] if v["role"] == "VALUE"][:4] == [("-1869", 3), ("-2061", 3), ("-6341", 9), ("-5222", 9)] and t["unit"]["currency"] == "CAD" and t["unit"]["scale"] == 1000000 and t["unit"]["scope"] == "TABLE"

    def test_amd_visible_cell_and_tagged_fact_agree_as_one_filing(self):
        d = TB.extract((RUN / "evidence/amd/0000002488-26-000191/amd-20260926.htm").read_bytes()); x = IX.resolve(d)
        t, r = next((t, r) for t, r in TB.find_rows(d, "Net cash provided by operating activities of continuing") if r["values"])
        v = r["values"][0]; f = next(f for f in x["facts"] if f["seq"] == v["ix"][0])
        c = IX.compare(v, f)
        assert v["parsed"]["value"] == "6523" and f["value"] == "6523000000" and c["state"] == "AGREE" and c["independence"] == "SAME_FILING" and t["unit"]["currency"] is None
        assert not x["conflicts"]
