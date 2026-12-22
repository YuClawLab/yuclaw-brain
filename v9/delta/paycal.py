"""Draft payment calendars (V10 R03-13 W5). A typed list of dated receipts, payments and transfers over named accounts, expanded under stated rules and run through the existing dated ledger (cashtrace).
A recurrence is a modeling assumption unless the source gives the schedule: it is shown expanded before use. No FX, release or financing is assumed: a cross-currency item needs a dated rate; a release with no known date cannot fund a payment. Same-day order is tested both ways unless a source fixes it."""
from __future__ import annotations

import calendar as _cal
import copy
import itertools
from datetime import date
from decimal import Decimal as D

from v9.delta import cashtrace as CT, research as R, schedules as SC, workspace as w
from v9.delta.contracts import DeltaRefusal
from v9.delta.textsafe import non_ascii_digit as _nad, has_suspicious as _sus

SCHEMA = "yuclaw.payment-calendar/1"
SCHEMA_EXACT = "yuclaw.payment-calendar/2"       # R03-34 W03: the exact successor: the run, every per-order simulation, shortfalls, balances, slack, status, same-day
                                                # permutations, financing comparisons/traces/recovery/witnesses on it are exact (yuclaw.calc-precision/exact-1);
                                                # a value with no terminating decimal (e.g. a 30/360 coupon or an FX quotient) abstains (CALC_PRECISION); never rounded
SCHEMA_QUOTED = "yuclaw.payment-calendar/3"      # R03-40 wc (R0340-WC-P1): the /2 exact rules + an item rate quoted 'from_per_to' (item currency per calendar
                                                # currency, divided) is honoured. A NEW save that needs that quotation is written as /3 so that builds which
                                                # ignore fx.convention (R03-37C and earlier multiply) refuse it instead of answering; readings identical to /2
SCHEMA_OPENING_FX = "yuclaw.payment-calendar/4"  # R03-48 wf (XF1-PAYCAL-ACCT-CCY-01, owner choice CAL-OPENING-FX option A, OPT-IN only): the /3 exact rules +
                                                # an account stated in another currency than the calendar's carries a dated opening rate ('opening_fx':
                                                # rate, rate_date, rate_source, convention) and its opening is CONVERTED exactly; without that rate the
                                                # calendar is refused (FX_UNAVAILABLE), never counted 1:1. An item paid into or out of such an account states
                                                # its own currency. Never written unless the author chooses /4; /1-/3 keep their recorded reading
                                                # (opening counted as calendar currency, disclosed ACCOUNT_CURRENCY_NOT_CONVERTED); builds before R03-48 refuse /4.
SCHEMAS = (SCHEMA, SCHEMA_EXACT, SCHEMA_QUOTED, SCHEMA_OPENING_FX)
NEW_CALENDAR_SCHEMA = SCHEMA_EXACT                # a newly authored calendar (save() writes /3 when it needs the quotation); /4 only by explicit choice


def calendar_exact(cal) -> bool:
    return isinstance(cal, dict) and cal.get("schema") in (SCHEMA_EXACT, SCHEMA_QUOTED, SCHEMA_OPENING_FX)


def converts_openings(cal) -> bool:
    """R03-48 wf: True for payment-calendar/4 (account openings in another currency are converted with their stated dated rate)."""
    return isinstance(cal, dict) and cal.get("schema") == SCHEMA_OPENING_FX


def foreign_accounts(cal) -> list:
    """The accounts stated in another currency than the calendar's."""
    ccy = (cal or {}).get("currency")
    return [a for a in (cal or {}).get("accounts") or [] if isinstance(a, dict) and a.get("currency") not in (None, "", ccy)]


def opening_conversion(cal: dict, a: dict) -> dict | None:
    """R03-48 wf (/4 only): the exact conversion of one foreign-currency account opening into the calendar currency (schedules.fx_convert,
    the same rule as an item: to_per_from multiplies, from_per_to divides). None for a same-currency account or a /1-/3 calendar."""
    if not converts_openings(cal) or a.get("currency") in (None, "", cal.get("currency")):
        return None
    f = a.get("opening_fx") or {}
    return SC.fx_convert(format(_amount(a.get("opening"), f'{a["key"]}.opening'), "f"), a["currency"], cal["currency"], rate=f.get("rate"), rate_date=f.get("rate_date"),
                         rate_source=f.get("rate_source"), convention=f.get("convention"))


