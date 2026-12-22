"""R03-11 W9: a fictional template-1 copy with its input table moved to another sheet and offset, mapped explicitly.
All workbooks here are FICTIONAL copies made in temp folders; the original template is never edited.
R03-44 ym: the desk is SYNTHETIC (tests/ym_fx_g1.py; it replaced a copy of the real desk): ZZNR-T4 (xn plain_thesis, CAD, one
unrestricted account) stands in for CNQ-T2 and ZZAE-T1 (a source-corrected v1 -> v2 pair) for AEM-T1."""
import copy, io, json, pathlib, shutil

import pytest
from openpyxl import load_workbook
from openpyxl.workbook.defined_name import DefinedName

from v9.delta import desk as K, mapping_view as MV, research as R, thesis as T, thesis_view as TV, workbook_view as WV, xlupdate as X
from v9.delta.contracts import DeltaRefusal

try:
    import ym_fx_g1 as YF
except ImportError:                                                     # imported as tests.<module> with only the repo root on sys.path
    from tests import ym_fx_g1 as YF

SHEET = "Données clients é"


def relocated(tmp_path):
    """Template 1 for a synthetic thesis (ZZNR-T4, CAD), table moved to another sheet at row+9, col+3, with the names re-pointed."""
    root = YF.workbook_root(tmp_path / "w"); d = K.Desk(root / "desk"); st = TV.store_for(d); rec = st.get(YF.MAP_TID); spec = rec["spec"]; case = st.case(spec["case"]["digest"])
    f = X.flows(spec, case); tpl = X.make_template(spec, case, f["values"], f["periods"], title="FICTIONAL relocated copy")
    wb = load_workbook(io.BytesIO(tpl)); old = wb["Inputs"]; new = wb.create_sheet(SHEET, 0); move = lambda c: f"{chr(ord(c[0]) + 3)}{int(c[1:]) + 9}"
    for row in old.iter_rows():
        for c in row:
            if c.value is not None:
                new[move(c.coordinate)] = c.value
    for n, dn in list(wb.defined_names.items()):
        sh, ref = next(iter(dn.destinations))
        if sh == "Inputs":
            wb.defined_names[n] = DefinedName(n, attr_text=f"'{SHEET}'!${move(ref.replace('$',''))[0]}${move(ref.replace('$',''))[1:]}")
    wb.remove(old)
    bio = io.BytesIO(); wb.save(bio); data = bio.getvalue(); name = "Fictif déplacé client.xlsx"
    (d.root / "workbooks" / "inbox" / name).write_bytes(data)
    return d, spec, case, data, name, f


def _good(data, spec, case, name, f):
    nt = X.name_targets(data); rows = {}
    wb = load_workbook(io.BytesIO(data))
    ws = wb[SHEET]
    ident = nt["period_identity"]["periods"]
    for j, r_ in enumerate(ident):
        col = chr(ord("B") + 3 + j); rows[r_["key"]] = {"start": f"{SHEET}!{col}25", "end": f"{SHEET}!{col}26", "measure": f"{SHEET}!{col}27"}
    return MV.from_form(data, spec, case, name, nt["fields"], rows)


def test_relocated_copy_maps_explicitly_and_matches_canonical(tmp_path):
    d, spec, case, data, name, f = relocated(tmp_path); m = _good(data, spec, case, name, f)
    assert "Inputs" not in load_workbook(io.BytesIO(data)).sheetnames
    with pytest.raises(DeltaRefusal):                                         # the ordinary path refuses a moved table
        X.validate(data, spec, case, name)
    v = X.validate_mapping(data, spec, case, name, m)
    assert v["inputs"] == X.flows(spec, case)["values"] or all(str(v["inputs"][k]) == str(f["values"][k]) for k in f["values"] if k in v["inputs"]); assert v["mapping_digest"] == m["mapping_digest"] and v["cells"]["OPENING"].startswith(SHEET)


def _break(m, f):
    m = copy.deepcopy(m); f(m); m["mapping_digest"] = X.mapping_digest(m); return m


