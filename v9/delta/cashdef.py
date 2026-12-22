"""Cash-flow definitions and reconciliation before arithmetic (B06).

Every input is classified before it may feed a cash-bridge slot: reporting entity, period type, currency, scale and
cash-flow classification. Cash interest is not accrual interest expense; year-to-date is not quarterly or annual; a
contractual scheduled principal is not a holder put, a conversion or a maturity bucket. Missing or unallocated values stay
UNKNOWN; a multi-year maturity bucket is never spread across years without an explicit, unapproved scenario assumption.

Interest/capex bridge. From reported operating cash flow (CFO), operating cash BEFORE interest = CFO + the cash interest
included IN CFO only. Capitalized interest paid sits in investing cash flow; if the capex input already contains it, it must
not be subtracted again as interest. Two conventions reconcile to the same total; anything else is refused:
  A  capex as reported (incl. capitalized interest), cash_interest = interest included in CFO
  B  capex excluding capitalized interest,           cash_interest = total cash interest paid
"""
from __future__ import annotations

from decimal import Decimal

from v9.delta.contracts import DeltaRefusal

# metric -> classification
CLASS = {
    "operating_cash_flow_reported": "CFO",
    "cash_interest_paid_in_operating_activities": "CASH_INTEREST_IN_CFO", "cash_interest_paid_net": "CASH_INTEREST_IN_CFO",
    "cash_interest_paid_capitalized_in_investing": "CASH_INTEREST_CAPITALIZED", "cash_interest_paid_total": "CASH_INTEREST_TOTAL",
    "cash_interest_paid": "CASH_INTEREST_UNSPECIFIED",
    "contractual_interest_expense": "ACCRUAL_INTEREST_EXPENSE", "interest_expense": "ACCRUAL_INTEREST_EXPENSE",
    "contractual_cash_coupon_annualized_at_stated_balances": "DERIVED_COUPON_REFERENCE",
    "capex_ppe_payments": "CAPEX_PPE_ADDITIONS", "additions_to_ppe_reported": "CAPEX_PPE_ADDITIONS",
    "minimum_principal_scheduled": "PRINCIPAL_SCHEDULED_YEAR", "term_debt_principal_scheduled": "PRINCIPAL_SCHEDULED_YEAR", "long_term_debt_maturing_in_year": "PRINCIPAL_SCHEDULED_YEAR",
    "debt_principal_maturities_bucket": "PRINCIPAL_BUCKET", "notes_2032_holder_put_principal_max": "PRINCIPAL_CONDITIONAL_PUT",
    "notes_2032_shares_underlying_at_initial_rate": "SHARES_CONDITIONAL", "debt_repayments": "PRINCIPAL_REPAID_MIXED",
    "shares_issued_in_2030_notes_exchange": "SHARES_ISSUED", "shares_weighted_average_diluted": "SHARES_WEIGHTED_AVERAGE",
    "long_term_debt_due_within_one_year": "PRINCIPAL_DUE_WITHIN_ONE_YEAR_BALANCE", "cash_and_equivalents": "CASH_BALANCE_POINT",
    "dividends_paid_common": "DIVIDENDS_PAID", "dividends_paid": "DIVIDENDS_PAID", "buybacks_paid": "BUYBACKS_PAID", "shares_outstanding_cover_page": "SHARES_OUTSTANDING_POINT",
    "cash_interest_paid_in_financing_activities": "CASH_INTEREST_IN_FINANCING",
    "cash_capex_non_gaap_total": "CASH_CAPEX_NON_GAAP", "additions_to_ppe_incl_noncash": "ACCRUAL_PPE_ADDITIONS",
    "contractual_debt_principal_by_relative_year": "PRINCIPAL_RELATIVE_YEAR", "finance_debt_undiscounted_principal_band": "PRINCIPAL_RELATIVE_YEAR",
    "noncurrent_financial_debt_incl_leases_by_year": "DEBT_AND_LEASE_MIXED", "finance_debt_contingent_cash_flows_band": "PRINCIPAL_CONTINGENT",
    "contractual_debt_interest_estimated": "INTEREST_SCHEDULE_ESTIMATE", "finance_debt_interest_undiscounted_band": "INTEREST_SCHEDULE",
}
ACCEPTS = {
    "operating_cash_before_interest": {"CFO_PLUS_INTEREST_IN_CFO"},
    "capex": {"CAPEX_PPE_ADDITIONS"},
    "cash_interest": {"CASH_INTEREST_IN_CFO", "CASH_INTEREST_TOTAL", "CASH_INTEREST_IN_FINANCING"},
    "mandatory_principal": {"PRINCIPAL_SCHEDULED_YEAR", "PRINCIPAL_DUE_WITHIN_ONE_YEAR_BALANCE"},
    "opening_cash": {"CASH_BALANCE_POINT"}, "dividends": {"DIVIDENDS_PAID"}, "buybacks": {"BUYBACKS_PAID"},
    "shares_diluted_period_end": {"SHARES_OUTSTANDING_POINT"},
    "shares_weighted_average": {"SHARES_WEIGHTED_AVERAGE"},
}
WHY_NOT = {"ACCRUAL_INTEREST_EXPENSE": "accrual interest expense is not cash interest paid", "CASH_INTEREST_UNSPECIFIED": "the source does not say whether this interest is inside CFO, capitalized, or total",
           "DERIVED_COUPON_REFERENCE": "a coupon-rate reference is not a cash flow", "PRINCIPAL_BUCKET": "a multi-year maturity bucket cannot be assigned to a year without an explicit scenario allocation",
           "PRINCIPAL_CONDITIONAL_PUT": "a holder put is conditional, not mandatory principal", "PRINCIPAL_REPAID_MIXED": "repayments mix scheduled and voluntary principal",
           "SHARES_CONDITIONAL": "conditional conversion shares are not outstanding shares",
           "PRINCIPAL_RELATIVE_YEAR": "a band counted from the balance-sheet date; mapping it to a model year is an interpretation that needs review",
           "DEBT_AND_LEASE_MIXED": "the bucket mixes bonds, lease obligations and hedging liabilities; no supported split by year",
           "PRINCIPAL_CONTINGENT": "cash flow only in specific circumstances — conditional, not mandatory",
           "INTEREST_SCHEDULE_ESTIMATE": "a forward interest estimate, not cash paid", "INTEREST_SCHEDULE": "a contractual interest schedule for future periods, not reported cash paid",
           "CASH_CAPEX_NON_GAAP": "a non-GAAP total that adds investments/advances and nets other investing inflows — not the PP&E cash line",
           "ACCRUAL_PPE_ADDITIONS": "includes non-cash additions (accrual basis) — not a cash outflow", "CFO": "reported CFO is AFTER the interest included in it; derive operating cash before interest first"}
