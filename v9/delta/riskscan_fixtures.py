"""R03-43 xr: FICTIONAL fixtures for the risk scan (no real company, account or instrument; USD millions unless stated).
X01-X05 and X18 are the order §08 mandatory example (thesis engine, full exact contract); the rest are dated funding plans and
payment calendars. Expected findings were written by hand before the scan ran (evidence xr/EXPECTED)."""
from __future__ import annotations

import copy

from v9.delta.contracts import DeltaRefusal

LABEL = "FICTIONAL FIXTURE (R03-43 risk scan): no real company, account or instrument"
NAMES = ("X01_MANDATORY_BASE", "X02_MANDATORY_LOSS20", "X03_MANDATORY_OVERRUN20", "X04_MANDATORY_BOTH", "X05_MANDATORY_PUT80", "X06_DC06E_BLOCKED", "X06B_DC06E_FLOOR",
         "X07_RESTRICTED_GT_DEBT", "X08_FULLY_FUNDED", "X09_UNDATED_RECEIPT", "X10_FX_CONFLICT", "X11_FINANCING_DEPENDENCE", "X12_EXPECTED_CLOSE", "X13_UNFUNDED_LEG",
         "X14_RELEASE_RELIED", "X14B_RELEASE_MOVED_NOTHING", "X15_UNSOURCED", "X16_CALENDAR_PAYMENT", "X17_CALENDAR_RESTRICTED", "X18_FLOOR20_LOSS20")


# R03-44 yb: per-share questions, a dependence when a payment already fails, a bounded dependence check, a plan the engine cannot compute and
# saved financing alternatives (kept apart from NAMES so that the R03-43 expected table stays exactly as it was written)
NAMES_R0344 = ("Y01_PER_SHARE_BELOW", "Y02_PER_SHARE_DILUTED", "Y03_PER_SHARE_SCALE_UNKNOWN", "Y04_DEPENDENCE_WHEN_FAILING", "Y05_TWENTY_SIX_DRAWS", "Y06_INVALID_PLAN")
ALTERNATIVES_R0344 = ("F2-EQ", "F3-CV", "F2-DB", "F3-RD", "F4-unknown", "F2-EQ-no-price")


def _per_share(threshold, *, issue=None, unit=None):
    """The thesis fixture economics as a cash-per-share question (share basis: the scenario's period end, new shares included)."""
    from v9.delta import thesis as T, thesis_fixtures as TF, workspace as w
    case = TF.fixture_case()
    if unit:
        case["unit"] = unit
    s = TF.fixture_spec(case)
    s.update(template="cash_per_share", share_basis="scenario_period_end", threshold=threshold, schema=T.SPEC_SCHEMA_FULL, label=TF.LABEL)
    s["case"] = {"entity": case["entity"], "version": case["version"], "digest": w.digest(case)}
    s["domain"]["axes"] = [a for a in s["domain"]["axes"] if a["name"] != "optional_put"]
    if issue:
        s["base"]["share_issuance"] = {"P1": issue}; s["origins"].append({"path": "share_issuance", "origin": "ASSUMPTION", "note": f"fictional new shares without cash ({TF.LABEL})"})
    s.pop("spec_digest", None); s["spec_digest"] = T.spec_digest(s)
    return s, case


# R03-45 zb (order §10A): two-period per-share questions (cash per diluted share trend). Kept apart from the earlier tables.
NAMES_R0345_TREND = ("T1_BOTH", "T2_SHARES", "T3_CASH", "T4_IMPROVES", "T5_SCALE_UNKNOWN")
_TREND = {"T1_BOTH": ("260", "25"), "T2_SHARES": ("270", "50"), "T3_CASH": ("250", None), "T4_IMPROVES": ("300", None), "T5_SCALE_UNKNOWN": ("260", "25")}


