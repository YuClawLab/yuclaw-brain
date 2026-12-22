"""FICTIONAL regression fixture for the thesis engine (R03 C3), expressed as an ordinary financing case so the SAME engine
computes it. USD millions. No figure here is a CIFR / CRWV / NBIS fact. Single period: it does not establish timing
solvency within the period; real cases use dated cash flows.

usable opening 120; project-restricted opening 200; operating cash 100; eligible project capex 180; mandatory debt 150.
Release R in [0, 180] pays only that project's eligible capex. Usable surplus/shortfall = R − 110."""
from __future__ import annotations

import copy

from v9.delta import workspace as w
from v9.delta.thesis import SPEC_SCHEMA, spec_digest

LABEL = "FICTIONAL_REFERENCE_ONLY_NOT_CIFR_OR_ANY_REAL_COMPANY"


def fixture_case(two_periods: bool = False) -> dict:
    periods = [{"key": "P1", "from": "P1"}] + ([{"key": "P2", "from": "P2"}] if two_periods else [])
    keys = [p["key"] for p in periods]
    case = {"schema": w.CASE_SCHEMA, "entity": "FICT", "label": LABEL, "as_of": "fixture", "unit": "USD millions; million shares", "version": 1,
            "periods": periods, "window_years": keys, "window_choices": keys,
            "shares": {"observations": [], "baseline": {"value": "100", "what": "fictional"}},
            "obligations": [{"key": "mandatory", "kind": "scheduled", "label": {"en": "Mandatory debt payments (fictional)", "fr": "Paiements obligatoires (fictifs)"},
                             "opening_principal": "300" if two_periods else "150", "schedule": {k: "150" for k in keys}, "basis": "fixture", "evidence": []}],
            "interest": {"by_period": {k: {"reference": "0"} for k in keys}, "basis": "fixture: no interest; the cash-interest line carries the fictional extra fee"},
            "cash": {"reported": []},
            "accounts": [{"key": "operations", "kind": "unrestricted", "label": {"en": "Usable cash", "fr": "Trésorerie utilisable"}, "uses": {"en": "any purpose", "fr": "tout usage"},
                          "opening": {"value": "0", "date": "fixture"}},
                         {"key": "project", "kind": "project", "label": {"en": "Project-restricted cash (fictional project)", "fr": "Trésorerie réservée au projet (fictif)"},
                          "uses": {"en": "this project's eligible capex only (first 180 per period)", "fr": "investissements admissibles de ce projet uniquement"},
                          "release_condition": {"en": "release R authorized per period; R ≤ eligible capex 180", "fr": "libération R autorisée par période ; R ≤ 180"},
                          "opening": {"value": "200", "date": "fixture"}, "may_transfer_to": []}],
            "long_obligations": [], "limitations": [{"en": LABEL, "fr": LABEL}]}
    case["case_digest"] = None
    return case


