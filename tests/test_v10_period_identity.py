"""R03-8 P1/P2: the template mapping is bound to actual intervals (start/end), point-in-time vs flow, unit/currency, entity
and scenario — checked at validation, proposal, apply and package replay. Isolated fictional fixtures (P1); P2 runs on
synthetic stand-ins for the CNQ/AEM records (R03-44 ym: tests/ym_fx_g2.py); one real-record property stays behind YUCLAW_TESTS_PRIVATE_DATA=1."""
import copy
import hashlib
import io
import json
import pathlib
import zipfile
from decimal import Decimal as D

import pytest

from v9.delta import thesis as T
from v9.delta import workspace as w
from v9.delta import xlupdate as X
from v9.delta.contracts import DeltaRefusal

LABEL = "FICTIONAL PERIOD-IDENTITY FIXTURE — not a company"


def fixture(capex_y2="80", *, keys=("Y1", "Y2"), opening_date="2026-06-30", period_extra=None, unit="USD millions; million shares", currency="USD", spec_unit="USD millions"):
    labels = {k: {"en": f"Year {k[1:]}", "fr": f"Année {k[1:]}"} for k in keys}       # the SAME labels in every variant
    periods = [{"key": k, "from": k, "label": labels[k]} | ((period_extra or {}).get(k) or {}) for k in keys]
    case = {"schema": w.CASE_SCHEMA, "entity": "FICT", "label": LABEL, "as_of": "fixture", "unit": unit, "version": 1, "currency": {"reporting": currency},
            "periods": periods, "window_years": list(keys), "window_choices": list(keys),
            "shares": {"observations": [], "baseline": {"value": "10", "what": "fictional"}},
            "obligations": [{"key": "debt", "kind": "scheduled", "label": {"en": "debt", "fr": "dette"}, "opening_principal": "100", "schedule": {keys[0]: "0", keys[1]: "100"}, "basis": "fixture", "evidence": []}],
            "interest": {"by_period": {k: {"reference": "5"} for k in keys}, "basis": "fixture"}, "cash": {"reported": []},
            "accounts": [{"key": "operations", "kind": "unrestricted", "label": {"en": "cash", "fr": "trésorerie"}, "uses": {"en": "any", "fr": "tout"}, "opening": {"value": "0", "date": opening_date}}],
            "long_obligations": [], "limitations": [{"en": LABEL, "fr": LABEL}]}
    base = {"opening_usable_cash": "100", "operating_cash": {keys[0]: "50", keys[1]: "60"}, "capex": {keys[0]: "40", keys[1]: capex_y2}, "distributions": {keys[0]: "10", keys[1]: "10"}}
    spec = {"schema": T.SPEC_SCHEMA, "template": "funds_cover", "entity": "FICT", "currency": currency, "unit": spec_unit, "case": {"entity": "FICT", "version": 1, "digest": w.digest(case)},
            "from": keys[0], "through": keys[1], "operator": ">=", "threshold": "0", "financing_policy": "NO_NEW_FINANCING_INFLOWS", "base": base, "version": 1, "status": "DRAFT",
            "origins": [{"path": p, "origin": "ASSUMPTION", "note": LABEL} for p in base], "domain": {"axes": [], "max_evaluations": 10}, "alternatives": []}
    spec["spec_digest"] = T.spec_digest(spec)
    return spec, case


def book(spec, case):
    f = X.flows(spec, case); return X.make_template(spec, case, f["values"], f["periods"], title=LABEL)


def _propose(wbv, old, new, sources=None):
    return X.propose(wbv, thesis_id="FICT-P", old=old, new=new, reason={"en": "fictional filing", "fr": "dépôt fictif"}, sources=sources if sources is not None else [{"source_id": "fixture:filing", "slots": ["CAPEX"]}])


def _store(tmp_path):
    d = tmp_path / "appr"; d.mkdir(); (d / "FIXTURE.txt").write_text("fictional approvals only\n"); return X.ApprovalStore(d)


