"""R03-37 W02: what one input must become for a saved question to hold (exact, bounded, one variable). Not an optimizer.

Varies ONE assumed input of a full-exact question (thesis spec/3 or spec/4) inside a stated range; everything else stays fixed. The condition's margin
is a piecewise-straight function of one money or share input. The range is split into segments; a segment is accepted only when the exact midpoint and
quarter point lie on its line, and one kink inside a segment is located exactly and checked. The answer is the nearest value to the current one that
holds on the accepted segments, and the forward engine is rerun there.

Method assumption (R03-42 we, stated in every SOLVED / NO_SOLUTION_IN_DOMAIN result as method.assumption = CONCAVE_MARGIN): the acceptance test is exact
for a margin that bends one way only (concave in the varied input: a cash margin that only caps amounts); a margin that dipped and recovered
between checked points would not be seen. A bend the other way that IS observed between accepted pieces makes the search abstain (UNSUPPORTED_MODEL).

Outcomes (exactly one): SOLVED, ALREADY_SATISFIED, NO_SOLUTION_IN_DOMAIN (every segment was accepted), UNSUPPORTED_MODEL, UNKNOWN_INPUTS,
INCOMPLETE_AT_CAP (the evaluation cap ended first: neither a minimum nor impossibility is claimed). Per-share questions are solved on
cash × money scale − threshold × shares × share scale, which is straight where the ratio is not. Nothing is written; saving makes a new draft."""
from __future__ import annotations

import copy
import re
from fractions import Fraction

from v9.delta import thesis as T, workspace as w
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.question-inverse-result/1"
WITNESS = "yuclaw.question-inverse-witness/1"
MONEY = ("opening_usable_cash", "operating_cash", "capex", "interest_override", "additional_principal", "distributions", "eligible_project_capex", "project_release", "debt_service_release", "opening_reserved")
SHARES = ("share_issuance",)
OUTCOMES = ("SOLVED", "ALREADY_SATISFIED", "NO_SOLUTION_IN_DOMAIN", "UNSUPPORTED_MODEL", "UNKNOWN_INPUTS", "INCOMPLETE_AT_CAP")
MAX_CAP = 400
_NUM = re.compile(r"^-?[0-9]+([.][0-9]+)?$", re.ASCII)


class _Cap(Exception):
    pass


def number(v, what) -> Fraction:
    t = str(v if v is not None else "").strip()
    if not (_NUM.match(t) or w.is_rational_str(t)) or len(t) > 60:
        raise DeltaRefusal("QINV_INPUT", f"{what}: write an exact number with digits 0-9 (and a decimal point)")
    return w.q(t)


def variables(spec: dict, case: dict) -> list:
    """The inputs that may vary: numeric, listed in the question, and not stated by a source."""
    if not T.spec_full(spec):
        raise DeltaRefusal("QINV_CONTRACT", "this saved question uses an earlier calculation contract; save a new version under the full exact contract first")
    sc = w.case_scales(case); parts = [x.strip() for x in str(case.get("unit") or "").split(";")]; out = []
    for path, v in T._leaves(T.engine_assumptions(spec)):
        root = path.split(".")[0]
        if root not in MONEY + SHARES or isinstance(v, (list, bool)) or v in (None, "") or path.endswith("_contract"):
            continue
        o = T._origin_for(spec, path) or {}; org = o.get("origin") or "NOT_STATED"
        out.append({"path": path, "value": w.xs(w.q(v)), "unit": (parts[1] if len(parts) > 1 else "?") if root in SHARES else parts[0], "origin": org, "note": o.get("note"), "may_vary": org in ("ASSUMPTION", "CUSTOMER_INPUT"),
                    "scale": sc["shares"] if root in SHARES else sc["money"]})
    return out


def _margin(spec, case, ev) -> Fraction | None:
    """The sign-carrying quantity of the condition (its smallest period); None when a period is undecided."""
    if ev["status"] == T.UNRESOLVED or any(r["margin"] is None for r in ev["periods"]):
        return None
    if spec["template"] == "cash_per_share":
        r = ev["periods"][0]; return w.q(r["cash"]) * w.q(r["scale"]["money"]) - w.q(spec["threshold"]) * w.q(r["shares"]) * w.q(r["scale"]["shares"])
    return min(w.q(r["margin"]) for r in ev["periods"])


def _state(spec, ev) -> dict:
    return {"status": ev["status"], "binding_period": ev["binding_period"], "binding_margin": ev["binding_margin"], "result_digest": ev["result_digest"],
            "periods": [{k: r.get(k) for k in ("period", "value", "margin", "holds", "cash", "shares") if r.get(k) is not None} for r in ev["periods"]]}


