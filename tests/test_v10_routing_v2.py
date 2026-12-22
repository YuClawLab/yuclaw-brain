"""R03-10 T1: the CNQ-style routing rules (/2) on an ISOLATED synthetic desk. R03-44 (worker ym, order §24): the old version copied
the real desk and ledger and built its variants from the real archived CNQ Q3 statements; it now runs on the FICTIONAL practice
workspace of tests/ym_fx_g5.py (ZZNR-W1 / ZZNR-W2 play CNQ-T1 / CNQ-T2, sharing one case whose opening balance 80 mirrors the
archived fictional Q3 report; ZZCP-T1 plays the independent AEM-T1 control). The changed-input events are FICTIONAL same-URL
variants of the archived fictional documents, stored in a fixture evidence root of the copy; the archived snapshots are never
modified. Hand arithmetic: run/v10/evidence_r0344_*/ym/expected/G5_EXPECTED.md."""
import copy
import hashlib
import json
import shutil

import pytest

from v9.delta import changes as C, desk as K, package as PK, review_view as RV, thesis as T, watch_adapter as WA, workbook_view as WV
from v9.delta.contracts import DeltaRefusal

try:
    import ym_fx_g5 as YF
except ImportError:                                                     # imported as tests.<module> with only the repo root on sys.path
    from tests import ym_fx_g5 as YF

FS_URL = YF.FS_URL
DIV_URL = YF.DIV_URL
T1, T2 = YF.TIDS
CONTROL = YF.CONTROL


@pytest.fixture
def iso(tmp_path):
    root = YF.watch_root(tmp_path)
    with YF.review_patch(T2):                                           # review records exist for the listed review theses only
        yield root


def _variant(iso, name, url, fn, retrieved=YF.VARIANT_RETRIEVED, avail=YF.VARIANT_AVAILABLE):
    return YF.variant(iso, name, fn, url=url, retrieved=retrieved, avail=avail)


def _deliver(iso, fid, url, **kw):
    return YF.deliver(iso, fid, url, **kw)


def _orig_shas(iso):
    return YF.archived_shas(iso)


_cash = YF.cash


def test_t1a_real_rules_v2_contract_and_deterministic_spec_path(iso):
    """The /2 contract of the desk's rules (statements: POINT_IN_TIME opening + spec_path; dividend: ABSTAIN_DERIVED; MD&A: DRAFT only),
    the exact SOURCE mirror of each bound thesis, the kept /1 file and the whole-file refusal of an incomplete /2 file."""
    rs = {r["rule_id"]: r for r in WA.rules(iso / "desk")}
    fs = rs["ZZNR-Q3-2026-FS"]["fields"][0]; dv = rs["ZZNR-2026-11-DIVIDEND"]["fields"][0]
    assert rs["ZZNR-Q3-2026-FS"]["version"] == 2 and fs["spec_path"] == "opening_usable_cash" and fs["measure"] == "POINT_IN_TIME" and fs["observation"] == "2026-09-30"
    assert dv["recompute"] == "ABSTAIN_DERIVED" and dv["derived_dependents"] == ["distributions"]
    assert all(f_["recompute"] == "DRAFT" and "spec_path" not in f_ for f_ in rs["ZZNR-Q3-2026-MDA"]["fields"])
    st = T.ThesisStore(iso / "desk/theses")
    assert rs["ZZNR-Q3-2026-FS"]["thesis_ids"] == [T1, T2]
    for tid in rs["ZZNR-Q3-2026-FS"]["thesis_ids"]:                         # the binding is exact: one SOURCE mirror, same URL, same date
        s = st.get(tid)["spec"]; c = st.case(s["case"]["digest"])
        mir = [o for o in s["origins"] if o.get("origin") == "SOURCE" and str(T._get(s["base"], o["path"])) == str(c["accounts"][0]["opening"]["value"])]
        assert [(o["path"], o["ref"], o["as_of"]) for o in mir] == [("opening_usable_cash", FS_URL, "2026-09-30")]
    hist = iso / "desk/changes/source_rules.v1.3rules.json"
    assert hashlib.sha256(hist.read_bytes()).hexdigest() == hashlib.sha256(YF.V1_RULES_BYTES).hexdigest()   # the /1 file in use before the migration, kept
    bad = json.loads((iso / "desk/changes/source_rules.json").read_text()); del bad["rules"][0]["fields"][0]["observation"]
    with pytest.raises(DeltaRefusal, match="incomplete /2 routing rules"):
        WA.validate_rules(bad)                                                            # an incomplete /2 file is refused as a whole


