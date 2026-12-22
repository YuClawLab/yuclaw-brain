"""R03-44 worker ym (order §24): synthetic stand-ins for tests that read or copied the real desk (pytest-free; unittest and pytest).

Everything here is FICTIONAL and written inside the caller's temporary folder, on top of a practice workspace (v9.delta.practice:
issuers ZZNR, ZZCP and funds ZZEF/ZZSW/ZZPT do not exist). No path reaches the real desk, research, source archive or inbox.
Hand arithmetic for every value is in run/v10/evidence_r0344_*/ym/expected/G5_EXPECTED.md.

watch_root(tmp)    the stand-in for the isolated copy test_v10_routing_v2.py / test_v10_impact.py made of the real desk: two theses of
                   one company sharing one case (ZZNR-W1, ZZNR-W2 play CNQ-T1 / CNQ-T2) whose opening balance mirrors the archived
                   fictional Q3 report, /2 routing rules (statements, dividend, MD&A), the kept /1 rules file, an archived fictional
                   dividend notice, three notebooks, an independent control (ZZCP-T1 plays AEM-T1), review rules for ZZNR-W2.
review_desk(tmp)   stored review overlay + typed routing requests (test_v10_routing.py journey).
version_desk(tmp)  recorded thesis versions for comparisons and change cards (test_v10_bridge.py, test_v10_changes.py).
"""
from __future__ import annotations

import copy
import hashlib
import json
import pathlib

from v9.delta import desk as K, notebook as N, practice as PR, research as R, thesis as T, thesis_view as TV, workspace as w

FS_URL = PR.DOCS["zznr_q3.htm"][0]                                      # https://fictional.invalid/zznr/q3.htm (archived in the practice tree)
FS_ORIG = "zznr_q3_rev.htm"                                              # the LATEST archived copy at FS_URL (practice also keeps zznr_q3.htm, retrieved earlier)
FS_FIRST = "zznr_q3.htm"
VARIANT_RETRIEVED, VARIANT_AVAILABLE = "2026-11-22T12:00:00Z", "2026-11-22T11:00:00Z"   # after the latest archived copy (2026-11-21T01:00Z)
SRC_DIR = PR.SRC                                                          # v10/sources/practice_r0313
DIV_URL = "https://fictional.invalid/zznr/dividend-2026-11.htm"
DIV_DIR = "v10/sources/zz_dividend_r0344"
DIV_ORIG = "notice.htm"
MDA_URL = "https://fictional.invalid/zznr/q3-mda.htm"
BANNER = b"<p>FICTIONAL TEST VARIANT \xe2\x80\x94 isolated R03-44 fixture, not a company document.</p>"
CASH_ROW = b"<tr><td>Cash and cash equivalents</td><td>80</td></tr>"
TIDS = ("ZZNR-W1", "ZZNR-W2")
CONTROL = "ZZCP-T1"
PATTERN = r"Cash and cash equivalents ([\d,]+)"
DIV_PATTERN = r"quarterly dividend of C\$([\d.]+) per share"
V1_RULES_BYTES = (json.dumps({"schema": "yuclaw.watch-source-rules/1", "note": "FICTIONAL /1 rules kept after the /2 migration (R03-44 fixture)", "rules": [
    {"rule_id": "ZZNR-Q3-2026-FS", "entity": "ZZNR", "thesis_ids": list(TIDS), "source_url": FS_URL, "title": "fictional Q3 statements", "case_as_of": "2026-11-05",
     "fields": [{"path": "accounts.0.opening.value", "pattern": PATTERN, "unit": "CAD millions", "period": "POINT 2026-09-30"}]}]}, indent=1, sort_keys=True) + "\n").encode()


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def div_html(amount: str = "0.625") -> bytes:
    return ("<!doctype html><html lang=en><meta charset=utf-8><title>Northern Resources dividend notice (fictional)</title>"
            f"<body><p>FICTIONAL PRACTICE DOCUMENT.</p><p>The board declared a quarterly dividend of C${amount} per share, payable January 5, 2027.</p>"
            "<p>Not an issuer document.</p></body></html>").encode()