def test_identity_is_derived_and_declared_in_the_workbook():
    s, c = fixture(); data = book(s, c); v = X.validate(data, s, c)
    pi = v["period_identity"]
    assert v["period_identity_declared"] is True and pi["opening"] == {"measure": "POINT_IN_TIME", "date": "2026-06-30"}
    assert [(r["key"], r["start"], r["end"], r["months"], r["measure"]) for r in pi["periods"]] == [("Y1", "2026-07-01", "2027-06-30", 12, "DURATION"), ("Y2", "2027-07-01", "2028-06-30", 12, "DURATION")]
    from openpyxl import load_workbook
    ws = load_workbook(io.BytesIO(data))["Inputs"]; assert (ws["B16"].value, ws["C17"].value, ws["B18"].value, ws["B19"].value) == ("2026-07-01", "2028-06-30", "DURATION", "2026-06-30")
    # calendar keys
    s2, c2 = fixture(keys=("2026Q4", "2027"), opening_date="2026-09-30")
    i2 = X.period_identity(s2, c2, ["2026Q4", "2027"]); assert [(r["start"], r["end"], r["months"]) for r in i2["periods"]] == [("2026-10-01", "2026-12-31", 3), ("2027-01-01", "2027-12-31", 12)] and not i2["problems"]


def test_valid_unchanged_interval_update_still_proposes_and_applies(tmp_path):
    s, c = fixture(); data = book(s, c); orig = hashlib.sha256(data).hexdigest()
    s2, c2 = fixture("20"); p = _propose(X.validate(data, s, c), (s, c), (s2, c2))
    assert [(ch["name"], ch["old"], ch["new"]) for ch in p["changes"]] == [("IN_CAPEX_Y2", "80", "20")] and p["period_identity_source"] == "WORKBOOK_DECLARATION_AND_CASE"
    st = _store(tmp_path); st.record(p, approval_id="FA1", approver_label="FICTIONAL approver (fixture)", fictional=True)
    r = X.apply(data, "book.xlsx", p, st, tmp_path / "out", spec=s, case=c, current_case_digest=w.digest(c2))
    copy_v = X.validate(open(r["copy"], "rb").read(), s, c); assert copy_v["inputs"]["IN_CAPEX_Y2"] == "20" and copy_v["period_identity"] == p["period_identity"]
    assert hashlib.sha256(data).hexdigest() == orig


@pytest.mark.parametrize("variant,code", [
    ("same_labels_later_dates", "PERIOD_BASIS_CHANGED"),       # Jul–Jun workbook, Oct–Sep values, identical "Year 1" labels
    ("declared_end_disagrees", "PERIOD_IDENTITY_INCONSISTENT"),  # a date string alone is not accepted
    ("point_in_time_column", "PERIOD_IDENTITY_INCONSISTENT"),  # a balance date is not a flow interval
    ("other_currency", "PERIOD_IDENTITY_INCONSISTENT"),
    ("other_scale", "PERIOD_IDENTITY_INCONSISTENT"),
])
def test_misleading_updates_are_refused_and_the_workbook_is_untouched(variant, code):
    s, c = fixture(); data = book(s, c); orig = bytes(data); wbv = X.validate(data, s, c)
    kw = {"same_labels_later_dates": dict(opening_date="2026-09-30"),
          "declared_end_disagrees": dict(period_extra={"Y1": {"end": "2027-03-31"}}),
          "point_in_time_column": dict(period_extra={"Y2": {"measure": "POINT_IN_TIME"}}),
          "other_currency": dict(currency="CAD"),
          "other_scale": dict(unit="USD thousands; million shares")}[variant]
    s2, c2 = fixture("20", **kw)
    with pytest.raises(DeltaRefusal, match=code):
        _propose(wbv, (s, c), (s2, c2))
    assert data == orig


def test_annual_workbook_refuses_an_interim_column_under_the_same_key_and_label():
    yr = {"F1": {"start": "2026-07-01", "end": "2027-06-30"}, "F2": {"start": "2027-07-01", "end": "2028-06-30"}}
    nine = {"F1": {"start": "2026-07-01", "end": "2027-03-31"}, "F2": {"start": "2027-04-01", "end": "2028-06-30"}}
    s, c = fixture(keys=("F1", "F2"), period_extra=yr); data = book(s, c); orig = bytes(data); wbv = X.validate(data, s, c)
    assert [r["months"] for r in wbv["period_identity"]["periods"]] == [12, 12]
    s2, c2 = fixture("20", keys=("F1", "F2"), period_extra=nine)
    assert [r["months"] for r in X.period_identity(s2, c2, ["F1", "F2"])["periods"]] == [9, 15]
    with pytest.raises(DeltaRefusal, match="PERIOD_BASIS_CHANGED") as e:
        _propose(wbv, (s, c), (s2, c2))
    assert "F1 end: 2027-06-30 → 2027-03-31" in str(e.value) and data == orig
    s3, c3 = fixture("20", keys=("F1", "F2"), period_extra=yr); assert _propose(wbv, (s, c), (s3, c3))["changes"]     # same explicit intervals: allowed


