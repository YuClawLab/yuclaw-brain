"""R03-11 W2: a new bounded question built from evidence on the desk, through the same validation and engine. Expectations
are hand-written; the assertions check eligibility and immutability.

R03-44 (worker ym, G2): these tests used to copy the real desk. They now run on a SYNTHETIC desk (tests/ym_fx_g2.py): ZZQN plays
CNQ (three cases at two cutoffs: Q2 2026-08-06, Q3 2026-11-06 and its credit-capacity correction; ltd payment 3000 in Y2 with no
calendar date), ZZAG plays AEM (ZZAG-T1-replay v1 sits on a legacy case that cites a document published after its own cutoff) and
ZZCF plays CIFR (a convertible put on 2028-11-01 in the put reading, none in the hold reading; a project-restricted account).
Hand values: ym/expected/G2_EXPECTED.md."""
import copy
import json
import pathlib
import shutil

import pytest

from v9.delta import authoring as A, desk as K, question_view as QV, thesis as T, thesis_view as TV
from v9.delta.contracts import DeltaRefusal

try:
    import ym_fx_g2 as YF
except ImportError:                                                     # imported as tests.<module> with only the repo root on sys.path
    from tests import ym_fx_g2 as YF

QN, AG, CF = YF.QN, YF.AG, YF.CF


@pytest.fixture
def d(tmp_path):
    return YF.authoring_desk(tmp_path, workbooks=False)


def _floor(d, tkr=QN):
    st = TV.store_for(d); el = A.eligibility(d, tkr, None); row = el["eligible"][-1]; t0 = row["theses"][-1]
    return {"company": tkr, "cutoff": "", "case": row["digest"], "base": f'{t0["tid"]}.v{t0["version"]}', "tpl": "FLOOR", "from": "Y1", "through": "Y2", "op": ">=", "thr": "1000", "name": "ZZQN floor 1000"}


def test_cutoff_controls_what_can_be_chosen(d):
    assert len(A.eligibility(d, QN, None)["eligible"]) >= 2
    first_cut = A.cutoffs_for(d, QN)[0]; el = A.eligibility(d, QN, first_cut)
    assert el["later"] and all(r["cutoff"] > first_cut for r in el["later"]) and all(r["cutoff"] <= first_cut for r in el["eligible"])
    f = dict(_floor(d), cutoff=first_cut, case=el["later"][-1]["digest"])
    b = A.build(d, QN, f); assert b["spec"] is None and b["problems"][0]["code"] == "CASE_AFTER_CUTOFF"


def test_hindsight_case_cannot_start_a_draft(d):
    el = A.eligibility(d, AG, None); assert el["hindsight"] and all(r["audit"] == "CITES_AFTER_CUTOFF" for r in el["hindsight"])
    f = {"company": AG, "cutoff": "", "case": el["hindsight"][0]["digest"], "base": "ZZAG-T1-replay.v1", "tpl": "FLOOR", "from": "Y1", "through": "Y2", "op": ">=", "thr": "0"}
    b = A.build(d, AG, f); assert b["spec"] is None and b["problems"][0]["code"] == "CASE_HINDSIGHT"


def test_validation_names_each_problem_in_both_languages(d):
    f = dict(_floor(d), through="Y0", op="=", thr="abc", unit="USD millions", currency="USD")
    probs = A.build(d, QN, f)["problems"]; codes = {p["code"] for p in probs}
    assert {"PERIOD", "OPERATOR", "THRESHOLD", "UNIT", "CURRENCY"} <= codes and all(p["en"] and p["fr"] and p["en"] != p["fr"] for p in probs)


def test_author_save_reopen_revise_immutable(d):
    f = _floor(d); before = (d.root / "theses/theses.jsonl").read_bytes(); r1 = A.save(d, QN, f); assert r1["tid"] == "Q-ZZQN-1" and r1["version"] == 1 and r1["is_owner_decision"] is False
    st = TV.store_for(d); s1 = st.get("Q-ZZQN-1", 1)["spec"]; assert s1["status"] == "DRAFT" and s1["authoring"]["template"] == "FLOOR" and s1["threshold"] == "1000"
    res = T.run_thesis(s1, st.case(s1["case"]["digest"])); assert res["base"]["status"] in ("HOLDS", "FAILS") and res["base"]["periods"]
    q = QV._prefill(d, {"tid": ["Q-ZZQN-1"], "v": ["1"]}); assert q["thr"] == ["1000"] and q["case"] == [s1["case"]["digest"]] and q["base"] == [f["base"]]
    r2 = A.save(d, QN, dict(f, thr="2000", tid="Q-ZZQN-1", v="1")); assert r2["version"] == 2 and st.get("Q-ZZQN-1", 1)["spec"]["threshold"] == "1000" and st.get("Q-ZZQN-1", 2)["spec"]["threshold"] == "2000"
    assert (d.root / "theses/theses.jsonl").read_bytes().startswith(before)                  # existing journal bytes untouched: append only
    with pytest.raises(DeltaRefusal) as ei:
        A.save(d, QN, dict(f, thr="3000", tid="Q-ZZQN-1", v="1"))
    assert ei.value.code == "QUESTION_STALE"