def _views(iso, tid):
    d = K.Desk(iso / "desk"); st = T.ThesisStore(iso / "desk/theses"); rec = st.get(tid)
    cards = [r_["card"] for r_ in C.ChangeStore(iso / "desk/changes").records() if r_["card"]["thesis_id"] == tid]
    items = [i for i in RV.build(d)["items"] if i.get("thesis_id") == tid]
    return d, st, rec, cards, items


def test_t1b_one_coherent_draft_across_views_and_an_unchanged_control(iso):
    """Fictional same-URL statements variant: cash 80 → 60. Both bound theses get one new draft version (W1 2027 = 10, W2 2027 = 0);
    the case, the card, the review records, the workbook proposal and the package all name the same draft; the control is unchanged."""
    ctl0 = T.ThesisStore(iso / "desk/theses").get(CONTROL); ctl_case0 = T.ThesisStore(iso / "desk/theses").case(ctl0["spec"]["case"]["digest"])
    ctl_res0 = T.evaluate(ctl0["spec"], ctl_case0, T.engine_assumptions(ctl0["spec"]))["result_digest"]
    tpl, _ct, _fn = WV.template_file(K.Desk(iso / "desk"), "en", "ZZNR", {"tid": [T2], "v": ["1"]})
    (iso / "desk/workbooks/inbox/ZZNR_W2_v1_basis_FICTIONAL_copy.xlsx").write_bytes(tpl)
    sha = _variant(iso, "fs_cash_60", FS_URL, _cash)
    f, _ = _deliver(iso, "fict-fs-cash", FS_URL)
    assert f["state"] == "COMPUTED_DRAFT", f
    for tid, old_v in ((T1, 1), (T2, 1)):
        d, st, rec, cards, items = _views(iso, tid); case = st.case(rec["spec"]["case"]["digest"])
        assert rec["version"] == old_v + 1 and rec["spec"]["base"]["opening_usable_cash"] == "60" and case["accounts"][0]["opening"]["value"] == "60"
        src = case["sources"][-1]; assert src["sha256"] == sha and src["supersedes_sha256"] == _orig_shas(iso) and src["rule"] == "ZZNR-Q3-2026-FS@2"
        ev = T.evaluate(rec["spec"], case, T.engine_assumptions(rec["spec"]))
        assert cards[-1]["new"]["spec_digest"] == rec["spec"]["spec_digest"] and cards[-1]["new"]["result_digest"] == C.result_digest(__import__("v9.delta.stress", fromlist=["x"]).summary(rec["spec"], case, ev, T.engine_assumptions(rec["spec"])))
        assert "accounts.0.opening.value" in json.dumps(cards[-1]["case_input_changes"]) and "60" in json.dumps(cards[-1]["case_input_changes"])
        assert [p_["margin"] for p_ in ev["periods"]] == (["10", "80"] if tid == T1 else ["0", "60"])           # hand arithmetic (G5_EXPECTED.md)
        old = st.get(tid, old_v); assert old["spec"]["base"]["opening_usable_cash"] == "80"                 # the accepted earlier version is untouched
        if tid == T2:
            assert items and all(i["spec_digest"] == rec["spec"]["spec_digest"] and i["thesis_version"] == rec["version"] for i in items)
            data, wbv, p, *_ = WV.build(d, "ZZNR", tid, "ZZNR_W2_v1_basis_FICTIONAL_copy.xlsx")
            assert p["thesis"]["new_spec"] == rec["spec"]["spec_digest"] and [(c_["name"], c_["old"], c_["new"]) for c_ in p["changes"]] == [("OPENING", "80", "60")]
            pkg = PK.from_desk(d, tid); man, parts = PK.open_package(pkg); v = PK.verify(pkg)
            assert man["thesis_version"] == rec["version"] and parts["change.json"]["new_spec"]["spec_digest"] == rec["spec"]["spec_digest"] and v["result"] == "REPRODUCED"
            assert parts["proposal.json"]["proposal"]["thesis"]["new_spec"] == rec["spec"]["spec_digest"]
    ctl = T.ThesisStore(iso / "desk/theses").get(CONTROL)
    assert ctl["spec_digest"] == ctl0["spec_digest"] and T.evaluate(ctl["spec"], ctl_case0, T.engine_assumptions(ctl["spec"]))["result_digest"] == ctl_res0     # independent control unchanged
    aff = [c_ for c_ in C.ChangeStore(iso / "desk/changes").records()[-2:]]
    assert {c_["card"]["thesis_id"] for c_ in aff} == {T1, T2}


