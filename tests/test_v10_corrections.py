"""R03-11 W1: correction proposals. The classification is computed from the two cases, a typed label is ignored, the stored
record is never rewritten, and application is possible only in a marked isolated workspace. Independent expectations: the
money comparison and the labels are stated here by hand, not by calling the module's own tables.

R03-44 (worker ym): the last three tests copied the real desk and v10/corrections and linked the real source archive (the prepared
AEM-T1-replay correction). They now run on a fictional workspace (tests/ym_fx_g4.correction_desk): ZZCP-T9-replay v1 cites a later
fictional filing (available 2026-10-28) for two facility facts although its cutoff is 2026-07-29; v2 has a later cutoff; a prepared
correction cites the earlier fictional filing (available at the cutoff; same money in thousands). Both filings and their EDGAR-style
index pages are archived in the workspace's own v10/sources. Hand values: 2 citations (real: 7); binding margin R − 110 = 30 at
release 140. The original real-record assertions are kept, skipped unless YUCLAW_TESTS_PRIVATE_DATA=1 (REAL_RECORD_PROPERTY)."""
import copy
import json
import os
import pathlib
import shutil

import pytest

from v9.delta import chronology as CH, correction_view as CV, corrections as CO, desk as K, research as R, thesis as T, thesis_fixtures as FX, thesis_view as TV, workspace as w
from v9.delta.contracts import DeltaRefusal

try:
    import ym_fx_g4 as YF
except ImportError:
    from tests import ym_fx_g4 as YF

RUN = pathlib.Path("/nonexistent/yuclaw-test-home/yuclaw_test_archive/20261029/run")
CUT = "2026-07-29T21:00:19Z"


def _pair():
    """A fictional case citing a later document for one row, and a corrected copy citing an earlier one."""
    c = FX.fixture_case(); c["information_cutoff"] = CUT
    c["facility"] = {"facts": [{"url": "fixture://q3", "available_at": "2026-10-28T21:00:10Z", "quote": "200 in the later report", "value": "200", "unit": "USD_million", "fact_id": "f:a"}]}
    n = copy.deepcopy(c); n["facility"]["facts"][0] = {"url": "fixture://q2", "available_at": "2026-07-29T21:00:19Z", "quote": "200,000 in the earlier report", "value": "200000", "unit": "USD_thousand", "fact_id": "f:b"}
    n["version"] = "1c"
    return c, n


def _comp(c, n, **k):
    s = FX.fixture_spec(c); s["spec_digest"] = T.spec_digest(s)
    return CO.compute(s, c, n, thesis_id="FICT-T", thesis_version=1, reason="fixture", **k)


def test_citation_only_is_computed_and_same_money_in_other_unit_is_surfaced():
    c, n = _pair(); b = _comp(c, n)
    assert b["classification"]["label"] == CO.CITATION_ONLY and b["diff_counts"]["FINANCIAL"] == 0
    assert [r["path"] for r in b["restated_representation"]] == ["facility.facts[0].unit", "facility.facts[0].value"]
    r_ = b["citations"][0]; assert r_["value_comparison"] == "SAME_AMOUNT_DIFFERENT_UNIT" and r_["old"]["quote"] != r_["proposed"]["quote"] and r_["wording"] == "DIFFERENT_WORDS_SHOWN_BOTH"


def test_typed_label_is_not_trusted():
    c, n = _pair(); n["facility"]["facts"][0]["value"] = "200"                   # 200 thousand is NOT 200 million
    b = _comp(c, n, declared_label=CO.CITATION_ONLY)
    assert b["classification"]["label"] == CO.MATERIAL and b["label_mismatch"] is True and b["citations"][0]["value_comparison"] == "VALUE_DIFFERS"


def test_scale_error_is_material_and_invalidates_preview():
    c, n = _pair(); n["accounts"][1]["opening"]["value"] = "200000"               # a value read in the wrong scale (FICTIONAL)
    b = _comp(c, n)
    assert b["classification"]["label"] == CO.MATERIAL and any(f["path"] == "accounts[1].opening.value" for f in b["financial_changes"])
    c2, n2 = _pair(); b2 = _comp(c2, n2)
    assert CO.preview_token(b, "APPEND_SEPARATE_THESIS", "X") != CO.preview_token(b2, "APPEND_SEPARATE_THESIS", "X")