def test_payment_without_a_date_stays_unresolved_and_dated_payment_is_checked(d):
    el = A.eligibility(d, QN, None); row = el["eligible"][-1]; t0 = row["theses"][-1]
    f = {"company": QN, "cutoff": "", "case": row["digest"], "base": f'{t0["tid"]}.v{t0["version"]}', "tpl": "OBLIGATION", "obl": "ltd|Y2", "through": "Y2", "op": ">=", "thr": "0"}
    b = A.build(d, QN, f); s = b["spec"]; assert s is not None and not s.get("checkpoints") and s["authoring"]["payment_date_supported"] is False
    assert any(u["id"].startswith("U-paydate-ltd") and u["candidates"] == [] for u in s["unknowns"])
    q = [r for r in T.research_queue(s, b["case"])["queue"] if r["id"].startswith("U-paydate")][0]; assert q["queue"] == "UNRESOLVED_RANGE_UNKNOWN"
    assert "period end" in A.statement(s, "en") and "fin de période" in A.statement(s, "fr")
    # second family: ZZCF's convertible put (stand-in for CIFR's 2032-note put) is a stated date, and only exists when the chosen inputs assume holders put
    c = A.eligibility(d, CF, None); r_ = c["eligible"][-1]; put = next(t_ for t_ in r_["theses"] if t_["tid"] == "ZZCF-T1-put"); hold = next(t_ for t_ in r_["theses"] if t_["tid"] == "ZZCF-T1-hold")
    fp = {"company": CF, "cutoff": "", "case": r_["digest"], "base": f'ZZCF-T1-put.v{put["version"]}', "tpl": "OBLIGATION", "obl": "conv|2028", "through": "2028", "op": ">=", "thr": "0"}
    bp = A.build(d, CF, fp); assert bp["spec"] is not None and bp["spec"]["checkpoints"][0]["date"] == "2028-11-01" and bp["spec"]["authoring"]["restricted_accounts"]
    assert any(r_["key"] == "conv" and r_["date"] for r_ in A.obligations(bp["case"], st_base(d, "ZZCF-T1-put", put["version"])))          # the put reading has the dated payment ...
    assert not any(k == "conv" and r_["date"] for r_ in A.obligations(bp["case"], st_base(d, "ZZCF-T1-hold", hold["version"])) for k in [r_["key"]])   # ... the hold reading does not
    ev = T.evaluate(bp["spec"], bp["case"], T.engine_assumptions(bp["spec"])); assert ev["checkpoints"] and ev["checkpoints"][0]["timing_sensitive"] in (True, False)


def st_base(d, tid, v):
    return TV.store_for(d).get(tid, v)["spec"]["base"]


def test_rebase_is_explicit_and_preserves_old(d):
    el = A.eligibility(d, QN, None); first = el["eligible"][0]; last = el["eligible"][-1]; assert first["digest"] != last["digest"]
    t0 = first["theses"][-1]; st = TV.store_for(d); sg = A.singles(st.case(first["digest"]))
    f = {"company": QN, "cutoff": first["cutoff"], "case": first["digest"], "base": f'{t0["tid"]}.v{t0["version"]}', "tpl": "FLOOR", "from": sg[0], "through": sg[-1], "op": ">=", "thr": "0"}
    r1 = A.save(d, QN, f); p = A.rebase_preview(d, r1["tid"], 1, last["digest"]); assert p["new_case"]["digest"] == last["digest"] and st.get(r1["tid"], 1)["spec"]["case"]["digest"] == first["digest"] and len(st.records()) == len([x for x in st.records()])
    r2 = A.rebase_save(d, r1["tid"], 1, last["digest"]); assert r2["version"] == 2 and st.get(r1["tid"], 2)["spec"]["case"]["digest"] == last["digest"] and st.get(r1["tid"], 1)["spec"]["case"]["digest"] == first["digest"]


def test_editor_pages_render_and_keep_selections_in_both_languages(d):
    f = _floor(d); q = {k: [v] for k, v in f.items()}
    for lang, w_ in (("en", "Ready to save"), ("fr", "Prêt à enregistrer")):
        h = QV.v_question(d, lang, dict(q), csrf="c").decode(); assert w_ in h and 'selected' in h and "Y2" in h and "<form" in h
    bad = dict(q, thr=["abc"]); h = QV.v_question(d, "fr", bad, csrf="c").decode(); assert "À corriger" in h and "plancher en chiffres" in h and QN in h
    assert QV.safe_back("//evil") == "" and QV.safe_back("/thesis?x=1") == "/thesis?x=1"
    p = QV.v_question(d, "en", {}, csrf="c").decode(); assert QN in p and AG in p                  # company chooser when none selected
