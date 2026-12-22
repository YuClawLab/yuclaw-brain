"""The canonical three-year cash bridge. Pure functions over assumption slots; Decimal only; UNKNOWN propagates.

Cash measure (per year):  cash_after_committed_uses = operating_cash_before_interest − capex − cash_interest − mandatory_principal
It is cash available after committed uses — not accounting FCF, not intrinsic value, not legally distributable cash.
Interest is subtracted exactly once (the operating-cash slot is BEFORE interest by contract). Mandatory principal is
shown separately and never netted into interest. Financing (debt drawdowns, equity proceeds) and distributions
(dividends, buybacks) are explicit slots; a negative ending cash or a shortfall against minimum liquidity is reported
as an UNRESOLVED funding gap — it is never filled by implied borrowing or implied share issuance.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_EVEN, localcontext

from v8.workbench import money
from v9.delta.contracts import DeltaRefusal, MONEY_UNIT, SHARE_UNIT

CALCULATOR = "v9.delta.model/1"
YEARS = ("Y1", "Y2", "Y3")
PRECISION = 28          # quotients (per-share values, ratios) are shown to 28 significant digits; sums and differences are exact

# slot name → (unit, may_be_negative)
MONEY_SLOTS = {"operating_cash_before_interest": True, "capex": False, "cash_interest": False, "mandatory_principal": False,
               "debt_drawdown": False, "equity_proceeds": False, "dividends": False, "buybacks": False, "minimum_liquidity": False}
SHARE_SLOTS = {"shares_diluted_period_end": False, "shares_weighted_average": False, "shares_issued": False}
OPTIONAL_SLOTS = ("shares_weighted_average",)      # every other slot must be present explicitly (a value or an explicit UNKNOWN)
GLOBAL_SLOTS = ("opening_cash",)
REQUIRED_YEAR_SLOTS = tuple(s for s in list(MONEY_SLOTS) + list(SHARE_SLOTS) if s not in OPTIONAL_SLOTS)
OUTPUTS = ("cash_after_committed_uses", "cash_per_diluted_share", "cash_per_weighted_share", "distributions", "retained_cash_after_distributions",
           "net_financing", "opening_cash", "ending_cash", "funding_gap_vs_minimum_liquidity")
MONEY_OUTPUTS = {o for o in OUTPUTS if "per_" not in o}


def slot_unit(slot: str) -> str:
    name = slot.split(".", 1)[1] if "." in slot else slot
    if name == "opening_cash" or name in MONEY_SLOTS:
        return MONEY_UNIT
    if name in SHARE_SLOTS:
        return SHARE_UNIT
    raise DeltaRefusal("UNKNOWN_SLOT", slot)


def _dec(s: str | None) -> Decimal | None:
    return None if s is None else money.parse_amount(s, "value")


def _dec_out(s: str | None) -> Decimal | None:
    """Computed outputs may carry up to 28 significant digits (quotients); they are read back with Decimal directly."""
    if s is None:
        return None
    d = Decimal(s)
    if not d.is_finite():
        raise DeltaRefusal("NONFINITE_OUTPUT", s)
    return d


def _fmt(d: Decimal) -> str:
    d = d.normalize() if d != 0 else Decimal(0)
    return format(d, "f")


def slots_by_name(assumptions: dict) -> dict:
    """{slot: assumption-core} with unit checks and sign checks. Refuses duplicate slots, wrong units and negatives
    where the slot is unsigned. Unknown values stay None."""
    out: dict = {}
    for aid, a in assumptions.items():
        slot = a["slot"]
        if slot in out:
            raise DeltaRefusal("DUPLICATE_SLOT", f"{slot} bound twice ({out[slot]['assumption_id']}, {aid})")
        name = slot.split(".", 1)[1] if "." in slot else slot
        if name not in MONEY_SLOTS and name not in SHARE_SLOTS and name not in GLOBAL_SLOTS:
            raise DeltaRefusal("UNKNOWN_SLOT", slot)
        expected = slot_unit(slot)
        if a["unit"] != expected:
            raise DeltaRefusal("UNIT_MISMATCH", f"{slot}: {a['unit']} given, {expected} required")
        if expected == MONEY_UNIT and a.get("currency") != "USD":
            raise DeltaRefusal("CURRENCY_MISMATCH", f"{slot}: USD required for a USD_million slot (got {a.get('currency')!r}); convert with a dated FX rate first")
        if "." in slot:
            year = slot.split(".", 1)[0]
            if a["period"] is not None and not a["period"].endswith(year) and year not in a["period"]:
                pass   # the period label is a human label; the slot prefix is the model's own year index — checked by the revision builder
        v = _dec(a["value"])
        if v is not None:
            signed = MONEY_SLOTS.get(name, False) if name in MONEY_SLOTS else False
            if v < 0 and not signed:
                raise DeltaRefusal("NEGATIVE_UNSIGNED_INPUT", f"{slot} = {a['value']}")
            if name in ("shares_diluted_period_end", "shares_weighted_average") and v <= 0:
                raise DeltaRefusal("NONPOSITIVE_SHARES", slot)
        out[slot] = dict(a, assumption_id=aid)
    return out


def check_completeness(slots: dict) -> list[str]:
    """Every required slot of every year must be bound — to a value or to an explicit UNKNOWN. Nothing is implied."""
    missing = []
    for y in YEARS:
        for s in REQUIRED_YEAR_SLOTS:
            if f"{y}.{s}" not in slots:
                missing.append(f"{y}.{s}")
    if "opening_cash" not in slots:
        missing.append("opening_cash")
    return missing


class _V:
    """A computed value with provenance: value (Decimal|None), status DERIVED|UNKNOWN, dependencies and the unknown inputs."""
    __slots__ = ("value", "deps", "unknown")

    def __init__(self, value, deps, unknown):
        self.value, self.deps, self.unknown = value, list(deps), list(unknown)

    def json(self, unit):
        return {"value": None if self.value is None else _fmt(self.value), "status": "UNKNOWN" if self.value is None else "DERIVED",
                "unit": unit, "depends_on": self.deps, "unknown_inputs": self.unknown}


def _inp(slots, key) -> _V:
    a = slots.get(key)
    v = _dec(a["value"]) if a else None
    return _V(v, [key], [] if v is not None else [key])


def _add(*xs: _V) -> _V:
    deps = [d for x in xs for d in x.deps]; unk = [u for x in xs for u in x.unknown]
    if unk:
        return _V(None, deps, unk)
    return _V(money.exact(lambda: sum((x.value for x in xs), Decimal(0))), deps, [])


def _sub(a: _V, *bs: _V) -> _V:
    deps = a.deps + [d for b in bs for d in b.deps]; unk = a.unknown + [u for b in bs for u in b.unknown]
    if unk:
        return _V(None, deps, unk)
    total = a.value
    for b in bs:
        total = money.exact(lambda t=total, bv=b.value: t - bv)
    return _V(total, deps, [])


def _div(a: _V, b: _V) -> _V:
    deps = a.deps + b.deps; unk = a.unknown + b.unknown
    if unk:
        return _V(None, deps, unk)
    with localcontext() as ctx:
        ctx.prec = PRECISION
        return _V(a.value / b.value, deps, [])


def compute(assumptions: dict) -> dict:
    """assumptions: {assumption_id: Assumption record or core}. Returns the outputs object stored on a ModelRevision."""
    slots = slots_by_name(assumptions)
    missing = check_completeness(slots)
    if missing:
        raise DeltaRefusal("INCOMPLETE_MODEL", "unbound slots (bind a value or an explicit UNKNOWN): " + ", ".join(missing))
    years = {}; unknown_outputs = []
    opening = _inp(slots, "opening_cash")
    for y in YEARS:
        g = lambda s: _inp(slots, f"{y}.{s}")
        oc, capex, interest, principal = g("operating_cash_before_interest"), g("capex"), g("cash_interest"), g("mandatory_principal")
        cash = _sub(oc, capex, interest, principal)
        per_share = _div(cash, g("shares_diluted_period_end"))
        per_w = _div(cash, g("shares_weighted_average")) if f"{y}.shares_weighted_average" in slots else None
        dist = _add(g("dividends"), g("buybacks"))
        retained = _sub(cash, dist)
        fin = _add(g("debt_drawdown"), g("equity_proceeds"))
        ending = _sub(_add(opening, cash, fin), dist)
        minliq = g("minimum_liquidity")
        gap_deps = ending.deps + minliq.deps; gap_unk = ending.unknown + minliq.unknown
        if gap_unk:
            gap = _V(None, gap_deps, gap_unk)
        else:
            short = money.exact(lambda: minliq.value - ending.value)
            gap = _V(short if short > 0 else Decimal(0), gap_deps, [])
        out = {"cash_after_committed_uses": cash.json(MONEY_UNIT), "cash_per_diluted_share": per_share.json("USD"),
               "cash_per_weighted_share": per_w.json("USD") if per_w else {"value": None, "status": "NOT_PROVIDED", "unit": "USD", "depends_on": [], "unknown_inputs": []},
               "distributions": dist.json(MONEY_UNIT), "retained_cash_after_distributions": retained.json(MONEY_UNIT),
               "net_financing": fin.json(MONEY_UNIT), "opening_cash": opening.json(MONEY_UNIT), "ending_cash": ending.json(MONEY_UNIT),
               "funding_gap_vs_minimum_liquidity": dict(gap.json(MONEY_UNIT), resolution="UNRESOLVED" if (gap.value is None or gap.value > 0) else "NONE",
                                                        note="a gap is reported, never filled by implied financing")}
        for k, v in out.items():
            if v["status"] == "UNKNOWN":
                unknown_outputs.append(f"{y}.{k}")
        years[y] = out
        opening = _V(ending.value, [f"{y}.ending_cash"], ending.unknown)
    return {"calculator": CALCULATOR, "precision_note": f"sums and differences exact; quotients to {PRECISION} significant digits",
            "cash_measure": "operating cash before interest − capex − cash interest − mandatory principal; not FCF, not intrinsic value, not distributable cash",
            "years": years, "unknown_outputs": unknown_outputs, "not_a_valuation": True}


def operating_cash_hurdle(assumptions: dict, year: str, target_per_share: str) -> dict:
    """Operating cash (before interest) required in `year` to reach `target_per_share`, holding every other input of that
    year fixed. A conditional threshold, not a probability and not a forecast."""
    if year not in YEARS:
        raise DeltaRefusal("UNKNOWN_YEAR", year)
    slots = slots_by_name(assumptions)
    target = money.parse_amount(target_per_share, "target_per_share")
    g = lambda s: _inp(slots, f"{year}.{s}")
    shares, capex, interest, principal, oc = g("shares_diluted_period_end"), g("capex"), g("cash_interest"), g("mandatory_principal"), g("operating_cash_before_interest")
    unk = shares.unknown + capex.unknown + interest.unknown + principal.unknown
    if unk:
        return {"year": year, "target_per_share_usd": _fmt(target), "required_operating_cash_usd_million": None, "gap_usd_million": None,
                "status": "UNKNOWN", "unknown_inputs": unk, "probability_of_attainment": "NOT_ESTIMATED"}
    required = money.exact(lambda: target * shares.value + capex.value + interest.value + principal.value)
    gap = None if oc.value is None else money.exact(lambda: required - oc.value)
    return {"year": year, "target_per_share_usd": _fmt(target), "required_operating_cash_usd_million": _fmt(required),
            "current_operating_cash_usd_million": None if oc.value is None else _fmt(oc.value),
            "gap_usd_million": None if gap is None else _fmt(gap), "status": "DERIVED" if gap is not None else "PARTIAL",
            "other_inputs_held_constant": True, "probability_of_attainment": "NOT_ESTIMATED", "is_forecast": False}


def relative_change(old: Decimal, new: Decimal, decimals: int = 4) -> dict:
    if old == 0:
        return {"value_percent": None, "status": "UNDEFINED_ZERO_BASE"}
    with localcontext() as ctx:
        ctx.prec = PRECISION
        frac = (new - old) / old
        pct = (frac * 100).quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_EVEN)
    return {"value_percent": format(pct, "f"), "rounding": f"ROUND_HALF_EVEN to {decimals} decimals (display only); amounts are exact", "status": "DERIVED"}


def compare(before_outputs: dict, after_outputs: dict) -> dict:
    """Per-year, per-output delta between two computed output objects. A sensitivity of the model to its inputs — not a
    causal claim about the company and not a probability."""
    eff = {}
    for y in YEARS:
        row = {}
        for k in OUTPUTS:
            b = before_outputs["years"][y][k]; a = after_outputs["years"][y][k]
            bv, av = _dec_out(b["value"]), _dec_out(a["value"])
            if bv is None or av is None:
                st = "NOT_PROVIDED" if b["status"] == a["status"] == "NOT_PROVIDED" else "UNKNOWN"
                row[k] = {"before": b["value"], "after": a["value"], "delta": None, "status": st, "unit": a["unit"]}
                continue
            with localcontext() as ctx:
                ctx.prec = PRECISION
                d = av - bv
            row[k] = {"before": _fmt(bv), "after": _fmt(av), "delta": _fmt(d), "unit": a["unit"], "status": "DERIVED", "relative": relative_change(bv, av)}
        eff[y] = row
    return {"years": eff, "interpretation": "sensitivity of model outputs to the proposed inputs; not a probability, forecast or causal effect"}
