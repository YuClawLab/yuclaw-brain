"""R03-49 wx (order s3A, closing the gap left between wf's fxcarry and wd's risk / stress / debt / dilution surfaces): the exchange-rate
context of ONE funding-plan result, carried unchanged onto every surface that shows a number computed from that plan.

Contract yuclaw.fx-surface/1, derived and never saved on its own. Present only when the plan states rates (fplan-semantics/4.1 with a
yuclaw.fplan-fx/1 block); a plan without stated rates gets None and every surface reads exactly as before.

state  CONVERTED                  every foreign item was converted with a dated rate (rate, direction, rate date and age, source, exact and
                                  settled value carried per item)
       SETTLEMENT_POLICY_DECIDES  converted, but the competing settlement rules (EXACT, cent HALF_UP / HALF_EVEN / DOWN) give different
                                  payment results: amounts are shown under the stated rule, next to the alternatives, and no definitive
                                  headline is given
       WITHHELD                   a rate is missing, conflicting, later than the item, stale or not exact, or a foreign item cannot be converted
                                  on this plan (FX_ACTION_DATE_RULE_NOT_STATED, FX_TRANSFER_NOT_CONVERTED...): the item is out of the run, so a
                                  shortfall, a cash balance or a cash per share computed without it is NOT a result. Surfaces withhold the finding
                                  or the amount and name the item and the code; nothing is ever counted as zero or as paid.
       NO_FOREIGN_ITEM            rates are stated, nothing needed them
"""
from __future__ import annotations

SCHEMA = "yuclaw.fx-surface/1"
CONV_KEYS = ("item", "kind", "from", "to", "amount", "rate", "quoted", "operation", "rate_date", "source", "age_days", "on", "exact", "settled", "policy", "plan_amount")
PRECISION = "exact fractions; a converted value with no finite decimal is refused (never rounded); settlement rounding per converted item under the stated rule; display rounding never decides"


def context(plan: dict, res: dict | None = None) -> dict | None:
    """The exchange-rate context of `res` (fplan.run of `plan`); None when the plan states no rates."""
    if not isinstance(plan, dict) or not plan.get("fx"):
        return None
    from v9.delta import fplan as FP, fxcarry as FX
    if res is None:
        res = FP.run(plan)
    f = plan["fx"]
    conv = [{k: c.get(k) for k in CONV_KEYS} for c in res.get("fx_conversions") or []]
    blocked = [{"item": b.get("item"), "kind": b.get("kind"), "currency": b.get("currency"), "amount": b.get("amount"), "code": b.get("code") or "FX_NOT_CONVERTED",
                **({"detail": b["detail"]} if b.get("detail") else {}), **({"candidates": b["candidates"]} if b.get("candidates") else {})} for b in res.get("fx_blocked") or []]
    sens = res.get("fx_settlement") or {}
    state = "WITHHELD" if blocked else ("SETTLEMENT_POLICY_DECIDES" if sens.get("policy_sensitive") else ("CONVERTED" if conv else "NO_FOREIGN_ITEM"))
    return {"schema": SCHEMA, "state": state, "plan_currency": FP.money_unit(plan["money_unit"])[0], "plan_unit": plan["money_unit"],
            "rates": [dict(r) for r in f.get("rates") or []], "max_age_days": f.get("max_age_days"), "settlement": FX.policy_name(f.get("settlement")),
            "conversions": conv, "blocked": blocked, "policy_sensitive": bool(sens.get("policy_sensitive")),
            "by_policy": [{"policy": x["policy"], "obligation_states": x.get("obligation_states"), "unpaid": x.get("unpaid")} for x in sens.get("rows") or []],
            "precision": PRECISION}


def withheld(ctx) -> bool:
    return bool(ctx) and ctx.get("state") == "WITHHELD"


def codes(ctx) -> list:
    return sorted({b["code"] for b in (ctx or {}).get("blocked") or []})


