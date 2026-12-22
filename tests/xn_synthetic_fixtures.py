"""R03-43 §03 (worker xn): synthetic replacements for tests that copied the real desk (pytest-free; unittest and pytest).

binding_desk(tmp)   a practice workspace (v9.delta.practice, fictional ZZNR/ZZCP) plus what test_v10_bindings.py and
                    test_v10_r0322_clauses.py::test_a07_03 used to take from the real desk: a thesis whose case holds an opening
                    balance dated at the archived quarter-end, a source rule already bound to that exact archived document
                    (ZZNR-Q3-2026-FS, the stand-in for CNQ-Q3-2026-FS), and a delivered industry-watch report with one malformed
                    and one technology finding (the stand-in for the delivered Nov-8 report). Everything is fictional and written
                    inside `tmp`; no path reaches the real desk, research or source archive.
proposal(**k)       the binding proposal those tests use, aimed at the fictional thesis."""
from __future__ import annotations

import hashlib
import json
import pathlib

from v9.delta import bindings as B, desk as K, practice as PR, research as R, thesis as T, thesis_view as TV, workspace as w

TID = "ZZNR-T2"
URL = PR.DOCS["zznr_q3.htm"][0]                                       # https://fictional.invalid/zznr/q3.htm (archived in the practice tree)
RULE_ID = "ZZNR-Q3-2026-FS"
PATTERN = r"Cash and cash equivalents ([\d,]+)"
REPORT_FINDINGS = ("zz-q2-citation-chronology-fictional", "fictional-embedding-model-preview-routing")


def proposal(**k) -> dict:
    return dict({"schema": B.SCHEMA, "entity": "ZZNR", "source_url": URL, "document_class": "interim financial statements", "metric": "cash", "unit": "CAD millions", "scale": "1", "currency": "CAD",
                 "observation": "2026-09-30", "measure": "POINT_IN_TIME", "available_at": "2026-11-05T20:15:07Z", "target_thesis": TID, "target_path": "accounts.0.opening.value", "case_as_of": "2026-11-05",
                 "pattern": PATTERN}, **k)


def _rule() -> dict:
    return {"rule_id": RULE_ID, "version": 1, "entity": "ZZNR", "thesis_ids": [TID], "source_url": URL, "document_family": "interim financial statements", "title": "fictional Q3 report", "case_as_of": "2026-11-05",
            "available_at": "2026-11-05T12:00:00Z", "fields": [{"path": "accounts.0.opening.value", "pattern": PATTERN, "unit": "CAD millions", "scale": "1", "period": "POINT 2026-09-30", "metric": "cash",
                                                                "measure": "POINT_IN_TIME", "observation": "2026-09-30", "recompute": "DRAFT", "spec_path": "opening_usable_cash"}]}


def report_bytes() -> bytes:
    """A delivered industry-watch report (yuclaw.private-industry-watch/1): one finding with a non-https source (malformed: strict
    import refuses the whole report, inspection isolates it) and one technology note naming an embedding model (data only)."""
    rep = {"schema": "yuclaw.private-industry-watch/1", "run_id": "fictional-run-r0343", "observed_at": "2026-11-08T00:00:00Z",
           "findings": [{"id": REPORT_FINDINGS[0], "title": "Fictional Q2 citation chronology", "recommendation": "WATCH",
                         "sources": [{"url": "http://fictional.invalid/zznr/q2.htm", "publication_date": "2026-08-05", "event_date": None, "sha256": None}]},
                        {"id": REPORT_FINDINGS[1], "title": "Fictional embedding model preview routing", "recommendation": "WATCH",
                         "sources": [{"url": "https://fictional.invalid/vendor/embedding-preview", "publication_date": "2026-11-06", "event_date": None, "sha256": None}]}]}
    return json.dumps(rep, sort_keys=True).encode()


def write_report(folder) -> pathlib.Path:
    b = report_bytes(); p = pathlib.Path(folder) / f"report-{hashlib.sha256(b).hexdigest()}.json"; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b)
    return p


