"""R03-42 wd (A05.01-A05.08, A04.03): which condition decides a funding-plan result, and why — read from the result only.

Nothing here is stored or changes a result: the plan engine's result (and its result_digest, saved briefs, comparisons and replays)
is exactly as before. The funding page, its printable brief and its preview show this explanation beside the result.

For the first listed payment that is not paid when due (date order, then listed order) it names the deciding conditions:
  ELIGIBLE_CASH_SHORT      the cash that may pay this use when it is due is less than the amount due
  INELIGIBLE_CASH_HELD     more cash was held at that moment but may not pay this use (total cash is not payable cash)
  INFLOW_AFTER_DUE_DATE    the next cash in arrives after the due date (a later receipt does not cure a payment short when due)
  INFLOW_NOT_RUN           a receipt, draw or issue supplies nothing in this run (timing unknown, expected close not selected)
  TIMING_DECIDES           a payment short while an item of unknown date is left out: classified UNKNOWN_INPUT, not FAILED_OBLIGATION
                           (R03-42 IR42-401..408: ANY item of unknown date, of any kind, kept out or blocked; no 'cannot cure' proof is attempted.
                           An undated repayment is labelled ITEM_NOT_RUN, still TIMING_DECIDES)
  SAME_DAY_ORDER           the result depends on the same-day order of a receipt and the payment (both tested, none stated)
  WHICH_CASH_FIRST         R03-43 xd (R0343-XD-ALLOC-01): the result depends on which eligible cash pays first (most restricted or least restricted);
                           the same-day order does not change it. A plan cannot state this allocation, so both are tested; stating an order would not help.
                           Classification ALLOCATION_DEPENDENT when the allocation alone decides it (the engine's state stays ORDER_DEPENDENT)
  STATED_ORDER             a single stated (source or assumed) same-day order was used
  PAYMENT_PRIORITY         several payments are due that day with no stated priority
  ELIGIBILITY_UNKNOWN      cash with unknown permitted uses was held, so the payment is neither paid nor failed
  MODEL_LIMIT              the amount is not determined by the model (e.g. interest after a principal change)
and classifies the answer: FAILED_OBLIGATION, ORDER_DEPENDENT, UNKNOWN_INPUT, MODEL_LIMIT, COVERED, NOT_SHOWN (only other
reasons) or NOT_RUN. A covered result names its closest point (the lowest cash that may pay a listed payment right after it)
and never extends beyond the horizon. Conversions that would create shares but are blocked make the share count after the
plan NOT DETERMINED (the engine's figure excludes them)."""
from __future__ import annotations

from decimal import Decimal as D

SCHEMA = "yuclaw.fplan-controlling/1"          # a derived explanation (never saved, never part of a digest)
INFLOW_REASONS = ("EXPECTED_CLOSE_NOT_CONFIRMED", "TIMING_UNKNOWN")
SHARE_CREATING = ("CONVERT", "MIXED")
_BLOCKED_KIND = {"SHARE_POLICY_MISSING": "UNKNOWN_INPUT", "CASH_IN_LIEU_TERMS_MISSING": "UNKNOWN_INPUT", "CONVERSION_TERM_MISSING": "UNKNOWN_INPUT",
                 "PARTIAL_SETTLEMENT_POLICY_MISSING": "UNKNOWN_INPUT", "TIMING_UNKNOWN": "UNKNOWN_INPUT", "UNSUPPORTED_CONTRACT_FEATURE": "MODEL_LIMIT"}
_OTHER = {"FOREIGN_CURRENCY_ITEM_NOT_CONVERTED": "MODEL_LIMIT", "UNRESOLVED_SETTLEMENT_POLICY_OR_FEATURE": "MODEL_LIMIT", "UNRESOLVED_SHARE_COUNT": "UNKNOWN_INPUT",
          "OPENING_DATE_UNKNOWN": "UNKNOWN_INPUT", "RECEIPT_ELIGIBILITY_UNKNOWN": "UNKNOWN_INPUT", "FUNDING_UNRESOLVED_AFTER_UNKNOWN_OUTFLOW": "UNKNOWN_INPUT",
          "CONDITIONAL_EXAMPLE_NOT_A_COMPLETE_STATEMENT": "CONDITIONAL"}


def _d(v):
    return None if v is None else D(str(v))


def _f(v) -> str | None:
    if v is None:
        return None
    v = D(str(v))
    return format(v.normalize(), "f") if v != 0 else "0"


def _kind_of(state: str | None) -> str:
    s_ = state or ""
    if s_ == "ORDER_DEPENDENT":
        return "ORDER_DEPENDENT"
    if s_ == "NOT_DETERMINED_ELIGIBILITY_UNKNOWN":
        return "UNKNOWN_INPUT"
    if s_.startswith(("UNRESOLVED", "MODEL_INPUT_CONFLICT")):
        return "MODEL_LIMIT"
    return "FAILED_OBLIGATION"


def depends_on(res: dict, oid: str) -> set:
    """R03-43 xd: which tested dimension changes this payment's outcome when it alone changes: ORDER (same-day order), ALLOCATION
    (most or least restricted cash first) or PLACEMENT (transfers before or after the day's payments). Empty when no two scenarios that
    differ in one dimension only disagree (for example a difference seen only among same-day payment interleavings)."""
    val = {}
    for s_ in res.get("scenarios") or []:
        x = next((y for y in s_["outcomes"]["obligations"] if y["id"] == oid), None)
        if x is not None:
            val[(s_.get("order"), s_.get("allocation"), s_.get("placement"))] = (x["paid"], x["unpaid"], x["state"])
    out = set()
    for a, va in val.items():
        for b, vb in val.items():
            diff = [i for i in range(3) if a[i] != b[i]]
            if va != vb and len(diff) == 1:
                out.add(("ORDER", "ALLOCATION", "PLACEMENT")[diff[0]])
    return out


def _row(scen: dict, oid: str):
    return next((r for r in scen["outcomes"]["rows"] if r["id"] == oid and r["kind"] == "payment"), None)


def blocked_share_actions(res: dict, plan: dict | None) -> list:
    """Blocked settlements that would create shares (conversion or mixed settlement with a share leg)."""
    if not plan:
        return []
    kinds = {a.get("id"): a for a in plan.get("actions") or []}
    out = []
    for b in res.get("blocked") or []:
        a = kinds.get(b.get("action")) or {}
        if a.get("kind") in SHARE_CREATING and (a.get("kind") == "CONVERT" or str(a.get("share_principal") or "0") not in ("0", "")):
            out.append({"action": b["action"], "code": b["code"], **({"exact_single_shares": b["exact_single_shares"]} if b.get("exact_single_shares") else {})})
    return out


SHARE_READING = "yuclaw.fplan-share-reading/1"   # R03-43 xb: derived at read time (never saved, never part of a digest or of semantics/1-4 bytes)


def share_reading(res: dict, plan: dict | None = None) -> dict:
    """R03-43 xb (DC06e, R0342-WD-01 follow-through): ONE reading of the share count after a plan, shared by every current surface
    (page, preview, brief, print, comparison, JSON export). The engine's recorded figures (result.shares) are never changed; this says
    whether they are a determined count:
      DETERMINED       no share-creating step is blocked, unresolved or not run; issued/after are the engine's figures
                       (basis NO_SHARE_STEP: nothing in the plan creates shares; ZERO_ISSUED: a share step ran and created none;
                       SHARES_ISSUED: shares were created under a stated, effective policy)
      UNDETERMINED     a step that would create shares is blocked (missing share policy, conversion term, cash-in-lieu terms,
                       unsupported feature, partial-settlement permission, unknown date), unresolved (equity fraction without a policy,
                       another share class) or not run (equity of unknown timing or unconfirmed close): issued/after are None, never
                       'new shares 0' or 'shares after = opening'
      OPENING_UNKNOWN  the plan states no opening share count
    cash_dependent lists cash results that exclude the cash part of a blocked settlement (a mixed settlement's cash leg, a redemption,
    a cash-in-lieu payment of unstated amount): those are not independently computable. Other cash results stay as computed."""
    sh = res.get("shares") or {}; acts = {a.get("id"): a for a in (plan or {}).get("actions") or []}
    reasons = [dict(b, kind="BLOCKED") for b in blocked_share_actions(res, plan)]
    for ev in sh.get("events") or []:
        st_ = ev.get("state")
        if st_ in ("UNRESOLVED", "BLOCKED_SHARE_CLASS"):
            reasons.append({"action": ev.get("action"), "code": "UNRESOLVED_SHARE_COUNT" if st_ == "UNRESOLVED" else "BLOCKED_SHARE_CLASS", "kind": "UNRESOLVED",
                            **({"exact_single_shares": ev["exact_single_shares"]} if ev.get("exact_single_shares") else {})})
        elif st_ == "NOT_RUN":
            reasons.append({"action": ev.get("action"), "code": ev.get("reason") or "NOT_RUN", "kind": "NOT_RUN"})
    cash_dep = []
    for b in res.get("blocked") or []:
        a = acts.get(b.get("action")) or {}
        if a.get("kind") == "MIXED" and str(a.get("cash_principal") or "0") not in ("0", ""):
            cash_dep.append({"action": b.get("action"), "code": b.get("code"), "what": "CASH_LEG_NOT_RUN", "amount": a.get("cash_amount") or a.get("cash_principal")})
        elif a.get("kind") == "REDEEM":
            cash_dep.append({"action": b.get("action"), "code": b.get("code"), "what": "CASH_LEG_NOT_RUN", "amount": a.get("cash_amount") or a.get("principal")})
        if b.get("code") == "CASH_IN_LIEU_TERMS_MISSING":
            cash_dep.append({"action": b.get("action"), "code": b.get("code"), "what": "CASH_IN_LIEU_NOT_RUN", "amount": None})
    creating = [a for a in acts.values() if a.get("kind") in ("CONVERT", "EQUITY") or (a.get("kind") == "MIXED" and str(a.get("share_principal") or "0") not in ("0", ""))]
    out = {"schema": SHARE_READING, "derived": True, "opening": sh.get("opening"), "share_unit": sh.get("share_unit"), "reasons": reasons, "cash_dependent": cash_dep,
           "engine_recorded": {"issued": sh.get("issued"), "after": sh.get("after")},
           "issued_by_step": [{"action": ev.get("action"), "new_shares": ev.get("new_shares")} for ev in sh.get("events") or [] if ev.get("state") == "ISSUED"]}
    if reasons:
        return out | {"state": "UNDETERMINED", "basis": None, "issued": None, "after": None} | _conversion_status(reasons, sh, acts, "UNDETERMINED")
    if sh.get("opening") is None:
        return out | {"state": "OPENING_UNKNOWN", "basis": None, "issued": sh.get("issued"), "after": None} | _conversion_status(reasons, sh, acts, "OPENING_UNKNOWN")
    basis = "NO_SHARE_STEP" if not creating and not sh.get("events") else ("SHARES_ISSUED" if str(sh.get("issued") or "0") not in ("0", "") else "ZERO_ISSUED")
    return out | {"state": "DETERMINED", "basis": basis, "issued": sh.get("issued"), "after": sh.get("after")} | _conversion_status(reasons, sh, acts, "DETERMINED")


