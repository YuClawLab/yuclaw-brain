"""R03-11 W6: pinned boards on a copy of the desk. Comparable and incomparable pairs are told apart, pins never move.

R03-44 (worker ym, G2): runs on the SYNTHETIC desk of tests/ym_fx_g2.py instead of a copy of the real desk. ZZQN-T2 v4 plays CNQ-T2 v4
(open question U-ocbase with a second recorded reading), ZZQN-T2 v3 / ZZQN-T1 v2 play the older CNQ pins, ZZAG-T1 v4 (Q3 basis, opening
2026-09-30) and ZZAG-T1-replay v1 (Q2 basis, opening 2026-06-30) play the AEM pair on different horizons."""
import json, pathlib, shutil

import pytest

from v9.delta import authoring as A, board as BD, board_view as BV, desk as K, research as R, thesis as T, thesis_view as TV
from v9.delta.contracts import DeltaRefusal

try:
    import ym_fx_g2 as YF
except ImportError:                                                     # imported as tests.<module> with only the repo root on sys.path
    from tests import ym_fx_g2 as YF


@pytest.fixture
def d(tmp_path):
    return YF.authoring_desk(tmp_path, workbooks=False)


def _cnq_refs():
    return [{"thesis_id": "ZZQN-T2", "version": 4, "name": "ZZQN base"}, {"thesis_id": "ZZQN-T2", "version": 4, "selection": {"U-ocbase": 1}, "name": "ZZQN annualized reading"}]


def test_board_pins_compares_and_replays(d):
    b = BD.build_board(d, _cnq_refs()); assert len(b["columns"]) == 2 and b["pairs"][0]["comparable"] is True and b["shared"]["same_case"] is True and "not independent" in b["shared"]["statement"]
    rec = R.ResearchStore(d.root).save("BOARD", b, name="ZZQN assumption comparison")
    r_ = BD.reopen(d, rec); assert r_["status"] == "REPRODUCED" and r_["columns"][0]["spec_digest"] == b["columns"][0]["spec_digest"]
    blob = json.loads(json.dumps(BD.export_blob(d, rec), default=str)); assert BD.replay_export(blob)["status"] == "REPRODUCED"
    tampered = json.loads(json.dumps(blob)); tampered["body"]["columns"][0]["result"]["status"] = "HOLDS_FAKE"; tampered["body"]["board_digest"] = "x"
    assert BD.replay_export(tampered)["status"] == "NOT_REPRODUCED"


def test_limit_and_authority(d):
    with pytest.raises(DeltaRefusal):
        BD.build_board(d, _cnq_refs() * 3)
    b = BD.build_board(d, _cnq_refs()); rec = R.ResearchStore(d.root).save("BOARD", b, name="x"); blob = json.loads(json.dumps(BD.export_blob(d, rec), default=str)); blob["body"]["approval_id"] = "z"
    with pytest.raises(DeltaRefusal) as ei:
        BD.replay_export(blob)
    assert ei.value.code == "BOARD_AUTHORITY_REFUSED"


def test_incomparable_horizon_suppresses_arithmetic(d):
    b = BD.build_board(d, [{"thesis_id": "ZZAG-T1", "version": 4, "name": "ZZAG Q3 basis"}, {"thesis_id": "ZZAG-T1-replay", "version": 1, "name": "ZZAG Q2 replay"}])
    p = b["pairs"][0]; assert p["comparable"] is False and p["margin_delta"] is None and p["suppressed"] and p["blocking"]
    h = BV._table(d, "en", b); assert "no arithmetic" in h or "no arithmetic between" in p["suppressed"]


def test_newer_evidence_gives_preview_not_mutation(d):
    b = BD.build_board(d, [{"thesis_id": "ZZQN-T2", "version": 3, "name": "old"}, {"thesis_id": "ZZQN-T1", "version": 2, "name": "t1"}])
    st = R.ResearchStore(d.root); rec = st.save("BOARD", b, name="older board")
    rp = BD.rebase_preview(d, rec); assert rp["any_newer"] and any(c["state"] == "NEWER_DRAFT_AVAILABLE" for c in rp["columns"])
    new = BD.rebase(d, rec); assert new["revision"] == 2 and new["body"]["columns"][0]["version"] != 3
    assert st.get(rec["id"], 1)["body"]["board_digest"] == b["board_digest"] and BD.reopen(d, st.get(rec["id"], 1))["status"] == "REPRODUCED"


def test_notes_are_plain_text_and_attached(d):
    rec = R.ResearchStore(d.root).save("BOARD", BD.build_board(d, _cnq_refs()), name="n")
    n = BD.annotate(d, rec["id"], target={"column": "ZZQN base"}, text="<script>alert(1)</script>\u0000 hello"); assert "<script>" in n["body"]["text"] and "\u0000" not in n["body"]["text"]
    h = BV.v_board(d, "en", {"id": [rec["id"]]}, csrf="c").decode(); assert "<script>alert" not in h and "&lt;script&gt;" in h
    with pytest.raises(DeltaRefusal):
        BD.annotate(d, rec["id"], target={"bad": "x"}, text="t")
    with pytest.raises(DeltaRefusal):
        BD.annotate(d, rec["id"], target={"column": "x"}, text="   ")


def test_pages_in_both_languages_keep_selections(d):
    q = {"c1": ["ZZQN-T2.v4"], "c1n": ["ZZQN base"], "c2": ["ZZQN-T2.v4"], "c2r": ["U-ocbase:1"], "c2n": ["ZZQN alt"]}
    for lang, w_ in (("en", "Comparison board"), ("fr", "Tableau de comparaison")):
        h = BV.v_board(d, lang, dict(q), csrf="c").decode(); assert w_ in h and "ZZQN alt" in h and "<form" in h and 'selected' in h
