"""R03-43 xr: the "Risks found" panel (project first screen, company page, project report) and the /project/risks page and JSON.
Everything is computed at read time by riskscan from what is saved; nothing here writes. EN/FR; French with ’ and a no-break space before ; : ! ?"""
from __future__ import annotations

import json

from v9.delta import desk as K, riskscan as RS

NB = " "
e = K.esc

TITLE = {"en": {"RUNWAY_BELOW_HORIZON": "Cash runs out before the horizon", "FIRST_UNMET_PAYMENT": "First payment not covered when due", "FLOOR_BREACH": "Cash falls below the stated floor",
                "RESTRICTED_CASH_COUNTED_AS_USABLE": "Restricted cash is not usable cash", "MATURITY_WALL": "Obligations in the horizon exceed usable cash and undrawn facilities",
                "UNDRAWN_FACILITY_CONDITIONAL": "A facility draw is conditional", "PUT_OR_ACCELERATION_DATE": "Redemption, put or maturity date", "DILUTION_OVERHANG": "Possible dilution",
                "FINANCING_DEPENDENCE": "The answer depends on one financing", "FX_QUOTATION_CONFLICT": "Currency not converted or quotation not declared", "UNDATED_INPUT_DECIDES": "An undated item decides the answer",
                "STALE_OR_UNSOURCED_INPUT": "Input without a source, or with a stale source", "SINGLE_ASSUMPTION_CONTROLS": "One open question controls the answer",
                "CASH_PER_SHARE_BELOW_THRESHOLD": "Cash per share is below the stated threshold", "RESULT_NOT_DETERMINED": "The answer cannot be determined from what is saved",
                "CASH_PER_SHARE_DETERIORATION": "Cash per diluted share falls from one period end to the next", "MATERIAL_EVIDENCE_CHANGE": "A later filing or document revised the evidence",
                "CONFLICTING_SAVED_ASSUMPTIONS": "Two saved items state different values for the same item"},
         "fr": {"RUNWAY_BELOW_HORIZON": "La trésorerie s’épuise avant la fin de l’horizon", "FIRST_UNMET_PAYMENT": "Premier paiement non couvert à l’échéance", "FLOOR_BREACH": "La trésorerie passe sous le plancher indiqué",
                "RESTRICTED_CASH_COUNTED_AS_USABLE": "La trésorerie affectée n’est pas utilisable", "MATURITY_WALL": "Les obligations de l’horizon dépassent la trésorerie utilisable et les facilités non tirées",
                "UNDRAWN_FACILITY_CONDITIONAL": "Un tirage de facilité est conditionnel", "PUT_OR_ACCELERATION_DATE": "Date de remboursement, d’option de vente ou d’échéance", "DILUTION_OVERHANG": "Dilution possible",
                "FINANCING_DEPENDENCE": "La réponse dépend d’un seul financement", "FX_QUOTATION_CONFLICT": "Devise non convertie ou sens de cotation non déclaré", "UNDATED_INPUT_DECIDES": "Un élément sans date décide de la réponse",
                "STALE_OR_UNSOURCED_INPUT": "Donnée sans source, ou à source périmée", "SINGLE_ASSUMPTION_CONTROLS": "Une seule question ouverte décide de la réponse",
                "CASH_PER_SHARE_BELOW_THRESHOLD": "La trésorerie par action est sous le seuil indiqué", "RESULT_NOT_DETERMINED": "La réponse ne peut pas être déterminée à partir de ce qui est enregistré",
                "CASH_PER_SHARE_DETERIORATION": "La trésorerie par action diluée baisse d’une fin de période à la suivante", "MATERIAL_EVIDENCE_CHANGE": "Un dépôt ou un document ultérieur a révisé les preuves",
                "CONFLICTING_SAVED_ASSUMPTIONS": "Deux éléments enregistrés indiquent des valeurs différentes pour le même élément"}}
CHECK_TITLE = {"en": {"DILUTION_TERMS": "Saved warrant and conversion terms", "ACCELERATION_CROSS_DEFAULT": "Saved debt terms (acceleration, cross-default, covenants)",   # R03-51 xd: check names
                      "FINANCING_DEPENDENCE_SIMULTANEOUS": "Draws and equity issues failing together"},                                                       # that are not finding codes,
               "fr": {"DILUTION_TERMS": "Modalités de bons et de conversions enregistrées", "ACCELERATION_CROSS_DEFAULT": "Modalités de dette enregistrées (exigibilité anticipée, défaut croisé, clauses)",
                      "FINANCING_DEPENDENCE_SIMULTANEOUS": "Tirages et émissions d’actions qui échouent ensemble"}}                                             # in words, never the code
SEV = {"en": {"HIGH": "High", "MEDIUM": "Medium", "INFO": "To verify"}, "fr": {"HIGH": "Élevée", "MEDIUM": "Moyenne", "INFO": "À vérifier"}}
W = {"en": {"h": "Risks found", "page": "Risks found in this project", "co_h": "Risks found for this company", "lead": "Found automatically in what is already saved here, by the same engines that compute the results. Factual and conditional: not a recommendation to buy, sell or hold.",
            "stamp": "Computed {at} by {build}. Nothing was saved.", "none": "No finding recorded by these checks in what is saved ({n} item(s) read); this is not proof that no risk exists. This is not a statement that there is no risk: only the checks listed below were run on the saved inputs.",
            "nothing": "Nothing saved here can be read for risks yet: add a funding plan, a payment calendar or a question.", "all": "All risks and their proof", "basis": "What was computed", "evidence": "Evidence",
            "clears": "What would clear it", "next": "Next document to check", "proof": "Open the proof", "rule": "Severity rule", "sev": "Severity", "filter": "Show", "all_sev": "all severities", "apply": "Apply",
            "from": "From", "json": "Download as JSON", "not_scanned": "Not read", "cited": "cited", "not_ev": "NOT EVIDENCED: assumption or unknown origin", "partly": "partly cited", "count": "{h} high · {m} medium · {i} to verify",
            "kinds": {"DEBT_TERMS": "stated debt terms (reading, not saved)", "SAVED_DEBT_TERMS": "Saved financing terms", "FUNDING_PLAN": "funding plan", "SCHEDULE": "payment calendar", "THESIS": "question", "FINANCING": "financing alternative", "FIN_COMPARISON": "financing comparison", "PROJECT": "project", "COMPANY": "company"}, "projects": "Projects holding this company", "computed": "Computed section (not part of any saved record)",
            "unit": "amounts in", "back": "Back to the project", "shown": "{n} of {t} shown", "none_sev": "No finding of this severity.", "none_class": "No finding of this kind.", "co_read": "{n} saved item(s) read"},
     "fr": {"h": "Risques relevés", "page": "Risques relevés dans ce projet", "co_h": "Risques relevés pour cette société", "lead": "Relevés automatiquement dans ce qui est déjà enregistré ici, par les mêmes moteurs que ceux qui calculent les résultats. Factuels et conditionnels" + NB + ": ce n’est pas une recommandation d’acheter, de vendre ou de conserver.",
            "stamp": "Calculé le {at} par {build}. Rien n’a été enregistré.", "none": "Aucun constat enregistré par ces vérifications dans ce qui est enregistré ({n} élément(s) lu(s))" + NB + "; ce n’est pas la preuve qu’il n’existe aucun risque. Cela ne signifie pas qu’il n’y a aucun risque" + NB + ": seules les vérifications indiquées ci-dessous ont été faites sur les données enregistrées.",
            "nothing": "Rien de ce qui est enregistré ici ne peut encore être lu" + NB + ": ajoutez un plan de financement, un calendrier de paiements ou une question.", "all": "Tous les risques et leur preuve", "basis": "Ce qui a été calculé", "evidence": "Preuves",
            "clears": "Ce qui le lèverait", "next": "Prochain document à vérifier", "proof": "Ouvrir la preuve", "rule": "Règle de gravité", "sev": "Gravité", "filter": "Afficher", "all_sev": "toutes les gravités", "apply": "Appliquer",
            "from": "Source", "json": "Télécharger en JSON", "not_scanned": "Non lu", "cited": "cité", "not_ev": "NON ÉTAYÉ" + NB + ": hypothèse ou origine inconnue", "partly": "en partie cité", "count": "{h} élevée(s) · {m} moyenne(s) · {i} à vérifier",
            "kinds": {"DEBT_TERMS": "modalités de dette indiquées (lecture non enregistrée)", "SAVED_DEBT_TERMS": "Modalités de financement enregistrées", "FUNDING_PLAN": "plan de financement", "SCHEDULE": "calendrier de paiements", "THESIS": "question", "FINANCING": "option de financement", "FIN_COMPARISON": "comparaison de financement", "PROJECT": "projet", "COMPANY": "société"}, "projects": "Projets qui suivent cette société", "computed": "Section calculée (ne fait partie d’aucun enregistrement)",
            "unit": "montants en", "back": "Retour au projet", "shown": "{n} sur {t} affichés", "none_sev": "Aucun constat de cette gravité.", "none_class": "Aucun constat de cette nature.", "co_read": "{n} élément(s) enregistré(s) lu(s)"}}
REASON = {"en": {"EXPECTED_CLOSE_NOT_CONFIRMED": "the expected close is not confirmed (the expected-close scenario is not selected)", "COUNTED_UNDER_ASSUMED": "counted under an assumed date",
                 "COUNTED_UNDER_EXPECTED_ON_OR_ABOUT": "counted on an expected 'on or about' date", "SHARE_POLICY_MISSING": "no fractional-share rule is stated", "CASH_IN_LIEU_TERMS_MISSING": "cash in lieu has no stated reference price",
                 "CONVERSION_TERM_MISSING": "the conversion term is missing", "UNSUPPORTED_CONTRACT_FEATURE": "a contract feature is not modelled", "TIMING_UNKNOWN": "its date is unknown",
                 "GATE_NOT_TRUE": "its stated conditions are not all met (draft financing alternative)", "TERMS_MISSING": "terms needed for the share count are missing"},
          "fr": {"EXPECTED_CLOSE_NOT_CONFIRMED": "la clôture prévue n’est pas confirmée (le scénario de clôture prévue n’est pas choisi)", "COUNTED_UNDER_ASSUMED": "compté à une date supposée",
                 "COUNTED_UNDER_EXPECTED_ON_OR_ABOUT": "compté à une date prévue «" + NB + "vers le" + NB + "»", "SHARE_POLICY_MISSING": "aucune règle pour les fractions d’action n’est indiquée", "CASH_IN_LIEU_TERMS_MISSING": "le paiement en espèces des fractions n’a pas de prix de référence indiqué",
                 "CONVERSION_TERM_MISSING": "la modalité de conversion manque", "UNSUPPORTED_CONTRACT_FEATURE": "une clause du contrat n’est pas modélisée", "TIMING_UNKNOWN": "sa date est inconnue",
                 "GATE_NOT_TRUE": "ses conditions indiquées ne sont pas toutes remplies (option de financement en projet)", "TERMS_MISSING": "des modalités nécessaires au nombre d’actions manquent"}}
# R03-44 yz (IR44-S2-06/07/08): what a not-confirmed answer depends on (riskscan._dependency codes); the French carries its own "de"
DEPENDS = {"en": {"ALLOCATION": "which eligible cash pays first", "SAME_DAY_ORDER": "the order of same-day operations", "UNDATED_ITEM": "an item whose date is not known",
                  "TRANSFER_SOURCE": "a transfer whose source account is not declared", "INPUT_UNKNOWN": "an input that is not known", "NOT_DETERMINED": "inputs the engine cannot resolve",
                  "FX_SETTLEMENT_POLICY": "how a converted amount is settled (exactly or to the cent)"},
           "fr": {"ALLOCATION": "de la trésorerie admissible utilisée en premier", "SAME_DAY_ORDER": "de l’ordre des opérations du même jour", "UNDATED_ITEM": "d’un élément dont la date n’est pas connue",
                  "TRANSFER_SOURCE": "d’un transfert dont le compte source n’est pas déclaré", "INPUT_UNKNOWN": "d’une donnée inconnue", "NOT_DETERMINED": "de données que le moteur ne peut pas résoudre",
                  "FX_SETTLEMENT_POLICY": "du règlement d’un montant converti (exactement ou au cent)"}}
STATUS = {"en": {"HOLDS": "holds", "FAILS": "fails"}, "fr": {"HOLDS": "est respectée", "FAILS": "n’est pas respectée"}}


def w(k, lang):
    return W["fr" if lang == "fr" else "en"][k]


def num(v, lang):
    from v9.delta import project_view as V
    if v is None:
        return "—"
    s_ = str(v)
    if "/" in s_:                                                                   # an exact fraction stays exact
        return s_
    return V.num(v, lang)


def _list(xs, lang):
    xs = [str(x) for x in xs or []]
    return ", ".join(xs) if xs else "—"


def item_label(item, lang) -> str:
    """Customer wording of a question input or financing term named in a finding (R03-48 lead, R0348-LEAD-UI-02: the finding text
    showed internal field keys such as opening_usable_cash or gross_proceeds). Uses the existing EN/FR label tables; an unknown
    key reads with spaces instead of underscores. Display only: finding records and digests are unchanged."""
    from v9.delta import financing_view as _FV, qinverse_view as _QV          # local import: both pages import this module's helpers
    fr = lang == "fr"; s = str(item)
    if s in _QV.PARTS:
        return _QV.PARTS[s][fr]
    if s in _FV.TERM_LABELS:
        return _FV.TERM_LABELS[s][fr]
    if s in SAVED_NAMES:                                                       # R03-51 xd: names of saved terms, in the page's language
        return SAVED_NAMES[s][fr]
    return s.replace("_", " ")


SAVED_NAMES = {"saved financing terms": ("saved financing terms", "modalités de financement enregistrées"), "saved dilution terms": ("saved dilution terms", "modalités de dilution enregistrées")}


def _reason(code, lang):
    return REASON["fr" if lang == "fr" else "en"].get(code, code)


_CLS_DEP = {"UNKNOWN_INPUT": "INPUT_UNKNOWN", "ORDER_DEPENDENT": "SAME_DAY_ORDER", "ALLOCATION_DEPENDENT": "ALLOCATION"}


def _dep_code(b) -> str:
    return b.get("depends_on") or _CLS_DEP.get(b.get("classification")) or "NOT_DETERMINED"


def _dep(code, lang) -> str:
    return DEPENDS["fr" if lang == "fr" else "en"].get(code or "NOT_DETERMINED", DEPENDS["fr" if lang == "fr" else "en"]["NOT_DETERMINED"])


def _base_fails(b, kd, lang) -> str:
    """R03-44 yz (IR44-S2-06): the base payment is said to fail (observed) only when the base answer is a confirmed failure."""
    fr = lang == "fr"; tail = (f" {kd} {b['item']}" if kd else "")
    if b.get("base_classification") in (None, "FAILED_OBLIGATION"):
        return (f"{b.get('base_first_unmet')} du {b.get('base_first_unmet_date')} manque déjà" + (f" avec{tail}" if kd else "") + " (observé)." if fr
                else f"{b.get('base_first_unmet')} on {b.get('base_first_unmet_date')} already fails" + (f" with{tail}" if kd else "") + " (observed).")
    return (f"{b.get('base_first_unmet')} du {b.get('base_first_unmet_date')} n’a pas de réponse confirmée" + (f" avec{tail}" if kd else "") + " (voir le premier paiement non couvert)." if fr
            else f"{b.get('base_first_unmet')} on {b.get('base_first_unmet_date')} has no confirmed answer" + (f" with{tail}" if kd else "") + " (see the first unmet payment).")