def trend_question(name: str, *, entity: str = "FICT", unit: str | None = None):
    """A FICTIONAL two-period cash-per-share question (P1, P2; threshold 0.1 USD per share): P1 as the thesis fixture (release 140), P2 with the
    remaining project release 60, the operating cash and the new shares (without cash) of the named variant. T5 states no share scale."""
    from v9.delta import thesis as T, thesis_fixtures as TF, workspace as w
    op2, issue2 = _TREND[name]
    case = TF.fixture_case(two_periods=True); case["entity"] = entity
    if unit or name == "T5_SCALE_UNKNOWN":
        case["unit"] = unit or "USD millions"
    s = TF.fixture_spec(case); s["entity"] = entity; s["unit"] = case["unit"].split(";")[0].strip()
    s.update(template="cash_per_share", share_basis="scenario_period_end", threshold="0.1", schema=T.SPEC_SCHEMA_FULL, label=TF.LABEL)
    s["base"]["operating_cash"]["P2"] = op2; s["base"]["project_release"]["P2"] = "60"
    s["case"] = {"entity": entity, "version": case["version"], "digest": w.digest(case)}
    s["domain"]["axes"] = [a for a in s["domain"]["axes"] if a["name"] != "optional_put"]
    if issue2:
        s["base"]["share_issuance"] = {"P2": issue2}; s["origins"].append({"path": "share_issuance", "origin": "ASSUMPTION", "note": f"fictional new shares without cash ({TF.LABEL})"})
    s.pop("spec_digest", None); s["spec_digest"] = T.spec_digest(s)
    return s, case


def alternative(name: str) -> dict:
    """R03-44 yb: a FICTIONAL financing alternative (financing.fixture_alternative, or one with its issue price left unknown)."""
    from v9.delta import financing as FN
    if name == "F2-EQ-no-price":
        a = FN.fixture_alternative("F2-EQ"); a["terms"] = {k: v for k, v in a["terms"].items() if k != "issue_price"}; a["id"] = "EQ-NP"; a["label"] = "Equity issue, price not stated (hypothetical)"
        return a
    return FN.fixture_alternative(name)


def _spec(*, op="100", capex="180", put=None, threshold="0"):
    from v9.delta import thesis as T, thesis_fixtures as TF
    case = TF.fixture_case(); s = TF.fixture_spec(case)
    s["base"]["operating_cash"]["P1"] = op; s["base"]["capex"]["P1"] = capex; s["threshold"] = threshold
    if put:
        s = TF.with_put(s, case, put)
    s["schema"] = T.SPEC_SCHEMA_FULL; s["label"] = TF.LABEL
    s["spec_digest"] = T.spec_digest(s)
    return s, case


def _plan(name, **kw):
    from v9.delta import fplan as F
    p = F._base(name, semantics=F.SEMANTICS_V4, **kw)
    p["label"] = f"{LABEL} — {name}"
    return p


def _rec(i, day, amount, uses="ANY", **kw):
    from v9.delta import fplan as F
    return {"id": i, "date": None if day is None else F._d(day), "amount": amount, "pool": "ops", "entity": F.E0, "permitted_uses": uses, "label": f"Receipt {i}", "origin": "ASSUMPTION", "timing": "CONFIRMED" if day else "UNKNOWN"} | kw