def catalog() -> dict:
    """The practice catalog re-issued with XTSE/CAD listing ids (notebooks accept only TSX/CAD lines) plus ZZLT, a fictional fund with
    ordinary holdings AND a sponsor 'underlying holdings' table (the look-through basis). Weights: ZZSW reference ZZNR 20.00;
    ZZLT ordinary ZZNR 4.50, ZZCP 3.00, held fund 40.00, other 52.50; ZZLT underlying ZZNR 7.25, other 92.75."""
    cat = PR.catalog()
    for t in cat["etfs"]:
        cat["etfs"][t]["listing_id"] = f"XTSE:{t}:CAD"
    cat["etfs"]["ZZLT"] = {"schema": "yuclaw.etf.card/1", "ticker": "ZZLT", "listing_id": "XTSE:ZZLT:CAD", "sponsor": "Fictional Fund Sponsor", "pool": "practice", "exposure": "Fictional fund of funds",
                           "structure": "physical_equity", "trading_currency": "CAD", "fees": [], "observations": [],
                           "holdings": {"as_of": "2026-10-30", "completeness": "COMPLETE", "weight_total": "100", "rows": [
                               {"ticker": "ZZNR", "name": "NORTHERN RESOURCES", "asset_class": "Equity", "weight": "4.50"},
                               {"ticker": "ZZCP", "name": "COMPUTE PARTNERS", "asset_class": "Equity", "weight": "3.00"},
                               {"ticker": None, "name": "ZZ HELD FUND (fictional)", "asset_class": "Investment fund", "weight": "40.00"},
                               {"ticker": None, "name": "OTHER LINES (fictional)", "asset_class": "Equity", "weight": "52.50"}]},
                           "underlying_holdings": {"as_of": "2026-10-30", "completeness": "PARTIAL", "weight_total": "7.25", "rows": [
                               {"ticker": "ZZNR", "name": "NORTHERN RESOURCES", "asset_class": "Equity", "weight": "7.25"}]}}
    return cat


def _write_catalog(desk_root, name="CATALOG_v2.json") -> dict:
    cat = catalog(); root = pathlib.Path(desk_root)
    (root / "canada" / name).write_text(json.dumps(cat, ensure_ascii=False)); (root / "canada/CURRENT.txt").write_text(name + "\n")
    return cat


def _unknown(uid, question, path, values, labels):
    return {"id": uid, "question": question, "affects": "usable cash 2027", "source_to_seek": "a fictional filing", "resolves_when": "the fictional filing is archived",
            "candidates": [{"label": lb, "changes": [{"op": "set", "paths": [path], "value": v}]} for v, lb in zip(values, labels)]}


def _case(entity, ccy, *, opening, opening_date, cutoff, debt=("150", "150"), sources=(), label_suffix="", periods=("2027", "2028")):
    yrs = list(periods)
    c = {"schema": w.CASE_SCHEMA, "entity": entity, "label": PR.LABEL + label_suffix, "as_of": cutoff, "information_cutoff": cutoff, "unit": f"{ccy} millions; million shares", "version": 1,
         "periods": [{"key": y, "from": y} for y in yrs], "window_years": yrs, "window_choices": yrs, "currency": {"reporting": ccy},
         "shares": {"observations": [], "baseline": {"value": "100", "what": "fictional"}},
         "obligations": [{"key": "note", "kind": "scheduled", "label": {"en": "Fictional note payments", "fr": "Paiements fictifs de billet"}, "opening_principal": str(sum(int(x) for x in debt)),
                          "schedule": dict(zip(yrs, debt)), "basis": "fictional", "evidence": []}],
         "interest": {"by_period": {y: {"reference": "0"} for y in yrs}, "basis": "fictional: no interest"}, "cash": {"reported": []},
         "accounts": [{"key": "operations", "kind": "unrestricted", "label": {"en": "Usable cash", "fr": "Trésorerie utilisable"}, "uses": {"en": "any purpose", "fr": "tout usage"},
                       "opening": {"value": opening, "date": opening_date}}],
         "long_obligations": [], "limitations": [{"en": PR.LABEL, "fr": PR.LABEL}], "sources": list(sources), "case_digest": None}
    return c


