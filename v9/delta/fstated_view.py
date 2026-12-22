"""R03-49 wf: the saved reading rules of a funding plan on its page (EN/FR): which cash pays each obligation under the saved allocation,
restricted cash left unused, the first shortfall and its cause, whether the answer changes with the ordering, the saved same-day reading
beside today's labels; and the preview -> confirm form that saves a rule as a NEW plan revision (POST /project/funding/rules/preview,
POST /project/funding/rules/save; CSRF, preview token bound to the exact draft and its parent revision, a repeated save returns the
version it made, a stale preview is refused). Nothing here changes a saved version."""
from __future__ import annotations

from v9.delta import desk as K, fplan as F, fstated as S, project_view as V, research as R
from v9.delta.contracts import DeltaRefusal

e = K.esc
PREVIEW = "/project/funding/rules/preview"
SAVE = "/project/funding/rules/save"
FIELDS = ("al_policy", "al_purpose", "al_from", "al_to", "al_basis", "al_ref", "sd_rule", "fx_age", "fx_set") + tuple(f"fx_{n}_{k}" for n in (1, 2) for k in ("unit", "per", "rate", "date", "src"))

T = {"en": {"h": "Saved reading rules of this version", "alloc_h": "Saved allocation: which cash pays each obligation",
            "pol": {"NARROWEST_FIRST": "most restricted eligible cash first", "WIDEST_FIRST": "least restricted eligible cash first", "STATED_ORDER": "the pools in the order you ranked them (others not used)"},
            "basis": {"ASSUMPTION": "your assumption", "SOURCE": "stated by a source"}, "every_use": "every use", "any_date": "any date",
            "rule": "Rule {n}: payments for {purpose}, due {window}: {pol}{pools}. Basis: {basis}{ref}.", "from_to": "from {a} to {b}", "from": "from {a}", "to": "up to {b}",
            "pools": " ({p})", "covered": "Obligations this rule decides: {ids}.", "uncovered": "Not covered by a saved rule, so both rules are still tested for: {ids}.",
            "not_in_plan": "A ranked pool is not in this version and is never counted: {ids}.", "not_elig": "{id}: a ranked pool is not eligible for this payment and is never drawn: {ids}.",
            "scen": "Scenario: {s}", "cols": ("Obligation", "Due", "Amount due", "Paid from", "Unpaid"), "none_drawn": "nothing drawn",
            "unused": "Restricted cash not used at the end: {x}.", "unused_none": "No restricted cash is left unused at the end.",
            "first": "First shortfall: {id} due {date}, unpaid {u}.", "all_paid": "Every listed obligation is paid in full when due in this scenario.",
            "cause": {"ELIGIBLE_CASH_USED_UP": "Cause: the cash eligible for it ({pools}) was used up.", "NO_ELIGIBLE_POOL": "Cause: no pool the rule allows may pay it."},
            "held": "Held then but not usable for it: {x}.", "why": {"EXCLUDED_BY_SAVED_RULE": "left out by your rule", "ELIGIBILITY_UNKNOWN": "eligibility unknown", "NOT_ELIGIBLE_FOR_THIS_USE": "not permitted for this use"},
            "sweep_h": "Does the answer change with the ordering?", "sweep": {"FAILS_IN_EVERY_TESTED_ORDERING": "Not every obligation is paid in any tested ordering: the shortfall does not come from the ordering.",
                                                                               "PAID_IN_EVERY_TESTED_ORDERING": "Every obligation is paid in every tested ordering: the ordering does not decide it.",
                                                                               "CHANGES_WITH_ORDERING": "The answer changes with the ordering: which cash pays first decides it.",
                                                                               "OTHER_INPUT_UNDECIDED": "Another unstated input still decides it in some orderings.",
                                                                               "FAILS_IN_EVERY_TESTED_ORDERING_UNPROVEN": "Not every obligation is paid in any tested ordering; whether the shortfall comes from the ordering is not proven (see below).",
                                                                               "PAYABLE_BY_A_SPLIT_ONLY": "No tested ranking pays every obligation, but splitting payments between pools does: which cash pays which payment decides it, not a lack of cash."},
            "exact": {"SHORT_UNDER_EVERY_ALLOCATION": "Exact check of every split of the payments between their eligible pools, both same-day orders: no allocation pays every obligation; at least {u} stays unpaid in total.",
                      "PAYABLE": "Exact check of every split of the payments between their eligible pools: an allocation that pays every obligation exists, for example {w}. It is a possibility over the stated inputs, not how the cash will be applied.",
                      "DEPENDS_ON_SAME_DAY_ORDER": "Exact check of every split: an allocation pays every obligation in one same-day order but not in the other.",
                      "NOT_DETERMINED": "Whether another split of the payments between pools would pay every obligation was not determined (outside the exact check: {r}); the tested rankings above are the only evidence."},
            "draw": "{a} from {p} to {o}",
            "sweep_scope": {"EVERY_RANKING": "Tested: every ranking of the {n} pools that can pay the same payment ({k} rankings), both same-day orders.",
                            "PARTIAL": "Tested: {k} of {m} rankings only (the two width rules); this is not every ordering."},
            "sweep_row": "{rk}: {out}", "out": {"ALL_PAID": "every obligation paid", "NOT_ALL_PAID": "not every obligation paid", "UNDECIDED": "not decided (another input)", "NOT_COMPUTED": "not computed"},
            "sd_h": "Saved same-day reading: scenario by scenario, beside today's labels", "sd_cols": ("Obligation", "Today (label from the first tested order)", "Read scenario by scenario"),
            "sd_same": "Both readings give every obligation the same label.", "sd_diff": "The two readings differ, so no coverage statement is shown: the reading rule decides it. The missing fact: {fact}",
            "sd_fact": "the order in which the payments due {d} are actually made, or which of them has priority.",
            "form_h": "Save a reading rule as a new version", "form_lead": "The rule is saved on a new version of this plan; this version and its answer stay as they are. Preview first, then confirm.",
            "f_pol": "Which eligible cash pays first", "f_none": "No saved rule (test both, today's behaviour)", "f_rank": "Rank for a stated order (1 = first; blank = not used)",
            "f_purpose": "Payments for", "f_from": "Due from (YYYY-MM-DD, optional)", "f_to": "Due up to (YYYY-MM-DD, optional)", "f_basis": "Basis", "f_ref": "Source reference (required when stated by a source)",
            "f_sd": "Same-day reading", "f_sd_none": "Today's labels only (not stated)", "f_sd_per": "Also read scenario by scenario (shown side by side)", "f_go": "Preview the new version",
            "legacy": "A saved rule needs a version under the exact calculation contract: edit this plan, tick exact, preview and save; then the rule can be saved.",
            "pv_h": "Preview: version {rev} with this rule (not saved yet)", "pv_now": "Version {rev} now: {c}", "pv_new": "With this rule: {c}", "pv_chg": "{id}: {a} → {b}",
            "pv_save": "Save as a new version", "pv_cancel": "Cancel (nothing saved)", "claim": {"LISTED_OBLIGATIONS_COVERED": "listed obligations covered under the tested assumptions", "NOT_SHOWN": "no coverage statement"},
            "any_pool": "{label} ({uses})", "any_uses": "any use",
            "fx_h": "Exchange rates carried through this plan", "fx_cols": ("Item", "Amount", "Rate used", "Rate date (age)", "Source", "Exact value", "Settled value"),
            "fx_rate": "{rate} {q} ({op})", "op": {"MULTIPLY": "multiplied", "DIVIDE": "divided"}, "fx_age": "{d} ({n} days before {on})",
            "fx_blocked": "{id}: not converted, kept out of the calculation (never counted as zero or as paid): {why}",
            "fx_why": {"FX_RATE_MISSING": "no rate dated on or before the item's date", "FX_RATE_CONFLICT": "two rates of the same date disagree", "FX_RATE_STALE": "the latest rate is older than your stated limit",
                       "FX_RATE_INVALID": "the rate is not a positive number", "FX_PRECISION": "the converted amount has no exact decimal form", "FX_DATE_UNKNOWN": "the item has no date", "FX_INPUT": "the rate is incomplete", "FX_UNIT": "the unit is not supported",
                       "FX_ACTION_DATE_RULE_NOT_STATED": "which date's rate applies is not stated (each candidate date is read below)", "FX_TRANSFER_NOT_CONVERTED": "which date's rate applies to this transfer is not stated (each candidate date is read below)",
                       "FX_ACTION_NOT_SUPPORTED": "this kind of action in another currency is not converted here"},
            "fx_pol_h": "Settlement rounding (separate from display rounding)", "fx_pol_cols": ("Settlement rule", "Result"), "fx_stated": "Your stated rule: {p}.",
            "fx_sens": "The result depends on the settlement rule, so no coverage statement is shown; state how the amount is actually settled.", "fx_insens": "Every tested settlement rule gives the same result.",
            "f_fx": "Exchange rates (each says which currency per which: for example 1.6 CAD per 1 USD)", "f_fx_unit": "Rate {n}: amount of", "f_fx_per": "per 1", "f_fx_rate": "rate", "f_fx_date": "dated (YYYY-MM-DD)", "f_fx_src": "source",
            "f_fx_age": "Oldest usable rate (days, optional)", "f_fx_set": "How converted amounts are settled", "set": {"": "exactly (no rounding)", "HALF_UP": "to the cent, half up", "HALF_EVEN": "to the cent, half to even", "DOWN": "to the cent, down"}},
     "fr": {"h": "Règles de lecture enregistrées de cette version", "alloc_h": "Affectation enregistrée : quelle trésorerie paie chaque obligation",
            "pol": {"NARROWEST_FIRST": "trésorerie admissible la plus restreinte d’abord", "WIDEST_FIRST": "trésorerie admissible la moins restreinte d’abord", "STATED_ORDER": "les réserves dans l’ordre que vous avez indiqué (les autres ne sont pas utilisées)"},
            "basis": {"ASSUMPTION": "votre hypothèse", "SOURCE": "indiquée par une source"}, "every_use": "tous les usages", "any_date": "à toute date",
            "rule": "Règle {n} : paiements pour {purpose}, dus {window} : {pol}{pools}. Fondement : {basis}{ref}.", "from_to": "du {a} au {b}", "from": "à partir du {a}", "to": "jusqu’au {b}",
            "pools": " ({p})", "covered": "Obligations que cette règle tranche : {ids}.", "uncovered": "Non couvertes par une règle enregistrée ; les deux règles restent testées pour : {ids}.",
            "not_in_plan": "Une réserve classée n’existe pas dans cette version et n’est jamais comptée : {ids}.", "not_elig": "{id} : une réserve classée n’est pas admissible pour ce paiement et n’est jamais utilisée : {ids}.",
            "scen": "Scénario : {s}", "cols": ("Obligation", "Échéance", "Montant dû", "Payé par", "Impayé"), "none_drawn": "rien n’est prélevé",
            "unused": "Trésorerie restreinte inutilisée à la fin : {x}.", "unused_none": "Aucune trésorerie restreinte ne reste inutilisée à la fin.",
            "first": "Premier manque : {id} dû le {date}, impayé {u}.", "all_paid": "Chaque obligation listée est payée en entier à l’échéance dans ce scénario.",
            "cause": {"ELIGIBLE_CASH_USED_UP": "Cause : la trésorerie admissible ({pools}) a été épuisée.", "NO_ELIGIBLE_POOL": "Cause : aucune réserve permise par la règle ne peut la payer."},
            "held": "Détenue alors mais non utilisable pour elle : {x}.", "why": {"EXCLUDED_BY_SAVED_RULE": "écartée par votre règle", "ELIGIBILITY_UNKNOWN": "admissibilité inconnue", "NOT_ELIGIBLE_FOR_THIS_USE": "non permise pour cet usage"},
            "sweep_h": "La réponse change-t-elle avec l’ordre ?", "sweep": {"FAILS_IN_EVERY_TESTED_ORDERING": "Aucun ordre testé ne paie toutes les obligations : le manque ne vient pas de l’ordre.",
                                                                            "PAID_IN_EVERY_TESTED_ORDERING": "Chaque ordre testé paie toutes les obligations : l’ordre ne décide pas.",
                                                                            "CHANGES_WITH_ORDERING": "La réponse change avec l’ordre : la trésorerie utilisée en premier décide.",
                                                                            "OTHER_INPUT_UNDECIDED": "Une autre donnée non indiquée décide encore dans certains ordres.",
                                                                            "FAILS_IN_EVERY_TESTED_ORDERING_UNPROVEN": "Aucun ordre testé ne paie toutes les obligations ; il n’est pas démontré que le manque ne vient pas de l’ordre (voir ci-dessous).",
                                                                            "PAYABLE_BY_A_SPLIT_ONLY": "Aucun classement testé ne paie toutes les obligations, mais une répartition des paiements entre réserves y parvient : c’est la trésorerie affectée à chaque paiement qui décide, pas un manque de trésorerie."},
            "exact": {"SHORT_UNDER_EVERY_ALLOCATION": "Vérification exacte de chaque répartition des paiements entre leurs réserves admissibles, dans les deux ordres le même jour : aucune affectation ne paie toutes les obligations ; au moins {u} reste impayé au total.",
                      "PAYABLE": "Vérification exacte de chaque répartition des paiements entre leurs réserves admissibles : une affectation qui paie toutes les obligations existe, par exemple {w}. C’est une possibilité selon les données indiquées, pas la façon dont la trésorerie sera utilisée.",
                      "DEPENDS_ON_SAME_DAY_ORDER": "Vérification exacte de chaque répartition : une affectation paie toutes les obligations dans un ordre le même jour, mais pas dans l’autre.",
                      "NOT_DETERMINED": "On n’a pas déterminé si une autre répartition des paiements entre réserves paierait toutes les obligations (hors de la vérification exacte : {r}) ; les classements testés ci-dessus sont la seule preuve."},
            "draw": "{a} de {p} vers {o}",
            "sweep_scope": {"EVERY_RANKING": "Testé : chaque classement des {n} réserves qui peuvent payer un même paiement ({k} classements), les deux ordres le même jour.",
                            "PARTIAL": "Testé : {k} classements sur {m} seulement (les deux règles de largeur) ; ce ne sont pas tous les ordres."},
            "sweep_row": "{rk} : {out}", "out": {"ALL_PAID": "toutes les obligations payées", "NOT_ALL_PAID": "pas toutes les obligations payées", "UNDECIDED": "non tranché (autre donnée)", "NOT_COMPUTED": "non calculé"},
            "sd_h": "Lecture enregistrée le même jour : scénario par scénario, à côté des étiquettes actuelles", "sd_cols": ("Obligation", "Aujourd’hui (étiquette du premier ordre testé)", "Lu scénario par scénario"),
            "sd_same": "Les deux lectures donnent la même étiquette à chaque obligation.", "sd_diff": "Les deux lectures diffèrent ; aucun énoncé de couverture n’est affiché : la règle de lecture décide. Le fait manquant : {fact}",
            "sd_fact": "l’ordre dans lequel les paiements dus le {d} sont réellement faits, ou lequel est prioritaire.",
            "form_h": "Enregistrer une règle de lecture comme nouvelle version", "form_lead": "La règle est enregistrée sur une nouvelle version de ce plan ; cette version et sa réponse restent telles quelles. Prévisualisez d’abord, puis confirmez.",
            "f_pol": "Trésorerie admissible utilisée en premier", "f_none": "Aucune règle enregistrée (les deux sont testées, comportement actuel)", "f_rank": "Rang pour un ordre indiqué (1 = d’abord ; vide = non utilisée)",
            "f_purpose": "Paiements pour", "f_from": "Dus à partir du (AAAA-MM-JJ, facultatif)", "f_to": "Dus jusqu’au (AAAA-MM-JJ, facultatif)", "f_basis": "Fondement", "f_ref": "Référence de la source (obligatoire si indiquée par une source)",
            "f_sd": "Lecture le même jour", "f_sd_none": "Étiquettes actuelles seulement (non indiquée)", "f_sd_per": "Lire aussi scénario par scénario (affiché côte à côte)", "f_go": "Prévisualiser la nouvelle version",
            "legacy": "Une règle enregistrée exige une version selon le contrat de calcul exact : modifiez ce plan, cochez exact, prévisualisez et enregistrez ; la règle pourra ensuite être enregistrée.",
            "pv_h": "Aperçu : version {rev} avec cette règle (pas encore enregistrée)", "pv_now": "Version {rev} actuelle : {c}", "pv_new": "Avec cette règle : {c}", "pv_chg": "{id} : {a} → {b}",
            "pv_save": "Enregistrer comme nouvelle version", "pv_cancel": "Annuler (rien n’est enregistré)", "claim": {"LISTED_OBLIGATIONS_COVERED": "obligations listées couvertes selon les hypothèses testées", "NOT_SHOWN": "aucun énoncé de couverture"},
            "any_pool": "{label} ({uses})", "any_uses": "tout usage",
            "fx_h": "Taux de change portés dans ce plan", "fx_cols": ("Élément", "Montant", "Taux utilisé", "Date du taux (âge)", "Source", "Valeur exacte", "Valeur réglée"),
            "fx_rate": "{rate} {q} ({op})", "op": {"MULTIPLY": "multiplié", "DIVIDE": "divisé"}, "fx_age": "{d} ({n} jours avant le {on})",
            "fx_blocked": "{id} : non converti, laissé hors du calcul (jamais compté comme zéro ni comme payé) : {why}",
            "fx_why": {"FX_RATE_MISSING": "aucun taux daté au plus tard à la date de l’élément", "FX_RATE_CONFLICT": "deux taux de même date sont en désaccord", "FX_RATE_STALE": "le dernier taux est plus ancien que votre limite",
                       "FX_RATE_INVALID": "le taux n’est pas un nombre positif", "FX_PRECISION": "le montant converti n’a pas de forme décimale exacte", "FX_DATE_UNKNOWN": "l’élément n’a pas de date", "FX_INPUT": "le taux est incomplet", "FX_UNIT": "l’unité n’est pas prise en charge",
                       "FX_ACTION_DATE_RULE_NOT_STATED": "la date dont le taux s’applique n’est pas indiquée (chaque date candidate est lue ci-dessous)", "FX_TRANSFER_NOT_CONVERTED": "la date dont le taux s’applique à ce virement n’est pas indiquée (chaque date candidate est lue ci-dessous)",
                       "FX_ACTION_NOT_SUPPORTED": "ce type d’opération dans une autre devise n’est pas converti ici"},
            "fx_pol_h": "Arrondi de règlement (distinct de l’arrondi d’affichage)", "fx_pol_cols": ("Règle de règlement", "Résultat"), "fx_stated": "Votre règle indiquée\u00a0: {p}.",
            "fx_sens": "Le résultat dépend de la règle de règlement ; aucun énoncé de couverture n’est affiché : indiquez comment le montant est réellement réglé.", "fx_insens": "Chaque règle de règlement testée donne le même résultat.",
            "f_fx": "Taux de change (chacun dit quelle devise pour laquelle : par exemple 1,6 CAD pour 1 USD)", "f_fx_unit": "Taux {n} : montant en", "f_fx_per": "pour 1", "f_fx_rate": "taux", "f_fx_date": "daté (AAAA-MM-JJ)", "f_fx_src": "source",
            "f_fx_age": "Taux utilisable le plus ancien (jours, facultatif)", "f_fx_set": "Règlement des montants convertis", "set": {"": "exactement (sans arrondi)", "HALF_UP": "au cent, demi vers le haut", "HALF_EVEN": "au cent, demi au pair", "DOWN": "au cent, vers le bas"}}}


