"""Schedules that feed the cash bridge with explicit, reviewable inputs (B04).

maturity_ladder: DEBT/CONVERTIBLE obligations → mandatory principal per model year from contractual maturities or an
explicit amortization schedule. A ceiling is never treated as a drawdown; an unknown drawn amount makes that year UNKNOWN;
a convertible's principal is reported separately as SETTLEMENT_FORM_UNKNOWN unless cash settlement is stated.
fx_convert: exact Decimal conversion with a required dated rate and rate source; no implicit or "latest" rate.
share_bridge: period-end shares = opening + issued − repurchased (+ vested contingent only); conditional grants stay out
and are listed; weighted average is DERIVED only when every movement carries a date, otherwise UNKNOWN."""
from __future__ import annotations

from datetime import date
from decimal import Decimal, Rounded, localcontext

from v8.workbench import money
from v9.delta.contracts import DeltaRefusal

PREC = 28


def _d(v, f="value"):
    return None if v is None else money.parse_amount(v, f)


def _s(d):
    if d is None:
        return None
    d = d.normalize() if d != 0 else Decimal(0)
    return format(d, "f")


def _month_end(mm: str) -> int:
    import calendar
    y, m = int(mm[:4]), int(mm[5:7])
    return calendar.monthrange(y, m)[1]


def maturity_ladder(obligations: list[dict], year_ranges: dict) -> dict:
    """year_ranges: {"Y1": ("2027-01-01", "2027-12-31"), ...}. Returns {Y: {value|None, status, items, unknown}}."""
    out = {y: {"value": Decimal(0), "items": [], "unknown": [], "conditional_settlement": []} for y in year_ranges}
    for o in obligations:
        if o["obligation_kind"] not in ("DEBT", "CONVERTIBLE"):
            continue
        sched = o.get("amortization")          # optional explicit list [{date, amount}]
        drawn = o["amounts"]["drawn_or_recognized"]
        if not sched and any(str(c).startswith("AMORTIZING_SCHEDULE_UNKNOWN") for c in o.get("conditions", [])):
            last = o["dates"].get("maturity") or ((o["dates"].get("maturity_month") or "9999-12") + "-28")
            for y, (a, b) in year_ranges.items():
                if a <= last:
                    out[y]["unknown"].append(f"{o['obligation_id']}: amortizing instrument without a per-year schedule (use the issuer's aggregate maturity table)")
            continue
        if sched:
            rows = [(r["date"], _d(r["amount"], "amortization.amount")) for r in sched]
        else:
            mat = o["dates"].get("maturity")
            if mat is None and o["dates"].get("maturity_month"):
                mm = o["dates"]["maturity_month"]; first = mm + "-01"; last = mm + f"-{_month_end(mm):02d}"
                inside = [y for y, (lo, hi) in year_ranges.items() if lo <= first and last <= hi]
                touching = [y for y, (lo, hi) in year_ranges.items() if not (last < lo or first > hi)]
                if not touching:
                    continue                                     # matures outside every model year: no principal in range
                if len(inside) == 1 and touching == inside:
                    mat = first                                  # placement only: the whole month lies inside one model year; the day stays unknown
                else:
                    for y in touching:
                        out[y]["unknown"].append(f"{o['obligation_id']}: maturity month {mm} straddles a model-year boundary")
                    continue
            if mat is None:
                for y in out:
                    out[y]["unknown"].append(f"{o['obligation_id']}: maturity date unknown")
                continue
            if drawn["value"] is None:
                for y, (a, b) in year_ranges.items():
                    if a <= mat <= b:
                        out[y]["unknown"].append(f"{o['obligation_id']}: drawn amount UNKNOWN (ceiling {o['amounts']['ceiling']['value']} is not a drawdown)")
                continue
            rows = [(mat, _d(drawn["value"]))]
        for dt, amt in rows:
            for y, (a, b) in year_ranges.items():
                if a <= dt <= b:
                    item = {"obligation_id": o["obligation_id"], "date": dt, "amount": _s(amt), "counterparty": o["counterparty"]}
                    if o["obligation_kind"] == "CONVERTIBLE" and not o.get("cash_settled", False):
                        out[y]["conditional_settlement"].append(dict(item, note="SETTLEMENT_FORM_UNKNOWN: may settle in shares; not counted as mandatory cash principal"))
                    else:
                        out[y]["value"] = money.exact(lambda v=out[y]["value"], x=amt: v + x); out[y]["items"].append(item)
    res = {}
    for y, r in out.items():
        res[y] = {"value": None if r["unknown"] else _s(r["value"]), "status": "UNKNOWN" if r["unknown"] else "DERIVED", "items": r["items"],
                  "unknown": r["unknown"], "conditional_settlement": r["conditional_settlement"], "unit": "USD_million"}
    return res