def describe(f: dict, lang: str) -> dict:
    """The four customer sentences of one finding: what was computed, what would clear it, the next document, and the evidence state."""
    fr = lang == "fr"; b = f["basis"]; c = f["code"]; n = lambda v: num(v, lang); u = b.get("unit") or ""; col = NB + ":" if fr else ":"
    if (f.get("source") or {}).get("kind") == "SAVED_DEBT_TERMS" and b.get("reading") != "HYPOTHETICAL":    # R03-49 wd: dated / unsupported / other version
        s_ = _saved_terms_text(f, lang)
    elif (f.get("source") or {}).get("kind") in ("DEBT_TERMS", "SAVED_DEBT_TERMS"):  # R03-48 wf: findings of a stated-debt-terms reading (R03-49 wd: or saved terms)
        s_ = _debt_terms_text(f, lang)
    elif c == "DILUTION_OVERHANG" and b.get("state") == "POTENTIAL":           # R03-48 wf: shares a conversion could create; not issued
        pv = b.get("potential_vs_opening")
        s_ = (f"{b.get('instrument')}{col} principal encore dû à la fin de l’horizon {n(b.get('principal'))} ({u}), convertible ({b.get('rule')})" + NB + f"; {n(b.get('potential_shares'))} actions ({b.get('share_unit')}) pourraient être créées"
              + (f", soit {n(pv)} du nombre d’ouverture ({n(b.get('opening_shares'))})" if pv is not None else "") + ". Ce sont des actions potentielles, pas des actions émises" + NB + "; elles ne sont comptées nulle part comme émises."
              if fr else f"{b.get('instrument')}: principal still outstanding at the horizon end {n(b.get('principal'))} ({u}), convertible ({b.get('rule')}); {n(b.get('potential_shares'))} shares ({b.get('share_unit')}) could be created"
              + (f", {n(pv)} of the opening count ({n(b.get('opening_shares'))})" if pv is not None else "") + ". These are potential shares, not issued shares; they are not counted as issued anywhere.")
    elif c == "FIRST_UNMET_PAYMENT" and b.get("period"):
        s_ = (f"Période {b['period']}{col} valeur {n(b.get('value'))} pour la condition {b.get('operator')} {n(b.get('threshold'))} ({u})" + NB + "; les obligations listées de la période ne sont pas couvertes."
              if fr else f"Period {b['period']}: value {n(b.get('value'))} against the condition {b.get('operator')} {n(b.get('threshold'))} ({u}); the listed obligations of the period are not covered.")
    elif c == "FIRST_UNMET_PAYMENT" and b.get("depends_on") == "ALLOCATION":        # R03-43 xf1 (IR43-S1-04): the dependency, not an unpaid amount
        an = {"WIDEST_FIRST": ("la trésorerie la moins restreinte d’abord", "least restricted cash first"), "NARROWEST_FIRST": ("la trésorerie la plus restreinte d’abord", "most restricted cash first")}
        parts = [(f"{an.get(k, (k, k))[0]} ({k}){col} payé {n(v.get('paid'))}, impayé {n(v.get('unpaid'))}" if fr else f"{an.get(k, (k, k))[1]} ({k}): paid {n(v.get('paid'))}, unpaid {n(v.get('unpaid'))}")
                 for k, v in sorted((b.get("by_allocation") or {}).items())]
        s_ = (f"{b.get('label') or b['payment']} ({b['payment']}), échéance le {b.get('date')}{col} {n(b.get('due'))} dus. Son paiement à l’échéance dépend de la trésorerie admissible utilisée en premier (un plan ne peut pas l’indiquer" + NB + "; les deux affectations ont été testées)" + col + " " + (NB + "; ").join(parts) + f" ({u})."
              if fr else f"{b.get('label') or b['payment']} ({b['payment']}) due {b.get('date')}: {n(b.get('due'))} due. Whether it is paid when due depends on which eligible cash pays first (a plan cannot state this; both allocations were tested): " + "; ".join(parts) + f" ({u}).")
        if b.get("unpaid_under_every_allocation_at_least") is not None:      # R03-52 xd (XD-JOINT-07)
            m_ = num(b["unpaid_under_every_allocation_at_least"], lang)
            s_ += (f" Aucune affectation ne paie pour autant tous les paiements listés" + NB + f": au moins {m_} reste impayé quelle que soit l’affectation" + NB + "; un paiement manqué est certain, seul le paiement concerné en dépend." if fr
                   else f" Yet no allocation pays every listed payment: at least {m_} is left unpaid under every allocation; a missed payment is certain, only which one depends on it.")
    elif c == "FIRST_UNMET_PAYMENT" and b.get("depends_on") == "FX_NOT_CONVERTED":   # R03-52 xd (XF52-FX-BLOCKED-02): the dependency, not a confirmed unpaid amount
        its_ = _list([x["item"] for x in b.get("fx_items") or []], lang)
        s_ = (f"{b.get('label') or b['payment']} ({b['payment']}), échéance le {b.get('date')}{col} {n(b.get('due'))} dus. Le calcul laisse {n(b.get('unpaid_computed'))} impayé, mais {its_} est dans une autre devise et n’a pas été converti (aucun taux utilisable)" + NB + "; cette trésorerie est laissée hors du calcul, jamais comptée comme zéro ni comme devise du plan. Ce n’est donc pas un constat de défaut de paiement" + f" ({u})."
              if fr else f"{b.get('label') or b['payment']} ({b['payment']}) due {b.get('date')}: {n(b.get('due'))} due. The calculation leaves {n(b.get('unpaid_computed'))} unpaid, but {its_} is in another currency and was not converted (no usable rate); that cash is left out of the calculation, never counted as zero or as plan currency, so this is not a finding that the payment fails ({u}).")
    elif c == "FIRST_UNMET_PAYMENT" and b.get("depends_on") == "TRANSFER_SOURCE":   # R03-44 yc (XR-D02): the dependency, not a confirmed unpaid amount
        s_ = (f"{b.get('label') or b['payment']} ({b['payment']}), échéance le {b.get('date')}{col} {n(b.get('due'))} dus. Le calcul laisse {n(b.get('unpaid_computed'))} impayé, mais le transfert {_list(b.get('transfers'), lang)} n’a pas été calculé tel qu’indiqué (son compte source n’est pas déclaré avec ces usages permis)" + NB + f"; ce n’est donc pas un constat de défaut de paiement ({u})."
              if fr else f"{b.get('label') or b['payment']} ({b['payment']}) due {b.get('date')}: {n(b.get('due'))} due. The calculation leaves {n(b.get('unpaid_computed'))} unpaid, but the transfer {_list(b.get('transfers'), lang)} was not computed as stated (its source account is not declared with those permitted uses), so this is not a finding that the payment fails ({u}).")
    elif c == "FIRST_UNMET_PAYMENT":
        el = b.get("eligible_cash_when_due")
        el = n(el) if not isinstance(el, list) else " / ".join(n(x) for x in el)
        s_ = (f"{b.get('label') or b['payment']} ({b['payment']}), échéance le {b.get('date')}{col} {n(b.get('due'))} dus, {n(b.get('unpaid'))} impayés à l’échéance ({u})" + (f" ; trésorerie admissible à l’échéance {el}".replace(" ;", NB + ";") if b.get("eligible_cash_when_due") is not None else "") + "."
              if fr else f"{b.get('label') or b['payment']} ({b['payment']}) due {b.get('date')}: {n(b.get('due'))} due, {n(b.get('unpaid'))} unpaid when due ({u})" + (f"; eligible cash when due {el}" if b.get("eligible_cash_when_due") is not None else "") + ".")
        if b.get("classification") == "ORDER_DEPENDENT":
            s_ += (" Le résultat dépend de l’ordre des opérations du même jour (les deux ordres ont été testés)." if fr else " The result depends on the same-day order (both orders were tested).")
        if b.get("unpaid_at_least_any_allocation") is not None:              # R03-52 xd (XD-UNPAID-RANGE)
            m_ = n(b["unpaid_at_least_any_allocation"])
            s_ += (f" Avec la meilleure répartition de la trésorerie admissible, il reste à court d’au moins {m_}" + NB + "; le montant impayé ci-dessus est celui que laissent les deux règles d’affectation testées." if fr
                   else f" Under the best split of the eligible cash it is still short by at least {m_}; the unpaid amount above is what the two tested allocation rules leave.")
    elif c == "RUNWAY_BELOW_HORIZON":
        cov = (f"Les paiements listés ne sont couverts que jusqu’au {b['covered_through']}" if fr else f"Listed payments are covered through {b['covered_through']} only") if b.get("covered_through") else ("Aucun paiement listé n’est couvert depuis la date d’ouverture" if fr else "No listed payment is covered from the opening date")
        s_ = (f"{cov}" + NB + f"; l’horizon se termine le {b.get('horizon_end')}. {b['payment']} du {b.get('date')} manque de {n(b.get('unpaid'))} ({u})."
              if fr else f"{cov}; the horizon ends {b.get('horizon_end')}. {b['payment']} on {b.get('date')} is short {n(b.get('unpaid'))} ({u}).")
    elif c == "FLOOR_BREACH":
        s_ = (f"Période {b['period']}{col} valeur {n(b.get('value'))}, sous le plancher de {n(b.get('threshold'))} ({u})" + NB + "; les paiements sont couverts, le plancher ne l’est pas."
              if fr else f"Period {b['period']}: value {n(b.get('value'))}, below the floor of {n(b.get('threshold'))} ({u}); payments are covered but the floor is not.")
    elif c == "RESTRICTED_CASH_COUNTED_AS_USABLE" and b.get("trigger") == "RELEASE_RELIED_ON":
        s_ = (f"Tous les paiements listés ne sont payés que grâce à la libération {b['item']} de {n(b.get('amount'))} le {b.get('date')} (base" + NB + f": {b.get('release_basis')}). Sans elle, {b['without_payment']} du {b.get('without_date')} manque de {n(b.get('without_unpaid'))} ({u})."
              if fr else f"Every listed payment is paid only because of the release {b['item']} of {n(b.get('amount'))} on {b.get('date')} (basis: {b.get('release_basis')}). Without it, {b['without_payment']} on {b.get('without_date')} is short {n(b.get('without_unpaid'))} ({u}).")
        if b.get("base_state") == "ALREADY_FAILS":                                  # R03-44 yb
            s_ = (_base_fails(b, None, lang) + f" Calcul refait sans la libération {b['item']} de {n(b.get('amount'))} le {b.get('date')} (base" + NB + f": {b.get('release_basis')}, hypothétique)" + NB + f": {b['without_payment']} du {b.get('without_date')} manquerait aussi de {n(b.get('without_unpaid'))} ({u})."
                  if fr else _base_fails(b, None, lang) + f" Rerun without the release {b['item']} of {n(b.get('amount'))} on {b.get('date')} (basis: {b.get('release_basis')}, hypothetical): {b['without_payment']} on {b.get('without_date')} would also be short {n(b.get('without_unpaid'))} ({u}).")
    elif c == "RESTRICTED_CASH_COUNTED_AS_USABLE" and b.get("trigger") == "RELEASE_MOVED_LESS":
        s_ = (f"Le transfert {b['item']} de {n(b.get('stated'))} le {b.get('date')} n’a déplacé que {n(b.get('moved'))} (manque {n(b.get('short'))})" + NB + f": le compte d’origine (usages {b.get('from')}) ne détient rien qu’il puisse déplacer ({u})."
              if fr else f"The transfer {b['item']} of {n(b.get('stated'))} on {b.get('date')} moved {n(b.get('moved'))} (short {n(b.get('short'))}): its source account (uses {b.get('from')}) holds nothing it may move ({u}).")
    elif c == "RESTRICTED_CASH_COUNTED_AS_USABLE":
        s_ = (f"À l’échéance de {b['payment']} le {b.get('date')}, {n(b.get('held_not_payable'))} étaient détenus sur des comptes réservés à {_list(b.get('uses'), lang)}" + NB + f"; ils ne peuvent pas payer ce paiement, qui manque de {n(b.get('unpaid'))} ({u}). Les compter comme utilisables montrerait à tort le paiement couvert."
              if fr else f"When {b['payment']} was due on {b.get('date')}, {n(b.get('held_not_payable'))} was held in accounts restricted to {_list(b.get('uses'), lang)}; it may not pay this payment, which is short {n(b.get('unpaid'))} ({u}). Counting it as usable would wrongly show the payment covered.")
        if b.get("classification") not in (None, "FAILED_OBLIGATION"):               # R03-44 yz (IR44-S2-08): an allow-list on the classification (was: unpaid_computed present)
            some = _dep_code(b) in ("SAME_DAY_ORDER", "ALLOCATION")             # R03-44 lead (IR44-S1-03) wording kept: "not a confirmed shortfall"
            fig = b.get("unpaid_computed")
            s_ = (f"À l’échéance de {b['payment']} le {b.get('date')}, {n(b.get('held_not_payable'))} ({u}) étaient détenus sur des comptes réservés à {_list(b.get('uses'), lang)}" + NB + "; ils ne peuvent pas payer ce paiement. "
                  + ((f"Le calcul laisse {n(fig)} impayés dans certains ordres ou affectations testés seulement (voir le premier paiement non couvert)" if some else f"Le calcul laisse {n(fig)} impayés") + NB + ": " if fig is not None else "")
                  + ("ce" if fig is not None else "Ce") + " n’est pas une insuffisance confirmée" + NB + f"; la réponse dépend {_dep(_dep_code(b), lang)}."
                  if fr else f"When {b['payment']} was due on {b.get('date')}, {n(b.get('held_not_payable'))} ({u}) was held in accounts restricted to {_list(b.get('uses'), lang)}; it may not pay this payment. "
                  + ((f"The calculation leaves {n(fig)} unpaid under some tested orders or allocations only (see the first unmet payment)" if some else f"The calculation leaves {n(fig)} unpaid") + ": " if fig is not None else "")
                  + ("this" if fig is not None else "This") + f" is not a confirmed shortfall; the answer depends on {_dep(_dep_code(b), lang)}.")
    elif c == "MATURITY_WALL":
        s_ = (f"Obligations listées dues d’ici le {b.get('horizon_end')}{col} {n(b.get('due_in_horizon'))}. Trésorerie non affectée à l’ouverture {n(b.get('usable_opening'))} + disponibilités non tirées {n(b.get('undrawn_available'))} = {n(b.get('usable_plus_undrawn'))}" + NB + f"; l’écart de {n(b.get('gap'))} doit venir d’encaissements ou d’un nouveau financement ({u})."
              if fr else f"Listed obligations due by {b.get('horizon_end')}: {n(b.get('due_in_horizon'))}. Opening unrestricted cash {n(b.get('usable_opening'))} + undrawn facility availability {n(b.get('undrawn_available'))} = {n(b.get('usable_plus_undrawn'))}; the gap of {n(b.get('gap'))} must come from receipts or new financing ({u}).")
        de = b.get("dated_engine")                                                  # R03-44 yb: which is which
        if de:
            if de.get("first_unmet") and de.get("classification") not in (None, "FAILED_OBLIGATION"):     # R03-44 yz (IR44-S2-07): no observed figure
                obs = (f" Calcul daté" + NB + f": pas de réponse confirmée pour le premier paiement non montré comme couvert, {de['first_unmet']} le {de.get('date')}" + NB + f"; la réponse dépend {_dep(_dep_code(de), lang)}."
                       if fr else f" Dated payment engine: no confirmed answer for the first payment not shown as covered, {de['first_unmet']} on {de.get('date')}; the answer depends on {_dep(_dep_code(de), lang)}.")
            elif de.get("first_unmet"):
                obs = (f" Calcul daté (observé)" + NB + f": premier paiement non couvert {de['first_unmet']} le {de.get('date')}" + (f", impayé {n(de.get('unpaid'))}" if de.get("unpaid") is not None else "") + "."
                       if fr else f" Dated payment engine (observed): first unmet payment {de['first_unmet']} on {de.get('date')}" + (f", unpaid {n(de.get('unpaid'))}" if de.get("unpaid") is not None else "") + ".")
            else:
                obs = (" Calcul daté (observé)" + NB + ": chaque paiement listé est payé à l’échéance avec les encaissements et financements indiqués." if fr
                       else " Dated payment engine (observed): every listed payment is paid when due with the stated receipts and financing.")
            s_ = (("Règle sur données indiquées (risque potentiel)" + NB + ": ") if fr else "Stated-input rule (potential risk): ") + s_ + obs
        if b.get("not_counted"):                                                    # R03-45 zb (ZB-D02): named, never read as zero
            WHY_NC = {"CAPACITY_NOT_STATED": ("capacité non indiquée", "capacity not stated"), "KIND_UNKNOWN": ("type inconnu", "kind unknown"), "EXPIRED": ("expirée à l’ouverture", "expired at the opening"),
                      "OTHER_CURRENCY": ("autre devise, non convertie", "another currency, not converted"), "DATE_NOT_STATED": ("date non indiquée", "date not stated")}
            nc = (NB + "; " if fr else "; ").join(f"{x.get('item')} ({WHY_NC.get(x.get('why'), (x.get('why'), x.get('why')))[0 if fr else 1]}" + (f", {n(x.get('amount'))}" if x.get("amount") else "") + ")" for x in b["not_counted"])
            s_ += (f" Non comptés par cette règle (ce n’est pas zéro)" + col + f" {nc}." if fr else f" Not counted by this rule (this is not zero): {nc}.")
    elif c == "UNDRAWN_FACILITY_CONDITIONAL":
        r_ = _reason(b.get("reason"), lang)
        s_ = ((f"Le tirage {b['item']} de {n(b.get('gross'))} le {b.get('date') or '—'} sur la facilité {b.get('facility')} " + ("est compté" if b.get("counted") else "n’est pas compté") + f"{col} {r_} ({u}).")
              if fr else (f"The draw {b['item']} of {n(b.get('gross'))} on {b.get('date') or '—'} from facility {b.get('facility')} is " + ("counted" if b.get("counted") else "not counted") + f": {r_} ({u})."))
    elif c == "PUT_OR_ACCELERATION_DATE" and b.get("kind") == "PUT":
        st_ = STATUS["fr" if fr else "en"].get(b.get("status"), b.get("status"))
        s_ = (f"Une option de vente distincte de {n(b.get('cash_amount'))} en période {b.get('period')} est payée sur la trésorerie utilisable" + NB + f"; la condition {st_} ({u})."
              if fr else f"A separate put of {n(b.get('cash_amount'))} in period {b.get('period')} is paid from usable cash; the condition {st_} ({u}).")
    elif c == "PUT_OR_ACCELERATION_DATE":
        kd = {"REDEEM": ("Remboursement", "Redemption"), "MIXED": ("Règlement mixte (part en espèces)", "Fixed-split settlement (cash leg)"), "MATURITY": ("Échéance", "Maturity")}.get(b.get("kind"), (b.get("kind"), b.get("kind")))[0 if fr else 1]
        stt = {"EXECUTED": ("payé à l’échéance", "paid when due"), "PAID": ("payé à l’échéance", "paid when due"), "UNEXECUTED": ("non exécuté" + NB + ": sa trésorerie n’était pas entièrement disponible", "not executed: its cash was not available in full"),
               "SHORT_WHEN_DUE": (f"manque {n(b.get('unpaid'))} à l’échéance", f"short {n(b.get('unpaid'))} when due")}.get(b.get("state"), (str(b.get("state")), str(b.get("state"))))[0 if fr else 1]
        s_ = f"{kd} {b['item']} de {n(b.get('cash_amount'))} le {b.get('date')} ({b.get('instrument')}){col} {stt} ({u})." if fr else f"{kd} {b['item']} of {n(b.get('cash_amount'))} on {b.get('date')} ({b.get('instrument')}): {stt} ({u})."
    elif c == "DILUTION_OVERHANG" and b.get("state") == "UNDETERMINED" and b.get("reason") == "TERMS_MISSING":      # R03-44 yb: a draft financing alternative
        kd = {"EQUITY": ("L’émission d’actions", "The equity issue"), "CONVERSION": ("La conversion", "The conversion")}.get(b.get("kind"), (b.get("kind"), b.get("kind")))[0 if fr else 1]
        s_ = (f"{kd} {b['action']} de {n(b.get('principal'))} ({u}) le {b.get('date') or '—'} (option en projet)" + NB + f": le nombre d’actions nouvelles est NON DÉTERMINÉ, il manque {_list(b.get('blocked_by'), lang)}."
              if fr else f"{kd} {b['action']} of {n(b.get('principal'))} ({u}) on {b.get('date') or '—'} (draft alternative): the number of new shares is NOT DETERMINED; missing {_list(b.get('blocked_by'), lang)}.")
    elif c == "DILUTION_OVERHANG" and b.get("alternative"):
        kd = {"EQUITY": ("L’émission d’actions", "The equity issue"), "CONVERSION": ("La conversion", "The conversion")}.get(b.get("kind"), (b.get("kind"), b.get("kind")))[0 if fr else 1]
        own = ((NB + f"; les détenteurs actuels céderaient {num(b.get('ownership_given_up_percent'), lang)}" + NB + f"% de la société (rapport exact {b.get('ownership_given_up')})") if fr else f"; existing holders would give up {b.get('ownership_given_up_percent')}% of the company (exact ratio {b.get('ownership_given_up')})") if b.get("ownership_given_up") else ""
        au = b.get("authorization") or {}
        s_ = (f"{kd} {b['alternative']} (option en projet) émettrait {n(b.get('new_shares'))} actions nouvelles le {b.get('date') or '—'} pour {n(b.get('opening_shares'))} existantes ({b.get('share_unit')}){own}."
              if fr else f"{kd} {b['alternative']} (draft alternative) would issue {n(b.get('new_shares'))} new shares on {b.get('date') or '—'} on {n(b.get('opening_shares'))} existing ({b.get('share_unit')}){own}.")
        if au:
            s_ += (f" Cela dépasse les {n(au.get('available'))} actions autorisées indiquées." if fr else f" This exceeds the stated {n(au.get('available'))} authorized shares.")
    elif c == "CASH_PER_SHARE_BELOW_THRESHOLD":                                       # R03-44 yb
        dil = ((f" Le nombre d’actions passe de {n(b.get('shares_baseline'))} (base du cas) à {n(b.get('shares'))} en fin de période ({b.get('share_unit')})." if fr else f" The share count goes from {n(b.get('shares_baseline'))} (case baseline) to {n(b.get('shares'))} at the period end ({b.get('share_unit')}).")
               if b.get("shares_baseline") not in (None, b.get("shares")) else "")
        s_ = (f"Période {b.get('period')}{col} trésorerie {n(b.get('cash'))} ({u}) pour {n(b.get('shares'))} actions ({b.get('share_unit')}) = {n(b.get('value'))} {_psu(b, lang)}, pour la condition {b.get('operator')} {n(b.get('threshold'))} (écart {n(b.get('margin'))})." + dil
              if fr else f"Period {b.get('period')}: cash {n(b.get('cash'))} ({u}) on {n(b.get('shares'))} shares ({b.get('share_unit')}) = {n(b.get('value'))} {_psu(b, lang)}, against the condition {b.get('operator')} {n(b.get('threshold'))} (margin {n(b.get('margin'))})." + dil)
    elif c == "RESULT_NOT_DETERMINED":                                               # R03-44 yb
        what = []
        for p_ in b.get("problems") or []:
            what.append(f"{p_.get('item') or '—'} ({p_.get('code')}" + (f"{col} {p_.get('detail')}" if p_.get("detail") else "") + ")")
        what += [str(m) for m in b.get("missing") or [] if not isinstance(m, dict)]
        what += [f"{m['field']}" + (f" ({'bloque' if fr else 'blocks'} {_list(m.get('blocks'), lang)})" if m.get("blocks") else "") for m in b.get("missing") or [] if isinstance(m, dict)]
        what += [(f"clause non modélisée {x}" if fr else f"feature not modelled {x}") for x in b.get("unsupported") or []]
        st_ = b.get("state")
        s_ = ((f"Le moteur ne donne pas de réponse ({st_})" + col + " " + (NB + "; ").join(what) + ". Les autres vérifications de cet élément ne disent rien tant que ce n’est pas corrigé.")
              if fr else (f"The engine gives no answer ({st_}): " + "; ".join(what) + ". The other checks of this item say nothing until this is fixed."))
    elif c == "STALE_OR_UNSOURCED_INPUT" and b.get("trigger") == "PINNED_REVISION_SUPERSEDED":
        kd = {"SCHEDULE": ("le calendrier", "the calendar"), "QUESTION": ("la question", "the question")}.get(b.get("member_kind"), ("l’élément", "the item"))[0 if fr else 1]
        s_ = (f"Le projet épingle {kd} {b.get('member')} en version {b.get('pinned')}" + NB + f"; une version {b.get('latest')} a été enregistrée depuis. Les constats de cet élément portent sur la version épinglée" + NB + ": la preuve sur laquelle ils reposent a changé."
              if fr else f"The project pins {kd} {b.get('member')} at version {b.get('pinned')}; version {b.get('latest')} has been saved since. The findings for this item read the pinned version: the evidence they rest on has changed.")
    elif c == "STALE_OR_UNSOURCED_INPUT" and b.get("trigger") == "COMPARISON_STALE":
        it_ = (NB + "; " if fr else "; ").join(f"{x.get('id')} v{x.get('pinned')} → v{x.get('latest')}" for x in b.get("stale") or [])
        s_ = (f"La comparaison de financement {b.get('comparison')} épingle des versions remplacées depuis" + col + f" {it_}. Son résultat enregistré ne décrit plus les données actuelles."
              if fr else f"The financing comparison {b.get('comparison')} pins versions replaced since: {it_}. Its saved result no longer describes the current inputs.")
    elif c == "PUT_OR_ACCELERATION_DATE" and b.get("state") == "NOT_IN_A_CALENDAR_RUN":
        kd = {"REDEEM": ("Remboursement en espèces", "Cash redemption"), "MATURITY": ("Échéance", "Maturity"), "REPAYMENT": ("Remboursement prévu", "Scheduled repayment")}.get(b.get("kind"), (b.get("kind"), b.get("kind")))[0 if fr else 1]
        s_ = (f"{kd} de {n(b.get('cash_amount'))} le {b.get('date')} ({b.get('instrument')}, option en projet)" + NB + ": une date de trésorerie à couvrir si cette option est retenue" + NB + f"; aucun calcul de calendrier ne l’inclut ici ({u})."
              if fr else f"{kd} of {n(b.get('cash_amount'))} on {b.get('date')} ({b.get('instrument')}, draft alternative): a cash date to cover if this alternative is chosen; no calendar run includes it here ({u}).")
    elif c == "DILUTION_OVERHANG" and b.get("state") == "UNDETERMINED":
        ex = b.get("exact_single_shares")
        s_ = (f"La conversion {b['action']} de {n(b.get('principal'))} ({u}) le {b.get('date')} donne exactement {ex} actions" + (" (pas un nombre entier)" if ex and "/" in str(ex) else "") + f", et {_reason(b.get('reason'), lang)}" + NB + f": le nombre d’actions après le plan est NON DÉTERMINÉ (il n’est pas de {n(b.get('opening_shares'))} inchangé)."
              if fr else f"Conversion {b['action']} of {n(b.get('principal'))} ({u}) on {b.get('date')} gives exactly {ex} shares" + (" (not a whole number)" if ex and "/" in str(ex) else "") + f", and {_reason(b.get('reason'), lang)}: the share count after the plan is NOT DETERMINED (it is not {n(b.get('opening_shares'))} unchanged).")
    elif c == "DILUTION_OVERHANG":
        s_ = (f"{n(b.get('new_shares'))} actions nouvelles pour {n(b.get('opening_shares'))} existantes ({b.get('share_unit')})" + NB + f"; les détenteurs actuels cèdent {num(b.get('ownership_given_up_percent'), lang)}" + NB + "% de la société (rapport exact " + str(b.get("ownership_given_up")) + ")."
              if fr else f"{n(b.get('new_shares'))} new shares on {n(b.get('opening_shares'))} existing ({b.get('share_unit')}); existing holders give up {b.get('ownership_given_up_percent')}% of the company (exact ratio {b.get('ownership_given_up')}).")
    elif c == "FINANCING_DEPENDENCE":
        kd = {"DRAW": ("le tirage", "the draw"), "EQUITY": ("l’émission d’actions", "the equity issue")}.get(b.get("kind"), (b.get("kind"), b.get("kind")))[0 if fr else 1]
        if b.get("base_state") == "ALREADY_FAILS":                                  # R03-44 yb: listed next to the observed failure
            s_ = (_base_fails(b, kd, lang) + f" Calcul refait sans {kd} {b['item']} de {n(b.get('amount'))} le {b.get('date')} (hypothétique)" + NB + f": {b['without_payment']} du {b.get('without_date')} manquerait aussi de {n(b.get('without_unpaid'))} ({u})."
                  if fr else _base_fails(b, kd, lang) + f" Rerun without {kd} {b['item']} of {n(b.get('amount'))} on {b.get('date')} (hypothetical): {b['without_payment']} on {b.get('without_date')} would also be short {n(b.get('without_unpaid'))} ({u}).")
        else:
            s_ = (f"Tous les paiements listés sont payés, mais seulement avec {kd} {b['item']} de {n(b.get('amount'))} le {b.get('date')}. Sans lui, {b['without_payment']} du {b.get('without_date')} manque de {n(b.get('without_unpaid'))} ({u})."
                  if fr else f"Every listed payment is paid, but only with {kd} {b['item']} of {n(b.get('amount'))} on {b.get('date')}. Without it, {b['without_payment']} on {b.get('without_date')} is short {n(b.get('without_unpaid'))} ({u}).")
    elif c == "FX_QUOTATION_CONFLICT":
        its = "; ".join(f"{x['item']} ({x.get('currency')}" + (f" {n(x.get('amount'))}" if x.get("amount") else "") + ")" for x in b.get("items") or [])
        if b.get("trigger") == "ACCOUNT_CURRENCY_NOT_CONVERTED":                    # R03-43 xf1
            ac = "; ".join(f"{x['account']} ({x.get('currency')} {n(x.get('opening'))})" for x in b.get("accounts") or [])
            s_ = (f"Comptes d’ouverture dans une autre devise que celle du calendrier ({b.get('plan_currency')}){col} {ac}. Leurs soldes ont été comptés en {b.get('plan_currency')} sans conversion" + NB + ": la réponse peut être fausse."
                  if fr else f"Opening accounts in a currency other than the calendar's ({b.get('plan_currency')}): {ac}. Their balances were counted as {b.get('plan_currency')} without conversion: the answer may be wrong.")
        elif b.get("schema"):
            s_ = (f"Le taux de {its} est indiqué en from_per_to, ce que {b['schema']} ne déclare pas." if fr else f"The rate of {its} is stated from_per_to, which {b['schema']} does not declare.")
        else:
            s_ = (f"Éléments dans une autre devise, non convertis dans ce plan en {b.get('plan_currency')}{col} {its}. Le résultat ne les inclut pas." if fr else f"Items in another currency are not converted in this {b.get('plan_currency')} plan: {its}. The result does not include them.")
    elif c == "UNDATED_INPUT_DECIDES" and b.get("trigger") == "OBLIGATION_DATE_UNKNOWN":    # R03-45 zb (ZB-D01)
        its_ = (NB + "; " if fr else "; ").join(f"{i} ({n((b.get('amounts') or {}).get(i))})" for i in b.get("items") or [])
        s_ = (f"Paiement sans date" + col + f" {its_}. Le calcul le laisse hors de chaque scénario testé" + NB + ": s’il est couvert à l’échéance n’est pas déterminé (il n’est ni compté comme payé, ni comme nul) ({u})."
              if fr else f"Payment with no date: {its_}. The calculation leaves it out of every tested scenario: whether it is covered when due is not determined (it is counted neither as paid nor as zero) ({u}).")
    elif c == "UNDATED_INPUT_DECIDES":
        s_ = (f"{b['payment']} du {b.get('date')} manque de {n(b.get('unpaid_dated'))} selon les éléments datés, alors que {_list(b.get('items'), lang)} n’a pas de date. S’il arrive à temps la réponse peut changer" + NB + f": elle n’est pas déterminée ({u})."
              if fr else f"{b['payment']} on {b.get('date')} is short {n(b.get('unpaid_dated'))} under the dated items, while {_list(b.get('items'), lang)} has no date. If it arrives in time the answer can change: it is not determined ({u}).")
    elif c == "STALE_OR_UNSOURCED_INPUT":
        parts = []
        if b.get("items"):
            parts.append((f"Données d’origine inconnue{col} " if fr else "Inputs of unknown origin: ") + _list(b["items"], lang) + ".")
        for c_ in b.get("contexts") or []:                                    # R03-48 wf (R-RISK-DASH): the state in words, never the raw code
            w_ = CTX_W["fr" if fr else "en"].get(str(c_.get("state") or "").upper(), CTX_W["fr" if fr else "en"]["OTHER"])
            parts.append((f"Le contexte de source cité pour {item_label(c_.get('item'), lang)} est {w_}." if fr else f"The source context cited for {item_label(c_.get('item'), lang)} is {w_}."))
        s_ = " ".join(parts)
    elif c == "SINGLE_ASSUMPTION_CONTROLS":
        a, b2 = b.get("a") or {}, b.get("b") or {}
        sa = STATUS["fr" if fr else "en"].get(a.get("status"), a.get("status")); sb = STATUS["fr" if fr else "en"].get(b2.get("status"), b2.get("status"))
        s_ = (f"Question ouverte {b['unknown']}" + NB + f": «" + NB + f"{b.get('question')}" + NB + f"». Avec «" + NB + f"{a.get('answer')}" + NB + f"» la condition {sa} (marge {n(a.get('margin'))})" + NB + f"; avec «" + NB + f"{b2.get('answer')}" + NB + f"» elle {sb} (marge {n(b2.get('margin'))}) ({u})."
              if fr else f"Open question {b['unknown']}: “{b.get('question')}”. With “{a.get('answer')}” the condition {sa} (margin {n(a.get('margin'))}); with “{b2.get('answer')}” it {sb} (margin {n(b2.get('margin'))}) ({u}).")
    elif c == "CASH_PER_SHARE_DETERIORATION":                                         # R03-45 zb (§10A)
        CA = {"REDUCED_CASH": ("moins de trésorerie (le nombre d’actions n’augmente pas)", "less cash (the share count does not increase)"),
              "INCREASED_SHARES": ("plus d’actions (la trésorerie ne baisse pas)", "more shares (cash does not fall)"), "BOTH": ("les deux" + NB + ": moins de trésorerie et plus d’actions", "both: less cash and more shares"),
              "OTHER": ("autre (voir les chiffres)", "other (see the figures)")}
        per = (NB + "; " if fr else "; ").join(f"{x['period']}" + col + " " + (f"{n(x['cash'])} / {n(x['shares'])} = {n(x['value'])}" if x.get("value") is not None else (("donnée manquante" if fr else "missing") + f" ({x.get('missing')})")) for x in b.get("periods") or [])
        cu = (b.get("compatibility") or {}).get("unit") or u                        # the case's own unit (money; shares), as the engine read it
        s_ = (f"Trésorerie utilisable ÷ actions en fin de période ({str(cu).replace(';', NB + ';')}){col} {per}. De {b.get('from_period')} à {b.get('period')}, la valeur passe de {n(b.get('value_from'))} à {n(b.get('value'))} {_psu(b, lang)} (écart {n(b.get('change'))}). Cause{col} {CA.get(b.get('cause'), (b.get('cause'), b.get('cause')))[0]}. "
              f"Avec les actions de {b.get('from_period')}, la trésorerie de {b.get('period')} donnerait {n(b.get('cash_only'))}" + NB + f"; avec la trésorerie de {b.get('from_period')}, les actions de {b.get('period')} donneraient {n(b.get('shares_only'))}. "
              f"Même cas, même scénario et mêmes définitions pour chaque période. À sa propre période, la condition de la question {STATUS['fr'].get(b.get('status'), b.get('status'))}."
              if fr else f"Usable cash ÷ shares at the period end ({cu}): {per}. From {b.get('from_period')} to {b.get('period')} the value goes from {n(b.get('value_from'))} to {n(b.get('value'))} {_psu(b, lang)} (change {n(b.get('change'))}). Cause: {CA.get(b.get('cause'), (b.get('cause'), b.get('cause')))[1]}. "
              f"With {b.get('from_period')} shares, {b.get('period')} cash would give {n(b.get('cash_only'))}; with {b.get('from_period')} cash, {b.get('period')} shares would give {n(b.get('shares_only'))}. "
              f"Same case, scenario and definitions for every period. At its own period, the question’s condition {STATUS['en'].get(b.get('status'), b.get('status'))}.")
    elif c == "MATERIAL_EVIDENCE_CHANGE":                                              # R03-45 zb (§10B)
        cl = b.get("calculation") or {}; S_ = STATUS["fr" if fr else "en"]
        ch = (NB + "; " if fr else "; ").join(f"{x['path']}" + col + f" {x.get('old')} → {x.get('new')}" for x in b.get("changes") or []) or ("aucune donnée de calcul" if fr else "no calculation input")
        src_o = ", ".join(str(x.get("title") or x.get("url")) for x in b.get("original_sources") or []) or "—"; src_n = ", ".join(str(x.get("title") or x.get("url")) for x in b.get("revised_sources") or []) or "—"
        con = {"CHANGES": ("la réponse change", "the answer changes"), "MARGIN_ONLY": ("seule la marge change, pas la réponse", "only the margin changes, not the answer"), "UNCHANGED": ("ni la réponse ni la marge ne changent", "neither the answer nor the margin changes")}.get(b.get("conclusion"), ("—", "—"))[0 if fr else 1]
        rd = ((f"Ce projet lit encore la version {b.get('read_version')}" + NB + f"; la version {b.get('new_version')} est la version révisée. La recherche antérieure n’a pas été modifiée.") if b.get("reads") == "EARLIER_VERSION" else (f"La version lue ici ({b.get('read_version')}) est la version révisée" + NB + f"; la version {b.get('old_version')} reste enregistrée telle quelle.")) if fr \
            else ((f"This project still reads version {b.get('read_version')}; version {b.get('new_version')} is the revised one. The earlier research was not changed.") if b.get("reads") == "EARLIER_VERSION" else (f"The version read here ({b.get('read_version')}) is the revised one; version {b.get('old_version')} stays saved as it was."))
        s_ = (f"Fiche de changement {b.get('card')} ({b.get('kind')}), question {b.get('question')} v{b.get('old_version')} → v{b.get('new_version')}, publication {b.get('date') or 'non indiquée'}. Valeurs d’origine → révisées{col} {ch}. Source d’origine{col} {src_o}" + NB + f"; source révisée{col} {src_n}. "
              f"Calcul{col} {S_.get(cl.get('old_status'), cl.get('old_status'))} (période déterminante {_list(cl.get('old_binding'), lang)}) → {S_.get(cl.get('new_status'), cl.get('new_status'))} (période déterminante {_list(cl.get('new_binding'), lang)})" + NB + f"; {con}. "
              + (f"Hypothèses touchées{col} {_list(b.get('affected_assumptions'), lang)}. " if b.get("affected_assumptions") else "") + rd + (" Examen requis." if b.get("review_required") else " Pas d’examen requis par cette règle.")
              if fr else f"Change card {b.get('card')} ({b.get('kind')}), question {b.get('question')} v{b.get('old_version')} → v{b.get('new_version')}, published {b.get('date') or 'not stated'}. Original → revised values: {ch}. Original source: {src_o}; revised source: {src_n}. "
              f"Calculation: {S_.get(cl.get('old_status'), cl.get('old_status'))} (binding period {_list(cl.get('old_binding'), lang)}) → {S_.get(cl.get('new_status'), cl.get('new_status'))} (binding period {_list(cl.get('new_binding'), lang)}); {con}. "
              + (f"Assumptions affected: {_list(b.get('affected_assumptions'), lang)}. " if b.get("affected_assumptions") else "") + rd + (" Review required." if b.get("review_required") else " No review required by this rule."))
        if b.get("affected_findings"):
            s_ += ((f" Constats de cette question dans cette analyse" + col + " ") if fr else " Findings of this question in this scan: ") + ", ".join(f"{x.get('n')}. {TITLE['fr' if fr else 'en'].get(x['code'], x['code'])}" for x in b["affected_findings"]) + "."
    elif c == "CONFLICTING_SAVED_ASSUMPTIONS":                                         # R03-45 zb (§10C)
        WH = {"PAYMENT": ("le paiement", "payment"), "FACILITY": ("la facilité", "facility"), "RESERVE_RELEASE": ("la libération de réserve", "reserve release"), "SHARE_COUNT": ("le nombre d’actions", "share count"), "FX_RATE": ("le taux de change", "FX rate")}
        ID = {"SAME_SOURCE_REF": ("les deux citent la même source", "both cite the same source"), "DERIVED_FROM": ("l’un est dérivé de l’autre (enregistré)", "one is recorded as derived from the other"),
              "REVISION_OF_SAME_PLAN": ("deux versions du même plan", "two versions of the same plan"), "SAME_CASE_VERSION": ("même version de cas (mêmes preuves)", "same case version (same evidence)"),
              "SAME_ISSUER_REPORTING_DATE_AND_SCALE": ("même émetteur, même date de référence, même échelle d’actions", "same issuer, reporting date and share scale"),
              "SAME_CURRENCY_PAIR_AND_RATE_DATE": ("même paire de devises et même date de taux", "same currency pair and rate date")}
        IN = {"CONTRADICTION": ("contradiction non voulue (rien n’enregistre l’un comme variante de l’autre)", "unintended contradiction (nothing records one as an alternative of the other)"),
              "INTENDED_ALTERNATIVE": ("variante voulue (dérivation enregistrée ou deux hypothèses déclarées)", "intended alternative (a recorded derivation or two declared assumptions)"),
              "INTENT_NOT_RECORDED": ("intention non enregistrée", "intent not recorded")}
        side = lambda x: f"{_src({'source': x}, lang)}" + col + f" {n(x.get('value')) if b.get('field') not in ('date', 'expiry', 'kind') else x.get('value')}" + (f" ({ORIGIN['fr' if fr else 'en'].get(x.get('origin'), x.get('origin'))}" + (f", {x.get('ref')}" if x.get("ref") else "") + ")" if x.get("origin") else "")   # noqa: E731
        a_, b_ = b.get("a") or {}, b.get("b") or {}
        s_ = (f"{WH.get(b.get('what'), (b.get('what'), b.get('what')))[0].capitalize()} {b.get('item')}, champ {b.get('field')} ({ID.get(b.get('identity'), (b.get('identity'), ''))[0]})" + col + f" {side(a_)} ≠ {side(b_)}" + (f" ({u})" if u else "") + f". {IN.get(b.get('intent'), ('', ''))[0].capitalize()}. Rien n’est fusionné ni choisi."
              if fr else f"{WH.get(b.get('what'), (b.get('what'), b.get('what')))[1].capitalize()} {b.get('item')}, field {b.get('field')} ({ID.get(b.get('identity'), ('', b.get('identity')))[1]}): {side(a_)} ≠ {side(b_)}" + (f" ({u})" if u else "") + f". {IN.get(b.get('intent'), ('', ''))[1].capitalize()}. Nothing is merged or chosen.")
    else:
        s_ = c
    if isinstance(b.get("fx"), dict):                                              # R03-49 wx: the plan's rates (direction, date, source, precision)
        from v9.delta import fxsurface as FXS
        s_ = f"{s_} {FXS.sentence(b['fx'], lang)}".strip()
    return {"title": TITLE["fr" if fr else "en"][c], "basis": s_, "clears": _clears(f, lang), "next": _next(f, lang), "evidence": _evidence(f, lang),
            "class": CLASS_W["fr" if fr else "en"][f.get("class") or RS.class_of(c, f["severity"], f.get("source"), b)][0], "why": WHY["fr" if fr else "en"][c], "trigger": _trigger(f, lang),
            "source": _support(f, lang), "assumptions": _assumptions(f, lang), "unknown": _unknown(f, lang)}


