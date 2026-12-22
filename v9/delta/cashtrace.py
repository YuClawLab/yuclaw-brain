"""Which cash can pay which obligation (V10 R03-11 W3). Two levels, one principle: nothing here decides feasibility by adding
up a pool the money could not actually reach.

trace_engine   reads the ACTUAL engine result (workspace.run through thesis.evaluate) period by period: opening balances,
               inflows, transfers (paired, cancelling in the consolidated total), releases, uses, closing balances, first unmet
               obligation or explicit unknown. Every closing balance is recomputed from the listed movements and checked
               against the engine, so it is a trace of the engine and not a second calculator. Annual inputs give annual
               answers: no intraday or intra-year statement is made beyond the engine's own dated checkpoints.
ledger         a small dated ledger with named accounts for fictional fixtures and explicit what-ifs: account eligibility per use,
               paired transfers, a declared allocation policy, both same-day orders when the order is not source-stated, and typed
               unknown releases that keep the answer conditional instead of assuming the favourable case.

A shortfall is an unmet requirement under the stated inputs, never a funded negative balance. Counts of tested runs are not
probabilities. Trace and engine result share one versioned input bundle (input_bundle_digest)."""
from __future__ import annotations

import itertools
from decimal import Decimal as D

from v9.delta import thesis as T, workspace as w
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.cash-trace/1"
LEDGER_SCHEMA = "yuclaw.cash-trace.dated-ledger/1"
LEDGER_RESULT = LEDGER_SCHEMA + "#result"
ORDERS = ("PAYMENTS_FIRST", "RECEIPTS_FIRST")
RESTRICTION_BASES = ("CONTRACT", "SOURCE_DISCLOSED", "SCENARIO_POLICY", "IMPLEMENTATION_LIMIT")
MAX_EVENTS, MAX_ACCOUNTS, MAX_ALLOCATION_COMBOS, MAX_UNKNOWN = 64, 12, 64, 3
LIMITS = ("A shortfall is an unmet funding requirement under the stated inputs, not a reported negative bank balance.",
          "Annual inputs give period-end results only; no date inside a period is implied unless a dated check is shown.",
          "Undrawn facilities are not cash; drawing them would be new financing, which the condition excludes.",
          "Tested runs are counts, not probabilities.")


def _s(v):
    return None if v is None else w.s(v)


def bundle_digest(spec, case, assumptions) -> str:
    return w.digest({"spec": spec["spec_digest"] if spec.get("spec_digest") else T.spec_digest(spec), "case": w.digest(case), "assumptions": assumptions})


# ---------------------------------------------------------------- the actual engine, traced
def _prereq_rows(case, gates):
    """Every release prerequisite the case states and the gate status the engine applied in this scenario."""
    applied = {}
    for g in gates:
        if g.get("condition"):
            applied.setdefault(g["condition"], []).append({k: g.get(k) for k in ("kind", "period", "requested", "allowed", "status")})
    out = []
    for c in case.get("release_conditions") or []:
        out.append({"condition": c["id"], "account": c["account"], "kind": c["kind"], "clause": c.get("clause"),
                    "prerequisites": [{k: p.get(k) for k in ("id", "text", "observed", "resolves_with")} for p in c.get("prerequisites", [])],
                    "unknown": [p["id"] for p in c.get("prerequisites", []) if p.get("observed") == "UNKNOWN"],
                    "applied_in_scenario": applied.get(c["id"], [])})
    return out


def NUM(x):
    """R03-33: an exact rational under the full exact contract (spec/3), the recorded Decimal otherwise."""
    return w.num(x) if w.full_active() else D(x)


def trace_engine(spec: dict, case: dict, assumptions: dict | None = None, *, cashflow_note=None) -> dict:
    with T.contract_ctx(spec):                                                    # R03-33: the trace follows its question's calculation contract
        return _trace_engine(spec, case, assumptions, cashflow_note=cashflow_note)


