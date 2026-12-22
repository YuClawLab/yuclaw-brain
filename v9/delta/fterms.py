"""R03-49 wd (order 3C): saved financing terms of one funding-plan version, and the debt-terms reading /2.

Contract yuclaw.debt-terms/2 (a superset of yuclaw.debt-terms/1, read by debtterms.run for acceleration, cross-default, grace, minimum cash and
conditional draws; that module and its /1 readings are unchanged). /2 adds, each as a stated input with its basis:

* interest per instrument: a stated day count (ACT/365F, ACT/360, 30/360 = ISDA 2006 4.16(f) bond basis, 30E/360, ACT/ACT-ISDA), stated annual
  rate periods, accrual start and end and interest payment dates. The principal timeline is the plan's own: a facility's drawn principal from
  its capacity ledger (staged draws, partial repayments, fees withheld at draw), an instrument's outstanding principal from the principal
  ledger of every tested scenario. Accrual is exact (fractions): interest = principal x rate x year fraction, measured separately on every
  sub-period between two changes (a principal change, a rate change, a payment date); a principal change dated d applies from d. Nothing is
  rounded unless a payment rounding rule is stated; an amount with no finite decimal is shown as an exact fraction and is never added to a
  cash run without a stated rounding rule.
* a commitment fee on the UNDRAWN availability of a facility (stated rate and day count), accrued the same way: drawn and available amounts
  are kept apart.
* cash_run ADD_AS_PAYMENTS adds the stated interest payments as listed payments to a COPY of the plan, read beside the plan as entered (the
  plan, its answer and its fingerprint are unchanged). Refused when the plan already lists interest for that principal (it would be counted
  twice).
* covenant cure periods (cure_days, for a minimum-cash or stated-event trigger) and a COMPUTED cure for a minimum balance: cured when the
  cash after the last row on or before breach date + cure_days is at or above the minimum in every tested scenario of the plan as entered,
  not cured when below in every scenario, otherwise both are read (UNKNOWN).
* conditional availability of a draw (available_if: a stated condition TRUE / FALSE / UNKNOWN with its basis): FALSE removes the draw from
  the reading, UNKNOWN reads both.
* a maturity concentration share per window and currency (exact fraction of the instrument payments) and an optional stated threshold.
* legal terms (priority, guarantee, recourse, security, subordination, other) are recorded only with their basis (SOURCE with a reference,
  or ASSUMPTION); they are shown in every reading and export and NOT applied to the cash arithmetic (named limit). Unsupported terms are
  named and explained; no amount is computed from them.

Every reading separates COVENANT_NOTICE (a covenant trigger fired), CURED, ACCELERATION (the effective date of an acceleration and its
path), MISSED_PAYMENT (a listed payment short when due: observed in the plan as entered, or a consequence in a counterfactual) and
DRAW_UNAVAILABLE; a counterfactual that depends on an unknown choice or on assumed terms is flagged hypothetical.

Saved form: a NOTE with body schema yuclaw.plan-financing-terms/1 (the record kind funding-plan briefs already use): a typed pin of the exact
plan version, the stated debt terms (/2) and dilution terms (warrants.DTERMS_SCHEMA), and the digests of both readings so a recipient or a
later build recomputes and compares them. Preview -> confirm: the preview token binds the plan version, the terms and the saved record
revision it replaces; a stale token, a newer plan revision or a newer saved revision refuses the save and nothing is written. Saving the
same terms twice writes one record. Older builds never read this schema: their package readers refuse it (declared semantics) and their
pages simply do not show it; plans saved before are unchanged."""
from __future__ import annotations

import calendar
import copy
import itertools
from datetime import date, timedelta
from decimal import Decimal as D, ROUND_DOWN, ROUND_HALF_EVEN, ROUND_HALF_UP
from fractions import Fraction as Fr

from v9.delta import debtterms as DT, fplan as FP, research as R, workspace as w
from v9.delta.contracts import DeltaRefusal

SCHEMA2 = "yuclaw.debt-terms/2"
RESULT2 = SCHEMA2 + "#result"
SAVED_SCHEMA = "yuclaw.plan-financing-terms/1"
TOKEN_SCHEMA = "yuclaw.plan-financing-terms-token/1"
DAY_COUNTS = ("ACT/365F", "ACT/360", "30/360", "30E/360", "ACT/ACT-ISDA")
LEGAL_KINDS = ("PRIORITY", "GUARANTEE", "RECOURSE", "SECURITY", "SUBORDINATION", "OTHER_LEGAL")
ROUNDINGS = {"HALF_EVEN": ROUND_HALF_EVEN, "HALF_UP": ROUND_HALF_UP, "DOWN": ROUND_DOWN}
MAX_PAY_DATES, MAX_RATES = 120, 24
C = "DEBT_TERMS_INPUT"
UNSUPPORTED_WORDS = dict(FP.UNSUPPORTED_FEATURES, DEFAULT_INTEREST="default (penalty) interest on overdue amounts", PREPAYMENT_PENALTY="a prepayment premium or penalty",
                         CASH_SWEEP="a mandatory cash sweep", MATERIAL_ADVERSE_CHANGE="a material adverse change clause", FLOATING_RATE_INDEX="a floating rate set from an index not stated as numbers",
                         COMPOUNDING="compounding of unpaid interest", BUSINESS_DAY_ADJUSTMENT="business-day adjustment of payment dates")


def fs(x) -> str | None:
    if x is None:
        return None
    x = Fr(x)
    return str(x.numerator) if x.denominator == 1 else f"{x.numerator}/{x.denominator}"


def _fr(s) -> Fr:
    s = str(s)
    if "/" in s:
        a, b = s.split("/")
        return Fr(int(a), int(b))
    return Fr(D(s))


def _date(s, what) -> date:
    try:
        return date.fromisoformat(s)
    except (TypeError, ValueError):
        raise DeltaRefusal(C, f"{what}: {s!r} is not a date in YYYY-MM-DD form") from None


