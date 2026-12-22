"""R03-48 wf round 2 (order s12; owner choice WARRANTS stays open): exact readings of warrant exercise and variable-price conversion.
Contract yuclaw.dilution-reading/1. Read only; nothing is saved; no plan or financing record changes. Every term is a stated input.

Warrants: W warrants, each for k shares at strike X, expiring on a date. For each STATED share price P (a scenario, never a forecast):
  - not exercised when P <= X (a holder would pay at least the market price; stated as the rule, not a prediction), or when the exercise date
    is after expiry (EXPIRED: no shares, no cash);
  - CASH exercise: new shares N = W k, cash received W k X;
  - CASHLESS (net share) exercise: N = W k (P - X) / P exactly; no cash received. A fraction of a share needs a stated fraction policy
    (FLOOR, or CASH_IN_LIEU with its reference price); otherwise the count is UNRESOLVED and no number is shown.
Variable-price conversion: conversion price C = min(cap, max(floor, R (1 - d))) for a STATED reference price R and discount d (floor and cap
optional); shares = principal / C exactly. Without R the count is CONVERSION_TERMS_MISSING (no number). With a floor the most shares it can
create is principal / floor; without a floor no maximum exists (UNBOUNDED, stated).
Denominators: new / before, new / after, retained = before / after; a zero count before gives no 'new / before' (ZERO_DENOMINATOR); a
negative count is refused. Potential shares (not exercised, terms missing) are never added to the count after."""
from __future__ import annotations

import math
from datetime import date
from decimal import Decimal as D, InvalidOperation
from fractions import Fraction as Fr

from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.dilution-reading/1"
CODE = "DILUTION_INPUT"


def _q(v, what, *, positive=False, allow_zero=True):
    if v is None or isinstance(v, bool):
        raise DeltaRefusal(CODE, f"{what}: a number is required")
    try:
        d = D(str(v).strip())
    except InvalidOperation:
        raise DeltaRefusal(CODE, f"{what}: {v!r} is not a number") from None
    if not d.is_finite() or d < 0 or (positive and d == 0) or (not allow_zero and d == 0):
        raise DeltaRefusal(CODE, f"{what}: {v!r} must be {'positive' if positive else 'zero or more'}")
    return Fr(d)


def fs(x):
    if x is None:
        return None
    x = Fr(x)
    return str(x.numerator) if x.denominator == 1 else f"{x.numerator}/{x.denominator}"


def denominators(before: Fr, new: Fr | None) -> dict:
    if new is None:
        return {"state": "NOT_DETERMINED", "before": fs(before), "new": None, "after": fs(before), "new_vs_before": None, "new_vs_after": None, "retained": None}
    after = before + new
    return {"state": "DETERMINED", "before": fs(before), "new": fs(new), "after": fs(after), "new_vs_before": fs(new / before) if before else None,
            "new_vs_before_reason": None if before else "ZERO_DENOMINATOR", "new_vs_after": fs(new / after) if after else None, "retained": fs(before / after) if after else None}


def _fraction(single: Fr, policy: dict | None):
    if single.denominator == 1:
        return {"state": "EXACT", "shares": single, "fraction": Fr(0)}
    if not policy or policy.get("rule") not in ("FLOOR", "CASH_IN_LIEU"):
        return {"state": "UNRESOLVED", "shares": None, "fraction": None, "blocked_by": "FRACTION_POLICY"}
    whole = Fr(math.floor(single)); out = {"state": "ROUNDED", "shares": whole, "fraction": single - whole, "rule": policy["rule"]}
    if policy["rule"] == "CASH_IN_LIEU":
        if policy.get("reference_price") is None:
            return {"state": "UNRESOLVED", "shares": None, "fraction": None, "blocked_by": "CASH_IN_LIEU_PRICE"}
        out["cash_in_lieu"] = (single - whole) * _q(policy["reference_price"], "cash-in-lieu price", positive=True)
    return out


def _exercised(spec, W):
    """R03-51 xd (XD-WARR-04): the number of warrants exercised (partial exercise), at most the warrants outstanding; None: all of them."""
    if spec.get("exercised_warrants") in (None, ""):
        return None
    n = _q(spec["exercised_warrants"], "warrants exercised")
    if n > W:
        raise DeltaRefusal(CODE, f"warrants exercised ({fs(n)}) exceed the warrants outstanding ({fs(W)})")
    return n


def _window(spec, exp):
    """R03-51 xd (XD-WARR-05): the first day of the exercise window (exercisable_from), or None when not stated."""
    if spec.get("exercisable_from") in (None, ""):
        return None
    try:
        frm = date.fromisoformat(spec["exercisable_from"])
    except (TypeError, ValueError):
        raise DeltaRefusal(CODE, "state the first exercise day as YYYY-MM-DD") from None
    if frm > exp:
        raise DeltaRefusal(CODE, "the exercise window opens after the expiry")
    return frm