def _t(lang):
    return T["fr" if lang == "fr" else "en"]


def _fv():
    from v9.delta import funding_view as FV
    return FV


def _pool_name(labels, k, lang) -> str:
    x = labels.get(k)
    if not x:
        return k.rsplit("|", 1)[-1]
    uses = _t(lang)["any_uses"] if x["uses"] == "ANY" else ", ".join(x["uses"]) if isinstance(x["uses"], list) else str(x["uses"])
    return _t(lang)["any_pool"].format(label=x["label"], uses=uses)


def lots_of(plan: dict) -> list:
    """The plan's pools in the engine's own order (the form's rank fields are numbered in this order)."""
    return [a["key"] for a in F._compile(plan, set(), {})["ledger"]["accounts"]]


def uses_of(plan: dict) -> list:
    return sorted({o.get("use") or "debt" for o in plan.get("obligations") or []})


# ---------------------------------------------------------------- reading the saved rules
def _rule_text(r, n, labels, a, lang):
    L = _t(lang)
    pu = L["every_use"] if r.get("purpose", "ANY") == "ANY" else ", ".join(r["purpose"])
    win = L["from_to"].format(a=r["from"], b=r["to"]) if r.get("from") and r.get("to") else L["from"].format(a=r["from"]) if r.get("from") else L["to"].format(b=r["to"]) if r.get("to") else L["any_date"]
    pools = L["pools"].format(p=" → ".join(_pool_name(labels, k, lang) for k in r["pools"])) if r["policy"] == "STATED_ORDER" else ""
    ref = f' — {a["ref"]}' if a.get("ref") else ""
    return L["rule"].format(n=n, purpose=pu, window=win, pol=L["pol"][r["policy"]], pools=pools, basis=L["basis"][a["basis"]], ref=ref)


