"""Bounded one-variable receipt inverse (V10 R03-19, A06.03). Not an optimizer.

Varies ONE listed, unrestricted receipt of a funding plan over an inclusive integer domain [L, U] (in the plan's money unit),
ascending, with exact arithmetic, using the existing dated engine (fplan.run). Everything else in the plan stays fixed.
The predicate is the existing recovery predicate: the target obligation (or every listed obligation) is PAID when due in every
tested scenario. It must be decidable for every evaluated plan; an undecidable or invalid evaluation stops the search.

Outcomes (exactly one):
  THRESHOLD_FOUND      baseline not satisfied; every allowed value below x was evaluated and failed; x is the first satisfying
                       value (x = L is reported as MINIMUM_AT_DOMAIN_BOUNDARY; nothing is claimed below L).
  ALREADY_SATISFIED    the unchanged plan already satisfies the target; no search, and no claim that its amount is the smallest.
  NO_SOLUTION          baseline not satisfied and every value of the domain was validly evaluated and failed (within the domain only).
  INCOMPLETE_AT_CAP    baseline not satisfied, no evaluated value succeeded, and the evaluation cap ended before the domain did.
  INVALID_CANDIDATE    the request, the baseline, the receipt's semantics, a source context or one candidate's evaluation prevents a
                       sound result; the reason and the tested coverage are returned and no threshold is.

The baseline is evaluated first and separately. If the baseline amount lies in the domain its result is reused and still counts as
one visited candidate. At most cap + 1 forward runs. Nothing is written: the result is transient evidence. Saving a selected
THRESHOLD_FOUND value recomputes everything against current state and creates an ordinary new plan draft (see save_draft)."""
from __future__ import annotations

import copy
import re
from decimal import Decimal as D

from v9.delta import fplan as F, workspace as w
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.funding-inverse-result/1"
TOKEN_SCHEMA = "yuclaw.funding-inverse-token/1"
MAX_DOMAIN = 1001
MAX_CAP = 1001
# R03-28 W02: a declared finite LIST of whole-number candidate amounts (any spacing). Same receipt, predicate, outcomes and forward engine;
# a draft saved from a list search carries derived_from.domain = {"kind": "LIST", ...}: a package that carries one declares LIST_SEMANTICS
# so that an older reader refuses it explicitly instead of reading the list as a step-1 range.
LIST_SCHEMA = "yuclaw.funding-inverse-result/2"
LIST_SEMANTICS = "yuclaw.inverse-listed-domain/1"
MAX_LIST, MAX_LIST_SUBMITTED = 1001, 2002
# R03-37 W02: a range with a permitted step (down to one cent). The draft declares STEP_SEMANTICS: an older reader would rerun it as whole numbers.
STEP_SCHEMA = "yuclaw.funding-inverse-result/3"
STEP_SEMANTICS = "yuclaw.inverse-step-domain/1"
_DEC = re.compile(r"^[0-9]+([.][0-9]+)?$", re.ASCII)
OUTCOMES = ("THRESHOLD_FOUND", "ALREADY_SATISFIED", "NO_SOLUTION", "INCOMPLETE_AT_CAP", "INVALID_CANDIDATE")
DECIDED = ("PAID", "SHORT_WHEN_DUE")
_INT = re.compile(r"^[0-9]+$", re.ASCII)
# Keys that would make a listed receipt carry financing terms (principal, balances, interest, fees, collateral, shares, conversion).
DEPENDENT_KEYS = ("facility", "instrument", "principal", "interest", "interest_events", "fee", "collateral", "shares", "price", "conversion",
                  "share_class", "repayment", "maturity", "kind", "gross", "cash_principal", "share_principal", "features")
LIMITS = ("Disclosed implementation limits, not financial limits: a domain of at most 1,001 permitted amounts (whole numbers, a stated step of at least one cent, or a list) and at most 1,001 evaluations; amounts between two permitted amounts are not evaluated.",
          "One listed unrestricted receipt varies; every other input is fixed. No monotonicity is assumed: values are evaluated in ascending order.",
          "A late receipt cannot repair a missed payment: the dated engine result decides, not the ending cash.",
          "A threshold is the first satisfying value within the tested domain under the tested scenarios; it is not a forecast, a recommendation or a probability.")


def _int(v, what):
    if isinstance(v, bool):
        raise DeltaRefusal("INVERSE_BOUNDS", f"{what}: a whole number is required")
    if isinstance(v, int):
        if v < 0:
            raise DeltaRefusal("INVERSE_BOUNDS", f"{what}: {v} is negative; a non-negative whole number is required")
        return v
    s_ = str(v if v is not None else "").strip()
    if not _INT.match(s_):
        raise DeltaRefusal("INVERSE_BOUNDS", f"{what}: {v!r} is not a non-negative whole number written with ASCII digits")
    return int(s_)


def _invalid(reason, detail, **kw):
    return {"outcome": "INVALID_CANDIDATE", "reason": reason, "detail": detail, **kw}


def parse_values(text, lang: str = "en") -> list:
    """The submitted tokens of a listed domain, in the order typed. Separators: ';', a line break or spaces; in English also ','.
    In French a comma is a decimal sign, so it is refused rather than guessed. Nothing is converted or rounded here."""
    if isinstance(text, (list, tuple)):
        return [str(v).strip() for v in text]
    t = str(text if text is not None else "")
    if lang == "fr" and "," in t:
        raise DeltaRefusal("INVERSE_DOMAIN", "French input: separate the values with ';' (a comma is a decimal sign and is not guessed)")
    return [x for x in re.split(r"[;\s" + ("," if lang != "fr" else "") + r"]+", t.strip()) if x != ""]