def test_interim_column_has_its_own_identity():
    s, c = fixture(period_extra={"Y1": {"start": "2026-10-01", "end": "2027-06-30"}}, opening_date="2026-09-30")
    i = X.period_identity(s, c, ["Y1"])
    assert i["periods"][0]["start"] == "2026-10-01" and "PERIOD_END_INCONSISTENT" in " ".join(i["problems"])   # Y-key = 12 months; declared 9 → problem, never silently rebased


def test_source_context_must_fit_the_target_cell():
    s, c = fixture(); data = book(s, c); wbv = X.validate(data, s, c); s2, c2 = fixture("20")
    with pytest.raises(DeltaRefusal, match="SOURCE_CONTEXT_MISMATCH"):          # a period-end balance offered for a capex flow
        _propose(wbv, (s, c), (s2, c2), [{"source_id": "fixture:balance", "slots": ["CAPEX"], "context": {"measure": "POINT_IN_TIME"}}])
    with pytest.raises(DeltaRefusal, match="SOURCE_CONTEXT_MISMATCH"):          # nine months of spending for a twelve-month column
        _propose(wbv, (s, c), (s2, c2), [{"source_id": "fixture:9m", "slots": ["CAPEX"], "context": {"measure": "DURATION", "period": {"start": "2027-07-01", "end": "2028-03-31"}}}])
    with pytest.raises(DeltaRefusal, match="SOURCE_CONTEXT_MISMATCH"):
        _propose(wbv, (s, c), (s2, c2), [{"source_id": "fixture:k", "slots": ["CAPEX"], "context": {"unit": "USD thousands"}}])
    p = _propose(wbv, (s, c), (s2, c2), [{"source_id": "fixture:fy", "slots": ["CAPEX"], "context": {"measure": "DURATION", "period": {"start": "2027-07-01", "end": "2028-06-30"}, "unit": "USD_million"}}])
    assert p["changes"][0]["name"] == "IN_CAPEX_Y2"


def test_workbook_declaration_is_checked_at_validation():
    s, c = fixture(); data = book(s, c); s2, c2 = fixture(opening_date="2026-09-30")
    with pytest.raises(DeltaRefusal, match="PERIOD_IDENTITY_MISMATCH"):          # the Jul–Jun workbook validated as if it were the Oct–Sep case
        X.validate(data, s2, c2)
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(data)); wb["Inputs"]["B16"] = "2026-10-01"; b = io.BytesIO(); wb.save(b)
    with pytest.raises(DeltaRefusal, match="PERIOD_ROWS_EDITED"):
        X.validate(b.getvalue(), s, c)


def test_apply_rechecks_the_identity_bound_in_the_proposal(tmp_path):
    s, c = fixture(); data = book(s, c); s2, c2 = fixture("20"); p = _propose(X.validate(data, s, c), (s, c), (s2, c2))
    bad = copy.deepcopy(p); bad["period_identity"]["periods"][0]["start"] = "2026-10-01"
    bad["proposal_digest"] = X.digest({k: v for k, v in bad.items() if k not in ("proposal_digest", "status", "created_at", "note")})
    st = _store(tmp_path); st.record(bad, approval_id="FA2", approver_label="FICTIONAL approver (fixture)", fictional=True)
    with pytest.raises(DeltaRefusal, match="PERIOD_BASIS_CHANGED"):
        X.apply(data, "book.xlsx", bad, st, tmp_path / "out", spec=s, case=c, current_case_digest=w.digest(c2))
    assert not (tmp_path / "out").exists() or not any((tmp_path / "out").iterdir())


def test_legacy_workbook_without_declaration_falls_back_to_the_case_and_says_so():
    s, c = fixture(); data = book(s, c)
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(data)); d = json.loads(wb["_template"]["A2"].value); d.pop("period_identity"); wb["_template"]["A2"] = X._canon(d); b = io.BytesIO(); wb.save(b)
    v = X.validate(b.getvalue(), s, c); assert v["period_identity_declared"] is False
    p = _propose(v, (s, c), fixture("20")); assert p["period_identity_source"].startswith("CASE_ONLY")
    with pytest.raises(DeltaRefusal, match="PERIOD_BASIS_CHANGED"):
        _propose(v, (s, c), fixture("20", opening_date="2026-09-30"))


