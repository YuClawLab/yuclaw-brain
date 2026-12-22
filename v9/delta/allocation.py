"""R03-48 wf (order s09; owner choice ALLOCATION stays open): an explicit, stated allocation of eligible cash across typed pools, with a
per-pool trace. Contract yuclaw.cash-allocation/1. Exact (fractions.Fraction); amounts are written as exact decimals or, when a value has no
terminating decimal, refused (ALLOC_PRECISION). Reads only: nothing is saved, no funding plan or calendar result changes.

Pools have a KIND: UNRESTRICTED (any listed use), RESTRICTED (its listed uses only, until a stated release adds uses from a date),
COMMITTED (already committed to its listed uses; never free cash), UNKNOWN (eligibility not established: never counted as free cash) and
CONTINGENT (usable only when its stated condition is TRUE; FALSE or UNKNOWN means not usable). A pool also states its entity, currency and an
optional minimum balance (floor). A payment may draw only on pools of its own entity and currency whose kind and uses permit it, and only the
part of a balance above the floor (floor_mode PROTECTED, the default of this contract) — or, with floor_mode REPORT_ONLY, below the floor too,
in which case each breach is reported as a RESERVE_BREACH, a finding distinct from a missed payment.

Which eligible pool pays first is a STATED allocation: NARROWEST_FIRST (fewest permitted uses first), WIDEST_FIRST, or STATED_ORDER (a
complete ranking of the pools), with its basis (SOURCE with a reference, or ASSUMPTION). Without a statement both NARROWEST_FIRST and
WIDEST_FIRST are run and a payment whose result differs is ALLOCATION_DEPENDENT. Same-day order: RECEIPTS_FIRST or PAYMENTS_FIRST when
stated; otherwise both are run (ORDER_DEPENDENT where they differ). Transfers run before the day's payments when receipts come first and
after them when payments come first.

A transfer is requested, then checked: permitted (authorization TRUE; same currency; a RESTRICTED or COMMITTED source needs a stated release
path to the destination ('release_to'); another entity needs the authorization to say so), available (balance above the source floor), moved, short, with
reasons. An UNKNOWN authorization moves nothing and the payments it could change are AUTHORIZATION_DEPENDENT (both readings are computed).
An empty source never moves zero silently: requested, available 0, moved 0, short = requested, reason SOURCE_EMPTY.

Every movement is one row (receipt, payment draw, transfer leg) and every pool reconciles: closing = opening + receipts + transfers in
- payment draws - transfers out; the check runs on every result (ALLOC_INVARIANT otherwise). No balance goes below zero; below the floor
only under REPORT_ONLY. Nothing is inferred from an issuer name or generic language: every term is a stated input."""
from __future__ import annotations

import copy
from datetime import date, timedelta
from decimal import Decimal as D, InvalidOperation
from fractions import Fraction as Fr

from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.cash-allocation/1"
RESULT = SCHEMA + "#result"
KINDS = ("UNRESTRICTED", "RESTRICTED", "COMMITTED", "UNKNOWN", "CONTINGENT")
POLICIES = ("NARROWEST_FIRST", "WIDEST_FIRST", "STATED_ORDER")
BASES = ("SOURCE", "ASSUMPTION")
ORDERS = ("RECEIPTS_FIRST", "PAYMENTS_FIRST")
FLOOR_MODES = ("PROTECTED", "REPORT_ONLY")
TRI = ("TRUE", "FALSE", "UNKNOWN")
MAX_EVENTS, MAX_POOLS, MAX_SEARCH = 200, 24, 4000


def _fr(v, what) -> Fr:
    if isinstance(v, bool) or v is None:
        raise DeltaRefusal("ALLOC_INPUT", f"{what}: a number is required")
    s = str(v).strip()
    if not s or any(c not in "0123456789.-" for c in s):
        raise DeltaRefusal("ALLOC_INPUT", f"{what}: {v!r} is not a decimal number written with ASCII digits")
    try:
        d = D(s)
    except InvalidOperation:
        raise DeltaRefusal("ALLOC_INPUT", f"{what}: {v!r} is not a number") from None
    if not d.is_finite():
        raise DeltaRefusal("ALLOC_INPUT", f"{what}: {v!r} is not finite")
    return Fr(d)


def fs(x: Fr | None) -> str | None:
    """An exact decimal string; a value with no terminating decimal refuses (never rounded)."""
    if x is None:
        return None
    x = Fr(x); d = x.denominator; n2 = n5 = 0
    while d % 2 == 0:
        d //= 2; n2 += 1
    while d % 5 == 0:
        d //= 5; n5 += 1
    if d != 1:
        raise DeltaRefusal("ALLOC_PRECISION", f"{x} has no terminating decimal; nothing is rounded")
    p = max(n2, n5); q = x * 10 ** p
    s = str(abs(q.numerator)).rjust(p + 1, "0")
    out = (s[:-p] + "." + s[-p:]).rstrip("0").rstrip(".") if p else s
    return ("-" if x < 0 else "") + out


def _date(s, what) -> date:
    try:
        return date.fromisoformat(s)
    except (TypeError, ValueError):
        raise DeltaRefusal("ALLOC_INPUT", f"{what}: {s!r} is not a date in YYYY-MM-DD form") from None


def _uses(p):
    u = p.get("uses")
    if u == "ANY":
        return "ANY"
    if not isinstance(u, list) or not u or not all(isinstance(x, str) and x for x in u):
        raise DeltaRefusal("ALLOC_INPUT", f"pool {p.get('key')}: uses must be ANY or a list of named uses")
    return list(u)


