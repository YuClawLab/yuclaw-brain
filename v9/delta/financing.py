"""Financing alternatives as explicit draft terms (V10 R03-14 W2–W5). Four bounded kinds: a cash DEBT draw with its repayment,
an EQUITY issue, the cash REDEMPTION of an existing convertible, and the CONVERSION of that convertible into shares. They are
alternative draft treatments, not predictions of exercise, approvals or legal interpretations.

Rules kept here:
* Every term has an origin: SOURCE (with its reference), ASSUMPTION (a hypothetical or modeling input) or UNKNOWN. Unknown
  stays unknown and blocks only the outputs that need it.
* Money, price per share and shares carry explicit units; arithmetic is exact (Decimal / Fraction); nothing is converted
  between currencies.
* Debt coupons and principal come from instruments.schedule (no second interest calculator). Stated dated cash interest is
  used as stated; an annual rate is never inferred from it. An unknown floating reference stays unknown, not zero.
* Redemption and conversion of one instrument's principal belong to one exclusive group: both cannot retire it. Conversion
  creates shares and no cash receipt; cash interest still payable stays on the calendar. Carrying value is never a payoff.
* A financing term is not spendable because it was entered: its receipt has its own date, receiving account and
  prerequisites, and runs through the existing payment calendar and dated ledger (paycal → cashtrace).
* Features not implemented (mixed settlement, variable ratios, cashless exercise, call/put, tax, anti-dilution, …) are
  identified at preview and refuse a complete answer instead of falling back to a simpler instrument.
Counts of tested branches or sets are not probabilities; "smallest" means among the tested alternatives."""
from __future__ import annotations

import copy
import itertools
import re
from datetime import date
from decimal import Decimal as D, ROUND_HALF_EVEN, InvalidOperation
from fractions import Fraction

from v9.delta import isolation as _ISO                 # R03-48 wp: CSV text is parsed only by the protected reader
from v9.delta import gates as G, instruments as IN, paycal as PC, reconcile as RC, research as R, workspace as w
from v9.delta.contracts import DeltaRefusal
from v9.delta.textsafe import non_ascii_digit as _nad, has_suspicious as _sus

SCHEMA = "yuclaw.financing-alternative/1"
COMPARISON_SCHEMA = "yuclaw.financing-comparison/1"
WITNESS_SCHEMA = "yuclaw.financing-witness/1"
ENGINE = "yuclaw.financing/1"
KINDS = ("DEBT", "EQUITY", "REDEMPTION", "CONVERSION")
ORIGINS = ("SOURCE", "ASSUMPTION", "UNKNOWN")
CURRENCIES = ("CAD", "USD", "EUR", "GBP")
MONEY_SCALES = {"": 1, "thousands": 1000, "millions": 1000000}
SHARE_SCALES = {"shares": 1, "thousands of shares": 1000, "millions of shares": 1000000}
FRACTION_POLICIES = ("ROUND_DOWN_CASH_IN_LIEU", "ROUND_DOWN_NO_CASH", "UNKNOWN")
COUPON_BASES = ("FIXED_RATE", "FLOATING", "STATED_CASH_EVENTS")
REDEMPTION_BASES = ("PRINCIPAL", "ACCRETED", "STATED_AMOUNT")
MAX_ALTERNATIVES, MAX_OPTIONS, MAX_EVENTS_PER_ALT, MAX_SET_EVALS = 4, 8, 48, 256
DISPLAY_PLACES = 2
UNSUPPORTED = {
    "MIXED_SETTLEMENT": ("settlement split between cash and shares", "the split rule (cash amount and share amount per unit of principal)"),
    "VARIABLE_CONVERSION_RATIO": ("a conversion ratio that changes with price or time", "the ratio schedule and the price or date that sets it"),
    "CASHLESS_EXERCISE": ("cashless (net) exercise", "the net-share formula and the reference price"),
    "CALL_RIGHT": ("an issuer call right", "call dates, call price and notice terms"),
    "PUT_RIGHT": ("a holder put right", "put dates and put price"),
    "TAX": ("tax effects", "a tax treatment, which this workbench does not model"),
    "ANTI_DILUTION": ("anti-dilution adjustments", "the adjustment formula and its trigger events"),
    "MAKE_WHOLE": ("a make-whole premium", "the make-whole table or formula"),
    "PIK_INTEREST": ("interest paid in kind", "the PIK accrual and capitalization rule"),
}
KIND_FIELDS = {
    "DEBT": ("amount", "fees", "availability_date", "borrower", "receiving_account", "maturity", "coupon_basis", "rate_percent", "reference_percent", "spread_percent", "accrual_start", "first_payment", "payment_days", "cash_interest_events", "repayments", "facility", "facility_capacity", "paying_use"),
    "EQUITY": ("gross_proceeds", "fees", "issue_price", "existing_shares", "settlement_date", "receiving_account", "fractional_share_policy", "authorized_shares_available", "share_class"),
    "REDEMPTION": ("instrument", "original_principal", "redemption_basis", "redemption_amount", "carrying_amount", "cash_interest_due", "date", "paying_use"),
    "CONVERSION": ("instrument", "original_principal", "conversion_price", "conversion_rate_per_1000", "existing_shares", "cash_interest_due", "interest_date", "date", "fractional_share_policy", "paying_use", "share_class"),
}
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


# ---------------------------------------------------------------- units and terms
def money_unit(u: str) -> tuple:
    """'USD millions' -> ('USD', 1000000). Only CAD, USD, EUR, GBP; one currency per alternative."""
    m = re.fullmatch(r"(CAD|USD|EUR|GBP)(?:\s+(thousands|millions))?", (u or "").strip())
    if not m:
        raise DeltaRefusal("FIN_UNIT", f"money unit {u!r} is not supported; use e.g. 'USD millions' (CAD, USD, EUR or GBP)")
    return m[1], MONEY_SCALES[m[2] or ""]


def share_unit(u: str) -> int:
    if (u or "").strip() not in SHARE_SCALES:
        raise DeltaRefusal("FIN_UNIT", f"share unit {u!r} is not supported; use one of {', '.join(SHARE_SCALES)}")
    return SHARE_SCALES[u.strip()]


def price_unit(u: str, ccy: str) -> None:
    if (u or "").strip() != f"{ccy} per share":
        raise DeltaRefusal("FIN_UNIT", f"price unit must be '{ccy} per share' (the alternative's currency); got {u!r}. Nothing is converted.")


def term(alt: dict, k: str) -> dict:
    """A term as {value, origin, ref}. A missing term is UNKNOWN with value None."""
    t = (alt.get("terms") or {}).get(k)
    if t is None:
        return {"value": None, "origin": "UNKNOWN", "ref": None}
    if not isinstance(t, dict):
        t = {"value": t, "origin": "ASSUMPTION"}
    v = t.get("value")
    o = t.get("origin") or ("UNKNOWN" if v in (None, "") else "ASSUMPTION")
    if v in (None, ""):
        v, o = None, "UNKNOWN"
    return {"value": v, "origin": o, "ref": t.get("ref")}


def _num(v, what) -> D:
    if _nad(str(v)) or _sus(str(v)):                                         # R03-17a: ASCII digits only; no invisible character in an amount
        raise DeltaRefusal("FIN_INPUT", f"{what}: write the number with ASCII digits 0-9")
    try:
        d = D(str(v).strip())
    except (InvalidOperation, ValueError):
        raise DeltaRefusal("FIN_INPUT", f"{what}: {v!r} is not a number") from None
    if not d.is_finite():
        raise DeltaRefusal("FIN_INPUT", f"{what}: {v!r} is not finite")
    return d


def _val(alt, k, kind="num"):
    t = term(alt, k)
    if t["value"] is None:
        return None
    if kind == "num":
        d = _num(t["value"], k)
        if d < 0:
            raise DeltaRefusal("FIN_INPUT", f"{k}: amounts and prices are positive; the kind of event gives the direction")
        return d
    if kind == "date":
        if not _DATE.match(str(t["value"])):
            raise DeltaRefusal("FIN_INPUT", f"{k}: {t['value']!r} is not a date in YYYY-MM-DD form")
        date.fromisoformat(str(t["value"]))
        return str(t["value"])
    return t["value"]


def s(v) -> str | None:
    if v is None:
        return None
    if isinstance(v, Fraction):
        if v.denominator == 1:
            return str(v.numerator)
        d_, n2, n5 = v.denominator, 0, 0
        while d_ % 2 == 0:
            d_ //= 2; n2 += 1
        while d_ % 5 == 0:
            d_ //= 5; n5 += 1
        if d_ != 1:
            return f"{v.numerator}/{v.denominator}"                     # a repeating decimal stays an exact ratio
        places = max(n2, n5); q = D(v.numerator) * (D(10) ** places) / D(v.denominator)
        return format((q / (D(10) ** places)).normalize(), "f")
    d = D(v)
    return format(d.normalize() if d == d.to_integral_value() else d, "f")


def pct(fr: Fraction | None, places: int = DISPLAY_PLACES) -> str | None:
    """Display only, half-even at the declared places; the stored ratio stays exact."""
    if fr is None:
        return None
    import decimal as _dec
    with _dec.localcontext(_dec.DefaultContext.copy()):                       # R03-34: a display string; never an input; untrapped even inside an exact contract
        return format((D(fr.numerator) / D(fr.denominator) * 100).quantize(D(1).scaleb(-places), rounding=ROUND_HALF_EVEN), "f")


# ---------------------------------------------------------------- validation and preview
def validate(alt: dict) -> dict:
    if alt.get("schema") != SCHEMA:
        raise DeltaRefusal("FIN_INPUT", "not a financing alternative")
    if alt.get("kind") not in KINDS:
        raise DeltaRefusal("FIN_INPUT", f"kind must be one of {', '.join(KINDS)}")
    bad = R.authority_fields(alt)
    if bad:
        raise DeltaRefusal("FIN_AUTHORITY_REFUSED", f"a financing draft cannot carry authority-like fields: {bad[:5]}")
    ccy, _sc = money_unit(alt.get("money_unit"))
    if alt.get("currency") and alt["currency"] != ccy:
        raise DeltaRefusal("FIN_UNIT", f"currency {alt['currency']} differs from the money unit {alt['money_unit']}; nothing is converted")
    share_unit(alt.get("share_unit", "millions of shares"))
    if alt.get("price_unit"):
        price_unit(alt["price_unit"], ccy)
    allowed = set(KIND_FIELDS[alt["kind"]])
    extra = sorted(set(alt.get("terms") or {}) - allowed)
    if extra:
        raise DeltaRefusal("FIN_UNKNOWN_TERM", f"terms not defined for {alt['kind']}: {extra}; nothing was interpreted")
    for k, t in (alt.get("terms") or {}).items():
        if isinstance(t, dict) and t.get("origin") not in (None,) + ORIGINS:
            raise DeltaRefusal("FIN_INPUT", f"{k}: origin must be SOURCE, ASSUMPTION or UNKNOWN")
        if isinstance(t, dict) and t.get("origin") == "SOURCE" and not t.get("ref"):
            raise DeltaRefusal("FIN_INPUT", f"{k}: a SOURCE term needs its reference (document and location, or a saved binding)")
    if alt.get("gate") is not None and alt["kind"] not in ("DEBT", "EQUITY"):
        raise DeltaRefusal("GATE_UNSUPPORTED", f"prerequisites apply to cash receipts (DEBT, EQUITY); {alt['kind']} has no receipt")
    if alt.get("gate") is not None:
        G.validate(alt["gate"], alt.get("conditions") or {}, alt.get("named_gates") or {})
    return alt