ANNUAL_FLOW_SLOTS = {"operating_cash_before_interest", "capex", "cash_interest", "mandatory_principal", "debt_drawdown", "equity_proceeds", "dividends", "buybacks"}


def classify(metric: str) -> str:
    return CLASS.get(metric, "UNCLASSIFIED")


def preflight(fact: dict, slot: str, *, registrants=None, events=None, model_currency="USD", model_unit_money="USD_million") -> list[dict]:
    """Problems that must be resolved before `fact` may feed `slot` (e.g. 'Y2.capex'). Empty list = admissible (still pending
    owner review of the fact itself)."""
    name = slot.split(".", 1)[1] if "." in slot else slot; out = []
    cls = classify(fact["metric"])
    if name in ACCEPTS and cls not in ACCEPTS[name]:
        out.append({"code": "CLASSIFICATION_MISMATCH", "detail": f"{fact['metric']} is {cls}; slot {name} accepts {sorted(ACCEPTS[name])}" + (f" — {WHY_NOT[cls]}" if cls in WHY_NOT else "")})
    if name in ANNUAL_FLOW_SLOTS and fact["period"]["type"] != "FY":
        out.append({"code": "PERIOD_TYPE", "detail": f"{fact['period']['type']} period ({fact['period']['label']}) for an annual flow — not annualized, not split"})
    if fact["unit"].startswith("USD") and fact["unit"] != model_unit_money:
        out.append({"code": "SCALE", "detail": f"{fact['unit']} vs {model_unit_money}"})
    if fact.get("currency") and fact["currency"] != model_currency:
        out.append({"code": "CURRENCY", "detail": f"{fact['currency']} needs a dated FX conversion (schedules.fx_convert) before use"})
    if fact["value"] is None:
        out.append({"code": "UNKNOWN_VALUE", "detail": "missing values stay UNKNOWN"})
    if registrants:
        from v9.delta import identity
        chk = identity.check_fact_entity(fact, registrants, events or [])
        if chk["model_use"] != "ALLOWED":
            out.append({"code": "REPORTING_ENTITY", "detail": "; ".join(chk["reasons"])})
    return out


def _d(x):
    return None if x is None else Decimal(str(x))