def validate(spec: dict) -> dict:
    if not isinstance(spec, dict) or spec.get("schema") != SCHEMA:
        raise DeltaRefusal("ALLOC_INPUT", f"not a {SCHEMA} request")
    if not spec.get("currency"):
        raise DeltaRefusal("ALLOC_INPUT", "state the currency every payment is due in")
    pools = spec.get("pools") or []
    if not pools or len(pools) > MAX_POOLS:
        raise DeltaRefusal("ALLOC_INPUT", f"between 1 and {MAX_POOLS} pools")
    keys = set()
    for p in pools:
        if not p.get("key") or p["key"] in keys:
            raise DeltaRefusal("ALLOC_INPUT", f"pool key missing or duplicated: {p.get('key')!r}")
        keys.add(p["key"])
        if p.get("kind") not in KINDS:
            raise DeltaRefusal("ALLOC_INPUT", f"pool {p['key']}: kind must be one of {', '.join(KINDS)}")
        if not p.get("entity"):
            raise DeltaRefusal("ALLOC_INPUT", f"pool {p['key']}: state the entity that holds it")
        _uses(p)
        if _fr(p.get("opening", "0"), f"pool {p['key']} opening") < 0 or _fr(p.get("floor", "0"), f"pool {p['key']} floor") < 0:
            raise DeltaRefusal("ALLOC_INPUT", f"pool {p['key']}: opening and floor are not negative")
        if p["kind"] == "CONTINGENT" and (p.get("condition") or {}).get("state") not in TRI:
            raise DeltaRefusal("ALLOC_INPUT", f"pool {p['key']}: a contingent pool states its condition (TRUE, FALSE or UNKNOWN)")
        rel = p.get("release")
        if rel is not None:
            _date(rel.get("date"), f"pool {p['key']} release date")
            if not isinstance(rel.get("uses"), list) or not rel["uses"] or rel.get("basis") not in ("SOURCE", "HYPOTHETICAL"):
                raise DeltaRefusal("ALLOC_INPUT", f"pool {p['key']}: a release states its date, the uses it adds and its basis (SOURCE or HYPOTHETICAL)")
    ev = spec.get("events") or []
    if len(ev) > MAX_EVENTS:
        raise DeltaRefusal("ALLOC_LIMIT", f"at most {MAX_EVENTS} events; nothing was run")
    ids = set()
    for e in ev:
        if not e.get("id") or e["id"] in ids:
            raise DeltaRefusal("ALLOC_INPUT", f"event id missing or duplicated: {e.get('id')!r}")
        ids.add(e["id"])
        if e.get("date") is None:
            raise DeltaRefusal("ALLOC_UNDATED", f"{e['id']}: an undated event cannot be allocated; state its date (no undated rule is assumed here)")
        _date(e["date"], e["id"])
        if _fr(e.get("amount"), e["id"]) < 0:
            raise DeltaRefusal("ALLOC_INPUT", f"{e['id']}: amounts are positive; the kind gives the direction")
        k = e.get("kind")
        if k == "receipt" and e.get("pool") not in keys:
            raise DeltaRefusal("ALLOC_INPUT", f"{e['id']}: a receipt names a declared pool")
        elif k == "payment" and (not e.get("use") or not e.get("entity")):
            raise DeltaRefusal("ALLOC_INPUT", f"{e['id']}: a payment states its use and entity")
        elif k == "transfer":
            if e.get("from") not in keys or e.get("to") not in keys or e["from"] == e["to"]:
                raise DeltaRefusal("ALLOC_INPUT", f"{e['id']}: a transfer names two different declared pools")
            if e.get("authorized") not in TRI:
                raise DeltaRefusal("ALLOC_INPUT", f"{e['id']}: state whether the transfer is authorized (TRUE, FALSE or UNKNOWN)")
        elif k not in ("receipt", "payment", "transfer"):
            raise DeltaRefusal("ALLOC_INPUT", f"{e['id']}: kind must be receipt, payment or transfer")
    al = spec.get("allocation")
    if al is not None:
        if al.get("policy") not in POLICIES or al.get("basis") not in BASES:
            raise DeltaRefusal("ALLOC_INPUT", f"a stated allocation names its policy ({', '.join(POLICIES)}) and basis (SOURCE or ASSUMPTION)")
        if al["basis"] == "SOURCE" and not al.get("ref"):
            raise DeltaRefusal("ALLOC_INPUT", "an allocation stated by a source gives its reference")
        if al["policy"] == "STATED_ORDER" and sorted(al.get("order") or []) != sorted(keys):
            raise DeltaRefusal("ALLOC_INPUT", "a stated order ranks every pool exactly once; nothing is assumed for a pool left out")
    if spec.get("same_day") not in (None,) + ORDERS:
        raise DeltaRefusal("ALLOC_INPUT", "same_day is RECEIPTS_FIRST or PAYMENTS_FIRST (or not stated: both are run)")
    if spec.get("floor_mode", "PROTECTED") not in FLOOR_MODES:
        raise DeltaRefusal("ALLOC_INPUT", "floor_mode is PROTECTED or REPORT_ONLY")
    return spec


def _width(p) -> int:
    u = _uses(p)
    return 10 ** 6 if u == "ANY" else len(u)


def eligibility(spec: dict, p: dict, pay: dict, on: str) -> str | None:
    """None when pool p may pay `pay` on date `on`; otherwise the reason it may not."""
    if (p.get("currency") or spec["currency"]) != (pay.get("currency") or spec["currency"]):
        return "CURRENCY"
    if p["entity"] != pay["entity"]:
        return "ENTITY"
    if p["kind"] == "UNKNOWN":
        return "ELIGIBILITY_UNKNOWN"
    if p["kind"] == "CONTINGENT":
        st = (p.get("condition") or {}).get("state")
        if st != "TRUE":
            return "CONDITION_" + st
    u = _uses(p); use = pay["use"]
    if u == "ANY" or use in u:
        return None
    rel = p.get("release")
    if rel and p["kind"] in ("RESTRICTED", "COMMITTED") and rel["date"] <= on and use in rel["uses"]:
        return None
    if rel and use in rel["uses"] and rel["date"] > on:
        return "RELEASED_ONLY_LATER"
    return "USE_NOT_PERMITTED"