def fixture_spec(case: dict, *, release="140") -> dict:
    keys = case["window_years"]
    base = {"opening_usable_cash": "120", "operating_cash": {k: "100" for k in keys}, "capex": {k: "180" for k in keys},
            "eligible_project_capex": {k: "180" for k in keys}, "project_release": {k: release for k in keys}, "interest_override": {k: "0" for k in keys}}
    origins = [{"path": p, "origin": "ASSUMPTION", "note": f"fictional fixture value ({LABEL})"} for p in
               ("opening_usable_cash", "operating_cash", "capex", "eligible_project_capex", "project_release", "interest_override")]
    p1 = keys[0]
    spec = {"schema": SPEC_SCHEMA, "template": "funds_cover", "entity": "FICT", "currency": "USD", "unit": "USD millions",
            "case": {"entity": "FICT", "version": case["version"], "digest": w.digest(case)}, "from": keys[0], "through": keys[-1], "operator": ">=", "threshold": "0",
            "financing_policy": "NO_NEW_FINANCING_INFLOWS", "base": base, "origins": origins, "label": LABEL, "version": 1, "status": "DRAFT",
            "domain": {"axes": [
                {"name": "release", "label": "Project release R", "op": "set", "paths": [f"project_release.{p1}"], "values": ["0", "110", "140", "180"], "unit": "USD millions",
                 "origin": "ASSUMPTION", "bounds": ["0", "180"], "rule": "R pays only this project's eligible capex; R ≤ 180"},
                {"name": "operating_cash_loss", "label": "Operating cash loss", "op": "set", "paths": [f"operating_cash.{p1}"], "values": ["100", "80", "60"], "unit": "USD millions",
                 "origin": "ASSUMPTION", "bounds": ["0", "100"], "rule": "loss 0 / 20 / 40 (operating cash 100 / 80 / 60)"},
                {"name": "ineligible_capex_overrun", "label": "Ineligible capex overrun", "op": "set", "paths": [f"capex.{p1}"], "values": ["180", "200", "220"], "unit": "USD millions",
                 "origin": "ASSUMPTION", "bounds": ["180", "280"], "rule": "overrun 0 / 20 / 40, never eligible for project funds"},
                {"name": "optional_put", "label": "Separate put", "op": "set", "paths": [f"additional_principal.{p1}"], "values": ["0", "80"], "unit": "USD millions",
                 "origin": "ASSUMPTION", "bounds": ["0", "80"], "rule": "put of 80 paid from usable cash only"}],
                "max_evaluations": 500},
            "alternatives": [
                {"name": "operating_cash_loss_20", "label": "Operating cash loss 20", "changes": [{"op": "add", "paths": [f"operating_cash.{p1}"], "value": "-20"}]},
                {"name": "ineligible_capex_overrun_20", "label": "Ineligible capex overrun 20", "changes": [{"op": "add", "paths": [f"capex.{p1}"], "value": "20"}]}],
            "unknowns": [
                {"id": "U-release", "question": "What project release is contractually eligible at the payment date?", "affects": "usable cash P1",
                 "source_to_seek": "project agreement: release clause and conditions", "resolves_when": "the clause and its satisfaction date are located",
                 "candidates": [{"label": "release 0", "changes": [{"op": "set", "paths": [f"project_release.{p1}"], "value": "0"}]},
                                {"label": "release 180", "changes": [{"op": "set", "paths": [f"project_release.{p1}"], "value": "180"}]}]},
                {"id": "U-fee", "question": "Is the extra fee zero or five?", "affects": "usable cash P1", "source_to_seek": "fee letter",
                 "resolves_when": "fee schedule located",
                 "candidates": [{"label": "fee 0", "changes": [{"op": "set", "paths": [f"interest_override.{p1}"], "value": "0"}]},
                                {"label": "fee 5", "changes": [{"op": "set", "paths": [f"interest_override.{p1}"], "value": "5"}]}]}]}
    spec["spec_digest"] = spec_digest(spec)
    return spec


def with_put(spec: dict, case: dict, put="80") -> dict:
    s = copy.deepcopy(spec); p1 = case["window_years"][0]
    s["base"].setdefault("additional_principal", {})[p1] = put
    s["origins"].append({"path": "additional_principal", "origin": "ASSUMPTION", "note": f"separate put ({LABEL})"})
    s["spec_digest"] = spec_digest(s)
    return s


TIMING_LABEL = "FICTIONAL_TIMING_REFERENCE_NOT_ANY_REAL_COMPANY"


def timing_ledger() -> dict:
    """R03-6 N1 fictional timing case (USD millions, fictional year 2027): opening unrestricted cash 100; receipts 40 on
    31 Jan and 140 on 31 Dec; payments 160 on 30 Jun and 80 on 31 Dec. Same-day receipts are available before payments
    (an explicit convention). June resources −20 (a modeled unmet requirement, not a bank balance); terminal +40."""
    o = lambda note: {"origin": "ASSUMPTION", "note": note}
    return {"schema": "yuclaw.dated-ledger/1", "label": TIMING_LABEL, "entity": "FICT-TIMING", "unit": "USD millions", "financing_policy": "NO_NEW_FINANCING_INFLOWS",
            "same_day_order": "RECEIPTS_BEFORE_PAYMENTS", "floor": "0", "opening": {"value": "100", "date": "2027-01-01", "basis": "unrestricted cash (fictional)"},
            "events": [{"id": "R-jan", "kind": "receipt", "date": "2027-01-31", "amount": "40", "label": "receipt (fictional)", **o("fictional")},
                       {"id": "P-jun", "kind": "payment", "date": "2027-06-30", "amount": "160", "label": "contractual payment (fictional)", "contractual": True, **o("fictional")},
                       {"id": "R-dec", "kind": "receipt", "date": "2027-12-31", "amount": "140", "label": "receipt (fictional)", **o("fictional")},
                       {"id": "P-dec", "kind": "payment", "date": "2027-12-31", "amount": "80", "label": "contractual payment (fictional)", "contractual": True, **o("fictional")}]}