CONVERSION_STATUSES = ("NO_CONVERSION_REQUESTED", "ZERO_ISSUED", "CONVERSION_BLOCKED", "SHARE_COUNT_UNKNOWN", "SUPPORTED_CONVERSION")


def _conversion_status(reasons, sh, acts, state) -> dict:
    """R03-44 ye (order §10): ONE of five conversion statuses, derived at read time from the same reading (never saved; semantics/1-4 bytes,
    results and digests unchanged). Precedence: a blocked conversion first, then any other unknown share count, then what the conversions did.
      CONVERSION_BLOCKED       a conversion (or the share leg of a mixed settlement) is blocked: no count, no per-share or ownership figure
      SHARE_COUNT_UNKNOWN      no conversion is blocked, but the count after the plan is unknown (an equity issue unresolved or not run,
                               another share class, or no opening share count)
      NO_CONVERSION_REQUESTED  the plan asks for no conversion (other share steps, if any, ran and are counted)
      ZERO_ISSUED              the conversions ran under supported terms and created no share (e.g. the whole result was a dropped
                               fraction or paid in cash in lieu)
      SUPPORTED_CONVERSION     the conversions ran under supported terms and created shares (conversion_new_shares)"""
    conv_ids = {i for i, a in acts.items() if a.get("kind") == "CONVERT" or (a.get("kind") == "MIXED" and str(a.get("share_principal") or "0") not in ("0", ""))}
    conv_ev = [ev for ev in sh.get("events") or [] if ev.get("kind") == "CONVERSION" and ev.get("state") == "ISSUED"]
    from fractions import Fraction as _F
    new = sum((_F(str(ev.get("new_shares") or "0")) for ev in conv_ev), _F(0))
    blocked = [r_ for r_ in reasons if r_.get("kind") == "BLOCKED"]
    if blocked:
        st_ = "CONVERSION_BLOCKED"
    elif state != "DETERMINED":
        st_ = "SHARE_COUNT_UNKNOWN"
    elif not conv_ids and not conv_ev:
        st_ = "NO_CONVERSION_REQUESTED"
    else:
        st_ = "SUPPORTED_CONVERSION" if new else "ZERO_ISSUED"
    out = {"conversion_status": st_, "conversion_steps": sorted(conv_ids), "conversion_case": _conversion_case(st_, blocked)}
    if st_ in ("SUPPORTED_CONVERSION", "ZERO_ISSUED"):
        out["conversion_new_shares"] = format(new.numerator) if new.denominator == 1 else f"{new.numerator}/{new.denominator}"
    return out


# R03-45 ze (order §16): six distinct cases. The five R03-44 statuses (machine codes unchanged) keep "conversion blocked" for a missing
# conversion term and for a missing share rule alike, and call every other unknown count "share count unknown". conversion_case (derived at
# read time, never saved) separates them: CONVERSION_TERMS_MISSING when EVERY blocking reason is a term of the conversion itself that is not
# stated (the conversion price or rate, the cash-in-lieu terms); any other block (no fractional-share rule, an unsupported feature, a missing
# partial-settlement permission) stays CONVERSION_BLOCKED; SHARE_COUNT_UNKNOWN reads SHARES_UNRESOLVED.
TERMS_MISSING_CODES = ("CONVERSION_TERM_MISSING", "CASH_IN_LIEU_TERMS_MISSING")
CONVERSION_CASES = ("NO_CONVERSION_REQUESTED", "ZERO_ISSUED", "CONVERSION_BLOCKED", "CONVERSION_TERMS_MISSING", "SHARES_UNRESOLVED", "SUPPORTED_CONVERSION")


def _conversion_case(status: str, blocked: list) -> str:
    if status == "CONVERSION_BLOCKED":
        return "CONVERSION_TERMS_MISSING" if blocked and all(b.get("code") in TERMS_MISSING_CODES for b in blocked) else "CONVERSION_BLOCKED"
    return "SHARES_UNRESOLVED" if status == "SHARE_COUNT_UNKNOWN" else status


