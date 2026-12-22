"""Dated multi-action funding plans (V10 R03-15 S1/S2). A plan is a versioned draft over one currency: opening pools with an
as-of date, listed obligations and receipts, facilities, instruments and dated financing actions (staged draws, equity
receipts, repayments, redemptions, conversions and a fixed, explicitly stated cash/share principal split).

One cash engine. The plan is COMPILED to the existing dated ledger (cashtrace._simulate): partial application, eligible
accounts per use, same-day orders and source-stated precedence all come from there. This module adds only the dated
ledgers the cash engine does not have — facility capacity and instrument principal — and the scope statements.

Rules (R03-15 section 6/7, frozen fixtures K01-K09):
* A payment receives eligible cash up to the amount due; only what was paid leaves cash; the remainder stays unpaid.
  SHORT_WHEN_DUE is historical: a later receipt neither erases it nor settles arrears. No cure, default, acceleration,
  legal priority or interest on arrears is modelled. The arithmetic requested-flow balance is reported separately.
* Every receipt carries holding entity, currency, units, permitted uses, timing and origins. Cash is held in lots keyed by
  (entity, permitted uses): an account label never widens what a lot may pay. Unknown uses or entity are not unrestricted:
  such cash pays nothing and a shortfall while it holds a balance is NOT_DETERMINED, not shown.
* One currency per plan. A foreign item is not run and blocks the complete claim; nothing is converted.
* Facility capacity is a dated ledger over the whole timeline: gross draw, cash fee withheld, net receipt, outstanding
  principal, remaining availability, expiry. A non-revolving repayment never restores availability; only an explicit
  revolving rule does. Unknown rule, expired or unconfirmed availability supplies no cash. An 'expected on or about' date
  is not a receipt unless the explicit expected-close scenario is selected.
* Principal is a dated ledger per instrument: retirement can never exceed outstanding principal, whatever the labels say.
  A partial retirement needs an explicit partial-settlement permission. A cash settlement whose cash is not paid in full is
  UNEXECUTED (principal stays outstanding, later obligations stay) unless an explicit pro-rata rule maps the paid part.
  Conversion creates shares and no cash receipt. Conversion terms keep their source form (price per share or shares per
  1,000); exact rational arithmetic; a fractional share needs a stated policy, cash in lieu a stated reference price.
* Same-day order: a source-stated or explicitly assumed order is used as stated; otherwise receipts-first and
  payments-first are two named tested scenarios, never all possibilities. Same-day payments with unknown priority share a
  day total; which one is short stays unresolved. Permutations are counted before any is generated, and capped.
* No best plan, no ranking, no probability. 'Listed obligations covered through <date> under <tested assumptions>' is the
  strongest statement, and only when every tested scenario pays every listed obligation with no blocking unknown."""
from __future__ import annotations

import copy
import itertools
import math
import re
from datetime import date
from decimal import Decimal as D, InvalidOperation
from fractions import Fraction

from v9.delta import cashtrace as CT, research as R, workspace as w
from v9.delta.contracts import DeltaRefusal
from v9.delta.textsafe import non_ascii_digit as _nad, has_suspicious as _sus

SCHEMA = "yuclaw.funding-plan/1"
SEMANTICS_V1 = "yuclaw.fplan-semantics/1"            # R03-15 records: replayed under their own (legacy) semantics, never reclassified
SEMANTICS = "yuclaw.fplan-semantics/2"               # R03-16: resolved precedence, interest scope, typed transfers (new plans, opt-in migration)
SEMANTICS_V3 = "yuclaw.fplan-semantics/3"            # R03-22: semantics/2 rules + financing-action amount provenance (amount_sources),
                                                      # event support (occurrence/date) and a MIXED stated total; required only by plans that use them
SEMANTICS_V4 = "yuclaw.fplan-semantics/4"            # R03-32 W01: semantics/3 rules + the exact calculation contract (yuclaw.calc-precision/exact-1):
                                                      # no result is quantized; an inexact intermediate refuses. New drafts only; older readers refuse it.
SEMANTICS_V4S = "yuclaw.fplan-semantics/4.1"         # R03-49 wf: semantics/4 rules + the customer's STATED reading rules saved on the plan (allocation.py
                                                      # yuclaw.fplan-allocation/1, same-day reading, dated FX rates). Opt-in revision only; /5 stays the open
                                                      # owner proposal SEMANTICS-5. Older readers refuse it (UNSUPPORTED_VERSION); /1-/4 records are unchanged.
SEMANTICS_ALL = (SEMANTICS_V1, SEMANTICS, SEMANTICS_V3, SEMANTICS_V4, SEMANTICS_V4S)
STATED_FIELDS = ("allocation", "sameday_reading", "fx")  # R03-49 wf: present only under SEMANTICS_V4S
SAVED_EXTRA = ("undated_bounds",)                        # R03-49 wx: saved with the plan under SEMANTICS_V4S; kept apart from STATED_FIELDS (comparison digests unchanged)
NEW_DRAFT_SEMANTICS = SEMANTICS_V4                    # what a brand-new draft (form, payment question, legacy-calendar migration) is created under
PRECISION_EXACT = w.PRECISION_EXACT
PRECISION_LEGACY = w.PRECISION_LEGACY
LEGACY_PRECISION_NOTE = ("Calculated under the recorded legacy precision (semantics/1-3): every result amount was written to 6 decimals of the plan unit "
                         "(one dollar in USD millions, one-thousandth of a dollar in USD thousands). A short payment can show an unpaid amount of 0; "
                         "the payment state itself was decided before rounding. An exact version is an explicit new draft.")
# R03-22 W01: the only action fields an amount source may set, per existing action kind (no pointer, expression or free-form target)
AMOUNT_TARGETS = {"DRAW": ("gross",), "EQUITY": ("gross",), "REPAY": ("amount",), "REDEEM": ("principal",), "CONVERT": ("principal",), "MIXED": ("cash_principal", "share_principal", "total_principal")}
V3_FIELDS = ("amount_sources", "event_support", "total_principal", "chronology")
CHRONO_EVENTS = ("ANNOUNCEMENT", "PRICING", "CLOSING", "EXERCISE", "EXPIRY")       # R03-22 A01.04: distinct dated corporate events of one action
CHRONO_LABELS = {"en": {"ANNOUNCEMENT": "announced", "PRICING": "priced", "CLOSING": "closed", "EXERCISE": "exercised", "EXPIRY": "expires"},
                 "fr": {"ANNOUNCEMENT": "annoncé", "PRICING": "prix fixé", "CLOSING": "clôturé", "EXERCISE": "exercé", "EXPIRY": "expire"}}
SUPPORT_BASES = ("SOURCE", "ASSUMED")
SUPPORT_LABELS = {"en": {"occurrence": "amount sourced; occurrence assumed", "date": "amount sourced; date assumed", "all": "amount, occurrence and date sourced"},
                  "fr": {"occurrence": "montant sourcé ; réalisation supposée", "date": "montant sourcé ; date supposée", "all": "montant, réalisation et date sourcés"}}
V1_KNOWN_LIMITS = ("Saved under yuclaw.fplan-semantics/1 (R03-15): a stated same-day order that contradicts a precedence edge is not detected; edges to unknown ids or across dates are ignored.",
                   "Saved under yuclaw.fplan-semantics/1 (R03-15): separately stated interest keeps its amount after a partial principal retirement and is dropped after a full retirement.",
                   "These are the recorded semantics of this version; a new version under yuclaw.fplan-semantics/2 is an explicit opt-in.")
INTEREST_BASES = ("FIXED_STATED_CASH", "PRINCIPAL_DEPENDENT_NOT_MODELLED", "UNKNOWN")
FEE_TIMINGS = ("WITHHELD", "POST_DISBURSEMENT", "PRE_DISBURSEMENT", "UNKNOWN")
RELEASE_BASES = ("SOURCE", "HYPOTHETICAL", "UNKNOWN")
MAX_INTERLEAVINGS = 24


def sem(plan: dict) -> str:
    """The plan's semantic version. A plan without one is a new draft: the current semantics."""
    return plan.get("semantics") or SEMANTICS


def is_v2(plan: dict) -> bool:
    return sem(plan) != SEMANTICS_V1


def has_v3_rules(plan: dict) -> bool:
    """semantics/3 rules (amount provenance, event support, residuals): semantics/3 and semantics/4."""
    return sem(plan) in (SEMANTICS_V3, SEMANTICS_V4, SEMANTICS_V4S)


def is_exact(plan: dict) -> bool:
    """R03-32: the exact calculation contract applies (semantics/4 only; never inferred for a recorded legacy version)."""
    return sem(plan) in (SEMANTICS_V4, SEMANTICS_V4S)


def has_stated_rules(plan: dict) -> bool:
    """R03-49 wf: the plan is under semantics/4.1 (it may carry the customer's stated reading rules)."""
    return sem(plan) == SEMANTICS_V4S


def precision(plan: dict) -> str:
    return PRECISION_EXACT if is_exact(plan) else PRECISION_LEGACY
RESULT_SCHEMA = "yuclaw.funding-plan-result/1"
COMPARISON_SCHEMA = "yuclaw.funding-plan-comparison/1"
PROJECTION = "yuclaw.fplan-projection/1"
TOKEN_SCHEMA = "yuclaw.fplan-preview-token/1"
ACTION_KINDS = ("DRAW", "EQUITY", "REPAY", "REDEEM", "CONVERT", "MIXED", "TRANSFER")
FACILITY_KINDS = ("NON_REVOLVING", "REVOLVING", "UNKNOWN")
TIMINGS = ("CONFIRMED", "ASSUMED", "EXPECTED_ON_OR_ABOUT", "UNKNOWN")
ORIGINS = ("SOURCE", "ASSUMPTION", "UNKNOWN")
SHARE_POLICIES = ("FLOOR_NO_CASH", "FLOOR_CASH_IN_LIEU")
ORDERS = CT.ORDERS
MONEY_SCALES = {"": 1, "thousands": 1000, "millions": 1000000}
SHARE_SCALES = {"shares": 1, "thousands of shares": 1000, "millions of shares": 1000000}
UNSUPPORTED_FEATURES = {"PIK_INTEREST": "interest paid in kind", "ANTI_DILUTION": "anti-dilution adjustments", "MAKE_WHOLE": "a make-whole premium",
                        "CALL_RIGHT": "an issuer call right", "PUT_RIGHT": "a holder put right", "TAX": "tax effects", "VARIABLE_SETTLEMENT": "variable or issuer-elected settlement",
                        "VARIABLE_CONVERSION_RATIO": "a conversion ratio that changes", "CASHLESS_EXERCISE": "cashless (net) exercise", "ISSUER_CHOICE": "an issuer settlement election"}
MAX_ACTIONS, MAX_OBLIGATIONS, MAX_EVENTS, MAX_PLANS, MAX_OPTIONS, MAX_SET_EVALS = 32, 120, 200, 4, 8, 256
MAX_SAMEDAY_ORDERS = 24
ANY, UNKNOWN_USES = "ANY", "UNKNOWN"
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LIMITS = ("A shortfall is an unpaid amount under the stated inputs, never a funded negative balance.",
          "No cure, default, acceleration, legal priority or interest on arrears is modelled; later payments continue with that limitation.",
          "Receipts-first and payments-first are two tested orders, not every legal priority, transfer or allocation.",
          "The obligation list is the listed obligations only, not every real-world obligation.",
          "Tested scenarios are counts, not probabilities; no plan is ranked.")


# ---------------------------------------------------------------- numbers, units, locale input
def parse_amount(text, locale: str = "en") -> str:
    """Declared locale rule for typed amounts. en: '.' decimal, ',' grouping in threes. fr: ',' decimal, grouping by a space,
    U+00A0 or U+202F in threes; a '.' is refused in French (ambiguous). Anything else is refused, never truncated or rescaled."""
    t = str(text if text is not None else "").strip()
    if not t:
        raise DeltaRefusal("FPLAN_NUMBER", "empty amount")
    neg = t.startswith("-")
    body = t[1:] if neg else t
    if locale == "fr":
        if "." in body:
            raise DeltaRefusal("FPLAN_NUMBER", f"{text!r}: in French write the decimal with a comma (19,6); a point is not accepted")
        m = re.fullmatch(r"(\d{1,3}(?:[   ]\d{3})*|\d+)(?:,(\d+))?", body, re.ASCII)
        if not m:
            raise DeltaRefusal("FPLAN_NUMBER", f"{text!r} is not a number under the French rule (1 234,5)")
        s_ = re.sub(r"[   ]", "", m[1]) + ("." + m[2] if m[2] else "")
    else:
        m = re.fullmatch(r"(\d{1,3}(?:,\d{3})*|\d+)(?:\.(\d+))?", body, re.ASCII)
        if not m:
            raise DeltaRefusal("FPLAN_NUMBER", f"{text!r} is not a number under the English rule (1,234.5)")
        s_ = m[1].replace(",", "") + ("." + m[2] if m[2] else "")
    return ("-" if neg else "") + format(D(s_), "f")


def _num(v, what) -> D:
    if _nad(str(v)) or _sus(str(v)):                                         # R03-17a: ASCII digits only; no invisible character in an amount
        raise DeltaRefusal("FPLAN_INPUT", f"{what}: write the number with ASCII digits 0-9 (no other digits or invisible characters)")
    try:
        d = D(str(v).strip())
    except (InvalidOperation, ValueError):
        raise DeltaRefusal("FPLAN_INPUT", f"{what}: {v!r} is not a number") from None
    if not d.is_finite():
        raise DeltaRefusal("FPLAN_INPUT", f"{what}: {v!r} is not finite")
    return d


def _pos(v, what) -> D:
    d = _num(v, what)
    if d < 0:
        raise DeltaRefusal("FPLAN_INPUT", f"{what}: amounts are positive; the kind gives the direction")
    return d


def _date(v, what) -> str:
    if not isinstance(v, str) or not _DATE.match(v):
        raise DeltaRefusal("FPLAN_INPUT", f"{what}: {v!r} is not a date in YYYY-MM-DD form")
    date.fromisoformat(v)
    return v


def money_unit(u: str) -> tuple:
    m = re.fullmatch(r"(CAD|USD|EUR|GBP)(?:\s+(thousands|millions))?", (u or "").strip())
    if not m:
        raise DeltaRefusal("FPLAN_UNIT", f"money unit {u!r} is not supported; use e.g. 'USD millions'")
    return m[1], MONEY_SCALES[m[2] or ""]


def share_scale(u: str) -> int:
    if (u or "").strip() not in SHARE_SCALES:
        raise DeltaRefusal("FPLAN_UNIT", f"share unit {u!r} is not supported; use one of {', '.join(SHARE_SCALES)}")
    return SHARE_SCALES[u.strip()]


def fs(v) -> str | None:
    """Exact display: a terminating value as a decimal string, a repeating one as an exact ratio."""
    if v is None:
        return None
    if isinstance(v, Fraction):
        d_, n2, n5 = v.denominator, 0, 0
        while d_ % 2 == 0:
            d_ //= 2; n2 += 1
        while d_ % 5 == 0:
            d_ //= 5; n5 += 1
        if d_ != 1:
            return f"{v.numerator}/{v.denominator}"
        q = D(v.numerator) / D(v.denominator)
        return format(q.normalize() if q == q.to_integral_value() else q.normalize(), "f")
    d = D(v)
    return format(d.normalize(), "f") if d != 0 else "0"


def _amount_in_plan(plan, item, field="amount", what="") -> D:
    """An amount in the plan's money unit. An item may state its own unit of the SAME currency; it is rescaled exactly."""
    v = _pos(item.get(field), what or f"{item.get('id')}.{field}")
    u = item.get("unit")
    if not u:
        return v
    ccy, sc = money_unit(u); pccy, psc = money_unit(plan["money_unit"])
    if ccy != pccy:
        return v                                                            # currency is checked separately; never converted
    return v * D(sc) / D(psc)


def _currency(plan, item) -> str:
    return item.get("currency") or (money_unit(item["unit"])[0] if item.get("unit") else money_unit(plan["money_unit"])[0])


# ---------------------------------------------------------------- validation
def validate(plan: dict) -> dict:
    from v9.delta.contracts import require_supported
    require_supported("funding-plan", plan.get("schema"), "this funding plan")                 # R03-39 W06: before the plan is run (semantics: FPLAN_SEMANTICS below)
    if plan.get("schema") != SCHEMA:
        raise DeltaRefusal("FPLAN_INPUT", "not a funding plan")
    if sem(plan) not in SEMANTICS_ALL:
        raise DeltaRefusal("FPLAN_SEMANTICS", f"unsupported semantic version {sem(plan)!r}; nothing was run")
    bad = R.authority_fields(plan)
    if bad:
        raise DeltaRefusal("FPLAN_AUTHORITY_REFUSED", f"a plan cannot carry authority-like fields: {bad[:5]}")
    if any(plan.get(k) is not None for k in STATED_FIELDS):                 # R03-49 wf: stated reading rules exist only under semantics/4.1
        if not has_stated_rules(plan):
            raise DeltaRefusal("FPLAN_SEMANTICS", f"a stated allocation, same-day reading or exchange rate needs semantics {SEMANTICS_V4S}; nothing was run")
        from v9.delta import fstated as _AL
        _AL.validate_stated(plan)
    if plan.get("undated_bounds") is not None:                              # R03-49 wx: stated bounds of undated receipts saved on the plan
        if not has_stated_rules(plan):
            raise DeltaRefusal("FPLAN_SEMANTICS", f"saved bounds for items of unknown date need semantics {SEMANTICS_V4S}; nothing was run")
        from v9.delta import undated as _UD
        _UD.validate_saved(plan["undated_bounds"])
    for a in plan.get("actions") or []:                                      # R03-49 wx: a second candidate rate date for a foreign action (stated, never chosen)
        if isinstance(a, dict) and (a.get("fx_alt_date") is not None or a.get("fx_alt_label") is not None):
            if not (has_stated_rules(plan) and plan.get("fx")):
                raise DeltaRefusal("FPLAN_SEMANTICS", f"{a.get('id')}: another candidate rate date needs stated exchange rates (semantics {SEMANTICS_V4S}); nothing was run")
            _date(a.get("fx_alt_date"), f"{a.get('id')}.fx_alt_date")
            if a.get("fx_alt_label") is not None and not (isinstance(a["fx_alt_label"], str) and 0 < len(a["fx_alt_label"]) <= 80):
                raise DeltaRefusal("FPLAN_INPUT", f"{a.get('id')}: the other date's label is short text")
    ccy, _ = money_unit(plan.get("money_unit"))
    if plan.get("currency") and plan["currency"] != ccy:
        raise DeltaRefusal("FPLAN_UNIT", "the plan currency differs from its money unit; one currency per plan")
    share_scale(plan.get("share_unit") or "millions of shares")
    if not (plan.get("entity") or "").strip():
        raise DeltaRefusal("FPLAN_ENTITY", "state the plan's entity basis (the legal entity whose payments are listed); cash is never assumed to belong to it")
    op = plan.get("opening") or {}
    if op.get("as_of") is not None:
        _date(op["as_of"], "opening.as_of")
    if plan.get("horizon_end") is not None:
        _date(plan["horizon_end"], "horizon_end")
    ids = set()
    for grp in ("pools",):
        for p in op.get(grp) or []:
            if not p.get("key") or p["key"] in ids:
                raise DeltaRefusal("FPLAN_INPUT", f"pool key missing or duplicated: {p.get('key')!r}")
            ids.add(p["key"]); _pos(p.get("amount"), f"pool {p['key']}")
            _uses(p)
    for coll, lim in (("obligations", MAX_OBLIGATIONS), ("receipts", MAX_OBLIGATIONS), ("actions", MAX_ACTIONS), ("facilities", 16), ("instruments", 16)):
        xs = plan.get(coll) or []
        if len(xs) > lim:
            raise DeltaRefusal("FPLAN_LIMIT", f"at most {lim} {coll}; nothing was run")
        for x in xs:
            if not x.get("id") or x["id"] in ids:
                raise DeltaRefusal("FPLAN_INPUT", f"{coll}: id missing or duplicated: {x.get('id')!r}")
            ids.add(x["id"])
            if x.get("origin") not in (None,) + ORIGINS:
                raise DeltaRefusal("FPLAN_INPUT", f"{x['id']}: origin must be SOURCE, ASSUMPTION or UNKNOWN")
            if x.get("origin") == "SOURCE" and not x.get("ref"):
                raise DeltaRefusal("FPLAN_INPUT", f"{x['id']}: a SOURCE item needs its reference")
    for o in plan.get("obligations") or []:
        _amount_in_plan(plan, o)
        if o.get("date") is not None:
            _date(o["date"], o["id"])
        if not o.get("use"):
            raise DeltaRefusal("FPLAN_INPUT", f"{o['id']}: an obligation needs a declared use")
    for r_ in plan.get("receipts") or []:
        _amount_in_plan(plan, r_); _uses(r_)
        if r_.get("date") is not None:
            _date(r_["date"], r_["id"])
    for f in plan.get("facilities") or []:
        if f.get("kind") not in FACILITY_KINDS:
            raise DeltaRefusal("FPLAN_INPUT", f"{f['id']}: facility kind must be one of {', '.join(FACILITY_KINDS)}")
        if f.get("capacity") is not None:
            _pos(f["capacity"], f"{f['id']}.capacity")
        if f.get("expiry") is not None:
            _date(f["expiry"], f"{f['id']}.expiry")
        if f["kind"] == "REVOLVING" and not (f.get("reborrow_rule") or {}).get("basis"):
            raise DeltaRefusal("FPLAN_INPUT", f"{f['id']}: a revolving facility needs its stated reborrowing rule and basis")
    for ins in plan.get("instruments") or []:
        _pos(ins.get("principal"), f"{ins['id']}.principal")
        cv = ins.get("conversion")
        if cv:
            if cv.get("form") not in ("PRICE", "PER_1000"):
                raise DeltaRefusal("FPLAN_INPUT", f"{ins['id']}: conversion form must be PRICE (per share) or PER_1000 (shares per 1,000 of principal)")
            _pos(cv.get("value"), f"{ins['id']}.conversion")
        if ins.get("share_policy") not in (None,) + SHARE_POLICIES:
            raise DeltaRefusal("FPLAN_INPUT", f"{ins['id']}: share policy must be one of {', '.join(SHARE_POLICIES)}")
    fac = {f["id"]: f for f in plan.get("facilities") or []}; ins = {i["id"]: i for i in plan.get("instruments") or []}
    for a in plan.get("actions") or []:
        k = a.get("kind")
        if k not in ACTION_KINDS:
            raise DeltaRefusal("FPLAN_INPUT", f"{a['id']}: action kind must be one of {', '.join(ACTION_KINDS)}")
        if a.get("date") is not None:
            _date(a["date"], a["id"])
        if a.get("timing") not in (None,) + TIMINGS:
            raise DeltaRefusal("FPLAN_INPUT", f"{a['id']}: timing must be one of {', '.join(TIMINGS)}")
        if k in ("DRAW", "REPAY") and a.get("facility") not in fac:
            raise DeltaRefusal("FPLAN_INPUT", f"{a['id']}: names no declared facility")
        if k in ("REDEEM", "CONVERT", "MIXED") and a.get("instrument") not in ins:
            raise DeltaRefusal("FPLAN_INPUT", f"{a['id']}: names no declared instrument")
        if k in ("DRAW", "EQUITY"):
            _pos(a.get("gross"), f"{a['id']}.gross"); _uses(a)
            fee = a.get("fee") or {}
            if fee.get("amount") is not None and fee.get("percent") is not None:
                raise DeltaRefusal("FPLAN_INPUT", f"{a['id']}: state the fee as an amount or a percent, not both")
        if k == "EQUITY":
            _pos(a.get("price"), f"{a['id']}.price")
        if k in ("REPAY",):
            _pos(a.get("amount"), f"{a['id']}.amount")
        if k in ("REDEEM", "CONVERT"):
            _pos(a.get("principal"), f"{a['id']}.principal")
        if k == "MIXED":
            _pos(a.get("cash_principal"), f"{a['id']}.cash_principal"); _pos(a.get("share_principal"), f"{a['id']}.share_principal")
            if a.get("basis") not in ("HYPOTHETICAL_FIXED_SPLIT", "SOURCE_STATED_FIXED_SPLIT"):
                raise DeltaRefusal("FPLAN_INPUT", f"{a['id']}: a mixed settlement must say whether its fixed split is a hypothetical scenario or source-stated (with its reference)")
            if a["basis"] == "SOURCE_STATED_FIXED_SPLIT" and not a.get("ref"):
                raise DeltaRefusal("FPLAN_INPUT", f"{a['id']}: a source-stated split needs its reference")
        if any(a.get(f_) is not None for f_ in V3_FIELDS):
            _validate_v3_action(plan, a, k)
        if k == "TRANSFER":
            _pos(a.get("amount"), f"{a['id']}.amount")
            rule = a.get("restriction_rule") or {}
            if not is_v2(plan):
                if rule.get("kind") not in ("RETAIN", "CHANGE"):
                    raise DeltaRefusal("FPLAN_INPUT", f"{a['id']}: a transfer must retain its restrictions or change them under a recorded rule")
                if rule["kind"] == "CHANGE" and not (rule.get("basis") == "SOURCE" and rule.get("ref") and rule.get("new_uses")):
                    raise DeltaRefusal("FPLAN_INPUT", f"{a['id']}: changing restrictions needs a source rule (basis SOURCE, reference, new uses)")
            else:
                _transfer_rule_v2(plan, a, rule)
        if is_v2(plan) and k in ("DRAW", "EQUITY") and (a.get("fee") or {}).get("timing") not in (None,) + FEE_TIMINGS:
            raise DeltaRefusal("FPLAN_INPUT", f"{a['id']}: fee timing must be one of {', '.join(FEE_TIMINGS)}")
    if is_v2(plan):
        for x in _interest_items(plan):
            b = x["basis"]
            if b is not None and (not isinstance(b, dict) or b.get("kind") not in INTEREST_BASES):
                raise DeltaRefusal("FPLAN_INPUT", f"{x['id']}: interest basis must be one of {', '.join(INTEREST_BASES)}")
            if b and b["kind"] == "FIXED_STATED_CASH" and not (b.get("origin") in ("SOURCE", "ASSUMPTION") and (b.get("origin") != "SOURCE" or b.get("ref"))):
                raise DeltaRefusal("FPLAN_INPUT", f"{x['id']}: a fixed stated cash amount needs its origin (SOURCE with reference, or ASSUMPTION)")
        for x in _context_items(plan):
            if x.get("context_detached") and x.get("origin") == "SOURCE":
                raise DeltaRefusal("FPLAN_INPUT", f"{x.get('id') or x.get('key')}: an item whose source context was detached is an unsupported assumption, not a SOURCE item")
            if x.get("context_ref") and x.get("context_detached"):
                raise DeltaRefusal("FPLAN_INPUT", f"{x.get('id') or x.get('key')}: an item is either bound to one saved association version or detached, not both")
    _ordering_check(plan)
    return plan


