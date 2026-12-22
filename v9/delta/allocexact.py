"""R03-51 xf (MASTER §05 ALLOCATION: "distinguish heuristic ordering from proven feasibility"): an exact check of whether ANY allocation
of the eligible cash pays a funding plan's listed payments. Derived at read time; never saved; outside every result digest.

The plan engine (fplan → cashtrace._simulate) pays each payment from its eligible accounts in one order per scenario: most restricted
first or least restricted first (or a saved rule). Those are HEURISTIC orderings: a payment can be short under both while a split of an
earlier payment between two accounts pays everything (R03-51 xf finding XF-ALLOC-SPLIT-01). This module answers the separate question
exactly, for each tested (same-day order, transfer placement) of the plan:

  * Network. The compiled ledger, in the engine's own effective sequence, becomes a time-expanded flow network (exact Fractions):
    every account is a chain of versions; an opening balance or a receipt is a supply into the account's current version; a payment
    draws from the current version of each account eligible for its use (never another use, entity or currency: the engine's own
    eligibility); later cash cannot pay an earlier payment.
  * PAYABLE (proof by witness): a flow that pays every payment in full and moves every transfer in full exists; its per-account draws
    are then REPLAYED with the engine's own transfer rule (a transfer moves min(stated, balance)) and every balance is checked never to go
    below zero. Only a replayed witness is reported as PAYABLE.
  * SHORT_UNDER_EVERY_ALLOCATION (proof by bound): in a relaxation where a transfer may move anything from 0 to its stated amount (the
    engine's movement is one of those), the maximum payable total is below the total due: no allocation pays everything, and at least
    (total due - maximum) stays unpaid in total.
  * NOT_DETERMINED: neither proof holds (the witness needs a transfer to move less than the engine moves), or the plan is outside this
    check's scope (unknown amounts or eligibility, undated or blocked items, settlements, conversions, foreign-currency items not
    converted). Nothing is inferred then.

The allocation found is a possibility over the stated inputs, chosen with knowledge of later payments; it is not a legal priority, not
the way the cash will be applied, and not a recommendation. The owner choice ALLOCATION (product default) stays open."""
from __future__ import annotations

from collections import deque
from decimal import Decimal as D
from fractions import Fraction as Fr

from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.fplan-allocation-exact/1"
PAYABLE, SHORT, ND = "PAYABLE", "SHORT_UNDER_EVERY_ALLOCATION", "NOT_DETERMINED"
MAX_NODES = 20000


def _fr(v) -> Fr:
    return Fr(D(str(v)))


def _s(x: Fr) -> str:
    """An exact decimal string (every value here is a sum or difference of stated decimals; a non-terminating value refuses)."""
    from v9.delta.allocation import fs
    return fs(Fr(x))


class _Net:
    def __init__(self):
        self.g = [[], []]                         # node 0 source, node 1 sink
        self.to, self.cap = [], []

    def node(self) -> int:
        self.g.append([])
        if len(self.g) > MAX_NODES:
            raise OverflowError("network too large")
        return len(self.g) - 1

    def edge(self, u, v, c) -> int:
        self.to += [v, u]; self.cap += [Fr(c), Fr(0)]
        self.g[u].append(len(self.to) - 2); self.g[v].append(len(self.to) - 1)
        return len(self.to) - 2

    def maxflow(self, s=0, t=1) -> Fr:
        """Edmonds-Karp (shortest augmenting paths): terminates with exact rational capacities."""
        total = Fr(0)
        while True:
            prev = [-1] * len(self.g); prev[s] = -2; q = deque([s])
            while q and prev[t] == -1:
                u = q.popleft()
                for ei in self.g[u]:
                    v = self.to[ei]
                    if prev[v] == -1 and self.cap[ei] > 0:
                        prev[v] = ei; q.append(v)
            if prev[t] == -1:
                return total
            f = None; v = t
            while v != s:
                ei = prev[v]; f = self.cap[ei] if f is None else min(f, self.cap[ei]); v = self.to[ei ^ 1]
            v = t
            while v != s:
                ei = prev[v]; self.cap[ei] -= f; self.cap[ei ^ 1] += f; v = self.to[ei ^ 1]
            total += f

    def flow(self, ei) -> Fr:
        return self.cap[ei ^ 1]


