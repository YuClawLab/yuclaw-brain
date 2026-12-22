"""Contractual debt instruments: coupons on dates, accretion from a filed table, principal at maturity.

Cash coupons, principal accretion, accounting interest expense and reported cash interest are different things; this
module computes only CONTRACTUAL CASH under stated terms (a scenario, not proof of payment):
  coupon   = basis × rate × days(start, end)/360 on the 30/360 convention, paid on each payment date for the period
             since the previous payment date (first period from the accrual start date: a stub);
  basis    = original principal (accreting notes) or outstanding principal (amortizing notes), as the terms say;
  accretion= the filed table's dated amounts per 1,000 original principal, straight-line between table dates on actual
             days (365/366-day years fall out of the calendar) — never a guessed growth rate;
  maturity = outstanding original principal × accreted amount per 1,000 / 1,000 (or the outstanding balance).
Balance events (repayments, exchanges, drawdowns) take effect on their dates; a retired amount earns no coupon after
its date and is not repaid again at maturity. Floating rates need reference + spread; an unknown reference stays None."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal as D, localcontext

from v9.delta.contracts import DeltaRefusal

PREC = 28


def _date(x) -> date:
    return x if isinstance(x, date) else date.fromisoformat(str(x))


def days_30_360(d1: date, d2: date) -> int:
    """US (NASD) 30/360: day 31 → 30; an end day of 31 becomes 30 when the start day is 30 or 31."""
    a, b = d1.day, d2.day
    if a == 31:
        a = 30
    if b == 31 and a == 30:
        b = 30
    return 360 * (d2.year - d1.year) + 30 * (d2.month - d1.month) + (b - a)


def accreted_per_1000(table: list, d) -> D:
    """Straight-line interpolation on actual days between the immediately earlier and later table dates."""
    d = _date(d); pts = sorted((_date(t), D(str(v))) for t, v in table)
    if d < pts[0][0] or d > pts[-1][0]:
        raise DeltaRefusal("ACCRETION_RANGE", f"{d} outside the accretion table {pts[0][0]}..{pts[-1][0]}")
    for (t0, v0), (t1, v1) in zip(pts, pts[1:]):
        if t0 <= d <= t1:
            if d == t1:
                return v1
            with localcontext() as c:
                c.prec = PREC
                return v0 + (v1 - v0) * D((d - t0).days) / D((t1 - t0).days)
    return pts[-1][1]


def payment_dates(instr: dict) -> list[date]:
    """Contractual payment dates from the first payment date to maturity (maturity is a payment date)."""
    first, mat = _date(instr["first_payment"]), _date(instr["maturity"]); md = [tuple(x) for x in instr["payment_days"]]
    out, y = [], first.year
    while y <= mat.year:
        for m, d in sorted(md):
            p = date(y, m, d)
            if first <= p <= mat:
                out.append(p)
        y += 1
    if mat not in out:
        out.append(mat)
    return sorted(out)


def _balance_on(instr: dict, d: date, key: str) -> D:
    """Balance of `key` (original or outstanding principal) at the START of date d (events dated d already applied)."""
    bal = D(str(instr[key]))
    for ev in instr.get("events", []):
        if _date(ev["date"]) <= d and ev.get("field", key) == key:
            bal += D(str(ev["amount"]))
    return bal


def schedule(instr: dict) -> list[dict]:
    """Dated cash flows: each coupon (with its accrual period and day count) and the principal at maturity, plus the
    principal of events that are cash repayments (amount < 0 and cash=True)."""
    rate = instr.get("rate_percent")
    if rate is None:
        fl = instr.get("floating") or {}
        if fl.get("reference_percent") is None:
            rate = None
        else:
            rate = D(str(fl["reference_percent"])) + D(str(fl["spread_percent"]))
            if fl.get("floor_percent") is not None:
                rate = max(rate, D(str(fl["floor_percent"])) + D(str(fl["spread_percent"])))
    rate = None if rate is None else D(str(rate))
    basis_key = "original_principal" if instr.get("coupon_basis", "original") == "original" else "outstanding_principal"
    out = []; start = _date(instr["accrual_start"])
    for p in payment_dates(instr):
        if instr.get("fixed_days_per_period") is None:
            dc = days_30_360(start, p)
        else:
            dc = instr["fixed_days_per_period"]
        # balance applied per sub-period: events inside the accrual period split it
        cuts = sorted({_date(ev["date"]) for ev in instr.get("events", []) if start < _date(ev["date"]) < p})
        amt = D(0); seg_start = start
        def cut(d):                                                  # a day-31 cut counts as day 30 in BOTH legs, so legs sum to the period
            return d.replace(day=30) if d.day == 31 else d
        for c in cuts + [p]:
            b = _balance_on(instr, seg_start, basis_key)
            end = cut(c) if c != p else c
            amt += (b * rate / 100 * D(days_30_360(seg_start if seg_start == start else cut(seg_start), end)) / 360) if rate is not None else D(0)
            seg_start = c
        out.append({"date": p.isoformat(), "kind": "coupon", "accrual_start": start.isoformat(), "days_30_360": dc, "amount": None if rate is None else amt})
        start = p
    for ev in instr.get("events", []):
        if ev.get("cash") and D(str(ev["amount"])) < 0:
            out.append({"date": _date(ev["date"]).isoformat(), "kind": "principal_event", "what": ev.get("what", ""), "amount": -D(str(ev["amount"]))})
    mat = _date(instr["maturity"]); orig_left = _balance_on(instr, mat, "original_principal" if "original_principal" in instr else "outstanding_principal")
    if instr.get("accretion_table"):
        per = accreted_per_1000(instr["accretion_table"], mat); principal = orig_left * per / 1000
    elif instr.get("maturity_factor") is not None:                      # only the stated maturity percentage is known (no interim table)
        principal = orig_left * D(str(instr["maturity_factor"]))
    else:                                                               # repaid at par on whichever principal basis the instrument defines
        principal = _balance_on(instr, mat, "outstanding_principal" if "outstanding_principal" in instr else "original_principal")
    out.append({"date": mat.isoformat(), "kind": "principal_at_maturity", "amount": principal})
    return sorted(out, key=lambda x: (x["date"], x["kind"]))


def by_year(instr: dict, years=None) -> dict:
    """Cash by calendar year: {'YYYY': {'coupons': D|None, 'principal': D}}; a None coupon means the rate is unknown."""
    out = {}
    for f in schedule(instr):
        y = f["date"][:4]; e = out.setdefault(y, {"coupons": D(0), "principal": D(0)})
        if f["kind"] == "coupon":
            e["coupons"] = None if (f["amount"] is None or e["coupons"] is None) else e["coupons"] + f["amount"]
        else:
            e["principal"] += f["amount"]
    return {y: v for y, v in sorted(out.items()) if years is None or y in years}