def _trace_engine(spec: dict, case: dict, assumptions: dict | None = None, *, cashflow_note=None) -> dict:
    a = T.engine_assumptions(spec) if assumptions is None else assumptions
    ev = T.evaluate(spec, case, a); res = ev["_res"]; acc = res.get("accounts") or {}
    by_year = acc.get("by_year") or {}; kinds = acc.get("kinds") or {}
    if not kinds:                                                 # a case with no accounts has one unrestricted pool: the waterfall itself
        return _trace_single_pool(spec, case, a, ev, res)
    ops = next(k for k, v in kinds.items() if v == "unrestricted"); ec = w.effective_case(case, a)
    transfers = a.get("transfers") or []; periods = []; mism = []
    for y in res["window"]:
        row = by_year.get(y) or {}; wf = res["waterfall"][y]
        if row.get("status") == w.UNAVAILABLE or not row:
            periods.append({"period": y, "status": "UNAVAILABLE", "missing": wf.get("closing_missing") or wf.get("missing") or row.get("missing") or []}); continue
        rows = []
        for k in row["open"]:
            mv = []
            for x in transfers:                                   # paired: each transfer is a row on both accounts
                if str(x["year"]) == y and x["from"] == k:
                    mv.append({"kind": "TRANSFER_OUT", "amount": _s(-NUM(x["amount"])), "counterparty": x["to"]})
                if str(x["year"]) == y and x["to"] == k:
                    mv.append({"kind": "TRANSFER_IN", "amount": _s(NUM(x["amount"])), "counterparty": x["from"]})
            if k == ops:
                ds = NUM(row["debt_service_funded"]); it, pr = NUM(wf["cash_interest"]), NUM(wf["principal"])
                mv.append({"kind": "OPERATING_INFLOW", "amount": wf["operating_cash_before_interest"]})
                mv.append({"kind": "CAPEX_FROM_OPERATIONS", "amount": _s(-NUM(row["capex_from_operations"]))})
                mv.append({"kind": "INTEREST", "amount": _s(-it)})
                mv.append({"kind": "PRINCIPAL", "amount": _s(-pr)})
                if ds:
                    mv.append({"kind": "DEBT_SERVICE_PAID_BY_RESERVE", "amount": _s(ds), "note": "reduces the interest and principal above; the engine does not split it between them"})
                if wf.get("distributions") not in (None, "0"):
                    mv.append({"kind": "DISTRIBUTION", "amount": _s(-NUM(wf["distributions"]))})
            else:
                ap = NUM(row["applied"].get(k, "0"))
                if ap:
                    mv.append({"kind": "USE_BY_RESTRICTED_ACCOUNT", "amount": _s(-ap), "use": "eligible capex" if kinds[k] == "project" else "own instrument debt service"})
            calc = NUM(row["open"][k]) + sum((NUM(m["amount"]) for m in mv), NUM(0))
            if w.s(calc) != w.s(NUM(row["close"][k])):
                mism.append(f"{k} {y}: movements give {w.s(calc)} vs engine {row['close'][k]}")
            rows.append({"account": k, "kind": kinds[k], "label": (acc.get("labels") or {}).get(k), "opening": row["open"][k], "movements": mv, "closing": row["close"][k]})
        if w.s(NUM(row["close"][ops])) != w.s(NUM(wf["closing_usable_cash"])):
            mism.append(f"{y}: operations closing differs from the engine's closing usable cash")
        cons = NUM(row["consolidated_close"])
        periods.append({"period": y, "status": "COMPUTED", "accounts": rows, "consolidated_close": _s(cons), "unrestricted_close": row["close"][ops], "restricted_close": _s(cons - NUM(row["close"][ops])),
                        "unrestricted_gap": row["unrestricted_gap"], "hidden_shortfall": row["hidden_shortfall"]})
    gates = ev.get("release_gates") or []; prereq = _prereq_rows(case, gates)
    first = ev["first_failure"]
    out = {"schema": SCHEMA, "input_bundle_digest": bundle_digest(spec, case, a), "engine_result_digest": ev["result_digest"], "status": ev["status"], "first_unmet": _first_unmet(first, ev, case), "missing": ev["missing"],
           "periods": periods, "prerequisites": prereq, "unknown_prerequisites": [{"condition": p["condition"], "account": p["account"], "prerequisite": q} for p in prereq for q in p["unknown"]],
           "not_cash": [{"key": o.get("key"), "label": o.get("label")} for o in ec.get("long_obligations", [])],
           "dated_payments": _dated(ec, a, res["window"]), "release_timing": ev.get("release_timing") or [], "gates": gates,
           "allocation_policy": {"name": "ENGINE_FIXED_RULE", "statement": "Each restricted account pays only its own eligible use, capped by release, balance and eligible amount, before operations. Everything else falls on operations. The engine does not search other allocations, so a failure is failure of this rule, not of every possible allocation."},
           "cross_check": "PASS" if not mism else "MISMATCH", "mismatches": mism, "limits": list(LIMITS)}
    out["trace_digest"] = w.digest({k: out[k] for k in ("input_bundle_digest", "engine_result_digest", "status", "first_unmet", "periods", "cross_check")})
    return out


