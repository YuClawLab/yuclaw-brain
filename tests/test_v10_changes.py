"""R03-6 N3: change cards recompute only dependents; repeat intake creates nothing; stale approvals cannot apply."""
import copy
import json
import pathlib

import pytest

from v9.delta import changes as C, notebook as N, thesis as T, workspace as w, xlupdate as X
from v9.delta.contracts import DeltaRefusal

LABEL = "FICTIONAL two-company notebook — not real issuers"


def case_spec(entity, principal_p2="100", as_of="2026-07-31"):
    keys = ["P1", "P2", "P3"]
    case = {"schema": w.CASE_SCHEMA, "entity": entity, "label": LABEL, "as_of": as_of, "information_cutoff": as_of, "unit": "USD millions; million shares", "version": 1,
            "periods": [{"key": k, "from": k} for k in keys], "window_years": keys, "window_choices": keys, "shares": {"observations": [], "baseline": {"value": "10", "what": "fictional"}},
            "obligations": [{"key": "debt", "kind": "scheduled", "label": {"en": "debt", "fr": "dette"}, "opening_principal": "100", "schedule": {"P1": "0", "P2": principal_p2, "P3": "0"}, "basis": "fixture", "evidence": []}],
            "interest": {"by_period": {k: {"reference": "5"} for k in keys}, "basis": "fixture"}, "cash": {"reported": []},
            "accounts": [{"key": "operations", "kind": "unrestricted", "label": {"en": "cash", "fr": "trésorerie"}, "uses": {"en": "any", "fr": "tout"}, "opening": {"value": "0", "date": "fixture"}}],
            "long_obligations": [], "limitations": [{"en": LABEL, "fr": LABEL}], "sources": [{"title": f"{entity} report", "url": f"fixture://{entity}/{as_of}", "available_at": as_of, "retrieved_at": "2026-11-05T00:00:00Z"}],
            "capex_override": None}
    case.pop("capex_override")
    base = {"opening_usable_cash": "100", "operating_cash": {"P1": "50", "P2": "60", "P3": "70"}, "capex": {"P1": "40", "P2": "80", "P3": "30"}, "distributions": {"P1": "10", "P2": "10", "P3": "10"}}
    spec = {"schema": T.SPEC_SCHEMA, "template": "funds_cover", "entity": entity, "currency": "USD", "unit": "USD millions", "case": {"entity": entity, "version": 1, "digest": w.digest(case)},
            "from": "P1", "through": "P3", "operator": ">=", "threshold": "0", "financing_policy": "NO_NEW_FINANCING_INFLOWS", "base": base, "version": 1, "status": "DRAFT",
            "origins": [{"path": p, "origin": "ASSUMPTION", "note": LABEL} for p in base], "domain": {"axes": [], "max_evaluations": 10}, "alternatives": []}
    spec["spec_digest"] = T.spec_digest(spec)
    return case, spec


@pytest.fixture
def desk(tmp_path):
    st = T.ThesisStore(tmp_path / "theses")
    for e in ("I1", "I2"):
        c, s = case_spec(e); st.save_case(c); st.save(s, thesis_id=f"{e}-T1", note="fixture")
    cat = N.fixture_catalog(); nst = N.NotebookStore(tmp_path / "notebooks")
    b = {t: {"version": st.get(t)["version"], "spec_digest": st.get(t)["spec_digest"]} for t in ("I1-T1", "I2-T1")}
    nst.save({"schema": N.SCHEMA, "funds": [{"ticker": "FA", "weight": "60"}, {"ticker": "FB", "weight": "40"}], "declared_total": "100", "bindings": b}, cat)
    return tmp_path


def _new_case(entity, **kw):
    c, _ = case_spec(entity, **kw); c["version"] = 2; c["sources"].append({"title": f"{entity} Q3 report", "url": f"fixture://{entity}/q3", "available_at": "2026-10-30", "retrieved_at": "2026-11-05T00:00:00Z"})
    return c