def trace_html(lang, plan, res, *, limit=4) -> str:
    L = _t(lang); fv = _fv(); labels = S.lot_labels(plan); out = []
    for t_ in S.trace(plan, res)[:limit]:
        rows = []
        for p in t_["payments"]:
            paid = "; ".join(f'{_pool_name(labels, d["lot"], lang)} {fv.num(d["amount"], lang)}' for d in p["draws"]) or L["none_drawn"]
            rows.append(f'<tr data-trace-payment="{e(p["id"])}" data-trace-unpaid="{e(p["unpaid"] or "")}"><th scope="row">{e(p["id"])}</th><td>{e(p["date"] or "—")}</td><td class=num>{e(fv.num(p["due"], lang))}</td><td>{e(paid)}</td><td class=num>{e(fv.num(p["unpaid"], lang))}</td></tr>')
        head = "".join(f'<th scope="col">{e(c)}</th>' for c in L["cols"])
        f_ = t_["first_shortfall"]
        if f_:
            first = L["first"].format(id=f_["id"], date=f_["date"], u=fv.num(f_["unpaid"], lang)) + " " + L["cause"][f_["cause"]].format(pools=", ".join(_pool_name(labels, k, lang) for k in f_["eligible_used"]))
            if f_["held_not_usable"]:
                first += " " + L["held"].format(x="; ".join(f'{_pool_name(labels, h["lot"], lang)} {fv.num(h["balance"], lang)} ({L["why"][h["reason"]]})' for h in f_["held_not_usable"]))
        else:
            first = L["all_paid"]
        un = L["unused"].format(x="; ".join(f'{_pool_name(labels, u["lot"], lang)} {fv.num(u["amount"], lang)}' for u in t_["unused_restricted"])) if t_["unused_restricted"] else L["unused_none"]
        scen = fv._scen_name({"order": t_["order"], "allocation": t_["allocation"], "name": t_["name"]}, lang)
        out.append(f'<div data-trace-scenario="{e(t_["name"])}"><p class="mut">{e(L["scen"].format(s=scen))}</p><div class="tw" role="region" aria-label="{e(L["alloc_h"])}" tabindex="0"><table><thead><tr>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
                   f'<p data-first-shortfall="{e(f_["id"] if f_ else "")}">{e(first)}</p><p data-unused-restricted="{len(t_["unused_restricted"])}">{e(un)}</p></div>')
    return "".join(out)