def eligible(lg, e) -> list:
    return [a["key"] for a in lg["accounts"] if e["use"] in a["allowed_uses"]]


def build(lg: dict, seq: list, mode: str, upto: str | None = None):
    """The time-expanded network of a ledger in sequence `seq` (event ids). mode FULL: every transfer moves its stated amount (demand at
    the source, supply at the destination); mode RELAXED: a transfer moves anything from 0 to its stated amount. With `upto`, the events
    after that payment are left out. Returns (net, payment edges {id: (edge, amount)}, draw edges [(edge, payment id, account)], demand)."""
    ev = {e["id"]: e for e in lg["events"]}; net = _Net(); cur = {}
    big = sum((_fr(a["opening"]) for a in lg["accounts"]), Fr(0)) + sum((_fr(e["amount"]) for e in lg["events"] if e["kind"] in ("receipt", "transfer")), Fr(0)) + 1
    for a in lg["accounts"]:
        cur[a["key"]] = net.node()
        if _fr(a["opening"]) > 0:
            net.edge(0, cur[a["key"]], _fr(a["opening"]))

    def bump(k):
        n = net.node(); net.edge(cur[k], n, big); cur[k] = n
        return n
    pays, draws, demand = {}, [], Fr(0)
    for eid in seq:
        e = ev[eid]; amt = _fr(e["amount"])
        if e["kind"] == "receipt":
            net.edge(0, bump(e["account"]), amt)
        elif e["kind"] == "transfer":
            src = cur[e["from"]]
            if mode == "FULL":
                net.edge(src, 1, amt); demand += amt
                bump(e["from"]); net.edge(0, bump(e["to"]), amt)
            else:
                bump(e["from"]); net.edge(src, bump(e["to"]), amt)
        else:
            p = net.node(); pays[eid] = (net.edge(p, 1, amt), amt); demand += amt
            for k in eligible(lg, e):
                draws.append((net.edge(cur[k], p, big), eid, k))
        if upto is not None and eid == upto:
            break
    return net, pays, draws, demand


def replay(lg: dict, seq: list, plan_draws: dict, upto: str | None = None) -> bool:
    """The witness under the engine's own rules: receipts add, a transfer moves min(stated, balance), each payment takes exactly its
    witness draws from accounts eligible for its use. True only when every payment is paid in full and no balance goes below zero."""
    ev = {e["id"]: e for e in lg["events"]}; bal = {a["key"]: _fr(a["opening"]) for a in lg["accounts"]}
    for eid in seq:
        e = ev[eid]; amt = _fr(e["amount"])
        if e["kind"] == "receipt":
            bal[e["account"]] += amt
        elif e["kind"] == "transfer":
            m = min(amt, bal[e["from"]]); bal[e["from"]] -= m; bal[e["to"]] += m
        else:
            el = set(eligible(lg, e)); got = Fr(0)
            for k, x in (plan_draws.get(eid) or {}).items():
                if k not in el or x < 0 or bal[k] < x:
                    return False
                bal[k] -= x; got += x
            if got != amt:
                return False
        if upto is not None and eid == upto:
            break
    return all(v >= 0 for v in bal.values())


def solve(lg: dict, seq: list, upto: str | None = None) -> dict:
    """One sequence: PAYABLE with a replayed witness, SHORT_UNDER_EVERY_ALLOCATION with the bound, or NOT_DETERMINED."""
    total = sum((_fr(lg_e["amount"]) for lg_e in _prefix(lg, seq, upto) if lg_e["kind"] == "payment"), Fr(0))
    net, pays, draws, demand = build(lg, seq, "FULL", upto)
    if net.maxflow() == demand:
        w = {}
        for ei, pid, k in draws:
            f = net.flow(ei)
            if f > 0:
                w.setdefault(pid, {})[k] = w.setdefault(pid, {}).get(k, Fr(0)) + f
        if replay(lg, seq, w, upto):
            return {"state": PAYABLE, "total_due": _s(total), "witness": {pid: {k: _s(v) for k, v in sorted(d_.items())} for pid, d_ in w.items()}}
    net2, _p2, _d2, _dem2 = build(lg, seq, "RELAXED", upto)
    mx = net2.maxflow()
    if mx < total:
        return {"state": SHORT, "total_due": _s(total), "max_payable": _s(mx), "unpaid_at_least": _s(total - mx)}
    return {"state": ND, "total_due": _s(total), "reason": "WITNESS_NEEDS_A_SMALLER_TRANSFER"}