def _not_confirmed(b, lang) -> str:
    """R03-52 xd (XD-SPLIT-03/04): payments the two tested rules leave short but that a split of the eligible cash pays: named, never counted
    as unpaid (EN/FR); '' when there are none."""
    nc = b.get("not_confirmed") or []
    if not nc or not isinstance(nc[0], str):
        return ""
    return (f" Non confirmé{NB}: les deux règles testées laissent {_list(nc, lang)} à court, mais une répartition de la trésorerie admissible le paie{NB}; ce n’est pas compté comme impayé."
            if lang == "fr" else f" Not confirmed: the two tested rules leave {_list(nc, lang)} short, but a split of the eligible cash pays it; it is not counted as unpaid.")


def _debt_terms_text(f, lang) -> str:
    """R03-48 wf: one finding of riskscan.scan_debt_terms in words (EN/FR)."""
    s_ = _debt_terms_text0(f, lang)
    if f["code"] in ("PUT_OR_ACCELERATION_DATE", "UNDRAWN_FACILITY_CONDITIONAL") and f["basis"].get("not_confirmed") and not f["basis"].get("newly_unpaid"):
        s_ = s_.replace("Les paiements listés restent couverts dans cette lecture.", "").replace("Les paiements listés restent couverts.", "").replace(
            "The listed payments stay covered in this reading.", "").replace("The listed payments stay covered.", "").rstrip()
    return s_ + _not_confirmed(f["basis"], lang)