def test_entity_change_refused_and_no_replacement_is_incomplete():
    c, n = _pair(); n2 = copy.deepcopy(n); n2["entity"] = "OTHER"
    with pytest.raises(DeltaRefusal) as ei:
        _comp(c, n2)
    assert ei.value.code == "CORRECTION_ENTITY"
    n3 = copy.deepcopy(c); n3["facility"]["facts"][0] = {"value": "200", "unit": "USD_million", "fact_id": "f:a"}; n3["version"] = "1c"          # the citation is removed; nothing replaces it
    b = _comp(c, n3)
    assert b["classification"]["label"] == CO.INCOMPLETE and b["classification"]["promotable_as_clean_evidence"] is False and b["citations"][0]["replacement_state"] == "NO_REPLACEMENT"


def test_replacement_published_after_cutoff_is_not_clean():
    c, n = _pair(); n["facility"]["facts"][0]["available_at"] = "2026-08-01T00:00:00Z"
    b = _comp(c, n)
    assert b["classification"]["label"] == CO.INCOMPLETE and b["citations"][0]["replacement_state"] == "REPLACEMENT_AFTER_CUTOFF" and b["audit"]["new"]["status"] == "CITES_AFTER_CUTOFF"


def test_export_replay_preserves_history_and_refuses_authority():
    c, n = _pair(); b = _comp(c, n); s = FX.fixture_spec(c); s["spec_digest"] = T.spec_digest(s)
    rec = {"id": "CP-1", "revision": 2, "parent_revision": 1, "supersedes": None, "created_at": "t", "record_digest": "d", "name": "n", "body": b}
    blob = json.loads(json.dumps(CO.export_blob(None, rec, [dict(rec, revision=1), rec], c, n, s), default=str))
    r_ = CO.replay_export(blob)
    assert r_["status"] == "REPRODUCED" and r_["classification"] == CO.CITATION_ONLY and r_["history_revisions"] == [1, 2] and "NOT_RECHECKED" in r_["source_locations"]
    bad = copy.deepcopy(blob); bad["new_case"]["facility"]["facts"][0]["value"] = "999"
    assert CO.replay_export(bad)["status"] == "NOT_REPRODUCED"
    bad2 = copy.deepcopy(blob); bad2["body"]["confirmation_code"] = "abc"
    with pytest.raises(DeltaRefusal) as ei:
        CO.replay_export(bad2)
    assert ei.value.code == "CORRECTION_AUTHORITY_REFUSED"


def test_store_is_append_only_and_refuses_decision_claims(tmp_path):
    st = R.ResearchStore(tmp_path); a = st.save("CORRECTION", {"x": 1}, name="one"); assert a["id"] == "CP-1" and a["is_owner_decision"] is False
    assert st.save("CORRECTION", {"x": 1}, name="one")["id"] == "CP-1" and len(st.records()) == 1
    b = st.save("CORRECTION", {"x": 2}, parent=a); assert (b["id"], b["revision"], b["parent_revision"]) == ("CP-1", 2, 1) and len(st.history("CP-1")) == 2
    c = st.save("CORRECTION", {"x": 3}, supersedes={"id": "CP-1", "revision": 2}); assert [r["id"] for r in st.current("CORRECTION")] == [c["id"]] and [r["id"] for r in st.superseded("CORRECTION")] == ["CP-1"]
    with pytest.raises(DeltaRefusal):
        st.save("CORRECTION", {"approved": True})
    with pytest.raises(DeltaRefusal):
        st.save("CORRECTION", {"nested": [{"approval_id": "z"}]})


def _fictional(tmp_path, *, isolated=False):
    d = YF.correction_desk(tmp_path / "w")
    if isolated:
        R.mark_isolated(d.root, "test")
    return d


