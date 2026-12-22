"""Scenario workspace over a financing CASE (deterministic Decimal arithmetic; no model, no network).

A case holds sourced inputs (dated share observations, scheduled principal by period, convertibles, cash interest by
period, reported cash) and EMPTY customer slots (operating cash before interest, capex). A scenario holds only
assumptions. run(case, scenario) produces:
  waterfall   per window year: operating cash before interest − capex − cash interest − principal = cash after
              obligations, and per scenario share; a year whose inputs are missing is UNAVAILABLE and names them
              (never zero, never filled by implied financing);
  timeline    per obligation: opening, scheduled, put, converted (shares / cash), matured, closing — by period;
  shares      dated observations, the constructed baseline, conversion shares, capped-call offset, issuance, and two
              distinct dilution measures (increase over the old count; ownership given up by existing holders);
  settlement  physical / cash / combination comparison per convertible (needs a share price, else UNAVAILABLE);
  breakeven   operating cash needed for a target cash per share (hurdle) and the gap to the input, per year.
Scenarios are saved in an append-only, digest-chained journal (save / duplicate / history / reopen / compare); reopen
recomputes and refuses to present a result whose digest no longer matches unless it says why."""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import pathlib
import re
from contextlib import contextmanager
import contextvars
from decimal import Decimal as D, Inexact, InvalidOperation, Rounded, localcontext
from fractions import Fraction

from v9.delta.contracts import DeltaRefusal
from v9.delta.textsafe import non_ascii_digit as _nad, has_suspicious as _sus
from v9.delta.store import now_ts, validate_root

CASE_SCHEMA = "yuclaw.delta.financing-case/1"
SCENARIO_SCHEMA = "yuclaw.delta.scenario/1"
SCENARIO_SCHEMA_EXACT = "yuclaw.delta.scenario/2"          # R03-34 W01: a saved scenario under the full exact contract (exact-2): run, comparison, attribution,
                                                           # sensitivity, print and workbook export of it are exact; recorded scenario/1 records replay as recorded
SCENARIO_SCHEMA_TYPED = "yuclaw.delta.scenario/3"           # R03-37 W01: scenario/2 + converted money and share scales; used only when the case states two different scales
PREC = 28
INTEREST_CASES = ("reference", "low", "high", "contract")
UNAVAILABLE = "UNAVAILABLE"


def _d(x, field, *, allow_none=True):
    if x is None or (isinstance(x, str) and x.strip() == ""):
        if allow_none:
            return None
        raise DeltaRefusal("SCENARIO_INPUT", f"{field}: required")
    if _nad(str(x)) or _sus(str(x)):                                         # R03-17a: ASCII digits only; no invisible character in an amount
        raise DeltaRefusal("SCENARIO_INPUT", f"{field}: write the number with ASCII digits 0-9")
    if _EXACT.get() == PRECISION_FULL and isinstance(x, (str, Fraction)) and (isinstance(x, Fraction) or _RAT.match(x)):
        return q(x)                                     # R03-33: an exact rational input (e.g. a solved value) under the full exact contract
    try:
        v = D(str(x).replace(",", "").strip())
    except Exception:                                   # noqa: BLE001
        raise DeltaRefusal("SCENARIO_INPUT", f"{field}: not a number") from None
    if not v.is_finite() or (v != 0 and not -MAX_EXP <= v.adjusted() <= MAX_EXP):
        raise DeltaRefusal("SCENARIO_INPUT", f"{field}: not finite")
    return q(v) if _EXACT.get() == PRECISION_FULL else v


# R03-32 W01: the exact calculation contract (yuclaw.calc-precision/exact-1). Inside exact_calc() — entered only by an engine run whose
# record carries the versioned exact contract (fplan semantics/4, thesis spec/2) — s() writes the exact value (no quantization) and the
# Decimal context traps any inexact or rounded operation, so a non-terminating or over-long intermediate refuses instead of rounding.
# Outside it (every legacy record and every other engine) s() keeps its recorded 6-decimal behaviour byte for byte.
PRECISION_EXACT = "yuclaw.calc-precision/exact-1"
PRECISION_LEGACY = "LEGACY_6DP"
EXACT_PREC = 120
_EXACT = contextvars.ContextVar("yuclaw_exact_calc", default=False)


def exact_active() -> bool:
    return bool(_EXACT.get())


@contextmanager
def exact_calc():
    """Run a block under the exact contract: exact serialization and a Decimal context that refuses inexact operations."""
    tok = _EXACT.set(PRECISION_EXACT)
    try:
        with localcontext() as c:
            c.prec = EXACT_PREC; c.traps[Inexact] = True; c.traps[Rounded] = True
            yield
    finally:
        _EXACT.reset(tok)


def exact_str(v) -> str | None:
    """The exact canonical decimal string of a terminating value (Decimal, int or terminating Fraction); never rounds."""
    if v is None:
        return None
    if isinstance(v, Fraction):
        d_ = v.denominator
        for p_ in (2, 5):
            while d_ % p_ == 0:
                d_ //= p_
        if d_ != 1:
            raise DeltaRefusal("CALC_PRECISION", f"{v.numerator}/{v.denominator} has no terminating decimal form; nothing was rounded")
        with localcontext() as c:
            c.prec = EXACT_PREC; c.traps[Inexact] = True; c.traps[Rounded] = True
            v = D(v.numerator) / D(v.denominator)
    d = D(v)
    return format(d.normalize(), "f") if d != 0 else "0"


# R03-33 W01: the FULL exact contract (yuclaw.calc-precision/exact-2), carried by thesis spec/3. Inside exact_full() the annual financing-case
# engine and every thesis consumer compute with exact rationals (fractions.Fraction): N() builds numbers, num()/q() parse result strings, and s()
# writes the exact value — a terminating value as its exact decimal, a non-terminating one (a per-share value, a linear day fraction) as the
# reduced rational 'p/q'. Nothing is quantized, no tolerance is applied, and a Decimal operation that would round refuses (trapped context).
# exact-1 (R03-32: funding plans semantics/4, the spec/2 dated check) keeps its decimal-only rule; legacy keeps its recorded 6 decimals.
PRECISION_FULL = "yuclaw.calc-precision/exact-2"
_RAT = re.compile(r"^\s*(-?[0-9]+)\s*/\s*([0-9]+)\s*$")


def full_active() -> bool:
    return _EXACT.get() == PRECISION_FULL


@contextmanager
def exact_full():
    """Run a block under the full exact contract (exact-2): rational arithmetic, exact serialization ('p/q' when non-terminating)."""
    tok = _EXACT.set(PRECISION_FULL)
    try:
        with localcontext() as c:
            c.prec = EXACT_PREC; c.traps[Inexact] = True; c.traps[Rounded] = True
            yield
    finally:
        _EXACT.reset(tok)


@contextmanager
def legacy_calc():
    """R03-33: a recorded (legacy / dated-only) question evaluated while a full exact block is active computes under its OWN recorded rules:
    the contract flag is cleared and the default Decimal context (28 digits, untrapped rounding) is restored for the block."""
    import decimal as _dec
    tok = _EXACT.set(False)
    try:
        with localcontext(_dec.DefaultContext.copy()):
            yield
    finally:
        _EXACT.reset(tok)


def is_rational_str(v) -> bool:
    return isinstance(v, str) and bool(_RAT.match(v))


MAX_EXP = 200


def q(v) -> Fraction | None:
    """The exact rational value of a number or an exact numeric string (decimal or 'p/q'); never rounds. None stays None."""
    if v is None:
        return None
    if isinstance(v, Fraction):
        return v
    if isinstance(v, bool):
        raise DeltaRefusal("CALC_PRECISION", "a boolean is not an amount")
    if isinstance(v, (int, D)):
        return Fraction(v)
    if isinstance(v, float):
        raise DeltaRefusal("CALC_PRECISION", "a binary floating-point value is not an exact amount")
    m = _RAT.match(str(v))
    if m:
        if int(m.group(2)) == 0:
            raise DeltaRefusal("CALC_PRECISION", "a rational amount has a zero denominator")
        return Fraction(int(m.group(1)), int(m.group(2)))
    d_ = D(str(v).replace(",", "").strip())
    if d_.is_finite() and d_ != 0 and not -MAX_EXP <= d_.adjusted() <= MAX_EXP:                # R03-37: 1e1000000 would be expanded digit by digit
        raise DeltaRefusal("CALC_PRECISION", "the amount is too large or too small to calculate with")
    return Fraction(d_)


def num(v):
    """Parse a result value exactly. Under exact_full(): a Fraction. Otherwise a Decimal for a decimal string (the recorded behaviour) and a
    Fraction for an exact rational 'p/q' (which Decimal cannot hold)."""
    if v is None:
        return None
    if full_active() or is_rational_str(v) or isinstance(v, Fraction):
        return q(v)
    return D(v) if isinstance(v, D) else D(str(v))


def N(x):
    """Number constructor of the active contract: Fraction under exact_full(), Decimal otherwise (legacy and exact-1 unchanged)."""
    return q(x) if full_active() else D(x)


def xs(v) -> str | None:
    """Exact canonical string in any mode: a terminating value as its exact decimal, a non-terminating rational as reduced 'p/q'."""
    if v is None:
        return None
    f = q(v); d_ = f.denominator
    for p_ in (2, 5):
        while d_ % p_ == 0:
            d_ //= p_
    if d_ != 1:
        return f"{f.numerator}/{f.denominator}"
    return exact_str(f)


def xdiff(a, b) -> str | None:
    """Exact a − b of two result values as an exact string (None when either is missing)."""
    return None if a is None or b is None else xs(q(a) - q(b))


def s(v, n=6):
    """Decimal → canonical string (None stays None); used for every result value so digests are stable.
    Legacy (recorded) behaviour: quantized to n decimals. Under exact_calc(): the exact value (R03-32). Under exact_full(): xs() (R03-33)."""
    if v is None:
        return None
    if _EXACT.get() == PRECISION_FULL:
        return xs(v)
    if _EXACT.get():
        return exact_str(v)
    q = D(v).quantize(D(1).scaleb(-n))
    return format(q.normalize() if q != 0 else D(0), "f")


