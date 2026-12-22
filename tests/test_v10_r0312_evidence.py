"""R03-12 W6/W7/W1: evidence trace, completeness, impact and inventory, on fictional fixtures only (R03-44 ym: the real-desk copies were
replaced by the synthetic workspace of tests/ym_fx_g3.py; each assertion is kept with fictional values)."""
import copy
import hashlib
import json
import os
import pathlib
import shutil

import pytest

from v9.delta import desk as K, evidence as E, evidence_view as EV, research as R, srcindex as SI, thesis as T, thesis_fixtures as FX, thesis_view as TV
from v9.delta.contracts import DeltaRefusal

try:
    import ym_fx_g3 as YF
except ImportError:                                                     # imported as tests.<module> with only the repo root on sys.path
    from tests import ym_fx_g3 as YF


def test_walk_reports_a_cycle_instead_of_a_finished_trace():
    r = E.walk("brief", [{"from": "brief", "to": "case", "type": "depends_on"}, {"from": "case", "to": "brief", "type": "depends_on"}])
    assert r["complete"] is False and r["cycles"] and r["cycles"][0][0] == r["cycles"][0][-1]


def test_walk_reports_depth_and_node_limits():
    edges = [{"from": str(i), "to": str(i + 1), "type": "depends_on"} for i in range(40)]
    r = E.walk("0", edges, max_depth=5)
    assert r["complete"] is False and r["truncated"][0]["reason"] == "DEPTH_LIMIT"
    wide = [{"from": "s", "to": f"n{i}", "type": "depends_on"} for i in range(100)]
    r = E.walk("s", wide, max_nodes=10)
    assert r["complete"] is False and any(t["reason"] == "NODE_LIMIT" for t in r["truncated"])


def test_walk_complete_when_finite():
    r = E.walk("a", [{"from": "a", "to": "b", "type": "computes"}, {"from": "b", "to": "c", "type": "extracts"}])
    assert r["complete"] is True and r["reached"] == ["a", "b", "c"]


@pytest.fixture(scope="module")
def d(tmp_path_factory):
    """R03-44 (ym G3): a fictional evidence workspace (tests/ym_fx_g3.py) replaces the real desk: ZZNR-T2 stands in for CNQ-T2,
    ZZNR-T6 for CNQ-T1, ZZCP-T1-put for CIFR-T1-put, ZZCP-T1-replay for AEM-T1-replay; D_Q3 (the fictional Q3 report) for the
    archived CNQ Q3 statements. Expected values: ym/expected/G3_EXPECTED.md."""
    SI._cache.clear()
    return YF.evidence_root(tmp_path_factory.mktemp("g3ev"))[1]


def test_w7_required_inputs_have_a_denominator_and_no_score(d):
    c = E.completeness(d, "ZZNR-T2")
    assert c["no_score"] is True and c["counts"]["required_inputs"] == len(c["inputs"]) and c["counts"]["source_inputs"] == sum(1 for r in c["inputs"] if r["kind"] == "SOURCE") and "score" not in json.dumps(c["counts"]) and "confidence" not in json.dumps(c["counts"])
    assert c["counts"]["required_inputs"] == 6 and c["counts"]["source_inputs"] == 2                              # hand count (G3_EXPECTED.md)
    assert set(c["states_are_independent"]) == {"transport_integrity", "document_identity", "passage_location", "quantity_reconciliation", "arithmetic_replay", "source_review", "owner_acceptance"}
    assert c["arithmetic_replay"]["state"] == "REPRODUCED"


def test_w7_real_examples_keep_visible_gaps_and_invent_no_review_totals(d):
    for tid in ("ZZNR-T2", "ZZCP-T1-put", "ZZCP-T1-replay", "ZZNR-T6", "ZZCP-T1"):
        c = E.completeness(d, tid)
        assert c["counts"]["source_reviewed"] == 0 and c["counts"]["owner_accepted"] == 0, tid
    put = E.completeness(d, "ZZCP-T1-put")
    assert put["counts"]["unresolved"] >= 3 and any(r["id"].startswith("prerequisite:") and r["next_question"]["effect"] == "UNASSESSED" for r in put["inputs"])
    assert {"obligation:mandatory", "obligation:conv", "prerequisite:ZZ-COND-CONSTR:P-notice"} <= {r["id"] for r in put["inputs"] if r["gaps"]}


def test_w6_trace_goes_from_conclusion_through_typed_edges_to_pinned_documents(d):
    t_ = E.trace(d, "ZZNR-T2")
    types = {e["type"] for e in t_["edges"]}
    assert {"computes", "extracts", "quotes", "assumes"} <= types and set(types) <= set(E.EDGE_TYPES) and t_["traversal"]["complete"] and t_["reached_all_nodes"]
    docs = [n for n in t_["nodes"] if n["kind"] == "DOCUMENT"]
    assert docs and all(n["terminal"] and n["identity"] == "PINNED" for n in docs)
    assert t_["thesis"]["version"] == 2 and len(t_["thesis"]["spec_digest"]) == 64


