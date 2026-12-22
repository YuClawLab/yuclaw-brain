"""R03-8 B3: the owner review packet is built from current records, source-linked, pending, bilingual, opens the existing record,
and carries no authority. Writes nothing.

R03-44 (worker ym): this read the real desk and ledger (CNQ / CNQ-T2). It now runs on a fictional practice workspace
(tests/ym_fx_g4.review_desk; ZZNR-T7 stands in for CNQ-T2). The product's three CNQ judgments (J1–J3) are keyed to the literal
matter ids M:CNQ:U-capex / M:CNQ:U-ocbase (owner_review_packet.build); for a fictional issuer the packet has no J-items. Two layers:
  * the packet for the fictional issuer itself (generic properties: pending, model policy from the replay file, source research,
    pages, export is not authority);
  * the J1–J3 path, exercised by mapping the fictional ZZNR matters onto those literal keys IN MEMORY only (review build wrapped;
    nothing stored is relabelled). Hand values: consequences' minimum margins 70 / 20 / −60 (real: 2942.7375, 1035.2375, …);
    model policy 100 + (−30) = 70 and 70 + 50 = 120 (fictional replay file).
The original real-record assertions are kept below, skipped unless YUCLAW_TESTS_PRIVATE_DATA=1 (REAL_RECORD_PROPERTY)."""
import json
import os
import pathlib
import urllib.parse
from decimal import Decimal as D
from unittest import mock

import pytest

from v9.delta import owner_auth as OA
from v9.delta.contracts import DeltaRefusal

try:
    import ym_fx_g4 as YF
except ImportError:
    from tests import ym_fx_g4 as YF


@pytest.fixture
def fx(tmp_path):
    d = YF.review_desk(tmp_path / "w")
    with YF.review_patch():
        yield d


def _tip(d):
    from v9.delta.store import DeltaStore
    st = DeltaStore(d.root.parent / "research/ledger", create=False)
    return st.tip(), len(st.records("FactReview")), len(st.records("ReviewDecision"))


def _tree(d):
    return {str(p.relative_to(d.root)): p.read_bytes() for p in sorted(d.root.rglob("*")) if p.is_file()}


def _as_literal_keys():
    """Wrap review_view.build so the fictional ZZNR matters appear under the product's literal CNQ matter keys (in memory only)."""
    from v9.delta import review_view as RVV
    real = RVV.build

    def build(desk, store=None):
        ws = real(desk, store)
        for i in ws["items"]:
            if i.get("thesis_id") == YF.REVIEW_TID:
                i["matter_id"] = i["matter_id"].replace("M:ZZNR:", "M:CNQ:"); i["entity"] = "CNQ"
        return ws
    return mock.patch.object(RVV, "build", build)


def test_packet_is_pending_source_linked_and_separates_kinds(fx):
    from v9.delta import owner_review_packet as P
    d = fx; before = _tip(d); tree = _tree(d); pk = P.build(d, entity="ZZNR", thesis_id=YF.REVIEW_TID)
    assert pk["owner_decision_mode"] == OA.MODE and pk["decisions"] == [] and pk["authority"]["en"].startswith("NONE")
    assert pk["judgments"] == [] and pk["model_policy"] and all(j["decision"] is None and j["status"] == "PENDING" for j in pk["model_policy"])
    assert pk["model_policy"][0]["kind"] == "MODEL_POLICY" and pk["source_research"] and all(r["kind"] == "SOURCE_RESEARCH" for r in pk["source_research"])
    m = pk["model_policy"][0]; lfl = m["like_for_like"]
    assert D(lfl["v2_information_on_v4_basis"]) + D(lfl["new_information"]) == D(m["changed_horizon"]["new"]) and D(m["changed_horizon"]["old"]) + D(lfl["rebasing"]) == D(lfl["v2_information_on_v4_basis"])
    assert (D(m["changed_horizon"]["old"]), D(lfl["v2_information_on_v4_basis"]), D(m["changed_horizon"]["new"])) == (D("100"), D("70"), D("120"))
    assert "DRAFT" in m["decomposition_status"]["en"] and "BROUILLON" in m["decomposition_status"]["fr"]
    s = json.dumps(pk)
    assert not any(k in s for k in ('"ACCEPT"', "OWNER_ACCEPTED", "is_owner_decision", '"owner_reviewed": true'))
    assert _tip(d) == before and _tree(d) == tree                                     # nothing written
    with pytest.raises(DeltaRefusal) as ei:                                            # no review record for an issuer with no matters
        P.build(d, entity="ZZCP", thesis_id=YF.REVIEW_TID)
    assert ei.value.code == "OWNER_PACKET"