def test_fictional_finding_is_citation_only_and_records_unchanged(tmp_path):
    d = _fictional(tmp_path); doc = CO.prepared(d)[0]; before = (d.root / "theses/theses.jsonl").read_bytes(); cases = sorted(p.name for p in (d.root / "theses/cases").glob("*"))
    b = CV._load_prepared(d, doc)
    assert b["classification"]["label"] == CO.CITATION_ONLY and b["results"]["old"] == b["results"]["new"] and len(b["citations"]) == 2 and b["append_flag"]["would_make_older_information_latest"]
    assert all(r["proposed_archive"]["availability"] == "CONFIRMED_BY_ARCHIVED_FILING_INDEX" and r["old"]["available_at"][:10] == "2026-10-28" and r["proposed"]["available_at"][:10] == "2026-07-29" for r in b["citations"])
    assert all(r["old_archive"]["status"] == "ARCHIVED" and r["value_comparison"] == "SAME_AMOUNT_DIFFERENT_UNIT" for r in b["citations"])
    with pytest.raises(DeltaRefusal) as ei:
        CO.apply_separate_thesis(d, b, doc["new_case"], new_thesis_id=YF.HIST_TID, token=CO.preview_token(b, "APPEND_SEPARATE_THESIS", YF.HIST_TID))
    assert ei.value.code == "NOT_AN_ISOLATED_WORKSPACE" and (d.root / "theses/theses.jsonl").read_bytes() == before and sorted(p.name for p in (d.root / "theses/cases").glob("*")) == cases


def test_fictional_isolated_application_keeps_original_and_needs_a_matching_preview(tmp_path):
    d = _fictional(tmp_path, isolated=True); doc = CO.prepared(d)[0]; b = CV._load_prepared(d, doc); st = TV.store_for(d)
    orig = st.get(YF.CORR_TID, 1)["spec"]["spec_digest"]; latest = st.get(YF.CORR_TID)["version"]
    with pytest.raises(DeltaRefusal) as ei:
        CO.apply_separate_thesis(d, b, doc["new_case"], new_thesis_id=YF.HIST_TID, token="wrong")
    assert ei.value.code == "CORRECTION_PREVIEW_STALE"
    r_ = CO.apply_separate_thesis(d, b, doc["new_case"], new_thesis_id=YF.HIST_TID, token=CO.preview_token(b, "APPEND_SEPARATE_THESIS", YF.HIST_TID))
    assert r_["original_unchanged"] and r_["owner_acceptance"] == "NOT_GRANTED"
    assert st.get(YF.CORR_TID, 1)["spec"]["spec_digest"] == orig and st.get(YF.CORR_TID)["version"] == latest
    hist = st.get(YF.HIST_TID); assert hist["spec"]["correction_of"]["thesis_id"] == YF.CORR_TID and CH.case_cutoff_audit(st.case(hist["spec"]["case"]["digest"]))["status"] == "CLEAN"
    res = T.run_thesis(hist["spec"], st.case(hist["spec"]["case"]["digest"])); assert res["base"]["binding_margin"] == b["results"]["old"]["binding_margin"]
    from decimal import Decimal as D
    assert D(res["base"]["binding_margin"]) == D("30")                           # hand: usable P1 = R − 110 at release 140
    with pytest.raises(DeltaRefusal):                                             # one identity, once
        CO.apply_separate_thesis(d, b, doc["new_case"], new_thesis_id=YF.HIST_TID, token=CO.preview_token(b, "APPEND_SEPARATE_THESIS", YF.HIST_TID))


def test_fictional_page_states_both_choices_in_both_languages(tmp_path):
    d = _fictional(tmp_path); pid = CV.prepared_for(d, YF.CORR_TID); assert pid
    for lang, words in (("en", ("Citation only", "Keep the record with its warning", "separate thesis name", "not offered")), ("fr", ("Citations seulement", "Conserver le dossier", "nom de thèse distinct", "pas proposé"))):
        h = CV.v_correction(d, lang, {"id": [pid]}, csrf="c").decode()
        assert all(w_ in h for w_ in words) and "<form" not in h                  # a workspace that is not isolated offers no application form
        assert all(q in h for q in YF.OLD_QUOTES + YF.NEW_QUOTES)                  # both verbatim passages of each citation


# ---------------------------------------------------------------- the original real-record assertions (opt-in only)
real = pytest.mark.skipif(os.environ.get("YUCLAW_TESTS_PRIVATE_DATA") != "1" or not RUN.exists(),
                          reason="REAL_RECORD_PROPERTY: the prepared AEM-T1-replay correction (7 citations, the AEM capital-expenditure passages) is a "
                                 "real-desk record; this copies the real desk, so it runs only under YUCLAW_TESTS_PRIVATE_DATA=1 (and the copy guard still "
                                 "blocks it under pytest). Synthetic twins: test_fictional_*.")


