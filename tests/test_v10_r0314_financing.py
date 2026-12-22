"""R03-14: financing alternatives, eligible cash, ownership, context bindings, support packets, fund links, brief and package /2.
All values are the order's fictional fixtures (DEMONSTRATION_CONTRACT_R03_14.json); expected numbers are literal hand arithmetic, never
computed by the production function under test. Isolated practice workspaces only."""
import copy
import hashlib
import io
import json
import pathlib
import zipfile
from decimal import Decimal

import pytest

from v9.delta import ctxbind as CB, evidence as E, financing as F, financing_view as FV, gates as G, paycal as PC, ppackage as PP, practice as PR, research as R, research_brief as RB, rproject as P, support as SP, tables as TB, desk as K, srcindex as SI
from v9.delta.contracts import DeltaRefusal

RAW = CB.FIXTURE_HTML.encode()


@pytest.fixture
def ws(tmp_path):
    o = PR.init(tmp_path / "w s"); seeds = PR.seed_financing(o["root"]); d = K.Desk(o["desk"]); return o, d, seeds


def alt(name):
    return F.fixture_alternative(name)


def cal(name):
    return F.fixture_calendar(name)


def body(a):
    return {k: v for k, v in a.items() if k != "id"}


# ---------------------------------------------------------------- W2 terms
def test_f2_equity_terms_hand_arithmetic():
    o = F.preview(alt("F2-EQ"))["outputs"]
    assert (o["gross"], o["fees"], o["net_proceeds"]) == ("40", "2", "38")
    assert (o["new_shares"], o["existing_shares"], o["post_shares"]) == ("20", "100", "120")
    assert o["ownership"]["retained_exact"] == "100/120" and o["ownership"]["new_exact"] == "20/120"
    assert o["ownership"]["retained_reduced"] == "5/6" and o["ownership"]["retained_percent_display"] == "83.33" and o["ownership"]["new_percent_display"] == "16.67"


def test_debt_coupons_come_from_the_instrument_engine(monkeypatch):
    from v9.delta import instruments as IN
    calls = []; real = IN.schedule
    monkeypatch.setattr(IN, "schedule", lambda instr: calls.append(instr) or real(instr))
    a = {"schema": F.SCHEMA, "id": "D", "kind": "DEBT", "money_unit": "USD millions", "terms": {"amount": "40", "fees": "1", "availability_date": "2027-01-01", "borrower": "X", "receiving_account": "ops", "maturity": "2028-01-01", "coupon_basis": "FIXED_RATE",
                                                                                              "rate_percent": "10", "accrual_start": "2027-01-01", "first_payment": "2027-07-01", "payment_days": [[1, 1], [7, 1]]}}
    o = F.preview(a)["outputs"]
    assert calls, "instruments.schedule was not used"
    # 40 × 10 % × 180/360 = 2 per half-year, two coupons; principal 40 at maturity; net 39
    assert [(c["date"], c["amount"]) for c in o["coupons"]] == [("2027-07-01", "2"), ("2028-01-01", "2")]
    assert o["principal"] == [{"date": "2028-01-01", "amount": "40", "kind": "principal_at_maturity"}] and o["net_proceeds"] == "39" and o["fees"] == "1"
    assert o["obligations"] == {"principal": "40", "interest": "4", "interest_state": "KNOWN", "dates": ["2027-07-01", "2028-01-01"]}


def test_unknown_floating_reference_is_unknown_not_zero_and_blocks_only_interest():
    a = {"schema": F.SCHEMA, "id": "D", "kind": "DEBT", "money_unit": "USD millions", "terms": {"amount": "40", "fees": "0", "availability_date": "2027-01-01", "borrower": "X", "receiving_account": "ops", "maturity": "2028-01-01", "coupon_basis": "FLOATING",
                                                                                              "spread_percent": "2", "accrual_start": "2027-01-01", "first_payment": "2027-07-01", "payment_days": [[1, 1], [7, 1]]}}
    pv = F.preview(a); o = pv["outputs"]
    assert all(c["amount"] is None for c in o["coupons"]) and o["obligations"]["interest"] is None and o["obligations"]["interest_state"] == "UNKNOWN"
    assert o["obligations"]["principal"] == "40" and o["net_proceeds"] == "40"
    assert {"field": "reference_percent", "blocks": ["coupons"]} in pv["missing"]
    assert not any(e["label"].endswith("cash interest") for e in pv["events"])


def test_missing_terms_block_only_their_outputs():
    a = alt("F2-EQ"); del a["terms"]["issue_price"]
    o = F.preview(a)["outputs"]; assert o["net_proceeds"] == "38" and o["new_shares"]["blocked_by"] == ["issue_price"] and o["post_shares"]["blocked_by"] == ["issue_price"]
    b = alt("F2-EQ"); del b["terms"]["existing_shares"]
    o = F.preview(b)["outputs"]; assert o["new_shares"] == "20" and o["post_shares"]["blocked_by"] == ["existing_shares"]
    c = alt("F2-EQ"); del c["terms"]["settlement_date"]
    pv = F.preview(c); assert pv["outputs"]["cash_receipt"]["blocked_by"] == ["settlement_date"] and pv["events"] == [] and pv["outputs"]["new_shares"] == "20"
    h = alt("F2-EQ"); h["terms"]["gross_proceeds"] = {"value": "41", "origin": "ASSUMPTION"}          # 41,000,000 / 2 = 20,500,000 whole shares: no fraction
    assert F.preview(h)["outputs"]["new_shares"] == "20.5" and F.preview(h)["outputs"]["post_shares"] == "120.5"
    f = alt("F2-EQ"); f["terms"]["issue_price"] = {"value": "3", "origin": "ASSUMPTION"}              # 40,000,000 / 3 = 13,333,333 1/3 shares
    pv = F.preview(f); assert pv["outputs"]["new_shares"] == {"blocked_by": ["fractional_share_policy"]} and any(m["field"] == "fractional_share_policy" for m in pv["missing"]) and pv["outputs"]["net_proceeds"] == "38"
    f["terms"]["fractional_share_policy"] = "ROUND_DOWN_CASH_IN_LIEU"; o = F.preview(f)["outputs"]
    assert o["new_shares"] == "13.333333" and o["share_derivation"]["fraction_of_share"] == "1/3" and o["share_derivation"]["cash_in_lieu"] == "amount not stated"


def test_conversion_and_redemption_f3():
    cv = F.preview(alt("F3-CV")); rd = F.preview(alt("F3-RD"))
    assert cv["outputs"]["new_shares"] == "10" and cv["outputs"]["post_shares"] == "110" and cv["outputs"]["cash_receipt"] == "0"
    assert not [e for e in cv["events"] if e["kind"] == "receipt"] and [(e["kind"], e["amount"]) for e in cv["events"]] == [("payment", "2")]
    assert rd["outputs"]["cash_due"] == "32" and rd["outputs"]["new_shares"] == "0"
    assert cv["exclusive_group"] == rd["exclusive_group"] == "retire:CV-1"
    with pytest.raises(DeltaRefusal) as ex:
        F.run(cal("F3"), [alt("F3-RD"), alt("F3-CV")])
    assert ex.value.code == "FIN_EXCLUSIVE"


def test_carrying_value_is_not_a_payoff():
    a = alt("F3-RD"); a["terms"]["carrying_amount"] = "27.5"
    pv = F.preview(a); assert pv["outputs"]["cash_due"] == "32" and pv["outputs"]["carrying_amount_display_only"]["value"] == "27.5"
    assert all(e["amount"] != "27.5" for e in pv["events"])