def fixture(name: str):
    """('THESIS', spec, case) | ('PLAN', plan) | ('CALENDAR', calendar)."""
    from v9.delta import fplan as F, practice as PR
    if name == "X01_MANDATORY_BASE":
        return ("THESIS",) + _spec()
    if name == "X02_MANDATORY_LOSS20":
        return ("THESIS",) + _spec(op="80")
    if name == "X03_MANDATORY_OVERRUN20":
        return ("THESIS",) + _spec(capex="200")
    if name == "X04_MANDATORY_BOTH":
        return ("THESIS",) + _spec(op="80", capex="200")
    if name == "X05_MANDATORY_PUT80":
        return ("THESIS",) + _spec(put="80")
    if name == "X18_FLOOR20_LOSS20":
        return ("THESIS",) + _spec(op="80", threshold="20")
    if name in ("X06_DC06E_BLOCKED", "X06B_DC06E_FLOOR"):
        ins = {"id": "CVN", "label": "Fictional convertible note", "principal": "1000000", "conversion": {"form": "PRICE", "value": "3", "origin": "ASSUMPTION"},
               "share_policy": "FLOOR_NO_CASH" if name.startswith("X06B") else None, "features": [], "origin": "ASSUMPTION"}
        return ("PLAN", _plan(name, money_unit="USD", share_unit="shares", opening_shares="100000000", opening={"as_of": F._d(1), "pools": [F._pool("5000000")]}, instruments=[ins],
                              actions=[{"id": "CONV", "kind": "CONVERT", "instrument": "CVN", "principal": "1000000", "date": F._d(2), "entity": F.E0, "label": "Convert 1,000,000 at 3", "origin": "ASSUMPTION"}]))
    if name == "X07_RESTRICTED_GT_DEBT":
        return ("PLAN", _plan(name, opening={"as_of": F._d(1), "pools": [F._pool("10"), F._pool("200", uses=["project_capex"], key="proj", label="Project-restricted account")]},
                              obligations=[F._ob("DEBT50", 4, "50", label="Debt service 50")]))
    if name in ("X08_FULLY_FUNDED", "X15_UNSOURCED"):
        pool = F._pool("100")
        if name == "X15_UNSOURCED":
            pool["origin"] = "UNKNOWN"
        return ("PLAN", _plan(name, opening={"as_of": F._d(1), "pools": [pool]}, obligations=[F._ob("P30", 4, "30"), F._ob("P20", 10, "20")], receipts=[_rec("R5", 6, "5")]))
    if name == "X09_UNDATED_RECEIPT":
        return ("PLAN", _plan(name, opening={"as_of": F._d(1), "pools": [F._pool("4")]}, obligations=[F._ob("P10", 6, "10")], receipts=[_rec("R6", None, "6", label="Flexible receipt 6 (date unknown)")]))
    if name == "X10_FX_CONFLICT":
        return ("PLAN", _plan(name, money_unit="CAD millions", currency="CAD", opening={"as_of": F._d(1), "pools": [F._pool("50")]}, obligations=[F._ob("P30", 5, "30")],
                              receipts=[_rec("RU", 3, "10", currency="USD", unit="USD millions", label="USD receipt 10")]))
    if name == "X11_FINANCING_DEPENDENCE":
        return ("PLAN", _plan(name, opening={"as_of": F._d(1), "pools": [F._pool("10")]}, facilities=[F._fac()], actions=[F._draw("D20", 2, "20")], obligations=[F._ob("P25", 3, "25")]))
    if name == "X12_EXPECTED_CLOSE":
        p = F.fixture("K04:expected"); p["label"] = f"{LABEL} — {name} (K04 expected close, not selected)"
        return ("PLAN", p)
    if name == "X13_UNFUNDED_LEG":
        p = F.fixture("K07:unfunded"); p["label"] = f"{LABEL} — {name} (K07 unfunded cash leg)"
        return ("PLAN", p)
    if name in ("X14_RELEASE_RELIED", "X14B_RELEASE_MOVED_NOTHING"):
        rel = {"id": "REL20", "kind": "TRANSFER", "amount": "20", "date": F._d(2), "from_pool": "proj", "to_pool": "ops", "entity": F.E0, "label": "Hypothetical release 20", "origin": "ASSUMPTION",
               "restriction_rule": {"kind": "RELEASE", "basis": "HYPOTHETICAL", "new_uses": "ANY"}}
        if name == "X14_RELEASE_RELIED":                                          # X14B keeps the source account's uses unstated: the release moves nothing
            rel["from_uses"] = ["project_capex"]
        return ("PLAN", _plan(name, opening={"as_of": F._d(1), "pools": [F._pool("10"), F._pool("30", uses=["project_capex"], key="proj", label="Project-restricted account")]}, obligations=[F._ob("P25", 3, "25")],
                              actions=[rel]))
    if name == "X16_CALENDAR_PAYMENT":
        return ("CALENDAR", PR.calendar_period_payment("USD"))
    if name == "X17_CALENDAR_RESTRICTED":
        return ("CALENDAR", PR.calendar_restricted("USD"))
    if name == "Y01_PER_SHARE_BELOW":
        return ("THESIS",) + _per_share("0.5")
    if name == "Y02_PER_SHARE_DILUTED":
        return ("THESIS",) + _per_share("0.25", issue="50")
    if name == "Y03_PER_SHARE_SCALE_UNKNOWN":
        return ("THESIS",) + _per_share("0.5", unit="USD millions")
    if name == "Y04_DEPENDENCE_WHEN_FAILING":
        return ("PLAN", _plan(name, opening={"as_of": F._d(1), "pools": [F._pool("10")]}, facilities=[F._fac()], actions=[F._draw("D20", 2, "20")], obligations=[F._ob("P25", 3, "25"), F._ob("P40", 10, "40")]))
    if name == "Y05_TWENTY_SIX_DRAWS":
        return ("PLAN", _plan(name, opening={"as_of": F._d(1), "pools": [F._pool("0")]}, facilities=[F._fac()], actions=[F._draw(f"D{n:02d}", 2, "1") for n in range(1, 27)], obligations=[F._ob("P26", 3, "26")]))
    if name == "Y06_INVALID_PLAN":
        return ("PLAN", _plan(name, opening={"as_of": F._d(1), "pools": [F._pool("10")]}, facilities=[F._fac()], actions=[F._draw("D40", 2, "40")], obligations=[F._ob("P25", 3, "25")]))
    raise DeltaRefusal("RESEARCH_UNKNOWN", f"unknown risk-scan fixture {name!r}")


