"""R03-43 xr: hidden financial risks found automatically in what a project or company already holds (read-only; nothing saved).

A risk scan READS the existing engines and states what they already computed, with its dated basis, the evidence it rests on, the
condition that would clear it and the next document to check. It never re-derives a financial result a second way:
  * funding plans      -> fplan.run (+ fcontrol.controlling for the first unmet payment and why), the same engine rerun with ONE
                          stated inflow removed (financing dependence / relied-on release), financing.ownership for dilution ratios;
  * payment calendars  -> paycal.run (first failure, items not simulated), fxdisclose.summary (quotation not declared);
  * thesis questions   -> thesis.evaluate (status, period value, threshold), qinverse.solve over the question's own declared
                          ranges (least change, or the shortfall left at a stated bound), priority.analyse_thesis (which open
                          question can change the answer and which only moves a margin).
Nothing here is stored, nothing changes a record, result or digest, and no new saved format exists: the scan is computed at read
time and labelled with the time and build that computed it. A finding is never a recommendation to buy, sell or hold; the wording
is factual and conditional.

Severity is a stated rule, not a score:
  HIGH    the computed base result has a listed payment (or a period) that is not covered when due in every tested scenario,
          or the amount needed lies beyond a bound the user stated;
  MEDIUM  the base result is not determined, or turns into an unmet payment if ONE stated condition changes
          (an undated item, an assumed financing, a hypothetical release, a conditional draw, a blocked conversion, an unconverted
          currency, obligations inside the horizon above usable cash plus undrawn availability, one open question);
  INFO    a fact to verify that does not change the base result (a determinate share issue, a paid redemption, an unsourced input)."""
from __future__ import annotations

import copy
import datetime
from decimal import Decimal as D
from fractions import Fraction

from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.risk-scan/1"               # derived at read time: never saved, never part of a record or digest
SEVERITIES = ("HIGH", "MEDIUM", "INFO")
CODES = ("RUNWAY_BELOW_HORIZON", "FIRST_UNMET_PAYMENT", "FLOOR_BREACH", "RESTRICTED_CASH_COUNTED_AS_USABLE", "MATURITY_WALL", "UNDRAWN_FACILITY_CONDITIONAL",
         "PUT_OR_ACCELERATION_DATE", "DILUTION_OVERHANG", "FINANCING_DEPENDENCE", "FX_QUOTATION_CONFLICT", "UNDATED_INPUT_DECIDES", "STALE_OR_UNSOURCED_INPUT",
         "SINGLE_ASSUMPTION_CONTROLS",
         "CASH_PER_SHARE_BELOW_THRESHOLD", "RESULT_NOT_DETERMINED",        # R03-44 yb: per-share questions; a saved input the engines cannot compute
         "CASH_PER_SHARE_DETERIORATION", "MATERIAL_EVIDENCE_CHANGE", "CONFLICTING_SAVED_ASSUMPTIONS")   # R03-45 zb: order §10A / §10B / §10C
# R03-44 yb: what KIND of statement a finding is (order §06). Never a probability.
#   OBSERVED      the computed result of the saved inputs shows it (in every tested order or allocation);
#   POTENTIAL     it happens only if one stated condition turns out a certain way (an order, an allocation, a conditional draw, a stated-input rule);
#   HYPOTHETICAL  a stress result: the same engine rerun with one stated item removed or one open question answered, or a draft financing alternative;
#   INCOMPLETE    the answer cannot be determined from what is saved (a missing date, term, source, rate, scale or a superseded input).
CLASSES = ("OBSERVED", "POTENTIAL", "HYPOTHETICAL", "INCOMPLETE")
SEVERITY_RULE = {
    "RUNWAY_BELOW_HORIZON": "HIGH: the first unmet payment is a failed obligation in every tested scenario and falls on or before the horizon end",
    "FIRST_UNMET_PAYMENT": "HIGH when the engine classifies it FAILED_OBLIGATION (or a thesis period value is below zero); MEDIUM when it is ORDER_DEPENDENT or ALLOCATION_DEPENDENT (which eligible cash pays first; the dependency is stated, no unpaid amount is asserted) or a calendar result depends on same-day order",
    "FLOOR_BREACH": "HIGH: a period value is at or above zero but below the stated floor (threshold above zero)",
    "RESTRICTED_CASH_COUNTED_AS_USABLE": "MEDIUM: cash was held when a payment fell short but may not pay its use, or a payment is covered only through a release whose basis is hypothetical or unknown",
    "MATURITY_WALL": "MEDIUM: listed obligations dated on or before the horizon end exceed opening unrestricted cash plus undrawn availability of facilities open at the opening date",
    "UNDRAWN_FACILITY_CONDITIONAL": "MEDIUM: a draw is kept out of the run (expected close not selected, facility expired or availability not confirmed), counted only under an assumed timing, or a draft financing alternative's stated conditions are not all met",
    "PUT_OR_ACCELERATION_DATE": "HIGH when the redemption, put or maturity is not paid when due (or a thesis with a separate put fails); INFO when it is paid, or when it is a date of a draft financing alternative that no calendar run includes",
    "DILUTION_OVERHANG": "MEDIUM when a conversion or issue is blocked (share count UNDETERMINED) or exceeds the stated authorized shares, or when saved warrant or conversion terms leave a total not determined or state no maximum number of shares; INFO when shares are issued under stated terms",
    "FINANCING_DEPENDENCE": "MEDIUM: every listed payment is paid, but removing ONE draw or equity issue leaves a listed payment unpaid; or a payment already fails and removing ONE draw or equity issue leaves another listed payment unpaid as well",
    "FX_QUOTATION_CONFLICT": "MEDIUM: an item in another currency is not converted, a calendar rate's quotation is not declared by its format, or a calendar account in another currency is counted unconverted",
    "UNDATED_INPUT_DECIDES": "MEDIUM: a payment is short under the dated items while an item of unknown date is left out (the engine classifies it UNKNOWN_INPUT)",
    "STALE_OR_UNSOURCED_INPUT": "MEDIUM when a cited source context is stale, conflicting, changed or missing and the claim names it, when a project pins a version of a calendar or question that a later saved version replaces, or when a saved financing comparison is stale; INFO for an input of unknown origin",
    "SINGLE_ASSUMPTION_CONTROLS": "MEDIUM: one open question of a thesis changes its status (holds / fails) between its stated candidate answers",
    "CASH_PER_SHARE_BELOW_THRESHOLD": "HIGH: a per-share question's cash per share at the end of its period, on the share count of that period end (new shares included), is below the stated threshold",
    "RESULT_NOT_DETERMINED": "MEDIUM: a saved plan, question or financing alternative cannot be computed or answered from what is saved (the engine names what is missing or invalid); the other checks of that item may not have run",
    # R03-45 zb (order §10A/§10B/§10C)
    "CASH_PER_SHARE_DETERIORATION": "MEDIUM: in one saved per-share question, cash per share at a period end is lower than at the previous period end of the same case and scenario (compatible observations only: same issuer, currency, units, cash and share definitions, dilution assumptions, case version and cutoff)",
    "MATERIAL_EVIDENCE_CHANGE": "MEDIUM when an ingested filing or document revision changed the inputs of a saved question that this project still reads at the earlier version, or changed the question's answer (holds / fails); INFO when it changed inputs or a margin but not the answer, and the revised version is the one read",
    "CONFLICTING_SAVED_ASSUMPTIONS": "MEDIUM when two related saved items state different values for the same identified item and nothing records one as an alternative of the other (an unintended contradiction); INFO when a recorded derivation or two values both stated as assumptions make it an intended alternative, or the intent is not recorded",
}
MAX_COUNTERFACTUALS = 24                    # R03-44 yb: was 8; the bound is stated on the page with the items not checked
MAX_AXES = 4
# R03-44 yb: the checks each saved item goes through (stated on the page; an empty list is never "no risk")
PLAN_CHECKS = ("FIRST_UNMET_PAYMENT", "RUNWAY_BELOW_HORIZON", "UNDATED_INPUT_DECIDES", "RESTRICTED_CASH_COUNTED_AS_USABLE", "MATURITY_WALL", "UNDRAWN_FACILITY_CONDITIONAL", "PUT_OR_ACCELERATION_DATE",
               "DILUTION_OVERHANG", "FX_QUOTATION_CONFLICT", "STALE_OR_UNSOURCED_INPUT", "FINANCING_DEPENDENCE", "RESULT_NOT_DETERMINED")
CALENDAR_CHECKS = ("FIRST_UNMET_PAYMENT", "UNDATED_INPUT_DECIDES", "FX_QUOTATION_CONFLICT")
THESIS_CHECKS = {"funds_cover": ("FIRST_UNMET_PAYMENT", "FLOOR_BREACH", "PUT_OR_ACCELERATION_DATE", "SINGLE_ASSUMPTION_CONTROLS", "RESULT_NOT_DETERMINED"),
                 "cash_per_share": ("CASH_PER_SHARE_BELOW_THRESHOLD", "CASH_PER_SHARE_DETERIORATION", "PUT_OR_ACCELERATION_DATE", "SINGLE_ASSUMPTION_CONTROLS", "RESULT_NOT_DETERMINED")}
FINANCING_CHECKS = ("DILUTION_OVERHANG", "PUT_OR_ACCELERATION_DATE", "UNDRAWN_FACILITY_CONDITIONAL", "RESULT_NOT_DETERMINED")
# what no check here covers (always stated, EN/FR words in riskscan_view.NOT_RUN)
NOT_RUN_ALWAYS = ("ACCELERATION_CROSS_DEFAULT", "LIKELIHOOD", "ALTERNATIVE_PAYMENT_EFFECT")
SEV_ORDER = {s_: n for n, s_ in enumerate(SEVERITIES)}


def _f(v) -> str | None:
    if v is None:
        return None
    if isinstance(v, Fraction):
        return str(v.numerator) if v.denominator == 1 else f"{v.numerator}/{v.denominator}"
    v = D(str(v))
    return format(v.normalize(), "f") if v != 0 else "0"


def _dmax(vals):
    xs = [D(str(v)) for v in vals if v not in (None, "")]
    return max(xs) if xs else None


def _prev_day(d: str | None) -> str | None:
    try:
        return (datetime.date.fromisoformat(d) - datetime.timedelta(days=1)).isoformat()
    except (TypeError, ValueError):
        return None


def _evidence(*items) -> dict:
    """What the decisive inputs rest on: SOURCE items with their reference, otherwise NOT_EVIDENCED with the stated origin."""
    cited, not_ev = [], []
    for it in items:
        if not isinstance(it, dict) or not it:                                     # R03-44 yb (YB-D02): an empty or unnamed input was listed as "None"
            continue
        ident = it.get("id") or it.get("key") or it.get("_name") or it.get("label") or it.get("path") or "—"
        if it.get("origin") == "SOURCE" and it.get("ref"):
            cited.append({"item": ident, "ref": it["ref"]})
        else:
            not_ev.append({"item": ident, "origin": it.get("origin") or "UNKNOWN"})
    return {"state": "CITED" if cited and not not_ev else ("PARTLY_CITED" if cited else "NOT_EVIDENCED"), "cited": cited, "not_evidenced": not_ev}


def class_of(code, severity, source, basis) -> str:
    """R03-44 yb: OBSERVED / POTENTIAL / HYPOTHETICAL / INCOMPLETE (see CLASSES). A stated rule, never a probability."""
    b = basis or {}; alt = (source or {}).get("kind") == "FINANCING"
    if (source or {}).get("kind") == "DEBT_TERMS":                            # R03-48 wf: a reading of terms typed for it (never saved)
        return "HYPOTHETICAL"
    if (source or {}).get("kind") == "SAVED_DEBT_TERMS":                      # R03-49 wd: terms saved with the plan (NOTE plan-financing-terms/1)
        if b.get("reading") == "DATED":                                        # follows from the dated terms as saved, no assumed event
            return "POTENTIAL"
        if b.get("reading") == "DILUTION_TERMS":                               # R03-51 xd: a blocked total is incomplete; no maximum is potential;
            return "INCOMPLETE" if b.get("state") == "UNDETERMINED" else ("POTENTIAL" if b.get("trigger") == "NO_SHARE_MAXIMUM" else "HYPOTHETICAL")   # a listed price is a scenario
        return "INCOMPLETE" if b.get("reading") in ("UNSUPPORTED_TERMS", "TERMS_ON_OTHER_VERSION") else "HYPOTHETICAL"
    if code == "CASH_PER_SHARE_DETERIORATION":                                 # R03-45 zb: computed from the saved case and scenario
        return "OBSERVED"
    if code == "MATERIAL_EVIDENCE_CHANGE":                                     # the project still reads the earlier version: what it states is not current
        return "INCOMPLETE" if b.get("reads") == "EARLIER_VERSION" else "OBSERVED"
    if code == "CONFLICTING_SAVED_ASSUMPTIONS":                                # never a choice between the two values
        return "HYPOTHETICAL" if b.get("intent") == "INTENDED_ALTERNATIVE" else "INCOMPLETE"
    if code in ("FX_QUOTATION_CONFLICT", "UNDATED_INPUT_DECIDES", "STALE_OR_UNSOURCED_INPUT", "RESULT_NOT_DETERMINED"):
        return "INCOMPLETE"
    if code in ("FINANCING_DEPENDENCE", "SINGLE_ASSUMPTION_CONTROLS"):
        return "HYPOTHETICAL"
    if code in ("MATURITY_WALL", "UNDRAWN_FACILITY_CONDITIONAL"):
        return "POTENTIAL"
    if code == "DILUTION_OVERHANG":
        if b.get("state") == "POTENTIAL":                                      # R03-48 wf: shares that a conversion COULD create; never counted as issued
            return "POTENTIAL"
        return "INCOMPLETE" if b.get("state") == "UNDETERMINED" else ("HYPOTHETICAL" if alt else "OBSERVED")
    if code == "PUT_OR_ACCELERATION_DATE":
        return "HYPOTHETICAL" if alt else ("OBSERVED" if severity == "HIGH" else "POTENTIAL")
    if code in ("FIRST_UNMET_PAYMENT", "RESTRICTED_CASH_COUNTED_AS_USABLE") and (b.get("depends_on") == "TRANSFER_SOURCE" or b.get("classification") == "UNKNOWN_INPUT"):
        return "INCOMPLETE"                                                    # R03-44 lead (IR44-S1-03): the computed result is not a confirmed answer
    if code == "RESTRICTED_CASH_COUNTED_AS_USABLE" and b.get("trigger") == "RELEASE_RELIED_ON":
        return "HYPOTHETICAL"
    if code in ("RESTRICTED_CASH_COUNTED_AS_USABLE", "FIRST_UNMET_PAYMENT") and (b.get("classification") in ("ORDER_DEPENDENT", "ALLOCATION_DEPENDENT") or b.get("status") == "DEPENDS_ON_SAME_DAY_ORDER"):
        return "POTENTIAL"
    return "OBSERVED"


def finding(code, severity, source, basis, *, evidence=None, clears_if=None, next_action=None, proof=None) -> dict:
    assert code in CODES and severity in SEVERITIES
    return {"code": code, "severity": severity, "severity_rule": SEVERITY_RULE[code], "class": class_of(code, severity, source, basis), "source": source, "basis": basis,
            "evidence": evidence or {"state": "NOT_EVIDENCED", "cited": [], "not_evidenced": []},
            "clears_if": clears_if or {"kind": "UNKNOWN"}, "next_action": next_action or {"kind": "REVIEW_INPUTS"}, "proof": proof or {}}


def _cov(coverage, check, state, **kw):
    """R03-44 yb: one line of 'which checks ran, which were limited, which did not run' for the item being scanned."""
    if coverage is not None:
        coverage.setdefault("checks", []).append({"check": check, "state": state, **kw})


# ---------------------------------------------------------------- funding plans (fplan)
def _items(plan):
    out = {}
    for p in (plan.get("opening") or {}).get("pools") or []:
        out[p.get("key")] = p
    for coll in ("obligations", "receipts", "actions", "facilities", "instruments"):
        for x in plan.get(coll) or []:
            out[x.get("id")] = x
    return out


# R03-44 yz (IR44-S2-06/07/08): allow-lists, not lists of exceptions. A figure is stated as an unpaid amount only for a CONFIRMED answer;
# a rerun counts a payment as newly unpaid only when it is short in EVERY tested scenario. Every other class or state is a dependency.
CONFIRMED_CLASSES = ("FAILED_OBLIGATION",)
SHORT_IN_EVERY_SCENARIO = ("SHORT_WHEN_DUE",)


def _dependency(cls, controls) -> str:
    """What a not-confirmed answer depends on (machine code; worded EN/FR by riskscan_view)."""
    if cls == "ALLOCATION_DEPENDENT":
        return "ALLOCATION"
    if cls == "ORDER_DEPENDENT":
        return "SAME_DAY_ORDER"
    if controls.get("TIMING_DECIDES"):
        return "UNDATED_ITEM"
    if controls.get("TRANSFER_SOURCE_NOT_DECLARED"):
        return "TRANSFER_SOURCE"
    return "INPUT_UNKNOWN" if cls == "UNKNOWN_INPUT" else "NOT_DETERMINED"


def _held_unpaid(fu, cls, controls) -> dict:
    """R03-44 yz (IR44-S2-08): the held-cash finding states an unpaid figure only for a confirmed answer; otherwise the computed figure and
    what it depends on (the same rule as the first unmet payment)."""
    u_ = _f(_dmax([p_["unpaid"] for p_ in fu.get("by_scenario") or []] + [fu.get("day_shortfall")]))
    return {"unpaid": u_} if cls in CONFIRMED_CLASSES else {"unpaid": None, "unpaid_computed": u_, "depends_on": _dependency(cls, controls)}


def _first_unmet(res, plan):
    from v9.delta import fcontrol as FC
    ctl = FC.controlling(res, plan)
    return ctl, ctl.get("first_unmet"), ctl.get("classification")


def _all_paid(res) -> bool:
    sts = res.get("obligation_states") or {}
    return bool(res.get("scenarios")) and all(v == "PAID" for v in sts.values())