def test_w6_assumptions_and_facts_stay_distinct(d):
    t_ = E.trace(d, "ZZNR-T2"); by = {n["id"]: n for n in t_["nodes"]}
    assert by["input:spec:capex"]["kind"] == "ASSUMPTION" and any(e["to"] == "input:spec:capex" and e["type"] == "assumes" for e in t_["edges"]) and by["input:spec:opening_usable_cash"]["kind"] == "SOURCE_INPUT"
    assert not any(e["from"] == "input:spec:capex" and e["type"] == "extracts" for e in t_["edges"])


def test_w6_cifr_unknown_prerequisite_ends_its_branch_with_a_question(d):
    t_ = E.trace(d, "ZZCP-T1-put")
    unk = [n for n in t_["nodes"] if n["kind"] == "UNRESOLVED" and "prerequisite" in n["id"]]
    assert unk and not any(e["from"] == unk[0]["id"] for e in t_["edges"]) and unk[0]["id"].split("input:", 1)[1] in t_["unresolved"]


def test_w6_impact_names_the_citing_theses_and_keeps_controls_unaffected(d):
    i = E.impact(d, url=YF.URL["q3"], change="AMOUNT_CHANGED")
    aff = {a["thesis_id"] for a in i["affected_theses"]}
    assert {"ZZNR-T6", "ZZNR-T2"} <= aff and not aff & {"ZZCP-T1-replay", "ZZCP-T1-put", "ZZCP-T1"} and "ZZCP-T1-replay" in i["unaffected_theses"] and i["affected_theses"][0]["consequence"] == "RECOMPUTE_DRAFT_REQUIRED" and i["authority"].startswith("NONE")


def test_w6_changed_citation_and_changed_amount_have_different_consequences(d):
    url = YF.URL["q3"]
    a = E.impact(d, url=url, change="CITATION_CHANGED")["affected_theses"][0]["consequence"]; b = E.impact(d, url=url, change="AMOUNT_CHANGED")["affected_theses"][0]["consequence"]; c = E.impact(d, url=url, change="SOURCE_WITHDRAWN")["affected_theses"][0]["consequence"]
    assert len({a, b, c}) == 3


def test_w6_a_failed_lookup_is_not_no_impact(d):
    assert E.impact(d, sha="0" * 64) == {"schema": "yuclaw.evidence-impact/1", "state": "LOOKUP_FAILED", "sha256": "0" * 64, "url": None, "impact_known": False, "note": "the source could not be identified, so no impact can be stated; this is not a no-impact result"}


def _iso(tmp_path):
    """A fresh fictional workspace for tests that remove source bytes (never the real archive)."""
    SI._cache.clear(); E._doc_cache.clear()
    root, dk = YF.evidence_root(tmp_path)
    return root, dk


def test_w7c_removing_source_bytes_downgrades_evidence_and_keeps_arithmetic(tmp_path):
    root, dk = _iso(tmp_path)
    before = E.completeness(dk, "ZZNR-T2")
    assert before["counts"]["with_archived_bytes"] == before["counts"]["source_inputs"]
    idx = SI.load(dk.root); sha = next(c["citation"]["sha256"] for r in before["inputs"] for c in r["citations"] if c["citation"].get("url", "").endswith("zz9-20260930.htm"))
    for rel in idx["documents"][sha]["paths"]:
        p = root / rel
        if p.exists():
            os.chmod(p.parent, 0o755); p.unlink()
    SI._cache.clear(); E._doc_cache.clear()
    after = E.completeness(dk, "ZZNR-T2")
    assert after["arithmetic_replay"]["state"] == "REPRODUCED" and after["arithmetic_replay"]["result_digest"] == before["arithmetic_replay"]["result_digest"] and after["counts"]["with_archived_bytes"] < before["counts"]["with_archived_bytes"]
    row = next(r for r in after["inputs"] if r["id"] == "spec:opening_usable_cash")
    assert "SOURCE_FILE_MISSING" in row["gaps"] and row["value"] == "7340" and row["next_question"]["needs"]["entity"] == "ZZNR"
    SI._cache.clear(); E._doc_cache.clear()


def test_w6f_isolated_source_withdrawal_changes_no_real_data(tmp_path):
    root, dk = _iso(tmp_path); url = YF.URL["q3"]
    bytes_before = sum(p.stat().st_size for p in (root / "desk/theses").rglob("*") if p.is_file())
    i = E.impact(dk, url=url, change="SOURCE_WITHDRAWN")
    assert {a["thesis_id"] for a in i["affected_theses"]} >= {"ZZNR-T2"} and i["unaffected_theses"] and bytes_before == sum(p.stat().st_size for p in (root / "desk/theses").rglob("*") if p.is_file())


def test_w7e_reopen_and_both_languages_share_identical_state(d):
    a, b = json.loads(EV.export(d, {"tid": ["ZZNR-T2"], "v": ["2"]}, "ZZNR")), json.loads(EV.export(d, {"tid": ["ZZNR-T2"], "v": ["2"], "lang": ["fr"]}, "ZZNR"))
    assert a == b and a["human_labels_unchanged"] is True and a["authority"] == "NONE"