def _prefix(lg, seq, upto):
    ev = {e["id"]: e for e in lg["events"]}; out = []
    for eid in seq:
        out.append(ev[eid])
        if upto is not None and eid == upto:
            break
    return out


def _scope(plan: dict, res: dict, c: dict, sim: dict) -> str | None:
    """None when the exact check applies to this compiled scenario; otherwise the reason it does not (nothing is inferred then)."""
    lg = c["ledger"]
    if not lg.get("ordering_v2") or "effective_sequence" not in sim:
        return "SEMANTICS_1"
    if res.get("kept_out") or res.get("blocked") or c.get("fx_blocked"):
        return "ITEM_LEFT_OUT_OR_BLOCKED"
    if plan.get("instruments") or any(e.get("_settlement") or e.get("_conditional") for e in c["events"]):
        return "SETTLEMENT_OR_CONVERSION"
    for e in lg["events"]:
        if e.get("amount") is None or e.get("unknown_effect") or e.get("unknown_prerequisite") or e.get("unknown_amount"):
            return "UNKNOWN_AMOUNT_OR_EFFECT"
    if any(a["allowed_uses"] == ["__eligibility_unknown__"] for a in lg["accounts"]):
        return "ELIGIBILITY_UNKNOWN"
    return None


def check(plan: dict, res: dict, upto: str | None = None) -> dict:
    """Every tested (same-day order, transfer placement) of the plan's result, solved exactly. `upto`: only that payment and the events
    before it in each sequence (is THAT payment, with every earlier one, payable by some allocation?). Classification over the tested
    sequences: PAYABLE (in every one), SHORT_UNDER_EVERY_ALLOCATION (in every one), DEPENDS_ON_SAME_DAY_ORDER (both seen),
    NOT_DETERMINED (any sequence undetermined or out of scope)."""
    from v9.delta import fplan as FP
    out = {"schema": SCHEMA, "derived": True, "saved": False, "upto": upto, "runs": []}
    if res.get("state") != "COMPUTED" or not FP.is_exact(plan):
        return out | {"classification": ND, "reason": "NOT_EXACT_OR_NOT_COMPUTED"}
    seen = set()
    for s_ in res.get("scenarios") or []:
        key = (s_["order"], s_.get("placement") or "BEFORE_PAYMENTS")
        if key in seen:
            continue
        seen.add(key)
        try:
            c, sim, unexec, prorata = FP._scenario(plan, key[0], "NARROWEST_FIRST", None, key[1])
        except Exception:                                                      # noqa: BLE001 - outside the check: nothing inferred
            return out | {"classification": ND, "reason": "SCENARIO_NOT_COMPILED"}
        why = _scope(plan, res, c, sim) or ("SETTLEMENT_OR_CONVERSION" if unexec or prorata else None)
        if why:
            return out | {"classification": ND, "reason": why}
        seq = list(sim["effective_sequence"])
        if upto is not None and upto not in seq:
            return out | {"classification": ND, "reason": "PAYMENT_NOT_IN_SEQUENCE"}
        try:
            r_ = solve(c["ledger"], seq, upto)
        except (OverflowError, ArithmeticError, DeltaRefusal):
            return out | {"classification": ND, "reason": "CHECK_LIMIT"}
        out["runs"].append({"order": key[0], "placement": key[1], **r_})
    sts = {r_["state"] for r_ in out["runs"]}
    if not sts or ND in sts:
        cls = ND
    elif sts == {PAYABLE}:
        cls = PAYABLE
    elif sts == {SHORT}:
        cls = SHORT
    else:
        cls = "DEPENDS_ON_SAME_DAY_ORDER"
    out["classification"] = cls
    if cls == SHORT:
        out["unpaid_at_least"] = _s(min(_fr(r_["unpaid_at_least"]) for r_ in out["runs"]))
    if cls == PAYABLE:
        out["witness"] = out["runs"][0]["witness"]; out["witness_run"] = {"order": out["runs"][0]["order"], "placement": out["runs"][0]["placement"]}
    out["statement"] = ("an exact check over every split of each payment between its eligible accounts, in each tested same-day order; "
                        "not a legal priority and not how the cash will be applied")
    return out