def unsupported(alt: dict) -> list:
    out = []
    for f in alt.get("features") or []:
        if f in UNSUPPORTED:
            what, need = UNSUPPORTED[f]; out.append({"feature": f, "what": what, "missing": need, "capability": "NOT_IMPLEMENTED"})
        else:
            out.append({"feature": f, "what": "an undeclared feature", "missing": "a description this workbench can model", "capability": "UNKNOWN_FEATURE"})
    return out


def _blocked(*fields_missing) -> dict:
    return {"blocked_by": [f for f in fields_missing if f]}


def _shares_from(amount: D, mscale: int, price: D, sscale: int, policy: str | None, what: str) -> dict:
    """New shares (in the share unit) = amount × money scale ÷ price ÷ share scale, exact. A fraction of a share needs a stated policy."""
    if price == 0:
        raise DeltaRefusal("FIN_INPUT", f"{what}: price per share cannot be zero")
    whole = Fraction(amount) * mscale / Fraction(price)                  # in single shares
    if whole.denominator == 1:
        return {"value": Fraction(whole, sscale), "single_shares": whole, "fraction_of_share": "0", "policy_needed": False}
    if policy in (None, "UNKNOWN"):
        return {"value": None, "single_shares_exact": whole, "blocked_by": ["fractional_share_policy"], "policy_needed": True, "note": "the exact share count has a fraction of a share and no fractional-share policy is stated"}
    import math
    fl = Fraction(math.floor(whole))
    return {"value": Fraction(fl, sscale), "single_shares": fl, "fraction_of_share": s(whole - fl), "policy": policy, "policy_needed": True, "cash_in_lieu": "amount not stated" if policy == "ROUND_DOWN_CASH_IN_LIEU" else "none"}


def preview(alt: dict) -> dict:
    """Every interpreted term with unit and origin, the events it would add, what is missing and what each missing term blocks. Writes nothing."""
    validate(alt); kind = alt["kind"]; ccy, ms = money_unit(alt["money_unit"]); sunit = alt.get("share_unit", "millions of shares"); ss = share_unit(sunit)
    rows = []
    for k in KIND_FIELDS[kind]:
        t = term(alt, k)
        if t["value"] is None and k not in (alt.get("terms") or {}):
            continue
        rows.append({"field": k, "value": t["value"], "origin": t["origin"], "ref": t["ref"], "unit": _unit_of(k, alt)})
    uns = unsupported(alt); out = {"engine": ENGINE, "kind": kind, "label": alt.get("label"), "currency": ccy, "money_unit": alt["money_unit"], "share_unit": sunit, "price_unit": alt.get("price_unit") or f"{ccy} per share", "terms": rows, "unsupported": uns, "outputs": {}, "events": [], "share_events": [], "missing": [], "exclusive_group": None, "gate": None}
    o = out["outputs"]; missing = out["missing"]

    def need(*ks):
        miss = [k for k in ks if term(alt, k)["value"] is None]
        for k in miss:
            if k not in [m["field"] for m in missing]:
                missing.append({"field": k, "blocks": []})
        return miss

    def blocks(field_list, output):
        for m in missing:
            if m["field"] in field_list and output not in m["blocks"]:
                m["blocks"].append(output)
    if alt.get("gate") is not None:
        ex = G.explore(alt["gate"], alt.get("conditions") or {}, alt.get("named_gates") or {}); out["gate"] = {"text": G.text(alt["gate"]), "value": ex["value"], "unknown": ex["unknown"], "conditions": ex["atoms"], "branches": ex["tested"], "complete": ex["complete"]}
    if kind in ("DEBT", "EQUITY"):
        gk, dk = ("amount", "availability_date") if kind == "DEBT" else ("gross_proceeds", "settlement_date")
        miss = need(gk, "fees")
        if miss:
            o["net_proceeds"] = _blocked(*miss); blocks(miss, "net_proceeds")
        else:
            g, f = _val(alt, gk), _val(alt, "fees")
            if f > g:
                raise DeltaRefusal("FIN_INPUT", "fees exceed the gross amount")
            o["gross"] = s(g); o["fees"] = s(f); o["net_proceeds"] = s(g - f)
        miss2 = need(dk, "receiving_account")
        if miss or miss2:
            o["cash_receipt"] = _blocked(*(miss + miss2)); blocks(miss + miss2, "cash_receipt")
        else:
            out["events"].append({"id": f"{alt.get('id') or kind}:receipt", "kind": "receipt", "date": _val(alt, dk, "date"), "amount": o["net_proceeds"], "account": term(alt, "receiving_account")["value"], "label": f"{alt.get('label') or kind}: net proceeds ({o['gross']} gross less {o['fees']} fees)", "gross": o["gross"], "fees": o["fees"], "gated": alt.get("gate") is not None, "origin": _origin(alt, gk, "fees", dk)})
    if kind == "DEBT":
        _debt(alt, out, need, blocks)
    if kind == "EQUITY":
        miss = need("issue_price")
        policy = term(alt, "fractional_share_policy")["value"]
        if miss or term(alt, "gross_proceeds")["value"] is None:
            o["new_shares"] = _blocked(*(miss + need("gross_proceeds"))); blocks(miss + ["gross_proceeds"], "new_shares")
        else:
            sh = _shares_from(_val(alt, "gross_proceeds"), ms, _val(alt, "issue_price"), ss, policy, "issue_price")
            o["new_shares"] = s(sh["value"]) if sh["value"] is not None else {"blocked_by": sh["blocked_by"]}; o["share_derivation"] = {k: s(v) if isinstance(v, (Fraction, D)) else v for k, v in sh.items()}
            if sh["value"] is None:
                missing.append({"field": "fractional_share_policy", "blocks": ["new_shares", "post_shares", "ownership"]})
        _post_shares(alt, out, need, blocks)
        auth = term(alt, "authorized_shares_available")["value"]
        if auth is not None and isinstance(o.get("new_shares"), str) and D(o["new_shares"]) > _num(auth, "authorized_shares_available"):
            o["authorization"] = {"state": "EXCEEDS_STATED_AUTHORIZATION", "available": s(_num(auth, "a")), "needed": o["new_shares"]}
        if isinstance(o.get("new_shares"), str):
            out["share_events"].append({"date": term(alt, "settlement_date")["value"], "new_shares": o["new_shares"], "label": alt.get("label") or "equity issue"})
    if kind in ("REDEMPTION", "CONVERSION"):
        inst = term(alt, "instrument")["value"]; out["exclusive_group"] = f"retire:{inst}" if inst else None
        if not inst:
            need("instrument")
        cv = term(alt, "carrying_amount")["value"]
        if cv is not None:
            o["carrying_amount_display_only"] = {"value": s(_num(cv, "carrying_amount")), "note": "an accounting carrying value is not a payoff amount; it is not used in any cash event"}
    if kind == "REDEMPTION":
        basis = term(alt, "redemption_basis")["value"]; miss = need("original_principal", "redemption_basis", "date", "cash_interest_due")
        if basis not in (None,) + REDEMPTION_BASES:
            raise DeltaRefusal("FIN_INPUT", f"redemption_basis must be one of {', '.join(REDEMPTION_BASES)}")
        amt = None
        if basis == "PRINCIPAL" and term(alt, "original_principal")["value"] is not None:
            amt = _val(alt, "original_principal")
        elif basis in ("ACCRETED", "STATED_AMOUNT"):
            m2 = need("redemption_amount"); miss += m2
            amt = None if m2 else _val(alt, "redemption_amount")
        o["redemption_amount"] = s(amt) if amt is not None else _blocked(*miss); o["redemption_basis"] = basis
        if amt is not None and term(alt, "cash_interest_due")["value"] is not None:
            o["cash_due"] = s(amt + _val(alt, "cash_interest_due"))
        else:
            o["cash_due"] = _blocked(*(m for m in miss if m != "date") or ["cash_interest_due"]); blocks(miss, "cash_due")
        if amt is not None and term(alt, "date")["value"] is not None:
            use = term(alt, "paying_use")["value"] or "debt"
            out["events"].append({"id": f"{alt.get('id') or 'RD'}:redeem", "kind": "payment", "date": _val(alt, "date", "date"), "amount": s(amt), "use": use, "label": f"{alt.get('label') or 'redemption'}: principal redeemed in cash ({basis})", "origin": _origin(alt, "original_principal", "redemption_basis", "date")})
            if term(alt, "cash_interest_due")["value"] is not None:
                out["events"].append({"id": f"{alt.get('id') or 'RD'}:interest", "kind": "payment", "date": _val(alt, "date", "date"), "amount": s(_val(alt, "cash_interest_due")), "use": use, "label": f"{alt.get('label') or 'redemption'}: cash interest due", "origin": _origin(alt, "cash_interest_due", "date")})
        o["new_shares"] = "0"; o["principal_retired"] = o["redemption_amount"] if basis == "PRINCIPAL" else (s(_val(alt, "original_principal")) if term(alt, "original_principal")["value"] is not None else None)
    if kind == "CONVERSION":
        miss = need("original_principal")
        policy = term(alt, "fractional_share_policy")["value"]; price = term(alt, "conversion_price")["value"]; rate = term(alt, "conversion_rate_per_1000")["value"]
        if price is None and rate is None:
            missing.append({"field": "conversion_price", "blocks": ["new_shares", "post_shares", "ownership"], "alternative": "or conversion_rate_per_1000"})
            o["new_shares"] = _blocked("conversion_price")
        elif miss:
            o["new_shares"] = _blocked(*miss); blocks(miss, "new_shares")
        elif price is not None:
            sh = _shares_from(_val(alt, "original_principal"), ms, _val(alt, "conversion_price"), ss, policy, "conversion_price")
            o["new_shares"] = s(sh["value"]) if sh["value"] is not None else {"blocked_by": sh["blocked_by"]}; o["share_derivation"] = {k: s(v) if isinstance(v, (Fraction, D)) else v for k, v in sh.items()}
            if sh["value"] is None:
                missing.append({"field": "fractional_share_policy", "blocks": ["new_shares", "post_shares", "ownership"]})
        else:                                                           # the existing rounding convention, only when explicitly selected
            if policy != "ROUND_DOWN_CASH_IN_LIEU" or ms != 1000000:
                missing.append({"field": "fractional_share_policy", "blocks": ["new_shares", "post_shares", "ownership"], "note": "a per-1,000 conversion rate is used only with an explicitly selected round-down policy and a money unit in millions"})
                o["new_shares"] = _blocked("fractional_share_policy")
            else:
                whole = RC.conversion_shares(_val(alt, "original_principal"), _val(alt, "conversion_rate_per_1000"))
                o["new_shares"] = s(Fraction(whole, ss)); o["share_derivation"] = {"rule": "reconcile.conversion_shares (round down; fractions paid in cash)", "single_shares": str(whole), "cash_in_lieu": "amount not stated"}
        _post_shares(alt, out, need, blocks)
        o["cash_receipt"] = "0"; o["principal_retired"] = s(_val(alt, "original_principal")) if not miss else None
        o["conversion_note"] = "conversion retires principal for shares; it creates no cash receipt"
        if term(alt, "cash_interest_due")["value"] is not None:
            dt = term(alt, "interest_date")["value"] or term(alt, "date")["value"]
            if dt is None:
                missing.append({"field": "interest_date", "blocks": ["interest_payment_event"]})
            else:
                out["events"].append({"id": f"{alt.get('id') or 'CV'}:interest", "kind": "payment", "date": str(dt), "amount": s(_val(alt, "cash_interest_due")), "use": term(alt, "paying_use")["value"] or "debt", "label": f"{alt.get('label') or 'conversion'}: cash interest still payable", "origin": _origin(alt, "cash_interest_due", "interest_date")})
        else:
            missing.append({"field": "cash_interest_due", "blocks": ["remaining_cash_obligations"]})
        if isinstance(o.get("new_shares"), str):
            out["share_events"].append({"date": term(alt, "date")["value"], "new_shares": o["new_shares"], "label": alt.get("label") or "conversion"})
    if len(out["events"]) > MAX_EVENTS_PER_ALT:
        raise DeltaRefusal("FIN_LIMIT", f"{len(out['events'])} events exceed {MAX_EVENTS_PER_ALT} for one alternative; nothing was run")
    out["complete"] = not missing and not uns
    out["answer_state"] = "UNSUPPORTED_FEATURE" if uns else ("INCOMPLETE_TERMS" if missing else "TERMS_COMPLETE")
    out["source_terms"] = [r_["field"] for r_ in rows if r_["origin"] == "SOURCE"]; out["assumed_terms"] = [r_["field"] for r_ in rows if r_["origin"] == "ASSUMPTION"]; out["unknown_terms"] = sorted({m["field"] for m in missing})
    out["preview_digest"] = w.digest({k: out[k] for k in ("kind", "terms", "outputs", "missing", "unsupported", "gate")} | {"share_events": [{k: v for k, v in ev.items() if k != "label"} for ev in out["share_events"]], "events": [{k: v for k, v in ev.items() if k not in ("id", "label")} for ev in out["events"]]})   # independent of the draft's id and label
    return out