def test_duplicate_formula_unit_period_and_label_only_are_refused(tmp_path):
    d, spec, case, data, name, f = relocated(tmp_path); m = _good(data, spec, case, name, f); inp = next(k for k in m["fields"] if k.startswith("IN_OC_"))
    other = next(k for k in m["fields"] if k.startswith("IN_CAPEX_"))
    cases = [(_break(m, lambda x: x["fields"][inp].update(target=x["fields"][other]["target"])), "DUPLICATE_TARGET"), (_break(m, lambda x: x["fields"].pop(inp)), "MAPPING_INCOMPLETE"), (_break(m, lambda x: x["fields"][inp].update(metric="CAPEX")), "MAPPING_SEMANTICS"), (_break(m, lambda x: x.update(unit="USD millions")), "UNIT_MISMATCH"), (_break(m, lambda x: x["fields"][inp].update(target=f"{SHEET}!E99")), "MAPPING_NAME_DISAGREES")]
    for bad, code in cases:
        with pytest.raises(DeltaRefusal) as ei:
            X.validate_mapping(data, spec, case, name, bad)
        assert code in str(ei.value), (code, str(ei.value))
    wb = load_workbook(io.BytesIO(data)); ws = wb["Model"]; ws["B1"] = "=1+1"; b = io.BytesIO(); wb.save(b); m2 = _break(m, lambda x: x.update(workbook_sha256=X._sha(b.getvalue())))
    with pytest.raises(DeltaRefusal) as ei:
        X.validate_mapping(b.getvalue(), spec, case, name, m2)
    assert "FORMULA_CHANGED" in str(ei.value)
    wb = load_workbook(io.BytesIO(data)); ws = wb[SHEET]; t_ = X.name_targets(data)["fields"][inp].split("!")[1]; ws[t_] = "=2+2"; b = io.BytesIO(); wb.save(b); m3 = _break(m, lambda x: x.update(workbook_sha256=X._sha(b.getvalue())))
    with pytest.raises(DeltaRefusal) as ei:
        X.validate_mapping(b.getvalue(), spec, case, name, m3)
    assert "INPUT_IS_FORMULA" in str(ei.value)
    wb = load_workbook(io.BytesIO(data)); ws = wb[SHEET]; ws[f"{chr(ord('B') + 3)}25"] = "1999-01-01"; b = io.BytesIO(); wb.save(b); m4 = _break(m, lambda x: x.update(workbook_sha256=X._sha(b.getvalue())))
    with pytest.raises(DeltaRefusal) as ei:
        X.validate_mapping(b.getvalue(), spec, case, name, m4)
    assert "PERIOD_ROWS_EDITED" in str(ei.value)


def test_mapping_binds_the_digest_and_bytes(tmp_path):
    d, spec, case, data, name, f = relocated(tmp_path); m = _good(data, spec, case, name, f)
    with pytest.raises(DeltaRefusal) as ei:
        X.validate_mapping(data + b"x", spec, case, name, m)
    assert ei.value.code == "MAPPING_STALE"
    t2 = copy.deepcopy(m); t2["fields"][next(iter(t2["fields"]))]["target"] = "x!A1"
    with pytest.raises(DeltaRefusal) as ei:
        X.validate_mapping(data, spec, case, name, t2)
    assert "digest" in str(ei.value)


def test_fictional_copy_written_only_after_mapping_and_recalculates(tmp_path):
    d, spec, case, data, name, f = relocated(tmp_path)
    m = _good(data, spec, case, name, f); store_r = R.ResearchStore(d.root).save("WB_MAPPING", {"mapping": m, "company": "ZZNR", "thesis_id": YF.MAP_TID}, name="m")
    # direct contract: the mapped workbook is a template-1 workbook; recalc via LibreOffice equals the canonical values
    rc = X.recalc(data, tmp_path / "rc")
    if rc["status"] == "RECALCULATED":
        exp = {}; ev = T.evaluate(spec, case, T.engine_assumptions(spec))
        for r_ in ev["periods"]:
            if not r_.get("checkpoint"):
                exp[f"MARGIN_{X._key(r_['period'])}"] = r_["margin"]
        for k, v in exp.items():
            got = (rc.get("values") or {}).get(k)
            assert got is not None and abs(float(got) - float(v)) < 1e-3, (k, got, v)
    else:
        pytest.skip(f"LibreOffice recalculation not available: {rc['status']}")
    assert (d.root / "workbooks/inbox" / name).read_bytes() == data