# ---------------------------------------------------------------- P2: thesis versions on a desk (R03-44 ym: SYNTHETIC stand-ins)
# The P2 tests read the real CNQ-T2 / AEM-T1 records. They now run on tests/ym_fx_g2.py: ZZQN-T2 v2 (case A, opening 2026-06-30),
# v3 (case B, opening 2026-09-30) and v4 (case C = B + an undrawn revolving facility of 5000, a credit-capacity correction that moves
# no cash input; opening 1000) play CNQ-T2 v2/v3/v4; ZZAG-T1 v3 -> v4 (a source correction of capex Y2 600 -> 650, same intervals) with
# a template-1 workbook of v3 in the inbox plays the AEM package. Hand values: ym/expected/G2_EXPECTED.md.
import os  # noqa: E402

try:
    import ym_fx_g2 as YF
except ImportError:                                                     # imported as tests.<module> with only the repo root on sys.path
    from tests import ym_fx_g2 as YF


@pytest.fixture(scope="module")
def g2desk(tmp_path_factory):
    return YF.authoring_desk(tmp_path_factory.mktemp("g2_period_identity"))


def _cnq(desk):
    st = T.ThesisStore(desk.root / "theses"); out = {}
    for v in (2, 3, 4):
        s = st.get(YF.QN_T2, v)["spec"]; out[v] = (s, st.case(s["case"]["digest"]))
    return out


def test_p2_cnq_versions_keep_their_intervals_and_credit_capacity_is_not_cash(g2desk):
    cs = _cnq(g2desk); ids = {v: X.period_identity(s, c, ["Y1", "Y2"]) for v, (s, c) in cs.items()}
    assert [(r["start"], r["end"]) for r in ids[2]["periods"]] == [("2026-07-01", "2027-06-30"), ("2027-07-01", "2028-06-30")]
    assert [(r["start"], r["end"]) for r in ids[4]["periods"]] == [("2026-10-01", "2027-09-30"), ("2027-10-01", "2028-09-30")]
    assert not any(i["problems"] for i in ids.values()) and not X.identity_differences(ids[3], ids[4]) and X.identity_differences(ids[2], ids[4])
    for v, (s, c) in cs.items():
        assert w.digest(c) == s["case"]["digest"]                                   # cases preserved byte-for-byte
    (s3, c3), (s4, c4) = cs[3], cs[4]
    f3, f4 = X.flows(s3, c3), X.flows(s4, c4)
    assert f3["values"] == f4["values"] and f4["values"]["OPENING"] == "1000"     # the v4 credit-capacity correction (undrawn 5,000) moves no cash input
    assert any(fx["value"] == "5000" for lo in c4["long_obligations"] for fx in lo["facts"])
    data = book(s3, c3); orig = bytes(data)
    with pytest.raises(DeltaRefusal, match="NO_CELL_CHANGE"):                     # same intervals, same values: nothing to write
        X.propose(X.validate(data, s3, c3), thesis_id=YF.QN_T2, old=(s3, c3), new=(s4, c4), reason={"en": "r", "fr": "r"}, sources=[])
    assert data == orig
    (s2, c2) = cs[2]; d2 = book(s2, c2)
    with pytest.raises(DeltaRefusal, match="PERIOD_BASIS_CHANGED") as e:          # Jul–Jun workbook, Oct–Sep case: refused with the dates named
        X.propose(X.validate(d2, s2, c2), thesis_id=YF.QN_T2, old=(s2, c2), new=(s4, c4), reason={"en": "r", "fr": "r"}, sources=[])
    assert "2026-07-01 → 2026-10-01" in str(e.value)


RUN = pathlib.Path("/nonexistent/yuclaw-test-home/yuclaw_test_archive/20261029/run")


@pytest.mark.skipif(os.environ.get("YUCLAW_TESTS_PRIVATE_DATA") != "1",
                    reason="REAL_RECORD_PROPERTY: asserts the content of the real desk's stored CNQ-T2 replay record (its recorded attribution totals); "
                           "read-only, runs only with YUCLAW_TESTS_PRIVATE_DATA=1; synthetic twin: test_p2_decomposition_twin_is_a_draft_and_reconciles_at_full_precision")
