"""R03-9 rev2 §4: spreadsheet MEANING at the shared template boundary (developer fixtures with independently stated
expected outcomes — not owner labels, not a measured extraction accuracy). FICTIONAL template-1 workbooks only."""
import copy
import importlib.util
import io
import pathlib
import re
import shutil
import zipfile
from decimal import Decimal as D

import pytest

from v9.delta import thesis as T, workspace as w, xlupdate as X
from v9.delta.contracts import DeltaRefusal

_spec = importlib.util.spec_from_file_location("xl_fixture", pathlib.Path(__file__).with_name("test_v10_xlupdate.py"))
F = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(F)       # reuse the documented FICTIONAL example (P1..P3)


def _dated(capex_p2="80", ends=("2026-12-31", "2027-12-31", "2028-12-31")):
    """The same fictional example with explicit intervals (calendar years 2026–2028, opening balance 31 Dec 2025)."""
    c, s = F.case_and_spec(capex_p2)
    starts = ("2026-01-01", "2027-01-01", "2028-01-01")
    c["periods"] = [dict(p, start=st, end=en, label={"en": f"year {i + 1}", "fr": f"année {i + 1}"}) for i, (p, st, en) in enumerate(zip(c["periods"], starts, ends))]
    c["accounts"][0]["opening"]["date"] = "2025-12-31"
    s = T.rebind(s, c, "dated fixture") if c != F.case_and_spec(capex_p2)[0] else s
    return c, s


def _book(c, s):
    f = X.flows(s, c); return X.make_template(s, c, f["values"], f["periods"], title=F.LABEL)


def _edit(data, fn):
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(data)); fn(wb); b = io.BytesIO(); wb.save(b); return b.getvalue()


def _propose(data, c, s, c2, s2, sources):
    return X.propose(X.validate(data, s, c), thesis_id="FICT-T1", old=(s, c), new=(s2, c2), reason={"en": "r", "fr": "r"}, sources=sources)


@pytest.fixture
def dated():
    c, s = _dated(); c2, s2 = _dated("20")
    return c, s, c2, s2, _book(c, s)


def test_scale_is_metadata_not_display_formatting(dated):
    c, s, c2, s2, data = dated
    # 6,000,000 stored and shown as "6" through a scaling display format: refused, whatever it looks like
    scaled = _edit(data, lambda wb: (wb["Inputs"].__setitem__("C11", 80_000_000), setattr(wb["Inputs"]["C11"], "number_format", "#,##0,,")))
    with pytest.raises(DeltaRefusal, match="INPUT_DISPLAY_SCALED"):
        X.validate(scaled, s, c)
    pct = _edit(data, lambda wb: setattr(wb["Inputs"]["C11"], "number_format", "0.0%"))
    with pytest.raises(DeltaRefusal, match="INPUT_DISPLAY_SCALED"):
        X.validate(pct, s, c)
    # the stored amount in the declared unit (USD millions) agrees with a source stated in USD millions …
    ok = {"source_id": "fixture:filing", "slots": ["CAPEX"], "context": {"measure": "DURATION", "period": {"start": "2027-01-01", "end": "2027-12-31"}, "unit": "USD millions"}}
    p = _propose(data, c, s, c2, s2, [ok]); assert [(ch["cell"], ch["new"]) for ch in p["changes"]] == [("Inputs!C11", "20")]
    # … while the same number stated in dollars (copying 20 as twenty dollars) is refused
    with pytest.raises(DeltaRefusal, match="SOURCE_CONTEXT_MISMATCH.*unit 'USD'"):
        _propose(data, c, s, c2, s2, [dict(ok, context=dict(ok["context"], unit="USD"))])