def _origin(alt, *ks) -> str:
    os_ = {term(alt, k)["origin"] for k in ks}
    return "SOURCE" if os_ == {"SOURCE"} else ("UNKNOWN" if "UNKNOWN" in os_ else "ASSUMPTION")


def _unit_of(k, alt):
    ccy = (alt.get("money_unit") or "").split(" ")[0]
    if k in ("amount", "fees", "gross_proceeds", "original_principal", "redemption_amount", "carrying_amount", "cash_interest_due", "facility_capacity"):
        return alt.get("money_unit")
    if k in ("issue_price", "conversion_price"):
        return f"{ccy} per share"
    if k in ("existing_shares", "authorized_shares_available"):
        return alt.get("share_unit", "millions of shares")
    if k.endswith("percent"):
        return "percent per year"
    if k.endswith("date") or k in ("maturity", "accrual_start", "first_payment", "date"):
        return "date"
    return None


def _post_shares(alt, out, need, blocks):
    o = out["outputs"]; miss = need("existing_shares")
    if miss:
        o["post_shares"] = _blocked("existing_shares"); o["ownership"] = _blocked("existing_shares"); blocks(miss, "post_shares"); blocks(miss, "ownership"); return
    ex = Fraction(_val(alt, "existing_shares")); o["existing_shares"] = s(ex)
    if not isinstance(o.get("new_shares"), str):
        o["post_shares"] = {"blocked_by": (o.get("new_shares") or {}).get("blocked_by", ["new_shares"])}; o["ownership"] = dict(o["post_shares"]); return
    new = _frac(o["new_shares"]); post = ex + new; o["post_shares"] = s(post)
    o["ownership"] = ownership(ex, new)


def _frac(v) -> Fraction:
    v = str(v)
    return Fraction(int(v.split("/")[0]), int(v.split("/")[1])) if "/" in v else Fraction(D(v))


def ownership(existing: Fraction, new: Fraction) -> dict:
    post = existing + new
    if post == 0:
        return {"blocked_by": ["existing_shares"], "note": "no shares"}
    ret = Fraction(existing) / post; nf = Fraction(new) / post
    return {"retained_exact": f"{s(existing)}/{s(post)}", "retained_reduced": s(ret), "retained_percent_display": pct(ret), "new_exact": f"{s(new)}/{s(post)}", "new_reduced": s(nf), "new_percent_display": pct(nf), "display_rule": f"half-even to {DISPLAY_PLACES} decimal places; the stored ratio is exact",
            "statement": "a share of the modeled share count, not a forecast of value or return"}


def _debt(alt, out, need, blocks):
    o = out["outputs"]; basis = term(alt, "coupon_basis")["value"]
    if basis not in (None,) + COUPON_BASES:
        raise DeltaRefusal("FIN_INPUT", f"coupon_basis must be one of {', '.join(COUPON_BASES)}")
    miss = need("amount", "maturity", "coupon_basis")
    if miss:
        o["obligations"] = _blocked(*miss); blocks(miss, "obligations"); return
    amount = _val(alt, "amount"); mat = _val(alt, "maturity", "date"); start = term(alt, "availability_date")["value"] or term(alt, "accrual_start")["value"]
    instr = {"original_principal": str(amount), "accrual_start": term(alt, "accrual_start")["value"] or start or mat, "maturity": mat, "first_payment": term(alt, "first_payment")["value"] or mat,
             "payment_days": term(alt, "payment_days")["value"] or [[date.fromisoformat(mat).month, date.fromisoformat(mat).day]], "coupon_basis": "original", "events": []}
    for i, rp in enumerate(term(alt, "repayments")["value"] or []):
        instr["events"].append({"date": rp["date"], "amount": str(-_num(rp["amount"], "repayment")), "cash": True, "what": f"scheduled repayment {i + 1}", "field": "original_principal"})
    if basis == "FIXED_RATE":
        m2 = need("rate_percent", "accrual_start", "first_payment", "payment_days")
        if m2:
            o["coupons"] = _blocked(*m2); blocks(m2, "coupons")
        else:
            instr["rate_percent"] = str(_val(alt, "rate_percent"))
    elif basis == "FLOATING":
        m2 = need("spread_percent", "accrual_start", "first_payment", "payment_days")
        ref = term(alt, "reference_percent")["value"]
        instr["floating"] = {"reference_percent": None if ref is None else str(_num(ref, "reference_percent")), "spread_percent": str(_val(alt, "spread_percent")) if not m2 else "0"}
        if ref is None:
            need("reference_percent"); blocks(["reference_percent"], "coupons")
    sched = IN.schedule(instr); o["instrument_engine"] = "instruments.schedule"
    coupons = [x for x in sched if x["kind"] == "coupon"]; prin = [x for x in sched if x["kind"] != "coupon"]
    evs = []
    if basis == "STATED_CASH_EVENTS":
        st = term(alt, "cash_interest_events")
        if st["value"] is None:
            need("cash_interest_events"); blocks(["cash_interest_events"], "coupons"); o["coupons"] = _blocked("cash_interest_events")
        else:
            o["coupons"] = [{"date": x["date"], "amount": s(_num(x["amount"], "interest")), "basis": "STATED_CASH_EVENT", "origin": st["origin"]} for x in st["value"]]
            o["coupon_note"] = "stated dated cash interest; no annual rate is inferred from it"
    elif "coupons" not in o:
        o["coupons"] = [{"date": x["date"], "amount": s(x["amount"]) if x["amount"] is not None else None, "days_30_360": x["days_30_360"], "accrual_start": x["accrual_start"], "basis": basis} for x in coupons]
        if any(c["amount"] is None for c in o["coupons"]):
            o["coupon_note"] = "the floating reference rate is unknown: coupon amounts are unknown, not zero"
    o["principal"] = [{"date": x["date"], "amount": s(x["amount"]), "kind": x["kind"]} for x in prin]
    use = term(alt, "paying_use")["value"] or "debt"; aid = alt.get("id") or "DB"
    for c in o["coupons"] if isinstance(o["coupons"], list) else []:
        if c["amount"] is None:
            continue
        evs.append({"id": f"{aid}:interest:{c['date']}", "kind": "payment", "date": c["date"], "amount": c["amount"], "use": use, "label": f"{alt.get('label') or 'debt'}: cash interest", "origin": term(alt, "cash_interest_events" if basis == "STATED_CASH_EVENTS" else "rate_percent")["origin"]})
    for p in o["principal"]:
        evs.append({"id": f"{aid}:principal:{p['date']}", "kind": "payment", "date": p["date"], "amount": p["amount"], "use": use, "label": f"{alt.get('label') or 'debt'}: principal repayment", "origin": _origin(alt, "amount", "maturity")})
    out["events"] += evs
    unknown_coupons = isinstance(o["coupons"], dict) or any(c["amount"] is None for c in o["coupons"])
    o["obligations"] = {"principal": s(sum((D(p["amount"]) for p in o["principal"]), D(0))), "interest": None if unknown_coupons else s(sum((D(c["amount"]) for c in o["coupons"]), D(0))), "interest_state": "UNKNOWN" if unknown_coupons else "KNOWN", "dates": sorted({e["date"] for e in evs})}
    o["new_shares"] = "0"
    if term(alt, "facility")["value"]:
        o["facility"] = {"id": term(alt, "facility")["value"], "capacity": s(_val(alt, "facility_capacity")) if term(alt, "facility_capacity")["value"] is not None else None}


# ---------------------------------------------------------------- calendar runs
def _items_for(alt: dict, pv: dict, include_receipt: bool, horizon_end: str | None = None) -> list:
    """Calendar items for one alternative. Events after the question's horizon are not run (they are listed as after the horizon)."""
    items = []
    for ev in pv["events"]:
        if ev["kind"] == "receipt" and not include_receipt:
            continue
        if horizon_end and ev["date"] > horizon_end:
            continue
        it = {"id": ev["id"], "kind": ev["kind"], "date": ev["date"], "amount": ev["amount"], "label": ev["label"], "status": "DISCLOSED" if ev.get("origin") == "SOURCE" else "ASSUMED", "financing": alt.get("id")}
        if ev["kind"] == "receipt":
            it["account"] = ev["account"]
        else:
            it["use"] = ev["use"]
        items.append(it)
    return items


def after_horizon(pv: dict, horizon_end: str | None) -> list:
    return [{"id": e["id"], "date": e["date"], "amount": e["amount"], "kind": e["kind"], "label": e["label"]} for e in pv["events"] if horizon_end and e["date"] > horizon_end]


def unmet_by_date(sim_rows: list) -> dict | None:
    """The first date with an unmet payment, with every payment due that day and the day's total shortfall. Which same-day payment
    is short depends on their order; the day's total does not."""
    first = next((r for r in sim_rows if r["kind"] == "payment" and "shortfall" in r), None)
    if first is None:
        return None
    day = [r for r in sim_rows if r["kind"] == "payment" and r["date"] == first["date"]]
    return {"date": first["date"], "due": s(sum((D(r["amount"]) for r in day), D(0))), "shortfall": s(sum((D(r.get("shortfall") or "0") for r in day), D(0))), "payments": [{"id": r["id"], "label": r.get("label"), "amount": r["amount"], "shortfall": r.get("shortfall")} for r in day]}