def binding_basis(case: dict, spec: dict, period: str) -> list:
    """The payments due in the binding period and the source or assumption behind each."""
    out = []
    for o in case.get("obligations") or []:
        amt = (o.get("schedule") or {}).get(period)
        if amt and w.q(amt) != 0:
            ev = o.get("evidence") or []
            out.append({"key": o["key"], "label": o.get("label"), "amount": w.xs(w.q(amt)), "basis": o.get("basis") or None, "source": next(({"url": x.get("url"), "fact_id": x.get("fact_id")} for x in (ev if isinstance(ev, list) else [ev]) if isinstance(x, dict) and (x.get("url") or x.get("fact_id"))), None)})
    return out


def solve(spec: dict, case: dict, path: str, lo, hi, *, increment=None, cap=MAX_CAP) -> dict:
    with T.contract_ctx(spec):
        return _solve(spec, case, path, lo, hi, increment, cap)


def _solve(spec, case, path, lo, hi, increment, cap) -> dict:
    T.validate(spec, case); var = next((v for v in variables(spec, case) if v["path"] == path), None)
    if var is None:
        raise DeltaRefusal("QINV_VARIABLE", "this is not a numeric input listed in the question")
    if not var["may_vary"]:
        raise DeltaRefusal("QINV_VARIABLE", "this amount is stated by a source or its origin is not recorded; only an assumption or your own input may vary")
    L, H = number(lo, "lower limit"), number(hi, "upper limit"); inc = number(increment, "permitted increment") if str(increment or "").strip() else None
    if not re.fullmatch(r"[0-9]{1,4}", str(cap)) or not 1 <= int(cap) <= MAX_CAP:
        raise DeltaRefusal("QINV_INPUT", f"the evaluation limit must be a whole number from 1 to {MAX_CAP}")
    if H < L or (inc is not None and inc <= 0):
        raise DeltaRefusal("QINV_INPUT", "the upper limit must not be below the lower limit, and a permitted increment must be positive")
    if inc is not None and path.split(".")[0] not in SHARES and (inc * (var["scale"] or 1) * 100).denominator != 1:
        raise DeltaRefusal("QINV_INPUT", "the permitted increment must be a whole number of cents")
    cap = int(cap); x0 = w.q(var["value"]); a0 = T.engine_assumptions(spec); memo = {}; strict = spec["operator"] == ">"; ok = (lambda m: m > 0) if strict else (lambda m: m >= 0)
    hdr = {"schema": SCHEMA, "variable": var, "domain": {"lower": w.xs(L), "upper": w.xs(H), "increment": w.xs(inc) if inc else None, "kind": "PERMITTED_INCREMENT" if inc else "CONTINUOUS"}, "cap": cap, "condition": {k: spec[k] for k in ("template", "operator", "threshold", "from", "through")},
           "fixed": [v for v in variables(spec, case) if v["path"] != path], "case_unit": case.get("unit"), "scales": w.case_dimensions(case), "spec_digest": spec.get("spec_digest"), "case_digest": w.digest(case)}

    def at(x):
        if x not in memo:
            if len(memo) >= cap + 1:                                                     # the unchanged question is counted separately
                raise _Cap()
            try:
                ev = T.evaluate(spec, case, T.apply_change(a0, {"op": "set", "paths": [path], "value": w.xs(x)}))
            except DeltaRefusal as exc:                                                  # e.g. a negative amount: the model does not accept this part of the range
                if x == x0:
                    raise
                raise DeltaRefusal("QINV_MODEL", f"the model does not accept {w.xs(x)} here: {str(exc).split(': ', 1)[-1]}") from None
            memo[x] = (_margin(spec, case, ev), ev)
        return memo[x]

    def done(outcome, **kw):
        return hdr | {"outcome": outcome, "evaluations": len(memo)} | kw
    m0, ev0 = at(x0); hdr["before"] = _state(spec, ev0); hdr["binding_basis"] = binding_basis(case, spec, str(ev0["binding_period"]))
    if m0 is None:
        return done("UNKNOWN_INPUTS", missing=ev0["missing"])
    if ok(m0):
        return done("ALREADY_SATISFIED")
    def g(x):
        m = at(x)[0]
        if m is None:
            raise DeltaRefusal("QINV_UNKNOWN", "the condition cannot be decided somewhere in the range")
        return m

    def segments(a, b, depth=0):
        """Straight segments covering [a, b] (exact checks at the middle and at a quarter); one kink is located exactly."""
        if a == b:
            return [(a, g(a), a, g(a))]
        ga, gb, mid = g(a), g(b), (a + b) / 2; line = lambda x: ga + (gb - ga) * (x - a) / (b - a)      # noqa: E731
        if g(mid) == line(mid) and g(a + (b - a) / 4) == line(a + (b - a) / 4):
            return [(a, ga, b, gb)]
        d = (b - a) / 16; sa, sb = (g(a + d) - ga) / d, (gb - g(b - d)) / d
        if sa != sb:
            k = (gb - ga + sa * a - sb * b) / (sa - sb)
            if a < k < b and g(k) == ga + sa * (k - a) and g((a + k) / 2) == ga + sa * (k - a) / 2 and g((k + b) / 2) == gb - sb * (b - k) / 2:
                return [(a, ga, k, g(k)), (k, g(k), b, gb)]
        if depth >= 12:
            raise DeltaRefusal("QINV_MODEL", "the condition does not change in straight lines here")
        return segments(a, mid, depth + 1) + segments(mid, b, depth + 1)
    try:
        segs = segments(L, H); cand = []
        sl = [(gb - ga) / (b - a) for a, ga, b, gb in segs if b > a]          # R03-42 we: the method needs a margin that bends one way only (concave), as a cash
        if any(sl[i + 1] > sl[i] for i in range(len(sl) - 1)):                 # margin that only caps amounts does; an observed bend the other way abstains
            raise DeltaRefusal("QINV_MODEL", "the condition bends both ways in this range, so the straight pieces between checked points cannot be trusted; no value and no impossibility is claimed")
        hdr["method"] = {"pieces": len(segs), "checked_points": len(memo), "assumption": "CONCAVE_MARGIN"}
        for a, ga, b, gb in segs:                                              # where the condition holds on each segment: [lo, hi], each end open or closed
            if not (ok(ga) or ok(gb)):
                continue
            lo_, hi_, lo_open, hi_open = a, b, not ok(ga), not ok(gb)
            if min(ga, gb) < 0 or (lo_open != hi_open and ga != gb):
                root = a - ga * (b - a) / (gb - ga)
                lo_, lo_open, hi_, hi_open = (root, strict, hi_, False) if ok(gb) and not ok(ga) else (lo_, False, root, strict)
            if inc is None:
                up = lo_ >= x0; cand.append((abs((lo_ if up else hi_) - x0), lo_open if up else hi_open, lo_ if up else hi_, up))
            else:
                k0, k1 = -((-lo_ / inc).__floor__()), (hi_ / inc).__floor__(); k0 += lo_open and k0 * inc == lo_; k1 -= hi_open and k1 * inc == hi_
                if k0 <= k1:
                    up = k0 * inc > x0; r = k0 * inc if up else k1 * inc; cand.append((abs(r - x0), False, r, up))
        if not cand:
            bx, bm = max(((x, m) for a, ga, b, gb in segs for x, m in ((a, ga), (b, gb))), key=lambda t: (t[1], -abs(t[0] - x0)))
            between = any(ok(ga) or ok(gb) for _a, ga, _b, gb in segs)
            return done("NO_SOLUTION_IN_DOMAIN", best={"value": w.xs(bx), "shortfall_quantity": w.xs(-bm), "state": _state(spec, at(bx)[1]), "holds_only_between_permitted_amounts": between}, segments=len(segs))
        _d, open_, x, up = min(cand, key=lambda t: t[:2])
        return _finish(done, at, ok, x, x0, up, open_, inc, L, H, spec, case) | {"segments": len(segs)}
    except _Cap:
        return done("INCOMPLETE_AT_CAP", tested=[w.xs(v) for v in sorted(memo)])
    except DeltaRefusal as exc:
        if exc.code == "QINV_MODEL":
            return done("UNSUPPORTED_MODEL", why=str(exc).split(": ", 1)[-1], tested=[w.xs(v) for v in sorted(memo)])
        if exc.code == "QINV_UNKNOWN":
            return done("UNKNOWN_INPUTS", missing=sorted({m for _m, e in memo.values() if _m is None for m in e["missing"]}))
        raise


