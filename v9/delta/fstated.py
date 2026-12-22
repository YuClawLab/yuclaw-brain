"""R03-49 wf (order s3B ALLOCATION, SAMEDAY-PER-SCENARIO; s3A FX): the customer's STATED reading rules saved on a funding plan revision.

A funding plan under yuclaw.fplan-semantics/4.1 (fplan.SEMANTICS_V4S) is a semantics/4 plan (exact calculation contract) that may carry:

  allocation       yuclaw.fplan-allocation/1: which eligible cash pays first, stated by the customer with its basis (SOURCE with a
                   reference, or ASSUMPTION). One or more rules; each rule covers the payments of its purpose (named uses, or every use)
                   due in its date window, and states NARROWEST_FIRST (most restricted eligible cash first), WIDEST_FIRST, or STATED_ORDER (a
                   ranking of the plan's pools; a pool left out of the ranking is not used for the payments the rule covers).
  sameday_reading  yuclaw.fplan-sameday-reading/1 (see sameday_choice below).
  fx               yuclaw.fplan-fx/1 (see fxcarry.py).

Rules of the allocation (never relaxed):
  * a rule only ORDERS or EXCLUDES pools the plan already makes eligible for a payment; a ranked pool that is not eligible for a payment
    (another use, another entity, eligibility unknown, released later) is never drawn: missing eligibility never becomes available money;
  * a payment no rule covers keeps today's behaviour: when it may draw on more than one pool, both NARROWEST_FIRST and WIDEST_FIRST are
    tested (the plan's own answer); when every such payment is covered, the plan is run under the one stated allocation ("STATED");
  * transfers move cash once (cashtrace LEDGER_INVARIANT); every draw is one movement; the trace below re-adds them and refuses on any
    difference (ALLOC_INVARIANT).
Plans under /1-/4 are unchanged and read exactly as before; a stated field on them is refused (FPLAN_SEMANTICS). Older builds refuse
/4.1 (UNSUPPORTED_VERSION) instead of reading it without the rule. The owner choice ALLOCATION (product default) stays open: this is an
explicit, per-plan customer statement, never applied to a plan that does not carry it."""
from __future__ import annotations

import copy
import itertools
from datetime import date
from decimal import Decimal as D

from v9.delta.contracts import DeltaRefusal

ALLOC_SCHEMA = "yuclaw.fplan-allocation/1"
POLICIES = ("NARROWEST_FIRST", "WIDEST_FIRST", "STATED_ORDER")
BASES = ("ASSUMPTION", "SOURCE")
MAX_RULES = 8
NONE_LISTED = "__no_pool_listed__"                    # a ranking with no eligible pool: the covered payment draws on nothing (never a silent fallback)
MAX_SWEEP = 24                                        # global pool rankings tested by sweep() (4 pools: every ranking)
SAMEDAY_SCHEMA = "yuclaw.fplan-sameday-reading/1"
SAMEDAY_RULES = ("PER_SCENARIO",)


def _date(v, what):
    try:
        if not isinstance(v, str) or len(v) != 10:
            raise ValueError
        return date.fromisoformat(v)
    except ValueError:
        raise DeltaRefusal("FPLAN_INPUT", f"{what}: {v!r} is not a date in YYYY-MM-DD form") from None


def _text(v, what, n=200):
    if not isinstance(v, str) or not v.strip() or len(v) > n:
        raise DeltaRefusal("FPLAN_INPUT", f"{what}: a short text is required")
    return v


