"""R03-7 C1–C3: the CNQ Q2→Q3 change as one connected example (real records, read-only, only under YUCLAW_TESTS_PRIVATE_DATA=1).
R03-44 ym: synthetic twins (test_twin_*) run the same checks on the fictional ZZNR-T2 Q2→Q3 change of tests/ym_fx_g3.py."""
import io
import json
import os
import pathlib
import urllib.parse
import zipfile
from decimal import Decimal as D

import pytest

from v9.delta import changes as C, stress as S, thesis as T, workspace as w, xlupdate as X
from v9.delta.contracts import DeltaRefusal

RUN = pathlib.Path("/nonexistent/yuclaw-test-home/yuclaw_test_archive/20261029/run")
real = pytest.mark.skipif(os.environ.get("YUCLAW_TESTS_PRIVATE_DATA") != "1" or not (RUN / "desk/theses/replays/CNQ-T2.json").exists(),
                          reason="REAL_RECORD_PROPERTY: the recorded CNQ Q2->Q3 change (real replay file, change card, stress request and values); read only under YUCLAW_TESTS_PRIVATE_DATA=1. Synthetic twins: test_twin_*")

try:
    import ym_fx_g3 as YF
except ImportError:                                                     # imported as tests.<module> with only the repo root on sys.path
    from tests import ym_fx_g3 as YF


def _st():
    return T.ThesisStore(RUN / "desk/theses")


@real
def test_c1_old_condition_new_draft_and_like_for_like_attribution():
    st = _st(); r = json.loads((RUN / "desk/theses/replays/CNQ-T2.json").read_text()); v = r["values"]
    s2 = st.get("CNQ-T2", 2)["spec"]; s4 = st.get("CNQ-T2", 4)["spec"]
    assert r["specs"] == [s2["spec_digest"], s4["spec_digest"]] and r["comparison"]["like_for_like"] is False
    assert D(v["old_margin_v2"]) + D(v["rebasing_total"]) + D(v["new_information_total"]) == D(v["new_margin_v4"])
    steps = r["attribution"]["steps"]; assert steps[0]["step"].startswith("period re-basing") and sum(D(s_["contribution"]["Y2@2027-12"]) for s_ in steps) == D(r["attribution"]["total"]["Y2@2027-12"])
    for k in ("template", "operator", "threshold", "from", "through", "financing_policy"):
        assert s2[k] == s4[k]                                               # same condition
    cd = next(x["card"] for x in C.ChangeStore(RUN / "desk/changes").records() if x["card"]["thesis_id"] == "CNQ-T2" and x["card"]["old"]["version"] == 2 and x["card"]["new"]["version"] == 4)
    assert cd["attribution"] and cd["old"]["binding"][1] == "-823.025" and cd["new"]["binding"][1] == "1035.2375"
    assert all(not u["affected"] for u in cd["dependents"]["unaffected"]) and {u["entity"] for u in cd["dependents"]["unaffected"]} == {"AEM"}
    c4 = st.case(s4["case"]["digest"]); assert c4["revision"]["kind"] == "CORRECTION_SAME_CUTOFF" and c4["long_obligations"][0]["facts"][0]["value"] == "5421"
    assert "not restated in the Q3 documents" in next(o["note"] for o in s4["origins"] if o["path"] == "capex")
    c2 = st.case(s2["case"]["digest"]); assert w.digest(c2) == s2["case"]["digest"]   # Q2 history unchanged


