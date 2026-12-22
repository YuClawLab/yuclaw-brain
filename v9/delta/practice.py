"""An isolated practice workspace for R03-13 demonstrations and for trying the project features without touching real records. Everything inside is fictional and labelled so. It is created in a new empty directory: nothing here reaches the real desk, ledger or sources by a relative path, copied configuration or shared name.
Issuers ZZNR, ZZCP and the funds ZZEF, ZZSW do not exist. Their reports are written here, not derived from any issuer's documents."""
from __future__ import annotations

import hashlib
import json
import pathlib

from v9.delta import research as R, srcindex as SI, thesis as T, workspace as w
from v9.delta.contracts import DeltaRefusal
from v9.delta.store import DeltaStore

LABEL = "FICTIONAL PRACTICE DATA: no real company, fund or filing"
SRC = "v10/sources/practice_r0313"


def _t(caption, head, rows):
    h = "".join(f"<th>{c}</th>" for c in ["Item"] + head); b = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><caption>{caption}</caption><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table>"


def _doc(title, *tables):
    return f"<!doctype html><html lang=en><meta charset=utf-8><title>{title}</title><p>FICTIONAL PRACTICE DOCUMENT. {title}</p>" + "".join(tables) + "<p>Not an issuer document.</p></html>"


CAD = "(in millions of Canadian dollars)"; K_CAD = "(in thousands of Canadian dollars)"; USD = "(in millions of U.S. dollars)"
NINE = "Nine months ended September 30, 2026"; SIX = "Six months ended June 30, 2026"
DOCS = {
    "zznr_q2.htm": ("https://fictional.invalid/zznr/q2.htm", "2026-08-05T12:00:00Z", "2026-08-06T01:00:00Z", _doc("Northern Resources second quarter report",
        _t(CAD, [SIX], [["Cash flows from operating activities", "70"], ["Capital expenditures", "(40)"]]), _t(CAD, ["June 30, 2026"], [["Cash and cash equivalents", "50"]]))),
    "zznr_q3.htm": ("https://fictional.invalid/zznr/q3.htm", "2026-11-05T12:00:00Z", "2026-11-06T01:00:00Z", _doc("Northern Resources third quarter report",
        _t(CAD, [NINE], [["Cash flows from operating activities", "115"], ["Capital expenditures", "(65)"], ["Decommissioning payments", "—"], ["Capital commitments", "25"]]), _t(CAD, ["September 30, 2026"], [["Cash and cash equivalents", "80"]]), _t(K_CAD, [NINE], [["Deferred charges", "1,000"]]), _t(CAD, [NINE], [["Deferred charges", "1"]]), _t(USD, [NINE], [["Capital commitments", "25"]]))),
    "zznr_q3_rev.htm": ("https://fictional.invalid/zznr/q3.htm", "2026-11-20T12:00:00Z", "2026-11-21T01:00:00Z", _doc("Northern Resources third quarter report, revised",
        _t(CAD, [NINE], [["Cash flows from operating activities", "116"], ["Capital expenditures", "(65)"], ["Decommissioning payments", "—"], ["Capital commitments", "25"]]), _t(CAD, ["September 30, 2026"], [["Cash and cash equivalents", "80"]]))),
    "zzcp_q3.htm": ("https://fictional.invalid/zzcp/q3.htm", "2026-11-04T12:00:00Z", "2026-11-05T01:00:00Z", _doc("Compute Partners third quarter report",
        _t(USD, ["September 30, 2026"], [["Cash and cash equivalents", "50"], ["Restricted cash, project account", "60"]]), _t(USD, [NINE], [["Cash flows from operating activities", "40"]]))),
    "zzcp_q3_copy.htm": ("https://fictional.invalid/mirror/zzcp_q3.htm", "2026-11-04T12:00:00Z", "2026-11-05T02:00:00Z", _doc("Compute Partners third quarter report (aggregator copy)",
        _t(USD, ["September 30, 2026"], [["Cash and cash equivalents", "50"], ["Restricted cash, project account", "60"]]))),
}


def _f6():
    from v9.delta import ctxbind as CB
    return CB.FIXTURE_HTML


DOCS["zzpa_f6.htm"] = ("https://fictional.invalid/zzpa/f6.htm", "2026-11-03T12:00:00Z", "2026-11-04T01:00:00Z", _f6())
# R03-16B-FIX F15 literal fixture: S0 -> S1 (a new row ABOVE the cited rows, so the old position points elsewhere; Payment due 30 -> 28) and
# S1' (the cited row is missing). Fictional; U.S. dollars in millions so the plan's money unit matches the table statement exactly.
F15_DUE = "January 3, 2027"
DOCS["zzfx_s0.htm"] = ("https://fictional.invalid/zzfx/obligations.htm", "2026-11-20T12:00:00Z", "2026-11-21T01:00:00Z", _doc("Fixture Co obligations (S0)", _t(USD, [F15_DUE], [["Payment due", "30"], ["Service fee", "4"]])))
DOCS["zzfx_s1.htm"] = ("https://fictional.invalid/zzfx/obligations.htm", "2026-12-01T12:00:00Z", "2026-12-02T01:00:00Z", _doc("Fixture Co obligations, revised (S1)", _t(USD, [F15_DUE], [["Interest received", "9"], ["Payment due", "28"], ["Service fee", "4"]])))
DOCS["zzfx_s1_missing.htm"] = ("https://fictional.invalid/zzfx/obligations.htm", "2026-12-01T12:00:00Z", "2026-12-02T01:00:00Z", _doc("Fixture Co obligations, revised without the due line (S1')", _t(USD, [F15_DUE], [["Interest received", "9"], ["Service fee", "4"]])))
# R03-18 follow-up (opt-in, seed_f15(with_question=True)): the F15 issuer's own question. Its citations carry the fixture fact ids the F15
# contexts already use, pinned to the exact S0 bytes, so /thesis/context can select each citation by its fact id (no placeholder question).
F15_TICKER = "ZZFX"; F15_ENTITY = "ZZ Fixture Co"
F15_FACTS = {"due": ("fact:ZZFX:payment-due (fictional)", "Payment due", "30", {"en": "Payment due", "fr": "Paiement exigible"}),
             "fee": ("fact:ZZFX:service-fee (fictional)", "Service fee", "4", {"en": "Service fee", "fr": "Frais de service"})}


def _sha(s) -> str:
    return hashlib.sha256(s.encode("utf-8") if isinstance(s, str) else s).hexdigest()


def _meta():
    return {"schema": "yuclaw.delta.desk/1", "pools": {"practice": ["ZZNR", "ZZCP"]}, "freshness_note": {"en": LABEL, "fr": "DONNÉES D'EXERCICE FICTIVES : aucune société, aucun fonds ni dépôt réels"},
            "companies": {t: {"name": n, "pool": "practice", "files_dir": f"c/{t}", "coverage": {"state": "IDENTITY_ONLY", "detail": {"en": LABEL, "fr": LABEL}}, "freshness": {"label": {"en": "practice", "fr": "exercice"}}, "latest_filing": None} for t, n in (("ZZNR", "Northern Resources (fictional)"), ("ZZCP", "Compute Partners (fictional)"))}}