def _ref_pair(r, what):
    if not isinstance(r, dict) or not isinstance(r.get("id"), str) or not r["id"] or isinstance(r.get("rev"), bool) or not isinstance(r.get("rev"), int) or r["rev"] < 1:
        raise DeltaRefusal("FPLAN_INPUT", f"{what}: a source reference is one saved association version (id and revision)")


def _validate_v3_action(plan, a, k):
    """R03-22 W01: amount provenance, event support and a mixed settlement's stated total exist only under semantics/3."""
    if not has_v3_rules(plan):
        raise DeltaRefusal("FPLAN_SEMANTICS", f"{a['id']}: amount sources, event support and a stated total need semantics {SEMANTICS_V3} or {SEMANTICS_V4}; nothing was run")
    allowed = AMOUNT_TARGETS.get(k)
    srcs = a.get("amount_sources")
    if srcs is not None:
        if allowed is None:
            raise DeltaRefusal("FPLAN_INPUT", f"{a['id']}: a {k.lower()} has no sourced action amount (a transfer uses its own 'amount is the cited value' control)")
        if not isinstance(srcs, list) or not srcs or len(srcs) > len(allowed):
            raise DeltaRefusal("FPLAN_INPUT", f"{a['id']}: amount sources must be a list of at most {len(allowed)} entries")
        seen = set()
        for s_ in srcs:
            if not isinstance(s_, dict) or s_.get("target") not in allowed:
                raise DeltaRefusal("FPLAN_INPUT", f"{a['id']}: amount source target must be one of {', '.join(allowed)} for a {k.lower()} (not {(s_ or {}).get('target')!r})")
            if s_["target"] in seen:
                raise DeltaRefusal("FPLAN_INPUT", f"{a['id']}: two amount sources for {s_['target']}; one source per amount")
            seen.add(s_["target"]); _ref_pair(s_, f"{a['id']}.{s_['target']}")
            if s_.get("field") != "citation.value":
                raise DeltaRefusal("FPLAN_INPUT", f"{a['id']}.{s_['target']}: the only sourced field is the association's cited value")
            if a.get(s_["target"]) is None:
                raise DeltaRefusal("FPLAN_INPUT", f"{a['id']}: {s_['target']} is sourced but has no amount")
            if _pos(a[s_["target"]], f"{a['id']}.{s_['target']}") <= 0:
                raise DeltaRefusal("FPLAN_INPUT", f"{a['id']}: a sourced {s_['target']} must be a positive amount (zero or a sign is not a cited action amount)")
    if a.get("total_principal") is not None:
        if k != "MIXED":
            raise DeltaRefusal("FPLAN_INPUT", f"{a['id']}: a stated total principal belongs to a mixed settlement only")
        tot = _pos(a["total_principal"], f"{a['id']}.total_principal")
        parts = _pos(a.get("cash_principal"), f"{a['id']}.cash_principal") + _pos(a.get("share_principal"), f"{a['id']}.share_principal")
        if parts != tot:
            raise DeltaRefusal("FPLAN_INPUT", f"MIXED_SPLIT_INCONSISTENT: {a['id']}: cash {a.get('cash_principal')} + shares {a.get('share_principal')} = {fs(parts)}, not the stated total {a['total_principal']}; nothing is rebalanced")
    ch = a.get("chronology")
    if ch is not None:
        if k not in AMOUNT_TARGETS or not isinstance(ch, list) or not ch or len(ch) > len(CHRONO_EVENTS):
            raise DeltaRefusal("FPLAN_INPUT", f"{a['id']}: a chronology is a list of dated corporate events of a financing action")
        seen = {}
        for ev in ch:
            if not isinstance(ev, dict) or ev.get("event") not in CHRONO_EVENTS or ev["event"] in seen:
                raise DeltaRefusal("FPLAN_INPUT", f"{a['id']}: chronology events are {', '.join(CHRONO_EVENTS)}, each at most once")
            _date(ev.get("date"), f"{a['id']}.{ev['event'].lower()}")
            if ev.get("basis") not in SUPPORT_BASES:
                raise DeltaRefusal("FPLAN_INPUT", f"{a['id']}.{ev['event'].lower()}: basis must be SOURCE or ASSUMED")
            if ev["basis"] == "SOURCE":
                _ref_pair(ev.get("ref"), f"{a['id']}.{ev['event'].lower()}")
            seen[ev["event"]] = ev["date"]
        if ("EXERCISE" in seen or "EXPIRY" in seen) and k not in ("EQUITY", "CONVERT"):
            raise DeltaRefusal("FPLAN_INPUT", f"{a['id']}: exercise and expiry belong to an equity receipt from an exercised right or to a conversion, not to a {k.lower()}")
        order = [e_ for e_ in ("ANNOUNCEMENT", "PRICING", "CLOSING") if e_ in seen]
        for x_, y_ in zip(order, order[1:]):
            if seen[x_] > seen[y_]:
                raise DeltaRefusal("FPLAN_INPUT", f"CHRONOLOGY_ORDER: {a['id']}: {x_.lower()} {seen[x_]} is after {y_.lower()} {seen[y_]}")
        if "EXERCISE" in seen and "EXPIRY" in seen and seen["EXERCISE"] > seen["EXPIRY"]:
            raise DeltaRefusal("FPLAN_INPUT", f"CHRONOLOGY_ORDER: {a['id']}: exercise {seen['EXERCISE']} is after expiry {seen['EXPIRY']}")
        settle = seen.get("CLOSING") or seen.get("EXERCISE")
        if settle and a.get("date") and a["date"] != settle:
            raise DeltaRefusal("FPLAN_INPUT", f"CHRONOLOGY_CASH_DATE_CONFLICT: {a['id']}: the action is dated {a['date']} but its {'closing' if seen.get('CLOSING') else 'exercise'} is {settle}; the cash date is the settlement date")
        if "EXPIRY" in seen and a.get("date") and a["date"] > seen["EXPIRY"]:
            raise DeltaRefusal("FPLAN_INPUT", f"CHRONOLOGY_ORDER: {a['id']}: settlement {a['date']} is after expiry {seen['EXPIRY']}")
    es = a.get("event_support")
    if es is not None:
        if k not in AMOUNT_TARGETS or not isinstance(es, dict) or set(es) - {"occurrence", "date"}:
            raise DeltaRefusal("FPLAN_INPUT", f"{a['id']}: event support is {{occurrence, date}} on a financing action")
        for part, v in es.items():
            if not isinstance(v, dict) or v.get("basis") not in SUPPORT_BASES:
                raise DeltaRefusal("FPLAN_INPUT", f"{a['id']}.{part}: support basis must be SOURCE or ASSUMED")
            if v["basis"] == "SOURCE":
                _ref_pair(v.get("ref"), f"{a['id']}.{part}")


def event_support(a: dict) -> dict:
    """Separate support of an action's amount, occurrence and date (semantics/3). Absent occurrence/date support is ASSUMED."""
    es = a.get("event_support") or {}
    amt = {s_["target"]: "SOURCE" for s_ in a.get("amount_sources") or []}
    occ = (es.get("occurrence") or {}).get("basis") or "ASSUMED"; dt = (es.get("date") or {}).get("basis") or "ASSUMED"
    keys = [] if not amt else (["all"] if occ == dt == "SOURCE" else [k_ for k_, b in (("occurrence", occ), ("date", dt)) if b != "SOURCE"])
    return {"amount": amt, "occurrence": occ, "date": dt, "labels": {lg: [SUPPORT_LABELS[lg][k_] for k_ in keys] for lg in ("en", "fr")}, "source_supported_event": bool(amt) and occ == dt == "SOURCE"}


def chronology_rows(plan: dict) -> list:
    """Each financing action's distinct dated corporate events (semantics/3) and what they do NOT establish: an announcement or a
    pricing never makes cash; cash is counted only on the action's settlement date under its stated timing."""
    out = []
    for a in plan.get("actions") or []:
        ch = sorted(a.get("chronology") or [], key=lambda e_: (e_["date"], CHRONO_EVENTS.index(e_["event"])))
        if not ch:
            continue
        evs = {e_["event"] for e_ in ch}
        settled = "CLOSING" in evs or "EXERCISE" in evs
        out.append({"action": a["id"], "kind": a["kind"], "settlement_date": a.get("date"), "timing": a.get("timing") or "CONFIRMED", "events": [{k_: e_.get(k_) for k_ in ("event", "date", "basis", "ref")} for e_ in ch],
                    "settlement_evidenced": settled and any(e_["basis"] == "SOURCE" for e_ in ch if e_["event"] in ("CLOSING", "EXERCISE")),
                    "note": None if settled else "announced or priced only: no closing or exercise is recorded; cash counts only under the action's stated timing"})
    return out


def amount_source_rows(plan: dict) -> list:
    """Every sourced action amount (semantics/3): action, kind, target, value, exact association version, support."""
    out = []
    for a in plan.get("actions") or []:
        for s_ in a.get("amount_sources") or []:
            out.append({"action": a["id"], "kind": a["kind"], "target": s_["target"], "value": a.get(s_["target"]), "ref": {"id": s_["id"], "rev": s_["rev"]}, "recorded_state": s_.get("recorded_state"), "bound": s_.get("bound"), "support": event_support(a)})
    return out


def _transfer_rule_v2(plan, a, rule):
    """R03-16 transfer rows: RETAIN keeps the permitted uses (a label change is not a release); RELEASE states new uses under a
    SOURCE (with reference), HYPOTHETICAL or UNKNOWN basis. One currency: a transfer in another currency is refused (no FX)."""
    if rule.get("kind") == "CHANGE":                                              # the R03-15 spelling of a source release
        rule = dict(rule, kind="RELEASE")
    if rule.get("kind") not in ("RETAIN", "RELEASE"):
        raise DeltaRefusal("FPLAN_INPUT", f"{a['id']}: a transfer either RETAINs its restrictions or RELEASEs them under a stated basis")
    if rule["kind"] == "RELEASE":
        if rule.get("basis") not in RELEASE_BASES:
            raise DeltaRefusal("FPLAN_INPUT", f"{a['id']}: a release needs its basis: SOURCE (with reference), HYPOTHETICAL or UNKNOWN")
        if rule["basis"] == "SOURCE" and not rule.get("ref"):
            raise DeltaRefusal("FPLAN_INPUT", f"{a['id']}: a source release needs its reference")
        u = rule.get("new_uses")
        if not (u == ANY or (isinstance(u, list) and u and all(isinstance(v, str) and v for v in u))):
            raise DeltaRefusal("FPLAN_INPUT", f"{a['id']}: a release states the new permitted uses (a list or ANY)")
    pccy = money_unit(plan["money_unit"])[0]
    if (a.get("currency") or pccy) != pccy and not (has_stated_rules(plan) and plan.get("fx")):    # R03-49 wx: a /4.1 plan with stated rates reads it per candidate date
        raise DeltaRefusal("FPLAN_TRANSFER_CURRENCY", f"{a['id']}: a transfer in {a.get('currency')} is refused in this {pccy} plan; nothing is converted")
    if not a.get("from_pool") or not a.get("to_pool"):
        raise DeltaRefusal("FPLAN_INPUT", f"{a['id']}: a transfer names its source and destination accounts")


def _interest_items(plan) -> list:
    """Every separately stated interest amount (semantics/2), with its instrument/facility and stated basis (None = not stated)."""
    out = []
    for o in plan.get("obligations") or []:
        if o.get("instrument_role") == "INTEREST":
            out.append({"id": o["id"], "on": o.get("instrument"), "date": o.get("date"), "basis": o.get("interest_basis"), "where": "obligation"})
    for a in plan.get("actions") or []:
        if a.get("kind") in ("REDEEM", "MIXED", "CONVERT") and a.get("interest") is not None:
            out.append({"id": f"{a['id']}:interest", "on": a.get("instrument"), "date": a.get("date"), "basis": a.get("interest_basis"), "where": "action"})
        if a.get("kind") == "DRAW":
            for n, ie in enumerate(a.get("interest_events") or []):
                out.append({"id": f"{a['id']}:interest:{n + 1}", "on": a.get("facility"), "date": ie.get("date"), "basis": ie.get("interest_basis"), "where": "draw"})
    return out


def _context_items(plan) -> list:
    return [x for coll in ("obligations", "receipts", "actions") for x in (plan.get(coll) or [])] + list((plan.get("opening") or {}).get("pools") or [])


def cited_amount_bindings(plan: dict) -> list:
    """Explicit equality bindings only; a supporting context is not an amount source.

    Covers the original SOURCE/ref spelling and semantics/3 action targets.
    Free-form historical references are not interpreted as citation.value.
    """
    out = []
    for x in _context_items(plan):
        ref = x.get("ref")
        if x.get("origin") == "SOURCE" and isinstance(ref, dict) and ref.get("field") == "citation.value":
            target = "gross" if "gross" in x and "amount" not in x else "amount"
            out.append({"item": x.get("id") or x.get("key"), "target": target,
                        "value": x.get(target), "ref": ref, "context_ref": x.get("context_ref")})
    for a in plan.get("actions") or []:
        for ref in a.get("amount_sources") or []:
            out.append({"item": a["id"], "target": ref["target"], "value": a.get(ref["target"]),
                        "ref": ref, "context_ref": ref})
    return out


def _uses(x) -> str | list:
    u = x.get("permitted_uses")
    if u in (None, UNKNOWN_USES):
        return UNKNOWN_USES
    if u == ANY or u == [ANY]:
        return ANY
    if not isinstance(u, list) or not u or not all(isinstance(v, str) and v for v in u):
        raise DeltaRefusal("FPLAN_INPUT", f"{x.get('id') or x.get('key')}: permitted uses must be a list, 'ANY' or 'UNKNOWN'")
    return sorted(set(u))


def _ordering_check(plan):
    """Stated same-day precedence: every edge is (later, earlier). A cycle or a contradiction is refused."""
    od = plan.get("ordering") or {}
    if od.get("same_day") not in (None, "UNKNOWN") + ORDERS:
        raise DeltaRefusal("FPLAN_INPUT", "same-day order must be UNKNOWN, RECEIPTS_FIRST or PAYMENTS_FIRST")
    if od.get("same_day") in ORDERS and od.get("basis") not in ("SOURCE", "ASSUMPTION"):
        raise DeltaRefusal("FPLAN_INPUT", "a stated same-day order needs its basis: SOURCE (with reference) or ASSUMPTION")
    edges = od.get("precedence") or []
    g = {}
    for e in edges:
        if not (isinstance(e, list) and len(e) == 2):
            raise DeltaRefusal("FPLAN_INPUT", "precedence entries are [later_id, earlier_id]")
        if is_v2(plan) and e[0] == e[1]:
            raise DeltaRefusal("FPLAN_ORDER_SELF_EDGE", f"{e[0]} cannot come after itself; nothing was run")
        g.setdefault(e[0], set()).add(e[1])
    state = {}

    def visit(n, path):
        if state.get(n) == 1:
            raise DeltaRefusal("FPLAN_ORDER_CYCLE", f"the stated same-day order is a cycle: {' → '.join(path + [n])}; nothing was run")
        if state.get(n) == 2:
            return
        state[n] = 1
        for m in sorted(g.get(n, ())):
            visit(m, path + [n])
        state[n] = 2
    for n in sorted(g):
        visit(n, [])


# ---------------------------------------------------------------- dated capacity and principal ledgers
def _fee(a, gross: D) -> D:
    fee = a.get("fee") or {}
    if fee.get("amount") is not None:
        f = _pos(fee["amount"], f"{a['id']}.fee")
    elif fee.get("percent") is not None:
        f = gross * _pos(fee["percent"], f"{a['id']}.fee percent") / D(100)
    else:
        f = D(0)
    if f > gross:
        raise DeltaRefusal("FPLAN_INPUT", f"{a['id']}: the fee exceeds the gross amount")
    return f


def _include_receipt(plan, a) -> tuple:
    """(included, reason). Unknown date, unknown timing or an unselected expected close keeps a receipt out of the cash run."""
    t = a.get("timing") or "CONFIRMED"
    if a.get("date") is None or t == "UNKNOWN":
        return False, "TIMING_UNKNOWN"
    if t == "EXPECTED_ON_OR_ABOUT" and not (plan.get("scenarios") or {}).get("expected_close"):
        return False, "EXPECTED_CLOSE_NOT_CONFIRMED"
    return True, ("ASSUMED_EXPECTED_CLOSE" if t == "EXPECTED_ON_OR_ABOUT" else t)


def capacity_ledger(plan: dict) -> dict:
    """Facility by facility, in date order over the whole timeline. Draw problems make the plan INVALID (nothing is run)."""
    fac = {f["id"]: f for f in plan.get("facilities") or []}; out = {}; problems = []
    for fid, f in fac.items():
        avail = None if f.get("capacity") is None else _pos(f["capacity"], fid); outst = _pos(f.get("outstanding") or "0", fid)
        rows = []
        acts = sorted([a for a in plan.get("actions") or [] if a.get("facility") == fid and a["kind"] in ("DRAW", "REPAY")], key=lambda a: (a.get("date") or "9999-99-99", 0 if a["kind"] == "DRAW" else 1))
        for a in acts:
            if a["kind"] == "DRAW":
                inc, why = _include_receipt(plan, a)
                g = _pos(a["gross"], a["id"]); fee = _fee(a, g)
                if not inc:
                    rows.append({"action": a["id"], "date": a.get("date"), "kind": "DRAW", "state": "NOT_RUN", "reason": why, "gross": fs(g)}); continue
                bad = None
                if f["kind"] == "UNKNOWN":
                    bad = ("AVAILABILITY_RULE_UNKNOWN", "the facility's availability rule is unknown: it supplies no cash")
                elif f.get("confirmed") is False:
                    bad = ("AVAILABILITY_UNCONFIRMED", "the facility's availability is not confirmed: it supplies no cash")
                elif f.get("expiry") and a["date"] > f["expiry"]:
                    bad = ("FACILITY_EXPIRED", f"the facility expired on {f['expiry']}: it supplies no cash, even below its nominal capacity")
                elif avail is None:
                    bad = ("CAPACITY_NOT_STATED", "the remaining availability is not stated: a draw cannot be shown to fit")
                elif g > avail:
                    bad = ("CAPACITY_EXCEEDED", f"draw {fs(g)} exceeds the remaining availability {fs(avail)}")
                if bad:
                    problems.append({"action": a["id"], "code": bad[0], "detail": bad[1]}); rows.append({"action": a["id"], "date": a["date"], "kind": "DRAW", "state": "INVALID", "code": bad[0], "gross": fs(g)}); continue
                avail -= g; outst += g
                rows.append({"action": a["id"], "date": a["date"], "kind": "DRAW", "state": "OK", "gross": fs(g), "fee": fs(fee), "net_receipt": fs(g - fee), "available_after": fs(avail), "outstanding_after": fs(outst)})
            else:
                amt = _pos(a["amount"], a["id"])
                if amt > outst:
                    problems.append({"action": a["id"], "code": "OVER_REPAYMENT", "detail": f"repayment {fs(amt)} exceeds the outstanding principal {fs(outst)}"}); rows.append({"action": a["id"], "date": a.get("date"), "kind": "REPAY", "state": "INVALID", "code": "OVER_REPAYMENT"}); continue
                outst -= amt; restored = False
                if f["kind"] == "REVOLVING" and avail is not None:
                    lim = _pos(f.get("limit") or f.get("capacity"), fid); avail = min(lim, avail + amt); restored = True
                rows.append({"action": a["id"], "date": a.get("date"), "kind": "REPAY", "state": "OK", "amount": fs(amt), "available_after": fs(avail), "outstanding_after": fs(outst), "availability_restored": restored,
                             "rule": "explicit revolving rule: " + (f.get("reborrow_rule") or {}).get("basis", "") if restored else "non-revolving (or unknown): a repayment does not restore availability"})
        out[fid] = {"kind": f["kind"], "expiry": f.get("expiry"), "confirmed": f.get("confirmed", True), "start_available": None if f.get("capacity") is None else fs(_pos(f["capacity"], fid)), "end_available": fs(avail) if avail is not None else None, "end_outstanding": fs(outst), "rows": rows}
    return {"facilities": out, "problems": problems}