def _check_accounts(cal: dict, pv: dict):
    keys = {a["key"] for a in cal["accounts"]}
    for ev in pv["events"]:
        if ev["kind"] == "receipt" and ev["account"] not in keys:
            raise DeltaRefusal("FIN_ACCOUNT", f"receiving account {ev['account']!r} is not an account of this calendar; nothing was run")
    ccy = money_unit(pv["money_unit"])[0]
    if ccy != cal["currency"]:
        raise DeltaRefusal("FX_UNAVAILABLE", f"the alternative is in {ccy} and the calendar in {cal['currency']}; nothing is converted")
    if (pv["money_unit"].split(" ") + [""])[1] != (cal["unit"].split(" ") + [""])[1]:
        raise DeltaRefusal("FIN_UNIT", f"the alternative's unit {pv['money_unit']} differs from the calendar unit {cal['unit']}; nothing is rescaled silently")


@PC.by_calendar
def run(cal: dict, alts: list, *, op: str = ">=", threshold: str = "0", max_branches: int = G.MAX_BRANCHES) -> dict:
    """The calendar with the selected alternatives' events, through paycal/cashtrace, once per tested branch of their unknown
    prerequisites. A receipt whose prerequisites are FALSE in a branch, or whose date is unknown, is excluded from that branch
    and the reason is kept; a receipt dated after a failed payment is reported LATE and never cures it."""
    if len(alts) > MAX_ALTERNATIVES:
        raise DeltaRefusal("FIN_LIMIT", f"at most {MAX_ALTERNATIVES} alternatives in one run")
    PC.validate(cal)
    groups = {}
    pvs = []
    for a in alts:
        pv = preview(a); _check_accounts(cal, pv); pvs.append((a, pv))
        if pv["exclusive_group"]:
            groups.setdefault(pv["exclusive_group"], []).append(a.get("id"))
    clash = {g: ids for g, ids in groups.items() if len(ids) > 1}
    if clash:
        g, ids = next(iter(clash.items()))
        raise DeltaRefusal("FIN_EXCLUSIVE", f"{', '.join(map(str, ids))} would both retire the same principal ({g.split(':', 1)[1]}); choose one branch")
    blocked = [{"alternative": a.get("id"), "unsupported": pv["unsupported"]} for a, pv in pvs if pv["unsupported"]]
    # combined exploration of every unknown condition across the gated receipts
    atoms, named, gated = {}, {}, []
    for a, pv in pvs:
        if a.get("gate") is not None:
            pre = f"{a.get('id')}."
            for k, v in (a.get("conditions") or {}).items():
                atoms[pre + k] = v
            gated.append((a, _prefix(a["gate"], pre), {pre + k: _prefix(v, pre) for k, v in (a.get("named_gates") or {}).items()}))
            named.update(gated[-1][2])
    unknown = [k for k, v in atoms.items() if v.get("state") == "UNKNOWN" and any(k in G.validate(gx, atoms, named)["atoms"] for _a, gx, _n in gated)]
    if len(unknown) > G.MAX_UNKNOWN:
        raise DeltaRefusal("GATE_LIMIT", f"{len(unknown)} unknown conditions; at most {G.MAX_UNKNOWN}")
    hz = cal.get("horizon_end"); total = 2 ** len(unknown); combos = list(itertools.islice(itertools.product(("TRUE", "FALSE"), repeat=len(unknown)), max_branches))
    branches = []
    for combo in combos:
        asg = dict(zip(unknown, combo)); c = copy.deepcopy(cal); excl = []; incl = []
        for a, pv in pvs:
            gx = next((g for aa, g, _n in gated if aa is a), None)
            gv = "TRUE" if gx is None else G.evaluate(gx, atoms, named, asg)
            rec = next((e for e in pv["events"] if e["kind"] == "receipt"), None)
            if a["kind"] in ("DEBT", "EQUITY"):
                dk = "availability_date" if a["kind"] == "DEBT" else "settlement_date"
                if gv == "FALSE":
                    excl.append({"alternative": a.get("id"), "reason": "PREREQUISITE_FALSE", "amount": (rec or {}).get("amount")})
                elif gv == "UNKNOWN":
                    excl.append({"alternative": a.get("id"), "reason": "PREREQUISITE_UNKNOWN", "amount": (rec or {}).get("amount")})
                elif rec is None and term(a, dk)["value"] is None and isinstance(pv["outputs"].get("net_proceeds"), str):
                    excl.append({"alternative": a.get("id"), "reason": "AVAILABILITY_DATE_UNKNOWN", "amount": pv["outputs"]["net_proceeds"], "gate": gv})
                elif rec is None:
                    excl.append({"alternative": a.get("id"), "reason": "RECEIPT_TERMS_INCOMPLETE", "missing": [m["field"] for m in pv["missing"] if "cash_receipt" in m["blocks"]]})
                elif hz and rec["date"] > hz:
                    excl.append({"alternative": a.get("id"), "reason": "AFTER_HORIZON", "amount": rec["amount"], "date": rec["date"]})
                else:
                    incl.append({"alternative": a.get("id"), "date": rec["date"], "amount": rec["amount"], "id": rec["id"]})
            c["items"] += _items_for(a, pv, gv == "TRUE" and rec is not None, hz)
        r_ = PC.run(c, op=op, threshold=threshold); wst = r_["worst"]; ff = wst["first_failure"]
        late = [i for i in incl if ff and i["date"] > ff["date"]]
        branches.append({"assignment": asg, "status": r_["status"], "first_failure": ff, "first_unmet_date": unmet_by_date(r_["result"]["base"]["rows"]), "slack": wst["slack"], "end_total": wst["end_total"], "aggregate_end": wst["aggregate_end"], "included": incl, "excluded": excl, "late_receipts": late,
                         "calendar_digest": r_["calendar_digest"], "result_digest": r_["result"]["result_digest"], "by_order": {k: {"holds": v["holds"], "first_failure": v["first_failure"]} for k, v in r_["by_order"].items()}, "_run": r_, "_cal": c})
    sts = {b["status"] for b in branches}
    date_unknown = [x for b in branches for x in b["excluded"] if x["reason"] == "AVAILABILITY_DATE_UNKNOWN"]
    if blocked:
        status = "UNSUPPORTED_FEATURE"
    elif len(branches) < total:
        status = "INCOMPLETE"
    elif "DEPENDS_ON_SAME_DAY_ORDER" in sts:
        status = "DEPENDS_ON_SAME_DAY_ORDER"
    elif len(sts) > 1:
        status = "CONDITIONAL"
    elif date_unknown and sts == {"FAILS"}:
        status = "CONDITIONAL"                                          # a receipt with no known date: not shown to arrive in time, not shown to miss
    else:
        status = next(iter(sts))
    uses_unknown = bool(unknown) or bool(date_unknown) or any(x["reason"] == "PREREQUISITE_UNKNOWN" for b in branches for x in b["excluded"])
    funded = "NOT_SHOWN" if status != "HOLDS" else ("CONDITIONAL" if uses_unknown else ("HOLDS_UNDER_STATED_CONDITIONS" if gated else "HOLDS_ON_STATED_INPUTS"))
    first = branches[0] if len({(b["status"], (b["first_failure"] or {}).get("id")) for b in branches}) == 1 else None
    out = {"engine": ENGINE, "status": status, "funded_claim": funded, "unconditional_funded_claim_allowed": funded in ("HOLDS_ON_STATED_INPUTS", "HOLDS_UNDER_STATED_CONDITIONS") and not uses_unknown,
           "horizon_end": hz, "after_horizon": [x for a, pv in pvs for x in after_horizon(pv, hz)], "first_unmet_date": (first or {}).get("first_unmet_date"),
           "branches_tested": len(branches), "branches_total": total, "branch_limit": max_branches, "complete": len(branches) == total, "unknown_conditions": unknown,
           "branches": [{k: v for k, v in b.items() if not k.startswith("_")} for b in branches], "first_failure": (first or {}).get("first_failure"), "unsupported": blocked,
           "missing_evidence": sorted({u for u in unknown} | {f"{x['alternative']}: availability date" for x in date_unknown}), "probability_claim": False,
           "statement": "each branch is a tested assignment of the unknown prerequisites; none is more likely than another. A late receipt never pays an earlier payment."}
    out["result_digest"] = w.digest({"status": out["status"], "branches": [{k: b[k] for k in ("assignment", "status", "first_failure", "slack", "result_digest")} for b in out["branches"]]})
    out["_branches_full"] = branches
    return out


def _prefix(e, pre):
    if e is None or isinstance(e, str):
        return None if e is None else pre + e
    if "ref" in e:
        return {"ref": pre + e["ref"]}
    return {"op": e["op"], "args": [_prefix(a, pre) for a in e["args"]]}


def public(res: dict) -> dict:
    return {k: v for k, v in res.items() if not k.startswith("_")}


def cash_after(res_branch: dict, payment_ids: list) -> dict:
    """Eligible cash after each named payment (or its shortfall) in one branch's base run; Decimal strings."""
    rows = {r["id"]: r for r in res_branch["_run"]["result"]["base"]["rows"]}; out = {}
    for pid in payment_ids:
        r = rows.get(pid)
        if r is None:
            out[pid] = None; continue
        if "shortfall" in r:
            out[pid] = {"shortfall": r["shortfall"], "date": r["date"]}
        else:
            out[pid] = {"eligible_cash_after": s(sum((D(r["balances_after"][k]) for k in r["eligible_accounts"]), D(0))), "date": r["date"], "total_cash_after": r["total_cash_after"]}
    return out


# ---------------------------------------------------------------- comparison
BASIS_KEYS = ("currency", "unit", "horizon_end", "entity", "share_class", "opening_cash", "opening_shares", "question")


def basis_of(cal: dict, alt: dict | None, question: str) -> dict:
    ends = sorted({i.get("date") for i in cal["items"] if i.get("date")})
    b = {"currency": cal["currency"], "unit": cal["unit"], "horizon_end": cal.get("horizon_end") or (ends[-1] if ends else None), "entity": cal.get("entity"), "question": question,
         "opening_cash": s(sum((D(str(a["opening"])) for a in cal["accounts"]), D(0))), "opening_shares": cal.get("opening_shares"), "share_class": cal.get("share_class")}
    if alt is not None:
        ccy = money_unit(alt["money_unit"])[0]
        if ccy != b["currency"]:
            b["currency"] = ccy
        ex = term(alt, "existing_shares")["value"]
        if ex is not None and b["opening_shares"] is not None and s(_num(ex, "existing_shares")) != s(_num(b["opening_shares"], "opening_shares")):
            b["opening_shares"] = s(_num(ex, "existing_shares"))
        sc = term(alt, "share_class")["value"]
        if sc is not None:
            b["share_class"] = sc
        if alt.get("entity") and alt["entity"] != b["entity"]:
            b["entity"] = alt["entity"]
    return b