def _trace_single_pool(spec, case, a, ev, res):
    periods = []; mism = []; opening = res["assumptions"].get("opening_usable_cash")
    prev = NUM(str(opening)) if opening is not None else None
    for y in res["window"]:
        wf = res["waterfall"][y]
        if wf.get("closing_usable_cash") is None or prev is None:
            periods.append({"period": y, "status": "UNAVAILABLE", "missing": wf.get("closing_missing") or []}); prev = None; continue
        close = NUM(wf["closing_usable_cash"]); dist = NUM(wf.get("distributions") or "0")
        mv = [{"kind": "OPERATING_INFLOW", "amount": wf["operating_cash_before_interest"]}, {"kind": "CAPEX_FROM_OPERATIONS", "amount": _s(-NUM(wf["capex"]))}, {"kind": "INTEREST", "amount": _s(-NUM(wf["cash_interest"]))},
              {"kind": "PRINCIPAL", "amount": _s(-NUM(wf["principal"]))}] + ([{"kind": "DISTRIBUTION", "amount": _s(-dist)}] if dist else [])
        calc = prev + sum((NUM(m["amount"]) for m in mv), NUM(0))
        if w.s(calc) != w.s(close):
            mism.append(f"{y}: movements give {w.s(calc)} vs engine {w.s(close)}")
        periods.append({"period": y, "status": "COMPUTED", "accounts": [{"account": "operations", "kind": "unrestricted", "label": None, "opening": _s(prev), "movements": mv, "closing": _s(close)}], "consolidated_close": _s(close), "unrestricted_close": _s(close), "restricted_close": "0", "unrestricted_gap": _s(-close) if close < 0 else "0", "hidden_shortfall": False})
        prev = close
    out = {"schema": SCHEMA, "input_bundle_digest": bundle_digest(spec, case, a), "engine_result_digest": ev["result_digest"], "status": ev["status"], "first_unmet": _first_unmet(ev["first_failure"], ev, case), "missing": ev["missing"],
           "periods": periods, "prerequisites": [], "unknown_prerequisites": [], "not_cash": [{"key": o.get("key"), "label": o.get("label")} for o in case.get("long_obligations", [])], "dated_payments": _dated(case, a, res["window"]), "release_timing": [], "gates": [],
           "allocation_policy": {"name": "SINGLE_POOL", "statement": "This case discloses no restricted accounts; all usable cash is one pool."}, "cross_check": "PASS" if not mism else "MISMATCH", "mismatches": mism, "limits": list(LIMITS)}
    out["trace_digest"] = w.digest({k: out[k] for k in ("input_bundle_digest", "engine_result_digest", "status", "first_unmet", "periods", "cross_check")})
    return out


def _first_unmet(first, ev, case):
    if first:
        return {"state": "UNMET", "period": first, "margin": ev["binding_margin"], "detail": "the first tested point below the condition"}
    if ev["status"] == "UNRESOLVED":
        return {"state": "UNKNOWN", "missing": ev["missing"]}
    return {"state": "NONE", "margin": ev["binding_margin"], "period": ev["binding_period"]}


def _dated(case, a, window):
    out = []
    for y in window:
        out += [dict(d, period=y) for d in T._dated_payments(case, a, y)]          # under spec/3 w.s is exact (exact-2)
    return out


def replay_engine(spec, case, blob) -> dict:
    """Recompute a saved trace from the same pinned inputs; anything else is NOT_REPRODUCED."""
    if blob.get("schema") != SCHEMA:
        raise DeltaRefusal("TRACE", f"unsupported trace schema {blob.get('schema')!r}")
    again = trace_engine(spec, case, _assumptions_for_replay(spec, blob))
    return {"status": "REPRODUCED" if again["trace_digest"] == blob["trace_digest"] else "NOT_REPRODUCED", "trace_digest": again["trace_digest"], "engine_result_digest": again["engine_result_digest"]}


