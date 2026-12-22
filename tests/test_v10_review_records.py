"""R03-7 R1–R4: review drafts connected to the existing fact-review ledger (isolated copies; fictional authority only).

R03-44 (worker ym): this copied the real desk, ledger, review queue and catalog. It now runs on a fictional practice workspace
(tests/ym_fx_g4.review_desk): ZZNR-T7 stands in for CNQ-T2 (matter M:ZZNR:U-capex for M:CNQ:U-capex; card CH-1 for CH-6; notebook
NB-1), ZZCP-T7-put for CIFR-T1-put (M:ZZCP:U-release; prerequisite P-alloc UNKNOWN), ZZIV for IVN (source-settled reporting
currency). The ledger holds three fictional PARSER_EXTRACTED facts and no FactReview; the legacy review batch holds 10 items, 3 of
which name a current ledger fact (hand count). The fictional re-extraction changes 50 → 60 (real: 6100)."""
import urllib.parse

import pytest

from v9.delta import review as RVW, review_ws as R
from v9.delta.store import DeltaStore

try:
    import ym_fx_g4 as YF
except ImportError:
    from tests import ym_fx_g4 as YF

FICT = "FICTIONAL owner (isolated test copy — not a real decision)"
CAP_M, REL_M, IVN_M = "M:ZZNR:U-capex", "M:ZZCP:U-release", f"M:{YF.RESOLVED}:reporting_currency"


@pytest.fixture
def iso(tmp_path):
    d = YF.review_desk(tmp_path / "run")
    with YF.review_patch():
        yield d, DeltaStore(d.root.parent / "research/ledger", create=False)


def test_r1_three_entry_points_open_one_versioned_record(iso):
    from v9.delta import inbox_view as IV, notebook_view as NV, review_view as RV
    d, st = iso; mid = CAP_M; enc = urllib.parse.quote(mid, safe="")
    nb = NV.v_notebook(d, "en", urllib.parse.parse_qs(f"nb={d.ym['notebook_id']}")).decode(); card = IV.v_inbox(d, "en", urllib.parse.parse_qs(f"card={d.ym['card_id']}")).decode()
    lst = RV.v_review(d, "en", {}, store=st).decode()
    assert all(f"matter={enc}" in h for h in (nb, card, lst))
    en = RV.v_review(d, "en", urllib.parse.parse_qs(f"matter={mid}"), store=st).decode(); fr = RV.v_review(d, "fr", urllib.parse.parse_qs(f"matter={mid}"), store=st).decode()
    ws = RV.build(d, st); it = next(i for i in ws["items"] if i["matter_id"] == mid)
    recs = [l["record_id"][:12] for l in it["ledger"]]
    assert recs and all(r in en and r in fr for r in recs) and f"Review record {mid}" in en and f"Dossier de revue {mid}" in fr
    assert RV.v_review(d, "en", urllib.parse.parse_qs(f"matter={mid}"), store=st).decode().split("<main")[1] == en.split("<main")[1]     # reopen identical


def test_r2_new_draft_keeps_prior_decisions_and_source_change_blocks_old_decision(iso):
    d, st = iso; mid = f"{YF.REVIEW_TID}:U-capex"
    fid = YF.FACT_CAPEX; fact = st.get("Fact", fid)
    (st.root / "FIXTURE_OWNER.txt").write_text("FICTIONAL isolated copy (test)\n")            # R03-8: only a fixture workspace mints FICTIONAL authority
    v = RVW.record(st, fact_id=fid, decision="CONFIRMED", reviewer_label=FICT, reviewer_role="OWNER", reason="isolated fictional decision")
    assert v["reviewer_role"] == "TEST_FIXTURE" and RVW.effective(st, fact)["owner_label"] is False and RVW.effective(st, fact)["status"] == "OWNER_REVIEWED"
    ds = R.DraftStore(d.root / "review")
    a = ds.act(d.root, item_id=mid, action="SAVE_DRAFT", reading=0, actor_label="test"); b = ds.act(d.root, item_id=mid, action="SAVE_DRAFT", reading=2, actor_label="test")
    assert b["supersedes"] == a["key"] and a.get("supersedes") is None and len(ds.records()) == 2
    states = {x["key"]: x["state"] for x in ds.for_item(mid, a["spec_digest"])}
    assert states[a["key"]].startswith("SUPERSEDED") and states[b["key"]] == "CURRENT"
    assert [r["review_id"] for r in RVW.reviews_for(st, fid)] == [v["review_id"]]                 # the decision record is untouched by drafts
    newer = dict({k: fact[k] for k in fact if k not in ("record_id",)}, fact_id=fid + ".fictional-v2", supersedes=fid, supersede_reason="FICTIONAL newer source version (isolated test)", value="60", notes="FICTIONAL re-extraction (new source version, isolated)")
    st.put("Fact", newer, op_id="isolated-test-newer-fact-record")
    cur = R.ledger_facts(st, [fid])[0]
    assert cur["current_fact_id"] == fid + ".fictional-v2" and cur["value"] == "60" and cur["effective_status"] == "PARSER_EXTRACTED"
    assert cur["reviews"][0]["on_fact"] == fid and cur["reviews"][0]["applies_to_current_record"] is False      # the old decision does not carry over


def test_r3_authority_boundary_in_an_isolated_copy(iso):
    d, st = iso
    from v9.delta import review_view as RV
    ws = RV.build(d, st); by = {i["matter_id"]: i for i in ws["items"]}
    assert by[IVN_M]["owner_reviewed"] is False and by[IVN_M]["group"] == "RESOLVED_BY_SOURCE"
    with pytest.raises(Exception, match="ACCEPT_REQUIRES_OWNER"):
        R.DraftStore(d.root / "review").act(d.root, item_id=f"{YF.REVIEW_TID}:U-capex", action="ACCEPT", reading=0, actor_label="anyone")
    rel = by[REL_M]
    assert rel["ledger"] and all(l.get("effective_status") == "PARSER_EXTRACTED" for l in rel["ledger"]) and "P-alloc stays UNKNOWN" in rel["research_note"]["en"]
    from v9.delta import thesis as T
    st_ = T.ThesisStore(d.root / "theses"); c = st_.case(st_.get(YF.GATED_TID)["spec"]["case"]["digest"])
    assert {p["id"]: p["observed"] for rc in c["release_conditions"] for p in rc["prerequisites"]}["P-alloc"] == "UNKNOWN"     # an analyst draft never satisfies it
    assert ws["owner_actions_synthesized"] == 0


def test_r4_counts_and_reconciliation_come_from_records(iso):
    d, st = iso
    from v9.delta import review_view as RV
    ws = RV.build(d, st); bf = [p for p in sorted((d.root.parent / "research/review_queue").glob("BATCH_*.json")) if not p.name.endswith("RECOMMENDATIONS.json")]
    rc = R.reconcile(st, ws, bf)
    assert rc["fact_reviews"] == {} and rc["owner_labels"] == 0 and IVN_M in rc["matters_without_ledger_facts"]
    assert len(rc["legacy_batch_items"]) == 10 and rc["legacy_unmapped"] + sum(1 for x in rc["legacy_batch_items"] if x["maps_to_current_record"]) == 10
    assert rc["legacy_unmapped"] == 7 and rc["legacy_pending_owner_decision"] == 4               # hand: 7 not in the ledger; 3 blank + 1 PENDING decisions
    assert ws["counts"] == {g: sum(1 for i in ws["items"] if i["group"] == g) for g in R.GROUPS}
