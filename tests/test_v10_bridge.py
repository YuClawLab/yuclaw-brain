"""R03-10 T3: version / assumption comparison. The interaction fixture is the order's ALGORITHM fixture (f(a,b)=a*b), not a
company fact; real pairs are recorded thesis versions read from the desk (read-only). R03-44 (worker ym, order §24): the recorded
versions are now FICTIONAL ones written by tests/ym_fx_g5.py into a temporary practice desk (no real desk read or copied)."""
import hashlib
import http.client
import json
import pathlib
import threading
from decimal import Decimal as D

import pytest

from v9.delta import bridge as B, stress as S, thesis as T
from v9.delta.contracts import DeltaRefusal



def test_t3b_interaction_fixture_keeps_order_dependence_visible():
    f = lambda taken: (4 if "a" in taken else 2) * (5 if "b" in taken else 3)          # old a=2,b=3 → 6; new a=4,b=5 → 20
    r = B.substitution_bridge(["a", "b"], f, ["a", "b"])
    assert [(s["group"], s["contribution"]) for s in r["forward"]] == [("a", "6"), ("b", "8")]
    assert [(s["group"], s["contribution"]) for s in r["reverse"]] == [("b", "4"), ("a", "10")]
    assert r["total"] == "14" and r["reconciles"] == {"forward": True, "reverse": True} and r["status"] == "ORDER_DEPENDENT" and "neither is a uniquely established effect" in r["statement"]
    add = B.substitution_bridge(["a", "b"], lambda t: (4 if "a" in t else 2) + (5 if "b" in t else 3), ["a", "b"])
    assert add["status"] == "ORDER_INDEPENDENT" and add["total"] == "4"
    def g(t):
        if t == frozenset({"a"}):
            raise DeltaRefusal("FIXTURE", "a without b is not a valid state")
        return f(t)
    inv = B.substitution_bridge(["a", "b"], g, ["a", "b"])
    assert inv["status"] == "INCOMPLETE_INVALID_INTERMEDIATE" and inv["forward"][0]["valid"] is False and inv["reverse"][0]["valid"] is True
    with pytest.raises(DeltaRefusal, match="BRIDGE_LIMIT"):
        B.substitution_bridge([str(i) for i in range(9)], lambda t: 0, [str(i) for i in range(9)])


try:
    import ym_fx_g5 as YF
except ImportError:                                                     # imported as tests.<module> with only the repo root on sys.path
    from tests import ym_fx_g5 as YF


def _ver(st, tid, v):
    r = st.get(tid, v); return r["spec"], st.case(r["spec"]["case"]["digest"])


def test_t3a_same_cutoff_correction_bridges_and_a_rebased_disclosure_abstains(tmp_path):
    """R03-44 (worker ym, order §24): formerly read AEM-T1 / AEM-T1-replay / CNQ-T2 from the real desk; now the FICTIONAL recorded
    versions of tests/ym_fx_g5.py version_desk. ZZAE-T1 v1 → v2 is a correction at one cutoff: binding margin −30 → 28; declared order
    capex +60, interest −2, principal 0 (the obligation label was corrected, amounts unchanged); total 58 (G5_EXPECTED.md).
    ZZAE-T1-replay is a later disclosure that also extends the horizon (through 2027 → 2028): no bridge. ZZNR-R re-bases Y1/Y2."""
    d = YF.version_desk(tmp_path); st = T.ThesisStore(d.root / "theses"); before = hashlib.sha256((d.root / "theses/theses.jsonl").read_bytes()).hexdigest()
    sa, ca = _ver(st, "ZZAE-T1", 1); sb, cb = _ver(st, "ZZAE-T1", 2)
    c = B.compare_versions({"thesis_id": "ZZAE-T1", "version": 1}, sa, ca, {"thesis_id": "ZZAE-T1", "version": 2}, sb, cb)
    assert c["classification"]["kind"] == "CORRECTION" and c["classification"]["information"] == "SAME_CUTOFF" and c["compatibility"]["comparable"]
    br = c["bridge"]; m = lambda s, k: S.summary(s, k, T.evaluate(s, k, T.engine_assumptions(s)), T.engine_assumptions(s))["min_any"]["margin"]
    assert br["start"] == m(sa, ca) and br["end"] == m(sb, cb) and br["end_matches_version_b"]                         # endpoints are the two versions' own results
    assert (m(sa, ca), m(sb, cb)) == ("-30", "28")
    assert {s["group"]: s["contribution"] for s in br["forward"]} == {"capex": "60", "interest": "-2", "principal": "0"}
    assert D(br["total"]) == D(m(sb, cb)) - D(m(sa, ca)) == D("58") and br["reconciles"]["forward"] and br["reconciles"]["reverse"]
    r1, r2 = _ver(st, "ZZAE-T1-replay", 1), _ver(st, "ZZAE-T1-replay", 2)
    d_ = B.compare_versions({"thesis_id": "ZZAE-T1-replay", "version": 1}, *r1, {"thesis_id": "ZZAE-T1-replay", "version": 2}, *r2)
    assert d_["classification"]["kind"] == "HORIZON_OR_CONDITION" and d_["classification"]["information"] == "NEW_DISCLOSURE" and d_["bridge"] is None
    assert any("through: 2027 → 2028" in b_ for b_ in d_["compatibility"]["blocking"]) and d_["results"]["a"]["status"] and d_["results"]["b"]["status"]
    e = B.compare_versions({"thesis_id": "ZZNR-R", "version": 1}, *_ver(st, "ZZNR-R", 1), {"thesis_id": "ZZNR-R", "version": 2}, *_ver(st, "ZZNR-R", 2))
    assert e["bridge"] is None and any("Y1 start: 2026-07-01 → 2026-10-01" in b_ for b_ in e["compatibility"]["blocking"])    # never a "pure filing effect" across a re-based horizon
    assert hashlib.sha256((d.root / "theses/theses.jsonl").read_bytes()).hexdigest() == before