def timing_levers() -> list:
    b = {"origin": "ASSUMPTION", "note": {"en": f"permitted scenario ({TIMING_LABEL})", "fr": f"scénario permis ({TIMING_LABEL})"}}
    return [{"id": "advance-20-june", "kind": "ADVANCE_RECEIPT", "label": "20 of the December receipt arrives by 30 June", "event": "R-dec", "amount": "20", "to_date": "2027-06-30", "binding": b},
            {"id": "advance-20-july", "kind": "ADVANCE_RECEIPT", "label": "20 of the December receipt arrives on 15 July", "event": "R-dec", "amount": "20", "to_date": "2027-07-15", "binding": b},
            {"id": "defer-june-payment", "kind": "DEFER_DISCRETIONARY", "label": "postpone the June payment", "event": "P-jun", "to_date": "2027-09-30", "binding": b},
            {"id": "new-loan", "kind": "NEW_FINANCING", "label": "new borrowing of 20 in June", "binding": b}]


def grid_spec(case: dict) -> dict:
    """The original R03 grid at release 140: margin = 30 − x − y with x (operating cash loss) and y (ineligible overrun)
    each in {0, 20, 40}; the put axis is held at 0."""
    s = fixture_spec(case, release="140"); p1 = case["window_years"][0]
    s["domain"]["axes"] = [
        {"name": "x_operating_cash_change", "label": {"en": "Operating cash change (−x)", "fr": "Variation de la trésorerie d'exploitation (−x)"}, "op": "add", "paths": [f"operating_cash.{p1}"],
         "values": ["0", "-20", "-40"], "unit": "USD millions", "origin": "ASSUMPTION", "bounds": ["-40", "0"], "rule": "x in {0, 20, 40}"},
        {"name": "y_ineligible_overrun", "label": {"en": "Ineligible capex overrun (y)", "fr": "Dépassement d'investissement non admissible (y)"}, "op": "add", "paths": [f"capex.{p1}"],
         "values": ["0", "20", "40"], "unit": "USD millions", "origin": "ASSUMPTION", "bounds": ["0", "40"], "rule": "y in {0, 20, 40}, never eligible for project funds"}]
    s.pop("spec_digest"); s["spec_digest"] = spec_digest(s)
    return s


def r0310_timing_ledger() -> dict:
    """R03-10 T4 FICTIONAL timing fixture (one currency, one unit): opening 60; operating cash 30 on 30 June; obligation 100 on
    1 July; operating cash 60 on 31 December; floor 0. At the July payment the funding margin is −10 although the window ends +50."""
    return {"schema": "yuclaw.dated-ledger/1", "label": "FICTIONAL R03-10 timing fixture", "unit": "FICT units", "same_day_order": "RECEIPTS_BEFORE_PAYMENTS",
            "financing_policy": "NO_NEW_FINANCING_INFLOWS", "floor": "0", "opening": {"value": "60", "date": "2027-01-01"},
            "events": [{"id": "oc-jun", "kind": "receipt", "date": "2027-06-30", "amount": "30", "origin": "ASSUMPTION", "label": "operating cash 30 June"},
                       {"id": "ob-jul", "kind": "payment", "date": "2027-07-01", "amount": "100", "origin": "ASSUMPTION", "label": "obligation 1 July", "contractual": True},
                       {"id": "oc-dec", "kind": "receipt", "date": "2027-12-31", "amount": "60", "origin": "ASSUMPTION", "label": "operating cash 31 December"}]}


def r0310_timing_levers() -> list:
    b = {"origin": "ASSUMPTION", "note": {"en": "FICTIONAL fixture alternative", "fr": "alternative FICTIVE de démonstration"}}
    return [{"id": "oc+10-jun", "kind": "ADDITIONAL_OPERATING_CASH", "label": {"en": "+10 operating cash by 30 June", "fr": "+10 de trésorerie d'exploitation au 30 juin"}, "amount": "10", "date": "2027-06-30", "binding": b},
            {"id": "oc+20-jul2", "kind": "ADDITIONAL_OPERATING_CASH", "label": {"en": "+20 operating cash only on 2 July", "fr": "+20 de trésorerie d'exploitation seulement le 2 juillet"}, "amount": "20", "date": "2027-07-02", "binding": b},
            {"id": "loan10", "kind": "NEW_FINANCING", "label": {"en": "borrow 10 by 30 June", "fr": "emprunter 10 au 30 juin"}, "binding": b},
            {"id": "move20", "kind": "RESCHEDULE_OBLIGATION", "label": {"en": "hypothetical option: move 20 of the July obligation to 31 December", "fr": "option hypothétique : reporter 20 de l'obligation de juillet au 31 décembre"},
             "event": "ob-jul", "amount": "20", "to_date": "2027-12-31", "binding": {"origin": "ASSUMPTION", "note": {"en": "FICTIONAL hypothetical contract option — not an issuer right", "fr": "option contractuelle hypothétique FICTIVE — pas un droit de l'émetteur"}, "hypothetical": True}}]