def _spec(entity, ccy, case, *, opening, oc=("100", "400"), capex=("0", "180"), interest=("0", "0"), dist=None, frm=None, through=None, unknowns=(), source_origin=None, label=""):
    yrs = case["window_years"]
    base = {"opening_usable_cash": opening, "operating_cash": dict(zip(yrs, oc)), "capex": dict(zip(yrs, capex)), "interest_override": dict(zip(yrs, interest))}
    if dist:
        base["distributions"] = dict(zip(yrs, dist))
    origins = [({"path": p, **source_origin} if (p == "opening_usable_cash" and source_origin) else {"path": p, "origin": "ASSUMPTION", "note": PR.LABEL}) for p in base]
    s = {"schema": T.SPEC_SCHEMA, "template": "funds_cover", "entity": entity, "currency": ccy, "unit": f"{ccy} millions", "case": {"entity": entity, "version": case["version"], "digest": w.digest(case)},
         "from": frm or yrs[0], "through": through or yrs[-1], "operator": ">=", "threshold": "0", "financing_policy": "NO_NEW_FINANCING_INFLOWS", "base": base, "origins": origins,
         "label": PR.LABEL + label, "version": 1, "status": "DRAFT", "domain": {"axes": [], "max_evaluations": 10}, "alternatives": [], "unknowns": list(unknowns)}
    s["spec_digest"] = T.spec_digest(s); T.validate(s, case)
    return s


def _resign(s, case=None):
    s = copy.deepcopy(s)
    if case is not None:
        s["case"] = {"entity": case["entity"], "version": case["version"], "digest": w.digest(case)}
    s.pop("spec_digest", None); s.pop("parent_digest", None); s["spec_digest"] = T.spec_digest(s)
    return s


def rules_v2() -> dict:
    fs = {"rule_id": "ZZNR-Q3-2026-FS", "version": 2, "entity": "ZZNR", "thesis_ids": list(TIDS), "source_url": FS_URL, "document_family": "interim financial statements",
          "title": "Northern Resources Q3 statements (fictional)", "case_as_of": "2026-11-05", "available_at": "2026-11-05T12:00:00Z",
          "fields": [{"path": "accounts.0.opening.value", "metric": "cash", "measure": "POINT_IN_TIME", "unit": "CAD millions", "scale": "1", "observation": "2026-09-30", "period": "POINT 2026-09-30",
                      "recompute": "DRAFT", "spec_path": "opening_usable_cash", "pattern": PATTERN}]}
    dv = {"rule_id": "ZZNR-2026-11-DIVIDEND", "version": 2, "entity": "ZZNR", "thesis_ids": list(TIDS), "source_url": DIV_URL, "document_family": "dividend notice",
          "title": "Northern Resources dividend notice (fictional)", "case_as_of": "2026-11-05", "available_at": "2026-11-05T21:00:00Z",
          "fields": [{"path": "dividends.evidence.0.value", "metric": "dividend per share", "measure": "DECLARATION", "unit": "CAD per share", "scale": "1", "observation": "2026-11-05", "period": "DECLARED 2026-11-05",
                      "recompute": "ABSTAIN_DERIVED", "derived_dependents": ["distributions"], "pattern": DIV_PATTERN}]}
    md = {"rule_id": "ZZNR-Q3-2026-MDA", "version": 2, "entity": "ZZNR", "thesis_ids": list(TIDS), "source_url": MDA_URL, "document_family": "management discussion",
          "title": "Northern Resources Q3 MD&A (fictional)", "case_as_of": "2026-11-05", "available_at": "2026-11-05T12:00:00Z",
          "fields": [{"path": "obligations.0.schedule.Y1", "metric": "scheduled principal", "measure": "DURATION", "unit": "CAD millions", "scale": "1", "observation": "Y1", "period": "Y1",
                      "recompute": "DRAFT", "pattern": r"principal due in Y1 of \$([\d,]+) million"}]}
    return {"schema": "yuclaw.watch-source-rules/2", "rules": [fs, dv, md]}


