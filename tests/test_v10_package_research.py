"""R03-10 T7-B/C: package /3 carries pinned draft scenarios, the version comparison and recovery combinations; each is
recomputed from the package alone; importing recreates only inert drafts.

R03-44 (worker ym): this copied the real desk and ledger (CNQ-T2 v4). It now builds fictional practice workspaces
(tests/ym_fx_g4.review_desk) where ZZNR-T7 v2 stands in for CNQ-T2 v4: a change card v1 → v2 (the opening-balance date moved
2026-09-30 → 2026-12-31, a changed horizon, so the comparison is HORIZON_OR_CONDITION), a saved stress request with a new-financing lever, and open questions U-capex /
U-ocbase. Hand value: the scenario U-capex reading 2 (capex 100 / 280) with U-ocbase reading 0 gives 2027 = 120 + 100 − 100 − 150
= −30, so the first unmet payment is the 2027 period-end payment, dated 2027-12-31 (real: 2027-12). Each workspace is built the same way, so a second one holds the
same thesis versions (real: a second copy of the real desk)."""
import io
import json
import pathlib
import shutil
import subprocess
import sys
import zipfile

import pytest

from v9.delta import desk as K, package as PK, review_ws as RW
from v9.delta.contracts import DeltaRefusal

try:
    import ym_fx_g4 as YF
except ImportError:
    from tests import ym_fx_g4 as YF

TID = YF.REVIEW_TID
VER = 2


def _copy(tmp, name):
    return YF.review_desk(tmp / name).root.parent


def _rewrite(data, fn):
    z = zipfile.ZipFile(io.BytesIO(data)); f = {n: z.read(n) for n in z.namelist()}; fn(f); b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as o:
        for n, v in f.items():
            o.writestr(n, v)
    return b.getvalue()


def test_t7b_package_carries_and_reproduces_research_state(tmp_path):
    t = _copy(tmp_path, "a"); S = RW.ScenarioStore(t / "desk/review")
    sc = S.save(t / "desk", thesis_id=TID, thesis_version=VER, selection={"U-capex": [2], "U-ocbase": [0]}, name="high capex draft")
    pkg = PK.from_desk(K.Desk(t / "desk"), TID, cell="0.2")
    man, parts = PK.open_package(pkg); r = parts["research.json"]
    assert man["schema"] == PK.SCHEMA and [x["scenario_id"] for x in r["scenarios"]] == [sc["scenario_id"]]
    assert r["comparison"]["classification"]["kind"] == "HORIZON_OR_CONDITION" and r["recovery"]["minimal_successful_sets"] is not None
    v = PK.verify(pkg); rr = v["components"]["research"]
    assert v["result"] == "REPRODUCED" and rr["status"] == "REPRODUCED" and rr["scenarios"][0]["status"] == "REPRODUCED" and rr["scenarios"][0]["first_unmet_payment"] == "2027-12-31"
    assert rr["comparison"]["status"] == "REPRODUCED" and rr["recovery"]["status"] == "REPRODUCED"
    def tamper(f):
        o = json.loads(f["research.json"]); o["scenarios"][0]["selection"]["U-capex"] = 0; b = json.dumps(o).encode(); f["research.json"] = b
        m = json.loads(f["MANIFEST.json"]); m["components"]["research.json"]["sha256"] = PK._sha(b); f["MANIFEST.json"] = json.dumps(m).encode()
    assert PK.verify(_rewrite(pkg, tamper))["components"]["research"]["status"] == "NOT_REPRODUCED"            # a re-hashed edit is caught by recomputation
    def inject(f):
        o = json.loads(f["research.json"]); o["scenarios"][0]["authentication"] = {"method": "LOCAL_CONFIRMED_WEB"}; b = json.dumps(o).encode(); f["research.json"] = b
        m = json.loads(f["MANIFEST.json"]); m["components"]["research.json"]["sha256"] = PK._sha(b); f["MANIFEST.json"] = json.dumps(m).encode()
    with pytest.raises(DeltaRefusal, match="PACKAGE_AUTHORITY_REFUSED"):
        PK.open_package(_rewrite(pkg, inject))
    with pytest.raises(DeltaRefusal, match="PACKAGE_TOO_LARGE"):
        PK.open_package(b"0" * (PK.MAX_PACKAGE_BYTES + 1))


def test_t7c_import_is_idempotent_inert_and_refuses_missing_parents(tmp_path):
    t = _copy(tmp_path, "a"); RW.ScenarioStore(t / "desk/review").save(t / "desk", thesis_id=TID, thesis_version=VER, selection={"U-capex": [2], "U-ocbase": [0]}, name="exported draft")
    pf = tmp_path / f"{TID}.zip"; pf.write_bytes(PK.from_desk(K.Desk(t / "desk"), TID, cell="0.2"))
    u = _copy(tmp_path, "b")                                                                         # a fresh workspace with the same thesis versions
    r = subprocess.run([sys.executable, "-m", "v9.delta", "package-import", "--desk", str(u / "desk"), str(pf)], capture_output=True, text=True)
    assert r.returncode == 0 and json.loads(r.stdout)["imported"] == 1, r.stderr
    again = PK.import_research(pf.read_bytes(), u / "desk"); assert again == {"imported": 0, "already_present": 1, "refused": []}
    rec = RW.ScenarioStore(u / "desk/review").latest()[0]
    assert rec["name"] == "exported draft" and rec["is_owner_decision"] is False and RW.ScenarioStore(u / "desk/review").reopen(u / "desk", rec["scenario_id"])["status"] == "REPRODUCED"
    v = _copy(tmp_path, "c"); (v / "desk/theses/theses.jsonl").write_text("\n".join(l for l in (v / "desk/theses/theses.jsonl").read_text().splitlines() if f'"{TID}"' not in l) + "\n")
    # R03-40 (expectation change, lead/TEST_EXPECTATION_CHANGES_R03_40.json): this copy removes the thesis (real: CNQ-T2) from a workspace whose other records
    # (changes/cards.jsonl) cite it, so the theses history is INCOMPLETE (order item 2), not genuinely absent: the import refuses with the typed
    # HISTORY_INCOMPLETE instead of the per-scenario "not present" reason. Nothing is substituted or written either way (now checked over the whole
    # desk). The genuinely-absent case keeps the "not present" reason: tests/test_v10_r0340_wc_review_fixes.py::test_not_present_cases_are_unchanged.
    def tree(root):
        return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}
    before = tree(v / "desk")
    with pytest.raises(DeltaRefusal) as cm:
        PK.import_research(pf.read_bytes(), v / "desk")                                           # the pinned version is absent: nothing substituted
    assert cm.value.code == "HISTORY_INCOMPLETE" and tree(v / "desk") == before and not (v / "desk/review/scenarios.jsonl").exists()
    from v9.delta.store import DeltaStore
    L = DeltaStore(u / "research/ledger", create=False); assert not L.records("FactReview") and not L.records("ReviewDecision")
    assert not (u / "desk/workbooks/approvals/approvals.jsonl").exists()