def _debt_terms_text0(f, lang) -> str:
    fr = lang == "fr"; b = f["basis"]; c = f["code"]; n = lambda v: num(v, lang); u = b.get("unit") or ""; col = NB + ":" if fr else ":"
    ch = ", ".join(f"{k.split(':', 1)[1]} {CHOICE_W['fr' if fr else 'en'].get(v, v)}" for k, v in (b.get("choices") or {}).items())
    ch = (f" ({'si' if fr else 'if'} {ch})" if ch else "")
    if c == "PUT_OR_ACCELERATION_DATE":
        bad = _list(b.get("newly_unpaid") or [], lang)
        return (f"Selon les modalités indiquées{ch}, {b.get('instrument')} devient exigible le {b.get('date')} (chemin{col} {' → '.join(b.get('path') or [])})" + NB + f"; {n(b.get('cash_amount'))} ({u}) sont avancés, chaque montant une seule fois. "
                + (f"Paiements alors non couverts{col} {bad}." if b.get("newly_unpaid") else "Les paiements listés restent couverts dans cette lecture.")
                if fr else f"Under the stated terms{ch}, {b.get('instrument')} becomes due on {b.get('date')} (path: {' → '.join(b.get('path') or [])}); {n(b.get('cash_amount'))} ({u}) is brought forward, each amount once. "
                + (f"Payments then not covered: {bad}." if b.get("newly_unpaid") else "The listed payments stay covered in this reading."))
    if c == "FLOOR_BREACH":
        return (f"Trésorerie totale {n(b.get('value'))} le {b.get('date')}, sous le minimum indiqué de {n(b.get('threshold'))} ({u}){ch}" + NB + "; c’est un événement de clause, pas un paiement manqué."
                if fr else f"Total cash {n(b.get('value'))} on {b.get('date')}, below the stated minimum of {n(b.get('threshold'))} ({u}){ch}; a covenant event, not a missed payment.")
    if c == "UNDRAWN_FACILITY_CONDITIONAL":
        bad = _list(b.get("newly_unpaid") or [], lang)
        return (f"Le tirage {b.get('item')} de {n(b.get('gross'))} ({u}) n’est plus disponible une fois {b.get('trigger')} survenu{ch}. " + (f"Paiements alors non couverts{col} {bad}." if b.get("newly_unpaid") else "Les paiements listés restent couverts.")
                if fr else f"The draw {b.get('item')} of {n(b.get('gross'))} ({u}) is no longer available once {b.get('trigger')} occurs{ch}. " + (f"Payments then not covered: {bad}." if b.get("newly_unpaid") else "The listed payments stay covered."))
    return c


def _saved_terms_text(f, lang) -> str:
    """R03-49 wd: a finding of the financing terms saved with a plan that needs no assumed event (dated), names terms that are not modelled,
    or says the terms were saved on another version of the plan."""
    fr = lang == "fr"; b = f["basis"]; n = lambda v: num(v, lang); u = b.get("unit") or ""; col = NB + ":" if fr else ":"
    if b.get("reading") == "TERMS_ON_OTHER_VERSION":
        return (f"Les modalités enregistrées l’ont été sur la version {b.get('pinned')} du plan" + NB + f"; la version actuelle est la {b.get('latest')}. Elles ne sont pas lues sur cette version."
                if fr else f"The saved terms were saved on version {b.get('pinned')} of the plan; the current version is {b.get('latest')}. They are not read on this version.")
    if b.get("reading") == "DILUTION_TERMS":                                   # R03-51 xd: saved warrant and conversion terms (never counted as issued)
        return _saved_dilution_text(f, lang)
    if b.get("reading") == "UNSUPPORTED_TERMS":
        names = _list(b.get("terms") or [p_.get("item") for p_ in b.get("problems") or []], lang)
        return (f"Modalités enregistrées non modélisées{col} {names}. Aucun montant, aucune date ni aucun état n’en est calculé" + NB + "; toute conclusion qui en dépend n’est pas étayée."
                if fr else f"Saved terms that are not modelled: {names}. No amount, date or state is computed from them; any conclusion that depends on them is not supported.")
    pays = (NB + "; " if fr else "; ").join(f"{x['id']} {x['date']} {n(x['amount'])}" for x in b.get("interest_payments") or [])
    if b.get("classification") == "ALLOCATION_DEPENDENT":                     # R03-52 xd (XD-SPLIT-04): not a confirmed failure
        return (f"Avec les intérêts indiqués dans les modalités enregistrées, payés comme paiements ({pays}, {u}), les deux règles testées laissent {b.get('id')} à court le {b.get('date')}, mais une répartition de la trésorerie admissible paie {_list(b.get('newly_unpaid') or [], lang)}" + NB + ": ce n’est pas un défaut de paiement confirmé" + NB + "; c’est la trésorerie affectée à chaque paiement qui décide. "
                "Aucun événement n’est supposé" + NB + "; le plan enregistré lui-même n’est pas modifié."
                if fr else f"With the stated interest of the saved terms paid as payments ({pays}, {u}), the two tested rules leave {b.get('id')} short on {b.get('date')}, but a split of the eligible cash pays {_list(b.get('newly_unpaid') or [], lang)}: not a confirmed missed payment; which cash pays which payment decides it. "
                "No event is assumed; the saved plan itself is unchanged.")
    return _saved_interest_text(f, lang, pays) + _not_confirmed(b, lang)


def _saved_interest_text(f, lang, pays) -> str:
    fr = lang == "fr"; b = f["basis"]; u = b.get("unit") or ""; col = NB + ":" if fr else ":"
    return (f"Avec les intérêts indiqués dans les modalités enregistrées, payés comme paiements ({pays}, {u}), {b.get('id')} n’est plus payé en entier le {b.get('date')}" + NB + f"; paiements alors non couverts{col} {_list(b.get('newly_unpaid') or [], lang)}. "
            "Aucun événement n’est supposé" + NB + "; le plan enregistré lui-même n’est pas modifié."
            if fr else f"With the stated interest of the saved terms paid as payments ({pays}, {u}), {b.get('id')} is no longer paid in full on {b.get('date')}; payments then not covered: {_list(b.get('newly_unpaid') or [], lang)}. "
            "No event is assumed; the saved plan itself is unchanged.")


DIL_WHY = {"FRACTION_POLICY": ("no rule for a fraction of a share", "aucune règle pour une fraction d’action"), "CASH_IN_LIEU_PRICE": ("no price for cash in lieu", "aucun prix pour l’espèce versée au lieu d’une fraction"),
           "CASH_IN_LIEU_IN_CASH_EXERCISE": ("cash in lieu in a cash exercise is not defined", "l’espèce versée au lieu d’une fraction dans un exercice en espèces n’est pas définie"),
           "REDEMPTION_UNKNOWN": ("whether the instrument is redeemed is not stated", "le rachat de l’instrument n’est pas indiqué"), "CONVERSION_TERMS_MISSING": ("no reference price", "aucun cours de référence")}


def _saved_dilution_text(f, lang) -> str:
    """R03-51 xd: words for a DILUTION_OVERHANG finding of saved warrant and conversion terms (EN/FR)."""
    fr = lang == "fr"; b = f["basis"]; n = lambda v: num(v, lang); col = NB + ":" if fr else ":"
    if b.get("trigger") == "TOTAL_NOT_DETERMINED":
        why = _list([DIL_WHY.get(w_, (str(w_).replace("_", " ").lower(),) * 2)[1 if fr else 0] for w_ in b.get("why") or []], lang)
        return (f"Modalités de bons et de conversions enregistrées{col} le nombre total d’actions nouvelles n’est PAS DÉTERMINÉ aux cours {_list([n(p_) for p_ in b.get('prices') or []], lang)} ({_list(b.get('blocked') or [], lang)}{col} {why})" + NB + "; toute réponse par action qui en dépend est inconnue, jamais comptée comme 0."
                if fr else f"Saved warrant and conversion terms: the total of new shares is NOT DETERMINED at the prices {_list([n(p_) for p_ in b.get('prices') or []], lang)} ({_list(b.get('blocked') or [], lang)}: {why}); any per-share answer that depends on it is unknown, never counted as 0.")
    if b.get("trigger") == "NO_SHARE_MAXIMUM":
        return (f"Modalités enregistrées{col} {_list(b.get('instruments') or [], lang)} n’a ni prix plancher ni limite d’actions" + NB + "; aucun nombre maximal d’actions nouvelles n’existe. Ce sont des actions potentielles, jamais comptées comme émises."
                if fr else f"Saved terms: {_list(b.get('instruments') or [], lang)} states no floor price and no share limit; there is no maximum number of new shares. These are potential shares, never counted as issued.")
    pct = b.get("new_vs_after")
    return _saved_dilution_top(b, lang, n, col, pct) + _per_share_text(b, lang)


PS_WHY = {"SHARE_COUNT_NOT_DETERMINED": ("the share count is not determined", "le nombre d’actions n’est pas déterminé"), "NO_COMMON_CASH_BEFORE": ("the instruments are read at different dates", "les instruments sont lus à des dates différentes"),
          "CASH_BEFORE_NOT_DETERMINED": ("the cash before is not determined", "la trésorerie avant n’est pas déterminée"), "ZERO_DENOMINATOR": ("no shares after (zero denominator)", "aucune action après (dénominateur nul)")}
PS_M = {"CASH": ("cash exercise", "exercice en espèces"), "CASHLESS": ("cashless exercise", "exercice sans décaissement")}


def _per_share_text(b, lang) -> str:
    """R03-52 xd (LIM-23): cash per diluted share at each listed price, against before, or why there is none (EN/FR)."""
    rows = b.get("per_share") or []
    if not rows:
        return ""
    fr = lang == "fr"
    def q(v):
        from fractions import Fraction as Fr_
        from decimal import Decimal as D_
        f = Fr_(str(v)); x = (D_(f.numerator) / D_(f.denominator)).quantize(D_("0.0001"))
        d = num(format(x.normalize(), "f"), lang)
        return d if Fr_(x) == f else f"≈ {d} ({v})"                         # exact when the 4-place decimal is the value
    parts = []
    for r_ in rows:
        lab = f"{num(r_['price'], lang)}" + (f" ({PS_M[r_['warrant_method']][1 if fr else 0]})" if r_.get("warrant_method") in PS_M else "")
        if r_.get("cash_per_diluted_share") is not None:
            parts.append((f"à {lab}, {q(r_['cash_per_diluted_share'])}" + (f" contre {q(r_['cash_per_share_before'])} avant" if r_.get("cash_per_share_before") is not None else "")) if fr
                         else f"at {lab}, {q(r_['cash_per_diluted_share'])}" + (f" against {q(r_['cash_per_share_before'])} before" if r_.get("cash_per_share_before") is not None else ""))
        else:
            parts.append(f"à {lab}, non déterminée ({PS_WHY.get(r_.get('why'), ('', ''))[1]})" if fr else f"at {lab}, not determined ({PS_WHY.get(r_.get('why'), ('', ''))[0]})")
    sep = NB + "; " if fr else "; "
    return (" Trésorerie par action diluée" + NB + ": " + sep.join(parts) + ".") if fr else (" Cash per diluted share: " + sep.join(parts) + ".")


def _saved_dilution_top(b, lang, n, col, pct) -> str:
    fr = lang == "fr"
    return (f"Modalités enregistrées{col} au cours indiqué {n(b.get('price'))}, jusqu’à {n(b.get('new_shares'))} actions nouvelles pour {n(b.get('shares_before'))} existantes (part après émission {pct})" + NB + "; un scénario de cours, pas une prévision" + NB + "; jamais comptées comme émises."
            if fr else f"Saved terms: at the listed price {n(b.get('price'))}, up to {n(b.get('new_shares'))} new shares on {n(b.get('shares_before'))} existing (share after issue {pct}); a price scenario, not a forecast; never counted as issued.")


CHOICE_W = {"en": {"TRUE": "occurs", "FALSE": "does not occur", "CURED": "is cured", "NOT_CURED": "is not cured"},
            "fr": {"TRUE": "survient", "FALSE": "ne survient pas", "CURED": "est corrigé", "NOT_CURED": "n’est pas corrigé"}}


def _clears(f, lang):
    fr = lang == "fr"; k = f["clears_if"]; n = lambda v: num(v, lang); u = k.get("unit") or (f["basis"].get("unit") or ""); col = NB + ":" if fr else ":"
    kind = k.get("kind")
    T_ = {"MORE_ELIGIBLE_CASH_BY": (f"Au moins {n(k.get('amount'))} de plus en trésorerie pouvant payer {k.get('use') or 'ce paiement'}, disponibles au plus tard le {k.get('date')} ({u}).", f"At least {n(k.get('amount'))} more cash that may pay {k.get('use') or 'this payment'}, available by {k.get('date')} ({u})."),
          "STATED_SAME_DAY_ORDER": (f"Un ordre indiqué pour les opérations du {k.get('date')} (source ou hypothèse explicite).", f"A stated same-day order for {k.get('date')} (a source or an explicit assumption)."),
          "DATE_STATED": (f"Une source datée pour {_list(k.get('items'), lang)}, au plus tard à la date du paiement.", f"A dated source for {_list(k.get('items'), lang)} placing it on or before the payment date."),
          "RELEASE_TERMS": (f"Une clause de libération permettant à la trésorerie réservée à {_list(k.get('uses'), lang)} de payer ce paiement.", f"A release clause allowing cash restricted to {_list(k.get('uses'), lang)} to pay this payment."),
          "RECEIPTS_OR_FACILITY_COVER": (f"Des encaissements confirmés ou un financement engagé d’au moins {n(k.get('amount'))} avant les échéances ({u}).", f"Confirmed receipts or committed financing of at least {n(k.get('amount'))} before the obligations fall due ({u})."),
          "DRAW_CONFIRMED": (f"La confirmation que {k.get('item')} est tiré, avec sa date et la disponibilité de la facilité.", f"Confirmation that {k.get('item')} is drawn, with its date and the facility’s availability."),
          "CASH_AT_DATE": (f"La trésorerie entièrement disponible pour {k.get('item')} le {k.get('date')}.", f"Cash available in full for {k.get('item')} on {k.get('date')}."),
          "NONE_NEEDED": ("Rien à lever" + NB + ": affiché pour que la date et les modalités soient vérifiées.", "Nothing to clear: shown so that the date and terms are checked."),
          "SHARE_TERMS_STATED": ("La règle des fractions d’action (arrondi inférieur, ou espèces avec leur prix de référence) ou la modalité de conversion manquante.", "The fractional-share rule (round down, or cash in lieu with its reference price) or the missing conversion term."),
          "FINANCING_CONFIRMED": (f"La preuve que {k.get('item')} est engagé aux conditions et à la date indiquées.", f"Evidence that {k.get('item')} is committed on the stated terms and date."),
          "STATE_IN_PLAN_CURRENCY": (f"Chaque élément étranger exprimé en {k.get('currency')} à partir d’une source indiquant le taux et son sens de cotation (rien n’est converti automatiquement).", f"Each foreign item restated in {k.get('currency')} from a source stating the rate and its quotation direction (nothing is converted automatically)."),
          "QUOTATION_DECLARED": (f"Une migration explicite vers {k.get('migrate_to')}, qui déclare le sens de cotation.", f"An explicit migration to {k.get('migrate_to')}, which declares the quotation."),
          "SOURCE_LOCATED": (f"Un document source pour {_list(k.get('items'), lang)}.", f"A source document for {_list(k.get('items'), lang)}."),
          "UNKNOWN_RESOLVED": (f"Le document qui répond à {k.get('unknown')}.", f"The document that answers {k.get('unknown')}."),
          "TRANSFER_SOURCE_STATED": (f"Les usages permis du compte d’origine de {k.get('item') or _list(k.get('items'), lang)}, et une clause de libération couvrant ce transfert.", f"The permitted uses of the source account of {k.get('item') or _list(k.get('items'), lang)}, and a release clause covering this transfer."),
          "RELEASE_SOURCED": (f"Une clause source autorisant la libération {k.get('item')} à cette date.", f"A source clause authorising the release {k.get('item')} on that date."),
          "PLAN_COMPUTES": (f"Des données du plan que le moteur peut calculer ({_list(k.get('items'), lang)}).", f"Plan inputs the engine can compute ({_list(k.get('items'), lang)})."),
          "MISSING_STATED": (f"Ce qui manque, indiqué dans la question" + NB + f": {_list(k.get('items'), lang)}.", f"What is missing, stated in the question: {_list(k.get('items'), lang)}."),
          "INTEREST_TERMS_CONFIRMED": (f"La convention qui fixe les intérêts ({_list(k.get('items'), lang)})" + NB + ": taux, décompte des jours et dates de paiement.", f"The agreement that sets the interest ({_list(k.get('items'), lang)}): rate, day count and payment dates."),
          "TERMS_MODELLED_OR_RULED_OUT": (f"Une lecture qui modélise {_list(k.get('items'), lang)}, ou un document montrant qu’elles ne s’appliquent pas.", f"A reading that models {_list(k.get('items'), lang)}, or a document showing they do not apply."),
          "TERMS_SAVED_ON_THIS_VERSION": (f"Des modalités revues et enregistrées sur la version actuelle du plan ({k.get('plan')}).", f"Terms reviewed and saved on the current version of the plan ({k.get('plan')})."),
          "TERMS_COMPUTE": (f"Des modalités que la lecture peut calculer ({_list(k.get('items'), lang)}).", f"Terms the reading can compute ({_list(k.get('items'), lang)})."),
          "TERMS_STATED": (f"Les modalités manquantes, avec leur origine" + NB + f": {_list(k.get('items'), lang)}.", f"The missing terms, with their origin: {_list(k.get('items'), lang)}."),
          "PIN_REVIEWED": (f"Un examen de la version {k.get('latest')} de {k.get('member')}, puis l’épinglage de cette version si elle s’applique.", f"A review of version {k.get('latest')} of {k.get('member')}, then pinning it if it applies."),
          "COMPARISON_RERUN": (f"Une nouvelle comparaison {k.get('comparison')} sur les versions actuelles.", f"A new run of comparison {k.get('comparison')} on the current versions."),
          # R03-45 zb
          "TREND_REVIEWED": ("Rien à lever automatiquement" + NB + ": c’est une tendance calculée. Une question au seuil plus élevé, ou des données de trésorerie et d’actions sourcées pour chaque période, en diraient plus.",
                             "Nothing clears it automatically: it is a computed trend. A question with a higher threshold, or sourced cash and share figures for each period, would say more."),
          "REVISION_REVIEWED": (f"Votre examen de la version {k.get('version')} de {k.get('question')}" + NB + ": épingler la version révisée si elle s’applique (rien n’est remplacé automatiquement).",
                                f"Your review of version {k.get('version')} of {k.get('question')}: pin the revised version if it applies (nothing is replaced automatically)."),
          "CUSTOMER_CHOOSES": (f"Votre choix ou votre correction de l’une des deux valeurs ({k.get('a')}, {k.get('b')}), ou une note indiquant que ce sont des variantes voulues. Rien n’est choisi ici.",
                               f"Your choice or correction of one of the two values ({k.get('a')}, {k.get('b')}), or a note that they are intended alternatives. Nothing is chosen here.")}
    if kind == "INPUT_REACHES":
        lo, hi = (k.get("bounds") or [None, None])[:2]
        return (f"{k.get('label')} = {n(k.get('required'))} est la valeur la plus proche qui rend la condition respectée (recherche exacte sur une donnée, dans votre plage {n(lo)}–{n(hi)}, {u})."
                if fr else f"{k.get('label')} = {n(k.get('required'))} is the nearest value that makes the condition hold (exact one-input search within your stated range {n(lo)}–{n(hi)}, {u}).")
    if kind == "BOUND_EXCEEDED" and k.get("per_share"):                              # R03-44 yb: no one-for-one amount for a per-share condition
        return (f"Même avec {k.get('label')} = {n(k.get('at'))} (votre maximum indiqué {n(k.get('cap'))}), la condition par action n’est pas respectée. Aucune valeur de la plage indiquée ne la lève ({u})."
                if fr else f"Even at {k.get('label')} = {n(k.get('at'))} (your stated maximum {n(k.get('cap'))}) the per-share condition still fails. No value in the stated range clears it ({u}).")
    if kind == "BOUND_EXCEEDED":
        return (f"Même avec {k.get('label')} = {n(k.get('at'))} (votre maximum indiqué {n(k.get('cap'))}), il manque {n(k.get('still_short'))}" + NB + f"; à un pour un il faudrait {n(k.get('needed_one_for_one'))}, au-delà du plafond. Aucune valeur de la plage indiquée ne le lève ({u})."
                if fr else f"Even at {k.get('label')} = {n(k.get('at'))} (your stated maximum {n(k.get('cap'))}) it is still short {n(k.get('still_short'))}; one for one it would need {n(k.get('needed_one_for_one'))}, beyond the cap. No value in the stated range clears it ({u}).")
    if kind in T_:
        return T_[kind][0 if fr else 1]
    return "Non déterminé par les moteurs disponibles." if fr else "Not determined by the engines on file."