def needs_quotation_contract(cal) -> list:
    """R03-40 wc: the ids of cross-currency items whose rate is quoted 'from_per_to' (divided): such a calendar is saved as payment-calendar/3."""
    ccy = (cal or {}).get("currency")
    return [i.get("id") for i in (cal or {}).get("items") or [] if isinstance(i, dict) and (i.get("currency") or ccy) != ccy and isinstance(i.get("fx"), dict) and i["fx"].get("convention") == "from_per_to"]


QUOTATION_HONOURED_SINCE = "R03-38"               # R03-38 W02: before it, every build multiplied a rate whatever fx.convention said


def undeclared_quotation(cal) -> list:
    """R03-41 wa: the items of a payment-calendar/1 or /2 whose rate is stated 'from_per_to'. Neither format declares the quotation, so the
    same saved bytes were multiplied by every build before R03-38 and are divided (as stated) since then: no build version is recorded in the
    calendar, and no migration record exists. Empty for /3 (declared) and for calendars without such an item."""
    if not isinstance(cal, dict) or cal.get("schema") not in (SCHEMA, SCHEMA_EXACT):
        return []
    return needs_quotation_contract(cal)


def quotation_history(cal) -> dict | None:
    """R03-41 wa: for a calendar with an undeclared 'from_per_to' quotation, the current reading (as stated: divided) and, as HISTORY ONLY, the
    reading a build before R03-38 gave the same saved bytes (the statement ignored: multiplied). The historical reading is never a current
    answer; nothing is saved or changed; the explicit migration is a new revision under payment-calendar/3."""
    ids = undeclared_quotation(cal)
    if not ids:
        return None
    old = copy.deepcopy(cal)
    for i in old["items"]:
        if i.get("id") in ids:
            i["fx"] = dict(i["fx"], convention=FX_CONVENTIONS[0])

    def pick(c):
        try:
            r = run(c); wo = r["worst"]
        except DeltaRefusal as exc:
            return {"refused": exc.code, "reason": str(exc)}
        return {"status": r["status"], "slack": wo.get("slack"), "first_failure": wo.get("first_failure"), "end_total": wo.get("end_total"), "result_digest": r["result"]["result_digest"]}
    cur, hist = pick(cal), pick(old)
    return {"state": "QUOTATION_NOT_DECLARED_BY_FORMAT", "schema": cal["schema"], "items": ids, "current": cur, "before_r03_38": hist,
            "history_is_current_answer": False, "changed": cur != hist, "explicit_migration_to": SCHEMA_QUOTED}


def by_calendar(fn):
    """Run fn(cal, ...) under the calendar's contract: payment-calendar/2 exact (an inexact operation refuses with CALC_PRECISION; nothing is
    rounded), payment-calendar/1 under its recorded 6-decimal serialization."""
    import functools

    @functools.wraps(fn)
    def inner(cal, *a, **k):
        if not calendar_exact(cal) or w.exact_active():
            return fn(cal, *a, **k)
        try:
            with w.exact_calc():
                return fn(cal, *a, **k)
        except ArithmeticError:
            raise DeltaRefusal("CALC_PRECISION", "an amount in this calculation (e.g. a coupon or a currency conversion) has no terminating decimal; under the exact calendar contract nothing is rounded, so no answer is given") from None
    return inner
MAX_EVENTS, MAX_MONTHS = 200, 36
KINDS = ("receipt", "payment", "transfer")
STATUSES = ("DISCLOSED", "ASSUMED", "POLICY")
FREQS = {"monthly": 1, "quarterly": 3}
MAX_PERMUTATIONS = 120
RESTRICTED = ("CONTRACT", "SOURCE_DISCLOSED")
FX_CONVENTIONS = ("to_per_from", "from_per_to")     # schedules.fx_convert: calendar currency per item currency (multiply), or item currency per calendar currency (divide)


def _date(s, what="date") -> date:
    try:
        return date.fromisoformat(s)
    except (TypeError, ValueError):
        raise DeltaRefusal("CALENDAR_INPUT", f"{what}: {s!r} is not a date in YYYY-MM-DD form") from None


def _amount(v, what):
    if _nad(str(v)) or _sus(str(v)):                                         # R03-17a: ASCII digits only; no invisible character in an amount
        raise DeltaRefusal("CALENDAR_INPUT", f"{what}: write the number with ASCII digits 0-9")
    try:
        d = D(str(v))
    except Exception:
        raise DeltaRefusal("CALENDAR_INPUT", f"{what}: {v!r} is not a number") from None
    if not d.is_finite():
        raise DeltaRefusal("CALENDAR_INPUT", f"{what}: {v!r} is not finite")
    return d