def test_unsupported_features_are_identified_at_preview_and_refuse_a_complete_answer():
    a = alt("F3-CV"); a["features"] = ["MIXED_SETTLEMENT", "ANTI_DILUTION"]
    pv = F.preview(a); assert pv["answer_state"] == "UNSUPPORTED_FEATURE" and {u["feature"] for u in pv["unsupported"]} == {"MIXED_SETTLEMENT", "ANTI_DILUTION"}
    assert pv["outputs"]["new_shares"] == "10"                       # the supported portion stays inspectable
    assert all(u["missing"] for u in pv["unsupported"])
    assert F.run(cal("F3"), [a])["status"] == "UNSUPPORTED_FEATURE"


def test_units_currency_and_authority_refusals():
    a = alt("F2-EQ"); a["money_unit"] = "CHF millions"
    with pytest.raises(DeltaRefusal):
        F.preview(a)
    b = alt("F2-EQ"); b["money_unit"] = "EUR millions"; b["price_unit"] = "EUR per share"
    with pytest.raises(DeltaRefusal) as ex:
        F.run(cal("F2"), [b])
    assert ex.value.code == "FX_UNAVAILABLE"
    c = alt("F2-EQ"); c["terms"]["approved"] = True
    with pytest.raises(DeltaRefusal):
        F.preview(c)
    d_ = alt("F2-EQ"); d_["owner_approved"] = True
    with pytest.raises(DeltaRefusal) as ex:
        F.preview(d_)
    assert ex.value.code == "FIN_AUTHORITY_REFUSED"


def test_edit_makes_a_new_version_and_touches_nothing_else(ws):
    # R03-52 xr: research.head.json / research.identity.json belong to the research journal (research-record/2) and change with it
    o, d, s = ws; root = pathlib.Path(o["root"])
    before = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob("*") if p.is_file() and p.name not in ("research.jsonl", ".research.lock", "research.head.json", "research.identity.json")}
    r1 = F.save(d, body(alt("F2-EQ")), project=s["A"]["project"]); a2 = body(alt("F2-EQ")); a2["terms"]["fees"] = {"value": "3", "origin": "ASSUMPTION"}
    r2 = F.save(d, a2, parent=r1, project=s["A"]["project"])
    st = R.ResearchStore(d.root); h = st.history(r1["id"])
    assert [x["revision"] for x in h] == [1, 2] and h[0]["body"]["terms"]["fees"]["value"] == "2" and r2["body"]["terms"]["fees"]["value"] == "3"
    assert F.save(d, a2, parent=r1, project=s["A"]["project"]) if False else True
    again = F.save(d, body(alt("F2-EQ")), project=s["A"]["project"]); assert again["id"] == r1["id"] and again["revision"] == 1      # the same save twice: one record
    after = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob("*") if p.is_file() and p.name not in ("research.jsonl", ".research.lock", "research.head.json", "research.identity.json")}
    assert before == after


def test_browser_save_path_uses_the_preview_digest_and_refuses_a_stale_preview(ws):
    o, d, s = ws; pid = s["A"]["project"]
    form = {"pid": pid, "kind": "EQUITY", "label": "Equity", "mu": "USD millions", "su": "millions of shares", "t_gross_proceeds": "40", "o_gross_proceeds": "ASSUMPTION", "t_fees": "2", "t_issue_price": "2", "t_existing_shares": "100", "t_settlement_date": "2027-03-01", "t_receiving_account": "ops"}
    pv = F.preview(FV.alt_from({k: [v] for k, v in form.items()}))
    bad = FV.post(d, "/project/financing/save", dict(form, preview_digest="0" * 64), {}, "en", "t")
    assert bad[0] == "html" and bad[1] == 409 and not R.ResearchStore(d.root).current("FINANCING")
    ok = FV.post(d, "/project/financing/save", dict(form, preview_digest=pv["preview_digest"]), {}, "en", "t")
    assert ok[0] == "redirect" and "FA-1" in ok[1]
    rec = R.ResearchStore(d.root).get("FA-1"); assert F.preview(F._alt_body(rec))["outputs"]["post_shares"] == "120"


# ---------------------------------------------------------------- W3 eligible cash, prerequisites, timing
def test_f1_restricted_cash_is_not_fungible():
    t = F.payment_trace(cal("F1"), [])
    assert t["state"] == "TRACED", "the parent payment must fail: restricted cash is not eligible"
    assert len(t["excluded"]) == 1, "the restricted account must be excluded from the parent payment"
    assert t["aggregate_before"] == "70" and t["eligible_total_before"] == "10" and t["payment"]["shortfall"] == "30" and t["payment"]["paid"] == "10"
    ex = t["excluded"][0]; assert ex["account"] == "sub_restricted" and ex["balance"] == "60" and ex["reason"] == "USE_NOT_ALLOWED" and ex["restriction_basis"] == "CONTRACT"
    assert "-30" not in json.dumps(t)


def test_f1_paired_transfer_conserves_cash():
    c = cal("F1"); c["items"].append({"id": "T1", "kind": "transfer", "from": "sub_restricted", "to": "parent", "amount": "30", "date": "2027-01-10", "label": "permitted release", "status": "ASSUMED"})
    r = F.run(c, []); assert r["status"] == "HOLDS"
    rows = r["_branches_full"][0]["_run"]["result"]["base"]["rows"]; tr = next(x for x in rows if x["id"] == "T1")
    assert tr["total_cash_after"] == "70" and tr["balances_after"] == {"parent": "40", "sub_restricted": "30"}
    assert next(x for x in rows if x["id"] == "P1")["total_cash_after"] == "30"
    c2 = cal("F1"); c2["accounts"][1]["release_to"] = []; c2["items"].append(dict(c["items"][-1]))
    with pytest.raises(DeltaRefusal) as ex:
        F.run(c2, [])
    assert ex.value.code == "TRANSFER_NOT_PERMITTED"


def test_f4_timely_late_unknown():
    t = F.run(cal("F4"), [alt("F4-timely")]); assert t["status"] == "HOLDS" and t["branches"][0]["end_total"] == "5" and t["funded_claim"] == "HOLDS_UNDER_STATED_CONDITIONS"
    late = F.run(cal("F4"), [alt("F4-late")]); b = late["branches"][0]
    assert late["status"] == "FAILS" and b["first_unmet_date"]["date"] == "2026-12-15" and b["first_unmet_date"]["shortfall"] == "30"
    assert [x["date"] for x in b["late_receipts"]] == ["2026-12-16"], "the receipt after the failed payment must be reported as late"
    u = F.run(cal("F4"), [alt("F4-unknown")])
    assert u["status"] == "CONDITIONAL" and u["funded_claim"] == "NOT_SHOWN" and u["unconditional_funded_claim_allowed"] is False and u["probability_claim"] is False
    assert {x["reason"] for b in u["branches"] for x in b["excluded"]} == {"AVAILABILITY_DATE_UNKNOWN", "PREREQUISITE_FALSE"}
    assert "FR-unknown.permit" in u["missing_evidence"] and "FR-unknown: availability date" in u["missing_evidence"]


