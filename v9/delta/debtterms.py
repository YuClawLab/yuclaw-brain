"""R03-48 wf (order s11, SUP-R0343-05): customer-stated debt terms read against a funding plan. Contract yuclaw.debt-terms/1.

Opt-in and read-only: the funding-plan engine, its result and its digest are unchanged; nothing is saved. Every term is a stated input with its
basis (SOURCE with a reference, or ASSUMPTION); nothing is inferred from an issuer name or generic language. The terms produce COUNTERFACTUAL
plan copies (obligations moved, a conditional draw removed) that the unchanged engine runs; each counterfactual is compared with the
unmodified plan.

Terms
* instruments: {id: {"obligations": [plan obligation ids]}} — each obligation belongs to at most one instrument.
* triggers: {"id", "instrument", "on": ..., "grace_days", "accelerates", "cure"}; "on" is one of
    MISSED_PAYMENT {obligation}: fires when that obligation is short when due in every tested scenario (ORDER_DEPENDENT: depends);
        with grace_days > 0 the shifted-obligation test applies: the same obligation moved later by the grace period is run, and if it is
        then paid the trigger does not fire (CURED_IN_GRACE);
    STATED_EVENT {date, state TRUE | FALSE | UNKNOWN}: an event the customer states (UNKNOWN is run both ways);
    MIN_CASH {amount}: a positive minimum balance; fires on the first day total cash after a row is below it in every scenario. A reserve
        breach is a covenant event, never a missed payment; it accelerates only when the term says so.
  "cure": {"state": "CURED" | "NOT_CURED" | "UNKNOWN"} — a stated cure; UNKNOWN runs both (cure / no-cure alternatives).
* cross_default: [{"from", "to", "grace_days"}] — an acceleration of `from` accelerates `to` on the same date plus its grace. Links may be
  circular: each instrument accelerates at most once, at its earliest effective date; the cycle is named.
* conditional_draws: [{"action", "unless_trigger"}] — a facility draw (or other financing action) available only while that trigger has not
  fired: when it fires, the action is removed from the counterfactual copy ("why a dollar of facility capacity may be unusable").
* windows: [[start, end], ...] for maturity buckets (by window and currency; conditional funding shown separately).

Acceleration moves every obligation of the instrument dated AFTER the effective date to the effective date (the same id, the same amount):
a principal never appears at both its original and its accelerated date (checked on every counterfactual: DEBT_TERMS_INVARIANT otherwise).
Obligations dated on or before the effective date are left where they are (already due or repaid). New triggers fired by an accelerated
copy are applied in further rounds until nothing changes (at most one acceleration per instrument)."""
from __future__ import annotations

import copy
import itertools
from datetime import date, timedelta
from fractions import Fraction as Fr

from v9.delta import fplan as FP
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.debt-terms/1"
RESULT = SCHEMA + "#result"
MAX_INSTRUMENTS, MAX_TRIGGERS, MAX_CHOICES = 12, 24, 6
TRI = ("TRUE", "FALSE", "UNKNOWN")


def _d(s, what):
    try:
        return date.fromisoformat(s)
    except (TypeError, ValueError):
        raise DeltaRefusal("DEBT_TERMS_INPUT", f"{what}: {s!r} is not a date in YYYY-MM-DD form") from None


def _grace(v, what):
    if not isinstance(v, int) or isinstance(v, bool) or v < 0 or v > 3660:
        raise DeltaRefusal("DEBT_TERMS_INPUT", f"{what}: grace_days is a whole number of days from 0 to 3660")
    return v


def validate(terms: dict, plan: dict) -> dict:
    if not isinstance(terms, dict) or terms.get("schema") != SCHEMA:
        raise DeltaRefusal("DEBT_TERMS_INPUT", f"not a {SCHEMA} statement")
    if terms.get("basis") not in ("SOURCE", "ASSUMPTION") or (terms["basis"] == "SOURCE" and not terms.get("ref")):
        raise DeltaRefusal("DEBT_TERMS_INPUT", "state the basis of these terms (SOURCE with its reference, or ASSUMPTION)")
    obs = {o["id"]: o for o in plan.get("obligations") or []}; acts = {a["id"]: a for a in plan.get("actions") or []}
    ins = terms.get("instruments") or {}
    if not ins or len(ins) > MAX_INSTRUMENTS or len(terms.get("triggers") or []) > MAX_TRIGGERS:
        raise DeltaRefusal("DEBT_TERMS_LIMIT", f"1 to {MAX_INSTRUMENTS} instruments and at most {MAX_TRIGGERS} triggers")
    owner = {}
    for i, v in ins.items():
        for oid in v.get("obligations") or []:
            if oid not in obs:
                raise DeltaRefusal("DEBT_TERMS_INPUT", f"instrument {i}: {oid} is not an obligation of this plan")
            if oid in owner:
                raise DeltaRefusal("DEBT_TERMS_INPUT", f"{oid} is listed under two instruments ({owner[oid]}, {i})")
            if not obs[oid].get("date"):
                raise DeltaRefusal("DEBT_TERMS_INPUT", f"{oid}: an undated obligation cannot be accelerated")
            owner[oid] = i
        if not v.get("obligations"):
            raise DeltaRefusal("DEBT_TERMS_INPUT", f"instrument {i}: list its obligations")
    tids = set()
    for t in terms.get("triggers") or []:
        if not t.get("id") or t["id"] in tids or t.get("instrument") not in ins:
            raise DeltaRefusal("DEBT_TERMS_INPUT", f"trigger {t.get('id')!r}: a unique id and a declared instrument")
        tids.add(t["id"]); _grace(t.get("grace_days", 0), t["id"]); on = t.get("on") or {}
        if on.get("kind") == "MISSED_PAYMENT":
            if on.get("obligation") not in obs:
                raise DeltaRefusal("DEBT_TERMS_INPUT", f"trigger {t['id']}: name an obligation of this plan")
        elif on.get("kind") == "STATED_EVENT":
            _d(on.get("date"), t["id"])
            if on.get("state") not in TRI:
                raise DeltaRefusal("DEBT_TERMS_INPUT", f"trigger {t['id']}: a stated event is TRUE, FALSE or UNKNOWN")
        elif on.get("kind") == "MIN_CASH":
            try:
                if Fr(str(on.get("amount"))) <= 0:
                    raise ValueError
            except (ValueError, ZeroDivisionError):
                raise DeltaRefusal("DEBT_TERMS_INPUT", f"trigger {t['id']}: a minimum balance is a positive amount") from None
        else:
            raise DeltaRefusal("DEBT_TERMS_INPUT", f"trigger {t['id']}: on.kind is MISSED_PAYMENT, STATED_EVENT or MIN_CASH")
        if (t.get("cure") or {}).get("state", "NOT_CURED") not in ("CURED", "NOT_CURED", "UNKNOWN"):
            raise DeltaRefusal("DEBT_TERMS_INPUT", f"trigger {t['id']}: a cure is CURED, NOT_CURED or UNKNOWN")
    for x in terms.get("cross_default") or []:
        if x.get("from") not in ins or x.get("to") not in ins or x["from"] == x["to"]:
            raise DeltaRefusal("DEBT_TERMS_INPUT", "a cross-acceleration link names two different declared instruments")
        _grace(x.get("grace_days", 0), f"link {x['from']}->{x['to']}")
    for c in terms.get("conditional_draws") or []:
        if c.get("action") not in acts or c.get("unless_trigger") not in tids:
            raise DeltaRefusal("DEBT_TERMS_INPUT", "a conditional draw names an action of this plan and a declared trigger")
    for w in terms.get("windows") or []:
        if len(w) != 2 or _d(w[0], "window") > _d(w[1], "window"):
            raise DeltaRefusal("DEBT_TERMS_INPUT", "a window is [start, end] with start on or before end")
    return terms


