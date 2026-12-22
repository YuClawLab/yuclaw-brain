"""R03-13 W2/W3/W4/W8/W9/W10/W11 on the isolated practice workspace. Fictional only. Expected values from the frozen demonstration manifest."""
import hashlib
import json
import pathlib

import pytest

from v9.delta import batch as BA, bridges as B, conflicts as CF, desk as K, frontier as F, paycal as PC, pcheck as CK, ppackage as PP, practice as PR, recon as RC, research as R, rproject as P, thesis as T, wb_return as WR, workplan as WP
from v9.delta.contracts import DeltaRefusal


@pytest.fixture
def pr(tmp_path):
    o = PR.init(tmp_path / "w x"); return o, K.Desk(o["desk"])


def oids(desk, name, wanted):
    from v9.delta import srcindex as SI, tables as TB
    sha = hashlib.sha256(PR.DOCS[name][3].encode()).hexdigest(); doc = TB.extract(SI.open_verified(desk.root, sha)["raw"]); out = []
    for label, tbl_cap in wanted:
        hit = None
        for t in doc["tables"]:
            if tbl_cap and tbl_cap not in (t["caption"] or ""):
                continue
            for row in t["rows"]:
                if row["label"] == label:
                    hit = P.oid(sha, t["index"], row["values"][0]["row"], row["values"][0]["col"])
        assert hit, label
        out.append(hit)
    return out


def project(desk, cutoff=""):
    return P.create(desk, name="Period and payment", question="Does cash cover the February payment?", cutoff=cutoff)


def test_practice_is_marked_isolated_and_refuses_a_non_empty_directory(tmp_path):
    o = PR.init(tmp_path / "a"); assert R.is_isolated(o["desk"])
    with pytest.raises(DeltaRefusal):
        PR.init(tmp_path / "a")


def test_create_reopen_and_members(pr):
    _o, d = pr
    r = project(d, "2026-12-31"); assert r["id"].startswith("PJ-") and r["body"]["cutoff"] == "2026-12-31"
    r = P.add_member(d, r, {"kind": "QUESTION", "id": "ZZNR-T1", "rev": 1, "label": "Funding"})
    again = P.get(d, r["id"]); assert again["revision"] == 2 and again["body"]["members"][0]["id"] == "ZZNR-T1"
    r2 = P.remove_member(d, again, "QUESTION", "ZZNR-T1")
    from v9.delta import thesis_view as TV
    assert TV.store_for(d).get("ZZNR-T1", 1)["version"] == 1 and r2["body"]["members"] == []


def test_broken_reference_stays_visible(pr):
    _o, d = pr; r = project(d); r = P.add_member(d, r, {"kind": "QUESTION", "id": "NOPE-T1", "rev": 1})
    s = P.member_state(d, r["body"]["members"][0]); assert s["state"] == "BROKEN"


def test_membership_limits_and_invalid_input(pr):
    _o, d = pr; r = project(d)
    with pytest.raises(DeltaRefusal):
        P.create(d, name="", question="q")
    with pytest.raises(DeltaRefusal):
        P.create(d, name="x", question="q", cutoff="soon")
    b = r
    for i in range(P.MAX_QUESTIONS):
        b = P.add_member(d, b, {"kind": "QUESTION", "id": f"Q-{i}", "rev": 1})
    with pytest.raises(DeltaRefusal) as e:
        P.add_member(d, b, {"kind": "QUESTION", "id": "Q-X", "rev": 1})
    assert "unchanged" in str(e.value) and e.value.code == "PROJECT_LIMIT"


def test_actions_edit_and_reorder(pr):
    _o, d = pr; r = project(d)
    r = P.actions_edit(d, r, add="first"); r = P.actions_edit(d, r, add="second"); r = P.actions_edit(d, r, up="a2")
    assert [a["id"] for a in r["body"]["actions"]] == ["a2", "a1"]


def test_project_refuses_authority_fields(pr):
    _o, d = pr
    with pytest.raises(DeltaRefusal):
        R.ResearchStore(d.root).save("PROJECT", {"schema": P.SCHEMA, "question": "q", "approved": True})


def test_etf_links_keep_identity_basis_and_date(pr):
    _o, d = pr; r = P.create(d, name="ETF", question="Which questions does this fund touch?")
    for m in ({"kind": "ETF", "id": "ZZEF"}, {"kind": "ETF", "id": "ZZSW"}, {"kind": "COMPANY", "id": "ZZNR"}, {"kind": "COMPANY", "id": "ZZCP"}):
        r = P.add_member(d, r, m)
    rows = P.exposure_rows(d, r)
    h = next(x for x in rows if x["etf"] == "ZZEF" and x["ticker"] == "ZZNR"); assert h["basis"] == "HOLDINGS" and h["as_of"] == "2026-11-02" and h["weight"] == "14.00"
    s = next(x for x in rows if x["etf"] == "ZZSW"); assert s["basis"] == "SWAP_REFERENCE_EXPOSURE" and s["status"] == "NOT_A_HOLDING" and s["weight"] is None


def shelf(d, r, name, wanted, ov):
    for o in oids(d, name, wanted):
        r = P.shelf_add(d, r, o, overrides=ov)
    return r


