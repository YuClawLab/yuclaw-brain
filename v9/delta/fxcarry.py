"""R03-49 wf (order s3A: CAL-OPENING-FX, FX-D4-D5, F-A..F-F): exchange rates, money units and share units carried exactly, with their
direction, date, source and precision. Contract yuclaw.fx-carry/1; on a funding plan, yuclaw.fplan-fx/1 under fplan-semantics/4.1.

A RATE is written with its direction in words, never inferred: {"unit_ccy": "CAD", "per_ccy": "USD", "rate": "1.6", "date": "2027-01-01",
"source": "..."} reads "1.6 CAD per 1 USD". Converting X from CAD to USD divides by 1.6; from USD to CAD multiplies. The reverse quotation
(0.625 USD per CAD) gives the same exact value. Every value is an exact fraction; a converted amount with no terminating decimal is refused
(FX_PRECISION), never rounded. The rate used is the latest one dated ON OR BEFORE the date of the item (never a later rate); with
max_age_days stated, an older rate is refused as stale (FX_RATE_STALE). Two rates of one pair on that date that disagree (after
inverting one of them) are a conflict (FX_RATE_CONFLICT); no rate is FX_RATE_MISSING. A refused conversion never becomes zero or a
payment: on a plan the item stays out of the calculation and the coverage statement is withheld (FOREIGN_CURRENCY_ITEM_NOT_CONVERTED).

Settlement rounding (how an amount is actually settled: increment and mode) is separate from display rounding (how many decimals a page
prints). The plan states a settlement policy or none (EXACT). Because the answer can depend on it, every plan with a conversion is also
read under the competing policies (EXACT, and 0.01 with HALF_UP, HALF_EVEN and DOWN); a verdict that differs is shown side by side and
the coverage statement is withheld (FX_SETTLEMENT_POLICY_DECIDES). Display rounding never decides anything.

Units: a money unit is a currency and a scale (USD, USD thousands, USD millions); a share unit is a scale of shares. Per-share values
state the share basis (ISSUED or HELD) and refuse a zero or negative share count; a split ratio adjusts the count explicitly."""
from __future__ import annotations

import contextlib
import copy
import threading
from datetime import date
from decimal import Decimal as D, InvalidOperation, ROUND_HALF_UP
from fractions import Fraction as Fr

from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.fx-carry/1"
PLAN_FX_SCHEMA = "yuclaw.fplan-fx/1"
MODES = ("HALF_UP", "HALF_EVEN", "DOWN", "UP")
COMPETING = (None, {"increment": "0.01", "mode": "HALF_UP"}, {"increment": "0.01", "mode": "HALF_EVEN"}, {"increment": "0.01", "mode": "DOWN"})
MONEY_SCALES = {"": 1, "thousands": 1000, "millions": 1000000, "billions": 1000000000}
SHARE_SCALES = {"shares": 1, "thousands of shares": 1000, "millions of shares": 1000000}
_CCY = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_local = threading.local()


def _fr(v, what, code="FX_INPUT") -> Fr:
    if isinstance(v, Fr):
        return v
    s = str(v).strip() if v is not None and not isinstance(v, bool) else ""
    if not s or any(c not in "0123456789.-" for c in s) or s.count(".") > 1:
        raise DeltaRefusal(code, f"{what}: {v!r} is not a decimal written with ASCII digits")
    try:
        d = D(s)
    except InvalidOperation:
        raise DeltaRefusal(code, f"{what}: {v!r} is not a number") from None
    return Fr(d)


def xs(x: Fr) -> str:
    """An exact decimal string; no terminating decimal -> FX_PRECISION (never rounded)."""
    x = Fr(x); d = x.denominator; n2 = n5 = 0
    while d % 2 == 0:
        d //= 2; n2 += 1
    while d % 5 == 0:
        d //= 5; n5 += 1
    if d != 1:
        raise DeltaRefusal("FX_PRECISION", f"{x.numerator}/{x.denominator} has no exact decimal form; nothing was rounded")
    p = max(n2, n5); q = abs(x) * 10 ** p; s = str(q.numerator).rjust(p + 1, "0")
    out = (s[:-p] + "." + s[-p:]).rstrip("0").rstrip(".") if p else s
    return ("-" if x < 0 else "") + out


def _ccy(c, what) -> str:
    if not isinstance(c, str) or len(c) != 3 or any(ch not in _CCY for ch in c):
        raise DeltaRefusal("FX_INPUT", f"{what}: a three-letter currency code is required")
    return c


def _day(s, what) -> date:
    try:
        if not isinstance(s, str) or len(s) != 10:
            raise ValueError
        return date.fromisoformat(s)
    except ValueError:
        raise DeltaRefusal("FX_INPUT", f"{what}: {s!r} is not a date in YYYY-MM-DD form") from None