def _fx_inputs(i: dict, amt) -> None:
    """R0338-IR-07: the converted amount and the stated rate are checked here, in the form the conversion accepts (a decimal with at most 12
    fraction digits, no exponent), so a rate such as 1.3612345678901234 is a typed CALENDAR_INPUT refusal before anything runs, never an
    untyped error during the run. A missing rate keeps its own refusal (FX_RATE_REQUIRED) at conversion."""
    from v3.receipts.contracts import ContractError
    from v8.workbench import money
    f = i["fx"]
    for v, what in ((format(amt, "f"), "amount"), (f.get("rate"), "rate")):
        if v is None:
            continue
        try:
            money.parse_amount(v, what)
        except ContractError:
            raise DeltaRefusal("CALENDAR_INPUT", f"{i['id']}: the {what} {v!r} must be a decimal with at most 12 digits after the point and at most {money.MAX_DIGITS} digits in all, written without an exponent; nothing was converted") from None
    if f.get("rate_date") is not None:
        _date(f["rate_date"], f"{i['id']} rate date")


def validate(cal: dict) -> dict:
    from v9.delta.contracts import require_supported
    require_supported("payment-calendar", cal.get("schema"), "this payment calendar")          # R03-39 W06: before the calendar is run
    if cal.get("schema") not in SCHEMAS:
        raise DeltaRefusal("CALENDAR_INPUT", "not a payment calendar")
    if not cal.get("currency") or not cal.get("unit"):
        raise DeltaRefusal("CALENDAR_INPUT", "declare one currency and unit for the calendar")
    acc = {a["key"]: a for a in cal.get("accounts", [])}
    if not acc:
        raise DeltaRefusal("CALENDAR_INPUT", "a calendar needs at least one account")
    for a in acc.values():
        _amount(a.get("opening"), f'{a["key"]}.opening')
    if converts_openings(cal):                                                   # R03-48 wf: /4 converts a foreign opening; it never counts it 1:1
        for a in foreign_accounts(cal):
            f = a.get("opening_fx")
            if not isinstance(f, dict) or f.get("rate") in (None, "") or not f.get("rate_date") or not f.get("rate_source"):
                raise DeltaRefusal("FX_UNAVAILABLE", f'{a["key"]}: the opening is stated in {a["currency"]}; under payment-calendar/4 it needs a dated rate and its source (opening_fx); nothing is counted without conversion')
            if f.get("convention") not in FX_CONVENTIONS:
                raise DeltaRefusal("CALENDAR_INPUT", f'{a["key"]}: the opening rate must say how it is quoted: {FX_CONVENTIONS[0]} ({cal["currency"]} per {a["currency"]}) or {FX_CONVENTIONS[1]} ({a["currency"]} per {cal["currency"]})')
            _fx_inputs({"id": a["key"], "fx": f}, _amount(a.get("opening"), f'{a["key"]}.opening'))
    seen = set()
    for i in cal.get("items", []):
        if not i.get("id") or i["id"] in seen:
            raise DeltaRefusal("CALENDAR_INPUT", f"item id missing or duplicated: {i.get('id')!r}")
        seen.add(i["id"])
        if i.get("kind") not in KINDS or i.get("status") not in STATUSES:
            raise DeltaRefusal("CALENDAR_INPUT", f"{i['id']}: kind and status must be stated")
        amt = _amount(i.get("amount"), i["id"])
        if amt < 0:
            raise DeltaRefusal("CALENDAR_INPUT", f"{i['id']}: amounts are positive; the kind gives the direction")
        if i["kind"] == "receipt" and i.get("account") not in acc:
            raise DeltaRefusal("CALENDAR_INPUT", f"{i['id']}: receipt needs a declared account")
        if i["kind"] == "payment" and not i.get("use"):
            raise DeltaRefusal("CALENDAR_INPUT", f"{i['id']}: a payment needs a declared use")
        if i["kind"] == "transfer":
            f, t = i.get("from"), i.get("to")
            if f not in acc or t not in acc or f == t:
                raise DeltaRefusal("CALENDAR_INPUT", f"{i['id']}: a transfer needs two different declared accounts")
            if (acc[f].get("currency") or cal["currency"]) != (acc[t].get("currency") or cal["currency"]):
                raise DeltaRefusal("FX_UNAVAILABLE", f"{i['id']}: a transfer between currencies is not supported; no conversion is assumed")
            if acc[f].get("restriction_basis") in RESTRICTED and t not in (acc[f].get("release_to") or []):
                raise DeltaRefusal("TRANSFER_NOT_PERMITTED", f"{i['id']}: {f} is restricted and has no release path to {t}")
        if converts_openings(cal) and not i.get("currency") and any((acc.get(k) or {}).get("currency") not in (None, "", cal["currency"]) for k in (i.get("account"), i.get("from"), i.get("to"))):
            raise DeltaRefusal("CALENDAR_INPUT", f"{i['id']}: it moves cash in an account stated in another currency; under payment-calendar/4 state the item's own currency")
        ccy = i.get("currency") or cal["currency"]
        if ccy != cal["currency"] and not i.get("fx"):
            raise DeltaRefusal("FX_UNAVAILABLE", f"{i['id']}: {ccy} amount in a {cal['currency']} calendar needs a dated rate and its source; nothing is converted silently")
        if ccy != cal["currency"] and (not isinstance(i["fx"], dict) or i["fx"].get("convention", FX_CONVENTIONS[0]) not in FX_CONVENTIONS):
            raise DeltaRefusal("CALENDAR_INPUT", f"{i['id']}: the rate must say how it is quoted: {FX_CONVENTIONS[0]} ({cal['currency']} per {ccy}) or {FX_CONVENTIONS[1]} ({ccy} per {cal['currency']})")   # R03-38 W02
        if ccy != cal["currency"]:
            _fx_inputs(i, amt)
        if i.get("recurrence"):
            if i["recurrence"].get("freq") not in FREQS:
                raise DeltaRefusal("CALENDAR_INPUT", f"{i['id']}: recurrence must be monthly or quarterly")
            if i.get("unknown_prerequisite") or i.get("date") is None:
                raise DeltaRefusal("CALENDAR_INPUT", f"{i['id']}: a recurrence needs a known first date")
        if i.get("date") is not None:
            _date(i["date"], i["id"])
        elif not i.get("unknown_prerequisite"):
            raise DeltaRefusal("CALENDAR_INPUT", f"{i['id']}: a date is required, or say what is unknown about it")
    return cal