def facility_terms(plan: dict, cap_fac: dict) -> dict:
    """R03-45 ze (order §15): the seven facility amounts kept apart, read from the plan and its capacity ledger (derived; nothing saved):
    limit (stated facility size, or None: the plan records only the remaining availability), committed (CONFIRMED | NOT_CONFIRMED |
    RULE_UNKNOWN), available_start (stated remaining availability), drawn (gross of the draws that ran), remaining (availability after the
    plan), proceeds_gross, fees, usable_net by permitted use (net receipts; cash restricted to a use pays only that use) and their total."""
    fac = {f["id"]: f for f in plan.get("facilities") or []}; acts = {a.get("id"): a for a in plan.get("actions") or []}; out = {}
    for fid, c in (cap_fac or {}).items():
        f = fac.get(fid) or {}; ok = [r_ for r_ in c.get("rows") or [] if r_.get("kind") == "DRAW" and r_.get("state") == "OK"]
        by = {}
        for r_ in ok:
            u = acts.get(r_["action"], {}).get("permitted_uses") or "UNKNOWN"; u = ",".join(u) if isinstance(u, list) else str(u)
            by[u] = by.get(u, D(0)) + _dec(r_["net_receipt"])
        g = sum((_dec(r_["gross"]) for r_ in ok), D(0)); fee = sum((_dec(r_["fee"]) for r_ in ok), D(0))
        out[fid] = {"kind": c.get("kind"), "limit": fs(_dec(f["limit"])) if f.get("limit") not in (None, "") else None,
                    "committed": "RULE_UNKNOWN" if f.get("kind") == "UNKNOWN" else ("NOT_CONFIRMED" if f.get("confirmed") is False else "CONFIRMED"),
                    "available_start": c.get("start_available"), "drawn": fs(g), "remaining": c.get("end_available"), "outstanding_end": c.get("end_outstanding"),
                    "proceeds_gross": fs(g), "fees": fs(fee), "usable_net": {k: fs(v) for k, v in sorted(by.items())}, "usable_net_total": fs(g - fee),
                    "not_run": [r_["action"] for r_ in c.get("rows") or [] if r_.get("state") in ("NOT_RUN", "INVALID")]}
    return out


def shares_for(principal_money: D, money_scale: int, conv: dict, share_unit_scale: int, policy: str | None, cash_in_lieu: dict | None) -> dict:
    """Exact share count from a conversion term in its SOURCE form. PRICE: money ÷ price per share. PER_1000: money ÷ 1,000 × rate.
    Rational throughout; a fractional result needs a stated policy; cash in lieu needs a stated reference price."""
    money = Fraction(principal_money) * money_scale
    val = Fraction(_pos(conv["value"], "conversion"))
    if conv["form"] == "PRICE":
        if val == 0:
            raise DeltaRefusal("FPLAN_INPUT", "conversion price cannot be zero")
        single = money / val; rule = "principal ÷ conversion price per share"
    else:
        single = money / 1000 * val; rule = "principal ÷ 1,000 × shares per 1,000"
    out = {"source_form": conv["form"], "source_value": conv["value"], "rule": rule, "exact_single_shares": fs(single)}
    if single.denominator == 1:
        return out | {"state": "EXACT", "single_shares": single, "value": single / share_unit_scale, "fraction": "0"}
    if policy is None:
        return out | {"state": "UNRESOLVED", "blocked_by": "share_policy", "detail": "the exact share count has a fraction of a share and no rounding policy is stated"}
    whole = Fraction(math.floor(single)); frac = single - whole
    res = out | {"state": "ROUNDED", "policy": policy, "single_shares": whole, "value": whole / share_unit_scale, "fraction": fs(frac)}
    if policy == "FLOOR_CASH_IN_LIEU":
        if not cash_in_lieu or cash_in_lieu.get("reference_price") is None or not cash_in_lieu.get("rule"):
            return out | {"state": "UNRESOLVED", "blocked_by": "cash_in_lieu", "detail": "cash in lieu needs a separately stated reference price and payment rule"}
        res["cash_in_lieu_money"] = frac * Fraction(_pos(cash_in_lieu["reference_price"], "reference price")) / money_scale
    return res


def principal_ledger(plan: dict, unexecuted: set, prorata: dict) -> dict:
    """Instrument by instrument, settlements in date order (same day: listed order). Over-retirement makes the plan INVALID;
    a missing policy makes the settlement BLOCKED (unresolved). `unexecuted`/`prorata` come from the cash run."""
    ins = {i["id"]: i for i in plan.get("instruments") or []}; ms = money_unit(plan["money_unit"])[1]; ss = share_scale(plan.get("share_unit") or "millions of shares")
    out, problems, blocked, share_events, cash_events = {}, [], [], [], []
    order = {a["id"]: n for n, a in enumerate(plan.get("actions") or [])}
    for iid, i in ins.items():
        feats = [f for f in i.get("features") or [] if f in UNSUPPORTED_FEATURES] + [f for f in i.get("features") or [] if f not in UNSUPPORTED_FEATURES]
        outst = Fraction(_pos(i["principal"], iid)); rows = []
        acts = sorted([a for a in plan.get("actions") or [] if a.get("instrument") == iid], key=lambda a: (a.get("date") or "9999-99-99", order[a["id"]]))
        for a in acts:
            if feats:
                blocked.append({"action": a["id"], "code": "UNSUPPORTED_CONTRACT_FEATURE", "detail": "the instrument states features this workbench does not model: " + ", ".join(UNSUPPORTED_FEATURES.get(f, f + " (undeclared)") for f in feats)})
                rows.append({"action": a["id"], "state": "BLOCKED_UNSUPPORTED", "features": feats}); continue
            if a.get("date") is None:
                blocked.append({"action": a["id"], "code": "TIMING_UNKNOWN", "detail": "a settlement with no date is not run"}); rows.append({"action": a["id"], "state": "NOT_RUN", "reason": "TIMING_UNKNOWN"}); continue
            k = a["kind"]
            cash_p = Fraction(_pos(a["principal"], a["id"]) if k == "REDEEM" else (_pos(a["cash_principal"], a["id"]) if k == "MIXED" else D(0)))
            share_p = Fraction(_pos(a["principal"], a["id"]) if k == "CONVERT" else (_pos(a["share_principal"], a["id"]) if k == "MIXED" else D(0)))
            req = cash_p + share_p
            if req > outst:
                problems.append({"action": a["id"], "code": "OVER_RETIREMENT", "detail": f"{fs(req)} of principal would be retired on {a['date']} but only {fs(outst)} is outstanding (labels do not change this)"})
                rows.append({"action": a["id"], "date": a["date"], "state": "INVALID", "code": "OVER_RETIREMENT", "requested": fs(req), "outstanding_before": fs(outst)}); continue
            if req < outst and not (i.get("partial_settlement") or {}).get("permitted"):
                blocked.append({"action": a["id"], "code": "PARTIAL_SETTLEMENT_POLICY_MISSING", "detail": f"retiring {fs(req)} of {fs(outst)} needs an explicit partial-settlement permission for {iid}; the calendar's partial-payment convention is not one"})
                rows.append({"action": a["id"], "date": a["date"], "state": "BLOCKED_POLICY", "code": "PARTIAL_SETTLEMENT_POLICY_MISSING"}); continue
            sh = None
            if share_p > 0:
                if not i.get("conversion"):
                    blocked.append({"action": a["id"], "code": "CONVERSION_TERM_MISSING", "detail": "no conversion term is stated"}); rows.append({"action": a["id"], "state": "BLOCKED_POLICY", "code": "CONVERSION_TERM_MISSING"}); continue
                sh = shares_for(D(share_p.numerator) / D(share_p.denominator), ms, i["conversion"], ss, i.get("share_policy"), i.get("cash_in_lieu"))
                if sh["state"] == "UNRESOLVED":
                    blocked.append({"action": a["id"], "code": "SHARE_POLICY_MISSING" if sh["blocked_by"] == "share_policy" else "CASH_IN_LIEU_TERMS_MISSING", "detail": sh["detail"], "exact_single_shares": sh["exact_single_shares"]})
                    rows.append({"action": a["id"], "date": a["date"], "state": "BLOCKED_POLICY", "code": sh["blocked_by"], "exact_single_shares": sh["exact_single_shares"]}); continue
            if a["id"] in unexecuted:
                rows.append({"action": a["id"], "date": a["date"], "state": "UNEXECUTED_CASH_NOT_PAID", "requested": fs(req), "outstanding_before": fs(outst), "outstanding_after": fs(outst),
                             "detail": "the cash leg was not paid in full and no partial-retirement rule maps a paid part: nothing is retired, later obligations stay"}); continue
            retired = req
            if a["id"] in prorata:
                paid_frac = prorata[a["id"]]; retired = cash_p * paid_frac
                rows.append({"action": a["id"], "date": a["date"], "state": "PARTLY_EXECUTED_PRO_RATA", "requested": fs(req), "retired": fs(retired), "rule": (i.get("partial_funding_rule") or {}), "outstanding_after": fs(outst - retired)})
                outst -= retired; continue
            outst -= retired
            if share_p > 0:
                share_events.append({"action": a["id"], "date": a["date"], "new_shares": sh["value"], "single_shares": sh["single_shares"], "derivation": {k_: (fs(v) if isinstance(v, (Fraction, D)) else v) for k_, v in sh.items()}})
                if sh.get("cash_in_lieu_money"):
                    cash_events.append({"id": f"{a['id']}:cash_in_lieu", "date": a["date"], "amount": sh["cash_in_lieu_money"], "use": a.get("use") or "debt", "entity": a.get("entity") or plan.get("entity"), "label": "cash in lieu of a fractional share"})
            rows.append({"action": a["id"], "date": a["date"], "kind": k, "state": "EXECUTED", "cash_principal": fs(cash_p), "share_principal": fs(share_p), "retired": fs(retired), "outstanding_after": fs(outst),
                         "new_shares": fs(sh["value"]) if sh else "0", "conversion_cash_receipt": "0", "basis": a.get("basis")})
        out[iid] = {"start_principal": fs(_pos(i["principal"], iid)), "end_outstanding": fs(outst), "rows": rows, "features_refused": feats}
    return {"instruments": out, "problems": problems, "blocked": blocked, "share_events": share_events, "extra_payments": cash_events}


def _outstanding_at(pl, iid, dt) -> D:
    o = _fr(pl["instruments"][iid]["start_principal"])
    for r_ in pl["instruments"][iid]["rows"]:
        if r_.get("state") in ("EXECUTED", "PARTLY_EXECUTED_PRO_RATA") and r_["date"] <= dt:
            o -= _fr(r_["retired"])
    return o


def _fr(v) -> Fraction:
    v = str(v)
    return Fraction(int(v.split("/")[0]), int(v.split("/")[1])) if "/" in v else Fraction(D(v))


def _dec(v) -> D:
    return D(v.numerator) / D(v.denominator) if isinstance(v, Fraction) else D(v)


# ---------------------------------------------------------------- compile to the dated ledger
def _lot_key(entity, uses) -> str:
    return f"{entity or '?'}|{uses if isinstance(uses, str) else ','.join(uses)}"


def _principal_changes(plan) -> dict:
    """Dates of every principal-changing action per instrument or facility (increases and decreases)."""
    ch = {}
    for a in plan.get("actions") or []:
        if a.get("date") is None:
            continue
        if a["kind"] in ("REDEEM", "CONVERT", "MIXED"):
            ch.setdefault(a.get("instrument"), []).append(a["date"])
        elif a["kind"] in ("DRAW", "REPAY"):
            ch.setdefault(a.get("facility"), []).append(a["date"])
    return {k: sorted(v) for k, v in ch.items()}


def _outstanding_any(plan, pl0, cap, on, dt):
    """Outstanding principal of an instrument (principal ledger) or facility (capacity ledger) after every change dated <= dt."""
    if on in pl0["instruments"]:
        return _outstanding_at(pl0, on, dt)
    f = cap["facilities"].get(on)
    if f is None:
        return None
    o = Fraction(_pos(next((x.get("outstanding") or "0") for x in plan.get("facilities") or [] if x["id"] == on), on))
    for r_ in f["rows"]:
        if r_.get("state") == "OK" and (r_.get("date") or "9999") <= dt:
            o += Fraction(D(r_["gross"])) if r_["kind"] == "DRAW" else -Fraction(D(r_["amount"]))
    return o


def interest_scope(plan, item, ch, pl0, cap) -> dict:
    """Semantics/2 interest scope of one separately stated interest amount. Not an accrual engine: no day count, proration,
    PIK, cure, default or arrears. Returns the basis, the classification and whether the stated amount may be used."""
    b = item["basis"] or {"kind": "UNKNOWN", "origin": "NOT_STATED"}
    kind = b.get("kind", "UNKNOWN"); dt = item["date"]; on = item["on"]
    dates = [d_ for d_ in ch.get(on, []) if dt is not None and d_ <= dt]
    out = {"item": item["id"], "on": on, "date": dt, "basis": kind, "basis_origin": b.get("origin") or "NOT_STATED", "basis_ref": b.get("ref"),
           "principal_changes_on_or_before": dates}
    if not dates:
        return out | {"state": "UNAFFECTED", "amount_usable": True}
    full = (_outstanding_any(plan, pl0, cap, on, dt) == 0)
    if kind == "FIXED_STATED_CASH":
        return out | {"state": "FIXED_STATED_CASH_AFTER_FULL_RETIREMENT" if full else "FIXED_STATED_CASH", "amount_usable": True,
                      "note": "stated as a fixed cash amount independent of the remaining principal" + ("; the instrument is fully retired before this date (actual accrued interest can survive repayment; this flag is not a claim that it cannot)" if full else "")}
    if full:
        return out | {"state": "MODEL_INPUT_CONFLICT_AFTER_FULL_RETIREMENT", "amount_usable": False,
                      "note": "separately stated interest after a full retirement: an unresolved obligation, never silently paid or dropped"}
    if dt in dates:
        return out | {"state": "UNRESOLVED_SAME_DAY_PRINCIPAL_CHANGE", "amount_usable": False, "note": "interest on the same date as a principal change; no coupon convention or legal date priority is inferred"}
    return out | {"state": "UNRESOLVED_PRINCIPAL_CHANGED", "amount_usable": False, "note": "the principal changed before this date; the stated amount is not kept and no prorated amount is invented"}