def scan(name: str, coverage: dict | None = None) -> list:
    from v9.delta import riskscan as RS
    if name in NAMES_R0345_TREND:
        sp, ca = trend_question(name)
        return RS._sorted(RS.scan_thesis(sp, ca, source={"kind": "THESIS", "fixture": name}, thesis_id=name, version=1, coverage=coverage))
    if name in ALTERNATIVES_R0344:
        return RS._sorted(RS.scan_financing(alternative(name), source={"kind": "FINANCING", "fixture": name}, coverage=coverage))
    fx = fixture(name)
    src = {"kind": {"THESIS": "THESIS", "PLAN": "FUNDING_PLAN", "CALENDAR": "SCHEDULE"}[fx[0]], "fixture": name}
    if fx[0] == "THESIS":
        return RS._sorted(RS.scan_thesis(fx[1], fx[2], source=src, thesis_id=name, version=1, coverage=coverage))
    if fx[0] == "PLAN":
        return RS._sorted(RS.scan_plan(copy.deepcopy(fx[1]), source=src, coverage=coverage))
    return RS._sorted(RS.scan_calendar(fx[1], source=src))


def seed_practice(root) -> dict:
    """Two fictional projects in a PRACTICE workspace only: 'Route X' (plans X07, X06, X11, X09, X10, calendar X17, the X05 question
    for the fictional company ZZCP, and ZZCP as a member) and 'Route Y' (the fully funded X08 plan only)."""
    import pathlib
    from v9.delta import desk as K, fplan as F, paycal as PC, research as R, rproject as P, thesis as T, thesis_view as TV, workspace as w
    d = K.Desk(pathlib.Path(root) / "desk")
    if not R.is_isolated(d.root):
        raise DeltaRefusal("NOT_AN_ISOLATED_WORKSPACE", "risk-scan practice data is written only to a practice workspace")
    out = {}
    px = P.create(d, name="Route X — hidden risks (fictional)", question="Which risks are hidden in these fictional plans, calendar and question?")
    plans = {}
    for n in ("X07_RESTRICTED_GT_DEBT", "X06_DC06E_BLOCKED", "X11_FINANCING_DEPENDENCE", "X09_UNDATED_RECEIPT", "X10_FX_CONFLICT"):
        p = fixture(n)[1]; plans[n] = F.save(d, p, F.preview(p)["token"], project=px["id"], name=n)["id"]
    cal = PC.save(d, fixture("X17_CALENDAR_RESTRICTED")[1], name="X17 calendar (fictional)", project=px["id"])
    px = P.add_member(d, px, {"kind": "SCHEDULE", "id": cal["id"], "rev": cal["revision"], "label": "X17 calendar"})
    _k, spec, case = fixture("X05_MANDATORY_PUT80")
    case = copy.deepcopy(case); case["entity"] = "ZZCP"; spec = copy.deepcopy(spec); spec["entity"] = "ZZCP"; spec["case"] = {"entity": "ZZCP", "version": case["version"], "digest": w.digest(case)}
    spec["spec_digest"] = T.spec_digest(spec)
    st = TV.store_for(d); st.save_case(case); tr = st.save(spec, thesis_id="ZZCP-X05", note=LABEL)
    px = P.add_member(d, px, {"kind": "QUESTION", "id": tr["thesis_id"], "rev": tr["version"], "label": "X05 question"})
    px = P.add_member(d, px, {"kind": "COMPANY", "id": "ZZCP"})
    out["X"] = {"project": px["id"], "plans": plans, "calendar": cal["id"], "thesis": tr["thesis_id"]}
    py = P.create(d, name="Route Y — fully funded (fictional)", question="Is anything hidden in a fully funded fictional plan?")
    p = fixture("X08_FULLY_FUNDED")[1]; out["Y"] = {"project": py["id"], "plan": F.save(d, p, F.preview(p)["token"], project=py["id"], name="X08_FULLY_FUNDED")["id"]}
    return out