def sweep_html(lang, plan) -> str:
    L = _t(lang); sw = S.sweep(plan); fv = _fv()
    if sw.get("state") != "READ":
        return ""
    labels = S.lot_labels(plan)
    sc = L["sweep_scope"][sw["scope"]].format(n=len(sw["pools_ranked"]), k=sw["tested"], m=sw["possible_rankings"])
    rows = "".join(f'<li data-sweep-outcome="{e(x["outcome"])}">{e(L["sweep_row"].format(rk=" → ".join(_pool_name(labels, k, lang) for k in x["ranking"]), out=L["out"][x["outcome"]]))}</li>' for x in sw["rows"])
    ex = sw.get("exact") or {}; xc = ex.get("classification") or "NOT_DETERMINED"; J = "\u00a0; " if lang == "fr" else "; "       # R03-51 xf (XF-ALLOC-SPLIT-02)
    wit = J.join(L["draw"].format(a=fv.num(v, lang), p=_pool_name(labels, k, lang), o=o) for o, d_ in (ex.get("witness") or {}).items() for k, v in d_.items())
    xs = L["exact"][xc].format(u=fv.num(ex.get("unpaid_at_least"), lang) if ex.get("unpaid_at_least") is not None else "", w=wit, r=ex.get("reason") or "")
    return (f'<section data-ordering-sweep="{e(sw["classification"])}"><h4>{e(L["sweep_h"])}</h4><p><strong>{e(L["sweep"][sw["classification"] + ("_UNPROVEN" if sw["classification"] == "FAILS_IN_EVERY_TESTED_ORDERING" and xc != "SHORT_UNDER_EVERY_ALLOCATION" else "")])}</strong></p><p class="mut">{e(sc)}</p><ul class=c>{rows}</ul>'
            f'<p data-exact-allocation="{e(xc)}">{e(xs)}</p></section>')