def warrant(spec: dict, *, r0351: bool = True) -> dict:
    """r0351=False is the R03-50 reading (kept only so saved readings replay to the same digest); every page uses r0351=True."""
    W = _q(spec.get("warrants"), "warrants"); k = _q(spec.get("shares_per_warrant"), "shares per warrant", positive=True); X = _q(spec.get("strike"), "strike", positive=True)
    before = _q(spec.get("opening_shares"), "shares before")
    try:
        exp = date.fromisoformat(spec["expiry"]); on = date.fromisoformat(spec["exercise_date"])
    except (KeyError, TypeError, ValueError):
        raise DeltaRefusal(CODE, "state the expiry and the exercise date (YYYY-MM-DD)") from None
    n_ex = _exercised(spec, W); frm = _window(spec, exp)
    Wx = W if n_ex is None else n_ex                                          # warrants exercised (all unless a partial exercise is stated)
    methods = ("CASH", "CASHLESS") if spec.get("method", "BOTH") == "BOTH" else (spec["method"],)
    if any(m not in ("CASH", "CASHLESS") for m in methods):
        raise DeltaRefusal(CODE, "method is CASH, CASHLESS or BOTH")
    prices = [_q(p, "stated share price", positive=True) for p in spec.get("prices") or []]
    if not prices:
        raise DeltaRefusal(CODE, "state at least one share price to read the exercise at (a scenario, not a forecast)")
    rows = []
    for P in prices:
        for m in methods:
            if on > exp:
                st, new, cash, det = "EXPIRED", Fr(0), Fr(0), {}
            elif frm is not None and on < frm:
                st, new, cash, det = "NOT_YET_EXERCISABLE", Fr(0), Fr(0), {"rule": "exercise date before the exercise window opens", "window_opens": frm.isoformat()}
            elif P <= X:
                st, new, cash, det = "NOT_EXERCISED", Fr(0), Fr(0), {"rule": "price at or below strike"}
            elif m == "CASH" and r0351 and (Wx * k).denominator != 1:
                # R03-51 xd (XD-WARR-03): a cash exercise for a fraction of a share needs a stated rule too (R03-50 issued the fraction). FLOOR:
                # whole shares, the strike paid for them only. Cash in lieu in a CASH exercise has no single meaning (fraction x price, or
                # x (price - strike)): not resolved here (owner item XD-OWN-FRACTION).
                single = Wx * k; rule = (spec.get("fraction_policy") or {}).get("rule")
                if rule == "FLOOR":
                    whole = Fr(math.floor(single))
                    st, new, cash, det = "EXERCISED", whole, whole * X, {"rule": "whole shares (round down); strike paid for whole shares", "exact_single": fs(single), "fraction_state": "ROUNDED", "fraction": fs(single - whole)}
                else:
                    st, new, cash = "UNRESOLVED", None, None
                    det = {"rule": "W × k shares", "exact_single": fs(single), "fraction_state": "UNRESOLVED", "blocked_by": "CASH_IN_LIEU_IN_CASH_EXERCISE" if rule == "CASH_IN_LIEU" else "FRACTION_POLICY"}
            elif m == "CASH":
                st, new, cash, det = "EXERCISED", Wx * k, Wx * k * X, {"rule": "W × k shares; W × k × strike received"}
            else:
                single = Wx * k * (P - X) / P; fr = _fraction(single, spec.get("fraction_policy"))
                st = "EXERCISED" if fr["state"] != "UNRESOLVED" else "UNRESOLVED"
                new, cash = fr["shares"], fr.get("cash_in_lieu", Fr(0)) * -1 if fr.get("cash_in_lieu") else Fr(0)
                det = {"rule": "W × k × (price − strike) ÷ price", "exact_single": fs(single), "fraction_state": fr["state"], "blocked_by": fr.get("blocked_by"), "fraction": fs(fr.get("fraction"))}
            row = {"price": fs(P), "method": m, "state": st, "new_shares": fs(new), "cash": fs(cash), "detail": det, "denominators": denominators(before, new)}
            if n_ex is not None:
                row["warrants_exercised"] = fs(n_ex); row["warrants_outstanding_after"] = fs(W - n_ex if st == "EXERCISED" else W)
            rows.append(row)
    return {"schema": SCHEMA, "kind": "WARRANT", "derived": True, "saved": False, "rows": rows, "potential_max": fs(W * k), "potential_note": "W × k shares at most; potential, never counted as issued"}