def validate_allocation(a) -> None:
    if not isinstance(a, dict) or a.get("schema") != ALLOC_SCHEMA:
        raise DeltaRefusal("FPLAN_INPUT", f"allocation: the stated allocation is written as {ALLOC_SCHEMA}")
    if set(a) - {"schema", "basis", "ref", "rules"}:
        raise DeltaRefusal("FPLAN_INPUT", f"allocation: unknown fields {sorted(set(a) - {'schema', 'basis', 'ref', 'rules'})}")
    if a.get("basis") not in BASES:
        raise DeltaRefusal("FPLAN_INPUT", "allocation: the basis is SOURCE (with a reference) or ASSUMPTION")
    if a["basis"] == "SOURCE":
        _text(a.get("ref"), "allocation reference")
    elif a.get("ref") is not None:
        _text(a["ref"], "allocation reference")
    rules = a.get("rules")
    if not isinstance(rules, list) or not 1 <= len(rules) <= MAX_RULES:
        raise DeltaRefusal("FPLAN_INPUT", f"allocation: between 1 and {MAX_RULES} rules")
    for n, r in enumerate(rules, 1):
        if not isinstance(r, dict) or set(r) - {"policy", "pools", "purpose", "from", "to"}:
            raise DeltaRefusal("FPLAN_INPUT", f"allocation rule {n}: policy, pools, purpose, from and to only")
        if r.get("policy") not in POLICIES:
            raise DeltaRefusal("FPLAN_INPUT", f"allocation rule {n}: the policy is one of {', '.join(POLICIES)}")
        pools = r.get("pools")
        if r["policy"] == "STATED_ORDER":
            if not isinstance(pools, list) or not pools or len(pools) > 24 or len(set(pools)) != len(pools) or not all(isinstance(x, str) and x for x in pools):
                raise DeltaRefusal("FPLAN_INPUT", f"allocation rule {n}: a stated order ranks one or more distinct pools")
        elif pools not in (None, []):
            raise DeltaRefusal("FPLAN_INPUT", f"allocation rule {n}: only a stated order ranks pools")
        pu = r.get("purpose", "ANY")
        if pu != "ANY" and (not isinstance(pu, list) or not pu or len(pu) > 16 or len(set(pu)) != len(pu) or not all(isinstance(x, str) and x.strip() for x in pu)):
            raise DeltaRefusal("FPLAN_INPUT", f"allocation rule {n}: the purpose is ANY or a list of named uses")
        lo = _date(r["from"], f"allocation rule {n} from") if r.get("from") is not None else None
        hi = _date(r["to"], f"allocation rule {n} to") if r.get("to") is not None else None
        if lo and hi and lo > hi:
            raise DeltaRefusal("FPLAN_INPUT", f"allocation rule {n}: the window starts after it ends")


def validate_sameday(x) -> None:
    if not isinstance(x, dict) or x.get("schema") != SAMEDAY_SCHEMA or set(x) - {"schema", "rule"} or x.get("rule") not in SAMEDAY_RULES:
        raise DeltaRefusal("FPLAN_INPUT", f"same-day reading: written as {SAMEDAY_SCHEMA} with rule PER_SCENARIO")


def validate_stated(plan: dict) -> None:
    if plan.get("allocation") is not None:
        validate_allocation(plan["allocation"])
    if plan.get("sameday_reading") is not None:
        validate_sameday(plan["sameday_reading"])
    if plan.get("fx") is not None:
        from v9.delta import fxcarry as FX
        FX.validate_plan_fx(plan)


# ---------------------------------------------------------------- the engine hooks (fplan._scenario / _run)
def _use(e) -> str:
    return e["use"].rsplit("@", 1)[0]


def rule_for(plan: dict, e: dict):
    """(index, rule) of the first rule covering payment event e, or None."""
    for n, r in enumerate((plan.get("allocation") or {}).get("rules") or []):
        pu = r.get("purpose", "ANY")
        if pu != "ANY" and _use(e) not in pu:
            continue
        if r.get("from") and e["date"] < r["from"]:
            continue
        if r.get("to") and e["date"] > r["to"]:
            continue
        return n, r
    return None


def _eligible(lg, e) -> list:
    return [a["key"] for a in lg["accounts"] if e["use"] in a["allowed_uses"]]


def ordered(rule: dict, eligible: list) -> list:
    if rule["policy"] == "NARROWEST_FIRST":
        return list(eligible)
    if rule["policy"] == "WIDEST_FIRST":
        return list(reversed(eligible))
    return [k for k in rule["pools"] if k in eligible] or [NONE_LISTED]