def test_mapping_record_cannot_carry_approval(tmp_path):
    d, spec, case, data, name, f = relocated(tmp_path); m = _good(data, spec, case, name, f)
    with pytest.raises(DeltaRefusal):
        R.ResearchStore(d.root).save("WB_MAPPING", {"mapping": m, "approval_id": "copy-123"})


def test_page_prefills_and_saves_in_both_languages(tmp_path):
    d, spec, case, data, name, f = relocated(tmp_path)
    for lang, w_ in (("en", "Cannot use this mapping"), ("fr", "Impossible d’utiliser")):
        h = MV.v_map(d, lang, "ZZNR", {"tid": [YF.MAP_TID], "wb": [name]}, csrf="c").decode(); assert w_ in h and "<form" in h and SHEET.replace("é", "é") in h         # defaults miss the moved period rows, so it says which
    nt = X.name_targets(data); form = {"company": "ZZNR", "tid": YF.MAP_TID, "wb": name}; m = _good(data, spec, case, name, f)
    for n, tg in nt["fields"].items():
        form[f"m_{n}"] = tg
    for k, rw in m["period_rows"].items():
        for fld, tg in rw.items():
            form[f"r_{k}_{fld}"] = tg
    r = MV.save_post(d, form); assert r["kind"] == "WB_MAPPING" and r["is_owner_decision"] is False and r["body"]["mapping"]["mapping_digest"]
    assert not (d.root / "workbooks" / "out").exists() or not list((d.root / "workbooks" / "out").glob("*"))        # saving a mapping writes no workbook