@PC.by_calendar
def compare(cal: dict, alts: list, *, question: str, basis: dict | None = None, op: str = ">=", threshold: str = "0") -> dict:
    """Baseline and up to four alternatives, each run separately on the same calendar. Differences are computed only when every
    column has the same basis; otherwise the columns are shown side by side with the mismatch named and no difference."""
    if len(alts) > MAX_ALTERNATIVES:
        raise DeltaRefusal("FIN_LIMIT", f"a comparison holds the baseline and at most {MAX_ALTERNATIVES} alternatives")
    ids = [a.get("id") for a in alts]
    if len(set(ids)) != len(ids):
        raise DeltaRefusal("FIN_INPUT", "each alternative appears once in a comparison")
    ref = dict(basis or basis_of(cal, None, question))
    base_pay = [i["id"] for i in cal["items"] if i["kind"] == "payment" and not i.get("recurrence")]
    cols = []
    for a in [None] + list(alts):
        b = basis_of(cal, a, question) if a else dict(ref)
        mism = [k for k in BASIS_KEYS if (b.get(k) if a else ref.get(k)) != ref.get(k)] if a else []
        try:
            res = run(cal, [a] if a else [], op=op, threshold=threshold); pv = preview(a) if a else None
        except DeltaRefusal as exc:
            cols.append({"id": a.get("id") if a else "BASELINE", "label": (a or {}).get("label") or "Baseline", "refused": {"code": exc.code, "reason": str(exc)}, "basis": b, "basis_mismatch": mism}); continue
        br = res["_branches_full"]; single = br[0] if len(br) == 1 else None
        col = {"id": a.get("id") if a else "BASELINE", "kind": a["kind"] if a else "BASELINE", "label": (a or {}).get("label") or "Baseline", "basis": b, "basis_mismatch": mism, "status": res["status"], "funded_claim": res["funded_claim"],
               "first_unmet": res["first_failure"], "first_unmet_date": res["first_unmet_date"], "after_horizon": res["after_horizon"], "branches": len(br), "min_headroom": single["slack"] if single else None, "final_arithmetic_balance": single["aggregate_end"] if single else None, "final_cash": single["end_total"] if single else None,
               "cash_after_payments": cash_after(single, base_pay) if single else None, "result_digest": res["result_digest"], "missing_evidence": res["missing_evidence"]}
        if pv:
            o = pv["outputs"]
            col["fees"] = o.get("fees"); col["net_proceeds"] = o.get("net_proceeds") if isinstance(o.get("net_proceeds"), str) else None
            col["future_obligations"] = [{"date": e["date"], "amount": e["amount"], "label": e["label"]} for e in pv["events"] if e["kind"] == "payment"]
            col["new_shares"] = o.get("new_shares") if isinstance(o.get("new_shares"), str) else None
            col["post_shares"] = o.get("post_shares") if isinstance(o.get("post_shares"), str) else None
            col["ownership"] = o.get("ownership") if isinstance(o.get("ownership"), dict) and "blocked_by" not in o["ownership"] else None
            col["blank_reasons"] = {k: (o.get(k) or {}).get("blocked_by") for k in ("new_shares", "post_shares", "ownership", "net_proceeds") if isinstance(o.get(k), dict) and o[k].get("blocked_by")}
            if a["kind"] == "DEBT":
                col["post_shares"] = col["post_shares"] or (ref.get("opening_shares") if ref.get("opening_shares") is not None else None)
                if ref.get("opening_shares") is not None:
                    col["ownership"] = ownership(Fraction(D(ref["opening_shares"])), Fraction(0))
            col["terms_by_origin"] = {"source": pv["source_terms"], "hypothetical": pv["assumed_terms"], "unknown": pv["unknown_terms"]}
            col["unsupported"] = pv["unsupported"]
        else:
            col["new_shares"] = "0"; col["post_shares"] = ref.get("opening_shares")
        cols.append(col)
    comparable = all(not c.get("basis_mismatch") and not c.get("refused") for c in cols)
    diffs = None
    if comparable:
        b0 = cols[0]; diffs = []
        for c in cols[1:]:
            d_ = {"id": c["id"]}
            for k in ("final_cash", "final_arithmetic_balance", "min_headroom"):
                d_[k] = s(D(c[k]) - D(b0[k])) if c.get(k) is not None and b0.get(k) is not None else None
            d_["new_shares"] = c.get("new_shares")
            diffs.append(d_)
    out = {"schema": COMPARISON_SCHEMA, "engine": ENGINE, "question": question, "basis": ref, "comparable": comparable, "columns": cols, "differences_vs_baseline": diffs,
           "no_difference_reason": None if comparable else [{"id": c["id"], "mismatch": c.get("basis_mismatch"), "refused": c.get("refused")} for c in cols if c.get("basis_mismatch") or c.get("refused")],
           "claims_not_made": ["no best option", "no discount rate", "no probability", "no share-price forecast", "no fairness assessment", "ownership ratios are not investment returns"]}
    out["result_digest"] = w.digest({k: out[k] for k in ("basis", "columns", "differences_vs_baseline")})
    return out


# ---------------------------------------------------------------- trace of one payment
@PC.by_calendar
def payment_trace(cal: dict, alts: list, payment_id: str | None = None, *, branch: int = 0) -> dict:
    """The decisive payment from the actual run: eligible accounts before it, the obligation, what was paid, the shortfall,
    balances excluded and why, prerequisite states, all under one input digest."""
    res = run(cal, alts); b = res["_branches_full"][branch]; r_ = b["_run"]; lg = r_["ledger"]; rows = r_["result"]["base"]["rows"]
    pid = payment_id or ((b["first_failure"] or {}).get("id"))
    if pid is None:
        return {"state": "NO_FAILED_PAYMENT", "input_digest": r_["calendar_digest"], "result_digest": r_["result"]["result_digest"], "status": b["status"]}
    i = next((n for n, x in enumerate(rows) if x["id"] == pid), None)
    if i is None:
        raise DeltaRefusal("FIN_TRACE", f"no payment {pid!r} in this run")
    row = rows[i]; before = rows[i - 1]["balances_after"] if i else {a["key"]: w.s(D(str(a["opening"]))) for a in lg["accounts"]}
    acc = {a["key"]: a for a in cal["accounts"]}; elig = row.get("eligible_accounts") or []
    excluded = []
    for k, bal in before.items():
        if k in elig:
            continue
        a = acc.get(k, {})
        excluded.append({"account": k, "label": a.get("label"), "entity": a.get("entity"), "balance": bal, "reason": "USE_NOT_ALLOWED", "allowed_uses": a.get("allowed_uses"), "restriction_basis": a.get("restriction_basis"), "ref": a.get("ref"),
                         "release_path": a.get("release_to") or [], "note": f"may pay {', '.join(a.get('allowed_uses') or [])} only; this payment's use is {row.get('use')}"})
    later = [x for x in rows[i + 1:] if x["kind"] == "receipt"] + [x for x in rows[i + 1:] if x["kind"] == "transfer" and any(m["account"] in elig and D(m["delta"]) > 0 for m in x["movements"])]
    out = {"state": "TRACED", "payment": {"id": pid, "date": row["date"], "label": row.get("label"), "use": row.get("use"), "obligation": row["amount"], "paid": row.get("paid"), "shortfall": row.get("shortfall")},
           "eligible_before": [{"account": k, "label": acc.get(k, {}).get("label"), "entity": acc.get(k, {}).get("entity"), "balance": before.get(k)} for k in elig],
           "eligible_total_before": s(sum((D(before[k]) for k in elig if k in before), D(0))), "aggregate_before": s(sum((D(v) for v in before.values()), D(0))), "excluded": excluded,
           "after_this_payment": [{"id": x["id"], "date": x["date"], "kind": x["kind"], "amount": x["amount"], "why_not_used": "dated after this payment; a later amount does not pay an earlier obligation"} for x in later],
           "branch": {"assignment": b["assignment"], "excluded_receipts": b["excluded"], "included_receipts": b["included"], "late_receipts": b["late_receipts"]}, "status": b["status"], "same_day_orders": b["by_order"],
           "input_digest": r_["calendar_digest"], "result_digest": r_["result"]["result_digest"], "engine": "paycal.run → cashtrace._simulate (PAYMENTS_FIRST base run)",
           "statement": "a shortfall is an unmet payment under the stated inputs, not a funded negative balance"}
    return out


# ---------------------------------------------------------------- bounded recovery over listed options
def funding_key(alt: dict) -> tuple:
    pv = preview(alt); rec = next((e for e in pv["events"] if e["kind"] == "receipt"), None)
    return (alt["kind"], term(alt, "facility")["value"] or term(alt, "instrument")["value"] or "", rec["amount"] if rec else None, rec["date"] if rec else None, pv["outputs"].get("new_shares") if isinstance(pv["outputs"].get("new_shares"), str) else None)


def feasibility(combo: list) -> dict | None:
    """Why a selection of options cannot happen together: one exclusive branch per instrument, one facility's remaining capacity, one share authorization."""
    groups, fac, shares = {}, {}, []
    for a in combo:
        pv = preview(a)
        if pv["exclusive_group"]:
            groups.setdefault(pv["exclusive_group"], []).append(a.get("id"))
        f = term(a, "facility")["value"]
        if f:
            cap = term(a, "facility_capacity")["value"]
            fac.setdefault(f, {"cap": set(), "draws": []}); fac[f]["draws"].append((a.get("id"), _val(a, "amount"))); fac[f]["cap"].add(None if cap is None else s(_num(cap, "facility_capacity")))
        auth = term(a, "authorized_shares_available")["value"]
        if auth is not None and isinstance(pv["outputs"].get("new_shares"), str):
            shares.append((a.get("id"), D(pv["outputs"]["new_shares"]), _num(auth, "authorized_shares_available")))
    for g, ids in groups.items():
        if len(ids) > 1:
            return {"reason": "EXCLUSIVE_BRANCHES", "detail": f"{', '.join(ids)} would retire the same principal ({g.split(':', 1)[1]})"}
    for f, v in fac.items():
        caps = v["cap"] - {None}
        if None in v["cap"] or len(caps) != 1:
            if len(v["draws"]) > 1:
                return {"reason": "CAPACITY_NOT_STATED", "detail": f"facility {f}: remaining capacity is not stated consistently, so several draws cannot be shown to fit"}
            continue
        cap = D(next(iter(caps))); tot = sum((x[1] for x in v["draws"]), D(0))
        if tot > cap:
            return {"reason": "SHARED_CAPACITY_EXCEEDED", "detail": f"facility {f}: draws {' + '.join(s(x[1]) for x in v['draws'])} = {s(tot)} exceed its remaining capacity {s(cap)}"}
    if shares:
        need = sum((x[1] for x in shares), D(0)); avail = min(x[2] for x in shares)
        if need > avail:
            return {"reason": "SHARE_AUTHORIZATION_EXCEEDED", "detail": f"new shares {s(need)} exceed the stated authorization {s(avail)}"}
    return None


@PC.by_calendar
def recovery(cal: dict, options: list, *, target: str | None = None, op: str = ">=", threshold: str = "0", max_evals: int = MAX_SET_EVALS) -> dict:
    """The smallest selections among the listed options that meet the target payment (or the whole horizon), via the existing
    finite search (workplan.minimal_sets). Infeasible combinations are kept as rows with their reason and never count as working;
    conditional options and duplicate labels for one funding are excluded from the universe with the reason."""
    from v9.delta import workplan as WP
    if len(options) > MAX_OPTIONS:
        raise DeltaRefusal("FIN_LIMIT", f"at most {MAX_OPTIONS} listed options")
    universe, excl, seen = [], [], {}
    for a in options:
        validate(a)
        if a.get("gate") is not None and G.explore(a["gate"], a.get("conditions") or {}, a.get("named_gates") or {})["value"] != "TRUE":
            excl.append({"id": a.get("id"), "reason": "CONDITIONAL_OPTION_NOT_SEARCHED", "detail": "its prerequisites are not all TRUE; it is analysed in the prerequisite view instead"}); continue
        pv = preview(a)
        if pv["unsupported"] or not pv["events"] and not pv["share_events"]:
            excl.append({"id": a.get("id"), "reason": "INCOMPLETE_OR_UNSUPPORTED", "missing": pv["unknown_terms"], "unsupported": [u["feature"] for u in pv["unsupported"]]}); continue
        fk = funding_key(a)
        if fk in seen:
            excl.append({"id": a.get("id"), "reason": "SAME_FUNDING_AS", "same_as": seen[fk], "detail": "two labels for the same funding are one remedy"}); continue
        seen[fk] = a.get("id"); universe.append(a)
    for a in universe:
        _check_accounts(cal, preview(a))
    by = {a.get("id"): a for a in universe}
    opts = [{"id": a.get("id"), "changes": []} for a in universe]

    def apply(c, combo):
        c2 = copy.deepcopy(c)
        for o in combo:
            a = by[o["id"]]; c2["items"] += _items_for(a, preview(a), True, c.get("horizon_end"))
        return c2

    def feasible(combo):
        return feasibility([by[o["id"]] for o in combo])
    res = WP.minimal_sets(cal, opts, op=op, threshold=threshold, max_evals=max_evals, apply=apply, feasible=feasible, target=target)
    res["universe"] = [a.get("id") for a in universe]; res["excluded"] = excl; res["target"] = target or "WHOLE_HORIZON"
    res["claim_text"] = "smallest among the tested combinations of the listed options" + ("" if res["complete"] else " (search stopped at its cap: a smaller untested set is not excluded)")
    res["probability_claim"] = False
    return res