def _choices(terms):
    ch = [("event", t["id"]) for t in terms.get("triggers") or [] if t["on"]["kind"] == "STATED_EVENT" and t["on"]["state"] == "UNKNOWN"]
    ch += [("cure", t["id"]) for t in terms.get("triggers") or [] if (t.get("cure") or {}).get("state") == "UNKNOWN"]
    if len(ch) > MAX_CHOICES:
        raise DeltaRefusal("DEBT_TERMS_LIMIT", f"{len(ch)} unknown events or cures exceed {MAX_CHOICES} (2^{MAX_CHOICES} counterfactuals); state more of them")
    return ch


def _min_cash_breach(res, amount):
    """The first row date at which total cash after the row is below `amount`, per scenario (None: never)."""
    out = []
    for s in res.get("scenarios") or []:
        hit = next((r_ for r_ in s["outcomes"]["rows"] if r_.get("total_cash_after") is not None and Fr(r_["total_cash_after"]) < amount), None)
        out.append(hit and {"date": hit["date"], "row": hit["id"], "cash_after": hit["total_cash_after"]})
    return out


def min_cash_measures(res, terms) -> list:
    """R03-51 xd (XD-DEBT-02): a minimum-balance trigger is read on TOTAL cash after each row (balance-sheet cash: restricted and escrow
    accounts included), as in R03-50; the terms do not say which cash the covenant counts. Read on cash free for ANY use as well, per tested
    scenario, and named whenever the two definitions give a different first breach (display only: the readings and their digests are unchanged)."""
    out = []
    for t in terms.get("triggers") or []:
        if (t.get("on") or {}).get("kind") != "MIN_CASH":
            continue
        amt = Fr(str(t["on"]["amount"]))

        def first(measure):
            per = []
            for s in res.get("scenarios") or []:
                hit = None
                for r_ in s["outcomes"]["rows"]:
                    if measure == "TOTAL":
                        v = None if r_.get("total_cash_after") is None else Fr(str(r_["total_cash_after"]))
                    else:
                        b = r_.get("balances_after")
                        v = None if b is None else sum((Fr(str(x)) for k, x in b.items() if str(k).endswith("|ANY")), Fr(0))
                    if v is not None and v < amt:
                        hit = r_.get("date"); break
                per.append(hit)
            return per
        tot, unr = first("TOTAL"), first("UNRESTRICTED")
        if tot != unr:
            out.append({"trigger": t["id"], "minimum": FP.fs(amt), "total_cash_first_below": tot, "any_use_cash_first_below": unr, "state": "CASH_DEFINITION_DECIDES",
                        "read_on": "TOTAL"})
    return out


def _final_breaches(res, trig):
    """Minimum-cash breaches read on the counterfactual's FINAL run (after every acceleration): the first date at which total cash after a row
    is below the stated minimum in every scenario, with the lowest such cash that day (a covenant event, never a missed payment)."""
    out = []
    for tid, t in trig.items():
        if t["on"]["kind"] != "MIN_CASH":
            continue
        amt = Fr(str(t["on"]["amount"])); hits = _min_cash_breach(res, amt)
        if hits and all(hits):
            d0 = min(h["date"] for h in hits)
            vals = [Fr(r_["total_cash_after"]) for s in res["scenarios"] for r_ in s["outcomes"]["rows"] if r_.get("date") == d0 and r_.get("total_cash_after") is not None and Fr(r_["total_cash_after"]) < amt]
            out.append({"trigger": tid, "date": d0, "cash_after": FP.fs(min(vals)) if vals else None, "minimum": FP.fs(amt)})
    return out


def _fire(t, plan, res, pick, r0351=False):
    """(state, date, why) for one trigger on one plan copy and its engine result."""
    on = t["on"]; k = on["kind"]
    if k == "STATED_EVENT":
        st = on["state"] if on["state"] != "UNKNOWN" else pick[("event", t["id"])]
        return ("FIRED", on["date"], "STATED_EVENT_TRUE") if st == "TRUE" else ("NOT_FIRED", None, "STATED_EVENT_FALSE")
    if k == "MIN_CASH":
        hits = _min_cash_breach(res, Fr(str(on["amount"])))
        if hits and all(hits):
            return "FIRED", min(h["date"] for h in hits), "MIN_CASH_BREACH"
        return ("DEPENDS", None, "MIN_CASH_BREACH_IN_SOME_SCENARIOS") if any(hits) else ("NOT_FIRED", None, "MIN_CASH_HELD")
    oid = on["obligation"]; st = res["obligation_states"].get(oid)
    due = next(o["date"] for o in plan["obligations"] if o["id"] == oid)
    if st == "PAID":
        return "NOT_FIRED", None, "PAID_WHEN_DUE"
    if st != "SHORT_WHEN_DUE":
        return "DEPENDS", None, st or "NOT_DETERMINED"
    if oid not in observed_missed(plan, res):                                # R03-51 lead: a split of the eligible cash pays it (xf allocexact)
        return "DEPENDS", None, "ALLOCATION_DEPENDENT"
    g = t.get("grace_days", 0)
    if g:
        sh = copy.deepcopy(plan)
        for o in sh["obligations"]:
            if o["id"] == oid:
                o["date"] = (_d(due, oid) + timedelta(g)).isoformat()
        r2 = FP.run(sh); s2 = r2["obligation_states"].get(oid)
        if s2 == "PAID":
            return "NOT_FIRED", None, "CURED_IN_GRACE"
        if r0351:                                                              # the R03-51 reading (kept only for the saved-reading digest)
            return "FIRED", due, "MISSED_PAYMENT"
        # R03-52 xd (XD-GRACE-01): the grace-shifted copy is read allocation-aware, like the due date itself (R03-51 lead): R03-51 read its raw
        # state, so a payment that a split of the eligible cash pays within the grace period fired a missed payment (a false default).
        if s2 != "SHORT_WHEN_DUE":
            return "DEPENDS", None, f"{s2 or 'NOT_DETERMINED'}_IN_GRACE"
        if oid not in observed_missed(sh, r2):
            return "DEPENDS", None, "ALLOCATION_DEPENDENT_IN_GRACE"
    return "FIRED", due, "MISSED_PAYMENT"


