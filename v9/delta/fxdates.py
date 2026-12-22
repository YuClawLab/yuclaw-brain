"""R03-49 wx (order s3A, gap 4): financing actions and transfers stated in another currency on a /4.1 plan with dated rates.

Which date's rate applies to a draw, an equity issue, a repayment or a transfer in another currency is a fact the plan does not state: the
day the cash moves, the day it was priced, the day the company converts it, or (for a transfer out of a balance that was converted at the
opening) the opening date. The engine never picks one. Such an item stays OUT of the plan's own run (fx_blocked, code
FX_ACTION_DATE_RULE_NOT_STATED or FX_TRANSFER_NOT_CONVERTED), so the plan's coverage statement is withheld, and the plan is ALSO read once
per candidate date, side by side (contract yuclaw.fx-date-candidates/1, derived, never saved):

  draw / equity / repayment   candidate 1 = the action's own date (the day the cash moves); candidate 2 = a date the customer states on the
                              action (fx_alt_date, with an optional fx_alt_label such as "pricing date"), if any
  transfer                    candidate 1 = the opening date (the date its source balance was converted); candidate 2 = the transfer's
                              own date; candidate 3 = fx_alt_date, if stated

Variant k converts every such item at its k-th candidate date (the latest stated rate dated on or before it, exactly, then settled under
the plan's settlement rule); an item without a k-th candidate leaves that variant NOT_STATED, and a candidate with no usable rate leaves it
RATE_NOT_USABLE (with the code). Nothing else of the plan changes. Redemptions and mixed settlements in another currency are kept out
(FX_ACTION_NOT_SUPPORTED) with no variant."""
from __future__ import annotations

import copy

SCHEMA = "yuclaw.fx-date-candidates/1"
ACTION_CODE = "FX_ACTION_DATE_RULE_NOT_STATED"
TRANSFER_CODE = "FX_TRANSFER_NOT_CONVERTED"
UNSUPPORTED_CODE = "FX_ACTION_NOT_SUPPORTED"
FIELDS = {"DRAW": ("gross",), "EQUITY": ("gross",), "REPAY": ("amount",), "TRANSFER": ("amount",)}
MAX_VARIANTS = 3


def candidates(plan: dict, a: dict) -> list:
    out = []
    if a["kind"] == "TRANSFER" and (plan.get("opening") or {}).get("as_of"):
        out.append({"label": "SOURCE_CONVERSION_DATE", "date": plan["opening"]["as_of"]})
    if a.get("date"):
        out.append({"label": "TRANSFER_DATE" if a["kind"] == "TRANSFER" else "ACTION_DATE", "date": a["date"]})
    if a.get("fx_alt_date"):
        out.append({"label": "STATED_OTHER_DATE", "date": a["fx_alt_date"], **({"what": str(a["fx_alt_label"])[:80]} if a.get("fx_alt_label") else {})})
    seen, uniq = set(), []
    for c in out:
        if c["date"] not in seen:
            seen.add(c["date"]); uniq.append(c)
    return uniq[:MAX_VARIANTS]


def blocked_record(plan: dict, a: dict) -> dict:
    """The typed reason a foreign action is out of the plan's own run (only on a plan that states rates)."""
    if a["kind"] not in FIELDS:
        return {"code": UNSUPPORTED_CODE, "detail": f"a {a['kind'].lower()} in another currency is not converted here; it is kept out of the calculation"}
    code = TRANSFER_CODE if a["kind"] == "TRANSFER" else ACTION_CODE
    return {"code": code, "detail": "which date's rate applies is not stated; the plan is read at each candidate date side by side", "candidates": candidates(plan, a)}


def _convert_into(plan: dict, a: dict, field: str, on: str) -> dict:
    """The fxcarry conversion of a[field] on date `on` (exact, then settled under the plan's rule); refusal -> DeltaRefusal (typed)."""
    from v9.delta import fplan as FP, fxcarry as FX
    from v9.delta.contracts import DeltaRefusal
    pccy, pscale = FP.money_unit(plan["money_unit"])
    v, rec = FX.plan_amount(plan, dict(a, amount=a[field]), "amount", on, pccy, pscale)
    if v is None:
        raise DeltaRefusal(rec["code"], rec["detail"])
    return dict(rec, field=field)