def _dec(v, what, *, positive=False) -> Fr:
    try:
        d_ = D(str(v).strip())
    except Exception:                                                             # noqa: BLE001 -- any malformed number is the customer's input
        raise DeltaRefusal(C, f"{what}: {v!r} is not a number") from None
    if not d_.is_finite() or d_ < 0 or (positive and d_ == 0):
        raise DeltaRefusal(C, f"{what}: {v!r} must be {'positive' if positive else 'zero or more'}")
    return Fr(d_)


# ---------------------------------------------------------------- day counts (exact)
def year_fraction(d1: date, d2: date, dc: str) -> Fr:
    """The year fraction from d1 (included) to d2 (excluded) under a stated day count. Exact."""
    if d2 < d1:
        raise DeltaRefusal(C, f"a period ends ({d2}) before it starts ({d1})")
    days = (d2 - d1).days
    if dc == "ACT/365F":
        return Fr(days, 365)
    if dc == "ACT/360":
        return Fr(days, 360)
    if dc in ("30/360", "30E/360"):
        a, b = d1.day, d2.day
        if dc == "30/360":                                                        # ISDA 2006 4.16(f): no February end-of-month adjustment
            a = 30 if a == 31 else a
            b = 30 if (b == 31 and a > 29) else b
        else:                                                                     # ISDA 2006 4.16(g) Eurobond basis
            a, b = min(a, 30), min(b, 30)
        return Fr(360 * (d2.year - d1.year) + 30 * (d2.month - d1.month) + (b - a), 360)
    if dc == "ACT/ACT-ISDA":
        tot, cur = Fr(0), d1
        while cur < d2:
            nxt = min(d2, date(cur.year + 1, 1, 1))
            tot += Fr((nxt - cur).days, 366 if calendar.isleap(cur.year) else 365); cur = nxt
        return tot
    raise DeltaRefusal(C, f"day count {dc!r} is not one of {', '.join(DAY_COUNTS)}")


def round_amount(x: Fr, rule: dict | None) -> tuple:
    """(decimal string, exact?) of an exact amount. Without a stated rule only a finite decimal is given; otherwise None."""
    if rule:
        places = rule.get("places")
        if not isinstance(places, int) or isinstance(places, bool) or not 0 <= places <= 12 or rule.get("rule") not in ROUNDINGS:
            raise DeltaRefusal(C, "a payment rounding rule states places (0 to 12) and a rule (HALF_EVEN, HALF_UP or DOWN)")
        neg = x < 0                                                               # R03-50 wf (WF-ROUND-NEG-01): round the magnitude, as Decimal
        scaled = Fr(abs(x.numerator) * 10 ** places, x.denominator)               # and fxcarry.settle do (DOWN = toward zero); exact, no Decimal context
        whole, rem = divmod(scaled.numerator, scaled.denominator)
        r_ = Fr(rem, scaled.denominator)
        mode = rule["rule"]
        if mode == "DOWN":
            up = False
        elif r_ > Fr(1, 2):
            up = True
        elif r_ < Fr(1, 2):
            up = False
        else:
            up = (mode == "HALF_UP") or (whole % 2 == 1)
        n = whole + (1 if up else 0)
        t = str(n).rjust(places + 1, "0")                                        # R03-51 xf (XF-PREC-01): string digits, no 28-digit context
        s = ("-" if neg and n else "") + (t[:-places] + "." + t[-places:] if places else t)
        return s, Fr(D(s)) == x
    d_ = x.denominator
    for p in (2, 5):
        while d_ % p == 0:
            d_ //= p
    if d_ != 1:
        return None, False
    s = _exact_decimal(x)                                                         # R03-51 xf (XF-PREC-01): no Decimal context (28 digits) rounding
    return s, True