def _compile(plan: dict, unexecuted: set, prorata: dict) -> dict:
    """The plan as a cashtrace ledger. Returns the ledger, the principal and capacity ledgers and what was kept out."""
    pccy = money_unit(plan["money_unit"])[0]; ent0 = plan.get("entity"); hz = plan.get("horizon_end")
    cap = capacity_ledger(plan); pl = principal_ledger(plan, unexecuted, prorata)
    lots, events, kept_out, fx = {}, [], [], []
    v2 = is_v2(plan); iscope = {}
    if v2:
        pl0 = principal_ledger(plan, set(), {}); ch = _principal_changes(plan); condv = plan.get("conditional_values") or {}
        for it in _interest_items(plan):
            iscope[it["id"]] = interest_scope(plan, it, ch, pl0, cap)

    def interest_amount(ev):
        """semantics/2: an affected, non-fixed interest amount is unknown (or a labelled conditional value)."""
        sc = iscope.get(ev["id"])
        if not v2 or sc is None or sc["amount_usable"]:
            return ev
        ev = dict(ev, _stated_amount=fs(_dec(ev["amount"])) if ev.get("amount") is not None else None, _unknown=sc["state"])
        if condv.get(ev["id"]) is not None:
            return dict(ev, amount=_pos(condv[ev["id"]], f"conditional value for {ev['id']}"), _conditional=True, origin="CONDITIONAL_ASSUMPTION")
        return dict(ev, amount=None)

    def lot(entity, uses, label):
        k = _lot_key(entity, uses)
        lots.setdefault(k, {"key": k, "entity": entity, "uses": uses, "labels": set(), "opening": D(0)}); lots[k]["labels"].add(label or "")
        return k

    def in_horizon(dt):
        return hz is None or dt <= hz
    fxc, conv = [], {}                                                       # R03-49 wf: a /4.1 plan with dated rates converts foreign items exactly (fxcarry)

    def foreign(item, iid, kind, when):
        if not plan.get("fx"):
            return False
        from v9.delta import fxcarry as _FX
        v, rec = _FX.plan_amount(plan, item, "amount", when, pccy, money_unit(plan["money_unit"])[1])
        if v is None:
            fx.append({"item": iid, "kind": kind, "currency": _currency(plan, item), "amount": item["amount"], "code": rec["code"], "detail": rec["detail"]}); return False
        conv[iid] = v; fxc.append(dict(rec, item=iid, kind=kind)); return True

    def amt(item, iid):
        return conv[iid] if iid in conv else _amount_in_plan(plan, item)
    for p in (plan.get("opening") or {}).get("pools") or []:
        ccy = _currency(plan, p)
        if ccy != pccy and not foreign(p, p["key"], "pool", (plan.get("opening") or {}).get("as_of")):
            if not plan.get("fx"):
                fx.append({"item": p["key"], "kind": "pool", "currency": ccy, "amount": p["amount"]})
            continue
        k = lot(p.get("entity", ent0), _uses(p), p.get("label") or p["key"]); lots[k]["opening"] += amt(p, p["key"])
    for r_ in plan.get("receipts") or []:
        ccy = _currency(plan, r_)
        if ccy != pccy and not foreign(r_, r_["id"], "receipt", r_.get("date")):
            if not plan.get("fx"):
                fx.append({"item": r_["id"], "kind": "receipt", "currency": ccy, "amount": r_["amount"]})
            continue
        inc, why = _include_receipt(plan, r_)
        if not inc:
            kept_out.append({"item": r_["id"], "reason": why}); continue
        if not in_horizon(r_["date"]):
            kept_out.append({"item": r_["id"], "reason": "AFTER_HORIZON"}); continue
        events.append({"id": r_["id"], "date": r_["date"], "kind": "receipt", "account": lot(r_.get("entity", ent0), _uses(r_), r_.get("pool") or r_.get("label")), "amount": amt(r_, r_["id"]), "label": r_.get("label"), "origin": r_.get("origin"), "_timing": why})
    capok = {r_["action"]: r_ for f in cap["facilities"].values() for r_ in f["rows"] if r_.get("state") == "OK"}
    for a in plan.get("actions") or []:
        k = a["kind"]; ccy = _currency(plan, a)
        if ccy != pccy and k in ("DRAW", "EQUITY", "REPAY", "REDEEM", "MIXED", "TRANSFER"):
            row = {"item": a["id"], "kind": k, "currency": ccy, "amount": a.get("gross") or a.get("amount") or a.get("principal")}
            if plan.get("fx"):                                              # R03-49 wx: on a plan with stated rates, name the missing fact (which date's rate)
                from v9.delta import fxdates as _FXD
                row.update(_FXD.blocked_record(plan, a))
            fx.append(row); continue
        if k in ("DRAW", "EQUITY"):
            inc, why = _include_receipt(plan, a)
            if not inc:
                kept_out.append({"item": a["id"], "reason": why}); continue
            if k == "DRAW" and a["id"] not in capok:
                continue                                                    # invalid draws are plan problems; nothing runs anyway
            if not in_horizon(a["date"]):
                kept_out.append({"item": a["id"], "reason": "AFTER_HORIZON"}); continue
            g = _amount_in_plan(plan, a, "gross"); fee = _fee(a, g)
            ft = ((a.get("fee") or {}).get("timing") or "WITHHELD") if v2 else "WITHHELD"
            events.append({"id": f"{a['id']}:receipt", "date": a["date"], "kind": "receipt", "account": lot(a.get("entity", ent0), _uses(a), a.get("pool") or a.get("label")), "amount": g - fee if ft == "WITHHELD" else g, "label": a.get("label"), "origin": a.get("origin"), "_timing": why, "_gross": g, "_fee": fee, "_fee_timing": ft, "_action": a["id"]})
            if ft != "WITHHELD" and fee > 0:                                # semantics/2: a separately payable fee is its own typed component
                events.append({"id": f"{a['id']}:fee", "date": a["date"], "kind": "payment", "use": (a.get("fee") or {}).get("use") or "financing_fee", "entity": a.get("entity", ent0), "amount": fee,
                               "label": f"{a.get('label') or a['id']}: separately payable fee ({ft.lower().replace('_', '-')})", "origin": a.get("origin"), "_obligation": True, "_fee_of": a["id"], "_fee_timing": ft,
                               "_intrinsic_after": [f"{a['id']}:receipt"] if ft == "POST_DISBURSEMENT" else []})
                if ft == "PRE_DISBURSEMENT":
                    events[-2]["_intrinsic_after"] = [f"{a['id']}:fee"]
            for n, ie in enumerate(a.get("interest_events") or []):
                if in_horizon(ie["date"]):
                    events.append(interest_amount({"id": f"{a['id']}:interest:{n + 1}", "date": _date(ie["date"], a["id"]), "kind": "payment", "use": ie.get("use") or "debt", "entity": a.get("entity", ent0), "amount": _pos(ie["amount"], a["id"]), "label": f"{a.get('label') or a['id']}: stated cash interest", "origin": ie.get("origin") or a.get("origin"), "_obligation": True, "_interest_on": a.get("facility")}))
        elif k == "REPAY":
            if a.get("date") is None:
                kept_out.append({"item": a["id"], "reason": "TIMING_UNKNOWN"}); continue
            if not any(r_["action"] == a["id"] and r_["state"] == "OK" for f in cap["facilities"].values() for r_ in f["rows"]):
                continue
            if in_horizon(a["date"]):
                events.append({"id": f"{a['id']}:repay", "date": a["date"], "kind": "payment", "use": a.get("use") or "debt", "entity": a.get("entity", ent0), "amount": _amount_in_plan(plan, a), "label": a.get("label"), "origin": a.get("origin"), "_action": a["id"]})
        elif k in ("REDEEM", "MIXED"):
            row = next((r_ for r_ in pl["instruments"][a["instrument"]]["rows"] if r_["action"] == a["id"]), None)
            if a.get("interest") is not None and a.get("date") and in_horizon(a["date"]) and (row or {}).get("state") not in ("INVALID",):
                events.append(interest_amount({"id": f"{a['id']}:interest", "date": a["date"], "kind": "payment", "use": a.get("use") or "debt", "entity": a.get("entity", ent0), "amount": _pos(a["interest"], a["id"]), "label": f"{a.get('label') or a['id']}: cash interest (separate from principal; due whether or not the principal is settled)", "origin": a.get("origin"), "_obligation": True}))
            if row is None or row["state"] not in ("EXECUTED", "PARTLY_EXECUTED_PRO_RATA") or a["id"] in unexecuted:
                continue
            cash_amt = _pos(a.get("cash_amount") or (a["principal"] if k == "REDEEM" else a["cash_principal"]), a["id"])
            if a["id"] in prorata:
                cash_amt = _dec(Fraction(cash_amt) * prorata[a["id"]])
            if in_horizon(a["date"]):
                events.append({"id": f"{a['id']}:cash", "date": a["date"], "kind": "payment", "use": a.get("use") or "debt", "entity": a.get("entity", ent0), "amount": cash_amt, "label": a.get("label"), "origin": a.get("origin"), "_settlement": a["id"]})
        elif k == "CONVERT":
            if a.get("interest") is not None and a.get("date") and in_horizon(a["date"]):
                events.append(interest_amount({"id": f"{a['id']}:interest", "date": a["date"], "kind": "payment", "use": a.get("use") or "debt", "entity": a.get("entity", ent0), "amount": _pos(a["interest"], a["id"]), "label": f"{a.get('label') or a['id']}: cash interest still payable", "origin": a.get("origin"), "_obligation": True}))
        elif k == "TRANSFER" and v2:
            if a.get("date") is None:
                kept_out.append({"item": a["id"], "reason": "TIMING_UNKNOWN"}); continue
            if not in_horizon(a["date"]):
                kept_out.append({"item": a["id"], "reason": "AFTER_HORIZON"}); continue
            rule = dict(a["restriction_rule"]); rule["kind"] = "RELEASE" if rule["kind"] == "CHANGE" else rule["kind"]
            f_ent = a.get("from_entity", ent0); f_uses = _uses({"permitted_uses": a.get("from_uses"), "id": a["id"]})
            t_ent = a["to_entity"] if "to_entity" in a else f_ent
            src = lot(f_ent, f_uses, a.get("from_pool"))
            unknown = None
            if rule["kind"] == "RETAIN":
                t_uses = f_uses
            else:
                t_uses = _uses({"permitted_uses": rule.get("new_uses"), "id": a["id"]})
                if rule["basis"] == "UNKNOWN":
                    unknown = "RELEASE_AUTHORITY_UNKNOWN"
            if not t_ent:
                unknown = unknown or "ENTITY_COMPATIBILITY_UNKNOWN"; t_ent = ent0
            dst = lot(t_ent, t_uses, a.get("to_pool"))
            if dst == src and not unknown:
                kept_out.append({"item": a["id"], "reason": "RESTRICTIONS_RETAINED_LABEL_ONLY", "detail": f"moving cash from '{a.get('from_pool')}' to '{a.get('to_pool')}' keeps its entity and permitted uses: a label change is not a release"}); continue
            events.append({"id": a["id"], "date": a["date"], "kind": "transfer", "from": src, "to": dst, "amount": _amount_in_plan(plan, a), "label": a.get("label"), "origin": a.get("origin"),
                           "_rule": rule, "_release_basis": rule.get("basis") if rule["kind"] == "RELEASE" else "RETAIN", "_unknown_effect": unknown})
        elif k == "TRANSFER":
            if a.get("date") is None:
                kept_out.append({"item": a["id"], "reason": "TIMING_UNKNOWN"}); continue
            src = lot(a.get("from_entity", ent0), _uses({"permitted_uses": a.get("from_uses"), "id": a["id"]}), a.get("from_pool"))
            rule = a["restriction_rule"]
            if rule["kind"] == "RETAIN":
                kept_out.append({"item": a["id"], "reason": "RESTRICTIONS_RETAINED_LABEL_ONLY", "detail": "moving cash between account labels keeps its permitted uses; eligibility is unchanged"}); continue
            dst = lot(a.get("to_entity", ent0), _uses({"permitted_uses": rule["new_uses"], "id": a["id"]}), a.get("to_pool"))
            events.append({"id": a["id"], "date": a["date"], "kind": "transfer", "from": src, "to": dst, "amount": _amount_in_plan(plan, a), "label": a.get("label"), "origin": "SOURCE", "_rule": rule})
    for o in plan.get("obligations") or []:
        ccy = _currency(plan, o)
        if ccy != pccy and not foreign(o, o["id"], "obligation", o.get("date")):
            if not plan.get("fx"):
                fx.append({"item": o["id"], "kind": "obligation", "currency": ccy, "amount": o["amount"]})
            continue
        if o.get("date") is None:
            kept_out.append({"item": o["id"], "reason": "OBLIGATION_DATE_UNKNOWN"}); continue
        if not v2 and o.get("instrument") and o.get("instrument_role") == "INTEREST" and _outstanding_at(pl, o["instrument"], o["date"]) == 0:
            kept_out.append({"item": o["id"], "reason": "INSTRUMENT_RETIRED_BEFORE_DATE"}); continue        # semantics/1 (legacy) only
        if not in_horizon(o["date"]):
            kept_out.append({"item": o["id"], "reason": "AFTER_HORIZON"}); continue
        events.append(interest_amount({"id": o["id"], "date": o["date"], "kind": "payment", "use": o["use"], "entity": o.get("entity", ent0), "amount": amt(o, o["id"]), "label": o.get("label"), "origin": o.get("origin"), "_obligation": True}))
    for iid, i in {i["id"]: i for i in plan.get("instruments") or []}.items():
        mt = i.get("maturity")
        if mt and mt.get("date"):
            amt = _outstanding_at(pl, iid, mt["date"])
            if amt > 0:
                if in_horizon(mt["date"]):
                    events.append({"id": f"{iid}:maturity", "date": mt["date"], "kind": "payment", "use": mt.get("use") or "debt", "entity": i.get("entity", ent0), "amount": amt, "label": f"{i.get('label') or iid}: principal outstanding at maturity", "origin": mt.get("origin"), "_obligation": True, "_instrument": iid})
                else:
                    kept_out.append({"item": f"{iid}:maturity", "reason": "AFTER_HORIZON", "date": mt["date"], "amount": fs(amt)})
    for ce in pl["extra_payments"]:
        if in_horizon(ce["date"]):
            events.append(dict(ce, kind="payment", origin="ASSUMPTION", _obligation=True))
    # eligibility: a payment key is use@entity; a lot may pay only its own entity's listed uses; unknown pays nothing
    pay_keys = sorted({f"{e['use']}@{e.get('entity') or '?'}" for e in events if e["kind"] == "payment"})
    accts = []
    for k, L in sorted(lots.items(), key=lambda kv: (kv[1]["uses"] == ANY, kv[1]["uses"] == UNKNOWN_USES, len(kv[1]["uses"]) if isinstance(kv[1]["uses"], list) else 99, kv[0])):
        if L["uses"] == UNKNOWN_USES or not L["entity"]:
            allowed = ["__eligibility_unknown__"]
        elif L["uses"] == ANY:
            allowed = [p for p in pay_keys if p.endswith("@" + L["entity"])] or ["__no_listed_use__"]
        else:
            allowed = [f"{u}@{L['entity']}" for u in L["uses"]]
        accts.append({"key": k, "opening": format(L["opening"], "f"), "allowed_uses": allowed, "restriction_basis": "IMPLEMENTATION_LIMIT" if L["uses"] == ANY else "SCENARIO_POLICY"})
    prec = {}
    for later, earlier in (plan.get("ordering") or {}).get("precedence") or []:
        prec.setdefault(later, []).append(earlier)
    lg_events = []
    idmap = {}
    for e in events:
        idmap[e["id"]] = e
    resolution = _resolve_order(plan, events) if v2 else None
    for e in events:
        ev = {"id": e["id"], "date": e["date"], "kind": e["kind"], "label": e.get("label"), "amount": format(_dec(e["amount"]), "f") if e.get("amount") is not None else None}
        if e.get("amount") is None:
            ev["unknown_amount"] = e.get("_unknown") or "UNRESOLVED"
        if e["kind"] == "receipt":
            ev["account"] = e["account"]
        elif e["kind"] == "payment":
            ev["use"] = f"{e['use']}@{e.get('entity') or '?'}"
        else:
            ev["from"], ev["to"] = e["from"], e["to"]
            if e.get("_unknown_effect"):
                ev["unknown_effect"] = e["_unknown_effect"]
        if v2:
            aft = sorted(set(resolution["after"].get(e["id"], [])))
        else:
            aft = [x for x in prec.get(e["id"], []) + prec.get(e.get("_action") or e.get("_settlement") or "", []) for x in ([x] + [y for y in idmap if y.startswith(x + ":")]) if x in idmap]
        if aft:
            ev["after"] = sorted(set(aft))
        lg_events.append(ev)
    if len(lg_events) > MAX_EVENTS:
        raise DeltaRefusal("FPLAN_LIMIT", f"{len(lg_events)} dated events exceed {MAX_EVENTS}; nothing was run")
    if len(accts) > CT.MAX_ACCOUNTS:
        raise DeltaRefusal("FPLAN_LIMIT", f"{len(accts)} distinct (entity, permitted-use) lots exceed {CT.MAX_ACCOUNTS}; nothing was run")
    lg = {"schema": CT.LEDGER_SCHEMA, "fictional": bool(plan.get("fictional")), "label": plan.get("label"), "currency": pccy, "unit": plan["money_unit"], "accounts": accts, "events": lg_events, "allocation_policy": {}}
    if v2:
        lg["ordering_v2"] = True
    if lg_events or accts:
        CT.validate_ledger(lg, max_events=MAX_EVENTS)
    return {"ledger": lg, "events": events, "lots": {k: {"entity": v["entity"], "uses": v["uses"], "labels": sorted(v["labels"] - {""})} for k, v in lots.items()}, "capacity": cap, "principal": pl, "kept_out": kept_out, "fx_blocked": fx,
            "ordering": resolution, "interest_scope": list(iscope.values()), **({"fx_conversions": fxc} if plan.get("fx") else {})}


# ---------------------------------------------------------------- semantics/2 precedence resolution
_PRINCIPAL_COMPONENT = {"DRAW": "receipt", "EQUITY": "receipt", "REPAY": "repay", "REDEEM": "cash", "MIXED": "cash"}


def _resolve_order(plan, events) -> dict:
    """Every stated edge [later, earlier] resolved to typed events BEFORE any simulation. A reference is an event id
    (obligation, receipt, transfer), an action id (its principal component only: a draw's or equity issue's receipt, a
    repayment, a redemption's cash leg) or an explicit component id ('<action>:fee', '<action>:interest', '<action>:interest:n').
    A future interest event never joins a draw's boundary because its id shares a prefix. Unknown, ambiguous, self, cross-date
    and cyclic references are refused; a known item with no event in the run is shown as NOT_APPLIED with its reason."""
    by_id = {e["id"]: e for e in events}
    acts = {a["id"]: a for a in plan.get("actions") or []}
    known_items = {x["id"] for coll in ("obligations", "receipts", "actions") for x in plan.get(coll) or []}
    possible = set()
    for a in acts.values():
        for c in ("receipt", "fee", "repay", "cash", "interest"):
            possible.add(f"{a['id']}:{c}")
        for n in range(len(a.get("interest_events") or [])):
            possible.add(f"{a['id']}:interest:{n + 1}")

    def resolve(ref):
        if ref in by_id:
            return [ref], "EVENT"
        if ref in acts:
            a = acts[ref]
            if a["kind"] == "CONVERT":
                raise DeltaRefusal("FPLAN_ORDER_AMBIGUOUS_REF", f"{ref} is a conversion, which has no cash event of its own; name its component explicitly (e.g. {ref}:interest); nothing was run")
            if a["kind"] == "TRANSFER":
                return [], "NOT_APPLIED: the transfer is not a cash movement in this run (a label change or kept out)"
            cid = f"{ref}:{_PRINCIPAL_COMPONENT[a['kind']]}"
            return ([cid], "ACTION_PRINCIPAL_COMPONENT") if cid in by_id else ([], "NOT_APPLIED: the action has no cash event in this run (kept out, invalid or after the horizon)")
        if ref in possible or ref in known_items:
            return [], "NOT_APPLIED: this item has no event in this run (kept out, invalid or after the horizon)"
        raise DeltaRefusal("FPLAN_ORDER_UNKNOWN_REF", f"the stated order names {ref!r}, which is not an item or component of this plan; nothing was run")
    after, table, user_edges = {}, [], []
    for later, earlier in (plan.get("ordering") or {}).get("precedence") or []:
        L, lw = resolve(later); E, ew = resolve(earlier)
        row = {"edge": [later, earlier], "later": L, "earlier": E, "later_resolution": lw, "earlier_resolution": ew}
        if not L or not E:
            row["status"] = "NOT_APPLIED"; table.append(row); continue
        if set(L) & set(E):
            raise DeltaRefusal("FPLAN_ORDER_SELF_EDGE", f"{later} and {earlier} resolve to the same event; nothing was run")
        dates = {by_id[x]["date"] for x in L + E}
        if len(dates) > 1:
            raise DeltaRefusal("FPLAN_ORDER_CROSS_DATE", f"{later} ({', '.join(sorted({by_id[x]['date'] for x in L}))}) and {earlier} ({', '.join(sorted({by_id[x]['date'] for x in E}))}) are on different dates; a same-day order cannot relate them; nothing was run")
        row["date"] = dates.pop(); row["status"] = "APPLIED"
        for l_ in L:
            for e_ in E:
                after.setdefault(l_, []).append(e_); user_edges.append((l_, e_))
        table.append(row)
    intrinsic = []
    for e in events:
        for prior in e.get("_intrinsic_after") or []:
            if prior in by_id and by_id[prior]["date"] == e["date"]:
                after.setdefault(e["id"], []).append(prior); intrinsic.append((e["id"], prior))
    # cycles over user + intrinsic edges
    g = {}
    for l_, e_ in user_edges + intrinsic:
        g.setdefault(l_, set()).add(e_)
    state = {}

    def visit(n, path):
        if state.get(n) == 1:
            raise DeltaRefusal("FPLAN_ORDER_CYCLE", f"the stated same-day order is a cycle: {' → '.join(path + [n])}; nothing was run")
        if state.get(n) == 2:
            return
        state[n] = 1
        for m in sorted(g.get(n, ())):
            visit(m, path + [n])
        state[n] = 2
    for n in sorted(g):
        visit(n, [])
    # transitive "later after earlier" pairs, remembering whether a stated (user) edge is on the path
    closure = {}
    for s in g:
        stack = [(s, False)]
        seen = set()
        while stack:
            n, viau = stack.pop()
            for m in g.get(n, ()):
                u = viau or (n, m) in set(user_edges)
                if (m, u) in seen:
                    continue
                seen.add((m, u)); closure[(s, m)] = closure.get((s, m), False) or u; stack.append((m, u))
    cat = {e["id"]: e["kind"] for e in events}
    contra = {"RECEIPTS_FIRST": [], "PAYMENTS_FIRST": []}
    for (l_, e_), via_user in sorted(closure.items()):
        if not via_user:
            continue                                       # an intrinsic component order never contradicts a named scenario
        if cat[l_] == "receipt" and cat[e_] == "payment":
            contra["RECEIPTS_FIRST"].append(f"{l_} after {e_}")
        if cat[l_] == "payment" and cat[e_] == "receipt":
            contra["PAYMENTS_FIRST"].append(f"{l_} after {e_}")
    return {"after": after, "table": table, "intrinsic": [{"later": l_, "earlier": e_} for l_, e_ in intrinsic], "closure": sorted([l_, e_] for (l_, e_) in closure), "contradicts": contra}


def ordering_check(plan: dict) -> dict:
    """Before any calculation or save (semantics/2): resolve every edge and refuse a selected named order that an edge
    contradicts. Returns the compatible named scenarios and the excluded ones with their reason."""
    od = plan.get("ordering") or {}
    if not is_v2(plan):
        return {"orders": [od["same_day"]] if od.get("same_day") in ORDERS else list(ORDERS), "excluded": {}}
    res = _compile(plan, set(), {})["ordering"]
    if od.get("same_day") in ORDERS:
        bad = res["contradicts"][od["same_day"]]
        if bad:
            raise DeltaRefusal("FPLAN_ORDER_CONTRADICTION", f"the selected order {od['same_day']} ({od.get('basis')}) contradicts the stated edge(s): {'; '.join(bad[:4])}; nothing was calculated or saved")
        return {"orders": [od["same_day"]], "excluded": {}, "resolution": res}
    ok = [o for o in ORDERS if not res["contradicts"][o]]
    return {"orders": ok, "excluded": {o: "contradicts " + "; ".join(res["contradicts"][o][:4]) for o in ORDERS if res["contradicts"][o]}, "resolution": res}


# ---------------------------------------------------------------- one scenario
def _eligible_order(lg, policy_name):
    if policy_name == "NARROWEST_FIRST":
        return {}
    pol = {}
    for e in lg["events"]:
        if e["kind"] == "payment":
            el = [a["key"] for a in lg["accounts"] if e["use"] in a["allowed_uses"]]
            if len(el) > 1:
                pol[e["id"]] = list(reversed(el))
    return pol


def _scenario(plan, order, alloc, sequence=None, placement="BEFORE_PAYMENTS", day_orders=None):
    """Compile, simulate and re-run until settlements whose cash was not fully paid are marked unexecuted (or pro-rata under an explicit rule)."""
    unexec, prorata = set(), {}
    ins = {i["id"]: i for i in plan.get("instruments") or []}
    for _ in range(MAX_ACTIONS + 1):
        c = _compile(plan, unexec, prorata); lg = c["ledger"]
        pol = _eligible_order(lg, alloc) if alloc != "STATED" else {}
        if plan.get("allocation"):                                           # R03-49 wf: the saved allocation fixes the order for the payments it covers
            from v9.delta import fstated as _AL
            pol = _AL.overlay(plan, lg, pol)
        sim = CT._simulate(lg, order, frozenset(), pol, sequence, placement=placement, day_orders=day_orders) if lg.get("ordering_v2") else CT._simulate(lg, order, frozenset(), pol, sequence)
        short = next((r_ for r_ in sim["rows"] if r_["kind"] == "payment" and "shortfall" in r_ and r_["id"].endswith(":cash") and r_["id"][:-5] not in unexec and r_["id"][:-5] not in prorata), None)
        if short is None:
            return c, sim, unexec, prorata
        aid = short["id"][:-5]; a = next(x for x in plan["actions"] if x["id"] == aid); rule = (ins[a["instrument"]].get("partial_funding_rule") or {})
        if rule.get("kind") == "PRO_RATA" and rule.get("basis") in ("SOURCE", "ASSUMPTION") and D(short["paid"]) > 0:
            prorata[aid] = Fraction(D(short["paid"])) / Fraction(D(short["amount"]))
        else:
            unexec.add(aid)
    raise DeltaRefusal("FPLAN_LIMIT", "settlement execution did not settle; nothing was reported")


def _outcomes(plan, c, sim) -> dict:
    lg = c["ledger"]; rows = sim["rows"]; unknown_lots = [a["key"] for a in lg["accounts"] if a["allowed_uses"] == ["__eligibility_unknown__"]]
    obl = {e["id"]: e for e in c["events"] if e["kind"] == "payment"}; out = []; before = {a["key"]: D(a["opening"]) for a in lg["accounts"]}
    unknown_ids = [e["id"] for e in c["events"] if e["kind"] == "payment" and e.get("amount") is None] + [e["id"] for e in c["events"] if e.get("_unknown_effect")]
    for r_ in rows:
        if r_["kind"] == "payment":
            unk_bal = sum((before[k] for k in unknown_lots if before.get(k) is not None and before.get(k, D(0)) > 0), D(0))
            e = obl[r_["id"]]
            if r_.get("paid") is None:                                       # semantics/2 unresolved amount or unresolved funding
                st = (e.get("_unknown") or "UNRESOLVED_AMOUNT") if r_.get("amount") is None else "UNRESOLVED_FUNDING_DEPENDS_ON_UNKNOWN_AMOUNT"
                row = {"amount_state": st if r_.get("amount") is None else "KNOWN","id": r_["id"], "date": r_["date"], "label": r_.get("label"), "due": r_["amount"], "paid": None, "unpaid": None, "state": st, "use": e["use"], "entity": e.get("entity"),
                       "settlement_cash": bool(e.get("_settlement")), "eligible_lots": r_.get("eligible_accounts"), "unresolved_lots": r_.get("unresolved_accounts"), "origin": e.get("origin"),
                       "stated_amount": e.get("_stated_amount"), "paid_from_resolved_lots": r_.get("paid_from_resolved_accounts")}
            else:
                st = "PAID" if "shortfall" not in r_ else ("NOT_DETERMINED_ELIGIBILITY_UNKNOWN" if unk_bal > 0 else "SHORT_WHEN_DUE")
                row = {"id": r_["id"], "date": r_["date"], "label": r_.get("label"), "due": r_["amount"], "paid": r_["paid"], "unpaid": r_.get("shortfall", "0"), "state": st, "use": e["use"], "entity": e.get("entity"),
                       "settlement_cash": bool(e.get("_settlement")), "eligible_lots": r_.get("eligible_accounts"), "unknown_eligibility_balance": fs(unk_bal) if unk_bal else None, "origin": e.get("origin")}
                unres_now = sorted(k for k, v in r_["balances_after"].items() if v is None)
                if unres_now:                                                 # a computed result beside unresolved cash: show why it is disjoint
                    used = sorted({m["account"] for m in r_.get("movements") or []})
                    row["disjoint_proof"] = {"lots_used": used, "unresolved_lots_at_this_date": unres_now, "unresolved_outflows": unknown_ids,
                                             "statement": f"paid only from {', '.join(used) or 'no lot'}, which {'is' if len(used) == 1 else 'are'} not eligible for the unresolved outflow(s) {', '.join(unknown_ids)} and received no transfer from an unresolved lot"}
            if e.get("_conditional"):
                row["conditional_value"] = True
            if e.get("_fee_of"):
                row["fee_of"] = e["_fee_of"]; row["fee_timing"] = e.get("_fee_timing")
            out.append(row)
        before = {k: (D(v) if v is not None else None) for k, v in r_["balances_after"].items()}
    known_unpaid = [D(o["unpaid"]) for o in out if o["unpaid"] is not None]
    return {"obligations": out, "end_by_lot": sim["end_balances"], "end_cash": sim["end_total"], "arithmetic_balance": sim["aggregate_end"],
            "unpaid_total": fs(sum(known_unpaid, D(0))) if all(o["unpaid"] is not None for o in out) else None, "rows": rows,
            **({"effective_sequence": sim["effective_sequence"], "unresolved_lots": sim["unresolved_accounts"], "first_unresolved": sim["first_unresolved"],
                "transfers": [{"id": r_["id"], "date": r_["date"], "moved": r_.get("transfer_moved"), "short": r_.get("transfer_short"), "unresolved": r_.get("unresolved")} for r_ in rows if r_["kind"] == "transfer"]}
               if "effective_sequence" in sim else {})}