def seed_practice_r0344(root) -> dict:
    """R03-44 yb: FICTIONAL practice data only. 'Route Z' holds the plan Y04 (a payment already fails and one draw is relied on), two financing
    alternatives (F2-EQ, F4-unknown), a payment calendar pinned at version 1 after a version 2 was saved (material change), the per-share
    question Y02 for the fictional company ZZNR (practice), ZZNR itself, and a note-like member of another kind (BRIEF) that no check reads.
    'Route W' holds only the invalid plan Y06 (the engine cannot compute it). Writes only to an isolated practice workspace."""
    import pathlib
    from v9.delta import desk as K, financing as FN, fplan as F, paycal as PC, research as R, rproject as P, thesis as T, thesis_view as TV, workspace as w
    d = K.Desk(pathlib.Path(root) / "desk")
    if not R.is_isolated(d.root):
        raise DeltaRefusal("NOT_AN_ISOLATED_WORKSPACE", "risk-scan practice data is written only to a practice workspace")
    out = {}
    pz = P.create(d, name="Route Z — R03-44 checks (fictional)", question="Which risks are found, and which checks did not run, in these fictional items?")
    p = fixture("Y04_DEPENDENCE_WHEN_FAILING")[1]; plan = F.save(d, p, F.preview(p)["token"], project=pz["id"], name="Y04_DEPENDENCE_WHEN_FAILING")["id"]
    alts = {n: FN.save(d, alternative(n), project=pz["id"], name=n)["id"] for n in ("F2-EQ", "F4-unknown")}
    c1 = PC.save(d, fixture("X16_CALENDAR_PAYMENT")[1], name="X16 calendar (fictional)", project=pz["id"])
    pz = P.add_member(d, pz, {"kind": "SCHEDULE", "id": c1["id"], "rev": c1["revision"], "label": "X16 calendar"})
    body2 = copy.deepcopy(fixture("X16_CALENDAR_PAYMENT")[1]); body2["label"] = f"{LABEL} — X16 revised"
    c2 = PC.save(d, body2, name="X16 calendar (fictional, revised)", project=pz["id"], parent=R.ResearchStore(d.root).get(c1["id"]))
    _k, spec, case = fixture("Y02_PER_SHARE_DILUTED")
    case = copy.deepcopy(case); case["entity"] = "ZZNR"; spec = copy.deepcopy(spec); spec["entity"] = "ZZNR"; spec["case"] = {"entity": "ZZNR", "version": case["version"], "digest": w.digest(case)}
    spec.pop("spec_digest", None); spec["spec_digest"] = T.spec_digest(spec)
    st = TV.store_for(d); st.save_case(case); tr = st.save(spec, thesis_id="ZZNR-Y02", note=LABEL)
    pz = P.add_member(d, pz, {"kind": "QUESTION", "id": tr["thesis_id"], "rev": tr["version"], "label": "Y02 per-share question"})
    pz = P.add_member(d, pz, {"kind": "COMPANY", "id": "ZZNR"})
    pz = P.add_member(d, pz, {"kind": "BRIEF", "id": "BRIEF-FICTIONAL-1", "label": "fictional brief (not read for risks)"})
    out["Z"] = {"project": pz["id"], "plan": plan, "alternatives": alts, "calendar": c1["id"], "calendar_revs": (c1["revision"], c2["revision"]), "thesis": tr["thesis_id"]}
    pw = P.create(d, name="Route W — a plan the engine cannot compute (fictional)", question="What does the scan say about a plan it cannot compute?")
    p = fixture("Y06_INVALID_PLAN")[1]
    try:
        tok = F.preview(p)["token"]
        out["W"] = {"project": pw["id"], "plan": F.save(d, p, tok, project=pw["id"], name="Y06_INVALID_PLAN")["id"]}
    except DeltaRefusal as exc:                                                    # the editor may refuse to save an invalid plan: say so
        out["W"] = {"project": pw["id"], "plan": None, "refused": exc.code}
    return out


