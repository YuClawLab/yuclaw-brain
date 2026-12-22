"""R03-44 (worker ym, fork G1): synthetic workbook desks replacing the real-desk copies in the workbook tests (pytest-free).

workbook_root(tmp)  a practice workspace (v9.delta.practice: fictional ZZNR/ZZCP, desk + research/ledger) written INTO `tmp`
                    (which must be empty), plus what the workbook tests used to take from the real desk:
  * ZZAE-T1 — stands in for the real AEM-T1 workbook example. USD millions, periods 2026Q4 / 2027 / 2028 (opening 500 dated
    2026-09-30), one unrestricted account. Thesis v1 on case v1; thesis v2 on case v2, a SOURCE_CORRECTION of case v1 that changes
    capex (200/1000/1000 -> 250/1050/1050) and cash interest (5/10/10 -> 6/12/12), citing two ledger facts recorded
    PARSER_EXTRACTED (drafts read by a parser, not reviewed). v2 keeps one open research question. A template-1 workbook made
    from v1 sits in workbooks/inbox as WB (the "FICTIONAL customer file"). Hand arithmetic: ym/expected/G1_EXPECTED.md.
  * ZZRB-T1 — stands in for CNQ-T2's re-based horizon: v1 Jul-Jun years (opening 2026-06-30), v2 re-based Oct-Sep (opening
    2026-09-30), v3 a SOURCE_CORRECTION of case v2.
  * ZZNR-T4 — xn's plain_thesis("ZZNR") (CAD, one account): the relocated-mapping stand-in for CNQ-T2.
Everything is fictional and written inside `tmp`; nothing reads, lists or copies the real desk, research or source archive."""
from __future__ import annotations

import json
import pathlib

from v9.delta import changes as C, desk as K, practice as PR, thesis as T, thesis_view as TV, workbook_view as WV, workspace as w
from v9.delta.contracts import MONEY_UNIT
from v9.delta.store import DeltaStore

try:
    import xn_synthetic_fixtures as XN
except ImportError:                                                     # imported as tests.ym_fx_g1 with only the repo root on sys.path
    from tests import xn_synthetic_fixtures as XN

AE, AE_TID = "ZZAE", "ZZAE-T1"
RB, RB_TID = "ZZRB", "ZZRB-T1"
MAP_TID = "ZZNR-T4"
WB = "ZZAE_thesis_inputs_FICTIONAL_customer.xlsx"
LABEL = PR.LABEL + " (R03-44 ym workbook fixture)"
FACT_CAPEX = "fact:ZZAE:guidance.capex.fictional"
FACT_INT = "fact:ZZAE:notes.interest.fictional"
AE_KEYS = ["2026Q4", "2027", "2028"]
AE_V1 = {"capex": ["200", "1000", "1000"], "interest": ["5", "10", "10"]}
AE_V2 = {"capex": ["250", "1050", "1050"], "interest": ["6", "12", "12"]}
EXPECTED_NEW = {"Inputs!B11": "250", "Inputs!C11": "1050", "Inputs!D11": "1050", "Inputs!B12": "6", "Inputs!C12": "12", "Inputs!D12": "12"}
COMPANIES = {AE: "Aurora Example Mines (fictional)", RB: "Rebased Basin Energy (fictional)"}


def _by(keys, vals):
    return dict(zip(keys, vals))


def _ae_case(version: int, *, revision: dict | None = None) -> dict:
    keys = AE_KEYS
    c = {"schema": w.CASE_SCHEMA, "entity": AE, "label": LABEL, "as_of": "2026-11-05", "unit": "USD millions; million shares", "version": version,
         "periods": [{"key": k, "from": k} for k in keys], "window_years": keys, "window_choices": keys, "currency": {"reporting": "USD"},
         "shares": {"observations": [], "baseline": {"value": "100", "what": "fictional"}},
         "obligations": [{"key": "notes", "kind": "scheduled", "label": {"en": "Fictional senior notes", "fr": "Billets de premier rang fictifs"}, "opening_principal": "200",
                          "schedule": _by(keys, ["0", "100", "100"]), "basis": "fictional", "evidence": []}],
         "interest": {"by_period": {k: {"reference": "0"} for k in keys}, "basis": "fictional: the cash-interest line carries the note coupons"},
         "cash": {"reported": []},
         "accounts": [{"key": "operations", "kind": "unrestricted", "label": {"en": "Usable cash", "fr": "Trésorerie utilisable"}, "uses": {"en": "any purpose", "fr": "tout usage"},
                       "opening": {"value": "500", "date": "2026-09-30"}}],
         "long_obligations": [], "limitations": [{"en": LABEL, "fr": LABEL}], "case_digest": None}
    if revision:
        c["revision"] = revision
        c["capital_bridge"] = {"rows": [{"source": {"fact_id": FACT_CAPEX, "url": "https://fictional.invalid/zzae/q3.htm", "quote": "capital spending guidance (fictional)", "available_at": "2026-11-05T00:00:00Z"}}]}
        c["instruments"] = {"fact_refs": [FACT_INT]}
    return c