def watch_case(doc_sha: str) -> dict:
    q3 = PR._citation(FS_URL, doc_sha, "Cash and cash equivalents 80", "80", "CAD_million")
    c = _case("ZZNR", "CAD", opening="80", opening_date="2026-09-30", cutoff="2026-11-05", periods=("Y1", "Y2"),       # Y1 starts the day after the opening balance date
              sources=[{"title": "Northern Resources Q3 statements (fictional)", "url": FS_URL, "available_at": "2026-11-05T12:00:00Z", "retrieved_at": "2026-11-06T01:00:00Z", "sha256": doc_sha}])
    c["accounts"][0]["opening"]["evidence"] = q3
    c["dividends"] = {"declared_at_cutoff": "fictional quarterly dividend of C$0.625 per share", "evidence": [{"value": "0.625", "url": DIV_URL, "quote": "quarterly dividend of C$0.625 per share"}]}
    return c


def watch_specs(case) -> dict:
    src = {"origin": "SOURCE", "ref": FS_URL, "as_of": "2026-09-30", "quote": "Cash and cash equivalents 80"}
    unk = [_unknown("U-capex", "What is Y1 capex?", "capex.Y1", ["0", "50", "100"], ["capex 0 (fictional plan)", "capex 50 (fictional guidance)", "capex 100 (fictional high case)"]),
           _unknown("U-ocbase", "Which operating-cash base applies to Y1?", "operating_cash.Y1", ["100", "60"], ["full-year base (fictional)", "nine-month base (fictional)"])]
    return {"ZZNR-W1": _spec("ZZNR", "CAD", case, opening="80", source_origin=src, label=" (W1: no distributions)"),
            "ZZNR-W2": _spec("ZZNR", "CAD", case, opening="80", dist=("10", "10"), source_origin=src, unknowns=unk, label=" (W2: distributions 10/10)")}


def watch_root(tmp) -> pathlib.Path:
    """Returns the root R (R/desk, R/research/ledger, R/inbox, R/receipts, R/fixture_sources, R/v10/sources). Values: G5_EXPECTED.md."""
    root = pathlib.Path(tmp) / "w"; PR.init(root); desk = root / "desk"; d = K.Desk(desk); st = TV.store_for(d)
    cat = _write_catalog(desk)
    doc_sha = _sha((root / SRC_DIR / FS_FIRST).read_bytes())
    dd = root / DIV_DIR; dd.mkdir(parents=True); b = div_html(); (dd / DIV_ORIG).write_bytes(b)
    (dd / "FETCH.json").write_text(json.dumps({"documents": [{"name": DIV_ORIG, "url": DIV_URL, "status": "RETRIEVED", "sha256": _sha(b), "retrieved_at": "2026-11-06T01:00:00Z", "available_at": "2026-11-05T21:00:00Z"}]}))
    case = watch_case(doc_sha); st.save_case(case)
    for tid, s in watch_specs(case).items():
        st.save(s, thesis_id=tid, note=PR.LABEL)
    for p in ("inbox", "receipts", "fixture_sources"):
        (root / p).mkdir()
    ch = desk / "changes"; ch.mkdir(exist_ok=True)
    (ch / "watch_config.json").write_text(json.dumps({"inbox": "../inbox", "receipts": "../receipts", "evidence_roots": ["../v10/sources", "../fixture_sources"]}))
    (ch / "source_rules.json").write_text(json.dumps(rules_v2(), indent=1) + "\n")
    (ch / "source_rules.v1.3rules.json").write_bytes(V1_RULES_BYTES)
    nst = N.NotebookStore(desk / "notebooks")
    bind = lambda *tids: {t: {"version": st.get(t)["version"], "spec_digest": st.get(t)["spec_digest"]} for t in tids}
    for funds in ([("ZZEF", "100")], [("ZZSW", "50"), ("ZZLT", "50")], [("ZZEF", "60"), ("ZZSW", "40")]):
        nst.save({"schema": N.SCHEMA, "funds": [{"ticker": t, "weight": x} for t, x in funds], "declared_total": "100", "bindings": bind("ZZNR-W2", CONTROL),
                  "catalog": {"file": "CATALOG_v2.json"}}, cat)
    return root