def binding_desk(tmp, *, with_rule: bool = True, isolated: bool = False):
    """(desk, inbox) for the binding tests. The fictional case is as of 2026-11-05 with an opening balance of 70 dated 2026-09-30;
    the archived fictional Q3 report states 80 at that date, so an arrival through the rule is a real, computable change.
    Like the real desk the old tests copied, the workspace carries NO isolation marker unless `isolated` (practice.init adds one;
    it is removed here so 'applying outside an isolated workspace is refused' stays observable)."""
    o = PR.init(pathlib.Path(tmp) / "w"); d = K.Desk(o["desk"]); st = TV.store_for(d)
    if not isolated:
        (d.root / R.ISOLATION_MARKER).unlink()
    q2, q2url = o["documents"]["zznr_q2.htm"], PR.DOCS["zznr_q2.htm"][0]
    ev = {"ob": [PR._citation(q2url, q2, "Cash flows from operating activities 70", "70", "CAD_million")], "cash": PR._citation(q2url, q2, "Cash and cash equivalents 50", "50", "CAD_million")}
    for c in ev["ob"] + [ev["cash"]]:
        c["date"] = c["available_at"] = "2026-08-06"                        # the fictional Q2 report, available well before the cutoff
    case = PR._case("ZZNR", opening="70", obligation="100", ccy="CAD", ev=ev)
    case["as_of"] = "2026-11-05"; case["accounts"][0]["opening"]["date"] = "2026-09-30"; case["label"] = PR.LABEL + " (R03-43 binding fixture)"
    st.save_case(case)
    spec = PR._spec("ZZNR", case, ccy="CAD", opening="70", inflow="80"); spec["label"] = PR.LABEL + " (R03-43 binding fixture)"; spec["spec_digest"] = T.spec_digest(spec)
    st.save(spec, thesis_id=TID, note=PR.LABEL)
    if with_rule:
        f = d.root / "changes" / "source_rules.json"; f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"schema": "yuclaw.watch-source-rules/2", "rules": [_rule()]}, indent=1) + "\n")
    inbox = pathlib.Path(o["root"]) / "industry_watch_inbox"; write_report(inbox)
    assert w.digest(case) == st.get(TID)["spec"]["case"]["digest"]
    return d, inbox


# ---------------------------------------------------------------- R03-43 follow-up: financial-result stand-ins
COND = "ZZ-COND-CONSTR"                                                # stands in for CIFR's BP-NPA-CONSTR (a construction-release condition)
PUT_DATE = "2028-11-01"                                                # stands in for CIFR's long-dated put (2030-11-01 on the real desk)


def gated_case(*, put: bool = False):
    """A two-year (2027, 2028) version of thesis_fixtures' restricted fixture whose project release is gated by condition
    COND with one prerequisite whose observed state is UNKNOWN; put=True adds a convertible note (principal 100) with a holder
    put on PUT_DATE that the scenario exercises in full (put_fraction 1). Returns (case, spec); the spec validates."""
    from v9.delta import thesis_fixtures as FX
    c = FX.fixture_case(two_periods=True)
    c["periods"] = [{"key": "2027", "from": "2027"}, {"key": "2028", "from": "2028"}]; c["window_years"] = c["window_choices"] = ["2027", "2028"]
    c["obligations"][0]["schedule"] = {"2027": "150", "2028": "150"}; c["interest"]["by_period"] = {"2027": {"reference": "0"}, "2028": {"reference": "0"}}
    c["accounts"][1]["may_transfer_to"] = ["operations"]
    c["release_conditions"] = [{"id": COND, "account": "project", "kind": "PROJECT_COST", "clause": "fictional construction agreement §1", "prerequisites": [
        {"id": "P-notice", "kind": "EVENT", "observed": "UNKNOWN", "text": {"en": "fictional completion notice", "fr": "avis d'achèvement fictif"},
         "resolves_with": {"en": "the notice itself", "fr": "l'avis lui-même"}}], "effective": {"from": "2026-01-01"}}]
    if put:
        c["obligations"].append({"key": "conv", "kind": "convertible", "principal": "100", "put_date": PUT_DATE, "maturity": "2028-12-31", "conversion_rate_per_1000": "10",
                                 "label": {"en": "fictional convertible", "fr": "convertible fictive"}})
    s = FX.fixture_spec(c)
    s["base"] = {k: ({"2027": v["P1"], "2028": v["P2"]} if isinstance(v, dict) and "P1" in v else v) for k, v in s["base"].items()}
    s["from"], s["through"] = "2027", "2028"; s["domain"] = {"axes": [], "max_evaluations": 10}; s["alternatives"] = []; s["unknowns"] = []
    if put:
        s["base"]["issues"] = {"conv": {"put_fraction": "1", "convert_fraction": "0"}}; s["origins"].append({"path": "issues", "origin": "ASSUMPTION", "note": "fictional"})
    s.pop("spec_digest", None); s["spec_digest"] = T.spec_digest(s)
    T.validate(s, c)
    return c, s