def _case(entity, *, opening, obligation, ccy, ev):
    per = [{"key": "2027", "from": "2027"}]
    return {"schema": w.CASE_SCHEMA, "entity": entity, "label": LABEL, "as_of": "2026-12-31", "unit": f"{ccy} millions; million shares", "version": 1, "periods": per, "window_years": ["2027"], "window_choices": ["2027"], "currency": {"reporting": ccy}, "shares": {"observations": [], "baseline": {"value": "100", "what": "fictional"}},
            "obligations": [{"key": "note", "kind": "scheduled", "label": {"en": "Fictional note payment", "fr": "Paiement fictif de billet"}, "opening_principal": obligation, "schedule": {"2027": obligation}, "basis": "fictional", "evidence": ev["ob"]}],
            "interest": {"by_period": {"2027": {"reference": "0"}}, "basis": "fictional: no interest"}, "cash": {"reported": []},
            "accounts": [{"key": "operations", "kind": "unrestricted", "label": {"en": "Usable cash", "fr": "Trésorerie utilisable"}, "uses": {"en": "any purpose", "fr": "tout usage"}, "opening": {"value": opening, "date": "2026-12-31", "evidence": ev["cash"]}}], "long_obligations": [], "limitations": [{"en": LABEL, "fr": LABEL}], "case_digest": None}


def _spec(entity, case, *, ccy, opening, inflow):
    base = {"opening_usable_cash": opening, "operating_cash": {"2027": inflow}, "capex": {"2027": "0"}, "interest_override": {"2027": "0"}}
    spec = {"schema": T.SPEC_SCHEMA, "template": "funds_cover", "entity": entity, "currency": ccy, "unit": f"{ccy} millions", "case": {"entity": entity, "version": case["version"], "digest": w.digest(case)}, "from": "2027", "through": "2027", "operator": ">=", "threshold": "0", "financing_policy": "NO_NEW_FINANCING_INFLOWS", "base": base,
            "origins": [{"path": p, "origin": "ASSUMPTION", "note": LABEL} for p in base], "label": LABEL, "version": 1, "status": "DRAFT", "domain": {"axes": [], "max_evaluations": 10}, "alternatives": [], "unknowns": []}
    spec["spec_digest"] = T.spec_digest(spec)
    return spec


def _citation(url, sha, quote, value, unit):
    return {"url": url, "sha256": sha, "quote": quote, "value": value, "unit": unit, "fact_id": None, "date": "2026-11-05", "available_at": "2026-11-05"}


def catalog() -> dict:
    return {"schema": "yuclaw.canada.catalog/7", "built_from": LABEL, "issuer_keys": {"ZZNR": "fict:ZZNR", "ZZCP": "fict:ZZCP", "ZZNRU": "fict:ZZNR"}, "look_through": {}, "overlap": {}, "user_snapshot": None, "us_pools": {}, "checks": {}, "digest": _sha("practice"),
            "etfs": {"ZZEF": {"schema": "yuclaw.etf.card/1", "ticker": "ZZEF", "listing_id": "FICT:ZZEF:CAD", "sponsor": "Fictional Fund Sponsor", "pool": "practice", "exposure": "Fictional energy holdings", "structure": "physical_equity", "trading_currency": "CAD", "fees": [], "observations": [], "holdings": {"as_of": "2026-11-02", "completeness": "COMPLETE", "weight_total": "100", "rows": [{"ticker": "ZZNR", "name": "NORTHERN RESOURCES", "asset_class": "Equity", "weight": "12.50"}, {"ticker": "ZZNRU", "name": "NORTHERN RESOURCES U.S. LINE", "asset_class": "Equity", "weight": "1.50"}, {"ticker": "ZZCP", "name": "COMPUTE PARTNERS", "asset_class": "Equity", "weight": "7.00"}]}},
                     "ZZSW": {"schema": "yuclaw.etf.card/1", "ticker": "ZZSW", "listing_id": "FICT:ZZSW:CAD", "sponsor": "Fictional Fund Sponsor", "pool": "practice", "exposure": "Fictional index via a total return swap", "structure": "synthetic_total_return_swap", "trading_currency": "CAD", "fees": [], "observations": [], "holdings": None, "holdings_unavailable": "fictional swap exposure",
                              "swap_reference": {"as_of": "2026-10-30", "completeness": "COMPLETE", "weight_total": "100.00", "note": "Fictional reference index weights; not holdings and not collateral.", "rows": [{"ticker": "ZZNR", "name": "NORTHERN RESOURCES", "asset_class": "Equity", "weight": "20.00"}, {"ticker": None, "name": "OTHER INDEX CONSTITUENTS (fictional)", "asset_class": "Equity", "weight": "80.00"}]}},
                     "ZZPT": {"schema": "yuclaw.etf.card/1", "ticker": "ZZPT", "listing_id": "FICT:ZZPT:CAD", "sponsor": "Fictional Fund Sponsor", "pool": "practice", "exposure": "Fictional top-holdings disclosure only", "structure": "physical_equity", "trading_currency": "CAD", "fees": [], "observations": [],
                              "holdings": {"as_of": "2026-11-02", "completeness": "PARTIAL", "weight_total": "55.00", "note": "Fictional top-holdings disclosure: 45 % of the fund is not shown.", "rows": [{"ticker": "ZZNR", "name": "NORTHERN RESOURCES", "asset_class": "Equity", "weight": "9.00"}, {"ticker": None, "name": "ZZ RESOURCE FUND (fictional held fund)", "asset_class": "Investment fund", "weight": "6.00", "note": "a held fund line; not looked through"}, {"ticker": "ZZCP", "name": "COMPUTE PARTNERS", "asset_class": "Equity", "weight": "40.00"}]}}},
            "companies": {"ZZNR": {"ticker": "ZZNR", "name": "Northern Resources (fictional)", "issuer_key": "fict:ZZNR", "pool": "practice"}, "ZZCP": {"ticker": "ZZCP", "name": "Compute Partners (fictional)", "issuer_key": "fict:ZZCP", "pool": "practice"}}}