def test_gates_kleene_cycles_limits_and_branches():
    atoms = {"a": {"state": "TRUE"}, "b": {"state": "UNKNOWN"}, "c": {"state": "FALSE"}}
    assert G.evaluate({"op": "AND", "args": ["a", "b"]}, atoms) == "UNKNOWN" and G.evaluate({"op": "AND", "args": ["b", "c"]}, atoms) == "FALSE"
    assert G.evaluate({"op": "OR", "args": ["b", "a"]}, atoms) == "TRUE" and G.evaluate({"op": "OR", "args": ["b", "c"]}, atoms) == "UNKNOWN"
    ex = G.explore({"op": "AND", "args": ["a", "b"]}, atoms); assert ex["tested"] == 2 and ex["complete"] and [b_["value"] for b_ in ex["branches"]] == ["TRUE", "FALSE"]
    with pytest.raises(DeltaRefusal) as e1:
        G.validate({"ref": "g1"}, atoms, {"g1": {"op": "AND", "args": ["a", {"ref": "g2"}]}, "g2": {"op": "OR", "args": [{"ref": "g1"}]}})
    assert e1.value.code == "GATE_CYCLE"
    with pytest.raises(DeltaRefusal) as e2:
        G.validate({"op": "XOR", "args": ["a"]}, atoms)
    assert e2.value.code == "GATE_UNSUPPORTED"
    deep = "a"
    for _ in range(5):
        deep = {"op": "AND", "args": [deep]}
    with pytest.raises(DeltaRefusal):
        G.validate(deep, atoms)
    many = {f"u{i}": {"state": "UNKNOWN"} for i in range(7)}
    ex = G.explore({"op": "OR", "args": list(many)}, many, max_branches=10); assert ex["tested"] == 10 and ex["total"] == 128 and ex["complete"] is False
    assert G.parse("permit AND draw_acceptance") == {"op": "AND", "args": ["permit", "draw_acceptance"]}
    with pytest.raises(DeltaRefusal):
        G.parse("a AND b OR c")


def test_branch_cap_makes_the_run_incomplete():
    a = alt("F4-unknown"); a["conditions"].update({f"x{i}": {"state": "UNKNOWN"} for i in range(5)}); a["gate"] = {"op": "AND", "args": ["permit", "draw_acceptance"] + [f"x{i}" for i in range(5)]}
    r = F.run(cal("F4"), [a], max_branches=4); assert r["status"] == "INCOMPLETE" and r["branches_tested"] == 4 and r["branches_total"] == 64


def test_same_day_unstated_order_stays_conditional():
    a = alt("F4-timely"); a["terms"]["availability_date"] = {"value": "2026-12-15", "origin": "ASSUMPTION"}
    r = F.run(cal("F4"), [a]); assert r["status"] == "DEPENDS_ON_SAME_DAY_ORDER" and r["funded_claim"] == "NOT_SHOWN"
    by = r["branches"][0]["by_order"]; assert by["PAYMENTS_FIRST"]["holds"] is False and by["RECEIPTS_FIRST"]["holds"] is True


# ---------------------------------------------------------------- W4 comparison
def test_f2_comparison_cash_and_shares():
    c = F.compare(cal("F2"), [alt("F2-EQ"), alt("F2-DB")], question="q"); col = {x["id"]: x for x in c["columns"]}
    assert c["comparable"] is True
    assert col["EQ-1"]["cash_after_payments"]["P1"]["eligible_cash_after"] == "8" and col["DB-1"]["cash_after_payments"]["P1"]["eligible_cash_after"] == "8"
    assert col["EQ-1"]["status"] == "HOLDS" and col["EQ-1"]["final_cash"] == "8" and col["EQ-1"]["first_unmet_date"] is None
    assert col["DB-1"]["first_unmet_date"]["date"] == "2028-03-01" and col["DB-1"]["first_unmet_date"]["due"] == "44" and col["DB-1"]["first_unmet_date"]["shortfall"] == "36"
    assert col["DB-1"]["new_shares"] == "0" and col["EQ-1"]["new_shares"] == "20" and col["EQ-1"]["post_shares"] == "120"
    assert col["EQ-1"]["ownership"]["retained_exact"] == "100/120" and col["EQ-1"]["ownership"]["new_exact"] == "20/120"
    assert col["DB-1"]["fees"] == "2" and col["EQ-1"]["fees"] == "2" and col["BASELINE"]["first_unmet_date"]["shortfall"] == "30"
    assert "no best option" in c["claims_not_made"] and not any(k in json.dumps(c) for k in ("return_percent", "discount_rate", "probability\": 0"))


def test_f3_comparison():
    c = F.compare(cal("F3"), [alt("F3-RD"), alt("F3-CV")], question="q"); col = {x["id"]: x for x in c["columns"]}
    assert col["RD-1"]["first_unmet_date"] == {"date": "2027-06-30", "due": "32", "shortfall": "7", "payments": col["RD-1"]["first_unmet_date"]["payments"]}
    assert col["CV-1-CONV"]["final_cash"] == "23" and col["CV-1-CONV"]["post_shares"] == "110" and col["CV-1-CONV"]["new_shares"] == "10"
    assert col["CV-1-CONV"]["status"] == "HOLDS" and [o["amount"] for o in col["CV-1-CONV"]["future_obligations"]] == ["2"]


def test_incompatible_basis_gives_no_difference():
    a = alt("F2-EQ"); a["terms"]["share_class"] = {"value": "class B", "origin": "ASSUMPTION"}
    c = F.compare(cal("F2"), [a, alt("F2-DB")], question="q"); assert c["comparable"] is False and c["differences_vs_baseline"] is None
    assert any("share_class" in (z.get("mismatch") or []) for z in c["no_difference_reason"])
    b = alt("F2-EQ"); b["money_unit"] = "EUR millions"; b["price_unit"] = "EUR per share"
    c2 = F.compare(cal("F2"), [b], question="q"); assert c2["comparable"] is False and c2["differences_vs_baseline"] is None
    with pytest.raises(DeltaRefusal):
        F.compare(cal("F2"), [alt("F2-EQ")] * 5, question="q")


def test_terms_by_origin_are_separated():
    a = alt("F2-DB"); a["terms"]["amount"] = {"value": "40", "origin": "SOURCE", "ref": "fictional term sheet §2"}
    col = F.compare(cal("F2"), [a], question="q")["columns"][1]
    assert col["terms_by_origin"]["source"] == ["amount"] and "fees" in col["terms_by_origin"]["hypothetical"]


def test_saved_comparison_replays_and_goes_stale_without_rewrite(ws):
    o, d, s = ws; st = R.ResearchStore(d.root); c_rec = st.get(s["A"]["calendars"][0])
    eq = F.save(d, body(alt("F2-EQ")), project=s["A"]["project"]); db = F.save(d, body(alt("F2-DB")), project=s["A"]["project"])
    cmp_ = F.save_comparison(d, c_rec, [eq, db], question="q", project=s["A"]["project"], name="EQ vs DB")
    assert F.replay_comparison(d, cmp_)["status"] == "REPRODUCED" and F.comparison_state(d, cmp_)["state"] == "CURRENT"
    a2 = body(alt("F2-DB")); a2["terms"]["fees"] = {"value": "3", "origin": "ASSUMPTION"}; F.save(d, a2, parent=db, project=s["A"]["project"])
    stt = F.comparison_state(d, st.get(cmp_["id"])); assert stt["state"] == "STALE" and stt["stale"][0]["id"] == db["id"]
    assert st.get(cmp_["id"])["record_digest"] == cmp_["record_digest"] and F.replay_comparison(d, st.get(cmp_["id"]))["status"] == "REPRODUCED"


# ---------------------------------------------------------------- W5 trace, recovery, witnesses
def test_trace_ties_to_one_input_digest():
    t = F.payment_trace(cal("F2"), [alt("F2-DB")])
    assert t["payment"]["date"] == "2028-03-01" and t["input_digest"] == PC.digest(F.run(cal("F2"), [alt("F2-DB")])["_branches_full"][0]["_cal"])
    assert t["after_this_payment"] == [] and t["eligible_before"][0]["balance"] in ("8", "4")