def never_payable(plan: dict, res: dict) -> dict:
    """R03-51 xf (XF-SAMEDAY-01): {payment id: most it could receive} for payments recorded ORDER_DEPENDENT or DAY_SHORTFALL_PRIORITY_UNKNOWN
    that are short in EVERY order and every allocation. Bound: every opening and every receipt dated on or before the due date, every
    transfer moving anything up to its stated amount, no other payment drawing anything, the payment last: no same-day order, payment
    priority or allocation gives it more. Below its amount -> short whatever the order (only the unpaid amount can depend on the order).
    Plans outside the exact check's scope give {} (nothing is inferred)."""
    from v9.delta import fplan as FP
    st = res.get("obligation_states") or {}
    cand = [k for k, v in st.items() if v in ("ORDER_DEPENDENT", "DAY_SHORTFALL_PRIORITY_UNKNOWN")]
    if not cand or res.get("state") != "COMPUTED" or not FP.is_exact(plan) or not res.get("scenarios"):
        return {}
    s0 = res["scenarios"][0]
    try:
        c, sim, unexec, prorata = FP._scenario(plan, s0["order"], "NARROWEST_FIRST", None, s0.get("placement") or "BEFORE_PAYMENTS")
    except Exception:                                                          # noqa: BLE001 - outside the check: nothing inferred
        return {}
    if _scope(plan, res, c, sim) or unexec or prorata:
        return {}
    lg = c["ledger"]; ev = {e["id"]: e for e in lg["events"]}; out = {}
    for pid in cand:
        e = ev.get(pid)
        if e is None or e["kind"] != "payment":
            continue
        seq = [x["id"] for x in lg["events"] if x["kind"] != "payment" and x["date"] <= e["date"]] + [pid]
        sub = dict(lg, events=[ev[i] for i in seq])
        try:
            net, _p, _d, _dem = build(sub, seq, "RELAXED")
            mx = net.maxflow()
        except (OverflowError, ArithmeticError):
            continue
        if mx < _fr(e["amount"]):
            out[pid] = _s(mx)
    return out


MAX_DAY_ORDERS = 720                               # R03-52 xf: every order of one day's events is run up to this count (6 events: 720)