T = {"en": {"conv": "{item}: {amount} {frm} = {exact} {to} at {rate} {q} ({op}), rate dated {d} ({n} days before {on}), source: {src}; settled {settled} ({pol})",
            "op": {"MULTIPLY": "multiplied", "DIVIDE": "divided"},
            "head": "Exchange rates carried into this result: ",
            "withheld": "Not determined: {items} could not be converted ({why}); the item is kept out of the calculation, never counted as zero or as paid, so no shortfall, cash balance or per-share amount computed without it is stated here.",
            "policy": "The answer depends on how the converted amount is settled ({rows}); the amounts shown use your stated rule ({stated}) and no definitive statement is made.",
            "why": {"FX_RATE_MISSING": "no rate dated on or before the item's date", "FX_RATE_CONFLICT": "two rates of the same date disagree",
                    "FX_RATE_STALE": "the latest rate is older than your stated limit", "FX_PRECISION": "the converted value has no exact decimal form",
                    "FX_DATE_UNKNOWN": "the item has no date, so no rate date", "FX_RATE_INVALID": "a rate is not valid",
                    "FX_ACTION_DATE_RULE_NOT_STATED": "which date's rate applies to this financing action is not stated",
                    "FX_TRANSFER_NOT_CONVERTED": "a transfer between currencies needs both amounts or a stated rate date",
                    "FX_NOT_CONVERTED": "no rate is stated for it"},
            "sep": "; "},
     "fr": {"conv": "{item} : {amount} {frm} = {exact} {to} au taux de {rate} {q} ({op}), taux daté du {d} ({n} jours avant le {on}), source : {src} ; réglé {settled} ({pol})",
            "op": {"MULTIPLY": "multiplié", "DIVIDE": "divisé"},
            "head": "Taux de change portés dans ce résultat : ",
            "withheld": "Non déterminé : {items} n'a pas pu être converti ({why}) ; l'élément reste hors du calcul, jamais compté comme zéro ni comme payé, donc aucun manque, aucun solde de trésorerie ni aucun montant par action calculé sans lui n'est indiqué ici.",
            "policy": "La réponse dépend du règlement du montant converti ({rows}) ; les montants affichés suivent votre règle indiquée ({stated}) et aucun énoncé définitif n'est fait.",
            "why": {"FX_RATE_MISSING": "aucun taux daté au plus tard à la date de l'élément", "FX_RATE_CONFLICT": "deux taux de même date sont en désaccord",
                    "FX_RATE_STALE": "le dernier taux est plus ancien que votre limite", "FX_PRECISION": "la valeur convertie n'a pas de forme décimale exacte",
                    "FX_DATE_UNKNOWN": "l'élément n'a pas de date, donc pas de date de taux", "FX_RATE_INVALID": "un taux n'est pas valide",
                    "FX_ACTION_DATE_RULE_NOT_STATED": "la date dont le taux s'applique à cette opération de financement n'est pas indiquée",
                    "FX_TRANSFER_NOT_CONVERTED": "un virement entre devises exige les deux montants ou une date de taux indiquée",
                    "FX_NOT_CONVERTED": "aucun taux n'est indiqué pour lui"},
            "sep": " ; "}}

STATE_W = {"en": {"CONVERTED": "converted", "SETTLEMENT_POLICY_DECIDES": "converted; the settlement rule decides", "WITHHELD": "withheld (a rate is not usable)", "NO_FOREIGN_ITEM": "no foreign item"},
           "fr": {"CONVERTED": "converti", "SETTLEMENT_POLICY_DECIDES": "converti ; la règle de règlement décide", "WITHHELD": "retenu (un taux n'est pas utilisable)", "NO_FOREIGN_ITEM": "aucun élément en devise"}}
POLICY_W = {"en": {"SHORT_WHEN_DUE": "short", "PAID": "paid"}, "fr": {"SHORT_WHEN_DUE": "en manque", "PAID": "payé"}}
RULE_W = {"en": {"EXACT": "exactly, no rounding", "HALF_UP": "to the {i}, half up", "HALF_EVEN": "to the {i}, half to even", "DOWN": "to the {i}, down", "UP": "to the {i}, up"},
          "fr": {"EXACT": "exactement, sans arrondi", "HALF_UP": "au {i}, demi vers le haut", "HALF_EVEN": "au {i}, demi au pair", "DOWN": "au {i}, vers le bas", "UP": "au {i}, vers le haut"}}


def rule_words(name: str, lang: str) -> str:
    """'EXACT' / 'HALF_UP 0.01' (fxcarry.policy_name) in words."""
    W = RULE_W["fr" if lang == "fr" else "en"]
    if not name or name == "EXACT":
        return W["EXACT"]
    mode, _, inc = name.partition(" ")
    unit = ("cent" if lang != "fr" else "cent") if inc == "0.01" else _num(inc, lang)
    return W.get(mode, mode).format(i=unit)


def _num(v, lang):
    from v9.delta import project_view as V
    return V.num(v, lang) if v not in (None, "") else "—"