def test_update_one_company_recomputes_only_its_dependents(desk):
    st = T.ThesisStore(desk / "theses"); b_before = st.get("I2-T1"); nb_before = N.NotebookStore(desk / "notebooks").get("NB-1")
    r = C.intake(desk, "I1-T1", _new_case("I1", principal_p2="40", as_of="2026-10-30"), note="I1 Q3 report (fictional)")
    assert r["status"] == "NEW_DRAFT" and r["kind"] == "NEW_DISCLOSURE" and r["thesis_version"] == 2
    cd = C.ChangeStore(desk / "changes").get(r["card_id"])["card"]
    assert (cd["old"]["status"], cd["new"]["status"]) == ("FAILS", "HOLDS") and cd["first_changed"]["checkpoint"] == "P2"
    assert any(x["path"].startswith("obligations") for x in cd["case_input_changes"]) and cd["scenario_input_changes"] == []
    assert cd["dependents"]["notebooks"][0]["status"] == "NEW_DRAFT_AVAILABLE" and cd["dependents"]["notebooks"][0]["allocation_changed"] is False
    un = cd["dependents"]["unaffected"][0]
    assert un["thesis_id"] == "I2-T1" and un["affected"] is False and un["bound_spec_unchanged"] is True
    assert st.get("I2-T1") == b_before and N.NotebookStore(desk / "notebooks").get("NB-1") == nb_before     # B and the notebook untouched
    assert cd["times"]["new"]["information_cutoff"] == "2026-10-30" and cd["times"]["sources"][0]["retrieved"] != cd["times"]["sources"][0]["published_or_available"]


def test_repeat_intake_creates_no_duplicates_and_failure_leaves_no_partial_state(desk):
    nc = _new_case("I1", principal_p2="40", as_of="2026-10-30")
    C.intake(desk, "I1-T1", nc, note="first")
    n = lambda: (len((desk / "theses/theses.jsonl").read_text().splitlines()), len(list((desk / "theses/cases").glob("*.json"))), len(C.ChangeStore(desk / "changes").records()))
    before = n()
    r = C.intake(desk, "I1-T1", copy.deepcopy(nc), note="again")
    assert r["status"] == "ALREADY_CURRENT" and n() == before
    bad = copy.deepcopy(nc); bad["unit"] = "EUR millions; million shares"; bad["version"] = 3
    with pytest.raises(DeltaRefusal):
        C.intake(desk, "I1-T1", bad, note="bad")
    assert n() == before


def test_no_financial_change_and_scenario_edit_are_classified_apart(desk):
    nc, _ = case_spec("I1"); nc["version"] = 2; nc["sources"][0]["retrieved_at"] = "2026-11-06T00:00:00Z"        # metadata only, same cutoff and inputs
    # (R03-10: this fixture used to append a source public 2026-10-30 to a case cut off 2026-07-31 — the store now refuses that)
    r = C.intake(desk, "I1-T1", nc, note="re-retrieved page (fictional)")
    assert r["kind"] == "NO_FINANCIAL_CHANGE"
    st = T.ThesisStore(desk / "theses"); cur = st.get("I1-T1"); s2 = copy.deepcopy(cur["spec"]); s2["base"]["distributions"]["P2"] = "0"; s2.pop("spec_digest")
    rec = st.save(s2, thesis_id="I1-T1", note="user scenario edit")
    assert C.card(desk, "I1-T1", cur["version"], rec["version"])["kind"] == "SCENARIO_POLICY_EDIT"