def variable_conversion(spec: dict) -> dict:
    prin = _q(spec.get("principal"), "principal", positive=True); before = _q(spec.get("opening_shares"), "shares before")
    d = _q(spec.get("discount", "0"), "discount")
    if d >= 1:
        raise DeltaRefusal(CODE, "the discount is a fraction below 1")
    flo = _q(spec["floor_price"], "floor price", positive=True) if spec.get("floor_price") not in (None, "") else None
    cap = _q(spec["cap_price"], "cap price", positive=True) if spec.get("cap_price") not in (None, "") else None
    if flo is not None and cap is not None and flo > cap:
        raise DeltaRefusal(CODE, "the floor price is above the cap price")
    rows = []
    for R in spec.get("reference_prices") or [None]:
        if R in (None, ""):
            rows.append({"reference_price": None, "state": "CONVERSION_TERMS_MISSING", "conversion_price": None, "new_shares": None, "denominators": denominators(before, None)})
            continue
        Rf = _q(R, "reference price", positive=True); C = Rf * (1 - d)
        bound = None
        if flo is not None and C < flo:
            C, bound = flo, "FLOOR"
        if cap is not None and C > cap:
            C, bound = cap, "CAP"
        fr = _fraction(prin / C, spec.get("fraction_policy"))
        rows.append({"reference_price": fs(Rf), "conversion_price": fs(C), "bound": bound, "exact_single": fs(prin / C), "state": "CONVERTED" if fr["state"] != "UNRESOLVED" else "SHARES_UNRESOLVED",
                     "blocked_by": fr.get("blocked_by"), "new_shares": fs(fr["shares"]), "denominators": denominators(before, fr["shares"])})
    return {"schema": SCHEMA, "kind": "VARIABLE_CONVERSION", "derived": True, "saved": False, "rows": rows,
            "maximum_shares": fs(prin / flo) if flo is not None else None, "maximum_state": "BOUNDED_BY_FLOOR" if flo is not None else "UNBOUNDED"}



# ---------------------------------------------------------------- R03-49 wd (order 3C): saved dilution terms over a plan (yuclaw.dilution-terms/1)
DTERMS_SCHEMA = "yuclaw.dilution-terms/1"
DRESULT = DTERMS_SCHEMA + "#result"
# R03-51 xd: /2 = /1 plus two warrant fields an older reader would silently ignore (so /1 refuses them and an older build refuses /2):
# exercised_warrants (a partial exercise: how many of the warrants are exercised) and exercisable_from (the first day of the exercise window).
DTERMS_SCHEMA2 = "yuclaw.dilution-terms/2"
DTERMS_SCHEMAS = (DTERMS_SCHEMA, DTERMS_SCHEMA2)
FIELDS2 = ("exercised_warrants", "exercisable_from")
MAX_DINSTR, MAX_PRICES = 8, 12
KINDS = ("WARRANT", "VARIABLE_CONVERSION")


def validate_terms(t: dict) -> dict:
    """Dilution terms stated for a saved plan: warrants and variable-price conversions read at the SAME stated share prices (scenarios)."""
    if not isinstance(t, dict) or t.get("schema") not in DTERMS_SCHEMAS:
        raise DeltaRefusal(CODE, f"not a {DTERMS_SCHEMA} or {DTERMS_SCHEMA2} statement")
    if t.get("basis") not in ("SOURCE", "ASSUMPTION") or (t["basis"] == "SOURCE" and not t.get("ref")):
        raise DeltaRefusal(CODE, "state the basis of these terms (SOURCE with its reference, or ASSUMPTION)")
    ins = t.get("instruments") or []
    if not 1 <= len(ins) <= MAX_DINSTR or len({i.get("id") for i in ins}) != len(ins) or any(not i.get("id") for i in ins):
        raise DeltaRefusal(CODE, f"1 to {MAX_DINSTR} instruments, each with its own id")
    if any(i.get("kind") not in KINDS for i in ins):
        raise DeltaRefusal(CODE, "an instrument is a WARRANT or a VARIABLE_CONVERSION")
    ps = t.get("prices") or []
    if not 1 <= len(ps) <= MAX_PRICES:
        raise DeltaRefusal(CODE, f"state 1 to {MAX_PRICES} share prices to read the terms at (scenarios, not forecasts)")
    for p in ps:
        _q(p, "stated share price", positive=True)
    for i in ins:
        lim = i.get("share_limit") or {}
        if lim and lim.get("max_shares") is None:
            raise DeltaRefusal(CODE, f"{i['id']}: a share limit states its maximum number of shares")
        if lim:
            _q(lim["max_shares"], f"{i['id']} share limit")
        red = i.get("redemption")
        if red is not None and red.get("state") not in ("TRUE", "FALSE", "UNKNOWN"):
            raise DeltaRefusal(CODE, f"{i['id']}: a redemption is stated as TRUE, FALSE or UNKNOWN")
        used2 = [f_ for f_ in FIELDS2 if i.get(f_) not in (None, "")]
        if used2 and (t["schema"] != DTERMS_SCHEMA2 or i["kind"] != "WARRANT"):
            raise DeltaRefusal(CODE, f"{i['id']}: {', '.join(used2)} is a warrant term of {DTERMS_SCHEMA2}; nothing was read")
        if used2:
            try:
                exp = date.fromisoformat(i.get("expiry"))
            except (TypeError, ValueError):
                raise DeltaRefusal(CODE, f"{i['id']}: state the expiry (YYYY-MM-DD)") from None
            _exercised(i, _q(i.get("warrants"), "warrants")); _window(i, exp)
    if t.get("opening_shares") is not None:
        _q(t["opening_shares"], "shares before")
    return t