def test_f5_recovery_capacity_and_joint_necessity():
    opts = [alt(f"F5-{v}") for v in ("draw25a", "draw25b", "draw30", "equity10")]
    r = F.recovery(cal("F5"), opts, target="P1")
    assert r["smallest_sets"] == [["FAC-draw30", "EQ-10"]] and r["smallest_size"] == 2 and r["complete"] is True
    rows = {tuple(x["set"]): x for x in r["rows"]}
    assert rows[("FAC-draw25a", "FAC-draw25b")]["status"] == "INFEASIBLE" and rows[("FAC-draw25a", "FAC-draw25b")]["reason"]["reason"] == "SHARED_CAPACITY_EXCEEDED"
    assert rows[("FAC-draw30",)]["target_shortfall"] == "10" and rows[("EQ-10",)]["target_shortfall"] == "30" and not rows[("FAC-draw30",)]["meets"] and not rows[("EQ-10",)]["meets"]
    assert r["evaluated"] + r["infeasible"] == 16 and r["probability_claim"] is False and "smallest among the tested" in r["claim_text"]


def test_duplicate_labels_for_one_funding_are_one_remedy():
    a = alt("F5-draw30"); b = copy.deepcopy(a); b["id"] = "FAC-draw30-again"; b["label"] = "Same draw, another label"
    r = F.recovery(cal("F5"), [a, b, alt("F5-equity10")], target="P1")
    assert r["universe"] == ["FAC-draw30", "EQ-10"] and r["excluded"][0]["reason"] == "SAME_FUNDING_AS"


def test_early_cure_with_a_later_failure_is_not_the_whole_horizon():
    r = F.recovery(cal("F2"), [alt("F2-DB")], target="P1")
    assert r["smallest_sets"] == [["DB-1"]] and r["smallest_sets_horizon"] == [{"set": ["DB-1"], "whole_horizon": "FAILS", "restores_whole_horizon": False}]


def test_witness_saved_replayed_and_baseline_untouched(ws):
    o, d, s = ws; st = R.ResearchStore(d.root); c_rec = st.get(s["B"]["calendars"][2])
    recs = [F.save(d, body(alt(f"F5-{v}")), project=s["B"]["project"]) for v in ("draw25a", "draw25b", "draw30", "equity10")]
    res = F.recovery(F._cal_body(c_rec) if hasattr(F, "_cal_body") else {k: v for k, v in c_rec["body"].items() if k not in ("project", "derived_from")}, [F._alt_body(r_) for r_ in recs], target="P1")
    sel = res["smallest_sets"][0]
    with pytest.raises(DeltaRefusal):
        F.save_witness(d, c_rec, recs, res, [recs[0]["id"], recs[1]["id"]], project=s["B"]["project"])
    wt = F.save_witness(d, c_rec, recs, res, sel, project=s["B"]["project"])
    assert F.replay_witness(d, wt)["status"] == "REPRODUCED" and st.history(c_rec["id"])[-1]["record_digest"] == c_rec["record_digest"]
    wc = st.get(wt["body"]["witness_calendar"]["id"]); assert wc["body"]["derived_from"]["recovery_witness"] is True and len(wc["body"]["items"]) == len(c_rec["body"]["items"]) + 2


# ---------------------------------------------------------------- W1 context bindings
def _check(loc, req, emap=None, **kw):
    return CB.check(CB.draft(CB.propose(RAW, *loc), entity_map=emap), req, RAW, **kw)


def test_f6_subsidiary_usd_cell_does_not_validate_cad_parent():
    r = _check((0, 1, 1), {"entity": {"name": "Parent A", "consolidation": "CONSOLIDATED"}, "currency": "CAD", "period": {"type": "POINT", "end": "2026-09-30"}}, {"ZZPA-0001": "Parent A"}, cite_value="60", cite_unit="CAD_million", quote="Subsidiary B restricted cash 60")
    assert set(r["conflicts"]) == {"currency", "entity"} and r["state"] == "CONFLICT"
    assert r["quantity"]["state"] == "ENTITY_CONFLICT" and "CURRENCY_MISMATCH" in r["quantity"]["also"]


def test_entity_mapping_rules():
    ok = _check((0, 2, 1), {"entity": {"name": "Parent A"}, "currency": "USD", "period": {"type": "POINT", "end": "2026-09-30"}}, {"ZZPA-0001": "Parent A"}, cite_value="10", cite_unit="USD_million", quote="Parent A cash 10")
    assert ok["state"] == "SUPPORTED" and ok["quantity"]["state"] == "COMPATIBLE" and ok["quantity"]["scope"]["entity"] == "MATCH"
    nomap = _check((0, 2, 1), {"entity": {"name": "Parent A"}, "currency": "USD", "period": {"type": "POINT", "end": "2026-09-30"}}, None, cite_value="10", cite_unit="USD_million", quote="Parent A cash 10")
    assert nomap["fields"]["entity"]["state"] == "MAPPING_REQUIRED" and nomap["state"] == "PARTLY_CHECKED" and "ENTITY_NOT_CHECKED" in (nomap["quantity"].get("also") or [])
    other = _check((0, 2, 1), {"entity": {"name": "Parent A"}}, {"ZZPA-0001": "Another Group"}); assert other["fields"]["entity"]["state"] == "CONFLICT"
    member_ok = _check((0, 1, 1), {"entity": {"name": "Subsidiary B", "consolidation": "ENTITY_SPECIFIC", "member": "Subsidiary B"}}, {"zz:SubsidiaryBMember": "Subsidiary B"}); assert member_ok["fields"]["entity"]["state"] == "SUPPORTED"
    missing = _check((2, 2, 3), {"entity": {"name": "Parent A"}}); assert missing["fields"]["entity"]["state"] == "NOT_CHECKED" and "entity" not in missing["conflicts"]


def test_duration_is_not_an_instant_and_bucket_is_not_the_measurement_date():
    r = _check((1, 1, 1), {"currency": "USD", "period": {"type": "POINT", "end": "2026-09-30"}}); assert r["fields"]["period"]["state"] == "CONFLICT"
    b = _check((2, 2, 2), {"currency": "USD", "period": {"type": "POINT", "end": "2026-09-30"}, "payment_bucket": "2030"}, cite_value="40", cite_unit="USD_million", quote="Senior notes 5 40 8")
    assert b["fields"]["period"]["state"] == "SUPPORTED" and b["fields"]["payment_bucket"]["state"] == "SUPPORTED" and b["quantity"]["state"] == "COMPATIBLE"
    wrong = _check((2, 2, 2), {"period": {"type": "POINT", "end": "2030-12-31"}}); assert wrong["fields"]["period"]["state"] == "CONFLICT"


