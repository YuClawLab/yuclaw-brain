"""R03-10 T7 finding: a case must cite only what was public by its information cutoff. The audit reports (never repairs);
the thesis store refuses to write a NEW case that violates it; the versions page states the result for both sides; a
workbook on a re-based horizon is refused with the dates and a fresh template, not 'no earlier version'."""
import copy

import pytest

from v9.delta import chronology as CH, thesis as T
from v9.delta.contracts import DeltaRefusal


def _case(cut="2026-07-29T21:00:19Z"):
    return {"entity": "ZZZ", "version": "Q2", "information_cutoff": cut,
            "sources": [{"url": "https://example.invalid/q2", "available_at": "2026-07-29T21:00:19Z"}],
            "capital_bridge": {"rows": [{"id": "g", "source": {"url": "https://example.invalid/q2", "available_at": "2026-07-29T21:00:19Z"}}]},
            "revision": {"corrects_version": "Q1", "available_at": "2026-11-01T00:00:00Z"}}


def test_audit_clean_late_metadata_exempt_and_date_precision():
    assert CH.case_cutoff_audit(_case())["status"] == "CLEAN"                      # revision metadata is about a later time by design
    c = _case(); c["capital_bridge"]["rows"][0]["source"]["available_at"] = "2026-10-28T21:00:10Z"; c["sources"].append({"url": "https://example.invalid/q3", "available_at": "2026-10-28T21:00:10Z"})
    a = CH.case_cutoff_audit(c)
    assert a["status"] == "CITES_AFTER_CUTOFF" and [v["path"] for v in a["violations"]] == ["sources[1]", "capital_bridge.rows[0].source"]
    d = _case(cut=None); d.pop("information_cutoff"); d["as_of"] = "2026-07-29"; d["sources"][0]["available_at"] = "2026-07-29"
    assert CH.case_cutoff_audit(d)["status"] == "CLEAN"                            # a bare date is the end of that day on both sides
    d["sources"][0]["available_at"] = "2026-07-30"; assert CH.case_cutoff_audit(d)["status"] == "CITES_AFTER_CUTOFF"
    f = _case(cut="2026-07-29"); assert CH.case_cutoff_audit(f)["status"] == "CLEAN" and CH.case_cutoff_audit(f)["cutoff"] == "2026-07-29T23:59:59Z"
    e = _case(); e.pop("information_cutoff"); assert CH.case_cutoff_audit(e)["status"] == "NO_CUTOFF"


def test_store_refuses_new_late_case_but_reads_stored_ones(tmp_path):
    st = T.ThesisStore(tmp_path); good = _case(); dg = st.save_case(good); assert st.case(dg) == good
    bad = copy.deepcopy(good); bad["capital_bridge"]["rows"][0]["source"]["available_at"] = "2026-10-28T21:00:10Z"
    with pytest.raises(DeltaRefusal) as ei:
        st.save_case(bad)
    assert ei.value.code == "CASE_CITES_AFTER_CUTOFF" and "capital_bridge.rows[0].source" in str(ei.value)
    assert len(list((tmp_path / "cases").glob("*.json"))) == 1                       # nothing written


# R03-44 (worker ym, G2): the two workbook tests copied the real desk (AEM-T1-replay, the AEM customer workbook, CRWV-T1). They now run
# on the SYNTHETIC desk of tests/ym_fx_g2.py: ZZAG-T1-replay v1 (Q2 basis, opening 2026-06-30) and v2 (the same replay re-based to the
# Q3 horizon, opening 2026-09-30; not a correction), the customer workbook made from replay v2, and the practice ZZCP-T1 as the other
# company. Hand values: ym/expected/G2_EXPECTED.md.
try:
    import ym_fx_g2 as YF
except ImportError:                                                     # imported as tests.<module> with only the repo root on sys.path
    from tests import ym_fx_g2 as YF


def test_rebased_horizon_workbook_refused_with_dates_and_template_link(tmp_path):
    from v9.delta import workbook_view as WV
    d = YF.authoring_desk(tmp_path); inbox = d.root / "workbooks/inbox"
    tpl, _c, _f = WV.template_file(d, "en", YF.AG, {"tid": [YF.AG_RP], "v": ["1"]}); (inbox / "ZZAG_Q2_basis_FICTIONAL_copy.xlsx").write_bytes(tpl)
    with pytest.raises(DeltaRefusal) as ei:
        WV.build(d, YF.AG, YF.AG_RP, "ZZAG_Q2_basis_FICTIONAL_copy.xlsx")
    assert ei.value.code == "WORKBOOK_PERIOD_IDENTITY" and "2026-06-30 → 2026-09-30" in str(ei.value) and "re-based horizon" in str(ei.value)
    for lang in ("en", "fr"):
        assert "/workbook/template" in WV.refusal_html(ei.value, d, YF.AG, YF.AG_RP, lang)
    assert (inbox / "ZZAG_Q2_basis_FICTIONAL_copy.xlsx").read_bytes() == tpl


def test_wrong_company_workbook_keeps_its_own_refusal_and_matching_one_says_nothing_to_carry(tmp_path):
    """The wrong-company file here carries no period-identity declaration (an earlier template's shape); with a CURRENT template the
    refusal page wrongly offers a fresh template — see the strict-xfail test below (GENUINE_DEFECT R0344-YM-G2-01)."""
    from v9.delta import workbook_view as WV
    d = YF.authoring_desk(tmp_path); inbox = d.root / "workbooks/inbox"
    (inbox / "ZZAG_undeclared_FICTIONAL.xlsx").write_bytes(YF.undeclared_copy((inbox / YF.CUSTOMER_WB).read_bytes()))
    with pytest.raises(DeltaRefusal) as ei:
        WV.build(d, "ZZCP", "ZZCP-T1", "ZZAG_undeclared_FICTIONAL.xlsx")
    assert ei.value.code == "TEMPLATE_INVALID" and "ENTITY_MISMATCH" in str(ei.value)                    # not described as a re-based horizon
    assert "/workbook/template" not in WV.refusal_html(ei.value, d, "ZZCP", "ZZCP-T1", "en")              # no dead-end template link
    with pytest.raises(DeltaRefusal) as ej:
        WV.build(d, YF.AG, YF.AG_RP, YF.CUSTOMER_WB)
    assert ej.value.code == "NO_CELL_CHANGE" and "nothing to carry over" in str(ej.value)


# R0344-YM-G2-01 (found by ym as a strict xfail; fixed by the R03-44 lead in workbook_view.refusal_html): no template link for a wrong-company workbook.
def test_wrong_company_current_template_refusal_offers_no_template_link(tmp_path):
    from v9.delta import workbook_view as WV
    d = YF.authoring_desk(tmp_path)
    with pytest.raises(DeltaRefusal) as ei:
        WV.build(d, "ZZCP", "ZZCP-T1", YF.CUSTOMER_WB)
    assert ei.value.code == "TEMPLATE_INVALID" and "ENTITY_MISMATCH" in str(ei.value)
    for lang in ("en", "fr"):
        assert "/workbook/template" not in WV.refusal_html(ei.value, d, "ZZCP", "ZZCP-T1", lang)