# ---------------------------------------------------------------- R03-45 zb: FICTIONAL practice data for order §10A / §10B / §10C
REF_N9 = "FICTIONAL ZZCF annual report, note 9 (debt maturities)"
REF_S21 = "FICTIONAL ZZCF credit agreement, section 2.1 (commitments)"
RATE_SRC = "FICTIONAL central bank daily rate, 2027-02-01"


def conflict_plans() -> dict:
    """Plans A, B, C (C is derived from A: a recorded relationship), D (independent; its P30 is an assumption without a reference)."""
    from v9.delta import fplan as F
    base = fixture("X08_FULLY_FUNDED")[1]
    out = {}
    for k, amt, cap, origin in (("A", "30", "30", "SOURCE"), ("B", "35", "50", "SOURCE"), ("C", "25", "30", "ASSUMPTION"), ("D", "40", "30", "ASSUMPTION")):
        p = copy.deepcopy(base); p["label"] = f"{LABEL} — conflict plan {k}"
        ob = p["obligations"][0]; ob["amount"] = amt; ob["origin"] = origin
        if origin == "SOURCE":
            ob["ref"] = REF_N9
        fac = F._fac("RCF", capacity=cap); fac["origin"] = "SOURCE"; fac["ref"] = REF_S21
        if k == "D":
            fac = F._fac("RCF-D", capacity=cap)
        p["facilities"] = [fac]
        out[k] = p
    return out


def fx_calendar(rate: str, convention: str = "to_per_from") -> dict:
    """A CAD calendar with one USD receipt converted at the stated rate on 2027-02-01 (FICTIONAL)."""
    from v9.delta import practice as PR
    from v9.delta import paycal as PC
    c = PR.calendar_period_payment("CAD"); c["label"] = f"{LABEL} — FX calendar {rate} {convention}"; c["schema"] = PC.SCHEMA_EXACT     # exact contract (a divided rate is saved as /3)
    c["items"][1].update(currency="USD", fx={"rate": rate, "rate_date": "2027-02-01", "rate_source": RATE_SRC, "convention": convention})
    return c