def test_w12_page_shows_same_numbers_in_both_languages(d):
    import re, html as H
    txt = lambda l: re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", EV.v_evidence(d, l, "ZZNR", {"tid": ["ZZNR-T2"], "v": ["2"]}).decode())))
    en, fr = txt("en"), txt("fr")
    assert "Your review is pending" in en and "Votre revue est en attente" in fr and "7340" in en and "7340" in fr and "No score" not in en


def test_w8_the_aem_replay_keeps_its_warning_and_citations_are_dated_against_its_cutoff(d):
    c = E.completeness(d, "ZZCP-T1-replay", 1)
    assert c["chronology"]["status"] == "CITES_AFTER_CUTOFF" and c["thesis"]["version"] == 1
    states = {ci["chronology"]["state"] for r in c["inputs"] for ci in r["citations"] if ci.get("chronology")}
    assert "NOT_YET_PUBLIC" in states


def test_w8_q2_support_is_located_while_the_real_record_stays_as_it_is(d):
    from v9.delta import source_view as SV
    r = SV.reference(d, None, None, None, fact_id=YF.FACT_Q2)
    assert r["status"] == "ARCHIVED" and r["location"]["status"] in ("EXACT", "EXACT_SELECTED") and r["publication"]["published_at"].startswith("2026-08-05") and r["pin"]["basis"] == "LEDGER_FACT"
    from v9.delta import thesis_view as TV
    assert TV.store_for(d).get("ZZCP-T1-replay", 1)["spec"]["spec_digest"]


def test_w6_cnq_decomposition_is_a_labelled_draft(d):
    c = E.completeness(d, "ZZNR-T2")
    assert c["draft_attribution"]["status"] == "DRAFT_NOT_A_VERIFIED_CAUSAL_ATTRIBUTION" and any(YF.REPLAY["new_information"] in json.dumps(s_) for s_ in c["draft_attribution"]["steps"])


def test_w1_inventory_roles_events_and_bounds(tmp_path):
    run = tmp_path / "run"; s_ = run / "v10/sources/a"; s_.mkdir(parents=True); raw1, raw2 = b"<p>one</p>", b"<p>two</p>"; h1, h2 = hashlib.sha256(raw1).hexdigest(), hashlib.sha256(raw2).hexdigest()
    (s_ / "doc.htm").write_bytes(raw1); (s_ / "submissions.json").write_text('{"s": 1}'); (s_ / "AAA_companyfacts.json").write_text('{"c": 1}'); (s_ / "doc.txt").write_text("one"); (s_ / "NOTE.md").write_text("n"); (s_ / "x.exe").write_text("x")
    (s_ / "FETCH.json").write_text(json.dumps({"documents": [{"name": "doc.htm", "url": "https://f.invalid/d", "status": "RETRIEVED", "sha256": h1, "retrieved_at": "2026-01-01T00:00:00Z"}]}))
    b_ = run / "v10/sources/b"; b_.mkdir(); (b_ / "again.htm").write_bytes(raw1); (b_ / "new.htm").write_bytes(raw2)
    (b_ / "FETCH.json").write_text(json.dumps({"documents": [{"name": "again.htm", "url": "https://f.invalid/d", "status": "RETRIEVED", "sha256": h1, "retrieved_at": "2026-02-01T00:00:00Z"}, {"name": "new.htm", "url": "https://f.invalid/d", "status": "RETRIEVED", "sha256": h2, "retrieved_at": "2026-03-01T00:00:00Z"}]}))
    (run / "v10/sources/link").symlink_to(tmp_path)
    (run / "v10/sources/V10_journey_x").mkdir(); (run / "v10/sources/V10_journey_x/secret.htm").write_bytes(b"x")
    doc = SI.build(run, roots=("v10/sources",))
    assert doc["documents"][h1]["roles"] == ["ORIGINAL_DOCUMENT"] and len(doc["documents"][h1]["paths"]) == 2 and len(doc["documents"][h1]["events"]) == 2
    assert doc["counts"]["urls_with_several_versions"] == 1 and sorted(e["retrieved_at"] for e in doc["documents"][h1]["events"]) == ["2026-01-01T00:00:00Z", "2026-02-01T00:00:00Z"]
    roles = {d["paths"][0].rsplit("/", 1)[1]: d["roles"][0] for d in doc["documents"].values()}
    assert roles["submissions.json"] == "SUBMISSIONS_INDEX" and roles["AAA_companyfacts.json"] == "AGGREGATE_COMPANYFACTS" and roles["doc.txt"] == "TEXT_DERIVATIVE" and roles["NOTE.md"] == "ENGINEERING_REPORT" and roles["FETCH.json"] == "FETCH_LOG"
    reasons = {e["path"].rsplit("/", 1)[-1]: e["reason"] for e in doc["excluded"]}
    assert reasons["link"] == "SYMLINK_NOT_FOLLOWED" and reasons["V10_journey_x"] == "GENERATED_EVIDENCE_DIRECTORY" and reasons["x.exe"] == "UNSUPPORTED_EXTENSION"
    with pytest.raises(DeltaRefusal, match="outside"):
        SI.build(run, roots=("../..",))