def variant(root, name, fn, url=FS_URL, orig=None, retrieved=VARIANT_RETRIEVED, avail=VARIANT_AVAILABLE) -> str:
    """A FICTIONAL same-URL variant of an archived fictional document, stored in R/fixture_sources/<name> with its own fetch log."""
    root = pathlib.Path(root); orig = orig or ((root / SRC_DIR / FS_ORIG) if url == FS_URL else (root / DIV_DIR / DIV_ORIG))
    b = fn(orig.read_bytes()); b = b.replace(b"<body", BANNER + b"<body", 1) if b"<body" in b else BANNER + b
    d = root / "fixture_sources" / name; d.mkdir()
    (d / "doc.htm").write_bytes(b)
    (d / "FETCH.json").write_text(json.dumps({"documents": [{"name": "doc.htm", "url": url, "status": "RETRIEVED", "sha256": _sha(b), "retrieved_at": retrieved, "available_at": avail}]}))
    return _sha(b)


def cash(b: bytes, new: str = "60") -> bytes:
    assert b.count(CASH_ROW) == 1
    return b.replace(CASH_ROW, CASH_ROW.replace(b">80<", f">{new}<".encode()))


def archived_shas(root) -> list:
    """Every archived copy at FS_URL before the fixture variants (sorted): what a variant supersedes."""
    return sorted(_sha((pathlib.Path(root) / SRC_DIR / n).read_bytes()) for n in (FS_FIRST, FS_ORIG))


def deliver(root, fid, url, **kw):
    from v9.delta import watch_adapter as WA
    root = pathlib.Path(root)
    b = json.dumps({"schema": "yuclaw.private-watch-report/1", "observed_at": "2026-11-06T12:00:00Z", "coverage": "FICTIONAL R03-44 fixture report",
                    "findings": [{"id": fid, "source": url, "fact": "FICTIONAL fixture finding", "decision": "TEST", "publication_date": "2026-11-06", "event_date": "2026-11-06"}]}).encode()
    (root / "inbox" / f"report-{_sha(b)}.json").write_bytes(b)
    out = WA.import_reports(root / "desk", **kw)
    return next((f for r in out["reports"] for f in r.get("findings", []) if f.get("finding_id") == fid), {}), out


def review_patch(*tids):
    """unittest.mock patch adding fictional thesis ids to review_view.THESES (the product lists the real review theses by id)."""
    from unittest import mock
    from v9.delta import review_view as RV
    return mock.patch.object(RV, "THESES", tuple(RV.THESES) + tuple(tids))


# ---------------------------------------------------------------- review journey (test_v10_routing.py)
SPAN_P = {"type": "FY", "label": "FY2027"}