def _rank(spec, policy, pools):
    if policy == "STATED_ORDER":
        pos = {k: n for n, k in enumerate(spec["allocation"]["order"])}
        return sorted(pools, key=lambda p: pos[p["key"]])
    rev = policy == "WIDEST_FIRST"
    return sorted(pools, key=lambda p: ((-_width(p)) if rev else _width(p), p["key"]))


def _transfer_check(spec, pools, e, bal, unknown_as):
    src, dst = pools[e["from"]], pools[e["to"]]; req = _fr(e["amount"], e["id"]); why = []
    auth = e["authorized"] if e["authorized"] != "UNKNOWN" else unknown_as
    if auth == "FALSE":
        why.append("NOT_AUTHORIZED")
    elif auth == "UNKNOWN":
        why.append("AUTHORIZATION_UNKNOWN")
    if (src.get("currency") or spec["currency"]) != (dst.get("currency") or spec["currency"]):
        why.append("CURRENCY")
    if src["kind"] in ("RESTRICTED", "COMMITTED") and e["to"] not in (src.get("release_to") or []):
        why.append("NO_RELEASE_TO_DESTINATION")
    if src["entity"] != dst["entity"] and not e.get("cross_entity_authorized"):
        why.append("ENTITY_BOUNDARY")
    if src["kind"] == "UNKNOWN":
        why.append("SOURCE_ELIGIBILITY_UNKNOWN")
    floor = _fr(src.get("floor", "0"), "floor") if spec.get("floor_mode", "PROTECTED") == "PROTECTED" else Fr(0)
    avail = max(bal[e["from"]] - floor, Fr(0))
    permitted = req if not why else Fr(0)
    moved = min(permitted, avail)
    if not why and avail == 0:
        why.append("SOURCE_EMPTY" if bal[e["from"]] == 0 else "BELOW_FLOOR")
    elif not why and moved < req:
        why.append("PARTIAL_SOURCE_BALANCE")
    return {"requested": req, "permitted": permitted, "available": avail, "moved": moved, "short": req - moved, "reasons": why}


def _simulate(spec, policy, order, unknown_as="UNKNOWN", overrides=None):
    spec = overrides(copy.deepcopy(spec)) if overrides else spec
    pools = {p["key"]: p for p in spec["pools"]}; mode = spec.get("floor_mode", "PROTECTED")
    bal = {k: _fr(p.get("opening", "0"), k) for k, p in pools.items()}
    tr = {k: {"opening": bal[k], "receipts": Fr(0), "transfers_in": Fr(0), "draws": Fr(0), "transfers_out": Fr(0)} for k in pools}
    rank = {"receipt": 0, "transfer": 1, "payment": 2} if order == "RECEIPTS_FIRST" else {"payment": 0, "receipt": 1, "transfer": 2}
    evs = sorted(enumerate(spec.get("events") or []), key=lambda t: (t[1]["date"], rank[t[1]["kind"]], t[0]))
    moves, pays, transfers, breaches = [], {}, [], []
    for _n, e in evs:
        amt = _fr(e["amount"], e["id"])
        if e["kind"] == "receipt":
            bal[e["pool"]] += amt; tr[e["pool"]]["receipts"] += amt
            moves.append({"event": e["id"], "date": e["date"], "kind": "receipt", "pool": e["pool"], "delta": amt})
        elif e["kind"] == "transfer":
            c = _transfer_check(spec, pools, e, bal, unknown_as)
            if c["moved"]:
                bal[e["from"]] -= c["moved"]; bal[e["to"]] += c["moved"]; tr[e["from"]]["transfers_out"] += c["moved"]; tr[e["to"]]["transfers_in"] += c["moved"]
                moves += [{"event": e["id"], "date": e["date"], "kind": "transfer_out", "pool": e["from"], "delta": -c["moved"]},
                          {"event": e["id"], "date": e["date"], "kind": "transfer_in", "pool": e["to"], "delta": c["moved"]}]
            transfers.append(dict(c, id=e["id"], date=e["date"], **{"from": e["from"], "to": e["to"]}))
        else:
            elig, held = [], []
            for p in pools.values():
                why = eligibility(spec, p, e, e["date"])
                (elig if why is None else held).append((p, why))
            left = amt; draws = []
            for p, _w in [(p, None) for p in _rank(spec, policy, [p for p, _ in elig])]:
                floor = _fr(p.get("floor", "0"), "floor")
                room = max(bal[p["key"]] - (floor if mode == "PROTECTED" else 0), Fr(0))
                take = min(left, room)
                if take > 0:
                    before = bal[p["key"]]; bal[p["key"]] -= take; left -= take; tr[p["key"]]["draws"] += take
                    draws.append({"pool": p["key"], "amount": take})
                    moves.append({"event": e["id"], "date": e["date"], "kind": "payment", "pool": p["key"], "delta": -take})
                    if mode == "REPORT_ONLY" and bal[p["key"]] < floor <= before:
                        breaches.append({"pool": p["key"], "date": e["date"], "event": e["id"], "floor": floor, "balance_after": bal[p["key"]]})
                if left == 0:
                    break
            pays[e["id"]] = {"id": e["id"], "date": e["date"], "use": e["use"], "entity": e["entity"], "required": amt, "paid": amt - left, "unmet": left,
                             "eligible": [p["key"] for p in _rank(spec, policy, [p for p, _ in elig])], "draws": draws,
                             "held_not_eligible": [{"pool": p["key"], "balance": bal[p["key"]], "reason": w} for p, w in held if bal[p["key"]] > 0]}
    for k, t in tr.items():                                                    # every pool reconciles; every movement counted once
        t["closing"] = bal[k]
        if t["opening"] + t["receipts"] + t["transfers_in"] - t["draws"] - t["transfers_out"] != t["closing"] or t["closing"] < 0:
            raise DeltaRefusal("ALLOC_INVARIANT", f"pool {k} does not reconcile; nothing was reported")
        if sum((m["delta"] for m in moves if m["pool"] == k), Fr(0)) != t["closing"] - t["opening"]:
            raise DeltaRefusal("ALLOC_INVARIANT", f"pool {k}: a movement is counted twice or missing; nothing was reported")
    return {"policy": policy, "order": order, "authorization_unknown_read_as": unknown_as, "pools": tr, "payments": pays, "transfers": transfers, "movements": moves, "reserve_breaches": breaches}