def _finish(done, at, ok, x, x0, up, open_, inc, L, H, spec, case) -> dict:
    """Rerun the engine at the answer and, when a step is stated, at the permitted amount just short of it."""
    m, ev = at(x); after = _state(spec, ev); below = None; short = None if inc is None else x - inc if up else x + inc
    if short is not None and L <= short <= H:
        m2, e2 = at(short); below = {"value": w.xs(short), "holds": bool(m2 is not None and ok(m2)), "state": _state(spec, e2)}
    return done("SOLVED", required=w.xs(x), bound="EXCLUSIVE" if open_ else "INCLUSIVE", direction="INCREASE" if up else "DECREASE", change=w.xs(x - x0), after=after, forward_check=(ok(m) if not open_ else m == 0), nearest_permitted_short_of_it=below,
                binding_after=binding_basis(case, spec, str(ev["binding_period"])))


def draft(spec: dict, case: dict, res: dict, source: dict) -> dict:
    """The new question draft with the selected value. The source question and its case are not touched."""
    if res["outcome"] != "SOLVED" or res["bound"] != "INCLUSIVE" or not res["forward_check"]:
        raise DeltaRefusal("QINV_NOT_SAVABLE", "only a solved value that holds can be saved as a draft (a strict condition needs a permitted increment); nothing was saved")
    s = copy.deepcopy(spec); p = res["variable"]["path"]; s.pop("spec_digest", None); s.pop("parent_digest", None); s["version"] = 1; s["status"] = "DRAFT"
    s["base"] = {k: v for k, v in T.apply_change(T.engine_assumptions(spec), {"op": "set", "paths": [p], "value": res["required"]}).items() if k in spec["base"] or k == p.split(".")[0]}
    s["inverse_witness"] = {"semantics": WITNESS, "source": source, "variable": p, "baseline_value": res["variable"]["value"], "required": res["required"], "domain": res["domain"], "cap": res["cap"], "before_digest": res["before"]["result_digest"], "after_digest": res["after"]["result_digest"], "core": T.witness_core(s)}
    s["origins"] = [o for o in s["origins"] if o.get("path") != p] + [{"path": p, "origin": "ASSUMPTION", "note": f"value found by an inverse search from {source['thesis_id']} v{source['version']} (was {res['variable']['value']})"}]
    s["spec_digest"] = T.spec_digest(s); T.validate(s, case); return s


