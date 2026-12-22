"""R03-49 wd (order 3D): financing stress over a funding plan. Read only; nothing is saved. Contract yuclaw.financing-stress/1.

1. SIMULTANEOUS REMOVALS. The single-removal check of riskscan (FINANCING_DEPENDENCE) generalised to k stated draws or equity issues failing
   together. The candidates are ordered by (date, id); sets are tried by size, then in that order (itertools.combinations), so every run tries the
   same sets in the same order. C(n, j) is counted before anything runs. At most `max_evals` engine runs: past the bound the search ABSTAINS and
   names, per size, how many sets were not tried (never "no failure"). Every set tried is a fresh run of the unchanged funding-plan engine.
   A set BREAKS the plan when the plan as stated pays every listed obligation and the set leaves one short when due in every scenario, or, when
   the plan already fails, the set leaves ANOTHER obligation short. Reported: the first breaking set (counterexample, replayed: the same result
   fingerprint), the minimal breaking sets (every proper subset was tried and does not break), the smallest tested repair of the first one
   (the fewest of its items put back so that the tried remainder no longer breaks), the controlling item(s) (in every minimal breaking set),
   non-monotone sets (a set that does not break although one of its tried subsets does) and ties.

2. COMBINED SHOCKS. Cash, timing, FX, debt and dilution shocks, each an explicit finite list of stated values, compiled to the bounded scenario
   search (msearch, yuclaw.fplan-search/1, at most 4096 combinations, nothing pruned). FX is a stated ratio applied exactly to a receipt amount
   (no market rate is fetched or assumed); DEBT moves a stated obligation to a stated earlier date (an acceleration date); DILUTION states the
   issue price of an equity issue and recomputes its proceeds as price x the stated shares. Reported: the combinations explored, those not
   valid or not decided, the smallest failing shock sets (fewest variables moved from the plan as stated), the first failure in the listed
   order (replayed), the smallest tested repair of that failure (fewest shocks reverted), the variables whose change alone flips the result
   (controlling assumptions) and non-monotone lines."""
from __future__ import annotations

import copy
import itertools
import math
from fractions import Fraction as Fr

from v9.delta import fplan as FP, msearch as MS
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.financing-stress/1"
RESULT = SCHEMA + "#result"
MAX_K, MAX_EVALS, DEFAULT_EVALS = 4, 2048, 256
SHOCKS = ("CASH", "TIMING", "FX", "DEBT", "DILUTION", "FX_RATE")       # R03-49 wx: FX_RATE = a stated rate of a /4.1 plan (its value), listed values only


def _candidates(plan) -> list:
    return [a["id"] for a in sorted((a for a in plan.get("actions") or [] if a.get("kind") in ("DRAW", "EQUITY")), key=lambda a: (a.get("date") or "", a["id"]))]


def _without(plan, ids) -> dict:
    p = copy.deepcopy(plan); s = set(ids)
    p["actions"] = [a for a in p.get("actions") or [] if a.get("id") not in s]
    if (p.get("ordering") or {}).get("precedence"):                       # an ordering edge naming a removed item goes with it (as riskscan does)
        p["ordering"] = dict(p["ordering"], precedence=[e for e in p["ordering"]["precedence"] if not any(str(x) in s or str(x).split(":")[0] in s for x in e)])
    return p


def _short(res) -> set:
    return {k for k, v in (res.get("obligation_states") or {}).items() if v == "SHORT_WHEN_DUE"}


def _run(p):
    try:
        FP.validate(p); res = FP.run(p)
    except DeltaRefusal as e:
        return {"outcome": "OMITTED", "detail": e.code, "digest": None, "short": set()}
    o, det = MS._outcome(res, p)
    from v9.delta import allocexact as AX, debtterms as DT                    # R03-50 wf (E): the unpaid amount of the first payment not paid; R03-51 xf: confirmed shortfalls only
    return {"outcome": o, "detail": det, "digest": res["result_digest"], "short": _short(res) & set(AX.confirmed_short(p, res)), "unpaid": DT.unpaid_when_due(res, det["obligation"], p) if o == "FAILS" else None}