def practice_desk(tmp, *, unknown: bool = False):
    """A fresh practice workspace under `tmp` (fictional ZZNR/ZZCP; isolated) and its Desk. unknown=True saves ZZNR-T1 v2 with one
    open research question U-capex (two candidate readings: capex 0 or 20 in 2027), the stand-in for a real thesis's open unknown."""
    root = pathlib.Path(tmp) / "w"; PR.init(root); d = K.Desk(root / "desk")
    if unknown:
        st = TV.store_for(d); s = json.loads(json.dumps(st.get("ZZNR-T1")["spec"]))
        s["unknowns"] = [{"id": "U-capex", "question": "What is 2027 capex?", "affects": "usable cash 2027", "source_to_seek": "fictional capital budget", "resolves_when": "the fictional budget is published",
                          "candidates": [{"label": "capex 0", "changes": [{"op": "set", "paths": ["capex.2027"], "value": "0"}]}, {"label": "capex 20", "changes": [{"op": "set", "paths": ["capex.2027"], "value": "20"}]}]}]
        s.pop("spec_digest", None); s.pop("parent_digest", None); s["spec_digest"] = T.spec_digest(s); st.save(s, thesis_id="ZZNR-T1", note="fictional open question")
    return d


# stress stand-ins (test_v10_stress.py): ZZNR-T3 plays CNQ-T2 (a dated first failure before a positive terminal, an older version with
# its own answer, a new-financing lever kept separate) and ZZCP-T3 plays CIFR-T1-put (a release blocked by an UNKNOWN prerequisite
# and the same release under a visibly assumed prerequisite). All amounts are fictional (CAD/USD millions); hand arithmetic below.
STRESS_AXES = [{"name": "oc_2027", "label": {"en": "Operating cash change 2027", "fr": "Variation de la trésorerie d'exploitation 2027"}, "op": "add", "paths": ["operating_cash.2027"],
                "values": ["0", "-80", "-120"], "unit": "millions", "origin": "ASSUMPTION", "bounds": ["-120", "0"], "rule": "fictional loss 0 / 80 / 120"},
               {"name": "capex_2027", "label": {"en": "Ineligible capex overrun 2027", "fr": "Dépassement non admissible 2027"}, "op": "add", "paths": ["capex.2027"],
                "values": ["0", "20", "40"], "unit": "millions", "origin": "ASSUMPTION", "bounds": ["0", "40"], "rule": "fictional overrun 0 / 20 / 40"}]
LEVER_NOTE = {"origin": "ASSUMPTION", "note": "fictional recovery lever"}


def stress_thesis(entity: str, *, gated: bool, oc_2027: str = "100"):
    """(case, spec) for the stress stand-ins. Not gated (ZZNR, CAD): opening 120; operating cash oc_2027 / 400; capex 180 / 180, of
    which 180 eligible for the project account (opening 200), release 180 in 2027 and 0 in 2028; mandatory debt 150 / 150.
    With oc_2027 = 100: 2027 = 120 + 100 − 0 − 150 = 70, 2028 = 70 + 400 − 180 − 150 = 140 (holds); cell 1.0 (−80): 2027 = −10,
    2028 = 60. With oc_2027 = 90, cell 1.0: 2027 = −20, 2028 = 50. Gated (ZZCP, USD): the release is requested as 0 in the base;
    2027 = 120 + 100 − 180 − 150 = −110 (fails); a release of 180 needs the UNKNOWN prerequisite of COND."""
    c, s = gated_case()
    ccy = "CAD" if entity == "ZZNR" else "USD"
    c["entity"] = s["entity"] = s["case"]["entity"] = entity; c["unit"] = f"{ccy} millions; million shares"; s["currency"] = ccy; s["unit"] = f"{ccy} millions"
    if not gated:
        c.pop("release_conditions")
    s["base"].update({"operating_cash": {"2027": oc_2027, "2028": "400"}, "project_release": {"2027": "0" if gated else "180", "2028": "0"}})
    s["domain"] = {"axes": json.loads(json.dumps(STRESS_AXES)), "max_evaluations": 50}
    s["case"]["digest"] = w.digest(c); s.pop("spec_digest", None); s["spec_digest"] = T.spec_digest(s); T.validate(s, c)
    return c, s