def _scenarios(spec):
    al = spec.get("allocation"); pols = [al["policy"]] if al else ["NARROWEST_FIRST", "WIDEST_FIRST"]
    ords = [spec["same_day"]] if spec.get("same_day") else list(ORDERS)
    auth = ["UNKNOWN", "TRUE"] if any(e.get("kind") == "transfer" and e.get("authorized") == "UNKNOWN" for e in spec.get("events") or []) else ["UNKNOWN"]
    return [(p, o, a) for p in pols for o in ords for a in auth]


def run(spec: dict) -> dict:
    validate(spec)
    sc = [_simulate(spec, p, o, a) for p, o, a in _scenarios(spec)]
    states = {}
    for pid in sc[0]["payments"]:
        rows = [s["payments"][pid] for s in sc]
        if all(r["unmet"] == 0 for r in rows):
            st = "PAID"
        elif all(r["unmet"] > 0 for r in rows):
            st = "SHORT_WHEN_DUE"
        else:
            dims = []
            for dim, key in (("ALLOCATION_DEPENDENT", "policy"), ("ORDER_DEPENDENT", "order"), ("AUTHORIZATION_DEPENDENT", "authorization_unknown_read_as")):
                vals = {}
                for s in sc:
                    other = tuple(s[k] for k in ("policy", "order", "authorization_unknown_read_as") if k != key)
                    vals.setdefault(other, set()).add(s["payments"][pid]["unmet"] == 0)
                if any(len(v) > 1 for v in vals.values()):
                    dims.append(dim)
            st = dims[0] if len(dims) == 1 else "DEPENDS_ON_" + "_AND_".join(d.split("_DEPENDENT")[0] for d in dims) if dims else "DEPENDS"
        states[pid] = st
    first = next((pid for pid, st in sorted(states.items(), key=lambda kv: (sc[0]["payments"][kv[0]]["date"], kv[0])) if st != "PAID"), None)
    al = spec.get("allocation")
    return {"schema": RESULT, "allocation": ({k: al.get(k) for k in ("policy", "basis", "ref", "order")} if al else {"policy": "NOT_STATED", "tested": ["NARROWEST_FIRST", "WIDEST_FIRST"]}),
            "same_day": spec.get("same_day") or "NOT_STATED", "floor_mode": spec.get("floor_mode", "PROTECTED"), "payment_states": states, "first_not_paid": first,
            "scenarios": [_public(s) for s in sc], "statement": "a reading of the stated inputs and the stated allocation only; not a legal priority, not a forecast"}


def _public(s):
    f = lambda d: {k: (fs(v) if isinstance(v, Fr) else v) for k, v in d.items()}  # noqa: E731
    return {"policy": s["policy"], "order": s["order"], "authorization_unknown_read_as": s["authorization_unknown_read_as"],
            "pools": {k: f(v) for k, v in s["pools"].items()},
            "payments": {k: dict(f(v), draws=[f(x) for x in v["draws"]], held_not_eligible=[f(x) for x in v["held_not_eligible"]]) for k, v in s["payments"].items()},
            "transfers": [f(t) for t in s["transfers"]], "movements": [f(m) for m in s["movements"]], "reserve_breaches": [f(b) for b in s["reserve_breaches"]]}


def all_paid(spec, policy, order, unknown_as="UNKNOWN", overrides=None) -> bool:
    return all(p["unmet"] == 0 for p in _simulate(spec, policy, order, unknown_as, overrides)["payments"].values())


def break_even_transfer(spec: dict, transfer_id: str, *, policy: str, order: str, unit: str = "1", limit: str | None = None) -> dict:
    """The smallest transfer amount, in whole multiples of `unit`, at which every payment is paid under the stated policy and order, found by
    testing every multiple from 0 up to `limit` (or the source opening plus its receipts) — at most MAX_SEARCH evaluations; no monotonicity is
    assumed: every amount that works is reported as a range list, and the answer is the smallest tested one. Forward-verified."""
    validate(spec); u = _fr(unit, "unit")
    e = next((x for x in spec["events"] if x["id"] == transfer_id and x["kind"] == "transfer"), None)
    if e is None or u <= 0:
        raise DeltaRefusal("ALLOC_INPUT", f"{transfer_id}: not a transfer of this request (or the unit is not positive)")
    src = e["from"]
    cap = _fr(limit, "limit") if limit is not None else _fr(next(p for p in spec["pools"] if p["key"] == src).get("opening", "0"), "opening") + sum((_fr(x["amount"], x["id"]) for x in spec["events"] if x["kind"] == "receipt" and x["pool"] == src), Fr(0))
    n = int(cap / u)
    if n + 1 > MAX_SEARCH:
        raise DeltaRefusal("ALLOC_LIMIT", f"{n + 1} amounts exceed the search limit of {MAX_SEARCH}; state a larger unit or a lower limit; nothing was searched")
    ok = []
    for k in range(n + 1):
        amt = u * k
        if all_paid(spec, policy, order, "TRUE", lambda s, a=amt: _set(s, transfer_id, amount=fs(a))):
            ok.append(amt)
    runs = _runs(ok, u)
    cur = _fr(e["amount"], transfer_id)
    return {"transfer": transfer_id, "policy": policy, "order": order, "unit": fs(u), "searched": n + 1, "limit": fs(cap), "current": fs(cur),
            "smallest_working": fs(ok[0]) if ok else None, "working_ranges": [[fs(a), fs(b)] for a, b in runs], "contiguous": len(runs) <= 1,
            "verified_below": None if not ok or ok[0] == 0 else not all_paid(spec, policy, order, "TRUE", lambda s: _set(s, transfer_id, amount=fs(ok[0] - u))),
            "statement": "tested multiples of the unit only, up to the limit; the authorization of this transfer is read as given"}