def _int(v, name, lo, hi, code="FSTRESS_INPUT"):
    if not isinstance(v, int) or isinstance(v, bool) or not lo <= v <= hi:
        raise DeltaRefusal(code, f"{name}: a whole number from {lo} to {hi}")
    return v


def removals(plan: dict, *, k: int = 2, max_evals: int = DEFAULT_EVALS) -> dict:
    if not isinstance(k, int) or isinstance(k, bool) or k < 1:
        raise DeltaRefusal("FSTRESS_INPUT", "k: how many draws or issues fail together (1 or more)")
    if k > MAX_K:
        raise DeltaRefusal("FSTRESS_LIMIT", f"at most {MAX_K} simultaneous failures are tried; nothing was run")
    _int(max_evals, "max_evals", 1, MAX_EVALS, "FSTRESS_LIMIT" if isinstance(max_evals, int) and max_evals > MAX_EVALS else "FSTRESS_INPUT")
    base = _run(plan)
    if base["outcome"] == "OMITTED":
        raise DeltaRefusal("FSTRESS_INPUT", f"the plan as stated is not computed ({base['detail']}); nothing was run")
    from v9.delta import fxsurface as FXS                                     # R03-49 wx: the plan's stated rates, carried; an unusable rate withholds
    fxc = FXS.context(plan)
    if FXS.withheld(fxc):
        return {"schema": RESULT, "derived": True, "saved": False, "check": "SIMULTANEOUS_REMOVALS", "base": {"outcome": base["outcome"], "short": [], "result_digest": base["digest"]},
                "candidates": _candidates(plan), "k": k, "max_evals": max_evals, "evaluations": 0, "sizes": [], "state": "WITHHELD_FX", "stopped": None, "tried": [],
                "first_breaking": None, "counterexample": None, "minimal_breaking": [], "smallest_tested_repair": None, "controlling_items": [], "minimal_ties": False, "non_monotone": [],
                "fx": fxc, "statement": "an item in another currency has no usable rate, so the plan as stated is not computed in full; no removal was tried and nothing is said about them"}
    cands = _candidates(plan); n = len(cands); k_eff = min(k, n)
    sizes = [{"size": j, "sets": math.comb(n, j), "tried": 0, "not_tried": 0} for j in range(1, k + 1)]
    tried, order, evals, stopped = {}, [], 0, None
    for j in range(1, k_eff + 1):
        for combo in itertools.combinations(cands, j):
            if evals >= max_evals:
                stopped = stopped or {"at_size": j, "first_not_tried": list(combo)}
                sizes[j - 1]["not_tried"] += 1; continue
            r = _run(_without(plan, combo)); evals += 1
            newly = sorted(r["short"] - base["short"])
            r["breaks"] = r["outcome"] == "FAILS" and (base["outcome"] == "WORKS" or bool(newly)); r["newly_short"] = newly
            tried[frozenset(combo)] = r; order.append(combo); sizes[j - 1]["tried"] += 1
    for s in sizes:
        if s["size"] > n:
            s.update(sets=0)
    br = [c for c in order if tried[frozenset(c)]["breaks"]]

    def subsets(c):
        return [frozenset(x) for m in range(1, len(c)) for x in itertools.combinations(c, m)]
    minimal = [list(c) for c in br if all(s_ in tried and not tried[s_]["breaks"] for s_ in subsets(c))]
    nonmono = [{"set": list(c), "breaking_subsets": [sorted(s_, key=cands.index) for s_ in subsets(c) if s_ in tried and tried[s_]["breaks"]], "outcome": tried[frozenset(c)]["outcome"]}
               for c in order if not tried[frozenset(c)]["breaks"] and any(s_ in tried and tried[s_]["breaks"] for s_ in subsets(c))]
    first = cex = repair = None
    if br:
        first = list(br[0]); r = tried[frozenset(br[0])]; again = _run(_without(plan, br[0]))
        cex = {"removed": first, "first_shortfall": r["detail"], "first_shortfall_unpaid": r["unpaid"], "newly_short": r["newly_short"], "result_digest": r["digest"], "replayed": again["digest"] == r["digest"] and again["outcome"] == r["outcome"],
               "plan_fin_digest": FP.fin_digest(_without(plan, br[0]))}
        fixes = [(len(br[0]) - len(s_), sorted(set(br[0]) - s_, key=cands.index)) for s_ in subsets(br[0]) if s_ in tried and not tried[s_]["breaks"] and tried[s_]["outcome"] != "OMITTED"]
        fixes.append((len(br[0]), list(br[0])))                             # putting every item back is the plan as stated, which never breaks itself
        m = min(f[0] for f in fixes)
        repair = {"put_back": [list(t) for t in sorted({tuple(f[1]) for f in fixes if f[0] == m})], "size": m, "ties": sum(1 for f in fixes if f[0] == m) > 1}
    ctrl = sorted(set.intersection(*[set(c) for c in minimal]), key=cands.index) if minimal else []
    complete = stopped is None
    return {"schema": RESULT, "derived": True, "saved": False, "check": "SIMULTANEOUS_REMOVALS", "base": {"outcome": base["outcome"], "short": sorted(base["short"]), "result_digest": base["digest"]},
            "candidates": cands, "order": "by date then id; sets by size, then in candidate order", "k": k, "max_evals": max_evals, "evaluations": evals, "sizes": sizes,
            "state": "COMPLETE" if complete else "ABSTAINED_PAST_BOUND", "stopped": stopped,
            "tried": [{"removed": list(c), "outcome": tried[frozenset(c)]["outcome"], "breaks": tried[frozenset(c)]["breaks"], "first_shortfall": tried[frozenset(c)]["detail"] if tried[frozenset(c)]["outcome"] != "OMITTED" else None,
                       "refusal": tried[frozenset(c)]["detail"] if tried[frozenset(c)]["outcome"] == "OMITTED" else None, "newly_short": tried[frozenset(c)]["newly_short"]} for c in order],
            "first_breaking": first, "counterexample": cex, "minimal_breaking": minimal, "smallest_tested_repair": repair, "controlling_items": ctrl,
            "minimal_ties": len([c for c in minimal if len(c) == min((len(x) for x in minimal), default=0)]) > 1, "non_monotone": nonmono,
            "statement": ("every set up to the stated size was tried" if complete else
                          f"bound reached after {evals} runs: the sets not tried are counted per size; nothing is said about them"), **({"fx": fxc} if fxc else {})}