def conv_text(c: dict, lang: str) -> str:
    L = T["fr" if lang == "fr" else "en"]; n = lambda v: _num(v, lang)  # noqa: E731
    q = c["quoted"].replace(" per ", " pour 1 ") if lang == "fr" else c["quoted"]
    return L["conv"].format(item=c["item"], amount=n(c["amount"]), frm=c["from"], exact=n(c["exact"]), to=c["to"], rate=n(c["rate"]), q=q, op=L["op"].get(c["operation"], c["operation"]),
                            d=c["rate_date"], n=c["age_days"], on=c["on"], src=c["source"], settled=n(c["settled"]), pol=rule_words(c["policy"], lang))


def status_text(ctx, lang: str) -> str:
    """Why the headline is withheld (a rate is not usable, or the settlement rule decides); '' otherwise."""
    if not ctx:
        return ""
    L = T["fr" if lang == "fr" else "en"]
    if ctx["state"] == "WITHHELD":
        items = ", ".join(f'{b["item"]} ({_num(b.get("amount"), lang)} {b.get("currency")})' for b in ctx["blocked"])
        return L["withheld"].format(items=items, why=L["sep"].join(L["why"].get(c, c) for c in codes(ctx)))
    if ctx["policy_sensitive"]:
        W = POLICY_W["fr" if lang == "fr" else "en"]
        col = "\u00a0: " if lang == "fr" else ": "
        rows = L["sep"].join(rule_words(x["policy"], lang) + col + ", ".join(f"{k} {W.get(v, v)}" for k, v in sorted((x["obligation_states"] or {}).items())) for x in ctx["by_policy"])
        return L["policy"].format(rows=rows, stated=rule_words(ctx["settlement"], lang))
    return ""


def sentence(ctx, lang: str) -> str:
    """One customer paragraph (EN/FR) for the context; '' when there is none."""
    if not ctx:
        return ""
    L = T["fr" if lang == "fr" else "en"]; out = []
    if ctx["conversions"]:
        out.append(L["head"] + L["sep"].join(conv_text(c, lang) for c in ctx["conversions"]) + ".")
    st = status_text(ctx, lang)
    return " ".join(out + ([st] if st else []))


def html(ctx, lang: str) -> str:
    """A small section carrying the context on a page (data-fx-* attributes for checks); '' without a context."""
    if not ctx:
        return ""
    from v9.delta import desk as K
    e = K.esc; L = T["fr" if lang == "fr" else "en"]
    convs = "".join(f'<li data-fx-conv="{e(c["item"])}" data-fx-rate="{e(c["rate"])}" data-fx-quoted="{e(c["quoted"])}" data-fx-rate-date="{e(c["rate_date"])}" data-fx-exact="{e(c["exact"])}" data-fx-settled="{e(c["settled"])}">'
                    f'{e(conv_text(c, lang))}</li>' for c in ctx["conversions"])
    blocked = "".join(f'<li data-fx-withheld="{e(b["code"])}" data-fx-item="{e(b["item"])}">{e(b["item"])}: {e(L["why"].get(b["code"], b["code"]))}</li>' for b in ctx["blocked"])
    st = status_text(ctx, lang)
    tail = f'<p class="una" data-fx-headline="WITHHELD">{e(st)}</p>' if st else ""
    h = "Taux de change" if lang == "fr" else "Exchange rates"
    return (f'<section data-fx-surface="{e(ctx["state"])}"><h4>{e(h)} — {e(STATE_W["fr" if lang == "fr" else "en"][ctx["state"]])}</h4>'
            + (f"<ul>{convs}{blocked}</ul>" if convs or blocked else "") + tail + "</section>")


from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(T)
_frtypo.fr_tables(STATE_W)


def short(ctx, lang: str) -> str:
    """A compact cell text for tables (comparison, received package): each conversion, or why the column is withheld; '' without rates."""
    if not ctx:
        return ""
    fr = lang == "fr"; n = lambda v: _num(v, lang)  # noqa: E731
    parts = [f'{c["item"]} {n(c["amount"])} {c["from"]} → {n(c["settled"])} {c["to"]} ({n(c["rate"])} {c["quoted"].replace(" per ", " pour 1 ") if fr else c["quoted"]}, {c["rate_date"]}, {c["source"]})' for c in ctx["conversions"]]
    if ctx["state"] == "WITHHELD":
        W = T["fr" if fr else "en"]["why"]
        parts += [(f'{b["item"]} : non déterminé, {W.get(b["code"], b["code"])}' if fr else f'{b["item"]}: not determined, {W.get(b["code"], b["code"])}') for b in ctx["blocked"]]
    elif ctx["policy_sensitive"]:
        parts.append("la règle de règlement décide" if fr else "the settlement rule decides")
    return (" ; " if fr else "; ").join(parts)