def _pf(x) -> Fr:
    x = str(x)
    if "/" in x:
        a, b = x.split("/")
        return Fr(int(a), int(b))
    return Fr(D(x))


def _scale(plan):
    from v9.delta import fplan as FP
    return FP.money_unit(plan["money_unit"])[1], FP.share_scale(plan.get("share_unit") or "millions of shares")


def _plan_cash(plan, on):
    """Cash after the last row on or before `on` in every tested scenario of the plan (currency units), or None when the scenarios differ."""
    if plan is None or not on:
        return None, "NOT_STATED"
    from v9.delta import fplan as FP
    res = FP.run(plan); ms, _ss = _scale(plan); vals = set()
    if res.get("fx_blocked"):                                                 # R03-49 wx: an item in another currency is not in the run; cash
        return None, "FX_NOT_CONVERTED"                                       # computed without it is not the plan's cash (never counted as zero)
    conv = {c_["item"]: c_ for c_ in res.get("fx_conversions") or [] if c_.get("kind") == "pool"}
    for s in res.get("scenarios") or []:
        rows = [r_ for r_ in s["outcomes"]["rows"] if r_.get("date") and r_["date"] <= on and r_.get("total_cash_after") is not None]
        if rows:
            vals.add(FP._fr(rows[-1]["total_cash_after"]))
        else:                                                                 # R03-49 wx: the opening in the plan's unit (a converted pool at its
            vals.add(sum((Fr(D(conv[p_["key"]]["plan_amount"])) if p_.get("key") in conv else Fr(FP._amount_in_plan(plan, p_))      # settled value; a pool's own
                          for p_ in (plan.get("opening") or {}).get("pools") or []), Fr(0)))                                          # scale applied), not raw amounts
    if len(vals) != 1:
        return None, "SCENARIO_DEPENDENT"
    return vals.pop() * ms, "FROM_PLAN"


def _limit(new, lim):
    if new is None or not lim:
        return new, None
    m = _q(lim["max_shares"], "share limit")
    return (m, new - m) if new > m else (new, None)


def _red_states(i):
    st = (i.get("redemption") or {}).get("state")
    return ["NOT_REDEEMED"] if st in (None, "FALSE") else (["REDEEMED"] if st == "TRUE" else ["NOT_REDEEMED", "REDEEMED"])


def _potential(i, X=None):
    lim = i.get("share_limit") or {}
    if i["kind"] == "WARRANT":
        mx = _q(i["warrants"], "warrants") * _q(i["shares_per_warrant"], "shares per warrant", positive=True)
        st = "BOUNDED"
    else:
        flo = i.get("floor_price")
        mx = _q(i["principal"], "principal", positive=True) / _q(flo, "floor price", positive=True) if flo not in (None, "") else None
        st = "BOUNDED_BY_FLOOR" if mx is not None else "UNBOUNDED"
    if lim:
        m = _q(lim["max_shares"], "share limit")
        if mx is None or m < mx:
            mx, st = m, "BOUNDED_BY_SHARE_LIMIT"
    return mx, st


def reading(t: dict, plan: dict | None = None) -> dict:
    """Exact rows per instrument x stated price (x exercise method x redemption choice), with cash and share counts reconciled before/after.
    A blocked count (no fraction rule, no reference price) is NOT_DETERMINED: never 0 in a row, an aggregate, a comparison or an export.
    R03-51 xd: the rows and totals shown are the corrected reading (XD-WARR-01..05). For a /1 statement the reading_digest stays the digest of
    the R03-50 reading, so terms saved before replay to the same digest; every value that the correction changes is listed in `corrections`
    (R03-50 value beside the value now), never silently."""
    validate_terms(t); memo = {}
    out = _reading(t, plan, r0351=True, memo=memo)
    if t["schema"] == DTERMS_SCHEMA:
        old = _reading(t, plan, r0351=False, memo=memo)
        out["reading_digest"] = old["reading_digest"]
        ch = _corrections(old, out)
        if ch:
            out["corrections"] = ch
    out["aggregate_cash"] = aggregate_cash(t, out, plan)                      # R03-52 xd (XD-DIL-CASH-01): a display annex after the digest
    return out