def last_useful_date(spec: dict, transfer_id: str, *, policy: str, order: str) -> dict:
    """The latest date at which the transfer (its stated amount) still lets every payment be paid, testing every calendar day from the earliest
    event to the last payment date (at most MAX_SEARCH days). Every working date is reported as ranges (no monotonicity assumed)."""
    validate(spec)
    e = next((x for x in spec["events"] if x["id"] == transfer_id and x["kind"] == "transfer"), None)
    if e is None:
        raise DeltaRefusal("ALLOC_INPUT", f"{transfer_id}: not a transfer of this request")
    days = sorted(_date(x["date"], x["id"]) for x in spec["events"])
    lastpay = max((_date(x["date"], x["id"]) for x in spec["events"] if x["kind"] == "payment"), default=days[-1])
    n = (lastpay - days[0]).days + 1
    if n > MAX_SEARCH:
        raise DeltaRefusal("ALLOC_LIMIT", f"{n} days exceed the search limit of {MAX_SEARCH}; nothing was searched")
    ok = [days[0] + timedelta(k) for k in range(n) if all_paid(spec, policy, order, "TRUE", lambda s, k=k: _set(s, transfer_id, date=(days[0] + timedelta(k)).isoformat()))]
    runs = []
    for d_ in ok:
        if runs and (d_ - runs[-1][1]).days == 1:
            runs[-1][1] = d_
        else:
            runs.append([d_, d_])
    return {"transfer": transfer_id, "policy": policy, "order": order, "stated_date": e["date"], "searched_days": n, "first_day": days[0].isoformat(), "last_payment_day": lastpay.isoformat(),
            "last_useful": ok[-1].isoformat() if ok else None, "working_ranges": [[a.isoformat(), b.isoformat()] for a, b in runs], "contiguous": len(runs) <= 1,
            "verified_day_after": None if not ok or ok[-1] >= lastpay else not all_paid(spec, policy, order, "TRUE", lambda s: _set(s, transfer_id, date=(ok[-1] + timedelta(1)).isoformat())),
            "statement": "every day in the window was tested with the transfer's stated amount; a transfer after the last payment changes nothing listed"}


def _set(s, eid, **kw):
    for x in s["events"]:
        if x["id"] == eid:
            x.update(kw)
    return s


def _runs(vals, u):
    out = []
    for v in vals:
        if out and v - out[-1][1] == u:
            out[-1][1] = v
        else:
            out.append([v, v])
    return out


def from_plan(plan: dict) -> dict:
    """A funding plan (pools, dated receipts, dated obligations and TRANSFER actions only) as an allocation request, so its eligible cash can be
    traced pool by pool under a stated allocation. Plans with financing actions, facilities or instruments are outside this trace
    (ALLOC_SCOPE). A pool whose uses are ANY is UNRESTRICTED; one with listed uses is RESTRICTED; a transfer action with a RELEASE rule
    becomes a stated release of the moved cash: the destination pool takes the new uses. Read only."""
    from v9.delta import fplan as FP
    if plan.get("facilities") or plan.get("instruments") or any(a.get("kind") != "TRANSFER" for a in plan.get("actions") or []):
        raise DeltaRefusal("ALLOC_SCOPE", "this trace covers plans with pools, dated receipts, dated obligations and transfers only; financing actions are traced by the plan itself")
    ent0 = plan.get("entity"); ccy = FP.money_unit(plan["money_unit"])[0]; pools = {}; events = []

    def pool(entity, uses, label):
        key = f"{entity}|{'ANY' if uses == 'ANY' else ','.join(sorted(uses))}"
        if key not in pools:
            pools[key] = {"key": key, "label": label, "kind": "UNRESTRICTED" if uses == "ANY" else "RESTRICTED", "entity": entity, "currency": ccy, "uses": uses, "opening": "0"}
        return key
    for p in (plan.get("opening") or {}).get("pools") or []:
        k = pool(p.get("entity", ent0), FP._uses(p), p.get("label") or p["key"]); pools[k]["opening"] = fs(_fr(pools[k]["opening"], k) + _fr(p["amount"], k))
    for r in plan.get("receipts") or []:
        if not r.get("date"):
            raise DeltaRefusal("ALLOC_UNDATED", f"{r['id']}: an undated receipt cannot be allocated")
        events.append({"id": r["id"], "kind": "receipt", "date": r["date"], "amount": str(r["amount"]), "pool": pool(r.get("entity", ent0), FP._uses(r), r.get("label") or r["id"])})
    for a in plan.get("actions") or []:
        src = pool(a.get("entity", ent0), sorted(a.get("from_uses") or []) or "ANY", a.get("from_pool") or a["id"])
        rr = a.get("restriction_rule") or {}
        dst = pool(a.get("entity", ent0), sorted(rr.get("new_uses") or a.get("to_uses") or []) or "ANY", a.get("to_pool") or a["id"])
        pools[src].setdefault("release_to", []).append(dst)                  # the plan states this release path; only the moved amount takes the new uses
        events.append({"id": a["id"], "kind": "transfer", "date": a["date"], "amount": str(a["amount"]), "from": src, "to": dst, "authorized": "TRUE", "basis": rr.get("basis") or "ASSUMPTION"})
    for o in plan.get("obligations") or []:
        if not o.get("date"):
            raise DeltaRefusal("ALLOC_UNDATED", f"{o['id']}: an undated obligation cannot be allocated")
        events.append({"id": o["id"], "kind": "payment", "date": o["date"], "amount": str(o["amount"]), "use": o.get("use") or "debt", "entity": o.get("entity", ent0)})
    return {"schema": SCHEMA, "currency": ccy, "unit": plan["money_unit"], "pools": list(pools.values()), "events": events}