def _counterfactual(plan, terms, pick, r0351=False):
    ins = terms["instruments"]; trig = {t["id"]: t for t in terms.get("triggers") or []}
    cur = copy.deepcopy(plan); accel = {}; removed = []; fired = {}; rounds = 0; cycles = []
    while True:
        rounds += 1
        res = FP.run(cur); changed = False
        for tid, t in trig.items():
            if tid in fired and fired[tid]["state"] == "FIRED":
                continue
            st, dt, why = _fire(t, cur, res, pick, r0351)
            cure = (t.get("cure") or {}).get("state", "NOT_CURED")
            cure = pick[("cure", tid)] if cure == "UNKNOWN" else cure
            if st == "FIRED" and cure == "CURED":
                st, why = "NOT_FIRED", "CURED_STATED"
            fired[tid] = {"state": st, "date": dt, "reason": why, "round": rounds}
            if st == "FIRED":
                changed = True
                for c in terms.get("conditional_draws") or []:
                    if c["unless_trigger"] == tid and any(a["id"] == c["action"] for a in cur.get("actions") or []):
                        cur["actions"] = [a for a in cur["actions"] if a["id"] != c["action"]]; removed.append({"action": c["action"], "trigger": tid})
                if t.get("accelerates"):
                    eff = (_d(dt, tid) + timedelta(t.get("grace_days", 0) if t["on"]["kind"] != "MISSED_PAYMENT" else t.get("grace_days", 0))).isoformat()
                    queue = [(t["instrument"], eff, [tid, t["instrument"]])]
                    while queue:                                                   # cross-default propagation; each instrument at most once
                        i, e_, path = queue.pop(0)
                        if i in accel and accel[i]["effective"] <= e_:
                            if i in path[:-1]:
                                cycles.append(path)
                            continue
                        accel[i] = {"effective": e_, "path": path}
                        for x in terms.get("cross_default") or []:
                            if x["from"] == i:
                                queue.append((x["to"], (_d(e_, i) + timedelta(x.get("grace_days", 0))).isoformat(), path + [x["to"]]))
        if not changed or rounds > len(ins) + len(trig) + 1:
            break
        cur = _apply(plan, terms, accel, removed)
        if FP.run(cur)["result_digest"] == res["result_digest"]:
            break
    cur = _apply(plan, terms, accel, removed); res = FP.run(cur)
    return cur, res, accel, removed, fired, cycles


def _apply(plan, terms, accel, removed):
    cur = copy.deepcopy(plan); moved = []
    gone = {r_["action"] for r_ in removed}
    cur["actions"] = [a for a in cur.get("actions") or [] if a["id"] not in gone]
    for i, a in accel.items():
        for o in cur["obligations"]:
            if o["id"] in terms["instruments"][i]["obligations"] and o["date"] > a["effective"]:
                moved.append({"id": o["id"], "from": o["date"], "to": a["effective"]}); o["date"] = a["effective"]
    base = sorted((o["id"], str(FP._amount_in_plan(plan, o))) for o in plan["obligations"])
    if sorted((o["id"], str(FP._amount_in_plan(cur, o))) for o in cur["obligations"]) != base:
        raise DeltaRefusal("DEBT_TERMS_INVARIANT", "an obligation would appear twice or vanish; nothing was reported")
    cur["_moved"] = moved
    return cur


def observed_missed(plan, res) -> list:
    """R03-51 lead (residual of XF-ALLOC-SPLIT-03): payments recorded SHORT_WHEN_DUE that no split of the eligible cash pays, as far as the
    exact check can tell (allocexact.confirmed_short); a payment some split pays is not an observed missed payment."""
    from v9.delta import allocexact as AX
    return sorted(AX.confirmed_short(plan, res))


def _first_short(res, states=None, *, skip=()):
    sts = res["obligation_states"] if states is None else states
    s0 = res["scenarios"][0]["outcomes"]["obligations"] if res.get("scenarios") else []
    bad = sorted((x["date"], x["id"]) for x in s0 if sts.get(x["id"]) != "PAID" and sts.get(x["id"]) not in skip)
    return {"date": bad[0][0], "obligation": bad[0][1], "state": sts[bad[0][1]]} if bad else None


ALLOCATION_DEPENDENT = "ALLOCATION_DEPENDENT"


def exact_states(plan, res) -> dict:
    """R03-52 xd (XD-SPLIT-02/03): the engine's obligation states read allocation-aware: a payment the two tested rules leave SHORT_WHEN_DUE
    but that a split of the eligible cash pays (with every payment before it: allocexact) is ALLOCATION_DEPENDENT, never a missed payment.
    Every other state is the engine's own."""
    st = dict(res.get("obligation_states") or {})
    if any(v == "SHORT_WHEN_DUE" for v in st.values()):
        conf = set(observed_missed(plan, res))
        st = {k: (ALLOCATION_DEPENDENT if v == "SHORT_WHEN_DUE" and k not in conf else v) for k, v in st.items()}
    return st