def month_add(d: date, months: int, *, end_of_month: bool) -> date:
    y = d.year + (d.month - 1 + months) // 12; m = (d.month - 1 + months) % 12 + 1; last = _cal.monthrange(y, m)[1]
    return date(y, m, last if end_of_month else min(d.day, last))


@by_calendar                                       # R0338-IR-03: expanded under the calendar's own contract wherever it is called (the project export too): an exact
def expand(cal: dict) -> dict:                    # calendar's non-terminating conversion refuses (CALC_PRECISION) instead of a 28-digit rounded amount
    """The events the calendar will use, with every recurrence written out. Rule: an anchor on the last day of its month stays on month ends; otherwise the day is kept and clamped to a shorter month.
    An expanded instance that matches a one-off's caption, date and amount is not added a second time: the one-off stands and the instance is listed under skipped."""
    validate(cal)
    one_offs = {(i.get("label", "").casefold(), i["date"], str(_amount(i["amount"], i["id"]))) for i in cal["items"] if not i.get("recurrence") and i.get("date")}
    events, skipped, unknown = [], [], []
    for i in cal["items"]:
        base = {k: i.get(k) for k in ("kind", "label", "account", "use", "from", "to", "status", "source", "amount", "after")}
        amount = str(_amount(i["amount"], i["id"])); fx = None
        if (i.get("currency") or cal["currency"]) != cal["currency"]:
            f = i["fx"]; conv = SC.fx_convert(format(D(amount), "f"), i["currency"], cal["currency"], rate=f.get("rate"), rate_date=f.get("rate_date"), rate_source=f.get("rate_source"),
                                              convention=f.get("convention") or FX_CONVENTIONS[0])     # R03-38 W02: a stated quotation was ignored (always multiplied)
            amount = conv["value"]; fx = conv
        if i.get("unknown_prerequisite"):
            if i.get("assumed_date"):
                _date(i["assumed_date"], i["id"]); events.append(dict(base, id=i["id"], amount=amount, date=None, assumed_date=i["assumed_date"], unknown_prerequisite=i["unknown_prerequisite"], instance_of=None, assumed_recurrence=False, fx=fx))
            else:
                unknown.append({"id": i["id"], "label": i.get("label"), "amount": amount, "prerequisite": i["unknown_prerequisite"]})
            continue
        if not i.get("recurrence"):
            events.append(dict(base, id=i["id"], amount=amount, date=i["date"], instance_of=None, assumed_recurrence=False, fx=fx)); continue
        r = i["recurrence"]; step = FREQS[r["freq"]]; n = int(r.get("count") or 0)
        if n <= 0:
            raise DeltaRefusal("CALENDAR_INPUT", f'{i["id"]}: state how many times it recurs')
        if (n - 1) * step > MAX_MONTHS:
            raise DeltaRefusal("CALENDAR_LIMIT", f'{i["id"]}: {n} {r["freq"]} instances span more than {MAX_MONTHS} months; nothing was expanded')
        anchor = _date(i["date"]); eom = anchor.day == _cal.monthrange(anchor.year, anchor.month)[1]
        for k in range(n):
            dt = month_add(anchor, k * step, end_of_month=eom).isoformat(); key = (i.get("label", "").casefold(), dt, amount)
            if key in one_offs and not i.get("allow_same_as_one_off"):
                skipped.append({"id": f'{i["id"]}#{k + 1}', "date": dt, "reason": "SAME_CAPTION_DATE_AND_AMOUNT_AS_A_ONE_OFF"}); continue
            events.append(dict(base, id=f'{i["id"]}#{k + 1}', amount=amount, date=dt, instance_of=i["id"], assumed_recurrence=r.get("source_states_schedule") is not True, fx=fx))
    if len(events) > MAX_EVENTS:
        raise DeltaRefusal("CALENDAR_LIMIT", f"{len(events)} events exceed the limit of {MAX_EVENTS}; nothing was run")
    return {"events": events, "skipped": skipped, "unknown_not_simulated": unknown}