def seed_practice_r0345(root) -> dict:
    """R03-45 zb: three FICTIONAL projects in an isolated practice workspace.
    'Route C' (§10C): plans A, B, C (derived from A), D; calendars X1 (1.25), X2 (1.40), X3 (1.30, derived from X1), X4 (0.8 from_per_to = 1.25 as read);
                questions Q1 (release 140), Q2 (release 0, same case), Q3 (baseline 110 shares, same reporting date) for ZZCF.
    'Route E' (§10B): question ZZCB-E1 pinned at version 1; a later FICTIONAL filing ingested through changes.intake (debt 150 -> 190, cutoff
                2026-11-01) made version 2 and change card CH-n. 'Route T' (§10A): the two-period per-share question T1 for ZZTR and a second ZZTR
                question stated in USD thousands (never combined into one trend)."""
    import pathlib
    from v9.delta import changes as CH, desk as K, fplan as F, paycal as PC, research as R, rproject as P, thesis as T, thesis_view as TV, workspace as w
    d = K.Desk(pathlib.Path(root) / "desk")
    if not R.is_isolated(d.root):
        raise DeltaRefusal("NOT_AN_ISOLATED_WORKSPACE", "risk-scan practice data is written only to a practice workspace")
    out = {}; st = TV.store_for(d); RS_ = R.ResearchStore(d.root)
    # ---- Route C
    pc = P.create(d, name="Route C — conflicting saved assumptions (fictional)", question="Do the saved plans, calendars and questions disagree about the same item?")
    plans = {}; bodies = conflict_plans()
    for k in ("A", "B", "C", "D"):
        b = bodies[k]
        if k == "C":
            a_rec = RS_.get(plans["A"])
            b = dict(b, derived_from={"plan": {"id": a_rec["id"], "revision": a_rec["revision"]}, "changes": "P30 restated as an assumption of 25 (fictional what-if)"})
        plans[k] = F.save(d, b, F.preview(b)["token"], project=pc["id"], name=f"Conflict plan {k}")["id"]
    cals = {}
    for k, rate, conv in (("X1", "1.25", "to_per_from"), ("X2", "1.40", "to_per_from"), ("X3", "1.30", "to_per_from"), ("X4", "0.8", "from_per_to")):
        df = {"from_calendar": {"id": cals["X1"]["id"], "rev": cals["X1"]["revision"]}} if k == "X3" else None
        cals[k] = PC.save(d, fx_calendar(rate, conv), name=f"FX calendar {k} (fictional)", project=pc["id"], derived_from=df)
        pc = P.add_member(d, pc, {"kind": "SCHEDULE", "id": cals[k]["id"], "rev": cals[k]["revision"], "label": f"FX calendar {k}"})
    qs = {}
    for k in ("Q1", "Q2", "Q3"):
        sp, ca = _per_share("0.25")
        ca = copy.deepcopy(ca); ca["entity"] = "ZZCF"
        if k == "Q3":
            ca["shares"]["baseline"]["value"] = "110"
        sp = copy.deepcopy(sp); sp["entity"] = "ZZCF"; sp["case"] = {"entity": "ZZCF", "version": ca["version"], "digest": w.digest(ca)}
        if k == "Q2":
            sp["base"]["project_release"]["P1"] = "0"
        sp.pop("spec_digest", None); sp["spec_digest"] = T.spec_digest(sp)
        st.save_case(ca); qs[k] = st.save(sp, thesis_id=f"ZZCF-{k}", note=LABEL)
        pc = P.add_member(d, pc, {"kind": "QUESTION", "id": qs[k]["thesis_id"], "rev": qs[k]["version"], "label": f"{k} per-share question"})
    pc = P.add_member(d, pc, {"kind": "COMPANY", "id": "ZZCF"})
    out["C"] = {"project": pc["id"], "plans": plans, "calendars": {k: v["id"] for k, v in cals.items()}, "questions": {k: v["thesis_id"] for k, v in qs.items()}}
    # ---- Route E
    sp, ca = _spec()
    ca = copy.deepcopy(ca); ca.update(entity="ZZCB", as_of="2026-06-30", information_cutoff="2026-08-01",
                                      sources=[{"title": "FICTIONAL ZZCB Q2 report", "url": "https://example.invalid/zzcb-q2", "available_at": "2026-08-01", "retrieved_at": "2026-08-02"}])
    sp = copy.deepcopy(sp); sp["entity"] = "ZZCB"; sp["case"] = {"entity": "ZZCB", "version": ca["version"], "digest": w.digest(ca)}
    sp.pop("spec_digest", None); sp["spec_digest"] = T.spec_digest(sp)
    st.save_case(ca); t1 = st.save(sp, thesis_id="ZZCB-E1", note=LABEL)
    pe = P.create(d, name="Route E — evidence revised by a later filing (fictional)", question="Has a later filing changed what this project concludes?")
    pe = P.add_member(d, pe, {"kind": "QUESTION", "id": t1["thesis_id"], "rev": t1["version"], "label": "E1 funding question"})
    pe = P.add_member(d, pe, {"kind": "COMPANY", "id": "ZZCB"})
    c2 = copy.deepcopy(ca); c2["version"] = 2; c2["information_cutoff"] = "2026-11-01"; c2["as_of"] = "2026-09-30"
    c2["obligations"][0]["schedule"]["P1"] = "190"
    c2["sources"] = ca["sources"] + [{"title": "FICTIONAL ZZCB Q3 report", "url": "https://example.invalid/zzcb-q3", "available_at": "2026-11-01", "retrieved_at": "2026-11-02"}]
    ik = CH.intake(d.root, "ZZCB-E1", c2, note="FICTIONAL later filing: scheduled debt 150 -> 190")
    out["E"] = {"project": pe["id"], "thesis": "ZZCB-E1", "card": ik.get("card_id"), "intake": ik}
    # ---- Route T
    pt = P.create(d, name="Route T — cash per diluted share trend (fictional)", question="Is cash per diluted share falling, and why?")
    for k, unit in (("T1_BOTH", None), ("T1_BOTH_THOUSANDS", "USD thousands; million shares")):
        sp, ca = trend_question("T1_BOTH", entity="ZZTR", unit=unit)
        st.save_case(ca); tr = st.save(sp, thesis_id=f"ZZTR-{k}", note=LABEL)
        pt = P.add_member(d, pt, {"kind": "QUESTION", "id": tr["thesis_id"], "rev": tr["version"], "label": f"{k} per-share question"})
    pt = P.add_member(d, pt, {"kind": "COMPANY", "id": "ZZTR"})
    out["T"] = {"project": pt["id"], "questions": ["ZZTR-T1_BOTH", "ZZTR-T1_BOTH_THOUSANDS"]}
    return out