def _ae_spec(case: dict, vals: dict) -> dict:
    keys = AE_KEYS
    base = {"opening_usable_cash": "500", "operating_cash": _by(keys, ["300", "1200", "1200"]), "capex": _by(keys, vals["capex"]),
            "interest_override": _by(keys, vals["interest"]), "distributions": _by(keys, ["10", "10", "10"])}
    s = {"schema": T.SPEC_SCHEMA, "template": "funds_cover", "entity": AE, "currency": "USD", "unit": "USD millions", "case": {"entity": AE, "version": case["version"], "digest": w.digest(case)},
         "from": keys[0], "through": keys[-1], "operator": ">=", "threshold": "0", "financing_policy": "NO_NEW_FINANCING_INFLOWS", "base": base,
         "origins": [{"path": p, "origin": "ASSUMPTION", "note": LABEL} for p in base], "label": LABEL, "version": 1, "status": "DRAFT",
         "domain": {"axes": [], "max_evaluations": 10}, "alternatives": [],
         "unknowns": [{"id": "U-capex-2028", "question": "Does the fictional 2028 capex plan include the mill expansion?", "affects": "usable cash 2028", "source_to_seek": "a fictional capital plan",
                       "resolves_when": "the fictional plan is published", "candidates": [{"label": "capex 1050 (fictional plan)", "changes": [{"op": "set", "paths": ["capex.2028"], "value": "1050"}]},
                                                                                            {"label": "capex 1150 (fictional expansion)", "changes": [{"op": "set", "paths": ["capex.2028"], "value": "1150"}]}]}]}
    s["spec_digest"] = T.spec_digest(s); T.validate(s, case)
    return s


def _rb_case(version: int, opening_date: str, opening: str, *, revision: dict | None = None) -> dict:
    keys = ["Y1", "Y2"]
    c = {"schema": w.CASE_SCHEMA, "entity": RB, "label": LABEL, "as_of": opening_date, "unit": "CAD millions; million shares", "version": version,
         "periods": [{"key": k, "from": k} for k in keys], "window_years": keys, "window_choices": keys, "currency": {"reporting": "CAD"},
         "shares": {"observations": [], "baseline": {"value": "100", "what": "fictional"}},
         "obligations": [{"key": "ltd", "kind": "scheduled", "label": {"en": "Fictional term debt", "fr": "Dette à terme fictive"}, "opening_principal": "300",
                          "schedule": {"Y1": "150", "Y2": "150"}, "basis": "fictional", "evidence": []}],
         "interest": {"by_period": {k: {"reference": "0"} for k in keys}, "basis": "fictional: no interest"}, "cash": {"reported": []},
         "accounts": [{"key": "operations", "kind": "unrestricted", "label": {"en": "Usable cash", "fr": "Trésorerie utilisable"}, "uses": {"en": "any purpose", "fr": "tout usage"},
                       "opening": {"value": opening, "date": opening_date}}],
         "long_obligations": [], "limitations": [{"en": LABEL, "fr": LABEL}], "case_digest": None}
    if revision:
        c["revision"] = revision
    return c


def _rb_spec(case: dict, opening: str) -> dict:
    keys = ["Y1", "Y2"]
    base = {"opening_usable_cash": opening, "operating_cash": {"Y1": "200", "Y2": "200"}, "capex": {"Y1": "50", "Y2": "50"}, "interest_override": {"Y1": "0", "Y2": "0"}}
    s = {"schema": T.SPEC_SCHEMA, "template": "funds_cover", "entity": RB, "currency": "CAD", "unit": "CAD millions", "case": {"entity": RB, "version": case["version"], "digest": w.digest(case)},
         "from": "Y1", "through": "Y2", "operator": ">=", "threshold": "0", "financing_policy": "NO_NEW_FINANCING_INFLOWS", "base": base,
         "origins": [{"path": p, "origin": "ASSUMPTION", "note": LABEL} for p in base], "label": LABEL, "version": 1, "status": "DRAFT",
         "domain": {"axes": [], "max_evaluations": 10}, "alternatives": [], "unknowns": []}
    s["spec_digest"] = T.spec_digest(s); T.validate(s, case)
    return s