def test_scale_equivalent_keeps_raw_and_exact_transform(pr):
    _o, d = pr; r = project(d); r = shelf(d, r, "zznr_q3.htm", [("Deferred charges", "thousands"), ("Deferred charges", "millions")], {"entity": "ZZNR", "metric": "deferred charges"})
    ids = [s["oid"] for s in r["body"]["shelf"]]; p = RC.preview(d, r, ids, "EXPLAIN_CONVENTION", "RESCALE", {"to_scale": "1000000", "kind": "SCALE"})
    assert p["compare"]["pairs"][0]["result"]["state"] == "SCALE_EQUIVALENT" and p["operation"]["state"] == "COMPUTED"
    assert {x["observation"]["value"] for x in p["operation"]["results"]} == {"1"} and p["operation"]["results"][0]["observation"]["raw"] in ("1,000", "1")
    saved = RC.save(d, r, ids, "EXPLAIN_CONVENTION", "RESCALE", {"to_scale": "1000000", "kind": "SCALE"}, p["preview_id"], note="draft")
    assert saved["kind"] == "RECONCILIATION" and saved["is_owner_decision"] is False and RC.reopen(d, saved)["unchanged"]


def test_currencies_are_not_normalized_away(pr):
    _o, d = pr; r = project(d); r = shelf(d, r, "zznr_q3.htm", [("Capital commitments", "Canadian"), ("Capital commitments", "U.S.")], {"entity": "ZZNR", "metric": "commitments"})
    ids = [s["oid"] for s in r["body"]["shelf"]]
    p = RC.preview(d, r, ids, "RETAIN_ALTERNATIVES", "RESCALE", {"to_scale": "1"})
    assert p["compare"]["pairs"][0]["result"]["state"] == "DIFFERENT_SCOPE" and p["operation"]["state"] == "REFUSED" and p["operation"]["reason"] == "NOT_COMPARABLE"


def test_a_dash_stays_unresolved(pr):
    _o, d = pr; r = project(d); r = shelf(d, r, "zznr_q3.htm", [("Decommissioning payments", "Canadian")], {"entity": "ZZNR", "metric": "x"})
    o = r["body"]["shelf"][0]["oid"]; g = P.observe(d, o, {"entity": "ZZNR", "metric": "x"})
    assert g["observation"]["state"] == "DASH_NO_VALUE" and g["observation"]["value"] is None


def test_stale_preview_cannot_save(pr):
    _o, d = pr; r = project(d); r = shelf(d, r, "zznr_q3.htm", [("Deferred charges", "thousands"), ("Deferred charges", "millions")], {"entity": "ZZNR", "metric": "dc"})
    ids = [s["oid"] for s in r["body"]["shelf"]]; p = RC.preview(d, r, ids, "RETAIN_ALTERNATIVES")
    with pytest.raises(DeltaRefusal) as e:
        RC.save(d, r, ids[:1], "RETAIN_ALTERNATIVES", "NONE", {}, p["preview_id"])
    assert e.value.code == "PREVIEW_STALE"
    n = len(R.ResearchStore(d.root).records("RECONCILIATION")); assert n == 0


def test_saving_a_draft_touches_no_decision_store(pr):
    o, d = pr; before = sorted(p.name for p in (pathlib.Path(o["desk"]) / "workbooks").rglob("*") if p.is_file())
    r = project(d); r = shelf(d, r, "zznr_q3.htm", [("Deferred charges", "thousands"), ("Deferred charges", "millions")], {"entity": "ZZNR", "metric": "dc"})
    ids = [s["oid"] for s in r["body"]["shelf"]]; p = RC.preview(d, r, ids, "RETAIN_ALTERNATIVES"); RC.save(d, r, ids, "RETAIN_ALTERNATIVES", "NONE", {}, p["preview_id"])
    assert sorted(p.name for p in (pathlib.Path(o["desk"]) / "workbooks").rglob("*") if p.is_file()) == before and not (pathlib.Path(o["desk"]) / "review/facts").exists()


def test_a_later_source_version_is_offered_not_applied(pr):
    _o, d = pr; r = project(d); r = shelf(d, r, "zznr_q3.htm", [("Cash flows from operating activities", None)], {"entity": "ZZNR"})
    ids = [s["oid"] for s in r["body"]["shelf"]]; p = RC.preview(d, r, ids, "RETAIN_ALTERNATIVES"); s = RC.save(d, r, ids, "RETAIN_ALTERNATIVES", "NONE", {}, p["preview_id"])
    ro = RC.reopen(d, s); assert ro["newer_versions"] and ro["unchanged"] and s["body"]["inputs"][0]["observation"]["value"] == "115"


def test_saved_bridge_pipeline_from_the_real_tables(pr):
    _o, d = pr; r = project(d); nine = oids(d, "zznr_q3.htm", [("Cash flows from operating activities", None)])[0]; six = oids(d, "zznr_q2.htm", [("Cash flows from operating activities", None)])[0]
    for o in (nine, six):
        r = P.shelf_add(d, r, o, overrides={"entity": "ZZNR"})
    p = B.preview(d, r, [nine, six], "SUBTRACT_NESTED"); assert p["result"]["result"]["value"] == "45" and p["availability"]["date"] == "2026-11-05T12:00:00Z"
    br = B.save(d, r, [nine, six], "SUBTRACT_NESTED", p["preview_id"]); ro = B.reopen(d, br); assert ro["state"] == "RECOMPUTED_SAME"