# ---------------------------------------------------------------- combined shocks
def _dec(x: Fr) -> str:
    n, d = x.numerator, x.denominator; m = d
    for p_ in (2, 5):
        while m % p_ == 0:
            m //= p_
    if m != 1:
        raise DeltaRefusal("FSTRESS_INPUT", f"{x} has no finite decimal form; state the shocked value itself")
    from decimal import Decimal, localcontext
    with localcontext() as c:
        c.prec = 60
        return format((Decimal(n) / Decimal(d)).normalize(), "f")


def _item(plan, where, i):
    items = (plan.get("opening") or {}).get("pools") or [] if where == "pool" else plan.get(MS.WHERE[where]) or []
    key = "key" if where == "pool" else "id"; hit = [x for x in items if x.get(key) == i]
    if len(hit) != 1:
        raise DeltaRefusal("FSTRESS_INPUT", f"{where} {i!r}: not exactly one item of the plan")
    return hit[0]


def compile_shocks(plan: dict, shocks: list) -> dict:
    """Each shock -> one msearch variable whose first option is the plan as stated (current = 0)."""
    if not isinstance(shocks, list) or not 1 <= len(shocks) <= MS.MAX_VARS:
        raise DeltaRefusal("FSTRESS_INPUT", f"1 to {MS.MAX_VARS} shocks")
    vs = []
    for s in shocks:
        kind = s.get("kind")
        if kind not in SHOCKS:
            raise DeltaRefusal("FSTRESS_INPUT", f"shock kind is one of {', '.join(SHOCKS)}")
        vals = s.get("values")
        if not isinstance(vals, list) or not vals:
            raise DeltaRefusal("FSTRESS_INPUT", f"{kind}: list the stated values")
        if kind == "CASH":
            it = _item(plan, "pool", s.get("pool")); opts = [("pool", s["pool"], {"amount": str(v)}, str(v)) for v in vals]; cur = it["amount"]; curo = ("pool", s["pool"], {"amount": cur}, f"{cur} (as stated)")
        elif kind == "TIMING":
            it = _item(plan, "receipt", s.get("receipt")); opts = [("receipt", s["receipt"], {"date": v}, v) for v in vals]; curo = ("receipt", s["receipt"], {"date": it["date"]}, f"{it['date']} (as stated)")
        elif kind == "FX":
            it = _item(plan, "receipt", s.get("receipt")); a = Fr(str(it["amount"]))
            opts = [("receipt", s["receipt"], {"amount": _dec(a * Fr(str(v)))}, f"x{v}") for v in vals]; curo = ("receipt", s["receipt"], {"amount": it["amount"]}, "x1 (as stated)")
        elif kind == "DEBT":
            it = _item(plan, "obligation", s.get("obligation"))
            if any(str(v) > str(it["date"]) for v in vals):
                raise DeltaRefusal("FSTRESS_INPUT", f"DEBT {s['obligation']}: an acceleration date is on or before the stated date {it['date']}")
            opts = [("obligation", s["obligation"], {"date": v}, v) for v in vals]; curo = ("obligation", s["obligation"], {"date": it["date"]}, f"{it['date']} (as stated)")
        elif kind == "FX_RATE":                                               # R03-49 wx: listed values of one stated rate (same direction as stated)
            rates = (plan.get("fx") or {}).get("rates") or []
            n_ = s.get("rate")
            if not isinstance(n_, int) or isinstance(n_, bool) or not 1 <= n_ <= len(rates):
                raise DeltaRefusal("FSTRESS_INPUT", f"FX_RATE: name one of the plan's {len(rates)} stated rates by its number (1 to {len(rates)})")
            r0 = rates[n_ - 1]; q_ = f'{r0["unit_ccy"]} per {r0["per_ccy"]}'
            for v in vals:
                try:
                    ok = Fr(str(v)) > 0
                except (ValueError, ZeroDivisionError):
                    ok = False
                if not ok:
                    raise DeltaRefusal("FSTRESS_INPUT", f"FX_RATE {n_}: {v!r} is not a positive rate")
            opts = [("fx_rate", str(n_), {"rate": str(v)}, f"{v} {q_}") for v in vals]; curo = ("fx_rate", str(n_), {"rate": r0["rate"]}, f'{r0["rate"]} {q_} (as stated)')
        else:
            it = _item(plan, "action", s.get("action"))
            if it.get("kind") != "EQUITY" or not s.get("shares"):
                raise DeltaRefusal("FSTRESS_INPUT", "DILUTION: name an equity issue of the plan and the stated number of shares it issues")
            sh = Fr(str(s["shares"]))
            opts = [("action", s["action"], {"price": str(v), "gross": _dec(sh * Fr(str(v)))}, f"price {v}") for v in vals]
            curo = ("action", s["action"], {"price": it.get("price"), "gross": it.get("gross")}, f"price {it.get('price')} (as stated)")
        name = s.get("name") or f"{kind}:{s.get('pool') or s.get('receipt') or s.get('obligation') or s.get('action') or s.get('rate')}"
        allo = [curo] + [o for o in opts if o[2] != curo[2]]
        vs.append({"name": name, "kind": kind, "current": 0,
                   "options": [{"label": lab, "set": [{"where": w, "id": i, "field": f, "value": v} for f, v in fs.items()]} for (w, i, fs, lab) in allo]})
    if len({v["name"] for v in vs}) != len(vs):
        raise DeltaRefusal("FSTRESS_INPUT", "two shocks on the same item: give each a distinct name or merge their values")
    return {"schema": MS.SCHEMA, "variables": vs}