def _assumptions_for_replay(spec, blob):
    return T.engine_assumptions(spec) if blob.get("assumptions") is None else blob["assumptions"]


# ---------------------------------------------------------------- dated ledger with named accounts
def validate_ledger(lg: dict, *, max_events: int = MAX_EVENTS) -> dict:
    if lg.get("schema") != LEDGER_SCHEMA:
        raise DeltaRefusal("LEDGER_INPUT", "not a dated account ledger")
    if len(lg.get("events", [])) > max_events or len(lg.get("accounts", [])) > MAX_ACCOUNTS:
        raise DeltaRefusal("LEDGER_LIMIT", f"at most {max_events} events and {MAX_ACCOUNTS} accounts")
    if not lg.get("unit") or not lg.get("currency"):
        raise DeltaRefusal("LEDGER_INPUT", "declare one currency and unit for the whole ledger")
    keys = set()
    for ac in lg.get("accounts", []):
        if ac.get("key") in keys or not ac.get("key"):
            raise DeltaRefusal("LEDGER_INPUT", f"account key missing or duplicated: {ac.get('key')!r}")
        keys.add(ac["key"])
        if ac.get("restriction_basis") not in RESTRICTION_BASES:
            raise DeltaRefusal("LEDGER_INPUT", f"{ac['key']}: restriction_basis must be one of {', '.join(RESTRICTION_BASES)}")
        T._num(ac.get("opening"), f"{ac['key']}.opening")
        if not isinstance(ac.get("allowed_uses"), list) or not ac["allowed_uses"]:
            raise DeltaRefusal("LEDGER_INPUT", f"{ac['key']}: state the allowed uses (a list)")
    ids = set()
    for e in lg.get("events", []):
        if e.get("id") in ids or not e.get("id"):
            raise DeltaRefusal("LEDGER_INPUT", f"event id missing or duplicated: {e.get('id')!r}")
        ids.add(e["id"]); k = e.get("kind")
        if k not in ("receipt", "payment", "transfer"):
            raise DeltaRefusal("LEDGER_INPUT", f"{e['id']}: kind must be receipt, payment or transfer")
        if e.get("amount") is None:
            if not (k == "payment" and e.get("unknown_amount")):          # R03-16: only an explicitly unresolved outflow may omit it
                raise DeltaRefusal("LEDGER_INPUT", f"{e['id']}: amount missing (a missing input is never zero)")
        elif T._num(e["amount"], e["id"]) < 0:
            raise DeltaRefusal("LEDGER_INPUT", f"{e['id']}: amounts are positive; the kind gives the direction")
        if k == "receipt" and e.get("account") not in keys:
            raise DeltaRefusal("LEDGER_INPUT", f"{e['id']}: receipt account must be a declared account")
        if k == "transfer" and (e.get("from") not in keys or e.get("to") not in keys or e["from"] == e["to"]):
            raise DeltaRefusal("LEDGER_INPUT", f"{e['id']}: a transfer needs two different declared accounts")
        if k == "payment" and not e.get("use"):
            raise DeltaRefusal("LEDGER_INPUT", f"{e['id']}: a payment needs a declared use")
        if e.get("unknown_prerequisite"):
            if k != "transfer":
                raise DeltaRefusal("LEDGER_INPUT", f"{e['id']}: only a transfer may have an unknown prerequisite here")
            if not e.get("assumed_date"):
                raise DeltaRefusal("LEDGER_INPUT", f"{e['id']}: an unknown release must state the assumed date of its hypothetical run")
        elif not e.get("date"):
            raise DeltaRefusal("LEDGER_INPUT", f"{e['id']}: a date is required (a release with an unknown date must say what is unknown)")
    if sum(1 for e in lg["events"] if e.get("unknown_prerequisite")) > MAX_UNKNOWN:
        raise DeltaRefusal("LEDGER_LIMIT", f"at most {MAX_UNKNOWN} unknown releases")
    return lg


def _eligible(lg, event):
    return [a["key"] for a in lg["accounts"] if event["use"] in a["allowed_uses"]]