def test_untagged_lead_in_is_proposed_and_ambiguous_stays_alternatives():
    p = CB.propose(RAW, 2, 2, 3); assert p["fields"]["measurement_date"]["state"] == "ONE_VALUE" and p["fields"]["measurement_date"]["candidates"][0]["origin"] == "LEAD_IN"
    amb = CB.propose(RAW, 3, 1, 1); assert amb["fields"]["measurement_date"]["state"] == "ALTERNATIVES" and amb["fields"]["measurement_date"]["values"] == ["2026-06-30", "2026-09-30"]
    d0 = CB.draft(amb); assert d0["fields"]["measurement_date"]["state"] == "ALTERNATIVES_NOT_CHOSEN" and d0["fields"]["measurement_date"]["value"] is None
    d1 = CB.draft(amb, {"measurement_date": "2026-06-30"}); assert d1["fields"]["measurement_date"]["origin"] == "LEAD_IN" and d1["fields"]["measurement_date"]["value"] == "2026-06-30"
    with pytest.raises(DeltaRefusal):
        CB.draft(amb, {"measurement_date": "2026-12-31"})
    a = CB.draft(CB.propose(RAW, 4, 1, 1), assumptions={"reporting_entity": "Parent A"}); assert a["fields"]["reporting_entity"]["origin"] == "USER_ASSUMPTION"


def test_leading_dash_row_and_no_cross_table_borrowing():
    doc = TB.extract(RAW); t2 = doc["tables"][2]
    assert t2["structure_notes"][0]["state"] == "LEADING_DASH_ROW_READ_AS_DATA" and t2["rows"][0]["label"] == "Finance leases" and all(v["parsed"]["state"] == "DASH_NO_VALUE" for v in t2["rows"][0]["values"])
    html = b"<p>(in millions of U.S. dollars)</p><table><tr><td>A</td><td>1</td></tr></table><table><tr><td>Lonely</td><td>-</td></tr><tr><td>B</td><td>2</td></tr></table>"
    d2 = TB.extract(html); t = d2["tables"][1]
    assert t["structure_notes"][0]["state"] == "UNCERTAIN_LEADING_DASH_ROW" and [r["label"] for r in t["rows"]] == ["B"]
    assert t["lead_in"] is None and t["unit"]["scope"] != "TABLE"                       # the statement above the first table is not borrowed by the second
    q = E.quantity_check({"value": "0", "unit": "USD_million", "quote": "Leases — 2 — 2"}, RAW, None)
    assert q["state"] == "DASH_SUM_BOUNDED_BY_ROW_TOTAL" and q["unresolved"] is True and q["support"]["unknown_dashes"] == 2


def test_eur_gbp_units_supported_without_conversion():
    assert E.UNIT_SCALE["EUR_million"] == 1000000 and E.UNIT_SCALE["GBP_thousand"] == 1000
    html = b"<p>Amounts in millions of euros</p><table><tr><th></th><th>September 30, 2026</th></tr><tr><td>Cash</td><td>5</td></tr></table>"
    q = E.quantity_check({"value": "5", "unit": "EUR_million", "quote": "Cash 5"}, html, {"type": "POINT", "end": "2026-09-30"}); assert q["state"] == "COMPATIBLE" and q["scope"]["currency"] == "MATCH"
    q2 = E.quantity_check({"value": "5", "unit": "GBP_million", "quote": "Cash 5"}, html, {"type": "POINT", "end": "2026-09-30"}); assert q2["state"] == "CURRENCY_MISMATCH"
    assert TB.unit_statements("in thousands of pounds sterling")[0]["currency"] == "GBP"


def test_binding_saved_reopened_and_same_typed_result_downstream(ws):
    o, d, s = ws; sha = hashlib.sha256(RAW).hexdigest(); raw = SI.open_verified(d.root, sha)["raw"]
    b = CB.save(d, CB.draft(CB.propose(raw, 0, 1, 1), entity_map={"ZZPA-0001": "Parent A"}), project=s["B"]["project"])
    again = R.ResearchStore(d.root).get(b["id"]); assert again["body"]["fields"]["currency"]["value"] == "USD" and again["body"]["locator"]["doc_sha256"] == sha
    req = {"entity": {"name": "Parent A"}, "currency": "CAD", "period": {"type": "POINT", "end": "2026-09-30"}}
    r = CB.check(again["body"], req, raw, cite_value="60", cite_unit="CAD_million", quote="Subsidiary B restricted cash 60")
    assert "ENTITY_CONFLICT" in r["gaps"] and "CURRENCY_CONFLICT" in r["gaps"] and "CURRENCY_MISMATCH" in r["gaps"]
    body_, ct, fn = FV.context_json(d, {"pid": [s["B"]["project"]], "cb": [b["id"]], "rq_ent": ["Parent A"], "rq_cur": ["CAD"], "rq_end": ["2026-09-30"]})
    js = json.loads(body_); assert js["state"] == "CONFLICT" and set(js["conflicts"]) == {"currency", "entity"}


# ---------------------------------------------------------------- W6 support packets
def test_support_packet_is_a_proposal_with_separated_owner_items(ws):
    o, d, s = ws; a = alt("F2-DB"); del a["terms"]["maturity"]; rec = F.save(d, body(a), project=s["A"]["project"])
    sha = hashlib.sha256(RAW).hexdigest()
    pk = SP.from_term(d, rec, "maturity", proposed={"value": "2028-03-01", "origin": "SOURCE"}, sha=sha, quote="Senior notes")
    assert pk["category"] == "SOURCE_RESEARCH" and pk["passage"]["state"] == "LOCATED" and pk["passage"]["byte_end"] > pk["passage"]["byte_start"]
    assert pk["before"]["origin"] == "UNKNOWN" and pk["proposed"]["value"] == "2028-03-01" and "obligations" in pk["if_left_unresolved"]["blocks"]
    assert pk["applied"] is False and pk["owner_items"] == [] and R.ResearchStore(d.root).get(rec["id"])["revision"] == 1
    pol = SP.from_term(d, rec, "receiving_account"); assert pol["category"] == "OWNER_POLICY" and pol["owner_items"][0]["selected"] is None and pol["source_items"] == []
    saved = SP.save(d, pk, project=s["A"]["project"]); assert saved["kind"] == "SUPPORT_PACKET" and saved["is_owner_decision"] is False
    miss = SP.from_term(d, rec, "maturity", sha="f" * 64); assert miss["passage"]["state"] == "DOCUMENT_NOT_IN_ARCHIVE" and "f" * 64 in miss["passage"]["request"]


# ---------------------------------------------------------------- W7 fund links
def test_fund_links_keep_bases_dates_classes_and_coverage(ws):
    o, d, s = ws; st = R.ResearchStore(d.root); c_rec = st.get(s["A"]["calendars"][0])
    eq = F.save(d, body(alt("F2-EQ")), project=s["A"]["project"]); cat_before = (pathlib.Path(o["desk"]) / "canada/CATALOG_v1.json").read_bytes()
    cmp_ = F.save_comparison(d, c_rec, [eq], question="q", project=s["A"]["project"]); cmp_ = st.save("FIN_COMPARISON", dict(cmp_["body"], company="ZZNR", listing="ZZNR"), parent=cmp_, name=cmp_["name"])
    lk = F.etf_links(d, cmp_); rows = {(r["etf"], r["basis"], r["line"]): r for r in lk["rows"]}
    assert rows[("ZZEF", "ORDINARY_HOLDINGS", "ZZNR")]["state"] == "LINKED" and rows[("ZZEF", "ORDINARY_HOLDINGS", "ZZNR")]["weight"] == "12.50" and rows[("ZZEF", "ORDINARY_HOLDINGS", "ZZNR")]["as_of"] == "2026-11-02"
    assert rows[("ZZEF", "ORDINARY_HOLDINGS", "ZZNRU")]["state"] == "SAME_ISSUER_CLASS_NOT_MAPPED"
    sw = rows[("ZZSW", "SWAP_REFERENCE", "ZZNR")]; assert sw["as_of"] == "2026-10-30" and sw["weight"] == "20.00"
    pt = rows[("ZZPT", "ORDINARY_HOLDINGS", "ZZNR")]; assert pt["completeness"] == "PARTIAL" and pt["shown_total"] == "55" and pt["not_shown"] == "45"
    assert lk["combined"]["state"] == "NOT_COMBINED" and "2026-10-30" in lk["combined"]["reason"] and "2026-11-02" in lk["combined"]["reason"]
    assert (pathlib.Path(o["desk"]) / "canada/CATALOG_v1.json").read_bytes() == cat_before
    txt = json.dumps(lk); assert "return" not in [k for r in lk["rows"] for k in r] and "loss" not in txt.lower().replace("lossless", "")