def controlling(res: dict, plan: dict | None = None) -> dict:
    rd = share_reading(res, plan)
    out = {"schema": SCHEMA, "derived": True, "first_unmet": None, "controls": [], "also": [], "closest": None, "horizon_end": (res.get("scope") or {}).get("horizon_end"),
           "after_horizon": [k.get("item") for k in (res.get("scope") or {}).get("listed_after_horizon") or []], "shares_not_determined": rd["reasons"], "share_reading": rd}
    if res.get("state") in ("INVALID", "ORDERING_UNRESOLVED") or not res.get("scenarios"):
        out["classification"] = "NOT_RUN"
        out["controls"] = [{"code": "PLAN_NOT_RUN", "problems": [p.get("code") for p in res.get("problems") or []] or list((res.get("claim") or {}).get("reasons") or [])}]
        return _read_time(res, plan, out)
    sts = res.get("obligation_states") or {}; scen = res["scenarios"]
    listed = scen[0]["outcomes"]["obligations"]
    order = {o["id"]: n for n, o in enumerate(listed)}
    unmet = sorted((o for o in listed if sts.get(o["id"]) != "PAID"), key=lambda o: (o.get("date") or "9999-99-99", order[o["id"]]))
    reasons = [r_ for r_ in (res.get("claim") or {}).get("reasons") or [] if r_ != "LISTED_OBLIGATIONS_NOT_ALL_PAID"]
    out["also"] = reasons
    if not unmet:
        if len(res.get("orders_tested") or []) == 1:
            out["controls"].append({"code": "STATED_ORDER", "order": res["orders_tested"][0]})
        if (res.get("claim") or {}).get("state", "").startswith("LISTED_OBLIGATIONS_COVERED"):
            out["classification"] = "COVERED"
        else:
            kinds = [_BLOCKED_KIND.get(b.get("code"), "MODEL_LIMIT") for b in res.get("blocked") or []] + [_OTHER.get(r_.split(":")[0], "INCONCLUSIVE_SEARCH" if r_.startswith("UNTESTED_SAME_DAY_ORDERS") else ("UNKNOWN_INPUT" if r_.startswith(("TIMING_UNKNOWN", "SOURCE_CONTEXT_")) else "MODEL_LIMIT" if r_.startswith(("MODEL_INPUT_CONFLICT", "INTEREST_SCOPE_UNRESOLVED", "TRANSFER_NOT_COMPUTED")) else "NOT_SHOWN")) for r_ in reasons]
            out["classification"] = next((k for k in ("UNKNOWN_INPUT", "MODEL_LIMIT", "INCONCLUSIVE_SEARCH", "CONDITIONAL") if k in kinds), "NOT_SHOWN")
            out["blocked"] = [{"action": b.get("action"), "code": b.get("code")} for b in res.get("blocked") or []]
        low = None
        for s_ in scen:
            for r in s_["outcomes"]["rows"]:
                if r["kind"] != "payment" or "shortfall" in r or r.get("amount") is None:
                    continue
                m = sum((_d(r["balances_after"][k]) for k in r.get("eligible_accounts") or []), D(0))
                if low is None or m < low[0]:
                    low = (m, r["id"], r["date"])
        if low is not None:
            out["closest"] = {"item": low[1], "date": low[2], "eligible_after": _f(low[0])}
        return _read_time(res, plan, out)
    o = unmet[0]; oid = o["id"]; st = sts.get(oid)
    per = []
    for s_ in scen:
        x = next(y for y in s_["outcomes"]["obligations"] if y["id"] == oid)
        per.append({"scenario": s_["name"], "order": s_["order"], "allocation": s_["allocation"], "paid": x["paid"], "unpaid": x["unpaid"], "state": x["state"]})
    out["first_unmet"] = {"id": oid, "label": o.get("label"), "date": o.get("date"), "due": o.get("due"), "state": st, "by_scenario": per}
    grp = next((g for g in res.get("same_day") or [] if oid in g.get("payments", []) and g.get("which_payment_is_short") in ("DEPENDS_ON_PAYMENT_PRIORITY", "UNRESOLVED_PRIORITY_UNKNOWN", "ALLOCATION_UNCERTAIN")), None)
    if grp is not None:                                                       # payments sharing a day with no stated priority: the day is the unit, not one payment
        out["first_unmet"] = {"id": ", ".join(grp["payments"]), "label": None, "date": grp["date"], "due": grp.get("due"), "state": st, "same_day_group": list(grp["payments"]),
                              "paid": grp.get("paid"), "day_shortfall": grp.get("day_shortfall"), "by_scenario": []}
    out["classification"] = _kind_of(st)
    c = out["controls"]
    if st == "ORDER_DEPENDENT":
        dims = depends_on(res, oid)                                           # R03-43 xd (R0343-XD-ALLOC-01): name the dimension that decides it
        if "ALLOCATION" in dims:
            ba = {}
            for p_ in per:
                ba.setdefault(p_["allocation"], {"paid": p_["paid"], "unpaid": p_["unpaid"]})
            c.append({"code": "WHICH_CASH_FIRST", "by_allocation": ba})
        if dims - {"ALLOCATION"} or not dims:
            by = {}
            for p_ in per:
                by.setdefault(p_["order"], {"paid": p_["paid"], "unpaid": p_["unpaid"]})
            c.append({"code": "SAME_DAY_ORDER", "by_order": by})
        if dims == {"ALLOCATION"}:
            out["classification"] = "ALLOCATION_DEPENDENT"
    elif len(res.get("orders_tested") or []) == 1:
        c.append({"code": "STATED_ORDER", "order": res["orders_tested"][0]})
    for g in res.get("same_day") or []:
        if oid in g.get("payments", []) and g.get("which_payment_is_short") in ("DEPENDS_ON_PAYMENT_PRIORITY", "UNRESOLVED_PRIORITY_UNKNOWN", "ALLOCATION_UNCERTAIN"):
            c.append({"code": "PAYMENT_PRIORITY", "date": g["date"], "payments": list(g["payments"]), "due": g.get("due"), "day_shortfall": g.get("day_shortfall"), "which": g["which_payment_is_short"]})
    if st == "NOT_DETERMINED_ELIGIBILITY_UNKNOWN":
        c.append({"code": "ELIGIBILITY_UNKNOWN", "balance": next((y.get("unknown_eligibility_balance") for y in listed if y["id"] == oid), None)})
    if out["classification"] == "MODEL_LIMIT":
        c.append({"code": "MODEL_LIMIT", "state": st, "interest_scope": next((x for x in res.get("interest_scope") or [] if x.get("item") == oid), None)})
    short = [p_ for p_ in per if p_["unpaid"] not in (None, "0")]
    if grp is None and (out["classification"] == "FAILED_OBLIGATION" or (st == "ORDER_DEPENDENT" and short)):
        rows = [(s_, _row(s_, oid)) for s_ in scen]
        rows = [(s_, r) for s_, r in rows if r is not None and "shortfall" in r]
        if rows:
            elig = sorted({_f(r["paid"]) for _s, r in rows}, key=D)
            c.append({"code": "ELIGIBLE_CASH_SHORT", "eligible_cash_when_due": elig[0] if len(elig) == 1 else elig, "due": o.get("due"), "unpaid": short[0]["unpaid"] if len({p_["unpaid"] for p_ in short}) == 1 else [p_["unpaid"] for p_ in short]})
            held = []
            for s_, r in rows:
                inel = _d(r["total_cash_after"]) - sum((_d(r["balances_after"][k]) for k in r.get("eligible_accounts") or []), D(0))
                lots = sorted(k.split("|", 1)[1] for k, v in r["balances_after"].items() if k not in (r.get("eligible_accounts") or []) and _d(v) > 0)
                held.append((inel, lots))
            amt = min(h[0] for h in held)
            if amt > 0:
                c.append({"code": "INELIGIBLE_CASH_HELD", "amount": _f(amt), "uses": sorted({u for h in held for u in h[1]})})
            s0, _r0 = rows[0]
            nxt = next((r for r in s0["outcomes"]["rows"] if r["kind"] == "receipt" and (r.get("date") or "") > (o.get("date") or "")), None)
            if nxt is not None:
                c.append({"code": "INFLOW_AFTER_DUE_DATE", "item": nxt["id"].split(":")[0], "date": nxt["date"], "amount": _f(nxt["amount"])})
    cash_in = _cash_in_ids(plan)
    for k in res.get("kept_out") or []:
        if k.get("reason") in INFLOW_REASONS:
            if cash_in is None or k["item"] in cash_in:
                c.append({"code": "INFLOW_NOT_RUN", "item": k["item"], "reason": k["reason"]})
            else:                                                             # IR42-01: an undated repayment is not cash in
                c.append({"code": "ITEM_NOT_RUN", "item": k["item"], "reason": k["reason"]})
    if out["classification"] == "FAILED_OBLIGATION" and res.get("fx_blocked"):  # R03-52 xf (XF52-FX-BLOCKED-01): unconverted foreign cash
        from v9.delta import allocexact as AX                                 # is left out, never zero: it may pay this payment
        fxm = AX.fx_items_that_may_matter(plan, res, (out.get("first_unmet") or {}).get("date"))
        if fxm:
            out["classification"] = "UNKNOWN_INPUT"; c.append({"code": "FX_NOT_CONVERTED_DECIDES", "items": fxm, "payment": oid})
    if out["classification"] == "FAILED_OBLIGATION":
        # R03-42 IR42-401..408 (supersedes IR42-01/201/301): an item of unknown date — any kind, kept out or blocked — might change the
        # result (cash in, a release, a conversion that removes a payment, an interest date …). Proving that NO date could change it was
        # attempted three times and each proof had a hole, so none is claimed: any undated item makes the answer UNKNOWN_INPUT.
        undated = list(dict.fromkeys([k["item"] for k in res.get("kept_out") or [] if k.get("reason") == "TIMING_UNKNOWN"]
                                     + [b_["action"] for b_ in res.get("blocked") or [] if b_.get("code") == "TIMING_UNKNOWN"]
                                     + undated_obligations_that_may_matter(res, plan)))
        if undated:
            out["classification"] = "UNKNOWN_INPUT"; c.append({"code": "TIMING_DECIDES", "items": undated, "payment": oid})
    return _read_time(res, plan, out)


# R03-45 zd (R0345-ZD-UNDATED-OBL-01): an obligation of unknown date only takes cash out. In the ledger every step is monotone (a
# receipt adds, a payment takes greedily from its eligible lots, a transfer moves what is there), so taking cash out at any date cannot
# make a dated payment paid — EXCEPT where the plan has a step whose execution or whose tested cases depend on the cash or the dates:
# a settlement (REDEEM / MIXED) runs only when its cash is funded (an earlier outflow can cancel it and leave its cash for a later
# payment), a conversion, and a transfer (a dated item sharing its day adds the transfers-after-payments cases, IR43-S1-01). Allow-list:
# an undated obligation is left out of the TIMING_DECIDES rule only when the plan is given and has none of these steps.
_OUTFLOW_SAFE_ACTIONS = ("DRAW", "EQUITY", "REPAY")


def undated_obligations_that_may_matter(res: dict, plan: dict | None) -> list:
    ids = [k["item"] for k in res.get("kept_out") or [] if k.get("reason") == "OBLIGATION_DATE_UNKNOWN"]
    if not ids:
        return []
    if plan is not None and all(a.get("kind") in _OUTFLOW_SAFE_ACTIONS for a in plan.get("actions") or []):
        return []
    return ids


def sameday_scope(res: dict, plan: dict | None = None) -> list:
    """R03-44 yc (IR43-S6-03, read time only): the engine builds each same-day row from its FIRST tested scenario and gives the label
    DAY_SHORTFALL_PRIORITY_UNKNOWN in every scenario. Per same-day row with a day shortfall: the unpaid total of the day's payments in EACH
    tested scenario, as each scenario's own outcome rows record it. Nothing recomputed, stored or changed.
    R03-45 zd (R0345-ZD-SAMEDAY-PRIO-01): also a row whose first scenario PAYS the day while another tested scenario does not (a transfer
    after the payments, the other allocation): there the engine keeps the listed order, so a payment listed first reads 'paid' although
    the day is short and no priority is stated. `priority_dependent` names the payments whose result in such a scenario changes with
    their order (every order of the day's payments is run in that scenario when the plan is given, up to fplan.MAX_SAMEDAY_ORDERS;
    otherwise, or beyond it, every payment of the day). Read only: the recorded states and every digest are unchanged."""
    out = []
    for g in res.get("same_day") or []:
        if not g.get("payments"):
            continue
        per = {}
        for s_ in res.get("scenarios") or []:
            xs = [x for x in s_["outcomes"]["obligations"] if x["id"] in g["payments"]]
            per[s_["name"]] = None if any(x.get("unpaid") is None for x in xs) else _f(sum((D(str(x["unpaid"])) for x in xs), D(0)))
        paid_in = [k for k, v in per.items() if v == "0"]; short_in = [k for k, v in per.items() if v not in (None, "0")]
        row = {"date": g["date"], "payments": list(g["payments"]), "day_unpaid_by_scenario": per, "paid_in": paid_in, "short_in": short_in,
               "label_from": (res.get("scenarios") or [{}])[0].get("name"), "label_applies_to_every_scenario": not paid_in}
        if g.get("day_shortfall") not in (None, "0"):
            out.append(row)
        elif g.get("day_shortfall") == "0" and short_in:                      # R03-45 zd: the first scenario pays the day, another does not
            out.append(row | {"first_scenario_pays_the_day": True, "label_applies_to_every_scenario": False,
                              "priority_dependent": _priority_dependent(res, plan, g, short_in)})
    return out


def _priority_dependent(res: dict, plan: dict | None, g: dict, short_in: list) -> list:
    """R03-45 zd: in each scenario where the day is short, the payments whose paid amount changes with the order of the day's payments."""
    import itertools
    from v9.delta import fplan as F, workspace as w
    ids = list(g["payments"])
    if plan is None or math_factorial(len(ids)) > F.MAX_SAMEDAY_ORDERS:
        return ids
    paid = {}
    try:
        ctx = w.exact_calc() if F.is_exact(plan) else None
        if ctx is not None:
            ctx.__enter__()
        try:
            for s_ in res.get("scenarios") or []:
                if s_["name"] not in short_in:
                    continue
                for perm in itertools.permutations(ids):
                    c, sim, _u, _p = F._scenario(plan, s_["order"], s_["allocation"], {g["date"]: list(perm)}, s_.get("placement") or "BEFORE_PAYMENTS")
                    for x in F._outcomes(plan, c, sim)["obligations"]:
                        if x["id"] in ids:
                            paid.setdefault((s_["name"], x["id"]), set()).add(x["paid"])
        finally:
            if ctx is not None:
                ctx.__exit__(None, None, None)
    except Exception:                                                           # noqa: BLE001 — any failure: every payment of the day (conservative)
        return ids
    return [i for i in ids if any(len(v) > 1 for (sn, pid), v in paid.items() if pid == i)]