def aggregate_cash(t: dict, res: dict, plan: dict | None) -> list:
    """R03-52 xd (XD-DIL-CASH-01): for each total of the reading (stated price x warrant-method label), the issuer's cash over EVERY instrument
    of that total: gross cash received (cash exercise at the strike), cash paid (redemption, cash in lieu), net cash, the cash before and after,
    the diluted share count (before + new) and cash per diluted share = cash after / shares after, exact, with the denominator named.
    No cash per share when the total is not determined (never 0: SHARE_COUNT_NOT_DETERMINED), when the instruments' cash before differs
    (read at different exercise dates: NO_COMMON_CASH_BEFORE), when the cash before is not known (CASH_BEFORE_NOT_DETERMINED) or when the
    shares after are zero (ZERO_DENOMINATOR). Currency: the plan's (stated as the plan's; the terms state none for a strike) or NOT_STATED."""
    from v9.delta import fplan as FP
    ccy = {"code": (plan.get("currency") or FP.money_unit(plan["money_unit"])[0]) if plan else None, "basis": "PLAN_CURRENCY" if plan else "NOT_STATED"}
    if plan is not None and not ccy["code"]:
        ccy = {"code": None, "basis": "NOT_STATED"}
    before = _pf(res["shares_before"]); out = []
    for a in res["aggregate"]:
        P, m = a["price"], a["warrant_method"]; used = a.get("instrument_methods") or {}
        rows = []
        for i in t["instruments"]:
            st = (i.get("redemption") or {}).get("state")
            red = "REDEEMED" if st == "TRUE" else "NOT_REDEEMED"
            pick = used.get(i["id"], m) if i["kind"] == "WARRANT" else "CONVERSION"
            r_ = next((x for x in res["rows"] if x["instrument"] == i["id"] and x["price"] == P and x["method"] == pick and x["redemption"] == red), None)
            if r_ is None and i["kind"] == "WARRANT":                          # a single-method warrant read under the other label
                r_ = next((x for x in res["rows"] if x["instrument"] == i["id"] and x["price"] == P and x["redemption"] == red), None)
            rows.append(r_)
        row = {"price": P, "warrant_method": m, "state": a["state"], "new_shares": a["new_shares"], "currency": ccy, "gross_cash_in": None, "cash_out": None, "net_cash": None,
               "cash_before": None, "cash_after": None, "shares_before": fs(before), "shares_after": None, "cash_per_share_before": None, "cash_per_diluted_share": None,
               "denominator": None, "why": None}
        if a["state"] != "DETERMINED" or any(r_ is None for r_ in rows):
            out.append(dict(row, why="SHARE_COUNT_NOT_DETERMINED")); continue
        cin = sum((_pf(r_["reconciliation"]["cash_in"]) for r_ in rows), Fr(0)); cout = sum((_pf(r_["reconciliation"]["cash_out"]) for r_ in rows), Fr(0))
        new = _pf(a["new_shares"]); after = before + new
        row.update(gross_cash_in=fs(cin), cash_out=fs(cout), net_cash=fs(cin - cout), shares_after=fs(after),
                   denominator={"shares_before": fs(before), "new_shares": fs(new), "shares_after": fs(after)})
        cbs = {r_["reconciliation"]["cash_before"] for r_ in rows}
        if None in cbs:
            out.append(dict(row, why="CASH_BEFORE_NOT_DETERMINED")); continue
        if len(cbs) != 1:
            out.append(dict(row, why="NO_COMMON_CASH_BEFORE")); continue
        cb = _pf(cbs.pop()); ca = cb + cin - cout
        row.update(cash_before=fs(cb), cash_after=fs(ca), cash_per_share_before=fs(cb / before) if before else None)
        if not after:
            out.append(dict(row, why="ZERO_DENOMINATOR")); continue
        out.append(dict(row, cash_per_diluted_share=fs(ca / after)))
    return out


def _nd(v):
    return "NOT_DETERMINED" if v is None else v


def _corrections(old, new) -> list:
    out = []
    for a, b in zip(old["rows"], new["rows"]):
        if (a["state"], a["new_shares"], a["reconciliation"]["cash_after"]) != (b["state"], b["new_shares"], b["reconciliation"]["cash_after"]):
            out.append({"what": "row", "instrument": b["instrument"], "price": b["price"], "method": b["method"], "redemption": b["redemption"],
                        "r0350": _nd(a["new_shares"]), "now": _nd(b["new_shares"]), "r0350_state": a["state"], "now_state": b["state"]})
    for a, b in zip(old["aggregate"], new["aggregate"]):
        if (a["state"], a["new_shares"]) != (b["state"], b["new_shares"]):
            out.append({"what": "aggregate", "price": b["price"], "warrant_method": b["warrant_method"], "r0350": _nd(a["new_shares"]), "now": _nd(b["new_shares"])})
    return out