def fx_convert(amount: str, from_ccy: str, to_ccy: str, *, rate: str | None, rate_date: str | None, rate_source: str | None, convention: str = "to_per_from") -> dict:
    money.validate_currency(from_ccy, "from_ccy"); money.validate_currency(to_ccy, "to_ccy")
    if from_ccy == to_ccy:
        return {"value": _s(_d(amount)), "from": from_ccy, "to": to_ccy, "rate": "1", "status": "IDENTITY"}
    if rate is None or rate_date is None or not rate_source:
        raise DeltaRefusal("FX_RATE_REQUIRED", "a dated rate and its source are required; no implicit or latest rate is used")
    date.fromisoformat(rate_date)
    r = _d(rate, "rate")
    if r <= 0:
        raise DeltaRefusal("FX_RATE_INVALID", rate)
    a = _d(amount)
    with localcontext() as ctx:
        if not ctx.traps[Rounded]:                  # R0338-IR-07: under the exact contract (a trapping context) the contract's own precision
            ctx.prec = PREC                         # stands: a terminating product is computed exactly; only a non-terminating one refuses
        v = a * r if convention == "to_per_from" else a / r
    return {"value": _s(v), "from": from_ccy, "to": to_ccy, "rate": rate, "rate_date": rate_date, "rate_source": rate_source, "convention": convention,
            "status": "DERIVED", "note": "period-average vs period-end rate choice is the reviewer's; it is recorded, not inferred"}


def share_bridge(opening: str, movements: list[dict], *, period_start: str, period_end: str, contingent: list[dict] | None = None) -> dict:
    """movements: [{kind: issued|repurchased, shares, date|None}]. contingent: Obligation.contingent_shares dicts (+ id)."""
    o = _d(opening, "opening"); end = o; dated = True
    for m in movements:
        s = _d(m["shares"], "shares")
        if m["kind"] not in ("issued", "repurchased"):
            raise DeltaRefusal("SHARE_MOVEMENT_KIND", m["kind"])
        end = money.exact(lambda e=end, x=s, k=m["kind"]: e + x if k == "issued" else e - x)
        dated = dated and bool(m.get("date"))
    excluded = []; vested_added = Decimal(0)
    for c in contingent or []:
        if c.get("vested"):
            vested_added = money.exact(lambda v=vested_added, x=_d(c["max_shares"]): v + x)
        else:
            excluded.append({"id": c.get("id"), "max_shares": c["max_shares"], "conditions": c.get("conditions"), "status": "CONDITIONAL_EXCLUDED"})
    end = money.exact(lambda: end + vested_added)
    if end <= 0:
        raise DeltaRefusal("NONPOSITIVE_SHARES", _s(end))
    wavg = None
    if dated:
        ps, pe = date.fromisoformat(period_start), date.fromisoformat(period_end); days = Decimal((pe - ps).days + 1)
        with localcontext() as ctx:
            ctx.prec = PREC
            acc = o * days
            for m in movements:
                d = date.fromisoformat(m["date"]); rem = Decimal((pe - d).days + 1); s = Decimal(m["shares"])
                acc += (s if m["kind"] == "issued" else -s) * rem
            wavg = acc / days
    return {"opening": _s(o), "period_end": _s(end), "weighted_average": _s(wavg), "weighted_average_status": "DERIVED" if wavg is not None else "UNKNOWN (an undated movement)",
            "contingent_excluded": excluded, "vested_contingent_added": _s(vested_added), "unit": "million_shares",
            "note": "period-end and weighted-average shares are different quantities; conditional grants are excluded until vested"}