def _policy_orders(lg):
    """Every order of eligible accounts for each payment with more than one eligible account, capped."""
    multi = [(e["id"], _eligible(lg, e)) for e in lg["events"] if e["kind"] == "payment" and len(_eligible(lg, e)) > 1]
    n = 1
    for _i, el in multi:
        import math
        n *= math.factorial(len(el))
    if n > MAX_ALLOCATION_COMBOS:
        return None, n
    return [dict(zip([i for i, _e in multi], combo)) for combo in itertools.product(*[list(itertools.permutations(el)) for _i, el in multi])] or [{}], n


def _sequences(lg, limit: int) -> list:
    """Orders of same-day payments to test (the listed order first), bounded; only days with more than one payment vary."""
    days = {}
    for e in lg["events"]:
        if e["kind"] == "payment" and e.get("date"):
            days.setdefault(e["date"], []).append(e["id"])
    multi = {d: ids for d, ids in days.items() if len(ids) > 1}
    if not multi:
        return [None]
    combos = list(itertools.product(*[list(itertools.permutations(ids)) for ids in multi.values()]))
    out = [dict(zip(multi, map(list, c))) for c in combos][:max(1, limit)]
    listed = {d: list(ids) for d, ids in multi.items()}
    return [listed] + [o for o in out if o != listed] if limit >= 1 else [listed]