# ---------------------------------------------------------------- EN / FR rendering
T = {"en": {"h": "Stated allocation of eligible cash (pool by pool)", "basis": {"SOURCE": "stated by a source", "ASSUMPTION": "an assumption (hypothetical)"},
            "pol": {"NARROWEST_FIRST": "most restricted cash first", "WIDEST_FIRST": "least restricted cash first", "STATED_ORDER": "a stated ranking of the pools", "NOT_STATED": "not stated: both rules tested"},
            "st": {"PAID": "paid in full when due", "SHORT_WHEN_DUE": "short when due in every tested case", "ALLOCATION_DEPENDENT": "depends on which eligible cash pays first",
                   "ORDER_DEPENDENT": "depends on the same-day order", "AUTHORIZATION_DEPENDENT": "depends on whether the transfer is authorized", "DEPENDS": "depends on more than one unstated input"},
            "lead": "Allocation: {pol} ({basis}). This reading is not saved and does not change the plan's own answer, which tests both rules.",
            "cols": ("Pool", "Kind", "Opening", "Receipts", "Transfers in", "Paid out", "Transfers out", "Closing"),
            "pay": "{id} on {date}: required {req}; paid {paid}; unmet {unmet}; {st}.", "xfer": "Transfer {id} on {date}: requested {req}; permitted {perm}; available {av}; moved {mv}; short {sh}{why}.",
            "breach": "Minimum balance breached (not a missed payment): {pool} on {date}, balance {bal} below {floor}.",
            "kind": {"UNRESTRICTED": "unrestricted", "RESTRICTED": "restricted", "COMMITTED": "committed", "UNKNOWN": "eligibility unknown", "CONTINGENT": "contingent"},
            "why": {"NOT_AUTHORIZED": "not authorized", "AUTHORIZATION_UNKNOWN": "authorization unknown", "CURRENCY": "another currency", "NO_RELEASE_TO_DESTINATION": "no stated release to the destination",
                    "ENTITY_BOUNDARY": "another entity without authorization", "SOURCE_ELIGIBILITY_UNKNOWN": "source eligibility unknown", "SOURCE_EMPTY": "the source is empty",
                    "BELOW_FLOOR": "the source is at its minimum balance", "PARTIAL_SOURCE_BALANCE": "the source holds less than requested"},
            "scen": "Scenario shown: {pol}, {order}.", "order": {"RECEIPTS_FIRST": "receipts first on a shared day", "PAYMENTS_FIRST": "payments first on a shared day"}},
     "fr": {"h": "Affectation indiquée de la trésorerie admissible (réserve par réserve)", "basis": {"SOURCE": "indiquée par une source", "ASSUMPTION": "une hypothèse"},
            "pol": {"NARROWEST_FIRST": "trésorerie la plus restreinte d’abord", "WIDEST_FIRST": "trésorerie la moins restreinte d’abord", "STATED_ORDER": "un classement indiqué des réserves", "NOT_STATED": "non indiquée : les deux règles sont testées"},
            "st": {"PAID": "payé en entier à l’échéance", "SHORT_WHEN_DUE": "manque à l’échéance dans chaque cas testé", "ALLOCATION_DEPENDENT": "dépend de la trésorerie admissible utilisée en premier",
                   "ORDER_DEPENDENT": "dépend de l’ordre le même jour", "AUTHORIZATION_DEPENDENT": "dépend de l’autorisation du virement", "DEPENDS": "dépend de plus d’une donnée non indiquée"},
            "lead": "Affectation : {pol} ({basis}). Cette lecture n’est pas enregistrée et ne change pas la réponse du plan, qui teste les deux règles.",
            "cols": ("Réserve", "Type", "Ouverture", "Encaissements", "Virements reçus", "Payé", "Virements émis", "Clôture"),
            "pay": "{id} le {date} : exigé {req} ; payé {paid} ; impayé {unmet} ; {st}.", "xfer": "Virement {id} le {date} : demandé {req} ; permis {perm} ; disponible {av} ; viré {mv} ; manque {sh}{why}.",
            "breach": "Solde minimal franchi (ce n’est pas un paiement manqué) : {pool} le {date}, solde {bal} sous {floor}.",
            "kind": {"UNRESTRICTED": "non restreinte", "RESTRICTED": "restreinte", "COMMITTED": "engagée", "UNKNOWN": "admissibilité inconnue", "CONTINGENT": "conditionnelle"},
            "why": {"NOT_AUTHORIZED": "non autorisé", "AUTHORIZATION_UNKNOWN": "autorisation inconnue", "CURRENCY": "autre devise", "NO_RELEASE_TO_DESTINATION": "aucune libération indiquée vers la destination",
                    "ENTITY_BOUNDARY": "autre entité sans autorisation", "SOURCE_ELIGIBILITY_UNKNOWN": "admissibilité de la source inconnue", "SOURCE_EMPTY": "la source est vide",
                    "BELOW_FLOOR": "la source est à son solde minimal", "PARTIAL_SOURCE_BALANCE": "la source détient moins que le montant demandé"},
            "scen": "Scénario affiché : {pol}, {order}.", "order": {"RECEIPTS_FIRST": "encaissements d’abord le même jour", "PAYMENTS_FIRST": "paiements d’abord le même jour"}}}