def scan_plan(plan: dict, *, context_states: list | None = None, source: dict | None = None, max_counterfactuals: int = MAX_COUNTERFACTUALS, coverage: dict | None = None,
              simultaneous_k: int = 1, max_evals: int | None = None) -> list:
    """Typed findings for ONE funding plan, read from fplan.run / fcontrol.controlling. Never stored. `coverage` (optional) receives which
    checks ran, which were limited and which did not run (R03-44 yb)."""
    from v9.delta import fplan as F
    source = dict(source or {"kind": "FUNDING_PLAN"})
    res = F.run(plan, context_states=context_states)
    unit = plan.get("money_unit"); its = _items(plan); out = []
    proof = {"route": "/project/funding", "params": {"plan": source.get("id"), "rev": source.get("rev")}} if source.get("id") else {}
    if res.get("state") in ("INVALID", "ORDERING_UNRESOLVED") or not res.get("scenarios"):
        # R03-44 yb (YB-D01): a plan the engine cannot compute was counted as "scanned" with no finding, so the page said no risk was found
        probs = [{"item": p_.get("action") or p_.get("item") or p_.get("id"), "code": p_.get("code"), "detail": p_.get("detail")} for p_ in res.get("problems") or []]
        if res.get("state") == "ORDERING_UNRESOLVED":
            probs += [{"item": k, "code": "ORDERING_UNRESOLVED", "detail": str(v)} for k, v in sorted((res.get("orders_excluded") or {}).items())]
        out.append(finding("RESULT_NOT_DETERMINED", "MEDIUM", source, {"engine": "fplan.run", "state": res.get("state") or "NOT_COMPUTED", "problems": probs, "unit": unit},
                           evidence=_evidence(*(its.get(p_["item"]) for p_ in probs)), clears_if={"kind": "PLAN_COMPUTES", "items": [p_["item"] for p_ in probs if p_.get("item")]},
                           next_action={"kind": "FIX_PLAN_INPUTS", "items": [p_["item"] for p_ in probs if p_.get("item")]}, proof=proof))
        _cov(coverage, "RESULT_NOT_DETERMINED", "RAN")
        for c_ in PLAN_CHECKS:
            if c_ != "RESULT_NOT_DETERMINED":
                _cov(coverage, c_, "NOT_RUN", why="PLAN_NOT_COMPUTED")
        return _stamp(out, company=plan.get("entity"), currency=plan.get("currency"), unit=unit)
    from v9.delta import fxsurface as FXS                                     # R03-49 wx: the plan's stated rates, carried into every finding
    fxc = FXS.context(plan, res)
    if FXS.withheld(fxc):                                                     # a rate is not usable: an item is out of the run, so no amount
        out.append(finding("FX_QUOTATION_CONFLICT", "MEDIUM", source, {"engine": "fplan.run (fx_blocked) + fxcarry", "plan_currency": res.get("currency"), "unit": unit,   # finding computed
                                                                        "items": [{"item": x["item"], "kind": x.get("kind"), "currency": x.get("currency"), "amount": x.get("amount"), "code": x["code"]} for x in fxc["blocked"]]},
                           evidence=_evidence(*(its.get(x["item"]) for x in fxc["blocked"])), clears_if={"kind": "RATE_STATED_ON_OR_BEFORE", "items": [x["item"] for x in fxc["blocked"]]},
                           next_action={"kind": "FIND_RATE_AND_QUOTATION", "currencies": sorted({x.get("currency") for x in fxc["blocked"]})}, proof=proof))
        out.append(finding("RESULT_NOT_DETERMINED", "MEDIUM", source, {"engine": "fplan.run + fxcarry", "state": "FX_RATE_NOT_USABLE", "unit": unit,
                                                                        "problems": [{"item": x["item"], "code": x["code"]} for x in fxc["blocked"]]},
                           evidence=_evidence(*(its.get(x["item"]) for x in fxc["blocked"])), clears_if={"kind": "PLAN_COMPUTES", "items": [x["item"] for x in fxc["blocked"]]},
                           next_action={"kind": "FIND_RATE_AND_QUOTATION", "items": [x["item"] for x in fxc["blocked"]]}, proof=proof))
        for c_ in PLAN_CHECKS:
            _cov(coverage, c_, "RAN" if c_ in ("RESULT_NOT_DETERMINED", "FX_QUOTATION_CONFLICT") else "NOT_RUN", **({} if c_ in ("RESULT_NOT_DETERMINED", "FX_QUOTATION_CONFLICT") else {"why": "FX_RATE_NOT_USABLE"}))
        for f_ in out:
            f_["basis"]["fx"] = fxc
        return _stamp(out, company=plan.get("entity"), currency=plan.get("currency"), unit=unit)
    for c_ in PLAN_CHECKS:
        if c_ != "FINANCING_DEPENDENCE":
            _cov(coverage, c_, "RAN")
    ctl, fu, cls = _first_unmet(res, plan)
    fx_policy = bool(fxc and fxc["policy_sensitive"])                         # R03-49 wx: the settlement rule decides a payment: stated, not a headline
    scope = res.get("scope") or {}; horizon = scope.get("horizon_end")
    controls = {c_["code"]: c_ for c_ in ctl.get("controls") or []}
    listed = res["scenarios"][0]["outcomes"]["obligations"]
    # FIRST_UNMET_PAYMENT / RUNWAY_BELOW_HORIZON
    if fu and cls in ("FAILED_OBLIGATION", "ORDER_DEPENDENT", "ALLOCATION_DEPENDENT"):     # R03-43 xf1 (IR43-S1-04): ALLOCATION_DEPENDENT was not reported
        unpaid = _dmax([p_["unpaid"] for p_ in fu.get("by_scenario") or []] + [fu.get("day_shortfall")])
        ob = its.get(fu["id"]) or its.get(str(fu["id"]).split(":")[0]) or {}       # R03-44 yb: "<instrument>:maturity" rests on the instrument
        use = ob.get("use") or next((o.get("use") for o in listed if o["id"] == fu["id"]), None)
        basis = {"engine": "fplan.run + fcontrol.controlling", "payment": fu["id"], "label": fu.get("label"), "date": fu.get("date"), "due": fu.get("due"), "unpaid": _f(unpaid),
                 "unpaid_by_scenario": [{"scenario": p_["scenario"], "paid": p_["paid"], "unpaid": p_["unpaid"]} for p_ in fu.get("by_scenario") or []],
                 "eligible_cash_when_due": (controls.get("ELIGIBLE_CASH_SHORT") or {}).get("eligible_cash_when_due"), "classification": cls, "unit": unit, "use": use}
        if cls == "ALLOCATION_DEPENDENT":                                     # the dependency is stated; no unconditional unpaid amount is asserted
            ba = (controls.get("WHICH_CASH_FIRST") or {}).get("by_allocation") or {}
            basis.update(unpaid=None, eligible_cash_when_due=None, depends_on="ALLOCATION", unpaid_at_most=_f(unpaid),
                         by_allocation={k: {"paid": v.get("paid"), "unpaid": v.get("unpaid")} for k, v in ba.items()})
        if cls == "FAILED_OBLIGATION" and unpaid is not None:                  # R03-52 xd (XD-UNPAID-RANGE): the tested rules' figure can exceed what
            from v9.delta import allocexact as AX                             # the best split of the eligible cash leaves unpaid: the exact minimum beside it
            if AX.multi_pool(plan, res):
                ck = AX.check(plan, res, upto=fu["id"])
                if ck["classification"] == AX.SHORT and AX._fr(ck["unpaid_at_least"]) < AX._fr(str(unpaid)):
                    basis["unpaid_at_least_any_allocation"] = ck["unpaid_at_least"]
        if cls in ("ALLOCATION_DEPENDENT", "ORDER_DEPENDENT"):                 # R03-52 xd (XD-JOINT-07): which payment is missed depends; that one is
            from v9.delta import allocexact as AX                             # missed may not: stated (exact check over every allocation and tested order)
            j = AX.jointly_short(plan, res)
            if j is not None:
                basis["unpaid_under_every_allocation_at_least"] = j
        nxt = controls.get("INFLOW_AFTER_DUE_DATE")
        na = ({"kind": "CONFIRM_INFLOW_DATE", "item": nxt["item"], "date": nxt["date"], "by": fu.get("date")} if nxt else {"kind": "CONFIRM_PAYMENT_TERMS", "item": fu["id"], "label": fu.get("label")})
        clears = ({"kind": "STATED_SAME_DAY_ORDER", "date": fu.get("date")} if cls == "ORDER_DEPENDENT" else {"kind": "MORE_ELIGIBLE_CASH_BY", "amount": _f(unpaid), "use": use, "date": fu.get("date"), "unit": unit})
        if fx_policy:
            basis.update(depends_on="FX_SETTLEMENT_POLICY", settlement_rule=fxc["settlement"])
        out.append(finding("FIRST_UNMET_PAYMENT", "HIGH" if cls == "FAILED_OBLIGATION" and not fx_policy else "MEDIUM", source, basis, evidence=_evidence(ob), clears_if=clears, next_action=na, proof=proof))
        if cls == "FAILED_OBLIGATION" and fu.get("date") and horizon and fu["date"] <= horizon and not fx_policy:
            cov = _prev_day(fu["date"])
            if scope.get("opening_as_of") and cov and cov < scope["opening_as_of"]:
                cov = None
            out.append(finding("RUNWAY_BELOW_HORIZON", "HIGH", source, {"engine": "fplan.run + fcontrol.controlling", "covered_through": cov, "horizon_end": horizon, "payment": fu["id"], "date": fu["date"], "unpaid": _f(unpaid), "unit": unit},
                               evidence=_evidence(ob), clears_if=clears, next_action=na, proof=proof))
    tsrc = controls.get("TRANSFER_SOURCE_NOT_DECLARED")                          # R03-44 yc (XR-D02): the first unpaid payment beside a transfer that was not
    if fu and cls == "UNKNOWN_INPUT" and tsrc and not controls.get("TIMING_DECIDES"):   # computed as stated: the dependency, not a confirmed unpaid amount
        ob = its.get(fu["id"]) or {}; unpaid = _dmax([p_["unpaid"] for p_ in fu.get("by_scenario") or []] + [fu.get("day_shortfall")])
        out.append(finding("FIRST_UNMET_PAYMENT", "MEDIUM", source, {"engine": "fplan.run + fcontrol.controlling (TRANSFER_SOURCE_NOT_DECLARED)", "payment": fu["id"], "label": fu.get("label"), "date": fu.get("date"), "due": fu.get("due"),
                                                                     "unpaid": None, "unpaid_computed": _f(unpaid), "depends_on": "TRANSFER_SOURCE", "transfers": [t_["id"] for t_ in tsrc["transfers"]], "classification": cls, "unit": unit},
                           evidence=_evidence(ob, *(its.get(t_["id"]) or {} for t_ in tsrc["transfers"])), clears_if={"kind": "TRANSFER_SOURCE_STATED", "items": [t_["id"] for t_ in tsrc["transfers"]]},
                           next_action={"kind": "FIND_RELEASE_CLAUSE", "items": [t_["id"] for t_ in tsrc["transfers"]]}, proof=proof))
    fxd = controls.get("FX_NOT_CONVERTED_DECIDES")                              # R03-52 xd (XF52-FX-BLOCKED-02): foreign cash left out (no usable rate)
    if fu and cls == "UNKNOWN_INPUT" and fxd and not tsrc and not controls.get("TIMING_DECIDES"):   # may pay the payment: named, never a confirmed failure
        ob = its.get(fu["id"]) or {}; unpaid = _dmax([p_["unpaid"] for p_ in fu.get("by_scenario") or []] + [fu.get("day_shortfall")])
        fxi = [{"item": x.get("item"), "kind": x.get("kind"), "code": x.get("code")} for x in fxd.get("items") or []]
        out.append(finding("FIRST_UNMET_PAYMENT", "MEDIUM", source, {"engine": "fplan.run + fcontrol.controlling (FX_NOT_CONVERTED_DECIDES)", "payment": fu["id"], "label": fu.get("label"), "date": fu.get("date"), "due": fu.get("due"),
                                                                     "unpaid": None, "unpaid_computed": _f(unpaid), "depends_on": "FX_NOT_CONVERTED", "fx_items": fxi, "classification": cls, "unit": unit},
                           evidence=_evidence(ob, *(its.get(x["item"]) or {} for x in fxi)), clears_if={"kind": "STATE_IN_PLAN_CURRENCY", "currency": res.get("currency") or plan.get("currency"), "items": [x["item"] for x in fxi]},
                           next_action={"kind": "FIND_RATE_AND_QUOTATION", "items": [x["item"] for x in fxi]}, proof=proof))
    # UNDATED_INPUT_DECIDES (fcontrol TIMING_DECIDES: the answer is UNKNOWN_INPUT)
    td = controls.get("TIMING_DECIDES")
    if td:
        unpaid = _dmax([p_["unpaid"] for p_ in (fu or {}).get("by_scenario") or []])
        out.append(finding("UNDATED_INPUT_DECIDES", "MEDIUM", source, {"engine": "fcontrol.controlling (TIMING_DECIDES)", "items": list(td["items"]), "payment": td["payment"], "date": (fu or {}).get("date"), "unpaid_dated": _f(unpaid), "unit": unit},
                           evidence=_evidence(*(its.get(i) for i in td["items"])), clears_if={"kind": "DATE_STATED", "items": list(td["items"])}, next_action={"kind": "FIND_DATE", "items": list(td["items"])}, proof=proof))
    # R03-45 zb (ZB-D01): an OBLIGATION whose date is not known is left out of every tested scenario (kept_out OBLIGATION_DATE_UNKNOWN; the
    # plan's claim is not shown). The scan said nothing about it, so a plan with only such a payment read "no finding". It is now stated:
    # whether it is covered is not determined (never "not due", never a zero).
    undated_obs = [k.get("item") for k in res.get("kept_out") or [] if k.get("reason") == "OBLIGATION_DATE_UNKNOWN" and k.get("item") not in set((td or {}).get("items") or [])]
    if undated_obs:
        out.append(finding("UNDATED_INPUT_DECIDES", "MEDIUM", source, {"engine": "fplan.run (kept_out OBLIGATION_DATE_UNKNOWN)", "trigger": "OBLIGATION_DATE_UNKNOWN", "items": undated_obs,
                                                                         "amounts": {i: (its.get(i) or {}).get("amount") for i in undated_obs}, "amount": _f(sum((D(str((its.get(i) or {}).get("amount"))) for i in undated_obs if (its.get(i) or {}).get("amount") not in (None, "")), D(0))) if all((its.get(i) or {}).get("amount") not in (None, "") for i in undated_obs) else None,
                                                                         "payment": undated_obs[0], "label": (its.get(undated_obs[0]) or {}).get("label"), "date": None, "unit": unit},
                           evidence=_evidence(*(its.get(i) for i in undated_obs)), clears_if={"kind": "DATE_STATED", "items": undated_obs}, next_action={"kind": "FIND_DATE", "items": undated_obs}, proof=proof))
    # RESTRICTED_CASH_COUNTED_AS_USABLE (held but not payable at the first unmet payment)
    ih = controls.get("INELIGIBLE_CASH_HELD")
    if ih and fu:
        out.append(finding("RESTRICTED_CASH_COUNTED_AS_USABLE", "MEDIUM", source, {"engine": "fcontrol.controlling (INELIGIBLE_CASH_HELD)", "payment": fu["id"], "date": fu.get("date"), "held_not_payable": ih["amount"], "uses": ih.get("uses"), **_held_unpaid(fu, cls, controls), "unit": unit, "trigger": "HELD_NOT_PAYABLE", "classification": cls},
                           evidence=_evidence(*[p for p in (plan.get("opening") or {}).get("pools") or [] if p.get("permitted_uses") != "ANY"]), clears_if={"kind": "RELEASE_TERMS", "uses": ih.get("uses")}, next_action={"kind": "FIND_RELEASE_CLAUSE", "uses": ih.get("uses")}, proof=proof))
    # a stated transfer (release) that moved less than stated in a tested scenario (e.g. its source account's uses were not stated)
    for t_ in res.get("transfers") or []:
        shorts = [D(str(r_.get("transfer_short"))) for s_ in res["scenarios"] for r_ in s_["outcomes"]["rows"] if r_["id"] == t_["id"] and r_.get("transfer_short") not in (None, "")]
        if shorts and max(shorts) > 0:
            moved = [D(str(r_.get("transfer_moved") or "0")) for s_ in res["scenarios"] for r_ in s_["outcomes"]["rows"] if r_["id"] == t_["id"]]
            out.append(finding("RESTRICTED_CASH_COUNTED_AS_USABLE", "MEDIUM", source, {"engine": "fplan.run (transfer rows)", "trigger": "RELEASE_MOVED_LESS", "item": t_["id"], "date": t_.get("date"), "stated": t_.get("amount"), "moved": _f(min(moved) if moved else None), "short": _f(max(shorts)),
                                                                                    "from": str(t_.get("from") or "").split("|", 1)[-1], "release_basis": t_.get("release_basis"), "unit": unit},
                               evidence=_evidence(its.get(t_["id"]) or {}), clears_if={"kind": "TRANSFER_SOURCE_STATED", "item": t_["id"]}, next_action={"kind": "FIND_RELEASE_CLAUSE", "item": t_["id"]}, proof=proof))
    # MATURITY_WALL (stated input rule)
    as_of = scope.get("opening_as_of"); pccy = res.get("currency")
    due = sum((D(str(o["due"])) for o in listed if o.get("due") is not None and o.get("date") and horizon and o["date"] <= horizon), D(0))
    usable = sum((D(str(p["amount"])) for p in (plan.get("opening") or {}).get("pools") or [] if p.get("permitted_uses") == "ANY" and (p.get("currency") or pccy) == pccy), D(0))
    conv_pools = {c_["item"]: c_ for c_ in (fxc or {}).get("conversions") or [] if c_["kind"] == "pool"}       # R03-49 wx: a converted opening counts
    usable += sum((D(str(conv_pools[p["key"]]["plan_amount"])) for p in (plan.get("opening") or {}).get("pools") or [] if p.get("permitted_uses") == "ANY" and p.get("key") in conv_pools), D(0))
    undrawn = D(0); not_counted = []                                         # R03-45 zb (ZB-D02): what the rule leaves out is named, never read as zero
    for fac in plan.get("facilities") or []:
        why = ("CAPACITY_NOT_STATED" if fac.get("capacity") in (None, "") else "KIND_UNKNOWN" if fac.get("kind") == "UNKNOWN" else "EXPIRED" if (fac.get("expiry") and as_of and fac["expiry"] < as_of)
               else "OTHER_CURRENCY" if (fac.get("currency") or pccy) != pccy else None)
        if why:
            not_counted.append({"item": fac.get("id"), "what": "FACILITY", "why": why}); continue
        undrawn += max(D(0), D(str(fac["capacity"])))                         # R03-43 xf1 (IR43-S1-05): capacity is the remaining availability
                                                                              # (fplan.capacity_ledger start_available); outstanding is already drawn
    not_counted += [{"item": p.get("key"), "what": "POOL", "why": "OTHER_CURRENCY"} for p in (plan.get("opening") or {}).get("pools") or [] if p.get("permitted_uses") == "ANY" and (p.get("currency") or pccy) != pccy and p.get("key") not in conv_pools]
    not_counted += [{"item": i, "what": "OBLIGATION", "why": "DATE_NOT_STATED", "amount": (its.get(i) or {}).get("amount")} for i in undated_obs]
    if due > usable + undrawn:
        # R03-44 yb: the RULE is unchanged (owner item MATURITY-WALL); the dated engine's own observed answer is stated next to it, labelled
        de = {"engine": "fplan.run + fcontrol.controlling", "first_unmet": (fu or {}).get("id"), "date": (fu or {}).get("date"), "classification": cls if fu else None,
              "unpaid": _f(_dmax([p_["unpaid"] for p_ in (fu or {}).get("by_scenario") or []] + [(fu or {}).get("day_shortfall")])) if fu and cls in CONFIRMED_CLASSES else None,   # R03-44 yz (IR44-S2-07)
              "all_paid": _all_paid(res) and fu is None}
        if fu and cls not in CONFIRMED_CLASSES:
            de["depends_on"] = _dependency(cls, controls)
        out.append(finding("MATURITY_WALL", "MEDIUM", source, {"engine": "fplan.run (listed obligations) + plan opening pools and facilities", "rule": "STATED_INPUT_RULE", "horizon_end": horizon, "opening_as_of": as_of, "due_in_horizon": _f(due),
                                                               "usable_opening": _f(usable), "undrawn_available": _f(undrawn), "usable_plus_undrawn": _f(usable + undrawn), "gap": _f(due - usable - undrawn), "unit": unit, "dated_engine": de,
                                                               **({"not_counted": not_counted} if not_counted else {})},
                           evidence=_evidence(*[o for o in plan.get("obligations") or []]), clears_if={"kind": "RECEIPTS_OR_FACILITY_COVER", "amount": _f(due - usable - undrawn), "unit": unit},
                           next_action={"kind": "CONFIRM_RECEIPTS_AND_FACILITIES"}, proof=proof))
    # UNDRAWN_FACILITY_CONDITIONAL
    acts = {a["id"]: a for a in plan.get("actions") or []}
    for k in res.get("kept_out") or []:
        a = acts.get(k.get("item"))
        if a and a.get("kind") == "DRAW" and k.get("reason") not in ("TIMING_UNKNOWN", "AFTER_HORIZON"):
            out.append(finding("UNDRAWN_FACILITY_CONDITIONAL", "MEDIUM", source, {"engine": "fplan.run (kept_out)", "item": a["id"], "facility": a.get("facility"), "reason": k.get("reason"), "gross": a.get("gross"), "date": a.get("date"), "unit": unit, "counted": False},
                               evidence=_evidence(a, (next((f for f in plan.get("facilities") or [] if f["id"] == a.get("facility")), None))), clears_if={"kind": "DRAW_CONFIRMED", "item": a["id"]}, next_action={"kind": "CONFIRM_FACILITY_AVAILABILITY", "facility": a.get("facility")}, proof=proof))
    kept = {k.get("item") for k in res.get("kept_out") or []}
    for a in acts.values():
        if a.get("kind") == "DRAW" and a["id"] not in kept and a.get("timing") in ("ASSUMED", "EXPECTED_ON_OR_ABOUT"):
            out.append(finding("UNDRAWN_FACILITY_CONDITIONAL", "MEDIUM", source, {"engine": "fplan.run", "item": a["id"], "facility": a.get("facility"), "reason": "COUNTED_UNDER_" + a["timing"], "gross": a.get("gross"), "date": a.get("date"), "unit": unit, "counted": True},
                               evidence=_evidence(a), clears_if={"kind": "DRAW_CONFIRMED", "item": a["id"]}, next_action={"kind": "CONFIRM_FACILITY_AVAILABILITY", "facility": a.get("facility")}, proof=proof))
    # PUT_OR_ACCELERATION_DATE (redemptions, fixed-split cash legs, instrument maturities inside the horizon)
    sts = res.get("obligation_states") or {}
    unexec = {u for s_ in res["scenarios"] for u in s_.get("unexecuted") or []}
    for a in acts.values():
        if a.get("kind") in ("REDEEM", "MIXED") and (a.get("kind") == "REDEEM" or str(a.get("cash_principal") or "0") not in ("0", "")) and a.get("date") and (not horizon or a["date"] <= horizon) and a["id"] not in kept:
            bad = a["id"] in unexec
            out.append(finding("PUT_OR_ACCELERATION_DATE", "HIGH" if bad else "INFO", source, {"engine": "fplan.run (principal ledger, unexecuted settlements)", "item": a["id"], "kind": a["kind"], "instrument": a.get("instrument"), "date": a["date"],
                                                                                                  "cash_amount": a.get("principal") if a["kind"] == "REDEEM" else a.get("cash_principal"), "state": "UNEXECUTED" if bad else "EXECUTED", "unit": unit},
                               evidence=_evidence(a), clears_if={"kind": "CASH_AT_DATE", "item": a["id"], "date": a["date"]} if bad else {"kind": "NONE_NEEDED"}, next_action={"kind": "CONFIRM_SETTLEMENT_TERMS", "instrument": a.get("instrument")}, proof=proof))
    for o in listed:
        if str(o["id"]).endswith(":maturity") and o.get("date") and (not horizon or o["date"] <= horizon):
            st_ = sts.get(o["id"])
            ins = its.get(o["id"].split(":")[0]) or {}
            out.append(finding("PUT_OR_ACCELERATION_DATE", "INFO" if st_ == "PAID" else "HIGH", source, {"engine": "fplan.run (maturity obligation)", "item": o["id"], "kind": "MATURITY", "instrument": o["id"].split(":")[0], "date": o["date"], "cash_amount": o.get("due"), "state": st_, "unpaid": o.get("unpaid"), "unit": unit},
                               evidence=_evidence(dict(ins["maturity"], _name=f'{o["id"].split(":")[0]}.maturity') if isinstance(ins.get("maturity"), dict) else ins), clears_if={"kind": "NONE_NEEDED"} if st_ == "PAID" else {"kind": "MORE_ELIGIBLE_CASH_BY", "amount": o.get("unpaid"), "date": o["date"], "unit": unit},
                               next_action={"kind": "CONFIRM_SETTLEMENT_TERMS", "instrument": o["id"].split(":")[0]}, proof=proof))
    # DILUTION_OVERHANG
    for b in ctl.get("shares_not_determined") or []:
        a = acts.get(b["action"]) or {}; ins = its.get(a.get("instrument")) or {}
        out.append(finding("DILUTION_OVERHANG", "MEDIUM", source, {"engine": "fplan.run (blocked) + fcontrol.blocked_share_actions", "state": "UNDETERMINED", "action": b["action"], "reason": b["code"], "exact_single_shares": b.get("exact_single_shares"),
                                                                    "principal": a.get("principal") or a.get("share_principal"), "conversion": ins.get("conversion"), "opening_shares": plan.get("opening_shares"), "share_unit": plan.get("share_unit"), "unit": unit, "date": a.get("date")},
                           evidence=_evidence(dict(ins["conversion"], _name=f'{a.get("instrument")}.conversion') if isinstance(ins.get("conversion"), dict) else ins, a), clears_if={"kind": "SHARE_TERMS_STATED", "reason": b["code"]}, next_action={"kind": "FIND_SHARE_TERMS", "instrument": a.get("instrument"), "reason": b["code"]}, proof=proof))
    sh = res.get("shares") or {}
    if not ctl.get("shares_not_determined") and sh.get("issued") not in (None, "0") and D(str(sh["issued"])) > 0:
        from v9.delta import financing as FN
        ow = FN.ownership(Fraction(str(sh["opening"])), Fraction(str(sh["issued"])))
        out.append(finding("DILUTION_OVERHANG", "INFO", source, {"engine": "fplan.run (shares) + financing.ownership", "state": "DETERMINED", "new_shares": sh["issued"], "opening_shares": sh["opening"], "after": sh.get("after"), "share_unit": sh.get("share_unit"),
                                                                  "increase": _f(Fraction(str(sh["issued"])) / Fraction(str(sh["opening"]))) if D(str(sh["opening"])) != 0 else None, "ownership_given_up": ow.get("new_reduced"), "ownership_given_up_percent": ow.get("new_percent_display"),
                                                                  "events": [e_.get("action") or e_.get("id") for e_ in sh.get("events") or []]},
                           evidence=_evidence(*[a for a in acts.values() if a.get("kind") in ("CONVERT", "MIXED", "EQUITY")]), clears_if={"kind": "NONE_NEEDED"}, next_action={"kind": "CONFIRM_SHARE_TERMS"}, proof=proof))
    # DILUTION_OVERHANG (R03-48 wf, order s15 "warrant/conversion overhang"): principal of a convertible instrument still outstanding at the
    # end of the run in EVERY tested scenario, with a stated conversion term and no settlement step of its own in the plan (a blocked one is
    # UNDETERMINED above; an executed or unexecuted one is read by the put / maturity checks). The exact shares it could create (fplan.shares_for, the engine's own rule; the fraction is kept) are POTENTIAL, never issued.
    blocked_ins = {(acts.get(b["action"]) or {}).get("instrument") for b in ctl.get("shares_not_determined") or []}
    for iid, ins in its.items():
        if not isinstance(ins, dict) or ins.get("id") != iid or "principal" not in ins or not isinstance(ins.get("conversion"), dict) or iid in blocked_ins:
            continue
        if any(a.get("instrument") == iid for a in acts.values()):          # a planned settlement of it is read by the checks above (never both)
            continue
        ends = {(s_.get("principal") or {}).get(iid, {}).get("end_outstanding") for s_ in res.get("scenarios") or []}
        if len(ends) != 1 or None in ends or D(str(next(iter(ends)))) <= 0:
            continue
        end = next(iter(ends))
        try:
            from v9.delta import fplan as FP
            der = FP.shares_for(D(str(end)), FP.money_unit(plan["money_unit"])[1], ins["conversion"], FP.share_scale(plan.get("share_unit") or "shares"), "FLOOR", None)
            pot = Fraction(der["exact_single_shares"].split("/")[0]) / Fraction(der["exact_single_shares"].split("/")[1]) if "/" in der["exact_single_shares"] else Fraction(D(der["exact_single_shares"]))
            pot = pot / FP.share_scale(plan.get("share_unit") or "shares")
        except (DeltaRefusal, KeyError, ValueError, ZeroDivisionError):
            continue
        op = plan.get("opening_shares")
        out.append(finding("DILUTION_OVERHANG", "INFO", source, {"engine": "fplan.run (principal ledger) + fplan.shares_for (potential only)", "state": "POTENTIAL", "instrument": iid, "item": iid,
                                                                  "principal": end, "conversion": ins["conversion"], "rule": der["rule"], "potential_shares": _f(pot), "opening_shares": op,
                                                                  "potential_vs_opening": _f(pot / Fraction(D(str(op)))) if op not in (None, "") and D(str(op)) > 0 else None,
                                                                  "share_unit": plan.get("share_unit"), "unit": unit, "date": horizon},
                           evidence=_evidence(dict(ins["conversion"], _name=f"{iid}.conversion"), ins), clears_if={"kind": "NONE_NEEDED"},
                           next_action={"kind": "FIND_SHARE_TERMS", "instrument": iid, "reason": "POTENTIAL"}, proof=proof))
    # FX_QUOTATION_CONFLICT
    if res.get("fx_blocked"):
        out.append(finding("FX_QUOTATION_CONFLICT", "MEDIUM", source, {"engine": "fplan.run (fx_blocked)", "plan_currency": pccy, "items": [{"item": x["item"], "kind": x.get("kind"), "currency": x.get("currency"), "amount": x.get("amount")} for x in res["fx_blocked"]], "unit": unit},
                           evidence=_evidence(*(its.get(x["item"]) for x in res["fx_blocked"])), clears_if={"kind": "STATE_IN_PLAN_CURRENCY", "currency": pccy}, next_action={"kind": "FIND_RATE_AND_QUOTATION", "currencies": sorted({x.get("currency") for x in res["fx_blocked"]})}, proof=proof))
    # STALE_OR_UNSOURCED_INPUT
    unknown_origin = [k for k, x in its.items() if isinstance(x, dict) and x.get("origin") == "UNKNOWN"]
    bad_ctx = [c_ for c_ in res.get("source_contexts") or [] if isinstance(c_, dict) and str(c_.get("state") or "").upper() not in ("", "OK", "CURRENT", "BOUND", "SUPPORTED")]   # R03-48 wf (R-RISK-DASH): SUPPORTED is the good state
    named = any(str(r_).startswith("SOURCE_CONTEXT_") for r_ in (res.get("claim") or {}).get("reasons") or [])
    if unknown_origin or bad_ctx:
        ctx_items = [str(c_.get("item")) for c_ in bad_ctx if c_.get("item") not in (None, "")]          # R03-48 wf (R-RISK-DASH): the context items are named too
        ctx_cited = [{"item": str(c_.get("item")), "ref": f'{(c_.get("ref") or {}).get("id")} v{(c_.get("ref") or {}).get("rev")}'} for c_ in bad_ctx if (c_.get("ref") or {}).get("id")]
        ev = _evidence(*(its.get(i) for i in unknown_origin))
        if ctx_cited:                                                         # a context's source IS cited (its check is what is not current)
            ev = {"state": "PARTLY_CITED" if ev["not_evidenced"] else "CITED", "cited": ev["cited"] + ctx_cited, "not_evidenced": ev["not_evidenced"]}
        out.append(finding("STALE_OR_UNSOURCED_INPUT", "MEDIUM" if (bad_ctx and named) else "INFO", source, {"engine": "plan inputs + fplan.run (source_contexts)", "items": unknown_origin, "contexts": [{"item": c_.get("item"), "state": c_.get("state")} for c_ in bad_ctx]},
                           evidence=ev, clears_if={"kind": "SOURCE_LOCATED", "items": unknown_origin + ctx_items}, next_action={"kind": "FIND_SOURCE", "items": unknown_origin + ctx_items}, proof=proof))
    # FINANCING_DEPENDENCE / relied-on release: the same engine rerun with ONE stated inflow removed. R03-44 yb: also when a payment already
    # fails (a removal that leaves ANOTHER listed payment unpaid is listed as a hypothetical stress result next to the observed failure); the
    # bound is MAX_COUNTERFACTUALS and every candidate beyond it, and every rerun the engine refuses, is named in the coverage (never dropped silently).
    all_paid = _all_paid(res) and fu is None
    base_bad = {k for k, v in (res.get("obligation_states") or {}).items() if v != "PAID"}
    cands = [a for a in acts.values() if a["id"] not in kept and (a.get("kind") in ("DRAW", "EQUITY") or (a.get("kind") == "TRANSFER" and (a.get("restriction_rule") or {}).get("kind") in ("RELEASE", "CHANGE") and (a.get("restriction_rule") or {}).get("basis") != "SOURCE"))]
    not_assessed = []; not_confirmed = []
    for a in cands[:max_counterfactuals]:
        p2 = copy.deepcopy(plan); p2["actions"] = [x for x in p2.get("actions") or [] if x.get("id") != a["id"]]
        if (p2.get("ordering") or {}).get("precedence"):                  # R03-43 xf1 (IR43-S1-06): a stated edge naming the removed item (or one of its
            p2["ordering"] = dict(p2["ordering"], precedence=[e_ for e_ in p2["ordering"]["precedence"]          # components) goes with it; the rerun was
                                                               if not any(str(x) == a["id"] or str(x).startswith(a["id"] + ":") for x in e_)])  # refused and the item dropped
        try:
            r2 = F.run(p2, context_states=context_states)
        except DeltaRefusal as exc:
            not_assessed.append({"item": a["id"], "code": exc.code}); continue
        if r2.get("state") in ("INVALID", "ORDERING_UNRESOLVED") or not r2.get("scenarios"):
            not_assessed.append({"item": a["id"], "code": r2.get("state") or "NOT_COMPUTED"}); continue
        _c2, fu2, cls2 = _first_unmet(r2, p2)
        b = None
        if all_paid and fu2 and cls2 not in CONFIRMED_CLASSES:              # R03-44 yz (IR44-S2-06): a rerun with no confirmed answer is named, not counted
            not_confirmed.append({"item": a["id"], "payments": sorted(k for k, v in (r2.get("obligation_states") or {}).items() if v != "PAID"), "classification": cls2})
        if all_paid and fu2 and cls2 in CONFIRMED_CLASSES:
            un2 = _dmax([p_["unpaid"] for p_ in fu2.get("by_scenario") or []] + [fu2.get("day_shortfall")])
            b = {"engine": "fplan.run rerun without one item", "item": a["id"], "kind": a["kind"], "amount": a.get("gross") or a.get("amount"), "date": a.get("date"), "without_payment": fu2["id"], "without_date": fu2.get("date"), "without_unpaid": _f(un2), "unit": unit,
                 "base_state": "ALL_PAID"}
        elif not all_paid:
            # R03-44 lead (IR44-S1-04) + yz (IR44-S2-06): an ALLOW-LIST — only a payment short in every tested scenario is newly unpaid; a day
            # short only as a total, an unknown eligibility, an unresolved or an order-dependent payment is named in the coverage, never counted
            sts2 = r2.get("obligation_states") or {}
            from v9.delta import allocexact as AX                             # R03-51 lead: a payment some split of the eligible cash pays is not newly unpaid
            conf2 = set(AX.confirmed_short(p2, r2))
            sts2 = {k: (v if v not in SHORT_IN_EVERY_SCENARIO or k in conf2 else "ALLOCATION_DEPENDENT") for k, v in sts2.items()}
            new = sorted({k for k, v in sts2.items() if v in SHORT_IN_EVERY_SCENARIO} - base_bad)
            nc = sorted({k for k, v in sts2.items() if v != "PAID" and v not in SHORT_IN_EVERY_SCENARIO} - base_bad)
            if nc:
                not_confirmed.append({"item": a["id"], "payments": nc, "states": {k: sts2[k] for k in nc}})
            if new:
                rows2 = [o for s_ in r2["scenarios"] for o in s_["outcomes"]["obligations"] if o["id"] in new]
                first = min(new, key=lambda i_: (min((o.get("date") or "9999") for o in rows2 if o["id"] == i_), i_))
                b = {"engine": "fplan.run rerun without one item", "item": a["id"], "kind": a["kind"], "amount": a.get("gross") or a.get("amount"), "date": a.get("date"), "without_payment": first,
                     "without_date": next((o.get("date") for o in rows2 if o["id"] == first), None), "without_unpaid": _f(_dmax([o.get("unpaid") for o in rows2 if o["id"] == first])), "unit": unit,
                     "base_state": "ALREADY_FAILS", "base_first_unmet": (fu or {}).get("id"), "base_first_unmet_date": (fu or {}).get("date"), "newly_unpaid": new,
                     "base_classification": cls if fu else None}
        if b is None:
            continue
        if a["kind"] == "TRANSFER":
            b.update(trigger="RELEASE_RELIED_ON", release_basis=(a.get("restriction_rule") or {}).get("basis"))
            out.append(finding("RESTRICTED_CASH_COUNTED_AS_USABLE", "MEDIUM", source, b, evidence=_evidence(a), clears_if={"kind": "RELEASE_SOURCED", "item": a["id"]}, next_action={"kind": "FIND_RELEASE_CLAUSE", "item": a["id"]}, proof=proof))
        else:
            out.append(finding("FINANCING_DEPENDENCE", "MEDIUM", source, b, evidence=_evidence(a), clears_if={"kind": "FINANCING_CONFIRMED", "item": a["id"]}, next_action={"kind": "CONFIRM_FINANCING", "item": a["id"]}, proof=proof))
    _cov(coverage, "FINANCING_DEPENDENCE", "LIMITED" if len(cands) > max_counterfactuals or not_assessed else "RAN", candidates=len(cands), checked=min(len(cands), max_counterfactuals) - len(not_assessed),
         limit=max_counterfactuals, not_checked=[a["id"] for a in cands[max_counterfactuals:]], not_assessed=not_assessed, base_state="ALL_PAID" if all_paid else "ALREADY_FAILS",
         **({"not_confirmed": not_confirmed} if not_confirmed else {}))
    if simultaneous_k > 1:                                                    # R03-49 wd (order 3D): opt-in; k draws or issues failing together
        out += _simultaneous(plan, source, unit, proof, simultaneous_k, max_evals, coverage)
    if fxc:                                                                   # R03-49 wx: rate, direction, date, source and precision on every finding
        for f_ in out:
            f_["basis"]["fx"] = fxc
    return _stamp(out, company=plan.get("entity"), currency=res.get("currency") or plan.get("currency"), unit=unit)