def digest(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def period_of(case, year: str) -> str:
    for p in case["periods"]:
        if p["from"] <= year <= p.get("to", p["from"]):
            return p["key"]
    raise DeltaRefusal("CASE", f"year {year} is in no period")


def check_case(case: dict) -> dict:
    if case.get("schema") != CASE_SCHEMA:
        raise DeltaRefusal("CASE", "not a financing case")
    keys = [p["key"] for p in case["periods"]]
    if len(set(keys)) != len(keys):
        raise DeltaRefusal("CASE", "duplicate period")
    for y in case["window_years"]:
        p = next((p for p in case["periods"] if p["key"] == y), None)
        if p is None or p["from"] != p.get("to", p["from"]):
            raise DeltaRefusal("CASE", f"window year {y} must be a single-year period")
    for o in case["obligations"]:
        if o["kind"] == "scheduled" and set(o["schedule"]) - set(keys):
            raise DeltaRefusal("CASE", f"{o['key']}: schedule period not in case")
        if o["kind"] == "convertible" and not o.get("maturity"):
            raise DeltaRefusal("CASE", f"{o['key']}: convertible without maturity")
    return case


def validate_scenario(case: dict, a: dict) -> dict:
    """Assumptions only. Unknown keys are refused so a typo cannot silently do nothing."""
    allowed = {"issues", "option_exercised", "share_price", "interest_case", "operating_cash", "capex", "interest_override", "additional_principal",
               "share_issuance", "opening_usable_cash", "min_liquidity", "target_per_share", "window_start", "window_end",
               "eligible_project_capex", "project_release", "debt_service_release", "opening_reserved", "transfers", "schedule_variant", "distributions"}
    if "_contract" in a:                                                    # R03-33: the calculation contract marker of a spec/3 question (not an assumption)
        if a["_contract"] != PRECISION_FULL or not full_active():
            raise DeltaRefusal("SCENARIO_INPUT", "unknown calculation contract marker")
        a = {k: v for k, v in a.items() if k != "_contract"}
    extra = set(a) - allowed
    if extra:
        raise DeltaRefusal("SCENARIO_INPUT", f"unknown assumption(s): {', '.join(sorted(extra))}")
    window = list(case["window_years"])
    if a.get("window_start") or a.get("window_end"):
        singles = [p["key"] for p in case["periods"] if p["from"] == p.get("to", p["from"]) and p["key"] in case.get("window_choices", window)]
        start = a.get("window_start") or window[0]
        if start not in singles:
            raise DeltaRefusal("SCENARIO_INPUT", "window_start is not an available single-year period")
        i = singles.index(start)
        if a.get("window_end"):                                             # explicit end (thesis 'through' date); any length >= 1
            if a["window_end"] not in singles or singles.index(a["window_end"]) < i:
                raise DeltaRefusal("SCENARIO_INPUT", "window_end is not an available single-year period on or after the start")
            window = singles[i:singles.index(a["window_end"]) + 1]
        else:
            window = singles[i:i + 3]
            if len(window) < 3:
                raise DeltaRefusal("SCENARIO_INPUT", "window_start leaves fewer than three years")
    out = {"window": window, "option_exercised": bool(a.get("option_exercised", False)), "share_price": _d(a.get("share_price"), "share_price"),
           "interest_case": a.get("interest_case") or case.get("default_interest_case") or "reference", "issues": {}, "opening_usable_cash": _d(a.get("opening_usable_cash"), "opening_usable_cash"),
           "min_liquidity": _d(a.get("min_liquidity"), "min_liquidity"), "target_per_share": _d(a.get("target_per_share"), "target_per_share")}
    if a.get("schedule_variant") and a["schedule_variant"] not in (case.get("schedule_variants") or {}):
        raise DeltaRefusal("SCENARIO_INPUT", "schedule_variant is not defined for this case")
    if a.get("schedule_variant"):
        out["schedule_variant"] = a["schedule_variant"]                       # only when chosen: results saved before variants existed keep their digests
    if out["interest_case"] not in INTEREST_CASES:
        raise DeltaRefusal("SCENARIO_INPUT", "interest_case must be reference, low, high or contract")
    if out["share_price"] is not None and out["share_price"] <= 0:
        raise DeltaRefusal("SCENARIO_INPUT", "share_price must be positive")
    pkeys = {p["key"] for p in case["periods"]}
    for slot in ("operating_cash", "capex", "interest_override", "additional_principal", "share_issuance"):
        m = a.get(slot) or {}
        if set(m) - pkeys:
            raise DeltaRefusal("SCENARIO_INPUT", f"{slot}: unknown period {sorted(set(m) - pkeys)}")
        out[slot] = {y: _d(v, f"{slot}.{y}") for y, v in m.items()}
        out[slot] = {y: v for y, v in out[slot].items() if v is not None}
        if slot in ("capex", "additional_principal", "share_issuance", "interest_override") and any(v < 0 for v in out[slot].values()):
            raise DeltaRefusal("SCENARIO_INPUT", f"{slot} must not be negative")
    if a.get("distributions"):                                              # shareholder distributions (policy, not obligations); only when given
        m = a["distributions"]
        if set(m) - pkeys:
            raise DeltaRefusal("SCENARIO_INPUT", f"distributions: unknown period {sorted(set(m) - pkeys)}")
        out["distributions"] = {y: _d(v, f"distributions.{y}") for y, v in m.items() if _d(v, f"distributions.{y}") is not None}
        if any(v < 0 for v in out["distributions"].values()):
            raise DeltaRefusal("SCENARIO_INPUT", "distributions must not be negative")
    accts = {x["key"] for x in case.get("accounts", [])}
    for slot in ("eligible_project_capex", "project_release", "debt_service_release"):
        m = a.get(slot) or {}
        flat = {k: v for k, v in m.items() if not isinstance(v, dict)}; per = {k: v for k, v in m.items() if isinstance(v, dict)}   # {period: v} or {account: {period: v}}
        if set(flat) - pkeys or set(per) - accts or any(set(v) - pkeys for v in per.values()):
            raise DeltaRefusal("SCENARIO_INPUT", f"{slot}: unknown period or account")
        out[slot] = {y: _d(v, f"{slot}.{y}") for y, v in flat.items() if _d(v, f"{slot}.{y}") is not None}
        out[slot + "_acct"] = {k: {y: _d(x, f"{slot}.{k}.{y}") for y, x in v.items() if _d(x, f"{slot}.{k}.{y}") is not None} for k, v in per.items()}
        if any(v < 0 for v in out[slot].values()) or any(x < 0 for v in out[slot + "_acct"].values() for x in v.values()):
            raise DeltaRefusal("SCENARIO_INPUT", f"{slot} must not be negative")
    out["opening_reserved"] = {k: _d(v, f"opening_reserved.{k}") for k, v in (a.get("opening_reserved") or {}).items()}
    if set(out["opening_reserved"]) - accts:
        raise DeltaRefusal("SCENARIO_INPUT", "opening_reserved: unknown account")
    out["transfers"] = []
    for x in a.get("transfers") or []:
        if x.get("from") not in accts or x.get("to") not in accts or x["from"] == x["to"] or str(x.get("year")) not in pkeys:
            raise DeltaRefusal("SCENARIO_INPUT", "transfers: year, from and to must name a period and two different accounts")
        amt = _d(x.get("amount"), "transfers.amount", allow_none=False)
        if amt <= 0:
            raise DeltaRefusal("SCENARIO_INPUT", "transfers.amount must be positive")
        src = next(c for c in case["accounts"] if c["key"] == x["from"])
        if src.get("may_transfer_to") is not None and x["to"] not in src["may_transfer_to"]:
            raise DeltaRefusal("SCENARIO_INPUT", f"transfers: {x['from']} may not move funds to {x['to']} (permitted: {', '.join(src['may_transfer_to']) or 'none'})")
        out["transfers"].append({"year": str(x["year"]), "from": x["from"], "to": x["to"], "amount": amt})
    conv = {o["key"]: o for o in case["obligations"] if o["kind"] == "convertible"}
    if set(a.get("issues", {})) - set(conv):
        raise DeltaRefusal("SCENARIO_INPUT", f"unknown issue(s): {sorted(set(a.get('issues', {})) - set(conv))}")
    for k, o in conv.items():
        x = a.get("issues", {}).get(k, {})
        put, cv, settle = (_d(x.get(f), f"{k}.{f}") for f in ("put_fraction", "convert_fraction", "share_settled_fraction"))
        put = N(0) if put is None else put; cv = N(0) if cv is None else cv; settle = N(1) if settle is None else settle
        for name, val in (("put_fraction", put), ("convert_fraction", cv), ("share_settled_fraction", settle)):
            if val < 0 or val > 1:
                raise DeltaRefusal("SCENARIO_INPUT", f"{k}.{name} must be between 0 and 1")
        if put > 0 and not o.get("put_date"):
            raise DeltaRefusal("SCENARIO_INPUT", f"{k}: no holder put exists")
        if put + cv > 1:
            raise DeltaRefusal("SCENARIO_PATHS", f"{k}: put {put} + convert {cv} > 1 — the same notes cannot be both repaid and converted")
        cy = str(x.get("conversion_year") or o.get("conversion_year") or o["maturity"][:4])
        if not re.fullmatch(r"\d{4}|Y\d", cy) or cy > o["maturity"][:4]:
            raise DeltaRefusal("SCENARIO_INPUT", f"{k}: conversion year must not be after maturity")
        out["issues"][k] = {"put_fraction": put, "convert_fraction": cv, "share_settled_fraction": settle, "conversion_year": cy}
    return out


def effective_case(case: dict, assumptions: dict | None = None) -> dict:
    """The case as the selected schedule variant defines it. A variant is a named, labelled alternative reading of dated
    terms (e.g. management's dated schedule vs the contract schedule under stated commencement dates): it replaces the
    named obligations' schedules, the per-period / per-instrument interest figures it gives and debt-service reserve
    principal caps. Source facts and approval state are untouched; without a selection the case is returned unchanged."""
    key = (assumptions or {}).get("schedule_variant")
    if not key:
        return case
    v = (case.get("schedule_variants") or {}).get(key)
    if v is None:
        raise DeltaRefusal("SCENARIO_INPUT", "schedule_variant is not defined for this case")
    c = json.loads(json.dumps(case))
    for k, sched in (v.get("obligations") or {}).items():
        ob = next((o for o in c["obligations"] if o["key"] == k), None)
        if ob is None or ob["kind"] != "scheduled":
            raise DeltaRefusal("CASE", f"schedule variant {key}: {k} is not a scheduled obligation")
        ob["schedule"] = dict(sched)
    for y, cases in (v.get("interest_by_period") or {}).items():
        c["interest"]["by_period"].setdefault(y, {}).update(cases)
    for ins_, yy in (v.get("interest_by_instrument") or {}).items():
        for y, cases in yy.items():
            c["interest"].setdefault("by_instrument", {}).setdefault(ins_, {}).setdefault(y, {}).update(cases)
    for ak, pbp in (v.get("account_principal") or {}).items():
        acct = next((x for x in c.get("accounts", []) if x["key"] == ak), None)
        if acct is None:
            raise DeltaRefusal("CASE", f"schedule variant {key}: unknown account {ak}")
        acct["principal_by_period"] = dict(pbp)
    c["selected_schedule_variant"] = {"key": key, "label": v["label"], "kind": v["kind"]}
    return c


# R03-36 (R35-UNITS-01 / CODEX-R35-UNITS-01): this engine divides money by shares, adds target × shares to money and turns converted principal into
# shares. R03-37 W01: when the case states money in scale M and shares in scale S, an exact scenario converts at each of those places with the one
# factor M/S (dollars per share = money × M ÷ (shares × S)); amounts, targets and share counts keep their own units. The recorded 6-decimal contract
# never converts, so it still refuses such a case; an unreadable unit is refused under every contract and is never assumed to match.
MONEY_SCALES = {"units": 1, "thousands": 10 ** 3, "millions": 10 ** 6, "billions": 10 ** 9}
SHARE_SCALES = {"shares": 1, "thousand shares": 10 ** 3, "million shares": 10 ** 6, "billion shares": 10 ** 9}
SCALE_CHECKED = "SCALE_CHECKED"             # default: a scenario calculation (converted when exact and the scales differ)
SCALE_CONVERSION = "yuclaw.delta.scale-conversion/1"
TYPED_BY_CALLER = "TYPED_BY_CALLER"         # thesis questions: the caller reads cash and the share count and applies (or refuses) the typed scales itself
RECORDED_REPLAY = "RECORDED_REPLAY"         # reopening a saved record: the recorded arithmetic, never presented as a current answer
_UNIT_NOTE = re.compile(r"\s*\((?:fictional|fictif)\)$")     # a note that says nothing about scale


def case_scales(case: dict) -> dict:
    """{'state': MATCHED | MISMATCHED | UNKNOWN, 'unit', 'money', 'shares'} read from the case unit ('USD millions; million shares')."""
    unit = case.get("unit"); parts = [x.strip() for x in _UNIT_NOTE.sub("", unit if isinstance(unit, str) else "").split(";")]
    m = re.fullmatch(r"[A-Z]{3} (units|thousands|millions|billions)", parts[0]) if len(parts) == 2 else None
    if not m or parts[1] not in SHARE_SCALES:
        return {"state": "UNKNOWN", "unit": unit, "money": None, "shares": None}
    ms, ss = MONEY_SCALES[m.group(1)], SHARE_SCALES[parts[1]]
    return {"state": "MATCHED" if ms == ss else "MISMATCHED", "unit": unit, "money": ms, "shares": ss}


def scale_problem(case: dict, *, typed: bool = False) -> str | None:
    """Why this case cannot be calculated, or None. typed=True: under the exact contract that converts scales. The first words are stable
    (desk.REFUSAL_FR translates them)."""
    c = case_scales(case)
    if c["state"] == "MATCHED" or (typed and c["state"] == "MISMATCHED"):
        return None
    if c["state"] == "MISMATCHED":
        cur, ms = c["unit"][:3], next(k for k, v in MONEY_SCALES.items() if v == c["money"])
        sh = next(k for k, v in SHARE_SCALES.items() if v == c["money"])
        return f"money and shares use different scales ({_UNIT_NOTE.sub('', c['unit'])}); per-share amounts would be wrong under the recorded calculation, so nothing was calculated or saved. Start a new scenario (it converts the scales), or restate the case in one scale, for example '{cur} {ms}; {sh}'"
    return (f"the case unit {str(c['unit'])[:80]!r} does not state both scales clearly, so nothing was calculated or saved. "
            "Write it as currency and scale, then shares, for example 'USD millions; million shares'")


def require_scales(case: dict, *, typed: bool = False) -> None:
    why = scale_problem(case, typed=typed)
    if why:
        raise DeltaRefusal("SCENARIO_UNITS", why)


def case_dimensions(case: dict) -> dict | None:
    """The typed dimensions of a readable case: currency and the two scale factors; conversion is named only when the scales differ."""
    c = case_scales(case)
    if c["state"] == "UNKNOWN":
        return None
    return {"currency": c["unit"][:3], "money_scale": c["money"], "share_scale": c["shares"]} | ({"conversion": SCALE_CONVERSION} if c["state"] == "MISMATCHED" else {})


def _baseline(sb: dict):
    try:
        v = N(sb["baseline"]["value"])
    except (DeltaRefusal, InvalidOperation, ValueError, TypeError, KeyError, ZeroDivisionError):
        v = None
    if v is None or (full_active() and v < 0):
        raise DeltaRefusal("CASE", "the case's share count is missing, not a number or negative; nothing was calculated")
    return v


def run(case: dict, assumptions: dict | None = None, *, scales: str = SCALE_CHECKED) -> dict:
    if scales not in (SCALE_CHECKED, TYPED_BY_CALLER, RECORDED_REPLAY):
        raise DeltaRefusal("SCENARIO_UNITS", "unknown scale rule")
    if (assumptions or {}).get("_contract") == PRECISION_FULL and not full_active():
        with exact_full():                                                  # R03-33: assumptions of a spec/3 question run under exact-2
            return run(case, assumptions, scales=scales)
    dims = None
    if scales == SCALE_CHECKED:
        require_scales(case, typed=full_active())
        if case_scales(case)["state"] == "MISMATCHED":
            dims = case_dimensions(case)
    cv = Fraction(dims["money_scale"], dims["share_scale"]) if dims else None     # money scale ÷ share scale; None = same scale (no operation at all)
    up = (lambda v: v) if cv is None else (lambda v: v * cv)                       # money-scale quantity per dollar price → share scale
    down = (lambda v: v) if cv is None else (lambda v: v / cv)                     # share-scale quantity × dollar price → money scale
    base_digest = digest(case); case = effective_case(case, assumptions)
    check_case(case)
    a = validate_scenario(case, assumptions or {})
    with localcontext() as ctx:
        if not full_active():                                                # R03-33: exact-2 computes with Fractions in the trapped exact context
            ctx.prec = PREC
        pkeys = [p["key"] for p in case["periods"]]
        cash_principal = {k: N(0) for k in pkeys}; timeline = []; issues = []
        for o in case["obligations"]:
            row = {"key": o["key"], "label": o["label"], "kind": o["kind"], "opening": s(N(o.get("opening_principal") or 0)), "periods": {}}
            if o["kind"] == "scheduled":
                bal = N(o["opening_principal"])
                for k in pkeys:
                    amt = N(o["schedule"].get(k, 0)); cash_principal[k] += amt
                    row["periods"][k] = {"opening": s(bal), "scheduled": s(amt), "closing": s(bal - amt)}; bal -= amt
                row["closing"] = s(bal); row["basis"] = o.get("basis", ""); timeline.append(row); continue
            x = a["issues"][o["key"]]
            principal = N(o["principal"]) + (N(o.get("option_principal") or 0) if a["option_exercised"] else N(0))
            rate = N(o["conversion_rate_per_1000"]); K = N(1000) / rate
            put_cash = principal * x["put_fraction"]; conv_p = principal * x["convert_fraction"]; held = principal - put_cash - conv_p
            sh = up(conv_p * x["share_settled_fraction"] * rate / 1000); cash_conv = conv_p * (1 - x["share_settled_fraction"])
            off = N(0)
            if a["share_price"] is not None and o.get("capped_call_cap") and sh > 0:
                P = a["share_price"]; cap = N(o["capped_call_cap"]); off = sh * max(N(0), min(P, cap) - K) / P
            events = {}
            def ev(year, field, amt):
                k = period_of(case, year); events.setdefault(k, {}); events[k][field] = events[k].get(field, N(0)) + amt
            if put_cash:
                ev(o["put_date"][:4], "put", put_cash); cash_principal[period_of(case, o["put_date"][:4])] += put_cash
            if held:
                ev(o["maturity"][:4], "matured", held); cash_principal[period_of(case, o["maturity"][:4])] += held
            if conv_p:
                ev(x["conversion_year"], "converted_shares", conv_p * x["share_settled_fraction"])
            if cash_conv:
                ev(x["conversion_year"], "converted_cash", cash_conv); cash_principal[period_of(case, x["conversion_year"])] += cash_conv
            bal = principal
            for k in pkeys:
                e = events.get(k, {}); out_ = sum(e.values(), N(0))
                row["periods"][k] = {"opening": s(bal)} | {f: s(v) for f, v in e.items()} | {"closing": s(bal - out_)}; bal -= out_
            row.update(opening=s(principal), closing=s(bal), put_date=o.get("put_date"), maturity=o["maturity"], basis=o.get("basis", "")); timeline.append(row)
            issues.append({"issue": o["key"], "label": o["label"], "principal": principal, "put_cash": put_cash, "converted_principal": conv_p, "share_settled_shares": sh,
                           "cash_settled_principal": cash_conv, "held_to_maturity_cash": held, "conversion_price": K, "capped_call_offset_shares": off,
                           "conversion_period": period_of(case, x["conversion_year"]), "gross_conversion_exposure_shares": up(principal * rate / 1000), "rate": rate, "cap": o.get("capped_call_cap"),
                           # notes still outstanding after the put and any modelled conversion: only these can still convert (a repurchased tranche cannot)
                           "conditional_shares_remaining": up(held * rate / 1000)})
        for k, v in a["additional_principal"].items():
            cash_principal[k] += v
        # shares by period end: baseline + issuance and share-settled conversions up to that period − capped-call offset
        sb = case["shares"]; base = _baseline(sb); shares_by = {}; added = N(0); conv_cum = N(0); off_cum = N(0)
        for k in pkeys:
            added += a["share_issuance"].get(k, N(0))
            for it in issues:
                if it["conversion_period"] == k:
                    conv_cum += it["share_settled_shares"]; off_cum += it["capped_call_offset_shares"]
            shares_by[k] = base + added + conv_cum - off_cum
        new_total = added + conv_cum - off_cum
        share_bridge = {"observations": sb["observations"], "baseline": sb["baseline"], "issuance_assumed": s(added), "conversion_shares": s(conv_cum), "capped_call_offset": s(off_cum),
                        "new_shares_net": s(new_total), "after_all_events": s(base + new_total),
                        "conditional_shares_remaining": s(sum((i["conditional_shares_remaining"] for i in issues), N(0))),
                        "increase_over_old_count": s(new_total / base, 8) if base else None,
                        "ownership_given_up_by_existing_holders": s(new_total / (base + new_total), 8) if (base + new_total) else None,
                        "definitions": {"increase_over_old_count": "new shares ÷ baseline shares (how much the count grows)",
                                        "ownership_given_up_by_existing_holders": "new shares ÷ (baseline + new shares) (fraction of the company existing holders no longer own)"},
                        "by_period_end": {k: s(v) for k, v in shares_by.items()}}
        interest = {}
        for k in pkeys:
            row_ = case["interest"]["by_period"].get(k)
            if k in a["interest_override"]:
                interest[k] = {"value": a["interest_override"][k], "basis": "customer override"}
            elif row_ and row_.get(a["interest_case"]) is not None:
                interest[k] = {"value": N(row_[a["interest_case"]]), "basis": f"{a['interest_case']} case — {case['interest'].get('basis', '')}"}
            else:
                interest[k] = {"value": None, "basis": f"no {a['interest_case']} figure for this period"}
        wf = {}; cum = a["opening_usable_cash"]; cum_missing = [] if cum is not None else ["opening usable cash at the start of the window (customer input)"]
        for y in a["window"]:
            oc, cx, it, pr = a["operating_cash"].get(y), a["capex"].get(y), interest[y]["value"], cash_principal[y]
            missing = [n for n, v in (("operating cash before interest", oc), ("capex", cx), ("cash interest", it)) if v is None]
            dist = (a.get("distributions") or {}).get(y, N(0))
            after = None if missing else oc - cx - it - pr - dist
            sh_ = shares_by[y]
            row = {"operating_cash_before_interest": s(oc), "capex": s(cx), "cash_interest": s(it), "cash_interest_basis": interest[y]["basis"], "principal": s(pr),
                   "cash_after_obligations": s(after), "shares_period_end": s(sh_), "per_share": s(up(after / sh_), 6) if after is not None and sh_ else None,      # R0327-SHARES-01: no ratio over a zero share count
                   "status": "DERIVED" if not missing else UNAVAILABLE, "missing": missing}
            if "distributions" in a:
                row["distributions"] = s(dist)
            if after is not None and not cum_missing:
                cum += after; row["closing_usable_cash"] = s(cum)
                if a["min_liquidity"] is not None:
                    gap = a["min_liquidity"] - cum
                    row["funding_gap_vs_minimum"] = s(gap if gap > 0 else N(0)); row["funding_gap_resolution"] = "UNRESOLVED" if gap > 0 else "NONE"
            else:
                cum_missing = cum_missing or missing
                row["closing_usable_cash"] = None; row["closing_missing"] = list(dict.fromkeys(cum_missing + missing))
            if a["target_per_share"] is not None and cx is not None and it is not None:
                need = down(a["target_per_share"] * sh_) + cx + it + pr + dist
                row["hurdle_operating_cash"] = s(need); row["hurdle_gap"] = s(need - oc) if oc is not None else None
            wf[y] = row
        sched = {k: sum((N(o["schedule"].get(k, 0)) for o in case["obligations"] if o["kind"] == "scheduled"), N(0)) + a["additional_principal"].get(k, N(0)) for k in pkeys}
        accounts = _accounts(case, a, wf, sched) if case.get("accounts") else None
        settlement = []
        for it in issues:
            conv_sh = up(it["principal"] * it["rate"] / 1000); P = a["share_price"]
            r = {"issue": it["issue"], "label": it["label"], "principal_if_all_converted": s(it["principal"]), "conversion_price": s(it["conversion_price"]), "capped_call_cap": it["cap"],
                 "physical": {"cash": "0", "shares": s(conv_sh)}}
            if P is None:
                r["cash"] = r["combination"] = {"status": UNAVAILABLE, "missing": ["share price at conversion"]}
            else:
                value = down(conv_sh * P)
                r["cash"] = {"cash": s(value), "shares": "0"}
                r["combination"] = {"cash": s(min(value, it["principal"])), "shares": s(up(max(N(0), value - it["principal"]) / P))}
                r["in_the_money"] = P > it["conversion_price"]
            settlement.append(r)
        res = {"schema": "yuclaw.delta.scenario-result/1", "entity": case["entity"], "case_digest": base_digest, "assumptions": _jsonable(a),
               "window": a["window"], "waterfall": wf, "cash_principal_by_period": {k: s(v) for k, v in cash_principal.items()},
               "interest_by_period": {k: {"value": s(v["value"]), "basis": v["basis"]} for k, v in interest.items()},
               "timeline": timeline, "issues": [_jsonable(i) for i in issues], "shares": share_bridge, "settlement": settlement, "accounts": accounts,
               "reported_cash": case.get("cash"), "limitations": case.get("limitations", [])}
        if case.get("selected_schedule_variant"):
            res["schedule_variant"] = case["selected_schedule_variant"]
        if full_active():                                                    # R03-33: only an exact-2 result carries the header (legacy digests unchanged)
            res["precision"] = PRECISION_FULL
        if dims:                                                              # R03-37: only a converted result carries its dimensions (every other digest is unchanged)
            res["dimensions"] = dims
        res["result_digest"] = digest({k: v for k, v in res.items() if k != "result_digest"})
        return res


def _instrument_ds(case, a, acct, y, sched):
    """Debt service an account may pay in period y: its own instrument's interest (selected interest case) plus its own
    principal if the case gives it. Accounts without an instrument cover the non-convertible scheduled debt only —
    never a convertible put or maturity."""
    ins = acct.get("instrument")
    if not ins:
        return None
    bi = ((case.get("interest") or {}).get("by_instrument") or {}).get(ins, {}).get(y, {})
    i_ = bi.get(a["interest_case"]) if bi.get(a["interest_case"]) is not None else bi.get("reference")
    p_ = (acct.get("principal_by_period") or {}).get(y, "0")
    return (N(i_) if i_ is not None else N(0)) + N(p_)


def _accounts(case, a, wf, sched=None) -> dict:
    """Funding waterfall by account. Operations pays whatever reserved accounts may not; project funds pay only ELIGIBLE
    project capex, capped by eligible amount, balance and authorized release; debt-service funds pay only secured debt
    service, capped by release and balance. Transfers move cash between accounts and cancel in the consolidated total.
    Mutates wf[y]['closing_usable_cash'] to the operations closing (the cash available for operations)."""
    keys = [x["key"] for x in case["accounts"]]; kind = {x["key"]: x["kind"] for x in case["accounts"]}
    ops = next(k for k in keys if kind[k] == "unrestricted")
    bal = {}; status = {}
    for x in case["accounts"]:
        k = x["key"]
        if k == ops:
            bal[k] = a["opening_usable_cash"]; status[k] = "customer input" if bal[k] is not None else "UNAVAILABLE: enter usable cash at window start"
        elif k in a["opening_reserved"]:
            bal[k] = a["opening_reserved"][k]; status[k] = "scenario input"
        else:
            bal[k] = N(x["opening"]["value"]); status[k] = x["opening"].get("carry_status", "ASSUMED: dated balance carried to the window start (no roll-forward)")
    rows = {}; first_gap = None; broken = None
    for y in a["window"]:
        w_ = wf[y]; row = {}
        if broken or any(w_[f] is None for f in ("operating_cash_before_interest", "capex", "cash_interest")) or bal[ops] is None:
            broken = broken or y
            rows[y] = {"status": UNAVAILABLE, "missing": w_["missing"] or ["opening usable cash"]}; wf[y]["closing_usable_cash"] = None; continue
        oc, cx, it, pr = (N(w_[f]) for f in ("operating_cash_before_interest", "capex", "cash_interest", "principal"))
        applied = {}; open_ = dict(bal); room = cx                     # total project-funded capex can never exceed capex
        tr = {k: N(0) for k in keys}
        for x in a["transfers"]:                                     # transfers (incl. hypothetical allocations) happen first in the year
            if x["year"] == y:
                tr[x["from"]] -= x["amount"]; tr[x["to"]] += x["amount"]
        for k in keys:
            if k != ops and bal[k] + tr[k] < 0:
                raise DeltaRefusal("SCENARIO_INPUT", f"{k}: transfers exceed the reserved balance in {y}")
        first_proj = next((k for k in keys if kind[k] == "project"), None); first_ds = next((k for k in keys if kind[k] == "debt_service"), None)
        acc_by = {x["key"]: x for x in case["accounts"]}; ds_left = it + (sched[y] if sched else pr)
        for k in keys:
            if kind[k] == "project":
                el = a["eligible_project_capex_acct"].get(k, {}).get(y, a["eligible_project_capex"].get(y, N(0)) if k == first_proj else N(0))
                rl = a["project_release_acct"].get(k, {}).get(y, a["project_release"].get(y, N(0)) if k == first_proj else N(0))
                applied[k] = max(N(0), min(el, room, bal[k] + tr[k], rl)); room -= applied[k]
            elif kind[k] == "debt_service":
                rl = a["debt_service_release_acct"].get(k, {}).get(y, a["debt_service_release"].get(y, N(0)) if k == first_ds else N(0))
                own = _instrument_ds(case, a, acc_by[k], y, sched)
                cap = min(own, ds_left) if own is not None else ds_left
                applied[k] = max(N(0), min(rl, bal[k] + tr[k], cap)); ds_left -= applied[k]
        proj_paid = sum((v for k, v in applied.items() if kind[k] == "project"), N(0)); ds_paid = sum((v for k, v in applied.items() if kind[k] == "debt_service"), N(0))
        for k in keys:
            if k != ops:
                bal[k] = bal[k] - applied.get(k, N(0)) + tr[k]          # other reserved kinds have no permitted use here: carried, never spent
                if bal[k] < 0:
                    raise DeltaRefusal("SCENARIO_INPUT", f"{k}: transfers/uses exceed the reserved balance in {y}")
        dist = (a.get("distributions") or {}).get(y, N(0))
        bal[ops] = bal[ops] + oc - (cx - proj_paid) - (it + pr - ds_paid) - dist + tr[ops]
        cons_open = sum(open_.values(), N(0)); cons_close = sum(bal.values(), N(0))
        assert cons_close == cons_open + oc - cx - it - pr - dist, "consolidated cash not conserved"          # transfers cancel; nothing counted twice
        row = {"open": {k: s(open_[k]) for k in keys}, "close": {k: s(bal[k]) for k in keys}, "project_funded_capex": s(proj_paid), "debt_service_funded": s(ds_paid),
               "capex_from_operations": s(cx - proj_paid), "transfers": {k: s(v) for k, v in tr.items()}, "consolidated_close": s(cons_close),
               "unrestricted_gap": s(-bal[ops]) if bal[ops] < 0 else "0", "reserved_not_available_elsewhere": s(sum((bal[k] for k in keys if k != ops), N(0))),
               "hidden_shortfall": bal[ops] < 0 and cons_close > 0, "applied": {k: s(v) for k, v in applied.items()}}
        if bal[ops] < 0 and first_gap is None:
            first_gap = y
        rows[y] = row; wf[y]["closing_usable_cash"] = s(bal[ops])
    return {"by_year": rows, "opening_status": status, "first_unrestricted_gap": first_gap, "gap_resolution": "calendar year (annual inputs; no month is implied)",
            "labels": {x["key"]: x["label"] for x in case["accounts"]}, "kinds": kind}


def _jsonable(x):
    if isinstance(x, (D, Fraction)):
        return s(x)
    if isinstance(x, dict):
        return {k: _jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_jsonable(v) for v in x]
    return x


ATTRIBUTION_METRICS = (("waterfall", "{cy}", "cash_after_obligations"), ("waterfall", "{cy}", "closing_usable_cash"), ("cash_principal_by_period", "{py}", None),
                       ("waterfall", "{py}", "cash_after_obligations"), ("waterfall", "{py}", "closing_usable_cash"), ("cash_principal_by_period", "{later}", None), ("shares", "conditional_shares_remaining", None))


def four_cases(case: dict, base: dict) -> dict:
    """A = base with the put issue held; B = A + full put; C = A + capex add in the capex year; D = B and C together.
    Effects are differences against A; interaction = (D − A) − (B − A) − (C − A), shown, never forced to zero.
    Config: case['attribution'] = {put_issue, capex_period, capex_add, put_period, later_period}."""
    cfg = case["attribution"]; k = cfg["put_issue"]
    A = json.loads(json.dumps(base)); A.setdefault("issues", {})[k] = {"put_fraction": "0", "convert_fraction": "0"}
    if cfg.get("window_start"):
        A["window_start"] = cfg["window_start"]                       # both the capex year and the put year must be in the window
    if not (A.get("capex") or {}).get(cfg["capex_period"]):
        raise DeltaRefusal("SCENARIO_INPUT", f"four-case attribution needs a capex input for {cfg['capex_period']}")
    B = json.loads(json.dumps(A)); B["issues"][k] = {"put_fraction": "1", "convert_fraction": "0"}
    C = json.loads(json.dumps(A)); C["capex"][cfg["capex_period"]] = (xs(q(C["capex"][cfg["capex_period"]]) + q(cfg["capex_add"])) if full_active()
                                                                      else str(D(C["capex"][cfg["capex_period"]]) + D(cfg["capex_add"])))      # R03-34: exact under exact-2
    Dd = json.loads(json.dumps(B)); Dd["capex"] = dict(C["capex"])
    runs = {n: run(case, x) for n, x in (("A", A), ("B", B), ("C", C), ("D", Dd))}
    rows = []
    for grp_, key, field in ATTRIBUTION_METRICS:
        key = key.format(cy=cfg["capex_period"], py=cfg["put_period"], later=cfg["later_period"])
        def get(r):
            v = r[grp_][key] if field is None else r[grp_][key].get(field)
            return None if v is None else num(v)                                     # R03-34: exact re-read under exact-2 (legacy: the recorded Decimal)
        vals = {n: get(r) for n, r in runs.items()}
        if any(v is None for v in vals.values()):
            rows.append({"metric": f"{grp_}.{key}" + (f".{field}" if field else ""), **{n: None for n in vals}, "effect_put": None, "effect_capex": None, "combined": None, "interaction": None}); continue
        eb, ec, ed = vals["B"] - vals["A"], vals["C"] - vals["A"], vals["D"] - vals["A"]
        rows.append({"metric": f"{grp_}.{key}" + (f".{field}" if field else ""), **{n: s(v) for n, v in vals.items()}, "effect_put": s(eb), "effect_capex": s(ec), "combined": s(ed), "interaction": s(ed - eb - ec)})
    return {"assumptions": {"A": A, "B": B, "C": C, "D": Dd}, "rows": rows, "config": cfg,
            "interaction_mechanism": "none in this engine unless an input couples the two changes (e.g. interest on cash or financing feedback, which are not modelled); a non-zero value is shown, not absorbed",
            "results_digest": {n: r["result_digest"] for n, r in runs.items()}}


def compare(before: dict, after: dict) -> list[dict]:
    """Flat before/after list over every numeric result the customer sees (window, principal, shares)."""
    rows = []
    def num_(v):
        return None if v is None else num(v)                                         # R03-34: exact under exact-2; Decimal as recorded otherwise
    def add(group, item, b, a_):
        bd, ad = num_(b), num_(a_)
        if isinstance(bd, Fraction) != isinstance(ad, Fraction) and bd is not None and ad is not None:       # a recorded value next to an exact fraction: compare exactly
            bd, ad = q(bd), q(ad)
        rows.append({"group": group, "item": item, "before": b, "after": a_, "change": ((xs(ad - bd) if isinstance(ad, Fraction) and not full_active() else s(ad - bd)) if (bd is not None and ad is not None) else None),
                     "changed": b != a_})
    for y in after["window"]:
        bw, aw = before["waterfall"].get(y, {}), after["waterfall"][y]
        for f in ("operating_cash_before_interest", "capex", "cash_interest", "principal", "cash_after_obligations", "shares_period_end", "per_share", "closing_usable_cash"):
            add(f"waterfall {y}", f, bw.get(f), aw.get(f))
    for k in after["cash_principal_by_period"]:
        add("principal by period", k, before["cash_principal_by_period"].get(k), after["cash_principal_by_period"][k])
    for f in ("conversion_shares", "capped_call_offset", "new_shares_net", "after_all_events", "increase_over_old_count", "ownership_given_up_by_existing_holders"):
        add("shares", f, before["shares"].get(f), after["shares"].get(f))
    return rows


def sensitivity(case: dict, assumptions: dict, x: tuple, y: tuple, output: str) -> dict:
    """Two-variable grid. x/y = (path, [values]); paths: 'capex.<period>', 'operating_cash.<period>', 'share_price',
    'issues.<key>.<put_fraction|convert_fraction|share_settled_fraction>', 'interest_override.<period>'. output: a dotted
    path into the result (e.g. 'waterfall.2028.cash_after_obligations'). Cells that cannot be computed stay UNAVAILABLE."""
    require_scales(case, typed=full_active())                               # R03-36: one refusal, not a grid of refused cells
    if len(x[1]) * len(y[1]) > 400:
        raise DeltaRefusal("SCENARIO_INPUT", "sensitivity grid limited to 400 cells")
    def setp(a, path, v):
        parts = path.split("."); cur = a
        if parts[0] not in ("capex", "operating_cash", "share_price", "issues", "interest_override", "additional_principal", "share_issuance", "opening_usable_cash"):
            raise DeltaRefusal("SCENARIO_INPUT", f"not a sensitivity variable: {path}")
        for p in parts[:-1]:
            cur = cur.setdefault(p, {})
        cur[parts[-1]] = str(v)
    def getp(r, path):
        cur = r
        for p in path.split("."):
            if not isinstance(cur, dict) or p not in cur:
                raise DeltaRefusal("SCENARIO_INPUT", f"not an output: {output}")
            cur = cur[p]
        return cur
    grid = []
    for yv in y[1]:
        line = []
        for xv in x[1]:
            a = json.loads(json.dumps(assumptions or {})); setp(a, x[0], xv); setp(a, y[0], yv)
            try:
                v = getp(run(case, a), output); line.append(v if v is not None else UNAVAILABLE)
            except DeltaRefusal as e:
                if "not an output" in str(e):
                    raise
                line.append(f"REFUSED: {e}")
        grid.append(line)
    return {"x": {"path": x[0], "values": [str(v) for v in x[1]]}, "y": {"path": y[0], "values": [str(v) for v in y[1]]}, "output": output, "grid": grid}


# ---------------------------------------------------------------- saved scenarios (append-only journal)

_SID = re.compile(r"^scn-[0-9a-f]{12}$")
_JOURNAL_NAME = re.compile(r"scenarios[A-Za-z0-9_.-]{0,60}\.jsonl")
_OTHER_JOURNAL_MAX = 20_000_000


def _supported(rec: dict) -> dict:
    """R03-40 wc (IR40-02): the record a caller is about to read, copy or extend; a version saved by a later build refuses UNSUPPORTED_VERSION
    (409) before anything is read from its payload or written."""
    from v9.delta.contracts import require_supported
    require_supported("scenario", rec.get("schema"), f"scenario {rec.get('scenario_id')} v{rec.get('version')}")
    return rec


def _envelope(r: dict) -> dict:
    """R03-40 wc: the identifying fields every scenario version carries, read only when they have the expected shape; the payload
    (assumptions, results, units) is never read."""
    def s_(k, n):
        v = r.get(k)
        return v if isinstance(v, str) and 0 < len(v) <= n and "\n" not in v else None
    v = r.get("version")
    return {"scenario_id": s_("scenario_id", 64), "version": v if isinstance(v, int) and not isinstance(v, bool) and v > 0 else None, "entity": s_("entity", 40),
            "name": s_("name", 80), "saved_at": s_("saved_at", 40), "schema": s_("schema", 80)}


def scenario_exact(rec_or_schema) -> bool:
    s_ = rec_or_schema.get("schema") if isinstance(rec_or_schema, dict) else rec_or_schema
    return s_ in (SCENARIO_SCHEMA_EXACT, SCENARIO_SCHEMA_TYPED)


def exact_schema(case: dict) -> str:
    """scenario/3 only when the case needs scale conversion; otherwise scenario/2, which earlier builds can read."""
    return SCENARIO_SCHEMA_TYPED if case_scales(case)["state"] == "MISMATCHED" else SCENARIO_SCHEMA_EXACT


def contract_run(case: dict, assumptions: dict | None, exact: bool, *, scales: str = SCALE_CHECKED) -> dict:
    """R03-34 W01: one scenario run under its contract: exact-2 for scenario/2 (and for a new unsaved scenario), the recorded 6 decimals for scenario/1."""
    if exact and not full_active():
        with exact_full():
            return run(case, assumptions, scales=scales)
    if not exact and full_active():
        with legacy_calc():
            return run(case, assumptions, scales=scales)
    return run(case, assumptions, scales=scales)


def scenario_units(case: dict) -> dict:
    parts = [x.strip() for x in str(case.get("unit") or "").split(";")]
    money = parts[0] if parts else ""
    return {"money_unit": money, "currency": money.split(" ")[0] if money else None, "money_scale": (money.split(" ", 1) + [""])[1] if money else None, "share_unit": parts[1] if len(parts) > 1 else None}


def _unit_text(x: dict) -> str:
    return "; ".join(_UNIT_NOTE.sub("", str(v)) for v in (x.get("money_unit"), x.get("share_unit")) if v)


def record_limit(case: dict, rec: dict) -> str | None:
    """Why a saved scenario may not be recalculated as it stands, or None. Its recorded figures stay; migration() converts it explicitly.
    scenario/1 records carry no unit: the case they were saved on (by digest) identifies it; otherwise the unit must be stated."""
    u = rec.get("units"); old, new = (_unit_text(u) if u else None), _unit_text(scenario_units(case))
    if not old and rec["case_digest"] != digest(case):
        return "this older scenario does not say in which unit its amounts were entered, and its case has changed. State the unit in the converted preview"
    if old and old != new:
        return f"this scenario was saved in '{old}' and the case is now stated in '{new}'; its saved amounts were not recalculated in the new unit. Preview the converted version"
    if case_scales(case)["state"] == "MISMATCHED" and rec["schema"] != SCENARIO_SCHEMA_TYPED:
        return "this scenario was saved before money and share scales were converted, so its per-share figures are wrong. Preview the converted version"
    return scale_problem(case, typed=True)


def require_current(case: dict, rec: dict) -> None:
    why = record_limit(case, rec)
    if why:
        raise DeltaRefusal("SCENARIO_UNITS", why)


_MONEY_KEYS = ("operating_cash", "capex", "interest_override", "additional_principal", "distributions", "eligible_project_capex", "project_release", "debt_service_release", "opening_usable_cash", "min_liquidity", "opening_reserved")


def convert_assumptions(a: dict, old: dict, new: dict) -> tuple[dict, list]:
    """The same physical inputs stated in another unit. Money amounts and share counts are converted by their own factor; prices per share, fractions,
    dates and choices are not amounts and stay as they are. Returns (assumptions, [{path, old, new}])."""
    if old["unit"][:3] != new["unit"][:3]:
        raise DeltaRefusal("SCENARIO_UNITS", f"the saved amounts are in {old['unit'][:3]} and the case is in {new['unit'][:3]}; a currency is never converted here")
    fm, fs = Fraction(old["money"], new["money"]), Fraction(old["shares"], new["shares"]); out = json.loads(json.dumps(a)); rows = []

    def conv(v, f, path):
        if isinstance(v, dict):
            return {k: conv(x, f, f"{path}.{k}") for k, x in v.items()}
        if v is None or str(v).strip() == "":
            return v
        n = xs(q(v) * f); rows.append({"path": path, "old": str(v), "new": n}); return n if f != 1 else v
    for k in _MONEY_KEYS:
        if k in out:
            out[k] = conv(out[k], fm, k)
    if "share_issuance" in out:
        out["share_issuance"] = conv(out["share_issuance"], fs, "share_issuance")
    for i, t in enumerate(out.get("transfers") or []):
        t["amount"] = conv(t["amount"], fm, f"transfers[{i}].amount")
    return out, rows


NAME_RULE = "scenario name: 1–80 letters, digits, spaces and . , ' ’ « » “ ” : ; ! ? ( ) & / + - — (no < > \" or invisible characters)"     # R03-52 xj

class _Fields(dict):
    """A guard's answer naming fields of the record to write (decided under the store lock), as opposed to a record already written."""


class ScenarioStore:
    """R03-34: scenario/1 records live in scenarios.jsonl (read by older builds); scenario/2 (exact) records live in their own chained journal
    scenarios_exact.jsonl, so a build that does not implement scenario/2 never finds, reopens or prints one (it refuses the id as unknown)."""
    def __init__(self, root):
        self.root = validate_root(root); self.root.mkdir(parents=True, exist_ok=True); self.path = self.root / "scenarios.jsonl"; self.path_exact = self.root / "scenarios_exact.jsonl"
        self.path_typed = self.root / "scenarios_typed.jsonl"              # R03-37: scenario/3; earlier builds never read this journal, so they cannot recalculate it wrongly

    @contextmanager
    def _locked(self):
        with open(self.root / ".lock", "a") as lf:
            fcntl.flock(lf, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lf, fcntl.LOCK_UN)

    def records(self) -> list[dict]:
        by = {p: self._records(p) for p in (self.path, self.path_exact, self.path_typed)}
        from v9.delta import history_presence as HP                             # R0340-HIST-01: a deleted journal that surviving versions show existed
        HP.check_scenarios([self.path, self.path_exact, self.path_typed], by)    # is not an empty one (nothing read in its place, nothing saved)
        return by[self.path] + by[self.path_exact] + by[self.path_typed]

    # ------------------------------------------------------------ R03-40 wc (order item 4): records this build cannot read, named instead of invisible
    def other_journals(self) -> list:
        """Scenario journals in this folder that this build does not read (a later build adds one per new version, as /2 and /3 were added)."""
        known = {self.path.name, self.path_exact.name, self.path_typed.name}
        return sorted(p for p in self.root.glob("scenarios*.jsonl") if p.name not in known and _JOURNAL_NAME.fullmatch(p.name) and p.is_file() and not p.is_symlink())

    def not_readable(self) -> list[dict]:
        """Every record this build cannot open, without interpreting it. Two states, kept apart from an absent record (which is simply not listed):
          UNSUPPORTED_VERSION  a record naming a LATER scenario version (contracts.FORMATS); only its envelope (id, version, entity, name, saved-at,
                               schema) is read, never its assumptions or results; nothing is calculated from it.
          DAMAGED              a line of such a journal that is not a whole UTF-8 JSON record, is not a scenario record of a later version, or breaks
                               the journal's digest chain (checked under the rule every scenario journal uses, when the record carries it).
        Records of a later version inside the journals this build reads are listed too (state UNSUPPORTED_VERSION, chain already checked).
        Reads only; nothing is moved, repaired or written."""
        from v9.delta.contracts import later_version
        out = []
        for r in self.records():
            if later_version("scenario", r.get("schema")):
                out.append(_envelope(r) | {"state": "UNSUPPORTED_VERSION", "journal": None, "line": None, "integrity": "CHAIN_VERIFIED"})
        for p in self.other_journals():
            raw = p.read_bytes()
            if len(raw) > _OTHER_JOURNAL_MAX:
                out.append({"state": "DAMAGED", "journal": p.name, "line": None, "reason": "TOO_LARGE_TO_INSPECT", "schema": None}); continue
            prev = "0" * 64; n = 0
            for n, line in enumerate(raw.split(b"\n"), 1):
                if not line.strip():
                    continue
                try:
                    r = json.loads(line.decode("utf-8"))
                except UnicodeDecodeError:
                    out.append({"state": "DAMAGED", "journal": p.name, "line": n, "reason": "NOT_UTF8", "schema": None}); prev = None; continue
                except ValueError:
                    out.append({"state": "DAMAGED", "journal": p.name, "line": n, "reason": "NOT_A_WHOLE_RECORD", "schema": None}); prev = None; continue
                schema = r.get("schema") if isinstance(r, dict) else None
                if not isinstance(r, dict) or not later_version("scenario", schema):
                    out.append({"state": "DAMAGED", "journal": p.name, "line": n, "reason": "NOT_A_LATER_SCENARIO_RECORD", "schema": schema if isinstance(schema, str) else None}); prev = None; continue
                if "prev" in r or "digest" in r:
                    ok = prev is not None and r.get("prev") == prev and r.get("digest") == digest({k: v for k, v in r.items() if k != "digest"})
                    if not ok:
                        out.append(_envelope(r) | {"state": "DAMAGED", "journal": p.name, "line": n, "reason": "CHAIN_BROKEN"}); prev = None; continue
                    prev = r["digest"]; integ = "CHAIN_VERIFIED"
                else:
                    integ = "NOT_CHECKED"; prev = None
                out.append(_envelope(r) | {"state": "UNSUPPORTED_VERSION", "journal": p.name, "line": n, "integrity": integ})
        return out

    def _later(self, scenario_id: str) -> list:
        return [x for x in self.not_readable() if x["state"] == "UNSUPPORTED_VERSION" and x.get("scenario_id") == scenario_id]

    def _no_later(self, scenario_id: str) -> None:
        """R03-40 wc (FX-04): every journal of the scenario counts, including one a later build added: when any of them holds a version of
        this id that this build cannot read, the scenario's latest version is not one this build may copy, extend or present as latest."""
        later = self._later(scenario_id)
        if later:
            from v9.delta.contracts import require_supported
            x = max(later, key=lambda y: (y.get("version") if isinstance(y.get("version"), int) else -1))
            require_supported("scenario", x.get("schema"), f"scenario {scenario_id} v{x.get('version') or '?'} (kept in {x.get('journal')})")

    @staticmethod
    def _split(text: str) -> tuple[list[str], str]:
        """(committed lines, unterminated tail). A record is committed when its line ends with a newline; a tail without one is what an
        interrupted append left behind (R03-38 W03)."""
        from v9.delta import jsonl_tail as JT                                    # R0338-IR-02: one record per "\n" line
        if not text or text.endswith("\n"):
            return JT.split(text), ""
        head, _, tail = text.rpartition("\n")
        return (JT.split(head) if head else []), tail

    def _records(self, path) -> list[dict]:
        if not path.exists():
            return []
        out = []; prev = "0" * 64
        lines, tail = self._split(path.read_bytes().decode("utf-8", "replace"))      # R0339-WB-JOURNAL: damaged bytes break the chain (typed), never a decode error
        for line in lines:
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except ValueError:
                raise DeltaRefusal("SCENARIO_STORE", "scenario journal chain broken") from None
            if not isinstance(r, dict) or r.get("prev") != prev or r.get("digest") != digest({k: v for k, v in r.items() if k != "digest"}):
                raise DeltaRefusal("SCENARIO_STORE", "scenario journal chain broken")
            prev = r["digest"]; out.append(r)
        t_ = self._tail_record(tail, prev)
        return out + ([t_] if t_ else [])

    @staticmethod
    def _tail_record(tail: str, prev: str) -> dict | None:
        """R03-38 W03: an unterminated last line that does not parse is an interrupted write that was never saved: it is ignored (the next append
        moves it aside). R0339-WB-JOURNAL: a last line that DOES parse is a complete record whose newline was lost (an append writes the record and
        its newline in one write, so no prefix of a record parses); it is checked like every other record, so a record that breaks the chain is
        refused (SCENARIO_STORE) instead of disappearing because it is last."""
        if not tail.strip():
            return None
        try:
            r = json.loads(tail)
        except ValueError:
            return None
        if not (isinstance(r, dict) and r.get("prev") == prev and r.get("digest") == digest({k: v for k, v in r.items() if k != "digest"})):
            raise DeltaRefusal("SCENARIO_STORE", "scenario journal chain broken")
        return r

    def _append(self, rec: dict, *, guard=None) -> dict:
        """Append one record under the store lock. guard(): run under the same lock before anything is written; it may refuse, return a record
        already written (an idempotent retry: nothing is written), the next version number of the scenario (R03-38 W03), or _Fields to set
        (a new scenario's id, R0338-IR-04)."""
        path = {SCENARIO_SCHEMA_EXACT: self.path_exact, SCENARIO_SCHEMA_TYPED: self.path_typed}.get(rec["schema"], self.path)
        with self._locked():
            if guard is not None:
                g_ = guard()
                if isinstance(g_, _Fields):
                    rec = dict(rec, **g_)                               # R0338-IR-04: id and version decided under this lock
                elif isinstance(g_, dict):
                    return g_
                if isinstance(g_, int):
                    rec = dict(rec, version=g_)
            self.records()                                              # R0340-HIST-01: refuses (nothing written) when a journal of this history is missing
            self._repair_tail(path)
            recs = self._records(path); rec = dict(rec, prev=recs[-1]["digest"] if recs else "0" * 64, seq=len(recs) + 1)
            rec["digest"] = digest(rec)
            with open(path, "a") as f:
                f.write(json.dumps(rec, sort_keys=True) + "\n"); f.flush(); os.fsync(f.fileno())
        return rec

    def _repair_tail(self, path) -> None:
        """Under the lock: complete an unterminated but valid last record with its newline, or cut an interrupted write off, so the next record
        starts on its own line. Committed records are never touched."""
        if not path.exists():
            return
        raw = path.read_bytes()
        if not raw or raw.endswith(b"\n"):
            return
        self._records(path)                                             # a broken committed chain refuses here; nothing is repaired over it
        cut = raw.rfind(b"\n") + 1; prev = "0" * 64
        lines, tail = self._split(raw.decode("ascii", "replace"))
        recs = [json.loads(x) for x in lines if x.strip()]
        if recs:
            prev = recs[-1]["digest"]
        with open(path, "r+b") as f:
            if self._tail_record(tail, prev):
                f.seek(0, 2); f.write(b"\n")
            else:                                                       # R03-38: the interrupted bytes are kept beside the journal (never deleted), as jsonl_tail does
                from v9.delta import jsonl_tail as JT
                JT.quarantine(path, cut, raw[cut:])                              # R0338-IR-06: a name of its own, never overwritten
                f.truncate(cut)
            f.flush(); os.fsync(f.fileno())

    def save(self, case: dict, name: str, assumptions: dict, *, scenario_id: str | None = None, parent: dict | None = None, note: str = "", contract: str | None = None, migration: dict | None = None,
             expect_latest: str | None = None, stale_code: str = "SCENARIO_UNITS") -> dict:
        """contract: 'exact' (scenario/2) or 'legacy' (scenario/1). Default: a NEW scenario is exact; a new version keeps the contract of the
        scenario's latest version (a recorded scenario/1 moves to scenario/2 only when contract='exact' is asked for — the migration).
        A new version identical to the latest one (same contract, case, assumptions and name) returns the latest record: no second version."""
        name = (name or "").strip()
        # R03-52 xj (R0352-XJ-SCNAME-01): French punctuation is accepted in a customer's name (« » ’ ‘ “ ” : ; ! ? — – and the no-break
        # spaces U+00A0 / U+202F used inside « »); the name is stored byte-exact. Still refused: empty, over 80 characters, markup characters
        # < > " and anything else (line breaks, invisible or bidirectional characters).
        if not name or len(name) > 80 or not re.fullmatch(r"[\w .,'’‘“”«»:;!?—–()&/+\-\u00a0\u202fàâçéèêëîïôûùüÿœÀÂÇÉÈÊËÎÏÔÛÙÜŸŒ]+", name):
            raise DeltaRefusal("SCENARIO_STORE", NAME_RULE)
        if len(note) > 400:
            raise DeltaRefusal("SCENARIO_STORE", "note too long")
        if contract not in (None, "exact", "legacy"):
            raise DeltaRefusal("SCENARIO_STORE", "contract must be exact or legacy")
        hist = self.history(scenario_id) if scenario_id else []
        if hist:
            _supported(hist[-1])                                       # R03-40 wc (IR40-02): never a new version on top of a later-build version
        if scenario_id:
            self._no_later(scenario_id)                                 # R03-40 wc (FX-04): nor beside one kept in a journal of its own
        exact = (contract == "exact") if contract else (scenario_exact(hist[-1]) if hist else True)
        if hist and migration is None:
            require_current(case, hist[-1])                             # R03-36/37: refuses before anything is written; the converted version has its own preview
        result = contract_run(case, assumptions, exact)                 # refuses invalid assumptions before anything is written
        schema = exact_schema(case) if exact else SCENARIO_SCHEMA
        unchanged = lambda h_: bool(h_) and h_[-1]["schema"] == schema and h_[-1]["assumptions"] == assumptions and h_[-1]["case_digest"] == digest(case) and h_[-1]["name"] == name
        if unchanged(hist):
            return hist[-1]                                             # R03-34: an unchanged re-save (e.g. a repeated migration) writes nothing
        if scenario_id is None:
            scenario_id = "scn-" + hashlib.sha256(f"{name}|{now_ts()}|{digest(assumptions)}|{len(self.records())}".encode()).hexdigest()[:12]; version = 1

            def guard():                                                # R0338-IR-04: the new id is decided under the store lock from the records
                for n_ in range(len(self.records()), len(self.records()) + 1000):      # written so far, so two simultaneous new saves never share one
                    sid_ = "scn-" + hashlib.sha256(f"{name}|{now_ts()}|{digest(assumptions)}|{n_}".encode()).hexdigest()[:12]
                    if not self.history(sid_) and not self._later(sid_):      # R03-40 wc: never reuse an id a later build's journal holds
                        return _Fields(scenario_id=sid_, version=1)
                raise DeltaRefusal("SCENARIO_STORE", "no free scenario id; nothing was saved")
        else:
            if not _SID.match(scenario_id):
                raise DeltaRefusal("SCENARIO_STORE", "bad scenario id")
            hist = self.history(scenario_id)
            if not hist:
                raise DeltaRefusal("SCENARIO_STORE", "unknown scenario")
            version = hist[-1]["version"] + 1
            sid_ = scenario_id

            def guard():                                                # R03-38 W03: decided again under the store lock, so two saves never share a version
                h_ = self.history(sid_)
                _supported(h_[-1]); self._no_later(sid_)                # R03-40 wc (IR40-02, FX-04): checked again under the lock
                if unchanged(h_):
                    return h_[-1]                                       # R0338-IR-04: the same save already written by a simultaneous request: nothing more is written
                if migration is not None and migration.get("preview"):
                    done = [x for x in h_ if (x.get("migration") or {}).get("preview") == migration["preview"]]
                    if done:
                        return done[0]                                  # the same confirmation already wrote its version: nothing more is written
                if expect_latest is not None and h_[-1]["digest"] != expect_latest and stale_code == "SCENARIO_NEWER_SAVED":
                    raise DeltaRefusal("SCENARIO_NEWER_SAVED", f"a newer version (v{h_[-1]['version']}) of this scenario was saved after this page was opened; open the latest version and save again from there; nothing was saved")
                if expect_latest is not None and h_[-1]["digest"] != expect_latest:
                    raise DeltaRefusal("SCENARIO_UNITS", f"a newer version (v{h_[-1]['version']}) of this scenario was saved after this preview; open the latest version and preview again; nothing was saved")
                return h_[-1]["version"] + 1
        body = {"schema": schema, "scenario_id": scenario_id, "version": version, "name": name, "entity": case["entity"], "case_digest": digest(case),
                "assumptions": assumptions, "result_digest": result["result_digest"], "parent": parent, "note": note, "saved_at": now_ts()}
        if exact:
            body.update(precision=PRECISION_FULL, units=scenario_units(case), dimensions=case_dimensions(case), provenance="customer inputs entered in the scenario workspace; sourced case inputs by case digest")
            if migration is not None:
                body["migration"] = migration
            elif hist and not scenario_exact(hist[-1]):
                body["migration"] = {"from": SCENARIO_SCHEMA, "from_version": hist[-1]["version"], "to": SCENARIO_SCHEMA_EXACT}
        return self._append(body, guard=guard)

    def duplicate(self, case: dict, scenario_id: str, new_name: str, version: int | None = None) -> dict:
        src = self.get(scenario_id, version); require_current(case, src)     # get() refuses a later-build version (R03-40 wc, IR40-02)
        return self.save(case, new_name, src["assumptions"], parent={"scenario_id": src["scenario_id"], "version": src["version"]}, note=f"duplicated from {src['name']} v{src['version']}",
                         contract="exact" if scenario_exact(src) else "legacy")

    def history(self, scenario_id: str) -> list[dict]:
        return sorted((r for r in self.records() if r["scenario_id"] == scenario_id), key=lambda r: r["version"])

    def get(self, scenario_id: str, version: int | None = None) -> dict:
        h = self.history(scenario_id)
        if not h:
            later = self._later(scenario_id)                            # R03-40 wc: saved by a later build in a journal of its own: named, not "unknown"
            if later:
                from v9.delta.contracts import require_supported
                x = later[-1]; require_supported("scenario", x["schema"], f"scenario {scenario_id} v{x.get('version') or '?'}")
            raise DeltaRefusal("SCENARIO_STORE", "unknown scenario")
        if version is None:
            self._no_later(scenario_id)                                  # R03-40 wc (FX-04): the latest may be a later-build version in a journal of its own
            return _supported(h[-1])
        m = [r for r in h if r["version"] == int(version)]
        if not m:
            raise DeltaRefusal("SCENARIO_STORE", "unknown version")
        return _supported(m[0])

    def latest(self, entity: str | None = None) -> list[dict]:
        last = {}
        for r in sorted(self.records(), key=lambda r: (r["saved_at"], r["version"])):
            if entity is None or r["entity"] == entity:
                last[r["scenario_id"]] = r
        return sorted(last.values(), key=lambda r: (r["saved_at"], r["seq"]))

    def reopen(self, case: dict, scenario_id: str, version: int | None = None) -> dict:
        r = self.get(scenario_id, version); limit = record_limit(case, r)
        if limit:                                                       # R03-36: shown as recorded, never presented as a verified current answer
            if not r.get("units") and r["case_digest"] != digest(case):
                return {"record": r, "result": None, "status": "CASE_CHANGED", "replays_as_recorded": False, "limitation": limit}
            same_unit = not r.get("units") or _unit_text(r["units"]) == _unit_text(scenario_units(case)); res = None
            if same_unit:
                res = contract_run(case, r["assumptions"], scenario_exact(r), scales=RECORDED_REPLAY); res = res if res["result_digest"] == r["result_digest"] else None
            return {"record": r, "result": res, "status": "RECORDED_SCALE_LIMITED" if same_unit else "UNITS_CHANGED", "replays_as_recorded": res is not None, "limitation": limit}
        res = contract_run(case, r["assumptions"], scenario_exact(r))
        if res["result_digest"] == r["result_digest"]:
            status = "REPRODUCED"
        elif r["case_digest"] != digest(case):
            status = "CASE_CHANGED"                         # sourced inputs changed since save: result differs, by design
        else:
            status = "RESULT_MISMATCH"                      # same case, same assumptions, different result: engine change — surfaced, not hidden
        return {"record": r, "result": res, "status": status}

    # ------------------------------------------------------------ R03-37 W01: explicit migration to the case's current unit and contract
    def migration(self, case: dict, scenario_id: str, version: int | None = None, unit: str | None = None) -> dict:
        """Preview only (nothing is written): the saved amounts restated in the case's unit, and the results before and after."""
        require_scales(case, typed=True); rec = self.get(scenario_id, version); to = case_scales(case); stated = (unit or "").strip() or None
        if rec.get("units"):
            txt, basis = _unit_text(rec["units"]), "RECORDED"
        elif rec["case_digest"] == digest(case):
            txt, basis = case["unit"], "CASE_OF_THE_RECORD"
        elif stated:
            txt, basis = stated, "STATED_BY_USER"
        else:
            raise DeltaRefusal("SCENARIO_UNIT_NEEDED", "this older scenario does not say in which unit its amounts were entered, and its case has changed. State the unit; nothing is assumed")
        old = case_scales({"unit": txt})
        if old["state"] == "UNKNOWN":
            raise DeltaRefusal("SCENARIO_UNITS", scale_problem({"unit": txt}, typed=True))
        a, rows = convert_assumptions(rec["assumptions"], old, to); new = contract_run(case, a, True); before = None
        if rec["case_digest"] == digest(case):
            b_ = contract_run(case, rec["assumptions"], scenario_exact(rec), scales=RECORDED_REPLAY if rec["schema"] != SCENARIO_SCHEMA_TYPED else SCALE_CHECKED); before = b_ if b_["result_digest"] == rec["result_digest"] else None
        last = self.history(rec["scenario_id"])[-1]
        p = {"scenario_id": rec["scenario_id"], "from_version": rec["version"], "from": rec["schema"], "to": exact_schema(case), "unit_from": txt, "unit_to": _unit_text(scenario_units(case)), "unit_basis": basis, "inputs": rows, "assumptions": a,
             "record_digest": rec["digest"], "case_digest": digest(case), "result_digest": new["result_digest"]}
        done = None
        if last["digest"] != rec["digest"]:                             # R03-38 W03: only the latest version can be saved converted; the token binds it
            done = last["version"] if (last.get("migration") or {}).get("preview") == digest(p) else None      # this very conversion is already the latest version
            p["latest"] = {"version": last["version"], "digest": last["digest"]}
        return p | {"token": digest(p), "before": before, "after": new, "name": rec["name"], "latest_version": last["version"], "converted_as": done}

    def migrate(self, case: dict, scenario_id: str, version: int | None, token: str, unit: str | None = None) -> dict:
        """Save the previewed version. The same request again returns the version it made and writes nothing. R03-38 W03: the preview must be of
        the scenario's latest version, and that version must still be the latest when the converted version is written (checked under the store
        lock), so a version saved after the preview is never silently superseded by a conversion of older inputs."""
        if token:
            for h in self.history(scenario_id):
                if (h.get("migration") or {}).get("preview") == token:
                    return h                                            # an unchanged retry: the version it made, nothing written
        p = self.migration(case, scenario_id, version, unit)
        if p.get("latest"):
            raise DeltaRefusal("SCENARIO_UNITS", f"a newer version (v{p['latest']['version']}) of this scenario exists, so an earlier version cannot be saved converted; open the latest version and preview again; nothing was saved")
        if p["token"] != token:
            raise DeltaRefusal("SCENARIO_UNITS", "this preview no longer matches the case or the saved scenario; open the preview again")
        mig = {k: p[k] for k in ("from", "from_version", "to", "unit_from", "unit_to", "unit_basis")} | {"preview": token, "record_digest": p["record_digest"]}
        return self.save(case, p["name"], p["assumptions"], scenario_id=scenario_id, contract="exact", migration=mig, expect_latest=p["record_digest"])

    # ------------------------------------------------------------ R03-38 W03: what each saved record needs before it can be recalculated
    def interpretations(self, case: dict, scenario_id: str, version: int | None = None) -> list[dict]:
        """For a record whose unit is not recorded (SCENARIO_UNIT_NEEDED): the converted result under every supported reading of its saved amounts
        (the case's currency × every money scale × every share scale). Read only: nothing is selected, chosen or written; each row is a preview."""
        rec = self.get(scenario_id, version); cur = case_scales(case)
        if cur["state"] == "UNKNOWN" or rec.get("units") or rec["case_digest"] == digest(case):
            raise DeltaRefusal("SCENARIO_UNITS", "this record's unit is known; there is nothing to choose")
        out = []
        for m in MONEY_SCALES:
            for sh in SHARE_SCALES:
                u = f"{case['unit'][:3]} {m}; {sh}"
                try:
                    p = self.migration(case, scenario_id, version, u)
                except DeltaRefusal as exc:
                    out.append({"unit": u, "status": "REFUSED", "code": exc.code, "reason": str(exc).split(": ", 1)[-1]}); continue
                out.append({"unit": u, "status": "PREVIEW", "result_digest": p["result_digest"], "inputs_restated": len([r for r in p["inputs"] if r["old"] != r["new"]]),
                            "figures": {y: {k: p["after"]["waterfall"][y].get(k) for k in ("closing_usable_cash", "per_share", "hurdle_gap")} for y in p["after"]["window"]}})
        firsts = {}
        for r in out:                                                   # readings that give the same result are grouped, never merged
            if r["status"] == "PREVIEW":
                r["same_result_as"] = firsts.setdefault(r["result_digest"], r["unit"])
        return out


MISSING_PARTS = ("currency", "money_scale", "share_scale")
UNIT_CLASSES = {"A_UNIT_ABSENT_CASE_CHANGED": "a", "B_UNIT_INCOMPATIBLE": "b", "C_CASE_UNIT_CHANGED": "c", "D_NO_ACTION": "d",
                "E_SCALE_CONVERSION_PENDING": "e", "F_CASE_UNIT_UNREADABLE": "f", "G_NO_CASE": "g"}


def input_kinds(a: dict) -> list[dict]:
    """Every saved assumption as entered, with what kind of quantity it is (which unit information it depends on). Values are copied, never parsed."""
    out = []

    def walk(v, path, kind):
        if isinstance(v, dict):
            for k in sorted(v):
                walk(v[k], f"{path}.{k}", kind)
        elif v is not None and str(v).strip() != "":
            out.append({"path": path, "value": v if isinstance(v, (str, bool, int)) else str(v), "kind": kind})
    for k in sorted(a or {}):
        v = a[k]
        if k in _MONEY_KEYS:
            walk(v, k, "MONEY")
        elif k == "share_issuance":
            walk(v, k, "SHARES")
        elif k in ("share_price", "target_per_share"):
            walk(v, k, "PRICE_PER_SHARE")
        elif k == "issues":
            walk(v, k, "FRACTION_OR_CHOICE")
        elif k == "transfers":
            for i, t in enumerate(v or []):
                out.append({"path": f"transfers[{i}].amount", "value": t.get("amount"), "kind": "MONEY"})
        else:
            walk(v, k, "CHOICE")
    return out


def unit_status(case: dict | None, rec: dict) -> dict:
    """R03-38 W03: what a saved scenario needs before it can be recalculated, read from the record and its case only. A unit that is not recorded is
    reported missing; it is never inferred from the case label, a file name, the issuer or the size of the amounts."""
    u = rec.get("units"); old = _unit_text(u) if u else None; kinds = input_kinds(rec.get("assumptions") or {})
    affects = {"currency": [x["path"] for x in kinds if x["kind"] in ("MONEY", "PRICE_PER_SHARE")], "money_scale": [x["path"] for x in kinds if x["kind"] == "MONEY"],
               "share_scale": [x["path"] for x in kinds if x["kind"] == "SHARES"]}
    base = {"scenario_id": rec["scenario_id"], "version": rec["version"], "schema": rec["schema"], "saved_at": rec["saved_at"], "record_digest": rec["digest"], "recorded_unit": old,
            "inputs": kinds, "missing": [], "affects": affects}
    if case is None:
        return base | {"class": "G_NO_CASE", "case_unit": None, "case_changed": None}
    changed = rec["case_digest"] != digest(case); now = _unit_text(scenario_units(case)); readable = case_scales(case)["state"] != "UNKNOWN"
    base |= {"case_unit": now, "case_changed": changed, "case_unit_readable": readable}
    if not old and changed:
        return base | {"class": "A_UNIT_ABSENT_CASE_CHANGED", "missing": list(MISSING_PARTS)}
    if not readable:
        return base | {"class": "F_CASE_UNIT_UNREADABLE"}
    if old:
        o = case_scales({"unit": old})
        if o["state"] == "UNKNOWN" or old[:3] != str(case.get("unit"))[:3]:
            return base | {"class": "B_UNIT_INCOMPATIBLE", "reason": "RECORDED_UNIT_UNREADABLE" if o["state"] == "UNKNOWN" else "OTHER_CURRENCY"}
        if old != now:
            return base | {"class": "C_CASE_UNIT_CHANGED"}
    if case_scales(case)["state"] == "MISMATCHED" and rec["schema"] != SCENARIO_SCHEMA_TYPED:
        return base | {"class": "E_SCALE_CONVERSION_PENDING"}
    return base | {"class": "D_NO_ACTION"}


def unit_inventory(store: ScenarioStore, cases: dict) -> dict:
    """Every saved record with its unit_status. cases: {entity: (ticker, case)}. Read only: nothing is converted or written."""
    from v9.delta.contracts import later_version
    rows = []; latest = {r["scenario_id"]: r["version"] for r in store.latest()}
    for r in store.records():
        if later_version("scenario", r.get("schema")):                     # R03-40 wc: a later version is listed by ScenarioStore.not_readable, never classified here
            continue
        tkr, c = cases.get(r["entity"], (None, None))
        rows.append(unit_status(c, r) | {"ticker": tkr, "entity": r["entity"], "name": r["name"], "is_latest": latest.get(r["scenario_id"]) == r["version"]})
    count = lambda rs: {k: sum(1 for x in rs if x["class"] == k) for k in UNIT_CLASSES}      # noqa: E731
    return {"records": len(rows), "scenarios": len(latest), "by_class_all_records": count(rows), "by_class_latest_versions": count([x for x in rows if x["is_latest"]]), "rows": rows}