def math_factorial(n: int) -> int:
    import math
    return math.factorial(n)


def read_states(res: dict, plan: dict | None = None) -> dict:
    """R03-44 yc (IR43-S6-03): the obligation states as the page states them. Same as the engine's obligation_states, except that a payment
    labelled DAY_SHORTFALL_PRIORITY_UNKNOWN whose day is paid in full in some tested scenario reads ORDER_DEPENDENT (it is paid in that
    order and the day is short in another). R03-45 zd (R0345-ZD-SAMEDAY-PRIO-01): and a payment recorded PAID whose day is short in another
    tested scenario where its result depends on the unstated priority reads ORDER_DEPENDENT. The recorded states (and every digest) are unchanged."""
    sts = dict(res.get("obligation_states") or {})
    for g in sameday_scope(res, plan):
        if g["paid_in"] and g["short_in"]:
            for pid in g["payments"]:
                if sts.get(pid) == "DAY_SHORTFALL_PRIORITY_UNKNOWN":
                    sts[pid] = "ORDER_DEPENDENT"
        for pid in g.get("priority_dependent") or []:
            if sts.get(pid) == "PAID":
                sts[pid] = "ORDER_DEPENDENT"
    for pid in split_payable(res, plan):                                       # R03-51 xf (XF-ALLOC-SPLIT-01): some allocation pays it
        if sts.get(pid) == "SHORT_WHEN_DUE":
            sts[pid] = "ORDER_DEPENDENT"
    if plan:                                                                  # R03-52 xf (XF52-SAMEDAY-RT-01): an untested order of the
        from v9.delta import allocexact as AX                                 # day's receipts and transfers pays it in full
        for pid in AX.sameday_orders(plan, res)["pays"]:
            if sts.get(pid) == "SHORT_WHEN_DUE":
                sts[pid] = "ORDER_DEPENDENT"
    if plan:                                                                  # R03-52 xf (XF52-SAMEDAY-PAID-01): an untested order of the day
        from v9.delta import allocexact as AX                                 # leaves a recorded-PAID payment short
        sf = AX.sameday_fails(plan, res)
        for pid in list(sf["fails"]) + list(sf["not_all_tested"]):
            if sts.get(pid) == "PAID":
                sts[pid] = "ORDER_DEPENDENT"
    if plan:                                                                  # R03-51 xf (XF-SAMEDAY-01): short in every order (only the
        from v9.delta import allocexact as AX                                 # unpaid amount depends on the order) is not 'depends on the order'
        for pid in AX.never_payable(plan, res):
            if sts.get(pid) in ("ORDER_DEPENDENT", "DAY_SHORTFALL_PRIORITY_UNKNOWN"):
                sts[pid] = "SHORT_WHEN_DUE"
    return sts


def split_payable(res: dict, plan: dict | None) -> list:
    """R03-51 xf (XF-ALLOC-SPLIT-01): payments recorded SHORT_WHEN_DUE under both tested allocation rules (no saved rule covering them) that
    an exact check (allocexact) proves payable — with every payment before them — by some split of the eligible cash, in every tested
    same-day order. Such a payment is not a confirmed shortfall: which cash pays which payment decides it. Read only."""
    if not plan:
        return []
    from v9.delta import allocexact as AX
    if not AX.multi_pool(plan, res):
        return []
    sts = res.get("obligation_states") or {}; conf = set(AX.confirmed_short(plan, res))
    return [pid for pid, st in sts.items() if st == "SHORT_WHEN_DUE" and pid not in conf]


def _uses_key(u):
    if u in (None, "", [], "UNKNOWN"):
        return "UNKNOWN"
    if u == "ANY" or u == ["ANY"]:
        return "ANY"
    return tuple(sorted({str(v) for v in u})) if isinstance(u, list) else ("?", str(u))


def transfer_sources(res: dict, plan: dict | None) -> list:
    """R03-44 yc (XR-D02, allow-list): the engine holds cash in lots keyed by (entity, permitted uses); an account name is a label only.
    A transfer that ran is computed as stated only when (1) its source permitted uses are STATED (a list or ANY; a blank field is not a
    statement: the engine then reads the lot of unknown uses) and (2) the plan declares cash of that entity and those uses somewhere (an
    opening account, a receipt, a draw or issue, or an earlier transfer's destination). Otherwise the transfer moves less than stated (usually
    0) without saying why. Returns those transfers: [{id, from_pool, from_uses, reason, stated, moved}]. Read only; the result is unchanged."""
    if not plan:
        return []
    ent0 = plan.get("entity"); held = set()
    for p in (plan.get("opening") or {}).get("pools") or []:
        held.add((p.get("entity", ent0), _uses_key(p.get("permitted_uses"))))
    for r_ in plan.get("receipts") or []:
        held.add((r_.get("entity", ent0), _uses_key(r_.get("permitted_uses"))))
    for a in plan.get("actions") or []:
        if isinstance(a, dict) and a.get("kind") in ("DRAW", "EQUITY"):
            held.add((a.get("entity", ent0), _uses_key(a.get("permitted_uses"))))
    ran = {}
    for s_ in res.get("scenarios") or []:
        for row in s_["outcomes"]["rows"]:
            if row.get("kind") == "transfer":
                ran.setdefault(row["id"], []).append(row.get("transfer_moved"))
    out = []
    trs = sorted((a for a in plan.get("actions") or [] if isinstance(a, dict) and a.get("kind") == "TRANSFER"), key=lambda a: str(a.get("date") or ""))
    for a in trs:
        f_ent = a.get("from_entity", ent0); f_uses = _uses_key(a.get("from_uses")); rule = a.get("restriction_rule") or {}
        if a.get("id") in ran and (f_uses == "UNKNOWN" or (f_ent, f_uses) not in held):
            mv = [v for v in ran[a["id"]] if v is not None]
            out.append({"id": a["id"], "from_pool": a.get("from_pool"), "from_uses": a.get("from_uses"), "stated": a.get("amount"),
                        "moved": sorted({_f(v) for v in mv}, key=D) if mv else None,
                        "reason": "SOURCE_USES_NOT_STATED" if f_uses == "UNKNOWN" else "SOURCE_NOT_DECLARED"})
        t_uses = f_uses if rule.get("kind") == "RETAIN" else _uses_key(rule.get("new_uses"))
        held.add((a.get("to_entity", f_ent) or f_ent, t_uses))
    return out