def _exact_decimal(x: Fr) -> str:
    """The exact decimal string of a Fraction with a terminating decimal, by integer arithmetic (any number of digits)."""
    d_, p = x.denominator, 0
    while d_ % 10 == 0 or d_ % 2 == 0 or d_ % 5 == 0:
        if d_ % 10 == 0:
            d_ //= 10
        elif d_ % 2 == 0:
            d_ //= 2
        else:
            d_ //= 5
        p += 1
    t = str(abs(x.numerator) * 10 ** p // x.denominator).rjust(p + 1, "0")
    return ("-" if x < 0 else "") + (t[:-p] + "." + t[-p:] if p else t)


# ---------------------------------------------------------------- principal timelines from the plan
def _facility_timeline(plan, fid):
    cap = FP.capacity_ledger(plan)["facilities"].get(fid)
    if cap is None:
        raise DeltaRefusal(C, f"{fid} is not a facility of this plan")
    f = next(x for x in plan.get("facilities") or [] if x["id"] == fid)
    start = _fr(f.get("outstanding") or "0"); ch = []
    for r_ in cap["rows"]:
        if r_.get("state") == "OK" and r_.get("date"):
            ch.append((r_["date"], _fr(r_["gross"]) if r_["kind"] == "DRAW" else -_fr(r_["amount"]), r_["action"], r_["kind"]))
    av0 = None if cap["start_available"] is None else _fr(cap["start_available"])
    avail = [(r_["date"], _fr(r_["available_after"])) for r_ in cap["rows"] if r_.get("state") == "OK" and r_.get("date") and r_.get("available_after") is not None]
    return {"start": start, "changes": sorted(ch), "available_start": av0, "available": sorted(avail), "expiry": cap.get("expiry"), "rows": cap["rows"]}


def _instrument_timelines(plan, iid):
    res = FP.run(plan); out = []
    for s in res.get("scenarios") or []:
        pl = (s.get("principal") or {}).get(iid)
        if pl is None:
            raise DeltaRefusal(C, f"{iid} is not an instrument of this plan")
        ch = [(r_["date"], -_fr(r_["retired"]), r_["action"], r_.get("kind") or "SETTLEMENT") for r_ in pl["rows"] if r_.get("state") in ("EXECUTED", "PARTLY_EXECUTED_PRO_RATA") and r_.get("date")]
        out.append({"scenario": s["name"], "start": _fr(pl["start_principal"]), "changes": sorted(ch)})
    return out


def _at(start, changes, d: str):
    v = start
    for dt, delta, *_ in changes:
        if dt <= d:
            v += delta
    return v


def accrue(*, start: str, end: str, principal_start, principal_changes, rates, day_count, pay_dates=()) -> dict:
    """Exact accrual table. principal_changes: [(date, delta, ...)], a change dated d applies from d. rates: [{"from", "rate"}] (annual)."""
    s, e = _date(start, "accrual start"), _date(end, "accrual end")
    if e < s:
        raise DeltaRefusal(C, "the accrual ends before it starts")
    rs = sorted({(_date(r_["from"], "rate period").isoformat(), _dec(r_["rate"], "rate")) for r_ in rates})
    clash = sorted({a for a, _ in rs if sum(1 for b, _ in rs if b == a) > 1})               # R03-51 xd (XD-INT-01): R03-50 silently used the higher
    if clash:                                                                                # of two rates stated from the same date
        raise DeltaRefusal(C, f"two different rates are stated from {', '.join(clash)}: state one rate per date (nothing was computed)")
    if not rs or rs[0][0] > start:
        raise DeltaRefusal(C, f"no rate is stated for {start}: state a rate period starting on or before the accrual start")
    pays = sorted({_date(p, "payment date").isoformat() for p in pay_dates})
    if any(not (start < p <= end) for p in pays):
        raise DeltaRefusal(C, "an interest payment date lies outside the accrual period (after the start, on or before the end)")
    cuts = {start, end} | {d_ for d_, *_ in principal_changes if start < d_ < end} | {d_ for d_, _ in rs if start < d_ < end} | {p for p in pays if p < end}
    cuts = sorted(cuts); rows = []
    for a, b in zip(cuts, cuts[1:]):
        p_ = _at(principal_start, principal_changes, a)
        r_ = [rv for d_, rv in rs if d_ <= a][-1]
        f_ = year_fraction(date.fromisoformat(a), date.fromisoformat(b), day_count)
        rows.append({"from": a, "to": b, "days": (date.fromisoformat(b) - date.fromisoformat(a)).days, "principal": fs(p_), "rate": fs(r_), "year_fraction": fs(f_), "interest": fs(p_ * r_ * f_)})
    payments, prev = [], start
    for p in pays:
        amt = sum((_fr(x["interest"]) for x in rows if prev < x["to"] <= p), Fr(0))
        payments.append({"date": p, "period": [prev, p], "amount": fs(amt)}); prev = p
    unpaid = sum((_fr(x["interest"]) for x in rows if x["to"] > prev), Fr(0))
    return {"day_count": day_count, "start": start, "end": end, "rows": rows, "payments": payments, "total": fs(sum((_fr(x["interest"]) for x in rows), Fr(0))),
            "accrued_unpaid_at_end": fs(unpaid), "rule": "principal x annual rate x year fraction, each sub-period between changes measured separately; a change dated d applies from d"}


# ---------------------------------------------------------------- validation of /2
def _basis(x, what, *, required=False):
    b = (x or {}).get("basis")
    if b is None and not required:
        return
    if b not in ("SOURCE", "ASSUMPTION") or (b == "SOURCE" and not (x or {}).get("ref")):
        raise DeltaRefusal(C, f"{what}: state its basis (SOURCE with its reference, or ASSUMPTION); nothing is guessed")


def _to_v1(terms: dict, plan: dict, base_res: dict) -> tuple:
    """The /1 statement debtterms.run reads, plus how /2 features were mapped (stated in the reading)."""
    ins = {i: {"obligations": list(v.get("obligations") or [])} for i, v in (terms.get("instruments") or {}).items()}
    first_ins = sorted(ins)[0] if ins else None
    trig, mapped, cures = [], [], []
    for t in terms.get("triggers") or []:
        t1 = {k: copy.deepcopy(v) for k, v in t.items() if k not in ("cure_days", "notice")}
        kind = (t.get("on") or {}).get("kind")
        cd = t.get("cure_days")
        if cd is not None:
            if kind == "MISSED_PAYMENT":
                raise DeltaRefusal(C, f"trigger {t.get('id')}: a missed payment has a grace period (grace_days), not a covenant cure period")
            if t.get("grace_days"):
                raise DeltaRefusal(C, f"trigger {t.get('id')}: state either a cure period or a grace period for a covenant, not both")
            t1["grace_days"] = cd; mapped.append({"trigger": t.get("id"), "cure_days": cd, "as": "acceleration effective after the cure period"})
        cure = (t.get("cure") or {}).get("state")
        if cure == "COMPUTED":
            if kind != "MIN_CASH" or cd is None:
                raise DeltaRefusal(C, f"trigger {t.get('id')}: a computed cure applies to a minimum balance with a stated cure period")
            amt = _dec((t.get("on") or {}).get("amount"), f"trigger {t.get('id')} minimum", positive=True)
            hits = DT._min_cash_breach(base_res, amt)
            if hits and all(hits):
                b0 = min(h["date"] for h in hits); test = (date.fromisoformat(b0) + timedelta(cd)).isoformat(); vals = []
                for sc in base_res["scenarios"]:
                    rows = [r_ for r_ in sc["outcomes"]["rows"] if r_.get("date") and r_["date"] <= test and r_.get("total_cash_after") is not None]
                    vals.append(_fr(rows[-1]["total_cash_after"]) if rows else None)
                ok = [v is not None and v >= amt for v in vals]
                st_ = "CURED" if all(ok) else ("NOT_CURED" if not any(ok) else "UNKNOWN")
                if plan.get("horizon_end") and test > plan["horizon_end"]:
                    st_ = "UNKNOWN"                                            # the plan lists nothing after its horizon: both are read
                cures.append({"trigger": t["id"], "breach": b0, "test_date": test, "cash_at_test": [fs(v) for v in vals], "minimum": fs(amt), "state": st_})
            else:
                st_ = "NOT_CURED"
                cures.append({"trigger": t["id"], "breach": None, "state": "NO_BREACH_IN_PLAN_AS_ENTERED"})
            t1["cure"] = {"state": st_}
        trig.append(t1)
    cdr = []
    for c in terms.get("conditional_draws") or []:
        if c.get("available_if") is not None:
            ai = c["available_if"]; _basis(ai, f"condition of {c.get('action')}", required=True)
            if ai.get("state") not in DT.TRI or not str(ai.get("condition") or "").strip():
                raise DeltaRefusal(C, f"draw {c.get('action')}: state the condition in words and whether it holds (TRUE, FALSE or UNKNOWN)")
            a = next((x for x in plan.get("actions") or [] if x["id"] == c.get("action")), None)
            if a is None or first_ins is None:
                raise DeltaRefusal(C, "a conditional draw names an action of this plan and the terms declare an instrument")
            tid = f"AV-{c['action']}"
            trig.append({"id": tid, "instrument": first_ins, "on": {"kind": "STATED_EVENT", "date": a.get("date") or (plan.get("opening") or {}).get("as_of"),
                                                                    "state": {"TRUE": "FALSE", "FALSE": "TRUE", "UNKNOWN": "UNKNOWN"}[ai["state"]]}, "accelerates": False})
            cdr.append({"action": c["action"], "unless_trigger": tid}); mapped.append({"draw": c["action"], "condition": ai["condition"], "state": ai["state"], "as": "draw removed when the condition does not hold"})
        else:
            cdr.append({"action": c.get("action"), "unless_trigger": c.get("unless_trigger")})
    t1 = {"schema": DT.SCHEMA, "basis": terms.get("basis"), "instruments": ins, "triggers": trig, "cross_default": copy.deepcopy(terms.get("cross_default") or []),
          "conditional_draws": cdr, "windows": copy.deepcopy(terms.get("windows") or [])}
    if terms.get("ref"):
        t1["ref"] = terms["ref"]
    return t1, mapped, cures


def validate(terms: dict, plan: dict) -> dict:
    if not isinstance(terms, dict) or terms.get("schema") != SCHEMA2:
        raise DeltaRefusal(C, f"not a {SCHEMA2} statement")
    _basis(terms, "these terms", required=True)
    acts = {a["id"]: a for a in plan.get("actions") or []}; facs = {f["id"] for f in plan.get("facilities") or []}; insts = {i["id"] for i in plan.get("instruments") or []}
    for i, v in (terms.get("instruments") or {}).items():
        src = v.get("principal_source")
        if src is not None and not ((src.get("facility") in facs) ^ (src.get("instrument") in insts)):
            raise DeltaRefusal(C, f"instrument {i}: its principal is one facility or one instrument of this plan")
        it = v.get("interest")
        if it is not None:
            if src is None:
                raise DeltaRefusal(C, f"instrument {i}: interest needs its principal (a facility or an instrument of this plan)")
            if it.get("day_count") not in DAY_COUNTS:
                raise DeltaRefusal(C, f"instrument {i}: state the day count ({', '.join(DAY_COUNTS)}); none is assumed")
            if not it.get("rates") or len(it["rates"]) > MAX_RATES or len(it.get("pay_dates") or []) > MAX_PAY_DATES:
                raise DeltaRefusal("DEBT_TERMS_LIMIT", f"instrument {i}: 1 to {MAX_RATES} rate periods and at most {MAX_PAY_DATES} payment dates")
            if it.get("cash_run", "REPORT_ONLY") not in ("REPORT_ONLY", "ADD_AS_PAYMENTS"):
                raise DeltaRefusal(C, f"instrument {i}: interest is REPORT_ONLY or ADD_AS_PAYMENTS")
            _basis(it, f"instrument {i} interest")
            if it.get("payment_rounding") is not None:
                round_amount(Fr(1, 3), it["payment_rounding"])
        cf = v.get("commitment_fee")
        if cf is not None:
            if not (src or {}).get("facility"):
                raise DeltaRefusal(C, f"instrument {i}: a commitment fee applies to the undrawn availability of a facility")
            if cf.get("day_count") not in DAY_COUNTS:
                raise DeltaRefusal(C, f"instrument {i}: state the commitment fee's day count")
            _dec(cf.get("rate"), f"instrument {i} commitment fee rate"); _basis(cf, f"instrument {i} commitment fee")
        for lg in v.get("legal") or []:
            if lg.get("kind") not in LEGAL_KINDS or not str(lg.get("text") or "").strip():
                raise DeltaRefusal(C, f"instrument {i}: a legal term is one of {', '.join(LEGAL_KINDS)} with its words")
            _basis(lg, f"instrument {i} {lg.get('kind')}", required=True)
    for u in terms.get("unsupported") or []:
        if not str(u.get("term") or "").strip():
            raise DeltaRefusal(C, "name each unsupported term")
        _basis(u, f"term {u.get('term')}", required=True)
    if terms.get("concentration_threshold") is not None:
        th = _dec(terms["concentration_threshold"], "concentration threshold", positive=True)
        if th > 1:
            raise DeltaRefusal(C, "the concentration threshold is a share from above 0 to 1")
    for c in terms.get("conditional_draws") or []:
        if c.get("action") not in acts:
            raise DeltaRefusal(C, "a conditional draw names an action of this plan")
    return terms


# ---------------------------------------------------------------- the /2 reading
def _interest(plan, terms) -> dict:
    out = {}
    hz = plan.get("horizon_end"); op = (plan.get("opening") or {}).get("as_of")
    for i, v in sorted((terms.get("instruments") or {}).items()):
        src = v.get("principal_source") or {}; it = v.get("interest"); cf = v.get("commitment_fee")
        if not (it or cf):
            continue
        row = {"principal_source": src}
        if src.get("facility"):
            tl = _facility_timeline(plan, src["facility"])
            row["drawn_vs_available"] = {"principal_start": fs(tl["start"]), "available_start": fs(tl["available_start"]),
                                         "changes": [{"date": d_, "kind": k, "action": a, "principal_change": fs(x)} for d_, x, a, k in tl["changes"]],
                                         "available_changes": [{"date": d_, "available_after": fs(x)} for d_, x in tl["available"]], "expiry": tl["expiry"],
                                         "not_run": [{"action": r_["action"], "state": r_["state"], "reason": r_.get("reason") or r_.get("code")} for r_ in tl["rows"] if r_.get("state") != "OK"]}
            tls = [{"scenario": None, "start": tl["start"], "changes": tl["changes"]}]
        else:
            tls = _instrument_timelines(plan, src["instrument"])
        if it:
            s, e = it.get("start") or op, it.get("end") or hz
            per = []
            for t_ in tls:
                per.append({"scenario": t_["scenario"], **accrue(start=s, end=e, principal_start=t_["start"], principal_changes=t_["changes"], rates=it["rates"], day_count=it["day_count"], pay_dates=it.get("pay_dates") or [])})
            same = all(json_eq(p_, per[0]) for p_ in per)
            row["interest"] = {"basis": it.get("basis") or terms["basis"], "ref": it.get("ref") or (terms.get("ref") if not it.get("basis") else None), "cash_run": it.get("cash_run", "REPORT_ONLY"),
                               "payment_rounding": it.get("payment_rounding"), "scenario_dependent": not same, "accrual": per[0] if same else None, "by_scenario": None if same else per}
            if same:
                for p_ in row["interest"]["accrual"]["payments"]:
                    s_, ex = round_amount(_fr(p_["amount"]), it.get("payment_rounding"))
                    p_["payment_amount"] = s_; p_["payment_exact"] = ex
        if cf:
            if not src.get("facility"):
                continue
            tl = _facility_timeline(plan, src["facility"])
            if tl["available_start"] is None:
                row["commitment_fee"] = {"state": "NOT_COMPUTED", "reason": "CAPACITY_NOT_STATED"}
            else:
                ends = [x for x in (cf.get("end") or hz, tl["expiry"]) if x]
                if not ends:
                    raise DeltaRefusal(C, f"instrument {i}: state when the commitment fee stops (an end date, the plan horizon or the facility expiry)")
                s = cf.get("start") or op; e = min(ends)
                ch = []; prev = tl["available_start"]
                for d_, a_ in tl["available"]:
                    ch.append((d_, a_ - prev)); prev = a_
                row["commitment_fee"] = {"basis": cf.get("basis") or terms["basis"], "on": "UNDRAWN_AVAILABILITY",
                                         **accrue(start=s, end=e, principal_start=tl["available_start"], principal_changes=ch, rates=[{"from": s, "rate": cf["rate"]}], day_count=cf["day_count"], pay_dates=cf.get("pay_dates") or [])}
        out[i] = row
    return out


def json_eq(a, b) -> bool:
    ka = {k: v for k, v in a.items() if k != "scenario"}; kb = {k: v for k, v in b.items() if k != "scenario"}
    return w.digest(ka) == w.digest(kb)


def _with_interest(plan, terms, interest) -> tuple:
    """A copy of the plan with the stated interest payments listed (ADD_AS_PAYMENTS), or (None, reasons)."""
    adds, refused = [], []
    listed_on = {x["on"] for x in FP._interest_items(plan)}
    for i, row in sorted(interest.items()):
        it = row.get("interest")
        if not it or it["cash_run"] != "ADD_AS_PAYMENTS":
            continue
        on = row["principal_source"].get("facility") or row["principal_source"].get("instrument")
        if on in listed_on:
            raise DeltaRefusal(C, f"instrument {i}: the plan already lists interest for {on}; adding the stated interest would count it twice")
        if it["scenario_dependent"]:
            refused.append({"instrument": i, "reason": "INTEREST_SCENARIO_DEPENDENT"}); continue
        use = next((o.get("use") for o in plan.get("obligations") or [] if o["id"] in (terms["instruments"][i].get("obligations") or [])), None) or "debt"
        for n, p_ in enumerate(it["accrual"]["payments"], 1):
            if p_["payment_amount"] is None:
                refused.append({"instrument": i, "date": p_["date"], "exact": p_["amount"], "reason": "INTEREST_ROUNDING_NOT_STATED"}); continue
            if D(p_["payment_amount"]) == 0:
                continue
            ob = {"id": f"INT-{i}-{n}", "date": p_["date"], "amount": p_["payment_amount"], "use": use, "label": f"Interest {i} (stated terms)", "origin": "SOURCE" if it["basis"] == "SOURCE" else "ASSUMPTION"}
            if it["basis"] == "SOURCE":
                ob["ref"] = it.get("ref") or terms.get("ref")
            adds.append(ob)
    if refused:
        return None, refused, adds
    if not adds:
        return None, [], []
    p2 = copy.deepcopy(plan); ids = {x["id"] for c in ("obligations", "receipts", "actions", "facilities", "instruments") for x in p2.get(c) or []}
    if ids & {a["id"] for a in adds}:
        raise DeltaRefusal(C, "an interest payment id would repeat an id of this plan")
    p2["obligations"] = list(p2.get("obligations") or []) + adds
    return p2, [], adds


def _events(c, trig, terms, *, exact: bool = False) -> list:
    """exact=True (R03-52 xd, XD-SPLIT-03): a consequence is read allocation-aware (debtterms.exact_reading): a payment the tested rules leave
    short but a split of the eligible cash pays is NOT_DETERMINED (ALLOCATION_DEPENDENT), never a missed payment. exact=False is the R03-51
    event list, kept only for the saved-reading digest."""
    hyp = bool(c["choices"]) or terms["basis"] == "ASSUMPTION"; ev = []
    for tid, f in sorted(c["triggers"].items()):
        t = trig[tid]; k = t["on"]["kind"]
        if tid.startswith("AV-"):
            continue
        if f["state"] == "FIRED":
            ev.append({"class": "MISSED_PAYMENT" if k == "MISSED_PAYMENT" else "COVENANT_NOTICE", "date": f["date"], "trigger": tid, "instrument": t["instrument"], "kind": k,
                       **({"obligation": t["on"]["obligation"]} if k == "MISSED_PAYMENT" else {}), "hypothetical": hyp})
        elif f["reason"] in ("CURED_STATED", "CURED_IN_GRACE"):
            ev.append({"class": "CURED", "date": None, "trigger": tid, "instrument": t["instrument"], "kind": k, "how": f["reason"], "hypothetical": hyp})
        elif f["state"] == "DEPENDS":
            ev.append({"class": "NOT_DETERMINED", "date": None, "trigger": tid, "instrument": t["instrument"], "kind": k, "why": f["reason"], "hypothetical": hyp})
    for i, a in sorted(c["accelerated"].items()):
        ev.append({"class": "ACCELERATION", "date": a["effective"], "instrument": i, "path": a["path"], "hypothetical": hyp})
    for d_ in c["draws_removed"]:
        ev.append({"class": "DRAW_UNAVAILABLE", "date": None, "action": d_["action"], "because": d_["trigger"], "hypothetical": hyp})
    for oid, v in sorted(((c.get("exact") or {}).get("changed_vs_plan", c["changed_vs_plan"]) if exact else c["changed_vs_plan"]).items()):
        if v["counterfactual"] == DT.ALLOCATION_DEPENDENT:
            ev.append({"class": "NOT_DETERMINED", "date": None, "obligation": oid, "consequence": True, "why": DT.ALLOCATION_DEPENDENT, "state": v["counterfactual"], "hypothetical": hyp})
        elif v["counterfactual"] != "PAID":
            ev.append({"class": "MISSED_PAYMENT", "date": None, "obligation": oid, "consequence": True, "state": v["counterfactual"], "hypothetical": hyp})
    rank = {"MISSED_PAYMENT": 0, "COVENANT_NOTICE": 0, "CURED": 1, "NOT_DETERMINED": 1, "ACCELERATION": 2, "DRAW_UNAVAILABLE": 3}
    return sorted(ev, key=lambda x: (x["date"] or "9999-99-99", 4 if x.get("consequence") else rank[x["class"]], str(x.get("trigger") or x.get("instrument") or x.get("obligation") or x.get("action"))))


def _concentration(buckets, threshold):
    tot = {}
    for b in buckets:
        tot[b["currency"]] = tot.get(b["currency"], Fr(0)) + _fr(b["amount"])
    out = []
    for b in buckets:
        sh = _fr(b["amount"]) / tot[b["currency"]] if tot[b["currency"]] else None
        out.append(dict(b, share=fs(sh), concentrated=(threshold is not None and sh is not None and sh >= threshold)))
    return out


def _legal(terms) -> list:
    out = []
    for i, v in sorted((terms.get("instruments") or {}).items()):
        for lg in v.get("legal") or []:
            out.append({"instrument": i, "kind": lg["kind"], "text": lg["text"], "basis": lg["basis"], "ref": lg.get("ref"), "applied": False,
                        "why_not_applied": "recorded with its basis; the cash engine pays listed payments by date and stated order: ranking, guarantees, recourse and security change who may be paid from what in an enforcement or insolvency, which this reading does not model"})
    return out


def _unsupported(terms) -> list:
    out = []
    for u in terms.get("unsupported") or []:
        key = str(u["term"]).strip().upper().replace(" ", "_").replace("-", "_")
        out.append({"term": u["term"], "basis": u["basis"], "ref": u.get("ref"), "known_as": UNSUPPORTED_WORDS.get(key), "applied": False,
                    "explanation": (f"{UNSUPPORTED_WORDS[key]} is not modelled: no amount, date or state is computed from it; every result here excludes it" if key in UNSUPPORTED_WORDS
                                    else "a term this build does not recognise: named and kept, never interpreted; every result here excludes it")})
    return out


def run(plan: dict, terms: dict) -> dict:
    """The /2 reading of stated terms over one plan (version). Read only: the plan, its result and its fingerprint are unchanged."""
    validate(terms, plan)
    base_res = FP.run(plan)
    t1, mapped, cures = _to_v1(terms, plan, base_res)
    interest = _interest(plan, terms)
    p2, int_refused, adds = _with_interest(plan, terms, interest)
    read_on = p2 if p2 is not None else plan
    r1 = DT.run(read_on, t1)
    trig = {t["id"]: t for t in t1["triggers"]}
    th = _fr(terms["concentration_threshold"]) if terms.get("concentration_threshold") is not None else None
    from v9.delta import fxsurface as FXS                                     # R03-49 wx: the plan's stated rates; an unusable rate withholds the cash reading
    fxc = FXS.context(plan, base_res)

    def assemble(r1, exact):
        cfs = []
        for n, c in enumerate(r1["counterfactuals"], 1):
            ch = {(k.replace("event:AV-", "available:") if k.startswith("event:AV-") else k): (({"TRUE": "FALSE", "FALSE": "TRUE"}[v]) if k.startswith("event:AV-") else v) for k, v in c["choices"].items()}
            cfs.append({"n": n, "choices": ch, "hypothetical": bool(ch) or terms["basis"] == "ASSUMPTION", "events": _events(c, trig, terms, exact=exact), "first_shortfall": c["first_shortfall"],
                        "obligation_states": c["obligation_states"], "changed_vs_plan": c["changed_vs_plan"], "reserve_breaches": c["reserve_breaches"], "moved": c["moved"],
                        "accelerated": c["accelerated"], "draws_removed": c["draws_removed"], "circular_links": c["circular_links"],
                        "concentration": _concentration(c["buckets"], th), "result_digest": c["result_digest"]})
        observed = [{"class": "MISSED_PAYMENT", "obligation": oid, "date": next((o["date"] for o in read_on["obligations"] if o["id"] == oid), None), "in": "PLAN_AS_READ", "hypothetical": False}
                    for oid in r1["observed_missed_payments"]]
        unknown = [u.replace("event:AV-", "available:") for u in r1["unknown"]]
        out = {"schema": RESULT2, "terms_schema": SCHEMA2, "basis": terms["basis"], "ref": terms.get("ref"), "derived": True,
               "plan": {"result_digest": base_res["result_digest"], "first_shortfall": DT._first_short(base_res), "obligation_states": base_res["obligation_states"]},
               "with_interest": ({"added_payments": adds, "result_digest": r1["plan"]["result_digest"], "first_shortfall": r1["plan"]["first_shortfall"], "obligation_states": r1["plan"]["obligation_states"]} if p2 is not None else None),
               "interest_not_added": int_refused, "interest": interest, "mapped_v2": mapped, "computed_cures": cures,
               "observed_missed_payments": observed, "covenant_headroom_min_cash": r1["covenant_headroom_min_cash"], "counterfactuals": cfs, "unknown": unknown,
               "concentration": {"threshold": fs(th), "plan": _concentration(r1["buckets"]["plan"], th)}, "conditional_funding": r1["buckets"]["conditional_funding"],
               "legal_terms": _legal(terms), "unsupported_terms": _unsupported(terms),
               "limits": ["interest is computed on the plan's stated principal timeline; an acceleration does not recompute it",
                          "legal terms are recorded with their basis and not applied to the cash arithmetic",
                          "counterfactual readings of stated terms only: not a legal interpretation, not a forecast; guarantees are never assumed"]}
        if fxc:
            out["fx"] = fxc
        if FXS.withheld(fxc):
            out["withheld"] = {"codes": FXS.codes(fxc), "items": [b["item"] for b in fxc["blocked"]], "counterfactuals": len(cfs),
                               "why": "an item in another currency has no usable rate: shortfalls, missed payments, covenant headroom and counterfactual events computed without it are not results"}
            out["plan"]["first_shortfall"] = None; out["observed_missed_payments"] = []; out["covenant_headroom_min_cash"] = None; out["counterfactuals"] = []
            if out.get("with_interest"):
                out["with_interest"] = dict(out["with_interest"], first_shortfall=None)
        return out
    # R03-52 xd (XD-GRACE-01, XD-SPLIT-03): the reading shown is the allocation-aware one; reading_digest stays the digest of the R03-51 reading
    # (a grace period read on the raw state, consequences on the raw states) so terms saved before replay to the same digest; every difference
    # is listed in `corrections` (the R03-51 events beside the events now), never silently.
    grace_fix = any(f["reason"].endswith("_IN_GRACE") for c in r1["counterfactuals"] for f in c["triggers"].values())
    old = assemble(DT.run(read_on, t1, r0351=True) if grace_fix else r1, False)
    out = assemble(r1, True)
    out["reading_digest"] = w.digest(old)
    corr = [{"counterfactual": a["n"], "r0351": a["events"], "now": b["events"]} for a, b in itertools.zip_longest(old["counterfactuals"], out["counterfactuals"], fillvalue={"n": None, "events": []})
            if a["events"] != b["events"]]
    if corr:
        out["corrections"] = corr
    known = {"id", "instrument", "on", "grace_days", "accelerates", "cure", "cure_days"}                  # R03-52 xd (XD-NOTICE-06): a stated term this
    na = [{"trigger": t.get("id"), "term": k, "value": t[k]} for t in terms.get("triggers") or [] for k in sorted(t) if k not in known]   # reading does not apply is named,
    if na:                                                                                                # never dropped silently (R03-49..51 dropped "notice")
        out["terms_not_applied"] = na
    out["allocation_exact"] = None if out.get("withheld") else {                                          # R03-52 xd (XD-SPLIT-02..04): after the digest
        "plan": DT.exact_reading(plan, base_res), "with_interest": r1["plan_exact"] if p2 is not None else None,
        "counterfactuals": [c["exact"] for c in r1["counterfactuals"]]}
    # R03-50 wf (E): the unpaid amounts of the first unpaid payments, for display only. Added AFTER reading_digest so that saved terms replay
    # exactly as before (the digest covers the R03-49 reading unchanged); recomputed on every run from the same engine results.
    wi_first = (out.get("with_interest") or {}).get("first_shortfall")
    out["first_unpaid"] = {"plan": DT.unpaid_when_due(base_res, out["plan"]["first_shortfall"]["obligation"], plan) if out["plan"]["first_shortfall"] else None,
                           "with_interest": r1["plan"].get("first_shortfall_unpaid") if wi_first else None}
    out["min_cash_definition"] = [] if out.get("withheld") else DT.min_cash_measures(base_res, t1)          # R03-51 xd (XD-DEBT-02): after the digest
    return out


# ---------------------------------------------------------------- saved terms (NOTE yuclaw.plan-financing-terms/1)
def terms_digest(debt, dilution) -> str:
    return w.digest({"debt": debt, "dilution": dilution})


def readings(plan: dict, debt, dilution) -> dict:
    from v9.delta import warrants as WR
    out = {}
    if debt is not None:
        out["debt"] = run(plan, debt)
    if dilution is not None:
        out["dilution"] = WR.reading(dilution, plan)
    return out


def compose(plan_rec: dict, debt, dilution) -> tuple:
    if debt is None and dilution is None:
        raise DeltaRefusal(C, "state debt terms or dilution terms to save; nothing was saved")
    plan = FP.plan_body(plan_rec); rd = readings(plan, debt, dilution)
    body = {"schema": SAVED_SCHEMA, "project": plan_rec["body"].get("project"), "plan": {"id": plan_rec["id"], "rev": plan_rec["revision"], "digest": FP.digest(plan), "fin_digest": FP.fin_digest(plan)},
            "debt": copy.deepcopy(debt), "dilution": copy.deepcopy(dilution), "terms_digest": terms_digest(debt, dilution),
            "reading_digest": {k: v.get("reading_digest") for k, v in sorted(rd.items())}, "fictional": bool(plan.get("fictional")),
            "statement": "stated financing terms of one plan version and the digests of their readings; the plan itself is unchanged; recomputed on every reading, never trusted as stored"}
    return body, rd


def token(plan_rec, debt, dilution, target) -> str:
    plan = FP.plan_body(plan_rec)
    return w.digest({"schema": TOKEN_SCHEMA, "plan": {"id": plan_rec["id"], "rev": plan_rec["revision"], "digest": FP.digest(plan)}, "terms_digest": terms_digest(debt, dilution),
                     "target": {"id": target["id"], "revision": target["revision"]} if target else None})


def saved_index(desk) -> dict:
    """{plan id: its current saved terms record}, one read of the store (for scans over many plans)."""
    out = {}
    for r_ in R.ResearchStore(desk.root).current("NOTE"):
        if (r_["body"] or {}).get("schema") == SAVED_SCHEMA:
            k = (r_["body"].get("plan") or {}).get("id"); cur = out.get(k)
            if cur is None or (r_["created_at"] if r_.get("created_at") else "", r_["id"]) > (cur["created_at"] if cur.get("created_at") else "", cur["id"]):
                out[k] = r_
    return out


def saved_for(desk, plan_id: str) -> dict | None:
    """The current saved terms record of a plan (any pinned revision), or None."""
    rs = [r_ for r_ in R.ResearchStore(desk.root).current("NOTE") if (r_["body"] or {}).get("schema") == SAVED_SCHEMA and (r_["body"].get("plan") or {}).get("id") == plan_id]
    return max(rs, key=lambda r_: (r_["created_at"] if r_.get("created_at") else "", r_["id"])) if rs else None


def preview(desk, plan_rec, debt, dilution) -> dict:
    """The readings and a token; writes nothing."""
    body, rd = compose(plan_rec, debt, dilution); tgt = saved_for(desk, plan_rec["id"])
    return {"body": body, "readings": rd, "target": {"id": tgt["id"], "revision": tgt["revision"]} if tgt else None, "token": token(plan_rec, debt, dilution, tgt)}


def save(desk, plan_rec: dict, debt, dilution, tok: str, *, target_rev: int | None = None) -> dict:
    st = R.ResearchStore(desk.root)
    latest_plan = st.history(plan_rec["id"])[-1]
    if latest_plan["revision"] != plan_rec["revision"]:
        raise DeltaRefusal("FTERMS_STALE_PLAN", f"{plan_rec['id']} has a newer revision ({latest_plan['revision']}) than the one these terms were previewed on ({plan_rec['revision']}); nothing was saved")
    body, _rd = compose(plan_rec, debt, dilution)
    cur = saved_for(desk, plan_rec["id"])
    if cur is not None and target_rev is not None and cur["revision"] != target_rev:
        if cur["body"].get("terms_digest") == body["terms_digest"] and cur["body"]["plan"] == body["plan"]:
            return cur                                                        # the same confirmation submitted twice: the record it made
        raise DeltaRefusal("FTERMS_STALE_TARGET", f"the saved terms {cur['id']} have a newer revision ({cur['revision']}) than the one this preview replaces ({target_rev}); nothing was saved")
    if cur is not None and target_rev is None:
        if cur["body"].get("terms_digest") == body["terms_digest"] and cur["body"]["plan"] == body["plan"]:
            return cur
        raise DeltaRefusal("FTERMS_STALE_TARGET", f"terms {cur['id']} were saved for this plan after this preview; preview again (nothing was saved)")
    tgt = {"id": cur["id"], "revision": cur["revision"]} if (cur is not None and target_rev is not None) else None
    if tok != token(plan_rec, debt, dilution, tgt):
        raise DeltaRefusal("FTERMS_STALE_PREVIEW", "the preview does not match these terms, this plan version or the saved terms it replaces; preview again (nothing was saved)")
    if cur is not None and cur["body"].get("terms_digest") == body["terms_digest"] and cur["body"]["plan"] == body["plan"]:
        return cur
    return st.save("NOTE", body, parent=cur if tgt else None, name=f'Financing terms: {plan_rec.get("name") or plan_rec["id"]} v{plan_rec["revision"]}')


def replay(desk, rec: dict, plan_body: dict | None = None) -> dict:
    """Recompute both readings from the pinned plan version and compare with the saved digests (a saved reading is never trusted)."""
    b = rec["body"]
    if plan_body is None:
        try:
            pr = R.ResearchStore(desk.root).get(b["plan"]["id"], b["plan"]["rev"])
        except DeltaRefusal as exc:
            return {"state": "NOT_REPRODUCIBLE", "code": exc.code}
        plan_body = FP.plan_body(pr)
    if FP.fin_digest(plan_body) != b["plan"].get("fin_digest"):
        return {"state": "NOT_REPRODUCIBLE_PLAN_MISMATCH"}
    if terms_digest(b.get("debt"), b.get("dilution")) != b.get("terms_digest"):
        return {"state": "NOT_REPRODUCED", "why": "TERMS_DIGEST"}
    try:
        rd = readings(plan_body, b.get("debt"), b.get("dilution"))
    except DeltaRefusal as exc:
        return {"state": "NOT_REPRODUCED", "code": exc.code}
    got = {k: v.get("reading_digest") for k, v in sorted(rd.items())}
    out = {"state": "REPRODUCED" if got == b.get("reading_digest") else "NOT_REPRODUCED", "reading_digest": got}
    if "dilution" in rd:                                                       # DC06e: a blocked total is NOT_DETERMINED, never 0, wherever it is shown
        out["dilution_totals"] = [{"price": a["price"], "method": a.get("warrant_method"), "new_shares": a["new_shares"] if a["state"] == "DETERMINED" else "NOT_DETERMINED"} for a in rd["dilution"]["aggregate"]]
        out["potential_total"] = "UNBOUNDED" if rd["dilution"]["potential_unbounded"] else rd["dilution"]["potential_total"]
    return out


def staleness(desk, rec: dict) -> dict | None:
    """A saved terms record pinned to an earlier plan revision says so (never silently re-read on the newer version)."""
    st = R.ResearchStore(desk.root); pid_ = rec["body"]["plan"]["id"]; latest = st.history(pid_)[-1]["revision"]
    return {"pinned": rec["body"]["plan"]["rev"], "latest": latest} if latest != rec["body"]["plan"]["rev"] else None