def sameday_html(lang, plan, res) -> str:
    L = _t(lang); fv = _fv(); rd = res.get("stated_sameday") or S.sameday_choice(plan, res)
    if not rd or rd.get("state") != "READ":
        return ""
    head = "".join(f'<th scope="col">{e(c)}</th>' for c in L["sd_cols"])
    rows = "".join(f'<tr data-sd-row="{e(k)}" data-sd-differs="{"1" if k in rd["differs"] else "0"}"><th scope="row">{e(k)}</th><td>{e(fv.wd(v, lang))}</td><td>{e(fv.wd(rd["per_scenario"].get(k), lang))}</td></tr>' for k, v in sorted((rd["today"] or {}).items()))
    if rd["differs"]:
        days = sorted({g["date"] for g in res.get("same_day") or [] if set(g["payments"]) & set(rd["differs"])})
        msg = L["sd_diff"].format(fact=L["sd_fact"].format(d=", ".join(days) or "—"))
    else:
        msg = L["sd_same"]
    return (f'<section data-saved-sameday="{e(rd["rule"])}" data-sd-differs="{len(rd["differs"])}"><h4>{e(L["sd_h"])}</h4><div class="tw" role="region" aria-label="{e(L["sd_h"])}" tabindex="0"><table><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div><p>{e(msg)}</p></section>')


def fx_html(lang, plan, res) -> str:
    """The plan's conversions (rate, direction, date, age, source, exact and settled values), items kept out with the reason, and the
    settlement-rule comparison. Empty without stated rates."""
    if not plan.get("fx"):
        return ""
    L = _t(lang); fv = _fv(); rows = []
    for c in res.get("fx_conversions") or []:
        rows.append(f'<tr data-fx-item="{e(c["item"])}" data-fx-exact="{e(c["exact"])}"><th scope="row">{e(c["item"])}</th><td class=num>{e(fv.num(c["amount"], lang))} {e(c["from"])}</td>'
                    f'<td>{e(L["fx_rate"].format(rate=fv.num(c["rate"], lang), q=c["quoted"].replace(" per ", " pour 1 ") if lang == "fr" else c["quoted"], op=L["op"][c["operation"]]))}</td><td>{e(L["fx_age"].format(d=c["rate_date"], n=c["age_days"], on=c["on"]))}</td><td>{e(c["source"])}</td>'
                    f'<td class=num>{e(fv.num(c["exact"], lang))} {e(c["to"])}</td><td class=num>{e(fv.num(c["settled"], lang))} {e(c["to"])}</td></tr>')
    head = "".join(f'<th scope="col">{e(x)}</th>' for x in L["fx_cols"])
    out = [f'<div class="tw" role="region" aria-label="{e(L["fx_h"])}" tabindex="0"><table><thead><tr>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'] if rows else []
    for b in res.get("fx_blocked") or []:
        out.append(f'<p class="una" data-fx-blocked="{e(b.get("code") or "")}">{e(L["fx_blocked"].format(id=b["item"], why=L["fx_why"].get(b.get("code"), b.get("code") or "")))}</p>')
    if res.get("fx_dates"):                                                  # R03-49 wx: foreign actions/transfers read at each candidate date (none chosen)
        from v9.delta import fxdates as _XD
        out.append(_XD.html(res["fx_dates"], lang))
    sens = res.get("fx_settlement")
    if sens:
        srow = "".join(f'<tr data-fx-policy="{e(x["policy"])}"><th scope="row">{e(policy_words(x["policy"], lang))}</th><td>{e(_frtypo.sep(lang).join(f"{k}{_frtypo.colon(lang)} {fv.wd(v, lang)}" for k, v in sorted((x["obligation_states"] or {}).items())))}</td></tr>' for x in sens["rows"])
        out.append(f'<h4>{e(L["fx_pol_h"])}</h4><p class="mut">{e(L["fx_stated"].format(p=policy_words(sens["stated_policy"], lang)))}</p><div class="tw" role="region" aria-label="{e(L["fx_pol_h"])}" tabindex="0"><table><thead><tr>'
                   + "".join(f'<th scope="col">{e(x)}</th>' for x in L["fx_pol_cols"]) + f'</tr></thead><tbody>{srow}</tbody></table></div><p data-fx-policy-sensitive="{"1" if sens["policy_sensitive"] else "0"}">{e(L["fx_sens"] if sens["policy_sensitive"] else L["fx_insens"])}</p>')
    return f'<section data-fx-carry="{len(res.get("fx_conversions") or [])}"><h4>{e(L["fx_h"])}</h4>{"".join(out)}</section>'