def init(root, *, f15_whole_units: bool = False) -> dict:
    root = pathlib.Path(root).resolve()
    if root.exists() and any(root.iterdir()):
        raise DeltaRefusal("PRACTICE_NOT_EMPTY", f"{root} must be a new or empty directory; nothing was written")
    desk = root / "desk"; src = root / SRC
    for p in (desk / "scenarios", desk / "theses", desk / "review", desk / "changes", desk / "workbooks/inbox", desk / "canada", desk / "c/ZZNR", desk / "c/ZZCP", src, root / "research", root / "out", root / "evidence"):
        p.mkdir(parents=True, exist_ok=True)
    DeltaStore(root / "research/ledger", create=True)
    (desk / "DESK.json").write_text(json.dumps(_meta(), ensure_ascii=False)); R.mark_isolated(desk, "R03-13 practice workspace (fictional data only)")
    (desk / "canada/CATALOG_v1.json").write_text(json.dumps(catalog(), ensure_ascii=False)); (desk / "canada/CURRENT.txt").write_text("CATALOG_v1.json\n")
    manifest = []; shas = {}
    for name, (url, published, retrieved, html) in DOCS.items():
        if f15_whole_units and name.startswith("zzfx_"):
            html = html.replace(USD, "(amounts in whole U.S. dollars)")
        (src / name).write_text(html, encoding="utf-8"); shas[name] = _sha(html)
        manifest.append({"name": name, "url": url, "status": "RETRIEVED", "sha256": shas[name], "retrieved_at": retrieved, "final_url": url, "content_type": "text/html"})
    (src / "FETCH.json").write_text(json.dumps({"documents": manifest}, indent=1))
    from v9.delta import thesis_view as TV
    (desk / "theses").mkdir(exist_ok=True)
    idx = SI.build(root, ledger_file=None)
    for name, (url, published, _r, _h) in DOCS.items():
        d = idx["documents"][shas[name]]; d["roles"] = ["FIXTURE"]; d["publication"] = [{"source_id": f"fictional:{name}", "version": 1, "url": url, "title": name, "form": "FICTIONAL", "issuer": "fictional", "accession": ("fict-acc-zzcp-q3" if name.startswith("zzcp_q3") else None), "published_at": published, "published_at_status": "OBSERVED", "rights": "FICTIONAL"}]
    ip = SI.index_path(desk); ip.parent.mkdir(parents=True, exist_ok=True); ip.write_text(json.dumps(idx, sort_keys=True))
    class _D:                                                                        # enough of a desk to reach the thesis store before Desk() can be built
        pass
    from v9.delta import desk as K
    dk = K.Desk(desk); st = TV.store_for(dk); out = {"root": str(root), "desk": str(desk), "workspace": str(root / "research/ledger"), "out": str(root / "out"), "documents": {k: shas[k] for k in shas}, "theses": {}}
    q3, q3url = shas["zznr_q3.htm"], DOCS["zznr_q3.htm"][0]; cp, cpurl = shas["zzcp_q3.htm"], DOCS["zzcp_q3.htm"][0]
    cases = {"ZZNR": (_case("ZZNR", opening="50", obligation="100", ccy="CAD", ev={"ob": [_citation(q3url, q3, "Capital commitments 25", "25", "CAD_million")], "cash": _citation(q3url, q3, "Cash and cash equivalents 80", "80", "CAD_million")}), "CAD", "50", "80"),
             "ZZCP": (_case("ZZCP", opening="50", obligation="100", ccy="USD", ev={"ob": [], "cash": _citation(cpurl, cp, "Cash and cash equivalents 50", "50", "USD_million")}), "USD", "50", "0")}
    for t, (case, ccy, o_, inflow) in cases.items():
        spec = _spec(t, case, ccy=ccy, opening=o_, inflow=inflow); st.save_case(case); r = st.save(spec, thesis_id=f"{t}-T1", note=LABEL); out["theses"][t] = {"id": r["thesis_id"], "version": r["version"]}
    (root / "PRACTICE_MANIFEST.json").write_text(json.dumps({"label": LABEL, "created_by": "v9.delta.practice", **{k: out[k] for k in ("documents", "theses")}}, indent=1))
    return out


def calendar_period_payment(ccy="CAD") -> dict:
    """The February example from the demonstration manifest: opening 50, payment 100 on 10 February, receipt 80 on 20 February."""
    from v9.delta import paycal as PC
    return {"schema": PC.SCHEMA, "label": "February payment calendar (fictional)", "fictional": True, "currency": ccy, "unit": f"{ccy} millions", "accounts": [{"key": "unrestricted", "label": "Usable cash", "opening": "50", "allowed_uses": ["debt"], "restriction_basis": "IMPLEMENTATION_LIMIT"}],
            "items": [{"id": "payment", "kind": "payment", "date": "2027-02-10", "amount": "100", "use": "debt", "label": "Note payment", "status": "DISCLOSED"}, {"id": "receipt", "kind": "receipt", "date": "2027-02-20", "amount": "80", "account": "unrestricted", "label": "Customer receipt", "status": "ASSUMED"}]}


def calendar_restricted(ccy="USD") -> dict:
    c = calendar_period_payment(ccy); c["label"] = "Restricted funding calendar (fictional)"
    c["accounts"].append({"key": "project", "label": "Project-restricted cash", "opening": "60", "allowed_uses": ["project"], "restriction_basis": "CONTRACT", "ref": "fictional project agreement", "release_to": ["unrestricted"]})
    c["items"].append({"id": "release", "kind": "transfer", "from": "project", "to": "unrestricted", "amount": "60", "label": "Project release", "status": "ASSUMED", "date": None, "unknown_prerequisite": "release condition not stated in any document on file"})
    return c


def seed_financing(root) -> dict:
    """R03-14: three fictional projects with the order's calendars (F1–F5) as members. Alternatives, bindings and comparisons are left for the user to enter."""
    from v9.delta import desk as K, financing as FN, paycal as PC, rproject as P
    d = K.Desk(pathlib.Path(root) / "desk")
    if not R.is_isolated(d.root):
        raise DeltaRefusal("NOT_AN_ISOLATED_WORKSPACE", "financing practice data is written only to a practice workspace")
    plan = {"A": ("Route A — equity or debt before a payment (fictional)", "Under these stated terms, which payment is affected, what remains afterwards, and what happens to the share count?", ["F2"]),
            "B": ("Route B — restricted cash and a conditional receipt (fictional)", "Which eligible cash pays each payment, and what must happen before it?", ["F1", "F4", "F5"]),
            "C": ("Route C — convertible: redeem or convert (fictional)", "Redeeming or converting the convertible: what happens to cash and to the share count?", ["F3"])}
    out = {}
    for k, (name, q, cals) in plan.items():
        pj = P.create(d, name=name, question=q)
        for c in cals:
            r = PC.save(d, FN.fixture_calendar(c), name=f"{c} calendar (fictional)", project=pj["id"]); pj = P.add_member(d, pj, {"kind": "SCHEDULE", "id": r["id"], "rev": r["revision"], "label": f"{c} calendar"})
        out[k] = {"project": pj["id"], "calendars": [m["id"] for m in pj["body"]["members"] if m["kind"] == "SCHEDULE"]}
    return out