def _aggregate_r0351(t, rows, before, pot_total, unbounded) -> list:
    """R03-51 xd (XD-WARR-01/02): one total per stated price and warrant-method label. Every instrument is counted: a warrant stated with ONE
    method is read with that method under every label (R03-50 dropped it from the other label); the redemption branch is the stated one
    (TRUE: redeemed, no shares; FALSE or not stated: not redeemed); an UNKNOWN redemption leaves the total NOT_DETERMINED with its bounds."""
    agg = []
    methods = sorted({r_["method"] for r_ in rows if r_["kind"] == "WARRANT"}) or [None]
    for P in [fs(_q(p, "price")) for p in t["prices"]]:
        for m in methods:
            tot, lo, hi, blocked, open_red, used = Fr(0), Fr(0), Fr(0), [], [], {}
            for i in t["instruments"]:
                ir = [r_ for r_ in rows if r_["instrument"] == i["id"] and r_["price"] == P]
                if i["kind"] == "WARRANT":
                    ms = {r_["method"] for r_ in ir}; pick = m if m in ms else sorted(ms)[0]
                    ir = [r_ for r_ in ir if r_["method"] == pick]; used[i["id"]] = pick
                st = (i.get("redemption") or {}).get("state")
                want = ["REDEEMED"] if st == "TRUE" else (["NOT_REDEEMED", "REDEEMED"] if st == "UNKNOWN" else ["NOT_REDEEMED"])
                vals = [r_["new_shares"] for r_ in ir if r_["redemption"] in want]
                if any(v is None for v in vals) or not vals:
                    blocked.append(i["id"]); continue
                vs = [_pf(v) for v in vals]
                if st == "UNKNOWN" and len(set(vs)) > 1:
                    blocked.append(i["id"]); open_red.append(i["id"]); lo += min(vs); hi += max(vs); continue
                tot += vs[0]; lo += vs[0]; hi += vs[0]
            det = not blocked
            a = {"price": P, "warrant_method": m, "state": "DETERMINED" if det else "NOT_DETERMINED", "blocked": blocked, "new_shares": fs(tot) if det else None,
                 "issued_vs_potential": {"issued_at_this_price": fs(tot) if det else None, "potential_maximum": fs(pot_total), "potential_state": "UNBOUNDED" if unbounded else "BOUNDED"},
                 "denominators": denominators(before, tot if det else None)}
            if open_red and set(open_red) == set(blocked):
                a["bounds"] = {"low": fs(lo), "high": fs(hi), "why": "REDEMPTION_UNKNOWN"}
            if any(v != m for v in used.values()):
                a["instrument_methods"] = used
            agg.append(a)
    return agg