def test_t3c_page_and_download_write_nothing_and_are_linked(tmp_path):
    """R03-44 (worker ym, order §24): served on a FICTIONAL version desk (tests/ym_fx_g5.py) instead of a copy of the real desk.
    ZZAE-T1 has versions 1–4; card CH-1 spans v1 → v4 (the real CH-2 did the same for AEM-T1)."""
    from v9.delta import web
    d = YF.version_desk(tmp_path); root = d.root.parent; (root / "o").mkdir()
    tree = lambda: YF.tree_digest(root / "desk"); before = tree()
    s = web.DeltaServer(str(root / "research/ledger"), str(root / "o"), port=0, desk_dir=str(root / "desk")); threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        def get(p):
            c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=60); c.request("GET", p, headers={"Host": "127.0.0.1"}); r = c.getresponse(); return r.status, r.read().decode(), dict(r.getheaders())
        st, en, _ = get("/review/versions?tid=ZZAE-T1&a=1&b=2&lang=en")
        assert st == 200 and "correction at the same information cutoff" in en and "declared order" in en and "reverse order" in en and "60.000" in en and "58.000" in en
        st, fr, _ = get("/review/versions?tid=ZZAE-T1-replay&a=1&b=2&lang=fr")
        assert st == 200 and "nouvelle publication" in fr and "pas de pont chiffré" in fr and "Rejeu historique" in fr
        st, js, hd = get("/review/versions.json?tid=ZZAE-T1&a=1&b=2"); blob = json.loads(js)
        assert st == 200 and "ZZAE-T1_version_comparison.json" in hd["Content-Disposition"] and blob["bridge"]["order"] == ["capex", "interest", "principal"] and blob["writes"] == "NONE"
        assert "/review/versions?tid=ZZAE-T1&amp;a=3&amp;b=4" in get("/thesis?company=ZZAE&tid=ZZAE-T1&lang=en")[1]
        assert "/review/versions?tid=ZZAE-T1&amp;a=1&amp;b=4" in get("/inbox?card=CH-1&lang=en")[1]               # CH-1 spans v1 → v4
        assert get("/review/versions?tid=ZZAE-T1&a=1&b=9&lang=en")[0] == 404 and "has versions 1–4" in get("/review/versions?tid=ZZAE-T1&a=1&b=9&lang=en")[1]   # R03-39 W02: a refusal-only page is not a 200 answer
    finally:
        s.shutdown(); s.server_close()
    assert tree() == before


def test_t3b_fixture_page_shows_both_orders_and_is_labelled_fictional():
    from v9.delta import review_view as RV
    for lang, fic, orders in (("en", "FICTIONAL", ("6.000", "8.000", "4.000", "10.000", "14.000")), ("fr", "FICTIF", ("6,000", "8,000", "4,000", "10,000", "14,000"))):
        import html as _h
        h = _h.unescape(RV.v_versions(None, lang, {"fixture": ["interaction"]}).decode())
        assert fic in h and all(n in h for n in orders) and RV.vx("ORDER_DEPENDENT", lang) in h