def interest_capex_bridge(*, cfo, interest_in_cfo, interest_capitalized, capex_reported, capex_includes_capitalized_interest, convention: str = "A") -> dict:
    """Slots for one year under convention A or B, and the reconciliation. capex_includes_capitalized_interest: True / False /
    None (unknown -> both readings shown, no slot values)."""
    cfo, io, ic, cap = map(_d, (cfo, interest_in_cfo, interest_capitalized, capex_reported))
    if None in (cfo, io, cap):
        return {"status": "UNKNOWN", "missing": [k for k, v in (("cfo", cfo), ("interest_in_cfo", io), ("capex_reported", cap)) if v is None]}
    ocbi = cfo + io
    if capex_includes_capitalized_interest is None:
        if ic is None:
            return {"status": "UNKNOWN", "missing": ["interest_capitalized"]}
        return {"status": "INTERPRETATION_REQUIRED", "operating_cash_before_interest": str(ocbi),
                "readings": {"capex_includes_capitalized_interest": {"cash_after_capex_and_all_interest": str(cfo - cap)},
                             "capex_excludes_capitalized_interest": {"cash_after_capex_and_all_interest": str(cfo - cap - ic)}},
                "difference": str(ic), "note": "the filing does not state which investing line holds capitalized interest; a reviewer decides"}
    if capex_includes_capitalized_interest and ic is None:
        if convention == "B":
            return {"status": "UNKNOWN", "missing": ["interest_capitalized (needed to strip it from capex under convention B)"]}
        ic = None
    expected = cfo - cap if capex_includes_capitalized_interest else (None if ic is None else cfo - cap - ic)
    if convention == "A":
        slots = {"operating_cash_before_interest": ocbi, "capex": cap if capex_includes_capitalized_interest else (None if ic is None else cap + ic), "cash_interest": io}
    elif convention == "B":
        if ic is None:
            return {"status": "UNKNOWN", "missing": ["interest_capitalized"]}
        slots = {"operating_cash_before_interest": ocbi, "capex": cap - ic if capex_includes_capitalized_interest else cap, "cash_interest": io + ic}
    else:
        raise DeltaRefusal("CONVENTION", convention)
    if None in slots.values() or expected is None:
        return {"status": "UNKNOWN", "missing": ["interest_capitalized"]}
    rec = reconcile(cfo=cfo, interest_in_cfo=io, slots=slots, expected_cash_after_capex_and_interest=expected)
    return {"status": "DERIVED", "convention": convention, "slots": {k: str(v) for k, v in slots.items()}, "reconciliation": rec,
            "capex_definition": "additions to PP&E as reported" + (" (includes capitalized interest)" if capex_includes_capitalized_interest else " (capitalized interest in another investing line)")}


def reconcile(*, cfo, interest_in_cfo, slots: dict, expected_cash_after_capex_and_interest) -> dict:
    """Refuses a bridge that omits the interest add-back or counts capitalized interest twice."""
    cfo, io, exp = map(_d, (cfo, interest_in_cfo, expected_cash_after_capex_and_interest))
    s = {k: _d(v) for k, v in slots.items()}
    addback = s["operating_cash_before_interest"] - cfo
    got = s["operating_cash_before_interest"] - s["capex"] - s["cash_interest"]
    problems = []
    if addback != io:
        problems.append(f"ADD_BACK: operating cash before interest − CFO = {addback}, but the interest included in CFO is {io}")
    if got != exp:
        problems.append(f"BRIDGE: OCbI − capex − cash interest = {got}, expected {exp} (difference {got - exp}: interest omitted or counted twice)")
    if problems:
        raise DeltaRefusal("RECONCILIATION_FAILED", "; ".join(problems))
    return {"status": "RECONCILED", "add_back": str(addback), "cash_after_capex_and_interest": str(got)}


def allocate_bucket(bucket_value, years: list[str], *, scenario: dict | None = None) -> dict:
    """A multi-year maturity bucket stays UNKNOWN per year unless an explicit scenario gives each year's share; the result is
    then ASSUMED (unapproved), never OBSERVED."""
    if scenario is None:
        return {y: {"value": None, "epistemic": "UNKNOWN", "reason": "bucket not allocated; no scenario assumption"} for y in years}
    shares = {y: Decimal(scenario["shares"][y]) for y in years}
    if sum(shares.values()) > 1:
        raise DeltaRefusal("SCENARIO_SHARES", "shares exceed 1")
    total = Decimal(str(bucket_value))
    return {y: {"value": str(total * shares[y]), "epistemic": "ASSUMED", "scenario_id": scenario["scenario_id"], "status": "UNAPPROVED_SCENARIO"} for y in years}


def coupon_bounds(*, coupon_at_stated_balances, principal_paid_before_year, principal_paid_in_year, min_rate_percent, max_rate_percent) -> dict:
    """Bounds for one year's contractual cash coupons on amortizing debt when the instrument-level amortization schedule is
    not available. Assumes the scheduled principal is repaid from the coupon-bearing notes whose rates lie between min and
    max. Upper: principal repaid before the year lowers coupons by at least min-rate x amount; principal repaid in the year
    may lower them by nothing (paid at year end). Lower: everything repaid by year end at the start of the year at the
    max rate. Payment timing, special/additional interest, fees and new debt are excluded. Exact cash interest stays UNKNOWN."""
    c, pb, pi = Decimal(str(coupon_at_stated_balances)), Decimal(str(principal_paid_before_year)), Decimal(str(principal_paid_in_year))
    lo_r, hi_r = Decimal(str(min_rate_percent)) / Decimal(100), Decimal(str(max_rate_percent)) / Decimal(100)
    upper = c - lo_r * pb; lower = c - hi_r * (pb + pi)
    return {"lower": str(lower), "upper": str(upper), "constant_balance_reference": str(c), "exact": "UNKNOWN",
            "assumption": f"scheduled principal is repaid from notes paying {min_rate_percent}%–{max_rate_percent}%; timing within the year unknown; excludes special/additional interest, fees and new debt"}