def exact_reading(plan, res, base_states=None) -> dict:
    """R03-52 xd: the allocation-aware first unpaid payment of one engine result (a display annex: the stored reading keeps the engine's own
    first_shortfall and digest). first_shortfall: the first listed payment not paid in full (a split-payable one is named with its state and no
    unpaid figure); first_confirmed: the first payment short under EVERY allocation (or not decided by order), with its unpaid amount."""
    sts = exact_states(plan, res); f = _first_short(res, sts); fc = _first_short(res, sts, skip=(ALLOCATION_DEPENDENT,))
    out = {"obligation_states": sts, "allocation_dependent": sorted(k for k, v in sts.items() if v == ALLOCATION_DEPENDENT), "first_shortfall": f,
           "first_shortfall_unpaid": unpaid_when_due(res, f["obligation"], plan) if f and f["state"] != ALLOCATION_DEPENDENT else None,
           "first_confirmed": fc, "first_confirmed_unpaid": unpaid_when_due(res, fc["obligation"], plan) if fc else None}
    if fc and fc["state"] == "SHORT_WHEN_DUE":                                  # R03-52 xd (XD-UNPAID-RANGE): the tested rules' unpaid figure can exceed
        from v9.delta import allocexact as AX                                   # what the best split leaves unpaid: the exact minimum, beside it
        if AX.multi_pool(plan, res):
            ck = AX.check(plan, res, upto=fc["obligation"])
            if ck["classification"] == AX.SHORT:
                out["first_confirmed_unpaid_at_least"] = ck["unpaid_at_least"]
    if fc is None or fc["state"] != "SHORT_WHEN_DUE" or (f and f != fc):         # R03-52 xd (XD-JOINT-07): no single payment is short under every
        from v9.delta import allocexact as AX                                   # allocation, yet no allocation pays them all: a missed payment is
        j = AX.jointly_short(plan, res)                                         # certain, only which one is not
        if j is not None:
            out["unpaid_under_every_allocation_at_least"] = j
    if base_states is not None:
        out["changed_vs_plan"] = {oid: {"plan": base_states.get(oid), "counterfactual": st} for oid, st in sts.items() if base_states.get(oid) != st}
    return out


def _first_unpaid_detail(res, oid, plan, st) -> dict:
    """R03-51 xd (XD-DEBT-01): what a customer needs beside the unpaid amount of a first unpaid payment: its date, the amount due, what was
    paid (per tested scenario when they differ), its currency, the accounts it may be paid from (by entity and permitted use) and why."""
    rows = [y for s in res["scenarios"] for y in s["outcomes"]["obligations"] if y["id"] == oid]
    ob = next((o for o in (plan or {}).get("obligations") or [] if o["id"] == oid), None)
    paid = sorted({str(y.get("paid")) for y in rows if y.get("paid") is not None}, key=lambda v: Fr(v))
    return {"date": rows[0].get("date") if rows else None, "due": rows[0].get("due") if rows else None, "paid": paid[0] if len(paid) == 1 else None, "paid_by_scenario": paid if len(paid) > 1 else None,
            "currency": FP._currency(plan, ob) if (plan and ob) else None, "eligible_accounts": sorted({a for y in rows for a in y.get("eligible_lots") or []}),
            "reason": "ORDER_DEPENDENT" if st == "ORDER_DEPENDENT" else "ELIGIBLE_CASH_BELOW_DUE"}


def unpaid_when_due(res, oid, plan=None) -> dict | None:
    """R03-50 wf (E): the unpaid amount of one listed payment, read from the engine's own outcome in every tested scenario (exact strings, never
    rounded). One figure only when every tested scenario gives the same amount; otherwise each scenario's figure and no single headline."""
    if not oid or not res or not res.get("scenarios"):
        return None
    st = (res.get("obligation_states") or {}).get(oid)
    grp = next((g for g in res.get("same_day") or [] if oid in (g.get("payments") or []) and g.get("which_payment_is_short") in SAME_DAY_UNKNOWN), None)
    if st == "DAY_SHORTFALL_PRIORITY_UNKNOWN" or grp is not None:          # the day is the unit: which payment is short is not stated, so no per-payment figure
        return {"obligation": oid, "unpaid": None, "same_in_every_scenario": False, "by_scenario": [], "basis": "SAME_DAY_PRIORITY_UNKNOWN",
                "day": {"date": (grp or {}).get("date"), "payments": list((grp or {}).get("payments") or [oid]), "day_shortfall": (grp or {}).get("day_shortfall")}}
    if st not in PER_PAYMENT_STATES:                                         # an allow-list: any other state (eligibility unknown, unresolved, ...) gives no figure
        return None
    per = []
    for s in res["scenarios"]:
        x = next((y for y in s["outcomes"]["obligations"] if y["id"] == oid), None)
        if x is None or x.get("unpaid") is None:
            return None
        per.append({"scenario": s.get("name"), "order": s.get("order"), "allocation": s.get("allocation"), "due": x.get("due"), "paid": x.get("paid"), "unpaid": x["unpaid"]})
    same = len({Fr(str(p_["unpaid"])) for p_ in per}) == 1
    return {"obligation": oid, "unpaid": per[0]["unpaid"] if same else None, "same_in_every_scenario": same, "by_scenario": per, "detail": _first_unpaid_detail(res, oid, plan, st)}


SAME_DAY_UNKNOWN = ("DEPENDS_ON_PAYMENT_PRIORITY", "UNRESOLVED_PRIORITY_UNKNOWN", "ALLOCATION_UNCERTAIN")
PER_PAYMENT_STATES = ("SHORT_WHEN_DUE", "ORDER_DEPENDENT")
UNPAID_T = {"en": {"one": "unpaid when due: {u}", "day": "the payments due that day ({p}) are short by {u} together; which of them is unpaid depends on a priority that is not stated",
                   "day_na": "the payments due that day ({p}) are short together; which of them is unpaid depends on a priority that is not stated, and no figure is given", "split": "unpaid when due depends on the tested order: {p}; no single figure is given",
                   "detail": "Due {due}{ccy} on {d}, paid {paid}; it may be paid from: {a}; {why}.", "no_acct": "no account it may be paid from",
                   "ELIGIBLE_CASH_BELOW_DUE": "the cash it may be paid from was below the amount due on that date", "ORDER_DEPENDENT": "the result depends on the order of same-day items",
                   "PAYMENTS_FIRST": "payments first", "RECEIPTS_FIRST": "receipts first", "NARROWEST_FIRST": "most restricted cash first", "WIDEST_FIRST": "least restricted cash first"},
            "fr": {"one": "impayé à l’échéance : {u}", "day": "les paiements dus ce jour-là ({p}) manquent ensemble de {u} ; lequel reste impayé dépend d’une priorité non indiquée",
                   "day_na": "les paiements dus ce jour-là ({p}) manquent ensemble ; lequel reste impayé dépend d’une priorité non indiquée, et aucun chiffre n’est donné", "split": "l’impayé à l’échéance dépend de l’ordre testé : {p} ; aucun chiffre unique n’est donné",
                   "detail": "Dû {due}{ccy} le {d}, payé {paid} ; payable depuis : {a} ; {why}.", "no_acct": "aucun compte depuis lequel le payer",
                   "ELIGIBLE_CASH_BELOW_DUE": "la trésorerie depuis laquelle il peut être payé était inférieure au montant dû à cette date", "ORDER_DEPENDENT": "le résultat dépend de l’ordre des éléments du même jour",
                   "PAYMENTS_FIRST": "paiements d’abord", "RECEIPTS_FIRST": "encaissements d’abord", "NARROWEST_FIRST": "trésorerie la plus restreinte d’abord", "WIDEST_FIRST": "trésorerie la moins restreinte d’abord"}}