def to_ledger(cal: dict, x: dict) -> dict:
    conv = {a["key"]: opening_conversion(cal, a) for a in cal["accounts"]} if converts_openings(cal) else {}     # R03-48 wf: /4 only
    lg = {"schema": CT.LEDGER_SCHEMA, "fictional": bool(cal.get("fictional")), "label": cal.get("label"), "currency": cal["currency"], "unit": cal["unit"], "accounts": [{k: a[k] for k in ("key", "opening", "allowed_uses", "restriction_basis") if k in a} | ({"ref": a["ref"]} if a.get("ref") else {}) | ({"opening": conv[a["key"]]["value"]} if conv.get(a["key"]) else {}) for a in cal["accounts"]],
          "events": [], "allocation_policy": cal.get("allocation_policy") or {}}
    if (cal.get("same_day") or {}).get("declared_order") in CT.ORDERS and (cal.get("same_day") or {}).get("source"):
        lg["same_day_order"] = cal["same_day"]["declared_order"]
    for e in x["events"]:
        lg["events"].append({k: v for k, v in e.items() if k in ("id", "date", "kind", "label", "account", "use", "from", "to", "amount", "after", "unknown_prerequisite", "assumed_date") and v is not None} | ({"date": None} if e.get("unknown_prerequisite") else {}))
    return lg


def _sim_rows(lg, order):
    return CT._simulate(lg, order, frozenset(), {})


def point_value(sim: dict, op: str, threshold: D) -> dict:
    """Over every payment: the eligible balance after it, or minus its shortfall. `slack` is the lowest of those less the threshold. Decimal throughout; nothing is rounded first."""
    vals = []
    for r in sim["rows"]:
        if r["kind"] != "payment":
            continue
        v = -D(r["shortfall"]) if "shortfall" in r else sum((D(r["balances_after"][k]) for k in r["eligible_accounts"]), D(0)) if r["eligible_accounts"] else D(0)
        vals.append((v, r))
    ok = (lambda v: v > threshold) if op == ">" else (lambda v: v >= threshold)
    fail = next((r for v, r in vals if not ok(v)), None)
    low = min((v for v, _r in vals), default=None)
    return {"slack": None if low is None else format(low - threshold, "f"), "holds": fail is None, "first_failure": None if fail is None else {"id": fail["id"], "date": fail["date"], "label": fail.get("label"), "amount": fail["amount"], "shortfall": fail.get("shortfall")}, "end_total": sim["end_total"], "aggregate_end": sim["aggregate_end"]}