def overlay(plan: dict, lg: dict, pol: dict) -> dict:
    pol = dict(pol)
    for e in lg["events"]:
        if e["kind"] == "payment":
            hit = rule_for(plan, e)
            if hit:
                pol[e["id"]] = ordered(hit[1], _eligible(lg, e))
    return pol


def uncovered_multi(plan: dict, lg: dict) -> list:
    return [e["id"] for e in lg["events"] if e["kind"] == "payment" and len(_eligible(lg, e)) > 1 and rule_for(plan, e) is None]


def result_block(plan: dict, lg: dict, allocs: list) -> dict:
    a = plan["allocation"]; keys = {x["key"] for x in lg["accounts"]}; cov, not_elig = {}, {}
    for e in lg["events"]:
        if e["kind"] != "payment":
            continue
        hit = rule_for(plan, e)
        if hit:
            cov[e["id"]] = hit[0] + 1
            if hit[1]["policy"] == "STATED_ORDER":
                el = _eligible(lg, e); bad = [k for k in hit[1]["pools"] if k in keys and k not in el]
                if bad:
                    not_elig[e["id"]] = bad
    unknown = sorted({k for r in a["rules"] for k in r.get("pools") or [] if k not in keys})
    return {"schema": ALLOC_SCHEMA + "#reading", "basis": a["basis"], "ref": a.get("ref"), "rules": copy.deepcopy(a["rules"]), "covered": cov,
            "uncovered_multi_pool": uncovered_multi(plan, lg), "listed_not_in_plan": unknown, "listed_not_eligible": not_elig, "allocations_tested": list(allocs)}


# ---------------------------------------------------------------- the trace: which cash pays each obligation
def lot_labels(plan: dict) -> dict:
    from v9.delta import fplan as FP
    lots = FP._compile(plan, set(), {})["lots"]; out = {}
    for k, v in lots.items():
        lab = next((x for x in v["labels"] if x), k.rsplit("|", 1)[-1])
        out[k] = {"label": lab, "uses": "ANY" if v["uses"] == "ANY" else list(v["uses"]) if isinstance(v["uses"], list) else v["uses"], "entity": v["entity"]}
    return out


def trace(plan: dict, res: dict) -> list:
    """Per scenario of the plan's own result: the pool draws of every listed obligation, the restricted cash left unused at the end, and
    the first obligation not paid in full with its cause. Draws are re-added and compared with the engine's paid amounts (ALLOC_INVARIANT)."""
    from v9.delta import fplan as FP
    if res.get("state") != "COMPUTED":
        return []
    lg = FP._compile(plan, set(), {})["ledger"]; acc = {a["key"]: a for a in lg["accounts"]}; out = []
    for s in res["scenarios"]:
        oc = s["outcomes"]; rows = {r["id"]: r for r in oc["rows"] if r["kind"] == "payment"}; pays = []; first = None
        for o in oc["obligations"]:
            r = rows.get(o["id"]) or {}
            draws = [{"lot": m["account"], "amount": m["delta"].lstrip("-")} for m in r.get("movements") or [] if m["delta"].startswith("-")]
            if o.get("paid") is not None and sum((D(x["amount"]) for x in draws), D(0)) != D(o["paid"]):
                raise DeltaRefusal("ALLOC_INVARIANT", f"{o['id']}: the pool draws do not add up to the amount paid; nothing was reported")
            pays.append({"id": o["id"], "date": o["date"], "due": o["due"], "paid": o["paid"], "unpaid": o["unpaid"], "state": o["state"], "draws": draws})
            if first is None and o.get("unpaid") not in (None,) and D(o["unpaid"]) > 0:
                bal = r.get("balances_after") or {}; used = r.get("eligible_accounts") or []
                ev = next((e for e in lg["events"] if e["id"] == o["id"]), None)
                plan_elig = _eligible(lg, ev) if ev else []
                held = []
                for k, b in bal.items():
                    if b is None or D(b) <= 0 or k in used:
                        continue
                    if k in plan_elig:
                        why = "EXCLUDED_BY_SAVED_RULE"
                    elif acc[k]["allowed_uses"] == ["__eligibility_unknown__"]:
                        why = "ELIGIBILITY_UNKNOWN"
                    else:
                        why = "NOT_ELIGIBLE_FOR_THIS_USE"
                    held.append({"lot": k, "balance": b, "reason": why})
                first = {"id": o["id"], "date": o["date"], "unpaid": o["unpaid"], "eligible_used": used, "eligible_left": {k: bal.get(k) for k in used},
                         "cause": "ELIGIBLE_CASH_USED_UP" if used else "NO_ELIGIBLE_POOL", "held_not_usable": held}
        end = oc.get("end_by_lot") or {}
        unused = [{"lot": k, "amount": v} for k, v in end.items() if v is not None and D(v) > 0 and acc.get(k) and acc[k]["restriction_basis"] != "IMPLEMENTATION_LIMIT"]
        out.append({"name": s["name"], "order": s["order"], "allocation": s["allocation"], "payments": pays, "unused_restricted": unused, "first_shortfall": first})
    return out