def review_desk(tmp):
    """A practice desk with ZZNR-T1 v2 carrying U-capex (two readings) and ZZCP-T6 carrying U-fcd (a question whose answer is not
    in the stored options); desk/review/overlay.json and desk/review/routes.json hold the stored typed routing requests (no provider)."""
    from v9.delta import routing as RT
    root = pathlib.Path(tmp) / "w"; PR.init(root); d = K.Desk(root / "desk"); st = TV.store_for(d)
    s = json.loads(json.dumps(st.get("ZZNR-T1")["spec"]))
    s["unknowns"] = [_unknown("U-capex", "What is 2027 capex?", "capex.2027", ["0", "20"], ["capex 0 (fictional)", "capex 20 (fictional)"])]
    st.save(_resign(s), thesis_id="ZZNR-T1", note="fictional open question")
    cp = json.loads(json.dumps(st.get("ZZCP-T1")["spec"]))
    cp["unknowns"] = [{"id": "U-fcd", "question": "When is the fictional facility's first drawdown?", "affects": "usable cash 2027", "source_to_seek": "a fictional facility agreement",
                       "resolves_when": "the fictional agreement is archived", "candidates": [{"label": "drawdown 0", "changes": [{"op": "set", "paths": ["capex.2027"], "value": "0"}]}]}]
    st.save(_resign(cp), thesis_id="ZZCP-T6", note="fictional open question")
    sha = PR._sha(PR.DOCS["zznr_q3.htm"][3])
    opt = lambda i, label, value, unit, measure: {"id": i, "label": label, "value": value, "unit": unit, "period": SPAN_P, "measure": measure}
    req = lambda opts, measure, entity="ZZNR", unit="CAD millions": RT.request("SELECT_METRIC_SPAN", source_digest=sha, source_available_at="2026-11-05T12:00:00Z", cutoff="2026-11-05T12:00:00Z",
                                                                                entity=entity, unit=unit, period=SPAN_P, criteria={"measure": measure}, options=opts)
    routes = {"ZZNR-T1:U-capex": [req([opt("s-capex", "capital expenditures 2027", "20", "CAD millions", "capital expenditures"),
                                       opt("s-other", "decommissioning payments", "5", "CAD millions", "decommissioning")], "capital expenditures"),
                                  req([opt("s-plan", "capital plan 2027", "20", "CAD millions", "capital expenditures"),
                                       opt("s-budget", "capital budget 2027", "25", "CAD millions", "capital expenditures")], "capital expenditures")],
              "ZZCP-T6:U-fcd": [req([opt("s-cash", "cash and cash equivalents", "50", "USD millions", "cash")], "first drawdown", entity="ZZCP", unit="USD millions")]}
    rv = d.root / "review"; rv.mkdir(exist_ok=True)
    (rv / "routes.json").write_text(json.dumps({"schema": "yuclaw.review-routes/1", "label": PR.LABEL, "requests": routes}, indent=1))
    (rv / "overlay.json").write_text(json.dumps({"label": PR.LABEL, "items": {"ZZNR-T1:U-capex": {"metric": "capital expenditures"}, "ZZCP-T6:U-fcd": {"metric": "first drawdown"}}}, indent=1))
    return d