def _next(f, lang):
    fr = lang == "fr"; k = f["next_action"]; kind = k.get("kind")
    T_ = {"CONFIRM_INFLOW_DATE": (f"Trouver le document qui date {k.get('item')} (aujourd’hui le {k.get('date')})" + NB + f": il doit arriver au plus tard le {k.get('by')}.", f"Find the document dating {k.get('item')} (now {k.get('date')}): it must arrive by {k.get('by')}."),
          "CONFIRM_PAYMENT_TERMS": (f"Vérifier l’accord ou l’échéancier qui fixe {k.get('label') or k.get('item')}" + NB + ": montant, date et sources de paiement permises.", f"Check the agreement or schedule that fixes {k.get('label') or k.get('item')}: amount, date and permitted sources of payment."),
          "FIND_DATE": (f"Trouver le document qui date {_list(k.get('items'), lang)}.", f"Find the document that dates {_list(k.get('items'), lang)}."),
          "FIND_RELEASE_CLAUSE": (f"Lire la clause de libération ou de restriction du compte réservé ({_list(k.get('uses') or k.get('items') or [k.get('item')], lang)}).", f"Read the release or restriction clause of the restricted account ({_list(k.get('uses') or k.get('items') or [k.get('item')], lang)})."),
          "CONFIRM_RECEIPTS_AND_FACILITIES": ("Vérifier les encaissements et les engagements de facilités qui financent l’horizon.", "Check the receipts and facility commitments that fund the horizon."),
          "CONFIRM_FACILITY_AVAILABILITY": (f"Lire la convention de crédit de la facilité {k.get('facility')}" + NB + ": disponibilité, conditions préalables et échéance.", f"Read the credit agreement of facility {k.get('facility')}: availability, conditions precedent and expiry."),
          "CONFIRM_SETTLEMENT_TERMS": (f"Lire l’acte ou les modalités de {k.get('instrument') or 'l’instrument'}" + NB + ": option de vente, remboursement et échéance.", f"Read the indenture or note terms of {k.get('instrument') or 'the instrument'}: put, redemption and maturity clauses."),
          "FIND_SHARE_TERMS": (f"Lire la clause de conversion de {k.get('instrument')}" + NB + ": fractions d’action et paiement en espèces.", f"Read the conversion clause of {k.get('instrument')}: fractional shares and cash in lieu."),
          "CONFIRM_SHARE_TERMS": ("Vérifier les modalités des actions dans le document d’émission ou de conversion.", "Check the share terms in the offering or conversion document."),
          "FIND_RATE_AND_QUOTATION": (f"Trouver la source du taux et son sens de cotation pour {_list(k.get('currencies'), lang)}.", f"Find the rate source and its quotation direction for {_list(k.get('currencies'), lang)}."),
          "FIND_SOURCE": ((f"Trouver le document source de {_list([item_label(x, lang) for x in k['items']], lang)}." if k.get("items") else "Trouver le document source des données décisives."),   # R03-48 wf (R-RISK-DASH): never "for —"
                          (f"Find the source document for {_list([item_label(x, lang) for x in k['items']], lang)}." if k.get("items") else "Find the source document for the decisive inputs.")),
          "CONFIRM_FINANCING": (f"Trouver la lettre d’engagement ou l’accord de {k.get('item')}.", f"Find the commitment letter or agreement for {k.get('item')}."),
          "OPEN_QUESTIONS": (f"Traiter les {k.get('count')} questions ouvertes de cette question, les plus importantes d’abord.", f"Work through this question’s {k.get('count')} open questions, most material first."),
          "REVIEW_INPUTS": ("Revoir les données.", "Review the inputs."),
          "FIX_PLAN_INPUTS": (f"Ouvrir le plan et corriger {_list(k.get('items'), lang)}.", f"Open the plan and correct {_list(k.get('items'), lang)}."),
          "CONFIRM_INTEREST_TERMS": (f"Lire la convention de {_list(k.get('items'), lang)}" + NB + ": taux, décompte des jours, arrondi et dates de paiement des intérêts.", f"Read the agreement of {_list(k.get('items'), lang)}: interest rate, day count, rounding and payment dates."),
          "REVIEW_AND_SAVE_TERMS": (f"Ouvrir les modalités de dette de {k.get('plan')}, les revoir sur la version actuelle et les enregistrer.", f"Open the debt terms of {k.get('plan')}, review them on the current version and save them."),
          "FIX_TERMS": (f"Ouvrir les modalités enregistrées et corriger {_list(k.get('items'), lang)}.", f"Open the saved terms and correct {_list(k.get('items'), lang)}."),
          "FIND_TERMS": (f"Trouver le document qui fixe {_list(k.get('items'), lang)}.", f"Find the document that sets {_list(k.get('items'), lang)}."),
          "COMPARE_VERSIONS": (f"Comparer les versions {k.get('pinned')} et {k.get('latest')} de {k.get('member')}.", f"Compare versions {k.get('pinned')} and {k.get('latest')} of {k.get('member')}."),
          "RERUN_COMPARISON": (f"Ouvrir la comparaison {k.get('comparison')} et la refaire sur les versions actuelles.", f"Open comparison {k.get('comparison')} and run it again on the current versions."),
          # R03-45 zb
          "CHECK_CASH_AND_SHARES": (f"Vérifier dans les documents la trésorerie et le nombre d’actions de {k.get('from')} et de {k.get('to')} (cause calculée" + NB + f": {k.get('cause')}).",
                                    f"Check the cash and share count of {k.get('from')} and {k.get('to')} in the documents (computed cause: {k.get('cause')})."),
          "OPEN_CHANGE_CARD": (f"Ouvrir la fiche de changement {k.get('card')} et comparer avec la version {k.get('version')} de la question.", f"Open change card {k.get('card')} and compare with version {k.get('version')} of the question."),
          "INSPECT_BOTH": (f"Ouvrir les deux éléments ({k.get('a')} et {k.get('b')}) et comparer leurs sources.", f"Open both items ({k.get('a')} and {k.get('b')}) and compare their sources.")}
    if kind == "FIND_DOCUMENT":
        return (f"{k.get('document')} — résolu quand" + NB + f": {k.get('resolves_when')}." if fr else f"{k.get('document')} — resolved when: {k.get('resolves_when')}.")
    return T_.get(kind, (kind, kind))[0 if fr else 1]


def _evidence(f, lang):
    ev = f.get("evidence") or {}; st = ev.get("state")
    if st == "CITED":
        return w("cited", lang) + (NB + ": " if lang == "fr" else ": ") + "; ".join(f'{item_label(c_["item"], lang)} — {c_["ref"]}' for c_ in ev.get("cited") or [])
    if st == "PARTLY_CITED":
        return w("partly", lang) + (NB + ": " if lang == "fr" else ": ") + "; ".join(f'{item_label(c_["item"], lang)} — {c_["ref"]}' for c_ in ev.get("cited") or []) + " · " + w("not_ev", lang) + " (" + _list([item_label(x["item"], lang) for x in ev.get("not_evidenced") or []], lang) + ")"
    col = NB + ": " if lang == "fr" else ": "
    return w("not_ev", lang) + (" (" + _list([f'{x["item"]}{col}{ORIGIN["fr" if lang == "fr" else "en"].get(x.get("origin"), x.get("origin"))}' for x in ev.get("not_evidenced") or []], lang) + ")" if ev.get("not_evidenced") else "")


ORIGIN = {"en": {"ASSUMPTION": "assumption", "UNKNOWN": "unknown origin", "OPEN_QUESTION": "open question", "SOURCE": "cited source", "CUSTOMER_INPUT": "customer input", "CASE_EVIDENCE": "case evidence", "NOT_STATED": "not stated", "SUPERSEDED": "superseded"},
          "fr": {"ASSUMPTION": "hypothèse", "UNKNOWN": "origine inconnue", "OPEN_QUESTION": "question ouverte", "SOURCE": "source citée", "CUSTOMER_INPUT": "donnée du client", "CASE_EVIDENCE": "preuve du cas", "NOT_STATED": "non indiqué", "SUPERSEDED": "remplacé"}}


def _src(f, lang):
    s_ = f.get("source") or {}
    return f'{W["fr" if lang == "fr" else "en"]["kinds"].get(s_.get("kind"), s_.get("kind"))} {s_.get("name") or s_.get("id") or s_.get("fixture") or ""}' + (f' v{s_["rev"]}' if s_.get("rev") else "")


def proof_href(f, lang):
    p = f.get("proof") or {}
    return K.href(p["route"], lang, {k: str(v) for k, v in (p.get("params") or {}).items() if v not in (None, "")}) if p.get("route") else None


def _stamp(scan, lang):
    b = scan.get("build") or {}
    bl = f'yuclaw {b.get("version")}' + (f' (RECORD {str(b.get("record_sha256"))[:12]}…)' if b.get("record_sha256") else "") if b.get("version") else ("une copie de travail du code source (pas un paquet installé)" if lang == "fr" else "a source checkout (not an installed package)")
    return w("stamp", lang).format(at=scan["computed_at"], build=bl)


def _counts(scan, lang):
    c = scan["counts"]
    return w("count", lang).format(h=c["HIGH"], m=c["MEDIUM"], i=c["INFO"])


def _item_html(f, lang, *, full=False, hid=None):
    """R03-44 yb: every row states its kind (observed / potential / hypothetical / incomplete) and the seven parts the order lists; the
    first-screen row shows what happened, the trigger and the next step, with the other parts one click away (native <details>)."""
    d = describe(f, lang); ph = proof_href(f, lang); sev = f["severity"]; P_ = PARTS["fr" if lang == "fr" else "en"]; cls = f.get("class") or "OBSERVED"
    head = (f'<span class="tag" data-sev="{e(sev)}">{e(SEV["fr" if lang == "fr" else "en"][sev])}</span> <span class="tag" data-class="{e(cls)}">{e(d["class"])}</span> '
            f'<b>{e(d["title"])}</b> <span class="mut">— {e(_src(f, lang))}</span>')
    nxt = e(w("next", lang)) + (NB + ": " if lang == "fr" else ": ") + e(d["next"]) + (f' <a href="{e(ph)}">{e(w("proof", lang))}</a>' if ph else "") + _extra_links(f, lang)
    rows = [(P_["what"], e(d["basis"])), (P_["facts"], e(facts_text(f, lang))), (P_["why"], e(d["why"])), (P_["trigger"], e(d["trigger"])), (P_["source"], e(d["source"])), (P_["assumptions"], e(d["assumptions"])),
            (P_["unknown"], e(d["unknown"])), (P_["next"], nxt)]
    if not full:
        more = "".join(f"<dt>{e(k)}</dt><dd>{v}</dd>" for k, v in rows[1:7])
        return (f'<li data-risk="{e(f["code"])}" data-sev="{e(sev)}" data-class="{e(cls)}">{head}<br>{e(d["basis"])}<br><span class="mut">{e(P_["trigger"])}{NB + ":" if lang == "fr" else ":"}</span> {e(d["trigger"])}'
                f'<details><summary>{e(P_["more"])}</summary><dl>{more}</dl></details><span class="mut">{e(P_["next"])}{NB + ":" if lang == "fr" else ":"}</span> {nxt}</li>')
    rows += [(P_["clears"], e(d["clears"])), (P_["rule"], e(f["severity_rule"]) if lang == "en" else e(_rule_fr(f["code"])))]
    dl = "".join(f"<dt>{e(k)}</dt><dd>{v}</dd>" for k, v in rows)
    return (f'<article data-risk="{e(f["code"])}" data-sev="{e(sev)}" data-class="{e(cls)}" id="{e(hid or "r" + str(f.get("n")))}" aria-labelledby="{e((hid or "r" + str(f.get("n"))) + "h")}"><h3 id="{e((hid or "r" + str(f.get("n"))) + "h")}">{f.get("n")}. {head}</h3><dl>{dl}</dl></article>')


# ---------------------------------------------------------------- R03-45 zb (order §09): the fields of a finding, and the second link of a two-item finding
FACT_W = {"en": {"company": "Company", "project": "Project", "scenario": "Scenario", "amount": "Amount", "currency": "Currency", "date": "Date", "obligation": "Payment or obligation",
                 "NOT_STATED": "not stated", "NOT_APPLICABLE": "not applicable",
                 "measures": {"unpaid": "unpaid", "unpaid_at_most": "unpaid at most", "unpaid_computed": "computed, not confirmed", "shortfall": "shortfall", "period_value": "period-end value", "held_not_payable": "restricted cash held",
                              "short": "short", "without_unpaid": "short without the item", "gap": "gap", "gross": "draw", "cash_amount": "cash amount", "principal": "principal", "amount": "amount", "unpaid_dated": "short under the dated items", "per_share": "per share", "two_values": "the two saved values"},
                 "scenarios": {"STATED_TERMS": "counterfactual under the debt terms you stated", "ALL_TESTED": "every tested scenario", "STATED_INPUT_RULE": "stated-input rule (no scenario)", "RERUN_WITHOUT_ONE_ITEM": "rerun without one stated item", "OPEN_QUESTION_CANDIDATES": "each stated answer of the open question",
                               "TWO_SAVED_ITEMS": "two saved items compared", "WORST_TESTED_ORDER": "worst tested same-day order", "SAVED_INPUTS": "the saved inputs", "BASE_CASE": "the question’s base case", "DRAFT_ALTERNATIVE": "draft financing alternative",
                               "DEPENDS_ON_SAME_DAY_ORDER": "some tested orders only", "DEPENDS_ON_ALLOCATION": "some tested allocations only", "DEPENDS_ON_UNDATED_ITEM": "depends on an undated item",
                               "DEPENDS_ON_TRANSFER_SOURCE": "depends on an undeclared transfer source", "DEPENDS_ON_INPUT_UNKNOWN": "depends on an unknown input"}},
          "fr": {"company": "Société", "project": "Projet", "scenario": "Scénario", "amount": "Montant", "currency": "Devise", "date": "Date", "obligation": "Paiement ou obligation",
                 "NOT_STATED": "non indiqué", "NOT_APPLICABLE": "sans objet",
                 "measures": {"unpaid": "impayé", "unpaid_at_most": "impayé au plus", "unpaid_computed": "calculé, non confirmé", "shortfall": "manque", "period_value": "valeur en fin de période", "held_not_payable": "trésorerie affectée détenue",
                              "short": "manque", "without_unpaid": "manque sans l’élément", "gap": "écart", "gross": "tirage", "cash_amount": "montant en espèces", "principal": "principal", "amount": "montant", "unpaid_dated": "manque selon les éléments datés", "per_share": "par action", "two_values": "les deux valeurs enregistrées"},
                 "scenarios": {"STATED_TERMS": "contrefactuel selon les modalités de dette indiquées", "ALL_TESTED": "chaque scénario testé", "STATED_INPUT_RULE": "règle sur données indiquées (sans scénario)", "RERUN_WITHOUT_ONE_ITEM": "calcul refait sans un élément indiqué", "OPEN_QUESTION_CANDIDATES": "chaque réponse indiquée de la question ouverte",
                               "TWO_SAVED_ITEMS": "deux éléments enregistrés comparés", "WORST_TESTED_ORDER": "pire ordre du même jour testé", "SAVED_INPUTS": "les données enregistrées", "BASE_CASE": "le cas de base de la question", "DRAFT_ALTERNATIVE": "option de financement en projet",
                               "DEPENDS_ON_SAME_DAY_ORDER": "certains ordres testés seulement", "DEPENDS_ON_ALLOCATION": "certaines affectations testées seulement", "DEPENDS_ON_UNDATED_ITEM": "dépend d’un élément sans date",
                               "DEPENDS_ON_TRANSFER_SOURCE": "dépend d’une source de transfert non déclarée", "DEPENDS_ON_INPUT_UNKNOWN": "dépend d’une donnée inconnue"}}}