def stress_levers(gated: bool) -> list:
    if not gated:
        return [{"id": "zz-refi-term-facility", "kind": "NEW_FINANCING", "label": "fictional new term facility", "binding": LEVER_NOTE}]
    req = [{"op": "set", "paths": ["project_release.2027"], "value": "180"}]
    return [{"id": "zz-release-requested", "kind": "ELIGIBLE_RELEASE", "label": "request the project release", "changes": req, "binding": LEVER_NOTE},
            {"id": "zz-release-assumed", "kind": "ELIGIBLE_RELEASE", "label": "the same release if the prerequisite is assumed met",
             "changes": req + [{"op": "set", "paths": ["release_assumptions"], "value": {COND: {"P-notice": {"met": True}}}}], "binding": LEVER_NOTE}]


def stress_desk(tmp):
    """A practice desk with ZZNR-T3 v1 (oc_2027 90) and v2 (oc_2027 100), ZZCP-T3 v1 (gated), and one saved stress request per version."""
    from v9.delta import stress as S
    d = practice_desk(tmp); st = TV.store_for(d); ss = S.StressStore(d.root / "theses/stress")
    for tid, ent, gated, ocs in (("ZZNR-T3", "ZZNR", False, ("90", "100")), ("ZZCP-T3", "ZZCP", True, ("100",))):
        for oc in ocs:
            c, s = stress_thesis(ent, gated=gated, oc_2027=oc); st.save_case(c); r = st.save(s, thesis_id=tid, note="fictional stress stand-in")
            s = r["spec"]
            ss.save(S.request(s, c, x="oc_2027", y="capex_2027", levers=stress_levers(gated), thesis_id=tid), note="fictional")
    return d


def recovery_thesis():
    """(case, spec) for test_v10_recovery_sets (the CNQ-T2 stand-in). stress_thesis('ZZNR', oc_2027='100') plus distributions of
    10 in 2027 and 10 in 2028, the 2028 one already declared (payable 15 Jan 2028). The draft reading applied by the test (operating
    cash 2027 −80) gives 2027 = 120 + 20 − 0 − 150 − 10 = −20 and 2028 = −20 + 400 − 180 − 150 − 10 = 40."""
    c, s = stress_thesis("ZZNR", gated=False)
    c["dividends"] = {"declared_at_cutoff": "fictional quarterly dividend of 10 declared, payable 15 Jan 2028"}
    s["base"]["distributions"] = {"2027": "10", "2028": "10"}; s["origins"].append({"path": "distributions", "origin": "ASSUMPTION", "note": "fictional distributions"})
    s["case"]["digest"] = w.digest(c); s.pop("spec_digest", None); s["spec_digest"] = T.spec_digest(s); T.validate(s, c)
    return c, s


def recovery_levers() -> list:
    return [{"id": "oc+10-2027", "kind": "ADDITIONAL_OPERATING_CASH", "label": "fictional extra operating cash", "changes": [{"op": "add", "paths": ["operating_cash.2027"], "value": "10"}], "binding": LEVER_NOTE},
            {"id": "oc+20-2027", "kind": "ADDITIONAL_OPERATING_CASH", "label": "fictional larger extra operating cash", "changes": [{"op": "add", "paths": ["operating_cash.2027"], "value": "20"}], "binding": LEVER_NOTE},
            {"id": "defer-div-2027", "kind": "DEFER_DISCRETIONARY", "label": "fictional 2027 distribution deferral", "discretionary_basis": "fictional undeclared distribution", "changes": [{"op": "add", "paths": ["distributions.2027"], "value": "-10"}], "binding": LEVER_NOTE},
            {"id": "oc+100-2028", "kind": "ADDITIONAL_OPERATING_CASH", "label": "fictional 2028 operating cash", "changes": [{"op": "add", "paths": ["operating_cash.2028"], "value": "100"}], "binding": LEVER_NOTE},
            {"id": "zz-refi-term-facility", "kind": "NEW_FINANCING", "label": "fictional new term facility", "binding": LEVER_NOTE}]


# scenario stand-ins (test_v10_scenarios.py): ZZNR-T4 plays CNQ-T2 v4 and ZZCP-T4 plays AEM-T1 v4.
def _unknown(uid, question, path, values, labels):
    return {"id": uid, "question": question, "affects": "usable cash 2027", "source_to_seek": "a fictional filing", "resolves_when": "the fictional filing is archived",
            "candidates": [{"label": lb, "changes": [{"op": "set", "paths": [path], "value": v}]} for v, lb in zip(values, labels)]}


