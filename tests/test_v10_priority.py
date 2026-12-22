"""R03-11 W4: categories, witnesses, the mandatory interaction fixture, ties, blockers and pinned replay. Hand expectations.

R03-44 (worker ym, G2): the two thesis-bound tests used the real CNQ-T2; they now run on the SYNTHETIC ZZQN-T2 of tests/ym_fx_g2.py
(CAD millions, horizon Y1-Y2, four open questions: U-capex can change the answer — its 4800 reading leaves the dated 2027-12 payment
short by 500 — U-ocbase, and U-fx / U-refi with no recorded reading)."""
import copy, pathlib, random

import pytest

from v9.delta import priority as P, thesis as T
from v9.delta.contracts import DeltaRefusal

try:
    import ym_fx_g2 as YF
except ImportError:                                                     # imported as tests.<module> with only the repo root on sys.path
    from tests import ym_fx_g2 as YF


def test_interaction_fixture_exact():
    qs, ev = P.fixture_interaction(); r = P.analyse(qs, ev)
    assert (r["assignments_tested"], r["assignments_passing"]) == (4, 1) and "not a probability" in r["statement"] and r["counts_not_probability"]
    margins = sorted(row["margin"] for row in r["rows"]); assert margins == ["-10", "-10", "-30", "10"]
    x, y = next(q for q in r["questions"] if q["id"] == "x"), next(q for q in r["questions"] if q["id"] == "y")
    assert x["category"] == y["category"] == "CAN_CHANGE_RESULT" and x["tied_with"] == ["y"] and y["tied_with"] == ["x"] and x["rank"] == y["rank"]
    assert x["interaction"]["joint_only"] is True and x["interaction"]["one_at_a_time_status_change"] is False                     # single changes from the low base still fail
    assert x["witness"]["a"]["status"] != x["witness"]["b"]["status"]


def test_enumeration_order_cannot_change_the_answer():
    qs, ev = P.fixture_interaction(); a = P.analyse(qs, ev)["analysis_digest"]
    for _ in range(5):
        q2 = copy.deepcopy(qs); random.shuffle(q2)
        for q in q2:
            random.shuffle(q["candidates"])
        assert P.analyse(q2, ev)["analysis_digest"] == a


def test_terminal_only_description_only_blocker_and_unknown():
    qs, ev = P.fixture_effects(); r = P.analyse(qs, ev, ctx={"unit": "USD millions"}); by = {q["id"]: q for q in r["questions"]}
    assert by["units"]["category"] == "STRUCTURAL_BLOCKER" and "INCOMPATIBLE" in by["units"]["reason"] and by["units"]["rank"] == 1
    assert by["terminal"]["category"] == "MARGIN_ONLY" and by["terminal"]["explanation"] == "TERMINAL_ONLY_CANNOT_CURE_EARLIER_FAILURE" and by["terminal"]["witness"]
    assert by["describe"]["category"] == "NO_MODELED_EFFECT" and by["describe"]["explanation"] == "DESCRIPTION_ONLY"
    assert by["absent"]["category"] == "NOT_ANALYSED" and r["unavailable"] == ["absent"] and by["absent"]["rank"] is None
    assert [q["id"] for q in r["questions"]] == ["units", "terminal", "describe", "absent"]


def test_cap_and_exclusions_are_visible():
    qs = [{"id": f"q{i}", "text": "t", "kind": "AMBIGUOUS_INTERPRETATION", "candidates": [{"id": f"c{j}", "label": "l"} for j in range(5)]} for i in range(5)]
    ev = lambda a: {"status": "HOLDS", "margin": "1", "first_failure": None, "terminal": "1"}
    r = P.analyse(qs, ev); assert r["excluded_questions"] == ["q4"] and r["assignments_tested"] <= 64 and len(r["excluded_alternatives"]) >= 1 and r["complete"] is False


def test_exclusion_rule_is_preserved_in_output():
    qs, ev = P.fixture_interaction(); r = P.analyse(qs, ev, exclusions=[{"when": {"x": "80", "y": "30"}, "rule": "these cannot both hold (fictional)"}])
    assert r["assignments_tested"] == 3 and r["assignments_passing"] == 0 and r["excluded_combinations"][0]["rule"].startswith("these cannot")


def test_chronology_blocker_candidate():
    q = {"id": "c", "text": "t", "kind": "CONTRADICTORY_SOURCES", "candidates": [{"id": "a", "label": "a", "available_at": "2026-12-01T00:00:00Z"}, {"id": "b", "label": "b"}]}
    r = P.analyse([q], lambda a: {"status": "HOLDS", "margin": "1", "first_failure": None, "terminal": "1"}, ctx={"cutoff": "2026-11-01T00:00:00Z"})
    assert r["questions"][0]["category"] == "STRUCTURAL_BLOCKER" and r["questions"][0]["blockers"][0]["kind"] == "CHRONOLOGY"


def test_real_thesis_replays_and_is_pinned(tmp_path):
    from v9.delta import thesis_view as TV
    st = TV.store_for(YF.authoring_desk(tmp_path, workbooks=False)); r = st.get("ZZQN-T2"); s, c = r["spec"], st.case(r["spec"]["case"]["digest"])
    a = P.analyse_thesis(s, c, thesis_id="ZZQN-T2", version=r["version"])
    assert a["thesis"]["spec_digest"] == s["spec_digest"] and a["engine"]["priority"] == P.SCHEMA and all(q["kind"] for q in a["questions"])
    assert all(q["witness"] or q["category"] in ("NOT_ANALYSED", "STRUCTURAL_BLOCKER", "NO_MODELED_EFFECT") for q in a["questions"])
    assert P.replay(s, c, a)["status"] == "REPRODUCED"
    old = st.get("ZZQN-T2", 1)["spec"]; assert P.replay(old, st.case(old["case"]["digest"]), a)["status"] == "STALE"
    for bad, code in (({"unit": "USD millions"}, "PRIORITY_MIXED_UNITS"), ({"horizon": ["Y1", "Y9"]}, "PRIORITY_HORIZON"), ({"policy": "DRAW_THE_REVOLVER"}, "PRIORITY_POLICY")):
        with pytest.raises(DeltaRefusal) as ei:
            P.analyse_thesis(s, c, thesis_id="ZZQN-T2", version=r["version"], domain=bad)
        assert ei.value.code == code


def test_pages_and_pinned_save(tmp_path):
    from v9.delta import priority_view as PV, research as R
    d = YF.authoring_desk(tmp_path, workbooks=False)
    for lang, w_ in (("en", "Can change the answer"), ("fr", "Peut changer la réponse")):
        h = PV.v_priority(d, lang, "ZZQN", {"tid": ["ZZQN-T2"]}, csrf="c").decode(); assert w_ in h and "ZZQN-T2" in h and "<form" in h
    r = PV.save_post(d, {"company": "ZZQN", "tid": "ZZQN-T2", "v": ""}); assert r["id"] == "EP-1" and R.ResearchStore(d.root).get("EP-1")["is_owner_decision"] is False
    h = PV.v_priority(d, "en", "ZZQN", {"id": ["EP-1"]}).decode(); assert "Recomputed: the same as when saved" in h
    h = PV.v_priority(d, "fr", "ZZQN", {"fixture": ["interaction"]}).decode(); assert "FICTIF" in h and "25 pour cent" in h and "–" not in "" and "Aucun des deux" in h