def shocks(plan: dict, shock_list: list, *, limit: int = MS.MAX_COMBOS) -> dict:
    spec = compile_shocks(plan, shock_list); spec["limit"] = limit
    total = 1
    for v in spec["variables"]:
        total *= len(v["options"])
    if total > min(limit, MS.MAX_COMBOS):
        raise DeltaRefusal("FSTRESS_LIMIT", f"{total} combinations exceed the limit of {min(limit, MS.MAX_COMBOS)}; list fewer values; nothing was run")
    vs = spec["variables"]; dims = [range(len(v["options"])) for v in vs]
    grid = {idx: MS.evaluate(plan, spec, idx) for idx in itertools.product(*dims)}            # the listed order: first variable slowest
    base = grid[tuple(0 for _ in vs)]
    lab = lambda idx: {v["name"]: v["options"][i]["label"] for v, i in zip(vs, idx)}  # noqa: E731
    moved = lambda idx: [v["name"] for v, i in zip(vs, idx) if i != 0]  # noqa: E731
    fails = [idx for idx in grid if grid[idx]["outcome"] == "FAILS"]
    first = fails[0] if fails else None
    smallest = []
    if fails:
        m = min(len(moved(i)) for i in fails); smallest = [{"shocks": lab(i), "moved": moved(i), "first_shortfall": grid[i]["detail"]} for i in fails if len(moved(i)) == m]
    cex = repair = None
    if first is not None:
        again = MS.evaluate(plan, spec, first)
        cex = {"shocks": lab(first), "moved": moved(first), "first_shortfall": grid[first]["detail"], "result_digest": grid[first]["digest"], "replayed": again["digest"] == grid[first]["digest"]}
        from v9.delta import debtterms as DT                                  # R03-50 wf (E): the unpaid amount, read from a fresh run of that combination
        fplan_ = MS._plan_for(plan, spec, first); fres = FP.run(fplan_)
        cex["first_shortfall_unpaid"] = DT.unpaid_when_due(fres, grid[first]["detail"]["obligation"], fplan_) if fres["result_digest"] == grid[first]["digest"] else None
        fixes = []
        for r in range(1, len(moved(first)) + 1):
            for back in itertools.combinations([n for n, i in enumerate(first) if i != 0], r):
                idx = tuple(0 if n in back else i for n, i in enumerate(first))
                if grid[idx]["outcome"] == "WORKS":
                    fixes.append([vs[n]["name"] for n in back])
            if fixes:
                break
        repair = {"revert": fixes, "size": len(fixes[0]) if fixes else None, "ties": len(fixes) > 1}
    ms = MS.run(plan, spec)
    counts = {k: sum(1 for g in grid.values() if g["outcome"] == k) for k in ("WORKS", "FAILS", "UNDECIDED", "OMITTED")}
    return {"schema": RESULT, "derived": True, "saved": False, "check": "COMBINED_SHOCKS", "explored": len(grid), "counts": counts, "pruned": 0, "limit": min(limit, MS.MAX_COMBOS),
            "base": {"outcome": base["outcome"], "detail": base["detail"], "result_digest": base["digest"]},
            "skipped_or_infeasible": [{"shocks": lab(i), "outcome": g["outcome"], "detail": g["detail"]} for i, g in grid.items() if g["outcome"] in ("OMITTED", "UNDECIDED")],
            "cases": [{"shocks": lab(i), "outcome": g["outcome"], "detail": g["detail"], "result_digest": g["digest"], **({"fx": g["fx"]} if g.get("fx") else {})} for i, g in grid.items()],
            "first_failure": cex, "smallest_failing": smallest, "smallest_tested_repair": repair,
            "controlling": [c for c in ms["controls"]], "non_monotone": ms["non_monotone"], "variables": [{"name": v["name"], "kind": v["kind"], "values": [o["label"] for o in v["options"]]} for v in vs],
            "statement": "only the listed values were tried, every combination of them, nothing pruned; no answer is given outside them", **_fx_of(plan)}


def _fx_of(plan) -> dict:
    from v9.delta import fxsurface as FXS
    c = FXS.context(plan)
    return {"fx": c} if c else {}


def run(plan: dict, req: dict) -> dict:
    if not isinstance(req, dict) or req.get("schema") != SCHEMA:
        raise DeltaRefusal("FSTRESS_INPUT", f"not a {SCHEMA} request")
    out = {"schema": RESULT, "derived": True, "saved": False}
    if req.get("removals"):
        r = req["removals"]; out["removals"] = removals(plan, k=r.get("k", 2), max_evals=r.get("max_evals", DEFAULT_EVALS))
    if req.get("shocks"):
        out["shocks"] = shocks(plan, req["shocks"])
    if len(out) == 3:
        raise DeltaRefusal("FSTRESS_INPUT", "ask for removals, shocks or both")
    return out