def _reading(t: dict, plan, *, r0351: bool, memo: dict) -> dict:
    if t.get("opening_shares") is not None:
        before = _q(t["opening_shares"], "shares before"); bsrc = "STATED"
    elif plan is not None and plan.get("opening_shares") not in (None, ""):
        before = Fr(D(str(plan["opening_shares"]))) * _scale(plan)[1]; bsrc = "FROM_PLAN"
    else:
        raise DeltaRefusal(CODE, "state the number of shares before (or read the terms over a plan that states it)")
    rows = []
    for i in t["instruments"]:
        on = i.get("exercise_date") or i.get("conversion_date")
        if t.get("cash_before") is not None:
            cb, csrc = _q(t["cash_before"], "cash before"), "STATED"
        else:
            if on not in memo:
                memo[on] = _plan_cash(plan, on)
            cb, csrc = memo[on]
        for P in t["prices"]:
            for red in _red_states(i):
                if i["kind"] == "WARRANT":
                    base = warrant({"warrants": i.get("warrants"), "shares_per_warrant": i.get("shares_per_warrant"), "strike": i.get("strike"), "opening_shares": fs(before), "expiry": i.get("expiry"),
                                    "exercise_date": i.get("exercise_date"), "method": i.get("method", "BOTH"), "fraction_policy": i.get("fraction_policy"), "prices": [P],
                                    "exercised_warrants": i.get("exercised_warrants"), "exercisable_from": i.get("exercisable_from")}, r0351=r0351)["rows"]
                else:
                    base = variable_conversion({"principal": i.get("principal"), "discount": i.get("discount", "0"), "floor_price": i.get("floor_price"), "cap_price": i.get("cap_price"),
                                                "opening_shares": fs(before), "reference_prices": [P], "fraction_policy": i.get("fraction_policy")})["rows"]
                    for b in base:
                        b["method"] = "CONVERSION"; b["cash"] = "0"; b["price"] = fs(_q(P, "price"))
                for b in base:
                    new = None if b.get("new_shares") is None else _pf(b["new_shares"])
                    cash_in = Fr(0); cash_out = Fr(0); unconv = None; state = b["state"]; excess = None
                    if red == "REDEEMED":
                        rd = i.get("redemption") or {}
                        if i["kind"] == "WARRANT":
                            cash_out = _q(i["warrants"], "warrants") * _q(rd.get("price_per_warrant", "0"), "redemption price per warrant")
                        else:
                            cash_out = _q(i["principal"], "principal", positive=True) * (1 + _q(rd.get("premium", "0"), "redemption premium"))
                        new, state = Fr(0), "REDEEMED"
                    elif new is not None:
                        issued, excess = _limit(new, i.get("share_limit"))
                        if excess:
                            state = "LIMITED"
                            if i["kind"] == "VARIABLE_CONVERSION":
                                unconv = excess * _pf(b["conversion_price"])
                        new = issued
                        if b.get("method") == "CASH" and b["state"] == "EXERCISED":
                            cash_in = new * _q(i["strike"], "strike", positive=True)
                        elif b.get("cash") not in (None, "0") and _pf(b["cash"]) < 0:
                            cash_out = -_pf(b["cash"])                                      # cash paid in lieu of a fractional share
                    after = None if new is None else before + new
                    rec = {"shares_before": fs(before), "shares_before_source": bsrc, "new_shares": fs(new), "shares_after": fs(after),
                           "shares_balance": None if new is None else (before + new == after),
                           "cash_before": fs(cb), "cash_before_source": csrc, "cash_in": fs(cash_in), "cash_out": fs(cash_out),
                           "cash_after": fs(cb + cash_in - cash_out) if cb is not None and new is not None else None}
                    if rec["cash_after"] is not None and before and after:
                        rec["cash_per_share_before"] = fs(cb / before); rec["cash_per_share_after"] = fs(_pf(rec["cash_after"]) / after)
                    if b.get("warrants_exercised") is not None:                      # R03-51 xd (XD-WARR-04): /2 rows only
                        rec["warrants_exercised"] = b["warrants_exercised"]; rec["warrants_outstanding_after"] = b["warrants_outstanding_after"] if red == "NOT_REDEEMED" else "0"
                    rows.append({"instrument": i["id"], "kind": i["kind"], "price": fs(_q(P, "price")), "method": b.get("method"), "redemption": red, "state": state,
                                 "new_shares": fs(new), "excess_over_limit": fs(excess), "unconverted_principal": fs(unconv), "conversion_price": b.get("conversion_price"), "bound": b.get("bound"),
                                 "blocked_by": b.get("blocked_by") or (b.get("detail") or {}).get("blocked_by"), "exact_single": b.get("exact_single") or (b.get("detail") or {}).get("exact_single"),
                                 "denominators": denominators(before, new), "reconciliation": rec, **({"warrants_outstanding_after": rec["warrants_outstanding_after"]} if "warrants_outstanding_after" in rec else {})})
    pot = {}
    for i in t["instruments"]:
        mx, st = _potential(i)
        pot[i["id"]] = {"maximum_new_shares": fs(mx), "state": st}
    unbounded = [k for k, v in pot.items() if v["maximum_new_shares"] is None]
    pot_total = None if unbounded else sum((_pf(v["maximum_new_shares"]) for v in pot.values()), Fr(0))
    agg = []
    methods = sorted({r_["method"] for r_ in rows if r_["kind"] == "WARRANT"}) or [None]
    for P in ([fs(_q(p, "price")) for p in t["prices"]] if not r0351 else []):                    # the R03-50 totals (replay digest only)
        for m in methods:
            sel = [r_ for r_ in rows if r_["price"] == P and r_["redemption"] == "NOT_REDEEMED" and (r_["kind"] != "WARRANT" or r_["method"] == m)]
            blocked = [r_["instrument"] for r_ in sel if r_["new_shares"] is None]
            tot = None if blocked else sum((_pf(r_["new_shares"]) for r_ in sel), Fr(0))
            agg.append({"price": P, "warrant_method": m, "state": "NOT_DETERMINED" if blocked else "DETERMINED", "blocked": blocked, "new_shares": fs(tot),
                        "issued_vs_potential": {"issued_at_this_price": fs(tot), "potential_maximum": fs(pot_total), "potential_state": "UNBOUNDED" if unbounded else "BOUNDED"},
                        "denominators": denominators(before, tot)})
    if r0351:
        agg = _aggregate_r0351(t, rows, before, pot_total, unbounded)
    out = {"schema": DRESULT, "terms_schema": DTERMS_SCHEMA, "basis": t["basis"], "ref": t.get("ref"), "derived": True, "shares_before": fs(before), "shares_before_source": bsrc,
           "rows": rows, "aggregate": agg, "potential": pot, "potential_total": fs(pot_total), "potential_unbounded": unbounded,
           "rules": ["potential shares are never counted as issued", "a blocked count is not determined, never 0", "cash in currency units; the plan's money scale is applied to plan cash"]}
    if plan is not None and plan.get("fx"):                                   # R03-49 wx: the rates behind the plan cash, carried
        from v9.delta import fxsurface as FXS
        out["fx"] = FXS.context(plan)
    from v9.delta import workspace as _w
    out["reading_digest"] = _w.digest(out)
    return out