def _simulate(lg, order: str, include_unknown: frozenset, policy: dict, sequence: dict | None = None, *, placement: str = "BEFORE_PAYMENTS", day_orders: dict | None = None):
    """One run. Same-day events keep their listed order within their rank; `sequence` (date → [ids]) varies that for the
    allocation analysis only, so which payment reaches a shared account first is never decided by an arbitrary sort.

    R03-16 (ledgers marked `ordering_v2`, used by funding plans under yuclaw.fplan-semantics/2):
    * a transfer is its own category, never an ordinary receipt: `placement` puts unordered transfers before or after the day's
      payments (the caller tests both when it matters); `day_orders` (date → exact [ids]) tests one explicit interleaving;
    * every `after` edge is applied and the effective sequence is VERIFIED against every edge (LEDGER_ORDER_VERIFY otherwise);
    * a payment with `unknown_amount` is an unresolved outflow: every eligible account it could draw on becomes unresolved,
      a transfer from an unresolved account makes its destination unresolved, a later receipt never resolves it, and a payment
      that reaches an unresolved account before it is paid has unresolved funding (paid = None). Untouched accounts keep exact
      results. Legacy ledgers (no flag, no unknown amounts) run exactly as before."""
    v2 = bool(lg.get("ordering_v2"))
    bal = {a["key"]: D(str(a["opening"])) for a in lg["accounts"]}; decl = lg.get("allocation_policy") or {}; rows = []; shorts = []; requested = D(0)
    unres, unres_rows = set(), []
    ev = []
    for n_, e in enumerate(lg["events"]):
        e = dict(e, _seq=n_)
        if e.get("unknown_prerequisite"):
            if e["id"] in include_unknown:
                ev.append(dict(e, date=e["assumed_date"], _assumed=True))
        else:
            ev.append(e)
    if v2:
        cat = {"receipt": "R", "payment": "P", "transfer": "T"}
        base_rank = {"RECEIPTS_FIRST": {"R": 1, "P": 2}, "PAYMENTS_FIRST": {"P": 1, "R": 2}}[order]
        rank = lambda e: base_rank[cat[e["kind"]]] if cat[e["kind"]] != "T" else (0 if placement == "BEFORE_PAYMENTS" else 3)
    else:
        rank = lambda e: (1 if e["kind"] == "payment" else 0) if order == "RECEIPTS_FIRST" else (0 if e["kind"] == "payment" else 1)
    seq_rank = lambda e: (sequence.get(e["date"], []).index(e["id"]) if sequence and e["id"] in sequence.get(e["date"], []) else e["_seq"])
    if day_orders:
        exact = lambda e: (0, day_orders[e["date"]].index(e["id"])) if e["date"] in day_orders and e["id"] in day_orders[e["date"]] else (1, 0)
        ev.sort(key=lambda e: (e["date"],) + ((exact(e)[1], 0, 0) if exact(e)[0] == 0 else (10 ** 6 + rank(e), 0, seq_rank(e))))
    else:
        ev.sort(key=lambda e: (e["date"], rank(e), seq_rank(e)))
    for _ in range(len(ev) * len(ev) + 1):                       # a stated order on one day overrides the tested order
        moved = False
        for i, e in enumerate(ev):
            for prior in e.get("after", []):
                j = next((n for n, x in enumerate(ev) if x["id"] == prior), None)
                if j is not None and j > i and ev[j]["date"] == e["date"]:
                    ev.insert(j, ev.pop(i)); moved = True; break
            if moved:
                break
        if not moved:
            break
    if v2:                                                       # verify the effective order against every edge
        pos = {x["id"]: n for n, x in enumerate(ev)}
        for x in ev:
            for prior in x.get("after", []):
                if prior in pos and ev[pos[prior]]["date"] == x["date"] and pos[prior] > pos[x["id"]]:
                    raise DeltaRefusal("LEDGER_ORDER_VERIFY", f"{x['id']} must follow {prior} but the compiled order does not; nothing was reported")
    for e in ev:
        before = sum(bal.values(), D(0)); known = e.get("amount") is not None
        amt = D(str(e["amount"])) if known else None
        row = {"id": e["id"], "date": e["date"], "kind": e["kind"], "label": e.get("label"), "amount": w.s(amt) if known else None, "movements": [], "assumed": bool(e.get("_assumed"))}
        if e["kind"] == "receipt":
            bal[e["account"]] += amt; row["movements"].append({"account": e["account"], "delta": w.s(amt)})
            if e["account"] in unres:
                row["into_unresolved_account"] = True                 # a later receipt does not resolve an earlier unknown use
        elif e["kind"] == "transfer":
            if e.get("unknown_effect"):                                # release authority or entity unknown: not computed
                if bal[e["from"]] > 0 or e["from"] in unres:
                    unres.add(e["from"])
                unres.add(e["to"]); row["transfer_moved"] = None; row["unresolved"] = e["unknown_effect"]
            elif e["from"] in unres:
                moved_amt = min(amt, bal[e["from"]]); bal[e["from"]] -= moved_amt; bal[e["to"]] += moved_amt
                unres.add(e["to"]); row["transfer_moved"] = None; row["unresolved"] = "SOURCE_ACCOUNT_UNRESOLVED"
            else:
                moved_amt = min(amt, bal[e["from"]]); bal[e["from"]] -= moved_amt; bal[e["to"]] += moved_amt
                row["movements"] += [{"account": e["from"], "delta": w.s(-moved_amt)}, {"account": e["to"], "delta": w.s(moved_amt)}]; row["transfer_moved"] = w.s(moved_amt)
                if moved_amt < amt:
                    row["transfer_short"] = w.s(amt - moved_amt)
                if w.s(sum(bal.values(), D(0))) != w.s(before):
                    raise DeltaRefusal("LEDGER_INVARIANT", f"{e['id']}: a transfer changed total cash")
        else:
            order_ = list(policy.get(e["id"]) or decl.get(e["id"]) or decl.get("default") or _eligible(lg, e)); order_ = [k for k in order_ if k in _eligible(lg, e)]
            row["use"] = e["use"]; row["eligible_accounts"] = order_
            if not known:                                              # unresolved outflow: every account it could reach is unresolved
                touched = [k for k in order_ if bal[k] > 0 or k in unres]
                unres.update(touched); row["paid"] = None; row["unresolved"] = e.get("unknown_amount"); row["unresolved_accounts"] = touched; unres_rows.append(row)
            else:
                left = amt; requested += amt; hit = None
                for k in order_:
                    if k in unres:
                        hit = k; break
                    take = min(left, max(bal[k], D(0)))
                    if take > 0:
                        bal[k] -= take; left -= take; row["movements"].append({"account": k, "delta": w.s(-take)})
                    if left == 0:
                        break
                if hit is not None and left > 0:                       # funding reaches an unresolved account: unknown
                    rest = order_[order_.index(hit):]
                    unres.update(k for k in rest if bal[k] > 0 or k in unres)
                    row["paid"] = None; row["unresolved"] = "FUNDING_DEPENDS_ON_UNRESOLVED_ACCOUNT"; row["unresolved_accounts"] = sorted(unres & set(rest)); row["paid_from_resolved_accounts"] = w.s(amt - left); unres_rows.append(row)
                else:
                    row["paid"] = w.s(amt - left)
                    if left > 0:
                        row["shortfall"] = w.s(left); shorts.append(row)
        row["balances_after"] = {k: (None if k in unres else w.s(v)) for k, v in bal.items()}; row["total_cash_after"] = None if unres else w.s(sum(bal.values(), D(0)))
        rows.append(row)
    first = shorts[0] if shorts else None
    openings = sum((D(str(a["opening"])) for a in lg["accounts"]), D(0)); receipts = sum((D(str(e["amount"])) for e in lg["events"] if e["kind"] == "receipt"), D(0))
    any_unknown = any(e.get("amount") is None for e in lg["events"] if e["kind"] == "payment")
    payments = sum((D(str(e["amount"])) for e in lg["events"] if e["kind"] == "payment" and e.get("amount") is not None), D(0))
    out = {"rows": rows, "first_unmet": None if first is None else {k: first.get(k) for k in ("id", "date", "label", "amount", "paid", "shortfall")}, "end_balances": {k: (None if k in unres else w.s(v)) for k, v in bal.items()},
           "end_total": None if unres else w.s(sum(bal.values(), D(0))), "aggregate_end": None if any_unknown else w.s(openings + receipts - payments),
           "status": "FAILS" if first else ("UNRESOLVED" if unres_rows else "HOLDS"), "shortfalls": [{"id": r["id"], "date": r["date"], "shortfall": r["shortfall"]} for r in shorts]}
    if v2:
        out["effective_sequence"] = [x["id"] for x in ev]; out["unresolved_accounts"] = sorted(unres)
        out["first_unresolved"] = None if not unres_rows else {k: unres_rows[0].get(k) for k in ("id", "date", "label", "unresolved")}
    return out