def _read_time(res: dict, plan: dict | None, out: dict) -> dict:
    """R03-44 yc: the read-time corrections (IR43-S6-03 same-day label scope; XR-D02 undeclared transfer source) and the kind of answer."""
    from v9.delta import cashkind as CK
    c = out["controls"]; fu = out.get("first_unmet") or {}
    if out.get("classification") == "FAILED_OBLIGATION" and fu:
        ids = fu.get("same_day_group") or [fu.get("id")]
        g = next((g for g in sameday_scope(res) if set(ids) & set(g["payments"]) and g["paid_in"] and g["short_in"]), None)
        if g is not None:                                                     # the day is paid in full in a tested order: not a confirmed failure
            out["classification"] = "ORDER_DEPENDENT"; fu["state_read"] = "ORDER_DEPENDENT"
            c.append({"code": "SAMEDAY_LABEL_SCOPE", "date": g["date"], "payments": g["payments"], "paid_in": g["paid_in"], "short_in": g["short_in"],
                      "by_scenario": g["day_unpaid_by_scenario"], "label_from": g["label_from"]})
    for g in sameday_scope(res, plan):                                         # R03-45 zd (R0345-ZD-SAMEDAY-PRIO-01)
        if g.get("first_scenario_pays_the_day") and g.get("priority_dependent"):
            c.append({"code": "SAMEDAY_PRIORITY_SCOPE", "date": g["date"], "payments": g["payments"], "paid_in": g["paid_in"], "short_in": g["short_in"],
                      "by_scenario": g["day_unpaid_by_scenario"], "priority_dependent": g["priority_dependent"]})
            if out.get("classification") == "COVERED":
                out["classification"] = "ORDER_DEPENDENT"
    if out.get("classification") == "ORDER_DEPENDENT" and fu and plan:      # R03-51 xf (XF-SAMEDAY-01)
        from v9.delta import allocexact as AX
        nv = AX.never_payable(plan, res); ids = fu.get("same_day_group") or [fu["id"]]
        if ids and all(i in nv for i in ids):                                 # short in every order: the order changes only the amount unpaid
            out["classification"] = "FAILED_OBLIGATION"; fu["state_read"] = "SHORT_WHEN_DUE"
            c[:] = [x for x in c if x.get("code") not in ("SAME_DAY_ORDER", "WHICH_CASH_FIRST", "PAYMENT_PRIORITY")]
            listed = {o["id"]: o for o in res["scenarios"][0]["outcomes"]["obligations"]}
            for n_, i in enumerate(ids):
                un = sorted({o["unpaid"] for s_ in res["scenarios"] for o in s_["outcomes"]["obligations"] if o["id"] == i and o.get("unpaid") is not None}, key=D)
                c.insert(n_, {"code": "SHORT_IN_EVERY_ORDER", "payment": i, "due": (listed.get(i) or {}).get("due"), "most_available": nv[i],
                              "unpaid_by_scenario": [{"unpaid": u_} for u_ in un]})
    if out.get("classification") == "FAILED_OBLIGATION" and fu and not fu.get("same_day_group") and plan:      # R03-52 xf (XF52-SAMEDAY-RT-01)
        from v9.delta import allocexact as AX
        so = AX.sameday_orders(plan, res)
        if fu["id"] in so["pays"]:                                            # an untested order of the day's receipts/transfers pays it
            wt = so["pays"][fu["id"]]; out["classification"] = "ORDER_DEPENDENT"; fu["state_read"] = "ORDER_DEPENDENT"
            c.append({"code": "SAME_DAY_ORDER_UNTESTED_PAYS", "payment": fu["id"], "date": wt["date"], "order": wt["order"], "paid": wt["paid"],
                      "allocation": wt["allocation"], "orders_total": wt["orders_total"]})
        elif fu["id"] in so["not_all_tested"]:                                # more orders than were run: not a confirmed failure
            nt = so["not_all_tested"][fu["id"]]; out["classification"] = "INCONCLUSIVE_SEARCH"; fu["state_read"] = "NOT_DETERMINED"
            c.append({"code": "SAME_DAY_ORDERS_NOT_ALL_TESTED", "payment": fu["id"], "date": nt["date"], "orders_total": nt["orders_total"], "limit": AX.MAX_DAY_ORDERS})
    if out.get("classification") == "COVERED" and plan:                      # R03-52 xf (XF52-SAMEDAY-PAID-01)
        from v9.delta import allocexact as AX
        sf = AX.sameday_fails(plan, res)
        for pid, wt in sf["fails"].items():                                   # an untested same-day order leaves a listed payment short
            out["classification"] = "ORDER_DEPENDENT"
            c.append({"code": "SAME_DAY_ORDER_UNTESTED_FAILS", "payment": pid, "date": wt["date"], "order": wt["order"], "unpaid": wt["unpaid"],
                      "allocation": wt["allocation"], "orders_total": wt["orders_total"]})
        for pid, nt in sf["not_all_tested"].items():
            if out["classification"] == "COVERED":
                out["classification"] = "INCONCLUSIVE_SEARCH"
            c.append({"code": "SAME_DAY_ORDERS_NOT_ALL_TESTED_PAID", "payment": pid, "date": nt["date"], "orders_total": nt["orders_total"], "limit": AX.MAX_DAY_ORDERS})
    if out.get("classification") == "FAILED_OBLIGATION" and fu and not fu.get("same_day_group") and plan:      # R03-51 xf (XF-ALLOC-SPLIT-01)
        from v9.delta import allocexact as AX
        if AX.multi_pool(plan, res):
            ex = AX.check(plan, res, upto=fu["id"])
            if ex["classification"] == AX.PAYABLE:                            # heuristic rules short, a split pays: not a confirmed failure
                out["classification"] = "ALLOCATION_DEPENDENT"; fu["state_read"] = "ALLOCATION_DEPENDENT"
                from v9.delta import fstated as _FS
                lab = {k: v["label"] for k, v in _FS.lot_labels(plan).items()}
                c.append({"code": "ALLOCATION_SPLIT_PAYS", "payment": fu["id"], "witness": ex["witness"], "witness_run": ex["witness_run"], "runs": len(ex["runs"]),
                          "labels": {k: lab.get(k) or k.split("|", 1)[-1] for d_ in ex["witness"].values() for k in d_}})
            elif ex["classification"] == AX.SHORT:                             # proven, not only tested
                c.append({"code": "NO_ALLOCATION_PAYS", "payment": fu["id"], "unpaid_at_least": ex["unpaid_at_least"], "runs": len(ex["runs"])})
    xs = transfer_sources(res, plan)
    if xs:
        c.append({"code": "TRANSFER_SOURCE_NOT_DECLARED", "transfers": xs})
        out["also"] = list(out.get("also") or []) + [f'TRANSFER_SOURCE_NOT_DECLARED:{x["id"]}' for x in xs]
        if out.get("classification") in ("FAILED_OBLIGATION", "COVERED"):        # either way the stated transfer was not computed as stated
            out["classification_recorded_basis"] = out["classification"]; out["classification"] = "UNKNOWN_INPUT"
    out["answer_kind"] = CK.from_control(out, res)
    return out


def read_claim(res: dict, ctl: dict) -> dict:
    """The coverage statement as the page states it: the engine's claim, except that a read-time reason (an undeclared transfer source)
    withholds a recorded coverage statement and is listed with the recorded reasons. The recorded claim is unchanged (tech section)."""
    c = dict(res.get("claim") or {}); extra = [r_ for r_ in ctl.get("also") or [] if str(r_).startswith("TRANSFER_SOURCE_NOT_DECLARED:")]
    if not extra:
        return c
    rs = sorted(set(list(c.get("reasons") or []) + extra))
    return dict(c, state="NOT_SHOWN", reasons=rs, text=None, recorded_state=(res.get("claim") or {}).get("state"), read_time_reasons=extra)


def _cash_in_ids(plan):
    """Items of the plan that can bring cash to a payment when they happen: receipts, draws, issues, and transfers (a transfer may
    release restricted cash to a use). An undated repayment only takes cash out. None when the plan is not given."""
    if not plan:
        return None
    return {r_["id"] for r_ in plan.get("receipts") or []} | {a["id"] for a in plan.get("actions") or [] if a.get("kind") in ("DRAW", "EQUITY", "TRANSFER")}