def test_same_visible_year_label_different_intervals_are_not_interchangeable(dated):
    c, s, c2, s2, data = dated
    c3, s3 = _dated("20", ends=("2027-06-30", "2028-06-30", "2029-06-30"))           # Jul–Jun style: same keys and labels, other dates
    for p_ in c3["periods"]:
        p_["start"] = str(int(p_["end"][:4]) - 1) + "-07-01"
    c3["accounts"][0]["opening"]["date"] = "2026-06-30"; s3 = T.rebind(s, c3, "jul-jun fixture")
    assert [p_["label"] for p_ in c3["periods"]] == [p_["label"] for p_ in c["periods"]]
    with pytest.raises(DeltaRefusal, match="PERIOD_BASIS_CHANGED.*P1 start: 2026-01-01 → 2026-07-01"):
        _propose(data, c, s, c3, s3, [])
    with pytest.raises(DeltaRefusal, match="PERIOD_IDENTITY_MISMATCH"):
        X.validate(data, s3, c3)                                                        # nor can the workbook be validated against them


def test_balance_and_nine_month_flow_ending_the_same_day_are_different_metrics(dated):
    c, s, c2, s2, data = dated
    bal = {"source_id": "fixture:balance", "slots": ["CAPEX"], "context": {"measure": "POINT_IN_TIME", "as_of": "2027-09-30", "unit": "USD millions"}}
    with pytest.raises(DeltaRefusal, match="POINT_IN_TIME value cannot fill a DURATION cell"):
        _propose(data, c, s, c2, s2, [bal])
    nine = {"source_id": "fixture:9m", "slots": ["CAPEX"], "context": {"measure": "DURATION", "period": {"start": "2027-01-01", "end": "2027-09-30"}, "unit": "USD millions"}}
    with pytest.raises(DeltaRefusal, match="measures 2027-01-01–2027-09-30, the column P2 is 2027-01-01–2027-12-31"):
        _propose(data, c, s, c2, s2, [nine])


def test_trading_currency_never_converts_reporting_amounts_and_missing_unit_or_entity_refuse(dated):
    c, s, c2, s2, data = dated
    cad = {"source_id": "fixture:tsx-line", "slots": ["CAPEX"], "context": {"measure": "DURATION", "period": {"start": "2027-01-01", "end": "2027-12-31"}, "unit": "CAD millions"}}
    with pytest.raises(DeltaRefusal, match="unit 'CAD millions' is not 'USD millions'"):
        _propose(data, c, s, c2, s2, [cad])                                             # no conversion method is declared: refuse, never convert
    for cellref, val, code in (("B4", "CAD", "CURRENCY_MISMATCH"), ("B5", None, "UNIT_MISMATCH"), ("B3", "OTHER", "ENTITY_MISMATCH")):
        bad = _edit(data, lambda wb, r=cellref, v=val: wb["Inputs"].__setitem__(r, v))
        with pytest.raises(DeltaRefusal, match=code):
            X.validate(bad, s, c)


def test_hidden_rows_text_numbers_empty_and_zero_keep_distinct_meanings(dated):
    c, s, c2, s2, data = dated
    hid = _edit(data, lambda wb: setattr(wb["Inputs"].row_dimensions[11], "hidden", True))
    with pytest.raises(DeltaRefusal, match="CELL_HIDDEN: IN_CAPEX_P1"):
        X.validate(hid, s, c)
    hsheet = _edit(data, lambda wb: setattr(wb["Model"], "sheet_state", "hidden"))
    with pytest.raises(DeltaRefusal, match="SHEET_HIDDEN: Model"):
        X.validate(hsheet, s, c)
    txt = _edit(data, lambda wb: wb["Inputs"].__setitem__("C11", "80"))
    with pytest.raises(DeltaRefusal, match="INPUT_NOT_NUMBER: IN_CAPEX_P2.*text '80'"):
        X.validate(txt, s, c)
    empty = _edit(data, lambda wb: wb["Inputs"].__setitem__("C11", None)); zero = _edit(data, lambda wb: wb["Inputs"].__setitem__("C11", 0))
    ve, vz = X.validate(empty, s, c), X.validate(zero, s, c)
    assert ve["inputs"]["IN_CAPEX_P2"] is None and vz["inputs"]["IN_CAPEX_P2"] == "0" and ve["inputs_digest"] != vz["inputs_digest"]