# ---------------------------------------------------------------- the run
def _same_day_groups(plan, c) -> list:
    """Days with two or more payments whose relative priority is not stated (semantics/2: by the resolved transitive order)."""
    if c.get("ordering"):
        prec = {tuple(x) for x in c["ordering"]["closure"]}
    else:
        prec = {(a, b) for a, b in ((plan.get("ordering") or {}).get("precedence") or [])}
    days = {}
    for e in c["events"]:
        if e["kind"] == "payment":
            days.setdefault(e["date"], []).append(e)
    out = []
    for d_, es in sorted(days.items()):
        if len(es) < 2:
            continue
        ids = [e["id"] for e in es]
        if all(any((x, y) in prec or (y, x) in prec for y in ids if y != x) for x in ids):
            continue
        uses = {(e["use"], e.get("entity")) for e in es}
        out.append({"date": d_, "payments": ids, "homogeneous": len(uses) == 1, "permutations_total": math.factorial(len(ids))})
    return out


def _placements(base) -> tuple:
    """Semantics/2: a transfer that could fund (or drain the source of) a same-day payment without an explicit order relative to
    it is tested both before and after the day's payments; otherwise one placement (edges decide)."""
    lg = base["ledger"]; acc = {a["key"]: a for a in lg["accounts"]}; rel = {tuple(x) for x in base["ordering"]["closure"]}; why = []
    for t in (e for e in base["events"] if e["kind"] == "transfer"):
        for p_ in (e for e in lg["events"] if e["kind"] == "payment" and e["date"] == t["date"]):
            if any(p_["use"] in acc[k]["allowed_uses"] for k in (t["from"], t["to"])) and (p_["id"], t["id"]) not in rel and (t["id"], p_["id"]) not in rel:
                why.append({"transfer": t["id"], "payment": p_["id"], "date": t["date"]})
    return (("BEFORE_PAYMENTS", "AFTER_PAYMENTS") if why else ("BEFORE_PAYMENTS",)), why


def _interleavings(plan, ref, rel) -> list:
    """Semantics/2, unknown same-day order: the two named scenarios are not every edge-consistent order. For each day with both
    payments and receipts/transfers, the receipts/transfers are interleaved into the day's payment sequence (payments keep the
    named scenario's relative order: payment priority is reported separately) in every position consistent with the resolved
    edges, counted arithmetically first and tested up to MAX_INTERLEAVINGS. Returns per-day rows with each tested order's
    per-payment results; differences against the named scenario make those payments ORDER_DEPENDENT."""
    seq = ref["outcomes"]["effective_sequence"]; kinds = {e["id"]: e["kind"] for e in ref["_c"]["events"]}; dates = {e["id"]: e["date"] for e in ref["_c"]["events"]}
    named = {x["id"]: x for x in ref["outcomes"]["obligations"]}
    out = []
    for d_ in sorted({dates[i] for i in seq}):
        day = [i for i in seq if dates[i] == d_]
        pays = [i for i in day if kinds[i] == "payment"]; others = [i for i in day if kinds[i] != "payment"]
        if not pays or not others:
            continue
        n = len(day); total = math.comb(n, len(others))
        tested, consistent, untested = [], 0, 0
        for pos in itertools.combinations(range(n), len(others)):
            order_, oi, pi = [], iter(others), iter(pays)
            for k in range(n):
                order_.append(next(oi) if k in pos else next(pi))
            ix = {x: k for k, x in enumerate(order_)}
            if any(ix[a] < ix[b] for a, b in rel if a in ix and b in ix):
                continue                                                     # violates a stated or intrinsic edge
            consistent += 1
            if len(tested) >= MAX_INTERLEAVINGS:
                untested += 1; continue
            c, sim, _u, _p = _scenario(plan, ref["order"], ref["allocation"], None, ref.get("placement") or "BEFORE_PAYMENTS", {d_: order_})
            oc = _outcomes(plan, c, sim)
            diff = {x["id"]: {"paid": x["paid"], "unpaid": x["unpaid"], "named_paid": named.get(x["id"], {}).get("paid")} for x in oc["obligations"] if named.get(x["id"]) and x["paid"] != named[x["id"]]["paid"]}
            tested.append({"order": order_, "end_cash": oc["end_cash"], "differs_from_named": diff, "per_payment": {x["id"]: {"paid": x["paid"], "unpaid": x["unpaid"]} for x in oc["obligations"] if x["date"] == d_}})
        out.append({"date": d_, "events": day, "arrangements_total": total, "edge_consistent": consistent, "tested": len(tested), "untested_edge_consistent": untested, "orders": tested})
    return out


def run(plan: dict, *, context_states: list | None = None) -> dict:
    """R03-32: a semantics/4 plan runs under the exact calculation contract (exact serialization; an inexact intermediate refuses);
    every other version runs exactly as recorded (6-decimal results), never relabelled exact."""
    if is_exact(plan):
        try:
            with w.exact_calc():
                r_ = _run(plan, context_states=context_states)
        except ArithmeticError:
            raise DeltaRefusal("FPLAN_PRECISION", "an intermediate amount has no exact decimal form under the exact calculation contract "
                               "(for example a non-terminating division); nothing was rounded and nothing was reported") from None
        return r_
    return _run(plan, context_states=context_states)


def _run(plan: dict, *, context_states: list | None = None) -> dict:
    """Every named scenario of the plan. Writes nothing. `context_states` (from citectx.plan_context_states) are the current
    typed source-context results of items that cite an association; anything but SUPPORTED blocks the coverage statement.
    A plan saved under semantics/1 runs exactly as recorded (with its known limits listed); semantics/2 resolves the order first."""
    validate(plan)
    v2 = is_v2(plan)
    base = _compile(plan, set(), {})
    problems = base["capacity"]["problems"] + base["principal"]["problems"]
    hdr = {"schema": RESULT_SCHEMA, "semantics": sem(plan), "engine": "fplan → cashtrace._simulate", "plan_digest": digest(plan), "currency": money_unit(plan["money_unit"])[0], "money_unit": plan["money_unit"],
           "share_unit": plan.get("share_unit") or "millions of shares", "share_class": plan.get("share_class"), "entity": plan.get("entity")}
    if not v2:
        hdr["known_limits"] = list(V1_KNOWN_LIMITS)
    if is_exact(plan):                                                       # R03-32: legacy headers are unchanged (their digests and bytes stay as recorded)
        hdr["precision"] = PRECISION_EXACT
    if problems:
        r_ = hdr | {"state": "INVALID", "problems": problems, "capacity": base["capacity"]["facilities"], "principal": base["principal"]["instruments"], "scenarios": [], "claim": _claim(plan, None, problems=problems), "limits": list(LIMITS)}
        r_["result_digest"] = w.digest({"financial_input": fin_digest(plan)} | {k: r_[k] for k in ("state", "problems", "semantics")}); return r_
    od = plan.get("ordering") or {}
    excluded, placements, place_why = {}, ("BEFORE_PAYMENTS",), []
    if v2:
        oc0 = ordering_check(plan); orders = oc0["orders"]; excluded = oc0["excluded"]
        if not orders:
            r_ = hdr | {"state": "ORDERING_UNRESOLVED", "problems": [], "orders_tested": [], "orders_excluded": excluded, "ordering": _order_view(base), "scenarios": [],
                        "claim": {"state": "NOT_SHOWN", "reasons": ["ORDERING_UNRESOLVED"], "limits": [], "text": None}, "limits": list(LIMITS)}
            r_["result_digest"] = w.digest({"financial_input": fin_digest(plan)} | {k: r_[k] for k in ("state", "orders_excluded", "semantics")}); return r_
        placements, place_why = _placements(base)
    else:
        orders = [od["same_day"]] if od.get("same_day") in ORDERS else list(ORDERS)
    multi_lot = any(len([a for a in base["ledger"]["accounts"] if e["use"] in a["allowed_uses"]]) > 1 for e in base["ledger"]["events"] if e["kind"] == "payment")
    allocs = ["NARROWEST_FIRST", "WIDEST_FIRST"] if multi_lot else ["NARROWEST_FIRST"]
    if multi_lot and plan.get("allocation"):                                 # R03-49 wf: every multi-pool payment covered by the saved rule -> one stated allocation
        from v9.delta import fstated as _AL
        if not _AL.uncovered_multi(plan, base["ledger"]):
            allocs = ["STATED"]
    scen = []
    for o in orders:
        for al in allocs:
            for pm in placements:
                c, sim, unexec, prorata = _scenario(plan, o, al, None, pm)
                oc = _outcomes(plan, c, sim)
                nm = f"{o}/{al}" + (f"/TRANSFERS_{pm}" if len(placements) > 1 else "")
                scen.append({"name": nm, "order": o, "allocation": al, **({"placement": pm} if v2 else {}), "outcomes": oc, "unexecuted": sorted(unexec), "prorata": {k: fs(v) for k, v in prorata.items()}, "principal": c["principal"]["instruments"], "share_events": c["principal"]["share_events"], "capacity": c["capacity"]["facilities"], "_c": c})
    groups = _same_day_groups(plan, scen[0]["_c"])
    sameday = []
    for g in groups:
        ref = scen[0]
        day = [x for x in ref["outcomes"]["obligations"] if x["id"] in g["payments"]]
        if any(x["due"] is None or x["paid"] is None for x in day):
            sameday.append({"date": g["date"], "payments": g["payments"], "due": None, "paid": None, "day_shortfall": None, "homogeneous_pool": g["homogeneous"], "permutations_total": g["permutations_total"], "note": "an amount or its funding is unresolved on this day"}); continue
        due = sum((D(x["due"]) for x in day), D(0)); paid = sum((D(x["paid"]) for x in day), D(0))
        row = {"date": g["date"], "payments": g["payments"], "due": fs(due), "paid": fs(paid), "day_shortfall": fs(due - paid), "homogeneous_pool": g["homogeneous"], "permutations_total": g["permutations_total"]}
        if due - paid > 0 and v2:                                            # semantics/2: test the payment orders; relabel only what varies
            tested, paid_by = [], {}
            for perm in itertools.islice(itertools.permutations(g["payments"]), MAX_SAMEDAY_ORDERS):
                c, sim, _u, _p = _scenario(plan, ref["order"], ref["allocation"], {g["date"]: list(perm)}, ref.get("placement") or "BEFORE_PAYMENTS")
                oc = _outcomes(plan, c, sim)
                for x in oc["obligations"]:
                    if x["id"] in g["payments"]:
                        paid_by.setdefault(x["id"], set()).add(x["paid"])
                tested.append({"order": list(perm), "short": [x["id"] for x in oc["obligations"] if x["id"] in g["payments"] and x["state"] != "PAID"], "day_shortfall": fs(sum((D(x["unpaid"]) for x in oc["obligations"] if x["id"] in g["payments"] and x["unpaid"] is not None), D(0)))})
            untested = g["permutations_total"] - len(tested)
            row["tested_orders"] = tested; row["tested"] = len(tested); row["untested"] = untested
            row["varying_payments"] = sorted(g["payments"]) if untested else sorted(k for k, v in paid_by.items() if len(v) > 1)
            row["which_payment_is_short"] = "DEPENDS_ON_PAYMENT_PRIORITY" if row["varying_payments"] else "SAME_IN_EVERY_PAYMENT_ORDER"
            row["note"] = "payment priority is not stated: every order of these payments was tested" + (f" up to {MAX_SAMEDAY_ORDERS} ({untested} untested, so all are treated as priority-dependent)" if untested else "") + "; only payments whose result changes are labelled priority-dependent"
        elif due - paid > 0:
            if g["homogeneous"]:
                row["which_payment_is_short"] = "UNRESOLVED_PRIORITY_UNKNOWN"; row["note"] = "one shared eligible pool: the day's total shortfall does not depend on order; which payment is short does"
            else:
                tested = []
                for perm in itertools.islice(itertools.permutations(g["payments"]), MAX_SAMEDAY_ORDERS):
                    c, sim, _u, _p = _scenario(plan, ref["order"], ref["allocation"], {g["date"]: list(perm)}, ref.get("placement") or "BEFORE_PAYMENTS")
                    oc = _outcomes(plan, c, sim); tested.append({"order": list(perm), "short": [x["id"] for x in oc["obligations"] if x["id"] in g["payments"] and x["state"] != "PAID"], "day_shortfall": fs(sum((D(x["unpaid"]) for x in oc["obligations"] if x["id"] in g["payments"] and x["unpaid"] is not None), D(0)))})
                row["which_payment_is_short"] = "ALLOCATION_UNCERTAIN"; row["tested_orders"] = tested; row["tested"] = len(tested); row["untested"] = g["permutations_total"] - len(tested)
                row["note"] = "different eligible pools: the shortfall itself can depend on order; these are tested orders only, not every allocation"
        sameday.append(row)
    for s_ in scen:
        for x in s_["outcomes"]["obligations"]:
            g = next((r_ for r_ in sameday if x["id"] in r_["payments"] and r_["day_shortfall"] is not None and D(r_["day_shortfall"]) > 0 and ("varying_payments" not in r_ or x["id"] in r_["varying_payments"])), None)
            if g and x["state"] != "NOT_DETERMINED_ELIGIBILITY_UNKNOWN":
                x["state_listed_order"] = x["state"]; x["state"] = "DAY_SHORTFALL_PRIORITY_UNKNOWN"
    inter = []
    if v2 and od.get("same_day") not in ORDERS:
        rel = {tuple(x) for x in base["ordering"]["closure"]}
        inter = _interleavings(plan, scen[0], rel)
    per = {}
    for s_ in scen:
        for x in s_["outcomes"]["obligations"]:
            per.setdefault(x["id"], []).append(x)
    obligation_states = {}
    for k, xs in per.items():
        sts = {x["state"] for x in xs}
        obligation_states[k] = next(iter(sts)) if len(sts) == 1 else "ORDER_DEPENDENT"
    beyond = sorted({pid for row in inter for o in row["orders"] for pid in o["differs_from_named"]})
    # A partial receipt may only reduce a deficit. Never promote a change in
    # amount to a possible full payment without a witness or unresolved order.
    amount_only = set()
    for pid in beyond:
        if obligation_states.get(pid) in (None, "ORDER_DEPENDENT"):
            continue
        changes = [o["differs_from_named"][pid] for row in inter for o in row["orders"]
                   if pid in o["differs_from_named"]]
        if (obligation_states[pid] == "SHORT_WHEN_DUE"
                and not any(row["untested_edge_consistent"] for row in inter)
                and all(x["unpaid"] is not None and D(x["unpaid"]) > 0 for x in changes)):
            amount_only.add(pid)
        else:
            obligation_states[pid] = "ORDER_DEPENDENT"
    blocked = base["principal"]["blocked"]
    kept_out = base["kept_out"]; fx = base["fx_blocked"]
    state = "BLOCKED" if (fx or blocked) else ("COMPUTED")
    shares = _shares(plan, scen[0])
    r_ = hdr | {"state": state, "problems": [], "blocked": blocked, "fx_blocked": fx, "kept_out": kept_out, "orders_tested": orders, "allocations_tested": allocs,
                "same_day_order_basis": od.get("basis") if od.get("same_day") in ORDERS else "NOT_STATED (both orders tested)",
                "scenarios": [{k: v for k, v in s_.items() if not k.startswith("_")} for s_ in scen], "same_day": sameday, "obligation_states": obligation_states,
                "shares": shares, "scope": _scope(plan, base), "limits": list(LIMITS)}
    if v2:
        if od.get("same_day") not in ORDERS:
            r_["same_day_order_basis"] = "NOT_STATED (compatible named orders tested)" if not excluded else "NOT_STATED (only the named order compatible with the stated edges is tested)"
        r_["orders_excluded"] = excluded
        r_["ordering"] = _order_view(base) | {"transfer_placements": list(placements), "placement_reasons": place_why}
        r_["interleavings"] = inter
        r_["order_dependent_beyond_named"] = sorted(set(beyond) - amount_only)
        if amount_only:
            r_["partial_payment_varies"] = sorted(amount_only)
        r_["named_scenario_scope"] = ("results are for the tested named scenarios only; other edge-consistent orders exist on " + ", ".join(x["date"] for x in inter if x["edge_consistent"] > 1)) if any(x["edge_consistent"] > 1 for x in inter) else None
        r_["interest_scope"] = base["interest_scope"]
        r_["conditional"] = {"values": dict(plan["conditional_values"]), "label": "CONDITIONAL EXAMPLE: explicitly assumed amounts for unresolved items; not a complete coverage statement"} if plan.get("conditional_values") else None
        r_["transfers"] = [{"id": e["id"], "date": e["date"], "from": e["from"], "to": e["to"], "amount": fs(_dec(e["amount"])), "rule": e["_rule"].get("kind"), "release_basis": e.get("_release_basis"),
                            "unknown_effect": e.get("_unknown_effect")} for e in base["events"] if e["kind"] == "transfer"]
    if context_states is None and v2:                                       # no desk to recheck: the states recorded in the plan (author's), labelled as such
        context_states = [{"item": x.get("id") or x.get("key"), "ref": {k: x["context_ref"].get(k) for k in ("id", "rev")}, "state": x["context_ref"].get("recorded_state") or "NOT_CHECKED", "basis": "RECORDED_IN_PLAN (not rechecked here)"}
                          for x in _context_items(plan) if x.get("context_ref")]
        if has_v3_rules(plan):                                               # each sourced action amount and each evidenced occurrence/date is its own row
            context_states += [{"item": f'{x["action"]}:{x["target"]}', "ref": x["ref"], "state": x["recorded_state"] or "NOT_CHECKED", "basis": "RECORDED_IN_PLAN (not rechecked here)"} for x in amount_source_rows(plan)]
            context_states += [{"item": f'{a["id"]}:{part}', "ref": {k: v["ref"].get(k) for k in ("id", "rev")}, "state": v.get("recorded_state") or "NOT_CHECKED", "basis": "RECORDED_IN_PLAN (not rechecked here)"}
                               for a in plan.get("actions") or [] for part, v in (a.get("event_support") or {}).items() if v.get("basis") == "SOURCE"]
    v3 = has_v3_rules(plan)
    if v3:                                                                   # R03-22: sourced action amounts, separate event support, principal residuals
        r_["amount_provenance"] = amount_source_rows(plan)
        r_["chronology"] = chronology_rows(plan)
        r_["principal_residuals"] = _residuals(scen[0])
    r_["source_contexts"] = list(context_states or [])
    if plan.get("allocation"):                                               # R03-49 wf: what the saved allocation covers (derived; the plan's rule is in fin_digest)
        from v9.delta import fstated as _AL
        r_["stated_allocation"] = _AL.result_block(plan, base["ledger"], allocs)
    if plan.get("fx"):                                                       # R03-49 wf: every conversion with its rate, direction, date, source and settlement
        from v9.delta import fxcarry as _FX
        r_["fx_conversions"] = base["fx_conversions"]
        r_["fx_settlement"] = _FX.sensitivity(plan, r_, run) if state == "COMPUTED" else None
        from v9.delta import fxdates as _FXD
        sb = _FXD.side_by_side(plan, r_) if state in ("COMPUTED", "BLOCKED") else None    # R03-49 wx: foreign actions/transfers read at each candidate date (none chosen)
        if sb:
            r_["fx_dates"] = sb
    if plan.get("sameday_reading") and state == "COMPUTED":                   # R03-49 wf: the saved same-day reading beside today's labels
        from v9.delta import fstated as _AL
        r_["stated_sameday"] = _AL.sameday_choice(plan, r_)
    if plan.get("undated_bounds"):                                           # R03-49 wx: the saved stated-bound reading BESIDE the unchanged default
        from v9.delta import undated as _UD
        r_["stated_undated"] = _UD.saved_reading(plan)
    r_["claim"] = _claim(plan, r_)
    keys = ("state", "semantics", "scenarios", "same_day", "obligation_states", "shares", "fx_blocked", "blocked", "kept_out") + (("orders_excluded", "ordering", "interleavings", "interest_scope", "conditional", "transfers") if v2 else ()) + (("amount_provenance", "principal_residuals", "chronology") if v3 else ())
    projection = {k: r_[k] for k in keys}
    if amount_only:
        # Keep the previous fingerprint for explicit historical replay, without
        # ever presenting an old decision as a newly reproduced one.
        old = projection | {"obligation_states": obligation_states | dict.fromkeys(amount_only, "ORDER_DEPENDENT")}
        r_["prior_order_digest"] = w.digest({"financial_input": fin_digest(plan)} | _strip(old))
    r_["result_digest"] = w.digest({"financial_input": fin_digest(plan)} | _strip(projection))
    return r_


def _residuals(s0) -> list:
    """Principal still outstanding after the last modelled settlement (facilities and instruments). Never scheduled here:
    no maturity or payment event is invented for it."""
    out = []
    for fid, f in (s0.get("capacity") or {}).items():
        if f.get("end_outstanding") not in (None, "0") and D(f["end_outstanding"]) > 0:
            out.append({"on": fid, "kind": "FACILITY", "outstanding": f["end_outstanding"], "scheduled": False})
    for iid, i in (s0.get("principal") or {}).items():
        if i.get("end_outstanding") not in (None, "0") and D(i["end_outstanding"]) > 0:
            out.append({"on": iid, "kind": "INSTRUMENT", "outstanding": i["end_outstanding"], "scheduled": False})
    return out


_CTX_REASON = {"STALE": "STALE", "CONFLICT": "CONFLICT", "SOURCE_CHANGED": "DOCUMENT_CHANGED", "SOURCE_MISSING": "DOCUMENT_MISSING", "SOURCE_UNREADABLE": "DOCUMENT_UNREADABLE", "NOT_CHECKED_LIMIT": "NOT_CHECKED_LIMIT", "NO_DOCUMENT": "NO_DOCUMENT"}   # R03-17a


def _order_view(base) -> dict:
    o = base["ordering"] or {}
    return {"resolution": o.get("table", []), "intrinsic": o.get("intrinsic", []), "contradicts": o.get("contradicts", {})}