def test_bridge_refuses_a_date_before_a_later_availability_is_flagged(pr):
    _o, d = pr; r = project(d, "2026-10-01"); nine = oids(d, "zznr_q3.htm", [("Cash flows from operating activities", None)])[0]; six = oids(d, "zznr_q2.htm", [("Cash flows from operating activities", None)])[0]
    for o in (nine, six):
        r = P.shelf_add(d, r, o, overrides={"entity": "ZZNR"})
    p = B.preview(d, r, [nine, six], "SUBTRACT_NESTED"); assert p["after_cutoff"] is True


def test_bridge_reopen_with_a_missing_input_is_unresolved(pr):
    o, d = pr; r = project(d); nine = oids(d, "zznr_q3.htm", [("Cash flows from operating activities", None)])[0]; six = oids(d, "zznr_q2.htm", [("Cash flows from operating activities", None)])[0]
    for x in (nine, six):
        r = P.shelf_add(d, r, x, overrides={"entity": "ZZNR"})
    p = B.preview(d, r, [nine, six], "SUBTRACT_NESTED"); br = B.save(d, r, [nine, six], "SUBTRACT_NESTED", p["preview_id"])
    (pathlib.Path(o["root"]) / PR.SRC / "zznr_q2.htm").write_text("gone"); ro = B.reopen(d, br)
    assert ro["state"] == "UNRESOLVED_INPUT_MISSING" and br["body"]["result"]["result"]["value"] == "45"


# ---------------------------------------------------------------- batch
def _proj_with_cal(d):
    r = project(d); sc = PC.save(d, PR.calendar_period_payment()); r = P.add_member(d, r, {"kind": "SCHEDULE", "id": sc["id"], "rev": sc["revision"], "label": "Calendar"}); sc2 = PC.save(d, PR.calendar_restricted("USD"), name="Other"); r = P.add_member(d, r, {"kind": "SCHEDULE", "id": sc2["id"], "rev": sc2["revision"], "label": "Other"}); return r, sc, sc2


def rows(o, sc):
    sha = o["documents"]["zznr_q3.htm"]
    return [{"id": "ok", "target": sc["id"], "item": "receipt", "field": "amount", "new": "60", "source": {"sha": sha}}, {"id": "dup", "target": sc["id"], "item": "receipt", "field": "amount", "new": "60", "source": {"sha": sha}}, {"id": "bad", "target": sc["id"], "item": "payment", "field": "amount", "new": "x", "source": {"sha": sha}}, {"id": "nosrc", "target": sc["id"], "item": "payment", "field": "date", "new": "2027-02-11", "source": {"sha": "0" * 64}}, {"id": "con1", "target": sc["id"], "item": "payment", "field": "date", "new": "2027-02-12", "source": {"sha": sha}}, {"id": "con2", "target": sc["id"], "item": "payment", "field": "date", "new": "2027-02-13", "source": {"sha": sha}}]


def test_each_row_has_its_own_outcome_and_none_vanish(pr):
    o, d = pr; r, sc, _x = _proj_with_cal(d); p = BA.preview(d, r, rows(o, sc))
    by = {x["id"]: x["outcome"] for x in p["rows"]}
    assert by["ok"] == "VALID"
    assert by["dup"] in ("DUPLICATE",) and by["bad"] == "INVALID_VALUE" and by["nosrc"] == "MISSING_SOURCE" and by["con1"] == "CONFLICTING" and by["con2"] == "CONFLICTING" and p["composition"] == "INTERNALLY_INCONSISTENT"
    assert len(p["rows"]) == 6


def test_preview_names_old_new_and_unaffected(pr):
    o, d = pr; r, sc, sc2 = _proj_with_cal(d); p = BA.preview(d, r, rows(o, sc), ["ok"])
    q = next(x for x in p["questions"] if x["schedule"] == sc["id"]); assert q["changes"][0]["old"] == "80" and q["old_status"] == "FAILS" and q["new_status"] == "FAILS" and q["new_worst"]["aggregate_end"] == "10"
    assert sc2["id"] in p["unaffected"] and p["composition"] == "ALL_VALID"


def test_save_refuses_an_inconsistent_batch_and_saves_a_previewed_subset(pr):
    o, d = pr; r, sc, _x = _proj_with_cal(d); a = BA.preview(d, r, rows(o, sc))
    with pytest.raises(DeltaRefusal) as e:
        BA.save(d, r, rows(o, sc), a["selected"], a["preview_id"])
    assert e.value.code == "BATCH_INCONSISTENT"
    p = BA.preview(d, r, rows(o, sc), ["ok"]); out = BA.save(d, r, rows(o, sc), ["ok"], p["preview_id"])
    assert out["checkpoint"]["body"]["batch"] == out["batch"]["id"]
    new = P.get(d, r["id"]); m = next(x for x in new["body"]["members"] if x["kind"] == "SCHEDULE" and x["label"] != "Other"); assert m["id"] != sc["id"]
    assert R.ResearchStore(d.root).get(sc["id"], sc["revision"])["body"]["items"][1]["amount"] == "80"