# ---------------------------------------------------------------- drafts, versions, staleness, witnesses
def save(desk, alt: dict, *, parent: dict | None = None, project: str | None = None, name: str = "") -> dict:
    """A new draft (or a new revision of `parent`). Source facts, approvals and workbooks are not touched."""
    validate(alt); body = copy.deepcopy(alt); body["project"] = project or body.get("project")
    body["preview_digest"] = preview(alt)["preview_digest"]
    return R.ResearchStore(desk.root).save("FINANCING", body, parent=parent, name=name or alt.get("label") or alt["kind"])


def _alt_body(r):
    b = copy.deepcopy(r["body"]); b["id"] = r["id"]
    for k in ("project", "preview_digest"):
        b.pop(k, None)
    return b


def save_comparison(desk, cal_rec: dict, alt_recs: list, *, question: str, name: str = "", project: str | None = None, basis: dict | None = None) -> dict:
    cal = {k: v for k, v in cal_rec["body"].items() if k not in ("project", "derived_from")}; alts = [_alt_body(r) for r in alt_recs]
    res = compare(cal, alts, question=question, basis=basis)
    body = {"schema": COMPARISON_SCHEMA, "project": project, "question": question, "calendar": {"id": cal_rec["id"], "rev": cal_rec["revision"], "digest": PC.digest(cal)},
            "alternatives": [{"id": r["id"], "rev": r["revision"], "digest": w.digest(_alt_body(r))} for r in alt_recs], "basis": basis, "result": res}
    return R.ResearchStore(desk.root).save("FIN_COMPARISON", body, name=name or "Financing comparison")


def comparison_state(desk, cmp_rec: dict) -> dict:
    """CURRENT only when the pinned calendar and every pinned alternative are still their latest revisions with the same content. A stale comparison is never rewritten."""
    st = R.ResearchStore(desk.root); b = cmp_rec["body"]; stale = []
    latest = st.history(b["calendar"]["id"])[-1]
    if latest["revision"] != b["calendar"]["rev"]:
        stale.append({"what": "calendar", "id": b["calendar"]["id"], "pinned": b["calendar"]["rev"], "latest": latest["revision"]})
    for a in b["alternatives"]:
        la = st.history(a["id"])[-1]
        if la["revision"] != a["rev"]:
            stale.append({"what": "alternative", "id": a["id"], "pinned": a["rev"], "latest": la["revision"]})
    return {"state": "STALE" if stale else "CURRENT", "stale": stale}


def replay_comparison(desk, cmp_rec: dict) -> dict:
    st = R.ResearchStore(desk.root); b = cmp_rec["body"]; cal_rec = st.get(b["calendar"]["id"], b["calendar"]["rev"])
    cal = {k: v for k, v in cal_rec["body"].items() if k not in ("project", "derived_from")}
    alts = [_alt_body(st.get(a["id"], a["rev"])) for a in b["alternatives"]]
    again = compare(cal, alts, question=b["question"], basis=b.get("basis"))
    return {"status": "REPRODUCED" if again["result_digest"] == b["result"]["result_digest"] else "NOT_REPRODUCED", "result_digest": again["result_digest"], "saved_digest": b["result"]["result_digest"]}


def save_witness(desk, cal_rec: dict, alt_recs: list, recovery_result: dict, selected: list, *, project: str | None = None, name: str = "") -> dict:
    """A tested working set as an ordinary draft calendar with its provenance, plus a witness record. Its own run must reproduce the tested status; the baseline calendar is untouched."""
    st = R.ResearchStore(desk.root); cal = {k: v for k, v in cal_rec["body"].items() if k not in ("project", "derived_from")}
    by = {r["id"]: r for r in alt_recs}; row = next((r for r in recovery_result["rows"] if sorted(r["set"]) == sorted(selected)), None)
    if row is None or row["status"] == "INFEASIBLE":
        raise DeltaRefusal("FIN_WITNESS", "that set was not tested as a feasible selection; nothing was saved")
    c2 = copy.deepcopy(cal)
    for sid in selected:
        a = _alt_body(by[sid]); c2["items"] += _items_for(a, preview(a), True, cal.get("horizon_end"))
    again = PC.run(c2)
    if again["status"] != row["status"]:
        raise DeltaRefusal("FIN_WITNESS", "the selection did not reproduce its tested status; nothing was saved")
    c2["label"] = f"{cal.get('label')} + {', '.join(selected)}"
    new_cal = PC.save(desk, c2, derived_from={"recovery_witness": True, "from_calendar": {"id": cal_rec["id"], "rev": cal_rec["revision"]}, "alternatives": [{"id": sid, "rev": by[sid]["revision"]} for sid in selected]}, name=name or c2["label"], project=project)
    body = {"schema": WITNESS_SCHEMA, "project": project, "calendar": {"id": cal_rec["id"], "rev": cal_rec["revision"]}, "alternatives": [{"id": sid, "rev": by[sid]["revision"]} for sid in selected], "target": recovery_result.get("target"),
            "tested_row": row, "witness_calendar": {"id": new_cal["id"], "rev": new_cal["revision"]}, "result_digest": again["result"]["result_digest"], "calendar_digest": again["calendar_digest"]}
    return st.save("WITNESS", body, name=name or f"Witness: {', '.join(selected)}")


def replay_witness(desk, wt: dict) -> dict:
    st = R.ResearchStore(desk.root); b = wt["body"]; cal_rec = st.get(b["calendar"]["id"], b["calendar"]["rev"]); cal = {k: v for k, v in cal_rec["body"].items() if k not in ("project", "derived_from")}
    for a in b["alternatives"]:
        ab = _alt_body(st.get(a["id"], a["rev"])); cal["items"] += _items_for(ab, preview(ab), True, cal.get("horizon_end"))
    again = PC.run(cal)
    return {"status": "REPRODUCED" if again["result"]["result_digest"] == b["result_digest"] else "NOT_REPRODUCED", "result_digest": again["result"]["result_digest"], "baseline": b["calendar"]}


# ---------------------------------------------------------------- R1 import preview, R2 derivation, R3 dependency map, R4 journal comparison
IMPORT_COLUMNS = ("instrument_id", "kind", "label", "money_unit", "share_unit", "term", "value", "origin", "ref")
FORMULA = ("=", "+", "-", "@", "\t", "\r")
MAX_IMPORT_ROWS = 200


def import_preview(text: str, fmt: str) -> dict:
    """A bounded local JSON or CSV template for the four kinds. Every interpreted field is shown; unknown columns, duplicate
    instrument ids, formula-like text, authority-bearing fields and implicit currencies are refused with the offending fields.
    Produces draft alternatives only; nothing is executed or saved here."""
    import csv
    import io
    import json
    problems = []; alts = {}
    if len(text or "") > 200_000:
        raise DeltaRefusal("IMPORT_LIMIT", "template above 200,000 characters; nothing was read")
    if fmt == "json":
        try:
            data = json.loads(text)
        except ValueError as exc:
            return {"state": "REFUSED", "problems": [{"field": "$", "reason": f"not valid JSON ({exc.msg})"}], "alternatives": []}
        if not isinstance(data, dict) or not isinstance(data.get("alternatives"), list):
            return {"state": "REFUSED", "problems": [{"field": "$", "reason": "expected {\"alternatives\": [...]}"}], "alternatives": []}
        extra = sorted(set(data) - {"alternatives", "note"})
        if extra:
            problems.append({"field": f"$.{extra[0]}", "reason": f"unknown top-level fields {extra}"})
        bad = R.authority_fields(data)
        problems += [{"field": b, "reason": "authority-bearing field; a template cannot carry approval or confirmation"} for b in bad]
        rows = []
        for i, a in enumerate(data["alternatives"][:MAX_IMPORT_ROWS]):
            if not isinstance(a, dict):
                problems.append({"field": f"alternatives[{i}]", "reason": "not an object"}); continue
            ex = sorted(set(a) - {"instrument_id", "kind", "label", "money_unit", "share_unit", "terms"})
            if ex:
                problems.append({"field": f"alternatives[{i}].{ex[0]}", "reason": f"unknown fields {ex}"})
            for k, t in (a.get("terms") or {}).items():
                t = t if isinstance(t, dict) else {"value": t}
                rows.append({"instrument_id": a.get("instrument_id"), "kind": a.get("kind"), "label": a.get("label"), "money_unit": a.get("money_unit"), "share_unit": a.get("share_unit"), "term": k, "value": t.get("value"), "origin": t.get("origin"), "ref": t.get("ref"), "_at": f"alternatives[{i}].terms.{k}"})
            if not a.get("terms"):
                rows.append({"instrument_id": a.get("instrument_id"), "kind": a.get("kind"), "label": a.get("label"), "money_unit": a.get("money_unit"), "share_unit": a.get("share_unit"), "term": None, "_at": f"alternatives[{i}]"})
    elif fmt == "csv":
        rd = _ISO.csv_dicts(text); cols = rd.fieldnames or []
        ex = [c for c in cols if c not in IMPORT_COLUMNS]
        if ex:
            return {"state": "REFUSED", "problems": [{"field": c, "reason": "unknown column"} for c in ex], "alternatives": []}
        rows = []
        for n, r in enumerate(rd):
            if n >= MAX_IMPORT_ROWS:
                problems.append({"field": f"row {n + 2}", "reason": f"more than {MAX_IMPORT_ROWS} rows"}); break
            rows.append(dict(r, _at=f"row {n + 2}"))
    else:
        raise DeltaRefusal("IMPORT_FORMAT", "format must be json or csv")
    for r in rows:
        for k in ("instrument_id", "kind", "label", "money_unit", "term", "value", "origin", "ref", "share_unit"):
            v = r.get(k)
            if isinstance(v, str) and v.startswith(FORMULA):
                problems.append({"field": f"{r['_at']}.{k}", "reason": "formula-like text is not evaluated; write the plain value"})
        if not r.get("instrument_id"):
            problems.append({"field": f"{r['_at']}.instrument_id", "reason": "missing instrument id"}); continue
        a = alts.get(r["instrument_id"])
        if a is None:
            mu = r.get("money_unit")
            if not mu or not re.fullmatch(r"(CAD|USD|EUR|GBP)(\s+(thousands|millions))?", str(mu).strip()):
                problems.append({"field": f"{r['_at']}.money_unit", "reason": "currency must be stated explicitly (e.g. 'USD millions'); it is never inferred"})
            a = alts[r["instrument_id"]] = {"schema": SCHEMA, "id": r["instrument_id"], "kind": r.get("kind"), "label": r.get("label") or r["instrument_id"], "money_unit": (mu or "").strip(), "share_unit": (r.get("share_unit") or "millions of shares").strip(), "terms": {}, "_first": r["_at"]}
        else:
            if fmt == "json" and r.get("term") is None:
                continue
            if (r.get("kind"), r.get("money_unit")) != (a["kind"], a["money_unit"]) and fmt == "csv":
                problems.append({"field": f"{r['_at']}.kind", "reason": f"instrument id {r['instrument_id']} is used for two different instruments (first at {a['_first']})"})
        if r.get("term"):
            if r["term"] in a["terms"]:
                problems.append({"field": f"{r['_at']}.term", "reason": f"duplicate term {r['term']} for {r['instrument_id']}"}); continue
            o = r.get("origin") or ("UNKNOWN" if r.get("value") in (None, "") else "ASSUMPTION")
            a["terms"][r["term"]] = {"value": r.get("value") if r.get("value") not in ("",) else None, "origin": o} | ({"ref": r["ref"]} if r.get("ref") else {})
    if fmt == "json":
        ids = [a.get("instrument_id") for a in data["alternatives"] if isinstance(a, dict)]
        dup = sorted({i for i in ids if ids.count(i) > 1 and i})
        problems += [{"field": f"instrument_id {d}", "reason": "duplicate instrument id"} for d in dup]
    previews = []
    for a in alts.values():
        a.pop("_first", None)
        if a.get("kind") not in KINDS:
            problems.append({"field": f"{a['id']}.kind", "reason": f"kind must be one of {', '.join(KINDS)}"}); continue
        try:
            pv = preview(a); previews.append({"id": a["id"], "interpreted": pv["terms"], "missing": pv["missing"], "unsupported": pv["unsupported"], "outputs": pv["outputs"]})
        except DeltaRefusal as exc:
            problems.append({"field": a["id"], "reason": str(exc)})
    st = "REFUSED" if problems else "READY_TO_SAVE_AS_DRAFT"
    return {"state": st, "problems": problems, "alternatives": [] if problems else list(alts.values()), "previews": previews, "note": "an import creates draft terms only; nothing is executed, fetched or approved"}