# ---------------------------------------------------------------- one ordering at a time: does the answer change with the ordering?
def _outcome(res: dict) -> str:
    sts = set((res.get("obligation_states") or {}).values())
    if res.get("state") != "COMPUTED":
        return "NOT_COMPUTED"
    if sts and sts == {"PAID"}:
        return "ALL_PAID"
    if "SHORT_WHEN_DUE" in sts:
        return "NOT_ALL_PAID"
    return "UNDECIDED"


def sweep(plan: dict) -> dict:
    """Runs the plan under single global rankings of its pools (every ranking when at most MAX_SWEEP exist; otherwise the two width rules
    and the saved rule only, labelled PARTIAL) with both same-day orders as the plan tests them. A ranking covers every payment (a pool's
    place in the ranking orders only the payments it is eligible for). Classification over the TESTED orderings only:
    FAILS_IN_EVERY_TESTED_ORDERING, PAID_IN_EVERY_TESTED_ORDERING, CHANGES_WITH_ORDERING, or OTHER_INPUT_UNDECIDED."""
    from v9.delta import fplan as FP
    base = copy.deepcopy(plan)
    if FP.sem(base) not in (FP.SEMANTICS_V4, FP.SEMANTICS_V4S):
        return {"state": "NOT_AVAILABLE", "reason": "NOT_EXACT_SEMANTICS"}
    base["semantics"] = FP.SEMANTICS_V4S
    lg = FP._compile(base, set(), {})["ledger"]
    multi = [e for e in lg["events"] if e["kind"] == "payment" and len(_eligible(lg, e)) > 1]
    if not multi:
        return {"state": "NOT_AVAILABLE", "reason": "NO_PAYMENT_WITH_TWO_ELIGIBLE_POOLS"}
    rel = [a["key"] for a in lg["accounts"] if any(a["key"] in _eligible(lg, e) for e in multi)]
    rest = [a["key"] for a in lg["accounts"] if a["key"] not in rel]
    total = 1
    for n in range(2, len(rel) + 1):
        total *= n
    if total <= MAX_SWEEP:
        ranks = [list(p) + rest for p in itertools.permutations(rel)]; scope = "EVERY_RANKING"
    else:
        ranks = [rel + rest, list(reversed(rel)) + rest]; scope = "PARTIAL"
    rows = []
    for rk in ranks:
        p = copy.deepcopy(base); p["allocation"] = {"schema": ALLOC_SCHEMA, "basis": "ASSUMPTION", "rules": [{"policy": "STATED_ORDER", "pools": rk, "purpose": "ANY"}]}
        p.pop("sameday_reading", None)
        r = FP.run(p); tr = trace(p, r)
        firsts = sorted({(t["first_shortfall"]["id"], t["first_shortfall"]["date"], t["first_shortfall"]["unpaid"]) for t in tr if t["first_shortfall"]})
        rows.append({"ranking": [k for k in rk if k in rel], "outcome": _outcome(r), "states": r.get("obligation_states"), "first_shortfalls": [list(x) for x in firsts]})
    outs = {x["outcome"] for x in rows}
    if outs == {"NOT_ALL_PAID"}:
        cls = "FAILS_IN_EVERY_TESTED_ORDERING"
    elif outs == {"ALL_PAID"}:
        cls = "PAID_IN_EVERY_TESTED_ORDERING"
    elif {"ALL_PAID", "NOT_ALL_PAID"} <= outs:
        cls = "CHANGES_WITH_ORDERING"
    else:
        cls = "OTHER_INPUT_UNDECIDED"
    # R03-51 xf (XF-ALLOC-SPLIT-02): rankings are heuristic orderings. Every ranking can fail while a split of one payment between two
    # pools pays everything; an exact check (allocexact) decides whether ANY allocation pays every obligation, separately from the rankings.
    from v9.delta import allocexact as AX
    pu = copy.deepcopy(base); pu.pop("allocation", None); pu.pop("sameday_reading", None)
    ex = AX.check(pu, FP.run(pu))
    exact = {"classification": ex["classification"], "unpaid_at_least": ex.get("unpaid_at_least"), "witness": ex.get("witness"), "reason": ex.get("reason"), "runs": len(ex["runs"])}
    if cls == "FAILS_IN_EVERY_TESTED_ORDERING" and ex["classification"] == AX.PAYABLE:
        cls = "PAYABLE_BY_A_SPLIT_ONLY"
    return {"state": "READ", "scope": scope, "tested": len(rows), "possible_rankings": total, "pools_ranked": rel, "rows": rows, "classification": cls, "exact": exact,
            "statement": "single rankings of the plan's pools for every payment, both same-day orders; other per-payment orders are not tested; 'exact' checks every split"}