def unpaid_text(u, lang, num=str) -> str:
    """R03-50 wf (E): customer words for unpaid_when_due() (EN/FR); '' when there is nothing to say."""
    if not u:
        return ""
    L = UNPAID_T["fr" if lang == "fr" else "en"]
    if u.get("basis") == "SAME_DAY_PRIORITY_UNKNOWN":
        d = u.get("day") or {}; p = ", ".join(d.get("payments") or [])
        return L["day"].format(p=p, u=num(d["day_shortfall"])) if d.get("day_shortfall") is not None else L["day_na"].format(p=p)
    if u["unpaid"] is not None:
        return L["one"].format(u=num(u["unpaid"]))
    allocs = len({p_["allocation"] for p_ in u["by_scenario"]}) > 1
    lab = lambda p_: L.get(p_["order"], p_["order"] or "") + ((", " + L.get(p_["allocation"], p_["allocation"] or "")) if allocs else "")  # noqa: E731
    return L["split"].format(p=" / ".join(f"{num(p_['unpaid'])} ({lab(p_)})" for p_ in u["by_scenario"]))


ATLEAST_T = {"en": {"m": "{id}: under the best split of the eligible cash it is still short by at least {m}; {g}.", "g1": "the amount above is what the two tested allocation rules leave",
                     "j": "No allocation of the eligible cash pays every listed payment: at least {m} is left unpaid under every allocation, so a missed payment is certain; which payment is missed depends on the allocation, which the plan does not state.",
                     "eq": "the two tested allocation rules leave the same"},
             "fr": {"m": "{id} : avec la meilleure répartition de la trésorerie admissible, il reste à court d’au moins {m} ; {g}.", "g1": "le montant ci-dessus est celui que laissent les deux règles d’affectation testées",
                    "j": "Aucune affectation de la trésorerie admissible ne paie tous les paiements listés : au moins {m} reste impayé quelle que soit l’affectation ; un paiement manqué est donc certain, mais lequel dépend de l’affectation, que le plan n’indique pas.",
                    "eq": "les deux règles d’affectation testées laissent le même montant"}}


UNK_T = {"en": {"trigger": "whether trigger {i} fires", "event": "whether the stated event of trigger {i} occurs", "cure": "whether trigger {i} is cured",
                "available": "whether draw {i} is available", "draw_on": "draw {i} available", "draw_off": "draw {i} not available", "other": "an input not stated"},
         "fr": {"trigger": "si le déclencheur {i} joue", "event": "si l’événement indiqué du déclencheur {i} survient", "cure": "si le déclencheur {i} est corrigé",
                "available": "si le tirage {i} est disponible", "draw_on": "tirage {i} disponible", "draw_off": "tirage {i} non disponible", "other": "une donnée non indiquée"}}


def _split_key(key):
    k, _, i = str(key).partition(":")
    if k == "event" and i.startswith("AV-"):                                   # a conditional draw (fterms maps it to an event trigger AV-<draw>)
        return "available", i[3:]
    return k, i


def unknown_words(key, lang) -> str:
    """R03-52 xd (XD-UNKNOWN-KEY): customer words for a stored choice key (trigger:T1, event:T1, cure:T1, event:AV-D1, available:D1)."""
    L = UNK_T["fr" if lang == "fr" else "en"]; k, i = _split_key(key)
    return L[k].format(i=i) if k in ("trigger", "event", "cure", "available") else L["other"]


def choice_words(key, value, lang) -> str:
    """R03-52 xd: one counterfactual choice in words; a conditional draw reads available / not available (its event TRUE = condition fails)."""
    L = UNK_T["fr" if lang == "fr" else "en"]; k, i = _split_key(key)
    if k == "available":                                                      # event:AV-<d> TRUE = the condition fails; fterms' available:<d> TRUE = available
        off = value == "TRUE" if str(key).startswith("event:") else value == "FALSE"
        return L["draw_off" if off else "draw_on"].format(i=i)
    return f'{i} {T["fr" if lang == "fr" else "en"]["choice"].get(value, value)}'


def atleast_text(x, lang, num=str) -> str:
    """R03-52 xd (XD-UNPAID-RANGE): the least a confirmed first unpaid payment stays short by under ANY split of the eligible cash (exact
    max-flow), shown beside the tested rules' figure when it differs from it; '' otherwise."""
    L = ATLEAST_T["fr" if lang == "fr" else "en"]
    if (x or {}).get("unpaid_under_every_allocation_at_least") is not None:
        return L["j"].format(m=num(x["unpaid_under_every_allocation_at_least"]))
    m = (x or {}).get("first_confirmed_unpaid_at_least"); u = (x or {}).get("first_confirmed_unpaid") or {}
    if m is None or (u.get("unpaid") is not None and Fr(u["unpaid"]) == Fr(m)):
        return ""
    L = ATLEAST_T["fr" if lang == "fr" else "en"]
    return L["m"].format(id=x["first_confirmed"]["obligation"], m=num(m), g=L["g1"])


def unpaid_detail_text(u, lang, num=str) -> str:
    """R03-51 xd (XD-DEBT-01): a separate sentence after unpaid_text(): due, paid, currency, date, the accounts it may be paid from, why."""
    d = (u or {}).get("detail")
    if not d or u.get("basis") == "SAME_DAY_PRIORITY_UNKNOWN":
        return ""
    return _detail_text(d, UNPAID_T["fr" if lang == "fr" else "en"], lang, num)


def _account_words(a, lang) -> str:
    ent, _, use = str(a).partition("|")
    use_w = ("tout usage" if lang == "fr" else "any use") if use in ("ANY", "") else use.replace("_", " ").lower()
    return f"{ent} ({use_w})"