def html(res: dict, spec: dict, lang: str, *, esc, num, scenario: int = 0) -> str:
    L = T["fr" if lang == "fr" else "en"]; al = res["allocation"]; s = res["scenarios"][scenario]; kinds = {p["key"]: p["kind"] for p in spec["pools"]}
    labels = {p["key"]: p.get("label") or p["key"] for p in spec["pools"]}
    lead = L["lead"].format(pol=L["pol"][al["policy"]], basis=L["basis"].get(al.get("basis"), "—"))
    rows = "".join(f'<tr data-pool="{esc(k)}"><th scope="row">{esc(labels[k])}</th><td>{esc(L["kind"][kinds[k]])}</td>' + "".join(f'<td class=num>{esc(num(v[f], lang))}</td>' for f in ("opening", "receipts", "transfers_in", "draws", "transfers_out", "closing")) + "</tr>"
                   for k, v in s["pools"].items())
    head = "".join(f'<th scope="col">{esc(c)}</th>' for c in L["cols"])
    pays = "".join(f'<li data-payment="{esc(k)}" data-payment-state="{esc(res["payment_states"][k])}">' + esc(L["pay"].format(id=k, date=v["date"], req=num(v["required"], lang), paid=num(v["paid"], lang), unmet=num(v["unmet"], lang), st=L["st"].get(res["payment_states"][k], res["payment_states"][k]))) + "</li>" for k, v in s["payments"].items())
    xf = "".join(f'<li data-transfer="{esc(t["id"])}" data-transfer-moved="{esc(t["moved"])}">' + esc(L["xfer"].format(id=t["id"], date=t["date"], req=num(t["requested"], lang), perm=num(t["permitted"], lang), av=num(t["available"], lang), mv=num(t["moved"], lang), sh=num(t["short"], lang),
                                                                                                                     why=(" (" + ", ".join(L["why"].get(r, r) for r in t["reasons"]) + ")") if t["reasons"] else "")) + "</li>" for t in s["transfers"])
    br = "".join(f'<li data-reserve-breach="{esc(b["pool"])}">' + esc(L["breach"].format(pool=labels[b["pool"]], date=b["date"], bal=num(b["balance_after"], lang), floor=num(b["floor"], lang))) + "</li>" for b in s["reserve_breaches"])
    return (f'<section data-allocation="{esc(al["policy"])}" data-allocation-basis="{esc(al.get("basis") or "")}"><h3>{esc(L["h"])}</h3><p>{esc(lead)}</p><p class="mut">{esc(L["scen"].format(pol=L["pol"][s["policy"]], order=L["order"][s["order"]]))}</p>'
            f'<div class="tw" role="region" aria-label="{esc(L["h"])}" tabindex="0"><table><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div><ul class=c>{pays}{xf}{br}</ul></section>')


# ---------------------------------------------------------------- the funding plan under a stated allocation (read time; owner choice ALLOCATION)
def plan_reading(plan: dict, res: dict, policy: str, basis: str, ref: str | None = None) -> dict:
    """R0343-XD-ALLOC-02: the plan engine tests both allocation rules, so a plan whose result depends on which eligible cash pays first is never
    COVERED. This reading keeps the engine result and its digest and reads its OWN scenarios restricted to one stated rule (NARROWEST_FIRST or
    WIDEST_FIRST) with its basis: PAID in every remaining scenario, SHORT_WHEN_DUE in every one, otherwise still ORDER_DEPENDENT (the same-day
    order or another dimension remains). Nothing is saved; a saved plan carrying the statement would need a new semantic version (owner)."""
    if policy not in ("NARROWEST_FIRST", "WIDEST_FIRST") or basis not in BASES or (basis == "SOURCE" and not ref):
        raise DeltaRefusal("ALLOC_INPUT", "state the allocation (NARROWEST_FIRST or WIDEST_FIRST) and its basis (SOURCE with a reference, or ASSUMPTION)")
    scen = [s for s in res.get("scenarios") or [] if s.get("allocation") == policy]
    if not scen:
        raise DeltaRefusal("ALLOC_INPUT", "this plan's result has no scenario under that allocation")
    per = {}
    for s in scen:
        for o in s["outcomes"]["obligations"]:
            per.setdefault(o["id"], []).append(o)
    states, changed = {}, {}
    for oid, xs in per.items():
        sts = {x["state"] for x in xs}
        st = next(iter(sts)) if len(sts) == 1 else "ORDER_DEPENDENT"
        if st == "PAID" and oid in (res.get("order_dependent_beyond_named") or []):
            st = "ORDER_DEPENDENT"                                              # another edge-consistent order changes it: not decided by the allocation
        states[oid] = st
        if res["obligation_states"].get(oid) != st:
            changed[oid] = {"plan": res["obligation_states"].get(oid), "stated": st}
    all_paid = bool(states) and all(v == "PAID" for v in states.values())
    blockers = [r for r in (res.get("claim") or {}).get("reasons") or [] if r not in ("NOT_ALL_PAID", "SCENARIO_DEPENDENT", "ORDER_DEPENDENT", "ALLOCATION_DEPENDENT")]
    return {"schema": "yuclaw.fplan-stated-allocation/1#reading", "derived": True, "saved": False, "policy": policy, "basis": basis, "ref": ref,
            "scenarios": [s["name"] for s in scen], "states": states, "changed": changed, "all_paid": all_paid, "other_claim_reasons": blockers,
            "plan_result_digest": res.get("result_digest")}