def derivation(alt: dict) -> dict:
    """R2: original precision, exact internal values and the display rule for fees, shares and ownership. Display never feeds a decision."""
    pv = preview(alt); o = pv["outputs"]; ccy, ms = money_unit(alt["money_unit"]); ss = share_unit(alt.get("share_unit", "millions of shares")); rows = []
    for k in ("gross", "fees", "net_proceeds"):
        if isinstance(o.get(k), str):
            rows.append({"what": k, "stated_or_computed": o[k], "unit": alt["money_unit"], "in_single_currency_units": s(D(o[k]) * ms), "exact": True})
    if isinstance(o.get("new_shares"), str):
        sd = o.get("share_derivation") or {}
        rows.append({"what": "new_shares", "formula": "amount × money scale ÷ price per share ÷ share scale", "money_scale": ms, "share_scale": ss, "single_shares": sd.get("single_shares"), "in_share_unit": o["new_shares"], "fraction_of_share": sd.get("fraction_of_share"), "exact": True})
    if isinstance(o.get("ownership"), dict) and "retained_exact" in o["ownership"]:
        ow = o["ownership"]; rows.append({"what": "ownership", "retained_exact": ow["retained_exact"], "retained_reduced": ow["retained_reduced"], "retained_display": ow["retained_percent_display"] + " %", "new_exact": ow["new_exact"], "new_display": ow["new_percent_display"] + " %", "display_rule": ow["display_rule"]})
    return {"rows": rows, "rule": "decisions compare exact Decimal/rational values; rounded display strings never decide a result", "currency": ccy}


def dependency_map(desk, project: str | None = None) -> dict:
    """R3: edges only from stored records: term → gate → receipt → payment → shares → comparison → brief/witness. No edge is inferred from a shared ticker or label."""
    st = R.ResearchStore(desk.root); nodes, edges = {}, []
    alts = [r for r in st.current("FINANCING") if project is None or r["body"].get("project") == project]
    for r in alts:
        aid = f"{r['id']}@{r['revision']}"; nodes[aid] = {"kind": "FINANCING", "label": r["name"], "record": r["id"], "rev": r["revision"]}
        b = _alt_body(r); pv = preview(b)
        for t in pv["terms"]:
            tid = f"{aid}#term:{t['field']}"; nodes[tid] = {"kind": "TERM", "label": f"{t['field']} = {t['value']}", "origin": t["origin"]}; edges.append({"from": tid, "to": aid, "why": "term of this alternative (stored in its draft)"})
        if b.get("gate") is not None:
            gid = f"{aid}#gate"; nodes[gid] = {"kind": "GATE", "label": G.text(b["gate"])}; edges.append({"from": gid, "to": f"{aid}#receipt", "why": "the receipt is included only when this prerequisite is TRUE"})
        for e in pv["events"]:
            nid = f"{aid}#{e['kind']}" if e["kind"] == "receipt" else f"{aid}#{e['id']}"
            nodes[nid] = {"kind": e["kind"].upper(), "label": f"{e['label']} {e['amount']} on {e['date']}"}; edges.append({"from": aid, "to": nid, "why": "event expanded from these terms (financing.preview)"})
        if pv["share_events"]:
            sid = f"{aid}#shares"; nodes[sid] = {"kind": "SHARES", "label": f"new shares {pv['share_events'][0]['new_shares']}"}; edges.append({"from": aid, "to": sid, "why": "share event computed from these terms"})
    for c in st.current("FIN_COMPARISON"):
        if project is not None and c["body"].get("project") != project:
            continue
        cid = f"{c['id']}@{c['revision']}"; nodes[cid] = {"kind": "FIN_COMPARISON", "label": c["name"], "state": comparison_state(desk, c)["state"]}
        for a in c["body"]["alternatives"]:
            src = f"{a['id']}@{a['rev']}"
            if src not in nodes:
                nodes[src] = {"kind": "FINANCING", "label": f"{a['id']} v{a['rev']} (older revision)", "record": a["id"], "rev": a["rev"]}
            edges.append({"from": src, "to": cid, "why": "this comparison pins this alternative revision"})
        edges.append({"from": f"{c['body']['calendar']['id']}@{c['body']['calendar']['rev']}", "to": cid, "why": "this comparison pins this calendar revision"})
        nodes.setdefault(f"{c['body']['calendar']['id']}@{c['body']['calendar']['rev']}", {"kind": "SCHEDULE", "label": c["body"]["calendar"]["id"]})
    for b in st.current("CONTEXT_BINDING"):
        if project is not None and b["body"].get("project") != project:
            continue
        bid = f"{b['id']}@{b['revision']}"; fl = b["body"]["fields"]
        open_ = sorted(k for k, v in fl.items() if v.get("state") in ("CONFLICT", "NOT_STATED", "ALTERNATIVES_NOT_CHOSEN"))
        nodes[bid] = {"kind": "CONTEXT_BINDING", "label": f"{b['name']} — conflicts: {', '.join(k for k in open_ if fl[k].get('state') == 'CONFLICT') or 'none'}; not stated: {len([k for k in open_ if fl[k].get('state') != 'CONFLICT'])}", "conflicts": [k for k in open_ if fl[k].get("state") == "CONFLICT"], "not_stated": [k for k in open_ if fl[k].get("state") != "CONFLICT"]}
        for nid, n in list(nodes.items()):
            if n.get("kind") == "TERM":
                a_id = nid.split("#term:")[0]; fld = nid.split("#term:")[1]; rec = st.get(a_id.split("@")[0], int(a_id.split("@")[1])); ref = F_term_ref(rec, fld)
                if ref and b["id"] in str(ref):
                    edges.append({"from": bid, "to": nid, "why": "this source term cites this context binding as its reference"})
    for sp in st.current("SUPPORT_PACKET"):
        if project is not None and sp["body"].get("project") != project:
            continue
        sid = f"{sp['id']}@{sp['revision']}"; sub = sp["body"]["subject"]; nodes[sid] = {"kind": "SUPPORT_PACKET", "label": sp["name"]}
        src = f"{sub['binding']}@{sub['revision']}" if sub.get("kind") == "CONTEXT_BINDING" else f"{sub.get('alternative')}@{sub.get('revision')}"
        edges.append({"from": src, "to": sid, "why": "this support packet was prepared for this record"})
    for wt in st.current("WITNESS"):
        if project is not None and wt["body"].get("project") != project:
            continue
        wid = f"{wt['id']}@{wt['revision']}"; nodes[wid] = {"kind": "WITNESS", "label": wt["name"]}
        for a in wt["body"]["alternatives"]:
            edges.append({"from": f"{a['id']}@{a['rev']}", "to": wid, "why": "this witness selects this alternative revision"})
    for b in st.current("NOTE"):
        if b["body"].get("schema") == "yuclaw.financing-brief-ref/1" and (project is None or b["body"].get("project") == project):
            bid = f"{b['id']}@{b['revision']}"; nodes[bid] = {"kind": "BRIEF", "label": b["name"]}
            edges.append({"from": f"{b['body']['comparison']['id']}@{b['body']['comparison']['rev']}", "to": bid, "why": "this brief was composed from this comparison"})
    return {"nodes": nodes, "edges": [e for e in edges if e["from"] in nodes and e["to"] in nodes], "rule": "every edge is a stored dependency; nothing is linked because two records share a ticker or a label"}


def F_term_ref(rec: dict, field: str):
    t = (rec["body"].get("terms") or {}).get(field)
    return t.get("ref") if isinstance(t, dict) else None


def journal_diff(a: dict, b: dict) -> dict:
    """R4: substance of a changed alternative between two revisions: term values, effective dates, cash effect, share effect, source context."""
    pa, pb = preview(a), preview(b); ta = {t["field"]: t for t in pa["terms"]}; tb = {t["field"]: t for t in pb["terms"]}; rows = []
    for k in sorted(set(ta) | set(tb)):
        x, y = ta.get(k), tb.get(k)
        if x == y:
            continue
        kinds = []
        if (x or {}).get("value") != (y or {}).get("value"):
            kinds.append("EFFECTIVE_DATE" if (_unit_of(k, a) == "date") else "AMOUNT_OR_TERM")
        if (x or {}).get("origin") != (y or {}).get("origin") or (x or {}).get("ref") != (y or {}).get("ref"):
            kinds.append("SOURCE_CONTEXT")
        rows.append({"term": k, "old": x, "new": y, "kinds": kinds})
    cash = [e for e in pa["events"]] != [e for e in pb["events"]]
    shares = pa["outputs"].get("new_shares") != pb["outputs"].get("new_shares") or pa["outputs"].get("post_shares") != pb["outputs"].get("post_shares")
    kinds = sorted({k for r in rows for k in r["kinds"]})
    desc = "source-only revision: values, dates, cash and shares unchanged" if kinds == ["SOURCE_CONTEXT"] and not cash and not shares else ("no substantive change" if not rows else "financial revision: " + ", ".join(x for x, f in (("cash events", cash), ("share effect", shares), ("terms", any("AMOUNT_OR_TERM" in r["kinds"] for r in rows)), ("dates", any("EFFECTIVE_DATE" in r["kinds"] for r in rows))) if f))
    return {"rows": rows, "cash_effect_changed": cash, "share_effect_changed": shares, "kinds": kinds, "description": desc}