def _seed_semantics2(d, F, P) -> dict:
    """R03-16: fictional semantics/2 plans (USD units, January 2027): a stated order that leaves a payment order-dependent, interest
    after a principal change sharing cash with a later coupon (through a hypothetical release), a same-day release with no stated
    order, and a fee paid after its disbursement. Labelled fictional; no real company, account or instrument."""
    E = "ZZ Fixture Co"; lbl = "FICTIONAL PRACTICE (R03-16)"
    def base(name, **kw):
        p = {"schema": F.SCHEMA, "semantics": F.SEMANTICS, "fictional": True, "label": f"{lbl} — {name}", "money_unit": "USD", "currency": "USD", "share_unit": "shares", "share_class": "common", "entity": E, "opening_shares": "1000",
             "horizon_end": "2027-02-28", "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True}, "operating_uses": {"included": [], "omitted": []}, "opening": {"as_of": "2027-01-01", "pools": [pool("0")]},
             "obligations": [], "receipts": [], "facilities": [], "instruments": [], "actions": [], "ordering": {"same_day": "UNKNOWN"}}
        p.update(kw); return p
    def pool(a, key="ops", uses="ANY"):
        return {"key": key, "label": key, "amount": a, "entity": E, "permitted_uses": uses, "origin": "ASSUMPTION"}
    def ob(i, dt, a, use="debt", **kw):
        return {"id": i, "date": dt, "amount": a, "use": use, "entity": E, "label": f"Payment {i}", "origin": "ASSUMPTION"} | kw
    note = {"id": "NA", "label": "Fictional note NA", "principal": "100", "conversion": {"form": "PRICE", "value": "1", "origin": "ASSUMPTION"}, "share_policy": "FLOOR_NO_CASH", "features": [], "partial_settlement": {"permitted": True, "origin": "ASSUMPTION"}, "origin": "ASSUMPTION"}
    plans = {
        "interleaving": base("stated order and an order-dependent payment", receipts=[{"id": "R1", "date": "2027-01-03", "amount": "10", "pool": "ops", "entity": E, "permitted_uses": "ANY", "label": "Receipt R1", "origin": "ASSUMPTION", "timing": "CONFIRMED"}],
                             obligations=[ob("P1", "2027-01-03", "4"), ob("P2", "2027-01-03", "6")], ordering={"same_day": "UNKNOWN", "precedence": [["R1", "P1"]]}),
        "interest_scope": base("interest after a principal change, shared cash via a hypothetical release", opening={"as_of": "2027-01-01", "pools": [pool("20", "a", ["debt"]), pool("10", "z", ["equipment"])]}, instruments=[note],
                               actions=[{"id": "CVA", "kind": "CONVERT", "instrument": "NA", "principal": "40", "date": "2027-01-02", "entity": E, "label": "Convert 40", "origin": "ASSUMPTION"},
                                        {"id": "T", "kind": "TRANSFER", "date": "2027-01-04", "amount": "20", "from_pool": "a", "from_entity": E, "from_uses": ["debt"], "to_pool": "b", "to_entity": E, "currency": "USD",
                                         "restriction_rule": {"kind": "RELEASE", "basis": "HYPOTHETICAL", "new_uses": ["coupon"], "text": "fictional release"}, "label": "Transfer T", "origin": "ASSUMPTION"}],
                               obligations=[ob("A", "2027-01-03", "10", instrument="NA", instrument_role="INTEREST", interest_basis={"kind": "PRINCIPAL_DEPENDENT_NOT_MODELLED", "origin": "ASSUMPTION"}), ob("B", "2027-01-05", "15", use="coupon"), ob("C", "2027-01-05", "10", use="equipment")]),
        "release_unordered": base("same-day release with no stated order", opening={"as_of": "2027-01-01", "pools": [pool("20", "eq", ["equipment"])]},
                                  actions=[{"id": "T5", "kind": "TRANSFER", "date": "2027-01-03", "amount": "5", "from_pool": "eq", "from_entity": E, "from_uses": ["equipment"], "to_pool": "cpn", "to_entity": E, "currency": "USD",
                                            "restriction_rule": {"kind": "RELEASE", "basis": "HYPOTHETICAL", "new_uses": ["coupon"]}, "label": "Release 5", "origin": "ASSUMPTION"}], obligations=[ob("C", "2027-01-03", "5", use="coupon")]),
        "fee_after_disbursement": base("fee paid after its disbursement", facilities=[{"id": "F", "kind": "NON_REVOLVING", "capacity": "100", "outstanding": "0", "origin": "ASSUMPTION"}],
                                       actions=[{"id": "D", "kind": "DRAW", "facility": "F", "gross": "10", "fee": {"amount": "2", "timing": "POST_DISBURSEMENT"}, "date": "2027-01-03", "timing": "CONFIRMED", "pool": "ops", "entity": E, "permitted_uses": "ANY", "label": "Draw 10", "origin": "ASSUMPTION"}])}
    ps = P.create(d, name="Route S — stated order, interest scope and transfers (fictional)", question="Which listed payments are covered when the same-day order, interest after a principal change and restricted transfers are stated explicitly?")
    out = {}
    for k, p in plans.items():
        out[k] = F.save(d, p, F.preview(p)["token"], project=ps["id"])["id"]
    return {"project": ps["id"], "plans": out}


def _seed_revision(d, F, P, root) -> dict:
    """R03-16 S2: fictional source-revision practice. An association on the fictional F6 cell (USD request), a revised version of it
    (CAD request), a plan whose receipt is bound to the first version, a note that mentions the association without a typed
    dependency (impact unknown), and the F07 joint-sensitivity plan. Labelled fictional; isolated workspace only."""
    from v9.delta import citectx as CX, ctxbind as CB
    f6 = pathlib.Path(root) / "v10/sources/practice_r0313/zzpa_f6.htm"
    if not f6.is_file():
        return {}
    st = R.ResearchStore(d.root); E = "ZZ Fixture Co"
    pr_ = P.create(d, name="Route R — source revision and sensitivity (fictional)", question="If the cited cash context is replaced, which drafts change, which cannot be traced, and which conditions change the result?")
    raw = f6.read_bytes(); pp = CB.propose(raw, 0, 2, 1)
    prop = {"state": "PROPOSED", "question": {"tid": "ZZ-PRACTICE (fictional, no question)", "version": 1}, "citation": {"fact_id": "fact:ZZPA:parent.cash.20260930 (fictional)", "sha256": pp["locator"]["doc_sha256"], "value": "10", "unit": "USD_million", "quote": "Parent A cash"}, "proposal": pp, "dei_mapping": {}}
    def assoc(req, parent=None, note=""):
        body = CX.draft(prop, req, use_source_mapping=False); body["note"] = note
        cb = CB.save(d, body.pop("binding_body"), project=pr_["id"], name="Context of the F6 Parent A cash cell (fictional)")
        body["binding"] = {"id": cb["id"], "rev": cb["revision"]}; body["project"] = pr_["id"]
        return st.save("CITATION_CONTEXT", body, parent=parent, name="Citation context (fictional F6 Parent A cash)")
    a1 = assoc({"currency": "USD", "period": {"type": "POINT", "end": "2026-09-30"}}, note="fictional: USD instant request")
    a2 = assoc({"currency": "CAD", "period": {"type": "POINT", "end": "2026-09-30"}}, parent=a1, note="fictional revision: CAD request")
    base = {"schema": F.SCHEMA, "semantics": F.SEMANTICS, "fictional": True, "money_unit": "USD", "currency": "USD", "share_unit": "shares", "share_class": "common", "entity": E, "opening_shares": "1000", "horizon_end": "2027-02-28",
            "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True}, "operating_uses": {"included": [], "omitted": []}, "opening": {"as_of": "2027-01-01", "pools": [{"key": "ops", "label": "ops", "amount": "0", "entity": E, "permitted_uses": "ANY", "origin": "ASSUMPTION"}]},
            "obligations": [], "receipts": [], "facilities": [], "instruments": [], "actions": [], "ordering": {"same_day": "UNKNOWN"}}
    p1 = dict(base, label="FICTIONAL PRACTICE (R03-16) — receipt bound to the cash context", ordering={"same_day": "RECEIPTS_FIRST", "basis": "ASSUMPTION"},
              receipts=[{"id": "R10", "date": "2027-01-03", "amount": "10", "pool": "ops", "entity": E, "permitted_uses": "ANY", "label": "Receipt cited from the context", "origin": "ASSUMPTION", "timing": "CONFIRMED",
                         "context_ref": {"id": a1["id"], "rev": 1, "recorded_state": CX.check(d, st.get(a1["id"], 1))["state"]}}],
              obligations=[{"id": "P10", "date": "2027-01-03", "amount": "10", "use": "debt", "entity": E, "label": "Payment 10", "origin": "ASSUMPTION"}])
    rp = F.save(d, p1, F.preview(p1)["token"], project=pr_["id"])
    nt = st.save("NOTE", {"text": f"fictional working note: cross-check against {a1['id']} before relying on the receipt", "project": pr_["id"]}, name="Working note (mentions the association; no typed dependency)")
    p7 = dict(base, label="FICTIONAL PRACTICE (R03-16) — joint conditions A and B with a 0 or 6 fee",
              facilities=[{"id": "F", "kind": "NON_REVOLVING", "capacity": "100", "outstanding": "0", "origin": "ASSUMPTION"}],
              actions=[{"id": "D35", "kind": "DRAW", "facility": "F", "gross": "35", "fee": {"amount": "0"}, "date": "2027-01-04", "timing": "CONFIRMED", "pool": "ops", "entity": E, "permitted_uses": "ANY", "label": "Receipt 35 (only when A and B)", "origin": "ASSUMPTION"}],
              obligations=[{"id": "DUE30", "date": "2027-01-05", "amount": "30", "use": "debt", "entity": E, "label": "Due 30", "origin": "ASSUMPTION"}],
              sensitivity={"axes": [{"name": "A", "values": [False, True]}, {"name": "B", "values": [False, True]}, {"name": "fee", "values": ["0", "6"]}], "include": {"D35": ["A", "B"]}, "set": [{"action": "D35", "field": "fee.amount", "axis": "fee"}]})
    r7 = F.save(d, p7, F.preview(p7)["token"], project=pr_["id"])
    return {"project": pr_["id"], "association": a1["id"], "association_revised_rev": a2["revision"], "plan": rp["id"], "note": nt["id"], "sensitivity_plan": r7["id"]}