def scenario_thesis(entity: str):
    """ZZNR (CAD): stress_thesis('ZZNR') with three recorded capex readings (2027 capex 180 / 230 / 280; 180 is project-eligible
    and released, the rest falls on operations), two operating-cash readings (2027 operating cash 100 / 60) and an FX question
    with no recorded alternative. 2027 = 70 − (capex − 180) − (100 − oc); 2028 = 2027 + 70. Selection U-capex:2, U-ocbase:0:
    2027 = −30 (short by 30), 2028 = 40. U-capex:0, U-ocbase:0 holds (70, 140).
    ZZCP (USD): the same arithmetic in USD with questions U-ocbase (100 / 60) and U-capex-future (2028 capex 180 / 230 / 280)."""
    c, s = stress_thesis(entity, gated=False); s["domain"] = {"axes": [], "max_evaluations": 10}
    if entity == "ZZNR":
        s["unknowns"] = [_unknown("U-capex", "What is 2027 capex?", "capex.2027", ["180", "230", "280"], ["capex 180 (fictional plan)", "capex 230 (fictional guidance)", "capex 280 (fictional high case)"]),
                         _unknown("U-ocbase", "Which operating-cash base applies to 2027?", "operating_cash.2027", ["100", "60"], ["full-year base (fictional)", "nine-month base (fictional)"]),
                         {"id": "U-fx", "question": "Which CAD/USD rate applies?", "affects": "none recorded", "source_to_seek": "a fictional FX disclosure", "resolves_when": "the disclosure is archived", "candidates": []}]
    else:
        s["unknowns"] = [_unknown("U-ocbase", "Which operating-cash base applies to 2027?", "operating_cash.2027", ["100", "60"], ["full-year base (fictional)", "nine-month base (fictional)"]),
                         _unknown("U-capex-future", "What is 2028 capex?", "capex.2028", ["180", "230", "280"], ["capex 180 (fictional)", "capex 230 (fictional)", "capex 280 (fictional)"])]
    s.pop("spec_digest", None); s["spec_digest"] = T.spec_digest(s); T.validate(s, c)
    return c, s


def scenario_root(tmp):
    """A practice workspace root (desk, research/ledger, o/) with ZZNR-T4 v1 and ZZCP-T4 v1 saved."""
    d = practice_desk(tmp); st = TV.store_for(d)
    for ent in ("ZZNR", "ZZCP"):
        c, s = scenario_thesis(ent); st.save_case(c); st.save(s, thesis_id=f"{ent}-T4", note="fictional scenario stand-in")
    root = d.root.parent; (root / "o").mkdir()
    return root


# package stand-ins (test_v10_package*.py): one unrestricted account, so the template-1 workbook can model it.
def plain_thesis(entity: str = "ZZNR"):
    """(case, spec): ONE unrestricted account (the workbook template models only that), years 2027/2028, CAD for ZZNR, USD otherwise.
    Opening 120; operating cash 100 / 400; capex 0 / 180; note payments 150 / 150; no interest. 2027 = 70, 2028 = 140 (holds);
    stress axes as STRESS_AXES (cell 1.0: 2027 = −10, 2028 = 60). Open questions: U-capex (2027 capex 0 / 50 / 100) and
    U-ocbase (2027 operating cash 100 / 60)."""
    ccy = "CAD" if entity == "ZZNR" else "USD"; yrs = ["2027", "2028"]
    c = {"schema": w.CASE_SCHEMA, "entity": entity, "label": PR.LABEL, "as_of": "2026-12-31", "unit": f"{ccy} millions; million shares", "version": 1, "periods": [{"key": y, "from": y} for y in yrs],
         "window_years": yrs, "window_choices": yrs, "currency": {"reporting": ccy}, "shares": {"observations": [], "baseline": {"value": "100", "what": "fictional"}},
         "obligations": [{"key": "note", "kind": "scheduled", "label": {"en": "Fictional note payments", "fr": "Paiements fictifs de billet"}, "opening_principal": "300", "schedule": {"2027": "150", "2028": "150"}, "basis": "fictional", "evidence": []}],
         "interest": {"by_period": {y: {"reference": "0"} for y in yrs}, "basis": "fictional: no interest"}, "cash": {"reported": []},
         "accounts": [{"key": "operations", "kind": "unrestricted", "label": {"en": "Usable cash", "fr": "Trésorerie utilisable"}, "uses": {"en": "any purpose", "fr": "tout usage"}, "opening": {"value": "120", "date": "2026-12-31"}}],
         "long_obligations": [], "limitations": [{"en": PR.LABEL, "fr": PR.LABEL}], "case_digest": None}
    base = {"opening_usable_cash": "120", "operating_cash": {"2027": "100", "2028": "400"}, "capex": {"2027": "0", "2028": "180"}, "interest_override": {"2027": "0", "2028": "0"}}
    s = {"schema": T.SPEC_SCHEMA, "template": "funds_cover", "entity": entity, "currency": ccy, "unit": f"{ccy} millions", "case": {"entity": entity, "version": 1, "digest": w.digest(c)},
         "from": "2027", "through": "2028", "operator": ">=", "threshold": "0", "financing_policy": "NO_NEW_FINANCING_INFLOWS", "base": base,
         "origins": [{"path": p, "origin": "ASSUMPTION", "note": PR.LABEL} for p in base], "label": PR.LABEL, "version": 1, "status": "DRAFT",
         "domain": {"axes": json.loads(json.dumps(STRESS_AXES)), "max_evaluations": 50}, "alternatives": [],
         "unknowns": [_unknown("U-capex", "What is 2027 capex?", "capex.2027", ["0", "50", "100"], ["capex 0 (fictional plan)", "capex 50 (fictional guidance)", "capex 100 (fictional high case)"]),
                      _unknown("U-ocbase", "Which operating-cash base applies to 2027?", "operating_cash.2027", ["100", "60"], ["full-year base (fictional)", "nine-month base (fictional)"])]}
    s["spec_digest"] = T.spec_digest(s); T.validate(s, c)
    return c, s


