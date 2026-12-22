"""F4: one documented template; independent hand-computed example; refusals; idempotent approved copy (fictional approvals)."""
import copy
import io
import zipfile
from decimal import Decimal as D

import pytest

from v9.delta import thesis as T
from v9.delta import workspace as w
from v9.delta import xlupdate as X
from v9.delta.contracts import DeltaRefusal

from xl_case_helper import LABEL, case_and_spec  # noqa: E402,F401  (R03-42: moved, unchanged)


# Independent specification (hand arithmetic, not the engine): closing = previous + oc − capex − interest − principal − dist
#   P1 = 100 + 50 − 40 − 5 − 0 − 10 = 95;  P2 = 95 + 60 − 80 − 5 − 100 − 10 = −40;  P3 = −40 + 70 − 30 − 5 − 0 − 10 = −15 → min −40, FAILS
#   changed input capex P2 80 → 20:  P2 = 95 + 60 − 20 − 5 − 100 − 10 = 20;  P3 = 20 + 70 − 30 − 5 − 10 = 45 → min 20, HOLDS
EXPECT_BEFORE = {"CLOSE_P1": "95", "CLOSE_P2": "-40", "CLOSE_P3": "-15", "MIN_MARGIN": "-40", "STATUS": "FAILS"}
EXPECT_AFTER = {"CLOSE_P1": "95", "CLOSE_P2": "20", "CLOSE_P3": "45", "MIN_MARGIN": "20", "STATUS": "HOLDS"}


@pytest.fixture
def book():
    c, s = case_and_spec(); f = X.flows(s, c)
    return c, s, X.make_template(s, c, f["values"], f["periods"], title=LABEL)


def test_engine_matches_independent_arithmetic():
    c, s = case_and_spec(); f = X.flows(s, c)
    assert {k: D(v) for k, v in f["closing"].items()} == {"P1": D(95), "P2": D(-40), "P3": D(-15)}
    c2, s2 = case_and_spec("20"); assert {k: D(v) for k, v in X.flows(s2, c2)["closing"].items()} == {"P1": D(95), "P2": D(20), "P3": D(45)}


def test_validate_and_propose(book):
    c, s, data = book
    v = X.validate(data, s, c)
    assert v["template"] == X.TEMPLATE_ID and v["inputs"]["IN_CAPEX_P2"] == "80" and v["cells"]["IN_CAPEX_P2"] == "Inputs!C11"
    c2, s2 = case_and_spec("20")
    p = X.propose(v, thesis_id="FICT-T1", old=(s, c), new=(s2, c2), reason={"en": "fictional filing", "fr": "dépôt fictif"}, sources=[{"source_id": "fixture:filing", "slots": ["CAPEX"]}])
    assert [(ch["name"], ch["old"], ch["new"]) for ch in p["changes"]] == [("IN_CAPEX_P2", "80", "20")]
    assert p["consequence"]["before"]["status"] == "FAILS" and p["consequence"]["after"]["status"] == "HOLDS" and p["status"] == "DRAFT_NOT_APPROVED"
    z = zipfile.ZipFile(io.BytesIO(X.draft_zip(p))); assert "DRAFT — NOT APPROVED" in z.read("README.txt").decode()


def _edit(data, fn):
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(data)); fn(wb); b = io.BytesIO(); wb.save(b); return b.getvalue()


def test_refusals(book):
    c, s, data = book
    with pytest.raises(DeltaRefusal, match="FORMULA_REPLACED"):
        X.validate(_edit(data, lambda wb: wb["Model"].__setitem__("C1", 7)), s, c)
    with pytest.raises(DeltaRefusal, match="INPUT_IS_FORMULA"):
        X.validate(_edit(data, lambda wb: wb["Inputs"].__setitem__("C11", "=1+1")), s, c)
    with pytest.raises(DeltaRefusal, match="ENTITY_MISMATCH"):
        X.validate(_edit(data, lambda wb: wb["Inputs"].__setitem__("B3", "OTHER")), s, c)
    with pytest.raises(DeltaRefusal, match="WORKBOOK_TYPE"):
        X.validate(data, s, c, "book.xlsm")
    bio = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as zi, zipfile.ZipFile(bio, "w") as zo:
        for n in zi.namelist():
            zo.writestr(n, zi.read(n))
        zo.writestr("xl/vbaProject.bin", b"\x00not-run")
    with pytest.raises(DeltaRefusal, match="MACROS_REFUSED"):
        X.validate(bio.getvalue(), s, c)
    bio = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as zi, zipfile.ZipFile(bio, "w") as zo:
        for n in zi.namelist():
            zo.writestr(n, zi.read(n))
        zo.writestr("xl/externalLinks/externalLink1.xml", b"<externalLink/>")
    with pytest.raises(DeltaRefusal, match="EXTERNAL_LINKS"):
        X.validate(bio.getvalue(), s, c)


