"""Shared fictional case/spec builder for the workbook tests (moved from test_v10_xlupdate.py in R03-42 so unittest-only runs, e.g. the
Python 3.10 floor run without pytest, can import it). Unchanged body."""
from v9.delta import thesis as T
from v9.delta import workspace as w

LABEL = "FICTIONAL TEMPLATE EXAMPLE — not a company"


def case_and_spec(capex_p2="80"):
    keys = ["P1", "P2", "P3"]
    case = {"schema": w.CASE_SCHEMA, "entity": "FICT", "label": LABEL, "as_of": "fixture", "unit": "USD millions; million shares", "version": 1,
            "periods": [{"key": k, "from": k} for k in keys], "window_years": keys, "window_choices": keys,
            "shares": {"observations": [], "baseline": {"value": "10", "what": "fictional"}},
            "obligations": [{"key": "debt", "kind": "scheduled", "label": {"en": "debt", "fr": "dette"}, "opening_principal": "100", "schedule": {"P1": "0", "P2": "100", "P3": "0"}, "basis": "fixture", "evidence": []}],
            "interest": {"by_period": {k: {"reference": "5"} for k in keys}, "basis": "fixture"}, "cash": {"reported": []},
            "accounts": [{"key": "operations", "kind": "unrestricted", "label": {"en": "cash", "fr": "trésorerie"}, "uses": {"en": "any", "fr": "tout"}, "opening": {"value": "0", "date": "fixture"}}],
            "long_obligations": [], "limitations": [{"en": LABEL, "fr": LABEL}]}
    case["case_digest"] = None
    base = {"opening_usable_cash": "100", "operating_cash": {"P1": "50", "P2": "60", "P3": "70"}, "capex": {"P1": "40", "P2": capex_p2, "P3": "30"},
            "distributions": {"P1": "10", "P2": "10", "P3": "10"}}
    spec = {"schema": T.SPEC_SCHEMA, "template": "funds_cover", "entity": "FICT", "currency": "USD", "unit": "USD millions", "case": {"entity": "FICT", "version": 1, "digest": w.digest(case)},
            "from": "P1", "through": "P3", "operator": ">=", "threshold": "0", "financing_policy": "NO_NEW_FINANCING_INFLOWS", "base": base, "version": 1, "status": "DRAFT",
            "origins": [{"path": p, "origin": "ASSUMPTION", "note": LABEL} for p in base], "domain": {"axes": [], "max_evaluations": 10}, "alternatives": []}
    spec["spec_digest"] = T.spec_digest(spec)
    return case, spec
