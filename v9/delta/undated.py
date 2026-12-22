"""R03-48 wf (IR42-01; owner choice TIMING-UNDATED stays open): an opt-in, read-time reading of a shortfall next to items of unknown date,
under a STATED UPPER BOUND per undated item. Contract yuclaw.undated-bound-reading/1. The default answer (fcontrol TIMING_DECIDES:
UNKNOWN_INPUT) is unchanged; nothing is saved.

Rule (narrow on purpose; earlier general proofs failed, R03-42/R03-43): only plans whose undated items are all RECEIPTS, and whose actions are
only DRAW or EQUITY (no transfer, settlement, conversion or redemption whose execution depends on cash or dates). Every undated receipt is
placed at its stated upper bound, on the opening date, into an unrestricted pool of its entity (the most cash, the earliest, the widest use
any date could give it). In this ledger a receipt only adds cash and every payment takes greedily from its eligible pools, so no other date
or smaller amount can leave more eligible cash at any later moment. If a payment is still short when due in every tested scenario, it is
CANNOT_CURE_WITHIN_STATED_BOUNDS; otherwise MAY_BE_CURED (the bound placement that pays it is shown). Outside the scope, or without a bound
for every undated item: NOT_AVAILABLE, and the default answer stands. Worker prototype; a separate small-domain enumeration checks it in
tests/test_v10_r0348_wf_undated.py; it is not an accepted proof."""
from __future__ import annotations

import copy
from fractions import Fraction as Fr

from v9.delta import fplan as FP

SCHEMA = "yuclaw.undated-bound-reading/1"
SCOPE_ACTIONS = ("DRAW", "EQUITY")
SAVED_SCHEMA = "yuclaw.fplan-undated-bounds/1"        # R03-49 wx: the stated bounds SAVED on a plan revision (fplan-semantics/4.1 only)
DEFAULT_READING = "UNKNOWN_INPUT"                    # the default answer next to it is unchanged (owner choice TIMING-UNDATED stays open)


def validate_saved(x) -> None:
    """R03-49 wx: {"schema": SAVED_SCHEMA, "bounds": {receipt id: {"max_amount", "basis": SOURCE|ASSUMPTION, "ref"?}}} (1 to 32 receipts)."""
    from fractions import Fraction
    from v9.delta.contracts import DeltaRefusal
    if not isinstance(x, dict) or x.get("schema") != SAVED_SCHEMA or set(x) - {"schema", "bounds"} or not isinstance(x.get("bounds"), dict) or not 1 <= len(x["bounds"]) <= 32:
        raise DeltaRefusal("FPLAN_INPUT", f"undated bounds: written as {SAVED_SCHEMA} with 1 to 32 bounds")
    for k, b in x["bounds"].items():
        if not isinstance(k, str) or not k or not isinstance(b, dict) or set(b) - {"max_amount", "basis", "ref"} or b.get("basis") not in ("SOURCE", "ASSUMPTION"):
            raise DeltaRefusal("FPLAN_INPUT", f"undated bound {k!r}: a maximum amount and its basis (SOURCE or ASSUMPTION)")
        v = str(b.get("max_amount") or "")
        if not v or any(c not in "0123456789." for c in v) or v.count(".") > 1 or Fraction(v) < 0:
            raise DeltaRefusal("FPLAN_INPUT", f"undated bound {k}: the maximum is a non-negative decimal")
        if b["basis"] == "SOURCE" and not (isinstance(b.get("ref"), str) and b["ref"].strip()):
            raise DeltaRefusal("FPLAN_INPUT", f"undated bound {k}: a SOURCE basis names its reference")


def saved_reading(plan: dict) -> dict | None:
    """R03-49 wx: the reading under the bounds saved with this plan revision (labelled saved), or None. The plan's own answer (default
    UNKNOWN_INPUT where an undated item decides) is never replaced; both are shown side by side."""
    x = plan.get("undated_bounds")
    if not x:
        return None
    p = copy.deepcopy(plan); p.pop("undated_bounds", None)
    rd = reading(p, x["bounds"])
    unused = sorted(set(x["bounds"]) - set(rd.get("undated") or []))
    return dict(rd, saved=True, saved_schema=SAVED_SCHEMA, default_reading=DEFAULT_READING, **({"bounds_not_used": unused} if unused else {}),
                statement="the bounds saved with this plan version; the default reading (an undated item decides) is unchanged and shown beside it")


