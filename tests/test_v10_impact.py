"""R03-10 T6: what a change touches (notebooks, scenarios, review records, workbook proposals) on an isolated copy, using the
FICTIONAL same-URL cash variant of tests/test_v10_routing_v2.py. Notebook weights and selections are never rewritten.
R03-44 (worker ym, order §24): runs on the synthetic watch desk of tests/ym_fx_g5.py (fictional ZZNR-W2 plays CNQ-T2, ZZCP-T1 the
unrelated control; three fictional notebooks). The exposure-bases test read the real desk's card CH-9 and real fund weights: it is kept
as a REAL_RECORD_PROPERTY check (run only with YUCLAW_TESTS_PRIVATE_DATA=1) beside a synthetic twin with hand-computed weights
(run/v10/evidence_r0344_*/ym/expected/G5_EXPECTED.md)."""
import importlib.util
import json
import os
import pathlib

import pytest

from v9.delta import changes as C, desk as K, review_ws as RW, workbook_view as WV

_s = importlib.util.spec_from_file_location("rt", pathlib.Path(__file__).with_name("test_v10_routing_v2.py")); RT = importlib.util.module_from_spec(_s); _s.loader.exec_module(RT)
iso = RT.iso
T2 = RT.T2
RUN = pathlib.Path("/nonexistent/yuclaw-test-home/yuclaw_test_archive/20261029/run")


def _import_cash_change(iso):
    RT._variant(iso, "fs_cash_60", RT.FS_URL, RT._cash)
    f, _ = RT._deliver(iso, "fict-fs-cash", RT.FS_URL); assert f["state"] == "COMPUTED_DRAFT"
    return next(r for r in reversed(C.ChangeStore(iso / "desk/changes").records()) if r["card"]["thesis_id"] == T2)


def test_t6_exact_dependency_impact_and_an_unchanged_control(iso):
    nb_bytes = (iso / "desk/notebooks/notebooks.jsonl").read_bytes()
    tpl, _c, _f = WV.template_file(K.Desk(iso / "desk"), "en", "ZZNR", {"tid": [T2], "v": ["1"]})
    (iso / "desk/workbooks/inbox/ZZNR_W2_v1_basis_FICTIONAL_copy.xlsx").write_bytes(tpl)
    sc = RW.ScenarioStore(iso / "desk/review").save(iso / "desk", thesis_id=T2, thesis_version=1, selection={"U-capex": [2], "U-ocbase": [0]}, name="pinned before the change")
    rec = _import_cash_change(iso)
    im = C.impact(K.Desk(iso / "desk"), rec["card"])
    assert im["path"]["case_inputs"] == ["accounts.0.opening.value"] and im["path"]["thesis_inputs"] == ["opening_usable_cash"]      # the exact changed number and the assumption that follows it
    nbs = {n["notebook_id"]: n for n in im["notebooks"]}
    assert set(nbs) == {"NB-1", "NB-2", "NB-3"} and all(n["status"].startswith("PINNED") and n["weights_unchanged"] for n in nbs.values())
    assert (iso / "desk/notebooks/notebooks.jsonl").read_bytes() == nb_bytes                                  # pinned selections and weights untouched
    assert [s_["scenario_id"] for s_ in im["scenarios"]] == [sc["scenario_id"]] and im["scenarios"][0]["status"].startswith("PINNED") and im["scenarios"][0]["pinned_version"] == 1
    assert RW.ScenarioStore(iso / "desk/review").get(sc["scenario_id"])["revision"] == 1                     # never auto-revised by a report
    wb = {w_["workbook"]: w_ for w_ in im["workbook_proposals"]}
    assert wb["ZZNR_W2_v1_basis_FICTIONAL_copy.xlsx"]["status"] == "PROPOSAL_AVAILABLE" and wb["ZZNR_W2_v1_basis_FICTIONAL_copy.xlsx"]["cells"] == 1
    assert {r_["matter_id"] for r_ in im["review_records"]} >= {"M:ZZNR:U-capex", "M:ZZNR:U-ocbase"} and all(r_["thesis_version"] == 2 for r_ in im["review_records"])
    un = {u["thesis_id"]: u for u in im["unaffected"]}
    assert RT.CONTROL in un and un[RT.CONTROL]["result_unchanged_since_card"] is True                       # unrelated control recomputed, unchanged
    assert im["writes"] == "NONE"


def test_t6_exposure_bases_dates_and_no_return_claim_synthetic(iso):
    """Twin of the real-record check below: the fictional notebooks bound to ZZNR-W2. NB-2 = ZZSW 50 + ZZLT 50 gives three bases for
    ZZNR (swap reference 20, ordinary 4.5, sponsor look-through 7.25), never added; NB-3 mixes 2026-10-30 and 2026-11-02 tables."""
    card = _import_cash_change(iso)["card"]
    im = C.impact(K.Desk(iso / "desk"), card); nbs = {n["notebook_id"]: n for n in im["notebooks"]}
    nb2 = nbs["NB-2"]["exposure_by_fund_and_basis"]
    assert nb2 == {"ZZSW:SWAP_REFERENCE": "20", "ZZLT:ORDINARY_HOLDINGS": "4.5", "ZZLT:SPONSOR_LOOK_THROUGH": "7.25"}      # three bases, never added
    assert nbs["NB-3"]["combined_status"] == "SIDE_BY_SIDE_ONLY" and len(nbs["NB-3"]["snapshot_dates"]) == 2                  # different snapshot dates: no combined number
    assert nbs["NB-1"]["combined_status"] == "COMBINED_SAME_DATE" and nbs["NB-1"]["snapshot_dates"] == ["2026-11-02"]
    blob = json.dumps(im).lower()
    assert not any(k in blob for k in ('"etf_return', '"price_effect"', '"expected_loss', '"probability"', '"covariance'))
    assert all("not a price effect" in n["note"] for n in nbs.values())


@pytest.mark.skipif(os.environ.get("YUCLAW_TESTS_PRIVATE_DATA") != "1",
                    reason="REAL_RECORD_PROPERTY: asserts the real desk's card CH-9 and real fund weights (HXE/ENCC); synthetic twin: test_t6_exposure_bases_dates_and_no_return_claim_synthetic")
def test_t6_exposure_bases_dates_and_no_return_claim():
    """Read-only on the real desk under explicit authority (YUCLAW_TESTS_PRIVATE_DATA=1); never copied."""
    card = next(r["card"] for r in C.ChangeStore(RUN / "desk/changes").records() if r["card_id"] == "CH-9")
    im = C.impact(K.Desk(RUN / "desk"), card); nbs = {n["notebook_id"]: n for n in im["notebooks"]}
    nb2 = nbs["NB-2"]["exposure_by_fund_and_basis"]
    assert nb2 == {"HXE:SWAP_REFERENCE": "25.14", "ENCC:ORDINARY_HOLDINGS": "5.66", "ENCC:SPONSOR_LOOK_THROUGH": "9.3"}      # three bases, never added
    assert nbs["NB-3"]["combined_status"] == "SIDE_BY_SIDE_ONLY" and len(nbs["NB-3"]["snapshot_dates"]) == 2                  # different snapshot dates: no combined number
    blob = json.dumps(im).lower()
    assert not any(k in blob for k in ('"etf_return', '"price_effect"', '"expected_loss', '"probability"', '"covariance'))
    assert all("not a price effect" in n["note"] for n in nbs.values())