@pytest.mark.parametrize("stage", ["computed", "first_fork", "before_publish"])
def test_crash_then_retry_publishes_once(pr, stage):
    o, d = pr; r, sc, _x = _proj_with_cal(d); p = BA.preview(d, r, rows(o, sc), ["ok"]); st = R.ResearchStore(d.root)
    with pytest.raises(RuntimeError):
        BA.save(d, r, rows(o, sc), ["ok"], p["preview_id"], fail_after=stage)
    assert P.get(d, r["id"])["revision"] == r["revision"] and BA.interrupted_state(d, r)["preview_id"] == p["preview_id"]
    forks_before = len(st.records("SCHEDULE")); out = BA.save(d, r, rows(o, sc), ["ok"], p["preview_id"])
    assert not out["reused"] and len(st.records("CHECKPOINT")) == 1 and P.get(d, r["id"])["revision"] == r["revision"] + 1 and len(st.records("SCHEDULE")) <= forks_before + 1
    again = BA.save(d, r, rows(o, sc), ["ok"], p["preview_id"]); assert again["reused"] and len(st.records("CHECKPOINT")) == 1 and P.get(d, r["id"])["revision"] == r["revision"] + 1


def test_crash_after_publication_is_reused(pr):
    o, d = pr; r, sc, _x = _proj_with_cal(d); p = BA.preview(d, r, rows(o, sc), ["ok"]); st = R.ResearchStore(d.root)
    with pytest.raises(RuntimeError):
        BA.save(d, r, rows(o, sc), ["ok"], p["preview_id"], fail_after="after_publish")
    assert P.get(d, r["id"])["revision"] == r["revision"] + 1
    out = BA.save(d, r, rows(o, sc), ["ok"], p["preview_id"]); assert out["reused"] and len(st.records("CHECKPOINT")) == 1


def test_overlapping_retries_publish_one_checkpoint(pr):
    import threading
    o, d = pr; r, sc, _x = _proj_with_cal(d); p = BA.preview(d, r, rows(o, sc), ["ok"]); got = []
    t = [threading.Thread(target=lambda: got.append(BA.save(d, r, rows(o, sc), ["ok"], p["preview_id"]))) for _ in range(4)]
    [x.start() for x in t]; [x.join() for x in t]
    st = R.ResearchStore(d.root); assert len(st.records("CHECKPOINT")) == 1 and sum(1 for g in got if not g["reused"]) == 1


def test_save_is_refused_when_the_project_changed_after_preview(pr):
    o, d = pr; r, sc, _x = _proj_with_cal(d); p = BA.preview(d, r, rows(o, sc), ["ok"]); P.set_meta(d, r, notes="edited")
    with pytest.raises(DeltaRefusal) as e:
        BA.save(d, r, rows(o, sc), ["ok"], p["preview_id"])
    assert e.value.code == "PREVIEW_STALE"


# ---------------------------------------------------------------- conflict queue
def test_queue_separates_conflict_noncomparability_and_same_origin(pr):
    o, d = pr; r = P.create(d, name="q", question="q"); ov = {"entity": "ZZNR", "metric": "m"}
    r = shelf(d, r, "zznr_q3.htm", [("Capital commitments", "Canadian"), ("Capital commitments", "U.S.")], ov)
    q = CF.build(d, r); assert q["items"][0]["kind"] == "NON_COMPARABLE" and q["independent_confirmations_claimed"] == 0
    r2 = P.create(d, name="q2", question="q"); ovc = {"entity": "ZZCP", "metric": "cash"}
    r2 = shelf(d, r2, "zzcp_q3.htm", [("Cash and cash equivalents", None)], dict(ovc, measure="BALANCE")); r2 = shelf(d, r2, "zzcp_q3_copy.htm", [("Cash and cash equivalents", None)], dict(ovc, measure="BALANCE"))
    q2 = CF.build(d, r2); assert q2["items"][0]["kind"] == "AGREE" and q2["items"][0]["origin"]["relation"] == "SAME_ORIGIN" and q2["items"][0]["origin"]["independent"] is False


def test_superseded_version_and_cutoff_do_not_replace(pr):
    o, d = pr; r = P.create(d, name="q", question="q", cutoff="2026-11-10"); ov = {"entity": "ZZNR", "metric": "ocf"}
    r = shelf(d, r, "zznr_q3.htm", [("Cash flows from operating activities", None)], ov); r = shelf(d, r, "zznr_q3_rev.htm", [("Cash flows from operating activities", None)], ov)
    q = CF.build(d, r); it = q["items"][0]
    assert it["kind"] == "SUPERSEDED_REPRESENTATION" and it["after_cutoff"] == [it["b"]["oid"]] and it["a"]["observation"]["value"] == "115"
    n = CF.explain(d, r, it, "RESTATEMENT", "revised later"); assert n["body"]["accepts_neither_value"] is True and CF.notes(d, r)[0]["id"] == n["id"]
    with pytest.raises(DeltaRefusal):
        CF.explain(d, r, it, "RESTATEMENT", " ")


# ---------------------------------------------------------------- returned workbook
def _wb_setup(d):
    r = project(d); r = P.add_member(d, r, {"kind": "QUESTION", "id": "ZZNR-T1", "rev": 1}); sc = PC.save(d, PR.calendar_period_payment())
    r = P.add_member(d, r, {"kind": "SCHEDULE", "id": sc["id"], "rev": sc["revision"]}); ex = WR.export(d, r, "ZZNR-T1", 1, sc, {"IN_OC_2027": {"item": "receipt", "field": "amount"}}); return r, sc, ex


def _edit(d, ex, edit):
    from openpyxl import load_workbook
    import io
    p = pathlib.Path(d.root) / "workbooks/exports" / ex["body"]["file"]; data = p.read_bytes(); wb = load_workbook(io.BytesIO(data)); edit(wb); b = io.BytesIO(); wb.save(b); return b.getvalue(), data