# ---------------------------------------------------------------- payment calendars (paycal)
def scan_calendar(body: dict, *, source: dict | None = None) -> list:
    from v9.delta import fxdisclose as FXD, paycal as PC
    source = dict(source or {"kind": "SCHEDULE"}); cal = FXD.engine_cal(body); out = []
    proof = {"route": "/project/calendar", "params": {"sc": source.get("id"), "rev": source.get("rev")}} if source.get("id") else {}
    r = PC.run(cal); w_ = r["worst"]; ff = w_.get("first_failure"); unit = cal.get("unit")
    items = {i.get("id"): i for i in cal.get("items") or []}
    if ff:
        sev = "MEDIUM" if r.get("status") == "DEPENDS_ON_SAME_DAY_ORDER" else "HIGH"
        out.append(finding("FIRST_UNMET_PAYMENT", sev, source, {"engine": "paycal.run (worst tested order)", "payment": ff["id"], "label": ff.get("label"), "date": ff["date"], "due": ff.get("amount"), "unpaid": ff.get("shortfall"), "shortfall": ff.get("shortfall"), "status": r.get("status"), "unit": unit},
                           evidence=_evidence(items.get(ff["id"])), clears_if={"kind": "MORE_ELIGIBLE_CASH_BY", "amount": ff.get("shortfall"), "date": ff["date"], "unit": unit}, next_action={"kind": "CONFIRM_PAYMENT_TERMS", "item": ff["id"], "label": ff.get("label")}, proof=proof))
        if r.get("unknown_not_simulated"):
            us = r["unknown_not_simulated"]
            out.append(finding("UNDATED_INPUT_DECIDES", "MEDIUM", source, {"engine": "paycal.run (unknown_not_simulated)", "items": [u["id"] for u in us], "amounts": {u["id"]: u.get("amount") for u in us}, "prerequisites": {u["id"]: u.get("prerequisite") for u in us}, "payment": ff["id"], "date": ff["date"], "unpaid_dated": ff.get("shortfall"), "unit": unit},
                               evidence=_evidence(*(items.get(u["id"]) for u in us)), clears_if={"kind": "DATE_STATED", "items": [u["id"] for u in us]}, next_action={"kind": "FIND_DATE", "items": [u["id"] for u in us]}, proof=proof))
    sm = FXD.summary(body)
    if sm:
        out.append(finding("FX_QUOTATION_CONFLICT", "MEDIUM", source, {"engine": "fxdisclose.summary (paycal.quotation_history)", "plan_currency": sm.get("calendar_currency"), "items": [{"item": i, "currency": (items.get(i) or {}).get("currency")} for i in sm["items"]], "changed": sm.get("changed"), "schema": sm.get("schema")},
                           evidence=_evidence(*(items.get(i) for i in sm["items"])), clears_if={"kind": "QUOTATION_DECLARED", "migrate_to": sm.get("explicit_migration_to")}, next_action={"kind": "FIND_RATE_AND_QUOTATION", "currencies": sm.get("item_currencies")}, proof=proof))
    acc = FXD.input_notes(body).get("account_currency_not_converted") or []      # R03-43 xf1: an opening account in another currency counted unconverted
    if acc:
        out.append(finding("FX_QUOTATION_CONFLICT", "MEDIUM", source, {"engine": "fxdisclose.input_notes (account currency)", "trigger": "ACCOUNT_CURRENCY_NOT_CONVERTED", "plan_currency": cal.get("currency"),
                                                                        "accounts": [{"account": a["account"], "currency": a["account_currency"], "opening": a["opening"]} for a in acc], "status": r.get("status"), "unit": unit},
                           evidence=_evidence(*[a for a in cal.get("accounts") or [] if a.get("key") in {x["account"] for x in acc}]), clears_if={"kind": "STATE_IN_PLAN_CURRENCY", "currency": cal.get("currency")},
                           next_action={"kind": "FIND_RATE_AND_QUOTATION", "currencies": sorted({a["account_currency"] for a in acc})}, proof=proof))
    return _stamp(out, company=cal.get("entity"), currency=cal.get("currency"), unit=unit)


# ---------------------------------------------------------------- R03-44 yb: saved financing alternatives (financing.preview)
def _fin_evidence(pv: dict, fields=None) -> dict:
    cited, ne = [], []
    for t_ in pv.get("terms") or []:
        if fields and t_["field"] not in fields:
            continue
        if t_.get("origin") == "SOURCE" and t_.get("ref"):
            cited.append({"item": t_["field"], "ref": t_["ref"]})
        else:
            ne.append({"item": t_["field"], "origin": t_.get("origin") or "UNKNOWN"})
    for m in pv.get("missing") or []:
        if not fields or m["field"] in fields:
            ne.append({"item": m["field"], "origin": "UNKNOWN"})
    return {"state": "CITED" if cited and not ne else ("PARTLY_CITED" if cited else "NOT_EVIDENCED"), "cited": cited, "not_evidenced": ne}