def sameday_orders(plan: dict, res: dict) -> dict:
    """R03-52 xf (XF52-SAMEDAY-RT-01, MASTER §6.2 SAMEDAY-PER-SCENARIO). The engine tests the day's receipts and transfers before or after the
    day's payments (and interleaved between them), but always in ONE relative order among themselves: a receipt into a transfer's source
    is never tested before that transfer, so a payment that only the order receipt -> transfer -> payment pays in full was recorded short in
    every tested case and read as a confirmed (even 'proven') failure. Read time only (records and digests unchanged): for each payment
    recorded SHORT_WHEN_DUE on a day with two or more receipts/transfers and no stated same-day order, every edge-consistent order of that
    day's events (payments keep their named relative order: payment priority is reported separately) is run in each tested scenario, up to
    MAX_DAY_ORDERS. Returns {"pays": {payment: witness}, "not_all_tested": {payment: {date, orders_total}}}: a payment paid in full in some
    order is not a confirmed shortfall (the order changes the answer); one whose day has more orders than were run is not confirmed either."""
    from itertools import combinations, permutations
    from math import comb, factorial
    from v9.delta import fplan as FP, workspace as w
    out = {"pays": {}, "not_all_tested": {}}
    st = res.get("obligation_states") or {}
    short = [k for k, v in st.items() if v == "SHORT_WHEN_DUE"]
    scen = res.get("scenarios") or []
    if not short or res.get("state") not in ("COMPUTED", "BLOCKED") or not scen or not FP.is_v2(plan) or len(res.get("orders_tested") or []) < 2:
        return out                                                             # a stated same-day order is used as stated
    try:
        s0 = scen[0]
        c0, sim0, _u, _p = _run_exact(plan, FP, w, s0["order"], s0["allocation"], s0.get("placement") or "BEFORE_PAYMENTS", None)
    except Exception:                                                          # noqa: BLE001 - nothing inferred
        return out
    if "effective_sequence" not in sim0:
        return out
    kinds = {e["id"]: e["kind"] for e in c0["events"]}; dates = {e["id"]: e["date"] for e in c0["events"]}
    rel = {tuple(x) for x in (c0.get("ordering") or {}).get("closure") or []}
    seq = list(sim0["effective_sequence"])
    for d_ in sorted({dates.get(i) for i in seq if dates.get(i)}):
        day = [i for i in seq if dates.get(i) == d_]
        pays = [i for i in day if kinds.get(i) == "payment"]; others = [i for i in day if kinds.get(i) != "payment"]
        cand = [p_ for p_ in pays if p_ in short]
        if not cand or len(others) < 2:
            continue
        total = comb(len(day), len(others)) * factorial(len(others))
        if total > MAX_DAY_ORDERS:
            for p_ in cand:
                out["not_all_tested"][p_] = {"date": d_, "orders_total": total, "orders_run": 0}
            continue
        found = {}
        for s_ in scen:
            for pos in combinations(range(len(day)), len(others)):
                for oth in permutations(others):
                    order_, oi, pi = [], iter(oth), iter(pays)
                    for k in range(len(day)):
                        order_.append(next(oi) if k in pos else next(pi))
                    ix = {x: k for k, x in enumerate(order_)}
                    if any(ix[a] < ix[b] for a, b in rel if a in ix and b in ix):
                        continue                                               # violates a stated or intrinsic edge (as fplan._interleavings)
                    try:
                        c, sim, _u, _p = _run_exact(plan, FP, w, s_["order"], s_["allocation"], s_.get("placement") or "BEFORE_PAYMENTS", {d_: order_})
                        oc = FP._outcomes(plan, c, sim)
                    except Exception:                                          # noqa: BLE001 - this order cannot be run: not a witness
                        continue
                    for x in oc["obligations"]:
                        if x["id"] in cand and x["id"] not in found and x.get("unpaid") is not None and _fr(x["unpaid"]) == 0 and x.get("paid") is not None:
                            found[x["id"]] = {"date": d_, "order": list(order_), "scenario": s_["name"], "allocation": s_["allocation"], "paid": x["paid"], "orders_total": total}
                if len(found) == len(cand):
                    break
            if len(found) == len(cand):
                break
        out["pays"].update(found)
    return out


def sameday_fails(plan: dict, res: dict) -> dict:
    """R03-52 xf (XF52-SAMEDAY-PAID-01, MASTER §6.2 "Distinguish every ordering succeeds ..."): the converse of sameday_orders. A payment
    recorded PAID in every tested scenario on a day with another payment, or with two or more receipts/transfers, and no stated same-day
    order, may still be short in an order that was never tested: the tested orders keep the day's payments in their listed order and the
    receipts/transfers in one relative order. Each tested allocation rule is run over every edge-consistent order of that day's events
    (payments included), up to MAX_DAY_ORDERS. Returns {"fails": {payment: witness}, "not_all_tested": {payment: {date, orders_total}}}.
    Read only; records and digests are unchanged."""
    from itertools import permutations
    from math import factorial
    from v9.delta import fplan as FP, workspace as w
    out = {"fails": {}, "not_all_tested": {}}
    st = res.get("obligation_states") or {}
    paid = [k for k, v in st.items() if v == "PAID"]
    scen = res.get("scenarios") or []
    if not paid or res.get("state") not in ("COMPUTED", "BLOCKED") or not scen or not FP.is_v2(plan) or len(res.get("orders_tested") or []) < 2:
        return out
    try:
        s0 = scen[0]
        c0, sim0, _u, _p = _run_exact(plan, FP, w, s0["order"], s0["allocation"], s0.get("placement") or "BEFORE_PAYMENTS", None)
    except Exception:                                                          # noqa: BLE001 - nothing inferred
        return out
    if "effective_sequence" not in sim0:
        return out
    kinds = {e["id"]: e["kind"] for e in c0["events"]}; dates = {e["id"]: e["date"] for e in c0["events"]}
    rel = {tuple(x) for x in (c0.get("ordering") or {}).get("closure") or []}
    seq = list(sim0["effective_sequence"])
    for d_ in sorted({dates.get(i) for i in seq if dates.get(i)}):
        day = [i for i in seq if dates.get(i) == d_]
        pays = [i for i in day if kinds.get(i) == "payment"]; others = [i for i in day if kinds.get(i) != "payment"]
        cand = [p_ for p_ in pays if p_ in paid]
        if not cand or not (len(pays) >= 2 or len(others) >= 2):
            continue
        total = factorial(len(day))
        if total > MAX_DAY_ORDERS:
            for p_ in cand:
                out["not_all_tested"][p_] = {"date": d_, "orders_total": total, "orders_run": 0}
            continue
        found = {}
        for s_ in scen:
            for order_ in permutations(day):
                ix = {x: k for k, x in enumerate(order_)}
                if any(ix[a] < ix[b] for a, b in rel if a in ix and b in ix):                                              # violates a stated or intrinsic edge
                    continue
                try:
                    c, sim, _u, _p = _run_exact(plan, FP, w, s_["order"], s_["allocation"], s_.get("placement") or "BEFORE_PAYMENTS", {d_: list(order_)})
                    oc = FP._outcomes(plan, c, sim)
                except Exception:                                              # noqa: BLE001 - this order cannot be run: not a witness
                    continue
                for x in oc["obligations"]:
                    if x["id"] in cand and x["id"] not in found and x.get("unpaid") is not None and _fr(x["unpaid"]) > 0:
                        found[x["id"]] = {"date": d_, "order": list(order_), "scenario": s_["name"], "allocation": s_["allocation"], "paid": x.get("paid"), "unpaid": x["unpaid"], "orders_total": total}
                if len(found) == len(cand):
                    break
            if len(found) == len(cand):
                break
        out["fails"].update(found)
    return out