def test_judgments_j1_to_j3_carry_consequences_passages_and_assumptions(fx):
    from v9.delta import owner_review_packet as P
    d = fx; before = _tip(d)
    with _as_literal_keys():
        pk = P.build(d, entity="CNQ", thesis_id=YF.REVIEW_TID)
    assert [j["id"] for j in pk["judgments"]] == ["J1", "J2", "J3"] and all(j["decision"] is None and j["status"] == "PENDING" for j in pk["judgments"] + pk["model_policy"])
    assert {j["kind"] for j in pk["judgments"]} == {"INTERPRETATION"} and all(r["kind"] == "SOURCE_RESEARCH" for r in pk["source_research"])
    j1 = pk["judgments"][0]
    assert any(p["url"] and p["url"].startswith("https://fictional.invalid/") for p in j1["passages"]) and j1["affects"]["template_cells"] == ["IN_CAPEX_2027", "IN_CAPEX_2028"]
    assert {D(c["min_margin"]) for c in j1["consequences"]} == {D("70"), D("20"), D("-60")} and j1["flips_condition"] is True
    assert j1["context_facts"] and j1["context_facts"][0]["fact_id"] == YF.FACT_CAPEX
    assert "not restated in the Q3 documents" in pk["judgments"][1]["current_assumption"]["note"]
    assert pk["judgments"][2]["consequences"] and pk["judgments"][2]["flips_condition"] is False
    assert _tip(d) == before


def test_packet_pages_open_the_existing_record_in_both_languages(fx):
    from v9.delta import owner_review_packet as P, review_view as RVV
    d = fx; pk = P.build(d, entity="ZZNR", thesis_id=YF.REVIEW_TID)
    records = [r["record"] for r in pk["source_research"]]; assert records
    for lang in ("en", "fr"):
        with mock.patch.object(P, "build", lambda desk, store=None, **k: pk):          # v_packet builds with the product's default issuer
            h = P.v_packet(d, lang).decode()
        assert f'lang="{lang}"' in h and ("PENDING" in h if lang == "en" else "EN ATTENTE" in h) and ("no password" in h if lang == "en" else "sans mot de passe" in h)
        for rec, it in zip(records, pk["source_research"]):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(rec[lang]).query); assert q["lang"] == [lang]
            page = RVV.v_review(d, lang, q).decode(); assert it["matter_id"] in page and "no such review record" not in page


def test_packet_export_is_not_authority(fx):
    from v9.delta import owner_review_packet as P
    d = fx
    with mock.patch.object(P, "build", lambda desk, store=None, _b=P.build, **k: _b(desk, entity="ZZNR", thesis_id=YF.REVIEW_TID, store=store)):
        pk = json.loads(P.export_json(d))
    assert pk["thesis_id"] == YF.REVIEW_TID
    for bogus in (pk, pk["model_policy"][0], {"method": "LOCAL_CONFIRMED_WEB", "op_id": "x"}):
        with pytest.raises(DeltaRefusal, match="OWNER_CONFIRMATION_REQUIRED"):
            OA.require(bogus, "FACT_DECISION", {"fact_id": YF.FACT_CAPEX}, d.root.parent / "research/ledger")


# ---------------------------------------------------------------- the original real-record assertions (opt-in only)
RUN = pathlib.Path("/nonexistent/yuclaw-test-home/yuclaw_test_archive/20261029/run")
real = pytest.mark.skipif(os.environ.get("YUCLAW_TESTS_PRIVATE_DATA") != "1" or not (RUN / "desk").exists(),
                          reason="REAL_RECORD_PROPERTY: the CNQ-T2 packet values (J1 margins 2942.7375 / 1035.2375, SEC passages, the CNQ replay "
                                 "decomposition) are properties of the real desk records; read-only opt-in YUCLAW_TESTS_PRIVATE_DATA=1. Synthetic twins above.")


def _real_desk():
    from v9.delta import desk as K
    return K.Desk(RUN / "desk")


@real
def test_real_packet_is_pending_source_linked_and_separates_kinds():
    from v9.delta import owner_review_packet as P
    pk = P.build(_real_desk())
    assert [j["id"] for j in pk["judgments"]] == ["J1", "J2", "J3"]
    j1 = pk["judgments"][0]
    assert any(p["url"] and p["url"].startswith("https://www.sec.gov/") for p in j1["passages"]) and j1["affects"]["template_cells"] == ["IN_CAPEX_Y1", "IN_CAPEX_Y2"]
    assert {c["min_margin"] for c in j1["consequences"]} >= {"2942.7375", "1035.2375"} and j1["flips_condition"] is True
    assert "not restated in the Q3 documents" in pk["judgments"][1]["current_assumption"]["note"]


@real
def test_real_packet_pages_open_the_existing_record_in_both_languages():
    from v9.delta import owner_review_packet as P, review_view as RVV
    d = _real_desk(); pk = P.build(d)
    for lang in ("en", "fr"):
        for j in pk["judgments"]:
            q = urllib.parse.parse_qs(urllib.parse.urlparse(j["record"][lang]).query); assert q["lang"] == [lang]
            page = RVV.v_review(d, lang, q).decode(); assert j["matter_id"] in page and "no such review record" not in page