def scan_financing(alt: dict, *, source: dict | None = None, coverage: dict | None = None) -> list:
    """Typed findings for ONE saved financing alternative (yuclaw.financing-alternative/1), read from financing.preview: the shares it would
    issue (DETERMINED with the exact ownership ratio, or UNDETERMINED with the missing terms), its repayment / maturity / redemption dates,
    whether its stated conditions are met, and the terms it lacks. An alternative is a draft treatment: its findings are HYPOTHETICAL (or
    INCOMPLETE / POTENTIAL), never an observed problem. Its effect on payments is computed only in a saved comparison with a calendar."""
    from v9.delta import financing as FN
    source = dict(source or {"kind": "FINANCING"}); out = []
    pv = FN.preview(alt); o = pv["outputs"]; kind = pv["kind"]; unit = pv["money_unit"]; aid = alt.get("id") or kind
    proof = {"route": "/project/financing", "params": {"alt": source.get("id")}} if source.get("id") else {}
    for c_ in FINANCING_CHECKS:
        _cov(coverage, c_, "RAN")
    term = lambda k: FN.term(alt, k)["value"]  # noqa: E731
    if kind in ("EQUITY", "CONVERSION"):
        ns = o.get("new_shares"); dt = term("settlement_date") if kind == "EQUITY" else term("date")
        amount = term("gross_proceeds") if kind == "EQUITY" else term("original_principal")
        if isinstance(ns, str):
            own = o.get("ownership") if isinstance(o.get("ownership"), dict) and "new_reduced" in o.get("ownership") else {}
            auth = o.get("authorization")
            out.append(finding("DILUTION_OVERHANG", "MEDIUM" if auth else "INFO", source, {"engine": "financing.preview", "state": "DETERMINED", "alternative": aid, "kind": kind, "new_shares": ns,
                                                                                           "opening_shares": o.get("existing_shares"), "after": o.get("post_shares") if isinstance(o.get("post_shares"), str) else None,
                                                                                           "share_unit": pv.get("share_unit"), "ownership_given_up": own.get("new_reduced"), "ownership_given_up_percent": own.get("new_percent_display"),
                                                                                           "amount": amount, "date": dt, "unit": unit, "authorization": auth},
                               evidence=_fin_evidence(pv, ("gross_proceeds", "issue_price", "existing_shares", "original_principal", "conversion_price", "conversion_rate_per_1000", "fractional_share_policy")),
                               clears_if={"kind": "NONE_NEEDED"} if not auth else {"kind": "SHARE_TERMS_STATED", "reason": "EXCEEDS_STATED_AUTHORIZATION"}, next_action={"kind": "CONFIRM_SHARE_TERMS"}, proof=proof))
        else:
            out.append(finding("DILUTION_OVERHANG", "MEDIUM", source, {"engine": "financing.preview", "state": "UNDETERMINED", "action": aid, "kind": kind, "reason": "TERMS_MISSING", "blocked_by": list((ns or {}).get("blocked_by") or []),
                                                                         "principal": amount, "date": dt, "unit": unit, "opening_shares": term("existing_shares"), "share_unit": pv.get("share_unit")},
                               evidence=_fin_evidence(pv), clears_if={"kind": "TERMS_STATED", "items": list((ns or {}).get("blocked_by") or [])}, next_action={"kind": "FIND_SHARE_TERMS", "instrument": aid}, proof=proof))
    if kind == "DEBT" and isinstance(o.get("principal"), list):
        prin = sorted(o["principal"], key=lambda x: x["date"])
        for n_, x in enumerate(prin):
            out.append(finding("PUT_OR_ACCELERATION_DATE", "INFO", source, {"engine": "financing.preview (instruments.schedule)", "item": f"{aid}:principal:{x['date']}", "kind": "MATURITY" if n_ == len(prin) - 1 else "REPAYMENT",
                                                                         "instrument": aid, "date": x["date"], "cash_amount": x["amount"], "state": "NOT_IN_A_CALENDAR_RUN", "unit": unit},
                               evidence=_fin_evidence(pv, ("maturity", "repayments", "amount")), clears_if={"kind": "NONE_NEEDED"}, next_action={"kind": "CONFIRM_SETTLEMENT_TERMS", "instrument": aid}, proof=proof))
    for ev_ in pv.get("events") or []:
        if str(ev_.get("id", "")).endswith(":redeem"):
            out.append(finding("PUT_OR_ACCELERATION_DATE", "INFO", source, {"engine": "financing.preview", "item": ev_["id"], "kind": "REDEEM", "instrument": term("instrument"), "date": ev_.get("date"), "cash_amount": ev_.get("amount"),
                                                                         "state": "NOT_IN_A_CALENDAR_RUN", "unit": unit},
                               evidence=_fin_evidence(pv, ("redemption_basis", "original_principal", "redemption_amount", "date")), clears_if={"kind": "NONE_NEEDED"}, next_action={"kind": "CONFIRM_SETTLEMENT_TERMS", "instrument": term("instrument")}, proof=proof))
    g = pv.get("gate")
    if g is not None and g.get("value") is not True:
        out.append(finding("UNDRAWN_FACILITY_CONDITIONAL", "MEDIUM", source, {"engine": "financing.preview (gates)", "item": aid, "facility": term("facility") or aid, "reason": "GATE_NOT_TRUE", "gate": g.get("text"),
                                                                             "gate_value": g.get("value"), "unknown": list(g.get("unknown") or []), "gross": term("amount") or term("gross_proceeds"),
                                                                             "date": term("availability_date") or term("settlement_date"), "unit": unit, "counted": False},
                           evidence={"state": "NOT_EVIDENCED", "cited": [], "not_evidenced": [{"item": k, "origin": (v or {}).get("basis") or "UNKNOWN"} for k, v in sorted((alt.get("conditions") or {}).items()) if (v or {}).get("state") != "TRUE"]},
                           clears_if={"kind": "DRAW_CONFIRMED", "item": aid}, next_action={"kind": "CONFIRM_FACILITY_AVAILABILITY", "facility": term("facility") or aid}, proof=proof))
    if pv.get("missing") or pv.get("unsupported"):
        miss = [{"field": m["field"], "blocks": list(m.get("blocks") or [])} for m in pv.get("missing") or []]
        uns = [u.get("feature") if isinstance(u, dict) else u for u in pv.get("unsupported") or []]
        out.append(finding("RESULT_NOT_DETERMINED", "MEDIUM", source, {"engine": "financing.preview", "state": pv.get("answer_state"), "alternative": aid, "kind": kind, "missing": miss, "unsupported": uns, "unit": unit},
                           evidence=_fin_evidence(pv), clears_if={"kind": "TERMS_STATED", "items": [m["field"] for m in miss] + uns}, next_action={"kind": "FIND_TERMS", "items": [m["field"] for m in miss] + uns}, proof=proof))
    return _stamp(out, company=alt.get("entity") or alt.get("company"), currency=alt.get("currency") or pv.get("currency"), unit=unit)


# ---------------------------------------------------------------- thesis questions (thesis / qinverse / priority)
def _thesis_eval(spec, case):
    from v9.delta import thesis as T
    return T.evaluate(spec, case, T.engine_assumptions(spec))


def _axes(spec):
    from v9.delta import qinverse as QI
    out = []
    for ax in ((spec.get("domain") or {}).get("axes") or [])[:MAX_AXES]:
        ps = ax.get("paths") or []
        if len(ps) == 1 and ps[0].split(".")[0] in QI.MONEY and len(ax.get("bounds") or []) == 2:
            out.append(ax)
    return out


def _solve(spec, case, ax):
    from v9.delta import qinverse as QI, thesis as T
    if spec.get("schema") not in T.FULL_SCHEMAS:
        return None
    try:
        return QI.solve(spec, case, ax["paths"][0], ax["bounds"][0], ax["bounds"][1])
    except DeltaRefusal:
        return None


def scan_thesis(spec: dict, case: dict, *, source: dict | None = None, thesis_id: str | None = None, version: int | None = None, coverage: dict | None = None) -> list:
    source = dict(source or {"kind": "THESIS"}); out = []
    tpl = spec.get("template")
    if tpl not in THESIS_CHECKS:                                                     # R03-44 yb: per-share questions are scanned too (was funds_cover only)
        _cov(coverage, "THESIS_TEMPLATE", "NOT_RUN", why="TEMPLATE_NOT_SUPPORTED", template=tpl)
        return out
    for c_ in THESIS_CHECKS[tpl]:
        _cov(coverage, c_, "RAN")
    ev = _thesis_eval(spec, case); unit = spec.get("unit")
    proof = {"route": "/thesis", "params": {"company": spec.get("entity"), "tid": thesis_id, "v": version}} if thesis_id else {}
    thr = D(str(spec.get("threshold") or "0"))
    solves = [(ax, _solve(spec, case, ax)) for ax in _axes(spec)] if ev.get("status") == "FAILS" else []
    ap = {}
    for per, v in (((spec.get("base") or {}).get("additional_principal")) or {}).items():
        if v not in (None, "") and D(str(v)) > 0:
            ap[per] = v
    if ev.get("status") == "FAILS" and tpl == "cash_per_share":                    # R03-44 yb: cash per (diluted) share below the stated threshold
        p = next((x for x in ev["periods"] if x["period"] == ev.get("first_failure")), None) or {}
        sh0 = ((case.get("shares") or {}).get("baseline") or {}).get("value")
        parts = [x.strip() for x in str(case.get("unit") or "").split(";")]
        basis = {"engine": "thesis.evaluate (cash_per_share, share basis " + str(spec.get("share_basis")) + ")", "period": p.get("period"), "value": p.get("value"), "margin": p.get("margin"), "threshold": _f(thr),
                 "operator": spec.get("operator"), "cash": p.get("cash"), "shares": p.get("shares"), "shares_baseline": sh0, "unit": unit, "share_unit": parts[1] if len(parts) > 1 else None,
                 "per_share_unit": f'{spec.get("currency")} per share'}
        out.append(finding("CASH_PER_SHARE_BELOW_THRESHOLD", "HIGH", source, basis, evidence=_thesis_evidence(spec, case), clears_if=_clears_from(solves, unit, per_share=True),
                           next_action={"kind": "OPEN_QUESTIONS", "count": len(spec.get("unknowns") or [])}, proof=proof))
    if tpl == "cash_per_share":                                                      # R03-45 zb (order §10A): the trend over the question's own periods
        tr = cps_trend(spec, case, ev)
        for c_ in (coverage or {}).get("checks") or []:                              # the trend line states the periods read, or why no trend was built
            if c_["check"] == "CASH_PER_SHARE_DETERIORATION":
                c_.update(state="RAN" if tr["state"] == "BUILT" else "LIMITED", trend=tr["state"], periods=[x["period"] for x in tr.get("periods") or []], **({"why": tr["why"]} if tr.get("why") else {}))
        worse = [st_ for st_ in tr.get("steps") or [] if st_.get("deteriorates")]
        if worse:
            last = worse[-1]
            out.append(finding("CASH_PER_SHARE_DETERIORATION", "MEDIUM", source, {"engine": "thesis.evaluate (case waterfall: closing usable cash and shares at each period end)", "trend": "BUILT",
                                                                                    "periods": tr["periods"], "steps": tr["steps"], "from_period": last["from"], "period": last["to"], "value_from": last["value_from"], "value": last["value_to"],
                                                                                    "change": last["change"], "cause": last["cause"], "cash_from": last["cash_from"], "cash": last["cash_to"], "shares_from": last["shares_from"], "shares": last["shares_to"],
                                                                                    "cash_only": last["cash_only"], "shares_only": last["shares_only"], "compatibility": tr["compatibility"], "status": ev.get("status"), "threshold": _f(thr),
                                                                                    "unit": unit, "share_unit": tr.get("share_unit"), "per_share_unit": f'{spec.get("currency")} per share'},
                               evidence=_thesis_evidence(spec, case), clears_if={"kind": "TREND_REVIEWED", "cause": last["cause"]},
                               next_action={"kind": "CHECK_CASH_AND_SHARES", "cause": last["cause"], "from": last["from"], "to": last["to"]}, proof=proof))
    if ev.get("status") == "UNRESOLVED":                                             # R03-44 yb: an undetermined answer is a finding of its own (INCOMPLETE)
        miss = list(ev.get("missing") or [])
        out.append(finding("RESULT_NOT_DETERMINED", "MEDIUM", source, {"engine": "thesis.evaluate", "state": "UNRESOLVED", "template": tpl, "missing": miss,
                                                                       "periods": [x["period"] for x in ev.get("periods") or [] if x.get("holds") is None], "unit": unit},
                           evidence=_thesis_evidence(spec, case), clears_if={"kind": "MISSING_STATED", "items": miss}, next_action={"kind": "OPEN_QUESTIONS", "count": len(spec.get("unknowns") or [])}, proof=proof))
    if ev.get("status") == "FAILS" and tpl == "funds_cover":
        p = next((x for x in ev["periods"] if x["period"] == ev.get("first_failure")), None) or {}
        val = D(str(p.get("value"))) if p.get("value") is not None else None
        clears = {"kind": "UNKNOWN"}
        for ax, r in solves:
            if r and r.get("outcome") == "SOLVED":
                clears = {"kind": "INPUT_REACHES", "path": ax["paths"][0], "label": ax.get("label"), "required": r.get("required"), "bounds": ax["bounds"], "unit": ax.get("unit") or unit, "engine": "qinverse.solve"}
                break
        else:
            for ax, r in solves:
                if r and r.get("outcome") == "NO_SOLUTION_IN_DOMAIN" and r.get("best"):
                    b = r["best"]; need = D(str(b["value"])) + D(str(b.get("shortfall_quantity") or "0"))
                    clears = {"kind": "BOUND_EXCEEDED", "path": ax["paths"][0], "label": ax.get("label"), "at": b["value"], "still_short": b.get("shortfall_quantity"), "needed_one_for_one": _f(need), "cap": ax["bounds"][1], "unit": ax.get("unit") or unit, "engine": "qinverse.solve"}
                    break
        basis = {"engine": "thesis.evaluate", "period": ev.get("first_failure"), "value": p.get("value"), "margin": p.get("margin"), "threshold": _f(thr), "operator": spec.get("operator"), "unit": unit,
                 "obligations": [{"key": o.get("key"), "label": o.get("label"), "amount": (o.get("schedule") or {}).get(ev.get("first_failure"))} for o in case.get("obligations") or []]}
        code = "FLOOR_BREACH" if (val is not None and val >= 0 and thr > 0) else "FIRST_UNMET_PAYMENT"
        out.append(finding(code, "HIGH", source, basis, evidence=_thesis_evidence(spec, case), clears_if=clears, next_action={"kind": "OPEN_QUESTIONS", "count": len(spec.get("unknowns") or [])}, proof=proof))
    for per, amt in ap.items():
        clears = {"kind": "NONE_NEEDED"}
        for ax, r in (solves if tpl == "funds_cover" else []):
            if r and r.get("outcome") == "NO_SOLUTION_IN_DOMAIN" and r.get("best"):
                b = r["best"]
                clears = {"kind": "BOUND_EXCEEDED", "path": ax["paths"][0], "label": ax.get("label"), "at": b["value"], "still_short": b.get("shortfall_quantity"), "needed_one_for_one": _f(D(str(b["value"])) + D(str(b.get("shortfall_quantity") or "0"))), "cap": ax["bounds"][1], "unit": ax.get("unit") or unit, "engine": "qinverse.solve"}
                break
            if r and r.get("outcome") == "SOLVED":
                clears = {"kind": "INPUT_REACHES", "path": ax["paths"][0], "label": ax.get("label"), "required": r.get("required"), "bounds": ax["bounds"], "unit": ax.get("unit") or unit, "engine": "qinverse.solve"}
                break
        if tpl == "cash_per_share" and solves:                                     # R03-44 yb: no one-for-one amount for a per-share condition
            clears = _clears_from(solves, unit, per_share=True)
        out.append(finding("PUT_OR_ACCELERATION_DATE", "HIGH" if ev.get("status") == "FAILS" else "INFO", source, {"engine": "thesis.evaluate (additional principal)", "kind": "PUT", "period": per, "cash_amount": _f(amt), "status": ev.get("status"), "unit": unit},
                           evidence=_thesis_evidence(spec, case, paths=("additional_principal",)), clears_if=clears, next_action={"kind": "CONFIRM_SETTLEMENT_TERMS"}, proof=proof))
    try:
        from v9.delta import priority as PRI
        an = PRI.analyse_thesis(spec, case, thesis_id=thesis_id or "-", version=version or 0)
    except DeltaRefusal:
        an = None
    for q in (an or {}).get("questions") or []:
        if q.get("changes_status"):
            wt = q.get("witness") or {}
            lab_ = {c_["id"]: c_.get("label") for c_ in q.get("candidates") or []}
            side = lambda s_: {"answer": lab_.get((s_.get("assignment") or {}).get(q["id"])), "status": s_.get("status"), "margin": s_.get("margin"), "first_failure": s_.get("first_failure")}
            out.append(finding("SINGLE_ASSUMPTION_CONTROLS", "MEDIUM", source, {"engine": "priority.analyse_thesis", "unknown": q["id"], "question": q.get("text"), "category": q.get("category"), "a": side(wt.get("a") or {}), "b": side(wt.get("b") or {}), "inputs": (q.get("dependency") or {}).get("engine_inputs"), "unit": unit if tpl == "funds_cover" else f'{spec.get("currency")} per share'},
                               evidence={"state": "NOT_EVIDENCED", "cited": [], "not_evidenced": [{"item": q["id"], "origin": "OPEN_QUESTION"}]}, clears_if={"kind": "UNKNOWN_RESOLVED", "unknown": q["id"]},
                               next_action={"kind": "FIND_DOCUMENT", "document": (q.get("next_source") or {}).get("source_class"), "resolves_when": (q.get("next_source") or {}).get("relevant_answer")}, proof={"route": "/thesis/priority", "params": {"company": spec.get("entity"), "tid": thesis_id, "v": version}} if thesis_id else {}))
    return _stamp(out, company=spec.get("entity"), currency=spec.get("currency"), unit=unit)


# ---------------------------------------------------------------- R03-45 zb (order §10A): cash per diluted share over several period ends
TREND_CAUSES = ("REDUCED_CASH", "INCREASED_SHARES", "BOTH", "OTHER")


def _fr(v):
    try:
        return Fraction(str(v)) if v not in (None, "") else None
    except (ValueError, ZeroDivisionError):
        return None


def cps_trend(spec: dict, case: dict, ev: dict) -> dict:
    """Cash per (diluted) share at every period end of the question's case up to its `through` period, from the SAME engine run that answers the
    question (closing usable cash and shares at the period end, the scenario's own issuance and conversions): one issuer, currency, cash and share
    definition, unit conversion, dilution assumptions, case version (restatement) and cutoff by construction. A period whose value is missing, or
    whose share count mixes two scales, is a gap: no step is computed across it. A case whose units do not state the money and share scales gives
    no trend at all. Exact fractions; nothing is stored."""
    from v9.delta import thesis as T, workspace as w
    res = ev.get("_res") or {}; wf = res.get("waterfall") or {}; thr_through = spec.get("through")
    full = T.spec_full(spec)
    sc = T.share_scale(case, spec) if full else ((1, 1) if w.scale_problem(case) is None else None)
    parts = [x.strip() for x in str(case.get("unit") or "").split(";")]
    comp = {"issuer": spec.get("entity"), "currency": spec.get("currency"), "unit": case.get("unit"), "cash_definition": "closing usable cash at the period end (thesis.evaluate)",
            "share_definition": f'shares at the period end ({spec.get("share_basis")})', "dilution_assumptions": "the question's own scenario (one set for every period)",
            "case_version": case.get("version"), "case_digest": (spec.get("case") or {}).get("digest"), "cutoff": case.get("information_cutoff") or case.get("as_of")}
    out = {"state": "NOT_BUILT", "periods": [], "steps": [], "compatibility": comp, "share_unit": parts[1] if len(parts) > 1 else None}
    if sc is None:
        return dict(out, why="UNITS_NOT_STATED")
    years = list(res.get("window") or [])
    if thr_through not in years:
        return dict(out, why="PERIOD_NOT_COMPUTED")
    for y in years[:years.index(thr_through) + 1]:
        row = wf.get(y) or {}; c_, sh_ = _fr(row.get("closing_usable_cash")), _fr(row.get("shares_period_end"))
        bad = None
        if c_ is None:
            bad = "CASH_MISSING"
        elif sh_ is None or sh_ <= 0:
            bad = "SHARES_MISSING"
        elif full and T.conversion_scale_conflict(case, res, y):
            bad = "SHARE_SCALES_MIXED"
        out["periods"].append({"period": y, "cash": _f(c_), "shares": _f(sh_), "value": None if bad else _f((c_ * sc[0]) / (sh_ * sc[1])), **({"missing": bad} if bad else {})})
    ps = out["periods"]
    for a, b in zip(ps, ps[1:]):
        if a.get("missing") or b.get("missing"):
            out["steps"].append({"from": a["period"], "to": b["period"], "state": "GAP", "why": a.get("missing") or b.get("missing")}); continue
        c0, c1, s0, s1 = Fraction(a["cash"]), Fraction(b["cash"]), Fraction(a["shares"]), Fraction(b["shares"]); v0, v1 = Fraction(a["value"]), Fraction(b["value"])
        less, more = c1 < c0, s1 > s0
        out["steps"].append({"from": a["period"], "to": b["period"], "state": "COMPARED", "value_from": a["value"], "value_to": b["value"], "change": _f(v1 - v0), "deteriorates": v1 < v0,
                             "cause": ("BOTH" if less and more else "REDUCED_CASH" if less else "INCREASED_SHARES" if more else "OTHER") if v1 < v0 else None,
                             "cash_from": a["cash"], "cash_to": b["cash"], "shares_from": a["shares"], "shares_to": b["shares"],
                             "cash_only": _f((c1 * sc[0]) / (s0 * sc[1])), "shares_only": _f((c0 * sc[0]) / (s1 * sc[1]))})      # one input moved, the other held
    known = [x for x in ps if not x.get("missing")]
    if len(ps) < 2:
        return dict(out, why="ONE_PERIOD_ONLY")
    if not any(st_["state"] == "COMPARED" for st_ in out["steps"]):
        return dict(out, why="MISSING_DATA" if known else "MISSING_DATA")
    return dict(out, state="BUILT", **({"why": "PARTLY_MISSING"} if len(known) < len(ps) else {}))