# ---------------------------------------------------------------- fictional fixtures (the order's F1–F5), labelled
FIXTURE_LABEL = "FICTIONAL FIXTURE (R03-14): no real company, account or instrument"


def _t(v, origin="ASSUMPTION", ref=None):
    return {"value": v, "origin": origin} | ({"ref": ref} if ref else {})


def fixture_calendar(name: str) -> dict:
    acc = lambda key, opening, uses, basis="IMPLEMENTATION_LIMIT", **kw: {"key": key, "label": kw.pop("label", key), "opening": opening, "allowed_uses": uses, "restriction_basis": basis} | kw
    base = {"schema": PC.SCHEMA, "fictional": True, "currency": "USD", "unit": "USD millions", "label": f"{FIXTURE_LABEL} — {name}", "items": []}
    if name == "F1":
        return base | {"entity": "Parent A (consolidated group)", "accounts": [acc("parent", "10", ["parent_debt"], label="Parent A operating account", entity="Parent A"), acc("sub_restricted", "60", ["sub_project"], "CONTRACT", label="Subsidiary B restricted account", entity="Subsidiary B", ref="FICTIONAL project agreement: subsidiary cash pays project costs only", release_to=["parent"])],
                       "items": [{"id": "P1", "kind": "payment", "date": "2027-01-15", "amount": "40", "use": "parent_debt", "label": "Parent note payment", "status": "ASSUMED"}]}
    if name == "F2":
        return base | {"entity": "ZZ Example Co", "opening_shares": "100", "share_class": "common", "accounts": [acc("ops", "20", ["debt", "operations"], label="Usable cash")],
                       "items": [{"id": "P1", "kind": "payment", "date": "2027-03-31", "amount": "50", "use": "debt", "label": "First payment", "status": "ASSUMED"}], "horizon_end": "2028-03-31"}
    if name == "F3":
        return base | {"entity": "ZZ Example Co", "opening_shares": "100", "share_class": "common", "accounts": [acc("ops", "25", ["debt", "operations"], label="Usable cash")], "items": [], "horizon_end": "2027-06-30"}
    if name == "F4":
        return base | {"entity": "ZZ Example Co", "accounts": [acc("ops", "10", ["debt", "operations"], label="Eligible cash")],
                       "items": [{"id": "P1", "kind": "payment", "date": "2026-12-15", "amount": "40", "use": "debt", "label": "Payment due 15 December", "status": "ASSUMED"}], "horizon_end": "2026-12-31"}
    if name == "F5":
        return base | {"entity": "ZZ Example Co", "opening_shares": "100", "share_class": "common", "accounts": [acc("ops", "10", ["debt", "operations"], label="Usable cash")],
                       "items": [{"id": "P1", "kind": "payment", "date": "2027-02-15", "amount": "50", "use": "debt", "label": "Payment due 15 February", "status": "ASSUMED"}], "horizon_end": "2027-03-31"}
    raise DeltaRefusal("FIN_INPUT", f"unknown fixture {name!r}")


def fixture_alternative(name: str) -> dict:
    a = {"schema": SCHEMA, "fictional": True, "money_unit": "USD millions", "share_unit": "millions of shares", "price_unit": "USD per share"}
    if name == "F2-EQ":
        return a | {"id": "EQ-1", "kind": "EQUITY", "label": "Equity issue (hypothetical)", "terms": {"gross_proceeds": _t("40"), "fees": _t("2"), "issue_price": _t("2"), "existing_shares": _t("100"), "settlement_date": _t("2027-03-01"), "receiving_account": _t("ops"), "share_class": _t("common")}}
    if name == "F2-DB":
        return a | {"id": "DB-1", "kind": "DEBT", "label": "Debt draw (hypothetical)", "terms": {"amount": _t("40"), "fees": _t("2"), "availability_date": _t("2027-03-01"), "borrower": _t("ZZ Example Co"), "receiving_account": _t("ops"), "maturity": _t("2028-03-01"), "coupon_basis": _t("STATED_CASH_EVENTS"), "cash_interest_events": _t([{"date": "2028-03-01", "amount": "4"}]), "paying_use": _t("debt")}}
    if name == "F3-RD":
        return a | {"id": "RD-1", "kind": "REDEMPTION", "label": "Cash redemption of the convertible", "terms": {"instrument": _t("CV-1"), "original_principal": _t("30"), "redemption_basis": _t("PRINCIPAL"), "cash_interest_due": _t("2"), "date": _t("2027-06-30"), "paying_use": _t("debt")}}
    if name == "F3-CV":
        return a | {"id": "CV-1-CONV", "kind": "CONVERSION", "label": "Conversion of the convertible into shares", "terms": {"instrument": _t("CV-1"), "original_principal": _t("30"), "conversion_price": _t("3"), "existing_shares": _t("100"), "cash_interest_due": _t("2"), "interest_date": _t("2027-06-30"), "date": _t("2027-06-30"), "paying_use": _t("debt"), "share_class": _t("common")}}
    if name.startswith("F4-"):
        v = name[3:]; dt = {"timely": "2026-12-14", "late": "2026-12-16", "unknown": None}[v]
        conds = {"permit": {"state": "TRUE", "basis": "ASSUMPTION", "label": "permit granted"}, "draw_acceptance": {"state": "TRUE", "basis": "ASSUMPTION", "label": "draw request accepted"}}
        if v == "unknown":
            conds["permit"] = {"state": "UNKNOWN", "basis": "NOT_STATED", "label": "permit granted"}
        return a | {"id": f"FR-{v}", "kind": "DEBT", "label": f"Conditional receipt ({v})", "gate": {"op": "AND", "args": ["permit", "draw_acceptance"]}, "conditions": conds,
                    "terms": {"amount": _t("35"), "fees": _t("0"), "availability_date": _t(dt), "borrower": _t("ZZ Example Co"), "receiving_account": _t("ops"), "maturity": _t("2027-12-15"), "coupon_basis": _t("STATED_CASH_EVENTS"), "cash_interest_events": _t([]), "paying_use": _t("debt")}}
    if name.startswith("F5-"):
        v = name[3:]
        if v in ("draw25a", "draw25b", "draw30"):
            amt = {"draw25a": "25", "draw25b": "25", "draw30": "30"}[v]
            return a | {"id": f"FAC-{v}", "kind": "DEBT", "label": f"Draw {amt} on facility F", "terms": {"amount": _t(amt), "fees": _t("0"), "availability_date": _t("2027-02-01" if v != "draw25b" else "2027-02-02"), "borrower": _t("ZZ Example Co"), "receiving_account": _t("ops"), "maturity": _t("2029-02-01"), "coupon_basis": _t("STATED_CASH_EVENTS"), "cash_interest_events": _t([]), "facility": _t("F"), "facility_capacity": _t("30"), "paying_use": _t("debt")}}
        if v == "equity10":
            return a | {"id": "EQ-10", "kind": "EQUITY", "label": "Distinct equity receipt 10", "terms": {"gross_proceeds": _t("10"), "fees": _t("0"), "issue_price": _t("2"), "existing_shares": _t("100"), "settlement_date": _t("2027-02-01"), "receiving_account": _t("ops"), "share_class": _t("common")}}
    raise DeltaRefusal("FIN_INPUT", f"unknown fixture {name!r}")


# ---------------------------------------------------------------- W7: dated ETF rows that reference the company of a saved comparison
def etf_links(desk, cmp_rec: dict) -> dict:
    """Which dated holdings or reference rows name the comparison's company listing. Research relevance only: no ETF return or loss,
    no weight × shortfall, no change to archived holdings. Bases stay separate (ordinary holding, held fund, sponsor look-through,
    swap reference); a line of the same issuer under another listing or class is shown as not linked; mixed dates are never combined."""
    from v9.delta import canada_view as CV
    b = cmp_rec["body"]; company = b.get("company"); listing = b.get("listing") or company
    if not company:
        return {"state": "NO_COMPANY_ASSOCIATED", "rows": [], "note": "associate the comparison with a company listing to see fund rows"}
    try:
        cat = CV.catalog(desk)
    except (OSError, DeltaRefusal, ValueError):
        return {"state": "NO_CATALOG", "rows": []}
    keys = cat.get("issuer_keys") or {}; ik = keys.get(listing) or (cat.get("companies", {}).get(company) or {}).get("issuer_key")
    rows = []
    for t, card in sorted(cat.get("etfs", {}).items()):
        swap = card.get("structure") == "synthetic_total_return_swap"
        tables = [("SWAP_REFERENCE" if swap else "ORDINARY_HOLDINGS", card.get("swap_reference") if swap else card.get("holdings")), ("SPONSOR_LOOK_THROUGH", card.get("underlying_holdings"))]
        if swap and not card.get("swap_reference"):
            rows.append({"etf": t, "basis": "SWAP_REFERENCE", "as_of": None, "line": None, "weight": None, "state": "NO_DATED_REFERENCE_TABLE", "note": "swap reference exposure is not a holding; no dated reference table is archived"})
        for basis, tbl in tables:
            if not tbl:
                continue
            shown = sum((D(str(r["weight"])) for r in tbl.get("rows") or []), D(0)); comp = tbl.get("completeness") or ("COMPLETE" if shown >= D("99.9") else "PARTIAL")
            for r in tbl.get("rows") or []:
                k = keys.get(r.get("ticker") or "") or keys.get(r.get("name") or "")
                if ik is None or k != ik:
                    continue
                held = r.get("asset_class") == "Investment fund"
                rows.append({"etf": t, "basis": "HELD_FUND" if held else basis, "as_of": tbl.get("as_of"), "line": r.get("ticker") or r.get("name"), "weight": str(r["weight"]), "completeness": comp, "shown_total": s(shown), "not_shown": s(max(D(0), D(100) - shown)) if comp == "PARTIAL" else "0",
                             "state": "LINKED" if (r.get("ticker") == listing and not held) else ("HELD_FUND_NOT_LOOKED_THROUGH" if held else "SAME_ISSUER_CLASS_NOT_MAPPED"), "structure": card.get("structure")})
    dates = sorted({r["as_of"] for r in rows if r.get("as_of")}); bases = sorted({r["basis"] for r in rows})
    res = b["result"]; cond = [{"column": c["id"], "label": c["label"], "status": c.get("status"), "first_unmet_date": (c.get("first_unmet_date") or {}).get("date"), "new_shares": c.get("new_shares"), "post_shares": c.get("post_shares")} for c in res["columns"]]
    return {"state": "OK", "company": company, "listing": listing, "issuer_key": ik, "rows": rows, "dates": dates, "bases": bases,
            "combined": {"state": "NOT_COMBINED", "reason": ("snapshot dates differ: " + ", ".join(dates)) if len(dates) > 1 else "bases are kept separate; a holding, a held fund and a swap reference are never added"},
            "condition": cond, "catalog_digest": cat.get("digest") or w.digest(cat.get("etfs")),
            "boundary": ["the scenario's share count does not change any archived holding weight", "no fund is assumed to take part in the issue", "a company shortfall or dilution is never multiplied by a fund weight", "partial tables are shown with their uncovered part, never scaled to 100 %"]}
