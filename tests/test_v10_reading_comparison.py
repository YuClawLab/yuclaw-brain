"""R03-9 rev2 §3: draft side-by-side comparison of a thesis's RECORDED readings (D1–D3). Nothing here records a decision.

R03-44 (worker ym, G2): this file read the real desk (CNQ-T2) and copied it for the web checks. It now runs on the SYNTHETIC desk of
tests/ym_fx_g2.py: ZZQN-T2 v4 (CAD millions; opening 1000, operating cash 6000/6000, capex 3000/3000, the Y2 ltd payment of 3000 checked
on its stated date 2027-12 with a linear fraction of 0.25). Hand values (ym/expected/G2_EXPECTED.md): of the 6 combinations of U-capex
(3000/4000/4800) x U-ocbase (6000/6600), only capex 4800 with operating cash 6000 fails — at the dated payment, short by 500
(2200 + 0.25 x 1200 − 3000) — while its period end is +400 (2200 + 1200 − 3000); 5 of 6 hold."""
import copy
import hashlib
import http.client
import json
import pathlib
import re
import shutil
import threading
import urllib.parse

import pytest

from v9.delta import review_ws as RW, thesis as T, workspace as w
from v9.delta.contracts import DeltaRefusal

try:
    import ym_fx_g2 as YF
except ImportError:                                                     # imported as tests.<module> with only the repo root on sys.path
    from tests import ym_fx_g2 as YF

TID = YF.QN_T2


def _tree(p):
    h = hashlib.sha256()
    for f in sorted(pathlib.Path(p).rglob("*")):
        if f.is_file():
            h.update(str(f.relative_to(p)).encode()); h.update(f.read_bytes())
    return h.hexdigest()


@pytest.fixture(scope="module")
def desk(tmp_path_factory):
    return YF.authoring_desk(tmp_path_factory.mktemp("g2_reading_comparison"), workbooks=False)


def _cnq(desk):
    st = T.ThesisStore(desk.root / "theses"); rec = st.get(TID); spec = rec["spec"]
    return rec, spec, st.case(spec["case"]["digest"])


def test_d2_first_unmet_payment_before_a_positive_period_end_and_replay(desk):
    rec, spec, case = _cnq(desk)
    c = RW.compare(spec, case, RW.parse_selection("U-capex:0.1.2,U-ocbase:0.1"), thesis_id=TID, thesis_version=rec["version"])
    assert c["status"] == "DRAFT_NOT_A_DECISION" and c["is_owner_decision"] is False and c["combinations"] == 6 and len(c["rows"]) == 6
    assert c["current_assumption"]["status"] == T.HOLDS and c["current_assumption"]["changed_inputs"] == []
    r = next(r_ for r_ in c["rows"] if r_["point"] == {"U-capex": 2, "U-ocbase": 0})
    fu = r["first_unmet_payment"]
    assert r["status"] == T.FAILS and fu["date"] == "2027-12" and fu["kind"] == "PAYMENT_CHECKPOINT" and fu["margin"] == "-500"
    assert r["terminal"]["margin"] == "400" and r["terminal"]["holds"] is True              # a positive period end does not hide the earlier shortfall
    assert {x["path"]: x["to"] for x in r["changed_inputs"]} == {"capex.Y1": "4800", "capex.Y2": "4800"}
    assert c["fixed_assumptions"]["opening_usable_cash"] == "1000" and "capex" not in c["fixed_assumptions"] and "operating_cash" not in c["fixed_assumptions"]
    assert c["count_statement"] == {"holds": 5, "of": 6, "kind": "TESTED_COMBINATIONS (not a probability)"} and c["financing_policy"] == "NO_NEW_FINANCING_INFLOWS"
    ev = T.evaluate(spec, case, r["witness"]["assumptions"]); assert ev["status"] == T.FAILS          # the witness alone reproduces the row
    blob = json.loads(json.dumps(c))
    assert RW.replay_comparison(spec, case, blob)["status"] == "REPRODUCED"
    s2 = copy.deepcopy(spec); s2["spec_digest"] = "0" * 64
    assert RW.replay_comparison(s2, case, blob)["status"] == "STALE"                              # a later version never rewrites this branch