def trend_compatibility(entries: list) -> dict:
    """R03-45 zb: across saved per-share questions of one issuer: which may be read as one trend and why the others may not. entries: [(source,
    spec, case)]. Observations from two questions are combined only when the issuer, currency, units, share basis, case version (digest: the
    same evidence, restatement and cutoff) and dilution assumptions are all the same, in which case they are the same engine observations.
    Otherwise the reason is named and no trend is built across them. Returns {source id: [{"with": id, "combined": bool, "why": [...]}]}."""
    out = {}
    for i, (sa, pa, ca) in enumerate(entries):
        for sb, pb, cb in entries[i + 1:]:
            if pa.get("entity") != pb.get("entity"):
                continue
            why = []
            if pa.get("currency") != pb.get("currency"):
                why.append("DIFFERENT_CURRENCY")
            if str(ca.get("unit")) != str(cb.get("unit")):
                why.append("DIFFERENT_UNITS")
            if pa.get("share_basis") != pb.get("share_basis"):
                why.append("DIFFERENT_SHARE_BASIS")
            if (pa.get("case") or {}).get("digest") != (pb.get("case") or {}).get("digest"):
                why.append("DIFFERENT_CASE_VERSION")
            ba = {k: v for k, v in (pa.get("base") or {}).items()}; bb = {k: v for k, v in (pb.get("base") or {}).items()}
            if ba != bb:
                why.append("DIFFERENT_SCENARIO_ASSUMPTIONS")
            for s1, s2 in ((sa, sb), (sb, sa)):
                out.setdefault(s1.get("id"), []).append({"with": s2.get("id"), "with_name": s2.get("name"), "combined": not why, "why": why})
    return out


def _clears_from(solves, unit, *, per_share: bool = False) -> dict:
    """What would clear a failing question: the nearest value of one declared input (qinverse.solve), or the shortfall left at its stated bound."""
    for ax, r in solves:
        if r and r.get("outcome") == "SOLVED":
            return {"kind": "INPUT_REACHES", "path": ax["paths"][0], "label": ax.get("label"), "required": r.get("required"), "bounds": ax["bounds"], "unit": ax.get("unit") or unit, "engine": "qinverse.solve"}
    for ax, r in solves:
        if r and r.get("outcome") == "NO_SOLUTION_IN_DOMAIN" and r.get("best"):
            b = r["best"]
            if per_share:                                                          # the shortfall is cash x scale - threshold x shares: not one for one in the input's unit
                return {"kind": "BOUND_EXCEEDED", "path": ax["paths"][0], "label": ax.get("label"), "at": b["value"], "still_short": None, "needed_one_for_one": None, "cap": ax["bounds"][1], "unit": ax.get("unit") or unit, "engine": "qinverse.solve", "per_share": True}
            need = D(str(b["value"])) + D(str(b.get("shortfall_quantity") or "0"))
            return {"kind": "BOUND_EXCEEDED", "path": ax["paths"][0], "label": ax.get("label"), "at": b["value"], "still_short": b.get("shortfall_quantity"), "needed_one_for_one": _f(need), "cap": ax["bounds"][1], "unit": ax.get("unit") or unit, "engine": "qinverse.solve"}
    return {"kind": "UNKNOWN"}


def _thesis_evidence(spec, case, paths=None) -> dict:
    cited, ne = [], []
    for o in spec.get("origins") or []:
        if paths and o.get("path") not in paths:
            continue
        (cited if o.get("origin") == "SOURCE" and (o.get("ref") or o.get("citation")) else ne).append({"item": o.get("path"), **({"ref": o.get("ref") or o.get("citation")} if o.get("origin") == "SOURCE" else {"origin": o.get("origin") or "UNKNOWN"})})
    return {"state": "CITED" if cited and not ne else ("PARTLY_CITED" if cited else "NOT_EVIDENCED"), "cited": cited, "not_evidenced": ne}


# ---------------------------------------------------------------- projects and companies
def _sorted(fs):
    return sorted(fs, key=lambda f: (SEV_ORDER[f["severity"]], CODES.index(f["code"])))


def _pinned_superseded(src: dict, member_kind: str, pinned, latest, proof) -> dict:
    """R03-44 yb: a project pins a version of a calendar or question and a later version has been saved since: the scan reads the pinned
    version (what the project states), and says that the evidence it rests on has changed."""
    return finding("STALE_OR_UNSOURCED_INPUT", "MEDIUM", src, {"engine": "project member (pinned version) + store history", "trigger": "PINNED_REVISION_SUPERSEDED", "member": src.get("id"), "member_kind": member_kind,
                                                               "pinned": int(pinned), "latest": int(latest)},
                   evidence={"state": "NOT_EVIDENCED", "cited": [], "not_evidenced": [{"item": src.get("id"), "origin": "SUPERSEDED"}]}, clears_if={"kind": "PIN_REVIEWED", "member": src.get("id"), "latest": int(latest)},
                   next_action={"kind": "COMPARE_VERSIONS", "member": src.get("id"), "pinned": int(pinned), "latest": int(latest)}, proof=proof)


def scan_project(desk, rec: dict) -> dict:
    """Every finding of one saved project: its funding plans (latest version), financing alternatives and comparisons saved for it, and its
    calendars and questions at their pinned versions. R03-44 yb: `coverage` states, per item, which checks ran, were limited or did not run."""
    from v9.delta import financing as FN, fplan as F, research as R, thesis_view as TV
    from v9.delta.contracts import later_version
    st = R.ResearchStore(desk.root); pid = rec["id"]; findings = []; scanned = []; not_scanned = []; items = []; saved_terms = []; terms_ix = None

    def _item(src, cov):
        items.append({"source": {k: src.get(k) for k in ("kind", "id", "rev", "name")}, "checks": cov.get("checks") or []})
    plan_recs, cal_bodies, q_entries = [], [], []                                  # R03-45 zb: what the cross-item checks read
    for r_ in sorted((r_ for r_ in st.current("FUNDING_PLAN") if r_["body"].get("project") == pid), key=lambda r_: r_["id"]):
        src = {"kind": "FUNDING_PLAN", "id": r_["id"], "rev": r_["revision"], "name": r_.get("name")}
        if later_version("funding-plan", r_["body"].get("schema")):
            not_scanned.append(dict(src, reason="UNSUPPORTED_VERSION")); continue
        plan_recs.append(r_)
        try:
            body = F.plan_body(r_); cov = {}
            from v9.delta import funding_view as FV
            findings += scan_plan(body, context_states=FV._ctx(desk, body), source=src, coverage=cov); scanned.append(src); _item(src, cov)
        except DeltaRefusal as exc:
            not_scanned.append(dict(src, reason=exc.code)); continue
        if terms_ix is None:
            from v9.delta import fterms as _FTM
            terms_ix = _FTM.saved_index(desk)
        st_f, st_s = scan_saved_terms(desk, r_, coverage=cov, index=terms_ix)     # R03-49 wd: opt-in by saving terms; nothing when none are saved
        if st_s is not None:
            findings += st_f; saved_terms.append(st_s)
    for r_ in sorted((r_ for r_ in st.current("FINANCING") if r_["body"].get("project") == pid), key=lambda r_: r_["id"]):     # R03-44 yb: were not scanned
        src = {"kind": "FINANCING", "id": r_["id"], "rev": r_["revision"], "name": r_.get("name")}
        try:
            cov = {}; findings += scan_financing(FN._alt_body(r_), source=src, coverage=cov); scanned.append(src); _item(src, cov)
        except DeltaRefusal as exc:
            not_scanned.append(dict(src, reason=exc.code))
    for r_ in sorted((r_ for r_ in st.current("FIN_COMPARISON") if r_["body"].get("project") == pid), key=lambda r_: r_["id"]):
        src = {"kind": "FIN_COMPARISON", "id": r_["id"], "rev": r_["revision"], "name": r_.get("name")}
        try:
            cs = FN.comparison_state(desk, r_); scanned.append(src); _item(src, {"checks": [{"check": "STALE_OR_UNSOURCED_INPUT", "state": "RAN"}]})
        except (DeltaRefusal, KeyError, IndexError) as exc:
            not_scanned.append(dict(src, reason=getattr(exc, "code", type(exc).__name__))); continue
        if cs.get("state") == "STALE":
            findings.append(finding("STALE_OR_UNSOURCED_INPUT", "MEDIUM", src, {"engine": "financing.comparison_state", "trigger": "COMPARISON_STALE", "comparison": r_["id"],
                                                                                 "stale": [{"what": x["what"], "id": x["id"], "pinned": x["pinned"], "latest": x["latest"]} for x in cs.get("stale") or []]},
                                    evidence={"state": "NOT_EVIDENCED", "cited": [], "not_evidenced": [{"item": x["id"], "origin": "SUPERSEDED"} for x in cs.get("stale") or []]},
                                    clears_if={"kind": "COMPARISON_RERUN", "comparison": r_["id"]}, next_action={"kind": "RERUN_COMPARISON", "comparison": r_["id"]},
                                    proof={"route": "/project/financing/compare", "params": {"cmp": r_["id"], "rev": r_["revision"]}}))
    other_kinds = {}
    for m in rec["body"]["members"]:
        if m["kind"] == "SCHEDULE":
            src = {"kind": "SCHEDULE", "id": m["id"], "rev": m.get("rev"), "name": m.get("label") or m["id"]}
            try:
                c = st.get(m["id"], int(m["rev"]) if m.get("rev") else None); src["rev"] = c["revision"]; src["name"] = c.get("name") or src["name"]
                findings += scan_calendar(c["body"], source=src); scanned.append(src); cal_bodies.append((dict(src), c["body"]))
                cov = {"checks": [{"check": c_, "state": "RAN"} for c_ in CALENDAR_CHECKS] + [{"check": "STALE_OR_UNSOURCED_INPUT", "state": "RAN"}]}; _item(src, cov)
                latest = st.history(m["id"])[-1]["revision"]
                if m.get("rev") and int(latest) > int(c["revision"]):
                    findings.append(_pinned_superseded(src, "SCHEDULE", c["revision"], latest, {"route": "/project/calendar", "params": {"sc": m["id"], "rev": c["revision"]}}))
            except DeltaRefusal as exc:
                not_scanned.append(dict(src, reason=exc.code))
        elif m["kind"] == "QUESTION":
            src = {"kind": "THESIS", "id": m["id"], "rev": m.get("rev"), "name": m.get("label") or m["id"]}
            try:
                ts = TV.store_for(desk); t_ = ts.get(m["id"], int(m["rev"]) if m.get("rev") else None); src["rev"] = t_["version"]; cov = {}
                case_ = ts.case(t_["spec"]["case"]["digest"])
                findings += scan_thesis(t_["spec"], case_, source=src, thesis_id=m["id"], version=t_["version"], coverage=cov); scanned.append(src); q_entries.append((dict(src), t_["spec"], case_))
                mec = evidence_changes(desk, m["id"], read_version=t_["version"], mode="PINNED" if m.get("rev") else "LATEST", source=src, proof_base={})
                findings += mec
                cov.setdefault("checks", []).append({"check": "STALE_OR_UNSOURCED_INPUT", "state": "RAN"})
                cov["checks"].append({"check": "MATERIAL_EVIDENCE_CHANGE", "state": "RAN", "cards": [f_["basis"]["card"] for f_ in mec]}); _item(src, cov)
                latest = ts.get(m["id"])["version"]
                if m.get("rev") and int(latest) > int(t_["version"]):
                    findings.append(_pinned_superseded(src, "QUESTION", t_["version"], latest, {"route": "/thesis", "params": {"company": t_["spec"].get("entity"), "tid": m["id"], "v": t_["version"]}}))
            except DeltaRefusal as exc:
                not_scanned.append(dict(src, reason=exc.code))
        elif m["kind"] != "COMPANY":
            other_kinds[m["kind"]] = other_kinds.get(m["kind"], 0) + 1
    # R03-45 zb (order §10A/§10C): across the project's saved items
    cross = _cross_items(findings, items, plan_recs=plan_recs, cals=cal_bodies, questions=q_entries, pid=pid)
    for f in findings:
        if f["proof"].get("params") is not None:
            f["proof"]["params"] = {"pid": pid, **{k: v for k, v in f["proof"]["params"].items() if v not in (None, "")}}
        for side in ("a", "b"):
            pr = (f["basis"].get(side) or {}).get("proof") if isinstance(f["basis"].get(side), dict) else None
            if pr and pr.get("params") is not None:
                pr["params"] = {"pid": pid, **{k: v for k, v in pr["params"].items() if v not in (None, "")}}
    cos = [m["id"] for m in rec["body"]["members"] if m["kind"] == "COMPANY"]
    _stamp(findings, project=rec.get("name") or pid, company=cos[0] if len(cos) == 1 else None)
    out = _wrap({"kind": "PROJECT", "id": pid, "revision": rec["revision"], "name": rec.get("name")}, findings, scanned, not_scanned)
    _affected(out["findings"])
    out["coverage"] = {"items": items, "not_read": [{"what": "MEMBER_KIND", "kind": k, "count": n} for k, n in sorted(other_kinds.items())] + [{"what": w_} for w_ in NOT_RUN_ALWAYS],
                       "cross": [{"check": "CONFLICTING_SAVED_ASSUMPTIONS", "state": "RAN", "pairs": cross["pairs"], "not_compared": cross["not_compared"]}]}      # R03-45 zb
    if saved_terms:                                                            # R03-49 wd: only when terms are saved (older scans unchanged)
        out["saved_terms"] = saved_terms
        out["coverage"]["not_read"] = [dict(x, except_plans=[t_["plan"] for t_ in saved_terms if t_["state"] == "READ"]) if x.get("what") == "ACCELERATION_CROSS_DEFAULT" else x for x in out["coverage"]["not_read"]]
        tc = terms_conflicts(saved_terms)
        if tc:
            out["terms_conflicts"] = tc
    conn = connect_trends(out["findings"])
    if conn:
        out["connected"] = conn
    return out


