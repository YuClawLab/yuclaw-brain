"""R03-11 W7: briefs are composed only of claims; EN and FR agree on every value; the packet decides nothing.

R03-44 (worker ym): this read the real desk (CNQ-T2, CIFR-T1-put, NBIS-T1). It now runs on a fictional practice workspace
(tests/ym_fx_g4.review_desk) where ZZNR-T7 stands in for CNQ-T2 (open questions U-capex / U-ocbase / U-refi), ZZCP-T7-put for
CIFR-T1-put (a release condition whose prerequisite P-alloc is UNKNOWN; next-source question U-sofr) and ZZNR-T8 for NBIS-T1
(a stress domain: result and counterexample). Assertions are unchanged except the fictional ids."""
import json, re

import pytest

from v9.delta import brief_view as BV, research_brief as RB, thesis as T, thesis_view as TV

try:
    import ym_fx_g4 as YF
except ImportError:
    from tests import ym_fx_g4 as YF


@pytest.fixture(scope="module")
def d(tmp_path_factory):
    return YF.review_desk(tmp_path_factory.mktemp("brief"))


@pytest.mark.parametrize("tid,tkr", [(YF.REVIEW_TID, "ZZNR"), (YF.GATED_TID, "ZZCP"), (YF.RESULT_TID, "ZZNR")])
def test_every_line_is_a_claim_with_a_mapping(d, tid, tkr):
    b = RB.build(d, tid); assert b["claims"] and b["probability_claim"] is False
    for c in b["claims"]:
        assert c["en"] and c["fr"] and c["kind"] in ("QUESTION", "SOURCE", "CALCULATION", "INPUT", "LIMIT", "UNKNOWN", "NEXT_SOURCE") and (c["ref"] or c["kind"] in ("LIMIT", "QUESTION"))
    html = BV.v_brief(d, "en", tkr, {"tid": [tid]}).decode(); assert re.findall(r'id="([^"]+)"', html).count("result") == 1 and "Claim map" in html
    assert "probability" not in " ".join(c["en"] for c in b["claims"] if c["kind"] == "CALCULATION").replace("not a probability", "")
    assert "/home/" not in json.dumps(b, default=str) and "/tmp/" not in json.dumps(b, default=str)


def test_fr_and_en_carry_the_same_values(d):
    b = RB.build(d, YF.REVIEW_TID)
    pat = re.compile(r"-?\d[\d,]*\.\d+|\b\d{4}\b")
    calc = [c for c in b["claims"] if c["kind"] in ("CALCULATION",)]
    assert calc                                                                         # the fictional thesis does carry computed lines
    for c in calc:
        assert sorted(pat.findall(c["en"])) == sorted(pat.findall(c["fr"])), c["id"]


def test_counterexample_and_result_trace_to_engine(d):
    st = TV.store_for(d); r = st.get(YF.RESULT_TID); s = r["spec"]; c = st.case(s["case"]["digest"]); ev = T.evaluate(s, c, T.engine_assumptions(s))
    b = RB.build(d, YF.RESULT_TID); res = next(x for x in b["claims"] if x["id"] == "result"); assert res["value"]["margin"] == ev["binding_margin"] and res["ref"]["result_digest"] == ev["result_digest"] and res["ref"]["input_bundle"] == b["input_bundle"]
    from decimal import Decimal as D
    assert D(ev["binding_margin"]) == D("70") and res["value"]["status"] == "HOLDS"          # hand: 2027 = 120 + 100 − 0 − 150 = 70 (2028 = 140)
    assert any(x["id"] == "counterexample" for x in b["claims"])


def test_restricted_brief_keeps_unknown_prerequisites(d):
    b = RB.build(d, YF.GATED_TID); unk = [c for c in b["claims"] if c["kind"] == "UNKNOWN"]; assert unk and all("does not assume" in c["en"] and "ne la suppose pas" in c["fr"] for c in unk)
    assert any(c["id"] == f"prereq-{YF.COND}-P-alloc" for c in unk)
    assert any(c["id"] == "next-U-sofr" for c in b["claims"])


def test_packet_decides_nothing(d):
    p = RB.build(d, YF.REVIEW_TID)["owner_packet"]
    assert p["owner_decisions"] + p["source_research"]                                  # non-empty: something to (not) decide
    assert p["batch_accept"] is False and p["no_default_selection"] is True and p["viewing_is_not_a_decision"] is True and all(i["selected"] is None and i["state"] == "PENDING" for i in p["owner_decisions"] + p["source_research"]) and "confirmation_code" not in json.dumps(p) and "op_id" not in json.dumps(p)


def test_replay(d):
    b = RB.build(d, YF.REVIEW_TID); assert RB.replay(d, b)["status"] == "REPRODUCED"
    bad = json.loads(json.dumps(b)); bad["claims"][0]["en"] = "tampered"; assert RB.replay(d, bad)["status"] == "NOT_REPRODUCED"
