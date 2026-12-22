"""R03-6 N2: ETF exposure notebook — bases kept apart, no normalization, mixed dates side by side, saved/reopened unchanged."""
import json
import pathlib
import urllib.parse

import pytest

from v9.delta import notebook as N
from v9.delta.contracts import DeltaRefusal

FX = {"schema": N.SCHEMA, "funds": [{"ticker": "FA", "weight": "50"}, {"ticker": "FB", "weight": "30"}, {"ticker": "FC", "weight": "20"}], "declared_total": "100"}
COND = {"fict:I1": [{"thesis_id": "T-I1", "evaluated": True, "owner_reviewed": False}]}


def test_reference_basket_keeps_ordinary_and_reference_apart():
    v = N.build(FX, N.fixture_catalog(), COND); b = v["combined"]["bases"]
    o = {i["issuer"]: i["weight"] for i in b["ORDINARY_HOLDINGS"]["issuers"]}; r = {i["issuer"]: i["weight"] for i in b["SWAP_REFERENCE"]["issuers"]}
    assert o == {"fict:I1": "23", "fict:I2": "15", "fict:I3": "15"} and r == {"fict:I1": "12"}
    other = lambda x: sum(float(x[k]) for k in ("unmatched", "cash_other", "held_fund", "not_shown", "file_residual"))
    assert other(b["ORDINARY_HOLDINGS"]) == 27 and other(b["SWAP_REFERENCE"]) == 8
    assert b["ORDINARY_HOLDINGS"]["coverage"]["evaluated"] == "23" and b["SWAP_REFERENCE"]["coverage"]["evaluated"] == "12" and b["ORDINARY_HOLDINGS"]["coverage"]["owner_reviewed"] == "0"
    assert "35" not in json.dumps(v["combined"])                       # never one legal-ownership number


@pytest.mark.parametrize("funds,total,code", [([("FA", "50"), ("FB", "30"), ("FC", "10")], "100", "nothing is normalized"), ([("FA", "-5"), ("FB", "105")], "100", "non-negative"),
                                               ([("FA", "50"), ("FB", None)], "100", "every selected fund"), ([("FA", "50"), ("FA", "50")], "100", "twice"),
                                               ([("FA", "1"), ("FB", "1"), ("FC", "1"), ("FD", "1")], "4", "1 to 3"), ([("ZZZ", "100")], "100", "not a verified")])
def test_invalid_selections_are_refused_not_repaired(funds, total, code):
    nb = {"schema": N.SCHEMA, "funds": [{"ticker": t, "weight": w_} for t, w_ in funds], "declared_total": total}
    with pytest.raises(DeltaRefusal, match=code):
        N.build(nb, N.fixture_catalog())


def test_no_weights_gives_matrix_only_and_mixed_dates_side_by_side():
    cat = N.fixture_catalog(); v = N.build({"schema": N.SCHEMA, "funds": [{"ticker": "FA"}, {"ticker": "FC"}]}, cat)
    assert v["combined"]["status"] == "NO_WEIGHTS" and v["matrix"]
    cat["etfs"]["FB"]["holdings"]["as_of"] = "2025-11-30"
    v = N.build(dict(FX), cat)
    assert v["combined"]["status"] == "SIDE_BY_SIDE_ONLY" and "bases" not in v["combined"]


def test_store_reopens_unchanged_and_never_duplicates(tmp_path):
    st = N.NotebookStore(tmp_path); cat = N.fixture_catalog()
    a = st.save(dict(FX, question={"text": "q", "lang": "en"}), cat); b = st.save(dict(FX, question={"text": "q", "lang": "en"}), cat)
    assert a["notebook_id"] == b["notebook_id"] == "NB-1" and len(st.records()) == 1
    got = st.get("NB-1"); assert got["funds"] == FX["funds"] and got["declared_total"] == "100"
    c = st.save(dict(FX, cutoff="2026-11-05"), cat, notebook_id="NB-1"); assert c["version"] == 2 and st.get("NB-1", 1)["funds"] == FX["funds"]


RUN = pathlib.Path("/nonexistent/yuclaw-test-home/yuclaw_test_archive/20261029/run")


def _yf():
    try:
        import ym_fx_g5 as YF
    except ImportError:
        from tests import ym_fx_g5 as YF
    return YF


def test_notebooks_combined_bases_class_lines_and_language_switch_synthetic(tmp_path):
    """R03-44 (worker ym, order §24) twin of the real-record check below, on FICTIONAL funds (tests/ym_fx_g5.py notebook_desk; hand
    values in ym/expected/G5_EXPECTED.md): one same-date fund combines; ordinary holdings, swap reference and the sponsor look-through
    stay separate bases (held fund 13.2 and not-shown 9 kept as categories); mixed dates are side by side only; a share-class line is
    never merged with an unstated class; EN/FR pages keep the notebook and format numbers per language."""
    from v9.delta import notebook_view as NV
    YF = _yf(); d, cat = YF.notebook_desk(tmp_path); st = NV.store_for(d)
    v1 = N.build(st.get("NB-1"), cat, N.conditions_from_desk(d.root, cat))
    assert v1["combined"]["status"] == "COMBINED_SAME_DATE" and v1["dates"] == ["2026-11-02"]
    v2 = N.build(st.get("NB-2"), cat); b = v2["combined"]["bases"]
    assert set(b) == {"ORDINARY_HOLDINGS", "SWAP_REFERENCE"} and float(b["ORDINARY_HOLDINGS"]["held_fund"]) == pytest.approx(13.2) and float(b["ORDINARY_HOLDINGS"]["not_shown"]) == pytest.approx(9)
    assert {i["issuer"]: i["weight"] for i in b["ORDINARY_HOLDINGS"]["issuers"]}["fict:ZZNR"] == "3.15" and {i["issuer"]: i["weight"] for i in b["SWAP_REFERENCE"]["issuers"]}["fict:ZZNR"] == "10"
    assert "ZZLT:SPONSOR_LOOK_THROUGH" in v2["columns"] and all("ZZLT" not in r["funds"] for k, r in b.items() if k == "SWAP_REFERENCE")
    assert N.build(st.get("NB-3"), cat)["combined"]["status"] == "SIDE_BY_SIDE_ONLY"
    tk = [m for m in N.build({"schema": N.SCHEMA, "funds": [{"ticker": "ZZMA"}, {"ticker": "ZZCO"}]}, cat)["matrix"] if "ZZ TK" in m["name"]]
    assert len(tk) == 2 and any(m["issuer"].endswith("#class-not-stated") for m in tk)  # class B never merged with an unstated class
    en = NV.v_notebook(d, "en", urllib.parse.parse_qs("nb=NB-2")).decode(); fr = NV.v_notebook(d, "fr", urllib.parse.parse_qs("nb=NB-2")).decode()
    assert "3.15" in en and "3,15" in fr and "nb=NB-2" in en and "<script" not in en