PT = {"en": {"h": "Which eligible cash pays first (your statement, not saved)", "choose": "Allocation rule", "basis": "Basis", "ref": "Source reference (if stated by a source)", "go": "Show the plan under this rule",
             "pol": T["en"]["pol"], "bas": T["en"]["basis"], "none": "The plan's own answer tests both rules; choose one to see the plan under that rule only.",
             "lead": "Under {pol} ({basis}): ", "paid": "every listed obligation is paid when due in each remaining tested scenario.", "notpaid": "not every listed obligation is paid when due.",
             "chg": "{id}: the plan reads {a}; under this rule {b}.", "keep": "The saved plan, its answer and its fingerprint are unchanged; this statement is not saved. The rule decides the result only if it is how the cash is actually applied.",
             "other": "Other conditions still withhold a coverage statement: {r}.", "st": {"PAID": "paid", "SHORT_WHEN_DUE": "short when due", "ORDER_DEPENDENT": "not decided (order or allocation)",
             "DAY_SHORTFALL_PRIORITY_UNKNOWN": "day short, priority unknown", "NOT_DETERMINED_ELIGIBILITY_UNKNOWN": "eligibility unknown"}},
      "fr": {"h": "Quelle trésorerie admissible paie en premier (votre indication, non enregistrée)", "choose": "Règle d’affectation", "basis": "Base", "ref": "Référence de la source (si indiquée par une source)", "go": "Afficher le plan selon cette règle",
             "pol": T["fr"]["pol"], "bas": T["fr"]["basis"], "none": "La réponse du plan teste les deux règles ; choisissez-en une pour voir le plan selon cette seule règle.",
             "lead": "Selon {pol} ({basis}) : ", "paid": "chaque obligation listée est payée à l’échéance dans chaque scénario testé restant.", "notpaid": "les obligations listées ne sont pas toutes payées à l’échéance.",
             "chg": "{id} : le plan indique {a} ; selon cette règle, {b}.", "keep": "Le plan enregistré, sa réponse et son empreinte sont inchangés ; cette indication n’est pas enregistrée. La règle ne décide le résultat que si c’est ainsi que la trésorerie est réellement utilisée.",
             "other": "D’autres conditions empêchent encore un énoncé de couverture : {r}.", "st": {"PAID": "payé", "SHORT_WHEN_DUE": "manque à l’échéance", "ORDER_DEPENDENT": "non tranché (ordre ou affectation)",
             "DAY_SHORTFALL_PRIORITY_UNKNOWN": "journée en manque, priorité inconnue", "NOT_DETERMINED_ELIGIBILITY_UNKNOWN": "admissibilité inconnue"}}}


def plan_control_html(lang, plan, res, q, *, esc, num, href, hidden) -> str:
    """The explicit per-view control on a saved plan page (GET; nothing saved). With alc/alb in the query: the reading and, when the plan is in
    the scope of from_plan(), the pool-by-pool trace."""
    L = PT["fr" if lang == "fr" else "en"]
    if len(res.get("allocations_tested") or []) < 2:
        return ""
    g = lambda k: ((q.get(k) or [""])[0] if isinstance(q.get(k), list) else (q.get(k) or "")).strip()  # noqa: E731
    pol, bas, ref = g("alc"), g("alb"), g("alr")
    form = (f'<form method="get" action="{esc(href)}">{hidden}<label>{esc(L["choose"])}<select name="alc">' + "".join(f'<option value="{k}"{" selected" if k == pol else ""}>{esc(L["pol"][k])}</option>' for k in ("NARROWEST_FIRST", "WIDEST_FIRST"))
            + f'</select></label><label>{esc(L["basis"])}<select name="alb">' + "".join(f'<option value="{k}"{" selected" if k == bas else ""}>{esc(L["bas"][k])}</option>' for k in ("ASSUMPTION", "SOURCE"))
            + f'</select></label><label>{esc(L["ref"])}<input name="alr" value="{esc(ref)}"></label><button>{esc(L["go"])}</button></form>')
    body = f'<p class="mut">{esc(L["none"])}</p>'
    if pol:
        rd = plan_reading(plan, res, pol, bas, ref or None)
        body = (f'<p data-stated-allocation="{esc(pol)}" data-stated-all-paid="{"1" if rd["all_paid"] else "0"}"><strong>{esc(L["lead"].format(pol=L["pol"][pol], basis=L["bas"][bas]))}</strong>{esc(L["paid"] if rd["all_paid"] else L["notpaid"])}</p><ul class=c>'
                + "".join(f'<li data-stated-change="{esc(k)}">{esc(L["chg"].format(id=k, a=L["st"].get(v["plan"], v["plan"]), b=L["st"].get(v["stated"], v["stated"])))}</li>' for k, v in rd["changed"].items()) + "</ul>"
                + (f'<p class="una">{esc(L["other"].format(r=", ".join(rd["other_claim_reasons"])))}</p>' if rd["other_claim_reasons"] else "") + f'<p class="mut">{esc(L["keep"])}</p>')
        try:
            sp = from_plan(plan); sp["allocation"] = {"policy": pol, "basis": bas, **({"ref": ref} if ref else {})}
            body += html(run(sp), sp, lang, esc=esc, num=num)
        except DeltaRefusal:
            pass                                                                # outside the pool trace's scope: the reading above stands alone
    return f'<section data-allocation-control="1"><h3>{esc(L["h"])}</h3>{form}{body}</section>'


from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(T, PT)                                                         # French typography (no-break space before : ; ! ?)