# ---------------------------------------------------------------- words (EN/FR; French with ’ and a no-break space before ; : ! ?)
NB = " "
W = {"en": {"h": "What decides this result", "kind": "Kind of answer",
            "k_FAILED_OBLIGATION": "a listed payment is not paid when due", "k_ORDER_DEPENDENT": "depends on the same-day order", "k_UNKNOWN_INPUT": "an input is unknown",
            "k_MODEL_LIMIT": "a limit of the model", "k_COVERED": "listed payments covered within the horizon", "k_NOT_SHOWN": "no coverage statement (see the reasons above)",
            "k_INCONCLUSIVE_SEARCH": "only some orders were tested", "k_CONDITIONAL": "a conditional example", "k_NOT_RUN": "the plan was not run",
            "first": "First listed payment not paid when due: {id} on {date}, {due} due.", "first_nd": "First listed payment not determined: {id} on {date}; its amount is not determined.",
            "first_day": "First day with an unpaid listed payment: {date}.",
            "blocked_item": "{action}: {code}.", "per": "{scen}: paid {paid}, unpaid {unpaid}.",
            "ELIGIBLE_CASH_SHORT": "Cash that may pay this use when it is due: {elig}, less than the {due} due ({unpaid} unpaid).",
            "INELIGIBLE_CASH_HELD": "{amount} more was held at that moment but may not pay this use (permitted uses: {uses}). Total cash is not the cash that can pay.",
            "INFLOW_AFTER_DUE_DATE": "The next cash in, {item} ({amount} on {date}), arrives after the due date. A later receipt does not cure a payment that was short when due.",
            "INFLOW_NOT_RUN": "{item} supplies no cash in this run: {reason}.",
            "ITEM_NOT_RUN": "{item} is left out of this run: {reason}.",
            "SAME_DAY_ORDER": "The same-day order decides it: {by}. No order is stated, so both were tested and no coverage is claimed.",
            "WHICH_CASH_FIRST": "Which eligible cash pays first decides it, not the same-day order: {by}. A plan cannot state which cash pays first, so both were tested and no coverage is claimed. Cash left in a restricted or released account keeps its permitted uses.",
            "k_ALLOCATION_DEPENDENT": "depends on which eligible cash pays first",
            "STATED_ORDER": "Same-day order used: {order} (stated in the plan).",
            "PAYMENT_PRIORITY": "{n} payments ({ids}) totalling {due} are due on {date} with no stated priority; {short} of that total stays unpaid. Which payment is short depends on that priority.",
            "ELIGIBILITY_UNKNOWN": "Cash whose permitted uses are unknown was held ({balance}). Whether it may pay this use is not known, so the payment is neither paid nor failed.",
            "MODEL_LIMIT": "Model limit: {state}. The amount is not used and no figure is invented.",
            "TIMING_DECIDES": "Whether {payment} is paid may depend on when {items} happens, which is not known. The shortfall shown leaves it out; it is not a finding that the payment fails.",
            "PLAN_NOT_RUN": "The plan as stated was not run: {codes}. Correct or remove the item named above; nothing is assumed in its place.",
            "SAMEDAY_PRIORITY_SCOPE": "On {date} the day's payments ({ids}) are paid in full in {paid} but not in {short}. There, which of them is paid depends on their priority, which is not stated, so the result of {dep} is not counted as paid in every tested case.",
            "placement": {"TRANSFERS_BEFORE_PAYMENTS": "transfers before the day's payments", "TRANSFERS_AFTER_PAYMENTS": "transfers after the day's payments"},
            "SAMEDAY_LABEL_SCOPE": "On {date} the day's payments ({ids}) are paid in full in {paid} and short in {short}: the same-day order decides it. The label 'day short, payment priority unknown' comes from the first tested scenario ({first}); it does not apply where the day is paid in full.",
            "TRANSFER_SOURCE_NOT_DECLARED": "{id} moves {stated} from {pool}, but the permitted uses of its source ({uses}) are not stated or match no cash declared in the plan, so the calculation moved {moved}. Whether this transfer pays or drains anything is not known, so no confirmed answer is given. State the permitted uses of the source account.",
            "not_stated": "not stated",
            "covered": "Every listed payment through {hz} is paid in every tested scenario.", "closest": "Closest point: right after {item} on {date}, {m} of cash that may pay listed payments remains.",
            "beyond": "Listed after {hz} and outside this statement: {items}.", "also": "Also preventing a coverage statement: {r}.",
            "shares_nd": "Share count after the plan not determined: share creation is blocked for {acts} ({codes}). The share figures exclude it.",
            "shares_nr": "Share count after the plan not determined: {acts} would issue shares but is not run in this plan ({codes}). The share figures exclude it.",
            "shares_ur": "Share count after the plan not determined: the shares issued by {acts} are not resolved ({codes}).",
            "cash_dep": "Cash figures on this page exclude {what} of {act} ({code}): they depend on that blocked step and are not a complete cash result.",
            "cash_dep_leg": "the cash leg ({amount})", "cash_dep_cil": "a cash payment in lieu of the fractional share (amount not stated)",
            "order": {"PAYMENTS_FIRST": "payments first", "RECEIPTS_FIRST": "receipts first"}, "alloc": {"NARROWEST_FIRST": "most restricted cash first", "WIDEST_FIRST": "least restricted cash first"}, "paid_unpaid": "{o}: paid {p}, unpaid {u}", "unknown": "unknown"},
     "fr": {"h": "Ce qui décide ce résultat", "kind": "Nature de la réponse",
            "k_FAILED_OBLIGATION": "un paiement listé n’est pas payé à l’échéance", "k_ORDER_DEPENDENT": "dépend de l’ordre le même jour", "k_UNKNOWN_INPUT": "une donnée est inconnue",
            "k_MODEL_LIMIT": "une limite du modèle", "k_COVERED": "paiements listés couverts dans l’horizon", "k_NOT_SHOWN": "aucun énoncé de couverture (voir les raisons ci-dessus)",
            "k_INCONCLUSIVE_SEARCH": "seuls certains ordres ont été testés", "k_CONDITIONAL": "un exemple conditionnel", "k_NOT_RUN": "le plan n’a pas été calculé",
            "first": f"Premier paiement listé non payé à l’échéance{NB}: {{id}} le {{date}}, {{due}} dû.", "first_nd": f"Premier paiement listé non déterminé{NB}: {{id}} le {{date}}{NB}; son montant n’est pas déterminé.",
            "first_day": f"Premier jour avec un paiement listé impayé{NB}: {{date}}.",
            "blocked_item": f"{{action}}{NB}: {{code}}.", "per": f"{{scen}}{NB}: payé {{paid}}, impayé {{unpaid}}.",
            "ELIGIBLE_CASH_SHORT": f"Trésorerie pouvant payer cet usage à l’échéance{NB}: {{elig}}, inférieure aux {{due}} dus ({{unpaid}} impayé).",
            "INELIGIBLE_CASH_HELD": f"{{amount}} de plus était détenu à ce moment mais ne peut pas payer cet usage (usages permis{NB}: {{uses}}). La trésorerie totale n’est pas la trésorerie qui peut payer.",
            "INFLOW_AFTER_DUE_DATE": f"La prochaine entrée de trésorerie, {{item}} ({{amount}} le {{date}}), arrive après l’échéance. Une entrée ultérieure ne régularise pas un paiement insuffisant à l’échéance.",
            "INFLOW_NOT_RUN": f"{{item}} n’apporte aucune trésorerie dans ce calcul{NB}: {{reason}}.",
            "ITEM_NOT_RUN": f"{{item}} est exclu de ce calcul{NB}: {{reason}}.",
            "SAME_DAY_ORDER": f"L’ordre le même jour décide{NB}: {{by}}. Aucun ordre n’est indiqué{NB}; les deux ont été testés et aucune couverture n’est affirmée.",
            "WHICH_CASH_FIRST": f"C’est la trésorerie admissible utilisée en premier qui décide, pas l’ordre le même jour{NB}: {{by}}. Un plan ne peut pas indiquer quelle trésorerie paie en premier{NB}; les deux cas ont été testés et aucune couverture n’est affirmée. La trésorerie laissée dans un compte restreint ou libéré garde ses usages permis.",
            "k_ALLOCATION_DEPENDENT": "dépend de la trésorerie admissible utilisée en premier",
            "STATED_ORDER": f"Ordre le même jour utilisé{NB}: {{order}} (indiqué dans le plan).",
            "PAYMENT_PRIORITY": f"{{n}} paiements ({{ids}}) totalisant {{due}} sont dus le {{date}} sans priorité indiquée{NB}; {{short}} de ce total reste impayé. Le paiement insuffisant dépend de cette priorité.",
            "ELIGIBILITY_UNKNOWN": f"De la trésorerie dont les usages permis sont inconnus était détenue ({{balance}}). On ne sait pas si elle peut payer cet usage{NB}: le paiement n’est ni payé ni en défaut.",
            "MODEL_LIMIT": f"Limite du modèle{NB}: {{state}}. Le montant n’est pas utilisé et aucun chiffre n’est inventé.",
            "TIMING_DECIDES": f"Le paiement de {{payment}} peut dépendre de la date de {{items}}, qui n’est pas connue. L’insuffisance affichée l’exclut{NB}; ce n’est pas un constat de défaut de paiement.",
            "PLAN_NOT_RUN": f"Le plan tel qu’indiqué n’a pas été calculé{NB}: {{codes}}. Corrigez ou retirez l’élément nommé ci-dessus{NB}; rien n’est supposé à sa place.",
            "SAMEDAY_PRIORITY_SCOPE": "Le {date}, les paiements du jour ({ids}) sont payés en totalité dans {paid} mais pas dans {short}. Là, celui qui est payé dépend de leur priorité, qui n’est pas indiquée{nb}; le résultat de {dep} n’est donc pas compté comme payé dans chaque cas testé.",
            "placement": {"TRANSFERS_BEFORE_PAYMENTS": "transferts avant les paiements du jour", "TRANSFERS_AFTER_PAYMENTS": "transferts après les paiements du jour"},
            "SAMEDAY_LABEL_SCOPE": f"Le {{date}}, les paiements du jour ({{ids}}) sont payés en totalité dans {{paid}} et insuffisants dans {{short}}{NB}: l’ordre le même jour décide. La mention «{NB}jour insuffisant, priorité de paiement inconnue{NB}» vient du premier scénario testé ({{first}}){NB}; elle ne s’applique pas là où le jour est payé en totalité.",
            "TRANSFER_SOURCE_NOT_DECLARED": f"{{id}} déplace {{stated}} depuis {{pool}}, mais les usages permis de sa source ({{uses}}) ne sont pas indiqués ou ne correspondent à aucune trésorerie déclarée dans le plan{NB}; le calcul a déplacé {{moved}}. On ne sait pas si ce transfert paie ou vide quoi que ce soit{NB}: aucune réponse confirmée n’est donnée. Indiquez les usages permis du compte source.",
            "not_stated": "non indiqués",
            "covered": "Chaque paiement listé jusqu’au {hz} est payé dans chaque scénario testé.", "closest": f"Point le plus serré{NB}: juste après {{item}} le {{date}}, il reste {{m}} de trésorerie pouvant payer les paiements listés.",
            "beyond": f"Listé après le {{hz}} et hors de cet énoncé{NB}: {{items}}.", "also": f"Empêche aussi un énoncé de couverture{NB}: {{r}}.",
            "shares_nd": f"Nombre d’actions après le plan non déterminé{NB}: création d’actions bloquée pour {{acts}} ({{codes}}). Les chiffres d’actions l’excluent.",
            "shares_nr": f"Nombre d’actions après le plan non déterminé{NB}: {{acts}} émettrait des actions mais n’est pas exécuté dans ce plan ({{codes}}). Les chiffres d’actions l’excluent.",
            "shares_ur": f"Nombre d’actions après le plan non déterminé{NB}: les actions émises par {{acts}} ne sont pas résolues ({{codes}}).",
            "cash_dep": f"Les chiffres de trésorerie de cette page excluent {{what}} de {{act}} ({{code}}){NB}: ils dépendent de cette étape bloquée et ne sont pas un résultat de trésorerie complet.",
            "cash_dep_leg": "la part en espèces ({amount})", "cash_dep_cil": "un paiement en espèces au lieu de la fraction d’action (montant non indiqué)",
            "order": {"PAYMENTS_FIRST": "paiements d’abord", "RECEIPTS_FIRST": "encaissements d’abord"}, "alloc": {"NARROWEST_FIRST": "trésorerie la plus restreinte d’abord", "WIDEST_FIRST": "trésorerie la moins restreinte d’abord"}, "paid_unpaid": "{o}{nb}: payé {p}, impayé {u}", "unknown": "inconnu"}}