@by_calendar
def run(cal: dict, *, op: str = ">=", threshold: str = "0") -> dict:
    x = expand(cal); lg = to_ledger(cal, x); res = CT.ledger(lg, max_events=MAX_EVENTS); thr = D(str(threshold)); orders = res["orders_tested"]
    per = {o: point_value(CT._simulate(lg, o, frozenset(), {}), op, thr) for o in orders}
    states = {o: v["holds"] for o, v in per.items()}
    if all(states.values()):
        status = "HOLDS"
    elif not any(states.values()):
        status = "FAILS"
    else:
        status = "DEPENDS_ON_SAME_DAY_ORDER"
    und = undeclared_quotation(cal)                                              # R03-42 wa (R0341-FX-01): a library response says so too (only when it applies)
    acc = account_currency_not_converted(cal)                                    # R03-44 yc (XF1-PAYCAL-ACCT-CCY-01): so does the account currency
    return {**({"account_currency_not_converted": {"accounts": acc, "reading": "COUNTED_AS_CALENDAR_CURRENCY_WITHOUT_CONVERSION", "valid_answer": "UNKNOWN", "code": "ACCOUNT_CURRENCY_NOT_CONVERTED", "detail": "fxdisclose.input_notes"}} if acc else {}),
            "schema": (cal["schema"] if calendar_exact(cal) else SCHEMA) + "#run", **({"precision": w.PRECISION_EXACT} if calendar_exact(cal) else {}),
            **({"quotation_not_declared": {"items": und, "reading": "AS_STATED_DIVIDED", "before_r03_38": "MULTIPLIED_HISTORY_ONLY_NOT_A_VALID_ANSWER", "writer": "NOT_RECORDED", "detail": "paycal.quotation_history"}} if und else {}), "calendar_digest": digest(cal), "expansion": x, "ledger": lg, "result": res, "by_order": per, "status": status, "orders_tested": orders, "same_day_declared_by_source": res["same_day_order_declared_by_source"], "unknown_releases_in_run": res["unknown_releases"], "unknown_not_simulated": x["unknown_not_simulated"], "condition": {"op": op, "threshold": str(thr)}, "worst": _worst(per)}


@by_calendar
def payment_outcomes(cal: dict) -> dict:
    """R03-43 xf4 (IR43-S4-02): each payment's outcome over the orders the calendar's own run tests (the same simulation as run()):
    {"orders": [...], "payments": [{id, date, state PAID | NOT_PAID | ORDER_DEPENDENT, unpaid: sorted distinct unpaid amounts}], "first_not_paid": id | None}.
    PAID: nothing unpaid in every tested order; NOT_PAID: something unpaid in every tested order; ORDER_DEPENDENT: otherwise. Reads only."""
    r = run(cal); lg = r["ledger"]; orders = r["orders_tested"]; per = {}
    for o in orders:
        for row in CT._simulate(lg, o, frozenset(), {})["rows"]:
            if row.get("kind") == "payment":
                x = per.setdefault(row["id"], {"id": row["id"], "date": row.get("date"), "unpaid": []})
                x["unpaid"].append(D(str(row.get("shortfall") or "0")))
    out = []
    for x in per.values():
        u = x["unpaid"]
        st = "PAID" if all(v == 0 for v in u) else "NOT_PAID" if all(v > 0 for v in u) else "ORDER_DEPENDENT"
        out.append({"id": x["id"], "date": x["date"], "state": st, "unpaid": sorted({format(v.normalize(), "f") if v else "0" for v in u}, key=D)})
    return {"orders": list(orders), "payments": out, "first_not_paid": next((x["id"] for x in out if x["state"] != "PAID"), None)}


@by_calendar
def first_unmet(cal: dict, run_: dict | None = None) -> dict | None:
    """R03-45 zd (order §12): the first payment not met when due, explained from the calendar's own simulation (derived; nothing saved,
    no result or digest changes). In the tested order with the lowest margin (the one the page's first failure comes from):
    date, required amount, cash that may pay it when due (eligible accounts only), paid, shortfall; the cash held that may NOT pay it
    (each account with its permitted uses and restriction basis: the controlling restriction); the same payment in every other tested
    order; and the chronology of the eligible accounts from the opening to the due date (each event that changed them, in run order).
    None when every payment is met in the worst tested order."""
    r = run_ if run_ is not None else run(cal); w_ = r["worst"]; ff = w_.get("first_failure")
    if not ff:
        return None
    lg = r["ledger"]; worst = next(o for o, v in r["by_order"].items() if v is w_ or v == w_)
    sim = CT._simulate(lg, worst, frozenset(), {}); rows = sim["rows"]
    ix = next(n for n, row in enumerate(rows) if row["id"] == ff["id"])
    row = rows[ix]; el = list(row.get("eligible_accounts") or []); acc = {a["key"]: a for a in cal["accounts"]}
    before = {a["key"]: D(str(a["opening"])) for a in lg["accounts"]} if ix == 0 else {k: D(v) for k, v in rows[ix - 1]["balances_after"].items() if v is not None}
    avail = sum((max(before.get(k, D(0)), D(0)) for k in el), D(0))
    held = [{"account": k, "amount": format(v, "f"), "allowed_uses": list(acc.get(k, {}).get("allowed_uses") or []), "restriction_basis": acc.get(k, {}).get("restriction_basis"),
             **({"ref": acc[k]["ref"]} if acc.get(k, {}).get("ref") else {})} for k, v in before.items() if k not in el and v > 0]
    lgo = {a["key"]: D(str(a["opening"])) for a in lg["accounts"]}                  # R03-48 wf: the opening as the run used it (converted under /4)
    chron = [{"date": None, "id": None, "kind": "opening", "change": None, "eligible_after": format(sum((lgo[k] for k in el if k in lgo), D(0)), "f")}]
    prev = {a["key"]: D(str(a["opening"])) for a in lg["accounts"]}
    for rw in rows[:ix + 1]:
        cur = {k: D(v) for k, v in rw["balances_after"].items() if v is not None}
        ch = sum((cur.get(k, D(0)) - prev.get(k, D(0)) for k in el), D(0))
        if ch != 0 or rw is row:
            chron.append({"date": rw["date"], "id": rw["id"], "label": rw.get("label"), "kind": rw["kind"], "change": format(ch, "f"), "eligible_after": format(sum((cur.get(k, D(0)) for k in el), D(0)), "f")})
        prev = cur
    others = {o: (v.get("first_failure") or {}) for o, v in r["by_order"].items() if o != worst}
    other = {o: {"shortfall": next((x.get("shortfall") or "0" for x in CT._simulate(lg, o, frozenset(), {})["rows"] if x["id"] == ff["id"]), None)} for o in others}
    return {"schema": "yuclaw.calendar-first-unmet/1", "derived": True, "order": worst, "id": ff["id"], "label": ff.get("label"), "date": ff["date"], "use": row.get("use"),
            "required": row["amount"], "eligible_accounts": el, "eligible_available": format(avail, "f"), "paid": row.get("paid"), "shortfall": row.get("shortfall"),
            "held_not_eligible": held, "other_orders": other, "chronology": chron, "currency": cal.get("currency"), "unit": cal.get("unit")}