def reading(plan: dict, bounds: dict) -> dict:
    if any(a.get("kind") not in SCOPE_ACTIONS for a in plan.get("actions") or []):
        return {"schema": SCHEMA, "derived": True, "saved": False, "default_unchanged": True, "state": "NOT_AVAILABLE", "reason": "OUT_OF_SCOPE_ACTION"}
    res = FP.run(plan)
    undated = [k["item"] for k in res.get("kept_out") or [] if k.get("reason") == "TIMING_UNKNOWN"] + [b["action"] for b in res.get("blocked") or [] if b.get("code") == "TIMING_UNKNOWN"]
    out = {"schema": SCHEMA, "derived": True, "saved": False, "undated": undated, "default_unchanged": True}
    rec = {r_["id"]: r_ for r_ in plan.get("receipts") or []}
    why = None
    if not undated:
        why = "NO_UNDATED_ITEM"
    elif any(u not in rec for u in undated) or any(o.get("date") in (None, "") for o in plan.get("obligations") or []):
        why = "OUT_OF_SCOPE_ITEM"
    elif any(u not in bounds for u in undated):
        why = "BOUND_NOT_STATED"
    else:
        for u in undated:
            b = bounds[u]
            try:
                ok = Fr(str(b.get("max_amount"))) >= 0 and b.get("basis") in ("SOURCE", "ASSUMPTION")
            except (ValueError, ZeroDivisionError):
                ok = False
            if not ok:
                why = "BOUND_NOT_STATED"
    if why:
        return out | {"state": "NOT_AVAILABLE", "reason": why}
    day0 = (plan.get("opening") or {}).get("as_of")
    # R03-51 xf (XF-UNDATED-01): placing every undated receipt at its maximum on the opening date is NOT the best case for a later payment:
    # an earlier payment can use that cash first (opening 0; A 5 on Feb 1, P 5 on Mar 1; U up to 5: on the opening date U pays A and P is
    # short, but U on Feb 2 pays P). Rule now: CANNOT_CURE only by a bound that holds for every date: in this ledger every step is monotone
    # (a receipt adds; a payment takes min(due, balance) pool by pool; a transfer moves min(stated, balance)), so extra cash leaves every
    # balance at P's due moment at least as high and raises the total by at most the sum of the bounds; hence the cash eligible for P rises
    # by at most that sum. P cannot be cured when its unpaid amount exceeds the sum in every tested scenario. MAY_BE_CURED needs a witness:
    # a tested placement date (the opening date, each event date up to P's due date and the day after each) at which P is not short.
    # Otherwise NOT_DETERMINED_WITHIN_STATED_BOUNDS (the amount could reach P; no tested date shows it).
    from datetime import date as _dt, timedelta as _td
    from v9.delta.allocation import fs as _xs
    tot = sum((Fr(str(bounds[u]["max_amount"])) for u in undated), Fr(0))

    def placed(on):
        p = copy.deepcopy(plan)
        for r_ in p["receipts"]:
            if r_["id"] in undated:
                r_.update({"date": on, "timing": "CONFIRMED", "amount": str(bounds[r_["id"]]["max_amount"]), "permitted_uses": FP.ANY})
                r_.pop("restriction", None)
        return FP.run(p)
    runs = {day0: placed(day0)}
    per, detail = {}, {}
    for oid, st in res["obligation_states"].items():
        if st == "PAID":
            continue
        unp = [x["unpaid"] for s_ in res["scenarios"] for x in s_["outcomes"]["obligations"] if x["id"] == oid]
        due = next((x["date"] for s_ in res["scenarios"] for x in s_["outcomes"]["obligations"] if x["id"] == oid), None)
        grouped = any(oid in (g_.get("payments") or []) for g_ in res.get("same_day") or [])     # a same-day priority could move it: no bound claimed
        if st == "SHORT_WHEN_DUE" and not grouped and unp and all(u_ is not None and Fr(str(u_)) > tot for u_ in unp):
            per[oid] = "CANNOT_CURE_WITHIN_STATED_BOUNDS"; detail[oid] = {"unpaid_least": _xs(min(Fr(str(u_)) for u_ in unp)), "bounds_total": _xs(tot)}
            continue
        cands = [day0]
        for e_ in sorted({x["date"] for s_ in res["scenarios"][:1] for x in s_["outcomes"]["rows"] if x.get("date")}):
            if due and e_ <= due:
                cands += [e_, (_dt.fromisoformat(e_) + _td(1)).isoformat()]
        wit = None; wit_order = None
        # R03-52 xf (XF52-UNDATED-SAMEDAY-01): a placement on a payment day pays the target only in some same-day order (a source published
        # that day with no time cannot say which). A date that pays it in every tested order is preferred; otherwise the witness is
        # labelled as needing a same-day order (the date AND the order decide), never as the date alone.
        for on in list(dict.fromkeys(c_ for c_ in cands if c_ and (not due or c_ <= due)))[:40]:
            if on not in runs:
                runs[on] = placed(on)
            st_on = runs[on].get("obligation_states", {}).get(oid)
            if st_on == "PAID":
                wit = on; wit_order = None; break
            if st_on not in (None, "SHORT_WHEN_DUE") and wit is None:
                wit = on; wit_order = st_on
        per[oid] = "MAY_BE_CURED" if wit else "NOT_DETERMINED_WITHIN_STATED_BOUNDS"
        detail[oid] = {"witness_date": wit, "bounds_total": _xs(tot)}
        if wit and wit_order:
            detail[oid] |= {"witness_needs_same_day_order": True, "witness_state": wit_order}
    return out | {"state": "READ", "bounds": {u: {"max_amount": str(bounds[u]["max_amount"]), "basis": bounds[u]["basis"]} for u in undated}, "placed_on": day0,
                  "obligations": per, "detail": detail, "statement": "within the stated bounds only; the default reading (an undated item decides) is unchanged"}