def _summary(res: dict) -> dict:
    s0 = res["scenarios"][0]["outcomes"] if res.get("scenarios") else {}
    obs = sorted(s0.get("obligations") or [], key=lambda o: (o.get("date") or "", o["id"]))
    fu = next((o for o in obs if o.get("state") != "PAID" and o.get("unpaid") not in (None, "0")), None)
    single = len({s_["outcomes"].get("unpaid_total") for s_ in res.get("scenarios") or []}) == 1
    return {"obligation_states": res.get("obligation_states"), "first_unpaid": fu and {k: fu.get(k) for k in ("id", "date", "due", "unpaid")},
            "unpaid_total": s0.get("unpaid_total") if single else None, "end_cash": s0.get("end_cash") if single else None}


def side_by_side(plan: dict, res: dict) -> dict | None:
    """One reading per candidate date (see the module text); None when no foreign financing action or transfer waits on a rate date."""
    from v9.delta import fplan as FP
    from v9.delta.contracts import DeltaRefusal
    bl = [b for b in res.get("fx_blocked") or [] if b.get("code") in (ACTION_CODE, TRANSFER_CODE)]
    if not bl:
        return None
    n = max(len(b.get("candidates") or []) for b in bl)
    variants = []
    for k in range(n):
        p = copy.deepcopy(plan); acts = {a["id"]: a for a in p.get("actions") or []}; used = []; state = "COMPUTED"; why = None
        for b in bl:
            cs = b.get("candidates") or []
            if k >= len(cs):
                state, why = "NOT_STATED", {"item": b["item"], "missing": "a candidate date"}; break
            a = acts[b["item"]]
            try:
                for fld in FIELDS[a["kind"]]:
                    rec = _convert_into(plan, a, fld, cs[k]["date"]); used.append(dict(rec, item=a["id"], label=cs[k]["label"], date=cs[k]["date"]))
                    a[fld] = rec["plan_amount"]
                fee = a.get("fee") or {}
                if fee.get("amount") not in (None, "", "0") and a["kind"] in ("DRAW", "EQUITY"):
                    rec = _convert_into(plan, dict(a, fee_amount=fee["amount"]), "fee_amount", cs[k]["date"]); a["fee"] = dict(fee, amount=rec["plan_amount"])
                    used.append(dict(rec, item=a["id"], label=cs[k]["label"], date=cs[k]["date"]))
            except DeltaRefusal as exc:
                state, why = "RATE_NOT_USABLE", {"item": b["item"], "code": exc.code, "date": cs[k]["date"]}; break
            a.pop("currency", None); a.pop("unit", None)
        row = {"variant": k + 1, "state": state, "dates": [{"item": b["item"], **(b.get("candidates") or [])[k]} for b in bl if k < len(b.get("candidates") or [])], "conversions": used}
        if why:
            row["why"] = why
        if state == "COMPUTED":
            r2 = FP.run(p)
            if r2.get("fx_blocked"):                                            # another foreign item has no usable rate: this variant is withheld too
                row.update(state="RATE_NOT_USABLE", why={"items": [x["item"] for x in r2["fx_blocked"]], "code": sorted({x.get("code") or "FX_NOT_CONVERTED" for x in r2["fx_blocked"]})[0]})
            else:
                row.update(_summary(r2), claim_state=r2["claim"]["state"])
        variants.append(row)
    done = [v for v in variants if v["state"] == "COMPUTED"]
    return {"schema": SCHEMA, "missing_fact": "WHICH_DATE_RATE_APPLIES", "items": [{"item": b["item"], "kind": b["kind"], "currency": b.get("currency"), "amount": b.get("amount"), "code": b["code"], "candidates": b.get("candidates") or []} for b in bl],
            "variants": variants, "computed": len(done), "differs": len({repr(sorted((v["obligation_states"] or {}).items())) for v in done}) > 1 or len({repr(v["first_unpaid"]) for v in done}) > 1,
            "headline": "WITHHELD", "statement": "the plan's own answer leaves these items out; each candidate date is read separately and none is chosen"}


