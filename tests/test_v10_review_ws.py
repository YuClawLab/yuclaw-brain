"""R03-6 N4: consequence-based review workspace — groups, competing readings, drafts only, stale drafts, no owner action.

R03-44 (worker ym): this copied the real desk's theses/review/notebooks and read the real catalog. It now runs on a fictional practice
workspace (tests/ym_fx_g4.review_desk): ZZNR-T7 stands in for CNQ-T2, ZZCP-T7-put for CIFR-T1-put, the fictional catalog company
ZZIV for IVN (reporting currency settled by a quoted passage). Hand values (CAD millions): U-capex readings → minimum margins
70 / 20 / −60 (HOLDS, HOLDS, FAILS); template cells IN_CAPEX_2027 / IN_CAPEX_2028 (real: Y1 / Y2); notebook NB-1."""
import copy
import json
import shutil

import pytest

from v9.delta import review_ws as R, thesis as T
from v9.delta.contracts import DeltaRefusal

try:
    import ym_fx_g4 as YF
except ImportError:
    from tests import ym_fx_g4 as YF

CAP, REL, REFI = f"{YF.REVIEW_TID}:U-capex", f"{YF.GATED_TID}:U-release", f"{YF.REVIEW_TID}:U-refi"


@pytest.fixture
def desk(tmp_path):
    src = YF.review_desk(tmp_path / "src").root
    for d in ("theses", "review", "notebooks"):
        shutil.copytree(src / d, tmp_path / d)
    (tmp_path / "canada").mkdir(); shutil.copy(src / "canada/CATALOG_v2.json", tmp_path / "canada/CATALOG_v2.json")
    (tmp_path / "review" / "drafts.jsonl").unlink(missing_ok=True)
    return tmp_path


def _ws(desk):
    ov = json.loads((desk / "review/overlay.json").read_text())["items"]; cat = json.loads((desk / "canada/CATALOG_v2.json").read_text())
    return R.workspace(desk, [YF.REVIEW_TID, YF.GATED_TID], overlay=ov, catalog=cat)


def test_groups_readings_ranking_and_source_resolved_metadata(desk):
    ws = _ws(desk); by = {i["item_id"]: i for i in ws["items"]}
    ivn = by[f"{YF.RESOLVED}:reporting_currency"]
    assert ivn["group"] == "RESOLVED_BY_SOURCE" and ivn["owner_reviewed"] is False and "NOT owner-approved" in ivn["status"] and "U.S. dollars" in ivn["resolution"]["quote"]
    cap = by[CAP]
    assert cap["group"] == "INTERPRETATION" and len(cap["readings"]) == 3 and {r["status"] for r in cap["readings"]} == {"HOLDS", "FAILS"} and cap["flips_condition"]
    from decimal import Decimal as D
    assert [D(r["min_margin"]) for r in cap["readings"]] == [D("70"), D("20"), D("-60")]
    assert cap["affected"]["template_cells"] == ["IN_CAPEX_2027", "IN_CAPEX_2028"] and "NB-1" in cap["affected"]["notebooks"]
    rel = by[REL]
    assert rel["group"] == "SOURCE_RESEARCH" and "P-alloc stays UNKNOWN" in rel["research_note"]["en"] and rel["next_source"]
    interp = [i for i in ws["items"] if i["group"] == "INTERPRETATION"]
    keys = [(not i["flips_condition"], -float(i["modeled_swing"] or 0)) for i in interp]
    assert len(interp) >= 2 and keys == sorted(keys) and interp[0]["item_id"] == CAP                    # flips first, then swing
    assert by[REFI]["candidate_values_known"] is False and by[REFI]["readings"] == []
    assert ws["owner_actions_synthesized"] == 0 and R.owner_packet(ws)["decisions"] == []


def test_draft_changes_only_a_draft_calculation_and_never_accepts(desk):
    jr = (desk / "theses/theses.jsonl").read_text(); st = R.DraftStore(desk / "review")
    d = st.act(desk, item_id=CAP, action="SAVE_DRAFT", reading=0, actor_label="test")
    assert d["draft_calculation"]["status"] == "HOLDS" and d["draft_calculation"]["accepted_baseline_unchanged"] and d["is_owner_decision"] is False
    assert st.act(desk, item_id=CAP, action="SAVE_DRAFT", reading=0, actor_label="test")["key"] == d["key"] and len(st.records()) == 1
    assert (desk / "theses/theses.jsonl").read_text() == jr                       # the accepted baseline and journal are untouched
    with pytest.raises(DeltaRefusal, match="ACCEPT_REQUIRES_OWNER"):
        st.act(desk, item_id=CAP, action="ACCEPT", reading=0, actor_label="test")
    with pytest.raises(DeltaRefusal, match="supported readings"):
        st.act(desk, item_id=CAP, action="SAVE_DRAFT", reading=9, actor_label="test")
    assert _ws(desk)["items"][[i["item_id"] for i in _ws(desk)["items"]].index(CAP)]["drafts"][0]["state"] == "CURRENT"


def test_a_source_version_change_makes_drafts_stale(desk):
    st = R.DraftStore(desk / "review"); st.act(desk, item_id=CAP, action="SAVE_DRAFT", reading=1, actor_label="test")
    ts = T.ThesisStore(desk / "theses"); cur = ts.get(YF.REVIEW_TID); s2 = copy.deepcopy(cur["spec"]); s2["threshold"] = "100"; s2.pop("spec_digest")
    ts.save(s2, thesis_id=YF.REVIEW_TID, note="new version (test)")
    it = next(i for i in _ws(desk)["items"] if i["item_id"] == CAP)
    assert it["drafts"][0]["state"].startswith("STALE") and "cannot be accepted" in it["drafts"][0]["state"]


def test_page_renders_both_languages_without_scripts(tmp_path):
    from v9.delta import review_view as RV
    d = YF.review_desk(tmp_path / "page")
    with YF.review_patch():
        en = RV.v_review(d, "en", {}).decode(); fr = RV.v_review(d, "fr", {}).decode()
    assert "Needs your judgment" in en and "Demande votre jugement" in fr and "<script" not in en and "not owner-approved" in en and "texte original, anglais" in fr
    assert "U-capex" in en and YF.RESOLVED in fr                                    # the fictional matters are on the page