T = {"en": {"default": "Default reading (unchanged): an item of unknown date may change the result, so no answer is given for {o}.", "saved_h": "Saved with this plan version (your stated bounds)", "default_h": "Default reading",
            "CANNOT_CURE_WITHIN_STATED_BOUNDS": "{o}: still short even if every undated item arrived at its stated maximum on {d} or on any other date (bounds you stated).",
            "MAY_BE_CURED": "{o}: an undated item within its stated bound could pay it; the date decides.",
            "MAY_BE_CURED_ORDER": "{o}: an undated item within its stated bound could pay it, but only if it arrives on {w} in a particular same-day order (before or after that day's payments); no tested date pays it in every same-day order, so the date and the same-day order decide.",
            "NOT_DETERMINED_WITHIN_STATED_BOUNDS": "{o}: within the stated bounds the undated items could reach this payment, but no tested date shows it paid; not decided.",
            "na": "No reading under stated bounds: {r}. The answer stays: an item of unknown date may change the result.",
            "r": {"NO_UNDATED_ITEM": "no item of unknown date", "OUT_OF_SCOPE_ACTION": "the plan has a transfer, settlement or conversion", "OUT_OF_SCOPE_ITEM": "an undated item is not a receipt",
                  "BOUND_NOT_STATED": "a maximum amount and its basis are not stated for every undated item"}},
     "fr": {"default": "Lecture par défaut (inchangée) : un élément de date inconnue peut changer le résultat ; aucune réponse n'est donc donnée pour {o}.", "saved_h": "Enregistré avec cette version du plan (vos bornes indiquées)", "default_h": "Lecture par défaut",
            "CANNOT_CURE_WITHIN_STATED_BOUNDS": "{o} : toujours en manque même si chaque élément sans date arrivait à son maximum indiqué le {d} ou à toute autre date (bornes indiquées par vous).",
            "MAY_BE_CURED": "{o} : un élément sans date, dans sa borne indiquée, pourrait le payer ; la date décide.",
            "MAY_BE_CURED_ORDER": "{o} : un élément sans date, dans sa borne indiquée, pourrait le payer, mais seulement s’il arrive le {w} dans un certain ordre le même jour (avant ou après les paiements de ce jour) ; aucune date testée ne le paie dans tout ordre le même jour : la date et l’ordre le même jour décident.",
            "NOT_DETERMINED_WITHIN_STATED_BOUNDS": "{o} : dans les bornes indiquées, les éléments sans date pourraient atteindre ce paiement, mais aucune date testée ne le montre payé ; non tranché.",
            "na": "Aucune lecture selon des bornes indiquées : {r}. La réponse reste : un élément de date inconnue peut changer le résultat.",
            "r": {"NO_UNDATED_ITEM": "aucun élément de date inconnue", "OUT_OF_SCOPE_ACTION": "le plan comporte un virement, un règlement ou une conversion", "OUT_OF_SCOPE_ITEM": "un élément sans date n’est pas un encaissement",
                  "BOUND_NOT_STATED": "un montant maximal et sa base ne sont pas indiqués pour chaque élément sans date"}}}


def html(rd, lang, *, esc) -> str:
    L = T["fr" if lang == "fr" else "en"]
    if rd["state"] != "READ":
        return f'<p data-undated-bound="NOT_AVAILABLE">{esc(L["na"].format(r=L["r"][rd["reason"]]))}</p>'
    det = rd.get("detail") or {}

    def key(k, v):                                                              # R03-52 xf (XF52-UNDATED-SAMEDAY-01)
        return "MAY_BE_CURED_ORDER" if v == "MAY_BE_CURED" and (det.get(k) or {}).get("witness_needs_same_day_order") else v
    return "".join(f'<p data-undated-bound="{esc(v)}" data-obligation="{esc(k)}">{esc(L[key(k, v)].format(o=k, d=rd["placed_on"], w=(det.get(k) or {}).get("witness_date") or "—"))}</p>' for k, v in rd["obligations"].items())


def side_by_side(rd, lang, *, esc) -> str:
    """R03-49 wx: the default reading and the saved stated-bound reading in two columns (no choice is recorded; the default stays)."""
    L = T["fr" if lang == "fr" else "en"]
    obs = sorted(rd.get("obligations") or {}) if rd.get("state") == "READ" else []
    left = "".join(f'<p data-undated-default="{DEFAULT_READING}" data-obligation="{esc(k)}">{esc(L["default"].format(o=k))}</p>' for k in obs) or f'<p data-undated-default="{DEFAULT_READING}">{esc(L["default"].format(o="—"))}</p>'
    return (f'<div class="row" data-undated-side-by-side="1"><section data-undated-col="default"><h4>{esc(L["default_h"])}</h4>{left}</section>'
            f'<section data-undated-col="saved"><h4>{esc(L["saved_h"])}</h4>{html(rd, lang, esc=esc)}</section></div>')


from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(T)                                                         # French typography (no-break space before : ; ! ?)