def canonical_domain(values, lang: str = "en") -> dict:
    """Validated, deterministic listed domain: whole numbers in the plan's money unit, duplicates removed, ascending. Refuses (before any
    financial computation) an empty, negative, fractional, non-ASCII, over-limit or malformed list with the reason."""
    toks = parse_values(values, lang)
    if not toks:
        raise DeltaRefusal("INVERSE_DOMAIN", "the listed domain is empty: give at least one whole number")
    if len(toks) > MAX_LIST_SUBMITTED:
        raise DeltaRefusal("INVERSE_DOMAIN", f"{len(toks)} values were submitted; at most {MAX_LIST_SUBMITTED} (and {MAX_LIST} distinct)")
    vals = []
    for tk in toks:
        if tk.startswith("-") and _INT.match(tk[1:] or "x"):
            raise DeltaRefusal("INVERSE_DOMAIN", f"{tk!r} is negative; candidate amounts are non-negative whole numbers")
        if re.fullmatch(r"[0-9]+[.,][0-9]+", tk, re.ASCII):
            raise DeltaRefusal("INVERSE_DOMAIN", f"{tk!r} has a fractional part; only whole numbers in the plan's money unit are supported (no fractional currency, no rounding)")
        if not _INT.match(tk):
            raise DeltaRefusal("INVERSE_DOMAIN", f"{tk!r} is not a whole number written with ASCII digits 0-9")
        vals.append(int(tk))
    uniq = sorted(set(vals))
    if len(uniq) > MAX_LIST:
        raise DeltaRefusal("INVERSE_DOMAIN", f"{len(uniq)} distinct values; at most {MAX_LIST}")
    seen, dup = set(), []
    for v in vals:
        if v in seen and v not in dup:
            dup.append(v)
        seen.add(v)
    return {"kind": "LIST", "values": uniq, "size": len(uniq), "submitted": toks, "submitted_count": len(toks), "duplicates_removed": sorted(dup),
            "order": "ascending; each distinct value evaluated at most once"}