def saved_html(lang, plan, res) -> str:
    """The saved rules of a /4.1 version (empty for any other version)."""
    if not F.has_stated_rules(plan) or res.get("state") not in ("COMPUTED", "BLOCKED"):
        return ""
    L = _t(lang); out = [fx_html(lang, plan, res)]
    a = plan.get("allocation"); sa = res.get("stated_allocation")
    if a and sa:
        labels = S.lot_labels(plan)
        lines = [_rule_text(r, n, labels, a, lang) for n, r in enumerate(a["rules"], 1)]
        if sa["covered"]:
            lines.append(L["covered"].format(ids=", ".join(sorted(sa["covered"]))))
        if sa["uncovered_multi_pool"]:
            lines.append(L["uncovered"].format(ids=", ".join(sa["uncovered_multi_pool"])))
        if sa["listed_not_in_plan"]:
            lines.append(L["not_in_plan"].format(ids=", ".join(k.rsplit("|", 1)[-1] for k in sa["listed_not_in_plan"])))
        for pid, ks in sorted(sa["listed_not_eligible"].items()):
            lines.append(L["not_elig"].format(id=pid, ids=", ".join(_pool_name(labels, k, lang) for k in ks)))
        out.append(f'<section data-saved-allocation="{e(a["basis"])}" data-saved-rules="{len(a["rules"])}"><h4>{e(L["alloc_h"])}</h4><ul class=c>' + "".join(f"<li>{e(x)}</li>" for x in lines) + "</ul>"
                   + trace_html(lang, plan, res) + sweep_html(lang, plan) + "</section>")
    out.append(sameday_html(lang, plan, res) if res.get("state") == "COMPUTED" else "")
    if res.get("stated_undated"):                                            # R03-49 wx: saved undated bounds, beside the unchanged default reading
        from v9.delta import undated as _UD
        out.append(_UD.side_by_side(res["stated_undated"], lang, esc=e))
    body = "".join(out)
    return f'<section data-saved-rules-of="{e(F.sem(plan))}"><h3>{e(L["h"])}</h3>{body}</section>' if body else ""


CMP = {"en": {"h": "Which eligible cash pays first", "none": "not stated (the plan's own answer: both rules are tested where a payment may use two pools)", "sd": "same-day: also read scenario by scenario"},
       "fr": {"h": "Trésorerie admissible utilisée en premier", "none": "non indiquée (la réponse du plan : les deux règles sont testées là où un paiement peut utiliser deux réserves)", "sd": "même jour : lu aussi scénario par scénario"}}


def cmp_label(lang) -> str:
    return CMP["fr" if lang == "fr" else "en"]["h"]


def compare_cell(lang, col) -> str:
    """One compared column: its saved allocation rule (with basis), or that both rules are tested, and its saved same-day reading."""
    C = CMP["fr" if lang == "fr" else "en"]; L = _t(lang); rr = col.get("reading_rules") or {}; a = rr.get("allocation")
    if a:
        txt = "; ".join(L["pol"][r["policy"]] + ("" if r.get("purpose", "ANY") == "ANY" else f' ({", ".join(r["purpose"])})') for r in a["rules"]) + f' — {L["basis"][a["basis"]]}'
        key = "|".join(r["policy"] for r in a["rules"])
    else:
        txt, key = C["none"], "NOT_STATED"
    if rr.get("sameday_reading"):
        txt += f' · {C["sd"]}'
    return f'<span data-compare-allocation="{e(key)}">{e(txt)}</span>'


# ---------------------------------------------------------------- the form (plan page) and the draft it describes
def _sel(name, opts, cur):
    return f'<select name="{name}">' + "".join(f'<option value="{K.esc_exact(v)}"{" selected" if v == cur else ""}>{e(lab)}</option>' for v, lab in opts) + "</select>"