def _detail_text(d, L, lang, num) -> str:
    """R03-51 xd (XD-DEBT-01): due, paid, currency, date, the accounts it may be paid from and the reason, in words."""
    ccy = f' {d["currency"]}' if d.get("currency") else ""
    paid = num(d["paid"]) if d.get("paid") is not None else " / ".join(num(x) for x in d.get("paid_by_scenario") or []) or "—"
    accts = ", ".join(_account_words(a, lang) for a in d.get("eligible_accounts") or []) or L["no_acct"]
    return L["detail"].format(due=num(d["due"]) if d.get("due") is not None else "—", ccy=ccy, d=d.get("date") or "—", paid=paid, a=accts, why=L[d["reason"]])


def buckets(plan, terms, cur=None):
    """Instrument obligations per stated window and currency (and outside every window), for the plan and a counterfactual copy."""
    out = {}
    for name, p in (("plan", plan),) + ((("counterfactual", cur),) if cur is not None else ()):
        rows = {}
        for i, v in terms["instruments"].items():
            for o in p["obligations"]:
                if o["id"] in v["obligations"]:
                    w = next((f"{a}..{b}" for a, b in terms.get("windows") or [] if a <= o["date"] <= b), "OUTSIDE_WINDOWS")
                    k = (w, FP._currency(p, o)); rows[k] = rows.get(k, Fr(0)) + Fr(str(FP._amount_in_plan(p, o)))
        out[name] = [{"window": w, "currency": c, "amount": FP.fs(a)} for (w, c), a in sorted(rows.items())]
    cond = [{"action": c["action"], "unless_trigger": c["unless_trigger"], "amount": next((a.get("gross") or a.get("amount") for a in plan.get("actions") or [] if a["id"] == c["action"]), None)} for c in terms.get("conditional_draws") or []]
    out["conditional_funding"] = cond
    return out


def run(plan: dict, terms: dict, *, r0351: bool = False) -> dict:
    """r0351=True is the R03-51 trigger reading (a grace-shifted copy read on its raw state), kept only so saved readings replay to the same
    digest (fterms.run); every page uses the corrected reading."""
    validate(terms, plan)
    base = FP.run(plan); ch = _choices(terms); cfs = []; trig_by_id = {t["id"]: t for t in terms.get("triggers") or []}
    base_x = exact_reading(plan, base)                                          # R03-52 xd (XD-SPLIT-02)
    for vals in itertools.product(*[(("TRUE", "FALSE") if k == "event" else ("CURED", "NOT_CURED")) for k, _ in ch]) if ch else [()]:
        pick = dict(zip(ch, vals))
        cur, res, accel, removed, fired, cycles = _counterfactual(plan, terms, pick, r0351)
        cur_x = exact_reading(cur, res, base_x["obligation_states"])            # R03-52 xd (XD-SPLIT-03): allocation-aware, beside the engine's record
        diff = {oid: {"plan": base["obligation_states"].get(oid), "counterfactual": st} for oid, st in res["obligation_states"].items() if base["obligation_states"].get(oid) != st}
        cfs.append({"choices": {f"{k}:{i}": v for (k, i), v in pick.items()}, "triggers": fired, "accelerated": accel, "circular_links": cycles, "moved": cur.pop("_moved"),
                    "draws_removed": removed, "obligation_states": res["obligation_states"], "changed_vs_plan": diff, "first_shortfall": _first_short(res), "first_shortfall_unpaid": unpaid_when_due(res, (_first_short(res) or {}).get("obligation"), cur),
                    "reserve_breaches": _final_breaches(res, trig_by_id),
                    "buckets": buckets(plan, terms, cur)["counterfactual"], "result_digest": res["result_digest"], "exact": cur_x})
    observed = observed_missed(plan, base)                                     # R03-51 lead: confirmed shortfalls only (xf allocexact)
    headroom = {}
    for t in terms.get("triggers") or []:
        if t["on"]["kind"] == "MIN_CASH":
            lows = [min((Fr(r_["total_cash_after"]) for r_ in s["outcomes"]["rows"] if r_.get("total_cash_after") is not None), default=None) for s in base["scenarios"]]
            lows = [x for x in lows if x is not None]
            headroom[t["id"]] = FP.fs(min(lows) - Fr(str(t["on"]["amount"]))) if lows else None
    unknown = [f"{k}:{i}" for k, i in ch] + sorted({f"trigger:{k}" for c in cfs for k, v in c["triggers"].items() if v["state"] == "DEPENDS"})
    return {"schema": RESULT, "basis": terms["basis"], "ref": terms.get("ref"), "derived": True, "saved": False,
            "plan": {"obligation_states": base["obligation_states"], "first_shortfall": _first_short(base), "result_digest": base["result_digest"],
                     "first_shortfall_unpaid": unpaid_when_due(base, (_first_short(base) or {}).get("obligation"), plan)},          # R03-50 wf (E)
            "observed_missed_payments": observed, "covenant_headroom_min_cash": headroom, "counterfactuals": cfs,
            "scenario_default": sorted({i for c in cfs for i in c["accelerated"]}), "unknown": unknown, "buckets": buckets(plan, terms),
            "min_cash_definition": min_cash_measures(base, terms),                                      # R03-51 xd (XD-DEBT-02)
            "plan_exact": base_x,                                                                        # R03-52 xd (XD-SPLIT-02)
            "cross_links": [[x["from"], x["to"]] for x in terms.get("cross_default") or []],                  # R03-52 xd (XD-ACC-05): read as cross-acceleration
            "statement": "counterfactual readings of the stated terms only: not a legal interpretation, not a forecast; guarantees are never assumed"}