def package_desk(tmp, tid: str = "ZZNR-T4"):
    """A practice desk carrying every package component for `tid` (entity ZZNR), the stand-in for the real AEM-T1 / CNQ-T2:
    plain_thesis v1, a template-1 workbook made from v1 in workbooks/inbox, a FICTIONAL source correction (opening 120 → 125)
    recorded through changes.intake as v2 with its change card, a saved stress request on v2 (with a new-financing lever), and a
    notebook on the fictional fund ZZEF bound to the desk's theses. The practice catalog is re-issued as CATALOG_v2.json with
    ZZEF given an XTSE-style listing id, because notebooks accept only TSX/CAD lines (the fund and its holdings stay fictional).
    Returns the Desk. Review records exist only for theses listed in review_view.THESES (real ids); tests that need them
    patch that tuple to add `tid` (see review_patch)."""
    import copy as _copy
    from v9.delta import changes as C, notebook as N, notebook_view as NV, stress as S, workbook_view as WV
    d = practice_desk(tmp); root = d.root
    cat = PR.catalog(); cat["etfs"]["ZZEF"]["listing_id"] = "XTSE:ZZEF:CAD"
    (root / "canada/CATALOG_v2.json").write_text(json.dumps(cat, ensure_ascii=False)); (root / "canada/CURRENT.txt").write_text("CATALOG_v2.json\n")
    st = TV.store_for(d); c, s = plain_thesis("ZZNR"); st.save_case(c); st.save(s, thesis_id=tid, note="fictional package stand-in")
    data, _ct, _fn = WV.template_file(d, "en", "ZZNR", {"tid": [tid], "v": ["1"]}); (root / "workbooks/inbox" / f"ZZNR_{tid}_fictional.xlsx").write_bytes(data)
    c2 = _copy.deepcopy(c); c2["accounts"][0]["opening"]["value"] = "125"; c2["version"] = 2; c2.pop("case_digest", None); c2["revision"] = {"kind": "SOURCE_CORRECTION", "en": "FICTIONAL revision"}
    C.intake(root, tid, c2, note="FICTIONAL", spec_updates=[{"path": "opening_usable_cash", "value": "125", "origin": {"origin": "ASSUMPTION", "path": "opening_usable_cash", "note": "FICTIONAL"}}])
    cur = st.get(tid); s2 = cur["spec"]; cc2 = st.case(s2["case"]["digest"])
    S.StressStore(root / "theses/stress").save(S.request(s2, cc2, x="oc_2027", y="capex_2027", levers=stress_levers(False), thesis_id=tid), note="fictional")
    nb = {"schema": N.SCHEMA, "funds": [{"ticker": "ZZEF"}]}; nb["bindings"] = NV.bindings(d, nb, cat); N.NotebookStore(root / "notebooks").save(nb, cat)
    return d


def review_patch(*tids):
    """unittest.mock patch adding fictional thesis ids to review_view.THESES (the product lists the real review theses by id)."""
    from unittest import mock
    from v9.delta import review_view as RV
    return mock.patch.object(RV, "THESES", tuple(RV.THESES) + tuple(tids))