# ---------------------------------------------------------------- recorded versions (test_v10_bridge.py, test_v10_changes.py)
def version_desk(tmp):
    """ZZAE-T1 v1..v4 (a same-cutoff correction, then label edits; card CH-1 spans v1 → v4), ZZAE-T1-replay v1/v2 (a later disclosure
    that also extends the horizon; replay attribution file), ZZNR-R v1/v2 (re-based Y1/Y2 horizon), ZZCF-T1-hold v1..v4 (a later
    disclosure, a label edit, a method extension with the same answer), and a notebook binding ZZAE-T1-replay next to ZZNR-T1.
    Values: G5_EXPECTED.md."""
    from v9.delta import changes as C
    root = pathlib.Path(tmp) / "w"; PR.init(root); desk = root / "desk"; d = K.Desk(desk); st = TV.store_for(d)
    cat = _write_catalog(desk)
    # ZZAE-T1: v1 → v2 is a correction at the same cutoff (capex 100 → 40, interest 0 → 2, obligation label corrected)
    a1 = _case("ZZAE", "USD", opening="120", opening_date="2026-09-30", cutoff="2026-11-05"); st.save_case(a1)
    sa1 = _spec("ZZAE", "USD", a1, opening="120", capex=("100", "180"), label=" (ZZAE-T1)"); st.save(sa1, thesis_id="ZZAE-T1", note=PR.LABEL)
    a2 = copy.deepcopy(a1); a2["obligations"][0]["label"] = {"en": "Fictional note payments (corrected label)", "fr": "Paiements fictifs de billet (libellé corrigé)"}
    a2["version"] = 2; a2["revision"] = {"kind": "CORRECTION", "corrects_version": 1, "en": "FICTIONAL correction at the same cutoff"}; st.save_case(a2)
    sa2 = _spec("ZZAE", "USD", a2, opening="120", capex=("40", "180"), interest=("2", "0"), label=" (ZZAE-T1)"); st.save(sa2, thesis_id="ZZAE-T1", note="fictional correction")
    for n in (3, 4):
        st.save(_resign(dict(sa2, label=sa2["label"] + f" — label edit {n}")), thesis_id="ZZAE-T1", note="fictional label edit")
    C.ChangeStore(desk / "changes").save(C.card(desk, "ZZAE-T1", 1, 4))
    # ZZAE-T1-replay: a later disclosure (opening 120 → 80) with a horizon extended from 2027 to 2028
    r1 = _case("ZZAE", "USD", opening="120", opening_date="2026-09-30", cutoff="2026-11-05", label_suffix=" (replay)"); st.save_case(r1)
    st.save(_spec("ZZAE", "USD", r1, opening="120", through="2027", label=" (ZZAE-T1-replay)"), thesis_id="ZZAE-T1-replay", note=PR.LABEL)
    r2 = copy.deepcopy(r1); r2["accounts"][0]["opening"] = {"value": "80", "date": "2026-12-31"}; r2["information_cutoff"] = r2["as_of"] = "2027-02-15"; r2["version"] = 2; st.save_case(r2)
    sr2 = _spec("ZZAE", "USD", r2, opening="80", through="2028", label=" (ZZAE-T1-replay)")
    sr2 = st.save(sr2, thesis_id="ZZAE-T1-replay", note="fictional later disclosure")["spec"]          # the journal's own digest (it records the parent)
    rp = desk / "theses/replays"; rp.mkdir(parents=True, exist_ok=True)
    (rp / "ZZAE-T1-replay.json").write_text(json.dumps({"label": PR.LABEL, "specs": [sr2["spec_digest"]],
                                                        "attribution": {"steps": [{"step": "opening cash 120 → 80 (fictional)", "contribution": {"2027": "-40", "2028": "-40"}}],
                                                                        "total": {"2027": "-40", "2028": "-40"}}}))      # per period end, as the readers expect
    # ZZNR-R: the same relative horizon (Y1, Y2) re-based on a later opening balance date
    for v, od in ((1, "2026-06-30"), (2, "2026-09-30")):
        c = _case("ZZNR", "CAD", opening="80", opening_date=od, cutoff="2026-11-05" if v == 2 else "2026-08-06", periods=("Y1", "Y2")); c["version"] = v; st.save_case(c)
        st.save(_spec("ZZNR", "CAD", c, opening="80", label=" (ZZNR-R)"), thesis_id="ZZNR-R", note="fictional re-based horizon")
    # ZZCF-T1-hold: v1 → v2 later disclosure; v3 label edit; v4 method extension (obligation label only, same answer)
    h1 = _case("ZZCF", "USD", opening="120", opening_date="2026-09-30", cutoff="2026-11-05", label_suffix=" (hold)"); st.save_case(h1)
    st.save(_spec("ZZCF", "USD", h1, opening="120", label=" (ZZCF-T1-hold)"), thesis_id="ZZCF-T1-hold", note=PR.LABEL)
    h2 = _case("ZZCF", "USD", opening="100", opening_date="2026-12-31", cutoff="2027-02-10", debt=("160", "150"), label_suffix=" (hold)"); h2["version"] = 2; st.save_case(h2)
    sh2 = _spec("ZZCF", "USD", h2, opening="100", label=" (ZZCF-T1-hold)"); st.save(sh2, thesis_id="ZZCF-T1-hold", note="fictional later disclosure")
    st.save(_resign(dict(sh2, label=sh2["label"] + " — label edit")), thesis_id="ZZCF-T1-hold", note="fictional label edit")
    h4 = copy.deepcopy(h2); h4["version"] = 3; h4["obligations"][0]["label"] = {"en": "Fictional note payments (method: split by tranche)", "fr": "Paiements fictifs de billet (méthode : par tranche)"}
    h4["revision"] = {"kind": "METHOD_EXTENSION", "en": "FICTIONAL method extension: tranche labels only"}; st.save_case(h4)
    st.save(_resign(dict(st.get("ZZCF-T1-hold")["spec"]), h4), thesis_id="ZZCF-T1-hold", note="fictional method extension")
    nb = {"schema": N.SCHEMA, "funds": [{"ticker": "ZZEF", "weight": "100"}], "declared_total": "100",
          "bindings": {t: {"version": st.get(t)["version"], "spec_digest": st.get(t)["spec_digest"]} for t in ("ZZAE-T1-replay", "ZZNR-T1")}}
    N.NotebookStore(desk / "notebooks").save(nb, cat)
    return d