@real
def test_c2_witness_page_template_and_package_agree():
    from v9.delta import desk as K, package as PK, thesis_view as TV, workbook_view as WV
    st = _st(); rec = st.get("CNQ-T2"); s = rec["spec"]; c = st.case(s["case"]["digest"]); d = K.Desk(RUN / "desk")
    sr = S.StressStore(RUN / "desk/theses/stress").for_spec("CNQ-T2", s["spec_digest"])[-1]; g = S.grid(s, c, sr["request"])
    wi = S.witness(s, c, g, "0.2")["summary"]; assert (wi["first_failure"]["margin"], wi["terminal"]["margin"]) == ("-346.429166", "864.713334")
    rv = {r_["id"]: r_["status"] for r_ in S.recovery(s, c, S.witness(s, c, g, "0.2")["assumptions"], sr["request"]["levers"])["rows"]}
    assert rv["defer-div-2q-Y2"] == "RESTORES_IN_THIS_CASE" and rv["oc+1000-Y2"] == "NOT_SUFFICIENT" and rv["refi-term-facility"] == "SEPARATE_POLICY_SCENARIO"
    html = TV.v_thesis(d, "en", "CNQ", urllib.parse.parse_qs("company=CNQ&tid=CNQ-T2&gc=0.2")).decode()
    assert "-346.429" in html and "864.713" in html and f"v={rec['version']}" in html
    data, _, _ = WV.template_file(d, "en", "CNQ", urllib.parse.parse_qs(f"tid=CNQ-T2&v={rec['version']}"))
    vb = X.validate(data, s, c); f = X.flows(s, c); assert set(f["values"]) <= set(vb["inputs"]) and vb["inputs"]["THRESHOLD"] == s["threshold"] and all(D(vb["inputs"][k]) == D(v) for k, v in f["values"].items())
    pk = PK.from_desk(d, "CNQ-T2", cell="0.2"); vv = PK.verify(pk); m = json.loads(zipfile.ZipFile(io.BytesIO(pk)).read("MANIFEST.json"))
    assert vv["result"] == "REPRODUCED" and vv["components"]["stress"]["first_failure"]["margin"] == "-346.429166" and m["thesis_version"] == rec["version"]


@real
def test_c3_q2_basis_workbook_is_refused_and_left_byte_identical():
    st = _st(); s2 = st.get("CNQ-T2", 2)["spec"]; c2 = st.case(s2["case"]["digest"]); s4 = st.get("CNQ-T2")["spec"]; c4 = st.case(s4["case"]["digest"])
    f = X.flows(s2, c2); data = X.make_template(s2, c2, f["values"], f["periods"], title="FICTIONAL customer workbook on the Q2 basis"); orig = bytes(data)
    with pytest.raises(DeltaRefusal, match="PERIOD_BASIS_CHANGED"):
        X.propose(X.validate(data, s2, c2), thesis_id="CNQ-T2", old=(s2, c2), new=(s4, c4), reason={"en": "r", "fr": "r"}, sources=[])
    assert data == orig
    from v9.delta import review_view as RV, desk as K
    ws = RV.build(K.Desk(RUN / "desk")); it = next(i for i in ws["items"] if i["matter_id"] == "M:CNQ:U-capex")
    assert all(l.get("record_id") and l["owner_label"] is False for l in it["ledger"]) and ws["owner_actions_synthesized"] == 0


# ---------------------------------------------------------------- R03-44 ym: synthetic twins (hand values: ym/expected/G3_EXPECTED.md)
@pytest.fixture(scope="module")
def ws(tmp_path_factory):
    from v9.delta import srcindex as SI
    SI._cache.clear()
    return YF.evidence_root(tmp_path_factory.mktemp("g3cnq"))


def test_twin_c1_old_condition_new_draft_and_like_for_like_attribution(ws):
    root, d = ws; st = T.ThesisStore(root / "desk/theses"); r = json.loads((root / "desk/theses/replays/ZZNR-T2.json").read_text()); v = r["values"]
    s1 = st.get("ZZNR-T2", 1)["spec"]; s2 = st.get("ZZNR-T2", 2)["spec"]
    assert r["specs"] == [s1["spec_digest"], s2["spec_digest"]] and r["comparison"]["like_for_like"] is False
    assert D(v["old_margin_v1"]) + D(v["rebasing_total"]) + D(v["new_information_total"]) == D(v["new_margin_v2"])
    steps = r["attribution"]["steps"]; assert steps[0]["step"].startswith("period re-basing") and sum(D(s_["contribution"]["Y2"]) for s_ in steps) == D(r["attribution"]["total"]["Y2"])
    for k in ("template", "operator", "threshold", "from", "through", "financing_policy"):
        assert s1[k] == s2[k]                                               # same condition
    cd = next(x["card"] for x in C.ChangeStore(root / "desk/changes").records() if x["card"]["thesis_id"] == "ZZNR-T2" and x["card"]["old"]["version"] == 1 and x["card"]["new"]["version"] == 2)
    assert cd["attribution"] and D(cd["old"]["binding"][1]) == D("-3480") and D(cd["new"]["binding"][1]) == D("50") and cd["old"]["binding"][0] == cd["new"]["binding"][0] == "Y2"
    assert all(not u["affected"] for u in cd["dependents"]["unaffected"]) and {u["entity"] for u in cd["dependents"]["unaffected"]} == {"ZZCP"}
    c2 = st.case(s2["case"]["digest"]); assert c2["revision"]["kind"] == "NEW_INFORMATION" and c2["obligations"][0]["schedule"]["Y2"] == "5210"
    assert "not restated in the fictional Q3 report" in next(o["note"] for o in s2["origins"] if o["path"] == "capex")
    c1 = st.case(s1["case"]["digest"]); assert w.digest(c1) == s1["case"]["digest"]   # Q2 history unchanged