def ledger(lg: dict, *, max_events: int = MAX_EVENTS) -> dict:
    """Runs the declared ledger under every same-day order it does not fix and every unknown release included/excluded, and under
    a bounded set of allocations. Reports the answer honestly: HOLDS, FAILS, DEPENDS_ON_SAME_DAY_ORDER, or UNKNOWN_DEPENDS_ON_PREREQUISITE.
    The aggregate figure is shown as arithmetic only; it never decides feasibility."""
    validate_ledger(lg, max_events=max_events); pol, ncombos = _policy_orders(lg)
    unknown = [e["id"] for e in lg["events"] if e.get("unknown_prerequisite")]
    orders = (lg["same_day_order"],) if lg.get("same_day_order") in ORDERS else ORDERS
    base = _simulate(lg, orders[0], frozenset(), {})
    runs = []
    for o in orders:
        for inc in itertools.chain.from_iterable(itertools.combinations(unknown, r) for r in range(len(unknown) + 1)):
            r_ = _simulate(lg, o, frozenset(inc), {})
            runs.append({"order": o, "unknown_included": list(inc), "status": r_["status"], "first_unmet": r_["first_unmet"], "end_total": r_["end_total"], "end_balances": r_["end_balances"]})
    without = [r for r in runs if not r["unknown_included"]]
    alloc = None
    if pol is None:
        alloc = {"status": "NOT_ANALYSED", "reason": f"{ncombos} allocation orders exceed the limit of {MAX_ALLOCATION_COMBOS}; the declared policy is the only one tested"}
    elif len(pol) > 1:
        rows = []
        seqs = _sequences(lg, MAX_ALLOCATION_COMBOS // len(pol))
        for p in pol:
            for sq in seqs:
                r_ = _simulate(lg, orders[0], frozenset(), p, sq)
                rows.append({"policy": p, "sequence": sq, "status": r_["status"], "first_unmet": r_["first_unmet"]})
        sts = {r["status"] for r in rows}; firsts = {(r["first_unmet"] or {}).get("id") for r in rows}; shorts = {(r["first_unmet"] or {}).get("shortfall") for r in rows}
        alloc = {"status": "ANALYSED", "tested_allocations": len(rows), "holds_under": sum(1 for r in rows if r["status"] == "HOLDS"), "rows": rows, "depends_on_policy": len(sts) > 1 or len(firsts) > 1 or len(shorts) > 1,
                 "note": "tested allocations only: every order of eligible accounts for each multi-account payment; not a statement about any other allocation"}
    status_set = {r["status"] for r in without}
    if unknown and len({r["status"] for r in runs}) > 1:
        status = "UNKNOWN_DEPENDS_ON_PREREQUISITE"
    elif len(status_set) > 1:
        status = "DEPENDS_ON_SAME_DAY_ORDER"
    else:
        status = base["status"]
    out = {"schema": LEDGER_RESULT, "label": lg.get("label"), "fictional": bool(lg.get("fictional")), "unit": lg["unit"], "currency": lg["currency"], "status": status, "base": base, "orders_tested": list(orders), "same_day_order_declared_by_source": lg.get("same_day_order") in ORDERS,
           "unknown_releases": [{"id": e["id"], "prerequisite": e["unknown_prerequisite"], "assumed_date": e["assumed_date"]} for e in lg["events"] if e.get("unknown_prerequisite")], "runs": runs, "allocation": alloc,
           "restrictions": [{"account": a["key"], "basis": a["restriction_basis"], "allowed_uses": a["allowed_uses"], "ref": a.get("ref")} for a in lg["accounts"]], "probability_claim": False,
           "note": "the runs are the cases tested; none is more likely than another"}
    out["result_digest"] = w.digest({k: out[k] for k in ("status", "base", "runs", "allocation")})
    return out


def _acc(key, opening, uses, basis, ref=None):
    return {"key": key, "opening": opening, "allowed_uses": uses, "restriction_basis": basis, **({"ref": ref} if ref else {})}


FX_LABEL = "FICTIONAL FIXTURE — no company, no real accounts"


def fixture(variant: str = "base") -> dict:
    """The order's mandatory fictional fixture. Currency USD, unit USD millions, all amounts below in that unit."""
    ev = [{"id": "op-inflow", "date": "2026-06-30", "kind": "receipt", "account": "unrestricted", "amount": "30", "label": "operating inflow"},
          {"id": "project", "date": "2026-07-01", "kind": "payment", "use": "project_spend", "amount": "50", "label": "eligible project spending"},
          {"id": "corp-debt", "date": "2026-07-01", "kind": "payment", "use": "corporate_debt", "amount": "80", "label": "corporate debt payment"}]
    acc = [_acc("unrestricted", "40", ["project_spend", "corporate_debt"], "IMPLEMENTATION_LIMIT"), _acc("project_cash", "70", ["project_spend"], "SOURCE_DISCLOSED")]
    pol = {"default": ["project_cash", "unrestricted"]}
    if variant == "timely":
        ev.append({"id": "release", "date": "2026-06-30", "kind": "transfer", "from": "project_cash", "to": "unrestricted", "amount": "20", "label": "hypothetical release by June 30"})
    elif variant == "late":
        ev.append({"id": "release", "date": "2026-07-02", "kind": "transfer", "from": "project_cash", "to": "unrestricted", "amount": "20", "label": "hypothetical release on July 2"})
    elif variant == "unknown":
        ev.append({"id": "release", "date": None, "kind": "transfer", "from": "project_cash", "to": "unrestricted", "amount": "20", "label": "release subject to an unknown condition", "unknown_prerequisite": "fictional release condition not stated", "assumed_date": "2026-06-30"})
    elif variant == "binding":
        acc[1] = _acc("project_cash", "70", ["project_spend"], "CONTRACT", ref="FICTIONAL contract clause: project cash may pay project spending only")
    elif variant == "hypothetical_policy":
        acc[1] = _acc("project_cash", "70", ["project_spend", "corporate_debt"], "SCENARIO_POLICY", ref="HYPOTHETICAL policy change, not a source fact: project cash may also pay corporate debt")
    elif variant != "base":
        raise DeltaRefusal("LEDGER_INPUT", f"unknown fixture variant {variant!r}")
    return {"schema": LEDGER_SCHEMA, "fictional": True, "label": f"{FX_LABEL} ({variant})", "currency": "USD", "unit": "USD millions", "accounts": acc, "events": ev, "allocation_policy": pol}


def same_day_fixture() -> dict:
    return {"schema": LEDGER_SCHEMA, "fictional": True, "label": f"{FX_LABEL} (same-day order)", "currency": "USD", "unit": "USD millions", "allocation_policy": {},
            "accounts": [_acc("unrestricted", "60", ["debt"], "IMPLEMENTATION_LIMIT")],
            "events": [{"id": "receipt", "date": "2026-07-01", "kind": "receipt", "account": "unrestricted", "amount": "30", "label": "receipt, same date"}, {"id": "payment", "date": "2026-07-01", "kind": "payment", "use": "debt", "amount": "80", "label": "payment, same date"}]}