def notebook_catalog() -> dict:
    """catalog() with ZZPT's partial table re-dated 2026-10-30 (so ZZSW, ZZLT and ZZPT share one date) and two fictional funds that hold
    one share-class issuer: ZZMA names the class line ZZTK.B, ZZCO names the issuer without a class (it must never be merged)."""
    cat = catalog(); cat["etfs"]["ZZPT"]["holdings"]["as_of"] = "2026-10-30"
    row = lambda t, n, wt: {"ticker": t, "name": n, "asset_class": "Equity", "weight": wt}
    h = lambda rows: {"as_of": "2026-10-30", "completeness": "COMPLETE", "weight_total": "100", "rows": rows}
    card = lambda t, rows: {"schema": "yuclaw.etf.card/1", "ticker": t, "listing_id": f"XTSE:{t}:CAD", "sponsor": "Fictional Fund Sponsor", "pool": "practice", "exposure": "fictional materials",
                            "structure": "physical_equity", "trading_currency": "CAD", "fees": [], "observations": [], "holdings": h(rows)}
    cat["etfs"]["ZZMA"] = card("ZZMA", [row("ZZTK.B", "ZZ TK CORP CLASS B", "8.00"), row(None, "OTHER MATERIALS (fictional)", "92.00")])
    cat["etfs"]["ZZCO"] = card("ZZCO", [row(None, "ZZ TK CORP", "5.00"), row(None, "OTHER COPPER (fictional)", "95.00")])
    cat["issuer_keys"].update({"ZZTK.B": "fict:ZZTK", "ZZ TK CORP": "fict:ZZTK"})
    cat["companies"]["ZZTK.B"] = {"ticker": "ZZTK.B", "name": "ZZ TK Corp (fictional)", "issuer_key": "fict:ZZTK", "pool": "practice"}
    return cat


def notebook_desk(tmp):
    """A practice desk whose current catalog is notebook_catalog(), with NB-1 (ZZEF 100), NB-2 (ZZSW 50, ZZLT 30, ZZPT 20), NB-3 (ZZEF 60, ZZSW 40)."""
    root = pathlib.Path(tmp) / "w"; PR.init(root); d = K.Desk(root / "desk"); cat = notebook_catalog()
    (d.root / "canada/CATALOG_v2.json").write_text(json.dumps(cat, ensure_ascii=False)); (d.root / "canada/CURRENT.txt").write_text("CATALOG_v2.json\n")
    nst = N.NotebookStore(d.root / "notebooks")
    for funds in ([("ZZEF", "100")], [("ZZSW", "50"), ("ZZLT", "30"), ("ZZPT", "20")], [("ZZEF", "60"), ("ZZSW", "40")]):
        nst.save({"schema": N.SCHEMA, "funds": [{"ticker": t, "weight": x} for t, x in funds], "declared_total": "100", "catalog": {"file": "CATALOG_v2.json"}}, cat)
    return d, cat


def tree_digest(folder) -> str:
    return hashlib.sha256(b"".join(f.read_bytes() for f in sorted(pathlib.Path(folder).rglob("*")) if f.is_file())).hexdigest()


def isolated(desk_root) -> bool:
    return R.is_isolated(pathlib.Path(desk_root))