def test_twin_c2_witness_page_template_and_package_agree(ws):
    from v9.delta import package as PK, thesis_view as TV, workbook_view as WV
    root, d = ws; st = T.ThesisStore(root / "desk/theses"); rec = st.get("ZZNR-T2"); s = rec["spec"]; c = st.case(s["case"]["digest"])
    sr = S.StressStore(root / "desk/theses/stress").for_spec("ZZNR-T2", s["spec_digest"])[-1]; g = S.grid(s, c, sr["request"])
    wi = S.witness(s, c, g, "0.2")["summary"]; assert (D(wi["first_failure"]["margin"]), D(wi["terminal"]["margin"])) == (D("-250"), D("-250"))
    rv = {r_["id"]: r_["status"] for r_ in S.recovery(s, c, S.witness(s, c, g, "0.2")["assumptions"], sr["request"]["levers"])["rows"]}
    assert rv["oc+300-Y2"] == "RESTORES_IN_THIS_CASE" and rv["oc+100-Y2"] == "NOT_SUFFICIENT" and rv["zz-refi-term-facility"] == "SEPARATE_POLICY_SCENARIO"
    html = TV.v_thesis(d, "en", "ZZNR", urllib.parse.parse_qs("company=ZZNR&tid=ZZNR-T2&gc=0.2")).decode()
    assert "-250" in html and f"v={rec['version']}" in html
    data, _, _ = WV.template_file(d, "en", "ZZNR", urllib.parse.parse_qs(f"tid=ZZNR-T2&v={rec['version']}"))
    vb = X.validate(data, s, c); f = X.flows(s, c); assert set(f["values"]) <= set(vb["inputs"]) and vb["inputs"]["THRESHOLD"] == s["threshold"] and all(D(vb["inputs"][k]) == D(v) for k, v in f["values"].items())
    pk = PK.from_desk(d, "ZZNR-T2", cell="0.2"); vv = PK.verify(pk); m = json.loads(zipfile.ZipFile(io.BytesIO(pk)).read("MANIFEST.json"))
    assert vv["result"] == "REPRODUCED" and D(vv["components"]["stress"]["first_failure"]["margin"]) == D("-250") and m["thesis_version"] == rec["version"] == 2


def test_twin_c3_q2_basis_workbook_is_refused_and_left_byte_identical(ws):
    root, d = ws; st = T.ThesisStore(root / "desk/theses")
    s1 = st.get("ZZNR-T2", 1)["spec"]; c1 = st.case(s1["case"]["digest"]); s2 = st.get("ZZNR-T2")["spec"]; c2 = st.case(s2["case"]["digest"])
    f = X.flows(s1, c1); data = X.make_template(s1, c1, f["values"], f["periods"], title="FICTIONAL customer workbook on the Q2 basis"); orig = bytes(data)
    with pytest.raises(DeltaRefusal, match="PERIOD_BASIS_CHANGED"):
        X.propose(X.validate(data, s1, c1), thesis_id="ZZNR-T2", old=(s1, c1), new=(s2, c2), reason={"en": "r", "fr": "r"}, sources=[])
    assert data == orig
    from v9.delta import review_view as RV
    with YF.review_patch():
        ws_ = RV.build(d)
    it = next(i for i in ws_["items"] if i["matter_id"] == "M:ZZNR:U-capex")
    assert it["ledger"] and all(l.get("record_id") and l["owner_label"] is False for l in it["ledger"]) and ws_["owner_actions_synthesized"] == 0