T = {"en": {"h": "Stated debt terms: counterfactual readings", "basis": {"SOURCE": "stated by a source", "ASSUMPTION": "assumed (hypothetical)"},
            "lead": "These readings apply the debt terms you stated ({basis}) to copies of the plan. The plan itself, its answer and its fingerprint are unchanged; nothing is saved.",
            "plan_first": "Plan as entered: first listed payment not paid: {x}.", "none": "none", "cf": "Counterfactual {n}{ch}: first listed payment not paid: {x}.",
            "acc": "{i} accelerated on {d}, read as taking effect that day (path: {p}).", "mv": "{id} moved from {a} to {b} (not counted twice).", "drop": "Draw {a} unavailable once {t} occurs.", "drop_av": "Draw {a} unavailable: its stated condition does not hold.",
            "cyc": "Circular cross-acceleration link {p}: each instrument is accelerated once.", "rb": "Minimum balance breached on {d} ({t}): a covenant event, not a missed payment.",
            "chg": "{id}: plan {a}; counterfactual {b}.", "unk": "Still unknown: {u}.", "obs": "Missed in the plan as entered: {x}.",
            "st": {"PAID": "paid", "SHORT_WHEN_DUE": "short when due", "ORDER_DEPENDENT": "not decided", "ALLOCATION_DEPENDENT": "not decided: a split of the eligible cash pays it",
                   "DAY_SHORTFALL_PRIORITY_UNKNOWN": "short with the other payments due that day; which of them is unpaid depends on a priority that is not stated", "other": "not decided from the stated inputs"},
            "choice": {"TRUE": "occurs", "FALSE": "does not occur", "CURED": "cured", "NOT_CURED": "not cured"},
            "split": "not decided: the two tested rules leave it short, but a split of the eligible cash pays it with every earlier payment; which cash pays which payment decides it, and the plan does not state it",
            "conf": "First payment short under every allocation of the eligible cash: {x}."},
     "fr": {"h": "Modalités de dette indiquées : lectures contrefactuelles", "basis": {"SOURCE": "indiquées par une source", "ASSUMPTION": "supposées (hypothèse)"},
            "lead": "Ces lectures appliquent les modalités de dette que vous avez indiquées ({basis}) à des copies du plan. Le plan, sa réponse et son empreinte sont inchangés ; rien n’est enregistré.",
            "plan_first": "Plan tel que saisi : premier paiement listé non payé : {x}.", "none": "aucun", "cf": "Contrefactuel {n}{ch} : premier paiement listé non payé : {x}.",
            "acc": "{i} exigible par anticipation le {d}, lu comme prenant effet ce jour-là (chemin : {p}).", "mv": "{id} déplacé du {a} au {b} (compté une seule fois).", "drop": "Tirage {a} indisponible dès que {t} survient.", "drop_av": "Tirage {a} indisponible : sa condition indiquée n’est pas remplie.",
            "cyc": "Lien d’exigibilité anticipée croisée circulaire {p} : chaque instrument n’est devancé qu’une fois.", "rb": "Solde minimal franchi le {d} ({t}) : un événement de clause, pas un paiement manqué.",
            "chg": "{id} : plan {a} ; contrefactuel {b}.", "unk": "Encore inconnu : {u}.", "obs": "Manqué dans le plan tel que saisi : {x}.",
            "st": {"PAID": "payé", "SHORT_WHEN_DUE": "manque à l’échéance", "ORDER_DEPENDENT": "non tranché", "ALLOCATION_DEPENDENT": "non tranché : une répartition de la trésorerie admissible le paie",
                   "DAY_SHORTFALL_PRIORITY_UNKNOWN": "à court avec les autres paiements dus ce jour-là ; lequel reste impayé dépend d’une priorité non indiquée", "other": "non tranché à partir des données indiquées"},
            "choice": {"TRUE": "survient", "FALSE": "ne survient pas", "CURED": "corrigé", "NOT_CURED": "non corrigé"},
            "split": "non tranché : les deux règles testées le laissent à court, mais une répartition de la trésorerie admissible le paie avec chaque paiement antérieur ; c’est la trésorerie affectée à chaque paiement qui décide, et le plan ne l’indique pas",
            "conf": "Premier paiement à court quelle que soit l’affectation de la trésorerie admissible : {x}."}}


def _shown(x, f, u):
    """R03-52 xd (XD-SPLIT-02): the first unpaid payment to show: the allocation-aware annex when present, else the stored reading."""
    return (x["first_shortfall"], x["first_shortfall_unpaid"]) if x is not None else (f, u)