T = {"en": {"h": "Which date's rate applies is not stated: the plan read at each candidate date", "missing": "Missing fact: which date's exchange rate applies to {items}. No date is chosen; the plan's own coverage statement is withheld.",
            "ACTION_DATE": "the action's own date", "TRANSFER_DATE": "the transfer's date", "SOURCE_CONVERSION_DATE": "the opening date (when its source balance was converted)", "STATED_OTHER_DATE": "the other date you stated",
            "cols": ("Candidate", "Rates used", "Result", "First unmet payment"), "NOT_STATED": "not read: no such date is stated for {i}", "RATE_NOT_USABLE": "not read: no usable rate for {i} on that date",
            "paid": "every listed payment paid", "short": "{id} on {d}: {u} unpaid", "differs": "The answer changes with the date: state which date's rate applies.", "same": "Every candidate date read here gives the same payment results; the date is still not stated."},
     "fr": {"h": "La date du taux applicable n'est pas indiquée : le plan lu à chaque date candidate", "missing": "Fait manquant : la date dont le taux de change s'applique à {items}. Aucune date n'est choisie ; l'énoncé de couverture du plan est retenu.",
            "ACTION_DATE": "la date de l'opération", "TRANSFER_DATE": "la date du virement", "SOURCE_CONVERSION_DATE": "la date d'ouverture (conversion du solde d'origine)", "STATED_OTHER_DATE": "l'autre date indiquée par vous",
            "cols": ("Candidate", "Taux utilisés", "Résultat", "Premier paiement non couvert"), "NOT_STATED": "non lu : aucune telle date n'est indiquée pour {i}", "RATE_NOT_USABLE": "non lu : aucun taux utilisable pour {i} à cette date",
            "paid": "chaque paiement listé est payé", "short": "{id} le {d} : {u} impayé", "differs": "La réponse change selon la date : indiquez la date dont le taux s'applique.", "same": "Chaque date candidate lue ici donne les mêmes résultats de paiement ; la date n'est toujours pas indiquée."}}


def text_rows(sb: dict, lang: str) -> list:
    """[(candidate, rates, result, first unmet)] per variant, in words."""
    from v9.delta import project_view as V
    L = T["fr" if lang == "fr" else "en"]; n = lambda v: V.num(v, lang) if v not in (None, "") else "—"  # noqa: E731
    rows = []
    for v in sb["variants"]:
        cand = "; ".join(f'{d["item"]}: {L.get(d["label"], d["label"])} {d["date"]}' + (f' ({d["what"]})' if d.get("what") else "") for d in v["dates"])
        rates = "; ".join(f'{c["item"]} {n(c["amount"])} {c["from"]} = {n(c["settled"])} ({n(c["rate"])} {c["quoted"].replace(" per ", " pour 1 ") if lang == "fr" else c["quoted"]}, {c["rate_date"]})' for c in v["conversions"])
        if v["state"] != "COMPUTED":
            res = L[v["state"]].format(i=(v.get("why") or {}).get("item") or ", ".join((v.get("why") or {}).get("items") or [])); fu = "—"
        else:
            res = L["paid"] if all(s == "PAID" for s in (v["obligation_states"] or {}).values()) else ", ".join(f"{k}: {s}" for k, s in sorted((v["obligation_states"] or {}).items()))
            f = v.get("first_unpaid"); fu = L["short"].format(id=f["id"], d=f["date"], u=n(f["unpaid"])) if f else "—"
        rows.append((cand, rates or "—", res, fu))
    return rows


def html(sb, lang: str) -> str:
    if not sb:
        return ""
    from v9.delta import desk as K
    e = K.esc; L = T["fr" if lang == "fr" else "en"]
    head = "".join(f'<th scope="col">{e(x)}</th>' for x in L["cols"])
    body = "".join(f'<tr data-fx-candidate="{v["variant"]}" data-fx-candidate-state="{e(v["state"])}">' + "".join(f"<td>{e(x)}</td>" for x in r) + "</tr>" for v, r in zip(sb["variants"], text_rows(sb, lang)))
    items = ", ".join(f'{x["item"]} ({x["amount"]} {x["currency"]})' for x in sb["items"])
    return (f'<section data-fx-date-candidates="{sb["computed"]}" data-fx-headline="WITHHELD"><h4>{e(L["h"])}</h4><p class="una">{e(L["missing"].format(items=items))}</p>'
            f'<div class="tw" role="region" aria-label="{e(L["h"])}" tabindex="0"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'
            f'<p data-fx-date-differs="{1 if sb["differs"] else 0}">{e(L["differs"] if sb["differs"] else L["same"])}</p></section>')


from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(T)