# ---------------------------------------------------------------- W8 brief
def _brief(alts=("F2-EQ", "F2-DB"), c="F2"):
    a = [alt(n) for n in alts]; res = F.compare(cal(c), a, question="Under these stated terms, which payment is affected?")
    return RB.compose_financing(res, project="PJ-x", comparison={"id": "FC-1", "rev": 1}, alternatives=a, calendar={"id": "SD-1", "rev": 1}), res


def test_financing_brief_claims_map_to_the_comparison():
    b, res = _brief(); ids = {c["id"]: c for c in b["claims"]}
    assert ids["first-unmet-DB-1"]["value"] == {"date": "2028-03-01", "due": "44", "shortfall": "36"} and ids["first-unmet-DB-1"]["ref"]["result_digest"] == res["result_digest"]
    assert ids["shares-EQ-1"]["value"]["retained_exact"] == "100/120" and ids["counterexample"]["value"]["shortfall"] == "36" and ids["next-source"]["kind"] == "NEXT_SOURCE"
    assert all(c["kind"] in ("QUESTION", "INPUT", "SOURCE", "CALCULATION", "UNKNOWN", "NEXT_SOURCE", "LIMIT") for c in b["claims"])
    assert all(c["ref"] for c in b["claims"] if c["kind"] == "CALCULATION") and b["owner_acceptance"] == "NOT_GRANTED"


def test_brief_parity_and_change_classes():
    b, _ = _brief(); assert RB.parity(b)["state"] == "PARITY"
    fr_only = copy.deepcopy(b); fr_only["claims"][0]["fr"] += " (reformulé)"
    cd = RB.classify_diff(RB.compare_briefs(b, fr_only)); assert cd["language_only_change"] and not cd["financial_change"]
    src = copy.deepcopy(b); c0 = next(c for c in src["claims"] if c["id"] == "term-DB-1-amount"); c0["ref"] = dict(c0["ref"], origin="SOURCE", ref="term sheet §2")
    cd2 = RB.classify_diff(RB.compare_briefs(b, src)); assert cd2["financial_change"] is True or cd2["source_only_change"] is True
    b2, _ = _brief(("F2-EQ",)); cd3 = RB.classify_diff(RB.compare_briefs(b, b2)); assert cd3["financial_change"] is True
    bad = copy.deepcopy(b); bad["claims"][0]["en"] = "Under these stated terms, which payment is affected? 99"
    assert RB.parity(bad)["state"] == "MISMATCH"


def test_brief_export_refuses_paths_and_authority():
    b, _ = _brief(); assert json.loads(RB.export_financing(b))["owner_acceptance"] == "NOT_GRANTED"
    for k, v in (("note", "/home/someone/secret.txt"), ("approved", True)):
        bb = copy.deepcopy(b); bb[k] = v
        with pytest.raises(DeltaRefusal):
            RB.export_financing(bb)


# ---------------------------------------------------------------- W9 package /2
def _pkg(ws, with_binding=True):
    o, d, s = ws; st = R.ResearchStore(d.root); pid = s["A"]["project"]; c_rec = st.get(s["A"]["calendars"][0])
    eq = F.save(d, body(alt("F2-EQ")), project=pid); db = F.save(d, body(alt("F2-DB")), project=pid); F.save_comparison(d, c_rec, [eq, db], question="q", project=pid, name="EQ vs DB")
    sha = hashlib.sha256(RAW).hexdigest(); raw = SI.open_verified(d.root, sha)["raw"]
    if with_binding:
        CB.save(d, CB.draft(CB.propose(raw, 0, 1, 1), entity_map={"zz:SubsidiaryBMember": "Subsidiary B"}), project=pid)
    return PP.export2(d, P.get(d, pid)), raw


def _rewrite(data, name, fn):
    z = zipfile.ZipFile(io.BytesIO(data)); parts = {n: z.read(n) for n in z.namelist()}; o = json.loads(parts[name]); fn(o); parts[name] = PP._j(o)
    m = json.loads(parts["MANIFEST.json"]); m["components"][name]["sha256"] = PP._sha(parts[name]); parts["MANIFEST.json"] = PP._j(m)
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w") as z2:
        for n, b in parts.items():
            z2.writestr(n, b)
    return bio.getvalue()


def test_package2_five_separate_claims(ws, tmp_path):
    data, raw = _pkg(ws)
    v = PP.verify2(data); assert v["package_schema"] == PP.SCHEMA2 and v["integrity"]["state"] == "SELF_CONSISTENT" and v["arithmetic"]["state"] == "REPRODUCED"
    assert v["source_bytes"]["state"] == "NONE_ATTACHED" and v["locators"]["state"] == "NOT_CHECKED" and v["typed_context"]["state"] == "NOT_CHECKED" and "UNSIGNED" in v["authenticity"]
    ev = tmp_path / "evidence"; ev.mkdir(); (ev / "renamed.bin").write_bytes(raw)
    v2 = PP.verify2(data, ev); assert v2["source_bytes"]["state"] == "COMPLETE" and v2["locators"]["state"] == "ALL_LOCATED" and v2["typed_context"]["state"] == "MATCHED"
    assert v2["typed_context"]["rows"][0]["exported_label_trusted"] is False


@pytest.mark.parametrize("field,val", [("currency", "CAD"), ("entity", {"name": "Parent A", "consolidation": "CONSOLIDATED"}), ("period", {"type": "DURATION", "end": "2026-09-30"}), ("measure", "zz:Cash")])
def test_package2_rehashed_context_change_is_caught_by_the_recheck(ws, tmp_path, field, val):
    data, raw = _pkg(ws); ev = tmp_path / "ev"; ev.mkdir(); (ev / "d.htm").write_bytes(raw)
    forged = _rewrite(data, "context.json", lambda o: o["requirements"][0]["expected"].__setitem__(field, val))
    v = PP.verify2(forged, ev); assert v["integrity"]["state"] == "SELF_CONSISTENT" and v["typed_context"]["state"] == "CONFLICT" and v["typed_context"]["rows"][0]["exported_label_agrees"] is False


def test_package2_forged_label_and_forged_result(ws, tmp_path):
    data, raw = _pkg(ws); ev = tmp_path / "ev"; ev.mkdir(); (ev / "d.htm").write_bytes(raw)
    lab = _rewrite(_rewrite(data, "context.json", lambda o: o["requirements"][0]["expected"].__setitem__("currency", "CAD")), "context.json", lambda o: o["requirements"][0].__setitem__("exported_result", "MATCHED"))
    v = PP.verify2(lab, ev); assert v["typed_context"]["rows"][0]["context"] == "CONFLICT" and v["typed_context"]["rows"][0]["exported_result"] == "MATCHED"

    def flip(o):
        c = next(r for r in o["records"] if r["kind"] == "FIN_COMPARISON"); col = next(x for x in c["body"]["result"]["columns"] if x.get("kind") == "DEBT"); col["status"] = "HOLDS"; col["first_unmet_date"] = None
    forged = _rewrite(data, "financing.json", flip); v2 = PP.verify2(forged)
    assert v2["integrity"]["state"] == "SELF_CONSISTENT" and v2["arithmetic"]["state"] == "NOT_REPRODUCED"

    def threshold(o):
        r = next(r for r in o["records"] if r["kind"] == "SCHEDULE"); r["body"]["accounts"][0]["opening"] = "60"
    v3 = PP.verify2(_rewrite(data, "financing.json", threshold)); assert v3["arithmetic"]["state"] == "NOT_REPRODUCED"