def replay(spec: dict, case: dict) -> dict:
    """Rerun a saved witness from the draft alone: the original value is put back and the same search is run again."""
    wi = spec.get("inverse_witness") or {}
    if wi.get("semantics") != WITNESS:
        return {"state": "REFUSED", "code": "QINV_SEMANTICS", "reason": "unknown witness semantics"}
    try:
        src = copy.deepcopy(spec); src.pop("inverse_witness"); src["base"] = {k: v for k, v in T.apply_change(T.engine_assumptions(spec), {"op": "set", "paths": [wi["variable"]], "value": wi["baseline_value"]}).items() if k in spec["base"]}; src["spec_digest"] = T.spec_digest(src); d = wi["domain"]
        r = solve(src, case, wi["variable"], d["lower"], d["upper"], increment=d["increment"], cap=wi["cap"])
        same = r["outcome"] == "SOLVED" and (r["required"], r["after"]["result_digest"], r["before"]["result_digest"]) == (wi["required"], wi["after_digest"], wi["before_digest"])
        # R03-43 xa (IR42-10): the R03-42 concavity safeguard may now abstain where an earlier build answered. With the same engine result at
        # the baseline (before_digest) that is the METHOD abstaining, not a different arithmetic answer; the safeguard itself is kept.
        abst = not same and r["outcome"] == "UNSUPPORTED_MODEL" and (r.get("before") or {}).get("result_digest") == wi["before_digest"]
        return {"state": "REPRODUCED" if same else "METHOD_ABSTAINS" if abst else "NOT_REPRODUCED", "variable": wi["variable"], "was": wi["baseline_value"], "required": r.get("required"), "outcome": r["outcome"], "source": wi["source"]}
    except (DeltaRefusal, KeyError, TypeError, ValueError) as exc:
        return {"state": "REFUSED", "code": getattr(exc, "code", type(exc).__name__)}


def save(desk, tid: str, version: int, path: str, lo, hi, increment, cap, token: str) -> dict:
    """Everything is recomputed against the saved question; a changed question, case or request refuses. The same save again returns the same draft."""
    from v9.delta import authoring as A, thesis_view as TV
    st = TV.store_for(desk); rec = st.get(tid, version); spec = rec["spec"]; case = st.case(spec["case"]["digest"]); res = solve(spec, case, path, lo, hi, increment=increment, cap=cap)
    src = {"thesis_id": tid, "version": rec["version"], "spec_digest": rec["spec_digest"]}
    if result_token(src, res) != token:
        raise DeltaRefusal("QINV_STALE", "the question or the search changed since the result was shown; search again (nothing was saved)")
    d = draft(spec, case, res, src); same = A._same_content_draft(st, spec["entity"], d, None)
    return same if same is not None else st.save(d, thesis_id=A.next_id(desk, spec["entity"]), note=f"value found by an inverse search from {tid} v{rec['version']} (draft)")


def result_token(src: dict, res: dict) -> str:
    return w.digest([WITNESS, src, {k: res.get(k) for k in ("variable", "domain", "cap", "condition", "outcome", "required", "case_digest")}, (res.get("after") or {}).get("result_digest")])