def test_confirmation_binds_the_mapping_and_writes_one_copy(tmp_path):
    """FICTIONAL relocated ZZAE copy (the AEM stand-in) in a synthetic desk: preview → local confirmation → one copy; a revised mapping invalidates the preview."""
    from v9.delta import owner_auth as OA
    root = YF.workbook_root(tmp_path / "w"); d = K.Desk(root / "desk"); (root / "desk" / "FIXTURE_OWNER.txt").write_text("FICTIONAL")
    (so, co), (sn, cn), _c = WV.pair(d, "ZZAE", "ZZAE-T1"); f = X.flows(so, co); tpl = X.make_template(so, co, f["values"], f["periods"], title="FICTIONAL")
    wb = load_workbook(io.BytesIO(tpl)); old = wb["Inputs"]; new = wb.create_sheet(SHEET, 0); move = lambda c: f"{chr(ord(c[0]) + 3)}{int(c[1:]) + 9}"
    for row in old.iter_rows():
        for c in row:
            if c.value is not None:
                new[move(c.coordinate)] = c.value
    for n, dn in list(wb.defined_names.items()):
        sh, ref = next(iter(dn.destinations))
        if sh == "Inputs":
            wb.defined_names[n] = DefinedName(n, attr_text=f"'{SHEET}'!${move(ref.replace('$',''))[0]}${move(ref.replace('$',''))[1:]}")
    wb.remove(old); bio = io.BytesIO(); wb.save(bio); data = bio.getvalue(); name = "Fictif ZZAE déplacé.xlsx"; (d.root / "workbooks/inbox" / name).write_bytes(data)
    nt = X.name_targets(data); ident = nt["period_identity"]["periods"]; rows = {r_["key"]: {"start": f"{SHEET}!{chr(ord('B') + 3 + j)}25", "end": f"{SHEET}!{chr(ord('B') + 3 + j)}26", "measure": f"{SHEET}!{chr(ord('B') + 3 + j)}27"} for j, r_ in enumerate(ident)}
    m = MV.from_form(data, so, co, name, nt["fields"], rows); rs = R.ResearchStore(d.root); rec = rs.save("WB_MAPPING", {"mapping": m, "company": "ZZAE", "thesis_id": "ZZAE-T1"}, name="m")
    cp = WV.copy_preview(d, "ZZAE", "ZZAE-T1", name, None, rec["id"]); assert cp["proposal"]["mapping_digest"] == m["mapping_digest"] and "mapping_contract_digest" in cp["payload"]
    pv = OA.ACTIONS.preview(cp["store"].root, "WORKBOOK_APPROVAL", cp["payload"], request=dict(cp["request"], _instance="inst"))
    r1 = WV.confirm_and_write(d, lambda root_, payload: OA.ACTIONS.confirm(root_, pv["op_id"], payload), "ZZAE", "ZZAE-T1", name, mapping_id=rec["id"], workdir=tmp_path / "rc")
    assert pathlib.Path(r1["copy"]).exists() and (d.root / "workbooks/inbox" / name).read_bytes() == data and r1["original_sha256_after"] == X._sha(data)
    if r1["check"]["status"] not in ("SKIPPED",):
        assert r1["check"]["status"] == "PASS", r1["check"]
    apprs = X.ApprovalStore(WV.folders(d)[1]).approvals(); assert len(apprs) == 1
    r2 = WV.confirm_and_write(d, lambda root_, payload: OA.ACTIONS.confirm(root_, pv["op_id"], payload), "ZZAE", "ZZAE-T1", name, mapping_id=rec["id"], workdir=tmp_path / "rc2")
    assert r2["copy"] == r1["copy"] and len(X.ApprovalStore(WV.folders(d)[1]).approvals()) == 1
    # a revised mapping changes the proposal, so an old pending confirmation cannot be used for it
    m2 = copy.deepcopy(m); m2["fields"]["OPENING"]["scenario"] = "another declared scenario"; m2["mapping_digest"] = X.mapping_digest(m2); rec2 = rs.save("WB_MAPPING", {"mapping": m2, "company": "ZZAE", "thesis_id": "ZZAE-T1"}, parent=rec, name="m")
    cp2 = WV.copy_preview(d, "ZZAE", "ZZAE-T1", name, None, rec2["id"]); assert cp2["proposal"]["proposal_digest"] != cp["proposal"]["proposal_digest"]
    with pytest.raises(DeltaRefusal):
        WV.confirm_and_write(d, lambda root_, payload: OA.ACTIONS.confirm(root_, pv["op_id"], payload), "ZZAE", "ZZAE-T1", name, mapping_id=rec2["id"], workdir=tmp_path / "rc3")


def test_merged_and_hidden_targets_are_refused(tmp_path):
    d, spec, case, data, name, f = relocated(tmp_path); m = _good(data, spec, case, name, f); nt = X.name_targets(data); inp = next(k for k in nt["fields"] if k.startswith("IN_OC_")); cell = nt["fields"][inp].split("!")[1]
    wb = load_workbook(io.BytesIO(data)); ws = wb[SHEET]; next_col = chr(ord(cell[0]) + 1); ws.merge_cells(f"{cell}:{next_col}{cell[1:]}"); b = io.BytesIO(); wb.save(b); m2 = _break(m, lambda x: x.update(workbook_sha256=X._sha(b.getvalue())))
    with pytest.raises(DeltaRefusal) as ei:
        X.validate_mapping(b.getvalue(), spec, case, name, m2)
    assert "CELL_MERGED" in str(ei.value)
    wb = load_workbook(io.BytesIO(data)); ws = wb[SHEET]; ws.row_dimensions[int(cell[1:])].hidden = True; b = io.BytesIO(); wb.save(b); m3 = _break(m, lambda x: x.update(workbook_sha256=X._sha(b.getvalue())))
    with pytest.raises(DeltaRefusal) as ei:
        X.validate_mapping(b.getvalue(), spec, case, name, m3)
    assert "CELL_HIDDEN" in str(ei.value)