def validate_rate(r: dict, n: int = 0) -> None:
    if not isinstance(r, dict) or set(r) - {"unit_ccy", "per_ccy", "rate", "date", "source"}:
        raise DeltaRefusal("FX_INPUT", f"rate {n}: unit_ccy, per_ccy, rate, date and source only")
    _ccy(r.get("unit_ccy"), f"rate {n} currency"); _ccy(r.get("per_ccy"), f"rate {n} per currency")
    if r["unit_ccy"] == r["per_ccy"]:
        raise DeltaRefusal("FX_INPUT", f"rate {n}: a rate names two different currencies")
    if _fr(r.get("rate"), f"rate {n}", "FX_RATE_INVALID") <= 0:
        raise DeltaRefusal("FX_RATE_INVALID", f"rate {n}: a rate is positive")
    _day(r.get("date"), f"rate {n} date")
    if not isinstance(r.get("source"), str) or not r["source"].strip() or len(r["source"]) > 200:
        raise DeltaRefusal("FX_INPUT", f"rate {n}: name the source of the rate")


def _implied(r: dict, frm: str, to: str) -> Fr:
    """How many `to` units one `frm` unit is worth under rate record r."""
    v = _fr(r["rate"], "rate", "FX_RATE_INVALID")
    if r["unit_ccy"] == to and r["per_ccy"] == frm:
        return v                                                              # v TO per FROM: multiply
    return 1 / v                                                              # v FROM per TO: divide


def convert(amount, frm: str, to: str, rates: list, on: str, *, max_age_days: int | None = None) -> dict:
    """The exact value of `amount` (in `frm`) in `to` on date `on`, with the rate actually used and its age. Refuses (typed) instead of
    guessing: FX_RATE_MISSING, FX_RATE_CONFLICT, FX_RATE_STALE, FX_RATE_INVALID, FX_PRECISION."""
    a = _fr(amount, "amount"); _ccy(frm, "from currency"); _ccy(to, "to currency"); d0 = _day(on, "conversion date")
    if frm == to:
        return {"schema": SCHEMA, "value": xs(a), "from": frm, "to": to, "status": "IDENTITY"}
    for n, r in enumerate(rates or [], 1):
        validate_rate(r, n)
    pair = [r for r in rates or [] if {r["unit_ccy"], r["per_ccy"]} == {frm, to} and _day(r["date"], "rate date") <= d0]
    if not pair:
        later = [r for r in rates or [] if {r["unit_ccy"], r["per_ccy"]} == {frm, to}]
        raise DeltaRefusal("FX_RATE_MISSING", f"no {frm}/{to} rate dated on or before {on}" + (" (only later rates are stated; a later rate is never used)" if later else "") + "; nothing was converted")
    last = max(r["date"] for r in pair); same = [r for r in pair if r["date"] == last]
    vals = {_implied(r, frm, to) for r in same}
    if len(vals) > 1:
        raise DeltaRefusal("FX_RATE_CONFLICT", f"{len(same)} {frm}/{to} rates dated {last} disagree (" + "; ".join(f'{r["rate"]} {r["unit_ccy"]} per {r["per_ccy"]} ({r["source"]})' for r in same) + "); nothing was converted")
    age = (d0 - _day(last, "rate date")).days
    if max_age_days is not None and age > max_age_days:
        raise DeltaRefusal("FX_RATE_STALE", f"the latest {frm}/{to} rate is dated {last}, {age} days before {on}, older than the stated limit of {max_age_days} days; nothing was converted")
    k = vals.pop(); r = same[0]
    return {"schema": SCHEMA, "value": xs(a * k), "amount": xs(a), "from": frm, "to": to, "rate": r["rate"], "quoted": f'{r["unit_ccy"]} per {r["per_ccy"]}',
            "operation": "MULTIPLY" if r["unit_ccy"] == to else "DIVIDE", "rate_date": last, "source": r["source"], "age_days": age, "on": on, "status": "CONVERTED"}


def settle(value, policy: dict | None) -> Fr:
    """The amount as settled under `policy` ({increment, mode}); None = EXACT (unchanged)."""
    v = _fr(value, "value")
    if not policy:
        return v
    inc = _fr(policy["increment"], "settlement increment")
    if inc <= 0 or policy.get("mode") not in MODES:
        raise DeltaRefusal("FX_INPUT", "settlement: a positive increment and a mode (HALF_UP, HALF_EVEN, DOWN, UP)")
    steps = v / inc
    if steps.denominator == 1:
        return v
    sign = -1 if steps < 0 else 1; m = abs(steps); fl = m.numerator // m.denominator; rem = m - fl; mode = policy["mode"]
    if mode == "DOWN":
        k = fl
    elif mode == "UP":
        k = fl + 1
    elif rem > Fr(1, 2) or (rem == Fr(1, 2) and (mode == "HALF_UP" or fl % 2 == 1)):
        k = fl + 1
    else:
        k = fl
    return sign * k * inc