def _cross_items(findings, items, *, plan_recs=(), cals=(), questions=(), pid=None) -> dict:
    """R03-45 zb: the checks that compare two saved items (conflicting assumptions) and the per-share trend across questions."""
    fp, sp = conflicts_plans(list(plan_recs), pid=pid)
    fc, sc_ = conflicts_calendars(list(cals), pid=pid)
    fq, sq = conflicts_questions(list(questions), pid=pid)
    findings += fp + fc + fq
    cps_q = [(s_, p_, c_) for s_, p_, c_ in questions if p_.get("template") == "cash_per_share"]
    tc = trend_compatibility(cps_q)
    for it in items:
        if it["source"].get("kind") == "THESIS" and it["source"].get("id") in tc:
            for c_ in it["checks"]:
                if c_["check"] == "CASH_PER_SHARE_DETERIORATION":
                    c_["cross"] = tc[it["source"]["id"]]
    n = len(plan_recs); m = len(cals); k = len(questions)
    return {"pairs": n * (n - 1) // 2 + m * (m - 1) // 2 + k * (k - 1) // 2, "not_compared": sp + sc_ + sq}


def _affected(fs) -> None:
    """R03-45 zb (order §10B): each evidence-change finding names the findings of the same question in this scan (by number and code)."""
    for f in fs:
        if f["code"] == "MATERIAL_EVIDENCE_CHANGE":
            q_ = f["basis"].get("question")
            f["basis"]["affected_findings"] = [{"n": g.get("n"), "code": g["code"]} for g in fs if g is not f and (g.get("source") or {}).get("id") == q_ and (g.get("source") or {}).get("kind") == "THESIS"]


def catalog_checks(card):
    """Read metadata only. No imported observation is promoted into a cash model."""
    import re
    from urllib.parse import urlsplit
    observations = card.get("observations") or []
    if not isinstance(observations, list):
        return {"status": "UNAVAILABLE", "issues": [], "count": 0}
    issues = []
    rc = str(card.get("reporting_currency") or "").split(" ")[0].upper()
    for index, item in enumerate(observations, 1):
        missing = set()
        row = item if isinstance(item, dict) else {}
        def present(key):
            return isinstance(row.get(key), str) and bool(row[key].strip())
        try:
            url = urlsplit(row.get("url") if present("url") else "")
            if not url.hostname or url.scheme not in ("http", "https"):
                missing.add("SOURCE")
        except ValueError:
            missing.add("SOURCE")
        if not present("quote"):
            missing.add("QUOTE")
        if not present("unit"):
            missing.add("UNIT")
        if not present("what"):
            missing.add("MEASURE")
        if not re.fullmatch(r"[+-]?[0-9]+(?:[.][0-9]+)?", str(row.get("value"))):
            missing.add("VALUE")
        unit = str(row.get("unit") or "").upper()
        if rc in ("CAD","USD") and re.match(r"^(CAD|USD)\b", unit) and not unit.startswith(rc):
            missing.add("CURRENCY")
        if row.get("converted"):
            missing.add("CONVERSION")
        if not any(present(k) for k in ("period", "end", "date", "as_of", "period_end")):
            missing.add("PERIOD")
        if missing:
            issues.append({"observation": index, "checks": sorted(missing)})
    return {"status": "CHECKED" if observations else "EMPTY", "count": len(observations), "issues": issues}


def scan_company(desk, tkr: str) -> dict:
    """The company's saved questions, and the projects that hold this company as a member (each scanned as a project). R03-44 yb: the
    coverage says which questions and projects were read and what was not (projects that do not list the company; catalog facts are checked separately for missing evidence)."""
    from v9.delta import research as R, rproject as P, thesis_view as TV
    findings, scanned, not_scanned, projects, items = [], [], [], [], []
    ts = TV.store_for(desk)
    try:
        ids = TV.theses_for(desk, tkr)
    except (DeltaRefusal, OSError, ValueError):
        ids = []
        not_scanned.append({"kind":"THESIS", "id":tkr, "reason":"QUESTION_INDEX_UNAVAILABLE"})
    q_entries = []
    for tid in ids:
        src = {"kind": "THESIS", "id": tid}
        try:
            t_ = ts.get(tid); src["rev"] = t_["version"]; cov = {}; case_ = ts.case(t_["spec"]["case"]["digest"])
            findings += scan_thesis(t_["spec"], case_, source=src, thesis_id=tid, version=t_["version"], coverage=cov); scanned.append(src); q_entries.append((dict(src), t_["spec"], case_))
            mec = evidence_changes(desk, tid, read_version=t_["version"], mode="LATEST", source=src, proof_base={}); findings += mec      # R03-45 zb (§10B)
            cov.setdefault("checks", []).append({"check": "MATERIAL_EVIDENCE_CHANGE", "state": "RAN", "cards": [f_["basis"]["card"] for f_ in mec]})
            items.append({"source": dict(src), "checks": cov.get("checks") or []})
        except DeltaRefusal as exc:
            not_scanned.append(dict(src, reason=exc.code))
    if q_entries:                                                                  # R03-45 zb (§10A/§10C): across this company's saved questions
        cr = _cross_items(findings, items, questions=q_entries)
    _stamp(findings, company=tkr)
    try:
        allp = P.current(desk)
    except (DeltaRefusal, OSError, ValueError):
        allp = []
        not_scanned.append({"kind":"PROJECT", "id":tkr, "reason":"PROJECT_INDEX_UNAVAILABLE"})
    recs = [r_ for r_ in allp if any(m["kind"] == "COMPANY" and m["id"] == tkr for m in r_["body"]["members"])]
    for r_ in sorted(recs, key=lambda r_: r_["id"]):
        s_ = scan_project(desk, r_)
        projects.append({"id": r_["id"], "name": r_.get("name"), "counts": s_["counts"], "classes": s_.get("classes"), "top": s_["findings"][:1], "scanned": len(s_.get("scanned") or []), "not_scanned": len(s_.get("not_scanned") or [])})
        if s_.get("saved_terms"):                                              # R03-49 wd: the first screen names dated vs hypothetical debt findings
            projects[-1]["saved_terms"] = {"dated": sum(t_["dated"] for t_ in s_["saved_terms"]), "hypothetical": sum(t_["hypothetical"] for t_ in s_["saved_terms"]),
                                           "top_dated": next((f for f in s_["findings"] if (f.get("source") or {}).get("kind") == "SAVED_DEBT_TERMS" and f["basis"].get("reading") == "DATED"), None)}
    out = _wrap({"kind": "COMPANY", "id": tkr}, findings, scanned, not_scanned)
    _affected(out["findings"])
    out["projects"] = projects
    conn = connect_trends(out["findings"])                                     # R03-49 wd
    if conn:
        out["connected"] = conn
    from v9.delta import canada_view as CV
    try:
        card = CV.catalog(desk)["companies"].get(tkr)
        out["catalog_checks"] = catalog_checks(card) if isinstance(card, dict) else None
    except (DeltaRefusal, KeyError, AttributeError, TypeError, OSError):
        out["catalog_checks"] = {"status":"UNAVAILABLE", "count":0, "issues":[]}
    out["coverage"] = {"items": items, "projects_read": [p_["id"] for p_ in projects], "projects_not_read": len(allp) - len(recs),
                       "not_read": [{"what": "PROJECTS_WITHOUT_COMPANY", "count": len(allp) - len(recs)}, {"what": "CATALOG_FACTS"}] + [{"what": w_} for w_ in NOT_RUN_ALWAYS]}
    if q_entries:                                                                  # R03-45 zb
        out["coverage"]["cross"] = [{"check": "CONFLICTING_SAVED_ASSUMPTIONS", "state": "RAN", "pairs": cr["pairs"], "not_compared": cr["not_compared"]}]
    return out


# ---------------------------------------------------------------- R03-45 zb (order §10C): conflicting assumptions across two related saved items
# Identity is established only by an allow-list: (a) a recorded relationship between the two items (a revision of the same record, or one
# item's derived_from names the other) or (b) both items cite the SAME source reference for the item (origin SOURCE + identical ref), with
# the same id; for questions, the same case version (same evidence) or the same issuer, reporting date, cutoff and share scale; for FX, the same
# calendar currency, item currency and rate date. Nothing is paired by label or position. Intent, also an allow-list:
#   INTENDED_ALTERNATIVE  a recorded derivation/revision links the two items, or both values are stated as assumptions (declared scenario values);
#   CONTRADICTION         at least one value claims a source (or both cite the same source) and nothing records one as an alternative of the other;
#   INTENT_NOT_RECORDED   otherwise.
# Nothing is merged, chosen or saved: both values are shown with their origin and a link to each item.
INTENTS = ("CONTRADICTION", "INTENDED_ALTERNATIVE", "INTENT_NOT_RECORDED")


def _same(a, b) -> bool:
    fa, fb = _fr(a), _fr(b)
    return (fa == fb) if (fa is not None and fb is not None) else (a == b)


def _side(src, value, origin=None, ref=None, proof=None, **kw) -> dict:
    return {"kind": src.get("kind"), "id": src.get("id"), "rev": src.get("rev"), "name": src.get("name"), "value": value, "origin": origin, "ref": ref, "proof": proof or {}, **kw}


def _conflict(what, ident, field, a, b, *, identity, intent, unit=None, currency=None, date=None, engine) -> dict:
    sev = "MEDIUM" if intent == "CONTRADICTION" else "INFO"
    src = {k: a.get(k) for k in ("kind", "id", "rev", "name")}
    return finding("CONFLICTING_SAVED_ASSUMPTIONS", sev, src, {"engine": engine, "what": what, "item": ident, "field": field, "identity": identity, "intent": intent, "a": a, "b": b,
                                                               "unit": unit, "currency": currency, "date": date},
                   evidence={"state": "PARTLY_CITED" if any(x.get("origin") == "SOURCE" and x.get("ref") for x in (a, b)) and not all(x.get("origin") == "SOURCE" and x.get("ref") for x in (a, b))
                             else ("CITED" if all(x.get("origin") == "SOURCE" and x.get("ref") for x in (a, b)) else "NOT_EVIDENCED"),
                             "cited": [{"item": f'{x.get("name") or x.get("id")} — {ident}', "ref": x["ref"]} for x in (a, b) if x.get("origin") == "SOURCE" and x.get("ref")],
                             "not_evidenced": [{"item": f'{x.get("name") or x.get("id")} — {ident}', "origin": x.get("origin") or "UNKNOWN"} for x in (a, b) if not (x.get("origin") == "SOURCE" and x.get("ref"))]},
                   clears_if={"kind": "CUSTOMER_CHOOSES", "a": a.get("id"), "b": b.get("id")}, next_action={"kind": "INSPECT_BOTH", "a": a.get("name") or a.get("id"), "b": b.get("name") or b.get("id")},
                   proof=a.get("proof") or {})


def _plan_intent(rel, xa, xb) -> tuple:
    if rel:
        return rel, "INTENDED_ALTERNATIVE"
    if xa.get("origin") == "SOURCE" and xb.get("origin") == "SOURCE" and xa.get("ref") and xa.get("ref") == xb.get("ref"):
        return "SAME_SOURCE_REF", "CONTRADICTION"
    return None, None


PLAN_FIELDS = {"obligations": ("PAYMENT", ("amount", "date")), "facilities": ("FACILITY", ("capacity", "expiry", "kind")), "actions": ("RESERVE_RELEASE", ("amount", "date"))}


def conflicts_plans(recs: list, *, pid=None) -> tuple:
    """recs: current FUNDING_PLAN records of one project. Returns (findings, not_compared pairs)."""
    from v9.delta import fplan as F
    out, skipped = [], []
    for i, ra in enumerate(recs):
        for rb in recs[i + 1:]:
            rel = F._relationship(ra, rb); pa, pb = ra["body"], rb["body"]; compared = 0; listed = len(skipped)   # R03-45 lead (s36): per-pair flag, not a scan of the whole list
            sa = {"kind": "FUNDING_PLAN", "id": ra["id"], "rev": ra["revision"], "name": ra.get("name")}; sb = {"kind": "FUNDING_PLAN", "id": rb["id"], "rev": rb["revision"], "name": rb.get("name")}
            for coll, (what, fields) in PLAN_FIELDS.items():
                da = {x.get("id"): x for x in pa.get(coll) or [] if isinstance(x, dict) and (coll != "actions" or x.get("kind") == "TRANSFER")}
                db = {x.get("id"): x for x in pb.get(coll) or [] if isinstance(x, dict) and (coll != "actions" or x.get("kind") == "TRANSFER")}
                for k in sorted(set(da) & set(db) - {None}):
                    xa, xb = da[k], db[k]
                    ident, intent = _plan_intent(rel, xa, xb)
                    if not ident:
                        skipped.append({"a": ra["id"], "b": rb["id"], "item": k, "why": "IDENTITY_NOT_ESTABLISHED"}); continue
                    ca, cb = (xa.get("currency") or pa.get("currency")), (xb.get("currency") or pb.get("currency"))
                    if ca != cb or pa.get("money_unit") != pb.get("money_unit"):
                        skipped.append({"a": ra["id"], "b": rb["id"], "item": k, "why": "DIFFERENT_CURRENCY_OR_UNIT"}); continue
                    compared += 1
                    for fld in fields:
                        if not _same(xa.get(fld), xb.get(fld)):
                            pr = lambda r_: {"route": "/project/funding", "params": {"pid": pid, "plan": r_["id"], "rev": r_["revision"]}}   # noqa: E731
                            out.append(_conflict(what, k, fld, _side(sa, xa.get(fld), xa.get("origin"), xa.get("ref"), pr(ra), label=xa.get("label")), _side(sb, xb.get(fld), xb.get("origin"), xb.get("ref"), pr(rb), label=xb.get("label")),
                                                 identity=ident, intent=intent, unit=pa.get("money_unit"), currency=ca, date=xa.get("date") if fld != "date" else None, engine="saved funding plans (inputs compared; no engine rerun)"))
            if not compared and len(skipped) == listed:
                skipped.append({"a": ra["id"], "b": rb["id"], "item": None, "why": "NO_SHARED_ITEM"})
    return out, skipped


def conflicts_calendars(cals: list, *, pid=None) -> tuple:
    """cals: [(source, body)] at the versions the project reads. FX: the effective rate as each calendar's engine reads it (calendar currency per
    item currency: to_per_from = rate, from_per_to = 1/rate); nothing is converted or flipped beyond that reading."""
    from v9.delta import paycal as PC
    out, skipped = [], []

    def rates(body):
        r_ = {}
        for it in body.get("items") or []:
            f_ = it.get("fx") if isinstance(it, dict) else None; ic = (it or {}).get("currency") or body.get("currency")
            if ic == body.get("currency") or not isinstance(f_, dict) or f_.get("rate") in (None, "") or not f_.get("rate_date"):
                continue
            q_ = _fr(f_.get("rate"))
            if q_ is None or q_ <= 0:
                continue
            eff = q_ if f_.get("convention", PC.FX_CONVENTIONS[0]) == PC.FX_CONVENTIONS[0] else 1 / q_
            r_.setdefault((ic, f_["rate_date"]), []).append({"item": it.get("id"), "rate": f_.get("rate"), "convention": f_.get("convention") or "NOT_DECLARED", "effective": eff, "rate_source": f_.get("rate_source")})
        return r_
    for i, (sa, ba) in enumerate(cals):
        for sb, bb in cals[i + 1:]:
            if ba.get("currency") != bb.get("currency"):
                continue
            ra_, rb_ = rates(ba), rates(bb)
            da_, db_ = (ba.get("derived_from") or {}).get("from_calendar") or {}, (bb.get("derived_from") or {}).get("from_calendar") or {}
            rel = "DERIVED_FROM" if (da_.get("id") == sb.get("id") or db_.get("id") == sa.get("id")) else ("REVISION_OF_SAME_CALENDAR" if sa.get("id") == sb.get("id") else None)
            for key in sorted(set(ra_) & set(rb_), key=str):
                ea, eb = {x["effective"] for x in ra_[key]}, {x["effective"] for x in rb_[key]}
                if len(ea) != 1 or len(eb) != 1 or ea == eb:                  # a calendar disagreeing with itself is disclosed by fxdisclose.input_notes
                    continue
                xa, xb = ra_[key][0], rb_[key][0]
                pr = lambda s_: {"route": "/project/calendar", "params": {"pid": pid, "sc": s_.get("id"), "rev": s_.get("rev")}}   # noqa: E731
                out.append(_conflict("FX_RATE", f"{key[0]}→{ba.get('currency')}", "rate", _side(sa, _f(next(iter(ea))), "SOURCE" if xa.get("rate_source") else "UNKNOWN", xa.get("rate_source"), pr(sa), stated=xa["rate"], convention=xa["convention"], items=[x["item"] for x in ra_[key]]),
                                     _side(sb, _f(next(iter(eb))), "SOURCE" if xb.get("rate_source") else "UNKNOWN", xb.get("rate_source"), pr(sb), stated=xb["rate"], convention=xb["convention"], items=[x["item"] for x in rb_[key]]),
                                     identity="SAME_CURRENCY_PAIR_AND_RATE_DATE", intent="INTENDED_ALTERNATIVE" if rel else "CONTRADICTION", unit=f'{ba.get("currency")} per {key[0]}', currency=ba.get("currency"),
                                     date=key[1], engine="saved payment calendars (rates as each calendar's engine reads them)"))
    return out, skipped


def _origin_of(spec, path) -> str:
    o = next((o for o in spec.get("origins") or [] if o.get("path") in (path, path.split(".")[0])), None)
    return (o or {}).get("origin") or "UNKNOWN"


def _q_intent(oa, ob) -> str:
    if "SOURCE" in (oa, ob):
        return "CONTRADICTION"
    if oa in ("ASSUMPTION", "CUSTOMER_INPUT") and ob in ("ASSUMPTION", "CUSTOMER_INPUT"):
        return "INTENDED_ALTERNATIVE"
    return "INTENT_NOT_RECORDED"


def conflicts_questions(entries: list, *, pid=None) -> tuple:
    """entries: [(source, spec, case)] of saved questions. Reserve release: questions on the same case version (same account and periods by
    construction) stating different project releases for the same period. Share count: two case versions of the same issuer with the same
    reporting date, cutoff and share scale stating different baseline share counts (a case that records itself as a correction of the other is
    a correction, not a conflict)."""
    out, skipped = [], []
    href = lambda s_, sp: {"route": "/thesis", "params": {"company": sp.get("entity"), "tid": s_.get("id"), "v": s_.get("rev")}}    # noqa: E731
    for i, (sa, pa, ca) in enumerate(entries):
        for sb, pb, cb in entries[i + 1:]:
            if pa.get("entity") != pb.get("entity") or (pa.get("case") or {}).get("digest") != (pb.get("case") or {}).get("digest"):
                continue
            ra, rb = (pa.get("base") or {}).get("project_release") or {}, (pb.get("base") or {}).get("project_release") or {}
            for per in sorted(set(ra) & set(rb)):
                if not _same(ra[per], rb[per]):
                    oa, ob = _origin_of(pa, f"project_release.{per}"), _origin_of(pb, f"project_release.{per}")
                    out.append(_conflict("RESERVE_RELEASE", f"project_release.{per}", "value", _side(sa, ra[per], oa, None, href(sa, pa)), _side(sb, rb[per], ob, None, href(sb, pb)),
                                         identity="SAME_CASE_VERSION", intent=_q_intent(oa, ob), unit=pa.get("unit"), currency=pa.get("currency"), date=per, engine="saved questions (scenario inputs compared; same case version)"))
    cases = {}
    for s_, sp, ca in entries:
        cases.setdefault((sp.get("entity"), (sp.get("case") or {}).get("digest")), {"case": ca, "questions": []})["questions"].append(s_)
    keys = sorted(cases, key=str)
    for i, ka in enumerate(keys):
        for kb in keys[i + 1:]:
            if ka[0] != kb[0]:
                continue
            A, B = cases[ka], cases[kb]; ca, cb = A["case"], B["case"]
            va, vb = ((ca.get("shares") or {}).get("baseline") or {}).get("value"), ((cb.get("shares") or {}).get("baseline") or {}).get("value")
            sha, shb = [x.strip() for x in str(ca.get("unit") or "").split(";")][1:], [x.strip() for x in str(cb.get("unit") or "").split(";")][1:]
            if va in (None, "") or vb in (None, ""):
                skipped.append({"a": ka[1], "b": kb[1], "why": "SHARE_COUNT_NOT_STATED"}); continue
            if ca.get("as_of") != cb.get("as_of") or (ca.get("information_cutoff") != cb.get("information_cutoff")) or sha != shb:
                skipped.append({"a": ka[1], "b": kb[1], "why": "DIFFERENT_REPORTING_BASIS"}); continue
            corr = [x for x in (ca, cb) if str((x.get("revision") or {}).get("kind", "")).startswith("CORRECTION")]
            if corr:
                skipped.append({"a": ka[1], "b": kb[1], "why": "RECORDED_CORRECTION"}); continue
            if _same(va, vb):
                continue
            qa, qb = A["questions"][0], B["questions"][0]
            out.append(_conflict("SHARE_COUNT", f'{ka[0]} shares.baseline', "value",
                                 _side(qa, va, "CASE_EVIDENCE", None, href(qa, entries[[e_[0] for e_ in entries].index(qa)][1]), questions=[q.get("id") for q in A["questions"]], case_version=ca.get("version")),
                                 _side(qb, vb, "CASE_EVIDENCE", None, href(qb, entries[[e_[0] for e_ in entries].index(qb)][1]), questions=[q.get("id") for q in B["questions"]], case_version=cb.get("version")),
                                 identity="SAME_ISSUER_REPORTING_DATE_AND_SCALE", intent="CONTRADICTION", unit=sha[0] if sha else None, currency=None, date=ca.get("as_of"),
                                 engine="saved question cases (baseline share counts compared)"))
    return out, skipped


# ---------------------------------------------------------------- R03-45 zb (order §10B): ingested filing / document revisions linked to findings
_ENGINE_CASE = ("accounts", "interest", "obligations", "long_obligations", "release_conditions", "shares", "periods", "window_years", "window_choices")


def evidence_changes(desk, tid: str, *, read_version: int, mode: str, source: dict, proof_base: dict) -> list:
    """Change cards (changes.ChangeStore, written when a later filing or document version was ingested for this question) linked to what a
    project or company reads. mode PINNED: the project reads `read_version`; every card that revised it or a later version is listed (the earlier
    research is unchanged; review is required when the answer or its inputs changed). mode LATEST: the version read is the revised one; the card
    that produced it is listed when it changed a financial input. Each card is checked against the question journal (spec digests) before use."""
    from v9.delta import changes as CH, thesis_view as TV
    try:
        cards = CH.ChangeStore(desk.root / "changes").records()
    except (OSError, ValueError, DeltaRefusal):
        return []
    st = TV.store_for(desk); out = []
    for r_ in cards:
        c_ = r_.get("card") or {}
        if c_.get("thesis_id") != tid:
            continue
        ov, nv = int((c_.get("old") or {}).get("version") or 0), int((c_.get("new") or {}).get("version") or 0)
        if (mode == "PINNED" and not (ov >= read_version and nv > read_version)) or (mode == "LATEST" and nv != read_version):
            continue
        try:
            so, sn = st.get(tid, ov), st.get(tid, nv)
        except DeltaRefusal:
            continue
        if so["spec"].get("spec_digest") != c_["old"].get("spec_digest") or sn["spec"].get("spec_digest") != c_["new"].get("spec_digest"):
            continue                                                               # a card that does not match the journal is never used
        if c_.get("kind") == "NO_FINANCIAL_CHANGE" and mode == "LATEST":
            continue
        try:
            co = st.case(so["spec"]["case"]["digest"]); cn = st.case(sn["spec"]["case"]["digest"])
        except DeltaRefusal:
            co, cn = {}, {}
        chg = [x for x in c_.get("case_input_changes") or [] if str(x.get("path", "")).split(".")[0] in _ENGINE_CASE]
        st_o, st_n = (c_.get("old") or {}).get("status"), (c_.get("new") or {}).get("status")
        concl = "CHANGES" if st_o != st_n else ("MARGIN_ONLY" if (c_.get("old") or {}).get("binding") != (c_.get("new") or {}).get("binding") else "UNCHANGED")
        review = (mode == "PINNED" and (concl != "UNCHANGED" or bool(chg))) or (mode == "LATEST" and concl == "CHANGES")
        srcs = lambda cs: [{"title": x.get("title"), "url": x.get("url"), "available_at": x.get("available_at"), "period": x.get("period")} for x in (cs.get("sources") or [])][:6]   # noqa: E731
        pubs = [x.get("published_or_available") for x in ((c_.get("times") or {}).get("sources") or []) if x.get("published_or_available")]
        ent = sn["spec"].get("entity")
        basis = {"engine": "changes.ChangeStore (change cards) + question journal", "card": r_.get("card_id"), "kind": c_.get("kind"), "kind_reason": c_.get("kind_reason"), "question": tid,
                 "reads": "EARLIER_VERSION" if mode == "PINNED" else "REVISED_VERSION", "read_version": read_version, "old_version": ov, "new_version": nv,
                 "changes": [{"path": x["path"], "old": x.get("old"), "new": x.get("new")} for x in chg[:12]], "changes_not_shown": max(0, len(chg) - 12),
                 "other_changed_paths": sum(1 for x in c_.get("case_input_changes") or [] if str(x.get("path", "")).split(".")[0] not in _ENGINE_CASE),
                 "original_sources": srcs(co), "revised_sources": srcs(cn), "publication": sorted(pubs)[-1] if pubs else None,
                 "cutoff": [(c_.get("times") or {}).get("old", {}).get("information_cutoff"), (c_.get("times") or {}).get("new", {}).get("information_cutoff")],
                 "affected_assumptions": [x["path"] for x in c_.get("scenario_input_changes") or []][:12],
                 "calculation": {"old_status": st_o, "new_status": st_n, "old_binding": (c_.get("old") or {}).get("binding"), "new_binding": (c_.get("new") or {}).get("binding"), "first_changed": c_.get("first_changed")},
                 "conclusion": concl, "review_required": review,
                 "briefs": [{"route": "/thesis/brief", "params": {"company": ent, "tid": tid, "v": v}, "version": v} for v in sorted({ov, nv})],
                 "dependents": {"notebooks": [n_.get("notebook_id") for n_ in (c_.get("dependents") or {}).get("notebooks") or []],
                                "stress_requests": [x.get("stress_id") for x in (c_.get("dependents") or {}).get("stress_requests") or []]},
                 "unit": sn["spec"].get("unit"), "currency": sn["spec"].get("currency"), "date": sorted(pubs)[-1] if pubs else None}
        sev = "MEDIUM" if (mode == "PINNED" and review) or concl == "CHANGES" else "INFO"
        out.append(finding("MATERIAL_EVIDENCE_CHANGE", sev, dict(source), basis,
                           evidence={"state": "CITED" if pubs else "NOT_EVIDENCED", "cited": [{"item": s_.get("title") or s_.get("url"), "ref": s_.get("url") or s_.get("title")} for s_ in ((c_.get("times") or {}).get("sources") or [])][:6],
                                     "not_evidenced": [] if pubs else [{"item": r_.get("card_id"), "origin": "NOT_STATED"}]},
                           clears_if={"kind": "REVISION_REVIEWED", "question": tid, "version": nv}, next_action={"kind": "OPEN_CHANGE_CARD", "card": r_.get("card_id"), "question": tid, "version": nv},
                           proof={"route": "/inbox", "params": {"card": r_.get("card_id")}}))
    return out


# ---------------------------------------------------------------- R03-45 zb (order §09): the fields of every finding, stated or named as missing
# Per code: which basis keys carry the affected amount (first present wins), whether an obligation and a date apply. A field that applies but has
# no value is NOT_STATED (never zero); a field the code does not concern is NOT_APPLICABLE.
FACT_AMOUNT = {"RUNWAY_BELOW_HORIZON": ("unpaid",), "FIRST_UNMET_PAYMENT": ("unpaid", "unpaid_at_most", "unpaid_computed", "shortfall", "value"), "FLOOR_BREACH": ("value",),
               "RESTRICTED_CASH_COUNTED_AS_USABLE": ("held_not_payable", "short", "without_unpaid"), "MATURITY_WALL": ("gap",), "UNDRAWN_FACILITY_CONDITIONAL": ("gross",),
               "PUT_OR_ACCELERATION_DATE": ("cash_amount",), "DILUTION_OVERHANG": ("principal", "amount"), "FINANCING_DEPENDENCE": ("without_unpaid",),
               "UNDATED_INPUT_DECIDES": ("unpaid_dated", "amount"), "CASH_PER_SHARE_BELOW_THRESHOLD": ("value",), "CASH_PER_SHARE_DETERIORATION": ("value",)}
FACT_OBLIGATION = {"RUNWAY_BELOW_HORIZON", "FIRST_UNMET_PAYMENT", "RESTRICTED_CASH_COUNTED_AS_USABLE", "UNDRAWN_FACILITY_CONDITIONAL", "PUT_OR_ACCELERATION_DATE", "FINANCING_DEPENDENCE",
                   "UNDATED_INPUT_DECIDES", "DILUTION_OVERHANG", "CONFLICTING_SAVED_ASSUMPTIONS"}
FACT_NO_DATE = {"STALE_OR_UNSOURCED_INPUT", "FX_QUOTATION_CONFLICT", "SINGLE_ASSUMPTION_CONTROLS", "RESULT_NOT_DETERMINED"}
NUMERIC_FIELDS = ("amount", "capacity", "rate", "value")
PER_SHARE = {"CASH_PER_SHARE_BELOW_THRESHOLD", "CASH_PER_SHARE_DETERIORATION"}


def _scenario(f) -> str:
    b = f["basis"]; c = f["code"]; k = (f.get("source") or {}).get("kind")
    if k == "DEBT_TERMS":                                                     # R03-48 wf
        return "STATED_TERMS"
    if k == "FINANCING":
        return "DRAFT_ALTERNATIVE"
    if c == "MATURITY_WALL":
        return "STATED_INPUT_RULE"
    if c == "FINANCING_DEPENDENCE" or b.get("trigger") == "RELEASE_RELIED_ON":
        return "RERUN_WITHOUT_ONE_ITEM"
    if c == "SINGLE_ASSUMPTION_CONTROLS":
        return "OPEN_QUESTION_CANDIDATES"
    if c == "CONFLICTING_SAVED_ASSUMPTIONS":
        return "TWO_SAVED_ITEMS"
    if k == "SCHEDULE":
        return "WORST_TESTED_ORDER" if c == "FIRST_UNMET_PAYMENT" else "SAVED_INPUTS"
    if k == "THESIS":
        return "BASE_CASE"
    if b.get("classification") in ("ORDER_DEPENDENT", "ALLOCATION_DEPENDENT") or b.get("depends_on"):
        return "DEPENDS_ON_" + str(b.get("depends_on") or _CLS_DEP.get(b.get("classification")) or "INPUT")
    return "ALL_TESTED" if b.get("unpaid_by_scenario") is not None or c in ("FIRST_UNMET_PAYMENT", "RUNWAY_BELOW_HORIZON") else "SAVED_INPUTS"


_CLS_DEP = {"ORDER_DEPENDENT": "SAME_DAY_ORDER", "ALLOCATION_DEPENDENT": "ALLOCATION", "UNKNOWN_INPUT": "INPUT_UNKNOWN"}


def facts(f: dict, ctx: dict) -> dict:
    """The order's §09 fields of one finding: company, project, scenario, amount (with what it measures), currency and unit, date, payment or
    obligation. Each is {state: STATED|NOT_STATED|NOT_APPLICABLE, value}. Read from the finding's own basis and its item; nothing is inferred."""
    b = f["basis"]; c = f["code"]
    st = lambda v: {"state": "STATED", "value": v} if v not in (None, "", []) else {"state": "NOT_STATED", "value": None}   # noqa: E731
    na = {"state": "NOT_APPLICABLE", "value": None}
    amt = na
    if c in FACT_AMOUNT:
        key = next((k for k in FACT_AMOUNT[c] if b.get(k) not in (None, "")), FACT_AMOUNT[c][0])
        amt = dict(st(b.get(key)), measures="per_share" if c in PER_SHARE else ("period_value" if key == "value" else key))
    if c == "CONFLICTING_SAVED_ASSUMPTIONS" and b.get("field") in NUMERIC_FIELDS:     # the two values compared; neither is chosen
        amt = {"state": "STATED", "value": [(b.get("a") or {}).get("value"), (b.get("b") or {}).get("value")], "measures": "two_values"}
    date = na if c in FACT_NO_DATE else st(b.get("date") or b.get("without_date") or b.get("period") or (b.get("horizon_end") if c == "MATURITY_WALL" else None))
    ob = na if c not in FACT_OBLIGATION else st(b.get("payment") or b.get("item") or b.get("action") or b.get("instrument") or b.get("alternative") or b.get("without_payment"))
    ccy = b.get("currency") or ctx.get("currency"); unit = (f'{ccy} per share' if c in PER_SHARE and ccy else b.get("unit") or ctx.get("unit"))
    return {"company": st(ctx.get("company")), "project": st(ctx.get("project")), "scenario": {"state": "STATED", "value": _scenario(f)}, "amount": amt,
            "currency": st(ccy), "unit": st(unit) if amt["state"] != "NOT_APPLICABLE" else na, "date": date, "obligation": ob}


def _stamp(fs: list, **ctx) -> list:
    for f in fs:
        if "facts" not in f:
            f["facts"] = facts(f, ctx)
        else:                                                                     # a project or company fills what the item could not state
            for k in ("company", "project"):
                if f["facts"][k]["state"] == "NOT_STATED" and ctx.get(k):
                    f["facts"][k] = {"state": "STATED", "value": ctx[k]}
    return fs


def _wrap(subject, findings, scanned, not_scanned) -> dict:
    fs = _sorted(findings)
    for n, f in enumerate(fs, 1):
        f["n"] = n
    return {"schema": SCHEMA, "derived": True, "saved": False, "subject": subject, "computed_at": datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"), "build": build(),
            "counts": {s_: sum(1 for f in fs if f["severity"] == s_) for s_ in SEVERITIES}, "classes": {c_: sum(1 for f in fs if f.get("class") == c_) for c_ in CLASSES}, "findings": fs, "scanned": scanned, "not_scanned": not_scanned,
            "statement": "computed at read time from the saved inputs by the existing engines; nothing was saved; not a recommendation to buy, sell or hold"}


def build() -> dict:
    try:
        from v9.delta import protection_view as PV
        i = PV.installed()
        return {"package": "yuclaw", "version": i.get("version"), "record_sha256": i.get("record_sha256"), "state": i.get("state")}
    except Exception:                                                              # noqa: BLE001 -- identity is a label, never a reason to refuse
        return {"package": "yuclaw", "version": None, "record_sha256": None, "state": "NOT_INSTALLED_PACKAGE"}


# ---------------------------------------------------------------- R03-48 wf (order s15): stated debt terms (debtterms.py), read on request
DEBT_TERMS_CHECKS = ("PUT_OR_ACCELERATION_DATE", "FLOOR_BREACH", "UNDRAWN_FACILITY_CONDITIONAL")


def scan_debt_terms(plan: dict, terms: dict, *, source: dict | None = None) -> list:
    """Findings of a stated-debt-terms reading, in the ORIGINAL families (no new code): an acceleration or cross-default -> PUT_OR_ACCELERATION_DATE,
    a positive minimum balance breached -> FLOOR_BREACH (a covenant event, not a missed payment), a draw lost after a covenant event ->
    UNDRAWN_FACILITY_CONDITIONAL. Class HYPOTHETICAL (the terms are typed for the reading and never saved). One finding per item: the worst
    counterfactual is kept and every counterfactual it appears in is listed. The plan, its result and its digest are unchanged."""
    from v9.delta import debtterms as DT, fplan as FP
    r = DT.run(plan, terms); unit = plan.get("money_unit"); ccy = FP.money_unit(plan["money_unit"])[0]
    src = dict(source or {}, kind="DEBT_TERMS"); ev_item = {"_name": "debt terms", "origin": "SOURCE" if terms.get("basis") == "SOURCE" else "ASSUMPTION", "ref": terms.get("ref")}
    amounts = {o["id"]: FP._amount_in_plan(plan, o) for o in plan.get("obligations") or []}
    acts = {a["id"]: a for a in plan.get("actions") or []}; best = {}

    def keep(key, f, n):
        sev = SEV_ORDER[f["severity"]]
        if key not in best or sev < SEV_ORDER[best[key]["severity"]]:
            f["basis"]["counterfactuals"] = sorted(set((best.get(key) or {}).get("basis", {}).get("counterfactuals", [])) | {n})
            best[key] = f
        else:
            best[key]["basis"]["counterfactuals"] = sorted(set(best[key]["basis"]["counterfactuals"]) | {n})
    for n, c in enumerate(r["counterfactuals"], 1):
        # R03-52 xd (XD-SPLIT-03): consequences read allocation-aware (debtterms.exact_reading): a payment the tested rules leave short but a
        # split of the eligible cash pays is named under not_confirmed, never counted as newly unpaid (R03-51: HIGH from the raw state)
        chg = (c.get("exact") or {}).get("changed_vs_plan", c["changed_vs_plan"])
        bad = sorted(k for k, v in chg.items() if v["counterfactual"] not in ("PAID", DT.ALLOCATION_DEPENDENT))
        nc = sorted(k for k, v in chg.items() if v["counterfactual"] == DT.ALLOCATION_DEPENDENT)
        for i, a in c["accelerated"].items():
            moved = [m for m in c["moved"] if m["id"] in terms["instruments"][i]["obligations"]]
            amt = sum((Fraction(str(amounts[m["id"]])) for m in moved), Fraction(0))
            keep(("ACC", i), finding("PUT_OR_ACCELERATION_DATE", "HIGH" if bad else "INFO", src,
                                     {"engine": "debtterms.run (stated terms; counterfactual copy run by fplan.run)", "kind": "ACCELERATION", "instrument": i, "item": i, "date": a["effective"], "path": a["path"],
                                      "cross_default": len(a["path"]) > 2, "moved": [m["id"] for m in moved], "cash_amount": _f(amt), "newly_unpaid": bad, "not_confirmed": nc, "choices": c["choices"], "unit": unit, "currency": ccy},
                                     evidence=_evidence(ev_item), clears_if={"kind": "TERMS_STATED", "items": [f"{i} acceleration / cure terms"]},
                                     next_action={"kind": "CONFIRM_SETTLEMENT_TERMS", "instrument": i}), n)
        for b in c["reserve_breaches"]:
            t = next(x for x in terms["triggers"] if x["id"] == b["trigger"])
            keep(("MIN", b["trigger"], b["date"]), finding("FLOOR_BREACH", "HIGH", src,
                                               {"engine": "debtterms.run (MIN_CASH)", "kind": "MIN_CASH", "trigger": b["trigger"], "date": b["date"], "period": b["date"], "value": b.get("cash_after"),
                                                "threshold": str(t["on"]["amount"]), "choices": c["choices"], "unit": unit, "currency": ccy},
                                               evidence=_evidence(ev_item), clears_if={"kind": "TERMS_STATED", "items": [f"{b['trigger']} minimum balance"]}, next_action={"kind": "FIND_TERMS", "items": [f"{b['trigger']} minimum balance"]}), n)
        for d in c["draws_removed"]:
            a = acts.get(d["action"]) or {}
            keep(("DRAW", d["action"]), finding("UNDRAWN_FACILITY_CONDITIONAL", "MEDIUM", src,
                                               {"engine": "debtterms.run (conditional draw)", "kind": "COVENANT_CONDITION", "item": d["action"], "trigger": d["trigger"], "gross": a.get("gross"), "date": a.get("date"),
                                                "newly_unpaid": bad, "not_confirmed": nc, "choices": c["choices"], "unit": unit, "currency": ccy},
                                               evidence=_evidence(ev_item, a), clears_if={"kind": "DRAW_CONFIRMED", "item": d["action"]}, next_action={"kind": "CONFIRM_FACILITY_AVAILABILITY", "facility": a.get("facility")}), n)
    for f in best.values():                                                   # in every counterfactual: no condition to name
        if len(f["basis"]["counterfactuals"]) == len(r["counterfactuals"]):
            f["basis"]["choices"] = {}
    return _stamp(_sorted(list(best.values())), currency=ccy, unit=unit)


# ---------------------------------------------------------------- R03-49 wd (order 3D)
def _simultaneous(plan, source, unit, proof, k, max_evals, coverage) -> list:
    """FINANCING_DEPENDENCE for k draws or issues failing TOGETHER (fstress.removals): one finding per minimal breaking set of two or more
    items (single items are the check above). Bounded; past the bound the coverage says ABSTAINED with the sets not tried."""
    from v9.delta import fstress as FS
    try:
        r = FS.removals(plan, k=k, max_evals=max_evals or FS.DEFAULT_EVALS)
    except DeltaRefusal as exc:
        _cov(coverage, "FINANCING_DEPENDENCE_SIMULTANEOUS", "NOT_RUN", why=exc.code); return []
    acts = {a["id"]: a for a in plan.get("actions") or []}; out = []
    tried = {tuple(t["removed"]): t for t in r["tried"]}
    for m in r["minimal_breaking"]:
        if len(m) < 2:
            continue
        t = tried[tuple(m)]; fs_ = t["first_shortfall"] or {}
        out.append(finding("FINANCING_DEPENDENCE", "MEDIUM", source, {"engine": "fstress.removals (fplan.run rerun without the set)", "item": " + ".join(m), "items": m, "simultaneous": True, "kind": "SET",
                                                                     "without_payment": fs_.get("obligation"), "without_date": fs_.get("date"), "newly_unpaid": t["newly_short"], "unit": unit,
                                                                     "base_state": "ALL_PAID" if r["base"]["outcome"] == "WORKS" else "ALREADY_FAILS"},
                           evidence=_evidence(*(acts.get(i) for i in m)), clears_if={"kind": "FINANCING_CONFIRMED", "item": " + ".join(m), "items": m}, next_action={"kind": "CONFIRM_FINANCING", "item": " + ".join(m), "items": m}, proof=proof))
    _cov(coverage, "FINANCING_DEPENDENCE_SIMULTANEOUS", "RAN" if r["state"] == "COMPLETE" else "LIMITED", k=k, evaluations=r["evaluations"], sizes=r["sizes"], search=r["state"])
    return out


DT_ALLOC = "ALLOCATION_DEPENDENT"                                            # debtterms.ALLOCATION_DEPENDENT (R03-52 xd)


def scan_saved_terms(desk, plan_rec, *, coverage=None, index=None) -> tuple:
    """The financing terms SAVED with this plan version (NOTE yuclaw.plan-financing-terms/1), read again now. Two kinds of findings, never mixed:
    reading DATED (follows from the saved dated terms with no assumed event: stated interest payments that leave a listed payment unpaid; class
    POTENTIAL) and reading HYPOTHETICAL (an acceleration, cross-default, covenant breach or lost draw that needs an event; class HYPOTHETICAL).
    Unsupported terms make any conclusion that depends on them unsupported (RESULT_NOT_DETERMINED, INCOMPLETE). Terms saved on another
    version of the plan are named and not read on this one. Returns (findings, summary) or ([], None) when nothing is saved."""
    from v9.delta import fplan as F, fterms as FTM
    sv = index.get(plan_rec["id"]) if index is not None else FTM.saved_for(desk, plan_rec["id"])
    dil = _saved_dilution(sv, plan_rec, coverage) if sv is not None else []        # R03-51 xd (LIM-10 / LIM-23): saved warrant and conversion terms
    if sv is None or not sv["body"].get("debt"):
        if dil:
            pb = F_plan_body(plan_rec)
            return _stamp(dil, company=pb.get("entity"), currency=pb.get("currency"), unit=pb.get("money_unit")), {
                "plan": f'{plan_rec["id"]}@{plan_rec["revision"]}', "terms": f'{sv["id"]}@{sv["revision"]}', "dated": 0, "hypothetical": 0, "unsupported": 0, "dilution": len(dil), "state": "DILUTION_ONLY"}
        return [], None
    plan_key = f'{plan_rec["id"]}@{plan_rec["revision"]}'
    src = {"kind": "SAVED_DEBT_TERMS", "id": sv["id"], "rev": sv["revision"], "name": sv.get("name") or "saved financing terms", "plan": plan_key}
    proof = {"route": "/project/funding/debt", "params": {"plan": plan_rec["id"]}}
    unit = F.plan_body(plan_rec).get("money_unit")
    summ = {"plan": plan_key, "terms": f'{sv["id"]}@{sv["revision"]}', "dated": 0, "hypothetical": 0, "unsupported": 0}
    if sv["body"]["plan"]["rev"] != plan_rec["revision"]:
        f = finding("STALE_OR_UNSOURCED_INPUT", "INFO", src, {"engine": "fterms.saved_for", "reading": "TERMS_ON_OTHER_VERSION", "trigger": "TERMS_SAVED_ON_OTHER_PLAN_VERSION", "pinned": sv["body"]["plan"]["rev"], "latest": plan_rec["revision"]},
                    clears_if={"kind": "TERMS_SAVED_ON_THIS_VERSION", "plan": plan_key}, next_action={"kind": "REVIEW_AND_SAVE_TERMS", "plan": plan_key}, proof=proof)
        _cov(coverage, "ACCELERATION_CROSS_DEFAULT", "NOT_RUN", why="TERMS_ON_OTHER_VERSION", terms=summ["terms"])
        return [f], dict(summ, state="TERMS_ON_OTHER_VERSION")
    plan = F.plan_body(plan_rec); debt = sv["body"]["debt"]
    try:
        res = FTM.run(plan, debt)
        t1 = FTM._to_v1(debt, plan, F.run(plan))[0]
        hyp = scan_debt_terms(plan, t1, source=src)
    except DeltaRefusal as exc:
        f = finding("RESULT_NOT_DETERMINED", "MEDIUM", src, {"engine": "fterms.run", "reading": "UNSUPPORTED_TERMS", "state": exc.code, "problems": [{"item": summ["terms"], "code": exc.code}], "unit": unit},
                    clears_if={"kind": "TERMS_COMPUTE", "items": [summ["terms"]]}, next_action={"kind": "FIX_TERMS", "items": [summ["terms"]]}, proof=proof)
        _cov(coverage, "ACCELERATION_CROSS_DEFAULT", "NOT_RUN", why=exc.code, terms=summ["terms"])
        return [f], dict(summ, state="NOT_COMPUTED", unsupported=1)
    out = []
    ev_item = {"_name": "saved financing terms", "origin": "SOURCE" if debt.get("basis") == "SOURCE" else "ASSUMPTION", "ref": debt.get("ref")}
    for f in hyp:                                                              # the same families as the typed reading, kept HYPOTHETICAL
        f["source"] = src; f["basis"]["reading"] = "HYPOTHETICAL"; f["class"] = class_of(f["code"], f["severity"], src, f["basis"]); f["proof"] = proof; out.append(f)
    wi = res.get("with_interest")
    if wi:
        base_bad = {k for k, v in res["plan"]["obligation_states"].items() if v != "PAID"}
        # R03-52 xd (XD-SPLIT-04): read allocation-aware (fterms allocation_exact): a payment the tested rules leave short but a split of the
        # eligible cash pays is not a FAILED_OBLIGATION (R03-51: HIGH from the raw state); it is named under not_confirmed. When only such
        # payments are new, the finding is MEDIUM ALLOCATION_DEPENDENT (as on the plan page), never a confirmed failure.
        wx = (res.get("allocation_exact") or {}).get("with_interest") or {}
        sts = wx.get("obligation_states") or wi["obligation_states"]
        new = sorted(k for k, v in sts.items() if v == "SHORT_WHEN_DUE" and k not in base_bad)
        nc = sorted(k for k, v in sts.items() if v == DT_ALLOC and k not in base_bad)
        if new or nc:
            fs_ = (wx.get("first_confirmed") if new else wx.get("first_shortfall")) or wi["first_shortfall"] or {}
            conf = bool(new)
            out.append(finding("FIRST_UNMET_PAYMENT", "HIGH" if conf else "MEDIUM", src, {"engine": "fterms.run (stated interest added as payments; fplan.run; allocexact)", "reading": "DATED", "trigger": "STATED_INTEREST",
                                                                   "classification": "FAILED_OBLIGATION" if conf else "ALLOCATION_DEPENDENT", "id": fs_.get("obligation"), "date": fs_.get("date"),
                                                                   "newly_unpaid": new if conf else nc, "not_confirmed": nc if conf else [], **({} if conf else {"depends_on": "ALLOCATION"}),
                                                                   "interest_payments": [{"id": a["id"], "date": a["date"], "amount": a["amount"]} for a in wi["added_payments"]], "unit": unit},
                               evidence=_evidence(ev_item), clears_if={"kind": "INTEREST_TERMS_CONFIRMED", "items": [a["id"] for a in wi["added_payments"]]},
                               next_action={"kind": "CONFIRM_INTEREST_TERMS", "items": sorted({a["id"].split("-")[1] for a in wi["added_payments"]})}, proof=proof))
    na = res.get("terms_not_applied") or []                                     # R03-52 xd (XD-NOTICE-06): e.g. a notice requirement, named
    if res["unsupported_terms"] or na:
        names = [u["term"] for u in res["unsupported_terms"]] + [f'{x["trigger"]} {x["term"]}' for x in na]
        out.append(finding("RESULT_NOT_DETERMINED", "MEDIUM", src, {"engine": "fterms.run", "reading": "UNSUPPORTED_TERMS", "state": "TERMS_NOT_MODELLED", "terms": names,
                                                                    "problems": [{"item": u["term"], "code": "NOT_MODELLED", "detail": u["explanation"]} for u in res["unsupported_terms"]]
                                                                    + [{"item": f'{x["trigger"]} {x["term"]}', "code": "NOT_APPLIED", "detail": "stated in the saved terms and not applied by the reading"} for x in na], "unit": unit},
                           evidence=_evidence(ev_item), clears_if={"kind": "TERMS_MODELLED_OR_RULED_OUT", "items": names}, next_action={"kind": "FIND_TERMS", "items": names}, proof=proof))
    summ.update(state="READ", dated=sum(1 for f in out if f["basis"].get("reading") == "DATED"), hypothetical=sum(1 for f in out if f["basis"].get("reading") == "HYPOTHETICAL"),
                unsupported=len(res["unsupported_terms"]) + len(na), concentration=[{k: b.get(k) for k in ("start", "end", "amount", "share", "concentrated")} for b in res["concentration"]["plan"] if b.get("concentrated")],
                day_counts=sorted({(v.get("interest") or {}).get("day_count") for v in debt.get("instruments", {}).values() if (v.get("interest") or {}).get("day_count")}),
                instruments={i: {"day_count": (v.get("interest") or {}).get("day_count"), "rates": [(r_.get("from"), r_.get("rate")) for r_ in (v.get("interest") or {}).get("rates") or []],
                                 "obligations": sorted(v.get("obligations") or [])} for i, v in sorted(debt.get("instruments", {}).items())},
                triggers=sorted((t_.get("instrument"), (t_.get("on") or {}).get("kind"), str((t_.get("on") or {}).get("amount") or (t_.get("on") or {}).get("date") or ""), t_.get("cure_days")) for t_ in debt.get("triggers") or []))
    _cov(coverage, "ACCELERATION_CROSS_DEFAULT", "RAN", terms=summ["terms"], dated=summ["dated"], hypothetical=summ["hypothetical"])
    if dil:
        out += dil; summ["dilution"] = len(dil)
    return _stamp(out, company=plan.get("entity"), currency=plan.get("currency"), unit=unit), summ


def F_plan_body(plan_rec):
    from v9.delta import fplan as F
    return F.plan_body(plan_rec)


def _saved_dilution(sv, plan_rec, coverage) -> list:
    """R03-51 xd (LIM-10, LIM-23, FN-10): the warrant and conversion terms SAVED with this plan version, read again now (warrants.reading over
    the plan). DILUTION_OVERHANG, never counted as issued: MEDIUM when a total at a listed price is NOT DETERMINED (no fraction rule, no
    reference price, an unknown redemption) or when no maximum number of shares is stated (no floor, no share limit); INFO for the largest
    determined issuance at the listed prices (scenarios, not forecasts). Terms saved on another plan version are not read on this one."""
    from v9.delta import fplan as F, warrants as WR
    dil = sv["body"].get("dilution")
    if not dil or sv["body"]["plan"]["rev"] != plan_rec["revision"]:
        return []
    plan_key = f'{plan_rec["id"]}@{plan_rec["revision"]}'
    src = {"kind": "SAVED_DEBT_TERMS", "id": sv["id"], "rev": sv["revision"], "name": sv.get("name") or "saved financing terms", "plan": plan_key}
    proof = {"route": "/project/funding/dilution", "params": {"plan": plan_rec["id"]}}
    plan = F.plan_body(plan_rec)
    try:
        rd = WR.reading(dil, plan)
    except DeltaRefusal as exc:
        _cov(coverage, "DILUTION_TERMS", "NOT_RUN", why=exc.code, terms=f'{sv["id"]}@{sv["revision"]}')
        return [finding("RESULT_NOT_DETERMINED", "MEDIUM", src, {"engine": "warrants.reading", "reading": "UNSUPPORTED_TERMS", "state": exc.code, "problems": [{"item": f'{sv["id"]}@{sv["revision"]}', "code": exc.code}], "unit": plan.get("money_unit")},
                        clears_if={"kind": "TERMS_COMPUTE", "items": [f'{sv["id"]}@{sv["revision"]}']}, next_action={"kind": "FIX_TERMS", "items": [f'{sv["id"]}@{sv["revision"]}']}, proof=proof)]
    ev_item = {"_name": "saved dilution terms", "origin": "SOURCE" if dil.get("basis") == "SOURCE" else "ASSUMPTION", "ref": dil.get("ref")}
    base = {"engine": "warrants.reading (saved dilution terms)", "reading": "DILUTION_TERMS", "shares_before": rd["shares_before"], "share_unit": "single shares", "unit": plan.get("money_unit")}
    out = []
    nd = [a for a in rd["aggregate"] if a["state"] != "DETERMINED"]
    if nd:
        blocked = sorted({i for a in nd for i in a["blocked"]})
        why = sorted({r_.get("blocked_by") or ("REDEMPTION_UNKNOWN" if r_["redemption"] == "REDEEMED" else r_["state"]) for r_ in rd["rows"] if r_["instrument"] in blocked and r_["new_shares"] is None}
                     | ({"REDEMPTION_UNKNOWN"} if any(a.get("bounds") for a in nd) else set()))
        out.append(finding("DILUTION_OVERHANG", "MEDIUM", src, dict(base, state="UNDETERMINED", trigger="TOTAL_NOT_DETERMINED", prices=sorted({a["price"] for a in nd}, key=lambda x: WR._pf(x)), blocked=blocked, why=why),
                           evidence=_evidence(ev_item), clears_if={"kind": "TERMS_STATED", "items": blocked}, next_action={"kind": "FIND_TERMS", "items": blocked}, proof=proof))
    if rd["potential_unbounded"]:
        out.append(finding("DILUTION_OVERHANG", "MEDIUM", src, dict(base, state="POTENTIAL", trigger="NO_SHARE_MAXIMUM", instruments=list(rd["potential_unbounded"])),
                           evidence=_evidence(ev_item), clears_if={"kind": "TERMS_STATED", "items": list(rd["potential_unbounded"])}, next_action={"kind": "FIND_TERMS", "items": list(rd["potential_unbounded"])}, proof=proof))
    det = [a for a in rd["aggregate"] if a["state"] == "DETERMINED" and WR._pf(a["new_shares"]) > 0]
    if det:
        top = max(det, key=lambda a: (WR._pf(a["new_shares"]), a["price"]))
        out.append(finding("DILUTION_OVERHANG", "INFO", src, dict(base, state="POTENTIAL", trigger="LARGEST_AT_LISTED_PRICES", price=top["price"], method=top["warrant_method"], new_shares=top["new_shares"],
                                                                     new_vs_after=top["denominators"]["new_vs_after"], potential_total=rd["potential_total"],
                                                                     # R03-52 xd (LIM-23 / ENG-R0352-24): the per-share answer at every listed price (exact, never 0 when unknown)
                                                                     per_share=[{k: a.get(k) for k in ("price", "warrant_method", "cash_per_share_before", "cash_per_diluted_share", "shares_after", "cash_after", "why")}
                                                                                for a in rd.get("aggregate_cash") or []]),
                           evidence=_evidence(ev_item), clears_if={"kind": "NONE_NEEDED"}, next_action={"kind": "FIND_TERMS", "items": sorted({r_["instrument"] for r_ in rd["rows"]})}, proof=proof))
    _cov(coverage, "DILUTION_TERMS", "RAN", terms=f'{sv["id"]}@{sv["revision"]}', findings=len(out))
    return out


def terms_conflicts(saved: list) -> list:
    """Saved terms of two plans of one project that state DIFFERENT terms for an instrument of the same name (day count, rate periods, the
    obligations it covers, its triggers): named side by side, never resolved, never a choice between them."""
    out = []
    rd = [t for t in saved if t.get("state") == "READ"]
    for a, b in ((x, y) for n, x in enumerate(rd) for y in rd[n + 1:]):
        for i in sorted(set(a["instruments"]) & set(b["instruments"])):
            for fld in ("day_count", "rates", "obligations"):
                if a["instruments"][i][fld] != b["instruments"][i][fld]:
                    out.append({"instrument": i, "field": fld, "a": {"plan": a["plan"], "terms": a["terms"], "value": a["instruments"][i][fld]},
                                "b": {"plan": b["plan"], "terms": b["terms"], "value": b["instruments"][i][fld]}, "intent": "INTENT_NOT_RECORDED",
                                "statement": "two saved readings state different terms for the same instrument name; neither is preferred; a conclusion that depends on this field is not supported until the source is found"})
        ta = [t for t in a["triggers"] if t[0] in b["instruments"]]; tb = [t for t in b["triggers"] if t[0] in a["instruments"]]
        if ta != tb:
            out.append({"instrument": None, "field": "triggers", "a": {"plan": a["plan"], "terms": a["terms"], "value": ta}, "b": {"plan": b["plan"], "terms": b["terms"], "value": tb},
                        "intent": "INTENT_NOT_RECORDED", "statement": "the saved covenant and acceleration triggers differ; neither is preferred"})
    return out


def connect_trends(findings: list) -> list:
    """Per saved question: a per-share trend finding and a changed filing on the same question are shown together (the trend was computed on
    the version the question reads; the changed filing may move it). Derived; nothing saved; no new finding is made."""
    by = {}
    for f in findings:
        s_ = f.get("source") or {}
        if s_.get("kind") != "THESIS":
            continue
        k = s_.get("id")
        if f["code"] in PER_SHARE:
            by.setdefault(k, {"per_share": [], "changes": []})["per_share"].append(f.get("n"))
        elif f["code"] == "MATERIAL_EVIDENCE_CHANGE":
            by.setdefault(k, {"per_share": [], "changes": []})["changes"].append({"n": f.get("n"), "card": f["basis"].get("card"), "reads": f["basis"].get("reads")})
    return [{"question": k, "per_share_findings": v["per_share"], "changed_filings": v["changes"],
             "statement": "the per-share trend is computed from the version the question reads; a filing changed since then may change it: re-read the question on the changed filing before relying on the trend"}
            for k, v in sorted(by.items()) if v["per_share"] and v["changes"]]


EXPLAIN = {   # R03-49 wd: per family, what triggers it, its effect, its uncertainty and the next useful evidence (EN; FR below)
    "RUNWAY_BELOW_HORIZON": ("a listed payment is short in every tested scenario before the horizon end", "the plan as saved does not pay what it lists by the horizon", "only as good as the listed inflows and payments", "a source for the largest inflow and the payment dates"),
    "FIRST_UNMET_PAYMENT": ("the first listed payment not paid in full when due", "that payment and any later ones may be missed", "order- or allocation-dependent results say so; otherwise computed from saved inputs", "a source for the payment and the cash that should cover it"),
    "FLOOR_BREACH": ("cash falls below a stated minimum while payments are still made", "a covenant notice or breach, not a missed payment", "depends on the stated minimum and the test dates", "the covenant clause (amount, test dates, cure period)"),
    "RESTRICTED_CASH_COUNTED_AS_USABLE": ("restricted cash or an unsourced release pays a listed payment", "the payment may not be payable from that cash", "depends on the release terms", "the release clause or the account restriction"),
    "MATURITY_WALL": ("listed payments up to the horizon exceed opening cash plus undrawn availability", "the plan relies on inflows that are not yet in hand", "potential, not a computed shortfall", "the refinancing or inflow sources"),
    "UNDRAWN_FACILITY_CONDITIONAL": ("a draw depends on a condition or facility availability", "the draw may not be available when needed", "conditional: no probability is stated", "the facility conditions and the lender's confirmation"),
    "PUT_OR_ACCELERATION_DATE": ("a put, acceleration or cross-default moves a payment earlier", "a larger or earlier payment than listed", "needs the event; hypothetical unless the terms are sourced and triggered", "the acceleration, cure and cross-default clauses"),
    "DILUTION_OVERHANG": ("conversions or warrants could create shares", "per-share values fall if they are issued", "potential: issued shares are counted only when determined", "the conversion and exercise terms, caps and share limits"),
    "FINANCING_DEPENDENCE": ("removing one or several stated draws or issues leaves a listed payment unpaid", "the plan depends on that financing arriving", "hypothetical: the financing may arrive", "a commitment letter, signed facility or closed issue"),
    "FX_QUOTATION_CONFLICT": ("a currency rate is quoted in conflicting directions or units", "an amount may be converted the wrong way", "incomplete until the quotation is fixed", "the rate source with its quotation direction"),
    "UNDATED_INPUT_DECIDES": ("an undated input decides whether a payment is made", "the result changes with the date chosen", "incomplete: the date is not stated", "the date of that input"),
    "STALE_OR_UNSOURCED_INPUT": ("a decisive input is unsourced, superseded or read from an earlier version", "the result may not describe the current facts", "incomplete", "the current source of that input"),
    "SINGLE_ASSUMPTION_CONTROLS": ("one assumption alone decides the answer", "a small change in it flips the conclusion", "hypothetical", "a source for that assumption"),
    "CASH_PER_SHARE_BELOW_THRESHOLD": ("cash per share is below the stated threshold", "the per-share question fails", "computed from the saved case", "the share count and cash at the period end"),
    "RESULT_NOT_DETERMINED": ("the engines cannot compute or answer from what is saved, or the answer depends on terms that are not modelled", "no conclusion is supported for that item", "incomplete", "the missing or unsupported input named in the finding"),
    "CASH_PER_SHARE_DETERIORATION": ("cash per share falls across periods", "less cash behind each share", "computed; the cause is named (cash, shares, both)", "the filings of the periods compared"),
    "MATERIAL_EVIDENCE_CHANGE": ("a filing the question relies on has changed", "the saved answer may no longer hold", "incomplete while the question reads the earlier version", "the changed filing, read again"),
    "CONFLICTING_SAVED_ASSUMPTIONS": ("two saved items state different values for the same input", "conclusions depending on it are not supported", "the intent is named; never resolved", "the source that decides between them"),
}
EXPLAIN_FR = {
    "RUNWAY_BELOW_HORIZON": ("un paiement listé est insuffisant dans chaque scénario testé avant la fin de l’horizon", "le plan enregistré ne paie pas ce qu’il liste d’ici la fin de l’horizon", "ne vaut que ce que valent les encaissements et paiements listés", "une source pour l’encaissement le plus important et les dates de paiement"),
    "FIRST_UNMET_PAYMENT": ("le premier paiement listé non payé en entier à l’échéance", "ce paiement et les suivants peuvent être manqués", "un résultat dépendant de l’ordre ou de l’affectation le dit ; sinon calculé à partir des données enregistrées", "une source pour le paiement et la trésorerie qui doit le couvrir"),
    "FLOOR_BREACH": ("la trésorerie passe sous un minimum indiqué alors que les paiements sont faits", "un avis ou un manquement à une clause, pas un paiement manqué", "dépend du minimum indiqué et des dates de test", "la clause (montant, dates de test, délai de remédiation)"),
    "RESTRICTED_CASH_COUNTED_AS_USABLE": ("une trésorerie soumise à restriction ou une libération non sourcée paie un paiement listé", "le paiement peut ne pas être payable avec cette trésorerie", "dépend des modalités de libération", "la clause de libération ou la restriction du compte"),
    "MATURITY_WALL": ("les paiements listés jusqu’à l’horizon dépassent la trésorerie d’ouverture et les disponibilités non tirées", "le plan repose sur des encaissements pas encore acquis", "potentiel, pas une insuffisance calculée", "les sources de refinancement ou d’encaissement"),
    "UNDRAWN_FACILITY_CONDITIONAL": ("un tirage dépend d’une condition ou de la disponibilité d’une facilité", "le tirage peut ne pas être disponible au besoin", "conditionnel : aucune probabilité n’est indiquée", "les conditions de la facilité et la confirmation du prêteur"),
    "PUT_OR_ACCELERATION_DATE": ("une option de vente, une exigibilité anticipée ou un défaut croisé avance un paiement", "un paiement plus important ou plus tôt que listé", "exige l’événement ; hypothétique sauf si les modalités sont sourcées et déclenchées", "les clauses d’exigibilité, de remédiation et de défaut croisé"),
    "DILUTION_OVERHANG": ("des conversions ou bons pourraient créer des actions", "les valeurs par action baissent s’ils sont exercés", "potentiel : les actions émises ne sont comptées que si elles sont déterminées", "les modalités de conversion et d’exercice, plafonds et limites d’actions"),
    "FINANCING_DEPENDENCE": ("retirer un ou plusieurs tirages ou émissions indiqués laisse un paiement listé impayé", "le plan dépend de l’arrivée de ce financement", "hypothétique : le financement peut arriver", "une lettre d’engagement, une facilité signée ou une émission conclue"),
    "FX_QUOTATION_CONFLICT": ("un taux de change est coté dans des sens ou unités contradictoires", "un montant peut être converti dans le mauvais sens", "incomplet tant que la cotation n’est pas fixée", "la source du taux avec son sens de cotation"),
    "UNDATED_INPUT_DECIDES": ("une donnée non datée décide si un paiement est fait", "le résultat change avec la date choisie", "incomplet : la date n’est pas indiquée", "la date de cette donnée"),
    "STALE_OR_UNSOURCED_INPUT": ("une donnée décisive est non sourcée, remplacée ou lue sur une version antérieure", "le résultat peut ne pas décrire les faits actuels", "incomplet", "la source actuelle de cette donnée"),
    "SINGLE_ASSUMPTION_CONTROLS": ("une seule hypothèse décide de la réponse", "un petit changement inverse la conclusion", "hypothétique", "une source pour cette hypothèse"),
    "CASH_PER_SHARE_BELOW_THRESHOLD": ("la trésorerie par action est sous le seuil indiqué", "la question par action échoue", "calculé à partir du cas enregistré", "le nombre d’actions et la trésorerie à la fin de la période"),
    "RESULT_NOT_DETERMINED": ("les moteurs ne peuvent ni calculer ni répondre à partir des données enregistrées, ou la réponse dépend de modalités non modélisées", "aucune conclusion n’est étayée pour cet élément", "incomplet", "la donnée manquante ou non prise en charge nommée dans le constat"),
    "CASH_PER_SHARE_DETERIORATION": ("la trésorerie par action baisse d’une période à l’autre", "moins de trésorerie derrière chaque action", "calculé ; la cause est nommée (trésorerie, actions, les deux)", "les documents des périodes comparées"),
    "MATERIAL_EVIDENCE_CHANGE": ("un document sur lequel la question s’appuie a changé", "la réponse enregistrée peut ne plus tenir", "incomplet tant que la question lit la version antérieure", "le document modifié, relu"),
    "CONFLICTING_SAVED_ASSUMPTIONS": ("deux éléments enregistrés indiquent des valeurs différentes pour la même donnée", "les conclusions qui en dépendent ne sont pas étayées", "l’intention est nommée ; jamais tranchée", "la source qui les départage"),
}
from v9.delta import frtypo as _frtypo_rs  # noqa: E402
EXPLAIN_FR = {k: tuple(_frtypo_rs.fr(x) for x in v) for k, v in EXPLAIN_FR.items()}


def explain(f: dict, lang: str = "en") -> dict:
    """Source, trigger, effect, uncertainty and next useful evidence of one finding, in words (derived; nothing saved)."""
    tr, ef, un, nx = (EXPLAIN_FR if lang == "fr" else EXPLAIN)[f["code"]]
    s_ = f.get("source") or {}; cls = f.get("class")
    return {"source": {"kind": s_.get("kind"), "id": s_.get("id"), "rev": s_.get("rev")}, "trigger": tr, "effect": ef, "uncertainty": f"{cls}: {un}" if lang != "fr" else f"{cls}{chr(160)}: {un}", "next_evidence": nx,
            "next_action": (f.get("next_action") or {}).get("kind")}