def facts_text(f, lang) -> str:
    """Company · project · scenario · amount (what it measures) · currency · date · payment: each stated, 'not stated' or 'not applicable'."""
    fr = lang == "fr"; L = FACT_W["fr" if fr else "en"]; col = NB + ": " if fr else ": "; fa = f.get("facts") or {}; out = []
    for k in ("company", "project", "scenario", "amount", "currency", "date", "obligation"):
        x = fa.get(k) or {"state": "NOT_STATED"}
        if x.get("state") != "STATED":
            v = L[x.get("state") or "NOT_STATED"]
        elif k == "scenario":
            v = L["scenarios"].get(x["value"], x["value"])
        elif k == "amount":
            un = ((fa.get("unit") or {}).get("value") or "")
            v = (" ≠ ".join(num(y, lang) for y in x["value"]) if isinstance(x["value"], list) else num(x["value"], lang)) + (f" {_psu({'per_share_unit': un}, lang)}" if un else "")
        else:
            v = str(x["value"])
        lab = L[k] + (f' ({L["measures"].get(x.get("measures"), x.get("measures"))})' if k == "amount" and x.get("measures") else "")
        out.append(f"{lab}{col}{v}")
    return " · ".join(out)


def _extra_links(f, lang) -> str:
    """A finding about two saved items links to both; an evidence change links to the research briefs of both versions."""
    b = f["basis"]; out = ""
    if f["code"] == "CONFLICTING_SAVED_ASSUMPTIONS":
        for side in ("a", "b"):
            x = b.get(side) or {}; pr = x.get("proof") or {}
            if pr.get("route"):
                out += f' <a href="{e(K.href(pr["route"], lang, {k: str(v) for k, v in (pr.get("params") or {}).items() if v not in (None, "")}))}" data-conflict-side="{side}">{e(_src({"source": x}, lang))}</a>'
    if f["code"] == "MATERIAL_EVIDENCE_CHANGE":
        for br in b.get("briefs") or []:
            out += f' <a href="{e(K.href(br["route"], lang, {k: str(v) for k, v in (br.get("params") or {}).items() if v not in (None, "")}))}" data-brief-version="{e(str(br.get("version")))}">{e(("Note de recherche v" if lang == "fr" else "Research brief v") + str(br.get("version")))}</a>'
    return out


RULE_FR = {"RUNWAY_BELOW_HORIZON": "ÉLEVÉE" + NB + ": le premier paiement non couvert est un manquement dans chaque scénario testé et tombe au plus tard à la fin de l’horizon",
           "FIRST_UNMET_PAYMENT": "ÉLEVÉE quand le moteur le classe FAILED_OBLIGATION (ou qu’une période a une valeur inférieure à zéro)" + NB + "; MOYENNE quand il dépend de l’ordre des opérations du même jour ou de la trésorerie admissible utilisée en premier (ALLOCATION_DEPENDENT" + NB + ": la dépendance est indiquée, aucun montant impayé n’est affirmé)",
           "FLOOR_BREACH": "ÉLEVÉE" + NB + ": la valeur d’une période est positive ou nulle mais inférieure au plancher indiqué (seuil supérieur à zéro)",
           "RESTRICTED_CASH_COUNTED_AS_USABLE": "MOYENNE" + NB + ": de la trésorerie était détenue quand un paiement a manqué mais ne peut pas le payer, ou un paiement n’est couvert que par une libération dont la base est hypothétique ou inconnue, ou un transfert a déplacé moins que prévu",
           "MATURITY_WALL": "MOYENNE" + NB + ": les obligations listées datées au plus tard à la fin de l’horizon dépassent la trésorerie non affectée à l’ouverture plus les disponibilités non tirées des facilités ouvertes à cette date",
           "UNDRAWN_FACILITY_CONDITIONAL": "MOYENNE" + NB + ": un tirage est exclu du calcul (clôture prévue non choisie, facilité expirée ou disponibilité non confirmée), compté seulement à une date supposée, ou les conditions indiquées d’une option de financement en projet ne sont pas toutes remplies",
           "PUT_OR_ACCELERATION_DATE": "ÉLEVÉE quand le remboursement, l’option de vente ou l’échéance n’est pas payé à l’échéance (ou qu’une question avec une option de vente distincte n’est pas respectée)" + NB + "; À VÉRIFIER quand il est payé, ou quand c’est une date d’une option de financement en projet qu’aucun calcul de calendrier n’inclut",
           "DILUTION_OVERHANG": "MOYENNE quand une conversion ou une émission est bloquée (nombre d’actions NON DÉTERMINÉ) ou dépasse les actions autorisées indiquées" + NB + "; À VÉRIFIER quand des actions sont émises selon des modalités indiquées",
           "FINANCING_DEPENDENCE": "MOYENNE" + NB + ": chaque paiement listé est payé, mais retirer UN tirage ou UNE émission d’actions laisse un paiement listé impayé" + NB + "; ou un paiement manque déjà et retirer UN tirage ou UNE émission d’actions laisse aussi un autre paiement listé impayé",
           "FX_QUOTATION_CONFLICT": "MOYENNE" + NB + ": un élément dans une autre devise n’est pas converti, le sens de cotation d’un taux de calendrier n’est pas déclaré par son format, ou un compte de calendrier dans une autre devise est compté sans conversion",
           "UNDATED_INPUT_DECIDES": "MOYENNE" + NB + ": un paiement manque selon les éléments datés alors qu’un élément sans date est exclu (le moteur le classe UNKNOWN_INPUT)",
           "STALE_OR_UNSOURCED_INPUT": "MOYENNE quand un contexte de source cité est périmé, contradictoire, modifié ou absent et que la conclusion le nomme, quand un projet épingle une version d’un calendrier ou d’une question qu’une version enregistrée plus tard remplace, ou quand une comparaison de financement enregistrée est périmée" + NB + "; À VÉRIFIER pour une donnée d’origine inconnue",
           "SINGLE_ASSUMPTION_CONTROLS": "MOYENNE" + NB + ": une question ouverte change le statut de la condition (respectée / non respectée) entre ses réponses possibles indiquées",
           "CASH_PER_SHARE_BELOW_THRESHOLD": "ÉLEVÉE" + NB + ": la trésorerie par action d’une question par action, à la fin de sa période et sur le nombre d’actions de cette fin de période (actions nouvelles comprises), est inférieure au seuil indiqué",
           "RESULT_NOT_DETERMINED": "MOYENNE" + NB + ": un plan, une question ou une option de financement enregistré ne peut pas être calculé ou tranché à partir de ce qui est enregistré (le moteur nomme ce qui manque ou n’est pas valide)" + NB + "; les autres vérifications de cet élément peuvent ne pas avoir été faites",
           # R03-45 zb
           "CASH_PER_SHARE_DETERIORATION": "MOYENNE" + NB + ": dans une question par action enregistrée, la trésorerie par action à une fin de période est inférieure à celle de la fin de période précédente du même cas et du même scénario (observations compatibles seulement" + NB + ": même émetteur, devise, unités, définitions de trésorerie et d’actions, hypothèses de dilution, version du cas et date d’arrêté)",
           "MATERIAL_EVIDENCE_CHANGE": "MOYENNE quand une révision de dépôt ou de document intégrée a changé les données d’une question enregistrée que ce projet lit encore dans sa version antérieure, ou a changé la réponse de la question (respectée / non respectée)" + NB + "; À VÉRIFIER quand elle a changé des données ou une marge mais pas la réponse, et que la version révisée est celle qui est lue",
           "CONFLICTING_SAVED_ASSUMPTIONS": "MOYENNE quand deux éléments enregistrés liés indiquent des valeurs différentes pour le même élément identifié et que rien n’enregistre l’un comme une variante de l’autre (contradiction non voulue)" + NB + "; À VÉRIFIER quand une dérivation enregistrée ou deux valeurs indiquées comme hypothèses en font une variante voulue, ou que l’intention n’est pas enregistrée"}


def _rule_fr(code):
    return RULE_FR[code]


def _classes(scan, lang):
    c = scan.get("classes") or {}; L = CLASS_W["fr" if lang == "fr" else "en"]
    return " · ".join(f'{L[k][0]}{NB + ":" if lang == "fr" else ":"} {c.get(k, 0)}' for k in RS.CLASSES)


def _none(scan, lang):
    if scan.get("not_scanned"):
        return ("Analyse incomplète. Certaines données n’ont pas pu être lues." if lang == "fr"
                else "Incomplete scan. Some records could not be read.")
    n_read = len(scan.get("scanned") or [])
    return w("none", lang).format(n=n_read) if n_read else w("nothing", lang)


def panel_html(scan: dict, lang: str, *, all_href: str | None = None, limit: int = 6, heading: str | None = None) -> str:
    """The first-screen panel: counts by severity and by kind, the most severe findings first (each with its seven parts), the checks run
    and not run, and the proof links."""
    fs = scan["findings"]
    hdr = (f'<section aria-labelledby="risks-h" data-risk-scan="{e(RS.SCHEMA)}" data-risk-counts="{scan["counts"]["HIGH"]}:{scan["counts"]["MEDIUM"]}:{scan["counts"]["INFO"]}" '
           f'data-risk-classes="{":".join(str((scan.get("classes") or {}).get(k, 0)) for k in RS.CLASSES)}"><h2 id="risks-h">{e(heading or w("h", lang))}</h2><p class="mut">{e(w("lead", lang))} {e(_stamp(scan, lang))}</p>')
    if not fs:
        body = f'<p data-risk-none="1">{e(_none(scan, lang))}</p>'
    else:
        body = (f'<p><b>{e(_counts(scan, lang))}</b><br><span class="mut">{e(_classes(scan, lang))}</span></p><ul class="c">' + "".join(_item_html(f, lang) for f in fs[:limit]) + "</ul>"
                + (f'<p class="mut">{e(w("shown", lang).format(n=min(limit, len(fs)), t=len(fs)))}</p>' if len(fs) > limit else ""))
    body += checks_html(scan, lang, open_=not fs)
    if all_href:
        body += f'<p><a href="{e(all_href)}"><b>{e(w("all", lang))} →</b></a></p>'
    return hdr + body + "</section>"


def project_panel(desk, lang, rec) -> str:
    try:
        scan = RS.scan_project(desk, rec)
    except Exception as exc:                                                       # noqa: BLE001 -- the first screen never fails because of a derived panel
        return f'<section aria-labelledby="risks-h" data-risk-scan="unavailable"><h2 id="risks-h">{e(w("h", lang))}</h2><p class="mut">{e(("Les risques n’ont pas pu être calculés" if lang == "fr" else "Risks could not be computed") + (NB + ": " if lang == "fr" else ": ") + type(exc).__name__)}</p></section>'
    return panel_html(scan, lang, all_href=K.href("/project/risks", lang, {"pid": rec["id"]}))


def catalog_html(result, lang):
    if not result:
        return ""
    fr = lang == "fr"
    heading = "Vérification des données du catalogue" if fr else "Catalog evidence check"
    msg = {"UNAVAILABLE": ("Catalog unavailable. Review the source file.", "Catalogue indisponible. Vérifiez le fichier source."),
           "EMPTY": ("No observation is listed for this company.", "Aucune observation inscrite pour cette société."),
           "CHECKED": ("Metadata checked for {n} observations. Values and quotations still need review. No amount enters a calculation.",
                       "Métadonnées vérifiées pour {n} observations. Les montants et les citations restent à vérifier. Aucun montant ne sert au calcul.")}
    labels = {"SOURCE": ("missing source address", "adresse source manquante"), "QUOTE": ("missing quotation","citation manquante"),
              "MEASURE": ("missing measure","mesure manquante"), "UNIT": ("missing unit","unité manquante"),
              "PERIOD": ("period unspecified","période non précisée"), "VALUE": ("check amount format","vérifier le format du montant"),
              "CURRENCY": ("currency differs from reporting currency","devise différente de la devise de présentation"),
              "CONVERSION": ("check conversion basis","vérifier la base de conversion")}
    text = msg[result["status"]][fr].format(n=result["count"])
    if result["count"] == 1:
        text = text.replace("1 observations", "1 observation")
    items = []
    for row in result["issues"]:
        desc = ", ".join(labels[k][fr] for k in row["checks"])
        items.append(f'<li>Observation {row["observation"]} — {e(desc)}</li>')
    detail = '<ul>' + ''.join(items) + '</ul>' if items else ''
    return f'<section data-catalog-check="{result["status"]}"><h3>{heading}</h3><p>{e(text)}</p>{detail}</section>'


def company_panel(desk, lang, tkr) -> str:
    try:
        scan = RS.scan_company(desk, tkr)
    except Exception:                                                              # noqa: BLE001
        return '<p role="alert">' + ("Analyse indisponible. Vérifiez les données enregistrées." if lang == "fr" else "Risk scan unavailable. Review the saved data.") + "</p>"
    catalog = catalog_html(scan.get("catalog_checks"), lang)
    if not scan["findings"] and not scan.get("projects") and not scan.get("scanned") and not scan.get("not_scanned"):
        return catalog
    out = panel_html(scan, lang, heading=w("co_h", lang))
    if scan.get("projects"):
        items = "".join(f'<li data-risk-project="{e(p["id"])}"><a href="{e(K.href("/project/risks", lang, {"pid": p["id"]}))}">{e(p.get("name") or p["id"])}</a> — {e(w("count", lang).format(h=p["counts"]["HIGH"], m=p["counts"]["MEDIUM"], i=p["counts"]["INFO"]))}'
                        + (f' · {e(w("co_read", lang).format(n=p.get("scanned", 0)))}' if p.get("scanned") is not None else "") + "</li>" for p in scan["projects"])
        out = out[:-len("</section>")] + f'<h3>{e(w("projects", lang))}</h3><ul class="c">{items}</ul></section>'
    return out + catalog


def report_section(desk, lang, rec) -> str:
    """For the project report / print: a clearly labelled computed section, never stored into a record."""
    scan = RS.scan_project(desk, rec)
    body = "".join(_item_html(f, lang, full=True, hid=f"rr{f['n']}") for f in scan["findings"]) or f'<p>{e(_none(scan, lang))}</p>'
    return (f'<section aria-labelledby="rr-h" data-risk-scan-section="computed"><h2 id="rr-h">{e(w("h", lang))}</h2><p class="banner">{e(w("computed", lang))}. {e(_stamp(scan, lang))}</p><p class="mut">{e(w("lead", lang))}</p>'
            f'{body}{checks_html(scan, lang, open_=True)}</section>')


def v_risks(desk, lang, q, csrf, flash=None):
    from v9.delta import project_view as V
    rec = V._pid(desk, q); pid = rec["id"]; sev = V.q1(q, "sev"); sev = sev if sev in RS.SEVERITIES else ""
    scan = RS.scan_project(desk, rec)
    fs = [f for f in scan["findings"] if not sev or f["severity"] == sev]
    opts = "".join(f'<option value="{s_}"{" selected" if s_ == sev else ""}>{e(SEV["fr" if lang == "fr" else "en"][s_])}</option>' for s_ in RS.SEVERITIES)
    form = (f'<form method="get" action="/project/risks" class="noprint"><input type="hidden" name="lang" value="{e(lang)}"><input type="hidden" name="pid" value="{e(pid)}">'
            f'<label>{e(w("filter", lang))} <select name="sev"><option value="">{e(w("all_sev", lang))}</option>{opts}</select></label> <button>{e(w("apply", lang))}</button></form>')
    head = (f'<p>{e(w("lead", lang))}</p><p class="mut">{e(_stamp(scan, lang))}</p><p><b>{e(_counts(scan, lang))}</b> · <a href="{e(K.href("/project/risks.json", lang, {"pid": pid}))}">{e(w("json", lang))}</a><br>'
            f'<span class="mut">{e(_classes(scan, lang))}</span></p>{form}')
    if fs:                                                                          # R03-44 yb: the four kinds of finding, visibly apart
        L = CLASS_W["fr" if lang == "fr" else "en"]; body = ""
        for c_ in RS.CLASSES:
            sub = [f for f in fs if f.get("class") == c_]
            body += (f'<section data-risk-class="{c_}" aria-labelledby="rc-{c_}"><h2 id="rc-{c_}">{e(L[c_][0])} ({len(sub)})</h2><p class="mut">{e(L[c_][1])}</p>'
                     + ("".join(_item_html(f, lang, full=True) for f in sub) or f'<p class="mut">{e(w("none_class", lang))}</p>') + "</section>")
    else:
        body = f'<p data-risk-none="1">{e(w("none_sev", lang) if sev else _none(scan, lang))}</p>'
    body += checks_html(scan, lang, open_=True)
    return V.shell(lang, f'{w("page", lang)} — {rec["name"]}', head + f'<section aria-label="{e(w("h", lang))}">{body}</section>' + f'<p>{V.a("/project", lang, w("back", lang), pid=pid)}</p>', q, flash=flash)


def risks_json(desk, q):
    from v9.delta import project_view as V
    rec = V._pid(desk, q); scan = RS.scan_project(desk, rec)
    for f in scan["findings"]:
        f["text"] = {lg: describe(f, lg) for lg in ("en", "fr")}
    doc = {"label": "computed risk scan (read-only; not part of any saved record)", **scan}
    return (json.dumps(doc, indent=1, ensure_ascii=False, default=str) + "\n").encode("utf-8"), "application/json", f'{rec["id"]}_risks.json'


# ---------------------------------------------------------------- R03-44 yb: the seven parts of every risk row, its class, and the checks run / not run
CLASS_W = {"en": {"OBSERVED": ("Observed financial problem", "The computed result of the saved inputs shows it."),
                  "POTENTIAL": ("Potential risk", "It happens only if one stated condition turns out a certain way."),
                  "HYPOTHETICAL": ("Hypothetical stress result", "The same engine rerun with one stated item removed or one open question answered, or a draft financing alternative."),
                  "INCOMPLETE": ("Incomplete data", "The answer cannot be determined from what is saved.")},
           "fr": {"OBSERVED": ("Problème financier observé", "Le résultat calculé à partir des données enregistrées le montre."),
                  "POTENTIAL": ("Risque potentiel", "Il ne se produit que si une condition indiquée tourne d’une certaine façon."),
                  "HYPOTHETICAL": ("Résultat de simulation hypothétique", "Le même moteur relancé sans un élément indiqué ou avec une réponse à une question ouverte, ou une option de financement en projet."),
                  "INCOMPLETE": ("Données incomplètes", "La réponse ne peut pas être déterminée à partir de ce qui est enregistré.")}}
PARTS = {"en": {"facts": "Company, project, scenario, amount, currency, date, payment", "what": "What happened", "why": "Why it matters", "trigger": "Which value or date triggered it", "source": "Which source supports it", "assumptions": "Which assumptions were used",
                "unknown": "What remains unknown", "next": "What you can do next", "clears": "What would clear it", "rule": "Severity rule", "class": "Kind of finding", "more": "Why it matters, source, assumptions, unknowns"},
         "fr": {"facts": "Société, projet, scénario, montant, devise, date, paiement", "what": "Ce qui s’est produit", "why": "Pourquoi c’est important", "trigger": "Quelle valeur ou quelle date l’a déclenché", "source": "Quelle source l’appuie", "assumptions": "Quelles hypothèses ont été utilisées",
                "unknown": "Ce qui reste inconnu", "next": "Ce que vous pouvez faire ensuite", "clears": "Ce qui le lèverait", "rule": "Règle de gravité", "class": "Nature du constat", "more": "Pourquoi c’est important, source, hypothèses, inconnues"}}