def display(value, places: int = 2) -> str:
    """Display rounding only (HALF_UP to `places` decimals): never used for a verdict."""
    v = _fr(value, "value")                                                   # R03-51 xf (XF-PREC-01): exact, no 28-digit Decimal context rounding first
    k = int(settle(v, {"increment": "1" if places == 0 else "0." + "0" * (places - 1) + "1", "mode": "HALF_UP"}) * 10 ** places)
    t = str(abs(k)).rjust(places + 1, "0")
    return ("-" if k < 0 else "") + (t[:-places] + "." + t[-places:] if places else t)


def policy_name(p) -> str:
    return "EXACT" if not p else f'{p["mode"]} {p["increment"]}'


def compare(available, due, *, policies=COMPETING) -> dict:
    """available vs due, exact, and under each competing settlement policy of `available`. POLICY_SENSITIVE when the verdicts differ."""
    a, d = _fr(available, "available"), _fr(due, "due"); rows = []
    for p in policies:
        s = settle(a, p)
        rows.append({"policy": policy_name(p), "settled": xs(s), "difference": xs(s - d), "verdict": "PAID" if s >= d else "SHORT"})
    exact = rows[0] if policies and not policies[0] else {"verdict": "PAID" if a >= d else "SHORT", "difference": xs(a - d)}
    return {"exact_verdict": exact["verdict"], "exact_difference": exact["difference"], "display_available": display(a), "display_due": display(d), "rows": rows,
            "policy_sensitive": len({r["verdict"] for r in rows}) > 1}


# ---------------------------------------------------------------- units
def money_unit(u: str) -> tuple:
    parts = (u or "").split(" ", 1); ccy = _ccy(parts[0], "money unit currency"); sc = parts[1] if len(parts) > 1 else ""
    if sc not in MONEY_SCALES:
        raise DeltaRefusal("FX_UNIT", f"money unit {u!r}: the scale is one of {', '.join(k or '(none)' for k in MONEY_SCALES)}")
    return ccy, MONEY_SCALES[sc]


def rescale(amount, frm_unit: str, to_unit: str) -> str:
    """The same currency in another scale (USD thousands -> USD millions), exact. Another currency is refused here (convert first)."""
    c1, s1 = money_unit(frm_unit); c2, s2 = money_unit(to_unit)
    if c1 != c2:
        raise DeltaRefusal("FX_UNIT", f"{frm_unit} and {to_unit} are different currencies; convert with a dated rate first")
    return xs(_fr(amount, "amount") * s1 / s2)


def share_count(amount, unit: str, *, split: str | None = None) -> Fr:
    if unit not in SHARE_SCALES:
        raise DeltaRefusal("FX_UNIT", f"share unit {unit!r}: one of {', '.join(SHARE_SCALES)}")
    n = _fr(amount, "share count") * SHARE_SCALES[unit]
    if split is not None:
        r = _fr(split, "split ratio")
        if r <= 0:
            raise DeltaRefusal("FX_UNIT", "a split ratio is positive")
        n *= r
    return n


def per_share(money, money_unit_: str, shares, share_unit: str, *, basis: str, split: str | None = None, to_unit: str | None = None) -> dict:
    """money / shares in whole currency units per share. basis ISSUED (shares outstanding) or HELD (a holding); a zero or negative share
    count is refused (FX_UNIT_DENOMINATOR), never divided."""
    if basis not in ("ISSUED", "HELD"):
        raise DeltaRefusal("FX_UNIT", "state the share basis: ISSUED or HELD")
    c, sc = money_unit(money_unit_); n = share_count(shares, share_unit, split=split)
    if n <= 0:
        raise DeltaRefusal("FX_UNIT_DENOMINATOR", "the share count is zero or negative; no per-share value exists")
    v = _fr(money, "money") * sc / n
    return {"value": xs(v), "currency": c, "per": "share", "basis": basis, "shares": xs(n), "split_applied": split, "money_in_units": xs(_fr(money, "money") * sc)}