def _run_exact(plan, FP, w, order, alloc, placement, day_orders):
    if FP.is_exact(plan):
        with w.exact_calc():
            return FP._scenario(plan, order, alloc, None, placement, day_orders)
    return FP._scenario(plan, order, alloc, None, placement, day_orders)


_FX_OUTFLOW_KINDS = ("obligation",)


def fx_items_that_may_matter(plan: dict | None, res: dict, due_date: str | None) -> list:
    """R03-52 xf (XF52-FX-BLOCKED-01, MASTER §6.3 "Do not count unconverted CAD as USD", FN-28 "remove the dated rate, the headline becomes
    unresolved"): foreign-currency items that could not be converted (missing, stale, conflicting or invalid rate, no exact decimal,
    unknown date) are left out of the run: neither counted as zero nor as plan currency. A left-out item that could bring or move cash on or
    before `due_date` (an opening account, a receipt, a draw, an issue, a transfer, a repayment or settlement whose execution changes later
    cash or obligations) might pay the payment: [{item, kind, code}] for those. A left-out foreign obligation only takes cash out; it matters
    only when the plan has a settlement, conversion or transfer step (the R03-45 allow-list). Read only.
    Scope: plans that state dated rates (an fx block, semantics/4.1), where a conversion was attempted and refused, and (R03-52 xd,
    XF52-FX-BLOCKED-02) a /1-/4 one-currency plan with an item in another currency: no rate is stated at all, the item is left out the same
    way (fx_blocked, FOREIGN_CURRENCY_ITEM_NOT_CONVERTED), so a shortfall it might cover is not a confirmed failure either."""
    acts = {a.get("id"): a for a in (plan or {}).get("actions") or [] if isinstance(a, dict)}
    risky_steps = any(a.get("kind") not in ("DRAW", "EQUITY", "REPAY") for a in acts.values()) or bool((plan or {}).get("instruments"))
    out = []
    for b in res.get("fx_blocked") or []:
        k = b.get("kind")
        if k in _FX_OUTFLOW_KINDS and not risky_steps:
            continue
        d_ = None
        if k == "receipt":
            d_ = next((r_.get("date") for r_ in (plan or {}).get("receipts") or [] if r_.get("id") == b.get("item")), None)
        elif k in acts:
            d_ = acts[b["item"]].get("date") if b.get("item") in acts else None
        if k in ("receipt", "DRAW", "EQUITY") and d_ and due_date and str(d_) > str(due_date):
            continue                                                           # cash arriving after the due date cannot pay it
        out.append({"item": b.get("item"), "kind": k, "code": b.get("code") or "FOREIGN_CURRENCY_ITEM_NOT_CONVERTED"})
    return out