def test_t1c_duplicate_wrong_unit_wrong_period_conflict_derived_and_failure(iso):
    st = T.ThesisStore(iso / "desk/theses"); v0 = {t: st.get(t)["version"] for t in (T1, T2)}
    f, _ = _deliver(iso, "dup-archived", FS_URL)                                # the archived bytes again (cash 80 = the case's 80)
    assert f["state"] in ("LINKED", "NO_FINANCIAL_CHANGE") and {t: st.get(t)["version"] for t in v0} == v0
    rules = json.loads((iso / "desk/changes/source_rules.json").read_text())
    def with_field(**kw):
        r2 = copy.deepcopy(rules); r2["rules"][0]["rule_id"] = "ZZNR-Q3-2026-FS-VARIANT-" + "-".join(sorted(kw)); r2["rules"][0]["fields"][0].update(kw)
        (iso / "desk/changes/source_rules.json").write_text(json.dumps(r2))
    _variant(iso, "fs_cash_60", FS_URL, _cash)
    with_field(unit="CAD thousands")
    f, _ = _deliver(iso, "wrong-unit", FS_URL); assert f["state"] == "NEEDS_INTERPRETATION" and "declare the scale" in f["reason"]
    with_field(observation="2026-06-30")
    f, _ = _deliver(iso, "wrong-period", FS_URL); assert f["state"] == "NEEDS_INTERPRETATION" and "different period is not a correction" in f["reason"]
    assert {t: st.get(t)["version"] for t in v0} == v0
    (iso / "desk/changes/source_rules.json").write_text(json.dumps(rules))
    shutil.rmtree(iso / "fixture_sources/fs_cash_60")
    _variant(iso, "fs_conflict", FS_URL, lambda b: _cash(b).replace(b"</html>", b"<p>Cash and cash equivalents 99</p></html>"), retrieved="2026-11-22T12:30:00Z")
    f, _ = _deliver(iso, "conflict", FS_URL); assert f["state"] == "NEEDS_INTERPRETATION" and "several values" in f["reason"] and "60, 99" in f["reason"] and {t: st.get(t)["version"] for t in v0} == v0
    shutil.rmtree(iso / "fixture_sources/fs_conflict")
    _variant(iso, "div_065", DIV_URL, lambda b: b.replace(b"C$0.625", b"C$0.650"))
    f, _ = _deliver(iso, "dividend-change", DIV_URL)
    assert f["state"] == "NEEDS_INTERPRETATION" and "distributions" in f["reason"] and "DERIVED" in f["reason"] and {t: st.get(t)["version"] for t in v0} == v0
    shutil.rmtree(iso / "fixture_sources/div_065")
    _variant(iso, "fs_cash_60b", FS_URL, _cash, retrieved="2026-11-22T13:00:00Z")
    _f, out = _deliver(iso, "fail-mid", FS_URL, fail_after="case_saved")
    assert out["counts"].get("reports_failed") == 1 and {t: st.get(t)["version"] for t in v0} == v0           # nothing half-published: theses still at their versions
    for t in v0:                                                                   # every view still shows one coherent (old) result
        rec = st.get(t); c = st.case(rec["spec"]["case"]["digest"]); assert rec["spec"]["base"]["opening_usable_cash"] == str(c["accounts"][0]["opening"]["value"]) == "80"
    WA.import_reports(iso / "desk")                                               # explicit retry
    assert {t: st.get(t)["version"] for t in v0} == {t: v + 1 for t, v in v0.items()}
    assert all(st.get(t)["spec"]["base"]["opening_usable_cash"] == "60" for t in v0) and len([r for r in C.ChangeStore(iso / "desk/changes").records() if r["card"]["thesis_id"] in v0]) >= 2