def _seed_etf(d, F, P) -> dict:
    """R03-16 S4: fictional dated holdings (a parent with a direct line and a held fund, a written-option fund, a swap-based fund) and
    a fictional company condition (a funding plan with a 5 USD shortfall). Labelled fictional."""
    from v9.delta import etfrel as ER
    st = R.ResearchStore(d.root); E = "ZZ Fixture Co"
    pe = P.create(d, name="Route E — company condition and dated ETF relationships (fictional)", question="Which fictional funds hold or reference company Q on the same dated basis, and what stays unresolved?")
    snaps = dict(ER.fixture("F12")); snaps.update(ER.fixture("F13")); snaps["G"] = ER.fixture("F12_swap_child")["G"]; snaps["PARENT2"] = dict(ER.fixture("F12_swap_child")["PARENT"], fund="PARENT2")
    out = {}
    for f, b in snaps.items():
        b = dict(b, project=pe["id"]); out[f] = st.save("ETF_HOLDINGS", b, name=f"Holdings of {f} (fictional, {b['as_of']})")["id"]
    cond = {"schema": F.SCHEMA, "semantics": F.SEMANTICS, "fictional": True, "label": "FICTIONAL PRACTICE (R03-16) — company Q: a 5 USD shortfall", "money_unit": "USD", "currency": "USD", "share_unit": "shares", "share_class": "common",
            "entity": "Q (fictional)", "opening_shares": "1000", "horizon_end": "2027-02-28", "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True}, "operating_uses": {"included": [], "omitted": []},
            "opening": {"as_of": "2027-01-01", "pools": [{"key": "ops", "label": "ops", "amount": "15", "entity": "Q (fictional)", "permitted_uses": "ANY", "origin": "ASSUMPTION"}]},
            "obligations": [{"id": "P20", "date": "2027-01-05", "amount": "20", "use": "debt", "entity": "Q (fictional)", "label": "Payment 20", "origin": "ASSUMPTION"}], "receipts": [], "facilities": [], "instruments": [], "actions": [], "ordering": {"same_day": "UNKNOWN"}}
    rp = F.save(d, cond, F.preview(cond)["token"], project=pe["id"])
    return {"project": pe["id"], "holdings": out, "plan": rp["id"]}


def seed_funding(root, *, existing_f15=None) -> dict:
    """R03-15: fictional funding-plan projects. Route F holds K-fixture plans, a recovery plan with listed options, a legacy calendar,
    alternative and comparison (for an explicit migration), and a checkpoint. Route M holds the settlement fixtures. All labelled fictional."""
    import copy as _copy
    from v9.delta import desk as K, financing as FN, fplan as F, paycal as PC, pcheck as CK, rproject as P
    d = K.Desk(pathlib.Path(root) / "desk")
    if not R.is_isolated(d.root):
        raise DeltaRefusal("NOT_AN_ISOLATED_WORKSPACE", "funding practice data is written only to a practice workspace")
    out = {}
    pj = P.create(d, name="Route F — dated funding plans (fictional)", question="Which listed payments can these dated actions cover, what stays unpaid, and what happens to the share count?")
    cal = PC.save(d, FN.fixture_calendar("F2"), name="F2 calendar (fictional)", project=pj["id"]); pj = P.add_member(d, pj, {"kind": "SCHEDULE", "id": cal["id"], "rev": cal["revision"], "label": "F2 calendar"})
    alt = FN.save(d, {k: v for k, v in FN.fixture_alternative("F2-EQ").items() if k != "id"}, project=pj["id"])
    FN.save_comparison(d, cal, [alt], question=pj["body"]["question"], name="Legacy comparison (R03-14 engine)", project=pj["id"])
    plans = {}
    for k in ("K02:staged", "K02:equity_late", "K05", "K06", "K09"):
        p = F.fixture(k); plans[k] = F.save(d, p, F.preview(p)["token"], project=pj["id"])["id"]
    rp = F.fixture("K02"); rp["actions"] = []; rp["label"] = F.FIXTURE_LABEL + " — recovery: which listed options pay the 25"
    rp["options"] = [F._draw("D20", 2, "20"), F._eq("E9", 2, "9", price="1"), F._draw("D30", 2, "30")]
    plans["recovery"] = F.save(d, rp, F.preview(rp)["token"], project=pj["id"])["id"]
    ck, pj = CK.checkpoint_and_attach(d, pj, note="practice checkpoint (fictional)")
    out["F"] = {"project": pj["id"], "plans": plans, "checkpoint": ck["id"]}
    pm = P.create(d, name="Route M — redemption, conversion and a fixed split (fictional)", question="Redeem, convert or settle with a fixed split: cash, principal and share count?")
    mp = {}
    for k in ("K07", "K07:sequence", "K07:unfunded", "K08:price_floor"):
        p = F.fixture(k); mp[k] = F.save(d, p, F.preview(p)["token"], project=pm["id"])["id"]
    red = F.fixture("K07"); red["label"] = F.FIXTURE_LABEL + " — cash redemption of 30"; red["actions"] = [{"id": "RD30", "kind": "REDEEM", "instrument": "CV", "principal": "30", "interest": "2", "date": "2026-12-03", "use": "debt", "entity": F.E0, "label": "Redeem 30 in cash", "origin": "ASSUMPTION"}]
    cv = F.fixture("K07"); cv["label"] = F.FIXTURE_LABEL + " — conversion of 30"; cv["actions"] = [{"id": "CV30", "kind": "CONVERT", "instrument": "CV", "principal": "30", "interest": "2", "date": "2026-12-03", "use": "debt", "entity": F.E0, "label": "Convert 30", "origin": "ASSUMPTION"}]
    for k, p in (("redeem30", red), ("convert30", cv)):
        mp[k] = F.save(d, p, F.preview(p)["token"], project=pm["id"])["id"]
    out["M"] = {"project": pm["id"], "plans": mp}
    out["S"] = _seed_semantics2(d, F, P)
    out["R"] = _seed_revision(d, F, P, root)
    out["E"] = _seed_etf(d, F, P)
    pw = P.create(d, name="Route W — controlled funding workbook (fictional)", question="If the equity receipt is 12 instead of 10, what happens to the same-day payment and the end cash?")
    p9 = {"schema": F.SCHEMA, "semantics": F.SEMANTICS, "fictional": True, "label": "FICTIONAL PRACTICE (R03-16) — equity receipt and a same-day payment (F09)", "money_unit": "USD", "currency": "USD", "share_unit": "shares", "share_class": "common", "entity": "ZZ Fixture Co",
          "opening_shares": "1000", "horizon_end": "2027-02-28", "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True}, "operating_uses": {"included": [], "omitted": []},
          "opening": {"as_of": "2027-01-01", "pools": [{"key": "ops", "label": "Operating account", "amount": "15", "entity": "ZZ Fixture Co", "permitted_uses": "ANY", "origin": "ASSUMPTION"}]},
          "actions": [{"id": "EQ10", "kind": "EQUITY", "gross": "10", "fee": {"amount": "0"}, "price": "1", "date": "2027-01-03", "timing": "CONFIRMED", "pool": "ops", "entity": "ZZ Fixture Co", "permitted_uses": "ANY", "share_class": "common", "label": "Equity receipt 10 (editable)", "origin": "ASSUMPTION"}],
          "obligations": [{"id": "DUE20", "date": "2027-01-03", "amount": "20", "use": "debt", "entity": "ZZ Fixture Co", "label": "Payment 20", "origin": "ASSUMPTION"}], "receipts": [], "facilities": [], "instruments": [], "ordering": {"same_day": "RECEIPTS_FIRST", "basis": "ASSUMPTION"}}
    out["W"] = {"project": pw["id"], "plan": F.save(d, p9, F.preview(p9)["token"], project=pw["id"])["id"]}
    # a fictional citation-context association on the fictional F6 document, kept with Route F (for packages and recipients)
    from v9.delta import citectx as CX, ctxbind as CB
    f6 = pathlib.Path(root) / "v10/sources/practice_r0313/zzpa_f6.htm"
    if f6.is_file():
        raw = f6.read_bytes(); pr = CB.propose(raw, 0, 1, 1)
        prop = {"state": "PROPOSED", "question": {"tid": "ZZ-PRACTICE (fictional, no question)", "version": 1}, "citation": {"fact_id": "fact:ZZPA:subb.restricted.20260930 (fictional)", "sha256": pr["locator"]["doc_sha256"], "value": "60", "unit": "USD_million", "quote": "Subsidiary B restricted cash"}, "proposal": pr, "dei_mapping": {}}
        req = {"entity": {"name": "Parent A", "consolidation": "CONSOLIDATED"}, "currency": "CAD", "period": {"type": "POINT", "end": "2026-09-30"}}
        body = CX.draft(prop, req, use_source_mapping=False); body["note"] = "fictional practice association: Subsidiary B / USD / tagged instant against Parent A / CAD"
        cb = CB.save(d, body.pop("binding_body"), project=pj["id"], name="Context of the F6 Subsidiary B cell (fictional)")
        body["binding"] = {"id": cb["id"], "rev": cb["revision"]}; body["project"] = pj["id"]
        out["F"]["association"] = R.ResearchStore(d.root).save("CITATION_CONTEXT", body, name="Citation context (fictional F6 cell)")["id"]
    # The question journey already established F15 in whole USD in this workspace.
    out["F15"] = existing_f15 if existing_f15 is not None else seed_f15(d, root)
    return out