def confirmed_short(plan: dict, res: dict) -> list:
    """R03-51 xf (XF-ALLOC-SPLIT-03): the payments recorded SHORT_WHEN_DUE that stay short whatever split of the eligible cash pays the earlier
    payments, as far as this check can tell: a payment proven PAYABLE (with every payment before it) by some split, under a plan that does not
    state its allocation, is removed; every other SHORT_WHEN_DUE payment stays (SHORT or NOT_DETERMINED: nothing is inferred).
    R03-52 xf (XF52-SAMEDAY-RT-01): a payment paid in full in an untested order of its day's receipts and transfers (or whose day has more
    orders than were run) is removed too: the same-day order changes the answer."""
    st = res.get("obligation_states") or {}
    short = [k for k, v in st.items() if v == "SHORT_WHEN_DUE"]
    if not short:
        return short
    so = sameday_orders(plan, res) if plan else {"pays": {}, "not_all_tested": {}}
    short = [k for k in short if k not in so["pays"] and k not in so["not_all_tested"]]
    if res.get("fx_blocked"):                                                  # R03-52 xf (XF52-FX-BLOCKED-01): unconverted foreign cash may pay it
        due = {o["id"]: o.get("date") for o in ((res.get("scenarios") or [{}])[0].get("outcomes") or {}).get("obligations") or []}
        short = [k for k in short if not fx_items_that_may_matter(plan, res, due.get(k))]
    if not short or not multi_pool(plan, res):
        return short
    return [k for k in short if check(plan, res, upto=k)["classification"] != PAYABLE]


def jointly_short(plan: dict, res: dict) -> str | None:
    """R03-52 xd (XD-JOINT-07): the least total left unpaid across the listed payments under EVERY allocation of the eligible cash (and every
    tested same-day order), when no allocation pays them all; None when some allocation does, or when the check cannot tell. Catches the case
    where each payment alone is payable by some split (each is 'not decided') but no split pays them all: a missed payment is then certain,
    only WHICH one is not."""
    if not multi_pool(plan, res) or not any(v != "PAID" for v in (res.get("obligation_states") or {}).values()):
        return None
    ck = check(plan, res)
    return ck["unpaid_at_least"] if ck["classification"] == SHORT else None


def multi_pool(plan: dict, res: dict) -> bool:
    """True when the plan's own answer tested two allocation rules (some payment may draw on more than one account and no saved rule covers it)."""
    return len(res.get("allocations_tested") or []) >= 2