def test_cached_formula_values_are_never_trusted(dated, tmp_path, monkeypatch):
    c, s, c2, s2, data = dated
    if not shutil.which("soffice"):
        pytest.skip("LibreOffice not installed: recalculation unavailable (a reported gap, not a pass)")
    rc = X.recalc(data, tmp_path / "a"); assert rc["status"] == "RECALCULATED"
    cached = (tmp_path / "a" / "recalc" / "book.xlsx").read_bytes()                      # a workbook WITH cached results
    z = zipfile.ZipFile(io.BytesIO(cached)); out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as o:                           # change one input in the XML, leave every cached result stale
        for it in z.infolist():
            b = z.read(it.filename)
            if it.filename == "xl/worksheets/sheet1.xml":
                b, n = re.subn(rb'(<c r="C11"[^>]*><v>)80(</v>)', rb"\g<1>20\g<2>", b); assert n == 1
            o.writestr(it, b)
    stale = out.getvalue()
    from openpyxl import load_workbook
    cache_says = load_workbook(io.BytesIO(stale), data_only=True)["Result"]["B2"].value
    fresh = X.recalc(stale, tmp_path / "b")
    assert cache_says == "FAILS" and fresh["values"]["STATUS"] == "HOLDS"                 # the cache would have lied
    assert X.compare_expected(fresh["values"], {"CLOSE_P2": "20", "CLOSE_P3": "45", "MIN_MARGIN": "20", "STATUS": "HOLDS"})["status"] == "PASS"   # hand arithmetic (test_v10_xlupdate.py)
    monkeypatch.setattr(X.shutil, "which", lambda *_: None)
    assert X.recalc(stale, tmp_path / "c")["status"] == "SKIPPED"                          # no engine: unavailable, never a pass
    from v9.delta import workbook_view as WV
    assert WV.recalc_text({"check": {"status": "SKIPPED"}}, "en").startswith("Not recalculated here")
    assert WV.recalc_text({"check": {"status": "SKIPPED"}}, "fr").startswith("Non recalculé ici")


def test_meaning_survives_preview_confirmation_output_and_replay(dated, tmp_path):
    """The same entity, currency/unit, measure and intervals at every step: proposal → approval binding → copy → package replay."""
    c, s, c2, s2, data = dated
    p = _propose(data, c, s, c2, s2, [{"source_id": "fixture:filing", "slots": ["CAPEX"]}]); v = X.validate(data, s, c)
    pay = X.approval_payload(p, v, X.output_name("book.xlsx", p, X.approval_id_for(p)))
    assert pay["period_identity_digest"] == X.digest(p["period_identity"]) and pay["case"]["currency"] == "USD" and pay["case"]["unit"] == "USD millions" and pay["case"]["entity"] == "FICT"
    st = X.ApprovalStore(tmp_path / "appr"); (tmp_path / "appr" / "FIXTURE.txt").write_text("fictional\n"); st = X.ApprovalStore(tmp_path / "appr")
    st.record(p, approval_id="A1", approver_label="FICTIONAL approver", fictional=True)
    r = X.apply(data, "book.xlsx", p, st, tmp_path / "out", spec=s, case=c, current_case_digest=w.digest(c2), approval_id="A1")
    vc = X.validate(pathlib.Path(r["copy"]).read_bytes(), s, c)
    assert vc["period_identity"] == v["period_identity"] and (vc["entity"], vc["currency"], vc["unit"]) == ("FICT", "USD", "USD millions")
    assert [r_["measure"] for r_ in vc["period_identity"]["periods"]] == ["DURATION"] * 3 and vc["period_identity"]["periods"][1]["start"] == "2027-01-01"