def _seed_f15_question(d, root, *, whole_units: bool = False) -> dict:
    """The F15 issuer as a practice company (ZZFX, 'ZZ Fixture Co') with ONE question ZZFX-T1 whose two citations pin the S0 bytes by the
    fixture's fact id, row label, value and unit. No context is made here: the user binds a citation through /thesis/context (citectx.propose
    selects it by its fact id). Adds the company to this practice desk and saves the case and the question through the thesis store."""
    from v9.delta import thesis_view as TV
    desk = pathlib.Path(d.root); url, _p, retrieved, _html = DOCS["zzfx_s0.htm"]; s0 = _sha((pathlib.Path(root) / SRC / "zzfx_s0.htm").read_bytes())
    meta = json.loads((desk / "DESK.json").read_text())
    meta["pools"]["practice"] = list(dict.fromkeys(meta["pools"]["practice"] + [F15_TICKER]))
    meta["companies"][F15_TICKER] = {"name": F15_ENTITY, "pool": "practice", "files_dir": f"c/{F15_TICKER}", "coverage": {"state": "IDENTITY_ONLY", "detail": {"en": LABEL, "fr": LABEL}}, "freshness": {"label": {"en": "practice", "fr": "exercice"}}, "latest_filing": None}
    (desk / "c" / F15_TICKER).mkdir(parents=True, exist_ok=True); (desk / "DESK.json").write_text(json.dumps(meta, ensure_ascii=False)); d.meta = meta
    obls = []; facts = {}
    for key, (fid, row_label, value, label) in F15_FACTS.items():
        cit = dict(_citation(url, s0, row_label, value, "USD" if whole_units else "USD_million"), fact_id=fid, date="2027-01-03", available_at=retrieved[:10])
        obls.append({"key": key, "kind": "scheduled", "label": label, "opening_principal": value, "schedule": {"2027": value}, "basis": "fictional", "evidence": [cit]}); facts[key] = fid
    case = dict(_case(F15_TICKER, opening="40", obligation="0", ccy="USD", ev={"ob": [], "cash": None}), obligations=obls)
    case["accounts"][0]["opening"] = {"value": "40", "date": "2026-12-31"}
    if whole_units:
        case["unit"] = "USD units; shares"
    spec = _spec(F15_TICKER, case, ccy="USD", opening="40", inflow="0")
    if whole_units:
        spec["unit"] = "USD units"
        spec["spec_digest"] = T.spec_digest(spec)
    st = TV.store_for(d); st.save_case(case); r = st.save(spec, thesis_id=f"{F15_TICKER}-T1", note=LABEL)
    return {"ticker": F15_TICKER, "entity": F15_ENTITY, "question": {"tid": r["thesis_id"], "version": r["version"]}, "document": s0, "facts": facts}


# ---------------------------------------------------------------- R03-22 W05: portable legacy (template-1) workbook fixture (fictional)
LEGACY_WB = "ZZNR_template1_FICTIONAL_customer.xlsx"