def test_apply_requires_bound_current_approval_and_is_idempotent(book, tmp_path):
    c, s, data = book; orig = bytes(data)
    c2, s2 = case_and_spec("20"); v = X.validate(data, s, c)
    p = X.propose(v, thesis_id="FICT-T1", old=(s, c), new=(s2, c2), reason={"en": "r", "fr": "r"}, sources=[{"source_id": "fixture:filing", "slots": ["CAPEX"]}])
    st = X.ApprovalStore(tmp_path / "appr"); (tmp_path / "appr" / "FIXTURE.txt").write_text("fictional approvals only\n"); st = X.ApprovalStore(tmp_path / "appr")
    kw = dict(spec=s, case=c, current_case_digest=w.digest(c2))
    with pytest.raises(DeltaRefusal, match="NOT_APPROVED"):
        X.apply(data, "book.xlsx", p, st, tmp_path / "out", **kw)
    with pytest.raises(DeltaRefusal, match="FIXTURE_STORE"):
        st.record(p, approval_id="A0", approver_label="owner", fictional=False)
    st.record(p, approval_id="A1", approver_label="FICTIONAL approver (fixture)", fictional=True)
    with pytest.raises(DeltaRefusal, match="STALE_SOURCES"):
        X.apply(data, "book.xlsx", p, st, tmp_path / "out", spec=s, case=c, current_case_digest="0" * 64)
    with pytest.raises(DeltaRefusal, match="ORIGINAL_CHANGED"):
        X.apply(_edit(data, lambda wb: wb["Inputs"].__setitem__("A1", "edited")), "book.xlsx", p, st, tmp_path / "out", **kw)
    p_bad = copy.deepcopy(p); p_bad["changes"][0]["cell"] = "Inputs!D11"; core = {k: x for k, x in p_bad.items() if k not in ("proposal_digest", "status", "created_at", "note")}
    p_bad["cell_diff_digest"] = X.digest([{k: ch[k] for k in ("name", "cell", "old", "new")} for ch in p_bad["changes"]]); core["cell_diff_digest"] = p_bad["cell_diff_digest"]; p_bad["proposal_digest"] = X.digest(core)
    with pytest.raises(DeltaRefusal, match="APPROVAL_MISMATCH"):                      # the A1 approval cannot be replayed onto another proposal
        X.apply(data, "book.xlsx", p_bad, st, tmp_path / "out", approval_id="A1", **kw)
    st.record(p_bad, approval_id="A2", approver_label="FICTIONAL approver (fixture)", fictional=True)
    with pytest.raises(DeltaRefusal, match="WRONG_MAPPING"):
        X.apply(data, "book.xlsx", p_bad, st, tmp_path / "out", approval_id="A2", **kw)
    r1 = X.apply(data, "book.xlsx", p, st, tmp_path / "out", approval_id="A1", **kw)
    r2 = X.apply(data, "book.xlsx", p, st, tmp_path / "out", approval_id="A1", **kw)
    assert r1["idempotent"] is False and r2["idempotent"] is True and r1["copy"] == r2["copy"] and r1["copy_sha256"] == r2["copy_sha256"]
    assert data == orig                                                               # input bytes untouched
    v2 = X.validate(open(r1["copy"], "rb").read(), s, c); assert v2["inputs"]["IN_CAPEX_P2"] == "20"
    rc = X.recalc(open(r1["copy"], "rb").read(), tmp_path / "lo")
    if rc["status"] == "SKIPPED":
        pytest.skip("LibreOffice not installed")
    assert X.compare_expected(rc["values"], EXPECT_AFTER)["status"] == "PASS"
    rc0 = X.recalc(data, tmp_path / "lo0"); assert X.compare_expected(rc0["values"], EXPECT_BEFORE)["status"] == "PASS"


def test_period_basis_change_is_refused_even_with_the_same_keys(book):
    c, s, data = book
    c2, s2 = case_and_spec("20"); c2["periods"] = [dict(p_, end=e_, label={"en": f"ends {e_}", "fr": f"fin {e_}"}) for p_, e_ in zip(c2["periods"], ("2027-09-30", "2028-09-30", "2029-09-30"))]
    s2 = T.rebind(s, c2, "re-based periods (fixture)")
    with pytest.raises(DeltaRefusal, match="PERIOD_BASIS_CHANGED"):
        X.propose(X.validate(data, s, c), thesis_id="FICT-T1", old=(s, c), new=(s2, c2), reason={"en": "r", "fr": "r"}, sources=[])