# ---------------------------------------------------------------- on a funding plan (fplan-semantics/4.1)
def validate_plan_fx(plan: dict) -> None:
    f = plan.get("fx")
    if not isinstance(f, dict) or f.get("schema") != PLAN_FX_SCHEMA or set(f) - {"schema", "rates", "max_age_days", "settlement"}:
        raise DeltaRefusal("FPLAN_INPUT", f"fx: written as {PLAN_FX_SCHEMA} with rates, max_age_days and settlement only")
    if not isinstance(f.get("rates"), list) or not 1 <= len(f["rates"]) <= 32:
        raise DeltaRefusal("FPLAN_INPUT", "fx: between 1 and 32 dated rates")
    try:                                                                      # a plan (and so a browser form) only ever sees FPLAN_INPUT / FX_RATE_INVALID
        for n, r in enumerate(f["rates"], 1):
            validate_rate(r, n)
        if f.get("settlement") is not None:
            settle("1", f["settlement"])
    except DeltaRefusal as exc:
        if exc.code == "FX_RATE_INVALID":
            raise
        raise DeltaRefusal("FPLAN_INPUT", f"fx: {str(exc).split(': ', 1)[-1]}") from None
    if f.get("max_age_days") is not None and (not isinstance(f["max_age_days"], int) or isinstance(f["max_age_days"], bool) or f["max_age_days"] < 0):
        raise DeltaRefusal("FPLAN_INPUT", "fx: max_age_days is a whole number of days")


def rate_conflicts(rates: list) -> list:
    """R03-51 xf (FX-D4-D5, XF-FX-CONFLICT-01): pairs of rates of one currency pair on one date that disagree after inverting one of them
    ([{pair, date, rates}]). A NEW write with any of them is refused before it is saved (fstated.draft); a saved plan is read exactly as
    before (a conversion that needs that date refuses FX_RATE_CONFLICT; a date no item uses never decides anything)."""
    seen = {}
    for r in rates or []:
        validate_rate(r)
        a, b = sorted((r["unit_ccy"], r["per_ccy"]))
        seen.setdefault((a, b, r["date"]), []).append(r)
    out = []
    for (a, b, d_), rs in sorted(seen.items()):
        if len({_implied(r, a, b) for r in rs}) > 1:
            out.append({"pair": f"{a}/{b}", "date": d_, "rates": [f'{r["rate"]} {r["unit_ccy"]} per {r["per_ccy"]}' for r in rs]})
    return out


@contextlib.contextmanager
def _policy(p):
    old = getattr(_local, "policy", "unset"); _local.policy = p
    try:
        yield
    finally:
        if old == "unset":
            del _local.policy
        else:
            _local.policy = old


def plan_amount(plan: dict, item: dict, field: str, when: str | None, plan_ccy: str, plan_scale: int):
    """(amount in the plan's unit as Decimal, conversion record) for a foreign item, or (None, refusal record). Item amounts are in the
    plan's scale unless the item states its own unit (e.g. 'CAD thousands')."""
    f = plan["fx"]; u = item.get("unit")
    ccy = item.get("currency") or (money_unit(u)[0] if u else plan_ccy)
    item_scale = money_unit(u)[1] if u else plan_scale
    if when is None:
        return None, {"code": "FX_DATE_UNKNOWN", "detail": "an undated item has no conversion date; nothing was converted"}
    pol = getattr(_local, "policy", "unset")
    pol = f.get("settlement") if pol == "unset" else pol
    try:
        base = _fr(item[field], "amount") * item_scale                         # whole foreign currency units
        c = convert(xs(base), ccy, plan_ccy, f["rates"], when, max_age_days=f.get("max_age_days"))
        settled = settle(c["value"], pol)
        in_plan = settled / plan_scale
        rec = {k: c[k] for k in ("from", "to", "rate", "quoted", "operation", "rate_date", "source", "age_days", "on")} | {
            "amount": xs(base), "exact": c["value"], "settled": xs(settled), "policy": policy_name(pol), "plan_amount": xs(in_plan)}
        return D(xs(in_plan)), rec
    except DeltaRefusal as exc:
        return None, {"code": exc.code, "detail": str(exc)}


def sensitivity(plan: dict, res: dict, run) -> dict | None:
    """Reruns a plan with conversions under each competing settlement policy; None without conversions or inside such a rerun."""
    if not res.get("fx_conversions") or getattr(_local, "policy", "unset") != "unset":
        return None
    rows = []
    for p in COMPETING:
        with _policy(p):
            r = run(copy.deepcopy(plan))
        rows.append({"policy": policy_name(p), "obligation_states": r.get("obligation_states"), "unpaid": {o["id"]: o["unpaid"] for o in r["scenarios"][0]["outcomes"]["obligations"]} if r.get("scenarios") else {}})
    stated = policy_name((plan.get("fx") or {}).get("settlement"))
    return {"stated_policy": stated, "rows": rows, "policy_sensitive": len({repr(sorted((x["obligation_states"] or {}).items())) for x in rows}) > 1}