def seed_legacy_workbook(d, *, lang: str = "en") -> dict:
    """R03-22 W05: the legacy template-1 copy workflow on a practice desk, without any real desk. Adds a FICTIONAL correction of
    ZZNR-T1 (case v2 corrects v1: the 2027 note payment is 90, not 100) as ZZNR-T1 v2 and writes the template-1 workbook made from
    ZZNR-T1 v1 by the product's own template constructor into desk/workbooks/inbox. Returns the cells the legacy proposal must
    change and the engine's expected recalculated outputs. Nothing is confirmed here: the confirmation is the user's."""
    from v9.delta import thesis_view as TV, workbook_view as WV, xlupdate as X
    st = TV.store_for(d); cur = st.get("ZZNR-T1")
    if cur["version"] != 1:
        raise DeltaRefusal("PRACTICE_NOT_EMPTY", "ZZNR-T1 already has a later version; nothing was written")
    inbox = pathlib.Path(d.root) / "workbooks" / "inbox"; inbox.mkdir(parents=True, exist_ok=True)
    if (inbox / LEGACY_WB).exists():
        raise DeltaRefusal("PRACTICE_NOT_EMPTY", f"{LEGACY_WB} already exists; nothing was written")
    data, _ct, _fn = WV.template_file(d, lang, "ZZNR", {"tid": ["ZZNR-T1"], "v": ["1"]})
    c1 = st.case(cur["spec"]["case"]["digest"]); c2 = json.loads(json.dumps(c1))
    c2["version"] = 2; c2["obligations"][0]["opening_principal"] = "90"; c2["obligations"][0]["schedule"] = {"2027": "90"}
    c2["revision"] = {"corrects_version": 1, "en": "FICTIONAL correction: the 2027 note payment is 90, not 100.", "fr": "Correction FICTIVE : le paiement de billet 2027 est de 90, et non de 100."}
    s2 = json.loads(json.dumps(cur["spec"])); s2["case"] = {"entity": "ZZNR", "version": 2, "digest": w.digest(c2)}; s2.pop("spec_digest", None); s2["spec_digest"] = T.spec_digest(s2)
    st.save_case(c2); r2 = st.save(s2, thesis_id="ZZNR-T1", note="FICTIONAL PRACTICE (R03-22): correction of v1 for the legacy workbook copy fixture")
    (inbox / LEGACY_WB).write_bytes(data)
    f1, f2 = X.flows(cur["spec"], c1), X.flows(s2, c2)
    return {"workbook": LEGACY_WB, "sha256": _sha(data), "company": "ZZNR", "thesis": "ZZNR-T1", "from_version": 1, "to_version": r2["version"],
            "changed_inputs": {k: {"old": f1["values"][k], "new": f2["values"][k]} for k in f2["values"] if f1["values"].get(k) != f2["values"][k]},
            "expected_after_recalculation": WV.expected_from_engine(s2, c2), "expected_before": WV.expected_from_engine(cur["spec"], c1),
            "start": "/workbook?company=ZZNR&tid=ZZNR-T1&lang=en"}


# ---------------------------------------------------------------- R03-22 W01: sourced financing-action amounts (fictional)
FIN_HEAD = "January 2, 2027"; WHOLE = "(amounts in whole U.S. dollars)"
FIN_ROWS = {"draw": "Draw amount", "repay": "Repayment amount", "convert": "Conversion principal (note NC)", "convert3": "Whole-share conversion principal", "mtotal": "Mixed total principal",
            "mcash": "Mixed cash principal", "mshare": "Mixed share principal", "drawcap": "Draw within capacity", "equity": "Equity proceeds", "redeem": "Redemption principal", "drawdone": "Draw completed"}
FIN_S0 = {"draw": "30", "repay": "30", "convert": "30", "convert3": "30", "mtotal": "30", "mcash": "12", "mshare": "18", "drawcap": "30", "equity": "20", "redeem": "30", "drawdone": "30"}
FIN_S1 = {"draw": "28", "repay": "28", "convert": "28", "convert3": "28", "mtotal": "28", "mcash": "11", "mshare": "17", "drawcap": "32", "equity": "18", "redeem": "28", "drawdone": "28"}
FIN_S1B = dict(FIN_S0, mcash="10")
FIN_DOCS = {"zzfx_fin_s0.htm": ("https://fictional.invalid/zzfx/financing.htm", "2026-11-20T12:00:00Z", "2026-11-21T01:00:00Z", "Fixture Co financing actions (S0)", FIN_S0),
            "zzfx_fin_s1.htm": ("https://fictional.invalid/zzfx/financing.htm", "2026-12-01T12:00:00Z", "2026-12-02T01:00:00Z", "Fixture Co financing actions, revised (S1)", FIN_S1),
            "zzfx_fin_s1b.htm": ("https://fictional.invalid/zzfx/financing.htm", "2026-12-03T12:00:00Z", "2026-12-04T01:00:00Z", "Fixture Co financing actions, cash line revised only (S1b)", FIN_S1B)}


def seed_action_sources(d, root) -> dict:
    """R03-22 W01 fixture (fictional; isolated workspace only; needs the ZZFX question journey first). Writes three fictional
    financing documents (S0, S1 = every line revised once, S1b = only the mixed cash line revised) into this workspace's
    archive, indexes them as fixtures, and adds question ZZFX-T2 whose citations pin the S0 lines by fact id. No association
    and no plan is created: the user binds a citation through /thesis/context and builds the plan in the editor."""
    from v9.delta import thesis_view as TV
    root = pathlib.Path(root); src = root / SRC; desk = pathlib.Path(d.root)
    if F15_TICKER not in json.loads((desk / "DESK.json").read_text()).get("companies", {}):
        raise DeltaRefusal("PRACTICE_ORDER", "add the ZZFX question journey first (practice-init --question-journey); nothing was written")
    shas = {}; log = json.loads((src / "FETCH.json").read_text())
    for name, (url, published, retrieved, title, vals) in FIN_DOCS.items():
        html = _doc(title, _t(WHOLE, [FIN_HEAD], [[FIN_ROWS[k], vals[k]] for k in FIN_ROWS]))
        if (src / name).exists():
            raise DeltaRefusal("PRACTICE_NOT_EMPTY", f"{name} already exists; nothing was written")
        (src / name).write_text(html, encoding="utf-8"); shas[name] = _sha(html)
        log["documents"].append({"name": name, "url": url, "status": "RETRIEVED", "sha256": shas[name], "retrieved_at": retrieved, "final_url": url, "content_type": "text/html"})
    (src / "FETCH.json").write_text(json.dumps(log, indent=1))
    ip = SI.index_path(desk); old = json.loads(ip.read_text()); idx = SI.build(root, ledger_file=None)
    for h, doc in idx["documents"].items():
        if h in old["documents"]:
            idx["documents"][h] = old["documents"][h]
    for name, (url, published, _r, _t_, _v) in FIN_DOCS.items():
        x = idx["documents"][shas[name]]; x["roles"] = ["FIXTURE"]
        x["publication"] = [{"source_id": f"fictional:{name}", "version": 1, "url": url, "title": name, "form": "FICTIONAL", "issuer": "fictional", "accession": None, "published_at": published, "published_at_status": "OBSERVED", "rights": "FICTIONAL"}]
    ip.write_text(json.dumps(idx, sort_keys=True))
    s0 = shas["zzfx_fin_s0.htm"]; url = FIN_DOCS["zzfx_fin_s0.htm"][0]; retrieved = FIN_DOCS["zzfx_fin_s0.htm"][2]; obls = []; facts = {}
    for key, row in FIN_ROWS.items():
        fid = f"fact:ZZFX:fin-{key} (fictional)"
        cit = dict(_citation(url, s0, row, FIN_S0[key], "USD"), fact_id=fid, date="2027-01-02", available_at=retrieved[:10])
        obls.append({"key": f"fin_{key}", "kind": "scheduled", "label": {"en": row, "fr": row}, "opening_principal": FIN_S0[key], "schedule": {"2027": FIN_S0[key]}, "basis": "fictional", "evidence": [cit]}); facts[key] = fid
    case = dict(_case(F15_TICKER, opening="40", obligation="0", ccy="USD", ev={"ob": [], "cash": None}), obligations=obls, unit="USD units; shares")
    case["accounts"][0]["opening"] = {"value": "40", "date": "2026-12-31"}
    st = TV.store_for(d)
    spec = _spec(F15_TICKER, case, ccy="USD", opening="40", inflow="0"); spec["unit"] = "USD units"; spec["label"] = "FICTIONAL PRACTICE (R03-22) — financing action sources"; spec["spec_digest"] = T.spec_digest(spec)
    st.save_case(case); r = st.save(spec, thesis_id=f"{F15_TICKER}-T2", note=LABEL)
    return {"documents": {k[:-4]: v for k, v in shas.items()}, "question": {"tid": r["thesis_id"], "version": r["version"]}, "facts": facts,
            "start": f'/thesis/context?company={F15_TICKER}&tid={r["thesis_id"]}&v={r["version"]}&lang=en'}