def _cell(ex, n):
    return ex["body"]["baseline"]["cells"][n].split("!")


def test_returned_edit_produces_a_draft_with_manual_provenance(pr):
    _o, d = pr; r, sc, ex = _wb_setup(d); sh, ref = _cell(ex, "IN_OC_2027")
    new, _orig = _edit(d, ex, lambda wb: wb[sh].__setitem__(ref, 60)); h0 = hashlib.sha256(new).hexdigest()
    ins = WR.inspect(d, new, "returned copy été.xlsx")
    assert ins["state"] == "MAPPED" and not ins["blocking"] and ins["changes"][0]["old"] == "80" and ins["changes"][0]["new"] == "60" and ins["recalculation"] == "NOT_RECALCULATED"
    p = WR.preview_scenario(d, ins, ["IN_OC_2027"])
    assert p["replaced"][0]["original"] == "80" and p["old"]["worst"]["first_failure"]["shortfall"] == "50" and p["new"]["worst"]["first_failure"]["shortfall"] == "50" and p["old"]["worst"]["aggregate_end"] == "30" and p["new"]["worst"]["aggregate_end"] == "10"
    out = WR.save_scenario(d, ins, ["IN_OC_2027"], p["preview_id"]); it = next(i for i in out["schedule"]["body"]["items"] if i["id"] == "receipt")
    assert it["status"] == "ASSUMED" and "manual_assumption_from_workbook" in it["source"] and out["record"]["body"]["not_a_fact_review"] and hashlib.sha256(new).hexdigest() == h0
    assert R.ResearchStore(d.root).get(sc["id"], sc["revision"])["body"]["items"][1]["amount"] == "80"


def test_changed_formula_is_refused_for_adoption(pr):
    _o, d = pr; r, sc, ex = _wb_setup(d); sh, ref = _cell(ex, "CLOSE_2027")
    new, _ = _edit(d, ex, lambda wb: wb[sh].__setitem__(ref, "=1+1")); ins = WR.inspect(d, new, "f.xlsx")
    assert ins["blocking"] and "FORMULA_CHANGED" in ins["blocking_codes"]
    with pytest.raises(DeltaRefusal):
        WR.preview_scenario(d, ins, ["IN_OC_2027"])


def test_changed_interval_is_refused(pr):
    _o, d = pr; r, sc, ex = _wb_setup(d)
    new, _ = _edit(d, ex, lambda wb: wb["Inputs"].__setitem__("B17", "2027-09-30")); ins = WR.inspect(d, new, "f.xlsx")
    assert "PERIOD_CHANGED" in ins["blocking_codes"]


@pytest.mark.parametrize("edit,code", [(lambda wb, ref: wb["Inputs"].__setitem__("B4", "EUR"), "CURRENCY_OR_UNIT_CHANGED"), (lambda wb, ref: wb["Inputs"].merge_cells(f"{ref}:{chr(ord(ref[0])+1)}{ref[1:]}"), "MERGED_TARGET"), (lambda wb, ref: setattr(wb["Inputs"].row_dimensions[int(ref[1:])], "hidden", True), "HIDDEN_TARGET"), (lambda wb, ref: setattr(wb["Inputs"][ref], "number_format", "#,##0,,"), "SCALED_DISPLAY")])
def test_other_violations_are_refused(pr, edit, code):
    _o, d = pr; r, sc, ex = _wb_setup(d); sh, ref = _cell(ex, "IN_OC_2027")
    new, _ = _edit(d, ex, lambda wb: edit(wb, ref)); ins = WR.inspect(d, new, "f.xlsx"); assert code in ins["blocking_codes"]


def test_a_formula_in_an_input_and_nonfinite_values_are_refused(pr):
    _o, d = pr; r, sc, ex = _wb_setup(d); sh, ref = _cell(ex, "IN_OC_2027")
    new, _ = _edit(d, ex, lambda wb: wb[sh].__setitem__(ref, "=A1")); assert "FORMULA_IN_INPUT" in WR.inspect(d, new, "f.xlsx")["blocking_codes"]
    new2, _ = _edit(d, ex, lambda wb: wb[sh].__setitem__(ref, "Infinity")); assert WR.inspect(d, new2, "f.xlsx")["blocking"]


def test_no_export_identity_stays_unmapped_and_macros_are_refused(pr):
    _o, d = pr; r, sc, ex = _wb_setup(d)
    new, _ = _edit(d, ex, lambda wb: wb["_template"].__setitem__("A3", None)); ins = WR.inspect(d, new, "f.xlsx")
    assert ins["state"] == "UNMAPPED" and ins["changes"] == []
    with pytest.raises(DeltaRefusal):
        WR.preview_scenario(d, ins, ["IN_OC_2027"])
    with pytest.raises(DeltaRefusal):
        WR.inspect(d, new, "f.xlsm")


def test_recalculation_matches_an_independent_expectation_or_says_not_recalculated(pr, tmp_path):
    _o, d = pr; r, sc, ex = _wb_setup(d); sh, ref = _cell(ex, "IN_OC_2027"); new, _ = _edit(d, ex, lambda wb: wb[sh].__setitem__(ref, 60))
    res = WR.recalc_compare(new, {"CLOSE_2027": "10", "MIN_MARGIN": "10", "STATUS": "HOLDS"}, tmp_path / "rc x")
    assert res["state"] == "NOT_RECALCULATED" or (res["state"] == "RECALCULATED" and res["check"]["status"] == "PASS")