# ---------------------------------------------------------------- a new revision carrying the rule (preview -> confirm)
def draft(parent_body: dict, allocation: dict | None, sameday: dict | None, fx: dict | None = None, *, keep_fx: bool = True) -> dict:
    """The parent plan as a semantics/4.1 draft carrying the stated rules (None removes a rule). Only an exact plan (/4 or /4.1) may carry
    them: an older plan is first saved under the exact contract by its own explicit edit (nothing is migrated here)."""
    from v9.delta import fplan as FP
    if FP.sem(parent_body) not in (FP.SEMANTICS_V4, FP.SEMANTICS_V4S):
        raise DeltaRefusal("FPLAN_SEMANTICS", "a saved allocation or reading rule needs a plan under the exact calculation contract; save an exact version of this plan first (Edit, tick exact, Preview, Save); nothing was saved")
    if fx is not None and not keep_fx:                                         # R03-51 xf (XF-FX-CONFLICT-01): refused before any write
        from v9.delta import fxcarry as _FX
        cf = _FX.rate_conflicts(fx.get("rates") or [])
        if cf:
            raise DeltaRefusal("FX_RATE_CONFLICT", "exchange rates: " + "; ".join(f'{c["pair"]} rates dated {c["date"]} disagree ({", ".join(c["rates"])})' for c in cf)
                               + "; state one rate per pair and date; nothing was saved")
    p = copy.deepcopy(parent_body); p["semantics"] = FP.SEMANTICS_V4S
    for k, v in (("allocation", allocation), ("sameday_reading", sameday)) + ((("fx", fx),) if not keep_fx else ()):
        if v is None:
            p.pop(k, None)
        else:
            p[k] = copy.deepcopy(v)
    FP.validate(p)
    return p


# ---------------------------------------------------------------- the same-day reading saved with the plan (SAMEDAY-PER-SCENARIO)
def sameday_choice(plan: dict, res: dict) -> dict | None:
    """With a saved PER_SCENARIO reading: today's labels (the engine's, from its first tested scenario) and the per-scenario labels side by
    side. Where they differ the plan's coverage statement is withheld (the reading rule decides it; the owner's product default is open)."""
    if not plan.get("sameday_reading"):
        return None
    from v9.delta import sameday as SD
    rd = SD.reading(plan, res)
    return {"schema": SAMEDAY_SCHEMA + "#reading", "rule": plan["sameday_reading"]["rule"], "state": rd.get("state"), "today": rd.get("engine_states"),
            "per_scenario": rd.get("states"), "differs": rd.get("changed_states") or {}, "scenario_rows": rd.get("changed_scenario_rows") or []}