def seed_f15(d, root, *, with_h1: bool = True, with_other_project: bool = True, with_export: bool = True, with_question: bool = False, whole_units: bool = False) -> dict:
    """R03-16B-FIX F15 literal fixture (fictional; isolated workspace only). Contexts C1 ('Payment due', S0 30) and C2 ('Service fee', S0 4) on
    the exact S0 bytes; P1: opening 30 (assumption) and DUE 30 (SOURCE, C1) -> paid 30 / end 0; P2: one context feeding two plans and two
    contexts feeding one plan (pool 40 assumption supported by C1, DUE 30 SOURCE C1, FEE 4 SOURCE C2); saved briefs B1 (P1) and B2 (P2);
    H1 a free-text note naming C1 (no typed dependency); P3 in whole USD supported by C2 with its immutable workbook export X1; P9 in
    another project citing C1. The new bytes S1 and S1' are in the same archive; nothing is revised here."""
    from v9.delta import citectx as CX, ctxbind as CB, fbrief as FB, fplan as F, rproject as P, srcrev as SR, tables as TB, wbfund as WB
    src = pathlib.Path(root) / SRC
    raws = {k: (src / f"zzfx_{k}.htm").read_bytes() for k in ("s0", "s1", "s1_missing") if (src / f"zzfx_{k}.htm").is_file()}
    if "s0" not in raws:
        return {}
    s0 = raws["s0"]
    expected = DOCS["zzfx_s0.htm"][3]
    if whole_units:
        expected = expected.replace(USD, "(amounts in whole U.S. dollars)")
    if s0 != expected.encode("utf-8"):
        raise DeltaRefusal("PRACTICE_UNIT_MISMATCH", "F15 source bytes do not match the requested fixture units; nothing was seeded")
    sha0 = _sha(s0); st = R.ResearchStore(d.root); E = "ZZ Fixture Co"
    pr_ = P.create(d, name="Route F15 — exact source revision (fictional)", question="If the cited obligation document is revised, which drafts change, which stay unresolved and which cannot be traced?")
    def ctx(row_label, fact):
        t, r, c = SR._locate(TB.extract(s0), row_label, [F15_DUE])[0]; pp = CB.propose(s0, t, r, c)
        prop = {"state": "PROPOSED", "question": {"tid": "ZZ-PRACTICE (fictional, no question)", "version": 1}, "citation": {"fact_id": fact, "sha256": sha0, "value": pp["value"]["value"], "unit": "USD" if whole_units else "USD_million", "quote": row_label}, "proposal": pp, "dei_mapping": {}}
        body = CX.draft(prop, {"currency": "USD"}, use_source_mapping=False); body["note"] = "fictional F15 context on S0"
        return CX.save(d, body, project=pr_["id"], name=f"Citation context: {row_label} (fictional S0)")
    c1 = ctx("Payment due", "fact:ZZFX:payment-due (fictional)"); c2 = ctx("Service fee", "fact:ZZFX:service-fee (fictional)")
    ref = lambda c: {"id": c["id"], "rev": c["revision"], "recorded_state": CX.check(d, c)["state"]}
    base = {"schema": F.SCHEMA, "semantics": F.SEMANTICS, "fictional": True, "money_unit": "USD" if whole_units else "USD millions", "currency": "USD", "share_unit": "shares", "share_class": "common", "entity": E, "opening_shares": "1000", "horizon_end": "2027-02-28",
            "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True}, "operating_uses": {"included": [], "omitted": []}, "receipts": [], "facilities": [], "instruments": [], "actions": [], "ordering": {"same_day": "UNKNOWN"}}
    pool = lambda amt, c=None: {"as_of": "2027-01-01", "pools": [dict({"key": "ops", "label": "Operating account", "amount": amt, "entity": E, "permitted_uses": "ANY", "origin": "ASSUMPTION"}, **({"context_ref": ref(c)} if c else {}))]}
    src_obl = lambda oid, amt, c, label: {"id": oid, "date": "2027-01-03", "amount": amt, "use": "debt", "entity": E, "label": label, "origin": "SOURCE", "ref": {"id": c["id"], "rev": c["revision"], "field": "citation.value"}, "context_ref": ref(c)}
    p1 = dict(base, label="FICTIONAL PRACTICE (R03-16B-FIX) — P1: the due amount comes from the source", opening=pool("30"), obligations=[src_obl("DUE", "30", c1, "Payment due (source)")])
    p2 = dict(base, label="FICTIONAL PRACTICE (R03-16B-FIX) — P2: two cited amounts and an assumed opening supported by the same context", opening=pool("40", c1),
              obligations=[src_obl("DUE", "30", c1, "Payment due (source)"), src_obl("FEE", "4", c2, "Service fee (source)")])
    rp1 = F.save(d, p1, F.preview(p1)["token"], project=pr_["id"]); rp2 = F.save(d, p2, F.preview(p2)["token"], project=pr_["id"])
    b1 = FB.save(d, rp1, project=pr_["id"]); b2 = FB.save(d, rp2, project=pr_["id"])
    out = {"project": pr_["id"], "documents": {k: _sha(v) for k, v in raws.items()}, "C1": c1["id"], "C2": c2["id"], "P1": rp1["id"], "P2": rp2["id"], "B1": b1["id"], "B2": b2["id"]}
    if with_export:
        p3 = dict(base, money_unit="USD", label="FICTIONAL PRACTICE (R03-16B-FIX) — P3: whole dollars, supported by C2, with a workbook export", opening=pool("10", c2),
                  obligations=[{"id": "OUT5", "date": "2027-01-03", "amount": "5", "use": "debt", "entity": E, "label": "Payment 5 (assumption)", "origin": "ASSUMPTION"}])
        rp3 = F.save(d, p3, F.preview(p3)["token"], project=pr_["id"]); out["P3"] = rp3["id"]; out["X1"] = WB.export(d, rp3, project=pr_["id"], editable=["ops"], lang="en")["id"]
    if with_h1:
        out["H1"] = st.save("NOTE", {"text": f"fictional working note: double-check {c1['id']} before relying on the due amount", "project": pr_["id"]}, name="Working note (names C1; no typed dependency)")["id"]
    if with_other_project:
        po = P.create(d, name="Route F15b — another project citing C1 (fictional)", question="Out-of-project dependent (listed, never written by a revision)")
        p9 = dict(base, label="FICTIONAL PRACTICE (R03-16B-FIX) — P9 in another project", opening=pool("5", c1), obligations=[])
        out["P9"] = F.save(d, p9, F.preview(p9)["token"], project=po["id"])["id"]; out["other_project"] = po["id"]
    if with_question:                                                                # appended last: every record above keeps its id
        out["Q"] = _seed_f15_question(d, root, whole_units=whole_units)
    return out