def test_r1_lineage_of_a_known_result(pr):
    _o, d = pr; r, sc, ex = _wb_setup(d); new, orig = _edit(d, ex, lambda wb: None); tr = WR.trace(d, orig, "MIN_MARGIN")
    assert tr["state"] == "LINEAGE_OK" and {"CLOSE_2027", "MARGIN_2027", "MIN_MARGIN"} <= {x["name"] for x in tr["chain"]} and any(i["name"] == "IN_OC_2027" and i["calendar_item"] == "receipt" for i in tr["inputs"])


@pytest.mark.parametrize("formula,code", [("=SUM(IN_OC_2027)", "UNKNOWN_FUNCTION"), ("=[other.xlsx]Sheet1!A1", "EXTERNAL_REFERENCE"), ("=MARGIN_2027", "CYCLE"), ("=B1+1", "CELL_REFERENCE")])
def test_r1_unsupported_or_cyclic_lineage_is_not_verified(pr, formula, code):
    _o, d = pr; r, sc, ex = _wb_setup(d); sh, ref = _cell(ex, "CLOSE_2027"); new, _ = _edit(d, ex, lambda wb: wb[sh].__setitem__(ref, formula)); tr = WR.trace(d, new, "MIN_MARGIN")
    assert tr["state"] == "UNSUPPORTED_LINEAGE" and tr["verified_lineage"] is False and any(code in p["code"] for p in tr["problems"])


# ---------------------------------------------------------------- checkpoints and package
def _full(d):
    r = project(d); nine = oids(d, "zznr_q3.htm", [("Cash flows from operating activities", None)])[0]; six = oids(d, "zznr_q2.htm", [("Cash flows from operating activities", None)])[0]
    for x in (nine, six):
        r = P.shelf_add(d, r, x, overrides={"entity": "ZZNR"})
    p = B.preview(d, r, [nine, six], "SUBTRACT_NESTED"); br = B.save(d, r, [nine, six], "SUBTRACT_NESTED", p["preview_id"]); sc = PC.save(d, PR.calendar_period_payment())
    r = P.add_member(d, r, {"kind": "BRIDGE", "id": br["id"], "rev": br["revision"]}); r = P.add_member(d, r, {"kind": "SCHEDULE", "id": sc["id"], "rev": sc["revision"]}); return r, sc


def test_checkpoint_pins_and_old_checkpoint_reopens_unchanged(pr):
    _o, d = pr; r, sc = _full(d); ck, r2 = CK.checkpoint_and_attach(d, r, note="first")
    PC.save(d, PC.set_field(PR.calendar_period_payment(), "receipt", "amount", "90"), parent=sc); opened = CK.open_(d, ck)
    assert next(m for m in opened["members"] if m["member"]["kind"] == "SCHEDULE")["record"]["body"]["items"][1]["amount"] == "80" and ck["body"]["members"][1]["rev"] == 1


def _ck_after(d, r, sc, cal, note):
    new = PC.save(d, cal, parent=sc); m2 = [dict(m, rev=new["revision"]) if m["kind"] == "SCHEDULE" else m for m in r["body"]["members"]]; return CK.checkpoint_and_attach(d, r, note=note, members=m2)


def test_comparison_separates_amount_note_and_label_when_the_result_stays(pr):
    _o, d = pr; r, sc = _full(d); ck1, r = CK.checkpoint_and_attach(d, r, note="first")
    cal = PC.set_field(PR.calendar_period_payment(), "receipt", "amount", "70"); cal = PC.set_field(cal, "payment", "label", "Paiement de billet")
    ck2, r = _ck_after(d, r, sc, cal, "second"); c = CK.compare(d, ck1, ck2)
    assert c["by_class"]["NUMERIC_INPUT"] == 1 and c["by_class"]["LANGUAGE_ONLY"] == 1 and c["by_class"]["CONDITION_RESULT"] == 0 and c["by_class"]["DRAFT_NOTE"] == 1 and c["financial_change"]


def test_comparison_reports_a_changed_condition_and_links_the_first_changed_payment(pr):
    _o, d = pr; r, sc = _full(d); ck1, r = CK.checkpoint_and_attach(d, r, note="n"); ck2, r = _ck_after(d, r, sc, PC.set_field(PR.calendar_period_payment(), "receipt", "date", "2027-02-05"), "n"); c = CK.compare(d, ck1, ck2)
    assert c["by_class"]["CALENDAR_TIMING"] == 1 and c["by_class"]["CONDITION_RESULT"] == 1 and c["first_changed"]["from"]["id"] == "payment" and c["first_changed"]["to"] is None


def test_source_change_with_the_same_number_is_classified_and_label_only_is_not_financial(pr):
    _o, d = pr; r, sc = _full(d); ck1, r = CK.checkpoint_and_attach(d, r, note="n")
    cal = PR.calendar_period_payment(); cal["items"][0]["source"] = {"sha": "y"}; new = PC.save(d, cal, parent=sc); m2 = [dict(m, rev=new["revision"]) if m["kind"] == "SCHEDULE" else m for m in r["body"]["members"]]; ck2, r = CK.checkpoint_and_attach(d, r, note="n", members=m2)
    c = CK.compare(d, ck1, ck2); assert c["by_class"]["SOURCE_IDENTITY_SAME_NUMBER"] == 1 and not c["financial_change"]