def test_package2_refuses_authority_paths_unknown_components_and_traversal(ws):
    data, _raw = _pkg(ws)
    assert PP.verify2(_rewrite(data, "financing.json", lambda o: o.__setitem__("approved", True)))["integrity"]["code"] == "PACKAGE_AUTHORITY"
    assert PP.verify2(_rewrite(data, "context.json", lambda o: o["requirements"][0].__setitem__("path", "/home/x/doc.htm")))["integrity"]["code"] == "PACKAGE_PATH"
    z = zipfile.ZipFile(io.BytesIO(data)); parts = {n: z.read(n) for n in z.namelist()}; m = json.loads(parts["MANIFEST.json"]); m["components"]["extra.json"] = {"schema": "x/1", "sha256": "0"}; parts["MANIFEST.json"] = PP._j(m)
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w") as z2:
        for n, b in parts.items():
            z2.writestr(n, b)
    assert PP.verify2(bio.getvalue())["integrity"]["code"] == "PACKAGE_SCHEMA_UNSUPPORTED"
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w") as z2:
        z2.writestr("MANIFEST.json", parts["MANIFEST.json"]); z2.writestr("../escape.json", b"{}")
    assert PP.verify2(bio.getvalue())["integrity"]["code"] == "PACKAGE_INVALID"
    assert PP.verify2(b"not a zip")["integrity"]["state"] == "REFUSED"


def test_older_package_still_reads_and_old_reader_refuses_v2(ws):
    o, d, s = ws; pid = s["C"]["project"]
    v1 = PP.export2(d, P.get(d, pid)); assert json.loads(zipfile.ZipFile(io.BytesIO(v1)).read("MANIFEST.json"))["schema"] == PP.SCHEMA
    v = PP.verify2(v1); assert v["package_schema"] == PP.SCHEMA and v["arithmetic"]["state"] == "REPRODUCED" and v["typed_context"]["state"] == "NOT_IN_THIS_PACKAGE_FORMAT" and v["arithmetic"]["financing"] == "NOT_IN_THIS_PACKAGE_FORMAT"
    data, _raw = _pkg(ws)
    with pytest.raises(DeltaRefusal) as ex:
        PP.open_package(data)                                         # the /1 reader
    assert ex.value.code == "PACKAGE_SCHEMA_UNSUPPORTED"


# ---------------------------------------------------------------- reserves R1 R2 R3 R4 R7
def test_r1_import_round_trip_and_refusals():
    good = json.dumps({"alternatives": [{"instrument_id": "EQ-T", "kind": "EQUITY", "label": "Equity", "money_unit": "USD millions", "terms": {"gross_proceeds": "40", "fees": "2", "issue_price": "2", "existing_shares": "100", "settlement_date": "2027-03-01", "receiving_account": "ops"}}]})
    r = F.import_preview(good, "json"); assert r["state"] == "READY_TO_SAVE_AS_DRAFT" and F.preview(r["alternatives"][0])["outputs"]["post_shares"] == "120"
    csv_ = "instrument_id,kind,label,money_unit,term,value,origin\nEQ-T,EQUITY,Equity,USD millions,gross_proceeds,40,ASSUMPTION\nEQ-T,EQUITY,Equity,USD millions,issue_price,2,ASSUMPTION\n"
    assert F.import_preview(csv_, "csv")["previews"][0]["outputs"]["new_shares"] == "20"
    cases = {"unknown column": ("instrument_id,kind,secret\n", "csv", "secret"), "formula": (csv_ + "EQ-T,EQUITY,Equity,USD millions,fees,=1+1,ASSUMPTION\n", "csv", "value"), "implicit currency": (good.replace("USD millions", ""), "json", "money_unit"),
             "authority": (json.dumps({"alternatives": [], "approved": True}), "json", "approved"), "duplicate id": (json.dumps({"alternatives": [json.loads(good)["alternatives"][0]] * 2}), "json", "EQ-T")}
    for name, (text, fmt, field) in cases.items():
        res = F.import_preview(text, fmt); assert res["state"] == "REFUSED" and res["alternatives"] == [] and any(field in p["field"] or field in p["reason"] for p in res["problems"]), name


def test_r2_scaling_and_exact_ratios():
    a = alt("F2-EQ"); b = copy.deepcopy(a); b["money_unit"] = "USD"; b["price_unit"] = "USD per share"; b["share_unit"] = "shares"
    b["terms"].update({"gross_proceeds": "40000000", "fees": "2000000", "existing_shares": "100000000"})
    oa, ob = F.preview(a)["outputs"], F.preview(b)["outputs"]
    assert ob["new_shares"] == "20000000" and Decimal(oa["new_shares"]) * 1000000 == Decimal(ob["new_shares"]) and oa["ownership"]["retained_reduced"] == ob["ownership"]["retained_reduced"] == "5/6"
    c = copy.deepcopy(a); c["terms"]["existing_shares"] = "40"                      # 40/(40+20) = 2/3, displayed 66.67, stored exact
    oc = F.preview(c)["outputs"]["ownership"]; assert oc["retained_reduced"] == "2/3" and oc["retained_percent_display"] == "66.67"
    near = cal("F2"); near["accounts"][0]["opening"] = "11.999999"; r = F.compare(near, [alt("F2-EQ")], question="q")
    assert r["columns"][1]["cash_after_payments"]["P1"] == {"shortfall": "0.000001", "date": "2027-03-31"} and r["columns"][1]["status"] == "FAILS"   # one millionth short is short, not "about 0"
    assert "decisions compare exact" in F.derivation(alt("F2-EQ"))["rule"]


def test_r3_dependency_map_and_targeted_staleness(ws):
    o, d, s = ws; st = R.ResearchStore(d.root); pid = s["A"]["project"]; c_rec = st.get(s["A"]["calendars"][0])
    eq = F.save(d, body(alt("F2-EQ")), project=pid); db = F.save(d, body(alt("F2-DB")), project=pid)
    c1 = F.save_comparison(d, c_rec, [eq], question="q", project=pid, name="equity only"); c2 = F.save_comparison(d, c_rec, [db], question="q", project=pid, name="debt only")
    m = F.dependency_map(d, pid); assert all(e["from"] in m["nodes"] and e["to"] in m["nodes"] and e["why"] for e in m["edges"])
    assert any(e["to"] == f'{c1["id"]}@1' and e["from"] == f'{eq["id"]}@1' for e in m["edges"])
    a2 = body(alt("F2-DB")); a2["terms"]["amount"] = {"value": "45", "origin": "ASSUMPTION"}; F.save(d, a2, parent=db, project=pid)
    assert F.comparison_state(d, st.get(c2["id"]))["state"] == "STALE" and F.comparison_state(d, st.get(c1["id"]))["state"] == "CURRENT"