def step_domain(plan: dict, lo, hi, step) -> dict:
    """A range of exact amounts lo, lo+step, … ≤ hi in the plan's money unit; every amount is a whole number of cents."""
    v = []
    for what, x in (("lower bound", lo), ("upper bound", hi), ("step", step)):
        t = str(x if x is not None else "").strip()
        if not _DEC.match(t) or len(t) > 30:
            raise DeltaRefusal("INVERSE_DOMAIN", f"{what}: write a non-negative amount with ASCII digits and a decimal point")
        v.append(w.q(t))
    L, U, S = v; _c, scale = F.money_unit(plan["money_unit"])
    if S <= 0 or any((x * scale * 100).denominator != 1 for x in v):
        raise DeltaRefusal("INVERSE_DOMAIN", "the step must be at least one cent and every bound a whole number of cents; nothing is rounded")
    if not F.is_exact(plan):
        raise DeltaRefusal("INVERSE_DOMAIN", "a step below one unit needs a plan under the exact calculation contract; save a new version of this plan first")
    n = int((U - L) // S) + 1 if U >= L else 0
    if not 1 <= n <= MAX_DOMAIN:
        raise DeltaRefusal("INVERSE_BOUNDS", f"the range has {n} permitted amounts; between 1 and {MAX_DOMAIN} are supported")
    return {"kind": "STEP", "lower": w.xs(L), "upper": w.xs(L + (n - 1) * S), "step": w.xs(S), "size": n, "values": [w.xs(L + i * S) for i in range(n)]}


def explain(plan: dict, res: dict) -> dict:
    """What the search changed and what it kept, with the source or assumption behind the payment that binds. Reads the result; computes nothing."""
    items = [("obligation", x) for x in plan.get("obligations") or []] + [("receipt", x) for x in plan.get("receipts") or []] + [("action", x) for x in plan.get("actions") or []] + [("opening cash", x) for x in (plan.get("opening") or {}).get("pools") or []]
    row = lambda k, x: {"kind": k, "id": x.get("id") or x.get("key"), "label": x.get("label"), "date": x.get("date"), "amount": x.get("amount") if x.get("amount") is not None else x.get("gross"), "origin": x.get("origin") or "NOT_STATED", "source": x.get("context_ref") or x.get("source")}      # noqa: E731
    all_ = [row(k, x) for k, x in items]; un = (res.get("baseline") or {}).get("first_unmet") or {}; t_ = res.get("tested") or []; found = res.get("outcome") == "THRESHOLD_FOUND"
    return {"variable": next((r for r in all_ if r["id"] == res["variable"]["id"]), None), "unit": plan.get("money_unit"), "binding": next((r for r in all_ if r["id"] == un.get("id")), None), "unpaid_before": un.get("unpaid"),
            "fixed": [r for r in all_ if r["id"] != res["variable"]["id"]], "before": res.get("baseline"), "after": t_[-1] if found and t_ else None, "just_below": t_[-2] if found and len(t_) > 1 else None}


def _receipt_check(plan, rid):
    """The selected variable's semantics. Returns (receipt, None) or (None, (reason, detail))."""
    acts = {a.get("id"): a for a in plan.get("actions") or []}
    if rid in acts:
        return None, ("FINANCING_RECEIPT_OUT_OF_SCOPE", f"{rid} is a {acts[rid].get('kind')} action: a facility draw or financing receipt has dependent obligations and is outside this contract")
    rec = next((r_ for r_ in plan.get("receipts") or [] if r_.get("id") == rid), None)
    if rec is None:
        return None, ("VARIABLE_NOT_FOUND", f"{rid!r} is not a listed receipt of this plan")
    dep = [k for k in DEPENDENT_KEYS if rec.get(k) not in (None, "", [], {})]
    if dep:
        return None, ("PRINCIPAL_OR_DEPENDENT_TERMS", f"{rid} carries {', '.join(dep)}: a receipt that changes principal, balances, interest, fees, collateral, shares or conversion is outside this contract")
    u = F._uses(rec)
    if u == F.UNKNOWN_USES:
        return None, ("RECEIPT_USES_UNKNOWN", f"{rid}: its permitted uses are unknown; such cash pays nothing and the predicate would not be decidable")
    if u != F.ANY:
        return None, ("UNSUPPORTED_RESTRICTION", f"{rid}: a receipt restricted to {', '.join(u)} is outside the unrestricted-receipt contract")
    pccy, _sc = F.money_unit(plan["money_unit"])
    if F._currency(plan, rec) != pccy:
        return None, ("CURRENCY_MISMATCH", f"{rid} is in {F._currency(plan, rec)}; the plan is in {pccy}; nothing is converted")
    if rec.get("unit") and rec["unit"].strip() != plan["money_unit"].strip():
        return None, ("UNIT_MISMATCH", f"{rid} states its own unit {rec['unit']!r}; the variable is a whole number in the plan's money unit {plan['money_unit']!r}")
    ent = rec.get("entity", plan.get("entity"))
    if ent != plan.get("entity"):
        return None, ("ENTITY_MISMATCH", f"{rid} is held by {ent!r}, not the plan's entity {plan.get('entity')!r}")
    if rec.get("origin") not in (None, "ASSUMPTION"):
        return None, ("SOURCE_STATED_AMOUNT", f"{rid} has origin {rec.get('origin')}: only an assumed receipt may vary; a source-stated amount is not replaced")
    if rec.get("context_ref") or rec.get("context_detached"):
        return None, ("SOURCE_STATED_AMOUNT", f"{rid} is bound to a source context; only an unbound assumed receipt may vary")
    inc, why = F._include_receipt(plan, rec)
    if not inc:
        return None, ("CHRONOLOGY_UNKNOWN", f"{rid}: {why}; the receipt's date and timing must be known")
    op = (plan.get("opening") or {}).get("as_of")
    if op is None:
        return None, ("CHRONOLOGY_UNKNOWN", "the plan's opening date is unknown")
    if rec["date"] < op or (plan.get("horizon_end") and rec["date"] > plan["horizon_end"]):
        return None, ("CHRONOLOGY_OUTSIDE_PLAN", f"{rid} is dated {rec['date']}, outside the plan's {op}..{plan.get('horizon_end') or 'open'} timeline")
    if rid in (plan.get("conditional_values") or {}):
        return None, ("CONDITIONAL_VALUE", f"{rid} has a conditional example value")
    return rec, None


def _judge(res, target, plan=None):
    """(decided, meets, why). The existing recovery predicate, required to be decidable for the relevant obligations. R03-51 xf
    (XF-ALLOC-SPLIT-04): with the plan given, a payment short under both tested allocation rules that some split of the eligible cash pays
    (allocexact) is not decided: it is never counted as DOES_NOT_MEET, so no threshold is placed above a value a split would satisfy."""
    if res["state"] != "COMPUTED":
        return False, False, f"engine state {res['state']}"
    sts = res["obligation_states"]
    undated = [k["item"] for k in res.get("kept_out") or [] if k.get("reason") in ("TIMING_UNKNOWN", "OBLIGATION_DATE_UNKNOWN")]
    if undated:                                                              # R03-19: an item kept out for unknown timing makes the dated predicate unsound
        return False, False, "undecidable: unknown timing kept out of the run: " + ", ".join(sorted(undated))
    if target is not None and target not in sts:
        return False, False, f"target {target} is not a listed obligation in the run"
    if not sts:
        return False, False, "no listed obligation"
    rel = {target: sts[target]} if target else sts
    und = {k: v for k, v in rel.items() if v not in DECIDED}
    if plan is not None and not und and any(v == "SHORT_WHEN_DUE" for v in rel.values()):
        from v9.delta import allocexact as AX
        conf = set(AX.confirmed_short(plan, res))
        und = {k: "SHORT_UNDER_TESTED_RULES_PAYABLE_BY_A_SPLIT" for k, v in rel.items() if v == "SHORT_WHEN_DUE" and k not in conf}
    if und and target is None and plan is not None:                          # R03-52 xd (XD-INV-03): a payment short under EVERY allocation (exact check,
        from v9.delta import allocexact as AX                                 # every tested same-day order) decides "every listed payment paid" as not met,
        if AX.jointly_short(plan, res) is not None:                          # whatever another payment's allocation-dependent state: no split satisfies
            return True, False, ""                                           # the predicate, so DOES_NOT_MEET is sound (R03-51 stopped the search here);
                                                                             # XD-JOINT-07: also when each payment alone is payable but not all together
    if und:
        return False, False, "undecidable: " + ", ".join(f"{k}={v}" for k, v in sorted(und.items()))
    return True, all(v == "PAID" for v in rel.values()), ""


def _first_unmet(res):
    s0 = (res.get("scenarios") or [{}])[0].get("outcomes") or {}
    for x in s0.get("obligations") or []:
        if x["state"] != "PAID":
            return {"id": x["id"], "date": x["date"], "due": x["due"], "paid": x["paid"], "unpaid": x["unpaid"]}
    return None


def _row(x, res, decided, meets, why, reused=False):
    s0 = (res.get("scenarios") or [{}])[0].get("outcomes") or {}
    ends = sorted({s_["outcomes"]["end_cash"] for s_ in res.get("scenarios") or []}) if res.get("scenarios") else []
    return {"value": str(x), "status": ("MEETS" if meets else "DOES_NOT_MEET") if decided else "INVALID", "why": why or None, "reused_baseline": reused,
            "engine_state": res["state"], "first_unmet": _first_unmet(res) if decided else None, "end_cash": ends[0] if len(ends) == 1 else None,
            "end_cash_by_scenario": None if len(ends) <= 1 else {s_["name"]: s_["outcomes"]["end_cash"] for s_ in res["scenarios"]},
            "unpaid_total": s0.get("unpaid_total"), "result_digest": res["result_digest"]}


def _with(plan, rid, x):
    p2 = copy.deepcopy(plan)
    for r_ in p2["receipts"]:
        if r_["id"] == rid:
            r_["amount"] = str(x)
    return p2


def ctx_digest(context_states) -> str:
    return w.digest([{k: c.get(k) for k in ("item", "ref", "state")} for c in context_states or []])


def inverse(plan: dict, receipt: str, lo, hi, cap, *, target: str | None = None, context_states: list | None = None, should_stop=None, run=None, values=None, lang: str = "en", step=None) -> dict:
    """The bounded inverse. Writes nothing. `context_states` are the current typed source-context results (citectx.plan_context_states);
    any state other than SUPPORTED makes the request INVALID_CANDIDATE (an unresolved source is not searched around).
    `run` is the forward engine (tests may count calls); `should_stop` models an external interruption."""
    run = run or (lambda p: F.run(p))
    plan = {k: v for k, v in plan.items() if k != "options"}
    hdr = {"schema": SCHEMA, "plan_digest": None, "variable": {"collection": "receipts", "id": receipt, "field": "amount"}, "target": target or "ALL_LISTED",
           "predicate": ("target obligation " + target if target else "every listed obligation") + " PAID when due in every tested scenario (existing recovery predicate; dated engine result, not ending cash)",
           "limits": list(LIMITS), "forward_runs": 0, "source_contexts": list(context_states or []), "source_state_digest": ctx_digest(context_states)}
    listed = values is not None and (not isinstance(values, str) or values.strip() != ""); stepped = str(step or "").strip() not in ("", "1")
    try:
        if stepped:
            if listed:
                raise DeltaRefusal("INVERSE_DOMAIN", "give either a step or a list of values, not both")
            dom = step_domain(plan, lo, hi, step); C = _int(cap, "evaluation cap"); seq = dom["values"]; dom = {k: v for k, v in dom.items() if k != "values"}
        elif listed:                                                           # R03-28 W02: a declared finite list (any spacing)
            if str(lo if lo is not None else "").strip() or str(hi if hi is not None else "").strip():
                raise DeltaRefusal("INVERSE_DOMAIN", "give either a range (lower and upper bound) or a list of values, not both")
            dom = canonical_domain(values, lang); C = _int(cap, "evaluation cap")
            seq = dom["values"]
        else:
            L, U, C = _int(lo, "lower bound"), _int(hi, "upper bound"), _int(cap, "evaluation cap")
            if L > U:
                raise DeltaRefusal("INVERSE_BOUNDS", f"lower bound {L} exceeds upper bound {U}")
            if U - L + 1 > MAX_DOMAIN:
                raise DeltaRefusal("INVERSE_BOUNDS", f"the domain {L}..{U} has {U - L + 1} values; at most {MAX_DOMAIN}")
            seq = range(L, U + 1)
        if not 1 <= C <= MAX_CAP:
            raise DeltaRefusal("INVERSE_BOUNDS", f"the evaluation cap must be a positive whole number of at most {MAX_CAP}")
    except DeltaRefusal as exc:
        return hdr | ({"schema": STEP_SCHEMA if stepped else LIST_SCHEMA} if listed or stepped else {}) | _invalid("INVALID_DOMAIN" if exc.code == "INVERSE_DOMAIN" else "INVALID_REQUEST", str(exc), tested=[], untested=None)
    if stepped:
        hdr |= {"schema": STEP_SCHEMA, "domain": dom, "cap": C}; L, U = seq[0], seq[-1]
    elif listed:
        hdr |= {"schema": LIST_SCHEMA, "domain": dom, "cap": C}
        L, U = seq[0], seq[-1]
    else:
        hdr |= {"domain": {"lower": L, "upper": U, "size": U - L + 1}, "cap": C}
    S_ = dom["step"] if stepped else "1"                                        # R03-42 we: range statements name the permitted step (an amount between two steps was never evaluated)
    rest = lambda i: (list(seq[i:]) if listed else [seq[i], U]) if i < len(seq) else None       # what was not evaluated, from position i
    allx = (lambda: list(seq)) if listed else (lambda: [L, U])
    try:
        F.validate(plan); hdr["plan_digest"] = F.digest(plan)
    except DeltaRefusal as exc:
        return hdr | _invalid("INVALID_BASELINE", f"{exc.code}: {exc}", tested=[], untested=allx())
    rec, bad = _receipt_check(plan, receipt)
    if bad:
        return hdr | _invalid(bad[0], bad[1], tested=[], untested=allx())
    unsupported = [c for c in context_states or [] if c.get("state") != "SUPPORTED"]
    if unsupported:
        return hdr | _invalid("SOURCE_CONTEXT_NOT_SUPPORTED", "; ".join(f"{c.get('item')}: {c.get('state')}" for c in unsupported), tested=[], untested=allx())
    base_amt = F._amount_in_plan(plan, rec)
    hdr["baseline_amount"] = F.fs(base_amt)
    try:
        r0 = run(plan); hdr["forward_runs"] += 1
    except DeltaRefusal as exc:
        return hdr | _invalid("INVALID_BASELINE", f"{exc.code}: {exc}", tested=[], untested=allx())
    dec0, meets0, why0 = _judge(r0, target, plan)
    hdr["baseline"] = _row(F.fs(base_amt), r0, dec0, meets0, why0)
    if not dec0:
        return hdr | _invalid("INVALID_BASELINE" if r0["state"] != "COMPUTED" else "PREDICATE_UNDECIDABLE", why0, tested=[], untested=allx())
    if meets0:
        return hdr | {"outcome": "ALREADY_SATISFIED", "reason": None, "tested": [], "untested": None, "searched": False,
                      "statement": f"the unchanged plan already satisfies the target with {receipt} = {F.fs(base_amt)}; no search was run and no smallest amount is claimed"}
    tested = []
    for i, x in enumerate(seq):
        if len(tested) >= C:
            if listed:
                return hdr | {"outcome": "INCOMPLETE_AT_CAP", "reason": "CAP_REACHED", "tested": tested, "untested": rest(i), "evaluated": [int(t_["value"]) for t_ in tested],
                              "statement": f"none of the evaluated listed values {', '.join(t_['value'] for t_ in tested)} satisfies the target; {', '.join(str(v) for v in seq[i:])} were not evaluated (cap {C}); no conclusion about them and this is not a no-solution result"}
            return hdr | {"outcome": "INCOMPLETE_AT_CAP", "reason": "CAP_REACHED", "tested": tested, "untested": [x, U],
                          "statement": f"no permitted amount (step {S_}) in {L}..{tested[-1]['value']} satisfies the target; {x}..{U} were not evaluated (cap {C}); no conclusion about them"}
        if should_stop and should_stop():
            return hdr | _invalid("RUN_INTERRUPTED", f"stopped before evaluating {x} (not caused by the declared cap)", tested=tested, untested=rest(i))
        if w.q(x) == w.q(base_amt):
            res, reused = r0, True
        else:
            try:
                res = run(_with(plan, receipt, x)); hdr["forward_runs"] += 1; reused = False
            except DeltaRefusal as exc:
                tested.append({"value": str(x), "status": "INVALID", "why": f"{exc.code}: {exc}"})
                return hdr | _invalid("CANDIDATE_VALIDATION_FAILED", f"{x}: {exc.code}", tested=tested, untested=rest(i + 1))
        dec, meets, why = _judge(res, target, plan if reused else _with(plan, receipt, x))
        tested.append(_row(x, res, dec, meets, why, reused))
        if not dec:
            return hdr | _invalid("CANDIDATE_UNDECIDABLE", f"{x}: {why}", tested=tested, untested=rest(i + 1))
        if meets:
            fwd = {k: res[k] for k in ("state", "obligation_states", "result_digest")} | {"claim": res["claim"]}
            if listed:
                below = [t_["value"] for t_ in tested[:-1]]
                return hdr | {"outcome": "THRESHOLD_FOUND", "reason": "MINIMUM_AT_DOMAIN_BOUNDARY" if i == 0 else None, "threshold": str(x), "tested": tested, "untested": rest(i + 1),
                              "evaluated": [int(t_["value"]) for t_ in tested], "excluded": [], "forward_result": fwd,
                              "statement": (f"{receipt} = {x} is the smallest listed value that satisfies the target; every smaller listed value ({', '.join(below)}) was evaluated and failed; nothing is claimed for unlisted amounts" if i else
                                            f"{receipt} = {x}, the smallest listed value, satisfies the target; nothing is claimed below it or for unlisted amounts")}
            out = hdr | {"outcome": "THRESHOLD_FOUND", "reason": "MINIMUM_AT_DOMAIN_BOUNDARY" if i == 0 else None, "threshold": str(x), "tested": tested, "untested": [seq[i + 1], U] if i + 1 < len(seq) else None,
                         "forward_result": fwd,
                         "statement": (f"{receipt} = {x} is the first permitted amount (step {S_}) in {L}..{U} that satisfies the target; every permitted amount from {L} to {seq[i - 1]} was evaluated and failed; "
                                       f"amounts between two permitted amounts were not evaluated" if i else
                                       f"{receipt} = {x} (the lower bound) satisfies the target; nothing is claimed below {L} or between permitted amounts (step {S_})")}
            return out
    if listed:
        return hdr | {"outcome": "NO_SOLUTION", "reason": None, "tested": tested, "untested": None, "evaluated": [int(t_["value"]) for t_ in tested], "excluded": [],
                      "statement": f"every listed value ({', '.join(str(v) for v in seq)}) was evaluated and none satisfies the target; this says nothing about unlisted amounts"}
    return hdr | {"outcome": "NO_SOLUTION", "reason": None, "tested": tested, "untested": None,
                  "statement": f"every permitted amount (step {S_}) in {L}..{U} was evaluated and none satisfies the target; this says nothing about amounts between them or outside that domain"}


def token(plan_ref: dict, res: dict) -> str:
    """Binds a THRESHOLD_FOUND selection: source plan version, variable, bounds, cap, target, value, forward result and source states."""
    return w.digest({"schema": TOKEN_SCHEMA, "plan": {"id": plan_ref["id"], "revision": plan_ref["revision"]}, "plan_digest": res.get("plan_digest"), "variable": res["variable"],
                     "domain": res.get("domain"), "cap": res.get("cap"), "target": res["target"], "threshold": res.get("threshold"),
                     "result_digest": (res.get("forward_result") or {}).get("result_digest"), "source_state_digest": res["source_state_digest"]})


def draft_plan(plan: dict, plan_ref: dict, res: dict) -> dict:
    """The ordinary plan draft for a THRESHOLD_FOUND result. Its own forward run must reproduce the selected result."""
    if res.get("outcome") != "THRESHOLD_FOUND":
        raise DeltaRefusal("INVERSE_NOT_SAVABLE", f"only a THRESHOLD_FOUND result can be saved as a draft (this one is {res.get('outcome')}); nothing was made")
    base = {k: v for k, v in plan.items() if k != "options"}
    p2 = _with(base, res["variable"]["id"], res["threshold"])
    again = F.run(p2)
    if again["result_digest"] != res["forward_result"]["result_digest"]:
        raise DeltaRefusal("INVERSE_NOT_REPRODUCED", "the draft did not reproduce the selected result; nothing was made")
    p2["label"] = f"{plan.get('label') or 'Plan'} — {res['variable']['id']} = {res['threshold']} (inverse)"
    p2["derived_from"] = {"inverse": True, "from_record": {"id": plan_ref["id"], "revision": plan_ref["revision"]}, "variable": res["variable"], "baseline_amount": res.get("baseline_amount"),
                          "domain": res["domain"], "cap": res["cap"], "target": res["target"], "threshold": res["threshold"], "tested_result_digest": res["forward_result"]["result_digest"],
                          "source_state_digest": res["source_state_digest"], "from_plan_digest": res["plan_digest"]}
    if (res.get("domain") or {}).get("kind") == "STEP":                       # R03-37 W02
        p2["derived_from"] |= {"domain_semantics": STEP_SEMANTICS, "statement": res.get("statement")}
    if (res.get("domain") or {}).get("kind") == "LIST":                       # R03-28 W02: the list, what was evaluated and what was not
        p2["derived_from"] |= {"domain_semantics": LIST_SEMANTICS, "evaluated": res.get("evaluated"), "not_evaluated": res.get("untested") or [], "excluded": res.get("excluded") or [],
                               "statement": res.get("statement")}
    return p2


def save_draft(desk, plan_rec: dict, receipt, lo, hi, cap, *, target, value, inverse_token, preview_token, project, context_states, values=None, lang: str = "en", step=None) -> dict:
    """Explicit save of a selected THRESHOLD_FOUND proposal through the existing draft flow. Everything is recomputed against the
    CURRENT plan version and source states: a newer plan revision, a changed source state, another value or a stale token refuses."""
    from v9.delta import research as R
    latest = R.ResearchStore(desk.root).history(plan_rec["id"])[-1]
    if latest["revision"] != plan_rec["revision"]:
        raise DeltaRefusal("INVERSE_STALE", f"{plan_rec['id']} has a newer revision ({latest['revision']}) than the one searched ({plan_rec['revision']}); search again (nothing was saved)")
    base = F.plan_body(plan_rec)
    res = inverse(base, receipt, lo, hi, cap, target=target, context_states=context_states, values=values, lang=lang, step=step)
    if res["outcome"] != "THRESHOLD_FOUND" or res["threshold"] != str(value):
        raise DeltaRefusal("INVERSE_STALE", f"the search now gives {res['outcome']}" + (f" ({res.get('reason')})" if res.get("reason") else "") + "; nothing was saved")
    if token({"id": plan_rec["id"], "revision": plan_rec["revision"]}, res) != inverse_token:
        raise DeltaRefusal("INVERSE_STALE", "the plan, its source states or the search request changed since the result was shown; search again (nothing was saved)")
    p2 = draft_plan(base, plan_rec, res)
    return F.save(desk, p2, preview_token, project=project, name=p2["label"])


# ---------------------------------------------------------------- R03-44 yd (YD-FINV-CAUSE-01): why an evaluation is not decidable, in the customer's terms
CAUSE_TXT = {"en": {"ALLOCATION": "{oid}: depends on which eligible cash pays first (most restricted or least restricted cash first), not on the same-day order.",
                    "ORDER": "{oid}: depends on the same-day order of receipts and payments (no order is stated).",
                    "PLACEMENT": "{oid}: depends on whether transfers happen before or after the day’s payments.",
                    "OTHER": "{oid}: the tested scenarios give different results ({state}).",
                    "stop": "The bounded inverse searches only when the target’s result is the same in every tested scenario, so it stopped here and reports no amount. Resolve the dependence first (the document that states it, or a plan that states it as an assumption); nothing was saved."},
             "fr": {"ALLOCATION": "{oid}\u00a0: dépend de la trésorerie admissible utilisée en premier (la plus restreinte ou la moins restreinte), pas de l’ordre le même jour.",
                    "ORDER": "{oid}\u00a0: dépend de l’ordre, le même jour, des encaissements et des paiements (aucun ordre n’est indiqué).",
                    "PLACEMENT": "{oid}\u00a0: dépend de la place des transferts, avant ou après les paiements du jour.",
                    "OTHER": "{oid}\u00a0: les scénarios testés donnent des résultats différents ({state}).",
                    "stop": "L’inverse borné ne cherche que si le résultat de la cible est le même dans chaque scénario testé\u00a0; il s’est donc arrêté ici et n’indique aucun montant. Levez d’abord cette dépendance (le document qui l’indique, ou un plan qui l’indique comme hypothèse)\u00a0; rien n’a été enregistré."}}


def cause_lines(plan: dict, res: dict, lang: str = "en") -> list:
    """R03-44 yd: for an undecidable baseline or candidate, which tested dimension decides the target (fcontrol.depends_on), as customer
    sentences. Reads the plan and re-runs the unchanged engine; the inverse result and its reason codes are not changed."""
    if res.get("reason") not in ("PREDICATE_UNDECIDABLE", "CANDIDATE_UNDECIDABLE"):
        return []
    from v9.delta import fcontrol as FC
    L = "fr" if lang == "fr" else "en"; x = CAUSE_TXT[L]
    p = {k: v for k, v in plan.items() if k != "options"}
    if res["reason"] == "CANDIDATE_UNDECIDABLE" and res.get("tested"):
        p = _with(p, res["variable"]["id"], res["tested"][-1]["value"])
    try:
        r0 = F.run(p)
    except DeltaRefusal:
        return []
    tgt = None if res.get("target") in (None, "ALL_LISTED") else res["target"]
    sts = r0.get("obligation_states") or {}
    out = []
    for oid, st_ in sorted(sts.items()):
        if (tgt and oid != tgt) or st_ in DECIDED:
            continue
        dims = FC.depends_on(r0, oid)
        keys = [d for d in ("ALLOCATION", "ORDER", "PLACEMENT") if d in dims] or ["OTHER"]
        out += [x[k].format(oid=oid, state=st_) for k in keys]
    return out + [x["stop"]] if out else []



REFINE_MAX = 64          # R03-52 xd (LIM-28): at most this many extra runs on untested whole-amount pairs inside the tested ranges


def _count_below(a, b, c, d, bound):
    """Whole pairs (x, y) with a <= x <= b, c <= y <= d and x + y < bound (bound None = no bound), in closed form (never enumerated)."""
    if bound is None:
        return (b - a + 1) * (d - c + 1)
    T = bound - 1 - c                                                          # y - c <= T - x, i.e. per x: clamp(T - x + 1, 0, d - c + 1)
    w = d - c + 1
    lo_full, hi_full = a, min(b, T - (w - 1))                                  # x with T - x + 1 >= w: a full column
    n = w * max(0, hi_full - lo_full + 1)
    lo, hi = max(a, hi_full + 1), min(b, T)                                    # partial columns: T - x + 1 from (T - lo + 1) down to (T - hi + 1)
    if hi >= lo:
        n += ((T - lo + 1) + (T - hi + 1)) * (hi - lo + 1) // 2
    return n


def _refine_candidates(a, b, c, d, bound, tested, limit):
    """Untested whole pairs inside [a,b] x [c,d] with x + y < bound, closest lower totals first (larger totals are likelier to cover), then
    the first receipt ascending; at most `limit`. Deterministic; the tested set has at most 64 points, so this stops quickly."""
    out, t = [], (b + d) if bound is None else min(bound - 1, b + d)
    while t >= a + c and len(out) < limit:
        for x in range(max(a, t - d), min(b, t - c) + 1):
            if (x, t - x) not in tested:
                out.append((x, t - x))
                if len(out) >= limit:
                    break
        t -= 1
    return out


def _pair_analysis(rows, xs, ys, dx, dy, ev):
    """R03-52 xd (LIM-28, MASTER §7): what a bounded two-variable inverse can truthfully say. Ties at the lowest tested total; covering
    regions connected in the tested grid (neighbours = adjacent listed amounts); non-monotone witnesses (a covering pair and a pair with
    each amount at least as large that does not cover, amounts ordered ascending); a bounded refinement of untested whole-amount pairs
    inside the tested ranges. No claim is made beyond the tested ranges."""
    st = {(r["left"], r["right"]): r["state"] for r in rows}
    complete = all(v != "UNDECIDED" for v in st.values())
    paid = sorted(k for k, v in st.items() if v == "PAID")
    m = min((x + y for x, y in paid), default=None)
    ties = [{"left": x, "right": y, "total": x + y} for x, y in paid if complete and x + y == m]
    ix, iy = {v: i for i, v in enumerate(xs)}, {v: i for i, v in enumerate(ys)}
    seen, regions = set(), []
    for k in paid:
        if k in seen:
            continue
        comp, todo = [], [k]; seen.add(k)
        while todo:
            x, y = todo.pop(); comp.append((x, y))
            for i, j in ((ix[x] + 1, iy[y]), (ix[x] - 1, iy[y]), (ix[x], iy[y] + 1), (ix[x], iy[y] - 1)):
                if 0 <= i < len(xs) and 0 <= j < len(ys) and st.get((xs[i], ys[j])) == "PAID" and (xs[i], ys[j]) not in seen:
                    seen.add((xs[i], ys[j])); todo.append((xs[i], ys[j]))
        comp.sort()
        regions.append({"cells": [list(c) for c in comp], "lowest_total": min(x + y for x, y in comp)})
    nonmono = [{"covers": [x, y], "fails": [u, v]} for x, y in paid for (u, v), s_ in sorted(st.items())
               if s_ == "SHORT" and u >= x and v >= y][:8]
    a, b, c, d = xs[0], xs[-1], ys[0], ys[-1]
    tested = {"left": {"count": len(xs), "low": a, "high": b, "duplicates_removed": dx},
              "right": {"count": len(ys), "low": c, "high": d, "duplicates_removed": dy}, "pairs": len(rows)}
    if not complete:
        return {"tested": tested, "ties": [], "regions": regions, "non_monotone": nonmono, "claim": "NONE_UNDECIDED_RESULTS",
                "refine": {"status": "NOT_APPLICABLE", "candidates": None, "evaluated": 0, "counterexample": None, "undecided": 0}}
    n = _count_below(a, b, c, d, m) - sum(1 for x, y in st if m is None or x + y < m)
    cands = _refine_candidates(a, b, c, d, m, set(st), min(REFINE_MAX, n))
    ce, und = None, 0
    for x, y in cands:
        s_ = ev(x, y)
        if s_ == "PAID":
            ce = {"left": x, "right": y, "total": x + y}; break
        und += s_ == "UNDECIDED"
    ev_n = (cands.index((ce["left"], ce["right"])) + 1) if ce else len(cands)
    status = "COUNTEREXAMPLE_FOUND" if ce else ("PROVEN" if ev_n == n and not und else "NOT_EXHAUSTED")
    claim = ("LOWEST" if m is not None else "NONE") + ("_FOR_WHOLE_AMOUNTS_WITHIN_TESTED_RANGES" if status == "PROVEN" else "_AMONG_TESTED_PAIRS_ONLY")
    return {"tested": tested, "ties": ties, "regions": regions, "non_monotone": nonmono, "claim": claim,
            "refine": {"status": status, "candidates": n, "evaluated": ev_n, "counterexample": ce, "undecided": und, "order": "closest lower total first, then receipt 1 ascending", "max_runs": REFINE_MAX}}


def paired_receipts(plan, left, right, left_values, right_values, *, context_states, lang="en", evaluate=None):
    """Evaluate an explicit grid of two assumed receipts. No interpolation or persistence. R03-52 xd (LIM-28): plus `analysis` (ties,
    regions, non-monotone witnesses, bounded refinement inside the tested ranges). `evaluate(trial, x, y) -> (state, digest)` is a test seam."""
    body = {k: v for k, v in plan.items() if k != "options"}
    F.validate(body)
    if left == right:
        raise DeltaRefusal("PAIR_SAME", "choose different receipts")
    for key in (left, right):
        _, bad = _receipt_check(body, key)
        if bad:
            raise DeltaRefusal("PAIR_RECEIPT", bad[0])
    if context_states is None or any(x.get("state") != "SUPPORTED" for x in context_states):
        raise DeltaRefusal("PAIR_SOURCE", "source support is missing")
    for v in (left_values, right_values):
        if any(len(token) > 18 for token in parse_values(v, lang)):
            raise DeltaRefusal("INVERSE_DOMAIN", "at most 18 digits per amount")
    (xs, dx), (ys, dy) = ((c_["values"], c_["duplicates_removed"]) for c_ in (canonical_domain(v, lang) for v in (left_values, right_values)))
    if len(xs) * len(ys) > 64:
        raise DeltaRefusal("PAIR_LIMIT", "64 pairs maximum")

    def one(x, y):
        trial = _with(_with(body, left, x), right, y)
        if evaluate is not None:
            return evaluate(trial, x, y)
        result = F.run(trial)
        decided, paid, _ = _judge(result, None, trial)
        return ("PAID" if paid else "SHORT") if decided else "UNDECIDED", result["result_digest"]
    rows = []
    for x in xs:
        for y in ys:
            state, dg = one(x, y)
            rows.append({"left": x, "right": y, "total": x + y, "state": state, "digest": dg})
    eligible = [r["total"] for r in rows if r["state"] == "PAID"]
    complete = all(r["state"] != "UNDECIDED" for r in rows)
    return {"rows": rows, "complete": complete, "minimum": min(eligible) if eligible and complete else None,
            "unit": body["money_unit"], "left": left, "right": right, "plan_digest": F.digest(body),
            "analysis": _pair_analysis(rows, xs, ys, dx, dy, lambda x, y: one(x, y)[0])}
