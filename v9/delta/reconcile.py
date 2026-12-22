"""Debt reconciliation rules shared by the research builders and their tests.

Accreting convertibles carry three different quantities that must never be mixed: ORIGINAL principal (coupons and
conversion are computed on it), the ACCRETED redemption amount (original x the indenture's accretion table, payable at
maturity) and the accounting CARRYING value (amortized cost). An issuer's balance column is only used to infer original
principal when it matches the contract arithmetic exactly; otherwise the residual is recorded as a conflict.

Totals keep KNOWN, CONDITIONAL and UNQUANTIFIED components apart: an unqualified total exists only when every component
is known. Coverage ratios are computed only over rows with the same effective date and amount basis; a facility
commitment is never counted as drawn principal."""
from __future__ import annotations

from decimal import Decimal as D, ROUND_FLOOR

from v9.delta.contracts import DeltaRefusal


def conversion_shares(original_principal, rate_per_1000) -> int:
    """Whole shares delivered for a physical conversion of `original_principal` ($m) at `rate_per_1000` (fractions paid in cash)."""
    return int((D(original_principal) * 1000 * D(rate_per_1000)).to_integral_value(rounding=ROUND_FLOOR))


def converted_original_fits(original_principal, rate_per_1000, shares) -> bool:
    return conversion_shares(original_principal, rate_per_1000) == int(shares)


def series_bridge(issued, converted_original, exchanged_original, maturity_factor, rate_per_1000, coupon_percent, *, exchange_settled: bool | None) -> dict:
    """One series' bridge from issue to the post-exchange balance. `exchange_settled` None = scheduled but not reported:
    the post-exchange figures are returned as CONDITIONAL beside the unexchanged alternative."""
    issued, conv, ex, f = D(issued), D(converted_original), D(exchanged_original), D(maturity_factor)
    before = issued - conv
    if conv < 0 or ex < 0 or before < 0 or ex > before:
        raise DeltaRefusal("RECONCILE", "retirements exceed the original principal")
    after = before - ex
    status = "SETTLED" if exchange_settled else ("NOT_SETTLED" if exchange_settled is False else "CONDITIONAL")
    left = before if exchange_settled is False else after
    return {"original_issued": issued, "original_converted": conv, "original_before_exchange": before, "original_exchanged": ex if exchange_settled is not False else D(0),
            "original_remaining": left, "redemption_at_maturity": left * f, "coupon_principal": left, "annual_coupon": left * D(coupon_percent) / 100,
            "conversion_shares_capacity": conversion_shares(left, rate_per_1000), "status": status,
            "if_not_settled": {"original_remaining": before, "redemption_at_maturity": before * f} if status == "CONDITIONAL" else None}


def issuer_column_check(issuer_value, original_remaining, maturity_factor) -> dict:
    """Does an issuer 'principal outstanding' figure equal the contract maturity amount of the remaining original?"""
    contract = D(original_remaining) * D(maturity_factor); residual = D(issuer_value) - contract
    return {"contract_amount": contract, "issuer_value": D(issuer_value), "residual": residual, "status": "MATCH" if residual == 0 else "CONFLICT"}


def totals(components: list[dict]) -> dict:
    """components: [{'label', 'amount' (None when unquantified), 'status': KNOWN | CONDITIONAL | UNQUANTIFIED}]."""
    bad = [c for c in components if c["status"] not in ("KNOWN", "CONDITIONAL", "UNQUANTIFIED") or (c["status"] != "UNQUANTIFIED" and c.get("amount") is None)]
    if bad:
        raise DeltaRefusal("RECONCILE", f"component without a valid status or amount: {bad[0].get('label')}")
    known = sum((D(c["amount"]) for c in components if c["status"] == "KNOWN"), D(0))
    cond = sum((D(c["amount"]) for c in components if c["status"] == "CONDITIONAL"), D(0))
    unq = [c["label"] for c in components if c["status"] == "UNQUANTIFIED"]
    complete = cond == 0 and not unq and not any(c["status"] == "CONDITIONAL" for c in components)
    return {"known": known, "conditional": cond, "unquantified": unq, "unqualified_total": known if complete else None,
            "qualified_total_including_conditional": known + cond}


def coverage(rows: list[dict], as_of: str) -> dict:
    """rows: [{'facility', 'amount', 'effective', 'basis': 'principal' | 'commitment' | 'carrying', 'dates': 'COMPLETE' | 'INCOMPLETE' | 'UNQUANTIFIED'}].
    Refuses mixed dates or bases in the denominator; later rows must be listed separately by the caller."""
    for r in rows:
        if r["effective"] != as_of:
            raise DeltaRefusal("COVERAGE", f"{r['facility']}: effective {r['effective']} is not the schedule date {as_of}")
        if r["basis"] != "principal":
            raise DeltaRefusal("COVERAGE", f"{r['facility']}: basis {r['basis']} — only drawn principal belongs in a principal denominator")
    comp = sum((D(r["amount"]) for r in rows if r["dates"] == "COMPLETE"), D(0))
    inc = sum((D(r["amount"]) for r in rows if r["dates"] == "INCOMPLETE"), D(0))
    unq = [r["facility"] for r in rows if r["dates"] == "UNQUANTIFIED"]
    den = comp + inc
    return {"as_of": as_of, "complete_dates": comp, "incomplete_dates": inc, "unquantified": unq, "denominator": den,
            "share_complete": (comp / den) if den and not unq else None}