def conditional(plan: dict, values: dict) -> dict:
    """A labelled conditional example: each unresolved amount named in `values` takes that explicitly assumed value. Never a
    complete coverage statement (the claim names the assumption). Semantics/2 only."""
    if not is_v2(plan):
        raise DeltaRefusal("FPLAN_SEMANTICS", "conditional examples need semantics/2")
    p2 = copy.deepcopy(plan); p2["conditional_values"] = {k: str(v) for k, v in values.items()}
    return run(p2)


def _shares(plan, s0) -> dict:
    ss = share_scale(plan.get("share_unit") or "millions of shares")
    ev = []; issued = Fraction(0)
    pcl = plan.get("share_class")
    for a in plan.get("actions") or []:
        if a["kind"] == "EQUITY":
            if a.get("share_class") and pcl and a["share_class"] != pcl:
                ev.append({"action": a["id"], "state": "BLOCKED_SHARE_CLASS", "detail": f"{a['share_class']} is not the plan's share class {pcl}"}); continue
            inc, why = _include_receipt(plan, a)
            if not inc:
                ev.append({"action": a["id"], "state": "NOT_RUN", "reason": why}); continue
            sh = shares_for(_amount_in_plan(plan, a, "gross"), money_unit(plan["money_unit"])[1], {"form": "PRICE", "value": a["price"]}, ss, a.get("share_policy"), None)
            if sh["state"] == "UNRESOLVED":
                ev.append({"action": a["id"], "state": "UNRESOLVED", "detail": sh["detail"], "exact_single_shares": sh["exact_single_shares"]}); continue
            issued += sh["value"]; ev.append({"action": a["id"], "date": a["date"], "kind": "EQUITY", "state": "ISSUED", "new_shares": fs(sh["value"]), "derivation": {k: (fs(v) if isinstance(v, (Fraction, D)) else v) for k, v in sh.items()}})
    for se in s0["share_events"]:
        issued += se["new_shares"]; ev.append({"action": se["action"], "date": se["date"], "kind": "CONVERSION", "state": "ISSUED", "new_shares": fs(se["new_shares"]), "derivation": se["derivation"]})
    unresolved = [e for e in ev if e["state"] in ("UNRESOLVED", "BLOCKED_SHARE_CLASS")]
    op = plan.get("opening_shares")
    after = None if op is None or unresolved else fs(Fraction(_pos(op, "opening_shares")) + issued)
    return {"share_unit": plan.get("share_unit") or "millions of shares", "share_class": pcl, "opening": op, "issued": fs(issued) if not unresolved else None, "after": after, "events": ev, "unresolved": unresolved,
            "note": "conversion creates shares and no cash receipt" if any(e.get("kind") == "CONVERSION" for e in ev) else None}


def _scope(plan, base) -> dict:
    op = plan.get("opening") or {}; hz = plan.get("horizon_end")
    ev_dates = sorted(e["date"] for e in base["events"] if e.get("date"))
    first = ev_dates[0] if ev_dates else None
    gap = None
    if op.get("as_of") and first:
        days = (date.fromisoformat(first) - date.fromisoformat(op["as_of"])).days
        if days > 0:
            gap = {"from": op["as_of"], "to": first, "days": days, "statement": "cash between the opening as-of date and the first modelled event is not modelled"}
    beyond = [k for k in base["kept_out"] if k["reason"] == "AFTER_HORIZON"]
    nxt = plan.get("next_obligation_beyond_horizon")
    known_after = sorted(beyond, key=lambda k: k.get("date") or "")
    return {"horizon_end": hz, "opening_as_of": op.get("as_of"), "opening_as_of_known": bool(op.get("as_of")), "unmodelled_interval": gap,
            "next_known_obligation_beyond_horizon": nxt if nxt is not None else ("NOT_CHECKED" if not known_after else None), "listed_after_horizon": known_after,
            "operating_uses": plan.get("operating_uses") or {"included": [], "omitted": "NOT_STATED"},
            "horizon_before_known_maturity": bool(known_after) or (isinstance(nxt, dict) and bool(nxt.get("maturity"))),
            "obligation_list": "the listed obligations only; not a statement that they are all real-world obligations"}


def _claim(plan, res, problems=None) -> dict:
    """The strongest allowed statement, or why none is shown. Never 'funded' or 'sufficient'."""
    if problems:
        return {"state": "NOT_SHOWN", "reasons": [p["code"] for p in problems], "text": None}
    reasons = []
    if res["fx_blocked"]:
        reasons.append("FOREIGN_CURRENCY_ITEM_NOT_CONVERTED")
    if res["blocked"]:
        reasons.append("UNRESOLVED_SETTLEMENT_POLICY_OR_FEATURE")
    if res["shares"]["unresolved"]:
        reasons.append("UNRESOLVED_SHARE_COUNT")
    if not res["scope"]["opening_as_of_known"]:
        reasons.append("OPENING_DATE_UNKNOWN")
    for k in res["kept_out"]:
        if k["reason"] in ("TIMING_UNKNOWN", "OBLIGATION_DATE_UNKNOWN"):
            reasons.append(f"TIMING_UNKNOWN:{k['item']}")
    for cx in res.get("source_contexts") or []:
        if cx["state"] != "SUPPORTED":
            reasons.append(f'SOURCE_CONTEXT_{ _CTX_REASON.get(cx["state"], "NOT_CHECKED")}:{cx["item"]}')
    sts = set(res["obligation_states"].values())
    if "NOT_DETERMINED_ELIGIBILITY_UNKNOWN" in sts:
        reasons.append("RECEIPT_ELIGIBILITY_UNKNOWN")
    unpaid = [k for k, v in res["obligation_states"].items() if v != "PAID"]
    if unpaid:
        reasons.append("LISTED_OBLIGATIONS_NOT_ALL_PAID")
    if (res.get("fx_settlement") or {}).get("policy_sensitive"):            # R03-49 wf: the settlement rounding policy decides a verdict
        reasons.append("FX_SETTLEMENT_POLICY_DECIDES")
    if (res.get("stated_sameday") or {}).get("differs"):                     # R03-49 wf: the two same-day readings disagree; the reading rule decides it
        reasons.append("SAMEDAY_READING_DECIDES")
    if res.get("conditional"):                                               # semantics/2 additions (absent from semantics/1 results)
        reasons.append("CONDITIONAL_EXAMPLE_NOT_A_COMPLETE_STATEMENT")
    for x in res.get("interest_scope") or []:
        if not x["amount_usable"]:
            reasons.append(("MODEL_INPUT_CONFLICT:" if x["state"].startswith("MODEL_INPUT_CONFLICT") else "INTEREST_SCOPE_UNRESOLVED:") + x["item"])
    if any(v.startswith("UNRESOLVED") for v in res["obligation_states"].values()):
        reasons.append("FUNDING_UNRESOLVED_AFTER_UNKNOWN_OUTFLOW")
    for t in res.get("transfers") or []:
        if t.get("unknown_effect"):
            reasons.append(f"TRANSFER_NOT_COMPUTED_{t['unknown_effect']}:{t['id']}")
    for row in res.get("interleavings") or []:
        if row["untested_edge_consistent"]:
            reasons.append(f"UNTESTED_SAME_DAY_ORDERS:{row['date']}")
    limits = []
    sc = res["scope"]
    for t in res.get("transfers") or []:
        if t.get("release_basis") == "HYPOTHETICAL":
            limits.append(f"hypothetical release of restricted cash ({t['id']}): an assumption, not a source fact")
    if res.get("named_scenario_scope"):
        limits.append(res["named_scenario_scope"])
    sa = res.get("stated_allocation")                                        # R03-49 wf: a saved allocation is the customer's statement, named with its basis
    if sa:
        limits.append(f"which eligible cash pays first is the saved allocation rule ({sa['basis']}" + (f": {sa['ref']}" if sa.get("ref") else "") + "), "
                      + ("an assumption, not a source fact" if sa["basis"] == "ASSUMPTION" else "as stated by the cited source") + "; the result holds only if the cash is applied that way")
    if sc["unmodelled_interval"]:
        limits.append(f"cash from {sc['unmodelled_interval']['from']} to {sc['unmodelled_interval']['to']} is not modelled")
    if (sc["operating_uses"] or {}).get("omitted"):
        limits.append("omitted operating uses: " + (", ".join(sc["operating_uses"]["omitted"]) if isinstance(sc["operating_uses"]["omitted"], list) else str(sc["operating_uses"]["omitted"])))
    if sc["horizon_before_known_maturity"]:
        limits.append("the horizon ends before a known later obligation; this is not complete funding")
    if sc["next_known_obligation_beyond_horizon"] == "NOT_CHECKED":
        limits.append("obligations after the horizon were not checked")
    for x in res.get("principal_residuals") or []:                           # semantics/3 only (absent otherwise)
        limits.append(f"residual principal {x['outstanding']} on {x['on']} remains outstanding after the last modelled settlement and is not scheduled as a listed obligation; coverage of the listed payments is not completeness of all obligations")
    for x in res.get("amount_provenance") or []:
        for lb in x["support"]["labels"]["en"]:
            limits.append(f"{x['action']}: {lb}")
    for x in res.get("chronology") or []:
        if not x["settlement_evidenced"]:
            limits.append(f"{x['action']}: " + (x["note"] or f"settlement on {x['settlement_date']} is not evidenced by a source (timing {x['timing']})"))
    if reasons:
        return {"state": "NOT_SHOWN", "reasons": sorted(set(reasons)), "limits": limits, "text": None}
    assumptions = [f"tested orders: {', '.join(res['orders_tested'])}", f"allocations: {', '.join(res['allocations_tested'])}" + (f" (saved rule, {sa['basis']})" if sa else "")] + [f"assumed timing: {e['id']}" for s_ in res["scenarios"][:1] for e in []]
    detached = [x for x in _context_items(plan) if x.get("context_detached")]
    if detached:                                                             # detaching a source context never launders support
        names = [f"{x.get('id') or x.get('key')} (context {x['context_detached'].get('id')} rev {x['context_detached'].get('rev')} detached while {x['context_detached'].get('state_at_detach') or 'UNKNOWN'})" for x in detached]
        return {"state": "LISTED_OBLIGATIONS_COVERED_UNDER_UNSUPPORTED_ASSUMPTIONS", "unsupported_assumptions": names,
                "text": f"listed obligations covered through {sc['horizon_end'] or 'the last listed date'} only under unsupported assumptions: {'; '.join(names)} ({'; '.join(assumptions)})", "limits": limits,
                "never": "not a supported statement: the detached items are assumptions without a source context"}
    return {"state": "LISTED_OBLIGATIONS_COVERED", "text": f"listed obligations covered through {sc['horizon_end'] or 'the last listed date'} under the tested assumptions ({'; '.join(assumptions)})", "limits": limits,
            "never": "not 'funded' or 'sufficient': other obligations and unmodelled cash may exist"}


def digest(plan: dict) -> str:
    """Identity of the exact draft content (labels included): what a preview token binds."""
    return w.digest({k: v for k, v in plan.items() if k not in ("project", "derived_from", "note")})


def fin_digest(plan: dict) -> str:
    """The financial content only (labels, notes and provenance excluded): what a result digest binds."""
    return w.digest(_strip(plan))


# ---------------------------------------------------------------- canonical financial projection (comparison of forks/replays)
_DROP = {"label", "name", "note", "created_at", "project", "derived_from", "fork"}


def _strip(o):
    if isinstance(o, dict):
        return {k: _strip(v) for k, v in o.items() if k not in _DROP}
    if isinstance(o, list):
        return [_strip(v) for v in o]
    return o


def projection(plan: dict, result: dict | None = None) -> dict:
    """The financial meaning of a plan and its result. Excludes only record ids (none are inside a plan body), timestamps and
    display labels. Source references, the semantic version and every date stay."""
    if result is None and sem(plan) not in SEMANTICS_ALL:                   # an unsupported semantic version is never run under other rules
        p = {"version": PROJECTION, "semantics": sem(plan), "plan": _strip(plan), "outcome": {"state": "REFUSED_UNSUPPORTED_SEMANTICS"}}
        p["projection_digest"] = w.digest(p); return p
    res = result if result is not None else run(plan)
    p = {"version": PROJECTION, "semantics": sem(plan), "plan": _strip(plan), "outcome": _strip({k: res.get(k) for k in ("state", "problems", "blocked", "fx_blocked", "kept_out", "obligation_states", "shares", "same_day", "scope") + (("orders_excluded", "ordering", "interleavings", "interest_scope", "conditional", "transfers", "claim") if is_v2(plan) else ())} |
                                                                                                          {"scenarios": [{k: s_[k] for k in ("name", "outcomes", "unexecuted", "prorata", "principal", "capacity")} for s_ in res.get("scenarios") or []]})}
    for s_ in p["outcome"]["scenarios"]:
        s_["outcomes"].pop("rows", None)
    p["projection_digest"] = w.digest(p)
    return p


# ---------------------------------------------------------------- preview tokens, versions, saving
def preview(plan: dict, *, target: dict | None = None, context_states: list | None = None) -> dict:
    """The run plus a token binding the exact plan content and the target revision (None for a new plan). Writes nothing."""
    res = run(plan, context_states=context_states)
    tok = {"schema": TOKEN_SCHEMA, "plan_digest": digest(plan), "target": {"id": target["id"], "revision": target["revision"]} if target else None, "semantics": sem(plan)}
    return {"result": res, "token": w.digest(tok), "token_body": tok}


def save(desk, plan: dict, token: str, *, parent: dict | None = None, project: str | None = None, name: str = "") -> dict:
    """One new version. Refused when the preview token does not match this content and target (stale preview) or the target
    is no longer the latest revision (changed target). The same save twice returns the same record."""
    validate(plan); st = R.ResearchStore(desk.root)
    ordering_check(plan)                                                     # semantics/2: a contradicted selected order is refused before any save
    tok = w.digest({"schema": TOKEN_SCHEMA, "plan_digest": digest(plan), "target": {"id": parent["id"], "revision": parent["revision"]} if parent else None, "semantics": sem(plan)})
    if token != tok:
        raise DeltaRefusal("FPLAN_STALE_PREVIEW", "the preview does not match this plan or its target; preview again before saving (nothing was saved)")
    body = copy.deepcopy(plan); body["project"] = project or body.get("project"); body["semantics"] = sem(plan)
    if body.get("conditional_values"):
        raise DeltaRefusal("FPLAN_INPUT", "a conditional example is not saved as a plan version; nothing was saved")
    if parent is not None:
        latest = st.history(parent["id"])[-1]
        if latest["revision"] != parent["revision"]:
            dup = next((r_ for r_ in st.history(parent["id"]) if r_.get("parent_revision") == parent["revision"] and w.digest(r_["body"]) == w.digest(body)), None)
            if dup:
                return dup                                                    # a retried save of the same edit: the record it made
            raise DeltaRefusal("FPLAN_STALE_TARGET", f"{parent['id']} has a newer revision ({latest['revision']}) than the one previewed ({parent['revision']}); nothing was saved")
    return st.save("FUNDING_PLAN", body, parent=parent, name=name or plan.get("label") or "Funding plan")


def plan_body(rec: dict) -> dict:
    b = copy.deepcopy(rec["body"])
    for k in ("project",):
        b.pop(k, None)
    return b


def replay(desk, rec: dict, saved_result_digest: str) -> dict:
    again = run(plan_body(rec))
    return {"status": "REPRODUCED" if again["result_digest"] == saved_result_digest else "NOT_REPRODUCED", "result_digest": again["result_digest"]}


# ---------------------------------------------------------------- comparison (no ranking)
BASIS = ("currency", "money_unit", "horizon_end", "entity", "share_class", "share_unit")


def _obligation_set(plan) -> list:
    return sorted((o.get("date"), str(_amount_in_plan(plan, o)), o["use"], o.get("entity", plan.get("entity")), _currency(plan, o)) for o in plan.get("obligations") or [])


def compare(plans: list) -> dict:
    """Up to four plans side by side. Numeric differences only when the obligation set, horizon, currency, entity basis and share
    class agree; otherwise the columns stand side by side and the mismatch is named. Nothing is ranked."""
    if not 1 <= len(plans) <= MAX_PLANS:
        raise DeltaRefusal("FPLAN_LIMIT", f"compare one to {MAX_PLANS} plans")
    cols = []
    for p in plans:
        r_ = run(p)
        col = {"label": p.get("label"), "plan_digest": digest(p), "state": r_["state"], "claim": r_["claim"], "basis": {k: (money_unit(p["money_unit"])[0] if k == "currency" else p.get(k)) for k in BASIS}, "obligation_set": _obligation_set(p), "result_digest": r_["result_digest"]}
        if r_["state"] == "ORDERING_UNRESOLVED":
            col["problems"] = [{"code": "ORDERING_UNRESOLVED", "detail": "; ".join(f"{k}: {v}" for k, v in r_["orders_excluded"].items())}]
        elif r_["state"] != "INVALID":
            s0 = r_["scenarios"][0]["outcomes"]
            amb = lambda st_: st_ in ("ORDER_DEPENDENT", "DAY_SHORTFALL_PRIORITY_UNKNOWN", "NOT_DETERMINED_ELIGIBILITY_UNKNOWN") or str(st_).startswith(("UNRESOLVED", "MODEL_INPUT_CONFLICT"))
            col["per_obligation"] = {x["id"]: {"due": x["due"], "paid": x["paid"] if x["id"] not in r_.get("partial_payment_varies", ()) and not amb(r_["obligation_states"].get(x["id"])) else None,
                                                "unpaid": x["unpaid"] if x["id"] not in r_.get("partial_payment_varies", ()) and not amb(r_["obligation_states"].get(x["id"])) else None, "state": r_["obligation_states"].get(x["id"])} for x in s0["obligations"]}
            single = len(r_["scenarios"]) == 1 or len({s_["outcomes"]["end_cash"] for s_ in r_["scenarios"]}) == 1
            col["end_cash"] = s0["end_cash"] if single else None; col["unpaid_total"] = s0["unpaid_total"] if single and len({s_["outcomes"]["unpaid_total"] for s_ in r_["scenarios"]}) == 1 else None
            col["arithmetic_balance"] = s0["arithmetic_balance"]; col["shares_issued"] = r_["shares"]["issued"]; col["shares_after"] = r_["shares"]["after"]
            from v9.delta import fcontrol as _FC                                    # R03-48 wf (DC06e): a blocked share step is not a count of 0
            rd_ = _FC.share_reading(r_, p)
            if rd_.get("state") == "UNDETERMINED":                                   # only then: every other column (and digest) is as before
                col["shares_issued"] = col["shares_after"] = None
                col["shares_not_determined"] = {"state": "UNDETERMINED", "conversion_status": rd_.get("conversion_status"), "actions": sorted({x["action"] for x in rd_.get("reasons") or []})}
            if r_.get("semantics") != SEMANTICS_V1:
                col["semantics"] = r_["semantics"]; col["claim_state"] = r_["claim"]["state"]
            if p.get("undated_bounds"):                                              # R03-49 wx: the saved stated-bound reading of this column
                col["undated_bounds"] = {"bounds": copy.deepcopy(p["undated_bounds"]["bounds"]), "reading": (r_.get("stated_undated") or {}).get("obligations"), "default": "UNKNOWN_INPUT"}
            if has_stated_rules(p):                                                  # R03-49 wf: the saved reading rules of this column (compared, never ranked)
                col["reading_rules"] = {k: copy.deepcopy(p.get(k)) for k in STATED_FIELDS}; col["allocations_tested"] = list(r_.get("allocations_tested") or [])
            if r_.get("semantics") in (SEMANTICS_V3, SEMANTICS_V4, SEMANTICS_V4S):                         # R03-22: which amounts are sourced, from which exact version, with which support
                col["amount_sources"] = {f'{x["action"]}:{x["target"]}': {"value": x["value"], "ref": x["ref"], "support": x["support"]["labels"]["en"]} for x in r_["amount_provenance"]}
                col["principal_residuals"] = r_["principal_residuals"]
            col["scenario_dependent"] = not single
            if p.get("fx"):                                                          # R03-49 wx: the column's rates; an unusable rate withholds its amounts
                from v9.delta import fxsurface as _FXS
                col["fx"] = _FXS.context(p, r_)
                if _FXS.withheld(col["fx"]):
                    for v_ in col["per_obligation"].values():
                        v_["paid"] = v_["unpaid"] = None
                    col["end_cash"] = col["unpaid_total"] = col["arithmetic_balance"] = None
        else:
            col["problems"] = r_["problems"]
        cols.append(col)
    b0 = cols[0]
    mism = [{"plan": n, "differs": [k for k in BASIS if c["basis"][k] != b0["basis"][k]] + (["obligation_set"] if c["obligation_set"] != b0["obligation_set"] else [])} for n, c in enumerate(cols)]
    mism = [m for m in mism if m["differs"]]
    comparable = not mism and all(c["state"] not in ("INVALID", "ORDERING_UNRESOLVED") for c in cols)
    diffs = None
    if comparable:
        diffs = []
        for c in cols[1:]:
            d_ = {"label": c["label"]}
            for k in ("end_cash", "unpaid_total", "shares_issued", "shares_after"):
                d_[k] = fs(D(c[k]) - D(b0[k])) if c.get(k) is not None and b0.get(k) is not None else None
            if "amount_sources" in c or "amount_sources" in b0:
                a0, a1 = b0.get("amount_sources") or {}, c.get("amount_sources") or {}
                d_["amount_sources_changed"] = {k: {"first": a0.get(k), "this": a1.get(k)} for k in sorted(set(a0) | set(a1)) if a0.get(k) != a1.get(k)}
            d_["per_obligation_unpaid"] = {oid: (fs(D(v["unpaid"]) - D(b0["per_obligation"][oid]["unpaid"])) if v.get("unpaid") is not None and (b0["per_obligation"].get(oid) or {}).get("unpaid") is not None else None) for oid, v in c["per_obligation"].items()}
            diffs.append(d_)
    out = {"schema": COMPARISON_SCHEMA, "semantics": SEMANTICS, "columns": cols, "comparable": comparable, "mismatch": mism, "differences_vs_first": diffs,
           "ranking": None, "claims_not_made": ["no best plan", "no dominance", "no probability", "no share-price forecast"]}
    out["result_digest"] = w.digest({k: out[k] for k in ("columns", "comparable", "mismatch", "differences_vs_first")})
    return out


# R03-43 xe (order §09): an amount-only change between two RELATED plan versions. compare() above keeps its contract and digest
# (obligation sets that differ are never differenced). This view, computed on request and never saved, pairs obligations only when a
# recorded relationship links the two versions (the same plan's revision chain, or one version's derived_from names the other) and every
# obligation pairs one-to-one by id with the same date, use, entity and currency; only the amount may differ. Otherwise no numeric
# difference is given and the reasons are named. Nothing is paired by label or position.
AMOUNT_MATCH_SCHEMA = "yuclaw.funding-plan-amount-match/1"
_OB_VALUE_FIELDS = {"amount", "label", "origin", "ref", "context_ref", "note"}       # fields that may differ without changing an obligation's identity
_IDENTITY_SKIP = {"label", "name", "note", "derived_from", "revision_txn", "project", "obligations", "fictional"}