@pytest.mark.skipif(__import__("os").environ.get("YUCLAW_TESTS_PRIVATE_DATA") != "1",
                    reason="REAL_RECORD_PROPERTY: asserts the real desk's notebooks NB-1..3 over the real catalog (BlackRock/Global X funds, Teck class lines); synthetic twin: test_notebooks_combined_bases_class_lines_and_language_switch_synthetic")
def test_real_notebooks_blackrock_combined_globalx_bases_and_language_switch():
    """Read-only on the real desk under explicit authority (YUCLAW_TESTS_PRIVATE_DATA=1); never copied."""
    from v9.delta import desk as K, notebook_view as NV
    cat = json.loads((RUN / "desk/canada/CATALOG_v7.json").read_text()); d = K.Desk(RUN / "desk"); st = NV.store_for(d)
    v1 = N.build(st.get("NB-1"), cat, N.conditions_from_desk(RUN / "desk", cat))
    assert v1["combined"]["status"] == "COMBINED_SAME_DATE" and v1["dates"] == ["2026-11-02"]
    v2 = N.build(st.get("NB-2"), cat); b = v2["combined"]["bases"]
    assert set(b) == {"ORDINARY_HOLDINGS", "SWAP_REFERENCE"} and float(b["ORDINARY_HOLDINGS"]["held_fund"]) == pytest.approx(19.005) and float(b["ORDINARY_HOLDINGS"]["not_shown"]) > 0
    assert "ENCC:SPONSOR_LOOK_THROUGH" in v2["columns"] and all("ENCC" not in r["funds"] for k, r in b.items() if k == "SWAP_REFERENCE")
    assert N.build(st.get("NB-3"), cat)["combined"]["status"] == "SIDE_BY_SIDE_ONLY"
    teck = [m for m in N.build({"schema": N.SCHEMA, "funds": [{"ticker": "XMA"}, {"ticker": "COPP"}]}, cat)["matrix"] if "TECK" in m["name"] or "Teck" in m["name"]]
    assert len(teck) == 2 and any(m["issuer"].endswith("#class-not-stated") for m in teck)  # class B never merged with an unstated class
    en = NV.v_notebook(d, "en", urllib.parse.parse_qs("nb=NB-2")).decode(); fr = NV.v_notebook(d, "fr", urllib.parse.parse_qs("nb=NB-2")).decode()
    assert "12.57" in en and "12,57" in fr and "nb=NB-2" in en and "<script" not in en


def test_newer_condition_marks_a_draft_without_changing_the_notebook(tmp_path):
    """R03-44 (worker ym, order §24): formerly read the real NB-1 (moved by the real CNQ Q3 filing). Now the FICTIONAL watch desk: a
    notebook bound to ZZNR-W1 v1 and ZZNR-W2 v1; the fictional same-URL statements variant (cash 80 → 60) moves both theses to v2."""
    YF = _yf(); root = YF.watch_root(tmp_path); desk = root / "desk"
    from v9.delta import desk as K, notebook_view as NV, thesis as T
    st_t = T.ThesisStore(desk / "theses"); cat = YF.catalog(); st = NV.store_for(K.Desk(desk))
    saved = st.save({"schema": N.SCHEMA, "funds": [{"ticker": "ZZEF", "weight": "100"}], "declared_total": "100", "catalog": {"file": "CATALOG_v2.json"},
                     "bindings": {t: {"version": st_t.get(t)["version"], "spec_digest": st_t.get(t)["spec_digest"]} for t in YF.TIDS}}, cat)
    nb = st.get(saved["notebook_id"]); assert N.staleness(nb, desk, "CATALOG_v2.json") == []
    YF.variant(root, "fs_cash_60", YF.cash); f, _ = YF.deliver(root, "fict-fs-cash", YF.FS_URL); assert f["state"] == "COMPUTED_DRAFT"
    live = N.staleness(nb, desk, "CATALOG_v2.json")
    assert {x["thesis_id"] for x in live} == set(YF.TIDS) and all(x["status"] == "NEW_DRAFT_AVAILABLE" and x["bound_version"] == 1 and x["available_version"] == 2 for x in live)
    old = dict(nb, bindings=dict(nb["bindings"], **{YF.TIDS[1]: {"version": 1, "spec_digest": "0" * 64}}))
    s = N.staleness(old, desk, "CATALOG_v8.json")
    assert {x["kind"] for x in s} == {"THESIS", "CATALOG"} and all(x["status"] == "NEW_DRAFT_AVAILABLE" for x in s)
    assert st.get(saved["notebook_id"]) == nb                                  # the saved notebook is untouched