WHY = {"en": {"RUNWAY_BELOW_HORIZON": "Cash that runs out before the end of the period studied means a payment is missed unless new cash arrives in time.",
              "FIRST_UNMET_PAYMENT": "A payment not covered when due is a missed obligation: it can trigger default terms or force new financing on worse terms.",
              "FLOOR_BREACH": "Cash below the floor you set leaves less margin than your question requires, even though payments are made.",
              "RESTRICTED_CASH_COUNTED_AS_USABLE": "Cash restricted to other uses cannot pay this payment; counting it as usable overstates the cash available.",
              "MATURITY_WALL": "When obligations inside the horizon exceed the cash and undrawn facilities available at the start, the gap must come from receipts or new financing.",
              "UNDRAWN_FACILITY_CONDITIONAL": "A draw that may not happen, or may happen later, is cash the answer may not have.",
              "PUT_OR_ACCELERATION_DATE": "A redemption, put or maturity is a dated cash need; if it is not covered, the instrument is not repaid when due.",
              "DILUTION_OVERHANG": "New shares reduce each existing holder’s share of the company; an undetermined count means any per-share answer is not known.",
              "FINANCING_DEPENDENCE": "If this one financing is late, smaller or does not happen, a listed payment is not covered.",
              "FX_QUOTATION_CONFLICT": "An amount in another currency, or a rate whose direction is not declared, can make the answer wrong by the size of the conversion.",
              "UNDATED_INPUT_DECIDES": "Without a date, the item may arrive before or after the payment: the answer is not determined.",
              "STALE_OR_UNSOURCED_INPUT": "A result that rests on an unsourced, stale or superseded input may no longer describe the company.",
              "SINGLE_ASSUMPTION_CONTROLS": "The answer to one open question decides whether the condition holds; until it is answered the conclusion is not settled.",
              "CASH_PER_SHARE_BELOW_THRESHOLD": "Cash per share falls when cash falls or when new shares are issued; below your threshold, the condition of your question does not hold.",
              "RESULT_NOT_DETERMINED": "Nothing about this item’s risks can be stated until the missing or invalid input is fixed; the absence of other findings for it means nothing.",
              "CASH_PER_SHARE_DETERIORATION": "Each existing share is backed by less cash: less cash, more shares, or both. The trend can matter before any threshold is crossed.",
              "MATERIAL_EVIDENCE_CHANGE": "A conclusion that rests on superseded evidence may no longer describe the company; the earlier research is kept as it was, so the change must be reviewed, not assumed.",
              "CONFLICTING_SAVED_ASSUMPTIONS": "Two answers built on different values for the same item cannot both describe the same fact; until one is chosen or explained, results that use either may disagree."},
       "fr": {"RUNWAY_BELOW_HORIZON": "Si la trésorerie s’épuise avant la fin de la période étudiée, un paiement est manqué à moins qu’une nouvelle trésorerie n’arrive à temps.",
              "FIRST_UNMET_PAYMENT": "Un paiement non couvert à l’échéance est une obligation manquée" + NB + ": il peut déclencher des clauses de défaut ou imposer un nouveau financement à de moins bonnes conditions.",
              "FLOOR_BREACH": "Une trésorerie sous le plancher fixé laisse moins de marge que votre question n’en exige, même si les paiements sont faits.",
              "RESTRICTED_CASH_COUNTED_AS_USABLE": "Une trésorerie réservée à d’autres usages ne peut pas payer ce paiement" + NB + "; la compter comme utilisable surestime la trésorerie disponible.",
              "MATURITY_WALL": "Quand les obligations de l’horizon dépassent la trésorerie et les facilités non tirées disponibles au départ, l’écart doit venir d’encaissements ou d’un nouveau financement.",
              "UNDRAWN_FACILITY_CONDITIONAL": "Un tirage qui pourrait ne pas avoir lieu, ou avoir lieu plus tard, est une trésorerie que la réponse pourrait ne pas avoir.",
              "PUT_OR_ACCELERATION_DATE": "Un remboursement, une option de vente ou une échéance est un besoin de trésorerie daté" + NB + "; s’il n’est pas couvert, l’instrument n’est pas remboursé à l’échéance.",
              "DILUTION_OVERHANG": "Des actions nouvelles réduisent la part de chaque détenteur actuel" + NB + "; un nombre non déterminé signifie que toute réponse par action est inconnue.",
              "FINANCING_DEPENDENCE": "Si ce seul financement est en retard, plus petit ou n’a pas lieu, un paiement listé n’est pas couvert.",
              "FX_QUOTATION_CONFLICT": "Un montant dans une autre devise, ou un taux dont le sens n’est pas déclaré, peut fausser la réponse de la taille de la conversion.",
              "UNDATED_INPUT_DECIDES": "Sans date, l’élément peut arriver avant ou après le paiement" + NB + ": la réponse n’est pas déterminée.",
              "STALE_OR_UNSOURCED_INPUT": "Un résultat qui repose sur une donnée sans source, périmée ou remplacée peut ne plus décrire la société.",
              "SINGLE_ASSUMPTION_CONTROLS": "La réponse à une seule question ouverte décide si la condition est respectée" + NB + "; tant qu’elle n’est pas tranchée, la conclusion ne l’est pas non plus.",
              "CASH_PER_SHARE_BELOW_THRESHOLD": "La trésorerie par action baisse quand la trésorerie baisse ou quand des actions nouvelles sont émises" + NB + "; sous votre seuil, la condition de votre question n’est pas respectée.",
              "RESULT_NOT_DETERMINED": "Rien ne peut être dit des risques de cet élément tant que la donnée manquante ou non valide n’est pas corrigée" + NB + "; l’absence d’autres constats pour lui ne signifie rien.",
              "CASH_PER_SHARE_DETERIORATION": "Chaque action existante est adossée à moins de trésorerie" + NB + ": moins de trésorerie, plus d’actions, ou les deux. La tendance peut compter avant même qu’un seuil soit franchi.",
              "MATERIAL_EVIDENCE_CHANGE": "Une conclusion qui repose sur des preuves remplacées peut ne plus décrire la société" + NB + "; la recherche antérieure est conservée telle quelle, la révision doit donc être examinée, pas supposée.",
              "CONFLICTING_SAVED_ASSUMPTIONS": "Deux réponses fondées sur des valeurs différentes pour le même élément ne peuvent pas décrire le même fait" + NB + "; tant que l’une n’est pas choisie ou expliquée, les résultats qui utilisent l’une ou l’autre peuvent diverger."}}
UNKNOWN_W = {"en": {"PAY": "Whether cash, receipts or financing not saved in this item would cover it.", "MATURITY_WALL": "Receipts during the horizon are not counted by this rule; the dated engine’s own answer is stated with it.",
                    "UNDRAWN_FACILITY_CONDITIONAL": "Whether and when the draw is made.", "PUT_OR_ACCELERATION_DATE": "Whether it is exercised or paid early, and the exact settlement terms.",
                    "DILUTION_UNDETERMINED": "The final share count.", "DILUTION_DETERMINED": "Whether the issue or conversion takes place on these terms.", "FINANCING_DEPENDENCE": "Whether this financing is committed on the stated terms and date.",
                    "FX_QUOTATION_CONFLICT": "The rate and its quotation direction.", "UNDATED_INPUT_DECIDES": "The date of the undated item.", "STALE_OR_UNSOURCED_INPUT": "Whether the sourced or newer value changes the answer.",
                    "SINGLE_ASSUMPTION_CONTROLS": "The answer to the open question.", "RESULT_NOT_DETERMINED": "Every risk this item may hold: its other checks say nothing yet.",
                    "ALT": "Whether this alternative is chosen; its effect on payments is computed only in a saved comparison with a calendar.", "items": "Inputs of unknown origin or still open",
                    "CASH_PER_SHARE_DETERIORATION": "Cash and shares between period ends; whether later periods continue the trend.", "MATERIAL_EVIDENCE_CHANGE": "Whether the revised value is final, and whether the earlier conclusion should be replaced (your decision).",
                    "CONFLICTING_SAVED_ASSUMPTIONS": "Which value is right, or whether both are meant as alternatives: only you can say; nothing was chosen."},
             "fr": {"PAY": "Si de la trésorerie, des encaissements ou un financement non enregistrés dans cet élément le couvriraient.", "MATURITY_WALL": "Les encaissements de l’horizon ne sont pas comptés par cette règle" + NB + "; la réponse du calcul daté est indiquée avec elle.",
                    "UNDRAWN_FACILITY_CONDITIONAL": "Si le tirage a lieu, et quand.", "PUT_OR_ACCELERATION_DATE": "S’il est exercé ou payé plus tôt, et les modalités exactes de règlement.",
                    "DILUTION_UNDETERMINED": "Le nombre final d’actions.", "DILUTION_DETERMINED": "Si l’émission ou la conversion a lieu à ces conditions.", "FINANCING_DEPENDENCE": "Si ce financement est engagé aux conditions et à la date indiquées.",
                    "FX_QUOTATION_CONFLICT": "Le taux et son sens de cotation.", "UNDATED_INPUT_DECIDES": "La date de l’élément sans date.", "STALE_OR_UNSOURCED_INPUT": "Si la valeur sourcée ou plus récente change la réponse.",
                    "SINGLE_ASSUMPTION_CONTROLS": "La réponse à la question ouverte.", "RESULT_NOT_DETERMINED": "Tous les risques que cet élément peut contenir" + NB + ": ses autres vérifications ne disent encore rien.",
                    "ALT": "Si cette option est retenue" + NB + "; son effet sur les paiements n’est calculé que dans une comparaison enregistrée avec un calendrier.", "items": "Données d’origine inconnue ou encore ouvertes",
                    "CASH_PER_SHARE_DETERIORATION": "La trésorerie et les actions entre les fins de période" + NB + "; si les périodes suivantes prolongent la tendance.", "MATERIAL_EVIDENCE_CHANGE": "Si la valeur révisée est définitive, et si la conclusion antérieure doit être remplacée (votre décision).",
                    "CONFLICTING_SAVED_ASSUMPTIONS": "Quelle valeur est la bonne, ou si les deux sont voulues comme variantes" + NB + ": vous seul pouvez le dire" + NB + "; rien n’a été choisi."}}
ASSUME_W = {"en": {"FUNDING_PLAN": "The plan’s stated dates, amounts and permitted uses; every same-day order and cash allocation the engine tests.", "SCHEDULE": "The calendar’s stated dates, amounts and accounts; the worst tested same-day order.",
                   "THESIS": "The question’s base case values.", "FINANCING": "The alternative’s draft terms (a treatment under study, not a fact or a forecast).", "FIN_COMPARISON": "The versions the comparison pinned.",
                   "MATURITY_WALL": "The stated-input rule: opening unrestricted cash plus undrawn facility availability, receipts not counted.", "REMOVED": "Only {item} removed; everything else unchanged.",
                   "OPEN_Q": "Each stated candidate answer of the open question, one at a time.", "stated": "Inputs stated as assumptions",
                   "SAVED_DEBT_TERMS": "The financing terms saved with this plan version (their basis is stated); the plan's own dates and amounts."},
            "fr": {"FUNDING_PLAN": "Les dates, montants et usages permis indiqués dans le plan" + NB + "; chaque ordre du même jour et chaque affectation de trésorerie testés par le moteur.", "SCHEDULE": "Les dates, montants et comptes indiqués dans le calendrier" + NB + "; le pire ordre du même jour testé.",
                   "THESIS": "Les valeurs du cas de base de la question.", "FINANCING": "Les modalités en projet de l’option (un traitement à l’étude, pas un fait ni une prévision).", "FIN_COMPARISON": "Les versions épinglées par la comparaison.",
                   "MATURITY_WALL": "La règle sur données indiquées" + NB + ": trésorerie non affectée à l’ouverture plus disponibilités non tirées, encaissements non comptés.", "REMOVED": "Seul {item} est retiré" + NB + "; tout le reste est inchangé.",
                   "OPEN_Q": "Chaque réponse possible indiquée de la question ouverte, une à la fois.", "stated": "Données indiquées comme hypothèses",
                   "SAVED_DEBT_TERMS": "Les modalités de financement enregistrées avec cette version du plan (leur base est indiquée)" + NB + "; les dates et montants du plan lui-même."}}
TRIG = {"RUNWAY_BELOW_HORIZON": ("payment", "date", "unpaid", "horizon_end"), "FIRST_UNMET_PAYMENT": ("payment", "date", "due", "unpaid", "unpaid_at_most", "period", "value", "threshold", "shortfall"),
        "FLOOR_BREACH": ("period", "value", "threshold"), "CASH_PER_SHARE_BELOW_THRESHOLD": ("period", "value", "threshold", "shares", "shares_baseline"),
        "RESTRICTED_CASH_COUNTED_AS_USABLE": ("payment", "item", "date", "held_not_payable", "unpaid", "stated", "moved", "short", "without_payment", "without_date", "without_unpaid"),
        "MATURITY_WALL": ("horizon_end", "due_in_horizon", "usable_plus_undrawn", "gap"), "UNDRAWN_FACILITY_CONDITIONAL": ("item", "date", "gross"),
        "PUT_OR_ACCELERATION_DATE": ("item", "date", "period", "cash_amount"), "DILUTION_OVERHANG": ("action", "alternative", "date", "exact_single_shares", "new_shares", "ownership_given_up", "prices", "blocked", "instruments", "price"),
        "FINANCING_DEPENDENCE": ("item", "date", "amount", "without_payment", "without_date", "without_unpaid"), "FX_QUOTATION_CONFLICT": ("plan_currency",),
        "UNDATED_INPUT_DECIDES": ("items", "payment", "date", "unpaid_dated"), "STALE_OR_UNSOURCED_INPUT": ("items", "member", "pinned", "latest", "comparison"),
        "SINGLE_ASSUMPTION_CONTROLS": ("unknown",), "RESULT_NOT_DETERMINED": ("state", "periods"),
        "CASH_PER_SHARE_DETERIORATION": ("from_period", "value_from", "period", "value", "change", "cause"), "MATERIAL_EVIDENCE_CHANGE": ("card", "kind", "date", "read_version", "new_version", "conclusion"),
        "CONFLICTING_SAVED_ASSUMPTIONS": ("what", "item", "field", "intent")}
LBL = {"en": {"payment": "payment", "date": "date", "due": "due", "unpaid": "unpaid", "unpaid_at_most": "unpaid at most (one allocation)", "period": "period", "value": "value", "threshold": "threshold", "shortfall": "shortfall",
              "horizon_end": "horizon end", "cash": "cash", "shares": "shares at period end", "shares_baseline": "shares in the case baseline", "item": "item", "held_not_payable": "restricted cash held",
              "stated": "stated", "moved": "moved", "short": "short", "without_payment": "unpaid without it", "without_date": "on", "without_unpaid": "short by", "due_in_horizon": "due in the horizon",
              "usable_plus_undrawn": "usable cash + undrawn", "gap": "gap", "gross": "amount", "cash_amount": "cash amount", "action": "action", "alternative": "alternative", "exact_single_shares": "exact shares",
              "new_shares": "new shares", "ownership_given_up": "ownership given up (exact)", "amount": "amount", "plan_currency": "plan currency", "items": "items", "unpaid_dated": "short under the dated items",
              "member": "member", "pinned": "pinned version", "latest": "latest version", "comparison": "comparison", "unknown": "open question", "state": "engine state", "periods": "periods",
              "from_period": "from period", "value_from": "value then", "change": "change", "cause": "cause", "card": "change card", "kind": "kind", "read_version": "version read", "new_version": "revised version",
              "conclusion": "conclusion", "what": "what", "field": "field", "intent": "intent", "prices": "listed prices", "blocked": "not determined for", "instruments": "no maximum for", "price": "listed price"},
       "fr": {"payment": "paiement", "date": "date", "due": "dû", "unpaid": "impayé", "unpaid_at_most": "impayé au plus (une affectation)", "period": "période", "value": "valeur", "threshold": "seuil", "shortfall": "manque",
              "horizon_end": "fin de l’horizon", "cash": "trésorerie", "shares": "actions en fin de période", "shares_baseline": "actions dans la base du cas", "item": "élément", "held_not_payable": "trésorerie affectée détenue",
              "stated": "indiqué", "moved": "déplacé", "short": "manque", "without_payment": "impayé sans lui", "without_date": "le", "without_unpaid": "manque de", "due_in_horizon": "dû dans l’horizon",
              "usable_plus_undrawn": "trésorerie utilisable + non tiré", "gap": "écart", "gross": "montant", "cash_amount": "montant en espèces", "action": "opération", "alternative": "option", "exact_single_shares": "actions exactes",
              "new_shares": "actions nouvelles", "ownership_given_up": "part cédée (exacte)", "amount": "montant", "plan_currency": "devise du plan", "items": "éléments", "unpaid_dated": "manque selon les éléments datés",
              "member": "élément du projet", "pinned": "version épinglée", "latest": "dernière version", "comparison": "comparaison", "unknown": "question ouverte", "state": "état du moteur", "periods": "périodes",
              "from_period": "période de départ", "value_from": "valeur alors", "change": "écart", "cause": "cause", "card": "fiche de changement", "kind": "nature", "read_version": "version lue", "new_version": "version révisée",
              "conclusion": "conclusion", "what": "objet", "field": "champ", "intent": "intention", "prices": "cours indiqués", "blocked": "non déterminé pour", "instruments": "aucun maximum pour", "price": "cours indiqué"}}
AMOUNT_KEYS = {"due", "unpaid", "unpaid_at_most", "shortfall", "held_not_payable", "stated", "moved", "short", "without_unpaid", "due_in_horizon", "usable_plus_undrawn", "gap", "gross", "cash_amount", "amount", "unpaid_dated", "cash"}


CODE_W = {"en": {"cause": {"REDUCED_CASH": "less cash", "INCREASED_SHARES": "more shares", "BOTH": "less cash and more shares", "OTHER": "other"},
                 "intent": {"CONTRADICTION": "unintended contradiction", "INTENDED_ALTERNATIVE": "intended alternative", "INTENT_NOT_RECORDED": "intent not recorded"},
                 "conclusion": {"CHANGES": "the answer changes", "MARGIN_ONLY": "only the margin changes", "UNCHANGED": "unchanged"},
                 "what": {"PAYMENT": "payment", "FACILITY": "facility", "RESERVE_RELEASE": "reserve release", "SHARE_COUNT": "share count", "FX_RATE": "FX rate"},
                 "kind": {"NEW_DISCLOSURE": "new disclosure", "SOURCE_CORRECTION": "source correction", "METHOD_EXTENSION": "method extension", "SCENARIO_POLICY_EDIT": "scenario edit", "NO_FINANCIAL_CHANGE": "no financial change"}},
          "fr": {"cause": {"REDUCED_CASH": "moins de trésorerie", "INCREASED_SHARES": "plus d’actions", "BOTH": "moins de trésorerie et plus d’actions", "OTHER": "autre"},
                 "intent": {"CONTRADICTION": "contradiction non voulue", "INTENDED_ALTERNATIVE": "variante voulue", "INTENT_NOT_RECORDED": "intention non enregistrée"},
                 "conclusion": {"CHANGES": "la réponse change", "MARGIN_ONLY": "seule la marge change", "UNCHANGED": "inchangée"},
                 "what": {"PAYMENT": "paiement", "FACILITY": "facilité", "RESERVE_RELEASE": "libération de réserve", "SHARE_COUNT": "nombre d’actions", "FX_RATE": "taux de change"},
                 "kind": {"NEW_DISCLOSURE": "nouvelle information publiée", "SOURCE_CORRECTION": "correction de source", "METHOD_EXTENSION": "extension de méthode", "SCENARIO_POLICY_EDIT": "modification du scénario", "NO_FINANCIAL_CHANGE": "aucun changement financier"}}}