def test_changed_source_invalidates_an_old_workbook_approval(tmp_path):
    c1, s1 = case_spec("I1"); f = X.flows(s1, c1); data = X.make_template(s1, c1, f["values"], f["periods"], title=LABEL); orig = bytes(data)
    c2 = _new_case("I1", principal_p2="40"); s2 = T.rebind(s1, c2, "v2")
    c3 = _new_case("I1", principal_p2="70"); c3["version"] = 3; s3 = T.rebind(s2, c3, "v3")
    v = X.validate(data, s1, c1)
    p1 = X.propose(v, thesis_id="I1-T1", old=(s1, c1), new=(s2, c2), reason={"en": "r", "fr": "r"}, sources=[{"source_id": "fixture:q2", "slots": ["CAPEX"]}])
    p2 = X.propose(v, thesis_id="I1-T1", old=(s1, c1), new=(s3, c3), reason={"en": "r", "fr": "r"}, sources=[{"source_id": "fixture:q3", "slots": ["CAPEX"]}])
    (tmp_path / "appr").mkdir(); (tmp_path / "appr" / "FIXTURE.txt").write_text("fictional approvals only\n"); ap = X.ApprovalStore(tmp_path / "appr")
    ap.record(p1, approval_id="A-old", approver_label="FICTIONAL approver (fixture)", fictional=True)
    with pytest.raises(DeltaRefusal, match="APPROVAL_MISMATCH"):
        X.apply(data, "b.xlsx", p2, ap, tmp_path / "out", approval_id="A-old", spec=s1, case=c1, current_case_digest=w.digest(c3))
    with pytest.raises(DeltaRefusal, match="STALE_SOURCES"):
        X.apply(data, "b.xlsx", p1, ap, tmp_path / "out", approval_id="A-old", spec=s1, case=c1, current_case_digest=w.digest(c3))
    assert data == orig and not (tmp_path / "out").exists() and len(ap.approvals()) == 1 and ap.approvals()[0]["proposal_digest"] == p1["proposal_digest"]


def test_real_aem_and_cifr_replays_and_same_condition_comparison(tmp_path):
    """R03-44 (worker ym, order §24): formerly read AEM-T1-replay / CIFR-T1-hold from the real desk; now the FICTIONAL recorded versions
    of tests/ym_fx_g5.py version_desk (ZZAE-T1-replay, ZZCF-T1-hold; hand arithmetic in ym/expected/G5_EXPECTED.md). Same properties:
    a later disclosure is NEW_DISCLOSURE with its first changed period end and the replay attribution, the other company sharing the
    notebook is listed as unaffected, the binding margins are the engine's, and a method extension with the same answer changes nothing."""
    try:
        import ym_fx_g5 as YF
    except ImportError:
        from tests import ym_fx_g5 as YF
    d = YF.version_desk(tmp_path)
    a = C.card(d.root, "ZZAE-T1-replay", 1, 2)
    assert a["kind"] == "NEW_DISCLOSURE" and a["first_changed"]["date"] == "2027-12-31" and a["attribution"] and {u["entity"] for u in a["dependents"]["unaffected"]} == {"ZZNR"}
    assert (a["first_changed"]["old_margin"], a["first_changed"]["new_margin"]) == ("70", "30") and a["attribution"]["total"] == {"2027": "-40", "2028": "-40"}
    c = C.card(d.root, "ZZCF-T1-hold", 1, 2)
    assert c["kind"] == "NEW_DISCLOSURE" and c["old"]["binding"] == ["2027", "70"] and c["new"]["binding"] == ["2027", "40"]
    m = C.card(d.root, "ZZCF-T1-hold", 3, 4)
    assert m["kind"] == "METHOD_EXTENSION" and m["first_changed"] is None and m["old"]["result_digest"] == m["new"]["result_digest"]   # same answer: nothing to recompute downstream


def test_watch_findings_bind_only_by_the_same_document(desk, tmp_path):
    rd = tmp_path / "receipts"; rd.mkdir()
    (rd / "r.json").write_text(json.dumps({"ingested": "INGESTED", "intake_id": "watch:x", "findings": [
        {"id": "same-doc", "source": "fixture://I1/2026-07-31", "publication_date": "2026-07-31"}, {"id": "same-ticker-other-doc", "source": "https://example.invalid/I1-news"}]}))
    n = len((desk / "theses/theses.jsonl").read_text().splitlines())
    b = {x["finding_id"]: x for x in C.watch_bindings(desk, rd)}
    assert b["same-doc"]["status"] == "BOUND_SAME_DOCUMENT" and b["same-doc"]["bound_theses"] == ["I1-T1"]
    assert b["same-ticker-other-doc"]["status"] == "UNBOUND" and len((desk / "theses/theses.jsonl").read_text().splitlines()) == n