def account_currency_not_converted(cal: dict) -> list:
    """R03-44 yc: [{account, currency, opening}] for each account stated in another currency than the calendar's. Every build counts its opening
    as calendar currency without conversion (the arithmetic and digests are unchanged; disclosed, see fxdisclose.input_notes). Read only."""
    if converts_openings(cal):                                                   # R03-48 wf: /4 converts (or refuses); nothing is counted unconverted
        return []
    return [{"account": a.get("key"), "currency": a.get("currency"), "opening": None if a.get("opening") is None else str(a.get("opening"))}
            for a in foreign_accounts(cal)]


def _worst(per: dict) -> dict:
    return min(per.values(), key=lambda v: (D(v["slack"]) if v["slack"] is not None else D("Infinity")))


def digest(cal: dict) -> str:
    return w.digest({k: v for k, v in cal.items() if k not in ("note",)})


@by_calendar
def same_day_permutations(cal: dict, *, limit: int = MAX_PERMUTATIONS) -> dict:
    """R4: where several payments share a date and no source gives priority, every order of them up to `limit`. A permutation not run stays listed as not run; no legal priority is implied."""
    x = expand(cal); lg = to_ledger(cal, x); days = {}
    for e in lg["events"]:
        if e["kind"] == "payment" and e.get("date"):
            days.setdefault(e["date"], []).append(e["id"])
    multi = {d: ids for d, ids in days.items() if len(ids) > 1}; total = 1
    for ids in multi.values():
        total *= len(list(itertools.permutations(ids)))
    combos = list(itertools.islice(itertools.product(*[itertools.permutations(ids) for ids in multi.values()]), limit)) if multi else [()]
    rows = []
    for c in combos:
        seq = dict(zip(multi, map(list, c)))
        sim = CT._simulate(lg, "PAYMENTS_FIRST", frozenset(), {}, seq or None)
        rows.append({"sequence": seq, "status": sim["status"], "first_unmet": sim["first_unmet"], "end_total": sim["end_total"]})
    return {"days": multi, "permutations_total": total, "evaluated": len(rows), "unevaluated": total - len(rows), "rows": rows, "same_outcome": len({(r["status"], (r["first_unmet"] or {}).get("id")) for r in rows}) == 1, "statement": "tested orders only; the legal or contractual priority is not known from this", "complete": total == len(rows)}