def html(ctl: dict, lang: str, *, esc, num, word) -> str:
    """The explanation as HTML. esc/num/word are the page's escaping, number and state-word functions (funding_view)."""
    L = "fr" if lang == "fr" else "en"; x = W[L]
    if L == "fr":                                                             # the shared state-word table predates the typographic rule: this section applies it
        _w = word; word = lambda k, lg: _w(k, lg).replace("'", "’")          # noqa: E731
    n_ = lambda v: num(v, lang) if v is not None and not isinstance(v, list) else (" / ".join(num(y, lang) for y in v) if isinstance(v, list) else x["unknown"])  # noqa: E731
    li = []
    fu = ctl.get("first_unmet")
    J = f"{NB}; " if L == "fr" else "; "
    if fu and fu.get("same_day_group"):
        li.append(f'<li data-first-unmet="{esc(fu["id"])}" data-first-day="{esc(fu["date"])}">{esc(x["first_day"].format(date=fu["date"], ids=", ".join(fu["same_day_group"]), due=n_(fu["due"]), short=n_(fu["day_shortfall"])))}</li>')
    elif fu:
        li.append(f'<li data-first-unmet="{esc(fu["id"])}">{esc((x["first"] if fu["due"] is not None else x["first_nd"]).format(id=fu["id"], date=fu["date"] or "—", due=n_(fu["due"])))}<ul class=c>'
                  + "".join(f'<li>{esc(x["per"].format(scen=(x["order"].get(p["order"]) or word(p["order"], lang)) + ", " + (x["alloc"].get(p["allocation"]) or word(p["allocation"], lang)), paid=n_(p["paid"]), unpaid=n_(p["unpaid"])))}</li>' for p in fu["by_scenario"]) + "</ul></li>")
    for c in ctl.get("controls") or []:
        k = c["code"]
        if k == "ELIGIBLE_CASH_SHORT":
            t_ = x[k].format(elig=n_(c["eligible_cash_when_due"]), due=n_(c["due"]), unpaid=n_(c["unpaid"]))
        elif k == "INELIGIBLE_CASH_HELD":
            t_ = x[k].format(amount=n_(c["amount"]), uses=", ".join(c["uses"]) or x["unknown"])
        elif k == "INFLOW_AFTER_DUE_DATE":
            t_ = x[k].format(item=c["item"], amount=n_(c["amount"]), date=c["date"])
        elif k in ("INFLOW_NOT_RUN", "ITEM_NOT_RUN"):
            t_ = x[k].format(item=c["item"], reason=word(c["reason"], lang))
        elif k == "SAME_DAY_ORDER":
            t_ = x[k].format(by=J.join(x["paid_unpaid"].format(o=x["order"].get(o, o), p=n_(v["paid"]), u=n_(v["unpaid"]), nb=NB) for o, v in c["by_order"].items()))
        elif k == "WHICH_CASH_FIRST":
            t_ = x[k].format(by=J.join(x["paid_unpaid"].format(o=x["alloc"].get(a_, a_), p=n_(v["paid"]), u=n_(v["unpaid"]), nb=NB) for a_, v in c["by_allocation"].items()))
        elif k == "STATED_ORDER":
            t_ = x[k].format(order=x["order"].get(c["order"], c["order"]))
        elif k == "PAYMENT_PRIORITY":
            t_ = x[k].format(n=len(c["payments"]), ids=", ".join(c["payments"]), date=c["date"], due=n_(c.get("due")), short=n_(c["day_shortfall"]))
        elif k == "ELIGIBILITY_UNKNOWN":
            t_ = x[k].format(balance=n_(c["balance"]))
        elif k == "MODEL_LIMIT":
            t_ = x[k].format(state=word(c["state"], lang))
        elif k == "TIMING_DECIDES":
            t_ = x[k].format(payment=c["payment"], items=", ".join(c["items"]))
        elif k == "PLAN_NOT_RUN":
            t_ = x[k].format(codes=", ".join(word(p, lang) for p in c["problems"]) or x["unknown"])
        elif k == "SAMEDAY_LABEL_SCOPE":                                        # R03-44 yc (IR43-S6-03)
            sn = lambda nm: " / ".join(x["order"].get(p_, x["alloc"].get(p_, p_)) for p_ in str(nm).split("/") if not p_.startswith("TRANSFERS_"))   # noqa: E731
            t_ = x[k].format(date=c["date"], ids=", ".join(c["payments"]), paid=J.join(sn(v) for v in c["paid_in"]), short=J.join(sn(v) for v in c["short_in"]), first=sn(c["label_from"]))
        elif k == "SAMEDAY_PRIORITY_SCOPE":                                     # R03-45 zd (R0345-ZD-SAMEDAY-PRIO-01): every part of the scenario name
            sn = lambda nm: ", ".join(x["order"].get(p_) or x["alloc"].get(p_) or x["placement"].get(p_) or p_ for p_ in str(nm).split("/"))   # noqa: E731
            t_ = x[k].format(date=c["date"], ids=", ".join(c["payments"]), paid=J.join(sn(v) for v in c["paid_in"]), short=J.join(sn(v) for v in c["short_in"]), dep=", ".join(c["priority_dependent"]), nb=NB)
        elif k == "SHORT_IN_EVERY_ORDER":                                       # R03-51 xf (XF-SAMEDAY-01)
            from v9.delta import allocexact as AX
            t_ = AX.W[L]["SHORT_IN_EVERY_ORDER"].format(id=c["payment"], due=n_(c.get("due")), most=n_(c.get("most_available")),
                                                        by=J.join(n_(v_) for v_ in sorted({x["unpaid"] for x in c.get("unpaid_by_scenario") or []}, key=D)))
        elif k == "FX_NOT_CONVERTED_DECIDES":                                   # R03-52 xf (XF52-FX-BLOCKED-01)
            from v9.delta import allocexact as AX
            FXW = {"FX_RATE_MISSING": ("no usable dated rate", "aucun taux daté utilisable"), "FX_RATE_STALE": ("the rate is older than the stated limit", "le taux est plus ancien que la limite indiquée"),
                   "FX_RATE_CONFLICT": ("two rates for that date disagree", "deux taux de cette date se contredisent"), "FX_RATE_INVALID": ("the rate is not valid", "le taux n’est pas valide"),
                   "FX_PRECISION": ("the converted amount has no exact decimal form", "le montant converti n’a pas de forme décimale exacte"),
                   "FX_DATE_UNKNOWN": ("the item has no date", "l’élément n’a pas de date"), "FOREIGN_CURRENCY_ITEM_NOT_CONVERTED": ("no rate is stated on this plan", "aucun taux n’est indiqué dans ce plan")}
            why = (J.join(dict.fromkeys(FXW.get(i_["code"], (i_["code"], i_["code"]))[1 if L == "fr" else 0] for i_ in c["items"])))
            t_ = AX.W[L][k].format(items=", ".join(i_["item"] for i_ in c["items"]), why=why, id=c["payment"])
        elif k == "SAME_DAY_ORDER_UNTESTED_PAYS":                               # R03-52 xf (XF52-SAMEDAY-RT-01)
            from v9.delta import allocexact as AX
            t_ = AX.W[L][k].format(id=c["payment"], date=c["date"], order=", ".join(c["order"]), paid=n_(c.get("paid")), n=c.get("orders_total"))
        elif k == "SAME_DAY_ORDER_UNTESTED_FAILS":                              # R03-52 xf (XF52-SAMEDAY-PAID-01)
            from v9.delta import allocexact as AX
            t_ = AX.W[L][k].format(id=c["payment"], date=c["date"], order=", ".join(c["order"]), unpaid=n_(c.get("unpaid")), n=c.get("orders_total"))
        elif k in ("SAME_DAY_ORDERS_NOT_ALL_TESTED", "SAME_DAY_ORDERS_NOT_ALL_TESTED_PAID"):
            from v9.delta import allocexact as AX
            t_ = AX.W[L][k].format(id=c["payment"], date=c["date"], n=c.get("orders_total"), limit=c.get("limit"))
        elif k in ("ALLOCATION_SPLIT_PAYS", "NO_ALLOCATION_PAYS"):               # R03-51 xf (XF-ALLOC-SPLIT-01)
            from v9.delta import allocexact as AX
            ax = AX.W[L]
            wit = J.join(ax["draw"].format(amount=n_(v), account=(c.get("labels") or {}).get(a_) or a_.split("|", 1)[-1], pid=pid) for pid, d_ in (c.get("witness") or {}).items() for a_, v in d_.items())
            t_ = ax["SPLIT_PAYS" if k == "ALLOCATION_SPLIT_PAYS" else "NO_ALLOCATION_PAYS"].format(id=c["payment"], witness=wit, unpaid=n_(c.get("unpaid_at_least")))
        elif k == "TRANSFER_SOURCE_NOT_DECLARED":                               # R03-44 yc (XR-D02)
            for tr in c["transfers"]:
                fu_ = tr.get("from_uses"); us = x["not_stated"] if fu_ in (None, "", [], "UNKNOWN") else ("ANY" if fu_ == "ANY" else ", ".join(fu_) if isinstance(fu_, list) else str(fu_))
                li.append(f'<li data-control="{esc(k)}" data-transfer="{esc(tr["id"])}" data-transfer-source-reason="{esc(tr["reason"])}">{esc(x[k].format(id=tr["id"], stated=n_(tr.get("stated")), pool=tr.get("from_pool") or "—", uses=us, moved=n_(tr.get("moved"))))}</li>')
            continue
        else:
            continue
        li.append(f'<li data-control="{esc(k)}">{esc(t_)}</li>')
    if ctl.get("classification") == "COVERED":
        li.append(f'<li data-control="COVERED">{esc(x["covered"].format(hz=ctl.get("horizon_end") or "—"))}</li>')
    if ctl.get("closest"):
        cl = ctl["closest"]; li.append(f'<li data-control="CLOSEST" data-closest="{esc(cl["item"])}|{esc(cl["eligible_after"])}">{esc(x["closest"].format(item=cl["item"], date=cl["date"], m=n_(cl["eligible_after"])))}</li>')
    if ctl.get("after_horizon"):
        li.append(f'<li data-control="AFTER_HORIZON">{esc(x["beyond"].format(hz=ctl.get("horizon_end") or "—", items=", ".join(ctl["after_horizon"])))}</li>')
    for b in ctl.get("blocked") or []:
        li.append(f'<li data-control="BLOCKED" data-blocked="{esc(b["action"])}">{esc(x["blocked_item"].format(action=b["action"], code=word(b["code"], lang)))}</li>')
    if ctl.get("also") and ctl.get("classification") != "COVERED":
        li.append(f'<li data-control="ALSO">{esc(x["also"].format(r=J.join(word(r_.split(":")[0], lang) + (" (" + r_.split(":", 1)[1] + ")" if ":" in r_ else "") for r_ in ctl["also"])))}</li>')
    if ctl.get("shares_not_determined"):
        for kind_, key in (("BLOCKED", "shares_nd"), ("NOT_RUN", "shares_nr"), ("UNRESOLVED", "shares_ur")):        # R03-43 xb: blocked, not run or unresolved
            sn = [s for s in ctl["shares_not_determined"] if s.get("kind", "BLOCKED") == kind_]
            if sn:
                li.append(f'<li data-control="SHARES_NOT_DETERMINED" data-share-reason-kind="{esc(kind_)}">{esc(x[key].format(acts=", ".join(s["action"] for s in sn), codes=", ".join(sorted({word(s["code"], lang) for s in sn}))))}</li>')
    for cd in (ctl.get("share_reading") or {}).get("cash_dependent") or []:
        what = x["cash_dep_leg"].format(amount=n_(cd.get("amount"))) if cd["what"] == "CASH_LEG_NOT_RUN" else x["cash_dep_cil"]
        li.append(f'<li data-control="CASH_DEPENDS_ON_BLOCKED_STEP" data-cash-dependent="{esc(cd["action"])}">{esc(x["cash_dep"].format(what=what, act=cd["action"], code=word(cd["code"], lang)))}</li>')
    from v9.delta import cashkind as CK                                       # R03-44 yc (order §08): one of six kinds of answer, derived
    ak = ctl.get("answer_kind")
    return (f'<section data-controlling="{esc(ctl.get("classification") or "")}"><h3>{esc(x["h"])}</h3><p><strong>{esc(x["kind"])}{NB if L == "fr" else ""}:</strong> {esc(x.get("k_" + (ctl.get("classification") or ""), ""))}</p>'
            + (CK.html(ak, lang) if ak else "") + f'<ul class=c>{"".join(li)}</ul></section>')