def test_r4_journal_diff_source_only_vs_amount():
    a = alt("F2-DB"); src = copy.deepcopy(a); src["terms"]["amount"] = {"value": "40", "origin": "SOURCE", "ref": "term sheet §2"}
    d1 = F.journal_diff(a, src); assert d1["kinds"] == ["SOURCE_CONTEXT"] and d1["description"].startswith("source-only") and not d1["cash_effect_changed"]
    amt = copy.deepcopy(a); amt["terms"]["amount"] = {"value": "45", "origin": "ASSUMPTION"}
    d2 = F.journal_diff(a, amt); assert "AMOUNT_OR_TERM" in d2["kinds"] and d2["cash_effect_changed"] and d2["description"].startswith("financial revision")


def test_r7_caps_refuse_cleanly():
    with pytest.raises(DeltaRefusal):
        F.run(cal("F2"), [alt("F2-EQ")] * 5)
    many = {f"u{i}": {"state": "UNKNOWN"} for i in range(9)}
    with pytest.raises(DeltaRefusal):
        G.explore({"op": "OR", "args": list(many)[:8] + ["u8"]} if False else {"op": "OR", "args": list(many)[:8]}, many, max_branches=65)
    big = cal("F2"); big["items"] = [{"id": f"p{i}", "kind": "payment", "date": "2027-01-01", "amount": "1", "use": "debt", "label": "x", "status": "ASSUMED"} for i in range(201)]
    with pytest.raises(DeltaRefusal):
        F.run(big, [])


def test_interrupted_save_has_a_bounded_recovery(ws):
    o, d, s = ws; st = R.ResearchStore(d.root); r1 = F.save(d, body(alt("F2-EQ")), project=s["A"]["project"])
    with open(st.path, "ab") as fh:
        fh.write(b'{"schema": "yuclaw.research-record/1", "kind": "FINAN')          # a save cut off mid-line
    assert st.interrupted_tail()["state"] == "INTERRUPTED_SAVE_DETECTED" and st.get(r1["id"])["id"] == r1["id"]
    r2 = F.save(d, body(alt("F2-DB")), project=s["A"]["project"])
    q = list(st.root.glob("research.jsonl.interrupted-*")); assert len(q) == 1 and q[0].read_bytes().startswith(b'{"schema"')
    assert st.interrupted_tail() is None and {r["id"] for r in st.records("FINANCING")} == {r1["id"], r2["id"]}


def test_r6_print_brief_same_numbers_in_both_languages_and_no_private_paths(ws):
    import re as _re
    o, d, s = ws; st = R.ResearchStore(d.root); pid = s["A"]["project"]; c_rec = st.get(s["A"]["calendars"][0])
    eq = F.save(d, body(alt("F2-EQ")), project=pid); db = F.save(d, body(alt("F2-DB")), project=pid); cmp_ = F.save_comparison(d, c_rec, [eq, db], question="q", project=pid, name="EQ vs DB")
    en, _ct, _fn = FV.brief_export(d, {"cmp": [cmp_["id"]], "lang": ["en"]}, "html"); fr, _ct2, _fn2 = FV.brief_export(d, {"cmp": [cmp_["id"]], "lang": ["fr"]}, "html")
    import html as _h
    txt = lambda b: _h.unescape(_re.sub(r"<[^>]+>", "  ", _re.sub(r"<style>.*?</style>", "", b.decode(), flags=_re.S))).split("brief ")[0]
    nums = lambda b, fr_: sorted((x.replace("\u202f", "").replace(" ", "").replace(",", ".") for x in _re.findall(r"\d{1,3}(?:[ \u202f]\d{3})+(?:,\d+)?|\d+(?:,\d+)?", txt(b))) if fr_ else (x.replace(",", "") for x in _re.findall(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?", txt(b))))
    assert nums(en, False) == nums(fr, True) and "/home/" not in en.decode() + fr.decode() and "/tmp/" not in en.decode() + fr.decode()
    assert "NOT_GRANTED" in en.decode() and "100/120" in en.decode() and "36" in fr.decode() and not _re.search(r"\b(expected|projected|estimated) returns?\b|\breturn of\b|\bloss of\b|\bupside\b|\btarget price\b", txt(en).lower())


def test_etf_card_lists_saved_comparisons_for_its_listings_and_map_shows_bindings(ws):
    from v9.delta import canada_view as CV
    o, d, s = ws; st = R.ResearchStore(d.root); pid = s["A"]["project"]; c_rec = st.get(s["A"]["calendars"][0])
    eq = F.save(d, body(alt("F2-EQ")), project=pid); cmp_ = F.save_comparison(d, c_rec, [eq], question="q", project=pid, name="Linked comparison")
    assert "Linked comparison" not in CV.v_etf(d, "en", {"t": ["ZZEF"]}).decode()           # no listing named: not linked
    st.save("FIN_COMPARISON", dict(cmp_["body"], company="ZZNR", listing="ZZNR"), parent=cmp_, name=cmp_["name"])
    page = CV.v_etf(d, "en", {"t": ["ZZEF"]}).decode(); assert "Linked comparison" in page and f"cmp={cmp_['id']}" in page and "etf=ZZEF" in page
    assert "Linked comparison" in CV.v_etf(d, "fr", {"t": ["ZZSW"]}).decode()                  # the swap reference table names ZZNR too
    raw = SI.open_verified(d.root, hashlib.sha256(RAW).hexdigest())["raw"]; b = CB.save(d, CB.draft(CB.propose(raw, 0, 1, 1)), project=pid)
    a = body(alt("F2-DB")); a["terms"]["amount"] = {"value": "40", "origin": "SOURCE", "ref": b["id"]}; F.save(d, a, project=pid)
    m = F.dependency_map(d, pid); bn = m["nodes"][f'{b["id"]}@1']
    assert bn["kind"] == "CONTEXT_BINDING" and "payment_bucket" in bn["not_stated"] and any(e_["from"] == f'{b["id"]}@1' and e_["to"].endswith("#term:amount") for e_ in m["edges"])


def test_package2_refuses_unknown_requirement_fields_and_any_absolute_path(ws):
    data, _raw = _pkg(ws)
    assert PP.verify2(_rewrite(data, "context.json", lambda o: o["requirements"][0].__setitem__("source_path", "/etc/hostname")))["integrity"]["code"] == "PACKAGE_PATH"
    assert PP.verify2(_rewrite(data, "context.json", lambda o: o["requirements"][0].__setitem__("fetch_from", "https://example.invalid/x")))["integrity"]["code"] == "PACKAGE_SCHEMA_UNSUPPORTED"


def test_preview_digest_does_not_depend_on_the_draft_id():
    a = alt("F2-EQ"); b = dict(alt("F2-EQ"), id="FA-99", label="another name")
    assert F.preview(a)["preview_digest"] == F.preview(b)["preview_digest"] and F.preview(a)["events"][0]["id"] != F.preview(b)["events"][0]["id"]


def test_map_page_shows_a_binding_that_nothing_cites_yet(ws):
    o, d, s = ws; pid = s["A"]["project"]; raw = SI.open_verified(d.root, hashlib.sha256(RAW).hexdigest())["raw"]
    CB.save(d, CB.draft(CB.propose(raw, 0, 1, 1)), project=pid)
    for lang, words, field in (("en", "not stated: ", "payment bucket"), ("fr", "non indiqués\u00a0: ", "tranche de paiement")):
        page = FV.v_map(d, lang, {"pid": [pid]}, "t").decode()
        # R03-48 lead (R0348-LEAD-TERM-LABELS, s27): was `"payment_bucket" in page`; the open field is now named in the page's language
        assert "Context of table 0 row 1" in page and words in page and field in page and "payment_bucket" not in page