CTX_W = {"en": {"STALE": "stale", "CONFLICT": "in conflict with the document", "PARTLY_CHECKED": "only partly checked", "NO_DOCUMENT": "without a document", "AMBIGUOUS_PASSAGE": "ambiguous (more than one passage)",
                "NO_CELL": "not found in the document", "SOURCE_CHANGED": "changed since it was checked", "SOURCE_MISSING": "missing", "SOURCE_UNREADABLE": "unreadable", "NOT_CHECKED_LIMIT": "not checked (size limit)",
                "NOT_CHECKED": "not checked", "OTHER": "not confirmed"},
         "fr": {"STALE": "périmé", "CONFLICT": "en conflit avec le document", "PARTLY_CHECKED": "vérifié en partie seulement", "NO_DOCUMENT": "sans document", "AMBIGUOUS_PASSAGE": "ambigu (plus d’un passage)",
                "NO_CELL": "introuvable dans le document", "SOURCE_CHANGED": "modifié depuis la vérification", "SOURCE_MISSING": "manquant", "SOURCE_UNREADABLE": "illisible", "NOT_CHECKED_LIMIT": "non vérifié (limite de taille)",
                "NOT_CHECKED": "non vérifié", "OTHER": "non confirmé"}}


def _psu(b, lang) -> str:
    u = str(b.get("per_share_unit") or "")
    return u.replace(" per share", " par action") if lang == "fr" else u


def _trigger(f, lang) -> str:
    fr = lang == "fr"; b = f["basis"]; col = NB + ": " if fr else ": "; parts = []
    for k in TRIG.get(f["code"], ()):
        v = b.get(k)
        if v in (None, "", []) or isinstance(v, dict):
            continue
        v = _list(v, lang) if isinstance(v, list) else (num(v, lang) if k in AMOUNT_KEYS or k in ("value", "threshold", "shares", "shares_baseline", "new_shares", "value_from", "change") else str(v))
        if k in CODE_W["en"] and isinstance(b.get(k), str):                       # R03-45 zb: a machine code is worded (the code stays in the JSON)
            v = CODE_W["fr" if fr else "en"][k].get(b[k], v)
        parts.append(f'{LBL["fr" if fr else "en"].get(k, k)}{col}{v}')
    if f["code"] == "FX_QUOTATION_CONFLICT":
        parts += [f'{x.get("item")} ({x.get("currency")})' for x in b.get("items") or []] + [f'{x.get("account")} ({x.get("currency")})' for x in b.get("accounts") or []]
    if f["code"] == "STALE_OR_UNSOURCED_INPUT":                               # R03-48 wf (R-RISK-DASH): the context items and their state (was "—")
        parts += [f'{item_label(c_.get("item"), lang)}{col}{CTX_W["fr" if fr else "en"].get(str(c_.get("state") or "").upper(), CTX_W["fr" if fr else "en"]["OTHER"])}' for c_ in b.get("contexts") or []]
    if f["code"] == "RESULT_NOT_DETERMINED":
        parts += [str(p_.get("code")) + (f' ({p_.get("item")})' if p_.get("item") else "") for p_ in b.get("problems") or []] + [m["field"] if isinstance(m, dict) else str(m).split(":")[0] for m in b.get("missing") or []]
    u = b.get("unit") if f["code"] not in ("CASH_PER_SHARE_BELOW_THRESHOLD", "CASH_PER_SHARE_DETERIORATION") else _psu(b, lang)
    return " · ".join(parts) + (f" ({u})" if u and parts else "") if parts else "—"


def _support(f, lang) -> str:
    fr = lang == "fr"; ev = f.get("evidence") or {}; col = NB + ": " if fr else ": "
    rec = _src(f, lang)
    cited = (NB + "; " if fr else "; ").join(f'{item_label(c_["item"], lang)} — {c_["ref"]}' for c_ in ev.get("cited") or [])     # R03-45 zb: French ; takes a no-break space
    if cited:
        return (f"Cité{col}{cited}. Calculé à partir de" if fr else f"Cited{col}{cited}. Computed from") + f" {rec}."
    return (f"Aucun document source n’est cité pour les données décisives. Calculé à partir de {rec} (enregistré ici)." if fr
            else f"No source document is cited for the decisive inputs. Computed from {rec} (saved here).")


def _assumptions(f, lang) -> str:
    fr = lang == "fr"; L = ASSUME_W["fr" if fr else "en"]; b = f["basis"]; col = NB + ": " if fr else ": "
    out = [L.get((f.get("source") or {}).get("kind"), L["FUNDING_PLAN"])]
    if f["code"] == "MATURITY_WALL":
        out.append(L["MATURITY_WALL"])
    if f["code"] in ("FINANCING_DEPENDENCE",) or b.get("trigger") == "RELEASE_RELIED_ON":
        out.append(L["REMOVED"].format(item=b.get("item")))
    if f["code"] == "SINGLE_ASSUMPTION_CONTROLS":
        out.append(L["OPEN_Q"])
    st = [x["item"] for x in (f.get("evidence") or {}).get("not_evidenced") or [] if x.get("origin") == "ASSUMPTION"]
    if st:
        out.append(f'{L["stated"]}{col}{_list([item_label(s_, lang) for s_ in st], lang)}.')
    return " ".join(out)


def _unknown(f, lang) -> str:
    fr = lang == "fr"; L = UNKNOWN_W["fr" if fr else "en"]; c = f["code"]; b = f["basis"]; col = NB + ": " if fr else ": "
    if (f.get("source") or {}).get("kind") == "FINANCING":
        k = "ALT" if c != "RESULT_NOT_DETERMINED" else c
        if c == "DILUTION_OVERHANG" and b.get("state") == "UNDETERMINED":
            k = "DILUTION_UNDETERMINED"
    elif c == "DILUTION_OVERHANG":
        k = "DILUTION_UNDETERMINED" if b.get("state") == "UNDETERMINED" else "DILUTION_DETERMINED"
    elif c in L:
        k = c
    else:
        k = "PAY"
    out = [L[k]]
    unk = [x["item"] for x in (f.get("evidence") or {}).get("not_evidenced") or [] if x.get("origin") in ("UNKNOWN", "OPEN_QUESTION", "SUPERSEDED", "NOT_STATED")]
    if unk:
        out.append(f'{L["items"]}{col}{_list(sorted(set(map(str, unk))), lang)}.')
    return " ".join(out)


NOT_RUN = {"en": {"ACCELERATION_CROSS_DEFAULT": "Acceleration and cross-default clauses: no saved record states them, so this scan does not look for them. With terms you type, the plan's Debt terms (what if) page reads them as counterfactuals (not saved).",
                  "LIKELIHOOD": "How probable a finding is: not estimated. Each finding is a stated condition, not a forecast.",
                  "ALTERNATIVE_PAYMENT_EFFECT": "A financing alternative’s effect on the payments: computed only in a saved comparison with a calendar; an alternative alone is checked for its terms, dates and shares.",
                  "MEMBER_KIND": "{count} project member(s) of kind {kind}: not read by these checks.", "PROJECTS_WITHOUT_COMPANY": "{count} saved project(s) that do not list this company as a member: not read.",
                  "CATALOG_FACTS": "Filed figures in the company catalog are excluded from cash calculations. Metadata checks are separate.",
                  "PLAN_NOT_COMPUTED": "not run: the plan cannot be computed", "TEMPLATE_NOT_SUPPORTED": "not run: this kind of question is not supported",
                  "LIMITED": "limited: {checked} of {candidates} single removals rerun (limit {limit})", "not_checked": "not checked: {items}", "not_assessed": "rerun refused by the engine: {items}",
                  "not_confirmed": "no confirmed answer when rerun without: {items} (a day short only as a total with no stated payment priority, a payment short under some tested orders only, or an input that is not known); not counted as newly unpaid",
                  "h": "Checks run and not run", "run": "run", "not_run_h": "Not covered by any check here", "none_items": "No saved funding plan, calendar, question or financing alternative was read.",
                  # R03-45 zb
                  "trend_not_built": "no trend built: {why}", "TW_UNITS_NOT_STATED": "the case unit does not state the money and share scales", "TW_ONE_PERIOD_ONLY": "the question’s case has one period end up to its period",
                  "TW_MISSING_DATA": "cash or shares are missing at the period ends", "TW_PERIOD_NOT_COMPUTED": "the question’s period is not computed", "TW_PARTLY_MISSING": "some period ends have no value; no step is computed across them",
                  "cross_ok": "read as the same observations as question {q} (same issuer, currency, units, share basis, case version and scenario)", "cross_no": "not combined with question {q}: {why}; no trend is built across them",
                  "CW_DIFFERENT_CURRENCY": "different currency", "CW_DIFFERENT_UNITS": "different units", "CW_DIFFERENT_SHARE_BASIS": "different share basis", "CW_DIFFERENT_CASE_VERSION": "different case version (evidence, restatement or cutoff)",
                  "CW_DIFFERENT_SCENARIO_ASSUMPTIONS": "different scenario assumptions (dilution or cash)",
                  "pairs": "{n} pair(s) of saved items compared", "not_compared": "not compared: {items}", "NC_IDENTITY_NOT_ESTABLISHED": "no shared source reference and no recorded relationship",
                  "NC_DIFFERENT_CURRENCY_OR_UNIT": "different currency or unit", "NC_NO_SHARED_ITEM": "no item in common", "NC_SHARE_COUNT_NOT_STATED": "share count not stated",
                  "NC_DIFFERENT_REPORTING_BASIS": "different reporting date, cutoff or share scale", "NC_RECORDED_CORRECTION": "one records itself as a correction",
                  "cards": "change cards read: {items}", "no_cards": "no change card concerns the version read"},
           "fr": {"ACCELERATION_CROSS_DEFAULT": "Clauses d’exigibilité anticipée et de défaut croisé" + NB + ": aucun enregistrement ne les indique, cette analyse ne les cherche donc pas. Avec des modalités que vous saisissez, la page Modalités de dette (et si) du plan les lit comme contrefactuels (non enregistrés).",
                  "LIKELIHOOD": "À quel point un constat est probable" + NB + ": non estimé. Chaque constat est une condition indiquée, pas une prévision.",
                  "ALTERNATIVE_PAYMENT_EFFECT": "L’effet d’une option de financement sur les paiements" + NB + ": calculé seulement dans une comparaison enregistrée avec un calendrier" + NB + "; une option seule est vérifiée pour ses modalités, ses dates et ses actions.",
                  "MEMBER_KIND": "{count} élément(s) du projet de type {kind}" + NB + ": non lus par ces vérifications.", "PROJECTS_WITHOUT_COMPANY": "{count} projet(s) enregistré(s) qui ne listent pas cette société" + NB + ": non lus.",
                  "CATALOG_FACTS": "Chiffres déposés du catalogue de la société" + NB + ": montants exclus des calculs. Les preuves sont vérifiées séparément.",
                  "PLAN_NOT_COMPUTED": "non faite" + NB + ": le plan ne peut pas être calculé", "TEMPLATE_NOT_SUPPORTED": "non faite" + NB + ": ce type de question n’est pas pris en charge",
                  "LIMITED": "limitée" + NB + ": {checked} retraits uniques recalculés sur {candidates} (limite {limit})", "not_checked": "non vérifiés" + NB + ": {items}", "not_assessed": "recalcul refusé par le moteur" + NB + ": {items}",
                  "not_confirmed": "pas de réponse confirmée en recalculant sans" + NB + ": {items} (un jour qui ne manque qu’en total sans priorité de paiement indiquée, un paiement qui ne manque que dans certains ordres testés, ou une donnée inconnue)" + NB + "; non compté comme nouvel impayé",
                  "h": "Vérifications faites et non faites", "run": "faites", "not_run_h": "Non couvert par une vérification ici", "none_items": "Aucun plan de financement, calendrier, question ni option de financement enregistré n’a été lu.",
                  # R03-45 zb
                  "trend_not_built": "aucune tendance construite" + NB + ": {why}", "TW_UNITS_NOT_STATED": "l’unité du cas n’indique pas les échelles de la monnaie et des actions", "TW_ONE_PERIOD_ONLY": "le cas de la question n’a qu’une fin de période jusqu’à sa période",
                  "TW_MISSING_DATA": "la trésorerie ou les actions manquent aux fins de période", "TW_PERIOD_NOT_COMPUTED": "la période de la question n’est pas calculée", "TW_PARTLY_MISSING": "certaines fins de période n’ont pas de valeur" + NB + "; aucun écart n’est calculé à travers elles",
                  "cross_ok": "lue comme les mêmes observations que la question {q} (même émetteur, devise, unités, base d’actions, version du cas et scénario)", "cross_no": "non combinée avec la question {q}" + NB + ": {why}" + NB + "; aucune tendance n’est construite entre elles",
                  "CW_DIFFERENT_CURRENCY": "devise différente", "CW_DIFFERENT_UNITS": "unités différentes", "CW_DIFFERENT_SHARE_BASIS": "base d’actions différente", "CW_DIFFERENT_CASE_VERSION": "version du cas différente (preuves, retraitement ou date d’arrêté)",
                  "CW_DIFFERENT_SCENARIO_ASSUMPTIONS": "hypothèses de scénario différentes (dilution ou trésorerie)",
                  "pairs": "{n} paire(s) d’éléments enregistrés comparée(s)", "not_compared": "non comparés" + NB + ": {items}", "NC_IDENTITY_NOT_ESTABLISHED": "aucune référence de source commune ni relation enregistrée",
                  "NC_DIFFERENT_CURRENCY_OR_UNIT": "devise ou unité différente", "NC_NO_SHARED_ITEM": "aucun élément commun", "NC_SHARE_COUNT_NOT_STATED": "nombre d’actions non indiqué",
                  "NC_DIFFERENT_REPORTING_BASIS": "date de référence, date d’arrêté ou échelle d’actions différente", "NC_RECORDED_CORRECTION": "l’un s’enregistre comme correction de l’autre",
                  "cards": "fiches de changement lues" + NB + ": {items}", "no_cards": "aucune fiche de changement ne concerne la version lue"}}


def _nr(k, lang, **kw):
    return NOT_RUN["fr" if lang == "fr" else "en"][k].format(**kw)


def checks_html(scan: dict, lang: str, *, open_: bool = False) -> str:
    """Which checks ran on which saved item, which were limited or not run, and what no check covers (EN/FR)."""
    fr = lang == "fr"; col = NB + ": " if fr else ": "; cv = scan.get("coverage") or {}; T_ = dict(CHECK_TITLE["fr" if fr else "en"], **TITLE["fr" if fr else "en"]); rows = []
    for it in cv.get("items") or []:
        ran = [T_.get(c_["check"], c_["check"]) for c_ in it["checks"] if c_["state"] == "RAN"]
        ex = []
        for c_ in it["checks"]:
            if c_["state"] == "NOT_RUN":
                ex.append(f'{T_.get(c_["check"], c_["check"])} — {_nr(c_.get("why") or "PLAN_NOT_COMPUTED", lang)}')
            elif c_["state"] == "LIMITED" and c_.get("trend"):                        # R03-45 zb (§10A): why no trend was built
                ex.append(f'{T_.get(c_["check"], c_["check"])} — ' + _nr("trend_not_built", lang, why=_nr("TW_" + str(c_.get("why")), lang) if ("TW_" + str(c_.get("why"))) in NOT_RUN["en"] else c_.get("why")))
            elif c_["state"] == "LIMITED":
                sep = NB + "; " if fr else "; "
                t_ = _nr("LIMITED", lang, checked=c_.get("checked"), candidates=c_.get("candidates"), limit=c_.get("limit"))
                if c_.get("not_checked"):
                    t_ += sep + _nr("not_checked", lang, items=_list(c_["not_checked"], lang))
                if c_.get("not_assessed"):
                    t_ += sep + _nr("not_assessed", lang, items=_list([f'{x["item"]} ({x["code"]})' for x in c_["not_assessed"]], lang))
                ex.append(f'{T_.get(c_["check"], c_["check"])} — {t_}')
            if c_.get("trend") == "BUILT" and c_.get("why") == "PARTLY_MISSING":
                ex.append(f'{T_.get(c_["check"], c_["check"])} — ' + _nr("TW_PARTLY_MISSING", lang))
            for x in c_.get("cross") or []:                                        # R03-45 zb: other per-share questions, combined or not and why
                ex.append(f'{T_.get(c_["check"], c_["check"])} — ' + (_nr("cross_ok", lang, q=x.get("with_name") or x.get("with")) if x.get("combined") else
                          _nr("cross_no", lang, q=x.get("with_name") or x.get("with"), why=_list([_nr("CW_" + w_, lang) for w_ in x.get("why") or []], lang))))
            if c_["check"] == "MATERIAL_EVIDENCE_CHANGE":
                ex.append(_nr("cards", lang, items=_list(c_.get("cards"), lang)) if c_.get("cards") else _nr("no_cards", lang))
            if c_.get("not_confirmed"):                                             # R03-44 yz (IR44-S2-06): named, never silently dropped
                ex.append(f'{T_.get(c_["check"], c_["check"])} — ' + _nr("not_confirmed", lang, items=_list([f'{x["item"]} ({_list(x.get("payments"), lang)})' for x in c_["not_confirmed"]], lang)))
        src = {"source": it["source"]}
        rows.append(f'<li data-check-item="{e(it["source"].get("kind"))}"><b>{e(_src(src, lang))}</b>{e(col)}{e(_nr("run", lang))} — {e("; ".join(ran) if not fr else (NB + "; ").join(ran))}'
                    + "".join(f'<br><span class="una">{e(x)}</span>' for x in ex) + "</li>")
    for c_ in cv.get("cross") or []:                                                # R03-45 zb (§10C): the check that compares two saved items
        nc = c_.get("not_compared") or []
        rows.append(f'<li data-check-item="CROSS"><b>{e(T_.get(c_["check"], c_["check"]))}</b>{e(col)}{e(_nr("pairs", lang, n=c_.get("pairs", 0)))}'
                    + (f'<br><span class="una">{e(_nr("not_compared", lang, items=_list(sorted({x.get("a", "") + "–" + x.get("b", "") + (" " + str(x.get("item")) if x.get("item") else "") + " (" + (_nr("NC_" + x["why"], lang) if ("NC_" + x["why"]) in NOT_RUN["en"] else x["why"]) + ")" for x in nc}), lang)))}</span>' if nc else "") + "</li>")
    if not rows:
        rows.append(f'<li>{e(_nr("none_items", lang))}</li>')
    nr = []
    for x in cv.get("not_read") or []:
        if x["what"] == "MEMBER_KIND":
            nr.append(_nr("MEMBER_KIND", lang, count=x["count"], kind=x["kind"]))
        elif x["what"] == "PROJECTS_WITHOUT_COMPANY":
            nr.append(_nr("PROJECTS_WITHOUT_COMPANY", lang, count=x["count"]))
        else:
            nr.append(_nr(x["what"], lang))
    for x in scan.get("not_scanned") or []:
        nr.append(f'{_src({"source": x}, lang)} — ' + (("non lu" if fr else "not read") + col + str(x.get("reason"))))
    return (f'<details class="risk-checks" data-risk-checks="1"{" open" if open_ else ""}><summary>{e(_nr("h", lang))}</summary><ul class="c">{"".join(rows)}</ul>'
            f'<p><b>{e(_nr("not_run_h", lang))}</b></p><ul class="c">' + "".join(f"<li>{e(x)}</li>" for x in nr) + "</ul></details>")