# ---------------------------------------------------------------- R03-44 ye: the conversion status in words (EN/FR)
CONV_W = {"en": {"h": "Conversion status",
                 "NO_CONVERSION_REQUESTED": "No conversion requested: the plan has no conversion step.",
                 "ZERO_ISSUED": "Conversion ran under the stated terms and issued zero shares ({acts}).",
                 "CONVERSION_BLOCKED": "Conversion blocked ({why}): the share count after the plan is not determined, so no share count, per-share or ownership figure is given.",
                 "SHARE_COUNT_UNKNOWN": "Share count unknown ({why}): no share count, per-share or ownership figure is given.",
                 "SUPPORTED_CONVERSION": "Supported conversion: {n} new shares from {acts} under the stated terms.",
                 # R03-45 ze (order §16): the two cases the five statuses did not separate
                 "CONVERSION_TERMS_MISSING": "Conversion terms missing ({why}): the conversion cannot be calculated without them, so no share count, per-share or ownership figure is given.",
                 "SHARES_UNRESOLVED": "Shares unresolved ({why}): the share count after the plan is not established, so no share count after the plan, per-share or ownership figure is given."},
          "fr": {"h": "État de la conversion",
                 "NO_CONVERSION_REQUESTED": "Aucune conversion demandée\u00a0: le plan ne comporte aucune étape de conversion.",
                 "ZERO_ISSUED": "La conversion a été exécutée selon les modalités indiquées et n’a émis aucune action ({acts}).",
                 "CONVERSION_BLOCKED": "Conversion bloquée ({why})\u00a0: le nombre d’actions après le plan n’est pas déterminé\u00a0; aucun nombre d’actions, montant par action ni pourcentage de détention n’est donné.",
                 "SHARE_COUNT_UNKNOWN": "Nombre d’actions inconnu ({why})\u00a0: aucun nombre d’actions, montant par action ni pourcentage de détention n’est donné.",
                 "SUPPORTED_CONVERSION": "Conversion prise en charge\u00a0: {n} actions nouvelles issues de {acts} selon les modalités indiquées.",
                 "CONVERSION_TERMS_MISSING": "Modalités de conversion manquantes ({why})\u00a0: la conversion ne peut pas être calculée sans elles\u00a0; aucun nombre d’actions, montant par action ni pourcentage de détention n’est donné.",
                 "SHARES_UNRESOLVED": "Actions non résolues ({why})\u00a0: le nombre d’actions après le plan n’est pas établi\u00a0; aucun nombre d’actions après le plan, montant par action ni pourcentage de détention n’est donné."}}


def conversion_status_html(rd: dict, lang: str, *, esc, num, word) -> str:
    """R03-44 ye: one line naming the conversion status of a share reading (fcontrol.share_reading), shared by every page that shows it."""
    st_ = (rd or {}).get("conversion_status")
    if st_ not in CONVERSION_STATUSES:
        return ""
    L = "fr" if lang == "fr" else "en"; x = CONV_W[L]
    why = ", ".join(sorted({f'{word(r_["code"], lang)}{NB if L == "fr" else ""}: {r_["action"]}' for r_ in rd.get("reasons") or []})) or (("aucun nombre d’actions d’ouverture indiqué" if L == "fr" else "no opening share count stated") if rd.get("state") == "OPENING_UNKNOWN" else "—")
    if L == "fr":
        why = why.replace("'", "’")
    acts = ", ".join(rd.get("conversion_steps") or []) or "—"
    n_ = rd.get("conversion_new_shares")
    case = rd.get("conversion_case") if rd.get("conversion_case") in CONVERSION_CASES else st_
    txt = x[case].format(why=why, acts=acts, n=num(n_, lang) if n_ is not None and "/" not in str(n_) else (n_ or "—"))
    return f'<p data-conversion-status="{esc(st_)}" data-conversion-case="{esc(case)}"><strong>{esc(x["h"])}{NB if L == "fr" else ""}:</strong> {esc(txt)}</p>'


# ---------------------------------------------------------------- R03-43 xd: the next research action, read from the same explanation
NEXT = {"en": {"h": "Next research action", "req_h": "Record a next research request", "lead": "What to find next, read from what decides this result. Saving a request records a research question in this project; it fetches nothing and changes no plan.",
               "WHICH_CASH_FIRST": "Which cash the contract applies first to the {use} payment due {date} (for example the release clause or the account agreement)",
               "SAME_DAY_ORDER": "The order of receipts and payments on {date} stated in the contract (payment waterfall)",
               "PAYMENT_PRIORITY": "The priority among the payments {ids} due {date}",
               "RELEASE": "The clause and date that release {amount} of {src} for {uses} ({basis})",
               "TIMING": "The date of {item}", "ELIGIBILITY": "The permitted uses of the cash held when {item} is due",
               "TRANSFER_SOURCE": "The permitted uses of the cash in {src} that {item} moves",
               "basis": {"HYPOTHETICAL": "the plan assumes it", "UNKNOWN": "its authority is unknown"}, "none": "Nothing in this result names a missing fact."},
        "fr": {"h": "Prochaine recherche", "req_h": "Enregistrer une demande de recherche", "lead": "Ce qu’il faut trouver ensuite, lu dans ce qui décide ce résultat. Enregistrer une demande ajoute une question de recherche à ce projet ; rien n’est téléchargé et aucun plan n’est modifié.",
               "WHICH_CASH_FIRST": "La trésorerie que le contrat affecte d’abord au paiement {use} dû le {date} (par exemple la clause de libération ou la convention de compte)",
               "SAME_DAY_ORDER": "L’ordre des encaissements et des paiements du {date} prévu au contrat (ordre de paiement)",
               "PAYMENT_PRIORITY": "La priorité entre les paiements {ids} dus le {date}",
               "RELEASE": "La clause et la date qui libèrent {amount} de {src} pour {uses} ({basis})",
               "TIMING": "La date de {item}", "ELIGIBILITY": "Les usages permis de la trésorerie détenue à l’échéance de {item}",
               "TRANSFER_SOURCE": "Les usages permis de la trésorerie de {src} que {item} déplace",
               "basis": {"HYPOTHETICAL": "le plan la suppose", "UNKNOWN": "son fondement est inconnu"}, "none": "Rien dans ce résultat ne désigne un fait manquant."}}


def next_actions(ctl: dict, plan: dict | None, lang: str) -> list:
    """[{code, text, period}] in the order of the explanation (deciding condition first, then assumed releases). Derived; never saved."""
    x = NEXT["fr" if lang == "fr" else "en"]; out = []; fu = ctl.get("first_unmet") or {}
    obs = {o.get("id"): o for o in (plan or {}).get("obligations") or []}
    for c in ctl.get("controls") or []:
        k = c["code"]
        if k == "WHICH_CASH_FIRST":
            out.append({"code": k, "text": x[k].format(use=(obs.get(fu.get("id")) or {}).get("use") or fu.get("id"), date=fu.get("date") or "—"), "period": fu.get("date") or ""})
        elif k == "SAME_DAY_ORDER":
            out.append({"code": k, "text": x[k].format(date=fu.get("date") or "—"), "period": fu.get("date") or ""})
        elif k == "PAYMENT_PRIORITY":
            out.append({"code": k, "text": x[k].format(ids=", ".join(c["payments"]), date=c["date"]), "period": c["date"]})
        elif k in ("TIMING_DECIDES", "INFLOW_NOT_RUN", "ITEM_NOT_RUN"):
            for it in c.get("items") or [c.get("item")]:
                out.append({"code": "TIMING", "text": x["TIMING"].format(item=it), "period": ""})
        elif k == "ELIGIBILITY_UNKNOWN":
            out.append({"code": "ELIGIBILITY", "text": x["ELIGIBILITY"].format(item=fu.get("id")), "period": fu.get("date") or ""})
        elif k == "ALLOCATION_SPLIT_PAYS":                                      # R03-51 xf (XF-ALLOC-SPLIT-01): the same question as WHICH_CASH_FIRST
            out.append({"code": "WHICH_CASH_FIRST", "text": x["WHICH_CASH_FIRST"].format(use=(obs.get(fu.get("id")) or {}).get("use") or fu.get("id"), date=fu.get("date") or "—"), "period": fu.get("date") or ""})
        elif k == "TRANSFER_SOURCE_NOT_DECLARED":                               # R03-44 yc (XR-D02)
            for tr in c["transfers"]:
                out.append({"code": "TRANSFER_SOURCE", "text": x["TRANSFER_SOURCE"].format(item=tr["id"], src=tr.get("from_pool") or "—"), "period": ""})
    for a in (plan or {}).get("actions") or []:
        rr = a.get("restriction_rule") or {}
        if a.get("kind") == "TRANSFER" and rr.get("kind") in ("RELEASE", "CHANGE") and rr.get("basis") in ("HYPOTHETICAL", "UNKNOWN"):
            uses = rr.get("new_uses"); uses = "ANY" if uses == "ANY" else ", ".join(uses or [])
            out.append({"code": "RELEASE", "text": x["RELEASE"].format(amount=a.get("amount"), src=a.get("from_pool"), uses=uses, basis=x["basis"][rr["basis"]]), "period": a.get("date") or ""})
    seen = set(); uniq = []
    for r_ in out:
        if r_["text"] not in seen:
            seen.add(r_["text"]); uniq.append(r_)
    return uniq[:4]

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(W, NEXT)