T = {"en": {"EXERCISED": "exercised", "NOT_EXERCISED": "not exercised (price at or below strike)", "EXPIRED": "expired before the exercise date", "UNRESOLVED": "share count not determined (no fraction rule stated)",
            "NOT_YET_EXERCISABLE": "not yet exercisable on that date (the exercise window opens later)", "CASH": "cash exercise", "CASHLESS": "cashless (net share) exercise", "w": "At a share price of {p}, {m}: {st}.", "n": "{n} new shares: {a} of the {b} before ({nb}), {c} of the {af} after ({na}); existing holders keep {r}. Cash received {cash}.",
            "pot": "At most {x} shares could be issued; potential shares are never counted as issued.", "CONVERTED": "converted", "SHARES_UNRESOLVED": "share count not determined (no fraction rule stated)",
            "CONVERSION_TERMS_MISSING": "no reference price stated, so no share count", "v": "Reference price {r}: conversion price {c}{b}; {st}.", "FLOOR": " (at the floor)", "CAP": " (at the cap)",
            "max_b": "With the floor, at most {x} shares can be created.", "max_u": "No floor is stated: there is no maximum number of shares.", "zero": "no count before, so no share of it"},
     "fr": {"EXERCISED": "exercés", "NOT_EXERCISED": "non exercés (cours égal ou inférieur au prix d’exercice)", "EXPIRED": "expirés avant la date d’exercice", "UNRESOLVED": "nombre d’actions non déterminé (aucune règle de fraction indiquée)",
            "NOT_YET_EXERCISABLE": "pas encore exerçables à cette date (la période d’exercice s’ouvre plus tard)", "CASH": "exercice en espèces", "CASHLESS": "exercice sans décaissement (actions nettes)", "w": "À un cours de {p}, {m} : {st}.", "n": "{n} actions nouvelles : {a} des {b} actions avant ({nb}), {c} des {af} actions après ({na}) ; les porteurs actuels gardent {r}. Espèces reçues {cash}.",
            "pot": "Au plus {x} actions pourraient être émises ; les actions potentielles ne sont jamais comptées comme émises.", "CONVERTED": "converti", "SHARES_UNRESOLVED": "nombre d’actions non déterminé (aucune règle de fraction indiquée)",
            "CONVERSION_TERMS_MISSING": "aucun cours de référence indiqué, donc aucun nombre d’actions", "v": "Cours de référence {r} : prix de conversion {c}{b} ; {st}.", "FLOOR": " (au plancher)", "CAP": " (au plafond)",
            "max_b": "Avec le plancher, au plus {x} actions peuvent être créées.", "max_u": "Aucun plancher n’est indiqué : il n’y a pas de nombre maximal d’actions.", "zero": "aucun nombre avant, donc aucune part"}}


def _pct(x, lang):
    if x is None:
        return None
    f = Fr(x.split("/")[0]) / Fr(x.split("/")[1]) if "/" in x else Fr(x)
    v = (D(f.numerator) * 100 / D(f.denominator)).quantize(D("0.01"))
    s = format(v.normalize(), "f")
    return (s.replace(".", ",") + " %") if lang == "fr" else s + " %"


def html(res, lang, *, esc, num=lambda v, lang: v) -> str:
    L = T["fr" if lang == "fr" else "en"]; out = []
    for r in res["rows"]:
        dn = r["denominators"]
        if res["kind"] == "WARRANT":
            line = L["w"].format(p=num(r["price"], lang), m=L[r["method"]], st=L[r["state"]])
        else:
            line = L["v"].format(r=num(r.get("reference_price"), lang) if r.get("reference_price") else "—", c=num(r.get("conversion_price"), lang) if r.get("conversion_price") else "—", b=L.get(r.get("bound") or "", ""), st=L[r["state"]])
        if dn["state"] == "DETERMINED" and dn["new"] not in (None, "0"):
            line += " " + L["n"].format(n=num(dn["new"], lang), a=_pct(dn["new_vs_before"], lang) or L["zero"], b=num(dn["before"], lang), nb=f'{dn["new"]}/{dn["before"]}', c=_pct(dn["new_vs_after"], lang),
                                        af=num(dn["after"], lang), na=f'{dn["new"]}/{dn["after"]}', r=_pct(dn["retained"], lang), cash=num(r.get("cash") or "0", lang))
        out.append(f'<li data-dilution-state="{esc(r["state"])}">{esc(line)}</li>')
    tail = L["pot"].format(x=num(res["potential_max"], lang)) if res["kind"] == "WARRANT" else (L["max_b"].format(x=num(res["maximum_shares"], lang)) if res["maximum_state"] == "BOUNDED_BY_FLOOR" else L["max_u"])
    return f'<section data-dilution="{esc(res["kind"])}"><ul class=c>{"".join(out)}</ul><p class="mut">{esc(tail)}</p></section>'


from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(T)