def migrate_preview(cal: dict) -> dict:
    """R03-34 W03 (explicit, opt-in): the same calendar under payment-calendar/2 and a before/after of the run. Nothing is saved; the recorded calendar
    stays as it is (saving the exact copy is a NEW revision through save(..., parent=...)); items, dates, statuses, accounts, uses and the stated
    same-day order are carried unchanged; no reverse migration."""
    validate(cal)
    if calendar_exact(cal):
        raise DeltaRefusal("CALENDAR_INPUT", "already under the exact calendar contract (payment-calendar/2)")
    new = copy.deepcopy(cal); new["schema"] = SCHEMA_EXACT; new["migration"] = {"from": SCHEMA, "to": SCHEMA_EXACT, "precision_to": w.PRECISION_EXACT}
    a = run(cal)
    try:
        b = run(new); refused = None
    except DeltaRefusal as exc:
        b = None; refused = f"{exc.code}: {exc}"
    pick = lambda r: None if r is None else {"status": r["status"], "slack": r["worst"]["slack"], "first_failure": r["worst"]["first_failure"], "end_total": r["worst"]["end_total"]}
    keep = lambda v: None if v is None else {k: v.get(k) for k in ("slack", "holds", "first_failure", "end_total")}
    rows = [] if b is None else [{"order": o, "recorded": keep(a["by_order"][o]), "exact": keep(b["by_order"].get(o))} for o in a["by_order"] if keep(a["by_order"][o]) != keep(b["by_order"].get(o))]
    return {"calendar": new, "before": pick(a), "after": pick(b), "refused": refused, "changed_orders": rows,
            "changed": refused is not None or pick(a) != pick(b), "note": "a preview: saving creates a new revision under payment-calendar/2; the recorded revision and its result are unchanged"}


def set_field(cal: dict, item_id: str, field: str, value) -> dict:
    c = copy.deepcopy(cal); it = next((i for i in c["items"] if i["id"] == item_id), None)
    if it is None:
        raise DeltaRefusal("CALENDAR_INPUT", f"no item {item_id!r} in this calendar")
    if field not in ("amount", "date", "status", "label"):
        raise DeltaRefusal("CALENDAR_INPUT", f"{field!r} cannot be edited here")
    it[field] = value
    return c


def _fx_unstated(desk, cal: dict, parent: dict | None, derived_from: dict | None) -> list:
    """R0339-WB-FX-AMBIG: a cross-currency item whose rate does not say how it is quoted. A recorded calendar keeps being read as it was
    computed (to_per_from, R03-38); a NEW save may carry such an item only unchanged from the version it revises or derives from."""
    prior = (parent or {}).get("body")
    src = (derived_from or {}).get("from_calendar") or {}
    if prior is None and src.get("id"):
        try:
            prior = R.ResearchStore(desk.root).get(src["id"], src.get("rev"))["body"]
        except DeltaRefusal:
            prior = None
    pc = (prior or {}).get("currency")                                     # R0339-IR-07: carried only for the same (calendar currency, item currency) pair
    was = {i.get("id"): (i.get("fx"), pc, i.get("currency") or pc) for i in (prior or {}).get("items") or []}
    return [i["id"] for i in cal.get("items") or [] if (i.get("currency") or cal.get("currency")) != cal.get("currency") and isinstance(i.get("fx"), dict)
            and "convention" not in i["fx"] and was.get(i["id"]) != (i["fx"], cal.get("currency"), i.get("currency") or cal.get("currency"))]


def save(desk, cal: dict, *, parent: dict | None = None, derived_from: dict | None = None, name: str = "", project: str | None = None) -> dict:
    """A new draft version, or a new alternative when `derived_from` is given. Earlier drafts and source records are not changed."""
    validate(cal)
    amb = _fx_unstated(desk, cal, parent, derived_from)
    if amb:
        raise DeltaRefusal("CALENDAR_INPUT", f"{', '.join(amb)}: the rate does not say how it is quoted; state {FX_CONVENTIONS[0]} ({cal['currency']} per item currency, multiplied) or {FX_CONVENTIONS[1]} (item currency per {cal['currency']}, divided). Nothing was saved")
    body = copy.deepcopy(cal)
    quoted = needs_quotation_contract(cal)                                    # R03-40 wc (R0340-WC-P1): declared so that older builds refuse, never multiply
    if quoted and not calendar_exact(cal):
        raise DeltaRefusal("CALENDAR_QUOTATION_CONTRACT", f"{', '.join(quoted)}: a rate quoted {FX_CONVENTIONS[1]} (item currency per {cal['currency']}, divided) is saved only under the exact calendar contract (payment-calendar/3), so that earlier versions of YUCLAW, which would multiply it, refuse it instead. Convert this calendar to the exact contract first, or state the rate as {FX_CONVENTIONS[0]}. Nothing was saved")
    if converts_openings(cal):
        body["schema"] = SCHEMA_OPENING_FX                                        # R03-48 wf: an explicit /4 stays /4 (it carries the /3 quotation rules)
    elif calendar_exact(cal):
        body["schema"] = SCHEMA_QUOTED if quoted else SCHEMA_EXACT
    body["project"] = project or body.get("project"); body["derived_from"] = derived_from or body.get("derived_from")
    return R.ResearchStore(desk.root).save("SCHEDULE", body, parent=parent, name=name or cal.get("label") or "Payment calendar")