def test_p2_cnq_decomposition_stays_a_draft_and_reconciles_at_full_precision():
    r = json.loads((RUN / "desk/theses/replays/CNQ-T2.json").read_text()); a = r["attribution"]
    steps = {s_["step"].split(":")[0].split(" (")[0]: D(next(iter(s_["contribution"].values()))) for s_ in a["steps"]}
    total = D(next(iter(a["total"].values())))
    assert sum(steps.values()) == total == D("1035.2375") - D("-823.025")
    assert r["comparison"]["like_for_like"] is False and any("sequential substitution" in l for l in r["limits"])
    assert not any(k in json.dumps(r) for k in ("OWNER_ACCEPTED", "owner_accepted", "is_owner_decision"))   # a computed draft, not an accepted attribution


def test_p2_decomposition_twin_is_a_draft_and_reconciles_at_full_precision(g2desk):
    """Synthetic twin: a decomposition of ZZQN-T2 v4 into the reading U-capex 4800 + U-ocbase 6600 reconciles exactly in both declared
    orders (+750 operating cash, −2250 capex, total −1500 = 250 − 1750), is labelled a sequential-substitution draft, carries no
    owner-acceptance field, and a pair on different period bases (v2 Jul–Jun vs v4 Oct–Sep) gets no bridge at all."""
    from v9.delta import bridge as BR
    st = T.ThesisStore(g2desk.root / "theses"); r4 = st.get(YF.QN_T2, 4); s4 = r4["spec"]; c4 = st.case(s4["case"]["digest"])
    sb = BR.scenario_spec(s4, c4, {"U-capex": 2, "U-ocbase": 1})
    cmp_ = BR.compare_versions({"thesis_id": YF.QN_T2, "version": 4}, s4, c4, {"thesis_id": YF.QN_T2, "version": 4, "reading": "U-capex:2,U-ocbase:1"}, sb, c4)
    br = cmp_["bridge"]; assert cmp_["compatibility"]["comparable"] is True and br["status"] == "ORDER_INDEPENDENT"
    assert (D(br["start"]), D(br["end"]), D(br["total"])) == (D("1750"), D("250"), D("-1500"))
    for seq in (br["forward"], br["reverse"]):
        steps = {s_["group"]: D(s_["contribution"]) for s_ in seq}
        assert steps == {"operating_cash": D("750"), "capex": D("-2250")} and sum(steps.values()) == D(br["total"]) == D(br["end"]) - D(br["start"])
    assert br["reconciles"] == {"forward": True, "reverse": True} and "sequential substitution" in br["method"] and cmp_["writes"] == "NONE"
    assert not any(k in json.dumps(cmp_) for k in ("OWNER_ACCEPTED", "owner_accepted", "is_owner_decision"))       # a computed draft, not an accepted attribution
    s2 = st.get(YF.QN_T2, 2)["spec"]; c2 = st.case(s2["case"]["digest"])
    far = BR.compare_versions({"thesis_id": YF.QN_T2, "version": 2}, s2, c2, {"thesis_id": YF.QN_T2, "version": 4}, s4, c4)
    assert far["compatibility"]["comparable"] is False and far["bridge"] is None and far["unresolved_basis"]["blocking"]     # not like-for-like: no decomposition


def test_p2_package_replay_rederives_the_period_identity(g2desk):
    from v9.delta import package as PK
    inbox = g2desk.root / "workbooks/inbox"; before = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in inbox.glob("*.xlsx")}
    pkg = PK.from_desk(g2desk, YF.AG_T1); z = zipfile.ZipFile(io.BytesIO(pkg))
    assert "proposal.json" in z.namelist()                                       # the synthetic desk always carries the v3 workbook that v4 corrects
    v = PK.verify(pkg); assert v["components"]["proposal"]["period_identity"] == "MATCH" and v["result"] == "REPRODUCED"
    f = {n: z.read(n) for n in z.namelist()}; o = json.loads(f["proposal.json"]); p = o["proposal"]
    p["period_identity"]["periods"][0]["end"] = "2027-03-31"
    p["proposal_digest"] = X.digest({k: x for k, x in p.items() if k not in ("proposal_digest", "status", "created_at", "note")}); b = json.dumps(o).encode(); f["proposal.json"] = b
    m = json.loads(f["MANIFEST.json"]); m["components"]["proposal.json"]["sha256"] = PK._sha(b); f["MANIFEST.json"] = json.dumps(m).encode()
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w") as zo:
        for n, d_ in f.items():
            zo.writestr(n, d_)
    v2 = PK.verify(bio.getvalue()); assert v2["components"]["proposal"]["period_identity"].startswith("MISMATCH") and v2["result"] == "NOT_REPRODUCED"
    assert {f_.name: hashlib.sha256(f_.read_bytes()).hexdigest() for f_ in inbox.glob("*.xlsx")} == before