def _copy_real(tmp_path):
    if not RUN.exists():
        pytest.skip("private run directory not present")
    root = tmp_path / "w"; root.mkdir(); shutil.copytree(RUN / "desk", root / "desk"); (root / "v10").mkdir(); shutil.copytree(RUN / "v10/corrections", root / "v10/corrections")
    (root / "v10/sources").symlink_to(RUN / "v10/sources")
    return K.Desk(root / "desk")


@real
def test_real_aem_finding_is_citation_only_and_real_records_unchanged(tmp_path):
    d = _copy_real(tmp_path); doc = CO.prepared(d)[0]; before = (d.root / "theses/theses.jsonl").read_bytes(); cases = sorted(p.name for p in (d.root / "theses/cases").glob("*"))
    b = CV._load_prepared(d, doc)
    assert b["classification"]["label"] == CO.CITATION_ONLY and b["results"]["old"] == b["results"]["new"] and len(b["citations"]) == 7 and b["append_flag"]["would_make_older_information_latest"]
    assert all(r["proposed_archive"]["availability"] == "CONFIRMED_BY_ARCHIVED_FILING_INDEX" and r["old"]["available_at"][:10] == "2026-10-28" and r["proposed"]["available_at"][:10] == "2026-07-29" for r in b["citations"])
    assert all(r["old_archive"]["status"] == "ARCHIVED" for r in b["citations"])
    with pytest.raises(DeltaRefusal) as ei:
        CO.apply_separate_thesis(d, b, doc["new_case"], new_thesis_id="AEM-T1-hist", token=CO.preview_token(b, "APPEND_SEPARATE_THESIS", "AEM-T1-hist"))
    assert ei.value.code == "NOT_AN_ISOLATED_WORKSPACE" and (d.root / "theses/theses.jsonl").read_bytes() == before and sorted(p.name for p in (d.root / "theses/cases").glob("*")) == cases


@real
def test_isolated_application_keeps_original_and_needs_a_matching_preview(tmp_path):
    d = _copy_real(tmp_path); R.mark_isolated(d.root, "test"); doc = CO.prepared(d)[0]; b = CV._load_prepared(d, doc); st = TV.store_for(d)
    orig = st.get("AEM-T1-replay", 1)["spec"]["spec_digest"]; latest = st.get("AEM-T1-replay")["version"]
    with pytest.raises(DeltaRefusal) as ei:
        CO.apply_separate_thesis(d, b, doc["new_case"], new_thesis_id="AEM-T1-hist", token="wrong")
    assert ei.value.code == "CORRECTION_PREVIEW_STALE"
    r_ = CO.apply_separate_thesis(d, b, doc["new_case"], new_thesis_id="AEM-T1-hist", token=CO.preview_token(b, "APPEND_SEPARATE_THESIS", "AEM-T1-hist"))
    assert r_["original_unchanged"] and r_["owner_acceptance"] == "NOT_GRANTED"
    assert st.get("AEM-T1-replay", 1)["spec"]["spec_digest"] == orig and st.get("AEM-T1-replay")["version"] == latest
    hist = st.get("AEM-T1-hist"); assert hist["spec"]["correction_of"]["thesis_id"] == "AEM-T1-replay" and CH.case_cutoff_audit(st.case(hist["spec"]["case"]["digest"]))["status"] == "CLEAN"
    res = T.run_thesis(hist["spec"], st.case(hist["spec"]["case"]["digest"])); assert res["base"]["binding_margin"] == b["results"]["old"]["binding_margin"]
    with pytest.raises(DeltaRefusal):                                             # one identity, once
        CO.apply_separate_thesis(d, b, doc["new_case"], new_thesis_id="AEM-T1-hist", token=CO.preview_token(b, "APPEND_SEPARATE_THESIS", "AEM-T1-hist"))


@real
def test_page_states_both_choices_in_both_languages(tmp_path):
    d = _copy_real(tmp_path); pid = CV.prepared_for(d, "AEM-T1-replay")
    for lang, words in (("en", ("Citation only", "Keep the record with its warning", "separate thesis name", "not offered")), ("fr", ("Citations seulement", "Conserver le dossier", "nom de thèse distinct", "pas proposé"))):
        h = CV.v_correction(d, lang, {"id": [pid]}, csrf="c").decode()
        assert all(w_ in h for w_ in words) and "<form" not in h                  # the real-style desk offers no application form
        assert "“Total capital expenditures for 2026 (excluding capitalized exploration) remain" in h and "now expected to be between" in h     # both verbatim passages