def test_fork_leaves_the_current_project_alone(pr):
    _o, d = pr; r, sc = _full(d); ck, r2 = CK.checkpoint_and_attach(d, r, note="x"); f = CK.fork(d, ck, name="fork")
    assert f["id"] != r["id"] and f["body"]["forked_from"]["checkpoint"] == ck["id"] and P.get(d, r["id"])["revision"] == r2["revision"]


def test_package_replay_and_sources_are_separate_and_tamper_is_refused(pr, tmp_path):
    import io, zipfile
    o, d = pr; r, sc = _full(d); ck, r = CK.checkpoint_and_attach(d, r, note="x"); data = PP.export(d, r, ck)
    assert PP.verify(data)["status"] == "REPRODUCED"
    s0 = PP.sources(data); assert s0["coverage"] == "NONE_ATTACHED" and s0["requirements"] == 2
    src = pathlib.Path(o["root"]) / PR.SRC; ev = tmp_path / "ev é"; ev.mkdir(); (ev / "q3.htm").write_bytes((src / "zznr_q3.htm").read_bytes()); (ev / "q2.htm").write_bytes((src / "zznr_q2.htm").read_bytes())
    assert PP.sources(data, ev)["coverage"] == "COMPLETE"
    z = zipfile.ZipFile(io.BytesIO(data)); parts = {n: z.read(n) for n in z.namelist()}; assert not any(n.endswith(".htm") for n in parts) and b"/home/" not in parts["project.json"]

    def rebuild(mutate):
        p2 = dict(parts); mutate(p2); b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as zz:
            for n, v in p2.items():
                zz.writestr(n, v)
        return b.getvalue()
    def m_schema(p):
        m = json.loads(p["MANIFEST.json"]); m["schema"] = "yuclaw.project.package/9"; p["MANIFEST.json"] = json.dumps(m).encode()
    assert PP.verify(rebuild(m_schema))["code"] == "PACKAGE_SCHEMA_UNSUPPORTED"
    assert PP.verify(data[:len(data) // 2])["status"] == "REFUSED"
    def m_record(p):
        rr = json.loads(p["records.json"]); [x for x in rr["records"] if x["kind"] == "SCHEDULE"][0]["body"]["accounts"][0]["opening"] = "51"; p["records.json"] = json.dumps(rr).encode(); m = json.loads(p["MANIFEST.json"]); m["components"]["records.json"]["sha256"] = hashlib.sha256(p["records.json"]).hexdigest(); p["MANIFEST.json"] = json.dumps(m).encode()
    assert PP.verify(rebuild(m_record))["status"] == "NOT_REPRODUCED"
    def m_threshold(p):
        rr = json.loads(p["records.json"]); [x for x in rr["records"] if x["kind"] == "BRIDGE"][0]["body"]["inputs"][0]["observation"]["value"] = "116"; p["records.json"] = json.dumps(rr).encode(); m = json.loads(p["MANIFEST.json"]); m["components"]["records.json"]["sha256"] = hashlib.sha256(p["records.json"]).hexdigest(); p["MANIFEST.json"] = json.dumps(m).encode()
    assert PP.verify(rebuild(m_threshold))["status"] == "NOT_REPRODUCED"
    def m_missing(p):
        rr = json.loads(p["records.json"]); rr["records"] = [x for x in rr["records"] if x["kind"] != "SCHEDULE"]; p["records.json"] = json.dumps(rr).encode(); m = json.loads(p["MANIFEST.json"]); m["components"]["records.json"]["sha256"] = hashlib.sha256(p["records.json"]).hexdigest(); p["MANIFEST.json"] = json.dumps(m).encode()
    assert PP.verify(rebuild(m_missing))["code"] == "PROJECT_OBJECT_MISSING"
    def m_component(p):
        del p["evidence.json"]
    assert PP.verify(rebuild(m_component))["code"] == "PACKAGE_COMPONENT_MISSING"


def test_frontier_save_reopen_and_staleness(pr):
    _o, d = pr; sc = PC.save(d, PR.calendar_period_payment()); req = F.request(sc["body"], [{"item": "receipt", "field": "date", "values": ["2027-02-05", "2027-02-20"]}])
    fr = F.save(d, sc, req); assert F.save(d, sc, req)["id"] == fr["id"] and F.is_current(d, fr)["current"]
    assert fr["body"]["result"]["points"][0]["status"] == "HOLDS" and fr["body"]["result"]["points"][1]["status"] == "FAILS"
    p = F.reopen_point(d, fr, 0); assert p["body"]["derived_from"]["frontier"] == fr["id"] and next(i for i in p["body"]["items"] if i["id"] == "receipt")["date"] == "2027-02-05"
    assert PC.run({k: v for k, v in p["body"].items() if k not in ("project", "derived_from")})["result"]["result_digest"] == fr["body"]["result"]["points"][0]["result_digest"]
    cal2 = {k: v for k, v in sc["body"].items() if k not in ("project", "derived_from")}; cal2["items"][1]["source"] = {"sha": "z"}; PC.save(d, cal2, parent=sc)
    assert F.is_current(d, fr)["current"] is False


# ---------------------------------------------------------------- reserves
def test_r3_search_stays_inside_the_project_and_qualifies_hits(pr):
    from v9.delta import project_view as V, project_view2 as V2
    o, d = pr; r = project(d); r = P.add_member(d, r, {"kind": "QUESTION", "id": "ZZNR-T1", "rev": 1}); docs = V._project_docs(d, r)
    hits = V2.search(d, docs, "Capital commitments"); assert hits and hits[0]["hits"] >= 1 and hits[0]["state"] in ("FOUND", "DUPLICATE_PHRASE")
    assert V2.search(d, {"0" * 64: {"url": None}}, "anything")[0]["state"] == "MISSING_ORIGINAL"
    assert V2.search(d, docs, "x") == []


def test_r5_template_keeps_structure_and_refuses_values_and_authority(pr):
    from v9.delta import project_view2 as V2
    _o, d = pr; good = V2.import_template(d, json.dumps({"prompts": ["Find the note schedule"], "source_needs": ["Indenture"]}), "T"); assert good["kind"] == "TEMPLATE"
    with pytest.raises(DeltaRefusal) as e:
        V2.import_template(d, json.dumps({"prompts": ["p"], "members": [{"id": "X"}], "approved": True, "amount": 5}), "bad")
    assert e.value.code == "TEMPLATE_REFUSED" and "approved" in str(e.value)
    cleaned, removed = V2.clean_template({"prompts": [{"text": "p", "amount": "5"}]}); assert removed == ["prompts[0].amount"] and "amount" not in cleaned["prompts"][0]
    r = project(d); r = P.actions_edit(d, r, add="Find it"); t = V2.template_from(r); assert t["prompts"] == ["Find it"] and "members" not in t


def test_r6_export_round_trips_and_neutralizes_text(pr):
    from decimal import Decimal
    from v9.delta import project_view2 as V2
    _o, d = pr; cal = PR.calendar_period_payment(); cal["items"][0]["label"] = "=SUM(A1)"; sc = PC.save(d, cal); r = project(d); r = P.add_member(d, r, {"kind": "SCHEDULE", "id": sc["id"], "rev": sc["revision"]})
    rows = V2.export_rows(d, r); data = V2.to_csv_rows(rows); assert b"'=SUM(A1)" in data
    back = V2.read_csv_rows(data); assert [(x["item"], x["event_date"], Decimal(x["value"])) for x in back] == [("payment", "2027-02-10", Decimal("100")), ("receipt", "2027-02-20", Decimal("80"))]
    assert all(x["value"] and x["value"][0].isdigit() for x in back)


def test_r7_a_stale_process_identity_is_refused_and_the_previous_checkpoint_stays(pr, tmp_path):
    from v9.delta import operations as OP, ops_view as OV
    o, d = pr; r, sc, _x = _proj_with_cal(d); ck, r = CK.checkpoint_and_attach(d, r, note="kept"); p = BA.preview(d, r, rows(o, sc), ["ok"])
    with pytest.raises(RuntimeError):
        BA.save(d, r, rows(o, sc), ["ok"], p["preview_id"], fail_after="computed")
    log = OP.OperationLog(pathlib.Path(d.root) / "review/ops"); st = [s for s in log.all_states(50) if s["kind"] == "BATCH_CHECKPOINT"][-1]; assert st["state"] == "FAILED"
    rec = log.records(); opid = next(x for x in rec if x["event"] == "STARTED" and x["kind"] == "BATCH_CHECKPOINT")["op_id"]
    code, body = OV.post(d, "/operations/cancel", {"op": opid}, "en", "t"); assert code == 409 and b"FAILED" in body
    assert P.get(d, r["id"])["body"]["checkpoints"][-1]["id"] == ck["id"]


def test_r8_report_links_gaps_and_an_omitted_member_lowers_coverage_alone(pr):
    from v9.delta import project_view2 as V2
    _o, d = pr; r = project(d); sc = PC.save(d, PR.calendar_period_payment()); r = P.add_member(d, r, {"kind": "SCHEDULE", "id": sc["id"], "rev": sc["revision"]}); r = P.add_member(d, r, {"kind": "QUESTION", "id": "NOPE-T1", "rev": 1})
    rep = V2.report(d, r); assert rep["members"] == 2 and rep["present"] == 1 and rep["broken"][0]["id"] == "NOPE-T1" and rep["replayable"][0]["route"] == "/project/calendar" and rep["owner_decisions_recorded"] == 0


def test_an_invalid_row_cannot_make_valid_rows_conflict_and_a_subset_is_judged_alone(pr):
    o, d = pr; r, sc, _x = _proj_with_cal(d); sha = o["documents"]["zznr_q3.htm"]
    cal = next(i for i in R.ResearchStore(d.root).get(sc["id"])["body"]["items"] if i["id"] == "receipt")
    rows2 = [{"id": "a", "target": sc["id"], "item": "receipt", "field": "amount", "new": "60", "source": {"sha": sha}}, {"id": "b", "target": sc["id"], "item": "receipt", "field": "amount", "new": "95", "source": {"sha": "0" * 64}}, {"id": "c", "target": sc["id"], "item": "receipt", "field": "amount", "new": "70", "source": {"sha": sha}}]
    p = BA.preview(d, r, rows2, ["a"]); by = {x["id"]: x["outcome"] for x in p["rows"]}
    assert by["a"] == "VALID" and by["b"] == "MISSING_SOURCE" and by["c"] == "NOT_SELECTED" and p["composition"] == "ALL_VALID"
    assert BA.preview(d, r, rows2, ["a", "c"])["composition"] == "INTERNALLY_INCONSISTENT" and cal["amount"] == "80"