# ---------------------------------------------------------------- words (EN/FR; French: no-break space before : ; ? !, ’)
NB = " "
W = {"en": {"SPLIT_PAYS": "Not a confirmed shortfall: the two tested rules (most or least restricted cash first) leave {id} short, but an exact check of every split of the payments between their eligible accounts finds an allocation that pays {id} and every payment before it in full, in each tested same-day order. For example: {witness}. Which cash pays which payment decides it; the plan does not state it, so no coverage is claimed.",
            "NO_ALLOCATION_PAYS": "Proven, not only tested: an exact check of every split of the payments between their eligible accounts finds no allocation that pays {id} and every payment before it in full; at least {unpaid} stays unpaid in total, in each tested same-day order.",
            "draw": "{amount} from {account} to {pid}",
            "SAME_DAY_ORDERS_NOT_ALL_TESTED_PAID": "Not determined: {id} is paid in every tested order, but its day ({date}) has {n} possible orders of its receipts, transfers and payments, more than the {limit} this check runs. Coverage is not claimed without checking every order; stating the day's order would decide it.",
            "SAME_DAY_ORDER_UNTESTED_FAILS": "Not confirmed as paid: no same-day order is stated, and one order of the events on {date} that was not among the tested orders ({order}) leaves {id} unpaid by {unpaid}. Every tested order pays it; the same-day order decides it.",
            "FX_NOT_CONVERTED_DECIDES": "Not confirmed: {items} in another currency could not be converted ({why}). That cash is left out of the calculation (never counted as zero or as plan currency), so whether {id} is paid is not decided. A usable dated rate would decide it.",
            "SAME_DAY_ORDER_UNTESTED_PAYS": "Not a confirmed shortfall: every tested order leaves {id} short, but on {date} the order {order} (receipts and transfers of that day in another order, no other change) pays {id} in full ({paid}). The same-day order changes the answer and the plan does not state it, so no coverage and no failure is claimed. Orders of that day checked: {n}.",
            "SAME_DAY_ORDERS_NOT_ALL_TESTED": "Not determined: {id} is short in every tested order, but its day ({date}) has {n} possible orders of its receipts, transfers and payments, more than the {limit} this check runs. A shortfall is not claimed without checking every order; stating the day's order would decide it.",
            "SHORT_IN_EVERY_ORDER": "Short in every order: even if every receipt dated on or before its due date came first and no other payment drew anything, at most {most} could pay {id}, less than the {due} due. The same-day order changes only how much stays unpaid (tested: {by}), not whether it is paid; stating an order would not cure it."},
     "fr": {"SPLIT_PAYS": f"Manque non confirmé{NB}: les deux règles testées (trésorerie la plus ou la moins restreinte d’abord) laissent {{id}} insuffisant, mais une vérification exacte de chaque répartition des paiements entre leurs comptes admissibles trouve une affectation qui paie en entier {{id}} et chaque paiement antérieur, dans chaque ordre testé le même jour. Par exemple{NB}: {{witness}}. C’est la trésorerie affectée à chaque paiement qui décide{NB}; le plan ne l’indique pas, donc aucune couverture n’est affirmée.",
            "NO_ALLOCATION_PAYS": f"Démontré, pas seulement testé{NB}: une vérification exacte de chaque répartition des paiements entre leurs comptes admissibles ne trouve aucune affectation qui paie en entier {{id}} et chaque paiement antérieur{NB}; au moins {{unpaid}} reste impayé au total, dans chaque ordre testé le même jour.",
            "draw": "{amount} de {account} vers {pid}",
            "SAME_DAY_ORDERS_NOT_ALL_TESTED_PAID": f"Non déterminé{NB}: {{id}} est payé dans chaque ordre testé, mais son jour ({{date}}) compte {{n}} ordres possibles de ses encaissements, transferts et paiements, plus que les {{limit}} que cette vérification exécute. Aucune couverture n’est affirmée sans vérifier chaque ordre{NB}; indiquer l’ordre du jour le déciderait.",
            "SAME_DAY_ORDER_UNTESTED_FAILS": f"Paiement non confirmé{NB}: aucun ordre le même jour n’est indiqué, et un ordre des événements du {{date}} qui ne figurait pas parmi les ordres testés ({{order}}) laisse {{id}} impayé de {{unpaid}}. Chaque ordre testé le paie{NB}; l’ordre le même jour décide.",
            "FX_NOT_CONVERTED_DECIDES": f"Non confirmé{NB}: {{items}} dans une autre devise n’a pas pu être converti ({{why}}). Cette trésorerie est laissée hors du calcul (jamais comptée comme zéro ni comme devise du plan) ; on ne sait donc pas si {{id}} est payé. Un taux daté utilisable le déciderait.",
            "SAME_DAY_ORDER_UNTESTED_PAYS": f"Manque non confirmé{NB}: chaque ordre testé laisse {{id}} insuffisant, mais le {{date}}, l’ordre {{order}} (les encaissements et transferts de ce jour dans un autre ordre, sans autre changement) paie {{id}} en entier ({{paid}}). L’ordre le même jour change la réponse et le plan ne l’indique pas{NB}; aucune couverture ni aucun défaut n’est affirmé. Ordres de ce jour vérifiés{NB}: {{n}}.",
            "SAME_DAY_ORDERS_NOT_ALL_TESTED": f"Non déterminé{NB}: {{id}} est insuffisant dans chaque ordre testé, mais son jour ({{date}}) compte {{n}} ordres possibles de ses encaissements, transferts et paiements, plus que les {{limit}} que cette vérification exécute. Aucun manque n’est affirmé sans vérifier chaque ordre{NB}; indiquer l’ordre du jour le déciderait.",
            "SHORT_IN_EVERY_ORDER": f"Insuffisant dans tout ordre{NB}: même si chaque encaissement daté au plus tard à l’échéance passait en premier et qu’aucun autre paiement ne prélevait rien, au plus {{most}} pourrait payer {{id}}, moins que les {{due}} dus. L’ordre le même jour ne change que le montant impayé (testé{NB}: {{by}}), pas le fait qu’il soit payé{NB}; indiquer un ordre ne le régulariserait pas."}}