def _relationship(a: dict, b: dict):
    """a, b: research records. The recorded link between the two plan versions, or None (never inferred from names or labels)."""
    if a["id"] == b["id"]:
        return "REVISION_OF_SAME_PLAN"
    for x, y in ((a, b), (b, a)):
        src = ((x.get("body") or {}).get("derived_from") or {})
        for ref in (src.get("plan"), src.get("from_record")):
            if isinstance(ref, dict) and ref.get("id") == y["id"] and ref.get("revision") == y["revision"]:
                return "DERIVED_FROM"
    return None


def amount_match(recs: list, cmp: dict) -> list:
    """For every record after the first: MATCHED (with exact differences) or NOT_MATCHED (with reasons). cmp = compare() of the same bodies."""
    first = recs[0]; c0 = cmp["columns"][0]; out = []
    for n, rec in enumerate(recs[1:], start=1):
        c = cmp["columns"][n]; key = f'{rec["id"]}@{rec["revision"]}'; row = {"plan": key, "first": f'{first["id"]}@{first["revision"]}'}
        if c["obligation_set"] == c0["obligation_set"] and not [k for k in BASIS if c["basis"][k] != c0["basis"][k]]:
            out.append(row | {"state": "NOT_NEEDED", "reasons": [{"code": "SAME_OBLIGATIONS", "detail": "the obligations are the same; the comparison's own differences apply"}]}); continue
        reasons = []; rel = _relationship(first, rec)
        if rel is None:
            reasons.append({"code": "NO_RECORDED_RELATIONSHIP", "detail": "no recorded revision or derivation links these two plan versions; an obligation with the same label in another plan is not established as the same obligation"})
        bdiff = [k for k in BASIS if c["basis"][k] != c0["basis"][k]]
        if bdiff:
            reasons.append({"code": "BASIS_DIFFERS", "detail": ", ".join(bdiff), "fields": bdiff})
        pa, pb = plan_body(first), plan_body(rec); oa, ob = pa.get("obligations") or [], pb.get("obligations") or []
        ia, ib = [o.get("id") for o in oa], [o.get("id") for o in ob]
        if len(set(ia)) != len(ia) or len(set(ib)) != len(ib) or None in ia or None in ib:
            reasons.append({"code": "OBLIGATION_ID_NOT_UNIQUE", "detail": "an obligation id is missing or repeated; nothing can be paired"})
        else:
            for oid in sorted(set(ia) - set(ib)):
                reasons.append({"code": "OBLIGATION_REMOVED", "detail": oid, "obligation": oid})
            for oid in sorted(set(ib) - set(ia)):
                reasons.append({"code": "OBLIGATION_ADDED", "detail": oid, "obligation": oid})
            da, db = {o["id"]: o for o in oa}, {o["id"]: o for o in ob}
            for oid in sorted(set(ia) & set(ib)):
                x, y = da[oid], db[oid]
                fx = {k: v for k, v in x.items() if k not in _OB_VALUE_FIELDS} | {"entity": x.get("entity", pa.get("entity")), "currency": _currency(pa, x)}
                fy = {k: v for k, v in y.items() if k not in _OB_VALUE_FIELDS} | {"entity": y.get("entity", pb.get("entity")), "currency": _currency(pb, y)}
                changed = sorted(k for k in set(fx) | set(fy) if fx.get(k) != fy.get(k))
                if changed:
                    reasons.append({"code": "OBLIGATION_IDENTITY_CHANGED", "detail": f"{oid}: " + ", ".join(f"{k} {fx.get(k)} → {fy.get(k)}" for k in changed), "obligation": oid, "fields": changed,
                                    "values": {k: [fx.get(k), fy.get(k)] for k in changed}})
        bad = [x["state"] for x in (c0, c) if x["state"] in ("INVALID", "ORDERING_UNRESOLVED")]
        if bad:
            reasons.append({"code": "NOT_COMPUTED", "detail": ", ".join(bad)})
        if reasons:
            out.append(row | {"state": "NOT_MATCHED", "relationship": rel, "reasons": reasons, "differences": None}); continue
        from v9.delta import fcontrol as FC
        sr0, sr = FC.share_reading(run(pa), pa), FC.share_reading(run(pb), pb)
        amt = []
        for oid in ia:
            a_, b_ = fs(_amount_in_plan(pa, {o["id"]: o for o in oa}[oid])), fs(_amount_in_plan(pb, {o["id"]: o for o in ob}[oid]))
            if a_ != b_:
                amt.append({"obligation": oid, "first": a_, "this": b_, "delta": fs(D(b_) - D(a_))})
        other = sorted(k for k in set(pa) | set(pb) if k not in _IDENTITY_SKIP and pa.get(k) != pb.get(k))
        sub = lambda u, v: fs(D(v) - D(u)) if u is not None and v is not None else None    # noqa: E731
        per = {}
        for oid in sorted(set(c0.get("per_obligation") or {}) | set(c.get("per_obligation") or {})):
            u, v = (c0.get("per_obligation") or {}).get(oid), (c.get("per_obligation") or {}).get(oid)
            per[oid] = {k: (sub(u.get(k), v.get(k)) if u and v else None) for k in ("due", "paid", "unpaid")} | {"first_state": (u or {}).get("state"), "this_state": (v or {}).get("state")}
        recorded = None
        if rel == "DERIVED_FROM":                                                # the derived version's own record of what changed (either column order)
            for x, y in ((rec, first), (first, rec)):
                src = (x.get("body") or {}).get("derived_from") or {}
                if any(isinstance(r_, dict) and r_.get("id") == y["id"] and r_.get("revision") == y["revision"] for r_ in (src.get("plan"), src.get("from_record"))):
                    recorded = src.get("changes"); break
        out.append(row | {"state": "MATCHED", "relationship": rel, "amount_only": not other, "amount_changes": amt, "other_inputs_changed": other, "recorded_changes": recorded,
                          "differences": {"end_cash": [c0.get("end_cash"), c.get("end_cash"), sub(c0.get("end_cash"), c.get("end_cash"))],
                                          "unpaid_total": [c0.get("unpaid_total"), c.get("unpaid_total"), sub(c0.get("unpaid_total"), c.get("unpaid_total"))],
                                          # R03-43 xf1 (IR43-S1-08): the shared share reading (fcontrol.share_reading), not the engine's recorded figures:
                                          # a blocked conversion on either side makes the share change not determined (None), as on the page tables
                                          "shares_issued": sub(sr0["issued"], sr["issued"]), "shares_after": sub(sr0["after"], sr["after"]), "share_reading": [sr0["state"], sr["state"]],
                                          "per_obligation": per},
                          "rule": "obligations paired by id along the recorded relationship; computed here, not saved; the comparison's own result and digest are unchanged"})
    return out


# ---------------------------------------------------------------- bounded recovery and witnesses
def recover(plan: dict, options: list, *, target: str | None = None, should_stop=None, max_evals: int = MAX_SET_EVALS, resume: dict | None = None) -> dict:
    """Smallest sets among the listed option actions (≤ 8) after which the target obligation (or every listed obligation) is
    PAID in every tested scenario. The cap is checked before any set is generated; sets are generated lazily by size.
    R03-45 ze (order §19, resume after interruption): `resume` = an earlier STOPPED result of the same plan, options and target
    (checked by plan_digest, option ids and target; anything else is refused): its tested rows are reused and the search continues
    with the sets it had not tested, so the finished result equals an uninterrupted one."""
    if len(options) > MAX_OPTIONS:
        raise DeltaRefusal("FPLAN_LIMIT", f"at most {MAX_OPTIONS} listed options (2^{MAX_OPTIONS} = {2 ** MAX_OPTIONS} sets)")
    total = 2 ** len(options)
    if total > max_evals:
        raise DeltaRefusal("FPLAN_LIMIT", f"{total} sets exceed the cap of {max_evals}; nothing was searched")
    rows, minimal, done, stopped = [], None, 0, False
    pd_ = digest(plan); prior = {}
    if resume is not None:
        if not resume.get("stopped") or resume.get("plan_digest") != pd_ or resume.get("options") != [o["id"] for o in options] or resume.get("target") != (target or "ALL_LISTED"):
            raise DeltaRefusal("FPLAN_INPUT", "the earlier search is not a stopped search of this plan, these options and this target; nothing was reused")
        prior = {tuple(r_["set"]): r_ for r_ in resume.get("rows") or []}

    def meets(res):
        if res["state"] == "INVALID":
            return False
        sts = res["obligation_states"]
        return (sts.get(target) == "PAID") if target else (bool(sts) and all(v == "PAID" for v in sts.values()))
    for size in range(0, len(options) + 1):
        for combo in itertools.combinations(range(len(options)), size):
            key_ = tuple(options[i]["id"] for i in combo)
            if key_ in prior:                                                # R03-45 ze: reused from the interrupted search (same plan digest)
                rows.append(prior[key_]); done += 1; continue
            if should_stop and should_stop():
                stopped = True; break
            p2 = copy.deepcopy(plan); p2["actions"] = list(p2.get("actions") or []) + [copy.deepcopy(options[i]) for i in combo]
            try:
                res = run(p2); st = "MEETS" if meets(res) else ("INVALID" if res["state"] == "INVALID" else "DOES_NOT_MEET")
                rows.append({"set": [options[i]["id"] for i in combo], "status": st, "problems": [p["code"] for p in res.get("problems") or []], "result_digest": res["result_digest"]})
            except DeltaRefusal as exc:
                rows.append({"set": [options[i]["id"] for i in combo], "status": "INVALID", "problems": [exc.code]})
            done += 1
        if stopped:
            break
        hits = [r_ for r_ in rows if len(r_["set"]) == size and r_["status"] == "MEETS"]
        if hits and minimal is None:
            minimal = hits; break
    tested = {tuple(r_["set"]) for r_ in rows}
    untested = [list(options[i]["id"] for i in c) for n in range(len(options) + 1) for c in itertools.combinations(range(len(options)), n) if tuple(options[i]["id"] for i in c) not in tested]
    why = "stopped before testing them" if stopped else ("larger than the smallest size that meets the target (not needed for smallest-among-tested)" if minimal else "none")
    return {"target": target or "ALL_LISTED", "options": [o["id"] for o in options], "sets_total": total, "tested": done, "rows": rows, "minimal": [r_["set"] for r_ in minimal] if minimal else [],
            "complete": not stopped, "stopped": stopped, "tested_sets": [r_["set"] for r_ in rows], "untested_sets": untested, "untested_reason": why,
            "claim_text": "smallest among the tested sets of the listed options" + ("" if not stopped else " (search stopped: an untested set is not excluded)"), "probability_claim": False,
            "plan_digest": pd_, "reused_from_interrupted_search": len(prior) if resume is not None else 0}


def witness_plan(plan: dict, options: list, selected: list, recovery: dict) -> dict:
    row = next((r_ for r_ in recovery["rows"] if sorted(r_["set"]) == sorted(selected)), None)
    if row is None or row["status"] != "MEETS":
        raise DeltaRefusal("FPLAN_WITNESS", "that set was not tested as meeting the target; nothing was made")
    p2 = copy.deepcopy(plan); by = {o["id"]: o for o in options}
    p2["actions"] = list(p2.get("actions") or []) + [copy.deepcopy(by[i]) for i in selected]
    again = run(p2)
    if again["result_digest"] != row["result_digest"]:
        raise DeltaRefusal("FPLAN_WITNESS", "the selection did not reproduce its tested result; nothing was made")
    p2["label"] = f"{plan.get('label') or 'Plan'} + {', '.join(selected)}"
    p2["derived_from"] = {"recovery_witness": True, "target": recovery["target"], "selected": list(selected), "tested_result_digest": row["result_digest"], "from_plan_digest": digest(plan)}
    return p2


# ---------------------------------------------------------------- R03-32 W01: explicit transition of a recorded plan to the exact contract
def _obligation_view(res) -> dict:
    out = {}
    for s_ in res.get("scenarios") or []:
        o_ = s_["outcomes"]
        for x in o_["obligations"]:
            out[(s_["name"], x["id"])] = {k: x.get(k) for k in ("state", "due", "paid", "unpaid")}
        out[(s_["name"], "__end_cash__")] = {"end_cash": o_.get("end_cash"), "unpaid_total": o_.get("unpaid_total")}
    return out


def result_differences(old_r: dict, new_r: dict) -> list:
    """Every per-scenario obligation state/due/paid/unpaid and end-cash/unpaid-total value that differs between two results."""
    a, b = _obligation_view(old_r), _obligation_view(new_r); diffs = []
    for k in sorted(set(a) | set(b), key=lambda k_: (k_[0], k_[1])):
        for f_ in sorted(set(a.get(k, {})) | set(b.get(k, {}))):
            va, vb = a.get(k, {}).get(f_), b.get(k, {}).get(f_)
            if va != vb:
                diffs.append({"scenario": k[0], "item": k[1], "field": f_, "recorded": va, "exact": vb})
    return diffs


def exact_transition(plan: dict) -> dict:
    """An explicit PREVIEW of a NEW draft of `plan` under the exact contract (semantics/4), with every difference from the plan's own
    recorded semantics listed. Writes nothing; the recorded plan, its versions, results and packages are untouched and keep replaying
    under their own semantics. A semantics/1 plan also takes the semantics/2 rules (as in migrate_v1)."""
    src = sem(plan)
    if src not in SEMANTICS_ALL:
        raise DeltaRefusal("FPLAN_SEMANTICS", f"unsupported semantic version {src!r}; nothing was run")
    if src == SEMANTICS_V4:
        raise DeltaRefusal("FPLAN_SEMANTICS", "this plan is already under the exact calculation contract")
    new = migrate_v1(plan) if src == SEMANTICS_V1 else copy.deepcopy(plan)
    new["semantics"] = SEMANTICS_V4
    new["migration"] = dict(new.get("migration") or {}, semantics_from=src, semantics_to=SEMANTICS_V4, precision_from=PRECISION_LEGACY, precision_to=PRECISION_EXACT,
                            note="explicit opt-in: a new draft under the exact calculation contract; the recorded versions and their results are unchanged")
    old_r, new_r = run(plan), run(new)
    diffs = result_differences(old_r, new_r)
    st = lambda r_: {"state": r_["state"], "obligation_states": r_.get("obligation_states"), "claim": (r_.get("claim") or {}).get("state")}
    return {"from": src, "to": SEMANTICS_V4, "precision_from": PRECISION_LEGACY, "precision_to": PRECISION_EXACT, "draft": new, "recorded": st(old_r) | {"result_digest": old_r["result_digest"]},
            "exact": st(new_r) | {"result_digest": new_r["result_digest"]}, "differences": diffs, "states_changed": st(old_r) != st(new_r), "writes": "nothing (preview)"}


# ---------------------------------------------------------------- explicit opt-in migration of a semantics/1 plan (R03-16)
def migrate_v1(plan: dict) -> dict:
    """A NEW semantics/2 draft from a semantics/1 plan. The old versions and their saved results are untouched and still replay
    under semantics/1. Nothing is defaulted: a separately stated interest amount with no basis becomes UNKNOWN (never fixed cash)."""
    if sem(plan) != SEMANTICS_V1:
        raise DeltaRefusal("FPLAN_SEMANTICS", "only a semantics/1 plan is migrated")
    p2 = copy.deepcopy(plan); p2["semantics"] = SEMANTICS
    p2["migration"] = dict(p2.get("migration") or {}, semantics_from=SEMANTICS_V1, semantics_to=SEMANTICS, note="opt-in: the same inputs read under semantics/2; interest without a stated basis is UNKNOWN")
    return p2


# ---------------------------------------------------------------- explicit opt-in migration of an R03-14 calendar + alternatives
def migrate_legacy(cal: dict, alts: list) -> dict:
    """A NEW plan draft from a legacy (yuclaw.financing/1) calendar and alternatives. The legacy records and their saved results
    are not changed. Opening pools get no as-of date unless the calendar states one; unknown stays unknown."""
    from v9.delta import financing as F
    plan = {"schema": SCHEMA, "semantics": NEW_DRAFT_SEMANTICS, "label": f"Migrated draft of {cal.get('label') or 'calendar'}", "fictional": bool(cal.get("fictional")), "money_unit": cal["unit"], "currency": cal["currency"],
            "share_unit": "millions of shares", "share_class": cal.get("share_class"), "entity": cal.get("entity"), "opening_shares": cal.get("opening_shares"), "horizon_end": cal.get("horizon_end"),
            "opening": {"as_of": cal.get("opening_as_of"), "pools": [{"key": a["key"], "label": a.get("label"), "amount": str(a["opening"]), "entity": a.get("entity") or cal.get("entity"), "permitted_uses": list(a.get("allowed_uses") or []) or UNKNOWN_USES, "origin": "ASSUMPTION"} for a in cal["accounts"]]},
            "obligations": [{"id": i["id"], "date": i.get("date"), "amount": str(i["amount"]), "use": i["use"], "entity": cal.get("entity"), "label": i.get("label"), "origin": "ASSUMPTION"} for i in cal.get("items") or [] if i["kind"] == "payment" and not i.get("recurrence")],
            "receipts": [{"id": i["id"], "date": i.get("date"), "amount": str(i["amount"]), "pool": i.get("account"), "entity": cal.get("entity"), "permitted_uses": next((list(a.get("allowed_uses") or []) for a in cal["accounts"] if a["key"] == i.get("account")), UNKNOWN_USES), "label": i.get("label"), "origin": "ASSUMPTION"} for i in cal.get("items") or [] if i["kind"] == "receipt" and not i.get("recurrence")],
            "facilities": [], "instruments": [], "actions": [], "migration": {"from": "yuclaw.financing/1", "not_migrated": []}}
    # R03-43 xc (FPLAN-MIGRATE-FX-01): a receipt in another currency keeps its currency (one currency per plan: it is not run and is named in
    # fx_blocked; nothing is converted). Before, its amount was copied as if it were already in the plan's currency (CAD 7 at 1.6 CAD per USD
    # became USD 7: the payment calendar FAILS short 0.005, the draft plan PAID it). The stated rate travels in the migration record.
    ccy_ = cal.get("currency"); fxn = []
    # R03-43 xf1 (IR43-S1-03): the same for a PAYMENT in another currency (CAD 7 at 1.6 USD per CAD = USD 11.2 FAILS in the calendar; the
    # draft read it as USD 7 and showed it PAID) and for an account stated in another currency (its opening amount is not plan currency).
    for coll, kind in (("receipts", "receipt"), ("obligations", "payment")):
        for r_ in plan[coll]:
            src = next((i for i in cal.get("items") or [] if i.get("id") == r_["id"] and i["kind"] == kind), {})
            if src.get("currency") and src["currency"] != ccy_:
                r_["currency"] = src["currency"]
                fxn.append({"item": r_["id"], "kind": kind, "currency": src["currency"], "amount": str(src["amount"]), "fx": dict(src.get("fx") or {}), "reason": "one currency per plan: not converted; state the amount in the plan's currency to run it"})
    for p_ in plan["opening"]["pools"]:
        a_ = next((a for a in cal["accounts"] if a["key"] == p_["key"]), {})
        if a_.get("currency") and a_["currency"] != ccy_:
            p_["currency"] = a_["currency"]
            fxn.append({"item": p_["key"], "kind": "account", "currency": a_["currency"], "amount": str(a_["opening"]), "fx": {}, "reason": "one currency per plan: not converted; state the amount in the plan's currency to run it"})
    if fxn:
        plan["migration"]["fx_not_converted"] = fxn
    for i in cal.get("items") or []:                                           # R03-43 xf1: every calendar item not carried over is named (was silent)
        if not isinstance(i, dict):
            continue
        if i.get("kind") == "transfer":
            plan["migration"]["not_migrated"].append({"id": i.get("id"), "kind": "transfer", "code": "CALENDAR_TRANSFER", "amount": None if i.get("amount") is None else str(i["amount"]),
                                                      "from": i.get("from"), "to": i.get("to"), "date": i.get("date"),
                                                      "reason": "a calendar transfer between accounts has no plan equivalent here (a plan transfer states its restriction rule); add it to the plan explicitly"})
        elif i.get("kind") in ("payment", "receipt") and i.get("recurrence"):
            plan["migration"]["not_migrated"].append({"id": i.get("id"), "kind": i["kind"], "code": "RECURRING_ITEM", "amount": None if i.get("amount") is None else str(i["amount"]),
                                                      "date": i.get("date"), "recurrence": dict(i["recurrence"]),
                                                      "reason": "a recurring item is not expanded into plan items; add each instance to the plan explicitly"})
    # R03-43 xf3 (IR43-S3-05): a calendar's stated same-day order (declared by a source) and its items' 'after' links have no exact plan
    # equivalent: in a calendar an 'after' link reorders that day inside every tested order (and is ignored across dates), while a plan's
    # precedence edge removes the named order it contradicts (a stated order it contradicts is refused; across dates it is refused), and a
    # plan's stated order records no source text. They are not carried (the draft tests both orders, so its answer can differ) and are named.
    sd = cal.get("same_day") if isinstance(cal.get("same_day"), dict) else {}
    if sd.get("declared_order") in ORDERS and sd.get("source"):
        plan["migration"]["not_migrated"].append({"id": None, "kind": "same_day_order", "code": "SAME_DAY_ORDER", "order": sd["declared_order"], "source": str(sd["source"]),
                                                  "reason": "a calendar's same-day order declared by a source is not carried: a plan's stated order records no source text and a precedence edge that contradicts it is refused instead of overriding it on that day; state it in the plan (same-day order with its basis) to use it"})
    for i in cal.get("items") or []:
        if isinstance(i, dict) and i.get("after"):
            plan["migration"]["not_migrated"].append({"id": i.get("id"), "kind": i.get("kind"), "code": "ITEM_ORDER", "after": [str(x) for x in (i["after"] if isinstance(i["after"], list) else [i["after"]])],
                                                      "date": i.get("date"),
                                                      "reason": "a calendar 'after' link reorders that day inside every tested order; a plan precedence edge instead removes the named order it contradicts, so it is not carried; add it to the plan as a precedence edge to use it"})
    nf = not_carried_fields(cal)                                               # R03-43 xf4 (IR43-S4-02): allow-list, every other field named
    if nf:
        plan["migration"]["not_migrated_fields"] = nf
    pscale = money_unit(cal["unit"])[1]
    for a in alts:
        t = lambda k: F.term(a, k)["value"]
        try:                                                                   # R03-43 xf1 (IR43-S1-03): an alternative in another currency or unit is not
            accy, ascale = money_unit(a.get("money_unit"))                     # copied as plan amounts (the legacy engine refuses it too: FX_UNAVAILABLE / FIN_UNIT)
        except DeltaRefusal:
            accy, ascale = None, None
        if accy is None or accy != ccy_ or ascale != pscale:
            code = "UNIT_NOT_READABLE" if accy is None else ("CURRENCY_DIFFERS" if accy != ccy_ else "UNIT_DIFFERS")
            plan["migration"]["not_migrated"].append({"id": a.get("id"), "kind": a["kind"], "code": code, "money_unit": a.get("money_unit"),
                                                      "reason": f"the alternative is stated in {a.get('money_unit')!s}, the calendar in {cal.get('unit')}; nothing is converted or rescaled: restate it in the plan's unit to include it"})
            continue
        if a["kind"] == "DEBT":
            fid = t("facility") or f"FAC-{a.get('id')}"
            if not any(f["id"] == fid for f in plan["facilities"]):
                plan["facilities"].append({"id": fid, "kind": "UNKNOWN" if t("facility_capacity") is None else "NON_REVOLVING", "capacity": t("facility_capacity") if t("facility_capacity") is not None else t("amount"), "origin": "ASSUMPTION", "note": "legacy alternatives state no revolving rule; treated as non-revolving only when a capacity is stated"})
            plan["actions"].append({"id": a.get("id"), "kind": "DRAW", "facility": fid, "gross": t("amount"), "fee": {"amount": t("fees") or "0"}, "date": t("availability_date"), "timing": "ASSUMED", "pool": t("receiving_account"), "entity": cal.get("entity"),
                                    "permitted_uses": next((list(x.get("allowed_uses") or []) for x in cal["accounts"] if x["key"] == t("receiving_account")), UNKNOWN_USES), "label": a.get("label"), "origin": "ASSUMPTION"})
        elif a["kind"] == "EQUITY":
            plan["actions"].append({"id": a.get("id"), "kind": "EQUITY", "gross": t("gross_proceeds"), "fee": {"amount": t("fees") or "0"}, "price": t("issue_price"), "date": t("settlement_date"), "timing": "ASSUMED", "pool": t("receiving_account"), "entity": cal.get("entity"),
                                    "permitted_uses": next((list(x.get("allowed_uses") or []) for x in cal["accounts"] if x["key"] == t("receiving_account")), UNKNOWN_USES), "label": a.get("label"), "origin": "ASSUMPTION"})
        else:
            plan["migration"]["not_migrated"].append({"id": a.get("id"), "kind": a["kind"], "reason": "a redemption or conversion needs its instrument's principal ledger and policies stated in the plan; add them explicitly"})
    return plan