def test_d3_unresolved_stays_unresolved_limits_and_conflicts(desk):
    rec, spec, case = _cnq(desk)
    c = RW.compare(spec, case, {"U-capex": [1]}, thesis_id=TID, thesis_version=rec["version"])
    un = {u["question"]: u["status"] for u in c["unresolved"]}
    assert un == {"U-ocbase": "NOT_SELECTED_IN_THIS_COMPARISON", "U-fx": "NO_SUPPORTED_ALTERNATIVE_RECORDED", "U-refi": "NO_SUPPORTED_ALTERNATIVE_RECORDED"}
    for sel, code in (({"U-fx": [0]}, "no supported alternative"), ({"U-capex": [0, 1, 2, 3]}, "choose 1"), ({"U-nope": [0]}, "not an open question"), ({}, "at least one")):
        with pytest.raises(DeltaRefusal, match=code):
            RW.compare(spec, case, sel, thesis_id=TID, thesis_version=rec["version"])
    s2 = copy.deepcopy(spec)                                                     # a fixture question whose readings set the same input as U-capex
    s2["unknowns"].append({"id": "U-dup", "question": {"en": "fixture", "fr": "fixture"}, "candidates": [{"label": {"en": "fixture", "fr": "fixture"}, "changes": [{"op": "set", "paths": ["capex.Y1"], "value": "1"}]}]})
    c2 = RW.compare(s2, case, {"U-capex": [0], "U-dup": [0]}, thesis_id=TID, thesis_version=rec["version"])
    assert c2["rows"][0]["status"] == "REFUSED" and "same input" in c2["rows"][0]["reason"] and c2["status"] == "ABSTAINED_NO_SUPPORTED_COMBINATION"
    s3 = copy.deepcopy(spec)
    for k in range(3):
        s3["unknowns"].append({"id": f"U-f{k}", "question": {"en": "f", "fr": "f"}, "candidates": [{"label": {"en": str(i), "fr": str(i)}, "changes": [{"op": "set", "paths": [f"distributions.Y{1 + k % 2}"], "value": str(i)}]} for i in range(3)]})
    with pytest.raises(DeltaRefusal, match="COMPARE_LIMIT"):
        RW.compare(s3, case, {"U-capex": [0, 1, 2], "U-f0": [0, 1, 2], "U-f1": [0, 1, 2], "U-f2": [0, 1]}, thesis_id=TID, thesis_version=rec["version"])
    from v9.delta import owner_review_packet as P
    with YF.review_patch(), YF.packet_patch():                                   # the product's review list and packet default name the real thesis
        pk = P.build(desk)
    assert pk["thesis_id"] == TID and pk["decisions"] == [] and all(j["decision"] is None for j in pk["judgments"] + pk["model_policy"])


@pytest.fixture
def srv(tmp_path):
    from v9.delta import web
    d = YF.authoring_desk(tmp_path, workbooks=False); YF.overlay(d); root = d.root.parent          # practice root: desk/ and research/ledger
    (root / "o").mkdir(); s = web.DeltaServer(str(root / "research/ledger"), str(root / "o"), port=0, desk_dir=str(d.root))
    with YF.review_patch(), YF.packet_patch():
        threading.Thread(target=s.serve_forever, daemon=True).start()
        try:
            yield s, root
        finally:
            s.shutdown(); s.server_close()


def _get(s, path):
    c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=120); c.request("GET", path, headers={"Host": "127.0.0.1"}); r = c.getresponse()
    return r.status, r.read(), dict(r.getheaders())


def test_d1_web_comparison_writes_nothing_and_keeps_selection_across_languages(srv):
    s, t = srv; before = {k: _tree(t / "desk" / k) for k in ("theses", "notebooks", "review", "workbooks")} | {"ledger": _tree(t / "research/ledger")}
    st, b, _ = _get(s, f"/review/compare?tid={TID}&r=U-capex:2&r=U-ocbase:0&lang=en"); en = b.decode()
    assert st == 200 and "Draft comparison — nothing is saved or decided here" in en and "short by 500" in en and "end of December 2027" in en and ": 400" in en
    assert "Owner choice: blank (pending)" in en and "2026-08-06" in en and 'type="password"' not in en              # dated forecast passage shown
    tog = re.search(r'href="([^"]+)" lang="fr"', en).group(1).replace("&amp;", "&")
    assert "/review/compare" in tog and "sel=U-capex%3A2%2CU-ocbase%3A0" in tog                                       # the language switch keeps the selection
    st, b, _ = _get(s, tog); fr = b.decode()
    assert st == 200 and 'lang="fr"' in fr and "Comparaison provisoire" in fr and "manque de 500" in fr and "fin décembre 2027" in fr and "400" in fr
    st, b, hd = _get(s, f"/review/compare.json?tid={TID}&sel=U-capex:2,U-ocbase:0&lang=fr"); blob = json.loads(b)
    assert st == 200 and f"{TID}_draft_comparison.json" in hd["Content-Disposition"] and blob["rows"][0]["first_unmet_payment"]["margin"] == "-500"
    st, b, _ = _get(s, "/review/workspace?matter=M:ZZQN:U-capex&lang=en"); assert f"/review/compare?tid={TID}".encode() in b
    st, b, _ = _get(s, "/review/owner-packet?lang=fr"); assert f"/review/compare?tid={TID}".encode() in b
    st, b, _ = _get(s, f"/review/compare?tid={TID}&sel=U-fx:0&lang=en"); assert st == 400 and b"no supported alternative" in b   # R03-39 W02: a refused selection answers 400 (was 200); text unchanged
    after = {k: _tree(t / "desk" / k) for k in ("theses", "notebooks", "review", "workbooks")} | {"ledger": _tree(t / "research/ledger")}
    assert after == before                                                                                          # D1: only a draft view; nothing written