def form_html(lang, pid, plan_id, rev, plan, res, csrf, typed: dict | None = None) -> str:
    """`typed` (R03-49 wj, R0349-WJ-RULESKEEP-01): the entries of a refused preview, shown again as typed instead of the saved values."""
    L = _t(lang); ty = typed if typed and any(k.startswith(("al_", "sd_", "fx_")) for k in typed) else None
    tv = (lambda k, d: ty.get(k, "") if ty is not None else d)  # noqa: E731
    if F.sem(plan) not in (F.SEMANTICS_V4, F.SEMANTICS_V4S):
        return f'<section data-rules-form="LEGACY"><h3>{e(L["form_h"])}</h3><p class="mut">{e(L["legacy"])}</p></section>' if len(res.get("allocations_tested") or []) > 1 else ""
    lots = lots_of(plan); labels = S.lot_labels(plan); a = plan.get("allocation") or {}; r0 = (a.get("rules") or [{}])[0]
    ranks = {k: n for n, k in enumerate(r0.get("pools") or [], 1)}
    rk = "".join(f'<label>{e(_pool_name(labels, k, lang))}<input name="al_rank_{i}" value="{K.esc_exact(str(tv(f"al_rank_{i}", ranks.get(k, ""))))}" inputmode="numeric" size="3" autocomplete="off"></label>' for i, k in enumerate(lots, 1))
    pu = r0.get("purpose", "ANY"); pu = pu[0] if isinstance(pu, list) and len(pu) == 1 else "ANY"; pu = tv("al_purpose", pu) or "ANY"
    body = (V.hid("pid", pid) + V.hid("plan", plan_id) + V.hid("rev", str(rev))
            + f'<label>{e(L["f_pol"])}' + _sel("al_policy", [("", L["f_none"])] + [(k, L["pol"][k]) for k in S.POLICIES], tv("al_policy", r0.get("policy") or "")) + "</label>"
            + f'<fieldset><legend>{e(L["f_rank"])}</legend>{rk}</fieldset>'
            + f'<label>{e(L["f_purpose"])}' + _sel("al_purpose", [("ANY", L["every_use"])] + [(u, u) for u in uses_of(plan)], pu) + "</label>"
            + f'<label>{e(L["f_from"])}<input name="al_from" value="{K.esc_exact(tv("al_from", r0.get("from") or ""))}" autocomplete="off"></label><label>{e(L["f_to"])}<input name="al_to" value="{K.esc_exact(tv("al_to", r0.get("to") or ""))}" autocomplete="off"></label>'
            + f'<label>{e(L["f_basis"])}' + _sel("al_basis", [(k, L["basis"][k]) for k in S.BASES], tv("al_basis", a.get("basis") or "ASSUMPTION") or "ASSUMPTION") + "</label>"
            + f'<label>{e(L["f_ref"])}<input name="al_ref" value="{K.esc_exact(tv("al_ref", a.get("ref") or ""))}" maxlength="200" autocomplete="off"></label>'
            + f'<label>{e(L["f_sd"])}' + _sel("sd_rule", [("", L["f_sd_none"]), ("PER_SCENARIO", L["f_sd_per"])], tv("sd_rule", (plan.get("sameday_reading") or {}).get("rule") or "")) + "</label>"
            + _fx_fields(lang, plan, ty))
    return f'<section class="noprint" data-rules-form="1"><h3>{e(L["form_h"])}</h3><p class="mut">{e(L["form_lead"])}</p>' + V.fm(PREVIEW, lang, body, csrf, button=L["f_go"]) + "</section>"


def _fx_fields(lang, plan, typed: dict | None = None) -> str:
    L = _t(lang); f = plan.get("fx") or {}; rates = list(f.get("rates") or [])[:2]; out = []
    fk = {"unit_ccy": "unit", "per_ccy": "per", "rate": "rate", "date": "date", "source": "src"}
    for n in (1, 2):
        r = rates[n - 1] if n <= len(rates) else {}
        val = (lambda k: K.esc_exact(typed.get(f"fx_{n}_{fk[k]}", ""))) if typed is not None else (lambda k: K.esc_exact(r.get(k) or ""))  # noqa: E731
        out.append(f'<div class="row"><label>{e(L["f_fx_unit"].format(n=n))}<input name="fx_{n}_unit" value="{val("unit_ccy")}" size="4" autocomplete="off"></label><label>{e(L["f_fx_per"])}<input name="fx_{n}_per" value="{val("per_ccy")}" size="4" autocomplete="off"></label>'
                   f'<label>{e(L["f_fx_rate"])}<input name="fx_{n}_rate" value="{val("rate")}" autocomplete="off"></label><label>{e(L["f_fx_date"])}<input name="fx_{n}_date" value="{val("date")}" autocomplete="off"></label>'
                   f'<label>{e(L["f_fx_src"])}<input name="fx_{n}_src" value="{val("source")}" maxlength="200" autocomplete="off"></label></div>')
    st_ = (f.get("settlement") or {}).get("mode") or ""; age = str(f["max_age_days"]) if f.get("max_age_days") is not None else ""
    if typed is not None:
        st_, age = typed.get("fx_set", ""), typed.get("fx_age", "")
    return (f'<fieldset><legend>{e(L["f_fx"])}</legend>' + "".join(out) + f'<label>{e(L["f_fx_age"])}<input name="fx_age" value="{K.esc_exact(age)}" inputmode="numeric" autocomplete="off"></label>'
            + f'<label>{e(L["f_fx_set"])}' + _sel("fx_set", [(k, L["set"][k]) for k in ("", "HALF_UP", "HALF_EVEN", "DOWN")], st_) + "</label></fieldset>")


def fx_from_form(form: dict, lang: str):
    from v9.delta import fxcarry as FX
    g = lambda k: (form.get(k) or "").strip()  # noqa: E731
    rates = []
    for n in (1, 2):
        vals = {k: g(f"fx_{n}_{k}") for k in ("unit", "per", "rate", "date", "src")}
        if not any(vals.values()):
            continue
        rate = F.parse_amount(vals["rate"], lang) if vals["rate"] else ""
        rates.append({"unit_ccy": vals["unit"].upper(), "per_ccy": vals["per"].upper(), "rate": rate, "date": vals["date"], "source": R.clean_text(vals["src"], 200) if vals["src"] else ""})
    if not rates:
        if g("fx_age") or g("fx_set"):
            raise DeltaRefusal("FPLAN_INPUT", "exchange rates: state at least one dated rate with its source")
        return None
    f = {"schema": FX.PLAN_FX_SCHEMA, "rates": rates}
    if g("fx_age"):
        if not g("fx_age").isdecimal():
            raise DeltaRefusal("FPLAN_INPUT", "exchange rates: the oldest usable rate is a whole number of days")
        f["max_age_days"] = int(g("fx_age"))
    if g("fx_set"):
        f["settlement"] = {"increment": "0.01", "mode": g("fx_set")}
    FX.validate_plan_fx({"fx": f})
    return f