def html(res: dict, lang: str, *, esc, num=str) -> str:
    L = T["fr" if lang == "fr" else "en"]
    fx = lambda f, u=None: (f"{f['obligation']} ({f['date']}" + (", " + L["split"] if f.get("state") == ALLOCATION_DEPENDENT else (", " + unpaid_text(u, lang, num) if u else "")) + ")") if f else L["none"]  # noqa: E731   R03-50 wf (E): with its unpaid amount
    px = res.get("plan_exact"); pf, pu = _shown(px, res["plan"]["first_shortfall"], res["plan"].get("first_shortfall_unpaid"))
    out = [f'<section data-debt-terms="{esc(res["basis"])}"><h3>{esc(L["h"])}</h3><p>{esc(L["lead"].format(basis=L["basis"][res["basis"]]))}</p>',
           f'<p data-debt-plan-first="{esc((pf or {}).get("obligation") or "")}" data-debt-plan-first-state="{esc((pf or {}).get("state") or "")}" data-debt-plan-unpaid="{esc((pu or {}).get("unpaid") or "")}">{esc(L["plan_first"].format(x=fx(pf, pu)))}</p>']
    dt_ = unpaid_detail_text(pu, lang, num)                                                              # R03-51 xd (XD-DEBT-01)
    if dt_:
        out.append(f'<p data-debt-first-detail="plan">{esc(dt_)}</p>')
    if px and px["first_confirmed"] and px["first_confirmed"] != pf:                                     # R03-52 xd: the first confirmed one, with its amount
        out.append(f'<p data-debt-plan-confirmed="{esc(px["first_confirmed"]["obligation"])}">{esc(L["conf"].format(x=fx(px["first_confirmed"], px["first_confirmed_unpaid"])))}</p>')
        dc_ = unpaid_detail_text(px["first_confirmed_unpaid"], lang, num)
        if dc_:
            out.append(f'<p data-debt-first-detail="plan-confirmed">{esc(dc_)}</p>')
    al_ = atleast_text(px, lang, num)
    if al_:
        out.append(f'<p data-debt-unpaid-at-least="{esc(px.get("unpaid_under_every_allocation_at_least") or px.get("first_confirmed_unpaid_at_least"))}" data-debt-joint="{int(px.get("unpaid_under_every_allocation_at_least") is not None)}">{esc(al_)}</p>')
    if res["observed_missed_payments"]:
        out.append(f'<p>{esc(L["obs"].format(x=", ".join(res["observed_missed_payments"])))}</p>')
    for n, c in enumerate(res["counterfactuals"], 1):
        ch = (" (" + ", ".join(choice_words(k, v, lang) for k, v in c["choices"].items()) + ")") if c["choices"] else ""   # R03-52 xd (XD-UNKNOWN-KEY)
        li = [L["acc"].format(i=i, d=a["effective"], p=" → ".join(a["path"])) for i, a in c["accelerated"].items()] + [L["mv"].format(id=m["id"], a=m["from"], b=m["to"]) for m in c["moved"]]
        li += [(L["drop_av"] if str(r_["trigger"]) == f'AV-{r_["action"]}' else L["drop"]).format(a=r_["action"], t=r_["trigger"]) for r_ in c["draws_removed"]]   # R03-52 xd: no internal AV- id + [L["cyc"].format(p=" → ".join(p)) for p in c["circular_links"]]
        cx = c.get("exact"); cf_, cu_ = _shown(cx, c["first_shortfall"], c.get("first_shortfall_unpaid"))       # R03-52 xd (XD-SPLIT-03)
        li += ([unpaid_detail_text(cu_, lang, num)] if unpaid_detail_text(cu_, lang, num) else [])        # R03-51 xd
        if cx and cx["first_confirmed"] and cx["first_confirmed"] != cf_:
            li.append(L["conf"].format(x=fx(cx["first_confirmed"], cx["first_confirmed_unpaid"])))
        if atleast_text(cx, lang, num):
            li.append(atleast_text(cx, lang, num))
        chg = cx["changed_vs_plan"] if cx else c["changed_vs_plan"]
        li += [L["rb"].format(d=b["date"], t=b["trigger"]) for b in c["reserve_breaches"]] + [L["chg"].format(id=k, a=L["st"].get(v["plan"], L["st"]["other"]), b=L["st"].get(v["counterfactual"], L["st"]["other"])) for k, v in chg.items()]   # R03-52 xd: words, never a stored state code
        out.append(f'<div data-debt-counterfactual="{n}" data-debt-first="{esc((cf_ or {}).get("obligation") or "")}" data-debt-first-state="{esc((cf_ or {}).get("state") or "")}" data-debt-unpaid="{esc((cu_ or {}).get("unpaid") or "")}"><p><strong>{esc(L["cf"].format(n=n, ch=ch, x=fx(cf_, cu_)))}</strong></p><ul class=c>'
                   + "".join(f"<li>{esc(x)}</li>" for x in li) + "</ul></div>")
    if res["unknown"]:
        out.append(f'<p class="una" data-debt-unknown="{esc(",".join(res["unknown"]))}">{esc(L["unk"].format(u=", ".join(unknown_words(k, lang) for k in res["unknown"])))}</p>')   # R03-52 xd: words, keys kept in data
    out.append(min_cash_html(res.get("min_cash_definition"), lang, esc=esc, num=num))
    nl = NOTES["fr" if lang == "fr" else "en"]                                                          # R03-52 xd (XD-ACC-05): the acceleration note only
    sel = ([nl[0]] if any(c["accelerated"] for c in res["counterfactuals"]) else []) + ([nl[1]] if res.get("cross_links") else [])   # when one is read,
    if sel:                                                                                              # the link note only when a link is stated
        out.append(f'<ul class="una" data-debt-acceleration-notes="{len(sel)}">' + "".join(f"<li>{esc(x)}</li>" for x in sel) + "</ul>")
    return "".join(out) + "</section>"


# R03-52 xd (XD-ACC-05): what an acceleration and a link between instruments mean in these readings (MASTER s7: potential vs effective
# acceleration, cross-default vs cross-acceleration; no lender action inferred from silence)
NOTES = {"en": ["Each acceleration above is read as taking effect on the date shown (after any grace or cure period). The terms as typed do not say whether it is automatic or needs the lender's notice or decision, so it is a possible acceleration read as if exercised, not a lender action that has happened.",
                "A link between two instruments is read as cross-acceleration: B becomes due when A is accelerated. A cross-default (an event of default under A that is also one under B, without A being accelerated) is read only when you state it as a trigger of B, for example: B's trigger is A's payment being missed."],
         "fr": ["Chaque exigibilité anticipée ci-dessus est lue comme prenant effet à la date indiquée (après tout délai de grâce ou de correction). Les modalités saisies ne disent pas si elle est automatique ou si elle exige un avis ou une décision du prêteur : c’est une exigibilité possible lue comme exercée, pas une action du prêteur qui a eu lieu.",
                "Un lien entre deux instruments est lu comme une exigibilité anticipée croisée : B devient exigible quand A l’est. Un défaut croisé (un cas de défaut sous A qui en est aussi un sous B, sans que A soit devenu exigible) n’est lu que si vous l’indiquez comme déclencheur de B, par exemple : le déclencheur de B est le paiement manqué de A."]}


MCD_T = {"en": {"p": "Minimum balance {t} ({m}): the terms do not say which cash counts. On total cash (restricted and escrow accounts included) it is first below the minimum on {a}; on cash free for any use, on {b}. The readings above use total cash, so whether this covenant is breached depends on that definition.",
                "never": "never in the tested period"},
         "fr": {"p": "Solde minimal {t} ({m}) : les modalités ne disent pas quelle trésorerie compte. Sur la trésorerie totale (comptes restreints et séquestres compris), il passe sous le minimum pour la première fois le {a} ; sur la trésorerie libre de tout usage, le {b}. Les lectures ci-dessus utilisent la trésorerie totale : le manquement à cette clause dépend donc de cette définition.",
                "never": "jamais sur la période testée"}}


def min_cash_html(rows, lang, *, esc, num=str) -> str:
    """R03-51 xd (XD-DEBT-02): EN/FR words for min_cash_measures(); '' when the two definitions agree."""
    if not rows:
        return ""
    L = MCD_T["fr" if lang == "fr" else "en"]
    dates = lambda v: " / ".join(sorted({x or L["never"] for x in v})) or L["never"]  # noqa: E731
    return "".join(f'<p class="una" data-min-cash-definition="{esc(r_["trigger"])}">{esc(L["p"].format(t=r_["trigger"], m=num(r_["minimum"]), a=dates(r_["total_cash_first_below"]), b=dates(r_["any_use_cash_first_below"])))}</p>' for r_ in rows)


from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(T)                                                         # French typography (no-break space before : ; ! ?)
_frtypo.fr_tables(UNPAID_T)
_frtypo.fr_tables(MCD_T)
_frtypo.fr_tables(NOTES)
_frtypo.fr_tables(ATLEAST_T)
_frtypo.fr_tables(UNK_T)                                                     # R03-51 xd                                                  # R03-50 wf (E)