def _fact(fid, metric, value, quote) -> dict:
    return {"fact_id": fid, "entity": AE, "metric": metric, "period": {"label": "FY2026", "type": "FY", "start": None, "end": None}, "epistemic": "OBSERVED",
            "value": value, "unit": MONEY_UNIT, "currency": "USD", "source_id": "src:zzae-q3-fictional", "source_version": 1, "locator": {"quote": quote},
            "available_at": "2026-11-05T00:00:00Z", "observed_at": "2026-11-05T00:00:00Z", "support_review_status": "PARSER_EXTRACTED"}


def _add_companies(desk_dir: pathlib.Path):
    p = desk_dir / "DESK.json"; meta = json.loads(p.read_text())
    for t, n in COMPANIES.items():
        meta["companies"][t] = {"name": n, "pool": "practice", "files_dir": f"c/{t}", "coverage": {"state": "IDENTITY_ONLY", "detail": {"en": PR.LABEL, "fr": PR.LABEL}},
                                "freshness": {"label": {"en": "practice", "fr": "exercice"}}, "latest_filing": None}
        meta["pools"]["practice"].append(t); (desk_dir / "c" / t).mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(meta, ensure_ascii=False))


def workbook_root(tmp) -> pathlib.Path:
    """Build the synthetic workbook workspace in `tmp` (empty). Returns `tmp` as a Path: tmp/desk, tmp/research/ledger, as the old
    isolated copies were laid out."""
    root = pathlib.Path(tmp); PR.init(root); desk_dir = root / "desk"; _add_companies(desk_dir)
    d = K.Desk(desk_dir); st = TV.store_for(d)
    led = DeltaStore(root / "research/ledger")
    led.put("Fact", _fact(FACT_CAPEX, "capex", "1050", "capital spending guidance 1,050 (fictional)"), op_id="ym-g1:fact:capex")
    led.put("Fact", _fact(FACT_INT, "cash_interest", "12", "interest on the fictional notes 12"), op_id="ym-g1:fact:interest")
    # ZZAE-T1 v1 -> v2 (a source correction of case v1)
    c1 = _ae_case(1); s1 = _ae_spec(c1, AE_V1); st.save_case(c1); st.save(s1, thesis_id=AE_TID, note=LABEL)
    data, _ct, _fn = WV.template_file(d, "en", AE, {"tid": [AE_TID], "v": ["1"]}); (desk_dir / "workbooks/inbox" / WB).write_bytes(data)
    c2 = _ae_case(2, revision={"kind": "SOURCE_CORRECTION", "corrects_version": 1, "en": "FICTIONAL correction: capex guidance and note interest restated", "fr": "Correction FICTIVE : prévisions d’investissement et intérêts retraités"})
    upd = [{"path": f"{fld}.{k}", "value": v, "origin": {"origin": "ASSUMPTION", "path": f"{fld}.{k}", "note": "FICTIONAL"}} for fld, key in (("capex", "capex"), ("interest_override", "interest")) for k, v in zip(AE_KEYS, AE_V2[key])]
    C.intake(desk_dir, AE_TID, c2, note="FICTIONAL source correction", spec_updates=upd)
    # ZZRB-T1 v1 (Jul-Jun) -> v2 (re-based Oct-Sep) -> v3 (correction of case v2)
    r1 = _rb_case(1, "2026-06-30", "400"); st.save_case(r1); st.save(_rb_spec(r1, "400"), thesis_id=RB_TID, note=LABEL)
    r2 = _rb_case(2, "2026-09-30", "420"); st.save_case(r2); st.save(_rb_spec(r2, "420"), thesis_id=RB_TID, note=LABEL + " re-based to October-September")
    r3 = _rb_case(3, "2026-09-30", "430", revision={"kind": "SOURCE_CORRECTION", "corrects_version": 2, "en": "FICTIONAL correction of the opening balance", "fr": "Correction FICTIVE du solde d’ouverture"})
    C.intake(desk_dir, RB_TID, r3, note="FICTIONAL correction", spec_updates=[{"path": "opening_usable_cash", "value": "430", "origin": {"origin": "ASSUMPTION", "path": "opening_usable_cash", "note": "FICTIONAL"}}])
    # ZZNR-T4: the relocated-mapping stand-in (CAD, one account)
    mc, ms = XN.plain_thesis("ZZNR"); st.save_case(mc); st.save(ms, thesis_id=MAP_TID, note="fictional mapping stand-in")
    return root


def desk(root) -> K.Desk:
    return K.Desk(pathlib.Path(root) / "desk")


def copy_of(root, name: str) -> pathlib.Path:
    """A second independent synthetic workspace beside `root` (never a copy of anything real)."""
    other = pathlib.Path(root).parent / name; other.mkdir()
    return workbook_root(other)


__all__ = ["workbook_root", "desk", "copy_of", "WB", "AE", "AE_TID", "RB", "RB_TID", "MAP_TID", "EXPECTED_NEW", "FACT_CAPEX", "FACT_INT"]