# R03-43 xf4 (IR43-S4-02): what migrate_legacy carries is an ALLOW-LIST. Every other non-empty field of the calendar, of an account or of a
# one-off payment/receipt is named in migration.not_migrated_fields (one row per field, with the accounts/items holding it), never dropped in
# silence. Fields already named by their own row are not repeated: a transfer or recurring item (whole item, not_migrated), 'after' links
# (ITEM_ORDER), a same-day order with its source (SAME_DAY_ORDER), another currency and its rate (fx_not_converted). An item's status is carried
# only when it is ASSUMED: every migrated item is an assumption (origin ASSUMPTION) in the draft.
MIGRATE_CARRIED = {"calendar": ("schema", "currency", "unit", "label", "fictional", "entity", "share_class", "opening_shares", "horizon_end", "opening_as_of",
                                "accounts", "items", "project", "derived_from"),
                   "account": ("key", "label", "opening", "entity", "allowed_uses", "currency"),
                   "payment": ("id", "kind", "date", "amount", "use", "label", "currency", "fx", "after", "recurrence"),
                   "receipt": ("id", "kind", "date", "amount", "account", "label", "currency", "fx", "after", "recurrence")}


def _empty(v) -> bool:
    return v is None or (isinstance(v, (str, list, dict, tuple)) and not v)


def not_carried_fields(cal: dict) -> list:
    """Rows {code FIELD_NOT_CARRIED, scope calendar|account|item, field, ids, values} for every field migrate_legacy does not carry (see
    MIGRATE_CARRIED). `values` holds the distinct values as stated (JSON-safe copies), so a reader sees what is lost."""
    import copy as _copy
    rows = {}

    def add(scope, field, ident, value):
        r = rows.setdefault((scope, field), {"code": "FIELD_NOT_CARRIED", "scope": scope, "field": field, "ids": [], "values": []})
        if ident is not None and ident not in r["ids"]:
            r["ids"].append(ident)
        if value not in r["values"]:
            r["values"].append(_copy.deepcopy(value))
    sd = cal.get("same_day") if isinstance(cal.get("same_day"), dict) else None
    for k, v in cal.items():
        if k in MIGRATE_CARRIED["calendar"] or _empty(v):
            continue
        if k == "same_day" and sd is not None and sd.get("declared_order") in ORDERS and sd.get("source"):
            rest = {k_: v_ for k_, v_ in sd.items() if k_ not in ("declared_order", "source") and not _empty(v_)}     # SAME_DAY_ORDER names these two
            if not rest:
                continue
            v = rest
        add("calendar", k, None, v)
    for a in cal.get("accounts") or []:
        if isinstance(a, dict):
            for k, v in a.items():
                if k not in MIGRATE_CARRIED["account"] and not _empty(v):
                    add("account", k, a.get("key"), v)
    for i in cal.get("items") or []:
        if not isinstance(i, dict) or i.get("kind") not in ("payment", "receipt") or i.get("recurrence"):
            continue                                                            # a transfer / recurring item is named whole (not_migrated)
        for k, v in i.items():
            if k == "status" and v == "ASSUMED":
                continue
            if k not in MIGRATE_CARRIED[i["kind"]] and not _empty(v):
                add("item", k, i.get("id"), v)
    return list(rows.values())


# ---------------------------------------------------------------- fictional fixtures (R03-15 section 12), labelled
FIXTURE_LABEL = "FICTIONAL FIXTURE (R03-15): no real company, account or instrument"
E0 = "ZZ Example Co"


def _d(n: int) -> str:
    return f"2026-12-{n:02d}"


def _base(name, **kw) -> dict:
    p = {"schema": SCHEMA, "semantics": SEMANTICS_V1, "fictional": True, "label": f"{FIXTURE_LABEL} — {name}", "money_unit": "USD millions", "currency": "USD", "share_unit": "millions of shares", "share_class": "common",
         "entity": E0, "opening_shares": "100", "horizon_end": "2026-12-31", "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True},
         "operating_uses": {"included": [], "omitted": []}, "opening": {"as_of": _d(1), "pools": []}, "obligations": [], "receipts": [], "facilities": [], "instruments": [], "actions": [], "ordering": {"same_day": "UNKNOWN"}}
    p.update(kw)
    return p


def _pool(amount, uses=ANY, key="ops", label="Operating account", entity=E0):
    return {"key": key, "label": label, "amount": amount, "entity": entity, "currency": None, "permitted_uses": uses, "origin": "ASSUMPTION"}


def _ob(i, day, amount, use="debt", label=None, **kw):
    return {"id": i, "date": _d(day), "amount": amount, "use": use, "label": label or f"Payment {i}", "origin": "ASSUMPTION"} | kw


def _fac(i="F", kind="NON_REVOLVING", capacity="30", **kw):
    return {"id": i, "kind": kind, "capacity": capacity, "outstanding": "0", "origin": "ASSUMPTION"} | kw


def _draw(i, day, gross, fac="F", fee=None, uses=ANY, **kw):
    return {"id": i, "kind": "DRAW", "facility": fac, "gross": gross, "fee": fee or {"amount": "0"}, "date": _d(day), "timing": "CONFIRMED", "pool": "ops", "entity": E0, "permitted_uses": uses, "label": f"Draw {gross}", "origin": "ASSUMPTION"} | kw


def _eq(i, day, gross, price="2", fee=None, uses=ANY, **kw):
    return {"id": i, "kind": "EQUITY", "gross": gross, "fee": fee or {"amount": "0"}, "price": price, "date": _d(day), "timing": "CONFIRMED", "pool": "ops", "entity": E0, "permitted_uses": uses, "share_class": "common", "label": f"Equity {gross}", "origin": "ASSUMPTION"} | kw


def _cv(principal="30", **kw):
    return {"id": "CV", "label": "Fictional convertible note", "principal": principal, "conversion": {"form": "PRICE", "value": "3", "origin": "ASSUMPTION"}, "share_policy": None, "features": [], "origin": "ASSUMPTION"} | kw


def fixture(name: str) -> dict:
    """K01..K09 plans and their variants. Units: USD millions and millions of shares unless the name says otherwise."""
    if name == "K01":
        return _base("K01 partial application", opening={"as_of": _d(1), "pools": [_pool("15")]}, obligations=[_ob("P20", 4, "20"), _ob("P4", 6, "4")],
                     receipts=[{"id": "R5", "date": _d(5), "amount": "5", "pool": "ops", "entity": E0, "permitted_uses": ANY, "label": "Receipt 5", "origin": "ASSUMPTION", "timing": "CONFIRMED"}])
    if name.startswith("K02"):
        v = name[4:] or "base"
        acts = [_draw("D20", 2, "20")]
        obs = [_ob("P25", 3, "25")]
        if v == "second15":
            acts.append(_draw("D15", 4, "15"))
        elif v in ("staged", "equity_late"):
            acts += [_draw("D10", 4, "10"), _eq("E5", 5 if v == "staged" else 7, "5", price="1")]
            obs.append(_ob("P20", 6, "20"))
        elif v == "repay5":
            acts.append({"id": "RP5", "kind": "REPAY", "facility": "F", "amount": "5", "date": _d(4), "use": "debt", "entity": E0, "label": "Repay 5", "origin": "ASSUMPTION"})
        return _base(f"K02 staged non-revolving ({v})", opening={"as_of": _d(1), "pools": [_pool("10")]}, facilities=[_fac()], actions=acts, obligations=obs)
    if name == "K03":
        return _base("K03 gross/net fee", opening={"as_of": _d(1), "pools": [_pool("10")]}, facilities=[_fac()], actions=[_draw("D20", 2, "20", fee={"percent": "2"})], obligations=[_ob("P25", 3, "25")])
    if name.startswith("K04"):
        v = name[4:] or "base"
        if v in ("base", "draw16"):
            acts = [_draw("D20", 2, "20"), {"id": "RP5", "kind": "REPAY", "facility": "R", "amount": "5", "date": _d(3), "use": "debt", "entity": E0, "label": "Repay 5", "origin": "ASSUMPTION"}]
            acts[0]["facility"] = "R"
            if v == "draw16":
                acts.append(_draw("D16", 4, "16", fac="R"))
            return _base(f"K04 revolver ({v})", opening={"as_of": _d(1), "pools": [_pool("10")]}, facilities=[_fac("R", "REVOLVING", "30", limit="30", reborrow_rule={"basis": "ASSUMPTION", "text": "fictional: repaid amounts may be reborrowed until expiry"})], actions=acts)
        if v == "expired":
            return _base("K04 expired facility", opening={"as_of": _d(1), "pools": [_pool("10")]}, facilities=[_fac("X", "NON_REVOLVING", "30", expiry=_d(5))], actions=[_draw("D5", 8, "5", fac="X")], obligations=[_ob("P12", 9, "12")])
        if v in ("expected", "expected_selected"):
            p = _base(f"K04 expected close ({v})", opening={"as_of": _d(1), "pools": [_pool("10")]}, facilities=[_fac()], actions=[_draw("D20", 3, "20", timing="EXPECTED_ON_OR_ABOUT")], obligations=[_ob("P25", 4, "25")])
            if v == "expected_selected":
                p["scenarios"] = {"expected_close": True}
            return p
    if name.startswith("K05"):
        v = name[4:] or "base"
        rec = {"id": "R20", "date": _d(2), "amount": "20", "pool": "ops" if v == "samelabel" else "equipment", "entity": E0, "permitted_uses": UNKNOWN_USES if v == "unknown" else ["equipment"], "label": "Equipment-only receipt", "origin": "ASSUMPTION", "timing": "CONFIRMED"}
        return _base(f"K05 restricted receipt ({v})", opening={"as_of": _d(1), "pools": [_pool("10")]}, receipts=[rec], obligations=[_ob("C25", 3, "25", use="coupon", label="Coupon")])
    if name.startswith("K06"):
        v = name[4:] or "base"
        if v == "base":
            return _base("K06 same day", opening={"as_of": _d(1), "pools": [_pool("10")]}, receipts=[{"id": "R15", "date": _d(4), "amount": "15", "pool": "ops", "entity": E0, "permitted_uses": ANY, "label": "Receipt 15", "origin": "ASSUMPTION", "timing": "CONFIRMED"}], obligations=[_ob("P20", 4, "20")])
        if v == "two":
            return _base("K06 two same-day payments", opening={"as_of": _d(1), "pools": [_pool("10")]}, obligations=[_ob("A", 4, "8"), _ob("B", 4, "6")])
        if v == "hetero":
            return _base("K06 heterogeneous same day", opening={"as_of": _d(1), "pools": [_pool("10", uses=["coupon"], key="cp", label="Coupon account"), _pool("4", uses=["coupon", "equipment"], key="mx", label="Mixed account")]},
                         obligations=[_ob("A", 4, "8", use="coupon"), _ob("B", 4, "6", use="equipment")])
        if v == "cycle":
            return _base("K06 ordering cycle", opening={"as_of": _d(1), "pools": [_pool("10")]}, obligations=[_ob("A", 4, "8"), _ob("B", 4, "6")], ordering={"same_day": "UNKNOWN", "precedence": [["A", "B"], ["B", "A"]]})
        if v == "eight":
            return _base("K06 eight same-day payments", opening={"as_of": _d(1), "pools": [_pool("10", uses=["u1", "u2", "u3", "u4"], key="a"), _pool("10", uses=["u5", "u6", "u7", "u8"], key="b"), _pool("3", uses=ANY, key="c")]},
                         obligations=[_ob(f"Q{n}", 4, "3", use=f"u{n}") for n in range(1, 9)])
    if name.startswith("K07"):
        v = name[4:] or "base"
        ins = _cv()
        if v == "base":
            return _base("K07 fixed mixed settlement", opening={"as_of": _d(1), "pools": [_pool("25")]}, instruments=[ins],
                         actions=[{"id": "MX", "kind": "MIXED", "instrument": "CV", "cash_principal": "12", "share_principal": "18", "interest": "2", "date": _d(3), "basis": "HYPOTHETICAL_FIXED_SPLIT", "use": "debt", "entity": E0, "label": "Fixed split 12 cash / 18 shares (hypothetical)", "origin": "ASSUMPTION"}])
        ins["partial_settlement"] = {"permitted": True, "origin": "ASSUMPTION", "text": "fictional: partial conversion and redemption permitted"}
        acts = [{"id": "CV18", "kind": "CONVERT", "instrument": "CV", "principal": "18", "date": _d(2), "entity": E0, "label": "Convert 18", "origin": "ASSUMPTION"},
                {"id": "RD12", "kind": "REDEEM", "instrument": "CV", "principal": "12", "date": _d(5), "use": "debt", "entity": E0, "label": "Redeem 12 in cash", "origin": "ASSUMPTION"}]
        if v == "sequence":
            return _base("K07 dated partial sequence", opening={"as_of": _d(1), "pools": [_pool("25")]}, instruments=[ins], actions=acts)
        if v == "over":
            return _base("K07 over-retirement", opening={"as_of": _d(1), "pools": [_pool("25")]}, instruments=[ins], actions=acts + [{"id": "RD1", "kind": "REDEEM", "instrument": "CV", "principal": "1", "date": _d(6), "use": "debt", "entity": E0, "label": "Redeem 1 more (labelled 'final tranche')", "origin": "ASSUMPTION"}])
        if v == "unfunded":
            ins2 = _cv(maturity={"date": _d(20), "origin": "ASSUMPTION"})
            return _base("K07 unfunded cash leg", opening={"as_of": _d(1), "pools": [_pool("5")]}, instruments=[ins2],
                         actions=[{"id": "MX", "kind": "MIXED", "instrument": "CV", "cash_principal": "12", "share_principal": "18", "date": _d(3), "basis": "HYPOTHETICAL_FIXED_SPLIT", "use": "debt", "entity": E0, "label": "Fixed split, cash leg unfunded", "origin": "ASSUMPTION"}])
        if v == "nopartial":
            ins.pop("partial_settlement")
            return _base("K07 partial without permission", opening={"as_of": _d(1), "pools": [_pool("25")]}, instruments=[ins], actions=acts[:1])
        if v == "pik":
            ins["features"] = ["PIK_INTEREST"]
            return _base("K07 unsupported PIK", opening={"as_of": _d(1), "pools": [_pool("25")]}, instruments=[ins], actions=acts[:1])
    if name.startswith("K08"):
        v = name[4:] or "price"
        conv = {"form": "PER_1000", "value": "333.3333", "origin": "SOURCE", "ref": "FICTIONAL indenture: 333.3333 shares per $1,000"} if v.startswith("rate") else {"form": "PRICE", "value": "3.70", "origin": "SOURCE", "ref": "FICTIONAL indenture: $3.70 per share"}
        pol = {"price": None, "price_floor": "FLOOR_NO_CASH", "price_cil": "FLOOR_CASH_IN_LIEU", "rate": None, "rate_floor": "FLOOR_NO_CASH"}[v]
        ins = {"id": "CV8", "label": "Fictional note (single dollars)", "principal": "18000000", "conversion": conv, "share_policy": pol, "features": [], "origin": "ASSUMPTION"}
        return _base(f"K08 source form ({v})", money_unit="USD", share_unit="shares", opening_shares="100000000", opening={"as_of": _d(1), "pools": [_pool("1000000")]}, instruments=[ins],
                     actions=[{"id": "C18", "kind": "CONVERT", "instrument": "CV8", "principal": "18000000", "date": _d(2), "entity": E0, "label": "Convert 18,000,000", "origin": "ASSUMPTION"}])
    if name == "K09":
        return _base("K09 single currency and scope", money_unit="CAD millions", currency="CAD", horizon_end="2026-12-31", next_obligation_beyond_horizon=None,
                     opening={"as_of": "2026-06-30", "pools": [_pool("10")]}, operating_uses={"included": [], "omitted": ["payroll", "capital spending"]},
                     facilities=[_fac("FU", capacity="20")], actions=[_draw("DU", 3, "20", fac="FU", currency="USD", unit="USD millions")],
                     instruments=[{"id": "NT", "label": "Fictional note", "principal": "40", "features": [], "maturity": {"date": "2027-06-30", "origin": "ASSUMPTION"}, "origin": "ASSUMPTION"}],
                     obligations=[_ob("C25", 5, "25")])
    raise DeltaRefusal("FPLAN_INPUT", f"unknown fixture {name!r}")


# ---------------------------------------------------------------- R03-44 yd: read-time statements (no result, digest or stored record changes)
def after_horizon_settlements(plan: dict, res: dict) -> list:
    """YD-FPLAN-HZ-01: cash settlement actions (redemption, mixed settlement, facility repayment) dated after the horizon are not run and
    are not listed in kept_out by the recorded engine; a coverage statement must not read as complete funding. Read-time only."""
    hz = (plan or {}).get("horizon_end")
    if not hz:
        return []
    listed = {k.get("item") for k in (res.get("kept_out") or [])} | {k.get("item") for k in ((res.get("scope") or {}).get("listed_after_horizon") or [])}
    out = []
    for a in plan.get("actions") or []:
        if a.get("kind") in ("REDEEM", "MIXED", "REPAY") and a.get("date") and a["date"] > hz and a.get("id") not in listed:
            amt = a.get("cash_amount") or a.get("principal") or a.get("cash_principal") or a.get("amount")
            out.append({"item": a["id"], "kind": a["kind"], "date": a["date"], "amount": amt,
                        "text": {"en": f"{a['id']} ({a['kind'].lower()}, {amt}) is dated {a['date']}, after the horizon {hz}: it was not run, so the listed payments are covered only through {hz}; this is not complete funding.",
                                 "fr": f"{a['id']} ({a['kind'].lower()}, {amt}) est daté du {a['date']}, après l’horizon {hz}\u00a0: il n’a pas été calculé\u00a0; les paiements listés ne sont couverts que jusqu’au {hz}, ce n’est pas un financement complet."}})
    return out


def recovery_answer_kinds(rc: dict) -> dict:
    """R03-45 ze (order §19): the kinds of answer a recover() result gives, each named on its own (derived at reading; nothing saved).
    The search tests sets by size and stops at the first size that meets the target, so: the fewest number of listed options is ESTABLISHED
    (every set with fewer options was tested and failed) and every listed set is inclusion-minimal for the same reason; lowest cost and best
    improvement are NOT compared (options carry no declared cost, and larger sets are not evaluated). A stopped search establishes nothing."""
    mins = [list(m) for m in rc.get("minimal") or []]
    k = len(mins[0]) if mins else None
    fewer = sum(1 for r_ in rc.get("rows") or [] if k is not None and len(r_["set"]) < k)
    if rc.get("stopped"):
        scope = "SEARCH_INCOMPLETE"
    elif mins:
        scope = "MINIMUM_COUNT_ESTABLISHED"
    else:
        scope = "EXHAUSTIVE_NONE_MEETS" if rc.get("tested") == rc.get("sets_total") else "SEARCH_INCOMPLETE"
    return {"fewest_changes": {"size": k, "sets": mins} if mins and not rc.get("stopped") else None, "inclusion_minimal": mins if not rc.get("stopped") else [],
            "lowest_tested_cost": None, "best_tested_improvement": None, "scope": scope, "sets_with_fewer_options_tested": fewer if mins else None,
            "tested": rc.get("tested"), "sets_total": rc.get("sets_total")}


def recovery_scope_text(rc: dict, lang: str = "en") -> str:
    """YD-RECOVERY-SCOPE-01: what the smallest-tested-set search does not claim (read-time text for recover())."""
    fr = lang == "fr"
    if rc.get("stopped"):
        return ("La recherche s’est arrêtée avant la fin\u00a0: un ensemble non testé n’est pas exclu et aucun plus petit ensemble n’est affirmé." if fr
                else "The search stopped before the end: an untested set is not excluded and no smallest set is claimed.")
    if rc.get("minimal"):
        k = len(rc["minimal"][0])
        return (f"Seuls les ensembles de la plus petite taille qui atteint la cible ({k} option(s)) sont listés\u00a0; les ensembles plus grands n’ont pas été évalués, et un plus grand ensemble qui n’utilise pas ces options peut aussi atteindre la cible. Ce n’est ni le moins coûteux, ni le meilleur, ni le seul moyen, et rien n’est affirmé pour des options non listées." if fr
                else f"Only sets of the smallest size that meets the target ({k} option(s)) are listed; larger sets were not evaluated, and a larger set that does not use these options may also meet the target. This is not the cheapest, best or only way, and nothing is claimed for options that are not listed.")
    return ("Aucun ensemble testé des options listées n’atteint la cible\u00a0; cela ne dit rien des options non listées." if fr
            else "No tested set of the listed options meets the target; this says nothing about options that are not listed.")