def rules_from_form(parent_body: dict, form: dict) -> tuple:
    """(allocation or None, same-day reading or None) described by the form, against the parent version's pools."""
    g = lambda k: (form.get(k) or "").strip()  # noqa: E731
    pol = g("al_policy"); alloc = None
    if pol:
        if pol not in S.POLICIES:
            raise DeltaRefusal("FPLAN_INPUT", "allocation: choose one of the listed rules")
        rule = {"policy": pol, "purpose": "ANY" if g("al_purpose") in ("", "ANY") else [R.clean_text(g("al_purpose"), 80)]}
        if pol == "STATED_ORDER":
            lots = lots_of(parent_body); ranked = []
            for i, k in enumerate(lots, 1):
                v = g(f"al_rank_{i}")
                if v:
                    if not v.isdecimal() or int(v) < 1:
                        raise DeltaRefusal("FPLAN_INPUT", f"allocation: rank {v!r} is not a whole number from 1")
                    ranked.append((int(v), k))
            if len({n for n, _ in ranked}) != len(ranked):
                raise DeltaRefusal("FPLAN_INPUT", "allocation: two pools have the same rank")
            rule["pools"] = [k for _, k in sorted(ranked)]
        for k in ("from", "to"):
            if g(f"al_{k}"):
                rule[k] = g(f"al_{k}")
        alloc = {"schema": S.ALLOC_SCHEMA, "basis": g("al_basis") or "ASSUMPTION", "rules": [rule]}
        if g("al_ref"):
            alloc["ref"] = R.clean_text(g("al_ref"), 200)
    sd = {"schema": S.SAMEDAY_SCHEMA, "rule": "PER_SCENARIO"} if g("sd_rule") == "PER_SCENARIO" else None
    if g("sd_rule") not in ("", "PER_SCENARIO"):
        raise DeltaRefusal("FPLAN_INPUT", "same-day reading: choose one of the listed readings")
    return alloc, sd


def _claim_word(res, lang):
    L = _t(lang)
    return L["claim"].get(res["claim"]["state"], res["claim"]["state"].replace("_", " ").lower())


def preview_page(desk, lang, form, csrf):
    fv = _fv(); st = R.ResearchStore(desk.root); pid = form["pid"]
    parent = st.get(form["plan"], int(form["rev"])); pb = F.plan_body(parent)
    alloc, sd = rules_from_form(pb, form); draft = S.draft(pb, alloc, sd, fx_from_form(form, lang), keep_fx=False)
    pv = F.preview(draft, target=parent, context_states=fv._ctx(desk, draft)); now = F.run(pb, context_states=fv._ctx(desk, pb)); L = _t(lang)
    chg = [L["pv_chg"].format(id=k, a=fv.wd(v, lang), b=fv.wd(pv["result"]["obligation_states"].get(k), lang)) for k, v in sorted(now.get("obligation_states", {}).items()) if pv["result"]["obligation_states"].get(k) != v]
    keep = "".join(V.hid(k, form.get(k) or "") for k in FIELDS + tuple(k for k in form if k.startswith("al_rank_")) if form.get(k))
    save = V.fm(SAVE, lang, V.hid("pid", pid) + V.hid("plan", parent["id"]) + V.hid("rev", str(parent["revision"])) + keep + V.hid("token", pv["token"]), csrf, button=L["pv_save"])
    body = (f'<h1>{e(fv.t("h", lang))}</h1><section data-rules-preview="{e(parent["id"])}"><h2>{e(L["pv_h"].format(rev=parent["revision"]))}</h2>'
            f'<p data-claim-now="{e(now["claim"]["state"])}">{e(L["pv_now"].format(rev=parent["revision"], c=_claim_word(now, lang)))}</p><p data-claim-new="{e(pv["result"]["claim"]["state"])}"><strong>{e(L["pv_new"].format(c=_claim_word(pv["result"], lang)))}</strong></p>'
            + (f'<ul class=c>' + "".join(f"<li>{e(x)}</li>" for x in chg) + "</ul>" if chg else "")
            + save + f'<p>{V.a("/project/funding", lang, L["pv_cancel"], pid=pid, plan=parent["id"], rev=parent["revision"])}</p>'
            + saved_html(lang, draft, pv["result"]) + fv.result_html(lang, pv["result"], draft, desk=desk) + "</section>")
    return fv.shell(lang, fv.t("h", lang), body, {"pid": [pid], "plan": [parent["id"]], "rev": [str(parent["revision"])]})


def save(desk, form, lang="en") -> dict:
    st = R.ResearchStore(desk.root); parent = st.get(form["plan"], int(form["rev"])); pb = F.plan_body(parent)
    alloc, sd = rules_from_form(pb, form); draft = S.draft(pb, alloc, sd, fx_from_form(form, lang), keep_fx=False)
    return F.save(desk, draft, form.get("token", ""), parent=parent, project=form["pid"], name=parent["name"])


from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(T, CMP)


def policy_words(name, lang) -> str:
    """R03-52 xj (R0352-XJ-NAMES-02): a settlement policy name ('HALF_EVEN 0.01') in words on the page; the data attribute keeps the name."""
    from v9.delta import fxsurface as _fxs
    try:
        return _fxs.rule_words(str(name or ""), lang)
    except Exception:                                                              # noqa: BLE001 - an unknown form is shown as it is
        return str(name)
